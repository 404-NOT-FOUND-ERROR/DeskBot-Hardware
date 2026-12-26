#ifdef DESKBOT_SENSOR_LAB_ENABLE

#include "sensor_lab.h"
#include "sdkconfig.h"

#include <atomic>
#include <cstdint>
#include <cstring>
#include <esp_heap_caps.h>
#include <esp_log.h>
#include <esp_timer.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>

#if defined(DESKBOT_SENSOR_LAB_IMU)
#include "config.h"
#include <bmi270_api.h>
#include <driver/i2c_master.h>
#elif defined(DESKBOT_SENSOR_LAB_PEER)
#include "application.h"
#include "board.h"
#include "display/emote_display.h"
#include "peer_presence.h"
#include "studio_role_player.h"
#include "studio_runtime_state.h"
#include <esp_now.h>
#include <esp_random.h>
#include <esp_wifi.h>
#include <freertos/idf_additions.h>
#include <freertos/queue.h>
#else
#include <esp_attr.h>
#include <esp_csi_gain_ctrl.h>
#include <esp_netif.h>
#include <esp_wifi.h>
#include <freertos/idf_additions.h>
#include <freertos/queue.h>
#include <ping/ping_sock.h>

#if !CONFIG_ESP_WIFI_CSI_ENABLED
#error "The CSI experiment requires Wi-Fi CSI in the effective SDK configuration"
#endif
#endif

namespace deskbot_sensor_lab {
namespace {
constexpr char kTag[] = "SensorLab";
#if defined(DESKBOT_SENSOR_LAB_PEER)
constexpr unsigned kDurationMs = 7000;
#else
constexpr unsigned kDurationMs = 18000;
#endif
std::atomic<bool> busy{false};
std::atomic<bool> stop_requested{false};
char request[97];

unsigned NowMs() {
    return static_cast<unsigned>(esp_timer_get_time() / 1000);
}

bool Sampling(unsigned started) {
    return !stop_requested.load() && NowMs() - started < kDurationMs;
}

unsigned InternalFree() {
    return static_cast<unsigned>(heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT));
}

unsigned LargestDma() {
    return static_cast<unsigned>(heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_DMA));
}

struct Capture {
    const char* reason = "completed";
    unsigned samples = 0;
    unsigned errors = 0;
    unsigned dropped = 0;
};

#if defined(DESKBOT_SENSOR_LAB_IMU)
constexpr char kMode[] = "imu";
constexpr uint32_t kImuBusHz = 100000;
constexpr int kProbeTimeoutMs = 25;

int ReportImuStage(const char* stage, int status) {
    ESP_LOGI(kTag, "imu_stage id=%s stage=%s status=%d", request, stage, status);
    return status;
}

esp_err_t ProbeImu(i2c_master_bus_handle_t bus) {
    i2c_device_config_t config{};
    config.dev_addr_length = I2C_ADDR_BIT_LEN_7;
    config.device_address = BMI270_I2C_ADDRESS;
    config.scl_speed_hz = kImuBusHz;
    i2c_master_dev_handle_t device = nullptr;
    const auto attached = i2c_master_bus_add_device(bus, &config, &device);
    if (attached != ESP_OK) return attached;

    const uint8_t reg = BMI2_CHIP_ID_ADDR;
    uint8_t id = 0;
    const auto read = i2c_master_transmit_receive(device, &reg, 1, &id, 1, kProbeTimeoutMs);
    const auto detached = i2c_master_bus_rm_device(device);
    if (read != ESP_OK) return read;
    ESP_LOGI(kTag, "sensor id=%s address=%u chip=%u", request,
             unsigned{BMI270_I2C_ADDRESS}, static_cast<unsigned>(id));
    if (detached != ESP_OK) return detached;
    return id == BMI270_CHIP_ID ? ESP_OK : ESP_ERR_INVALID_RESPONSE;
}

