#pragma once

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>

namespace deskbot_face {

// One packed sample per output block. Relative high-frequency energy gives
// the lip corners an independent cue. It is normalized for playback gain.
struct SpeechBlock {
    uint8_t level = 0;
    uint8_t brightness = 0;
};

inline SpeechBlock MeasureSpeech(const int16_t* samples, size_t count) {
    if (!samples || !count) return {};
    uint64_t magnitude = 0, change = 0;
    int32_t previous = samples[0];
    for (size_t i = 0; i < count; ++i) {
        const int32_t sample = samples[i];
        magnitude += static_cast<uint32_t>(std::abs(sample));
        change += static_cast<uint32_t>(std::abs(sample - previous));
        previous = sample;
    }
    const float average = float(magnitude) / float(count);
    if (average <= 180.f) return {};
    const float energy = std::min(1.f, (average - 180.f) / 5020.f);
    const float brightness = std::clamp((float(change) / float(magnitude) - .10f) * 2.1f, 0.f, 1.f);
    return {uint8_t(std::lround(255.f * std::sqrt(energy))),
            uint8_t(std::lround(255.f * brightness))};
}

class VoiceMouthEnvelope {
public:
    void Advance(SpeechBlock block, bool fresh, uint32_t elapsed_ms) {
        // A pause inside a phrase brings the lips together. Only the end
        // of the phrase hands the contour back to the underlying expression.
        const float dt = float(std::min<uint32_t>(elapsed_ms, 180u));
        auto follow = [dt](float& value, float target, float attack, float release) {
            value += (target - value) * dt / ((target > value ? attack : release) + dt);
            if (value < .012f) value = 0;
            if (value > .992f) value = 1;
        };
        const float energy = fresh ? block.level / 255.f : 0.f;
        const float bright = fresh ? block.brightness / 255.f : 0.f;
        follow(weight_, fresh && (block.level || weight_ > 0) ? 1.f : 0.f, 24.f, 83.f);
        follow(open_, std::clamp((energy - .055f) * 1.38f, 0.f, 1.f) * (1.f - .30f * bright),
               22.f, 42.f);
        follow(spread_, bright, 40.f, 74.f);
        // Motion travels from the lip to the nearer tip, then the far tip.
        // Integrate in real time, even when display frames are irregular.
        follow(trail_, lead_, 61.f, 88.f);
        follow(lead_, open_, 38.f, 57.f);
        if (!weight_) Reset();
    }
    void Reset() { weight_ = open_ = spread_ = lead_ = trail_ = 0; }
    float Weight() const { return weight_; }
    float Open() const { return open_; }
    float Lead() const { return lead_; }
    float Trail() const { return trail_; }
    float Spread() const { return spread_; }
private:
    float lead_ = 0, trail_ = 0;
    float weight_ = 0, open_ = 0, spread_ = 0;
};

}  // namespace deskbot_face
