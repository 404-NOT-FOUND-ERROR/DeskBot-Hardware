"""Stage measurement hooks against the pinned GFX task and LCD bridge."""


def _patch(raw, anchors):
    text = raw.decode("utf-8").replace("\r\n", "\n")
    for before, after in anchors:
        if text.count(before) != 1:
            raise ValueError("frame_timing_anchor_changed: " + before[:80])
        text = text.replace(before, after, 1)
    return text.encode("utf-8")


def patch_gfx_core(raw):
    return _patch(raw, [
        ('#include "core/gfx_timer_priv.h"', '#include "core/gfx_timer_priv.h"\n#include "widget/deskbot_frame_timing.inc"'),
        ("static void gfx_core_task(void *arg)\n{", """static void deskbot_gfx_wait(TickType_t ticks, bool yield)
{
    const int64_t started_us = esp_timer_get_time();
    if (yield) {
        taskYIELD();
    } else {
        vTaskDelay(ticks);
    }
    deskbot_frame_timing_gfx_wait_end(started_us, esp_timer_get_time(), ticks, yield);
}

static void gfx_core_task(void *arg)
{"""),
        ("    while (1) {\n        if (ctx->sync.lock_mutex", """    while (1) {
        const int64_t loop_start_us = esp_timer_get_time();
        deskbot_frame_timing_gfx_loop(loop_start_us);
        deskbot_frame_trace_mark(TraceGfx, TraceLock);
        if (ctx->sync.lock_mutex"""),
        ("if (ctx->sync.lock_mutex && xSemaphoreTakeRecursive(ctx->sync.lock_mutex, portMAX_DELAY) == pdTRUE) {",
         """if (ctx->sync.lock_mutex && xSemaphoreTakeRecursive(ctx->sync.lock_mutex, portMAX_DELAY) == pdTRUE) {
            const int64_t lock_acquired_us = esp_timer_get_time();"""),
        ("            timer_delay = gfx_timer_handler", """            deskbot_frame_timing_begin();
            deskbot_frame_trace_mark(TraceGfx, TraceTimers);
            timing_gfx_pass.lock_acquired_us = lock_acquired_us;
            timing_gfx_pass.timer_start_us = esp_timer_get_time();
#if DESKBOT_PROCEDURAL_FACE
            const uint32_t last_render_tick = ctx->timer.timer_mgr.last_tick;
#endif
            timer_delay = gfx_timer_handler"""),
        ("            if (ctx->timer.timer_mgr.should_render && ctx->disp.child_list != NULL) {",
         """            deskbot_frame_timing_gfx_gate(ctx->timer.timer_mgr.should_render);
            if (ctx->timer.timer_mgr.should_render && ctx->disp.child_list != NULL) {"""),
        ("                gfx_render_handler(ctx);", """                int64_t render_start = esp_timer_get_time();
                deskbot_frame_timing_render_start(render_start);
                if (gfx_render_handler(ctx)) {
                    deskbot_frame_timing_pass((uint32_t)(esp_timer_get_time() - render_start));
                }
#if DESKBOT_PROCEDURAL_FACE
                else {
                    // An empty pass must not spend the FPS interval of the next dirty frame.
                    ctx->timer.timer_mgr.last_tick = last_render_tick;
                }
#endif"""),
        ("            vTaskDelay(pdMS_TO_TICKS(task_delay));",
         """            const int64_t report_start_us = esp_timer_get_time();
            deskbot_frame_timing_report();
            deskbot_frame_timing_gfx_report_end(report_start_us, esp_timer_get_time());
            deskbot_frame_trace_mark(TraceGfx, TraceDone);
            deskbot_gfx_wait(pdMS_TO_TICKS(task_delay), false);"""),
        ("            vTaskDelay(pdMS_TO_TICKS(1));",
         "            deskbot_gfx_wait(pdMS_TO_TICKS(1), false);"),
    ])


