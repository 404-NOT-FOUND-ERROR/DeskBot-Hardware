#include "memo_store.h"

#include <array>
#include <cstring>
#include <esp_log.h>
#include <nvs.h>

namespace deskbot_memo {
namespace {

constexpr char kNamespace[] = "deskbot_memo";
constexpr char kKey[] = "notes";
constexpr char kTag[] = "DeskBotMemo";
constexpr uint8_t kLegacyVersion = 1;
constexpr uint8_t kVersion = 2;
constexpr uint8_t kDoneMask = 0x80;
static_assert(kMaxTextBytes == kDoneMask);
constexpr std::size_t kHeaderBytes = 5;
constexpr std::size_t kRecordHeaderBytes = 5;
constexpr std::size_t kMaxBlobBytes = kHeaderBytes + kCapacity * (kRecordHeaderBytes + kMaxTextBytes);
constexpr std::size_t kEntryBytes = 32;
constexpr std::size_t kReserveEntries = 48;
using Blob = std::array<uint8_t, kMaxBlobBytes>;

// A late NVS error can mean the new value is already on flash. Reload on
// reboot before allowing another edit so a stale snapshot cannot overwrite it.
bool write_uncertain = false;

std::string_view Trim(std::string_view text) {
    constexpr std::string_view wide_space = "\xe3\x80\x80";
    while (!text.empty()) {
        if (text.front() == ' ') text.remove_prefix(1);
        else if (text.substr(0, wide_space.size()) == wide_space) text.remove_prefix(wide_space.size());
        else break;
    }
    while (!text.empty()) {
        if (text.back() == ' ') text.remove_suffix(1);
        else if (text.size() >= wide_space.size() && text.substr(text.size() - wide_space.size()) == wide_space)
            text.remove_suffix(wide_space.size());
        else break;
    }
    return text;
}

Status Validate(std::string_view text) {
    if (text.empty()) return Status::Empty;
    if (text.size() > kMaxTextBytes) return Status::TooLong;
    while (!text.empty()) {
        uint32_t codepoint;
        if (!DecodeNext(text, codepoint)) return Status::Invalid;
        if (codepoint < 0x20 || (codepoint >= 0x7f && codepoint <= 0x9f)) return Status::Invalid;
    }
    return Status::Ok;
}

uint32_t ReadId(const uint8_t* source) {
    uint32_t id = 0;
    for (unsigned byte = 0; byte < 4; ++byte) id |= uint32_t(source[byte]) << (byte * 8);
    return id;
}

void WriteId(uint8_t* target, uint32_t id) {
    for (unsigned byte = 0; byte < 4; ++byte) target[byte] = static_cast<uint8_t>(id >> (byte * 8));
}

Status Read(Snapshot& snapshot, std::size_t& previous_bytes) {
    snapshot = {};
    snapshot.next_id = 1;
    previous_bytes = 0;
    if (write_uncertain) return Status::SaveUncertain;
    nvs_handle_t handle;
    auto error = nvs_open(kNamespace, NVS_READONLY, &handle);
    if (error == ESP_ERR_NVS_NOT_FOUND) return Status::Ok;
    if (error != ESP_OK) return Status::StorageError;

    Blob blob;
    std::size_t size = blob.size();
    error = nvs_get_blob(handle, kKey, blob.data(), &size);
    nvs_close(handle);
    if (error == ESP_ERR_NVS_NOT_FOUND) return Status::Ok;
    if (error != ESP_OK || size < kHeaderBytes ||
        (blob[0] != kLegacyVersion && blob[0] != kVersion)) return Status::StorageError;
    const bool has_completion = blob[0] == kVersion;
    // v2 stores length minus one in seven bits and completion in the high bit.
    const auto text_bytes = [has_completion](uint8_t encoded) -> std::size_t {
        return has_completion ? (encoded & (kDoneMask - 1)) + 1 : encoded;
    };

    const auto next_id = ReadId(blob.data() + 1);
    if (!next_id) return Status::StorageError;
    // Validate the entire blob before exposing any record to the caller.
    uint32_t last_id = 0;
    std::size_t count = 0;
    for (std::size_t pos = kHeaderBytes; pos < size; ++count) {
        if (size - pos < kRecordHeaderBytes || count == kCapacity) return Status::StorageError;
        const auto id = ReadId(blob.data() + pos);
        const auto bytes = text_bytes(blob[pos + 4]);
        pos += kRecordHeaderBytes;
        if (id <= last_id || id >= next_id || bytes > size - pos ||
            Validate({reinterpret_cast<const char*>(blob.data() + pos), bytes}) != Status::Ok)
            return Status::StorageError;
        last_id = id;
        pos += bytes;
    }
    snapshot.next_id = next_id;
    snapshot.count = count;
    for (std::size_t i = 0, pos = kHeaderBytes; i < count; ++i) {
        auto& note = snapshot.notes[i];
        note.id = ReadId(blob.data() + pos);
        const auto bytes = text_bytes(blob[pos + 4]);
        note.done = has_completion && (blob[pos + 4] & kDoneMask);
        pos += kRecordHeaderBytes;
        std::memcpy(note.text, blob.data() + pos, bytes);
        pos += bytes;
    }
    previous_bytes = size;
    return Status::Ok;
}

Status Save(const Snapshot& snapshot, std::size_t previous_bytes, bool growing) {
    Blob blob;
    blob[0] = kLegacyVersion;
    for (std::size_t i = 0; i < snapshot.count; ++i) {
        if (snapshot.notes[i].done) {
            blob[0] = kVersion;
            break;
        }
    }
    WriteId(blob.data() + 1, snapshot.next_id);
    std::size_t size = kHeaderBytes;
    for (std::size_t i = 0; i < snapshot.count; ++i) {
        const auto& note = snapshot.notes[i];
        const auto bytes = std::strlen(note.text);
        WriteId(blob.data() + size, note.id);
        blob[size + 4] = blob[0] == kVersion
            ? static_cast<uint8_t>((bytes - 1) | (note.done ? kDoneMask : 0))
            : static_cast<uint8_t>(bytes);
        size += kRecordHeaderBytes;
        std::memcpy(blob.data() + size, note.text, bytes);
        size += bytes;
    }

    nvs_stats_t stats{};
    const bool have_stats = nvs_get_stats(nullptr, &stats) == ESP_OK;
    if (growing) {
        if (!have_stats) return Status::StorageError;
        // A blob can span pages, so allow an extra chunk header and rounding.
        // Keep room for paired credentials and other shared NVS settings.
        const auto write_entries = (size + kEntryBytes - 1) / kEntryBytes + 4 + !previous_bytes;
        const auto prior_entries = previous_bytes ? (previous_bytes + kEntryBytes - 1) / kEntryBytes + 2 : 0;
        if (stats.available_entries < write_entries ||
            stats.available_entries + prior_entries < write_entries + kReserveEntries) {
            ESP_LOGW(kTag, "add deferred: available=%u entries", static_cast<unsigned>(stats.available_entries));
            return Status::NoSpace;
        }
    }

    nvs_handle_t handle;
    auto error = nvs_open(kNamespace, NVS_READWRITE, &handle);
    if (error == ESP_ERR_NVS_NOT_ENOUGH_SPACE) return Status::NoSpace;
    if (error != ESP_OK) return Status::StorageError;
    error = nvs_set_blob(handle, kKey, blob.data(), size);
    const auto write_error = error;
    if (write_error == ESP_OK) error = nvs_commit(handle);
    nvs_close(handle);
    if (write_error == ESP_ERR_NVS_NOT_ENOUGH_SPACE) return Status::NoSpace;
    if (error != ESP_OK) {
        write_uncertain = true;
        ESP_LOGW(kTag, "commit uncertain: %s", esp_err_to_name(error));
        return Status::SaveUncertain;
    }
    if (nvs_get_stats(nullptr, &stats) == ESP_OK)
        ESP_LOGI(kTag, "saved: count=%u available=%u entries", static_cast<unsigned>(snapshot.count),
                 static_cast<unsigned>(stats.available_entries));
    return Status::Ok;
}

}  // namespace

bool DecodeNext(std::string_view& text, uint32_t& codepoint) {
    if (text.empty()) return false;
    const auto first = static_cast<uint8_t>(text.front());
    if (first < 0x80) {
        codepoint = first;
        text.remove_prefix(1);
        return true;
    }
    const std::size_t bytes = first < 0xc2 ? 0 : first < 0xe0 ? 2 : first < 0xf0 ? 3 : first < 0xf5 ? 4 : 0;
    if (!bytes || text.size() < bytes) return false;
    constexpr uint32_t minimum[] = {0, 0, 0x80, 0x800, 0x10000};
    codepoint = first & (0x7f >> bytes);
    for (std::size_t i = 1; i < bytes; ++i) {
        const auto byte = static_cast<uint8_t>(text[i]);
        if ((byte & 0xc0) != 0x80) return false;
        codepoint = (codepoint << 6) | (byte & 0x3f);
    }
    if (codepoint < minimum[bytes] || codepoint > 0x10ffff ||
        (codepoint >= 0xd800 && codepoint <= 0xdfff)) return false;
    text.remove_prefix(bytes);
    return true;
}

Status List(Snapshot& snapshot) {
    std::size_t bytes;
    return Read(snapshot, bytes);
}

AddResult Add(std::string_view text) {
    text = Trim(text);
    const auto validation = Validate(text);
    if (validation != Status::Ok) return {validation};
    Snapshot snapshot;
    std::size_t bytes;
    const auto read = Read(snapshot, bytes);
    if (read != Status::Ok) return {read};
    for (std::size_t i = 0; i < snapshot.count; ++i) {
        if (text == snapshot.notes[i].text) return {Status::Exists, snapshot.notes[i].id};
    }
    if (snapshot.next_id == UINT32_MAX) return {Status::Full};
    if (snapshot.count == kCapacity) {
        std::size_t oldest_done = 0;
        while (oldest_done < snapshot.count && !snapshot.notes[oldest_done].done) ++oldest_done;
        if (oldest_done == snapshot.count) return {Status::Full};
        // Keep removal and addition in the same NVS commit.
        for (std::size_t i = oldest_done + 1; i < snapshot.count; ++i)
            snapshot.notes[i - 1] = snapshot.notes[i];
        --snapshot.count;
    }
    auto& note = snapshot.notes[snapshot.count++];
    note = {};
    note.id = snapshot.next_id++;
    std::memcpy(note.text, text.data(), text.size());
    const auto saved = Save(snapshot, bytes, true);
    return {saved, saved == Status::Ok ? note.id : 0};
}

Status Remove(uint32_t id) {
    Snapshot snapshot;
    std::size_t bytes;
    const auto read = Read(snapshot, bytes);
    if (read != Status::Ok) return read;
    std::size_t index = 0;
    while (index < snapshot.count && snapshot.notes[index].id != id) ++index;
    if (index == snapshot.count) return Status::Missing;
    for (std::size_t i = index + 1; i < snapshot.count; ++i) snapshot.notes[i - 1] = snapshot.notes[i];
    --snapshot.count;
    return Save(snapshot, bytes, false);
}

Status SetDone(uint32_t id, bool done) {
    Snapshot snapshot;
    std::size_t bytes;
    const auto read = Read(snapshot, bytes);
    if (read != Status::Ok) return read;
    for (std::size_t i = 0; i < snapshot.count; ++i) {
        auto& note = snapshot.notes[i];
        if (note.id != id) continue;
        if (note.done == done) return Status::Ok;
        note.done = done;
        return Save(snapshot, bytes, false);
    }
    return Status::Missing;
}

const char* StatusName(Status status) {
    switch (status) {
        case Status::Ok: return "ok";
        case Status::Exists: return "exists";
        case Status::Empty: return "empty";
        case Status::Invalid: return "invalid_text";
        case Status::TooLong: return "too_long";
        case Status::Full: return "full";
        case Status::Missing: return "missing";
        case Status::NoSpace: return "no_space";
        case Status::StorageError: return "storage_error";
        case Status::SaveUncertain: return "save_uncertain";
    }
    return "storage_error";
}

}  // namespace deskbot_memo
