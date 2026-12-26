#include "studio_layered_face.inc"
#include "studio_procedural_face.inc"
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
                if (BackgroundChannels(old_pose) != BackgroundChannels(face.CurrentPose()) &&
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
    assert(avoided_full_redraws > 0);
    std::cout << "{\"semantics\":29,\"switches\":" << switches << ",\"redraws\":" << redraws
              << ",\"avoided_full_redraws\":" << avoided_full_redraws
              << ",\"interrupts\":" << interrupts << ",\"state_bytes\":" << sizeof(face)
              << ",\"snapshot_bytes\":0}\n";
}
