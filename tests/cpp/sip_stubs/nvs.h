#pragma once

#include <cstdint>

using esp_err_t = int;
using nvs_handle_t = unsigned;
enum { ESP_OK, ESP_ERR_NVS_NOT_FOUND, ESP_FAIL };
enum nvs_open_mode_t { NVS_READONLY, NVS_READWRITE };
esp_err_t nvs_open(const char*, nvs_open_mode_t, nvs_handle_t*);
esp_err_t nvs_get_u32(nvs_handle_t, const char*, uint32_t*);
esp_err_t nvs_set_u32(nvs_handle_t, const char*, uint32_t);
esp_err_t nvs_commit(nvs_handle_t);
void nvs_close(nvs_handle_t);
