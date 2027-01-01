#include "studio_layered_face.inc"
#include "studio_procedural_face.inc"
#include "studio_voice_mouth.h"
#include <cassert>
#include <chrono>
#include <fstream>
#include <iostream>
#include <vector>

using namespace deskbot_face;

std::vector<uint16_t> Frame(const ProceduralFace& face, int tile = 360, bool swap = false) {
    std::vector<uint16_t> pixels(kSide * kSide);
    for (int row = 0; row < kSide; row += tile)
        assert(face.Draw(0, row, kSide, std::min(tile, kSide - row), pixels.data() + row*kSide, kSide, swap));
    return pixels;
}

int main(int argc, char** argv) {
    const int16_t silence[] = {0, 0, 0, 0};
    const int16_t soft_voice[] = {600, -900, 800, -700};
    const int16_t loud_voice[] = {9000, -12000, 11000, -10000};
    assert(MeasureSpeech(silence, 4).level == 0);
    assert(MeasureSpeech(nullptr, 8).level == 0);
    const auto soft = MeasureSpeech(soft_voice, 4);
    const auto loud = MeasureSpeech(loud_voice, 4);
    const int16_t smooth[] = {1000,1000,1000,1000};
    const int16_t bright[] = {1000,-1000,1000,-1000};
    assert(soft.level > 0 && loud.level > soft.level);
    assert(MeasureSpeech(smooth, 4).level == MeasureSpeech(bright, 4).level);
    assert(MeasureSpeech(smooth, 4).brightness < MeasureSpeech(bright, 4).brightness);
    VoiceMouthEnvelope envelope;
    envelope.Advance({},true,40);
    assert(!envelope.Weight());
    envelope.Advance(loud,true,40);
    const float attack = envelope.Open();
    assert(attack > 0 && attack < 1);
    assert(envelope.Lead() > envelope.Trail() && envelope.Trail()==0);
    envelope.Advance({},true,40);
    assert(envelope.Open() < attack && envelope.Weight() > .7f);
    assert(envelope.Trail()>0);
    for (int i=0; i<20; ++i) envelope.Advance(loud,false,40);
    assert(!envelope.Weight() && !envelope.Open() && !envelope.Spread());
    assert(!envelope.Lead() && !envelope.Trail());

    ProceduralFace face;
    assert(face.Init());
    assert(sizeof(face) < 2048);
    assert(!face.Request("missing"));
    assert(!face.Draw(-1, 0, 360, 360, nullptr, 360));
    const auto initial = Frame(face);
    assert(initial == Frame(face, 32));
    const auto swapped = Frame(face, 60, true);
    for (size_t i = 0; i < initial.size(); ++i)
        assert(initial[i] == uint16_t(swapped[i] >> 8 | swapped[i] << 8));

    // Cover overlapping, out-of-order clips and preserve the rest of the frame.
    const Region clips[] = {{80, 160, 140, 40}, {100, 120, 160, 60}};
    constexpr int stride = kSide + 4;
    constexpr uint16_t untouched = 0x1234;
    std::vector<uint16_t> clipped(stride * kSide, untouched);
    assert(face.DrawRegions(clips, 2, clipped.data(), stride, true));
    assert(face.DrawRegions(nullptr, 0, clipped.data(), stride, true));
    for (int y = 0; y < kSide; ++y) {
        for (int x = 0; x < stride; ++x) {
            const bool covered = std::any_of(std::begin(clips), std::end(clips), [&](const Region& r) {
                return x >= r.x && x < r.x + r.w && y >= r.y && y < r.y + r.h;
            });
            assert(clipped[y * stride + x] == (covered ? swapped[y * kSide + x] : untouched));
        }
    }
    const auto& tile = clips[0];
    std::vector<uint16_t> compact(tile.w * tile.h);
    assert(face.Draw(tile.x, tile.y, tile.w, tile.h, compact.data(), tile.w, true));
    for (int row = 0; row < tile.h; ++row) {
        assert(std::equal(compact.data() + row * tile.w, compact.data() + (row + 1) * tile.w,
                          swapped.data() + (tile.y + row) * kSide + tile.x));
    }

#ifdef DESKBOT_IS_VAMPIRE
    ProceduralFace speaking;
    assert(speaking.Init());
    speaking.SetSpeech(0,0,0);
    const auto closed_mouth = Frame(speaking);
    const auto closed_pose = speaking.CurrentPose();
    speaking.SetSpeech(1,.88f,.22f);
    const auto open_pose = speaking.CurrentPose();
    Region mouth_regions[3];
    const unsigned mouth_damage_count = ProceduralFace::Damage(closed_pose, open_pose, mouth_regions);
    assert(mouth_damage_count == 1);
    assert(mouth_regions[0].w < kSide && mouth_regions[0].h < kSide);
    auto partial_mouth = closed_mouth;
    assert(speaking.DrawRegions(mouth_regions, mouth_damage_count, partial_mouth.data(), kSide));
    const auto open_mouth = Frame(speaking);
    assert(partial_mouth == open_mouth);
    assert(closed_mouth != open_mouth);
    // Upper lip and both corners must move independently from the jaw.
    for (const auto* semantic : kProceduralSemanticNames) {
        assert(speaking.Request(semantic, true));
        speaking.Advance(550);
        speaking.SetSpeech(1,.5f,0);
        auto patch = Frame(speaking);
        auto round = speaking.CurrentPose();
        speaking.SetSpeech(1,.5f,1);
        assert(speaking.Damage(round,mouth_regions)==1);
        const auto wide = Frame(speaking);
        assert(wide!=patch);
        assert(speaking.DrawRegions(mouth_regions, 1, patch.data(), kSide));
        assert(wide==patch);
        speaking.SetSpeech(1,0,0);
        auto pause = Frame(speaking);
        assert(pause!=wide);
        speaking.SetSpeech(0,0,0);
    }
    assert(!std::equal(closed_mouth.begin()+225*kSide,closed_mouth.begin()+258*kSide,
                       open_mouth.begin()+225*kSide));
#if !DESKBOT_IS_VAMPIRE
    assert(speaking.Init());
    speaking.SetSpeech(1,.7f,.35f,.2f,0);
    for (const auto* cue : {"silly", "eat"}) {
        ProceduralFace onset;
        assert(onset.Init() && onset.Request(cue, true));
        auto saved=onset.CurrentPose();
        auto pixels=Frame(onset);
        onset.Advance(25);
        onset.SetSpeech(1,.5f,1,.72f,.34f);
        unsigned n=onset.Damage(saved,mouth_regions);
        assert(n<=3 && onset.DrawRegions(mouth_regions,n,pixels.data(),kSide));
        assert(pixels==Frame(onset));
    }
    auto tufts=speaking.CurrentPose();
    tufts.features.whiskerL+=.25f;
    assert(ProceduralFace::Damage(speaking.CurrentPose(),tufts,mouth_regions)==1);
    assert(mouth_regions[0].w*mouth_regions[0].h<kSide*kSide/2);
#endif
    // Alternate back buffers just as FaceRaster does. An earlier frame of
    // the same buffer, not the last visible frame, determines the old bounds.
    ProceduralFace alternating;
    assert(alternating.Init());
    ProceduralPose stale[2]={alternating.CurrentPose(),alternating.CurrentPose()};
    std::vector<uint16_t> buffers[2]={Frame(alternating,360,true),Frame(alternating,360,true)};
    unsigned tick=0;
#if !DESKBOT_IS_VAMPIRE
    unsigned partial=0;
#endif
    CharacterInk ink[2]{};
    auto lcd=buffers[0];
    std::size_t submitted=0, original=0;
    const Region screen{0,0,kSide,kSide};
    for (int j=0;j<2;++j)
        assert(alternating.DrawRegions(&screen,1,buffers[j].data(),kSide,true,&ink[j]));
    for (const auto* name : kProceduralSemanticNames) {
        assert(alternating.Request(name,true));
        for (unsigned t=0;t<48;++t,++tick) {
            const unsigned index=tick%2;
            alternating.Advance(25+15*(t%5));
            alternating.SetGaze({float(int(t%35)-17),float(int(t%21)-10),.08f});
            alternating.SetSpeech(t%8 ? 1.f : 0.f, (t%11)/10.f, (t%7)/6.f, (t%6)/5.f, (t%9)/8.f);
            if (t==42) alternating.Cancel();
            Region dirty[3];
            const auto changes=alternating.Damage(stale[index],dirty);
            assert(changes<=3);
#if !DESKBOT_IS_VAMPIRE
            if (changes==1 && dirty[0].w*dirty[0].h<kSide*kSide) ++partial;
#endif
            assert(alternating.DrawRegions(dirty,changes,buffers[index].data(),kSide,true,&ink[index]));
            assert(buffers[index]==Frame(alternating,360,true));
            const auto prior_count=alternating.Damage(stale[index^1],dirty);
            for (unsigned j=0;j<prior_count;++j) original+=dirty[j].w*dirty[j].h;
            const auto& displayed = stale[index^1];
            const bool same_background = std::equal(displayed.color, displayed.color+3,
                                                    alternating.CurrentPose().color);
            const auto sent = same_background ? ink[index].ClipDamage(ink[index^1],dirty,prior_count)
                                              : prior_count;
            assert(sent<=3);
            if (!prior_count) assert(!sent);
            for (unsigned j=0;j<sent;++j) {
                const auto& r=dirty[j];
                assert(r.x>=0 && r.y>=0 && r.w>0 && r.h>0 && r.x+r.w<=kSide && r.y+r.h<=kSide);
                if (sent && same_background) assert(!(r.x & 1) && !(r.w & 1));
                submitted+=r.w*r.h;
                for (int y=r.y;y<r.y+r.h;++y) {
                    const int pos=y*kSide+r.x;
                    std::copy_n(buffers[index].data()+pos,r.w,lcd.data()+pos);
                }
            }
            assert(lcd==buffers[index]);
            stale[index]=alternating.CurrentPose();
        }
    }
    assert(tick==29*48);
    assert(submitted*4<original*3);
#if !DESKBOT_IS_VAMPIRE
    assert(partial>0);
    auto first=Frame(speaking);
    auto prior=speaking.CurrentPose();
    speaking.SetSpeech(1,.7f,.35f,.9f,.3f);
    assert(first!=Frame(speaking));
    assert(speaking.Damage(prior,mouth_regions)==1);
    assert(speaking.DrawRegions(mouth_regions,1,first.data(),kSide));
    assert(first==Frame(speaking));
    speaking.SetSpeech(0,0,0);
    assert(Frame(speaking)==closed_mouth);
#endif
#endif

    // Exercise odd row widths and varying alignment without touching the padding.
    constexpr int fill_stride = 7;
    constexpr int fill_height = 3;
    for (const bool swap : {false, true}) {
        alignas(uint32_t) uint16_t pixels[fill_stride * fill_height + 1];
        std::fill(std::begin(pixels), std::end(pixels), untouched);
        assert(face.Draw(1, 1, 5, fill_height, pixels + 1, fill_stride, swap));
        assert(pixels[0] == untouched);
        for (int y = 0; y < fill_height; ++y) {
            for (int x = 0; x < fill_stride; ++x) {
                const auto expected = x < 5 ? (swap ? swapped[0] : initial[0]) : untouched;
                assert(pixels[1 + y * fill_stride + x] == expected);
            }
        }
    }

    // Quantization can leave the flat fill unchanged while the blended edges move.
    auto before_color = face.CurrentPose();
    auto after_color = before_color;
    before_color.color[0] = 32;
    after_color.color[0] = 39;
    const Region full{0, 0, kSide, kSide};
    std::vector<uint16_t> full_before(kSide * kSide), full_after(kSide * kSide);
    RasterizeRegions(before_color, &full, 1, full_before.data(), kSide, 0, 0, true);
    RasterizeRegions(after_color, &full, 1, full_after.data(), kSide, 0, 0, true);
    assert(full_before[0] == full_after[0] && full_before != full_after);
    auto partial_after = full_before;
    Region color_damage[3];
    const unsigned color_damage_count = ProceduralFace::Damage(before_color, after_color, color_damage);
    assert(color_damage_count == 2);
    RasterizeRegions(after_color, color_damage, color_damage_count, partial_after.data(), kSide, 0, 0, true);
    assert(partial_after == full_after);
    after_color.color[0] = 40;
    assert(ProceduralFace::Damage(before_color, after_color, color_damage) == 1);
    assert(color_damage[0].w == kSide && color_damage[0].h == kSide);

    // Changing the eye pigment redraws only the two eye regions and matches a full frame.
    auto before_eyes = face.CurrentPose();
    auto after_eyes = before_eyes;
    after_eyes.eye_color = 0xff2010u;
    std::vector<uint16_t> full_eyes(kSide * kSide), partial_eyes(kSide * kSide);
    RasterizeRegions(before_eyes, &full, 1, full_eyes.data(), kSide, 0, 0, false);
    partial_eyes = full_eyes;
    const unsigned eye_damage_count = ProceduralFace::Damage(before_eyes, after_eyes, color_damage);
    assert(eye_damage_count == 2);
    RasterizeRegions(after_eyes, color_damage, eye_damage_count, partial_eyes.data(), kSide, 0, 0, false);
    RasterizeRegions(after_eyes, &full, 1, full_eyes.data(), kSide, 0, 0, false);
    assert(partial_eyes == full_eyes);
    assert(full_eyes != Frame(face));

    static_assert(kProceduralSemanticCount == 29);
    for (unsigned i = 0; i < kProceduralSemanticCount; ++i)
        assert(FindProceduralSemantic(kProceduralSemanticNames[i]) == i);
    ProceduralFace doze;
    assert(doze.Init() && doze.Request("sleepy"));
    doze.Advance(kProceduralTransitionMs + motion_tried[sizeof(motion_tried)/sizeof(ProceduralKey)-1].ms + kProceduralTransitionMs/2);
    const auto bridge = Frame(doze);
    assert(doze.Request("tried") && doze.GetPhase() == Phase::Exit && Frame(doze) == bridge);
    doze.Advance(kProceduralTransitionMs);
    assert(doze.GetPhase() == Phase::Idle);
    unsigned redraws = 0, switches = 0, avoided_full_redraws = 0;
    for (unsigned cadence : {40u, 65u, 95u, 120u}) {
        for (const auto* semantic : kProceduralSemanticNames) {
            const auto before = Frame(face);
            assert(face.Request(semantic, true));
            assert(Frame(face) == before);
            ++switches;
            for (unsigned tick = 0; tick < 16; ++tick) {
                const auto old_pose = face.CurrentPose();
                auto patched = Frame(face);
                face.Advance(cadence);
                Region regions[3];
                const auto count = face.Damage(old_pose, regions);
                auto batched = patched;
                assert(face.DrawRegions(regions, count, batched.data(), kSide));
                for (unsigned i = 0; i < count; ++i) {
                    const auto& r = regions[i];
                    assert(face.Draw(r.x,r.y,r.w,r.h,patched.data()+r.y*kSide+r.x,kSide));
                }
                assert(batched == patched);
                const auto next = Frame(face);
                assert(patched == next);
                if (EyeChannels(old_pose) != EyeChannels(face.CurrentPose()) &&
                    (count != 1 || regions[0].w != kSide || regions[0].h != kSide)) {
                    assert(patched[0] == next[0]);
                    ++avoided_full_redraws;
                }
                assert(Frame(face) == Frame(face, 32));
                ++redraws;
            }
            const auto cancelling = Frame(face);
            face.Cancel();
            assert(Frame(face) == cancelling);
        }
    }
    unsigned interrupts = 0;
    for (unsigned offset : {1u, 40u, 119u, 240u, 359u}) {
        ProceduralFace fast;
        assert(fast.Init());
        assert(fast.Request("happy"));
        for (unsigned ms = 0; ms < offset; ms += 40)
            fast.Advance(std::min(40u, offset - ms));
        assert(fast.GetPhase() == Phase::Entry);
        const auto happy = Frame(fast);
        assert(fast.Request("surprised"));
        assert(fast.Clock() == 0 && Frame(fast) == happy);
        fast.Advance(40);
        const auto surprise = Frame(fast);
        assert(surprise != happy);
        assert(fast.Request("thinking"));
        assert(fast.Clock() == 0 && Frame(fast) == surprise);
        fast.Advance(65);
        const auto thinking = Frame(fast);
        assert(thinking != surprise);
        fast.Cancel();
        assert(fast.GetPhase() == Phase::Exit && Frame(fast) == thinking);
        fast.Advance(offset);
        assert(fast.GetPhase() == Phase::Exit);
        const auto exiting = Frame(fast);
        assert(fast.Request("surprised"));
        assert(fast.GetPhase() == Phase::Entry && Frame(fast) == exiting);
        fast.Advance(40);
        const auto resumed = Frame(fast);
        fast.Cancel();
        assert(Frame(fast) == resumed);
        fast.Advance(360);
        assert(fast.GetPhase() == Phase::Idle && Frame(fast) == initial);
        interrupts += 5;
    }

    face.Cancel(); face.Advance(10000);
    assert(face.GetPhase() == Phase::Idle);
    const auto idle = Frame(face);
    face.SetGaze({18, -10, .08f});
    assert(Frame(face) != idle);
    const auto looking = Frame(face);
    assert(face.Request("happy"));
    assert(Frame(face) == looking);
    face.Advance(400);
    assert(!face.AcceptsGaze());
    face.Request("listening"); face.Advance(400);
    assert(face.AcceptsGaze());
    face.Advance(60000);
    assert(face.GetPhase() == Phase::Body);

    ProceduralFace sleepy, tired;
    assert(sleepy.Init() && tired.Init());
    sleepy.Request("sleepy"); tired.Request("tried");
    for (unsigned i = 0; i < 80; ++i) {
        sleepy.Advance(40); tired.Advance(40);
        assert(Frame(sleepy) == Frame(tired));
    }
    if (argc > 1) {
        std::ofstream ppm(argv[1], std::ios::binary);
        face.Init(); face.Request(argc > 2 ? argv[2] : "happy"); face.Advance(610);
        const auto pixels = Frame(face);
        ppm << "P6\n360 360\n255\n";
        for (auto p : pixels) {
            const char rgb[] = {char((p>>11)*255/31), char(((p>>5)&63)*255/63), char((p&31)*255/31)};
            ppm.write(rgb, 3);
        }
    }
#if defined(DESKBOT_IS_VAMPIRE) && DESKBOT_IS_VAMPIRE
    assert(avoided_full_redraws == 0);
#else
    assert(avoided_full_redraws > 0);
#endif
    std::cout << "{\"semantics\":29,\"switches\":" << switches << ",\"redraws\":" << redraws
              << ",\"avoided_full_redraws\":" << avoided_full_redraws
#ifdef DESKBOT_IS_VAMPIRE
              << ",\"submitted_pixels\":" << submitted << ",\"original_pixels\":" << original
#endif
              << ",\"interrupts\":" << interrupts << ",\"state_bytes\":" << sizeof(face)
              << ",\"snapshot_bytes\":0}\n";
}
