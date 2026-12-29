# DeskBot 小智语音交接

DeskBot 全实时表情版保留小智会话、回复音频和触摸交互。更换固件底稿或合入显示改动时，用本轮构建报告核对实际编译的 UDP 接收组件及其摘要，确认应用会话代次、语音进度看门狗、MQTT 与 WebSocket 关闭流程都在候选固件中。

## 交付步骤

1. 运行 `python scripts/dev-module.py xiaozhi-voice check`，覆盖会话、UDP 派生和回复音频观察。
2. 构建后从编译数据库定位实际编译的 `esp_udp.cc`，将文件路径和摘要写入本轮构建记录。
3. 同版实机核对开机、字幕、首字、连续播放和播完续听。连续做三轮短问答，其中一轮结束后点脸回待机再重新开聊。
4. 与同一个构建和启动记录关联字幕或音频异常、设备日志和用户听感。

## 实时形态发布

12 月 24 日，两份构建分别沿各自的任务归档。两版实际编译的 `deskbot-display/esp_udp.cc` SHA-256 均为 `b53f86000390bedd9aefb2a548d7986f24cab611274d5df835eaba6b51237d33`。两版 `application.cc` 摘要相同，已核对语音进度看门狗、会话清理和 UDP 接收。[语音专项 21 项通过](../artifacts/agent-evidence/2026-12-27/agent-development/module-checks/xiaozhi-voice-t6bj7pdj/tests.log)

| 任务 | 构建与 App ELF | 结果 |
| --- | --- | --- |
| [`task-rxni81y_`](esp-design/release-candidate-20261224.json) | [`build-ef17oq_6`](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-ef17oq_6/report.json) · `d36e1b9134d3df47c5522a8701763d9135876388c55d68b64e1ec618f30f8e6e` | 安装回读与回退点已核对。初始开机 `boot-f394668edf396ecc2b610749ce351687` 完成人工体验后，12 月 25 日在重启开机 `boot-d2f72752016ebc87e6abd62808d46e9f` 取得同开机分段的 16 项工具记录、12 次表情回执、4 段语音样本和一份说话态提醒停止焦点报告。用户确认三轮语音及表情正常。性能预算 45 项通过、3 项提示复查、无待采项。 |
| [`task-_nriwcv0`](esp-design/release-offline-20261224.json) | [`build-ba95yjw7`](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-ba95yjw7/report.json) · `da9c60a90e26c741ae62d9639cc537a936eb82fb69739f59bdd700d6e431a278` | `offline-ci` 回环配对，8 项产物核对通过，留在电脑端。 |

