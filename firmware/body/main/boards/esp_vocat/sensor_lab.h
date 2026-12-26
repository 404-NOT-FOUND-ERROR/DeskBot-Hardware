#pragma once

namespace deskbot_sensor_lab {
#if defined(DESKBOT_SENSOR_LAB_IMU)
inline constexpr char kStartOperation[] = "sensor.imu.start";
#elif defined(DESKBOT_SENSOR_LAB_PEER)
inline constexpr char kStartOperation[] = "sensor.peer.start";
#else
inline constexpr char kStartOperation[] = "sensor.csi.start";
#endif

// The USB task owns commands. The worker owns the sensor until it logs completion.
const char* Start(const char* request_id);
void Stop();
}  // namespace deskbot_sensor_lab
