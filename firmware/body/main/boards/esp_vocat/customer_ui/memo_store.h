#pragma once

#include <cstddef>
#include <cstdint>
#include <string_view>

namespace deskbot_memo {

inline constexpr std::size_t kCapacity = 8;
inline constexpr std::size_t kMaxTextBytes = 128;

enum class Status { Ok, Exists, Empty, Invalid, TooLong, Full, Missing, NoSpace, StorageError, SaveUncertain };

struct Note {
    uint32_t id = 0;
    char text[kMaxTextBytes + 1] = {};
    bool done = false;
};

struct Snapshot {
    uint32_t next_id = 0;
    std::size_t count = 0;
    Note notes[kCapacity];
};

struct AddResult {
    Status status;
    uint32_t id = 0;
};

// These operations are serialized by the application's main event queue.
Status List(Snapshot& snapshot);
AddResult Add(std::string_view text);
Status Remove(uint32_t id);
Status SetDone(uint32_t id, bool done);
const char* StatusName(Status status);
bool DecodeNext(std::string_view& text, uint32_t& codepoint);

}  // namespace deskbot_memo