现场按[实时形态发布](../DEVELOPMENT.md#实时形态发布)核对设备和开机编号，先回放表情，再记录三轮问答。第二轮后点脸回待机，再开聊。看字幕和状态栏，听清首尾，确认每次答完都能续听。按这次开机的现场反馈更新任务，重新导出[候选记录](../artifacts/esp-design/index.html#release-candidate)。

12 月 25 日同版复测完成后，4 段音频均无解码错误、拒收帧或播放队列见底。首段写入为 1.039–1.923 秒，最大收包间隔 277 ms，写入间隔 2 ms。两段报告各记录 2 次缺帧并由补帧覆盖，听感仍获用户确认正常。之后从同次开机的说话状态焦点报告补齐停止提醒的首块与整屏时延，分别为 33.506 ms、67.722 ms。[最新现场报告](baseline-status.md#12-月-25-日同版性能复测) · [说话态焦点记录](../artifacts/agent-evidence/2026-12-27/e3c-live-20261224-wifi-rxni81y--live/display-regression/run-0rzrqmzf/report.json) · [性能预算明细](../artifacts/esp-design/index.html#performance)

## 交互调度与主页电量

12 月 22 日，[`task-mbrn0j5r`](../artifacts/agent-evidence/2026-12-27/agent-development/task-runs/task-mbrn0j5r/manifest.json) 使用本机配对构建 [`build-jb9zw_oc`](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-jb9zw_oc/report.json)。[安装回读、回退点与两组自动回归](baseline-status.md#12-月-22-日主页电量版)对应 COM4 的同一次开机。

| 核对项 | 记录 |
| --- | --- |
| App ELF | `c0c5776b81164642cd980e08ab9d5e9605d8c2c035a5d75f292a52a18a3610f9` |
| 开机 | `boot-963c385939cc09ee7b8955cccf317569` |
| 编译数据库中的 `deskbot-display/esp_udp.cc` | SHA-256 `b53f86000390bedd9aefb2a548d7986f24cab611274d5df835eaba6b51237d33` |
| 电脑验证 | [语音 21 项](../artifacts/agent-evidence/2026-12-27/agent-development/module-checks/xiaozhi-voice-nozsw6my/report.json)与[圆屏 143 项](../artifacts/agent-evidence/2026-12-27/agent-development/module-checks/display-menu-8c50i7lk/report.json)通过，覆盖看门狗、会话清理、UDP 接收和电量判读。 |
| 直接回退 | [`build-4fv7az6c` · peer-paired](../artifacts/agent-evidence/2026-12-27/e3c-live-20261222-wifi-mbrn0j5r-live/preflight.json) |
| 现场 | 实屏与三轮有声问答均待验。本次暂停时有效问答为 0 段。 |

这版是 12 月 24 日安装事务的直接回退点。[12 月 22 日预算与待补样本](firmware-performance-architecture.md#12-月-22-日主页电量实测)

### 12 月 21 日电脑验证

[回环构建 `build-2yejd45a`](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-2yejd45a/report.json) 使用 `offline-ci`，App ELF 为 `6a9897e12799a2ad4ad3bbc061391066f65578c5ca1227e437dde87ba5470da5`。已核对八项构建产物。实际编入的 `deskbot-display/esp_udp.cc` 摘要为 `b53f86000390bedd9aefb2a548d7986f24cab611274d5df835eaba6b51237d33`。[语音 21 项](../artifacts/agent-evidence/2026-12-27/agent-development/module-checks/xiaozhi-voice-s9drhdo4/report.json)和[日常交互 40 项](../artifacts/agent-evidence/2026-12-27/agent-development/module-checks/daily-interaction-xv2265sr/report.json)通过，覆盖会话清理、看门狗和联网后撤销播报。

## 当前稳定版

12 月 20 日的 `build-7v_17elq` 已通过安装回读、重连、自动观察与主人三轮有声问答。任务 `task-vxziy1y5` 将构建、安装、回退、开机和人工确认保存在同一记录中。实际编译的 UDP 接收摘要为 `b53f8600…37d33`，小智会话、进度看门狗及回复音频专项通过。 [当前同版状态](baseline-status.md#12-月-20-日任务闭环日常版) · [任务记录](../artifacts/agent-evidence/2026-12-27/agent-development/task-runs/task-vxziy1y5/manifest.json)

2026-12-18 安装的 `build-fe_rs469` 已完成圆屏自动回归与三轮有声问答。首次问答未播出声音，同次开机重新测试的三轮均正常，用户确认字幕、声音与续听正常。可复核版本摘要和验收结果见[稳定版记录](../research/experience/20261219-stable-expression-release/REPORT.md)与[回复音频观察](../research/experience/20261217-deskbot-reply-audio/REPORT.md)。

## 12 月 19 日语音转向日志修复

初版点屏开聊后，底座收到 75° 的转向指令。随后设备从 SendVoiceTurn 进入 newlib nano 的格式化函数，触发 LoadProhibited 并重启。该构建启用的 nano 格式库不支持 `%lld`。修复版将日志里的 LCD 完成和 UART 命令时间改为 32 位毫秒值，语音专项已纳入格式检查。 [旧版串口与崩溃栈](../artifacts/agent-evidence/2026-12-27/agent-development/device-observations/screen-speech-yrx7d8sy/serial.log#L260)

`build-io2g5g46` 安装回读通过。实际编译的 UDP 源码仍为 deskbot-display/esp_udp.cc，摘要与已验收版本一致，应用会话清理、看门狗与协议源码与初版一致。三轮电脑播音均写出回复音频并回到聆听，同次开机无重启。主人实机复测确认点屏开聊可用。 [同版状态](baseline-status.md#12-月-19-日点屏对话重启修复)

## 12 月 19 日摸头与眼动候选

`build-jle16e8u` 为此前装机的初版。实际编译的 `deskbot-display/esp_udp.cc` SHA-256 为 `b53f86000390bedd9aefb2a548d7986f24cab611274d5df835eaba6b51237d33`，`protocol/udp_receive_stack.py` 摘要与已验收基线一致。App 回读、NVS、App 区外 Flash、启动身份、5 步基础回归和 16 步工具回归通过。12 次表情派发均对应 App ELF `528e0346…` 与同次开机 `boot-c964a7e1148067d03ba7929328f7a404`。自动证据已通过。主人确认单触和三连触正常，点屏开聊后出现重启。直接回退为 `build-fe_rs469`。 [构建和 UDP 编译核对](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-jle16e8u/report.json) · [安装与回退](../artifacts/agent-evidence/2026-12-27/e3c-live-20261219-wifi-touch-gaze-live/preflight.json) · [工具回归](../artifacts/agent-evidence/2026-12-27/e3c-live-20261219-wifi-touch-gaze-live/display-regression/run-l18o448o/report.json) · [表情派发](../artifacts/agent-evidence/2026-12-27/e3c-live-20261219-wifi-touch-gaze-live/face-sequence-20261219-021819/result.json)
