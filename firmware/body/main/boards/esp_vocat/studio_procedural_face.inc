#include "studio_procedural_face.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include "studio_procedural_motion.h"

namespace deskbot_face {
namespace {
constexpr uint32_t kTransitionMs = kProceduralTransitionMs;
constexpr float kProceduralSide = 360.f;

float PClamp(float value, float minimum = 0, float maximum = 1) {
    return std::max(minimum, std::min(maximum, value));
}

float PSmooth(float value) {
    value = PClamp(value);
    return value * value * (3.f - 2.f * value);
}

float PMix(float from, float to, float amount) {
    return from + (to - from) * amount;
}

unsigned EyeChannel(uint32_t color, unsigned channel) {
    return channel == 0 ? (color >> 16) & 255u : channel == 1 ? (color >> 8) & 255u : color & 255u;
}

uint32_t PackEyeColor(float red, float green, float blue) {
    return (uint32_t(std::lround(PClamp(red, 0, 255))) << 16) |
           (uint32_t(std::lround(PClamp(green, 0, 255))) << 8) |
           uint32_t(std::lround(PClamp(blue, 0, 255)));
}

ProceduralPose MixPose(const ProceduralPose& from, const ProceduralPose& to, float shape, float pupils,
                       float color, float carry, const ProceduralEye velocity[2]) {
    ProceduralPose pose{};
    pose.mirrored = shape < .5f ? from.mirrored : to.mirrored;
    constexpr float ProceduralEye::*fields[] = {
        &ProceduralEye::x, &ProceduralEye::y, &ProceduralEye::w, &ProceduralEye::h,
        &ProceduralEye::radius, &ProceduralEye::tilt, &ProceduralEye::px, &ProceduralEye::py,
        &ProceduralEye::pw, &ProceduralEye::ph, &ProceduralEye::pupilArc,
    };
    for (unsigned eye = 0; eye < 2; ++eye) {
        for (auto field : fields) {
            const bool pupil = field == &ProceduralEye::px || field == &ProceduralEye::py ||
                               field == &ProceduralEye::pw || field == &ProceduralEye::ph ||
                               field == &ProceduralEye::pupilArc;
            const float amount = pupil ? pupils : shape;
            float& value = pose.eyes[eye].*field;
            value = PMix(from.eyes[eye].*field, to.eyes[eye].*field, amount) +
                    carry * (velocity[eye].*field);
        }
        pose.eyes[eye].radius = PClamp(pose.eyes[eye].radius, 0, std::min(pose.eyes[eye].w,
                                                                         pose.eyes[eye].h) * .5f);
    }
    for (unsigned channel = 0; channel < 3; ++channel) {
        pose.color[channel] = PMix(from.color[channel], to.color[channel], color);
    }
    pose.eye_color = PackEyeColor(PMix(float(EyeChannel(from.eye_color, 0)), float(EyeChannel(to.eye_color, 0)), color),
                                  PMix(float(EyeChannel(from.eye_color, 1)), float(EyeChannel(to.eye_color, 1)), color),
                                  PMix(float(EyeChannel(from.eye_color, 2)), float(EyeChannel(to.eye_color, 2)), color));
    pose.accent = PMix(from.accent, to.accent, color);
#ifdef DESKBOT_IS_VAMPIRE
    using F = ProceduralPose::Features;
    for (auto field : {&F::x, &F::y, &F::angle, &F::width, &F::height, &F::curl,
                       &F::grin, &F::blush, &F::tear, &F::heart, &F::prop, &F::propX,
                       &F::propY, &F::propAngle, &F::propBeat, &F::fang, &F::whiskerL, &F::whiskerR}) {
        pose.features.*field = PMix(from.features.*field, to.features.*field, shape);
        // Hidden props keep their last anchor during an interruption.
        if (field == &F::propX || field == &F::propY || field == &F::propAngle) {
            if (!to.features.prop) pose.features.*field = from.features.*field;
            else if (!from.features.prop) pose.features.*field = to.features.*field;
        }
    }
#endif
    return pose;
}

float SampleField(const ProceduralEye& eye, unsigned field) {
    const float values[] = {eye.x, eye.y, eye.w, eye.h, eye.radius, eye.tilt,
                            eye.px, eye.py, eye.pw, eye.ph, eye.pupilArc};
    return values[field];
}

void SetField(ProceduralEye& eye, unsigned field, float value) {
    float* values[] = {&eye.x, &eye.y, &eye.w, &eye.h, &eye.radius, &eye.tilt,
                       &eye.px, &eye.py, &eye.pw, &eye.ph, &eye.pupilArc};
    *values[field] = value;
}

ProceduralPose SampleClip(const ProceduralClip& clip, uint32_t time) {
    const uint32_t duration = clip.keys[clip.count - 1].ms;
    const uint32_t position = clip.loop && duration ? time % duration : std::min(time, duration);
    for (unsigned key = 1; key < clip.count; ++key) {
        const auto& end = clip.keys[key];
        if (position > end.ms) continue;
        const auto& start = clip.keys[key - 1];
        const float progress = float(position - start.ms) / std::max<uint32_t>(1u, uint32_t(end.ms - start.ms));
        const float shape = PSmooth(progress);
        const float pupil = PSmooth(PMix(progress, shape, 1.f - clip.pupil_lead));
        ProceduralEye no_velocity[2]{};
        return MixPose(start.pose, end.pose, shape, pupil, shape, 0, no_velocity);
    }
    return clip.keys[clip.count - 1].pose;
}

struct Outline {
    struct Point { float x, y; } points[64]{};
    uint8_t scan_edges[64]{};
    uint8_t active_edges[64]{};
    unsigned count = 0;
    unsigned scan_edge_count = 0;
    unsigned next_scan_edge = 0;
    unsigned active_edge_count = 0;
    float cosine = 1.f;
    float sine = 0.f;
    Point min{}, max{};

