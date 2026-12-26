"""Build standalone or shared-worker Wi-Fi Apps on the accepted display/touch baseline."""
import argparse
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from firmware.body.scripts import display_menu_layout
from protocol import body_credentials
from protocol.storage_upper_migration_transaction import operation_lock
spec = importlib.util.spec_from_file_location("wifi_touch_build", ROOT / "scripts/build-head-touch-wifi.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
H, runtime = base.H, base.runtime
BOARD = base.BOARD
EDITION = "E3f-9d.5-expression-wifi"


@operation_lock(base.PROJECT.parent)
def build(profile, touch_profile=None, network_settings=False, role_assets=False, layered_face=False,
          alarm_management=False, frame_timing=None, wide_emote_strips=None, emote_pipeline=None,
          frame_deadline=False, display_lab=False, lcd_short_dma=False, face_raster=False):
    if frame_timing is wide_emote_strips is emote_pipeline is None:
        frame_timing = wide_emote_strips = emote_pipeline = layered_face
    else:
        frame_timing, wide_emote_strips, emote_pipeline = map(
            bool, (frame_timing, wide_emote_strips, emote_pipeline))
    strip_rows = 60 if emote_pipeline else 32 if wide_emote_strips else 16
    if layered_face and not role_assets:
        raise ValueError("layered_face_requires_current_role_baseline")
    if frame_timing and not layered_face:
        raise ValueError("frame_timing_requires_layered_face")
    if wide_emote_strips and not frame_timing:
        raise ValueError("wide_emote_strips_require_frame_timing")
    if emote_pipeline and not wide_emote_strips:
        raise ValueError("emote_pipeline_requires_psram_strips")
    if frame_deadline and not emote_pipeline:
        raise ValueError("frame_deadline_requires_emote_pipeline")
    if face_raster and not layered_face:
        raise ValueError("face_raster_requires_layered_face")
    if display_lab and not network_settings:
        raise ValueError("display_lab_requires_network_settings_build")
    configuration = profile / "receiver.json"
    settings = json.loads(configuration.read_bytes())
    if settings["schema"] != "deskbot.expression-wifi-config.v1" or settings["firmware_sha256"] is not None:
        raise ValueError("requires a fresh expression profile")
    if network_settings and touch_profile is None:
        raise ValueError("network_settings_requires_shared_worker")
    touch_settings = None
    if touch_profile is not None:
        touch_settings = json.loads((touch_profile / "receiver.json").read_bytes())
        if (touch_settings["schema"] != "deskbot.head-touch-wifi-config.v1"
                or touch_settings["firmware_sha256"] is not None
                or any(settings[k] != touch_settings[k] for k in ("host", "device_id", "lab"))
                or settings["port"] == touch_settings["port"]
                or (profile / settings["token_file"]).read_bytes() == (touch_profile / touch_settings["token_file"]).read_bytes()):
            raise ValueError("requires two independent fresh profiles for the same device and network")
    work = profile / "build"
    work.mkdir(exist_ok=True)
    retained_raw = base.RETAINED.read_bytes()
    accepted_raw = (base.BASE / "firmware-build-report.json").read_bytes()
    manifest = dict(json.loads(retained_raw)["source_sha256"])
    accepted = json.loads(accepted_raw)
    touch_path = BOARD / "touch_sensor.cc"
    manifest[touch_path.as_posix()] = accepted["touch_source_sha256"]
    H.verify_frozen_sources(base.PROJECT, manifest)
    locked = H.load_locked_dependencies(base.PROJECT)
    base.threshold.parent.parent.validate_components(base.PROJECT, locked)
    H.verify_project_file_inventory(base.PROJECT, manifest, locked)
    for name in H.ARTIFACTS:
        if H.file_record(base.BASE / "on" / name) != accepted["artifacts"][name]:
            raise ValueError("retained artifact changed: " + name)
    env, _, _ = runtime.environment()
    scratch = work / "scratch"
    scratch.mkdir(exist_ok=True)
    env.update(TMP=str(scratch), TEMP=str(scratch))
    tools = {name: shutil.which(name + ".exe", path=env["PATH"])
             for name in ("ninja", "xtensa-esp32s3-elf-size", "xtensa-esp32s3-elf-nm")}
    if not all(tools.values()):
        raise ValueError("use the pinned ESP-IDF runtime")
    names = ("studio_device_link.cc", "studio_role_activation.cc", "studio_expression_adapter.cc")
    if touch_settings is not None:
        names += ("touch_sensor.cc",)
    if network_settings:
        names += ("studio_usb_diagnostic.cc",)
    originals = {BOARD / name: (base.PROJECT / BOARD / name).read_bytes() for name in names}
    patches = {}
    for path, raw in originals.items():
        if path.name == "studio_usb_diagnostic.cc":
            newline = b'\r\n' if b'\r\n' in raw else b'\n'
            anchor = b'#if CONFIG_DESKBOT_STUDIO_CATALOG_ENABLE' + newline + b'    endpoint.SetCatalogProvider'
            patches[path] = base.inject(raw, anchor,
                b'    endpoint.SetNetworkProvider(deskbot_body_network::Handle);' + newline
                + b'    endpoint.SetCredentialsProvider(deskbot_body_credentials::Handle);' + newline + anchor)
            continue
        if path.name == "touch_sensor.cc":
            raw = base.inject(raw, b'#include "touch_sensor.h"', b'#include "touch_sensor.h"\n#include "head_touch_wifi.h"')
            raw = base.inject(raw, b'            ESP_LOGI(TAG, "Triple PRESS_DOWN detected!");',
                b'            ESP_LOGI(TAG, "Triple PRESS_DOWN detected!");\n'
                b'            deskbot_head_touch_wifi::Observe(static_cast<uint64_t>(now_ms));')
            patches[path] = raw
            continue
        include = b'#include "' + path.name.replace(".cc", ".h").encode() + b'"'
        raw = base.inject(raw, include, include + b'\n#include "wifi_expression.h"')
        if path.name == "studio_device_link.cc":
            module = "wifi_expression" if touch_settings is None else "wifi_body_runtime"
            raw = base.inject(raw, b'#include "wifi_expression.h"',
                b'#include "wifi_expression.h"\n#include "' + module.encode() + b'.inc"')
            start = "deskbot_wifi_expression" if touch_settings is None else "deskbot_body_wifi"
            raw = base.inject(raw, b'    ToHex(app->app_elf_sha256, 32, app_hash);',
                b'    ToHex(app->app_elf_sha256, 32, app_hash);\n    ' + start.encode() + b'::Start(device_hex, boot_hex, app_hash);')
        elif path.name == "studio_role_activation.cc":
            raw = base.inject(raw, b'void Observe(void* handle) {\n    const auto device = deskbot_role::Describe(static_cast<emote_handle_t>(handle));',
                b'void Observe(void* handle) {\n    const auto device = deskbot_role::Describe(static_cast<emote_handle_t>(handle));\n    deskbot_wifi_expression::Observe(device);')
        else:
            raw = base.inject(raw, b'void SynchronizeSession(const SessionView& view, uint64_t) {',
                b'void SynchronizeSession(const SessionView& view, uint64_t) {\n    deskbot_wifi_expression::UsbLease(view.active, view.lease_deadline);')
            raw = base.inject(raw, b'void DisconnectSession() {',
                b'void DisconnectSession() {\n    deskbot_wifi_expression::UsbLease(false, 0);')
        patches[path] = raw
    for name in ("wifi_expression.h", "wifi_expression.inc"):
        patches[BOARD / name] = (ROOT / "firmware/body" / BOARD / name).read_bytes()
    local_header = BOARD / "wifi_expression.local.h"
    patches[local_header] = (profile / local_header.name).read_bytes()
    if touch_settings is not None:
        for name in ("head_touch_wifi.h", "head_touch_wifi.inc", "wifi_body_runtime.h", "wifi_body_runtime.inc"):
            patches[BOARD / name] = (ROOT / "firmware/body" / BOARD / name).read_bytes()
        patches[BOARD / "head_touch_wifi.local.h"] = (touch_profile / "head_touch_wifi.local.h").read_bytes()
    if network_settings:
        session_path = BOARD / "studio_usb_session.h"
        originals[session_path] = (base.PROJECT / session_path).read_bytes()
        for name in ("body_network_config.h", "body_network_config.inc", "body_network_credentials.h",
                     "body_network_credentials.inc", "studio_usb_session.h"):
            patches[BOARD / name] = (ROOT / "firmware/body" / BOARD / name).read_bytes()
        def credentials(folder, details):
            return tuple((folder / details[field]).read_text(encoding='ascii').strip()
                         for field in ('token_file', 'cert_file'))

        touch_token, touch_cert = credentials(touch_profile, touch_settings)
        expression_token, expression_cert = credentials(profile, settings)
        for prefix, header, token, cert in (
            ('kTouch', patches[BOARD / "head_touch_wifi.local.h"], touch_token, touch_cert),
            ('kExpression', patches[local_header], expression_token, expression_cert),
        ):
            header = header.decode('ascii').replace('\r\n', '\n')
            if f'{prefix}Authorization[] = "Bearer {token}";' not in header or f'R"CERT({cert}\n)CERT"' not in header:
                raise ValueError('embedded_body_credentials_mismatch')
        pair = body_credentials.encode_bundle(touch_token, expression_token, touch_cert, expression_cert)
        builtin = body_credentials.bundle_id(pair)
        patches[BOARD / "body_network_defaults.local.h"] = (
            '#pragma once\n#include <cstdint>\n'
            f'inline constexpr char kBodyNetworkHost[]="{settings["host"]}";\n'
            f'inline constexpr uint16_t kBodyTouchPort={touch_settings["port"]};\n'
            f'inline constexpr uint16_t kBodyExpressionPort={settings["port"]};\n'
            f'inline constexpr char kBodyBuiltinCredentials[]="{builtin}";\n').encode("ascii")
    base_manifest = dict(manifest)
    # The daily build overlays a frozen project. Generate the same header here
    # so the donor CMake and its effective configuration can be reused.
    for path in (BOARD / "ui_bridge.h", BOARD / "ui_bridge.cc", BOARD / "customer_ui/alarm_muyu.cc"):
        originals[path] = (base.PROJECT / path).read_bytes()
        patches[path] = (ROOT / "firmware/body" / path).read_bytes()
    menu_scene = display_menu_layout.LAYOUT.read_bytes()
    menu_header = display_menu_layout.header_text(display_menu_layout.parse_layout(menu_scene)).encode("ascii")
    patches[BOARD / display_menu_layout.HEADER] = menu_header
    if display_lab:
        for name in ("studio_display_lab.h", "studio_display_lab_input.inc"):
            path = BOARD / name
            patches[path] = (ROOT / "firmware/body" / path).read_bytes()
        for name in ("ui_bridge.cc", "studio_usb_diagnostic.cc"):
            path = BOARD / name
            patches[path] = b'#define DESKBOT_DISPLAY_LAB_ENABLE 1\n#line 1\n' + patches[path]
    if alarm_management:
        # Stage only the alarm module over the same frozen daily baseline.
        for name in ('dev_tools.cc','customer_ui/alarm_api.h','customer_ui/alarm_manager.cc',
                'customer_ui/alarm_sleep_24h.cc','customer_ui/alarm_sleep_24h.h',
                'customer_ui/alarm_pomodoro.cc','customer_ui/alarm_pomodoro.h',
                'customer_ui/alarm_end.cc','customer_ui/alarm_end.h','customer_ui/alarm_state.h',
                'customer_ui/clock_face.cc','customer_ui/clock_face.h','customer_ui/clock_state.h',
                'customer_ui/clock_digits.c'):
            path=BOARD/name
            if (base.PROJECT/path).exists():originals[path]=(base.PROJECT/path).read_bytes()
            patches[path]=(ROOT/'firmware/body'/path).read_bytes()
    if role_assets:
        if not network_settings:
            raise ValueError("role_assets_require_current_network_baseline")
        assets = Path("main/assets.cc")
        originals[assets] = (base.PROJECT / assets).read_bytes()
        patches[assets] = base.inject(originals[assets],
            b'const auto blocked = deskbot_role::OwnerBlockers(deskbot_studio_runtime::Read());',
            b'const auto owners = deskbot_role::ReadOwners(deskbot_studio_runtime::Read());')
        patches[assets] = base.inject(patches[assets], b'}, blocked);', b'}, owners);')
        display = Path("main/display/emote_display.cc")
        originals[display] = (base.PROJECT / display).read_bytes()
        patches[display] = base.inject(originals[display],
            b'deskbot_role::OwnerBlockers(deskbot_studio_runtime::Read())',
            b'deskbot_role::ReadOwners(deskbot_studio_runtime::Read())')
        for name in ("studio_role_graph.h", "studio_role_graph.cc", "studio_role_json.h", "studio_role_player.cc",
                     "studio_role_player.h", "studio_asset_layout_manifest.cc", "studio_expression_control.h",
                     "studio_display_readiness.h"):
            path = BOARD / name
            if (base.PROJECT / path).exists():
                originals[path] = (base.PROJECT / path).read_bytes()
            patches[path] = (ROOT / "firmware/body" / path).read_bytes()
    if layered_face:
        from protocol.layered_gfx_patch import patch as patch_gfx
        from protocol.base_insert_expression import patch as patch_base_insert
        gfx = Path("managed_components/espressif2022__esp_emote_gfx/src/widget/gfx_anim.c")
        originals[gfx] = (base.PROJECT / gfx).read_bytes()
        patches[gfx] = patch_gfx(originals[gfx])
        surface = Path("managed_components/espressif2022__esp_emote_gfx/include/widget/gfx_anim_surface.h")
        patches[surface] = (ROOT / "firmware/body" / BOARD / "studio_layered_gfx.h").read_bytes()
        patches[surface.with_name("listen_overlay_rgb565.h")] = (ROOT / "firmware/body" / BOARD / "listen_overlay_rgb565.h").read_bytes()
        for name in ("studio_role_player.h", "studio_layered_face.h", "studio_layered_face.inc", "studio_layered_runtime.inc", "studio_layered_gfx.h"):
            path = BOARD / name
            if (base.PROJECT/path).exists(): originals[path] = (base.PROJECT/path).read_bytes()
            patches[path] = (ROOT / "firmware/body" / path).read_bytes()
        player = BOARD / "studio_role_player.cc"
        patches[player] = b'#define DESKBOT_LAYERED_FACE 1\n#line 1\n' + patches[player]
        if face_raster:
            raster = BOARD / "studio_face_raster.inc"
            patches[raster] = (ROOT / "firmware/body" / raster).read_bytes()
            patches[player] = b'#define DESKBOT_FACE_RASTER 1\n' + patches[player]
        for name in ("emote_display.cc", "emote_display.h"):
            path = Path("main/display") / name
            originals[path] = (base.PROJECT/path).read_bytes()
            patches[path] = (ROOT / "firmware/body" / path).read_bytes()
        # The official base heartbeat previously used an EAF-only dialog call.
        # Route that single reconnect event through the mounted layered player.
        base_control = BOARD / "base_control.cc"
        originals[base_control] = (base.PROJECT / base_control).read_bytes()
        patches[base_control] = patch_base_insert(originals[base_control])
        adapter = BOARD / "studio_expression_adapter.cc"
        patches[adapter] = base.inject(patches[adapter], b'display->SetEmotion(semantic);', b'display->ReplayEmotion(semantic);')
    if frame_timing:
        from protocol.frame_timing_patch import patch_gfx_core, patch_lcd_bridge

        gfx_root = Path("managed_components/espressif2022__esp_emote_gfx")
        gfx_core = gfx_root / "src/core/gfx_core.c"
        lcd_bridge = Path("managed_components/espressif__esp_lvgl_adapter/src/display/bridge/v9/lvgl_bridge_v9.c")
        originals[gfx_core] = (base.PROJECT / gfx_core).read_bytes()
        patches[gfx_core] = patch_gfx_core(originals[gfx_core])
        originals[lcd_bridge] = (base.PROJECT / lcd_bridge).read_bytes()
        patches[lcd_bridge] = patch_lcd_bridge(
            originals[lcd_bridge],
            trace_header="../../../../../espressif2022__esp_emote_gfx/include/widget/deskbot_frame_timing.h")
        header = (ROOT / "firmware/body" / BOARD / "studio_frame_timing.h").read_bytes()
        patches[gfx_root / "include/widget/deskbot_frame_timing.h"] = header
        patches[gfx_root / "include/widget/deskbot_frame_timing.inc"] = (
            ROOT / "firmware/body" / BOARD / "studio_frame_timing.inc").read_bytes()
        patches[BOARD / "studio_frame_timing.h"] = header
        display = Path("main/display/emote_display.cc")
        if wide_emote_strips:
            patches[display] = base.inject(
                patches[display], b'            .buff_dma = false,',
                b'            .buff_dma = false,\n            .buff_spiram = true,')
            patches[display] = base.inject(patches[display], b'width * 16)', f'width * {strip_rows})'.encode('ascii'))
        for path in (player, display):
            patches[path] = b'#define DESKBOT_FRAME_TIMING 1\n#line 1\n' + patches[path]
        if emote_pipeline:
            from protocol.frame_timing_patch import patch_pipeline_core, patch_pipeline_render

            render = gfx_root / "src/core/gfx_render.c"
            originals[render] = (base.PROJECT / render).read_bytes()
            patches[render] = patch_pipeline_render(originals[render])
            patches[gfx_core] = patch_pipeline_core(patches[gfx_core])
            if frame_deadline:
                from protocol.frame_timing_patch import patch_frame_deadline
                patches[gfx_core] = patch_frame_deadline(patches[gfx_core])
            patches[gfx_root / "include/widget/deskbot_emote_pipeline.inc"] = (
                ROOT / "firmware/body" / BOARD / "studio_emote_pipeline.inc").read_bytes()
    if lcd_short_dma:
        from protocol import lcd_spi_short_dma

        cmake = Path("CMakeLists.txt")
        originals[cmake] = (base.PROJECT / cmake).read_bytes()
        patches[cmake] = lcd_spi_short_dma.project_cmake(originals[cmake])
        patches[lcd_spi_short_dma.GENERATED] = lcd_spi_short_dma.driver(
            (Path(env["IDF_PATH"]) / lcd_spi_short_dma.SDK_SOURCE).read_bytes())
    ninja = [tools["ninja"], "-j", "8", "-C", str(base.CACHE)]
    staged = []
    for path in patches:
        if path not in originals and (base.PROJECT / path).exists():
            raise ValueError("candidate source already exists: " + str(path))
    try:
        for path, data in patches.items():
            (base.PROJECT / path).write_bytes(data)
            staged.append(path); manifest[path.as_posix()] = H.sha256(data)
        guard_spec = importlib.util.spec_from_file_location(
            "printf_portability_guard", ROOT / "tools/audit-printf-portability.py")
        guard = importlib.util.module_from_spec(guard_spec)
        guard_spec.loader.exec_module(guard)
        for path in patches:
            if path.name.endswith(".local.h"):
                continue
            source = base.PROJECT / path
            # Frozen donor diagnostics may already contain wide formats. Only
            # newly introduced literals block an incremental candidate.
            before = guard.detect(originals.get(path, b'').decode('utf-8'), str(source))
            after = guard.detect(source.read_text(encoding="utf-8"), str(source))
            if guard.classify(before, after, True)['status'] != 'pass':
                raise ValueError("new wide-integer printf format in nano-libc target")
        H.verify_frozen_sources(base.PROJECT, manifest)
        H.verify_project_file_inventory(base.PROJECT, manifest, locked)
        if lcd_short_dma:
            # Refresh CMake's source list before fixing the generated link path.
            run_ninja([*ninja, "build.ninja"], env, work / "configure.log")
        runtime.HELPER.HELPER.quote_image_effects_link_path(base.CACHE, base.PROJECT)
        run_ninja(ninja, env, work / "build.log")
        base.threshold.parent.parent.stable.validate_log(work / "build.log", "build")
        H.verify_frozen_sources(base.PROJECT, manifest)
        artifacts = {name: H.file_record(base.CACHE / name) for name in H.ARTIFACTS}
        protected = {name: artifacts[name] == accepted["artifacts"][name] for name in H.PROTECTED}
        if not all(protected.values()):
            raise ValueError("protected outputs changed")
        effective = json.loads((base.CACHE / "config/sdkconfig.json").read_bytes())
        if effective != json.loads((base.BASE / "on/config/sdkconfig.json").read_bytes()):
            raise ValueError("effective configuration changed")
        if effective["ESPTOOLPY_FLASHSIZE"] != "32MB" or not effective["SPIRAM_MODE_OCT"]:
            raise ValueError("N32R16 effective configuration required")
        size_tool, nm = tools["xtensa-esp32s3-elf-size"], tools["xtensa-esp32s3-elf-nm"]
        elf_path, app_path = base.CACHE / "xiaozhi.elf", base.CACHE / "xiaozhi.bin"
        elf = H.validate_app_elf(app_path.read_bytes(), elf_path.read_bytes())
        symbols = subprocess.check_output([nm, "-C", str(elf_path)], env=env, text=True)
        expected = ["deskbot_wifi_expression::Observe", "deskbot_wifi_expression::UsbLease",
            "esp_http_client_perform", "deskbot_role::Request", "Application::WakeWordInvoke"]
        if touch_settings is None:
            expected += ["deskbot_wifi_expression::Start"]
        else:
            expected += ["deskbot_body_wifi::Start", "deskbot_body_wifi::(anonymous namespace)::Run",
                         "deskbot_head_touch_wifi::Observe", "deskbot_head_touch_wifi::Poll"]
            # Poll is a thin wrapper and can be inlined. The actual exchange
            # implementation must still be present in the shared task image.
            if not any(name in symbols for name in ("deskbot_wifi_expression::Poll(",
                    "deskbot_wifi_expression::(anonymous namespace)::PollOnce(")):
                raise ValueError("compiled expression exchange missing")
            if any(name in symbols for name in ("deskbot_head_touch_wifi::(anonymous namespace)::Run(",
                                                "deskbot_wifi_expression::(anonymous namespace)::Run(")):
                raise ValueError("standalone worker linked into shared-worker candidate")
        if not all(name in symbols for name in expected):
            raise ValueError("expected compiled features missing")
        if network_settings and not all(name in symbols for name in ("deskbot_body_network::Handle",
                "deskbot_body_network::Initialize", "deskbot_body_credentials::Handle", "nvs_set_blob",
                "nvs_get_blob", "nvs_commit")):
            raise ValueError("compiled network settings or credential renewal missing")
        if alarm_management and not all(name in symbols for name in ('alarm_cancel','alarm_sleep_24h_list','alarm_get_pomodoro_state')):
            raise ValueError('compiled_alarm_management_missing')
        if frame_timing:
            expected_timing = ("pose", "compose", "lcd", "tile", "set_mode")
            if not all(f"deskbot_frame_timing_{name}" in symbols for name in expected_timing):
                raise ValueError("compiled_frame_timing_missing")
        if emote_pipeline and "deskbot_flush_worker" not in symbols:
            raise ValueError("compiled_emote_pipeline_missing")
        internal = H.static_data_bytes(elf_path, size_tool, env)
        before = H.static_data_bytes(base.BASE / "on/xiaozhi.elf", size_tool, env)
        shutil.copy2(app_path, work / "xiaozhi.bin"); shutil.copy2(elf_path, work / "xiaozhi.elf")
    finally:
        build_error = sys.exc_info()[1]
        try:
            for path in reversed(staged):
                file = base.PROJECT / path
                if file.read_bytes() != patches[path]:
                    raise ValueError("staged source changed during build: " + str(path))
                if path in originals:
                    file.write_bytes(originals[path])
                else:
                    file.unlink()
            if lcd_short_dma and cmake in staged:
                run_ninja([*ninja, "build.ninja"], env, work / "restore-configure.log")
                runtime.HELPER.HELPER.quote_image_effects_link_path(base.CACHE, base.PROJECT)
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            if build_error is None:
                raise
            # Keep the first build error and the separate restoration log.
            build_error.add_note(f"Build workspace restoration failed: {error}")
    H.verify_frozen_sources(base.PROJECT, base_manifest)
    settings["firmware_sha256"] = elf
    temporary = configuration.with_suffix(".new")
    temporary.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8"); temporary.replace(configuration)
    if touch_settings is not None:
        touch_settings["firmware_sha256"] = elf
        temporary = touch_profile / "receiver.new"
        temporary.write_text(json.dumps(touch_settings, indent=2) + "\n", encoding="utf-8")
        temporary.replace(touch_profile / "receiver.json")
    report = dict(edition="E3f-9d.7-network-settings" if network_settings else
        EDITION if touch_settings is None else "E3f-9d.6-body-wifi",
        baseline=accepted["edition"], lab=settings["lab"], app_elf_sha256=elf,
        app=artifacts["xiaozhi.bin"], protected_equal=protected, effective_config_equal=True,
        flash="32MB", psram_mode="octal", internal_static_delta_bytes=internal-before, worker_stack_bytes=6144,
        network_workers=1, features=["wifi_expression"] + (["wifi_head_touch"] if touch_settings is not None else []),
        network_settings=network_settings, credential_renewal=network_settings,
        nvs_namespace="deskbot_net" if network_settings else None,
        role_assets="airboat-face-layered-v1" if layered_face else "airboat-face-v1" if role_assets else None,
        layered_face=layered_face,
        alarm_management=alarm_management,
        display_menu_layout_sha256=H.sha256(menu_header),
        display_menu_scene_sha256=H.sha256(menu_scene),
        display_lab=display_lab,
        frame_timing=frame_timing,
        emote_strip_rows=strip_rows,
        face_background_curve='rgb-eased' if layered_face else None,
        emote_pipeline=emote_pipeline,
        frame_deadline=frame_deadline,
        lcd_short_dma=lcd_short_dma,
        face_raster=face_raster,
        baseline_source_report_sha256=H.sha256(retained_raw),
        baseline_build_report_sha256=H.sha256(accepted_raw),
        device_written=False, physical_expression_verified=False, rollback_app=accepted["artifacts"]["xiaozhi.bin"],
        source_sha256={p.as_posix(): H.sha256(raw) for p, raw in patches.items() if not p.name.endswith(".local.h")})
    (work / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report), flush=True)


