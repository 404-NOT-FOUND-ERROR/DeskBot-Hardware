// Included by the pinned GFX task only in a diagnostic build.
#include <stdio.h>
#include <string.h>
#include "widget/deskbot_frame_timing.h"
#ifdef ESP_PLATFORM
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#endif

enum Metric { Tick, Advance, Compose, Render, Submit, Wait, Complete, MetricCount };
enum PipelineMetric { Raster, ReadyQueue, ActiveComplete, PipelineMetricCount };
static const uint32_t bounds_us[] = {
    500, 1000, 2000, 4000, 6000, 8000, 10000, 15000, 20000, 25000, 30000,
    35000, 40000, 45000, 50000, 55000, 60000, 65000, 70000, 75000, 80000,
    90000, 100000, 125000, 150000, 200000, 320000,
};
#define BUCKET_COUNT (sizeof(bounds_us) / sizeof(bounds_us[0]) + 1)

typedef struct {
    uint64_t sum;
    uint32_t max;
    uint32_t count;
    uint16_t buckets[BUCKET_COUNT];
} Distribution;

typedef struct {
    Distribution metrics[MetricCount];
    Distribution pipeline[PipelineMetricCount];
    uint32_t quiet_frames, first_frame_id, last_frame_id, worker_stack_bytes;
    uint32_t requested_px, completed_px;
    uint32_t requested_tiles, completed_tiles, skipped_tiles, incomplete_passes;
} TimingWindow;

enum RenderGate { RenderGateUnknown, RenderGateClosed, RenderGateOpen };

typedef struct {
    enum DeskBotFrameMode mode;
    bool transition, drew_face;
#if DESKBOT_DISPLAY_LAB_TIMING
    uint32_t trace;
    int64_t first_tile_us;
#endif
    int64_t last_tile_us;
    uint32_t compose_us, submit_us, wait_us;
    uint32_t requested_px, completed_px;
    uint32_t requested_tiles, completed_tiles, skipped_tiles;
    DeskBotFrameSample frame;
    int64_t render_start_us, first_draw_us;
    uint32_t promoted_frame_id;
    enum RenderGate promote_gate;
} TimingPass;

typedef struct {
    DeskBotFrameSample frame;
    int64_t previous_complete_us, render_start_us, first_draw_us, last_tile_us;
    uint32_t draw_pass_id;
    enum RenderGate promote_gate;
    uint32_t interval, elapsed_us, compose_us, submit_us, wait_us;
    uint32_t completed_tiles, requested_tiles;
    enum DeskBotFrameMode mode;
} SlowFrameSample;

enum { SlowFrameCapacity = 16, SlowFrameBatchSize = 4 };
static SlowFrameSample slow_frames[SlowFrameCapacity];
static uint32_t slow_frame_written, slow_frame_read, slow_frame_dropped;
static const char *const timing_mode_names[] = {
    "other", "idle", "listening", "speaking", "transition"
};

static unsigned timing_mode = FrameOther;
static uint32_t trace_progress[TraceLaneCount];
static uint32_t trace_report_ms;
static bool trace_was_in_voice;
static TimingWindow timing_windows[FrameModeCount];
/* One report can be pending while GFX collects the next five-second window. */
static TimingWindow timing_report_windows[FrameModeCount];
static unsigned timing_report_stack_bytes;
static unsigned timing_report_pending;
static TimingPass timing_pass;
// The animation timer can invalidate the first frame before GFX is ready to render.
static bool timing_resume_pending;
static int64_t timing_previous_pose_us, timing_previous_complete_us;
// Quiet poses and incomplete transfers break the active-motion cadence.
static bool timing_motion_gap = true;
static enum DeskBotFrameMode timing_previous_complete_mode;
static int64_t timing_window_start_us;
static DeskBotGfxPass timing_gfx_pass;
static uint32_t timing_last_promoted_frame_id;
static enum RenderGate timing_last_promote_gate;
static DeskBotGfxWait timing_gfx_wait;
static int64_t timing_gfx_report_finished_us, timing_gfx_wait_returned_us;

DeskBotGfxPass deskbot_frame_timing_gfx_pass(void)
{
    return timing_gfx_pass;
}

