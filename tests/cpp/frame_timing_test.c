#include <assert.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

static unsigned resume_logs;
static char resumed[192];
static char pipeline_log[768];
static char face_frame_log[1024];
static unsigned face_frame_ids[32], face_frame_logs, dropped_logs;
static char face_queue_log[64];
static int64_t now_us = 1000000;
extern void deskbot_voice_gaze_lcd_clear(void);
extern int deskbot_voice_gaze_lcd_read(uint64_t* sample, int64_t* completed_us);

static void capture_log(const char* tag, const char* format, ...) {
    va_list args;
    va_start(args, format);
    if (strncmp(format, "resumed ", 8) == 0) {
        ++resume_logs;
        vsnprintf(resumed, sizeof(resumed), format, args);
    } else if (strcmp(tag, "FacePipeline") == 0) {
        vsnprintf(pipeline_log, sizeof(pipeline_log), format, args);
    } else if (strcmp(tag, "FaceFrame") == 0) {
        vsnprintf(face_frame_log, sizeof(face_frame_log), format, args);
        assert(face_frame_logs < sizeof(face_frame_ids) / sizeof(face_frame_ids[0]));
        assert(sscanf(face_frame_log, "frame=%u", &face_frame_ids[face_frame_logs++]) == 1);
    } else if (strcmp(tag, "FaceFrameQueue") == 0) {
        ++dropped_logs;
        vsnprintf(face_queue_log, sizeof(face_queue_log), format, args);
    }
    va_end(args);
}

#define ESP_LOGI capture_log
static int64_t esp_timer_get_time(void) { return now_us; }
#include "widget/deskbot_frame_timing.inc"