i2c_bus_handle_t BorrowImuBus(i2c_master_bus_handle_t board_bus) {
    // The component borrows the ESP-IDF controller. Keep its wrapper for this
    // boot: i2c_bus_delete would also delete the controller used by the board.
    static i2c_bus_handle_t wrapper = nullptr;
    if (!wrapper) {
        i2c_config_t config{};
        config.mode = I2C_MODE_MASTER;
        config.sda_io_num = AUDIO_CODEC_I2C_SDA_PIN;
        config.scl_io_num = AUDIO_CODEC_I2C_SCL_PIN;
        config.sda_pullup_en = true;
        config.scl_pullup_en = true;
        config.master.clk_speed = kImuBusHz;
        wrapper = i2c_bus_create(I2C_NUM_0, &config);
    }
    return wrapper && i2c_bus_get_internal_bus_handle(wrapper) == board_bus ? wrapper : nullptr;
}

const char* ConfigureImu(bmi270_handle_t imu) {
    bmi2_sens_config config[2]{};
    config[0].type = BMI2_ACCEL;
    config[1].type = BMI2_GYRO;
    if (ReportImuStage("read_config", bmi2_get_sensor_config(config, 2, imu)) != BMI2_OK) {
        return "imu_config_read_failed";
    }
    config[0].cfg.acc.odr = BMI2_ACC_ODR_50HZ;
    config[0].cfg.acc.range = BMI2_ACC_RANGE_4G;
    config[1].cfg.gyr.odr = BMI2_GYR_ODR_50HZ;
    config[1].cfg.gyr.range = BMI2_GYR_RANGE_500;
    if (ReportImuStage("write_config", bmi2_set_sensor_config(config, 2, imu)) != BMI2_OK) {
        return "imu_config_write_failed";
    }
    const uint8_t sensors[] = {BMI2_ACCEL, BMI2_GYRO};
    if (ReportImuStage("enable", bmi270_sensor_enable(sensors, 2, imu)) != BMI2_OK) {
        return "imu_enable_failed";
    }
    return nullptr;
}

Capture Sample() {
    i2c_master_bus_handle_t bus = nullptr;
    if (ReportImuStage("get_bus", i2c_master_get_bus_handle(I2C_NUM_0, &bus)) != ESP_OK) {
        return {"imu_bus_unavailable"};
    }
    if (ReportImuStage("probe", ProbeImu(bus)) != ESP_OK) return {"imu_id_unconfirmed"};
    const auto wrapper = BorrowImuBus(bus);
    ReportImuStage("borrow_bus", wrapper ? ESP_OK : ESP_ERR_INVALID_STATE);
    if (!wrapper) return {"imu_bus_unavailable"};

    bmi270_handle_t imu = nullptr;
    const auto created = bmi270_sensor_create(wrapper, &imu, bmi270_config_file,
                                              BMI2_GYRO_CROSS_SENS_ENABLE | BMI2_CRT_RTOSK_ENABLE);
    if (ReportImuStage("load_config", created) != ESP_OK || !imu) return {"imu_init_failed"};

    Capture result;
    if (const auto* error = ConfigureImu(imu)) {
        result.reason = error;
    } else {
        const unsigned started = NowMs();
        constexpr uint8_t ready = BMI2_DRDY_ACC | BMI2_DRDY_GYR;
        while (Sampling(started)) {
            uint8_t flags = 0;
            bmi2_sens_data data{};
            if (bmi2_get_status(&flags, imu) != BMI2_OK) {
                ++result.errors;
            } else if ((flags & ready) == ready) {
                if (bmi2_get_sensor_data(&data, imu) == BMI2_OK) {
                    const unsigned elapsed = NowMs() - started;
                    if (elapsed >= kDurationMs) break;
                    ESP_LOGI(kTag, "sample id=%s t_ms=%u ax=%d ay=%d az=%d gx=%d gy=%d gz=%d",
                             request, elapsed, data.acc.x, data.acc.y, data.acc.z,
                             data.gyr.x, data.gyr.y, data.gyr.z);
                    ++result.samples;
                } else {
                    ++result.errors;
                }
            }
            if (result.errors >= 10) {
                result.reason = "imu_read_failed";
                break;
            }
            // Poll faster than the 20 ms output period and read only fresh data.
            vTaskDelay(pdMS_TO_TICKS(10) > 0 ? pdMS_TO_TICKS(10) : 1);
        }
    }
    const uint8_t standby = 0;
    const auto power = ReportImuStage("standby", bmi2_set_regs(BMI2_PWR_CTRL_ADDR, &standby, 1, imu));
    const auto detach = ReportImuStage("release", bmi270_sensor_del(&imu));
    if ((power != BMI2_OK || detach != ESP_OK) && std::strcmp(result.reason, "completed") == 0) {
        result.reason = "imu_stop_failed";
    }
    return result;
}
#elif defined(DESKBOT_SENSOR_LAB_PEER)
#include "peer_lab.inc"
#else
constexpr char kMode[] = "csi";
constexpr unsigned kQueueDepth = 16;
constexpr unsigned kMinFrameIntervalMs = 40;
constexpr unsigned kMaxFrames = (kDurationMs + kMinFrameIntervalMs - 1) / kMinFrameIntervalMs;
constexpr unsigned kTones[] = {5, 11, 18, 24, 40, 46, 53, 59};

