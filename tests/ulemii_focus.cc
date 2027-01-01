#include "studio_focus.h"
#include "studio_usb_session.h"
#include <cassert>
#include <cstring>

using namespace deskbot_focus;

int main() {
    Countdown clock;
    Receipt last{};
    Command cmd{};
    Reply reply{};
    for (const char* bad : {"focus.", "focus.touch", "focus.pause:0:0:", "focus.start:0:0:fffff:1",
            "focus.start:0:0:0123456789abcdef:0", "focus.start:0:0:0123456789abcdef:61",
            "focus.pause:0:4294967296:0123456789abcdef", "focus.pause:0:0:0123456789abcdef:1",
            "focus.resume:00:1:0123456789abcdef", "focus.read:1", "focus.cancel:1:1:xxxx000000000000"}) {
        assert(!Parse(bad, cmd));
    }
    assert(Parse("focus.read", cmd));
    constexpr uint32_t at = 0xfffffff0;
    assert(!std::strcmp(Apply(clock, cmd, at, last, true), "ok"));
    assert(Parse("focus.start:0:0:0123456789abcdef:1", cmd));
    assert(!std::strcmp(Apply(clock, cmd, at, last, false), "busy"));
    assert(!std::strcmp(Apply(clock, cmd, at, last, true), "applied"));
    assert(!std::strcmp(Apply(clock, cmd, at + 5, last, true), "stale"));
    assert(clock.round == 1 && clock.revision == 2 && clock.Remaining(at + 66) == 59934);
    assert(!clock.Control(at + 1000, 25, false)); // native pause wins
    assert(Parse("focus.pause:1:2:abcd56789abcdef0", cmd));
    assert(!std::strcmp(Apply(clock, cmd, at + 1200, last, true), "stale"));
    assert(Parse("focus.resume:1:3:0000000000000001", cmd));
    assert(!std::strcmp(Apply(clock, cmd, at + 1200, last, true), "applied"));
    assert(clock.Remaining(at + 1200) == 59000 && clock.round == 1);
    assert(clock.Control(at + 60200, 25, false)); // exact deadline
    assert(!clock.FinishIfDue(at + 60201));
    assert(Parse("focus.pause:1:4:abcd56789abcdef0", cmd));
    assert(!std::strcmp(Apply(clock, cmd, at + 60202, last, true), "stale"));
    Snapshot(clock, last, at + 60202, reply);
    assert(!std::strcmp(reply.phase, "finished") && reply.completed == 1 && !reply.remaining_ms);
    clock.Prepare(30);
    Snapshot(clock, last, 200, reply);
    assert(!std::strcmp(reply.phase, "ready"));
    clock.Start(200); // voice starts a new round
    assert(clock.round == 2 && clock.revision == 7);
    Snapshot(clock, last, 201, reply);
    assert(!reply.receipt.tag[0] && reply.receipt.feedback == Feedback::None);
    assert(Parse("focus.cancel:2:7:0000000000000002", cmd));
    assert(!std::strcmp(Apply(clock, cmd, 205, last, true, 17), "applied"));
    assert(clock.phase == Phase::Ready && clock.Remaining(205) == 17 * 60000);
    Snapshot(clock, last, 205, reply);
    assert(reply.completed == 1 && !std::strcmp(reply.phase, "ready") && reply.minutes == 30);
    char output[640];
    assert(Format(reply, "r", "d", "b", "s", 7, output, sizeof(output)));
    assert(std::strstr(output, "\"round\":2") && std::strstr(output, "\"tag\":\"0000000000000002\""));
    assert(!Format(reply, "r", "d", "b", "s", 7, output, 10));
}
