// Included by gfx_render.c in the single-display DeskBot build.
#include "freertos/idf_additions.h"

typedef struct {
    gfx_core_context_t *context;
    int x1, y1, x2, y2;
    const void *pixels;
} DeskBotFlush;

static DeskBotFlush deskbot_flush;
static TaskHandle_t deskbot_flush_task;
static gfx_core_context_t *deskbot_flush_owner;

static void deskbot_wait_for_flush(gfx_core_context_t *ctx)
{
    deskbot_frame_trace_mark(TraceGfx, TraceFlush);
    if (!(xEventGroupWaitBits(ctx->sync.event_group, WAIT_FLUSH_DONE, pdTRUE, pdFALSE,
                             pdMS_TO_TICKS(500)) & WAIT_FLUSH_DONE)) {
        ESP_LOGW(TAG, "LCD tile still pending after 500 ms");
        xEventGroupWaitBits(ctx->sync.event_group, WAIT_FLUSH_DONE, pdTRUE, pdFALSE, portMAX_DELAY);
    }
}

static void deskbot_flush_worker(void *arg)
{
    (void)arg;
    for (;;) {
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        const DeskBotFlush job = deskbot_flush;
        // The callback holds the adapter's mutex through actual LCD completion.
        // Its final notification makes this buffer reusable by the GFX task.
        job.context->callbacks.flush_cb(job.context, job.x1, job.y1, job.x2, job.y2, job.pixels);
    }
}

void deskbot_emote_pipeline_start(gfx_core_context_t *ctx)
{
    if (deskbot_flush_owner || !ctx->disp.buf2 || !ctx->callbacks.flush_cb) return;
    if (xTaskCreatePinnedToCoreWithCaps(deskbot_flush_worker, "emote_lcd", 4096, NULL,
            uxTaskPriorityGet(NULL) + 1, &deskbot_flush_task, xPortGetCoreID(),
            MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT) == pdPASS) {
        deskbot_flush_owner = ctx;
        ESP_LOGI(TAG, "DeskBot LCD pipeline ready");
    } else {
        ESP_LOGW(TAG, "DeskBot LCD pipeline allocation failed, using synchronous display");
    }
}

void deskbot_emote_pipeline_stop(gfx_core_context_t *ctx)
{
    if (deskbot_flush_owner != ctx) return;
    vTaskDeleteWithCaps(deskbot_flush_task);
    deskbot_flush_task = NULL;
    deskbot_flush_owner = NULL;
}
