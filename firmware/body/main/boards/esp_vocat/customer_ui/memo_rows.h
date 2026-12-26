#pragma once

#include "memo_store.h"

#include <array>
#include <cstddef>
#include <initializer_list>

namespace deskbot_memo {

// The snapshot owns the notes. Pending rows come first, newest first within each group.
using Rows = std::array<const Note*, kCapacity>;

inline void OrderRows(const Snapshot& snapshot, Rows& rows) {
    rows.fill(nullptr);
    std::size_t row = 0;
    for (bool done : {false, true}) {
        for (std::size_t i = snapshot.count; i > 0; --i) {
            const auto& note = snapshot.notes[i - 1];
            if (note.done == done) rows[row++] = &note;
        }
    }
}

}  // namespace deskbot_memo