static void deskbot_frame_timing_gfx_loop(int64_t started_us)
{
    timing_gfx_wait.return_to_loop_us = timing_gfx_wait_returned_us
        ? (uint32_t)(started_us - timing_gfx_wait_returned_us) : 0;
    timing_gfx_pass = (DeskBotGfxPass){
        .lock_start_us = started_us, .previous_wait = timing_gfx_wait, .id = timing_gfx_pass.id + 1,
    };
    timing_gfx_wait = (DeskBotGfxWait){.lcd_to_report_us = -1, .report_to_wait_us = -1};
    timing_gfx_report_finished_us = 0;
    timing_gfx_wait_returned_us = 0;
}

static void deskbot_frame_timing_gfx_report_end(int64_t started_us, int64_t finished_us)
{
    if (timing_pass.last_tile_us && timing_pass.last_tile_us == timing_previous_complete_us) {
        timing_gfx_wait.lcd_to_report_us = (int32_t)(started_us - timing_pass.last_tile_us);
    }
    timing_gfx_wait.report_us = (uint32_t)(finished_us - started_us);
    timing_gfx_report_finished_us = finished_us;
}

static void deskbot_frame_timing_gfx_wait_end(int64_t started_us, int64_t returned_us,
                                             uint32_t requested_ticks, bool yielded)
{
    timing_gfx_wait.kind = yielded ? GfxWaitYield : GfxWaitDelay;
    timing_gfx_wait.ticks = requested_ticks;
    timing_gfx_wait.elapsed_us = (uint32_t)(returned_us - started_us);
    if (timing_gfx_report_finished_us) {
        timing_gfx_wait.report_to_wait_us = (int32_t)(started_us - timing_gfx_report_finished_us);
    }
    timing_gfx_wait_returned_us = returned_us;
}

void deskbot_frame_trace_mark(enum DeskBotTraceLane lane, enum DeskBotTracePhase phase)
{
    // A single atomic word keeps stage and monotonic timestamp coherent.
    const uint32_t now_ms = (uint32_t)(esp_timer_get_time() / 1000);
    __atomic_store_n(&trace_progress[lane], (now_ms << 4) | (uint32_t)phase, __ATOMIC_RELAXED);
}

void deskbot_frame_trace_poll(void)
{
    const uint32_t now_ms = (uint32_t)(esp_timer_get_time() / 1000);
    if (now_ms - trace_report_ms < 1000) return;
    trace_report_ms = now_ms;
    const unsigned mode = __atomic_load_n(&timing_mode, __ATOMIC_RELAXED);
    const bool in_voice = mode == FrameSpeaking || mode == FrameListening;
    const bool just_left_voice = trace_was_in_voice && !in_voice;
    trace_was_in_voice = in_voice;
    static const char *const names[] = {"done", "lock", "timers", "layout", "draw",
                                        "flush", "submit", "apply", "wait", "drain"};
    unsigned phase[TraceLaneCount], age[TraceLaneCount];
    bool stalled = false;
    for (unsigned i = 0; i < TraceLaneCount; ++i) {
        const uint32_t stamp = __atomic_load_n(&trace_progress[i], __ATOMIC_RELAXED);
        phase[i] = stamp & 15u;
        age[i] = stamp ? (now_ms - (stamp >> 4)) & 0x0fffffffu : 0;
        stalled |= phase[i] != TraceDone && age[i] > 500 && age[i] < 0x08000000u;
    }
    if (!in_voice && !just_left_voice && !stalled) return;
    ESP_LOGI("FaceTrace", "mode=%u gfx=%s/%ums lcd=%s/%ums raster=%s/%ums status=%s/%ums subtitle=%s/%ums",
             mode, names[phase[TraceGfx]], age[TraceGfx], names[phase[TraceLcd]], age[TraceLcd],
             names[phase[TraceRaster]], age[TraceRaster], names[phase[TraceStatus]], age[TraceStatus],
             names[phase[TraceSubtitle]], age[TraceSubtitle]);
}

// The FPS gate is computed after the surface timers have run.
static void deskbot_frame_timing_gfx_gate(bool should_render)
{
    if (timing_pass.promoted_frame_id) {
        timing_last_promoted_frame_id = timing_pass.promoted_frame_id;
        timing_last_promote_gate = should_render ? RenderGateOpen : RenderGateClosed;
    }
}

#if DESKBOT_DISPLAY_LAB_TIMING
extern uint32_t deskbot_display_lab_gfx_begin(void);
extern void deskbot_display_lab_gfx_done(uint32_t token, int64_t first, int64_t last,
                                          uint32_t pixels, uint32_t blocks);
