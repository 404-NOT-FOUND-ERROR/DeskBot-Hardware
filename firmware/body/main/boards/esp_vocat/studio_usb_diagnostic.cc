#include "sdkconfig.h"

#if CONFIG_DESKBOT_STUDIO_USB_DIAGNOSTIC_ENABLE
#include "studio_usb_diagnostic.h"
#include "studio_usb_session.h"
#if DESKBOT_FRAME_TIMING
#include "studio_frame_timing.h"
#endif
#if CONFIG_DESKBOT_ROLE_ACTIVATION_ENABLE
#include "studio_role_activation.h"
#endif
#if CONFIG_DESKBOT_STUDIO_CATALOG_ENABLE
#include "studio_catalog_adapter.h"
#endif
#if CONFIG_DESKBOT_STUDIO_EXPRESSION_REQUEST_ENABLE
#include "studio_expression_adapter.h"
#endif
#if CONFIG_DESKBOT_STUDIO_STATE_QUERY_ENABLE
#include "studio_runtime_state.h"
#endif
#include <cerrno>
#include <driver/usb_serial_jtag.h>
#if CONFIG_DESKBOT_STUDIO_CATALOG_ENABLE
#include <esp_attr.h>
#endif
#include <esp_log.h>
#include <esp_timer.h>
#include <fcntl.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <unistd.h>

namespace deskbot_studio_session {
namespace {
Endpoint endpoint;
#if CONFIG_DESKBOT_STUDIO_CATALOG_ENABLE
// Only DiagnosticTask uses this CPU-only response buffer.
EXT_RAM_BSS_ATTR char catalog_reply[deskbot_studio_catalog::kReplyBytes];
#endif
#if CONFIG_ESP_CONSOLE_SECONDARY_USB_SERIAL_JTAG
constexpr char kUsbDevice[] = "/dev/secondary";
#elif CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG
constexpr char kUsbDevice[] = "/dev/usbserjtag";
#else
#error "Studio USB diagnostics require a USB Serial/JTAG console VFS"
#endif
void DiagnosticTask(void*) {
    // The basic VFS always reads without blocking. O_RDONLY preserves its
    // default shared flag. No global mode or console function is changed.
    const int fd = open(kUsbDevice, O_RDONLY);
    if (fd < 0) {
        ESP_LOGW("DeskBotSession", "USB input unavailable: %s (errno=%d)", kUsbDevice, errno);
        vTaskDelete(nullptr);
        return;
    }
    ESP_LOGI("DeskBotSession", "USB input ready: %s", kUsbDevice);
    bool connected = false;
    uint8_t input[64];
#if CONFIG_DESKBOT_STUDIO_CATALOG_ENABLE
    auto& reply = catalog_reply;
#else
    char reply[1024];
#endif
    for (;;) {
        if (usb_serial_jtag_is_driver_installed()) break;
        const auto now = static_cast<uint64_t>(esp_timer_get_time() / 1000);
        const bool online = usb_serial_jtag_is_connected();
        if (!online) {
            if (connected) endpoint.Disconnect();
        } else {
            endpoint.Tick(now);
#if CONFIG_DESKBOT_ROLE_ACTIVATION_ENABLE
            // IDF's basic VFS can return one byte even with a larger buffer.
            // Drain a bounded batch before yielding, including under flood.
            for (size_t read_count = 0, received = 0;
                 read_count < 512 && received < 512; ++read_count) {
                const size_t room = 512 - received;
                const auto count = read(fd, input, room < sizeof(input) ? room : sizeof(input));
                if (count <= 0) break;
                received += static_cast<size_t>(count);
                for (ssize_t i = 0; i < count; ++i) {
                    if (endpoint.Feed(input[i], now, reply, sizeof(reply))) {
                        ESP_LOGI("DeskBotSession", "%s", reply);
                    }
                }
            }
#else
            const auto count = read(fd, input, sizeof(input));
            for (ssize_t i = 0; i < count; ++i) {
                if (endpoint.Feed(input[i], now, reply, sizeof(reply))) {
                    ESP_LOGI("DeskBotSession", "%s", reply);
                }
            }
#endif
        }
        connected = online;
#if DESKBOT_FRAME_TIMING
        if (online) {
            deskbot_frame_trace_poll();
            deskbot_frame_timing_print_slow_frames();
            deskbot_frame_timing_print_report();
        }
#endif
#if defined(DESKBOT_DISPLAY_LAB_ENABLE) && DESKBOT_N32R16_PROFILE
        deskbot_display_lab::PollTiming();
#endif
#if CONFIG_DESKBOT_STUDIO_EXPRESSION_REQUEST_ENABLE
        if (deskbot_studio_expression::Poll(reply, sizeof(reply)))
            ESP_LOGI("DeskBotSession", "%s", reply);
#endif
        vTaskDelay(pdMS_TO_TICKS(10));
    }
    endpoint.Disconnect();
    close(fd);
    ESP_LOGW("DeskBotSession", "USB input owner changed");
    vTaskDelete(nullptr);
}
}  // namespace

void Start(const char* device_hex, const char* boot_hex) {
    if (usb_serial_jtag_is_driver_installed() || !endpoint.Initialize(device_hex, boot_hex)) {
        ESP_LOGW("DeskBotSession", "USB input configuration unavailable");
        return;
    }
#if __has_include("body_network_defaults.local.h")
    endpoint.SetNetworkProvider(deskbot_body_network::Handle);
#if __has_include("head_touch_wifi.local.h") && __has_include("wifi_expression.local.h")
    endpoint.SetCredentialsProvider(deskbot_body_credentials::Handle);
#endif
#endif
#if CONFIG_DESKBOT_STUDIO_CATALOG_ENABLE
    endpoint.SetCatalogProvider(deskbot_studio_catalog::ReadPage);
#endif
#if CONFIG_DESKBOT_STUDIO_STATE_QUERY_ENABLE
    endpoint.SetStateProvider(deskbot_studio_runtime::Read);
#endif
#if CONFIG_DESKBOT_STUDIO_DISPLAY_QUERY_ENABLE
    endpoint.SetDisplayProvider(deskbot_studio_runtime::ReadDisplay);
#endif
#if DESKBOT_N32R16_PROFILE && CONFIG_DESKBOT_STUDIO_COMMON_REQUEST_ENABLE && CONFIG_DESKBOT_ROLE_PLAYER_ENABLE
    endpoint.SetFocusProvider(deskbot_focus::Handle);
#endif
#if CONFIG_DESKBOT_STUDIO_EXPRESSION_REQUEST_ENABLE
    endpoint.SetExpressionHooks(deskbot_studio_expression::AdapterHooks());
#endif
#if CONFIG_DESKBOT_ROLE_ACTIVATION_ENABLE
    endpoint.SetRoleHooks(deskbot_role_activation::AdapterHooks());
#endif
    if (xTaskCreate(DiagnosticTask, "studio_session", 6144, nullptr, 1, nullptr) != pdPASS) {
        ESP_LOGW("DeskBotSession", "session task allocation unavailable");
    }
}
}  // namespace deskbot_studio_session
#endif