struct CsiSample {
    unsigned generation;
    unsigned time_ms;
    int rssi;
    unsigned mode;
    uint8_t agc_gain;
    int8_t fft_gain;
    bool first_word_invalid;
    uint16_t power[8];
};

// Keep one capture for a second USB pass. The radio task only touches the queue.
EXT_RAM_BSS_ATTR CsiSample capture_frames[kMaxFrames];
StaticQueue_t packet_queue_storage;
alignas(CsiSample) uint8_t packet_storage[kQueueDepth * sizeof(CsiSample)];
QueueHandle_t packet_queue = nullptr;
portMUX_TYPE capture_lock = portMUX_INITIALIZER_UNLOCKED;
unsigned generation = 0;
unsigned receive_generation = 0;
unsigned last_packet_ms = 0;
unsigned dropped = 0;
uint8_t bssid[6]{};
uint8_t station_mac[6]{};
unsigned capture_channel = 0;

void Receive(void*, wifi_csi_info_t* info) {
    // Each accepted frame contains the 20 MHz legacy training field. The
    // selected carriers skip DC, guards and an invalid first word on the S3.
    if (!info || !info->buf || info->len != 128 || info->rx_ctrl.cwb || info->rx_ctrl.rx_state) return;
    CsiSample sample{};
    sample.time_ms = NowMs();
    portENTER_CRITICAL(&capture_lock);
    if (receive_generation && info->rx_ctrl.channel == capture_channel &&
        !std::memcmp(info->mac, bssid, sizeof(bssid)) &&
        !std::memcmp(info->dmac, station_mac, sizeof(station_mac)) &&
        sample.time_ms - last_packet_ms >= kMinFrameIntervalMs) {
        sample.generation = receive_generation;
        last_packet_ms = sample.time_ms;
    }
    portEXIT_CRITICAL(&capture_lock);
    if (!sample.generation) return;

    sample.rssi = info->rx_ctrl.rssi;
    sample.mode = info->rx_ctrl.sig_mode;
    sample.first_word_invalid = info->first_word_invalid;
    esp_csi_gain_ctrl_get_rx_gain(&info->rx_ctrl, &sample.agc_gain, &sample.fft_gain);
    for (unsigned i = 0; i < 8; ++i) {
        const int imaginary = info->buf[2 * kTones[i]];
        const int real = info->buf[2 * kTones[i] + 1];
        sample.power[i] = static_cast<uint16_t>(real * real + imaginary * imaginary);
    }
    if (xQueueSend(packet_queue, &sample, 0) != pdTRUE) {
        portENTER_CRITICAL(&capture_lock);
        if (sample.generation == receive_generation) ++dropped;
        portEXIT_CRITICAL(&capture_lock);
    }
}

