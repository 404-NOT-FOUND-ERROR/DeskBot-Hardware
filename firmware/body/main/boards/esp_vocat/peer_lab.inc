constexpr char kMode[] = "peer";
constexpr unsigned kSampleGapMs = 80;
constexpr unsigned kSendIntervalMs = 240;
constexpr unsigned kQueueDepth = 16;
constexpr uint8_t kBroadcastAddress[] = {255, 255, 255, 255, 255, 255};

struct PeerPacket {
    uint32_t run;
    uint32_t id;
    unsigned time_ms;
    int rssi;
};

StaticQueue_t peer_queue_storage;
alignas(PeerPacket) uint8_t peer_packets[kQueueDepth * sizeof(PeerPacket)];
QueueHandle_t peer_queue = nullptr;
portMUX_TYPE peer_receive_lock = portMUX_INITIALIZER_UNLOCKED;
uint32_t receive_run = 0;
unsigned receive_started_ms = 0;
unsigned last_packet_ms = 0;
unsigned dropped_packets = 0;
std::atomic<uint32_t> active_run{0};
std::atomic<uint32_t> played_run{0};
bool peer_shutdown_failed = false;

void PeerStage(const char* stage, int status) {
    ESP_LOGI(kTag, "peer_stage id=%s stage=%s status=%d", request, stage, status);
}

void ReceivePeer(const esp_now_recv_info_t* info, const uint8_t* data, int length) {
    if (!info || !info->rx_ctrl || !info->des_addr || info->rx_ctrl->rssi > 0 ||
        std::memcmp(info->des_addr, kBroadcastAddress, sizeof(kBroadcastAddress))) return;
    const uint32_t id = deskbot_peer::ReadPacket(data, length > 0 ? static_cast<size_t>(length) : 0);
    if (!id) return;

    PeerPacket packet{};
    const unsigned now = NowMs();
    portENTER_CRITICAL(&peer_receive_lock);
    const unsigned elapsed = now - receive_started_ms;
    if (receive_run && id != receive_run && elapsed < kDurationMs &&
        elapsed - last_packet_ms >= kSampleGapMs) {
        packet = {receive_run, id, elapsed, info->rx_ctrl->rssi};
        last_packet_ms = elapsed;
    }
    portEXIT_CRITICAL(&peer_receive_lock);
    if (packet.run && xQueueSend(peer_queue, &packet, 0) != pdTRUE) {
        portENTER_CRITICAL(&peer_receive_lock);
        if (receive_run == packet.run) ++dropped_packets;
        portEXIT_CRITICAL(&peer_receive_lock);
    }
}

bool HomeIdle(const deskbot_studio_runtime::Snapshot& state) {
    using deskbot_studio_runtime::Page;
    using deskbot_studio_runtime::Phase;
    return state.page.phase == Phase::Settled && state.page.value == static_cast<uint8_t>(Page::Home) &&
           state.application.phase == Phase::Settled && state.application.value == kDeviceStateIdle;
}

void ScheduleGreeting(uint32_t local_id, uint32_t peer_id) {
    const auto origin = deskbot_studio_runtime::Read();
    if (!HomeIdle(origin)) return;
    const unsigned choice = local_id < peer_id ? 0 : 1;
    Application::GetInstance().Schedule([origin, local_id, choice]() {
        const auto current = deskbot_studio_runtime::Read();
        if (active_run.load() != local_id || stop_requested.load() ||
            current.page.revision != origin.page.revision ||
            current.application.revision != origin.application.revision) return;
        auto* display = dynamic_cast<emote::EmoteDisplay*>(Board::GetInstance().GetDisplay());
        if (!display) return;
        if (const auto* played = deskbot_role::PlayIdleReaction(display->GetEmoteHandle(), choice)) {
            ESP_LOGI(kTag, "peer_reaction=%s", played);
        } else {
            const char* fallback = choice == 0 ? "happy" : "winking";
            display->SetEmotion(fallback);
            ESP_LOGI(kTag, "peer_fallback_reaction=%s", fallback);
        }
        if (display)
            played_run.store(local_id);
    });
}