def patch_lcd_bridge(raw, *, trace_header="widget/deskbot_frame_timing.h"):
    # The pinned display's only caller is the blocking Emote tile callback.
    blit = "    esp_err_t ret = display_lcd_blit_area(impl->panel, x_start, y_start, x_end, y_end, frame_buffer);"
    wait = "    uint32_t pending = wait_mask;"
    done = """    impl->dummy_draw_wait_task = NULL;
    impl->dummy_draw_wait_mask = 0;
    return ESP_OK;
}"""
    return _patch(raw, [
        ('#include "esp_log.h"', f'#include "esp_log.h"\n#include "esp_timer.h"\n#include "{trace_header}"'),
        (blit, """    const bool spi_wait = wait_mask &&
                          impl->cfg.base.profile.interface == ESP_LV_ADAPTER_PANEL_IF_OTHER &&
                          impl->cfg.base.panel_io;
    deskbot_frame_trace_mark(TraceLcd, TraceSubmit);
    int64_t submit_start = esp_timer_get_time();
""" + blit),
        ("        ESP_LOGE(TAG, \"Blit area failed: %s\", esp_err_to_name(ret));", """        if (spi_wait) {
            // A split transfer can fail after queuing an earlier chunk.
            deskbot_frame_trace_mark(TraceLcd, TraceDrain);
            ESP_ERROR_CHECK(esp_lcd_panel_io_tx_param(impl->cfg.base.panel_io, -1, NULL, 0));
            xTaskNotifyWait(0, wait_mask, NULL, 0);
        }
        ESP_LOGE(TAG, "Blit area failed: %s", esp_err_to_name(ret));"""),
        (wait, """    deskbot_frame_trace_mark(TraceLcd, TraceWait);
    int64_t wait_start = esp_timer_get_time();
""" + wait),
        ("        (void)xTaskNotifyWait(0, wait_mask, &events, portMAX_DELAY);", """        if (xTaskNotifyWait(0, wait_mask, &events, spi_wait ? pdMS_TO_TICKS(100) : portMAX_DELAY) != pdTRUE &&
                spi_wait) {
            ESP_LOGW(TAG, "LCD color completion notification overdue at (%d,%d)-(%d,%d)",
                     x_start, y_start, x_end, y_end);
            // ST77916 SPI drains the queued transactions with no LCD command.
            // Return the buffer only after the driver has released it.
            deskbot_frame_trace_mark(TraceLcd, TraceDrain);
            ESP_ERROR_CHECK(esp_lcd_panel_io_tx_param(impl->cfg.base.panel_io, -1, NULL, 0));
            xTaskNotifyWait(0, wait_mask, NULL, 0);
            break;
        }"""),
        (done, """    int64_t wait_end = esp_timer_get_time();
    deskbot_frame_timing_lcd((uint32_t)(wait_start - submit_start), (uint32_t)(wait_end - wait_start));
""" + done),
    ])


def patch_lab_lcd_bridge(raw):
    # LVGL allows one pending flush. The SPI callback runs for the last
    # transaction of that block, before the adapter releases LVGL's buffer.
    io_callback = "    (void)panel_io;\n    (void)edata;"
    swap = """    /* Just copy data from the color map to the LCD frame buffer */
    if (impl->cfg.base.profile.interface == ESP_LV_ADAPTER_PANEL_IF_OTHER) {"""
    submitted = """    esp_err_t ret = esp_lcd_panel_draw_bitmap(panel_handle, offsetx1, offsety1, offsetx2 + 1, offsety2 + 1, color_map);
    if (ret != ESP_OK) {
        ESP_LOGE(TAG, "Draw bitmap failed: %s", esp_err_to_name(ret));
        /* Callback won't be triggered on failure, must notify LVGL immediately */"""
    return _patch(raw, [
        ('#include "esp_timer.h"', """#include "esp_timer.h"
#if DESKBOT_DISPLAY_LAB_TIMING
extern void deskbot_display_lab_lvgl_submit(uint32_t pixels, bool last, int64_t convert_start_us);
extern void deskbot_display_lab_lvgl_done(void);
extern void deskbot_display_lab_lvgl_failed(void);
#endif"""),
        (swap, """#if DESKBOT_DISPLAY_LAB_TIMING
    int64_t convert_start_us = esp_timer_get_time();
#endif
""" + swap),
        (io_callback, io_callback + """
#if DESKBOT_DISPLAY_LAB_TIMING
    esp_lv_adapter_display_bridge_v9_t *lab_bridge = user_ctx;
    if (lab_bridge && !lab_bridge->dummy_draw) deskbot_display_lab_lvgl_done();
#endif"""),
        (submitted, """#if DESKBOT_DISPLAY_LAB_TIMING
    deskbot_display_lab_lvgl_submit(lv_area_get_size(area), lv_display_flush_is_last(disp), convert_start_us);
#endif
""" + submitted + """
#if DESKBOT_DISPLAY_LAB_TIMING
        deskbot_display_lab_lvgl_failed();
#endif"""),
    ])


def patch_pipeline_core(raw):
    return _patch(raw, [
        ("static void gfx_core_task(void *arg);", """void deskbot_emote_pipeline_start(gfx_core_context_t *ctx);
void deskbot_emote_pipeline_stop(gfx_core_context_t *ctx);
static void gfx_core_task(void *arg);"""),
        ("    if (event_bits & NEED_DELETE) {",
         "    if (event_bits & NEED_DELETE) {\n        deskbot_emote_pipeline_stop(ctx);"),
        ("    gfx_emote_refresh_all((gfx_handle_t)ctx);",
         "    deskbot_emote_pipeline_start(ctx);\n    gfx_emote_refresh_all((gfx_handle_t)ctx);"),
    ])


