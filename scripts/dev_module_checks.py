"""Shared module registry and host check entry points."""

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

if __package__:
    from .build_log import ROOT, clean_log, diagnose, new_run, print_excerpt, write_json
    from .build_recipes import firmware_python
else:
    from build_log import ROOT, clean_log, diagnose, new_run, print_excerpt, write_json
    from build_recipes import firmware_python


REGISTRY = ROOT / "contracts/dev-modules.v1.json"


def load_modules():
    return {module["id"]: module for module in json.loads(REGISTRY.read_bytes())["modules"]}


def module_inputs(module):
    """Enumerate declared roles even when a changed input has just been removed."""
    for group in ("sources", "interfaces"):
        for key, path in module[group].items():
            yield f"{group}.{key}", path
    for entry in module["check"]:
        yield "check", entry.partition("::")[0]
    for path in module.get("check_inputs", []):
        yield "check_inputs", path
    for group in ("preview", "observation"):
        for key, path in module.get(group, {}).items():
            if group != "preview" or key != "design_reference":
                yield f"{group}.{key}", path
    if module.get("browser_check"):
        yield "browser_check", module["browser_check"]


def module_files(module):
    paths = [path for _, path in module_inputs(module)]
    for path in paths:
        if not (ROOT / path).is_file():
            raise ValueError(f"registered file is missing: {path}")
    return paths


def with_pythonpath(env, extra):
    paths = [extra, env.get("PYTHONPATH")]
    return {**env, "PYTHONPATH": os.pathsep.join(path for path in paths if path)}


def candidate_interpreters(override):
    if override:
        yield override
        return
    yield sys.executable
    try:
        fallback = firmware_python()
    except subprocess.CalledProcessError as error:
        raise ValueError((error.stderr or "").strip() or "ESP-IDF Python lookup failed") from error
    if Path(fallback) != Path(sys.executable):
        yield fallback


def resolve_check_python(module, env):
    required = module.get("check_python_imports", [])
    if not isinstance(required, list) or not all(isinstance(item, str) and item for item in required):
        raise ValueError(f"{module['id']} check_python_imports must be a list of import names")
    override = env.get("DESKBOT_HOST_PYTHON")
    extra = env.get("DESKBOT_HOST_PYTHONPATH")
    if override and not Path(override).is_file():
        raise ValueError(f"DESKBOT_HOST_PYTHON interpreter not found: {override}")
    if extra:
        for path in extra.split(os.pathsep):
            if not path or not Path(path).is_dir():
                raise ValueError(f"DESKBOT_HOST_PYTHONPATH directory not found: {path!r}")
        env = with_pythonpath(env, extra)
    if not required:
        return override or sys.executable, env

    source = "import sys, importlib\nprint('%d%d' % sys.version_info[:2])\n" + "\n".join(
        f"importlib.import_module({name!r})" for name in required
    )

    def probe(executable, candidate_env):
        return subprocess.run(
            [executable, "-B", "-c", source], cwd=ROOT, env=candidate_env,
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )

    failures = []
    try:
        for executable in candidate_interpreters(override):
            result = probe(executable, env)
            if result.returncode == 0:
                return executable, env
            tag = result.stdout.strip()
            if not extra and tag.isdigit():
                supplement = ROOT / "tmp/agent-development" / f"python{tag}-host-deps"
                if supplement.is_dir():
                    combined = with_pythonpath(env, str(supplement))
                    result = probe(executable, combined)
                    if result.returncode == 0:
                        return executable, combined
            detail = (result.stderr or result.stdout).strip().splitlines()
            failures.append(f"{executable}: {detail[-1] if detail else 'required import unavailable'}")
    except (OSError, ValueError) as error:
        failures.append(str(error))

    raise ValueError(
        f"No configured Python can import {', '.join(required)}. Set DESKBOT_HOST_PYTHON "
        f"to a compatible interpreter and, when needed, DESKBOT_HOST_PYTHONPATH. "
        + " | ".join(failures)
    )


def verify_browser_report(path):
    if not path.is_file():
        raise ValueError("browser runner did not produce a report")
    result = json.loads(path.read_bytes())
    if not isinstance(result, dict) or result.get("result") != "passed":
        raise ValueError("browser runner did not produce a passing report")


def test_target(entry):
    path, _, case = entry.partition("::")
    module = path.removesuffix(".py").replace("/", ".")
    return f"{module}.{case}" if case else module


def run_check(module, log, *, browser_report=None):
    env = {**os.environ, "PYTHONUTF8": "1", **module.get("check_environment", {})}
    if browser_report is None:
        command = ["unittest", "-v", *(test_target(entry) for entry in module["check"])]
    else:
        runner = module["browser_check"].removesuffix(".py").replace("/", ".")
        command = [runner, str(browser_report)]
    try:
        executable, env = resolve_check_python(module, env)
    except (OSError, ValueError) as error:
        with log.open("ab") as stream:
            stream.write((f"Preflight error: {error}\n").encode("utf-8"))
        return 1
    with log.open("ab") as stream:
        stream.write(f"Host Python: {executable}\n".encode("utf-8"))
        stream.flush()
        return subprocess.run(
            [executable, "-B", "-m", *command], cwd=ROOT, env=env,
            stdout=stream, stderr=subprocess.STDOUT,
        ).returncode


def feature_revision(feature):
    """Identify the declared feature, its layout, sources and selected tests in an offline guide."""
    contract = {k: v for k, v in feature.items() if k not in ("revision", "brief")}
    digest = sha256(json.dumps(contract, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    paths = {feature["layout"], *feature["files"].values(), *(t.partition("::")[0] for t in feature["checks"])}
    for path in sorted(paths):
        digest.update(sha256((ROOT / path).read_bytes().replace(b"\r\n", b"\n")).digest())
    return digest.hexdigest()


def check_registered(module, *, browser=False, feature=None):
    """Use the same log, diagnostic and report for a module or its selected feature tests."""
    if feature:
        module = {**module, "check": feature["checks"]}
    key = feature["id"] if feature else module["id"]
    run = new_run("features" if feature else "module-checks", key)
    log = run / "tests.log"
    code = run_check(module, log)
    browser_report = run / "browser-results.json"
    if code == 0 and browser:
        code = run_check(module, log, browser_report=browser_report)
        if code == 0:
            try:
                verify_browser_report(browser_report)
            except (OSError, ValueError) as error:
                with log.open("a", encoding="utf-8") as stream:
                    stream.write(f"\nVerification error: {error}\n")
                code = 1
    if feature and feature_revision(feature) != feature["revision"]:
        with log.open("a", encoding="utf-8") as stream:
            stream.write("\nVerification error: feature inputs changed during this run. Repeat the check.\n")
        code = 1
    diagnostic = diagnose(clean_log(log).splitlines()) if code else None
    report = {
        "schema": "deskbot.dev_module_check/v1", "module": module["id"],
        "exit_code": code, "tests": module["check"],
        "log": str(log), "diagnostic": diagnostic,
    }
    if feature:
        report.update(feature=key, scope="host", result="failed" if code else "passed",
                      revision=feature["revision"])
    if browser and browser_report.is_file():
        report["browser_report"] = str(browser_report)
    write_json(run / "report.json", report)
    print(f"{key} {'failed' if code else 'passed'} · {run / 'report.json' if feature else log}")
    print_excerpt(diagnostic)
    return code
