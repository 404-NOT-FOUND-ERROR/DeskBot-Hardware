// The browser feeds events to the production player. Editing a clip makes
// a private copy of its keyframes, shared by every alias of that clip.
#include "studio_procedural_face.h"
#include "studio_voice_mouth.h"
#include <cstring>
#include "studio_procedural_motion.h"
#include <vector>

namespace deskbot_face {
namespace {
struct Draft {
    const ProceduralClip* original = nullptr;
    ProceduralClip clip{};
    std::vector<ProceduralKey> keys;
};
Draft drafts[kProceduralSemanticCount];

Draft* DraftFor(const ProceduralClip* source) {
    for (auto& draft : drafts) {
        if (!draft.original || draft.original == source) return &draft;
    }
    return nullptr;
}

const ProceduralClip* WorkbenchClip(const char* name) {
    const auto* source = FindProceduralClip(name);
    auto* draft = DraftFor(source);
    return draft && draft->original ? &draft->clip : source;
}
}
}

// Only the data lookup is redirected in this translation unit.
#define FindProceduralClip WorkbenchClip
#include "studio_procedural_face.inc"
#undef FindProceduralClip

using namespace deskbot_face;
static ProceduralFace player;
static VoiceMouthEnvelope speech;
static uint16_t pixels[kSide * kSide];

#define EXPORT(name) extern "C" __attribute__((export_name(#name)))
EXPORT(init) bool init() { speech.Reset(); return player.Init(); }
EXPORT(speech_block) void speech_block(unsigned level, unsigned bright, bool fresh, uint32_t ms) {
    speech.Advance({uint8_t(level), uint8_t(bright)}, fresh, ms);
    player.SetSpeech(speech.Weight(), speech.Open(), speech.Spread(), speech.Lead(), speech.Trail());
}
EXPORT(speech_reset) void speech_reset() { speech.Reset(); player.SetSpeech(0, 0, 0); }
EXPORT(speech_open) float speech_open() { return speech.Open(); }
EXPORT(request) bool request(unsigned id) {
    return id < kProceduralSemanticCount && player.Request(kProceduralSemanticNames[id], true);
}
EXPORT(cancel) void cancel() { player.Cancel(); }
EXPORT(advance) void advance(uint32_t ms) { player.Advance(ms); }
EXPORT(phase) int phase() { return static_cast<int>(player.GetPhase()); }
EXPORT(current) unsigned current() { return player.Current(); }
EXPORT(elapsed) uint32_t elapsed() { return player.Clock(); }
EXPORT(gaze) bool gaze(int x, int y) {
    if (!player.AcceptsGaze()) return false;
    player.SetGaze({float(std::clamp(x, -28, 28)), float(std::clamp(y, -20, 20)), 0});
    return true;
}
EXPORT(draw) uintptr_t draw() {
    if (!player.Draw(0, 0, kSide, kSide, pixels, kSide)) return 0;
    return reinterpret_cast<uintptr_t>(pixels);
}
EXPORT(edit) bool edit(unsigned id, bool flip, int rgb) {
    if (id >= kProceduralSemanticCount || rgb < -1 || rgb > 0xffffff) return false;
    const auto* source = FindProceduralClip(kProceduralSemanticNames[id]);
    Draft* draft = DraftFor(source);
    if (!source || !draft) return false;
    draft->original = source;
    draft->clip = *source;
    draft->keys.assign(source->keys, source->keys + source->count);
    for (auto& key : draft->keys) {
        if (flip) {
            auto& features = key.pose.features;
            features.x = kSide - features.x;
            features.angle = -features.angle;
            features.propX = kSide - features.propX;
            features.propAngle = -features.propAngle;
            std::swap(features.whiskerL, features.whiskerR);
            auto& pair = key.pose.eyes;
            std::swap(pair[0], pair[1]);
            for (auto& eye : pair) {
                eye.x = kSide - eye.x;
                eye.px = -eye.px;
                eye.tilt = -eye.tilt;
            }
            key.pose.mirrored = !key.pose.mirrored;
        }
        if (rgb >= 0) {
            key.pose.eye_color = uint32_t(rgb);
        }
    }
    draft->clip.keys = draft->keys.data();
    return player.Init() && request(id);
}