void EmitCsiFrame(const char* kind, unsigned sequence, const CsiSample& frame) {
    const auto& p = frame.power;
    ESP_LOGI(kTag, "%s id=%s seq=%u t_ms=%u rssi=%d format=%u agc=%u fft=%d first_word_invalid=%u "
                   "p0=%u p1=%u p2=%u p3=%u p4=%u p5=%u p6=%u p7=%u",
             kind, request, sequence, frame.time_ms, frame.rssi, frame.mode,
             unsigned{frame.agc_gain}, int{frame.fft_gain}, unsigned{frame.first_word_invalid},
             unsigned{p[0]}, unsigned{p[1]}, unsigned{p[2]}, unsigned{p[3]},
             unsigned{p[4]}, unsigned{p[5]}, unsigned{p[6]}, unsigned{p[7]});
}

Capture Sample() {
    wifi_ap_record_t ap{};
    uint8_t local_mac[6];
    esp_netif_ip_info_t ip{};
    auto* station = esp_netif_get_handle_from_ifkey("WIFI_STA_DEF");
    if (!station || esp_netif_get_ip_info(station, &ip) != ESP_OK || !ip.gw.addr ||
        esp_wifi_sta_get_ap_info(&ap) != ESP_OK || esp_wifi_get_mac(WIFI_IF_STA, local_mac) != ESP_OK) {
        return {"wifi_not_ready"};
    }
    if (!packet_queue) {
        packet_queue = xQueueCreateStatic(kQueueDepth, sizeof(CsiSample), packet_storage, &packet_queue_storage);
    }
    xQueueReset(packet_queue);
    wifi_csi_config_t config{};
    config.lltf_en = true;
    if (esp_wifi_set_csi_config(&config) != ESP_OK ||
        esp_wifi_set_csi_rx_cb(Receive, nullptr) != ESP_OK) return {"csi_config_failed"};

    const unsigned started = NowMs();
    portENTER_CRITICAL(&capture_lock);
    std::memcpy(bssid, ap.bssid, sizeof(bssid));
    std::memcpy(station_mac, local_mac, sizeof(station_mac));
    capture_channel = ap.primary;
    last_packet_ms = started - kMinFrameIntervalMs;
    dropped = 0;
    if (++generation == 0) ++generation;
    receive_generation = generation;
    portEXIT_CRITICAL(&capture_lock);
    const bool enabled = esp_wifi_set_csi(true) == ESP_OK;

    esp_ping_config_t ping_config = ESP_PING_DEFAULT_CONFIG();
    ping_config.count = kDurationMs / 100;
    ping_config.interval_ms = 100;
    ping_config.timeout_ms = 80;
    ping_config.task_stack_size = 3072;
    ping_config.task_prio = 2;
    ping_config.data_size = 16;
    ping_config.target_addr.type = ESP_IPADDR_TYPE_V4;
    ping_config.target_addr.u_addr.ip4.addr = ip.gw.addr;
    esp_ping_callbacks_t callbacks{};
    esp_ping_handle_t ping = nullptr;

    Capture result;
    if (!enabled) {
        result.reason = "csi_enable_failed";
    } else if (esp_ping_new_session(&ping_config, &callbacks, &ping) != ESP_OK ||
               esp_ping_start(ping) != ESP_OK) {
        result.reason = "gateway_probe_failed";
    } else {
        ESP_LOGI(kTag, "radio id=%s channel=%u", request, static_cast<unsigned>(ap.primary));
        while (Sampling(started)) {
            CsiSample sample{};
            if (xQueueReceive(packet_queue, &sample, pdMS_TO_TICKS(20)) != pdTRUE ||
                sample.generation != generation) continue;
            const unsigned elapsed = sample.time_ms - started;
            if (elapsed >= kDurationMs) break;
            if (result.samples == kMaxFrames) {
                result.reason = "csi_buffer_full";
                break;
            }
            sample.time_ms = elapsed;
            capture_frames[result.samples] = sample;
            ++result.samples;
            EmitCsiFrame("sample", result.samples, sample);
        }
    }
    portENTER_CRITICAL(&capture_lock);
    receive_generation = 0;
    result.dropped = dropped;
    portEXIT_CRITICAL(&capture_lock);
    const auto disable = enabled ? esp_wifi_set_csi(false) : ESP_OK;
    const auto unregister = esp_wifi_set_csi_rx_cb(nullptr, nullptr);
    if (ping) {
        esp_ping_stop(ping);
        esp_ping_delete_session(ping);
    }
    if (disable != ESP_OK || unregister != ESP_OK) {
        result.reason = "csi_stop_failed";
    } else if (std::strcmp(result.reason, "completed") == 0) {
        wifi_ap_record_t current{};
        if (esp_wifi_sta_get_ap_info(&current) != ESP_OK || current.primary != ap.primary ||
            std::memcmp(current.bssid, ap.bssid, sizeof(ap.bssid))) result.reason = "wifi_changed";
    }
    // Re-emit the buffered rows after stopping CSI and ping. A stalled USB
    // console can lose a line without reporting a failed write.
    if (std::strcmp(result.reason, "completed") == 0) {
        for (unsigned index = 0; index < result.samples && !stop_requested.load(); ++index) {
            EmitCsiFrame("replay", index + 1, capture_frames[index]);
            vTaskDelay(1);
        }
    }
    return result;
}
#endif

