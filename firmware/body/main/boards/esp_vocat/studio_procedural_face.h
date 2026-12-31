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
    uint32_t eye_color = 0xffffffu;
    float accent = 0;
    bool mirrored = false;
    // Character values stay zero for the standard motion library.
    struct Features {
        float x, y, angle, width, height, curl, grin, blush, tear, heart;
        float prop, propX, propY, propAngle, propBeat, fang, whiskerL, whiskerR;
        float talk = 0, voice = 0, spread = 0, lead = 0, trail = 0;
    } features{};
};

struct ProceduralClip;

// Painted silhouettes in screen coordinates. The two eyes own their
// accents. The third box includes the mouth, facial hair and loose props.
struct CharacterInk {
    Region bounds[3]{};
    void Include(unsigned part,int left,int top,int right,int bottom);
    unsigned ClipDamage(const CharacterInk& previous,Region* regions,unsigned count) const;
};

class ProceduralFace {
public:
    static constexpr uint32_t kMaxMotionSampleMs = 120;

    bool Init();
    bool Request(const char* semantic, bool replay = false);
    void Cancel();
    void Advance(uint32_t elapsed_ms);
    void DiscardMotionSample();
    void SetGaze(GazeOffset gaze);
    void SetSpeech(float weight, float open, float spread, float lead = 0, float trail = 0);
    bool AcceptsGaze() const;
    bool Draw(int x, int y, int width, int height, uint16_t* out, int stride, bool swap = false) const;
    // All regions share the same pose. The output starts at the frame origin.
    bool DrawRegions(const Region* regions, unsigned count, uint16_t* out, int stride,
                     bool swap = false, CharacterInk* ink = nullptr) const;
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
    float talk_ = 0, voice_level_ = 0, spread_ = 0, lead_ = 0, trail_ = 0;

    void Begin(const ProceduralClip* target, unsigned semantic, Phase phase);
    void Evaluate();
    void EvaluateBody();
    void ApplyGaze();
};

}  // namespace deskbot_face
