// Offline preview adapter. Link this with the unmodified firmware memo_store.cc.
#include "memo_rows.h"
#include <nvs.h>
#include <cstring>
#include <cstdlib>

namespace {
using namespace deskbot_memo;
Snapshot snapshot;
Rows rows;
uint8_t committed[sizeof(Snapshot)], pending[sizeof(Snapshot)];
std::size_t stored_size = 0, pending_size = 0;
enum class Fault : unsigned { None, NoSpace, LateCommit };
Fault fault = Fault::None;
unsigned commits = 0;
uint32_t last_id = 0;
}

esp_err_t nvs_get_stats(const char*, nvs_stats_t* stats) {
    stats->available_entries = 200;
    return ESP_OK;
}
esp_err_t nvs_open(const char* name, nvs_open_mode_t mode, nvs_handle_t* handle) {
    if (std::strcmp(name, "deskbot_memo")) return ESP_FAIL;
    if (mode == NVS_READONLY && !stored_size) return ESP_ERR_NVS_NOT_FOUND;
    *handle = mode + 1;
    return ESP_OK;
}
esp_err_t nvs_get_blob(nvs_handle_t handle, const char* key, void* value, std::size_t* size) {
    if (handle != NVS_READONLY + 1 || std::strcmp(key, "notes")) return ESP_FAIL;
    if (*size < stored_size) return ESP_ERR_NVS_INVALID_LENGTH;
    std::memcpy(value, committed, stored_size);
    *size = stored_size;
    return ESP_OK;
}
esp_err_t nvs_set_blob(nvs_handle_t handle, const char* key, const void* value, std::size_t size) {
    if (handle != NVS_READWRITE + 1 || std::strcmp(key, "notes")) return ESP_FAIL;
    if (fault == Fault::NoSpace || size > sizeof(pending)) {
        fault = Fault::None;
        return ESP_ERR_NVS_NOT_ENOUGH_SPACE;
    }
    std::memcpy(pending, value, size);
    pending_size = size;
    return ESP_OK;
}
esp_err_t nvs_commit(nvs_handle_t) {
    // Model a late error after the new bytes have reached the device.
    std::memcpy(committed, pending, pending_size);
    stored_size = pending_size;
    ++commits;
    const bool late = fault == Fault::LateCommit;
    fault = Fault::None;
    return late ? ESP_FAIL : ESP_OK;
}
void nvs_close(nvs_handle_t) {}
const char* esp_err_to_name(esp_err_t) { return "SIMULATED"; }

#define EXPORT(name) extern "C" __attribute__((export_name(#name)))
EXPORT(capacity) unsigned capacity() { return deskbot_memo::kCapacity; }
EXPORT(limit) unsigned limit() { return deskbot_memo::kMaxTextBytes; }
EXPORT(allocate) void* allocate(unsigned bytes) { return std::malloc(bytes ? bytes : 1); }
EXPORT(deallocate) void deallocate(void* value) { std::free(value); }
EXPORT(add) const char* add(char* input, unsigned length) {
    const auto result = deskbot_memo::Add({input, length});
    std::free(input);
    last_id = result.id;
    return deskbot_memo::StatusName(result.status);
}
EXPORT(addedId) uint32_t added_id() { return last_id; }
EXPORT(done) const char* done(uint32_t id, bool value) {
    return deskbot_memo::StatusName(deskbot_memo::SetDone(id, value));
}
EXPORT(removeNote) const char* remove_note(uint32_t id) {
    return deskbot_memo::StatusName(deskbot_memo::Remove(id));
}
EXPORT(list) const char* list() {
    const auto status = deskbot_memo::List(snapshot);
    deskbot_memo::OrderRows(snapshot, rows);
    return deskbot_memo::StatusName(status);
}
EXPORT(count) unsigned count() { return snapshot.count; }
EXPORT(noteId) uint32_t note_id(unsigned i) { return rows[i]->id; }
EXPORT(noteText) const char* note_text(unsigned i) { return rows[i]->text; }
EXPORT(noteDone) bool note_done(unsigned i) { return rows[i]->done; }
EXPORT(setFault) void set_fault(unsigned value) { fault = static_cast<Fault>(value); }
EXPORT(getFault) unsigned next_fault() { return static_cast<unsigned>(fault); }
EXPORT(commits) unsigned commit_count() { return commits; }
EXPORT(blob) uint8_t* blob() { return committed; }
EXPORT(blobSize) unsigned blob_size() { return stored_size; }
EXPORT(restore) bool restore(const uint8_t* bytes, unsigned size) {
    if (size > sizeof(committed)) return false;
    if (size && !bytes) return false;
    if (size) std::memcpy(committed, bytes, size);
    stored_size = size;
    return true;
}
