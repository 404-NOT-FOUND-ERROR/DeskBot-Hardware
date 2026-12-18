#pragma once

#include "studio_layered_face.h"
#include "studio_live_gaze.h"
#include <cstddef>
#include <cstdint>

namespace deskbot_face {

struct ProceduralEye {
    float x = 0, y = 0, w = 0, h = 0, radius = 0, tilt = 0;
    float px = 0, py = 0, pw = 0, ph = 0, pupilArc = 0;
};

struct ProceduralPose {
    ProceduralEye eyes[2]{};
    float color[3]{};
    float accent = 0;
};

struct ProceduralClip;

class ProceduralFace {
public:
    static constexpr uint32_t kMaxMotionSampleMs = 120;

    bool Init();
    bool Request(const char* semantic, bool replay = false);
    void Cancel();
    void Advance(uint32_t elapsed_ms);
    void DiscardMotionSample();
    void SetGaze(GazeOffset gaze);
    bool AcceptsGaze() const;
    bool Draw(int x, int y, int width, int height, uint16_t* out, int stride, bool swap = false) const;
    // All regions share the same pose. The output starts at the frame origin.
    bool DrawRegions(const Region* regions, unsigned count, uint16_t* out, int stride,
                     bool swap = false) const;
    static unsigned Damage(const ProceduralPose& previous, const ProceduralPose& current, Region* regions);
    unsigned Damage(const ProceduralPose& previous, Region* regions) const {
        return Damage(previous, pose_, regions);
    }

    Phase GetPhase() const { return phase_; }
    unsigned Current() const { return current_; }
    uint32_t Clock() const { return clock_; }
    const ProceduralPose& CurrentPose() const { return pose_; }

private:
    struct Velocity {
        ProceduralEye eyes[2]{};
    } velocity_{}, incoming_velocity_{};

    ProceduralPose pose_{};
    ProceduralPose from_{};
    GazeOffset gaze_{};
    Phase phase_ = Phase::Idle;
    const ProceduralClip* clip_ = nullptr;
    unsigned current_ = 0;
    uint32_t clock_ = 0;
    uint32_t sample_ms_ = 0;
    bool initialized_ = false;
    bool loop_ = true;

    void Begin(const ProceduralClip* target, unsigned semantic, Phase phase);
    void Evaluate();
    void EvaluateBody();
    void ApplyGaze();
};

}  // namespace deskbot_face
