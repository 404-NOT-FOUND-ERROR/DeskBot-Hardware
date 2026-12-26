"""Versioned names and capture limits for isolated head-sensor experiments."""

from __future__ import annotations

MODES = ("imu", "csi", "peer")
DURATION_MS = 18_000
MAX_SAMPLES = 1000
PEER_DURATION_MS = 7_000


def peer_packet(identifier: int) -> bytes:
    if type(identifier) is not int or not 1 <= identifier <= 0xffffffff:
        raise ValueError("peer_identifier")
    return b"DBP\x01" + identifier.to_bytes(4, "little")

IMU_FIELDS = ("t_ms", "ax", "ay", "az", "gx", "gy", "gz")
CSI_POWER_FIELDS = tuple(f"p{index}" for index in range(8))
CSI_FIELDS = ("t_ms", "rssi", "format", *CSI_POWER_FIELDS)
CSI_NUMBERED_FIELDS = ("seq", *CSI_FIELDS, "agc", "fft", "first_word_invalid")
MAX_CSI_SAMPLES = (DURATION_MS + 39) // 40
SAMPLE_FIELDS = {"imu": IMU_FIELDS, "csi": CSI_FIELDS, "peer": ("t_ms", "peer", "rssi")}

def effective_overrides(mode: str | None) -> dict:
    if mode == "csi":
        return {"ESP_WIFI_CSI_ENABLED": True}
    return {}


def duration_ms(mode: str) -> int:
    if mode not in MODES:
        raise ValueError("sensor_mode")
    return PEER_DURATION_MS if mode == "peer" else DURATION_MS

CONDITIONS = {
    "imu": {
        "rest": "静置桌宠，手离开桌面。",
        "lift": "拿起桌宠一次，稳稳拿住，等采样结束。",
        "tilt": "轻倾一次，保持角度，等采样结束。",
        "replace": "将桌宠轻放回标记位置，等采样结束。",
        "head_touch": "在原位轻摸头顶一次。",
        "table_tap": "桌宠保持原位，轻敲旁边桌面两下。",
        "base_turn": "让底座按平常方式转一次。",
        "voice": "点屏开聊，说一句话并等待回答。",
    },
    "csi": {
        "quiet": "桌宠和接入点保持原位，桌边保持安静。",
        "seated": "坐在日常使用位置，保持静止。",
        "near_hand": "手靠近圆屏，稍停后移开，全程避免接触桌宠。",
        "pass": "从桌边走过一次，再离开。",
        "table_tap": "轻敲桌面两下，桌宠保持原位。",
        "voice": "点屏开聊，说一句话并等待回答。",
    },
    "peer": {
        "alone": "桌宠独处，关闭本轮对端广播。",
        "beside": "两只桌宠并排放稳并回到主页，等待招呼表情。",
        "across_room": "把两只桌宠放在同一房间的两端。",
        "behind_wall": "把两只桌宠放在墙的两侧。",
        "voice": "在对端靠近时保持一次小智对话。",
    },
}


def start_operation(mode: str) -> str:
    if mode not in MODES:
        raise ValueError("sensor_mode")
    return f"sensor.{mode}.start"