def patch_frame_deadline(raw):
    return _patch(raw, [
        ("    uint32_t timer_delay = 1; // Default delay",
         "    uint32_t timer_delay = 1;\n    bool retried_overdue = false;"),
        ("            timer_delay = gfx_timer_handler(&ctx->timer.timer_mgr);",
         """            const int64_t timer_start_us = esp_timer_get_time();
            timer_delay = gfx_timer_handler(&ctx->timer.timer_mgr);
            bool rendered = false;"""),
        ("                if (gfx_render_handler(ctx)) {",
         "                rendered = gfx_render_handler(ctx);\n                if (rendered) {"),
        ("            deskbot_gfx_wait(pdMS_TO_TICKS(task_delay), false);", """            if (!rendered || timer_delay == ANIM_NO_TIMER_READY) {
                retried_overdue = false;
                deskbot_gfx_wait(pdMS_TO_TICKS(task_delay), false);
                continue;
            }
            // The timer estimate predates rendering and LCD transfer. Allow
            // one overdue pass before blocking for a tick to let other tasks run.
            const int64_t remaining_us = (int64_t)timer_delay * 1000
                                         - (esp_timer_get_time() - timer_start_us);
            if (remaining_us <= 0 && !retried_overdue) {
                retried_overdue = true;
                deskbot_gfx_wait(0, true);
            } else {
                retried_overdue = false;
                const TickType_t ticks = remaining_us > 0 ? pdMS_TO_TICKS(remaining_us / 1000) : 0;
                deskbot_gfx_wait(ticks ? ticks : 1, false);
            }"""),
    ])


def patch_pipeline_render(raw):
    return _patch(raw, [
        ('static const char *TAG = "gfx_render";',
         'static const char *TAG = "gfx_render";\n#include "widget/deskbot_frame_timing.h"\n#include "widget/deskbot_emote_pipeline.inc"'),
        ("    gfx_refr_update_layout_dirty(ctx);",
         "    deskbot_frame_trace_mark(TraceGfx, TraceLayout);\n    gfx_refr_update_layout_dirty(ctx);"),
        ("        gfx_render_child_objects(ctx, x1, y1, x2, y2, buf_act);",
         "        deskbot_frame_trace_mark(TraceGfx, TraceDraw);\n        gfx_render_child_objects(ctx, x1, y1, x2, y2, buf_act);"),
        ("    uint32_t per_flush = ctx->disp.buf_pixels / area_width;",
         """    // Keep the existing tile size for narrow damage; wide transitions
    // amortize the panel window commands over more rows.
    const uint32_t panel_width = ctx->display.h_res;
    const size_t partial_capacity = panel_width * 32u;
    const size_t tile_capacity = (area_width == panel_width || ctx->disp.buf_pixels < partial_capacity)
                                ? ctx->disp.buf_pixels : partial_capacity;
    uint32_t per_flush = tile_capacity / area_width;"""),
        ("gfx_fill_color(buf_act, ctx->disp.bg_color.full, ctx->disp.buf_pixels);",
         "gfx_fill_color(buf_act, ctx->disp.bg_color.full, area_width * (y2 - y1));"),
        ("    uint32_t flushes_done = 0;", """    uint32_t flushes_done = 0;
    bool pipelined = deskbot_flush_owner == ctx;
    bool pending = false;"""),
        ("        if (ctx->callbacks.flush_cb) {\n            xEventGroupClearBits", """        if (pending) {
            deskbot_wait_for_flush(ctx);
        }
        if (ctx->callbacks.flush_cb) {
            xEventGroupClearBits"""),
        ("""            ctx->callbacks.flush_cb(ctx, x1, y1, x2, y2, buf_act);
            xEventGroupWaitBits(ctx->sync.event_group, WAIT_FLUSH_DONE, pdTRUE, pdFALSE, portMAX_DELAY);""", """            if (pipelined) {
                deskbot_flush = (DeskBotFlush){ctx, x1, y1, x2, y2, buf_act};
                xTaskNotifyGive(deskbot_flush_task);
                pending = true;
                ctx->disp.buf_act = buf_act == ctx->disp.buf1 ? ctx->disp.buf2 : ctx->disp.buf1;
            } else {
                ctx->callbacks.flush_cb(ctx, x1, y1, x2, y2, buf_act);
                deskbot_wait_for_flush(ctx);
            }"""),
        ("    return flushes_done;", """    // The last tile still belongs to this render pass and its timing window.
    if (pending) {
        deskbot_wait_for_flush(ctx);
    }
    return flushes_done;"""),
    ])