#endif

static void deskbot_frame_timing_render_start(int64_t started_us)
{
    timing_pass.render_start_us = started_us;
#if DESKBOT_DISPLAY_LAB_TIMING
    timing_pass.trace = deskbot_display_lab_gfx_begin();
#endif
}

static void timing_record(Distribution *dist, uint32_t us)
{
    unsigned bucket = 0;
    while (bucket + 1 < BUCKET_COUNT && us > bounds_us[bucket]) ++bucket;
    ++dist->buckets[bucket];
    ++dist->count;
    dist->sum += us;
    if (us > dist->max) dist->max = us;
}

static unsigned timing_percentile(const Distribution *dist, unsigned percent)
{
    const uint32_t rank = (dist->count * percent + 99) / 100;
    uint32_t count = 0;
    if (rank == 0) return 0;
    for (unsigned bucket = 0; bucket + 1 < BUCKET_COUNT; ++bucket) {
        count += dist->buckets[bucket];
        if (count >= rank) return bounds_us[bucket] < dist->max ? bounds_us[bucket] : dist->max;
    }
    return dist->max;
}

void deskbot_frame_timing_set_mode(enum DeskBotFrameMode mode)
{
    __atomic_store_n(&timing_mode, (unsigned)mode, __ATOMIC_RELAXED);
}

void deskbot_frame_timing_begin(void)
{
    timing_pass = (TimingPass){.mode = __atomic_load_n(&timing_mode, __ATOMIC_RELAXED)};
}

void deskbot_frame_timing_pose(int64_t start_us, uint32_t advance_us, bool resumed, bool transition)
{
    TimingWindow *window = &timing_windows[transition ? FrameTransition : timing_pass.mode];
    if (resumed) {
        timing_resume_pending = true;
        timing_previous_complete_us = 0;
        timing_motion_gap = true;
    }
    if (!resumed && timing_previous_pose_us) {
        timing_record(&window->metrics[Tick], (uint32_t)(start_us - timing_previous_pose_us));
    }
    timing_previous_pose_us = start_us;
    timing_record(&window->metrics[Advance], advance_us);
}

void deskbot_frame_timing_worker(uint32_t frame_id, uint32_t raster_us, uint32_t queue_us,
                                 uint32_t stack_free_bytes, bool transition)
{
    TimingWindow *window = &timing_windows[transition ? FrameTransition : timing_pass.mode];
    timing_pass.promoted_frame_id = frame_id;
    timing_record(&window->pipeline[Raster], raster_us);
    timing_record(&window->pipeline[ReadyQueue], queue_us);
    if (!window->first_frame_id) window->first_frame_id = frame_id;
    window->last_frame_id = frame_id;
    window->worker_stack_bytes = stack_free_bytes;
}

void deskbot_frame_timing_draw(const DeskBotFrameSample *sample, int64_t started_us)
{
    if (!timing_pass.first_draw_us) {
        timing_pass.frame = *sample;
        if (sample->frame_id == timing_last_promoted_frame_id) {
            timing_pass.promote_gate = timing_last_promote_gate;
        }
        timing_pass.first_draw_us = started_us;
    }
}

void deskbot_frame_timing_damage(bool has_damage, bool transition)
{
    if (has_damage) return;
    TimingWindow *window = &timing_windows[transition ? FrameTransition : timing_pass.mode];
    ++window->quiet_frames;
    timing_motion_gap = true;
}

void deskbot_frame_timing_compose(uint32_t elapsed_us, bool transition)
{
    timing_pass.compose_us += elapsed_us;
    timing_pass.drew_face = true;
    timing_pass.transition |= transition;
}

void deskbot_frame_timing_lcd(uint32_t submit_us, uint32_t wait_us)
{
    timing_pass.submit_us += submit_us;
    timing_pass.wait_us += wait_us;
}

void deskbot_frame_timing_tile(uint32_t pixels, bool submitted, bool completed, int64_t finished_us)
{
    if (!submitted) {
        ++timing_pass.skipped_tiles;
        return;
    }
    timing_pass.requested_px += pixels;
    ++timing_pass.requested_tiles;
    if (completed) {
#if DESKBOT_DISPLAY_LAB_TIMING
        if (!timing_pass.completed_tiles) timing_pass.first_tile_us = finished_us;
#endif
        timing_pass.completed_px += pixels;
        ++timing_pass.completed_tiles;
        timing_pass.last_tile_us = finished_us;
    }
}

