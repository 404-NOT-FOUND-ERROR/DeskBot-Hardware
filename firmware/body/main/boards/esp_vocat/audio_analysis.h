#ifndef AUDIO_ANALYSIS_H
#define AUDIO_ANALYSIS_H

#include "sdkconfig.h"
#include "beat_detection.h"
#include "beat_detection_config.h"
#include "audio_doa_app.h"
#if CONFIG_DESKBOT_ROLE_PLAYER_ENABLE && DESKBOT_FACE_RASTER
#include "studio_live_gaze.h"
#include <esp_timer.h>
#include <freertos/FreeRTOS.h>
#include <atomic>
#endif
#include <sys/socket.h>
#include <netinet/in.h>

enum class AudioAnalysisMode {
    BEAT_DETECTION,  // 鼓点检测，跟着音乐跳舞
    DOA_FOLLOW,      // DOA 人声音跟随模式
    DISABLED         // 禁用
};

class AudioAnalysis {
public:
    AudioAnalysis();
    ~AudioAnalysis();

    void Initialize();

    // Callback setup methods
    void SetAfeDataProcessCallback();
    void SetVadStateChangeCallback();
    void SetAudioDataProcessedCallback();

    // Mode control
    void SetMode(AudioAnalysisMode mode);
    AudioAnalysisMode GetMode() const
    {
        return mode_;
    }

    // Beat detection
    beat_detection_handle_t GetBeatDetectionHandle() const
    {
        return beat_detection_handle_;
    }

    // Audio DOA
    audio_doa_app_handle_t GetDoaApp()
    {
        return doa_app_handle_;
    }

private:
    // Mode
    AudioAnalysisMode mode_ = AudioAnalysisMode::DOA_FOLLOW;

    // Beat detection
    beat_detection_handle_t beat_detection_handle_;
    static void BeatDetectionResultCallback(beat_detection_result_t result, void *ctx);

    // Audio DOA
    audio_doa_app_handle_t doa_app_handle_;
    static void DoaTrackerResultCallback(float angle, void *ctx);
#if CONFIG_DESKBOT_ROLE_PLAYER_ENABLE && DESKBOT_FACE_RASTER
    static void VoiceDirectionCallback(float angle, void *ctx);
    static void VoiceTurnTimerCallback(void *ctx);
    struct VoiceTurn {
        float angle = 0;
        uint32_t point = 0, page = 0, application = 0, epoch = 0;
        int64_t earliest_sample_us = 0, deadline_us = 0;
        uint32_t sequence = 0;
    };
    VoiceTurn voice_turn_;
    portMUX_TYPE voice_turn_lock_ = portMUX_INITIALIZER_UNLOCKED;
    esp_timer_handle_t voice_turn_timer_ = nullptr;
    deskbot_face::VoiceGaze voice_gaze_;
    uint32_t gaze_page_ = 0, gaze_application_ = 0;
    std::atomic<uint32_t> turn_sequence_{0};
    // Odd epochs mean VAD is active. The DOA task owns the direction filter.
    std::atomic<uint32_t> voice_epoch_{0};
#endif

    // Internal handlers
    void OnAfeDataProcessed(const int16_t* audio_data, size_t total_bytes);
    void OnVadStateChange(bool speaking);
    void OnAudioDataProcessed(const int16_t* audio_data, size_t bytes_per_channel, size_t channels);
};

#endif // AUDIO_ANALYSIS_H