def run_ninja(command, env, log):
    with log.open("wb") as output:
        subprocess.run(command, cwd=base.PROJECT, env=env, stdout=output, stderr=subprocess.STDOUT, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--touch-profile", type=Path)
    parser.add_argument("--network-settings", action="store_true")
    parser.add_argument("--role-assets", action="store_true")
    parser.add_argument("--layered-face", action="store_true")
    parser.add_argument("--alarm-management", action="store_true")
    parser.add_argument("--frame-timing", action="store_true", default=None)
    parser.add_argument("--wide-emote-strips", action="store_true", default=None)
    parser.add_argument("--emote-pipeline", action="store_true", default=None)
    parser.add_argument("--frame-deadline", action="store_true")
    parser.add_argument("--display-lab", action="store_true")
    parser.add_argument("--lcd-short-dma", action="store_true")
    parser.add_argument("--face-raster", action="store_true")
    args = parser.parse_args()
    try:
        build(args.profile.resolve(), args.touch_profile.resolve() if args.touch_profile else None, args.network_settings,
              args.role_assets, args.layered_face, args.alarm_management, args.frame_timing,
              args.wide_emote_strips, args.emote_pipeline, args.frame_deadline, args.display_lab,
              args.lcd_short_dma, args.face_raster)
    except subprocess.CalledProcessError as error:
        print(f"Ninja failed ({error.returncode}). Logs are in {args.profile / 'build'}.", file=sys.stderr)
        for note in getattr(error, "__notes__", ()):
            print(note, file=sys.stderr)
        return error.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