    const Point& EdgeStart(unsigned edge) const {
        return points[edge == 0 ? count - 1 : edge - 1];
    }

    float EdgeTop(unsigned edge) const {
        return std::min(EdgeStart(edge).y, points[edge].y);
    }

    void ResetScan() {
        next_scan_edge = 0;
        active_edge_count = 0;
    }

    // A closed y-monotone outline has just two rising chains when
    // traversed from its top in opposite directions. Merge them in O(n).
    // Concave lids and props can reverse direction: sort those as usual.
    bool MergeChains() {
        if (count < 3) return false;
        unsigned top=0;
        for (unsigned i=1;i<count;++i) if (points[i].y<points[top].y) top=i;
        unsigned left=top, right=top;
        for (unsigned used=0; used<count; ++used) {
            const unsigned prev=left ? left-1 : count-1;
            const unsigned next=right+1==count ? 0 : right+1;
            const bool reverse=points[left].y<=points[right].y;
            const unsigned edge=reverse ? left : next;
            const float from=points[reverse ? left : right].y;
            const float to=points[reverse ? prev : next].y;
            if (to<from) return false;
            if (to>from) scan_edges[scan_edge_count++]=static_cast<uint8_t>(edge);
            if (reverse) left=prev;
            else right=next;
        }
        return true;
    }

    void BuildScanIndex() {
        scan_edge_count = 0;
#ifdef DESKBOT_IS_VAMPIRE
        if (MergeChains()) return;
        scan_edge_count = 0;
#endif
        for (unsigned edge = 0; edge < count; ++edge) {
            if (EdgeStart(edge).y != points[edge].y)
                scan_edges[scan_edge_count++] = static_cast<uint8_t>(edge);
        }
        std::sort(scan_edges, scan_edges + scan_edge_count,
                  [this](uint8_t left, uint8_t right) { return EdgeTop(left) < EdgeTop(right); });
    }

    void SetTransform(const ProceduralEye& eye) {
        cosine = std::cos(eye.tilt);
        sine = std::sin(eye.tilt);
    }

    void Add(float x, float y, const ProceduralEye& eye) {
        const Point point{eye.x + x * cosine - y * sine, eye.y + x * sine + y * cosine};
        if (count == 0) {
            min = max = point;
        } else {
            min = {std::min(min.x, point.x), std::min(min.y, point.y)};
            max = {std::max(max.x, point.x), std::max(max.y, point.y)};
        }
        points[count++] = point;
    }

    void White(const ProceduralEye& eye) {
        SetTransform(eye);
        const float radius = PClamp(eye.radius, 0, std::min(eye.w, eye.h) * .5f);
        for (unsigned corner = 0; corner < 4; ++corner) {
            const float cx = (corner == 0 || corner == 3 ? 1.f : -1.f) * (eye.w * .5f - radius);
            const float cy = (corner < 2 ? 1.f : -1.f) * (eye.h * .5f - radius);
            for (unsigned step = 0; step <= 8; ++step) {
                const float angle = (corner + step / 8.f) * 1.57079632679f;
                Add(cx + std::cos(angle) * radius, cy + std::sin(angle) * radius, eye);
            }
        }
        BuildScanIndex();
    }

