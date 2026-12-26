#pragma once

#include <cstdint>
#include <cstdlib>

namespace deskbot_sip {

enum class Action { None, Add, Undo };

// Owned by the page on the LVGL thread. Every press can commit at most once.
class Counter {
 public:
    constexpr Counter(uint32_t limit, int slop) : limit_(limit), slop_(slop) {}

    uint32_t Cups() const { return cups_; }
    bool Restore(uint32_t value) {
        Cancel();
        if (value > limit_) return false;
        cups_ = value;
        return true;
    }
    void Press(Action action, int x, int y) {
        pending_ = action;
        x_ = x;
        y_ = y;
    }
    void Move(int x, int y) {
        if (std::abs(x - x_) > slop_ || std::abs(y - y_) > slop_) Cancel();
    }
    void Cancel() { pending_ = Action::None; }
    bool ShortClick(Action action, int x, int y) {
        Move(x, y);
        const bool matched = pending_ == action;
        Cancel();
        if (!matched) return false;
        if (action == Action::Add && cups_ < limit_) ++cups_;
        else if (action == Action::Undo && cups_ > 0) --cups_;
        else return false;
        return true;
    }

 private:
    const uint32_t limit_;
    const int slop_;
    uint32_t cups_ = 0;
    Action pending_ = Action::None;
    int x_ = 0, y_ = 0;
};

}  // namespace deskbot_sip
