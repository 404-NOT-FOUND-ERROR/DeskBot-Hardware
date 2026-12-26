#pragma once

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

// GFX collects samples. The USB diagnostic task prints completed windows.
enum DeskBotFrameMode { FrameOther, FrameIdle, FrameListening, FrameSpeaking, FrameTransition, FrameModeCount };
enum DeskBotTraceLane { TraceGfx, TraceLcd, TraceRaster, TraceStatus, TraceSubtitle, TraceLaneCount };
enum DeskBotTracePhase {
    TraceDone, TraceLock, TraceTimers, TraceLayout, TraceDraw, TraceFlush, TraceSubmit, TraceApply,
    TraceWait, TraceDrain
};
void deskbot_frame_trace_mark(enum DeskBotTraceLane lane, enum DeskBotTracePhase phase);
void deskbot_frame_trace_poll(void);
void deskbot_frame_timing_set_mode(enum DeskBotFrameMode mode);
void deskbot_frame_timing_begin(void);
void deskbot_frame_timing_pose(int64_t start_us, uint32_t advance_us, bool resumed, bool transition);
void deskbot_frame_timing_worker(uint32_t frame_id, uint32_t raster_us, uint32_t queue_us,
                                 uint32_t stack_free_bytes, bool transition);
enum DeskBotGfxWaitKind { GfxWaitNone, GfxWaitDelay, GfxWaitYield };

typedef struct {
    int32_t lcd_to_report_us, report_to_wait_us;
    uint32_t report_us, ticks, elapsed_us, return_to_loop_us;
    enum DeskBotGfxWaitKind kind;
} DeskBotGfxWait;

typedef struct {
    int64_t lock_start_us, lock_acquired_us, timer_start_us;
    DeskBotGfxWait previous_wait;
    uint32_t id;
} DeskBotGfxPass;

DeskBotGfxPass deskbot_frame_timing_gfx_pass(void);

typedef struct {
    int64_t ready_us, promoted_us, damage_done_us;
    uint32_t frame_id, raster_us, promote_us, stack_free_bytes;
    DeskBotGfxPass gfx;
    int64_t face_tick_us;
    int64_t worker_due_us, worker_start_us, worker_draw_us;
    uint64_t voice_gaze_sample;
} DeskBotFrameSample;

void deskbot_frame_timing_draw(const DeskBotFrameSample *sample, int64_t started_us);
void deskbot_frame_timing_damage(bool has_damage, bool transition);
void deskbot_frame_timing_compose(uint32_t elapsed_us, bool transition);
void deskbot_frame_timing_lcd(uint32_t submit_us, uint32_t wait_us);
void deskbot_frame_timing_tile(uint32_t pixels, bool submitted, bool completed, int64_t finished_us);
void deskbot_frame_timing_pass(uint32_t elapsed_us);
void deskbot_frame_timing_report(void);
void deskbot_frame_timing_print_slow_frames(void);
void deskbot_frame_timing_print_report(void);

#ifdef __cplusplus
}
#endif