    void Pupil(const ProceduralEye& eye) {
        SetTransform(eye);
        const float half_w = std::max(.5f, eye.pw * .5f);
        const float half_h = std::max(.5f, eye.ph * .5f);
        const float arch = 4.f / 3.f * eye.pupilArc;
        for (unsigned half = 0; half < 2; ++half) {
            const float sign = half ? -1.f : 1.f;
            const float cy = (half ? half_h * 4.f / 3.f : -half_h * 4.f / 3.f) - arch;
            for (unsigned step = 0; step < 24; ++step) {
                const float t = step / 24.f;
                const float u = 1.f - t;
                const float x = sign * half_w * (-u*u*u - 3*u*u*t + 3*u*t*t + t*t*t);
                const float y = 3.f * u * t * cy;
                Add(eye.px + x, eye.py + y, eye);
            }
        }
        BuildScanIndex();
    }

    // Draw visits sample lines in increasing order for each outline.
    unsigned Intersections(float y, float* spans) {
        if (y < min.y || y >= max.y) return 0;
        while (next_scan_edge < scan_edge_count && EdgeTop(scan_edges[next_scan_edge]) <= y) {
            active_edges[active_edge_count++] = scan_edges[next_scan_edge++];
        }
        unsigned size = 0;
        for (unsigned active = 0; active < active_edge_count;) {
            const unsigned edge = active_edges[active];
            const auto& a = EdgeStart(edge);
            const auto& b = points[edge];
            if (std::max(a.y, b.y) <= y) {
                active_edges[active] = active_edges[--active_edge_count];
                continue;
            }
            spans[size++] = a.x + (b.x - a.x) * ((y - a.y) / (b.y - a.y));
            ++active;
        }
        if (size == 2) {
            if (spans[0] > spans[1]) std::swap(spans[0], spans[1]);
        } else if (size > 2) {
            std::sort(spans, spans + size);
        }
        return size;
    }
};

void AccumulateCoverage(uint16_t* coverage, int origin, int pixel, float overlap) {
    coverage[pixel - origin] += uint16_t(std::lround(std::max(0.f, overlap) * 128.f));
}

void Cover(uint16_t* coverage, float left, float right, int origin, int width) {
    const int first = std::max(origin, int(std::floor(left)));
    const int end = std::min(origin + width, int(std::ceil(right)));
    if (first >= end) return;

    const int last = end - 1;
    if (first == last) {
        const float overlap = std::min(right, float(first + 1)) - std::max(left, float(first));
        AccumulateCoverage(coverage, origin, first, overlap);
        return;
    }

    const float first_overlap = std::min(right, float(first + 1)) - std::max(left, float(first));
    AccumulateCoverage(coverage, origin, first, first_overlap);
    for (int pixel = first + 1; pixel < last; ++pixel) coverage[pixel - origin] += 128;
    const float last_overlap = std::min(right, float(last + 1)) - std::max(left, float(last));
    AccumulateCoverage(coverage, origin, last, last_overlap);
}

uint16_t To565(unsigned red, unsigned green, unsigned blue, bool swap) {
    const uint16_t pixel = uint16_t((red & 0xf8) << 8 | (green & 0xfc) << 3 | blue >> 3);
    return swap ? uint16_t(pixel >> 8 | pixel << 8) : pixel;
}

std::array<unsigned, 3> BackgroundChannels(const ProceduralPose& pose) {
    return {unsigned(std::lround(PClamp(pose.color[0], 0, 255))),
            unsigned(std::lround(PClamp(pose.color[1], 0, 255))),
            unsigned(std::lround(PClamp(pose.color[2], 0, 255)))};
}

[[maybe_unused]] std::array<unsigned, 3> EyeChannels(const ProceduralPose& pose) {
    return {EyeChannel(pose.eye_color, 0), EyeChannel(pose.eye_color, 1), EyeChannel(pose.eye_color, 2)};
}

}  // namespace

bool ProceduralFace::Init() {
    *this = ProceduralFace{};
    clip_ = FindProceduralClip(kProceduralIdleSemantic);
    if (!clip_) return false;
    current_ = 0;
    phase_ = Phase::Idle;
    initialized_ = true;
    EvaluateBody();
    from_ = pose_;
    return true;
}

bool ProceduralFace::Request(const char* semantic, bool replay) {
    if (!initialized_ || !semantic) return false;
    const auto* target = FindProceduralClip(semantic);
    if (!target) return false;
    const auto semantic_id = FindProceduralSemantic(semantic);
    if (semantic_id >= kProceduralSemanticCount) return false;
    const bool continuous = target->loop || ProceduralContinuous(semantic_id);
    if (!replay && target == clip_ && phase_ != Phase::Exit) {
        // A shared loop can be in the blend back to its first key. Switching
        // to the one-shot alias here must exit from the displayed pose.
        if (!continuous && phase_ == Phase::Body && clock_ >= target->keys[target->count - 1].ms) {
            Begin(FindProceduralClip(kProceduralReturnSemantic), 0, Phase::Exit);
            return true;
        }
        current_ = semantic_id;
        loop_ = continuous;
        return true;
    }
    if (target == FindProceduralClip(kProceduralIdleSemantic)) {
        if (phase_ == Phase::Idle || phase_ == Phase::Exit) return true;
        loop_ = true;
        Begin(target, 0, Phase::Exit);
        return true;
    }
    loop_ = continuous;
    Begin(target, semantic_id, Phase::Entry);
    return true;
}

void ProceduralFace::Cancel() {
    if (initialized_) Request(kProceduralCancelSemantic);
}

void ProceduralFace::Begin(const ProceduralClip* target, unsigned semantic, Phase phase) {
    from_ = pose_;
    incoming_velocity_ = velocity_;
    clip_ = target;
    current_ = semantic;
    phase_ = phase;
    clock_ = 0;
    gaze_ = AcceptsGaze() ? gaze_ : GazeOffset{};
    Evaluate();
}

void ProceduralFace::EvaluateBody() {
    const uint32_t last = clip_->keys[clip_->count-1].ms;
    if (loop_ && !clip_->loop && clock_ >= last) {
        const float t = PSmooth(float(clock_-last)/kTransitionMs);
        ProceduralEye stopped[2]{};
        pose_ = MixPose(clip_->keys[clip_->count-1].pose, clip_->keys[0].pose, t, t, t, 0, stopped);
    } else {
        pose_ = SampleClip(*clip_, clock_);
    }
    ApplyGaze();
    pose_.features.talk = talk_;
    pose_.features.voice = voice_level_;
    pose_.features.spread = spread_;
    pose_.features.lead = lead_;
    pose_.features.trail = trail_;
}

void ProceduralFace::ApplyGaze() {
    if (!AcceptsGaze()) return;
    for (auto& eye : pose_.eyes) {
        const float center_y = eye.y;
        const float height = 1.f - gaze_.lid;
        eye.h *= height;
        eye.y = center_y;
        eye.px += gaze_.x;
        eye.py = eye.py * height + gaze_.y;
        eye.ph *= height;
        eye.radius = std::min(eye.radius, eye.h * .5f);
    }
}

void ProceduralFace::Evaluate() {
    if (phase_ != Phase::Entry && phase_ != Phase::Exit) {
        EvaluateBody();
        return;
    }
    const float progress = PClamp(float(clock_) / kTransitionMs);
    const float remaining = 1.f - progress;
    const float carry = kTransitionMs * progress * remaining * remaining * remaining;
    const auto target = SampleClip(*clip_, 0);
    const float lead = progress * (1.f-progress);
    pose_ = MixPose(from_, target, PSmooth(progress + lead*clip_->shape_lead),
                    PSmooth(progress + lead*clip_->pupil_lead), PSmooth(progress), carry,
                    incoming_velocity_.eyes);
    ApplyGaze();
    pose_.features.talk = talk_;
    pose_.features.voice = voice_level_;
    pose_.features.spread = spread_;
    pose_.features.lead = lead_;
    pose_.features.trail = trail_;
}

void ProceduralFace::Advance(uint32_t elapsed_ms) {
    if (!initialized_ || !elapsed_ms) return;
    const auto previous = pose_;
    sample_ms_ = elapsed_ms <= kMaxMotionSampleMs ? elapsed_ms : 0;
    uint32_t remaining = std::min<uint32_t>(elapsed_ms, 60000u);
    while (remaining) {
        const uint32_t duration = phase_ == Phase::Entry || phase_ == Phase::Exit
                                      ? kTransitionMs : clip_->keys[clip_->count - 1].ms + (loop_ && !clip_->loop ? kTransitionMs : 0);
        const uint32_t step = std::min(remaining, duration - clock_);
        clock_ += step;
        remaining -= step;
        Evaluate();
        if (clock_ != duration) break;
        clock_ = 0;
        DiscardMotionSample();
        if (phase_ == Phase::Entry) {
            phase_ = Phase::Body;
            EvaluateBody();
        } else if (phase_ == Phase::Exit) {
            clip_ = FindProceduralClip(kProceduralIdleSemantic);
            current_ = 0;
            phase_ = Phase::Idle;
            EvaluateBody();
        } else if (!loop_) {
            loop_ = true;
            Begin(FindProceduralClip(kProceduralReturnSemantic), 0, Phase::Exit);
        }
    }
    if (sample_ms_) {
        for (unsigned eye = 0; eye < 2; ++eye) {
            for (unsigned field = 0; field < 11; ++field) {
                SetField(velocity_.eyes[eye], field,
                         std::clamp((SampleField(pose_.eyes[eye], field) -
                                     SampleField(previous.eyes[eye], field)) / sample_ms_, field == 5 ? -.002f : -.31f, field == 5 ? .002f : .31f));
            }
        }
    } else {
        DiscardMotionSample();
    }
}

void ProceduralFace::DiscardMotionSample() {
    sample_ms_ = 0;
    for (auto& eye : velocity_.eyes) eye = {};
}

bool ProceduralFace::AcceptsGaze() const {
    return phase_ == Phase::Idle || (phase_ == Phase::Body && ProceduralAcceptsGaze(current_));
}

void ProceduralFace::SetGaze(GazeOffset gaze) {
    gaze_ = AcceptsGaze() ? gaze : GazeOffset{};
    Evaluate();
}

void ProceduralFace::SetSpeech(float weight, float open, float spread, float lead, float trail) {
    lead_ = PClamp(lead);
    trail_ = PClamp(trail);
    talk_ = PClamp(weight);
    voice_level_ = PClamp(open);
    spread_ = PClamp(spread);
    pose_.features.talk = talk_;
    pose_.features.voice = voice_level_;
    pose_.features.spread = spread_;
    pose_.features.lead = lead_;
    pose_.features.trail = trail_;
}

unsigned ProceduralFace::Damage(const ProceduralPose& previous, const ProceduralPose& current, Region* regions) {
    if (!regions) return 0;
    if (previous.mirrored != current.mirrored) {
        regions[0] = {0, 0, int16_t(kProceduralSide), int16_t(kProceduralSide)};
        return 1;
    }
    unsigned count = 0;
#ifdef DESKBOT_IS_VAMPIRE
    using F = ProceduralPose::Features;
    constexpr float F::*character_fields[] = {
#if DESKBOT_IS_VAMPIRE
        &F::x, &F::y, &F::angle, &F::width, &F::height, &F::curl,
        &F::whiskerL, &F::whiskerR,
#endif
        &F::grin, &F::blush, &F::tear, &F::heart, &F::prop, &F::propX, &F::propY,
        &F::propAngle, &F::propBeat, &F::fang,
    };
#if !DESKBOT_IS_VAMPIRE
    const auto& a=previous.features;
    const auto& b=current.features;
    const bool whiskers_changed=a.x!=b.x || a.y!=b.y || a.angle!=b.angle ||
        a.width!=b.width || a.height!=b.height || a.curl!=b.curl ||
        a.whiskerL!=b.whiskerL || a.whiskerR!=b.whiskerR;
    // Outside accents and independent props may cross the eye/mouth bounds.
    const bool extras=previous.accent>.01f || current.accent>.01f ||
        a.tear>0 || a.blush>0 || a.prop>.02f;
    if (extras) {
        regions[0]={0,0,int16_t(kProceduralSide),int16_t(kProceduralSide)};
        return 1;
    }
#endif
    for (auto field : character_fields) {
        if (previous.features.*field != current.features.*field) {
            regions[0] = {0, 0, int16_t(kProceduralSide), int16_t(kProceduralSide)};
            return 1;
        }
    }
    if (previous.features.voice != current.features.voice || previous.features.talk != current.features.talk ||
        previous.features.spread != current.features.spread
#if !DESKBOT_IS_VAMPIRE
        || whiskers_changed || previous.features.lead != current.features.lead || previous.features.trail != current.features.trail
#endif
        ) {
        float left = kProceduralSide, top = kProceduralSide, right = 0, bottom = 0;
        for (const auto* pose : {&previous, &current}) {
            const auto& mouth = pose->features;
#if DESKBOT_IS_VAMPIRE
            const float half_width = mouth.width * .58f + 8.f;
            left = std::min(left, mouth.x - half_width);
            right = std::max(right, mouth.x + half_width);
            top = std::min(top, mouth.y - std::max(53.f, mouth.height * .90f + 7.f));
            bottom = std::max(bottom, mouth.y + std::max(59.f, mouth.height * 1.04f + 7.f));
#else
            // The outer tufts pitch with the head. Include both tips and the
            // vocal lift in the same third region as the mouth.
            const float tip = mouth.width*.78f + 18.f;
            left = std::min(left,mouth.x-tip);
            right = std::max(right,mouth.x+tip);
            top = std::min(top,mouth.y-94.f);
            bottom = std::max(bottom,mouth.y+76.f);
#endif
        }
        const int x = std::max(0, int(std::floor(left)));
        const int y = std::max(0, int(std::floor(top)));
        const int r = std::min(int(kProceduralSide), int(std::ceil(right)));
        const int b = std::min(int(kProceduralSide), int(std::ceil(bottom)));
        if (r > x && b > y) regions[count++] = {int16_t(x), int16_t(y), int16_t(r-x), int16_t(b-y)};
    }
#endif
    const auto before_background = BackgroundChannels(previous);
    const auto after_background = BackgroundChannels(current);
    const bool background_blend_changed = before_background != after_background;
    if (To565(before_background[0], before_background[1], before_background[2], false) !=
        To565(after_background[0], after_background[1], after_background[2], false)) {
        regions[0] = {0, 0, int16_t(kProceduralSide), int16_t(kProceduralSide)};
        return 1;
    }
    const bool same_eye_color = previous.eye_color == current.eye_color;
    for (unsigned eye = 0; eye < 2; ++eye) {
        const auto& before = previous.eyes[eye];
        const auto& after = current.eyes[eye];
        const bool same_white = before.x == after.x && before.y == after.y &&
            before.w == after.w && before.h == after.h &&
            before.radius == after.radius && before.tilt == after.tilt;
        const bool same_pupil = before.px == after.px && before.py == after.py &&
            before.pw == after.pw && before.ph == after.ph && before.pupilArc == after.pupilArc;
        const bool same_accent = previous.accent == current.accent ||
            (previous.accent <= .01f && current.accent <= .01f);
        // Even when the flat RGB565 colour matches, blended edges can change.
        if (same_white && same_pupil && same_accent && same_eye_color && !background_blend_changed) continue;

#if defined(DESKBOT_IS_VAMPIRE) && !DESKBOT_IS_VAMPIRE
        // The cowboy's iris and moving glint extend beyond the nominal pupil.
        // Clip the whole lid, including its rotated silhouette on both frames.
        constexpr bool pupil_only = false;
#else
        const bool pupil_only = same_white && same_accent && same_eye_color && !background_blend_changed;
#endif
        float left = kProceduralSide, top = kProceduralSide, right = 0, bottom = 0;
        for (const auto* pose : {&previous, &current}) {
            const auto& shape = pose->eyes[eye];
            const float cosine = std::cos(shape.tilt);
            const float sine = std::sin(shape.tilt);
            const float cx = pupil_only ? shape.x + shape.px * cosine - shape.py * sine : shape.x;
            const float cy = pupil_only ? shape.y + shape.px * sine + shape.py * cosine : shape.y;
            const float half_w = pupil_only ? std::max(.5f, shape.pw * .5f) : shape.w * .5f;
            const float half_h = pupil_only ?
                std::max(.5f, shape.ph * .5f) + std::abs(shape.pupilArc) : shape.h * .5f;
#if defined(DESKBOT_IS_VAMPIRE) && !DESKBOT_IS_VAMPIRE
            const float ex = half_w * std::abs(cosine)*1.13f + half_h * std::abs(sine)*1.35f + 3.f;
            const float ey = half_h * std::abs(cosine)*1.35f + half_w * std::abs(sine)*1.13f + 3.f;
#else
            const float ex = half_w * std::abs(cosine) + half_h * std::abs(sine) + 2.f;
            const float ey = half_h * std::abs(cosine) + half_w * std::abs(sine) + 2.f;
#endif
            left = std::min(left, cx - ex); right = std::max(right, cx + ex);
            top = std::min(top, cy - ey); bottom = std::max(bottom, cy + ey);
            if (!pupil_only && pose->accent > .01f) {
                const float cx = shape.x + (eye ? 1.f : -1.f) * (shape.w * .44f + 14.f);
                const float cy = shape.y - shape.h * .5f - 22.f;
                const float size = 4.f + 11.f * pose->accent;
                left = std::min(left, cx - size); right = std::max(right, cx + size);
                top = std::min(top, cy - size); bottom = std::max(bottom, cy + size);
            }
        }
        const int x = std::max(0, int(std::floor(left))), y = std::max(0, int(std::floor(top)));
        const int r = std::min(int(kProceduralSide), int(std::ceil(right))), b = std::min(int(kProceduralSide), int(std::ceil(bottom)));
        if (r > x && b > y) regions[count++] = {int16_t(x), int16_t(y), int16_t(r-x), int16_t(b-y)};
    }
#if defined(DESKBOT_IS_VAMPIRE) && !DESKBOT_IS_VAMPIRE
    // Never draw a moving eye twice across overlapping eye/whisker boxes.
    if (count==3) {
        int x=kSide, y=kSide, r=0, b=0;
        for (unsigned i=0;i<count;++i) {
            const auto& box=regions[i];
            x=std::min<int>(x,box.x); y=std::min<int>(y,box.y);
            r=std::max(r,box.x+box.w); b=std::max(b,box.y+box.h);
        }
        regions[0]={int16_t(x),int16_t(y),int16_t(r-x),int16_t(b-y)};
        return 1;
    }
#endif
    return count;
}

namespace {

[[maybe_unused]] void FillPixels(uint16_t* dst, std::size_t count, uint16_t pixel) {
    if (!count) return;
    if (reinterpret_cast<std::uintptr_t>(dst) % alignof(uint32_t)) {
        *dst++ = pixel;
        --count;
    }
    // Express aligned stores directly so the S3 size build emits no memcpy call.
    typedef uint32_t PackedPixels __attribute__((__may_alias__));
    const uint32_t pair = (uint32_t(pixel) << 16) | pixel;
    for (; count >= 2; count -= 2, dst += 2) {
        *reinterpret_cast<PackedPixels*>(dst) = pair;
    }
    if (count) *dst = pixel;
}

[[maybe_unused]] void RasterizeRegions(const ProceduralPose& pose, const Region* regions, unsigned count,
                      uint16_t* out, int stride, int origin_x, int origin_y, bool swap) {
    const auto background = BackgroundChannels(pose);
    const auto eye_color = EyeChannels(pose);
    const uint16_t blank = To565(background[0], background[1], background[2], swap);
    for (unsigned i = 0; i < count; ++i) {
        const auto& region = regions[i];
        if (!region.w || !region.h) continue;
        auto* row_start = out + std::size_t(region.y - origin_y) * stride + (region.x - origin_x);
        if (region.w == stride) {
            FillPixels(row_start, std::size_t(region.w) * region.h, blank);
        } else {
            for (int row = 0; row < region.h; ++row) {
                FillPixels(row_start + std::size_t(row) * stride, region.w, blank);
            }
        }
    }

    uint16_t white[kSide], black[kSide];
    float white_spans[64], pupil_spans[64];
    for (unsigned eye = 0; eye < 2; ++eye) {
        const auto& shape = pose.eyes[eye];
        Outline white_shape, pupil_shape;
        white_shape.White(shape);
        pupil_shape.Pupil(shape);
        const float accent_x = shape.x + (eye ? 1.f : -1.f) * (shape.w * .44f + 14.f);
        const float accent_y = shape.y - shape.h * .5f - 22.f;
        const float accent_size = pose.accent > .01f ? 4.f + 11.f * pose.accent : 0.f;
        auto min = white_shape.min;
        auto max = white_shape.max;
        if (accent_size > 0.f) {
            min = {std::min(min.x, accent_x - accent_size), std::min(min.y, accent_y - accent_size)};
            max = {std::max(max.x, accent_x + accent_size), std::max(max.y, accent_y + accent_size)};
        }
        // Restart the row scan for each clip, reusing its outline and sorted edges.
        for (unsigned i = 0; i < count; ++i) {
            const auto& region = regions[i];
            const int left = std::max<int>(region.x, int(std::floor(min.x)));
            const int right = std::min(region.x + region.w, int(std::ceil(max.x)));
            const int top = std::max<int>(region.y, int(std::floor(min.y)));
            const int bottom = std::min(region.y + region.h, int(std::ceil(max.y)));
            const int columns = right - left;
            if (columns <= 0 || top >= bottom) continue;
            white_shape.ResetScan();
            pupil_shape.ResetScan();
            for (int row = top; row < bottom; ++row) {
                std::fill(white, white + columns, 0);
                std::fill(black, black + columns, 0);
                for (float sample : {.25f, .75f}) {
                    const float sample_y = row + sample;
                    const unsigned whites = white_shape.Intersections(sample_y, white_spans);
                    if (whites >= 2) {
                        const unsigned pupils = pupil_shape.Intersections(sample_y, pupil_spans);
                        for (unsigned a = 0; a + 1 < whites; a += 2) {
                            Cover(white, white_spans[a], white_spans[a+1], left, columns);
                            for (unsigned b = 0; b + 1 < pupils; b += 2)
                                Cover(black, std::max(white_spans[a], pupil_spans[b]),
                                      std::min(white_spans[a+1], pupil_spans[b+1]), left, columns);
                        }
                    }
                    const float accent_half_width = accent_size - std::abs(sample_y - accent_y);
                    if (accent_half_width > 0.f)
                        Cover(white, accent_x - accent_half_width, accent_x + accent_half_width, left, columns);
                }
                auto* dest = out + size_t(row - origin_y) * stride + (left - origin_x);
                for (int col = 0; col < columns; ++col) {
                    const unsigned coverage = std::min(256u, unsigned(white[col]));
                    if (!coverage) continue;
                    const unsigned pupil = std::min(coverage, unsigned(black[col]));
                    const unsigned uncovered = 256 - coverage;
                    const unsigned color[3] = {
                        (background[0] * uncovered + eye_color[0] * (coverage - pupil) + 128) >> 8,
                        (background[1] * uncovered + eye_color[1] * (coverage - pupil) + 128) >> 8,
                        (background[2] * uncovered + eye_color[2] * (coverage - pupil) + 128) >> 8};
                    dest[col] = To565(color[0], color[1], color[2], swap);
                }
            }
        }
    }
}
}  // namespace

#ifdef DESKBOT_IS_VAMPIRE
void DrawCharacter(const ProceduralPose& pose, uint16_t* pixels, int x, int y,
                   int width, int height, int stride, bool swap, CharacterInk* ink = nullptr);
#endif

bool ProceduralFace::Draw(int x, int y, int width, int height, uint16_t* out, int stride, bool swap) const {
    if (!initialized_ || !out || x < 0 || y < 0 || width < 0 || height < 0 ||
        width > kSide - x || height > kSide - y || stride < width) return false;
    if (width && height) {
#ifdef DESKBOT_IS_VAMPIRE
        DrawCharacter(pose_, out, x, y, width, height, stride, swap);
#else
        const Region region{int16_t(x), int16_t(y), int16_t(width), int16_t(height)};
        RasterizeRegions(pose_, &region, 1, out, stride, x, y, swap);
#endif
    }
    return true;
}

bool ProceduralFace::DrawRegions(const Region* regions, unsigned count, uint16_t* out,
                                  int stride, bool swap, CharacterInk* ink) const {
#ifndef DESKBOT_IS_VAMPIRE
    (void)ink;
#endif
    if (!initialized_ || !out || stride < kSide || (count && !regions)) return false;
    for (unsigned i = 0; i < count; ++i) {
        const auto& region = regions[i];
        if (region.x < 0 || region.y < 0 || region.w < 0 || region.h < 0 ||
            region.x + region.w > kSide || region.y + region.h > kSide) return false;
    }
    if (count) {
#ifdef DESKBOT_IS_VAMPIRE
        for (unsigned i = 0; i < count; ++i) {
            const auto& region = regions[i];
            DrawCharacter(pose_, out + std::size_t(region.y) * stride + region.x,
                          region.x, region.y, region.w, region.h, stride, swap, i == 0 ? ink : nullptr);
        }
#else
        RasterizeRegions(pose_, regions, count, out, stride, 0, 0, swap);
#endif
    }
    return true;
}

}  // namespace deskbot_face

#ifdef DESKBOT_IS_VAMPIRE
#include "character_raster.inc"
#endif
