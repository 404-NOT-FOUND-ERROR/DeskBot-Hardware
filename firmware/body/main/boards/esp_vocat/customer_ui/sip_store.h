#pragma once

#include <atomic>

#include "nvs.h"
#include "sip_counter.h"

namespace deskbot_sip {

inline constexpr char kNamespace[] = "deskbot_sip";
inline constexpr char kKey[] = "cups";

// One waiting value per scheduled task. Only the application thread writes NVS.
class PendingSave {
 public:
    // The first tap schedules the task. Later taps update its payload.
    bool Offer(uint32_t cups) { return next_.exchange(cups) == kEmpty; }
    // Reopen the slot before doing I/O so a new tap can schedule the next write.
    uint32_t Take() { return next_.exchange(kEmpty); }
    bool Empty() const { return next_.load() == kEmpty; }

 private:
    static constexpr uint32_t kEmpty = UINT32_MAX;  // The counter holds 0..9999.
    std::atomic<uint32_t> next_{kEmpty};
};

inline esp_err_t LoadCount(Counter& counter) {
    nvs_handle_t handle;
    uint32_t value = 0;
    auto result = nvs_open(kNamespace, NVS_READONLY, &handle);
    if (result == ESP_OK) {
        result = nvs_get_u32(handle, kKey, &value);
        nvs_close(handle);
    }
    if (result == ESP_ERR_NVS_NOT_FOUND) return counter.Restore(0) ? ESP_OK : ESP_FAIL;
    if (result != ESP_OK) return result;
    return counter.Restore(value) ? ESP_OK : ESP_FAIL;
}

inline esp_err_t SaveCount(uint32_t cups) {
    nvs_handle_t handle;
    auto result = nvs_open(kNamespace, NVS_READWRITE, &handle);
    if (result != ESP_OK) return result;
    result = nvs_set_u32(handle, kKey, cups);
    if (result == ESP_OK) result = nvs_commit(handle);
    nvs_close(handle);
    return result;
}

}  // namespace deskbot_sip