// The display task publishes each slot once, and the diagnostic task frees it after copying.
static void timing_push_slow_frame(const TimingPass *pass, uint32_t interval, uint32_t elapsed_us)
{
    const uint32_t written = __atomic_load_n(&slow_frame_written, __ATOMIC_RELAXED);
    const uint32_t read = __atomic_load_n(&slow_frame_read, __ATOMIC_ACQUIRE);
    if (written - read == SlowFrameCapacity) {
        const uint32_t dropped = __atomic_load_n(&slow_frame_dropped, __ATOMIC_RELAXED);
        __atomic_store_n(&slow_frame_dropped, dropped + 1, __ATOMIC_RELAXED);
        return;
    }
    slow_frames[written % SlowFrameCapacity] = (SlowFrameSample){
        .frame = pass->frame,
        .previous_complete_us = timing_previous_complete_us,
        .render_start_us = pass->render_start_us,
        .first_draw_us = pass->first_draw_us,
        .draw_pass_id = timing_gfx_pass.id,
        .promote_gate = pass->promote_gate,
        .last_tile_us = pass->last_tile_us,
        .interval = interval,
        .elapsed_us = elapsed_us,
        .compose_us = pass->compose_us,
        .submit_us = pass->submit_us,
        .wait_us = pass->wait_us,
        .completed_tiles = pass->completed_tiles,
        .requested_tiles = pass->requested_tiles,
        .mode = pass->transition ? FrameTransition : pass->mode,
    };
    __atomic_store_n(&slow_frame_written, written + 1, __ATOMIC_RELEASE);
}

static void timing_print_slow_frame(const SlowFrameSample *sample)
{
    const DeskBotFrameSample *frame = &sample->frame;
    ESP_LOGI("FaceFrame",
        "frame=%u mode=%s cadence_us=%u raster_us=%u queue_us=%u promote_us=%u "
        "damage_us=%u compose_us=%u gfx_us=%u submit_us=%u wait_us=%u "
        "tiles=%u/%u stack_free_bytes=%u ready_after_previous_us=%d "
        "ready_to_promote_us=%u promoted_to_damage_us=%u ready_to_draw_us=%d "
        "draw_to_finished_us=%u draw_queue_us=%d gfx_ready_to_loop_us=%d "
        "gfx_lock_wait_us=%u gfx_lock_to_timer_us=%u gfx_timer_to_tick_us=%u gfx_tick_to_promote_us=%u "
        "gfx_wait=%s/%u/%u gfx_lcd_to_report_us=%d gfx_report_us=%u "
        "gfx_report_to_wait_us=%d gfx_return_to_loop_us=%u "
        "promote_pass=%u draw_pass=%u promote_should_render=%s promote_to_render_us=%d render_to_draw_us=%d "
        "worker_start_after_previous_us=%d worker_wake_late_us=%d worker_prepare_us=%u",
        (unsigned)frame->frame_id, timing_mode_names[sample->mode], sample->interval, (unsigned)frame->raster_us,
        (unsigned)(frame->promoted_us - frame->ready_us), (unsigned)frame->promote_us,
        (unsigned)(frame->damage_done_us - frame->promoted_us),
        (unsigned)sample->compose_us, sample->elapsed_us,
        (unsigned)sample->submit_us, (unsigned)sample->wait_us,
        (unsigned)sample->completed_tiles, (unsigned)sample->requested_tiles,
        (unsigned)frame->stack_free_bytes,
        (int32_t)(frame->ready_us - sample->previous_complete_us),
        (unsigned)(frame->promoted_us - frame->ready_us),
        (unsigned)(frame->damage_done_us - frame->promoted_us),
        (int32_t)(sample->first_draw_us - frame->ready_us),
        (unsigned)(sample->last_tile_us - sample->first_draw_us),
        (int32_t)(sample->first_draw_us - frame->damage_done_us),
        (int32_t)(frame->gfx.lock_start_us - frame->ready_us),
        (unsigned)(frame->gfx.lock_acquired_us - frame->gfx.lock_start_us),
        (unsigned)(frame->gfx.timer_start_us - frame->gfx.lock_acquired_us),
        (unsigned)(frame->face_tick_us - frame->gfx.timer_start_us),
        (unsigned)(frame->promoted_us - frame->face_tick_us),
        frame->gfx.previous_wait.kind == GfxWaitYield ? "yield" :
            frame->gfx.previous_wait.kind == GfxWaitDelay ? "delay" : "none",
        (unsigned)frame->gfx.previous_wait.ticks, (unsigned)frame->gfx.previous_wait.elapsed_us,
        (int)frame->gfx.previous_wait.lcd_to_report_us, (unsigned)frame->gfx.previous_wait.report_us,
        (int)frame->gfx.previous_wait.report_to_wait_us,
        (unsigned)frame->gfx.previous_wait.return_to_loop_us,
        (unsigned)frame->gfx.id, (unsigned)sample->draw_pass_id,
        sample->promote_gate == RenderGateOpen ? "yes" :
            sample->promote_gate == RenderGateClosed ? "no" : "unknown",
        sample->render_start_us ? (int32_t)(sample->render_start_us - frame->promoted_us) : -1,
        sample->render_start_us ? (int32_t)(sample->first_draw_us - sample->render_start_us) : -1,
        (int32_t)(frame->worker_start_us - sample->previous_complete_us),
        frame->worker_due_us ? (int32_t)(frame->worker_start_us - frame->worker_due_us) : -1,
        (unsigned)(frame->worker_draw_us - frame->worker_start_us));
}