Capture Sample() {
    if (peer_shutdown_failed) return {"peer_restart_required"};
    if (!HomeIdle(deskbot_studio_runtime::Read())) return {"peer_home_idle_required"};
    wifi_ap_record_t ap{};
    if (esp_wifi_sta_get_ap_info(&ap) != ESP_OK) return {"wifi_disconnected"};
    PeerStage("channel", ap.primary);

    if (!peer_queue)
        peer_queue = xQueueCreateStatic(kQueueDepth, sizeof(PeerPacket), peer_packets, &peer_queue_storage);
    xQueueReset(peer_queue);
    const uint32_t random_id = esp_random();
    const uint32_t local_id = random_id ? random_id : 1;
    ESP_LOGI(kTag, "peer_stage id=%s stage=local status=%u", request, unsigned(local_id));

    const auto initialized = esp_now_init();
    PeerStage("init", initialized);
    if (initialized != ESP_OK) return {"peer_init_failed"};
    esp_now_peer_info_t broadcast{};
    std::memcpy(broadcast.peer_addr, kBroadcastAddress, sizeof(kBroadcastAddress));
    broadcast.ifidx = WIFI_IF_STA;
    // Channel zero uses the station's current channel without changing it.
    auto radio = esp_now_add_peer(&broadcast);
    if (radio == ESP_OK) radio = esp_now_register_recv_cb(ReceivePeer);
    PeerStage("radio", radio);

    Capture result;
    if (radio == ESP_OK) {
        const unsigned started = NowMs();
        const auto beacon = deskbot_peer::Packet(local_id);
        deskbot_peer::Encounter encounter(local_id);
        played_run.store(0);
        active_run.store(local_id);
        portENTER_CRITICAL(&peer_receive_lock);
        receive_run = local_id;
        receive_started_ms = started;
        last_packet_ms = 0u - kSampleGapMs;
        dropped_packets = 0;
        portEXIT_CRITICAL(&peer_receive_lock);

        bool recognized = false;
        unsigned next_send_ms = 0;
        while (Sampling(started)) {
            if (!HomeIdle(deskbot_studio_runtime::Read())) {
                result.reason = "interaction_active";
                break;
            }
            const unsigned elapsed = NowMs() - started;
            if (elapsed >= next_send_ms) {
                next_send_ms = elapsed + kSendIntervalMs;
                if (esp_now_send(kBroadcastAddress, beacon.data(), beacon.size()) != ESP_OK) ++result.errors;
            }
            PeerPacket packet{};
            if (xQueueReceive(peer_queue, &packet, pdMS_TO_TICKS(40)) != pdTRUE || packet.run != local_id) continue;
            ESP_LOGI(kTag, "sample id=%s t_ms=%u peer=%u rssi=%d",
                     request, packet.time_ms, unsigned(packet.id), packet.rssi);
            ++result.samples;
            if (encounter.Observe(packet.id, packet.rssi, packet.time_ms)) {
                recognized = true;
                ESP_LOGI(kTag, "peer_stage id=%s stage=near status=%u", request, unsigned(packet.id));
                ScheduleGreeting(local_id, packet.id);
            }
        }
        active_run.store(0);
        portENTER_CRITICAL(&peer_receive_lock);
        receive_run = 0;
        result.dropped = dropped_packets;
        portEXIT_CRITICAL(&peer_receive_lock);
        if (recognized) PeerStage("greeting", played_run.load() == local_id ? 1 : 0);
    } else {
        result.reason = "peer_radio_failed";
    }

    // Deinitialization removes the broadcast peer and its receive callback.
    const auto stopped = esp_now_deinit();
    PeerStage("stop", stopped);
    peer_shutdown_failed = stopped != ESP_OK;
    if (peer_shutdown_failed) {
        result.reason = "peer_stop_failed";
    } else if (radio == ESP_OK) {
        wifi_ap_record_t current{};
        if (esp_wifi_sta_get_ap_info(&current) != ESP_OK || current.primary != ap.primary ||
            std::memcmp(current.bssid, ap.bssid, sizeof(ap.bssid))) result.reason = "wifi_changed";
    }
    return result;
}
