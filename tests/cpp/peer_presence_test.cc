#include "peer_presence.h"
#include <cassert>

int main() {
    const auto data = deskbot_peer::Packet(0x12345678);
    constexpr std::array<uint8_t, 8> expected{'D', 'B', 'P', 1, 0x78, 0x56, 0x34, 0x12};
    assert(data == expected);
    assert(deskbot_peer::ReadPacket(data.data(), data.size()) == 0x12345678);
    for (size_t size = 0; size < data.size(); ++size)
        assert(deskbot_peer::ReadPacket(data.data(), size) == 0);
    auto changed = data;
    changed[0] ^= 1;
    assert(deskbot_peer::ReadPacket(changed.data(), changed.size()) == 0);
    changed = data;
    changed[3] = 2;
    assert(deskbot_peer::ReadPacket(changed.data(), changed.size()) == 0);
    assert(deskbot_peer::ReadPacket(nullptr, data.size()) == 0);

    deskbot_peer::Encounter near(1);
    assert(!near.Observe(1, -30, 0));
    assert(!near.Observe(0, -30, 0));
    assert(!near.Observe(2, 127, 0));
    assert(!near.Observe(2, -40, 0));
    assert(!near.Observe(3, -40, 500));
    assert(!near.Observe(2, -40, 500));
    assert(near.Observe(2, -40, 1000));
    assert(!near.Observe(2, -40, 1500));

    deskbot_peer::Encounter far(1);
    assert(!far.Observe(2, -70, 0));
    assert(!far.Observe(2, -70, 1000));
    assert(!far.Observe(2, -70, 2000));

    deskbot_peer::Encounter interrupted(1);
    assert(!interrupted.Observe(2, -40, 0));
    assert(!interrupted.Observe(2, -70, 500));
    assert(!interrupted.Observe(2, -40, 1000));
    assert(!interrupted.Observe(2, -40, 1500));
    assert(interrupted.Observe(2, -40, 2000));

    deskbot_peer::Encounter gap(1);
    assert(!gap.Observe(2, -40, 0));
    assert(!gap.Observe(2, -40, 2000));
    assert(!gap.Observe(2, -40, 2500));
    assert(gap.Observe(2, -40, 3000));
}
