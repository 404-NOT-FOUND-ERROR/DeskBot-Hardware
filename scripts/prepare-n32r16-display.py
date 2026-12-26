"""Generate the reviewed DeskBot N32R16 display sources during CMake configuration."""

import argparse
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from protocol import frame_timing_patch as timing, gfx_role_timer, layered_gfx_patch, lcd_spi_short_dma
from protocol import lvgl_psram_heap, udp_receive_stack
from scripts.e3c3b_display_dma import DRIVER, patch_driver


def prepare(project: Path, idf: Path, output: Path, *, frame_deadline: bool = False,
            reserve_color_dma: bool = False) -> None:
    shared = runpy.run_path(str(ROOT / "scripts/build-expression-e1-26-body.py"))
    import yaml

    # Verify registry files before deriving replacements. Components remain
    # reusable by CMake and by the manager's standard verification flow.
    locked = yaml.safe_load((ROOT / "firmware/body/dependencies.lock").read_bytes())
    staged = yaml.safe_load((project / "dependencies.lock").read_bytes())
    if shared["normalized_lock"](staged) != shared["normalized_lock"](locked):
        raise ValueError("ESP-IDF changed the locked dependencies")
    shared["validate_components"](project, locked)

    managed = project / "managed_components"
    gfx = managed / "espressif2022__esp_emote_gfx/src"
    board = project / "main/boards/esp_vocat"
    anim = gfx / "widget/gfx_anim.c"
    core = gfx / "core/gfx_core.c"
    render = gfx / "core/gfx_render.c"
    bridge = managed / "espressif__esp_lvgl_adapter/src/display/bridge/v9/lvgl_bridge_v9.c"
    udp = managed / "78__esp-ml307/src/esp/esp_udp.cc"
    lvgl_heap = managed / "lvgl__lvgl/src/stdlib/clib/lv_mem_core_clib.c"
    gfx_core = timing.patch_pipeline_core(timing.patch_gfx_core(core.read_bytes()))
    if frame_deadline:
        gfx_core = timing.patch_frame_deadline(gfx_core)
    outputs = {
        "esp_lcd_panel_io_spi.c": lcd_spi_short_dma.driver(
            (idf / lcd_spi_short_dma.SDK_SOURCE).read_bytes(), reserve_color_dma=reserve_color_dma),
        "esp_lcd_st77916.c": patch_driver((project / DRIVER).read_bytes()),
        anim.name: layered_gfx_patch.patch(gfx_role_timer.patch(anim.read_bytes())),
        core.name: gfx_core,
        render.name: timing.patch_pipeline_render(render.read_bytes()),
        bridge.name: timing.patch_lab_lcd_bridge(timing.patch_lcd_bridge(bridge.read_bytes())),
        udp.name: udp_receive_stack.patch(udp.read_bytes()),
        lvgl_heap.name: lvgl_psram_heap.patch(lvgl_heap.read_bytes()),
        "widget/gfx_anim_surface.h": (board / "studio_layered_gfx.h").read_bytes(),
        "widget/listen_overlay_rgb565.h": (board / "listen_overlay_rgb565.h").read_bytes(),
        "widget/deskbot_frame_timing.h": (board / "studio_frame_timing.h").read_bytes(),
        "widget/deskbot_frame_timing.inc": (board / "studio_frame_timing.inc").read_bytes(),
        "widget/deskbot_emote_pipeline.inc": (board / "studio_emote_pipeline.inc").read_bytes(),
    }
    for relative, data in outputs.items():
        path = output / relative
        if not path.is_file() or path.read_bytes() != data:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("idf", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--frame-deadline", action="store_true")
    parser.add_argument("--reserve-color-dma", action="store_true")
    args = parser.parse_args()
    prepare(args.project, args.idf, args.output, frame_deadline=args.frame_deadline,
            reserve_color_dma=args.reserve_color_dma)
