#include <stdint.h>

static uint64_t completed_sample;
static int64_t completed_at_us;

void deskbot_voice_gaze_lcd_complete(uint64_t sample, int64_t completed_us) {
    completed_sample = sample;
    completed_at_us = completed_us;
}

void deskbot_voice_gaze_lcd_clear(void) {
    completed_sample = 0;
    completed_at_us = 0;
}

int deskbot_voice_gaze_lcd_read(uint64_t* sample, int64_t* completed_us) {
    *sample = completed_sample;
    *completed_us = completed_at_us;
    return completed_sample != 0;
}
