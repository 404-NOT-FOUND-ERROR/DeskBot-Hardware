#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

namespace deskbot_peer {
inline constexpr std::array<uint8_t, 4> kMagic{'D', 'B', 'P', 1};
inline constexpr size_t kPayloadBytes = kMagic.size() + sizeof(uint32_t);
inline constexpr int kNearRssiDbm = -58;
inline constexpr unsigned kMinPackets = 3;
inline constexpr unsigned kMinNearMs = 1000;
inline constexpr unsigned kMaxPacketGapMs = 1600;

inline auto Packet(uint32_t id) {
    std::array<uint8_t, kPayloadBytes> data{};
    for (size_t i = 0; i < kMagic.size(); ++i) data[i] = kMagic[i];
    for (size_t i = 0; i < sizeof(id); ++i)
        data[kMagic.size() + i] = static_cast<uint8_t>(id >> (8 * i));
    return data;
}

inline uint32_t ReadPacket(const uint8_t* data, size_t size) {
    if (!data || size != kPayloadBytes) return 0;
    for (size_t i = 0; i < kMagic.size(); ++i) {
        if (data[i] != kMagic[i]) return 0;
    }
    uint32_t id = 0;
    for (size_t i = 0; i < sizeof(id); ++i)
        id |= uint32_t{data[kMagic.size() + i]} << (8 * i);
    return id;
}

class Encounter {
public:
    explicit Encounter(uint32_t self) : self_(self) {}

    bool Observe(uint32_t peer, int rssi, unsigned time_ms) {
        if (greeted_ || !peer || peer == self_ || rssi > 0) return false;
        if (candidate_ && time_ms - last_ms_ > kMaxPacketGapMs) candidate_ = 0;
        if (rssi < kNearRssiDbm) {
            if (candidate_ == peer) candidate_ = 0;
            return false;
        }
        if (candidate_ && candidate_ != peer) return false;
        if (!candidate_) {
            candidate_ = peer;
            first_ms_ = time_ms;
            packets_ = 0;
        }
        last_ms_ = time_ms;
        ++packets_;
        greeted_ = packets_ >= kMinPackets && time_ms - first_ms_ >= kMinNearMs;
        return greeted_;
    }

private:
    uint32_t self_;
    uint32_t candidate_ = 0;
    unsigned first_ms_ = 0;
    unsigned last_ms_ = 0;
    unsigned packets_ = 0;
    bool greeted_ = false;
};
}  // namespace deskbot_peer
