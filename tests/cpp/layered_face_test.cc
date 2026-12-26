#include "studio_layered_face.inc"
#include <array>
#include <cassert>
#include <chrono>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>
using namespace deskbot_face;
std::vector<uint8_t> Read(const char* file) {
    std::ifstream in(file,std::ios::binary);
    return {std::istreambuf_iterator<char>(in),std::istreambuf_iterator<char>()};
}
std::vector<uint16_t> Frame(Player& player,int tile=360,bool swap=false) {
    std::vector<uint16_t> out(kSide*kSide);
    for(int y=0;y<kSide;y+=tile)
        assert(player.Draw(0,y,kSide,std::min(tile,kSide-y),out.data()+y*kSide,kSide,swap));
    return out;
}
uint64_t Hash(const std::vector<uint16_t>& pixels) {uint64_t n=1469598103934665603ull;for(auto p:pixels)n=(n^p)*1099511628211ull;return n;}
int main(int argc,char** argv) {
    assert(argc>=2);
    auto raw=Read(argv[1]);Pack pack;
    if(!pack.Open(raw.data(),raw.size())) {std::cout<<"{\"valid\":false}\n";return 0;}
    if(argc>2 && std::string(argv[2])=="validate") {std::cout<<"{\"valid\":true}\n";return 0;}
    std::vector<uint8_t> workspace(kSnapshotBytes);Player player;
    assert(player.Init(pack,workspace.data(),workspace.size()));
    assert(!player.Init(pack,workspace.data(),workspace.size()-1));
#if DESKBOT_FACE_RASTER
    if (argc > 2 && std::string(argv[2]) == "gaze-suite") {
        VoiceGaze voice;
        assert(!voice.Sample(50, 100, 1));
        assert(!voice.Sample(130, 160, 1));
        assert(!voice.Sample(52, 220, 1));
        assert(!voice.Sample(62, 280, 1));
        assert(voice.Sample(60, 340, 1) == EncodeGaze(35, 180));
        assert(!voice.Sample(60, 400, 3));
        assert(!voice.Sample(60, 600, 3));
        assert(!voice.Sample(90, 660, 3));
        assert(!voice.Sample(130, 720, 3));
        assert(!voice.Sample(125, 780, 3));
        assert(voice.Sample(120, 840, 3) == EncodeGaze(325, 180));
        const auto target = VoiceGaze::Target(60);
        VoiceGaze staged;
        assert(!staged.Sample(60, 100, 8));
        assert(!staged.Sample(60, 160, 8));
        assert(staged.Sample(60, 220, 8) == target);
        const auto earliest = staged.EarliestSample(target, 300000, 8);
        assert(earliest == 220000);
        VoiceGazePresentation unseen{220000, 219999, target};
        assert(!unseen.Matches(target, earliest, 300000));
        VoiceGazePresentation shown{220000, 240000, target};
        assert(shown.Matches(target, earliest, 300000));
        assert(!shown.Matches(EncodeGaze(325, 180), earliest, 300000));
        assert(!shown.Matches(target, earliest, 800001));

        GazeContact contact;
        assert(contact.Update(180, 180, true, true, false, 30));
        assert(contact.Update(207, 180, true, true, false, 30));
        assert(!contact.Dragged());
        assert(contact.Update(340, 180, true, true, true, 30));
        assert(contact.Update(180, 180, true, true, false, 30));
        assert(!contact.Update(180, 180, false, true, false, 30));
        assert(contact.Dragged());
        assert(contact.Update(180, 180, true, true, false, 30));
        assert(!contact.Dragged());
        contact.Cancel();
        assert(!contact.Update(182, 180, true, true, false, 30));
        assert(!contact.Update(182, 180, false, true, false, 30));
        assert(!contact.Update(20, 180, true, true, true, 30));
        assert(!contact.Update(120, 180, true, true, false, 30));
        assert(!contact.Update(120, 180, false, false, false, 30));
        assert(!contact.Update(180, 180, true, false, false, 30));
        assert(!contact.Update(180, 180, true, true, false, 30));
        assert(!contact.Update(180, 180, false, true, false, 30));

        const auto neutral = Frame(player);
        player.SetGaze({});
        assert(Frame(player) == neutral);
        if (!pack.ClipPupils()) {
            assert(!player.AcceptsGaze());
            player.SetGaze({18, -10, 0.10f});
            assert(Frame(player) == neutral);
            std::cout << "{\"gaze\":true,\"pupil_gaze\":false}\n";
            return 0;
        }
        assert(player.AcceptsGaze());

        LiveGaze gaze;
        const auto point = EncodeGaze(359, 30);
        for (unsigned i = 0; i < 12; ++i)
            player.SetGaze(gaze.Advance(point, 40, player.AcceptsGaze()));
        const auto looking = Frame(player);
        assert(looking != neutral);
        const auto visible = player.CurrentPose();
        const auto next = gaze.Advance(EncodeGaze(0, 280), 40, true);
        player.SetGaze(next);
        auto patched = looking;
        Region regions[3];
        unsigned count = player.Damage(visible, regions), pixels = 0;
        for (unsigned i = 0; i < count; ++i) {
            const auto& r = regions[i];
            assert(player.Draw(r.x, r.y, r.w, r.h, patched.data()+r.y*kSide+r.x, kSide));
            pixels += unsigned(r.w) * r.h;
        }
        assert(pixels > 0 && pixels < kSide*kSide);
        const auto before_switch = Frame(player);
        assert(patched == before_switch);
        assert(player.Request("listening"));
        assert(!player.AcceptsGaze());
        const auto start = Frame(player);
        unsigned freeze_difference = 0;
        for (size_t i = 0; i < start.size(); ++i)
            freeze_difference += start[i] != before_switch[i];
        assert(freeze_difference < pixels / 20);
        player.SetGaze(gaze.Advance(point, 40, false));
        assert(Frame(player) == start);
        player.Advance(pack.TransitionMs());
        assert(player.AcceptsGaze());
        assert(player.Request("happy"));
        player.Advance(pack.TransitionMs());
        assert(!player.AcceptsGaze());
        const auto happy = Frame(player);
        player.SetGaze({18, -10, 0.10f});
        assert(Frame(player) == happy);
        player.Cancel();
        player.Advance(pack.TransitionMs());
        assert(player.AcceptsGaze());
        for (unsigned i = 0; i < 12; ++i)
            player.SetGaze(gaze.Advance(point, 40, true));
        float rebound = 0;
        GazeOffset offset;
        for (unsigned i = 0; i < 40; ++i) {
            offset = gaze.Advance(0, 40, true);
            rebound = std::min(rebound, offset.x);
            player.SetGaze(offset);
        }
        assert(rebound < -1.f);
        assert(!offset.x && !offset.y && !offset.lid);
        assert(Frame(player) == neutral);
        std::cout << "{\"gaze\":true,\"pupil_gaze\":true,\"dirty_pixels\":" << pixels
                  << ",\"switch_edge_pixels\":" << freeze_difference
                  << ",\"rebound_px\":" << rebound << "}\n";
        return 0;
    }
#endif
    if (argc > 2 && std::string(argv[2]) == "retarget-suite") {
        std::vector<uint8_t> control_workspace(kSnapshotBytes);
        Player control;
        const auto duration = pack.TransitionMs();
        unsigned redraws = 0;
        auto verify_redraw = [&](const Pose& previous, std::vector<uint16_t> pixels) {
            Region regions[3];
            const auto count = player.Damage(previous, regions);
            for (unsigned i = 0; i < count; ++i) {
                const auto& r = regions[i];
                assert(player.Draw(r.x, r.y, r.w, r.h, pixels.data() + r.y * kSide + r.x, kSide));
            }
            assert(pixels == Frame(player));
            ++redraws;
        };
        auto step = [&](unsigned ms) {
            const auto previous = player.CurrentPose();
            auto pixels = Frame(player);
            player.Advance(ms);
            verify_redraw(previous, std::move(pixels));
        };
        auto change = [&](const char* name) {
            const auto before = Frame(player);
            assert(player.Request(name, true));
            assert(Frame(player) == before);
        };
        auto center = [](const Rect& r) { return (r.x + r.r) * .5f; };
        for (unsigned interval : {40u, 65u, 95u, 120u}) {
            assert(player.Init(pack, workspace.data(), workspace.size()));
            assert(control.Init(pack, control_workspace.data(), control_workspace.size()));
            change("happy");
            player.Advance(duration);
            player.Advance(400 - interval);
            const auto earlier = player.CurrentPose();
            player.Advance(interval);
            const auto moving = player.CurrentPose();
            assert(player.GetPhase() == Phase::Body);
            change("surprised");
            const auto handed_off = player.CurrentPose();
            step(20); // The left white layer is still in its entry delay.
            const float incoming = center(moving.eyes[0].rect) - center(earlier.eyes[0].rect);
            const float outgoing = center(player.CurrentPose().eyes[0].rect) - center(handed_off.eyes[0].rect);
            assert(std::abs(incoming) > .01f);
            const float decay = 1.f - 20.f / duration;
            const float expected = std::clamp(incoming / interval, -.24f, .24f) * 20 * decay * decay * decay;
            assert(std::abs(outgoing - expected) < .001f);
            step(interval);
            assert(player.GetPhase() == Phase::Entry);
            change("thinking");
            change("winking");
            change("thinking");
            for (unsigned elapsed = 0; elapsed < duration;) {
                const auto advance = std::min(interval, duration - elapsed);
                elapsed += advance;
                step(advance);
            }
            assert(player.GetPhase() == Phase::Body);
            assert(control.Request("thinking", true));
            control.Advance(duration);
            assert(Frame(player) == Frame(control));
            step(interval);
            const auto before_cancel = Frame(player);
            player.Cancel();
            assert(Frame(player) == before_cancel);
            step(duration);
            assert(player.GetPhase() == Phase::Idle);
        }
        // A delayed scheduler sample must not invent a drift.
        assert(player.Init(pack, workspace.data(), workspace.size()));
        change("happy");
        player.Advance(duration);
        player.Advance(400);
        change("surprised");
        const auto stable = player.CurrentPose();
        step(20);
        assert(center(player.CurrentPose().eyes[0].rect) == center(stable.eyes[0].rect));
#if DESKBOT_FACE_RASTER
        // A gaze layer may straddle either edge. The bounded freeze copies
        // only visible pixels and still provides a seamless entry.
        for (float offset : {-186.f, 186.f, 720.f}) {
            assert(player.Init(pack, workspace.data(), workspace.size()));
            player.Advance(40);
            player.SetGaze({offset, -.25f, .087f});
            change("listening");
            step(65);
            const auto before_cancel = Frame(player);
            player.Cancel();
            assert(Frame(player) == before_cancel);
        }
#endif
        std::cout << "{\"retarget\":true,\"cadences\":4,\"validated_redraws\":" << redraws << "}\n";
        return 0;
    }
    if (argc > 2 && std::string(argv[2]) == "background-suite") {
        unsigned checked = 0;
        const std::array<unsigned, 4> sample_intervals{40, 75, 100, 120};
        for (const char* semantic : {"surprised", "shocked", "happy"}) {
            const Clip idle = pack.GetClip(unsigned(pack.Find("idle")));
            const Clip target = pack.GetClip(unsigned(pack.Find(semantic)));
            for (unsigned interval : sample_intervals) {
                assert(player.Init(pack, workspace.data(), workspace.size()));
                const unsigned duration = pack.TransitionMs();
                auto sample = [&](const uint8_t* from, const uint8_t* to) {
                    unsigned elapsed = 0;
                    while (true) {
                        const double progress = double(elapsed) / duration;
                        const double weight = (2 * progress + progress * progress * (3 - 2 * progress)) / 3;
                        for (unsigned channel = 0; channel < 3; ++channel) {
                            const double expected = from[channel] + (to[channel] - from[channel]) * weight;
                            assert(std::abs(player.CurrentPose().color[channel] - expected) <= 0.5001);
                        }
                        if (elapsed == duration) break;
                        const unsigned step = std::min(interval, duration - elapsed);
                        player.Advance(step);
                        elapsed += step;
                    }
                    ++checked;
                };
                assert(player.Request(semantic, true));
                sample(idle.color, target.color);
                assert(player.GetPhase() == Phase::Body);
                assert(Frame(player, 32, true) == Frame(player, 60, true));
                player.Cancel();
                sample(target.color, idle.color);
                assert(player.GetPhase() == Phase::Idle);
                assert(player.Request(semantic, true));
                player.Advance(interval);
                const auto interrupted = Frame(player, 60, true);
                assert(player.Request("listening", true));
                assert(Frame(player, 32, true) == interrupted);
            }
        }
        std::cout << "{\"valid\":true,\"color_sequences\":" << checked << "}\n";
        return 0;
    }
    if(argc>2 && std::string(argv[2])=="damage-suite") {
        unsigned partial=0,checked=0;
#if DESKBOT_FACE_RASTER
        // Each back buffer was last used two frames earlier. Compare its
        // incremental update with the full renderer before it becomes front.
        std::array<std::vector<uint16_t>,2> buffers{Frame(player,360,true),Frame(player,360,true)};
        std::array<Pose,2> poses{player.CurrentPose(),player.CurrentPose()};
        unsigned front=0;
        auto verify_back=[&] {
            const unsigned back=front^1;
            Region regions[3];
            const unsigned count=Player::Damage(poses[back],player.CurrentPose(),regions);
            for(unsigned i=0;i<count;++i) {
                const auto& r=regions[i];
                assert(player.Draw(r.x,r.y,r.w,r.h,buffers[back].data()+r.y*kSide+r.x,kSide,true));
            }
            assert(buffers[back]==Frame(player,360,true));
            poses[back]=player.CurrentPose();
            front=back;
        };
#endif
        for(const char* name:{"idle","listening","thinking","happy","surprised","shocked","question","look_around",
            "winking","beat_swing","confused","relaxed","sleepy","laughing","funny","loving","embarrassed",
            "confident","delicious","sad","crying","silly","angry","insert","eat","look_left","look_right","tried","neutral"}) {
            assert(player.Request(name,true));
            for(unsigned step:{40,120,200,40,360,720,320,80}) {
                const Pose previous=player.CurrentPose();auto patched=Frame(player);
                player.Advance(step);Region regions[3];unsigned count=player.Damage(previous,regions);
                unsigned pixels=0;
                for(unsigned i=0;i<count;++i) {
                    const auto& r=regions[i];assert(r.x>=0 && r.y>=0 && r.w>0 && r.h>0 && r.x+r.w<=360 && r.y+r.h<=360);
                    pixels+=unsigned(r.w)*r.h;
                    assert(player.Draw(r.x,r.y,r.w,r.h,patched.data()+r.y*360+r.x,360));
                }
                assert(patched==Frame(player));
#if DESKBOT_FACE_RASTER
                verify_back();
#endif
                if(pixels<360*360) ++partial;
                ++checked;
            }
            const Pose previous=player.CurrentPose();auto patched=Frame(player);player.Cancel();player.Advance(80);
            Region regions[3];unsigned count=player.Damage(previous,regions);
            for(unsigned i=0;i<count;++i) {const auto& r=regions[i];assert(player.Draw(r.x,r.y,r.w,r.h,patched.data()+r.y*360+r.x,360));}
            assert(patched==Frame(player));
#if DESKBOT_FACE_RASTER
            verify_back();
#endif
            ++checked;
        }
        assert(partial>29);
        std::cout<<"{\"valid\":true,\"damage_frames\":"<<checked<<",\"partial_frames\":"<<partial<<"}\n";return 0;
    }
    if(argc>2 && std::string(argv[2])=="suite") {
        assert(!player.Request("missing"));
        auto idle=Hash(Frame(player,17));
        assert(idle==Hash(Frame(player)));
        // Match the panel's swapped RGB565 output, even after caching native colors.
        auto swapped=Frame(player);
        for(auto& pixel:swapped) pixel=uint16_t(pixel>>8 | pixel<<8);
        assert(swapped==Frame(player,32,true));
        assert(idle==Hash(Frame(player)));
        assert(!player.Draw(-1,0,1,1,reinterpret_cast<uint16_t*>(workspace.data()),1));
        assert(player.Request("happy"));
        auto start=Hash(Frame(player)); assert(idle==start);
        player.Advance(200);auto mid=Hash(Frame(player));assert(mid!=idle);
        auto clock=player.Clock();assert(player.Request("happy"));assert(clock==player.Clock());
        assert(player.Request("winking"));assert(Hash(Frame(player))==mid);
        player.Advance(80);auto wink=Hash(Frame(player));player.Cancel();assert(wink==Hash(Frame(player)));
        player.Advance(360);assert(player.GetPhase()==Phase::Idle);
        assert(Hash(Frame(player))==idle);
        assert(player.Request("happy",true));player.Advance(360);assert(player.GetPhase()==Phase::Body);
        player.Advance(pack.GetClip(unsigned(pack.Find("happy"))).body*40-1);assert(player.GetPhase()==Phase::Body);player.Advance(1);assert(player.GetPhase()==Phase::Exit);
        assert(player.BodyCycles()==1);player.Advance(360);assert(player.GetPhase()==Phase::Idle);
        assert(player.Request("happy"));assert(player.GetPhase()==Phase::Idle); // Same status is not a replay.
        assert(player.Request("happy",true));assert(player.GetPhase()==Phase::Entry);
        player.Advance(120);assert(player.Request("crying",true));player.Advance(80);auto cry=Hash(Frame(player));
        assert(player.Request("confused",true));assert(Hash(Frame(player))==cry);
        player.Cancel();player.Advance(360);
        unsigned clips=0;
        for(const char* name:{"idle","listening","thinking","happy","surprised","shocked","question","look_around",
            "winking","beat_swing","confused","relaxed","sleepy","laughing","funny","loving","embarrassed",
            "confident","delicious","sad","crying","silly","angry","insert","eat","look_left","look_right","tried","neutral"}) {
            assert(player.Request(name,true));player.Advance(360);auto c=pack.GetClip(unsigned(pack.Find(name)));
            player.Advance(c.body*40); assert(c.loop?player.GetPhase()==Phase::Body || player.GetPhase()==Phase::Idle:player.GetPhase()==Phase::Exit);
            player.Cancel();player.Advance(360);assert(player.GetPhase()==Phase::Idle);++clips;
        }
        auto before=std::chrono::steady_clock::now();
        player.Request("winking",true);player.Advance(760);uint64_t checksum=Hash(Frame(player,16));
        auto us=std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now()-before).count();
        std::cout<<"{\"valid\":true,\"semantics\":"<<clips<<",\"interrupt_continuity\":true,\"cancel_continuity\":true,\"workspace_bytes\":"
            <<workspace.size()+sizeof(Player)<<",\"native_frame_us\":"<<us<<",\"checksum\":"<<checksum<<"}\n";
        return 0;
    }
    std::stringstream commands(argc>2?argv[2]:"");std::string op;
    while(std::getline(commands,op,',')) {
        if(op=="cancel") player.Cancel();
        else if(op.rfind("t:",0)==0) player.Advance(unsigned(std::stoul(op.substr(2))));
        else if(op.rfind("replay:",0)==0) assert(player.Request(op.substr(7).c_str(),true));
        else assert(player.Request(op.c_str()));
    }
    auto frame=Frame(player,16);
    if(argc>3) {
        std::ofstream out(argv[3],std::ios::binary);out<<"P6\n360 360\n255\n";
        for(auto p:frame){uint8_t c[3]={uint8_t(((p>>11)&31)*255/31),uint8_t(((p>>5)&63)*255/63),uint8_t((p&31)*255/31)};out.write(reinterpret_cast<char*>(c),3);}
    }
    std::cout<<"{\"valid\":true,\"phase\":"<<unsigned(player.GetPhase())<<",\"clock\":"<<player.Clock()<<",\"hash\":"<<Hash(frame)<<"}\n";
}
