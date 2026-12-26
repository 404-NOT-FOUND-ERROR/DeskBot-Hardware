#pragma once

#include "customer_ui/interaction_policy.h"
#include <esp_timer.h>
#if CONFIG_DESKBOT_STUDIO_RUNTIME_SNAPSHOT_ENABLE
#include "studio_runtime_state.h"
#endif

namespace deskbot_daily {
inline deskbot_interaction::Ticket Capture(bool home) {
    const auto ms = static_cast<uint32_t>(esp_timer_get_time() / 1000);
#if CONFIG_DESKBOT_STUDIO_RUNTIME_SNAPSHOT_ENABLE
    using namespace deskbot_studio_runtime;
    const auto state = Read();
    const bool page = state.page.phase == Phase::Settled &&
        state.page.value == static_cast<uint8_t>(home ? Page::Home : Page::Other);
    const bool idle = state.application.phase == Phase::Settled &&
        state.application.value == kDeviceStateIdle;
    return {ms, page ? state.page.revision : 0u, idle ? state.application.revision : 0u, home};
#else
    // The stock configuration has no revision store. Preserve its idle check.
    return {ms, 1, Application::GetInstance().GetDeviceState() == kDeviceStateIdle ? 1u : 0u, home};
#endif
}
}  // namespace deskbot_daily
