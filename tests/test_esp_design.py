"""Check that the offline guide reflects the repository's ESPDesign inputs."""

from copy import deepcopy
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

from scripts.dev_features import CATALOG, brief, create_draft, feature_index, import_idea, register_draft
from scripts.dev_module_checks import load_modules
from scripts.dev_impact import ImpactIndex
from scripts.display_menu_contract import build_contract


ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "artifacts/esp-design/index.html"


class ESPDesignTests(unittest.TestCase):
    def read_guide(self):
        html = PAGE.read_text(encoding="utf-8")
        embedded = re.search(r'<script type="application/json" id="guide-data">(.*?)</script>', html)
        self.assertIsNotNone(embedded)
        return html, json.loads(embedded[1])

    def test_execution_choices_use_the_agent_rule_table(self):
        html, guide = self.read_guide()
        self.assertIn('id="execution"', html)
        modes = guide["execution_guide"]
        self.assertEqual([item["id"] for item in modes], ["discussion", "host", "firmware", "device"])
        for item in modes:
            self.assertIn("| " + " | ".join((item["name"], item["work"], item["evidence"])) + " |", guide["spec"])
        self.assertEqual(guide["task_guide"]["batch_command"], "python scripts/dev-task.py check <run-id> --batch")

    def test_guide_is_current(self):
        subprocess.run([sys.executable, "scripts/check-esp-design.py"], cwd=ROOT, check=True, timeout=255)

    def test_impact_views_match_the_cli_for_all_registered_inputs_and_capabilities(self):
        html, guide = self.read_guide()
        self.assertIn('id="impact"', html)
        index = ImpactIndex()
        self.assertEqual(guide["impact"], index.guide())
        self.assertFalse(index.missing)
        for key, feature in guide["capability_plan"]["features"].items():
            self.assertEqual(index.feature_files[key], set(feature["files"].values()))
        for key, report in guide["impact"]["capabilities"].items():
            self.assertIn(key, report["capabilities"])
            self.assertEqual(set(report["registrations"]), set(index.cap_files[key]))

    def test_capability_examples_and_roadmap_follow_their_sources(self):
        _, guide = self.read_guide()
        plan = guide["capability_plan"]
        catalog = json.loads((ROOT / "docs/esp-design/capability-plan.json").read_bytes())
        self.assertEqual({k: plan[k] for k in catalog}, catalog)
        self.assertEqual({item["id"] for item in plan["capabilities"]},
                         {key for example in plan["templates"] for key in example["capabilities"]})
        roadmap = (ROOT / "docs/agent-standardization-roadmap.md").read_text(encoding="utf-8")
        for i, step in enumerate(plan["roadmap"], 1):
            self.assertEqual(step["id"], f"{i:02d}")
            self.assertIn("| " + " | ".join(step[k] for k in ("id", "name", "story", "acceptance")) + " |", roadmap)
        self.assertEqual(len(plan["roadmap"]), 8)

    def test_guide_embeds_the_spec_and_actual_module_index(self):
        _, data = self.read_guide()
        self.assertEqual(data["spec"].encode(), (ROOT / "ESPDesign.md").read_bytes())
        self.assertEqual((PAGE.parent / data["root"]).resolve(), ROOT)
        for rule in data["rules"].values():
            self.assertIn(f"## {rule}", data["spec"].splitlines())
        registry = json.loads((ROOT / "contracts/dev-modules.v1.json").read_bytes())
        self.assertEqual(data["modules"], registry["modules"])
        self.assertIn("xiaozhi-voice", {module["id"] for module in data["modules"]})
        self.assertIn("sensor-lab", {module["id"] for module in data["modules"]})

    def test_runnable_templates_share_the_cli_and_scene_contract(self):
        _, guide = self.read_guide()
        plan = guide["capability_plan"]
        self.assertEqual(set(plan["features"]), {t["id"] for t in plan["templates"] if "runtime" in t})
        self.assertNotIn("focus", plan["features"])
        self.assertNotIn("face-motion.dfm", plan["preview"])
        self.assertIn('"home_assets":null', plan["preview"])
        for key in ("memo", "knock", "sip-counter", "timer", "alarm"):
            with self.subTest(feature=key):
                raw = subprocess.check_output([sys.executable, "-B", "scripts/dev-feature.py", key,
                                               "show", "--json"], cwd=ROOT, timeout=15)
                resolved = json.loads(raw)
                self.assertEqual(plan["features"][key], {**resolved, "brief": brief(resolved)})
                if key == "sip-counter":
                    self.assertTrue(resolved["sample_page"])
                    self.assertEqual(resolved["build_recipes"], ["offline-ci"])
                else:
                    self.assertFalse(resolved["sample_page"])
                    self.assertIn("daily", resolved["build_recipes"])
                for name, spec in resolved["objects"].items():
                    self.assertEqual(spec, guide["scene_contract"]["scenes"][resolved["scene"]][name])

    def test_template_discovery_uses_registered_bindings_not_a_list_of_feature_names(self):
        plan = json.loads(CATALOG.read_bytes())
        sample = deepcopy(next(t for t in plan["templates"] if t["id"] == "knock"))
        sample["id"] = "knock-sample"
        plan["templates"].append(sample)
        contract = build_contract()
        contract["scenes"]["woodfish"]["strike"]["rect"][1] += 3
        resolved = feature_index(plan, contract=contract)["knock-sample"]
        self.assertEqual(resolved["objects"]["strike"], contract["scenes"]["woodfish"]["strike"])
        self.assertIn("knock-sample preview", resolved["commands"]["preview"])

    def test_bad_feature_references_fail_during_generation(self):
        catalog = json.loads(CATALOG.read_bytes())
        for change, message in (
            ({"source": "wooden_fish_page"}, "does not implement"),
            ({"page": "MUYU"}, "does not implement"),
            ({"scene": "missing"}, "invalid page"),
            ({"owner": "unregistered"}, "unregistered source"),
            ({"storage": ["other", "notes"]}, "storage differs"),
            ({"bindings": {"list": "wrong_data"}}, "memo.list"),
            ({"events": {"unknown": "ConfirmDelete"}}, "memo.unknown"),
            ({"events": {"remove": "CancelDelete"}}, "memo.remove"),
            ({"entries": {"voice_tools": ["self.memo.missing"]}}, "missing self.memo.missing"),
            ({"checks": ["tests/test_device_memo.py::DeviceMemoTests.test_missing"]}, "missing test method"),
            ({"checks": ["tests/test_esp_design.py"]}, "check outside"),
        ):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, message):
                plan = deepcopy(catalog)
                next(t for t in plan["templates"] if t["id"] == "memo")["runtime"].update(change)
                feature_index(plan)
        modules = load_modules()
        modules["device-memo"]["preview_feature"] = "knock"
        with self.assertRaisesRegex(ValueError, "unknown preview feature"):
            feature_index(modules=modules)

    def test_feature_draft_separates_reference_from_new_work(self):
        base = feature_index()["knock"]
        with tempfile.TemporaryDirectory() as dest:
            def draft(key):
                return create_draft(base, key, "喝水计数", "喝一杯点一下。", parent=Path(dest))
            for key in ("focus", "knock", "../other", "D:/elsewhere", ""):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    draft(key)
            folder = draft("test-sip")
            self.assertEqual(json.loads((folder / "reference.json").read_bytes()), base)
            candidate = json.loads((folder / "template.json").read_bytes())
            self.assertEqual(candidate["request"], "喝一杯点一下。")
            self.assertNotIn("runtime", candidate)
            self.assertEqual(candidate["check"], "")
            self.assertIn("test-sip preview", (folder / "README.md").read_text(encoding="utf-8"))
            with self.assertRaises(FileExistsError):
                draft("test-sip")

    def test_creator_import_keeps_the_idea_and_resolves_implementation_only_from_the_catalog(self):
        _, guide = self.read_guide()
        data = guide["capability_plan"]
        example = json.loads((ROOT / "docs/esp-design/sip-counter-check.json").read_bytes())
        self.assertEqual(data["creator_example"]["report"], example)
        self.assertEqual(len(example["cases"]), 8)
        doc = (ROOT / "DEVELOPMENT.md").read_text(encoding="utf-8").split("### 创作工作台\n")[1]
        idea = json.loads(doc.split("```json\n")[1].split("\n```")[0])
        self.assertEqual(idea["schema"], data["idea"]["schema"])
        idea.update(request='每跑完一圈点一下。\n我说 "再来 $1 圈" 时显示当前圈数。',
                    capabilities=["screen", "voice"])
        with tempfile.TemporaryDirectory() as dest:
            root = Path(dest)
            for invalid in ({"id": "../lap"}, {"id": "focus"}, {"id": "nul"}, {"schema": "old"},
                            {"name": " "}, {"request": []}, {"base": "touch"}, {"capabilities": []},
                            {"capabilities": ["memo", "memo"]}, {"capabilities": ["other"]},
                            {"capabilities": "voice"}, {"runtime": {}}, {"module": "display-menu"}):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    import_idea({**idea, **invalid}, parent=root)
            self.assertEqual(list(root.iterdir()), [])
            folder = import_idea(idea, parent=root)
            self.assertEqual(json.loads((folder / "idea.json").read_bytes()), idea)
            self.assertEqual(json.loads((folder / "reference.json").read_bytes()), feature_index()["sip-counter"])
            template = json.loads((folder / "template.json").read_bytes())
            self.assertNotIn("runtime", template)
            for field in ("id", "name", "request", "capabilities", "check"):
                self.assertEqual(template[field], idea[field])
            with self.assertRaises(FileExistsError):
                import_idea({**idea, "name": "another"}, parent=root)
            self.assertEqual(json.loads((folder / "idea.json").read_bytes()), idea)

    def test_register_validates_a_draft_before_writing_and_protects_existing_entries(self):
        with tempfile.TemporaryDirectory() as dest:
            root = Path(dest)
            catalog = root / "catalog.json"
            existing = json.loads(CATALOG.read_bytes())
            item = next(t for t in existing["templates"] if t["id"] == "sip-counter")
            existing["templates"].remove(item)
            raw = json.dumps(existing, ensure_ascii=False, indent=2).encode("utf-8")
            catalog.write_bytes(raw)
            folder = root / item["id"]
            folder.mkdir()
            path = folder / "template.json"

            def publish():
                return register_draft(item["id"], parent=root, catalog_path=catalog)

            invalid = deepcopy(item)
            invalid["runtime"]["events"]["undo"] = "AddCup"
            path.write_text(json.dumps(invalid), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "sip.undo"):
                publish()
            self.assertEqual(catalog.read_bytes(), raw)
            path.write_text(json.dumps(item), encoding="utf-8")
            self.assertEqual(publish(), feature_index()["sip-counter"])
            self.assertEqual(json.loads(catalog.read_bytes()), json.loads(CATALOG.read_bytes()))
            with self.assertRaisesRegex(ValueError, "already registered"):
                publish()
            with self.assertRaises(ValueError):
                register_draft("../other", parent=root, catalog_path=catalog)

    def test_guide_connects_product_flows_to_project_sources(self):
        html, data = self.read_guide()
        self.assertIn('id="project-flow"', html)
        self.assertIn('data-journey="life"', html)
        self.assertEqual(
            {journey["id"] for journey in data["journeys"]},
            {"conversation", "touch", "tools", "gaze", "shell", "life"},
        )
        self.assertIn("客户端研发中", next(item["status"] for item in data["journeys"] if item["id"] == "life"))
        for journey in data["journeys"]:
            self.assertIn(f'data-journey="{journey["id"]}"', html)
            for _, path in journey["links"]:
                self.assertTrue((ROOT / path.split("#", 1)[0]).is_file(), path)

        route_ids = {route["id"] for route in data["source_routes"]}
        self.assertEqual(route_ids, {"screen", "face", "board", "assets", "voice"})
        for route in data["source_routes"]:
            for field in ("definition", "generator", "runtime", "proof"):
                self.assertTrue((ROOT / route[field]).is_file(), f"Missing {route[field]} from {route['id']}")

    def test_guide_renders_the_target_partition_map_and_budget_from_sources(self):
        html, data = self.read_guide()
        target = json.loads((ROOT / "firmware/releases/esp_vocat_n32r16/target.json").read_bytes())
        self.assertIn('id="hardware-budget"', html)
        self.assertEqual(data["board"]["flash_bytes"], target["flash_bytes"])
        self.assertEqual(data["board"]["psram_bytes"], target["psram_bytes"])
        self.assertEqual(data["board"]["screen"], {"width": 360, "height": 360})
        partition_names = {partition["name"] for partition in data["board"]["partitions"]}
        self.assertEqual(partition_names, {"nvs", "otadata", "phy_init", "ota_0", "assets_prev", "model", "assets"})
        assets = next(item for item in data["board"]["partitions"] if item["name"] == "assets")
        self.assertEqual(assets["offset"], target["assets"]["offset"])
        self.assertEqual(assets["bytes"], target["assets"]["bytes"])

        sample = data["build_sample"]
        self.assertEqual(sample["id"], "build-fe_rs469")
        self.assertTrue((ROOT / sample["source"].split("#", 1)[0]).is_file())
        self.assertEqual(sample["app_bytes"] + sample["app_headroom_bytes"], 6_144_000)

    def test_share_uses_registered_versions_and_public_build_inputs_only(self):
        from scripts.feature_share import compare_share, share_catalog

        html, guide = self.read_guide()
        features = feature_index()
        catalog = share_catalog(features)
        self.assertIn('id="feature-share"', html)
        self.assertEqual(catalog, guide["capability_plan"]["share"])
        self.assertEqual(set(catalog["manifests"]), set(features))
        for key, share in catalog["manifests"].items():
            with self.subTest(feature=key):
                self.assertEqual(share["revision"], features[key]["revision"])
                self.assertEqual(share["screen"], guide["board"]["screen"])
                self.assertEqual(share["assets"], guide["board"]["assets"])
                self.assertEqual(share["app"]["bytes"], next(
                    p["bytes"] for p in guide["board"]["partitions"] if p["name"] == "ota_0"))
                self.assertNotRegex(json.dumps(share), r'pairing|device_id|wifi_profile|storage|nvs|commands|files|request|token')
                for recipe in guide["build_recipes"]:
                    result = compare_share(share, catalog, recipe["id"])
                    self.assertTrue(result["preview"])
                    self.assertEqual(result["compatible"], recipe["id"] in features[key]["build_recipes"])

    def test_shape_matches_the_registered_package_and_local_preview(self):
        from hashlib import sha256
        from protocol.studio_resource_package import extract_package
        from scripts.feature_share import share_catalog

        catalog = share_catalog(feature_index())
        source = load_modules()["expression-workbench"]["sources"]["r8_manifest"]
        self.assertEqual(catalog["shape_report"], source)
        report = json.loads((ROOT / source).read_bytes())
        folder = (ROOT / source).parent
        image = (folder / "assets-8m.bin").read_bytes()
        binary = (folder / "face-motion.dfm").read_bytes()
        assets = catalog["manifests"]["memo"]["assets"]
        package = extract_package(image, assets["bytes"])
        self.assertTrue((ROOT / catalog["shape_preview"]).is_file())
        for key, manifest in catalog["manifests"].items():
            with self.subTest(feature=key):
                shape = manifest["shape"]
                self.assertEqual(manifest["schema"], "deskbot.feature_share/v2")
                self.assertEqual(shape["role_id"], report["role_ids"][0])
                self.assertEqual(shape["source_revision"], report["source_revision"])
                self.assertEqual(shape["format"], "DFM1")
                self.assertEqual(shape["semantics"], 29)
                self.assertEqual(shape["canvas"], manifest["screen"])
                self.assertEqual(shape["master_canvas"], {"width": 480, "height": 480})
                self.assertEqual(shape["required_capabilities"], report["required_capabilities"])
                self.assertEqual(shape["package_bytes"], len(package))
                self.assertEqual(shape["binary_bytes"], len(binary))
                self.assertEqual(shape["binary_sha256"], sha256(binary).hexdigest())
                self.assertEqual(shape["package_sha256"], sha256(package).hexdigest())
                self.assertEqual(shape["image_sha256"], sha256(image).hexdigest())
                self.assertLess(shape["package_bytes"], assets["soft_limit_bytes"])
                self.assertNotIn("device_written", shape)

    def test_shape_drift_in_a_known_feature_identifies_the_mismatched_fields(self):
        from scripts.feature_share import compare_share, share_catalog

        catalog = share_catalog(feature_index())
        original = catalog["manifests"]["sip-counter"]
        result = compare_share(original, catalog, "daily")
        self.assertTrue(result["shape"]["matched"] and result["shape"]["compatible"])
        self.assertFalse(result["compatible"])
        self.assertEqual(result["shape"]["partition_free_bytes"],
                         original["assets"]["bytes"] - original["shape"]["package_bytes"])
        for field, value in (("format", "DFM2"), ("role_id", "other"), ("canvas", {"width": 480}),
                             ("package_bytes", 9000000), ("binary_sha256", "b" * 64),
                             ("image_sha256", "c" * 64), ("package_sha256", "d" * 64),
                             ("required_capabilities", []), ("build_recipes", ["daily"])):
            with self.subTest(field=field):
                edited = deepcopy(original)
                edited["shape"][field] = value
                result = compare_share(edited, catalog, "offline-ci")
                self.assertEqual(result["differences"], ["shape"])
                self.assertEqual(result["shape"]["differences"], [field])
                self.assertFalse(result["compatible"] or result["preview"] or result["shape"]["matched"])
        extra = {**original, "shape": {**original["shape"], "commands": ["external"]}}
        self.assertEqual(compare_share(extra, catalog)["shape"]["differences"], ["fields"])
        invalid = {**original, "shape": None}
        self.assertFalse(compare_share(invalid, catalog)["preview"])
        self.assertFalse(compare_share({**original, "screen": {}}, catalog)["shape"]["compatible"])

    def test_feature_only_v1_is_independent_of_shape_and_v2_requires_it(self):
        from unittest.mock import patch
        from scripts.feature_share import compare_share, share_catalog

        index = feature_index()
        catalog = share_catalog(index)
        with patch("scripts.feature_share.shape_reference", side_effect=AssertionError("unexpected asset read")):
            tools = share_catalog(index, include_shape=False)
        plain = tools["manifests"]["memo"]
        self.assertEqual(plain["schema"], "deskbot.feature_share/v1")
        self.assertNotIn("shape", plain)
        for receiver in (catalog, tools):
            received = compare_share(plain, receiver, "daily")
            self.assertTrue(received["preview"] and received["compatible"])
            self.assertNotIn("shape", received)
        combined = catalog["manifests"]["memo"]
        for invalid in ({**combined, "schema": plain["schema"]}, {**plain, "schema": combined["schema"]}):
            with self.assertRaises(ValueError):
                compare_share(invalid, catalog)
        with self.assertRaises(ValueError):
            compare_share(combined, tools)

    def test_share_rejects_drift_and_does_not_resolve_unknown_content(self):
        from scripts.feature_share import compare_share, share_catalog

        catalog = share_catalog(feature_index())
        share = catalog["manifests"]["sip-counter"]
        for field, value in (
                ("module", "device-memo"), ("revision", "stale"), ("capabilities", ["screen"]),
                ("target", {**share["target"], "chip": "esp32c6"}), ("screen", {"width": 480, "height": 480}),
                ("flash_bytes", 16 * 1024**2), ("psram_bytes", 8 * 1024**2),
                ("assets", {**share["assets"], "offset": 0}), ("app", {**share["app"], "minimum_headroom_bytes": 0}),
                ("partition_table_sha256", "other"), ("recipes", {})):
            with self.subTest(field=field):
                result = compare_share({**share, field: value}, catalog, "offline-ci")
                self.assertEqual(result["differences"], [field])
                self.assertFalse(result["compatible"] or result["preview"])
        edited = deepcopy(share)
        edited["recipes"]["offline-ci"]["features"]["sample_pages"] = 1
        self.assertFalse(compare_share(edited, catalog)["preview"])
        for bad in (None, [], {}, {**share, "feature": "missing"}, {**share, "schema": "other"},
                    {**share, "commands": {"check": "foreign"}}, {**share, "storage": {"cups": 9}}):
            with self.assertRaises(ValueError):
                compare_share(bad, catalog)

    def test_share_cli_receiving_recipe_and_invalid_input(self):
        def cli(*args, expected=0):
            run = subprocess.run([sys.executable, "-B", "scripts/dev-feature.py", *args, "--json"],
                                 cwd=ROOT, capture_output=True, timeout=15)
            self.assertEqual(run.returncode, expected, run.stderr)
            return json.loads(run.stdout)

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "收到的清单.json"
            share = cli("sip-counter", "share")
            path.write_text(json.dumps(share, sort_keys=True), encoding="utf-8-sig")
            before = path.read_bytes()
            self.assertTrue(cli("--validate-share", path, "--recipe", "offline-ci")["compatible"])
            daily = cli("--validate-share", path, "--recipe", "daily", expected=1)
            self.assertTrue(daily["preview"])
            self.assertFalse(daily["compatible"])
            self.assertEqual(daily["recipes"], ["offline-ci"])
            self.assertEqual(path.read_bytes(), before)
            plain = cli("sip-counter", "share", "--feature-only")
            path.write_text(json.dumps(plain), encoding="utf-8")
            self.assertNotIn("shape", cli("--validate-share", path, "--recipe", "offline-ci"))
            drifted = {**share, "shape": {**share["shape"], "binary_sha256": "e" * 64}}
            path.write_text(json.dumps(drifted), encoding="utf-8")
            result = cli("--validate-share", path, expected=1)
            self.assertEqual(result["shape"]["differences"], ["binary_sha256"])
            self.assertFalse(result["preview"])
            changed = {**share, "revision": "a" * 64, "capabilities": ["screen", "voice", "new-sensor"]}
            path.write_text(json.dumps(changed), encoding="utf-8")
            drift = cli("--validate-share", path, expected=1)
            self.assertEqual(drift["received_revision"], changed["revision"])
            self.assertEqual(drift["revision"], share["revision"])
            self.assertEqual(drift["capability_delta"], {
                "only_in_share": ["voice", "new-sensor"], "only_local": ["cup-count"]})
            self.assertFalse(drift["preview"] or drift["compatible"])
            path.write_text("{", encoding="utf-8")
            self.assertFalse(cli("--validate-share", path, expected=2)["preview"])

    def test_guide_lists_actual_ci_jobs_and_evidence_boundaries(self):
        html, data = self.read_guide()
        self.assertIn('id="quality-and-proof"', html)
        workflow = (ROOT / ".github/workflows/host-checks.yml").read_text(encoding="utf-8")
        self.assertEqual(
            [name for job in data["ci_jobs"] for name in job["steps"]],
            re.findall(r"^      - name: (.+)$", workflow, re.MULTILINE),
        )
        self.assertIn("runtime", data["rules"])
        self.assertIn("source", data["rules"])
        self.assertIn("continuous", data["rules"])

    def test_task_preview_uses_the_registered_module_scenario(self):
        html, data = self.read_guide()
        memo = next(module for module in data["modules"] if module["id"] == "device-memo")
        guide = data["task_guide"]
        self.assertEqual(guide["scenario"], memo["scenarios"]["memo-capacity"])
        self.assertEqual(guide["browser_check"], memo["browser_check"])
        self.assertIn("python scripts/dev-task.py start device-memo", guide["start_command"])
        self.assertIn('id="task-demo"', html)
        self.assertIn('id="task-manifest-link"', html)

    def test_build_example_picks_source_error_over_cascade(self):
        _, data = self.read_guide()
        example = data["build"]
        summary = example["diagnostic"]
        self.assertEqual(summary["category"], "compiler")
        self.assertLess(len(summary["lines"]), len(example["log"]))
        self.assertIn("audio_analysis.cc:124:9: error:", example["log"][summary["line"] - 1])
        dependency = example["dependency"]
        self.assertEqual(dependency["diagnostic"]["category"], "dependency")
        self.assertEqual(dependency["source"], "tests/requirements-firmware-build.txt")
        pins = (ROOT / dependency["source"]).read_text(encoding="utf-8").splitlines()
        self.assertIn("esptool==" + dependency["pin"], pins)
        self.assertIn(dependency["pin"], dependency["action"])
        verification = example["verification"]
        self.assertEqual(verification["diagnostic"]["category"], "verification")
        self.assertTrue((ROOT / verification["source"]).is_file())
        reference = json.loads((ROOT / verification["reference"]).read_bytes())
        boot = reference["artifacts"]["bootloader/bootloader.bin"]
        self.assertIn(boot["sha256"], "\n".join(verification["log"]))
        self.assertIn(format(boot["bytes"], ","), verification["action"])

    def test_build_recipe_preview_reads_the_shared_catalog(self):
        html, data = self.read_guide()
        catalog = json.loads((ROOT / "contracts/build-recipes.v1.json").read_bytes())
        self.assertEqual(data["build_recipes"], catalog["recipes"])
        self.assertIn('id="build-recipes"', html)
        self.assertIn("firmware-build", {job["id"] for job in data["ci_jobs"]})

    def test_shared_button_preview_uses_compiled_layout(self):
        from firmware.body.scripts.display_menu_layout import load_layout
        from firmware.body.scripts.tool_scenes import compile_scenes

        _, guide = self.read_guide()
        scenes = compile_scenes(load_layout())
        contract = guide["scene_contract"]
        self.assertEqual(contract["scenes"], scenes)
        preview = guide["shared_button_guide"]
        self.assertEqual(preview["buttons"], {name: scenes["memo"][name] for name in ("cancel", "remove")})
        component = scenes["memo"]["cancel"]["component"]
        self.assertIn("memo.cancel", contract["components"][component]["uses"])
        self.assertEqual(preview["usage_count"], sum(
            item["component"] == component for scene in scenes.values() for item in scene.values()
        ))
        for _, path in preview["links"]:
            self.assertTrue((ROOT / path).is_file(), path)

    def test_interaction_trace_preview_uses_registered_paths_and_the_log_replay(self):
        from scripts.interaction_trace import guide_examples

        html, guide = self.read_guide()
        self.assertIn('id="interaction-trace"', html)
        self.assertEqual(guide["interaction_trace"], guide_examples())
        reports = {row["id"]: row["report"] for row in guide["interaction_trace"]["examples"]}
        self.assertEqual(reports["touch-waiting"]["first_missing_step"], "listening")
        self.assertEqual(reports["gaze-fallback"]["first_missing_step"], "eye_frame")
        self.assertEqual(reports["gaze-turn"]["first_missing_step"], "physical_observation")
