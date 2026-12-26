#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>

namespace deskbot_face {
struct GazeOffset {
    float x = 0, y = 0, lid = 0;
};

inline uint32_t EncodeGaze(int x, int y) {
    return 1u + unsigned(std::clamp(x, 0, 359)) +
           (unsigned(std::clamp(y, 0, 359)) << 9);
}

class VoiceGaze {
public:
    static uint32_t Target(float angle) {
        if (angle >= 0.f && angle <= 76.f) return EncodeGaze(35, 180);
        if (angle >= 104.f && angle <= 180.f) return EncodeGaze(325, 180);
        return 0;
    }

    // The DeskBot DOA coordinate convention is 90 degrees straight ahead.
    // Three fresh samples on the same side must agree before moving the pupils.
    uint32_t Sample(float angle, uint32_t now_ms, uint32_t voice_epoch) {
        if (voice_epoch != epoch_ || now_ms - last_ms_ > kFreshMs) count_ = 0;
        epoch_ = voice_epoch;
        last_ms_ = now_ms;
        const auto target = Target(angle);
        if (!target || target != target_) count_ = 0;
        target_ = target;
        if (!target) return 0;
        if (count_ < 3 && ++count_ == 3) stable_ms_ = now_ms;
        return count_ == 3 ? target : 0;
    }

    int64_t EarliestSample(uint32_t target, int64_t now_us, uint32_t voice_epoch) const {
        const auto now_ms = uint32_t(now_us / 1000);
        if (voice_epoch != epoch_ || target != target_ || count_ < 3 || now_ms - last_ms_ > kFreshMs)
            return now_us;
        return (now_us / 1000 - uint32_t(now_ms - stable_ms_)) * 1000;
    }

    static constexpr int64_t kHoldUs = 500000;
    static constexpr int64_t kTouchReleaseUs = 220000;

private:
    static constexpr uint32_t kFreshMs = 180;
    uint32_t epoch_ = 0, last_ms_ = 0;
    unsigned count_ = 0;
    uint32_t target_ = 0, stable_ms_ = 0;
};

struct VoiceGazePresentation {
    int64_t sampled_us = 0, completed_us = 0;
    uint32_t point = 0;

    bool Matches(uint32_t target, int64_t earliest_us, int64_t now_us) const {
        return target && point == target && sampled_us >= earliest_us &&
               completed_us >= sampled_us && completed_us <= now_us &&
               now_us - sampled_us < VoiceGaze::kHoldUs;
    }
};

class GazeContact {
public:
    bool Update(int x, int y, bool down, bool home, bool navigation_origin, int drag_threshold) {
        if (!down) {
            down_ = false;
            return false;
        }
        if (!down_) {
            down_ = true;
            start_x_ = x;
            start_y_ = y;
            tracking_ = home && !navigation_origin;
            dragged_ = false;
        }
        tracking_ &= home;
        dragged_ |= std::abs(x - start_x_) >= drag_threshold || std::abs(y - start_y_) >= drag_threshold;
        return tracking_;
    }

    void Cancel() { tracking_ = false; }
    bool Dragged() const { return dragged_; }

private:
    int start_x_ = 0;
    int start_y_ = 0;
    bool down_ = false;
    bool tracking_ = false;
    bool dragged_ = false;
};

class LiveGaze {
public:
    GazeOffset Advance(uint32_t point, uint32_t elapsed_ms, bool available) {
        weight_ = available ? std::min(1.f, weight_ + elapsed_ms / 180.f) : 0;
        if (!point && x_.Resting() && y_.Resting() && !lid_) return {};
        const bool held = point != 0;
        const uint32_t coords = held ? point - 1 : 0;
        const float target_x = held ? ((coords & 511u) - 179.5f) / 179.5f : 0;
        const float target_y = held ? ((coords >> 9) - 179.5f) / 179.5f : 0;
        const float seconds = std::min(elapsed_ms, uint32_t{100}) * 0.001f;
        const float frequency = held ? 25.f : 16.f;
        const float damping = held ? 0.85f : 0.60f;
        const float decay = frequency * damping;
        const float omega = frequency * std::sqrt(1 - damping * damping);
        const float sine = std::sin(omega * seconds);
        const float cosine = std::cos(omega * seconds);
        const float envelope = std::exp(-decay * seconds);
        x_.Step(target_x, omega, decay, sine, cosine, envelope);
        y_.Step(target_y, omega, decay, sine, cosine, envelope);
        const float engagement = held ? std::min(1.f, std::hypot(x_.value, y_.value)) : 0;
        lid_ += (engagement - lid_) * (1 - std::exp(-8 * seconds));
        if (lid_ < 0.002f) lid_ = 0;
        return {std::clamp(x_.value, -1.f, 1.f) * 19.f * weight_,
                std::clamp(y_.value, -1.f, 1.f) * 12.f * weight_, lid_ * 0.10f * weight_};
    }

private:
    struct Axis {
        float value = 0;
        float velocity = 0;

        bool Resting() const { return value == 0 && velocity == 0; }

        void Step(float target, float omega, float decay, float sine, float cosine, float envelope) {
            const float displacement = value - target;
            const float slope = (velocity + decay * displacement) / omega;
            const float oscillation = displacement * cosine + slope * sine;
            value = target + envelope * oscillation;
            velocity = envelope * (omega * (-displacement * sine + slope * cosine) - decay * oscillation);
            if (std::abs(value - target) < 0.001f && std::abs(velocity) < 0.01f) {
                value = target;
                velocity = 0;
            }
        }
    };

    Axis x_, y_;
    float lid_ = 0;
    float weight_ = 1;
};
}  // namespace deskbot_face