void Run(void*) {
#if defined(DESKBOT_SENSOR_LAB_CSI)
    ESP_LOGI(kTag, "begin id=%s mode=%s duration_ms=%u internal_free=%u dma_largest=%u numbered=1",
             request, kMode, kDurationMs, InternalFree(), LargestDma());
#else
    ESP_LOGI(kTag, "begin id=%s mode=%s duration_ms=%u internal_free=%u dma_largest=%u",
             request, kMode, kDurationMs, InternalFree(), LargestDma());
#endif
    Capture result = Sample();
    if (std::strcmp(result.reason, "completed") == 0) {
        if (stop_requested.load()) result.reason = "cancelled";
#if !defined(DESKBOT_SENSOR_LAB_PEER)
        else if (!result.samples) result.reason = "no_samples";
#endif
    }
    ESP_LOGI(kTag, "end id=%s reason=%s samples=%u errors=%u dropped=%u internal_free=%u dma_largest=%u",
             request, result.reason, result.samples, result.errors, result.dropped,
             InternalFree(), LargestDma());
    busy.store(false);
#if defined(DESKBOT_SENSOR_LAB_CSI) || defined(DESKBOT_SENSOR_LAB_PEER)
    vTaskDeleteWithCaps(nullptr);
#else
    vTaskDelete(nullptr);
#endif
}
}  // namespace

const char* Start(const char* request_id) {
    if (busy.exchange(true)) return "sensor_busy";
    stop_requested.store(false);
    std::strcpy(request, request_id);  // The USB request decoder limits IDs to 96 bytes.
#if defined(DESKBOT_SENSOR_LAB_CSI) || defined(DESKBOT_SENSOR_LAB_PEER)
    // The capture stack stays in PSRAM, leaving internal memory for radio and display work.
    const auto created = xTaskCreateWithCaps(Run, "sensor_lab", 4096, nullptr, 1, nullptr,
                                              MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
#else
    const auto created = xTaskCreate(Run, "sensor_lab", 4096, nullptr, 1, nullptr);
#endif
    if (created != pdPASS) {
        busy.store(false);
        return "sensor_task_unavailable";
    }
    return "sensor_started";
}

void Stop() {
    stop_requested.store(true);
}
}  // namespace deskbot_sensor_lab

#endif
