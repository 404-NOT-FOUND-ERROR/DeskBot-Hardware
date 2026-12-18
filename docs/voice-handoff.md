# DeskBot 小智语音交接

DeskBot 全实时表情版保留小智会话、回复音频和触摸交互。更换固件底稿或合入显示改动时，用本轮构建报告核对实际编译的 UDP 接收组件及其摘要，确认应用会话代次、语音进度看门狗、MQTT 与 WebSocket 关闭流程都在候选固件中。

## 交付步骤

1. 运行 `python scripts/dev-module.py xiaozhi-voice check`，覆盖会话、UDP 派生和回复音频观察。
2. 构建后从编译数据库定位实际编译的 `esp_udp.cc`，将文件路径和摘要写入本轮构建记录。
3. 同版实机核对开机、字幕、首字、连续播放和播完续听。连续做三轮短问答，其中一轮结束后点脸回待机再重新开聊。
4. 与同一个构建和启动记录关联字幕或音频异常、设备日志和用户听感。

## 当前稳定版

2026-12-18 安装的 `build-fe_rs469` 已完成圆屏自动回归与三轮有声问答。首次问答未播出声音，同次开机重新测试的三轮均正常，用户确认字幕、声音与续听正常。可复核版本摘要和验收结果见[稳定版记录](../research/experience/20261219-stable-expression-release/REPORT.md)与[回复音频观察](../research/experience/20261217-deskbot-reply-audio/REPORT.md)。
