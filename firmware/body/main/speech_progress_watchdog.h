#pragma once

#include <atomic>
#include <cstdint>

class SpeechProgressWatchdog {
public:
    static constexpr int64_t kTimeoutUs = 30'000'000;

    void Start(int64_t now_us) {
        last_activity_us_.store(now_us, std::memory_order_relaxed);
    }

    void Mark(int64_t now_us) {
        auto last = last_activity_us_.load(std::memory_order_relaxed);
        // Only a newer receive timestamp can extend the active deadline.
        while (last >= 0 && now_us > last) {
            if (last_activity_us_.compare_exchange_weak(last, now_us, std::memory_order_relaxed)) return;
        }
    }

    void Clear() {
        last_activity_us_.store(-1, std::memory_order_relaxed);
    }

    bool TakeTimeout(int64_t now_us) {
        auto last = last_activity_us_.load(std::memory_order_relaxed);
        // A concurrent receive that wins the exchange keeps the session open.
        return last >= 0 && now_us - last >= kTimeoutUs &&
               last_activity_us_.compare_exchange_strong(last, -1, std::memory_order_relaxed);
    }

private:
    std::atomic<int64_t> last_activity_us_{-1};
};
