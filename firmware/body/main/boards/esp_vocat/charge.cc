#include "charge.h"

#include <esp_log.h>
#include <esp_timer.h>
#include <freertos/task.h>

namespace {
constexpr char kTag[] = "Battery";
constexpr int kTimeoutMs = 50;
}

Charge::Charge(i2c_master_bus_handle_t bus, uint8_t addr) {
    i2c_device_config_t config{};
    config.dev_addr_length = I2C_ADDR_BIT_LEN_7;
    config.device_address = addr;
    config.scl_speed_hz = 100000;
    if (i2c_master_bus_add_device(bus, &config, &device_) != ESP_OK) {
        ESP_LOGW(kTag, "gauge unavailable on bus");
        return;
    }
    if (xTaskCreatePinnedToCore(TaskFunction, "batterydecTask", 3 * 1024, this, 3, nullptr, 0) != pdPASS) {
        ESP_LOGW(kTag, "gauge task unavailable");
        i2c_master_bus_rm_device(device_);
        device_ = nullptr;
    }
}

bool Charge::ReadWord(uint8_t reg, uint16_t& word) {
    uint8_t bytes[2]{};
    if (i2c_master_transmit_receive(device_, &reg, 1, bytes, sizeof(bytes), kTimeoutMs) != ESP_OK)
        return false;
    word = bytes[0] | (static_cast<uint16_t>(bytes[1]) << 8);
    return true;
}

bool Charge::Identify() {
    // Control(DEVICE_NUMBER), then read MACData. No profile or power writes.
    constexpr uint8_t request[] = {0x00, 0x01, 0x00};
    if (i2c_master_transmit(device_, request, sizeof(request), kTimeoutMs) != ESP_OK) return false;
    vTaskDelay(pdMS_TO_TICKS(20) + 1);
    uint16_t id = 0;
    if (!ReadWord(0x40, id)) return false;
    ESP_LOGI(kTag, "gauge id=0x%04x", unsigned(id));
    return id == deskbot_battery::kDeviceId;
}

deskbot_battery::Sample Charge::SampleGauge() {
    uint16_t mv, flags, current, soc;
    if (!ReadWord(0x08, mv) || !ReadWord(0x0a, flags) ||
        !ReadWord(0x0c, current) || !ReadWord(0x2c, soc)) return {};
    return deskbot_battery::Decode(deskbot_battery::kDeviceId, mv, flags,
                                   static_cast<int16_t>(current), soc, esp_timer_get_time());
}

void Charge::TaskFunction(void* context) {
    auto& gauge = *static_cast<Charge*>(context);
    bool identified = false;
    int last_level = -2;
    bool last_charging = false;
    for (;;) {
        if (!identified) identified = gauge.Identify();
        const auto sample = identified ? gauge.SampleGauge() : deskbot_battery::Sample{};
        portENTER_CRITICAL(&gauge.mux_);
        gauge.latest_ = sample;
        portEXIT_CRITICAL(&gauge.mux_);
        if (sample.level != last_level || sample.charging != last_charging) {
            ESP_LOGI(kTag, "level=%d charging=%u discharging=%u", sample.level,
                     unsigned(sample.charging), unsigned(sample.discharging));
            last_level = sample.level;
            last_charging = sample.charging;
        }
        const int delay_ms = !identified ? 30000 : sample.level < 0 ? 5000 : 1000;
        if (sample.level < 0) identified = false;
        vTaskDelay(pdMS_TO_TICKS(delay_ms));
    }
}

bool Charge::GetBatteryLevel(int& level, bool& charging, bool& discharging) {
    portENTER_CRITICAL(&mux_);
    const auto sample = latest_;
    portEXIT_CRITICAL(&mux_);
    if (!sample.Fresh(esp_timer_get_time())) return false;
    level = sample.level;
    charging = sample.charging;
    discharging = sample.discharging;
    return true;
}