void deskbot_frame_timing_print_slow_frames(void)
{
    uint32_t read = __atomic_load_n(&slow_frame_read, __ATOMIC_RELAXED);
    const uint32_t written = __atomic_load_n(&slow_frame_written, __ATOMIC_ACQUIRE);
    for (unsigned i = 0; i < SlowFrameBatchSize && read != written; ++i) {
        const SlowFrameSample sample = slow_frames[read % SlowFrameCapacity];
        ++read;
        __atomic_store_n(&slow_frame_read, read, __ATOMIC_RELEASE);
        timing_print_slow_frame(&sample);
    }

    static uint32_t reported_dropped;
    const uint32_t dropped = __atomic_load_n(&slow_frame_dropped, __ATOMIC_RELAXED);
    if (dropped != reported_dropped) {
        ESP_LOGI("FaceFrameQueue", "dropped=%u", (unsigned)dropped);
        reported_dropped = dropped;
    }
}

// The role player is optional in standalone GFX builds.
extern void deskbot_voice_gaze_lcd_complete(uint64_t sample, int64_t completed_us) __attribute__((weak));

void deskbot_frame_timing_pass(uint32_t elapsed_us)
{
    TimingPass *pass = &timing_pass;
    TimingWindow *window = &timing_windows[pass->transition ? FrameTransition : pass->mode];
    timing_record(&window->metrics[Render], elapsed_us);
    window->requested_px += pass->requested_px;
    window->completed_px += pass->completed_px;
    window->requested_tiles += pass->requested_tiles;
    window->completed_tiles += pass->completed_tiles;
    window->skipped_tiles += pass->skipped_tiles;
    if (pass->drew_face) timing_record(&window->metrics[Compose], pass->compose_us);
    if (pass->completed_tiles) {
        timing_record(&window->metrics[Submit], pass->submit_us);
        timing_record(&window->metrics[Wait], pass->wait_us);
    }
    if (timing_resume_pending) {
        timing_resume_pending = false;
        ESP_LOGI("FaceTiming", "resumed lcd_px=%u/%u lcd_tiles=%u/%u skipped_tiles=%u",
            (unsigned)pass->completed_px, (unsigned)pass->requested_px, (unsigned)pass->completed_tiles,
            (unsigned)pass->requested_tiles, (unsigned)pass->skipped_tiles);
    }
    if (!pass->completed_tiles || pass->skipped_tiles || pass->completed_tiles != pass->requested_tiles) {
        ++window->incomplete_passes;
        timing_previous_complete_us = 0;
        timing_motion_gap = true;
        return;
    }
    if (pass->frame.voice_gaze_sample && deskbot_voice_gaze_lcd_complete)
        deskbot_voice_gaze_lcd_complete(pass->frame.voice_gaze_sample, pass->last_tile_us);
#if DESKBOT_DISPLAY_LAB_TIMING
    deskbot_display_lab_gfx_done(pass->trace, pass->first_tile_us, pass->last_tile_us,
                                 pass->completed_px, pass->completed_tiles);
#endif
    if (timing_previous_complete_us && timing_previous_complete_mode == pass->mode) {
        const uint32_t interval = (uint32_t)(pass->last_tile_us - timing_previous_complete_us);
        timing_record(&window->metrics[Complete], interval);
        if (pass->drew_face && !timing_motion_gap) {
            timing_record(&window->pipeline[ActiveComplete], interval);
            const DeskBotFrameSample *frame = &pass->frame;
            if (frame->frame_id && interval >= 80000) {
                timing_push_slow_frame(pass, interval, elapsed_us);
            }
        }
    }
    timing_motion_gap = !pass->drew_face;
    timing_previous_complete_us = pass->last_tile_us;
    timing_previous_complete_mode = pass->mode;
}