int main(void) {
    deskbot_frame_timing_set_mode(FrameIdle);
    deskbot_frame_timing_begin();
    deskbot_frame_timing_pose(1000, 20, true, false);
    // A timer may prepare damage before the GFX render period has elapsed.
    deskbot_frame_timing_begin();
    deskbot_frame_timing_pose(2000, 20, false, false);
    for (unsigned i = 0; i < 6; ++i)
        deskbot_frame_timing_tile(360 * 60, true, true, 3000 + i);
    deskbot_frame_timing_pass(500);
    assert(resume_logs == 1);
    assert(strcmp(resumed, "resumed lcd_px=129600/129600 lcd_tiles=6/6 skipped_tiles=0") == 0);

    deskbot_frame_timing_begin();
    deskbot_frame_timing_tile(500, true, true, 4000);
    deskbot_frame_timing_pass(100);
    assert(resume_logs == 1);

    deskbot_frame_timing_begin();
    deskbot_frame_timing_pose(5000, 20, true, false);
    deskbot_frame_timing_begin();
    deskbot_frame_timing_tile(360 * 60, true, false, 6000);
    deskbot_frame_timing_tile(360 * 60, false, false, 6000);
    deskbot_frame_timing_pass(500);
    assert(resume_logs == 2);
    assert(strcmp(resumed, "resumed lcd_px=0/21600 lcd_tiles=0/1 skipped_tiles=1") == 0);

    const DeskBotFrameSample gaze = {.frame_id = 1, .voice_gaze_sample = 12345};
    uint64_t shown_gaze = 0;
    int64_t shown_gaze_us = 0;
    deskbot_voice_gaze_lcd_clear();
    deskbot_frame_timing_begin();
    deskbot_frame_timing_draw(&gaze, 7000);
    deskbot_frame_timing_tile(360 * 60, true, true, 7100);
    deskbot_frame_timing_tile(360 * 60, true, false, 7200);
    deskbot_frame_timing_pass(500);
    assert(!deskbot_voice_gaze_lcd_read(&shown_gaze, &shown_gaze_us));

    deskbot_frame_timing_begin();
    deskbot_frame_timing_draw(&gaze, 8000);
    deskbot_frame_timing_tile(360 * 60, true, true, 8100);
    deskbot_frame_timing_tile(360 * 60, true, true, 8200);
    deskbot_frame_timing_pass(500);
    assert(deskbot_voice_gaze_lcd_read(&shown_gaze, &shown_gaze_us));
    assert(shown_gaze == gaze.voice_gaze_sample && shown_gaze_us == 8200);

    memset(timing_windows, 0, sizeof(timing_windows));
    timing_previous_pose_us = 0;
    timing_previous_complete_us = 0;
    timing_motion_gap = true;
    TimingWindow *idle = &timing_windows[FrameIdle];
    // Worker raster and GFX copy have separate owners and distributions.
    deskbot_frame_timing_begin();
    deskbot_frame_timing_pose(90000, 25, true, false);
    deskbot_frame_timing_worker(1, 12000, 3000, 2048, false);
    deskbot_frame_timing_damage(true, false);
    deskbot_frame_timing_compose(800, false);
    deskbot_frame_timing_compose(200, false);
    deskbot_frame_timing_tile(100, true, true, 100000);
    deskbot_frame_timing_pass(2000);
    assert(idle->metrics[Compose].sum == 1000);
    assert(idle->pipeline[Raster].sum == 12000);
    assert(idle->pipeline[ReadyQueue].sum == 3000);
    assert(idle->pipeline[ActiveComplete].count == 0);
    assert(idle->first_frame_id == 1 && idle->last_frame_id == 1);

    deskbot_frame_timing_begin();
    deskbot_frame_timing_compose(1000, false);
    deskbot_frame_timing_tile(100, true, true, 140000);
    deskbot_frame_timing_pass(2000);
    assert(idle->pipeline[ActiveComplete].sum == 40000);

    // A promoted quiet pose can skip rendering. Keep the legacy gap, but
    // exclude the following completion from the active-motion interval.
    deskbot_frame_timing_begin();
    deskbot_frame_timing_pose(180000, 20, false, false);
    deskbot_frame_timing_worker(2, 0, 700, 1900, false);
    deskbot_frame_timing_damage(false, false);
    deskbot_frame_timing_begin();
    deskbot_frame_timing_worker(3, 11000, 2500, 1900, false);
    deskbot_frame_timing_compose(1000, false);
    deskbot_frame_timing_tile(100, true, true, 700000);
    deskbot_frame_timing_pass(2000);
    assert(idle->metrics[Complete].count == 2);
    assert(idle->metrics[Complete].max == 560000);
    assert(idle->pipeline[ActiveComplete].count == 1);
    assert(idle->quiet_frames == 1);
    assert(idle->pipeline[Raster].count == 3);
    assert(idle->pipeline[Raster].sum == 23000);
    assert(idle->worker_stack_bytes == 1900);

    deskbot_frame_timing_begin();
    deskbot_frame_timing_compose(1000, false);
    deskbot_frame_timing_tile(100, true, true, 740000);
    deskbot_frame_timing_pass(2000);
    assert(idle->pipeline[ActiveComplete].count == 2);
    assert(idle->pipeline[ActiveComplete].sum == 80000);
    assert(timing_percentile(&idle->pipeline[ActiveComplete], 95) == 40000);

    // Skipped and unfinished tiles break cadence across menu ownership.
    deskbot_frame_timing_begin();
    deskbot_frame_timing_compose(1000, false);
    deskbot_frame_timing_tile(100, true, false, 750000);
    deskbot_frame_timing_tile(100, false, false, 750000);
    deskbot_frame_timing_pass(2000);
    assert(idle->incomplete_passes == 1);
    assert(timing_previous_complete_us == 0 && timing_motion_gap);
    deskbot_frame_timing_begin();
    deskbot_frame_timing_compose(1000, false);
    deskbot_frame_timing_tile(100, true, true, 900000);
    deskbot_frame_timing_pass(2000);
    assert(idle->pipeline[ActiveComplete].count == 2);

    deskbot_frame_timing_set_mode(FrameListening);
    deskbot_frame_timing_begin();
    deskbot_frame_timing_worker(4, 9000, 500, 1800, true);
    deskbot_frame_timing_damage(false, true);
    assert(timing_windows[FrameTransition].pipeline[Raster].count == 1);
    assert(timing_windows[FrameTransition].quiet_frames == 1);
    assert(timing_windows[FrameListening].pipeline[Raster].count == 0);

    // Reporting covers quiet-only windows and resets distributions.
    deskbot_frame_timing_report();
    now_us += 5000000;
    deskbot_frame_timing_report();
    assert(pipeline_log[0] == '\0');
    assert(idle->pipeline[Raster].count == 0);

    // Keep collecting while the previous snapshot waits for USB output.
    deskbot_frame_timing_begin();
    deskbot_frame_timing_worker(5, 7000, 800, 1900, true);
    now_us += 5000000;
    deskbot_frame_timing_report();
    assert(timing_windows[FrameTransition].pipeline[Raster].count == 1);
    deskbot_frame_timing_print_report();
    assert(strstr(pipeline_log, "mode=transition") != NULL);
    assert(strstr(pipeline_log, "raster=1/9000/9000/9000/9000") != NULL);
    assert(strstr(pipeline_log, "quiet=1 frame_ids=4/4 stack_free_bytes=1800/0") != NULL);
    pipeline_log[0] = '\0';
    deskbot_frame_timing_print_report();
    assert(pipeline_log[0] == '\0');

    deskbot_frame_timing_report();
    deskbot_frame_timing_print_report();
    assert(strstr(pipeline_log, "frame_ids=5/5") != NULL);
    pipeline_log[0] = '\0';

    deskbot_frame_timing_begin();
    deskbot_frame_timing_worker(6, 8000, 600, 1950, true);
    now_us += 5000000;
    deskbot_frame_timing_report();
    deskbot_frame_timing_print_report();
    assert(strstr(pipeline_log, "frame_ids=6/6") != NULL);
    // A delayed iteration retains the timing for its immediately preceding pass.
    deskbot_frame_timing_gfx_loop(95000);
    timing_pass.last_tile_us = 100000;
    timing_previous_complete_us = 100000;
    deskbot_frame_timing_gfx_report_end(100100, 100150);
    deskbot_frame_timing_gfx_wait_end(100160, 139190, 3, false);
    deskbot_frame_timing_gfx_loop(139200);
    timing_gfx_pass.lock_acquired_us = 139220;
    timing_gfx_pass.timer_start_us = 139300;
    // The frame is promoted one GFX pass before the first draw.
    const DeskBotFrameSample frame = {
        139100, 140000, 140050, 11, 14000, 30, 1900, deskbot_frame_timing_gfx_pass(), 139900,
        119500, 124500, 125000, 0
    };
    deskbot_frame_timing_begin();
    deskbot_frame_timing_worker(11, 14000, 900, 1900, false);
    deskbot_frame_timing_gfx_gate(false);
    // A later iteration can yield without a preceding LCD transfer or report.
    deskbot_frame_timing_gfx_wait_end(140500, 141000, 0, true);
    deskbot_frame_timing_gfx_loop(141005);
    const DeskBotGfxWait yielded = deskbot_frame_timing_gfx_pass().previous_wait;
    assert(yielded.kind == GfxWaitYield && yielded.ticks == 0);
    assert(yielded.elapsed_us == 500 && yielded.return_to_loop_us == 5);
    assert(yielded.lcd_to_report_us == -1 && yielded.report_to_wait_us == -1);
    timing_previous_complete_mode = FrameIdle;
    timing_motion_gap = false;
    deskbot_frame_timing_set_mode(FrameIdle);
    deskbot_frame_timing_begin();
    // The open gate in the draw pass must not overwrite the promotion gate.
    deskbot_frame_timing_gfx_gate(true);
    deskbot_frame_timing_begin();
    deskbot_frame_timing_render_start(145000);
    deskbot_frame_timing_draw(&frame, 150000);
    deskbot_frame_timing_compose(1200, false);
    deskbot_frame_timing_draw(&frame, 170000);
    deskbot_frame_timing_compose(800, false);
    deskbot_frame_timing_tile(100, true, true, 175000);
    deskbot_frame_timing_tile(100, true, true, 200000);
    deskbot_frame_timing_pass(50000);
    assert(face_frame_logs == 0);
    deskbot_frame_timing_begin();
    deskbot_frame_timing_print_slow_frames();
    assert(face_frame_logs == 1);
    assert(strstr(face_frame_log,
        "frame=11 mode=idle cadence_us=100000 raster_us=14000 queue_us=900 promote_us=30 damage_us=50") != NULL);
    assert(strstr(face_frame_log, "tiles=2/2 stack_free_bytes=1900 ready_after_previous_us=39100 "
        "ready_to_promote_us=900 promoted_to_damage_us=50 ready_to_draw_us=10900 "
        "draw_to_finished_us=50000 draw_queue_us=9950 gfx_ready_to_loop_us=100 "
        "gfx_lock_wait_us=20 gfx_lock_to_timer_us=80 gfx_timer_to_tick_us=600 gfx_tick_to_promote_us=100 "
        "gfx_wait=delay/3/39030 gfx_lcd_to_report_us=100 gfx_report_us=50 "
        "gfx_report_to_wait_us=10 gfx_return_to_loop_us=10") != NULL);
    assert(strstr(face_frame_log,
        "promote_pass=2 draw_pass=3 promote_should_render=no "
        "promote_to_render_us=5000 render_to_draw_us=5000 "
        "worker_start_after_previous_us=24500 worker_wake_late_us=5000 worker_prepare_us=500") != NULL);
    // Wrap the sequence counters while the consumer is behind and inspect FIFO order.
    slow_frame_written = slow_frame_read = UINT32_MAX - 2;
    TimingPass pending = {0};
    for (unsigned i = 0; i < SlowFrameCapacity + 2; ++i) {
        pending.frame.frame_id = 100 + i;
        timing_push_slow_frame(&pending, 90000, 2000);
    }
    assert(face_frame_logs == 1 && dropped_logs == 0);
    assert(slow_frame_dropped == 2);
    deskbot_frame_timing_print_slow_frames();
    assert(face_frame_logs == 1 + SlowFrameBatchSize);
    assert(dropped_logs == 1 && strcmp(face_queue_log, "dropped=2") == 0);
    pending.frame.frame_id = 200;
    timing_push_slow_frame(&pending, 90000, 2000);
    for (unsigned i = 0; i < SlowFrameCapacity / SlowFrameBatchSize; ++i) {
        deskbot_frame_timing_print_slow_frames();
    }
    assert(face_frame_logs == 2 + SlowFrameCapacity && dropped_logs == 1);
    for (unsigned i = 0; i < SlowFrameCapacity; ++i) {
        assert(face_frame_ids[1 + i] == 100 + i);
    }
    assert(face_frame_ids[1 + SlowFrameCapacity] == 200);
    return 0;
}
