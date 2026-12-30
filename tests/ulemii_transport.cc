// A stdin/stdout harness for cross-repository protocol tests. Uses the actual
// Studio frame decoder, USB lease, focus codec, and clock. No physical board.
#include "studio_usb_session.h"
#include <iostream>
#include <string>

namespace {
using namespace deskbot_focus;
constexpr auto kDevice = "11111111111111111111111111111111";
constexpr auto kBoot = "22222222222222222222222222222222";
constexpr auto kElf = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
Countdown timer;
Receipt last;
uint32_t now = 5000;
bool idle = true;
bool Execute(const Command& cmd, Reply& row) {
    timer.FinishIfDue(now);
    row.result = Apply(timer,cmd,now,last,idle);
    if (last.feedback == Feedback::Pending) last.feedback = Feedback::Presented;
    Snapshot(timer,last,now,row);
    return true;
}
}

int main() {
    char reply[1024]{};
    deskbot_studio_session::Endpoint endpoint;
    if (!endpoint.Initialize(kDevice,kBoot) ||
        !deskbot_studio_link::BuildHello(reply,sizeof(reply),kDevice,kBoot,kElf,"fixture",1,now,32<<20,16<<20))
        return 2;
    endpoint.SetFocusProvider(Execute);
    std::cout << reply << std::endl;
    std::string line;
    while (std::getline(std::cin,line)) {
        now += 310;
        if (line == "tap") timer.Control(now,25,false);
        else if (line == "talk") idle = false;
        else if (line == "idle") idle = true;
        else if (line == "expire") now += 30001;
        else if (line == "finish") timer.FinishIfDue(now + 3600000);
        else {
            bool sent = false;
            for (char c:line+"\n") {
                if (endpoint.Feed(static_cast<uint8_t>(c), now, reply, sizeof(reply))) {
                    std::cout << reply << std::endl;
                    sent = true;
                }
            }
            if (!sent) return 3;
        }
    }
}
