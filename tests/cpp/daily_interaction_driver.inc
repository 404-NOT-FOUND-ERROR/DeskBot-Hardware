// Included by the host role-player harness. Time and IO are supplied by the test.
namespace daily_interaction {
#include "daily_interaction_types.inc"

constexpr char TAG[] = "DailyInteraction";
unsigned wake_requests = 0;
unsigned abort_requests = 0;
unsigned touch_reports = 0;
uint64_t last_touch_ms = 0;
uint32_t frame_hash = 0;
uint32_t response_random = 0;
uint32_t page_revision = 1, application_revision = 1;
bool home_page = true;
bool on_reminder = false, locked = false;
unsigned chimes = 0;
std::function<void()> during_open, during_chime;
void RunOnce(std::function<void()>& hook) {
    auto callback = std::move(hook);
    hook = {};
    if (callback) callback();
}
namespace Lang::Sounds { constexpr char OGG_POPUP[] = "popup"; }
namespace reminder {
constexpr int DESKBOT_CLOCK_ALARM_COUNT = 2;
constexpr char UI_BRIDGE_PAGE_HOME[] = "home", PAGE_TIME_UP[] = "due";
using lv_event_t = int;
int esp_lv_adapter_lock(int) { assert(!locked); locked = true; return ESP_OK; }
void esp_lv_adapter_unlock() { assert(locked); locked = false; }
const char* ui_bridge_get_current_page() { return home_page ? UI_BRIDGE_PAGE_HOME : on_reminder ? PAGE_TIME_UP : "menu"; }
void main_ui_switch_page(const char* page) {
    on_reminder = !strcmp(page, PAGE_TIME_UP);
    home_page = !strcmp(page, UI_BRIDGE_PAGE_HOME);
    ++page_revision;
    deskbot_role::SetBlocked(&handle, deskbot_role::Block::Menu, !home_page);
}
void Render() {}
}

namespace Lang::Strings {
constexpr char STANDBY[] = "standby";
constexpr char CONNECTING[] = "connecting";
constexpr char LISTENING[] = "listening";
constexpr char SPEAKING[] = "speaking";
constexpr char ERROR[] = "error";
}

enum { EMOTE_MGR_EVT_LISTEN, EMOTE_MGR_EVT_IDLE, EMOTE_MGR_EVT_SPEAK, EMOTE_MGR_EVT_SET };
constexpr const char* display_events[] = {"listening", "idle", "speaking", "settings"};
int display_event = EMOTE_MGR_EVT_IDLE;
void emote_set_event_msg(emote_handle_t, int event, const char*) { display_event = event; }
const char* esp_err_to_name(esp_err_t) { return "player error"; }
uint32_t esp_random() { return response_random; }

class EmoteDisplay {
public:
    emote_handle_t GetEmoteHandle() const { return emote_handle_; }
    void SetEmotion(const char* emotion);
    void ReplayEmotion(const char* emotion);
    void SetStatus(const char* status);
    void StatusEvent(int event, const char* content) { emote_set_event_msg(emote_handle_, event, content); }
    void SetChatMessage(const char*, const char*) {}
private:
    void ApplyEmotion(const char* emotion, bool replay);
    emote_handle_t emote_handle_ = &handle;
};

namespace emote { using ::daily_interaction::EmoteDisplay; }

class Board {
public:
    static Board& GetInstance() { static Board board; return board; }
    EmoteDisplay* GetDisplay() { return &display_; }
    Board* GetLed() { return this; }
    void OnStateChanged() {}
    void SetPowerSaveMode(bool) {}
private:
    EmoteDisplay display_;
};

class DeviceStateEventManager {
public:
    static DeviceStateEventManager& GetInstance() { static DeviceStateEventManager manager; return manager; }
    void PostStateChangeEvent(DeviceState, DeviceState) { ++application_revision; }
};

constexpr const char* STATE_STRINGS[] = {
    "unknown", "starting", "wifi", "idle", "connecting", "listening",
    "speaking", "upgrading", "activating", "audio-test", "fatal"
};

struct SystemInfo {
    static void LogHeapPhase(const char*) {}
};

struct AudioService {
    void EncodeWakeWord() {}
    void EnableAudioTesting(bool) {}
    void EnableWakeWordDetection(bool) {}
    void EnableVoiceProcessing(bool enabled) { processor_running = enabled; }
    bool IsAudioProcessorRunning() const { return processor_running; }
    bool IsAfeWakeWord() const { return true; }
    void ResetDecoder() {}
    void SetReplySession(uint32_t session) {
        reply_session_ = session;
        reply_started_ = false;
        reply_stopped_ = false;
    }
    bool BeginReply(uint32_t session) {
        if (!session || session != reply_session_) return false;
        reply_started_ = true;
        reply_stopped_ = false;
        return true;
    }
    void MarkReplyEnd(uint32_t session, int64_t) {
        if (session == reply_session_ && reply_started_) reply_stopped_ = true;
    }
    bool FinishReply() { return !reply_started_ || reply_stopped_; }
    const uint8_t* PopWakeWordPacket() { return nullptr; }
    bool processor_running = false;
private:
    uint32_t reply_session_ = 0;
    bool reply_started_ = false;
    bool reply_stopped_ = false;
};

struct Protocol {
    bool IsAudioChannelOpened() const { return open; }
    bool OpenAudioChannel() { assert(!locked); RunOnce(during_open); open = true; return true; }
    void CloseAudioChannel(bool notify_peer = true) {
        if (!open) return;
        open = false;
        close_requested = notify_peer;
        ++closes;
    }
    void SendWakeWordDetected(const std::string&) { ++wake_requests; }
    void SendAudio(const uint8_t*) {}
    void SendStartListening(ListeningMode) {}
    void SendAbortSpeaking(AbortReason) { ++abort_requests; }
    bool open = false;
    bool close_requested = false;
    unsigned closes = 0;
};

constexpr int kAecOff = 0;
class Application {
public:
    static Application& GetInstance() { static Application app; return app; }
    DeviceState GetDeviceState() const { return device_state_; }
    bool AudioChannelOpen() const { return transport_.IsAudioChannelOpened(); }
    void StartListening();
    void PlaySound(const char*) { assert(!locked); ++chimes; RunOnce(during_chime); }
    // The guard runs on the app queue, then again after a blocking connection.
    void WakeWordInvoke(const std::string& wake_word, std::function<bool(bool after_open)> guard);
    void ReceiveJson(const cJSON* root);
    void AudioClosed() { transport_.open = false; OnAudioChannelClosed(); }
    void MarkSpeechProgress() { speech_progress_watchdog_.Mark(esp_timer_get_time()); }
    void CheckSpeechProgress();
    void Redial() { CloseAudioChannel(false); HandleVoiceWake("wake"); }
    unsigned AudioCloses() const { return transport_.closes; }
    bool NotifiedPeer() const { return transport_.close_requested; }
    void Schedule(std::function<void()> work) { pending_.push_back(std::move(work)); }
    void RunScheduled() {
        auto pending = std::move(pending_);
        pending_.clear();
        for (auto& work : pending) work();
        if (reply_stop_pending_ && audio_service_.FinishReply()) {
            SetDeviceState(listening_mode_ == kListeningModeManualStop ? kDeviceStateIdle : kDeviceStateListening);
        }
    }
private:
    void HandleVoiceWake(const std::string& wake_word, const std::function<bool(bool)>& guard = {});
    bool OpenAudioChannel();
    bool IsCurrentAudioSession(uint32_t generation) const;
    void CloseAudioChannel(bool notify_peer = true);
    void OnAudioChannelClosed();
    void SetListeningMode(ListeningMode mode);
    void SetDeviceState(DeviceState state);
    void AbortSpeaking(AbortReason reason);
    std::vector<std::function<void()>> pending_;
    AudioService audio_service_;
    Protocol transport_;
    Protocol* protocol_ = &transport_;
    std::atomic<bool> audio_session_open_{false};
    std::atomic<uint32_t> audio_session_generation_{0};
    std::atomic<uint32_t> speech_packets_received_{0};
    std::atomic<uint32_t> speech_packets_queued_{0};
    SpeechProgressWatchdog speech_progress_watchdog_;
    DeviceState device_state_ = kDeviceStateIdle;
    ListeningMode listening_mode_ = kListeningModeAutoStop;
    int aec_mode_ = kAecOff;
    bool aborted_ = false;
    bool reply_stop_pending_ = false;
    int clock_ticks_ = 0;
};

namespace deskbot_studio_runtime {
using ::deskbot_studio_runtime::Page;
using ::deskbot_studio_runtime::Phase;
using ::deskbot_studio_runtime::Snapshot;

Snapshot Read() {
    return {
        {application_revision, static_cast<uint8_t>(Application::GetInstance().GetDeviceState()), Phase::Settled},
        {page_revision, static_cast<uint8_t>(home_page ? Page::Home : Page::Other), Phase::Settled},
    };
}
}

#define CONFIG_DESKBOT_STUDIO_RUNTIME_SNAPSHOT_ENABLE 1
#include "interaction_ticket.h"
#undef CONFIG_DESKBOT_STUDIO_RUNTIME_SNAPSHOT_ENABLE

enum button_event_t { BUTTON_PRESS_DOWN, BUTTON_PRESS_UP, BUTTON_SINGLE_CLICK };
using button_handle_t = button_event_t*;
button_event_t iot_button_get_event(button_handle_t event) { return *event; }
namespace deskbot_head_touch_wifi {
void Observe(uint64_t now_ms) { ++touch_reports; last_touch_ms = now_ms; }
}

class BaseControl {
public:
    void ReceiveAlive();
    static void HeartbeatCheckTimerCallback(void* context);
    bool Online() const { return vocat_base_online_; }
    unsigned Disconnects() const { return event_journal_.disconnects; }
private:
    static constexpr int64_t HEARTBEAT_TIMEOUT_MS = daily_interaction::HEARTBEAT_TIMEOUT_MS;
    bool vocat_base_online_ = false;
    int64_t last_heartbeat_time_ = 0;
    struct {
        unsigned disconnects = 0;
        bool NotifyDisconnected(uint64_t, uint64_t) { ++disconnects; return true; }
    } event_journal_;
};
BaseControl base;

#define ESP_LOGD(...) catalog_log(__VA_ARGS__)
#define ESP_LOGE(...) catalog_log(__VA_ARGS__)
#define ESP_LOGW(...) catalog_log(__VA_ARGS__)
// The extracted firmware callbacks use ESP-IDF's warning settings.
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-parameter"
#ifdef __clang__
#pragma clang diagnostic ignored "-Wunused-lambda-capture"
#endif
#include "daily_interaction_inputs.inc"
#pragma GCC diagnostic pop
#undef ESP_LOGD
#undef ESP_LOGE
#undef ESP_LOGW

bool RunInput(const std::string& command) {
    auto& app = Application::GetInstance();
    if (command == "touch-down" || command == "touch-up") {
        auto event = command == "touch-down" ? BUTTON_PRESS_DOWN : BUTTON_PRESS_UP;
        touch_btn_event_cb(&event, nullptr);
    } else if (command.compare(0, 13, "touch-random:") == 0) {
        response_random = std::stoul(command.substr(13));
    } else if (command == "timer-due") {
        reminder::Enqueue({reminder::kTimer, 12, false});
    } else if (command == "alarm-due") {
        reminder::Enqueue({0, 480, false});
    } else if (command == "dismiss") {
        reminder::Stop(nullptr);
    } else if (command == "cancel-alarm") {
        reminder::Cancel(0, true);
    } else if (command == "stop-on-open") {
        during_open = [] { reminder::Stop(nullptr); };
    } else if (command == "stop-on-chime") {
        during_chime = [] { reminder::Stop(nullptr); };
    } else if (command == "menu-on-open") {
        during_open = [] { reminder::main_ui_switch_page("menu"); };
    } else if (command == "slow-open") {
        during_open = [] { simulated_us += 5100000; };
    } else if (command == "base-alive") {
        base.ReceiveAlive();
    } else if (command == "base-check") {
        base.HeartbeatCheckTimerCallback(&base);
    } else if (command == "audio-closed") {
        app.AudioClosed();
    } else if (command == "speech-progress") {
        app.MarkSpeechProgress();
    } else if (command == "check-speech") {
        app.CheckSpeechProgress();
    } else if (command == "redial") {
        app.Redial();
    } else if (command == "manual-listen") {
        app.StartListening();
    } else if (command == "app-pump") {
        app.RunScheduled();
    } else if (command == "tts-start" || command == "tts-stop" || command.rfind("llm:", 0) == 0) {
        auto* json = cJSON_CreateObject();
        assert(json);
        const bool emotion = command.rfind("llm:", 0) == 0;
        assert(cJSON_AddStringToObject(json, "type", emotion ? "llm" : "tts"));
        assert(cJSON_AddStringToObject(json, emotion ? "emotion" : "state", command.c_str() + 4));
        app.ReceiveJson(json);
        cJSON_Delete(json);
    } else {
        return false;
    }
    return true;
}

void RecordFrame(const uint16_t (&pixels)[360]) {
    frame_hash = 2166136261u;
    for (auto pixel : pixels) frame_hash = (frame_hash ^ pixel) * 16777619u;
}

void PrintInputState() {
    std::cout << "\"application\":\"" << STATE_STRINGS[Application::GetInstance().GetDeviceState()]
              << "\",\"display_event\":\"" << display_events[display_event] << "\",\"wake_requests\":" << wake_requests
              << ",\"chimes\":" << chimes << ",\"reminder\":" << reminder::current.index
              << ",\"queued_reminders\":" << reminder::length << ",\"home\":" << (home_page ? "true" : "false")
              << ",\"abort_requests\":" << abort_requests
              << ",\"audio_open\":" << (Application::GetInstance().AudioChannelOpen() ? "true" : "false")
              << ",\"audio_closes\":" << Application::GetInstance().AudioCloses()
              << ",\"notified_peer\":" << (Application::GetInstance().NotifiedPeer() ? "true" : "false")
              << ",\"touch_reports\":" << touch_reports << ",\"last_touch_ms\":" << last_touch_ms
              << ",\"base_online\":" << (base.Online() ? "true" : "false")
              << ",\"base_disconnects\":" << base.Disconnects() << ",\"frame_hash\":" << frame_hash << ",";
}
}  // namespace daily_interaction
