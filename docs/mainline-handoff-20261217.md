# 全实时表情与回复音频主线交接

2026-12-17 实验交接。最新安装与回退见 [稳定版实机记录](../research/experience/20261219-stable-expression-release/REPORT.md)。旧候选与主线的共同基点为 `4f6bca6f3f6705202ffa919c96f7927d391c4179`。[实验结果](../research/experience/20261217-mainline-handoff/README.md)

## 本轮交接结果

- 全实时表情包含 19 段表演和 10 个别名，覆盖 29 个语义。转场从当前姿态接续，待机和聆听支持追视。
- 最新同版候选 `build-_drrs5x_` 在 DeskBot 本体启动，ESP32-S3 N32R16，版本 2.0.5。ELF SHA-256 为 `b3cbb82919532d4440f00ce890e1f4d86d5b72cbcc2fc7f156c90479ac190e98`，32 MiB N32R16 构建 0 条警告，五步圆屏自动回归通过。
- 回复音频缓冲对照后恢复五帧配置。14 段设备回复均未出现解码错误或播放队列见底，最大 I2S 写入空档为 4 ms。七帧候选延迟更长。
- 63 项近期主机测试通过。复验命令和本机 Zig、测试依赖路径见完整证据包。

## 接入文件范围

实验侧独有的实时绘制文件包括：

- `assets/procedural-face/motion.json`
- `firmware/body/main/boards/esp_vocat/studio_procedural_face.h`
- `firmware/body/main/boards/esp_vocat/studio_procedural_face.inc`
- `firmware/body/main/boards/esp_vocat/studio_procedural_motion.h`
- `scripts/build-procedural-face.py`
- `tests/cpp/procedural_face_test.cc`
- `tests/test_procedural_face.py`
- `docs/procedural-face-trial.md`

生产接入、音频修复、显示时序、构建脚本和测试与主线当前改动相交。逐个比较实验检出和主线检出的语义差异，并把实时表情运行时、五帧启播参数、会话代次、UDP 序号与丢帧补偿、面板统计接入当前主线实现。

沿用 2026-12-08 已验收的无声/超时修复。检查 `application.cc/.h`、`speech_progress_watchdog.h`、`audio/audio_service.cc/.h`、`protocols/mqtt_protocol.cc/.h`、`protocols/protocol.h` 和本轮构建实际使用的 `esp_udp.cc`。完整实施细节、编译摘要和恢复证据见[小智语音交接](voice-handoff.md) 与上方证据包。

## 合入后的验证

1. 用当前主线功能和设备基线完成 N32R16 构建，记录 App、ELF、资源与派生组件摘要及分区余量。
2. 跑实时表情、显示时序、播放器生命周期、日常交互和语音看门狗回归，随后完成五步圆屏自动检查。
3. 安装并核对设备身份、App 回读、NVS、App 区外 Flash、UDP 编译来源和开机日志。
4. 实屏做开心 → 惊讶 → 思考 → 待机快切、聆听、菜单往返和睡眠唤醒。观察全屏颜色、眼睛与聆听条的同步，并复查此前出现的灰底覆盖。
5. 同一版做三轮自然短问答，核对首字、句中声音、字幕、播完续听和点脸结束。有一轮先结束对话，再重新开聊。
6. 将实屏反馈和 `ReplyAudio`、`FaceTiming` 的同一轮统计写入 `docs/baseline-status.md`、`docs/project-mainline.md`、`docs/procedural-face-trial.md` 及 `docs/voice-handoff.md`，再刷新 DeskBot expression skill。

实时表情的 LCD 长帧仍有优化空间。12 月 16 日实机两轮 40 fps 序列的平均送屏间隔为 49.29 ms 和 50.32 ms，峰值为 108.37 ms 和 91.00 ms。接管至下一帧绘制仍有约 40 ms 等待。[历史帧调度记录](procedural-face-trial.md)。