void deskbot_frame_timing_report(void)
{
    const int64_t now = esp_timer_get_time();
    if (!timing_window_start_us) timing_window_start_us = now;
    if (now - timing_window_start_us < 5000000) return;

    // Keep collecting until the diagnostic task consumes the prior snapshot.
    if (__atomic_load_n(&timing_report_pending, __ATOMIC_ACQUIRE)) return;
    memcpy(timing_report_windows, timing_windows, sizeof(timing_windows));
#ifdef ESP_PLATFORM
    timing_report_stack_bytes = (unsigned)uxTaskGetStackHighWaterMark(NULL);
#endif
    __atomic_store_n(&timing_report_pending, 1u, __ATOMIC_RELEASE);
    memset(timing_windows, 0, sizeof(timing_windows));
    timing_window_start_us = now;
}

void deskbot_frame_timing_print_report(void)
{
    if (!__atomic_load_n(&timing_report_pending, __ATOMIC_ACQUIRE)) return;

    static const char *const names[] = {"tick", "advance", "compose", "gfx", "submit", "wait", "lcd_interval"};
    static const char *const pipeline_names[] = {"raster", "ready_queue", "active_lcd_interval"};
    for (unsigned mode = 0; mode < FrameModeCount; ++mode) {
        const TimingWindow *window = &timing_report_windows[mode];
        if (!window->metrics[Render].count && !window->metrics[Advance].count &&
            !window->pipeline[Raster].count && !window->quiet_frames) continue;
        char metrics[320];
        size_t used = 0;
        metrics[0] = '\0';
        for (unsigned metric = 0; metric < MetricCount; ++metric) {
            const Distribution *dist = &window->metrics[metric];
            if (!dist->count) continue;
            int written = snprintf(metrics + used, sizeof(metrics) - used, " %s=%u/%u/%u/%u/%u",
                names[metric], (unsigned)dist->count, (unsigned)(dist->sum / dist->count),
                timing_percentile(dist, 50), timing_percentile(dist, 95), (unsigned)dist->max);
            if (written < 0 || (size_t)written >= sizeof(metrics) - used) break;
            used += (size_t)written;
        }
        ESP_LOGI("FaceTiming", "mode=%s n/mean/p50/p95/max_us%s lcd_px=%u/%u lcd_tiles=%u/%u skipped_tiles=%u incomplete=%u",
            timing_mode_names[mode], metrics, (unsigned)window->completed_px, (unsigned)window->requested_px,
            (unsigned)window->completed_tiles, (unsigned)window->requested_tiles,
            (unsigned)window->skipped_tiles, (unsigned)window->incomplete_passes);
        used = 0;
        metrics[0] = '\0';
        for (unsigned metric = 0; metric < PipelineMetricCount; ++metric) {
            const Distribution *dist = &window->pipeline[metric];
            if (!dist->count) continue;
            int written = snprintf(metrics + used, sizeof(metrics) - used, " %s=%u/%u/%u/%u/%u",
                pipeline_names[metric], (unsigned)dist->count, (unsigned)(dist->sum / dist->count),
                timing_percentile(dist, 50), timing_percentile(dist, 95), (unsigned)dist->max);
            if (written < 0 || (size_t)written >= sizeof(metrics) - used) break;
            used += (size_t)written;
        }
        ESP_LOGI("FacePipeline", "mode=%s n/mean/p50/p95/max_us%s quiet=%u frame_ids=%u/%u stack_free_bytes=%u/%u",
            timing_mode_names[mode], metrics, (unsigned)window->quiet_frames, (unsigned)window->first_frame_id,
            (unsigned)window->last_frame_id, (unsigned)window->worker_stack_bytes, timing_report_stack_bytes);
    }
    __atomic_store_n(&timing_report_pending, 0u, __ATOMIC_RELEASE);
}
