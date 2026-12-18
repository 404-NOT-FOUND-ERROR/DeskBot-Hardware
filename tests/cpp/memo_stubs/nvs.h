#pragma once
#include <cstddef>

using esp_err_t = int;
using nvs_handle_t = unsigned;
enum { ESP_OK, ESP_ERR_NVS_NOT_FOUND, ESP_ERR_NVS_NOT_ENOUGH_SPACE, ESP_FAIL, ESP_ERR_NVS_INVALID_LENGTH };
enum nvs_open_mode_t { NVS_READONLY, NVS_READWRITE };
struct nvs_stats_t { std::size_t available_entries; };
esp_err_t nvs_get_stats(const char*, nvs_stats_t*);
esp_err_t nvs_open(const char*, nvs_open_mode_t, nvs_handle_t*);
esp_err_t nvs_get_blob(nvs_handle_t, const char*, void*, std::size_t*);
esp_err_t nvs_set_blob(nvs_handle_t, const char*, const void*, std::size_t);
esp_err_t nvs_commit(nvs_handle_t);
void nvs_close(nvs_handle_t);
const char* esp_err_to_name(esp_err_t);
