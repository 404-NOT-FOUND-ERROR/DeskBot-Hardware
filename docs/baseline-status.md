# 当前基线与验证状态 / Baseline Status

## 双角色构建与实机记录

| 范围 | 版本 | 已核对的内容 |
| --- | --- | --- |
| 主线电脑构建 | `build-75tu19dr` · ELF `9583571e…` | N32R16 回环配置，Cowboy 口型镜像修正版，App 3,746,464 B，分区余 2,397,536 B，8 条编译警告。[构建详情](expression-pipeline.md#双角色实时表演) |
| 12 月 30 日实机 | `build-q6srij6r` · ELF `a7477570…` | 牛仔版。1 月 1 日 USB 观察的固件与启动编号和安装回执一致，主页待机。直接回退为 `build-g240_5j3`。 |
| 1 月 1 日并行试装 | `build-tm1bgy1v` · ELF `e9ffbcef…` | 专注钟集成试验。App、NVS、应用区外数据和启动核验通过，直接回退为 `build-q6srij6r`。基础 5 步和专注钟专项通过。工具第 15 步由主人手动停止，自动检查读到主页聆听，三轮语音待验。 |
| 现场验收基线 | `build-ef17oq_6` | 12 月 24 日安装，25 日复测。实屏与三轮有声问答均有现场确认。 |

主线电脑构建用 `offline-ci` 验证编译与产物，实际编译的 `deskbot-display/esp_udp.cc` SHA-256 为 `b53f86000390bedd9aefb2a548d7986f24cab611274d5df835eaba6b51237d33`。实机使用独立的联网配置。安装事务和完整快照保存在本机。

## 12 月 24 日实时形态版

[任务 `task-rxni81y_`](../artifacts/agent-evidence/2026-12-27/agent-development/task-runs/task-rxni81y_/manifest.json) 将[诊断版 `build-ef17oq_6`](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-ef17oq_6/report.json)装入 COM4 的 N32R16。App 3,692,608 B，分区余 2,451,392 B，本次增量构建记录 0 条警告。安装回读、NVS、App 区外 Flash、同次开机基础 5 步、工具 16 步和 12 次表情派发均已核对。[安装回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261224-wifi-rxni81y--live/install-result.json) · [同版记录](esp-design/release-candidate-20261224.json) · [直接回退 `build-jb9zw_oc`](../artifacts/agent-evidence/2026-12-27/e3c-live-20261224-wifi-rxni81y--live/preflight.json)

| 现场记录 | 结果 |
| --- | --- |
| [开机日志](../artifacts/agent-evidence/2026-12-27/e3c-live-20261224-wifi-rxni81y--live/logs/048-eat-boot-capture.log) | 设备号 0x0220，BQ27220 电量 99%，充放电标志均为 0。 |
| [基础 5 步](../artifacts/agent-evidence/2026-12-27/e3c-live-20261224-wifi-rxni81y--live/display-regression/run-wrh7itaf/report.json)与[工具 16 步](../artifacts/agent-evidence/2026-12-27/e3c-live-20261224-wifi-rxni81y--live/display-regression/run-gx4bvco9/report.json) | 同次开机全部通过，显示错误与未完成送屏块均为 0。 |
| [表情派发](../artifacts/agent-evidence/2026-12-27/e3c-live-20261224-wifi-rxni81y--live/face-sequence-20261225-024827/result.json) | 12 次请求与设备回执通过，同一开机号保持不变。 |
| [性能预算](../artifacts/esp-design/index.html#performance) | 12 月 25 日复测后，48 项中 45 项通过、3 项提示复查、无待采项。说话时 SRAM 空闲 25,395 B、低水位 13,676 B，最大连续 DMA 4,096 B，PSRAM 空闲 13,364,708 B。 |
| [现场验收](voice-handoff.md#实时形态发布) | 原安装开机与 12 月 25 日重启后的表情、状态栏、字幕和三轮语音体验均获确认。3 项性能提示留在候选中供下一轮观察。 |

### 12 月 25 日同版性能复测

设备在未刷写固件的情况下重启后继续复测。App ELF 仍为 `d36e1b9134d3df47c5522a8701763d9135876388c55d68b64e1ec618f30f8e6e`，开机号为 `boot-d2f72752016ebc87e6abd62808d46e9f`。基础 5 步通过。工具报告的 16 项来自同次开机的两份记录，前 15 项来自未完成最后一步的工具路线，最后一项由后续检查确认设备已回到待机。报告保留两份源报告及摘要，16 项显示错误与未完成送屏块均为 0。它们不是一段连续运行的 16 步。[组合报告及来源摘要](../artifacts/agent-evidence/2026-12-27/e3c-live-20261224-wifi-rxni81y--live/display-regression/run-resume-tools-15c6e1bb/report.json)

12 次表情请求全部收到设备派发回执。180 秒被动采样记录到 4 段回复音频，首段写入 1.039–1.923 秒，最大收包间隔 277 ms，最大播放写入间隔 2 ms，解码错误为 0。4 段中有 2 段各记录 2 次缺帧并经补帧覆盖。主人确认三轮字幕、声音与续听正常。[表情回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261224-wifi-rxni81y--live/face-sequence-20261225-150014/result.json) · [语音观察](../artifacts/agent-evidence/2026-12-27/agent-development/task-runs/task-rxni81y_/verify-voice-8mjyltm9/report.json) · [性能对照](esp-design/performance-20261224.json)

48 项预算当前为 45 项通过、3 项提示复查、无待采项。提示项为木鱼首次打开整屏 110.356 ms（基线 86.788 ms）、音频缺帧与补帧各 2 次。停止提醒原先因本版在聆听而与基线说话状态不匹配，随后已用同次开机的独立焦点报告补齐。首块为 33.506 ms、整屏为 67.722 ms，均在预算内。[说话态焦点报告](../artifacts/agent-evidence/2026-12-27/e3c-live-20261224-wifi-rxni81y--live/display-regression/run-0rzrqmzf/report.json) · [预算明细与链路图](../artifacts/esp-design/index.html#performance) · [同版候选](esp-design/release-candidate-20261224.json)

[回环任务 `task-_nriwcv0`](esp-design/release-offline-20261224.json)使用 `offline-ci` 独立构建 [`build-ba95yjw7`](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-ba95yjw7/report.json)。App 3,694,416 B，分区余 2,449,584 B，8 项产物通过核对。此次增量构建记录 0 条警告。早先的[回环构建](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-67xny_za/report.json)的 8 条警告涉及视频组件宏重定义、音频组件的 IRAM 段声明及闹钟未使用声明，本轮复用这些编译产物。回环版留在电脑端。

[模拟恢复](../tests/test_dev_task_device.py)已核对安装后写入的 NVS 测试标记、原 App、资源区与新开机编号。装机版保留原状，实屏与问答沿[诊断任务](../artifacts/esp-design/index.html#verification)接续。

## 12 月 22 日主页电量版

[任务 `task-mbrn0j5r`](../artifacts/agent-evidence/2026-12-27/agent-development/task-runs/task-mbrn0j5r/manifest.json) 将 [`build-jb9zw_oc`](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-jb9zw_oc/report.json) 诊断版装入 COM4 的 N32R16。App 3,692,528 B，分区余 2,451,472 B，构建记录 8 条警告。App 逐字节回读、NVS、App 区外 Flash 和同版重连均已核对。[安装回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261222-wifi-mbrn0j5r-live/install-result.json) · [直接回退 `build-4fv7az6c`](../artifacts/agent-evidence/2026-12-27/e3c-live-20261222-wifi-mbrn0j5r-live/preflight.json)

| 现场记录 | 结果 |
| --- | --- |
| [开机日志](../artifacts/agent-evidence/2026-12-27/e3c-live-20261222-wifi-mbrn0j5r-live/logs/048-eat-boot-capture.log) | 设备号 `0x0220`，BQ27220 电量 100%，充放电标志均为 0。 |
| [基础 5 步](../artifacts/agent-evidence/2026-12-27/e3c-live-20261222-wifi-mbrn0j5r-live/display-regression/run-1nsi1dg3/report.json)与[工具 16 步](../artifacts/agent-evidence/2026-12-27/e3c-live-20261222-wifi-mbrn0j5r-live/display-regression/run-p_fi_4ai/report.json) | 同次开机全部通过，显示错误与未完成送屏块均为 0。 |
| [性能预算](../artifacts/esp-design/index.html#performance) | 48 项中 29 项通过，19 项待采。详见[采样条件](firmware-performance-architecture.md#12-月-22-日主页电量实测)。 |
| [现场验收](voice-handoff.md#交互调度与主页电量) | 待确认主页数字、充电闪电、对话后状态栏恢复，以及三轮有声问答。 |

最近完成实屏和三轮语音验收的是 [`build-7v_17elq`](#12-月-20-日任务闭环日常版)。[在 ESPDesign 查看本轮装机](../artifacts/esp-design/index.html#release-evidence)

## 12 月 21 日 CSI 显示 DMA 候选

`build-ervj7by2` 在 COM4 完成安装回读、5 步基础回归、同次开机 12 轮 CSI 采样和采样后的 16 步工具回归。2,123 帧的实时与缓存重传一致，显示错误、未完成送屏块、队列丢帧均为 0。候选采用启动预留的两个 2 KiB DMA 槽，实屏观感与三轮有声问答待现场确认。 [候选实测](sensor-lab.md#12-月-21-日连续采样)

实验结束后 COM4 恢复试验前的配套相认版 `build-4fv7az6c`，App ELF 为 `79d893d6e0aa3be328417734942371fdb079d3338a2c5e84051114970b543734`。恢复回读和启动核验通过，10 次读到主页待机，显示错误和未完成送屏块为 0。 [恢复回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261221-wifi-csi-dma-live/recover-result-001.json) · [当前设备观察](../artifacts/agent-evidence/2026-12-27/agent-development/device-observations/display-menu-5a3z6vjh/report.json)

## 12 月 21 日共享按钮版

`build-j6p4jcje` 由 `task-r_x3w576` 构建并装入 COM4。本轮 App 回读、NVS、App 区外 Flash、同版重连和待机观测通过。现场验收待确认备忘录取消与删除、番茄钟启停、闹钟模式、形象页往返和三轮小智问答。安装事务的直接回退点为 `csi-layout-r3`。 [构建、安装与验收记录](../artifacts/agent-evidence/2026-12-27/agent-development/shared-button-summary.json) · [架构指南](../artifacts/esp-design/index.html#release-evidence)

## 12 月 20 日任务闭环日常版

`build-7v_17elq` 已安装并完成同版验收，App 为 3,683,440 B，分区余 2,460,560 B，App ELF 为 `79d41ce1c50879db76dda6ea722085ba56730545e6ff9190bbc509150c2c3e3e`。任务 `task-vxziy1y5` 的专项、工具链、构建、归档、设备身份、安装回读、重连与自动观察均通过。主人确认主页画面、菜单返回、三轮字幕、声音首尾与续听正常，任务的人工验收状态为 `passed`。 [任务记录](../artifacts/agent-evidence/2026-12-27/agent-development/task-runs/task-vxziy1y5/manifest.json) · [构建报告](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-7v_17elq/report.json)

安装与复测关联开机 `boot-06cf126fc4a2b86f12ce92ce575cf33d`。App 逐字节回读、NVS 与 App 区外 Flash 核对通过。16 秒被动观察采集到主页待机，显示错误、未完成和跳过的 LCD 块均为 0，内部 SRAM 低水位为 22,216 B。直接回退版本为 `build-4fv7az6c`，恢复命令保存在任务中。 [安装回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261220-wifi-vxziy1y5-live/install-result.json) · [观察报告](../artifacts/agent-evidence/2026-12-27/agent-development/task-runs/task-vxziy1y5/device-regression-rmnibrg_/observation/report.json)

## 12 月 19 日点屏对话重启修复

COM4 在该轮运行 `build-io2g5g46`，App ELF 为 `78a7e693a12a84fbd5861c821338ee82e1c0aaeeb35633fc3e844b7f23bdf8a1`，首次安装的开机编号为 `boot-1a2e1707cdcd14f1143b7c41d35cc99c`。App 回读、NVS、App 区外 Flash、启动身份与 5 步圆屏基础回归均通过。 [构建报告](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-io2g5g46/report.json) · [安装回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261219-wifi-voice-log-live/install-result.json) · [圆屏回归](../artifacts/agent-evidence/2026-12-27/e3c-live-20261219-wifi-voice-log-live/display-regression/run-5x7yo0fn/report.json)

BMI270 试装结束后已恢复这一构建，启动编号为 `boot-ab5b8c25047ea5bb356218653c4e3fc8`。恢复后连续 6 次读到主页待机，显示错误和未完成送屏块均为 0。 [恢复回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261220-wifi-imu-init-live/recover-result-001.json) · [恢复后观察](../artifacts/agent-evidence/2026-12-27/agent-development/device-observations/display-menu-c73t7t4v/report.json)

电脑播音触发的五轮点屏对话均完成设备端播放并回到聆听，开机编号一致。左右声道回放没有触发侧向转头。主人对实机复测回复「可以了」，点屏开聊重启修复验收通过。眼动完成至底座实际起转的时序仍待测量。 [三轮语音记录](../artifacts/agent-evidence/2026-12-27/agent-development/device-observations/voice-turn-retest-ppghgmb5/speech-retest.json) · [左右声道记录](../artifacts/agent-evidence/2026-12-27/agent-development/device-observations/voice-turn-directional-pi7u_t4w/directional-retest.json)

直接回退包对应触摸与眼动初版 `build-jle16e8u`。恢复已验收的 `build-fe_rs469` 时，依次执行本轮与初版的回退事务。 [本轮回退计划](../artifacts/agent-evidence/2026-12-27/e3c-live-20261219-wifi-voice-log-live/preflight.json) · [初版回退计划](../artifacts/agent-evidence/2026-12-27/e3c-live-20261219-wifi-touch-gaze-live/preflight.json)

## 12 月 19 日摸头与眼动候选

COM4 此前安装 `build-jle16e8u`，App ELF 为 `528e034621f5b69b010dc0a8dc58f68cf25a5f2b0b5f94979ff5db47ff45c760`。启动编号为 `boot-c964a7e1148067d03ba7929328f7a404`。App 区回读、NVS、App 区外 Flash 和设备身份均通过，直接回退点为已验收版 `build-fe_rs469`。同一开机通过 5 步基础回归、16 步工具回归及 12 次表情派发，显示错误与未完成送屏块均为 0。自动汇总通过。主人确认单触与三连触正常，并反馈点屏对话后重启，已由上方修复版接续。 [构建报告](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-jle16e8u/report.json) · [安装回执与整片快照](../artifacts/agent-evidence/2026-12-27/e3c-live-20261219-wifi-touch-gaze-live/install-result.json) · [回退计划](../artifacts/agent-evidence/2026-12-27/e3c-live-20261219-wifi-touch-gaze-live/preflight.json) · [5 步回归](../artifacts/agent-evidence/2026-12-27/e3c-live-20261219-wifi-touch-gaze-live/display-regression/run-_vkt9izy/report.json) · [16 步回归](../artifacts/agent-evidence/2026-12-27/e3c-live-20261219-wifi-touch-gaze-live/display-regression/run-l18o448o/report.json) · [表情派发](../artifacts/agent-evidence/2026-12-27/e3c-live-20261219-wifi-touch-gaze-live/face-sequence-20261219-021819/result.json) · [同版证据汇总](../artifacts/agent-evidence/2026-12-27/e3c-live-20261219-wifi-touch-gaze-live/mainline-evidence.json)

## 12 月 18 日表情背景写入版

该版于 12 月 18 日安装在 COM4，App ELF 为 `cd01388fa6f805c44003b832b08143469ca7928890c61028559c0cc5b115127d`。安装回读、NVS、App 区外 Flash 和启动身份通过，回退点为已验收的闹钟版 `build-hy0nqf7j`。同次开机通过 5 步安装检查和 16 步工具回归，显示错误与未完成送屏块均为 0。三轮各 12 次表情派发均收到设备回执。 [构建报告](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-fe_rs469/report.json) · [安装回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-raster-store-live/install-result.json) · [回退计划](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-raster-store-live/preflight.json) · [同版汇总](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-raster-store-live/mainline-evidence.json)

两轮转场平均送屏间隔为 55.8 和 57.5 ms，闹钟版两轮为 58.8 和 58.6 ms。待机平均间隔接近。主人确认开心、惊讶、思考的快切及回待机画面完整流畅。首次问答出现无声，恢复后同次开机复测三轮，字幕、声音和续听均正常。 [性能对照](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-raster-store-live/face-performance-comparison.json) · [表情复测](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-raster-store-live/face-sequence-20261218-231003/result.json) · [语音记录](voice-handoff.md#12-月-18-日表情背景写入版)

## 12 月 18 日单次与每天闹钟候选

`build-hy0nqf7j` 已安装到 COM4，安装开机 ID 为 `boot-aeb708274d1c0a846dd948af42b5562b`，App ELF SHA-256 为 `157efefc9cc8e65b1564c408beee4d4fca2e2733172eed6c04bb1b70672ff137`。App 回读、NVS、App 区外 Flash 和启动身份通过，回退点为 `build-gc1s636_`。 [构建报告](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-hy0nqf7j/report.json) · [安装回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-alarm-mode-live/install-result.json) · [回退计划](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-alarm-mode-live/preflight.json)

数据线接回后在开机 `boot-ba82384eb30fa636a5fbf4e9718c4c81` 核对同一设备和 ELF，完整通过 16 步圆屏工具回归及 12 次表情派发。工具回归的 95 个状态样本中，显示错误和未完成送屏块均为 0。菜单返回与停止番茄钟后的主页首帧各完成 129,600 像素、6 块送屏。 [圆屏复测](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-alarm-mode-live/display-regression/run-zpcreowu/report.json) · [表情派发](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-alarm-mode-live/face-sequence-20261218-185742/result.json)

主人确认小智能新增跨日单次闹钟、查询、在单次和每天之间互改并修改时间。到时响铃、停止后返回主页及单次自动关闭通过。字幕、声音和续听正常。12 次表情序列画面完整，开心、惊讶、思考和快速切换均流畅。同版自动检查和人工验收通过。 [闹钟验收](alarm-management.md#2026-12-18-单次与每天闹钟候选) · [同版汇总](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-alarm-mode-live/mainline-evidence.json) · [表情性能对照](firmware-performance-architecture.md#12-月-18-日闹钟版表情复测)

整屏换色试验 `build-c5bg3xiu` 完成回读、16 步工具回归和两轮 12 次表情派发。实机平均转场间隔未见稳定改善，已用现场回退包恢复 `build-hy0nqf7j`。初次恢复在保存启动回执前中断，重试通过 App 回读、静态 Flash 和启动核验。恢复开机 `boot-6a83eefd48c2b5f37ef6724c557d3afa` 通过 5 步圆屏回归及 12 次表情派发，显示错误和未完成送屏块均为 0。NVS 逻辑项无增减，闹钟与备忘录值一致。变化项为木鱼计数、射频校准和 WebSocket 令牌。 [恢复回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-raster-opt-live/recover-result-002.json) · [恢复后圆屏回归](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-alarm-mode-live/display-regression/run-p_9gvoth/report.json) · [恢复后表情派发](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-raster-opt-live/face-sequence-20261218-211122/result.json) · [NVS 审计](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-raster-opt-live/rollback-nvs-audit.json)

## 12 月 18 日圆屏工具版

COM4 本体安装 `build-gc1s636_`，ESP32-S3 N32R16，版本 2.0.5，ELF 为 `9b97c0ea92f4…`。App 回读、NVS、App 区外 Flash 和启动身份通过。同次开机通过 16 步工具回归，显示错误和未完成送屏块均为 0。直接回退点为同次安装备份的 `build-jbafai0h`（ELF `b3cbb8291953…`）。[构建报告](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-gc1s636_/report.json) · [安装回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-memo-layout-live/install-result.json) · [回退计划](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-memo-layout-live/plan.json) · [自动回归](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-memo-layout-live/display-regression/run-zzyx58y3/report.json)

主人确认备忘录排版、滚动及切页后待办状态，圆屏闹钟外圈示意点，小智查询备忘录与闹钟，以及番茄钟暂停、继续、离页计时、到时提示、待机播报和停止均正常。备忘录删除与断电读取随恢复测试覆盖。[性能基线](firmware-performance-architecture.md#12-月-18-日圆屏性能基线)

同一固件在开机 `boot-cbb8d806a03ed02dc3d653c713c6f406` 完成两轮工具往返和 12 次表情派发。主人确认三轮小智问答的字幕、声音和续听正常，串口记录三段播放统计及退出回待机、重新开聊的状态迁移。[复测汇总](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-memo-layout-live/same-firmware-performance-retest.json) · [语音日志说明](voice-handoff.md#12-月-18-日圆屏工具版)

## 12 月 17 日同版实机验收

12 月 17 日安装的全实时表情与五帧回复版为 `build-ewxjund0`，ELF 为 `b3cbb8291953…`。App 回读、NVS、App 区外 Flash、启动身份、五步圆屏回归及 12 次表情派发均通过。 [构建报告](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-ewxjund0/report.json) · [安装回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261217-wifi-mainline-live/install-result.json) · [同版汇总](../artifacts/agent-evidence/2026-12-27/e3c-live-20261217-wifi-mainline-live/mainline-evidence.json)

本次安装的现场备份与候选 App 相同。跨版本回退点为 `build-42257ljj`（ELF `0619268a1d83…`），五帧启播安装事务中的备份摘要已与其计划核对。隔离构建 `build-xvgmrh1f` 用于电脑端复验。 [跨版本回退计划](../artifacts/agent-evidence/2026-12-27/e3c-live-20261217-wifi-audio-buffer5-live/plan.json) · [隔离构建记录](agent-development.md#n32r16-独立构建记录)

后续构建 `build-jbafai0h` 补齐动作 JSON、生成器与编译头文件的摘要记录，App 和 ELF 与已安装版本逐字节一致。COM4 只读观察到相同 ELF，5 份状态样本中显示错误和未完成送屏块均为 0。未再次刷写，现有安装回读、五步回归和表情派发记录适用于同一镜像。实屏观感及三轮有声问答仍待确认。 [新构建与生成记录](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-jbafai0h/report.json) · [同版汇总](../artifacts/agent-evidence/2026-12-27/e3c-live-20261217-wifi-mainline-live/mainline-evidence.json) · [COM4 只读观察](../artifacts/agent-evidence/2026-12-27/agent-development/device-observations/display-menu-tdasuqj0/report.json)

实屏与三轮有声问答是该轮的待验项。下一次采用当前候选执行以下操作。

1. 回到主页，观察开心、惊讶、思考与回待机的连续切换。看整屏背景和眼睛有无灰块、残影或明显停顿，再看聆听条与眼睛是否同步。
2. 打开菜单并返回主页，再睡眠和唤醒一次，观察返主页首帧与表情恢复。
3. 与小智做三轮短问答。每轮看字幕、听首字和尾音、确认播完续听。至少一轮点脸结束后重新开聊。

按实测 ELF 回填观感及三轮问答，结合 ReplyAudio、FaceTiming 记录定位问题。 [语音交接](voice-handoff.md#主线合入操作卡) · [证据回填](agent-development.md#同版证据汇总)

## 12 月 12 日及此前的验证记录

2026-12-12，COM4 曾运行 **工具场景与背景预生成版** `build-85znzbpb`（ELF `064c3aaf59d6…`），配套 r8。App 逐字节回读、NVS、应用区外 Flash、启动身份及 34 步实机自动回归通过。显示错误和未完成 LCD 块均为 0，内部低水位合计 33,468 B，最大连续 DMA 块最小值 25,600 B，PSRAM 最低空闲约 10.69 MiB。实屏观感、闹钟拖动及三轮有声问答待人工确认。直接回退为按钮定位修复前的 `build-k7zut_e9`，按两轮计划顺序恢复可回到已验证性能基线 `build-3ys6cchx`。 [安装与回退](voice-handoff.md#工具场景与背景预生成) · [同机实测](firmware-performance-architecture.md#2026-12-12--工具场景与背景预生成实测)

同日的 **条带与背景缓存对照版** `build-3ys6cchx`（ELF `476bc1434bc6…`），配套 r8，已通过 App、NVS、应用区外 Flash、启动身份及 5 步基础、34 步时延和 18 步复用检查。该版本的直接回退为 `build-zlsjwt5z`。 [历史安装记录](voice-handoff.md#条带与背景缓存版) · [对照结果](firmware-performance-architecture.md#2026-12-12--条带与背景缓存实测)

2026-12-12，COM4 已安装 **音频与工具页优化版** `build-x70rq1c3`（ELF `3e185eda65ed…`）。App、NVS、应用区外 Flash、启动身份及 16 步圆屏回归通过。开机确认 Opus 栈在 PSRAM，小智连通与 WakeNet 初始化通过。同版三轮真人问答及形象工作台子页待人工验收，现场回退为圆屏工具诊断版 `build-1olmixdq`。 [安装回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261212-wifi-perf-live/install-result.json) · [16 步回归](../artifacts/agent-evidence/2026-12-27/e3c-live-20261212-wifi-perf-live/display-regression/run-owvtu5dq/report.json) · [架构与实测](firmware-performance-architecture.md#2026-12-12--音频与工具页优化)

上一个圆屏工具诊断版 `build-1olmixdq`（ELF `d60e97505e06…`）保留为回退点。用户确认转场观感，App 回读及 16 步圆屏回归通过。 [安装回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261211-wifi-display-tools2-live/install-result.json) · [语音交接](voice-handoff.md#圆屏工具诊断版)

2026-12-11，COM4 本体运行 **圆屏设计 2.1 PSRAM 修复候选** `2142d92667cd…`，配套 r8 资源。App 回读、NVS、应用区外 Flash、启动身份、MQTT、WakeNet 和五步圆屏自动回归通过。用户确认备忘录、闹钟与番茄钟的画面和触控、离页计时、提示音和停止，以及同版三轮小智问答正常。番茄钟到时的提示音与待机小智播报均已验收。现场回退为转场候选 `5d9076acfcc5…`。 [安装回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261211-wifi-clock-psram-live/install-result.json) · [圆屏验收](display-menu-layout.md#圆屏-21-psram-修复候选)

2026-12-11，COM4 本体安装可中断表情转场候选 `5d9076acfcc5…`，配套 r8 圆屏资源。App 回读、NVS、应用区外 Flash、启动身份、MQTT 连通和五步圆屏回归通过。真人问答与实屏转场观感待验。现场回退为下述备忘录日常版 `6746079d8685…`。 [安装回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261211-wifi-grok-transition-live/install-result.json) · [语音交接](voice-handoff.md)

2026-12-09，备忘录场景改版装入 COM4。该日常版 App 为 `6746079d8685…`，基于语音跟随联调版 `a4e2dd50cdd1…`，配套 r8 圆屏资源。App、NVS、范围外 Flash 和开机身份核对通过，小智 MQTT 连通，五步圆屏回归通过。同轮回退为语音跟随联调版。[备忘录验收](device-memo.md#验收记录)

2026-12-08，DeskBot 已从 EFC 试验版 `198601874c2e…` 恢复为备忘录语音版 `ac856f712837…`，配套 r8 圆屏资源。App、NVS、范围外 Flash 和启动身份核验通过，主人确认小智问答恢复。恢复回执在 `tmp/e3c-live-20261208-wifi-efc-stack-live/recover-result-001.json`。 [试验记录](expression-pipeline.md)

2026-12-08，EFC 试验前的备忘录语音恢复版 `ac856f712837…`，配套 r8 圆屏资源。App 回读、NVS、范围外 Flash、启动身份和五步圆屏自动回归通过。同轮回退为备忘录初版 `5bf34444c97c…`。装机证据在 `tmp/e3c-live-20261208-wifi-memo-voice-live/`。[备忘录验收](device-memo.md#验收记录)

12 月 6 日验收的后台合成版 `0a5ed2ea…` 同样配套 r8。两轮固定转场的完整送屏间隔平均 61.23 和 64.80 ms，最长 108.67 和 118.67 ms，624 块全部完成。主人确认圆屏画面、木鱼声和小智说话时切菜单均正常。安装见 `tmp/e3c-live-20261205-wifi-raster/`，同轮回退为短命令版 `4bc1d74d…`。[圆屏验收](display-menu-device.md#安装回归记录)

主人确认后台合成版的表情过渡更流畅。该版工作台配套以安装回执与 r8 资源为准，上一版引用见安装目录的 `previous-workbench-active.json`。[构建与工作台](expression-pipeline.md)

2026-12-04 DeskBot 本体 COM4 已安装 r8 背景渐变试验版 `e934484594771c2f13b10c9bb8f0ac728bbf0cdaa7abbf92d21b856c6473af73`。App 回读、NVS、范围外静态 Flash、启动身份、小智连接和 WakeNet 加载通过。固定动作六次派发完成，55 个完整转场间隔平均 65.22 ms，255 块全部完成。惊讶与黄色微笑的实屏观感待统一验收。构建与安装见 `tmp/face-color-20261203/` 和 `tmp/e3c-live-20261204-wifi-face-color/`。

2026-12-05 对照 GFX 等待与 16,368 B SPI 事务后，本体恢复上述 r8 背景渐变版。App、NVS、范围外 Flash 和启动 ELF 回读核验通过，工作台仍使用同一 App 与 r8 资源组合。恢复后的六次派发通过，51 个完整送屏间隔平均 66.42 ms，最长 96.65 ms，260 个送屏块全部完成。WakeNet 初始化窗口可偶发 LCD 短命令 DMA 缓冲申请失败，相关修复待单项验证。恢复证据见 `tmp/e3c-live-20261205-wifi-spi/deployment-state.json`、`captures/089-restored-boot.log` 和 `tmp/face-color-20261203/111308/`。

2026-12-03：DeskBot 本体 COM4 运行 60 行全宽送屏试验版 `a1a0e21fef2bc3e4ed347eef38f22e95a0b3f9ac6aeb54d091a607193ee0ddf0`，配套 r8 圆屏资源。App 回读、NVS、范围外静态 Flash、启动身份、联网和 WakeNet 加载通过。同组受惊、开心和回待机序列 56 个完整送屏间隔平均 63.66 ms，最慢 104.86 ms，275 块全部完成。用户确认微笑过渡改善，惊讶仍跳色。构建与装机分别见 `tmp/face-transition-20261203/` 和 `tmp/e3c-live-20261203-wifi-face60/`。

2026-12-02：DeskBot 本体 COM4 已安装聆听修复版 `e9acc021169f3c0b9158b1b257db16d4c46da838eda0cef332ac257b5adb92cc`。53 项主机回归、S3 构建、App 回读、NVS、范围外 Flash 和启动身份核对通过。用户确认顶部聆听条与聆听体验正常，表情切换仍偶有掉帧。对话内转场的 22 个完整送屏间隔平均 78.8 ms，同序列对照待测。证据见 `tmp/e3c-live-20261202-wifi-listening-r2/`。

2026-12-02：独立上电的 C61 底座在约 4.4 秒时报告搜索行程内未检测到归零限位，状态 `0x0002`，转向指令被拦截。用户当天更换过自制壳。待断电检查转台与触发位置、运动间隙及五芯线束，再按原装或无装饰壳状态验证回正。底座未刷写，参考中心偏移沿用 70°。证据见上述目录的 `captures/063-base-cold-boot-231956/session.log`。

2026-12-02：Mosaico 色表与 RGB565 直接输出已适配 DeskBot r8，31 项主机回归及 ESP32-S3 构建通过。候选 ELF `98abbbc0e823c32298ac0c501b333a535c3d6bef545d3fda8d2f8833f9ae7852` 装入 COM4 并通过 App 回读。候选在启动约 10.5 秒出现 4 次 LCD 短命令内部 DMA 缓冲申请失败及 1 次不完整更新。安装事务自动恢复 `22863386`，原 App、NVS、其余静态 Flash 和回滚启动身份通过核验。候选及恢复日志见 `tmp/e3c-live-20261202-wifi-rgb565/`，状态为 `restored`。后续单独验证短命令发送路径，再跑 RGB565 转场同序列对照。

2026-12-02：**r8 送屏与转场诊断版** `2286338652f545eb822959e88123c26f44a08ffd2189b9109e682a2d0df15c32` 是聆听修复的上一版。32 行双缓冲并行送屏，转场采用加速眼形快照。恢复后的小智连接、六次 USB 派发和 394 块转场送屏均通过，50 个送屏间隔平均 68.1 ms。工作台安装元数据仍使用下方日常版基线。上一轮快照优化的安装与回退位于 `tmp/e3c-live-20261202-wifi-fast-snapshot/`，该轮可恢复至纯并行版。

2026-11-29：设备仍使用下述闹钟修复 App＋r8。统一日常上下文已在电脑端部署，57 项自动回归、9 项浏览器流程通过；新语音上下文与当前表情／安装流程接续实机验收。[日常集成](daily-companion-integration.md)

2026-11-28 回退保留范围已收敛：当前组合、`e3c-live-20261127-wifi-alarm-final`、`e3c-live-20261126-wifi-alarm-live` 与已验收 r7 保留。更早试验固件和回退载荷已退役，以下历史条目保留原验收结论；实际恢复入口以[清理记录](cleanup-20261128.md)及[闹钟管理](alarm-management.md)为准。当前构建源码、依赖、10 项基线产物与工具链核对通过。

2026-11-27 当前为 **E3f-9d.7 闹钟修复 App＋r8 插入衔接资源**，ELF `1159e22b1cd21b7e4074fc4ec6dafee0a2f5619bd3f2f8e6816c7acf9e39e6a9`。App-only 写入、回读、写后启动前 NVS、范围外 Flash、启动身份与小智连接核对通过；旧版默认每日提醒已关闭，重启后仍关闭。语音查询／取消及日常交互验收待主人进行。工作台与表情生成基线已同步。[本轮结果与恢复](alarm-management.md)

2026-11-22 当前设备为 **E3f-9d.7 日常版 App＋高清分层 r7 资源**。App、资源、其余 Flash、NVS 和启动核对通过。设备凭据换新、重启读取和换回已实测，两次 Wi-Fi 表情收到回执。主人确认画面、日常交互、纯电池启动和充电切换正常。完全断电开机后，后台核对新启动及重新联网。直接回退到分层 r7 App，此前全脸 EAF 版也已归档。[本轮结果与操作](body-credential-renewal.md) · [主线](project-mainline.md)

2026-11-18 历史记录：**E3f-9d.3 App + 双角色包**，11 月 13 日完成显示与原有交互验收。后续平静／开心 USB 首环、A/B 主人安装确认与设备保存通过；安装同步当时在 4314／8782 运行。4314 使用固定回复，桌宠语音走小智云，形态采用为离线成果。该轮状态见[评估](project-readiness-20261118.md)。

App 回读、其余 Flash、NVS、启动身份和显示日志通过；主页、菜单、两角色表情与过渡、原小智对话、触摸和睡眠已验收。显示采用 PSRAM 直接发送、20 MHz、4,092 B 分块、队列 2。USB 下两次开关启动正常，早期偶发黑屏当轮未复现。当前[8782 工作台](http://127.0.0.1:8782/#shells)共用 8780 USB 所有者；[实机记录](display-clock-e3f9d3.md#实机结果)保留原入口和结果。后文按日期保留历史状态。

## 2026-11-11 历史检查点

当时 COM4 运行 **E3f-7 App + E1.45 资源**，工作台为 **8777**。App 完整擦除范围回读、NVS、其余 Flash、启动、37 项真实目录与八项播放能力核对通过。App 4,521,872 B，SHA-256 `6104665ae0574435b53cfffc1ab2ac605bf916566d4005f3e0d397e40c7f0149`。资源包 5,981,260 B，分区余量 2,407,348 B。圆屏与日常交互待主人验收，见[本轮步骤](studio-common-e3f7-live.md)。

已验收回退版为 **E3f-5 / E1.45**：进食、平静、害羞、菜单、对话、摸头和睡眠正常，见[验收记录](../artifacts/studio-shy-e3f5/manual-acceptance.json)。E3f-6 / 8776 的节点播放、替换、撤销和重做也已核对，画面与菜单正常，见[节点验收](../artifacts/studio-role-layout-e3f6/manual-acceptance.json)。

[E3f-7](studio-common-e3f7-results.md)已有 385 项 Python/原生、19 项播放流程、40 项浏览器检查、32 项部署测试、双配置构建与独立复核通过。现场计划与本轮回退材料保存于 `tmp/e3c-live-20261111-e3f7-live1`。

**E3f-4e / E1.45 已获主人验收**：进食→平静→进食、完整画面与镜像、菜单、对话中及结束后切菜单、摸头、睡眠唤醒均正常，见[验收记录](../artifacts/studio-reflow-e3f4e/manual-acceptance.json)。本步已有 80 项播放器测试、34 项部署与事务测试、双配置构建及独立审核。接续[害羞安装](studio-shy-installation-e3f5.md)。

本轮直接恢复目标为已验收的 **E3f-5 / E1.45**：`scripts/deploy-studio-common-e3f7.py recover --run e3c-live-20261111-e3f7-live1`，使用 IDF Python 3.11。先停止 8777 的 USB 观察，恢复后重新连接。更早的 E3f-4e、E3f-4c 与 E1.18 恢复材料继续保存，见[害羞安装](studio-shy-installation-e3f5.md)、[首帧修复](expression-reflow-e3f4e.md#安装接续)与 [E3f-4d](resource-installation-e3f4d.md#现场结果)。E1.40 bootloader 和 `upper-assets-8m` 分区表继续在用。

## 2026-11-09 历史检查点

当时 COM4 运行 **E3d-2b**，App 4,517,936 B，SHA-256 `b7f7139d688c46f10e5662387cc74c87a7614d289b3364872a48301c93d59532`。36 项目录、平静请求回执、联网菜单、对话、摸头和睡眠唤醒通过；平静请求的画面稍后确认，见[复测反馈](../artifacts/studio-shy-e3f1/retest-20261109/manual-verification.json)。此前[实机结果](../artifacts/studio-catalog-e3d2b-20261108/live-result.json)与[交互验收](../artifacts/studio-catalog-e3d2b-20261108/manual-acceptance-followup.json)保留。

此前[资源专项](resource-read-specialty-20261108.md)验证了 8 MiB 内容、19 次连续映射采样及释放，E3d-2b 已精确恢复并启动。其余静态区域一致；NVS 仅 `phy:cal_data` 更新。E1.45 安装适配的 62 项测试、E3f-1 构建来源核对，以及 E1.45 → E3f-1 顺序安装、预算核对和分层恢复的 19 项测试与独立复核均通过；本轮全程离线，设备仍使用 E1.18。平静请求的实机画面待稍后确认。

本轮回退版为 **E3c-5b**，主人已确认当前正常使用；同轮备份及恢复入口保存在 `tmp/e3c-live-20261108-e3d2b-live1/`，恢复入口为 `deploy-e3d2b-catalog.py recover`。E1.40 bootloader、E1.18 资源和 `upper-assets-8m` 分区表继续在用。此前[画面反馈](../artifacts/studio-neutral-e3c5b-20261108/manual-verification.json)与 E3c-4b 恢复材料保留。

## E3c-3b 历史检查点

更新：2026-11-08。COM4 的 **E3c-3b App** 已回读校验；启动、菜单往返、对话期间切页、摸头和睡眠唤醒均通过。E1.40 bootloader、E1.18 资源、`upper-assets-8m` 分区表、模型与 NVS 未写入。详见[E3c-3b 实机结果](../artifacts/display-dma-repair-e3c3b-20261107/manual-verification.json)；前版故障见[原始人工结果](../artifacts/expression-continuous-mmap-e1-43b2-e3c3a-20261107/manual-verification.json)。

E3c-3b 修复 SPI 单次传输内存压力并传递发送错误。联网菜单与基础交互已通过；探针构建、[现场备份与执行准备](expression-e1-43b2-e3c3b-preparation-20261107.md)通过，32 MiB 快照和本轮 App 恢复计划已保存，原 App 启动核对通过。下一步测试映射期间菜单和对话。底座样本与外壳识别状态见[操作单](device-test-e3c3a-20261106.md#底座维修后采集)。

| 项目 | 当前记录 |
| --- | --- |
| 最近恢复的 App 擦除并集 | 4,497,408 B，`0x10000..0x45a000` |
| 当前 App | E3c-3b，4,489,232 B，SHA-256 `180aa8cbcc98e3d5b95329175ff2e3f2ee1d35f806b03cbe0778aa2fc2d0f42a` |
| 当前 App 分区余量 | 1,654,768 B |
| 最近 App 回读 | E3c-3b `--verify` 通过；写入范围 `0x10000–0x458fff` |
| 当前回退版本 | E3c-3a 查询关闭版；离线菜单、摸头与睡眠唤醒已验收 |
| 资源 | E1.18，5,538,351 B，29 个成员；活动区 8 MiB |
| 恢复与保护 | E1.43b-2（E3c-3a）恢复时，App、全片静态区和启动核对通过；当轮 NVS 仅 `phy:cal_data` 更新。E3c-3b 写入未改 NVS。查询关闭版、E3c-2、E3c-1、E3b 第二版与 E1.42 恢复材料保留 |

历史 E3c-3a 首次只读 `open` 探针发出 1 帧后等待超时，未建立会话，也未发送状态查询；该次报告未保存完整收发字节。后续已验证 `open`/`state` 往返，见[复测记录](../artifacts/ui-menu-regression-20261106/e3c3a-state-reprobe-20261106.json)。当前 E3c-3b 沿用上述查询能力，`display` 查询另排增量。首次安装计划与结果见[计划](../artifacts/ui-menu-regression-20261106/e3c3a-query-preparation.json)和[实机记录](../artifacts/ui-menu-regression-20261106/e3c3a-query-on-live-result.json)。

E3c-3 候选 App 为 4,489,152 B，分区余量 1,654,848 B，曾按 COM4 App 擦除范围 `0x10000..0x458000` 写入并启动；USB 输入不可用后已恢复 E3c-2。恢复 App 回读、保护区、NVS 和启动检查通过，用户再次验收菜单正常。准备与实机结果分别见[准备记录](../artifacts/ui-menu-regression-20261106/e3c3-preparation.json)和[实机记录](../artifacts/ui-menu-regression-20261106/e3c3-live-result.json)。

E1.43b-2 在 E3c-3a 上自动映射通过：8 个区块、19 次采样、180,047 ms 保持，原 App 已恢复。恢复核对的一次 USB 传输中断已由同计划续做完成，见[现场结果](../artifacts/expression-continuous-mmap-e1-43b2-e3c3a-20261107/live-result.json)。E3c-3b 的联网回归、探针构建、现场备份及执行工具已就绪；下一步测试映射期间交互，随后部署 E1.45 害羞候选。历史菜单排查见[排查记录](ui-menu-regression-20261106.md)。

## 历史记录

2026-11-04：E3b 第二版已安装，App 回读、启动、周期身份、重启和工作台重连检查通过，交互验收待用户确认。E1.42 为已验收恢复版本；[E1.43b-2](expression-continuous-mmap-upper-e1-43b2-20261104.md)连续映射专项留待实测。

### 2026-11-04 · E3b 安装记录

COM4 当前使用 E3b 第二版 App、E1.40 OPI_STR bootloader、E1.18 资源和 `upper-assets-8m` 分区表。App 为 4,483,424 B，SHA-256 为 `8dc14006255ca30ffce584e81df7aeec2e3fb5dd2721da9136c144fdf312c69e`。本轮写入 `0x10000..0x457000`，App 擦除范围逐字节回读一致，其余范围设备端摘要一致，写后首次启动前 NVS 相同。资源包仍为 5,538,351 B，29 个成员，剩余 2,850,257 B；`surprised → shocked.eaf` 未变。

首次启动与重启各收到 5 条身份消息，设备自报 32 MiB Flash / 16 MiB PSRAM；重启时启动编号变化，工作台重连后身份及序号更新正常。交互验收待用户确认。见[E3b 说明](deskbot-studio-e3b-20261104.md)和[实机报告](../artifacts/deskbot-studio-e3b-20261104/live-deployment.json)。

E1.42 的交互已验收，现场备份和 App 恢复范围已保留。E1.43b 三分钟专项继续待测；运行前按当前 E3b 更新实验基线与恢复计划。原始[E1.43c-3 迁移记录](expression-upper-migration-live-e1-43c3-20261103.md)保留执行当时状态。


2026-11-03 E1.43a-6 现场检查点：第二次新鲜只读预检通过，COM4 的 App 擦除并集、64 KiB 上半区测试页、全部保护范围及身份均符合固定计划，原 App 已再次正常启动；`flash_written=false`。首次预检读包截断的证据保留，未产生写入。设备仍是 E1.42 App + E1.40 OPI_STR bootloader + E1.18 assets，旧表；实机图样写入及自动恢复尚未执行，本轮人工交互未重测。见[现场预检记录](expression-upper-live-e1-43a6-20261103.md)。

2026-11-02 离线适配器更新：E1.43a-5 现有 18 项适配器/集成测试和 19 项事务控制器测试通过。写入默认关闭；如启用，必须交互确认完整计划 ID，并要求同计划恢复日志与经过哈希校验的持久回退输入。测试使用合成身份与模拟 Flash，没有打开 COM4、复位或写设备；最后已知设备仍是上条记录所述的已验收基线。真实单页 CPU 实验及完整自动恢复尚未执行，见[E1.43a-5 阶段记录](expression-upper-adapter-e1-43a5-20261102.md)。

2026-11-02 最新只读预检：E1.43a-3 已完成 COM4 当前身份核对、32 MiB 全片备份及独立原样校验；E1.42 App、E1.40 bootloader、旧表、E1.18 assets 与模型相符，三段现场精确回退文件校验通过。访问/复位过设备，未执行图样写入、刷 App、改表或 C61 操作；45 秒启动记录包含 LCD/触摸初始化且无 panic/assert。设备已回到正常 App，本轮未重测人工交互。已知内容 CPU 实测和自动恢复仍 pending，见[E1.43a-3 预检记录](expression-upper-backup-e1-43a3-20261102.md)及[机器报告](../artifacts/expression-upper-backup-e1-43a3-20261102/report.json)。下文的“尚待新鲜备份”属于此前阶段状态。

2026-11-02 人工回归补齐：用户明确回复“这些操作都正常”，已验收本次恢复后的屏幕、菜单、摸头、对话及对话中/结束后切菜单。见[限定范围验收记录](../artifacts/expression-capacity-serial-e1-42-3-20261102/restored-physical-regression.json)。下文及旧报告中的本轮人工 pending 保留为该条反馈前的历史状态；不扩展为睡眠/DOA/底座或新资源验收。

2026-11-02 离线阶段更新：E1.43a-2 的固定范围 CPU 只读探针、主机结果校验器、34 项专项测试及默认关闭/启用隔离构建通过；完整范围和数值见[E1.43a-2 结果](expression-upper-pattern-probe-e1-43a2-20261102.md)。没有串口访问、图样写入、固件刷写或分区表变化。CPU 上半区实测仍待新鲜备份和单页精确回退门禁。

本次离线增量：E1.43a-1 的固定非 FF 图样、严格清单/schema 和负向测试已完成；没有连接串口或写设备，基线未因本轮改变。当前执行顺序及防错步骤见[开发主线](development-pipeline-20261102.md)，材料与范围见[E1.43a-1](expression-upper-pattern-e1-43a-20261102.md)。

更新：2026-11-02。当前为此前已验收的 **E1.42 App + E1.40 32 MiB OPI_STR bootloader + E1.18 assets**；E1.26、O2f2 与 E1.13 保留为历史验收锚点，R9 不复用。E1.42.3 临时诊断已真实验证驱动 32 MiB、跨 16 MiB 边界的 CPU read/mmap 和页面释放，随后原 E1.42 App 的 4,485,120 B 擦除扇区已精确恢复且回读一致。本轮恢复后人工交互回归尚待确认。正式分区仍为旧布局，已知非 FF 内容/地址别名、8 MiB 连续 mmap 和资源迁移未验收；MCP 主机证据独立 pending。见[E1.42.3 结果](expression-capacity-serial-e1-42-3-20261102.md)。后文保留各阶段历史状态。

## O2f2 App：已验收 / Accepted

| 项目 / Item | 记录 / Value |
| --- | --- |
| 上游 / Upstream | `esp-friends/esp-vocat` @ `46d427255756fe2a148777ea3f256b615b52e160` |
| 本体 / Body | ESP-VoCat V1.2 / ESP32-S3 |
| 底座 / Base | 独立 ESP32-C61，非同一固件 / separate firmware |
| App 起始 / Offset | `0x10000` |
| 有效 App / Image size | 4,472,496 B |
| App SHA-256 | `4be89c2533909d06e9a8ef43a2aaa67ce9ec1e5a70a762f2827bf4388ac880a5` |
| App 分区 / Partition | `0x5DC000` / 6,144,000 B，剩余 1,671,504 B |
| 分区表 SHA-256 / Table hash | `f71d23804957dc85d36554b326a3ace9510ac07a2859234e07dd2b0081a2b46c` |

用户已确认菜单、点击对话、对话中/后菜单切换、摸头、睡眠/唤醒与转头等基线能力正常。只读工具为 `self.echo_base.events`、`self.shell.identify`、`self.shell.list`。档案仅在 RAM，不声称重启保留；没有研究设置页。历史 R9 的 UI 冻结不作为已解决版本复用。

User acceptance belongs to the recorded local O2f2 App, not automatically to a future rebuild at the public path. Publication updates source inputs and documentation; it does not flash a device or certify a new binary.

## E1.13 assets：已验收 / Accepted

| 项目 / Item | 记录 / Value |
| --- | --- |
| 唯一写入分区 / Only written partition | assets `0x5EC000..0xBC8000`，长度 `0x5DC000` |
| 修改 / Changes | `insert.eaf`、`eat.eaf` 无损重编码；原视觉不变 |
| 成员数 / Members | 29，名称集合不变 |
| 原包 / Original package | 5,889,001 B |
| 候选包 / Candidate package | 5,538,349 B |
| 释放容量 / Reduction | 350,652 B |
| 当前余量 / Remaining | 605,651 B / 6,144,000 B |
| 原始包 SHA-256 | `56b39e7fdd14b9dd0de9b22d3aedc9b04383376dbdef70925675f639d763cd5b` |
| 候选包 SHA-256 | `5e342db35da13531836339a98c25d6e74ac6fdff446ad4e515fcf39f28b7e81f` |
| 完整分区与回读 SHA-256 | `6b1bce87fc77bd4482fa73033b34f8ad57d4397dc6631d1475d254300c70c205` |

写入器校验、完整分区回读逐字节比较、O2f2 App verify、分区表摘要复核通过。用户于 2026-10-24 确认 E1.13 部署后的屏幕、菜单、点击/语音对话、对话中及结束后的菜单切换、摸头、睡眠/唤醒均正常；本体资源交互验收通过。底座维修后的 C61 电机、回零、磁吸滑动、磁场采样和动作事件不包含在本次 E1.13 结论内。

The assets write did not modify the App, bootloader, partition table, OTA data, NVS, speech model or C61. Full readback integrity and the scoped body interaction acceptance passed. C61/base repair validation, client integration and future profile persistence remain separate work. Private backups and raw logs are retained locally and are not published.

## E1.18 assets：历史资源，已验收 / Previous Assets, Accepted

E1.18 仅将 `surprised` 从 `Happy.eaf` 映射到已有 `shocked.eaf`，保留其他映射与所有 EAF。资源部署、完整回读和本体回归已通过，用户在 E1.22 对照后选择继续保留该映射。见 [E1.18 验收](e1-18-acceptance-20261024.md)。

## E1.26 App：历史应用，已验收 / Previous App, Accepted

| 项目 / Item | 记录 / Value |
| --- | --- |
| 目标 / Target | COM4 本体 ESP32-S3 |
| 唯一写入 / Only written region | `0x10000`，ota_0 App |
| 有效 App / Image size | 4,477,280 B |
| App SHA-256 | `f95a762df79e13a3678f0e739bfc91b9913cdbb85e0e015522d31f0a36a029c2` |
| App 分区余量 / Remaining App capacity | 1,666,720 B / 6,144,000 B |
| 观察器 / Observer | 显式启用，固定 24 条 RAM 记录，只记录 `SetEmotion` 入口 |

完整 App 回读与候选一致，分区表与 E1.18 assets 只读校验通过。用户于 2026-10-27 回复“一切正常”，本体交互回归记为 `accepted`。底座仍在维修，C61、磁场和整机动作不包含在本次验收内。设备随后通过语音返回了最近 24 条的定性摘要（`happy`、`embarrassed`、`sleepy` 占多数，其余为 `neutral`）；原始调用 JSON、精确次数和顺序尚未取得。调用记录本身也不代表资源加载或 LCD 播放结果。详见 [E1.26 实机记录](expression-e1-26-live-deployment-20261027.md) 和 [E1.27 口述摘要](expression-runtime-observation-e1-27-oral-summary-20261027.md)。

The E1.26 deployment was accepted on 2026-10-27 and remains a historical rollback anchor. The current device runs the E1.40 paired 32 MiB OPI_STR images with unchanged E1.18 assets; see the E1.40 result below.

## 发布等级 / Status Vocabulary

- `offline_validated`：主机输入/输出已验证，不代表设备执行。
- `built`：历史指定输入已构建，不代表当前公开路径已重新构建。
- `deployed_integrity_verified`：写入与回读一致，不等于交互通过。
- `accepted`：对应版本的用户实机验收通过。

当前：E1.40 旧布局成对容量启动及指定本体回归为 `accepted`，E1.18 assets 延续；客户端为 `offline prototype`。CPU 上半区寻址、C61/base 与客户端阶段未标记 accepted。

## E1.36 N32R16 容量审计：离线通过，运行时待验

E1.36 已确认并固定三层事实：物理 Flash 32 MiB、当时镜像/正式旧分区配置 16 MiB、PSRAM 16 MiB。`capacity-only-32m` 和 `upper-assets-8m` 在该历史阶段只是独立候选。六份分区表由 ESP-IDF 5.5.5 生成并反向校验；该报告不具备部署资格。E1.40 已另行部署成对 32 MiB bootloader/App，但正式分区仍旧布局；跨界 mmap、模型双路径、堆/PSRAM 峰值仍待独立测试。

## E1.37 容量对照构建：离线通过，设备未改

[两版构建与审计](expression-capacity-build-e1-37-20261030.md) 已完成。16 MiB 控制 App 精确复现当前 E1.26；32 MiB App 为 4,477,280 B，SHA-256 为 `c863710fec4b66fe3f5354ff8ce8cf21853a7d16bc8d35285aadc1d97568c591`。App 和 bootloader 各仅容量头 1 字节与摘要 32 字节改变，可执行段和 App ELF 相同；分区表、构建资源、模型、OTA 初始数据与正式源码不变。

当前候选没有启用上半区缓存访问，不能用于证明 `upper-assets-8m` 可运行。E1.37 专项 11/11 测试、保留构建/镜像审计、发布检查、22 页工作台检查和桌面/手机 Edge 烟测均通过；完整离线套件为 317 项，315 项通过、2 项条件跳过。下一步先审计具体 Flash/驱动、容量初始化和缓存寻址条件，再准备精确现场回退与容量启动验证。尚未刷写、测量运行内存或进行用户实机验收；当前设备身份与既有验收状态保持上述 E1.26 + E1.18。

## E1.38 寻址与精确回退：离线完成，设备未改

[本轮预检](expression-addressing-e1-38-20261030.md) 重核历史全片和启动证据：Flash 为 MXIC `C2:8039`、32 MiB Octal，运行 OPI_STR；准确商业料号未确认。E1.37 的 QIO 自动识别编译路径未开启两个 cache32 开关；自动切到 OPI 不会解除 mmap 的 24 位 guard。`SIZE_OVERRIDE=false`，只刷 32 MiB App 仍预期受旧 bootloader 的 16 MiB 限制。

现场 bootloader 的编译时间、校验与摘要和构建版不同。E1.38 已按 E1.37 成对候选的实际擦除范围保留精确现场回退：bootloader `0x0..0x4000`，App `0x10000..0x456000`；完整 32 MiB 备份与保护分区摘要继续保留。该快照不是实时状态，写前须刷新现场身份/摘要，新候选须重算范围。

本轮没有串口、重启、新构建或设备写入；E1.26 + E1.18 的验收记录继续有效，不新增硬件验收结论。下一步为 E1.39 隔离显式 Octal 候选与容量预检，之后才单独授权容量启动。结果和验证清单见本轮文档。

E1.38 专项 20/20、完整离线 337 项（335 通过、2 条件跳过）、本机证据审计、公开发布检查、23 页工作台检查、桌面/手机 Edge QA 和 `git diff --check` 均通过。

## E1.39 显式 Octal 双构建：离线通过，设备未改

[构建与预检](expression-octal-e1-39-20261030.md) 完成隔离的 16/32 MiB OPI_STR 构建。App 分别为 4,477,200 / 4,476,944 B，bootloader 15,024 / 15,504 B；32 MiB Octal cache32 按 IDF 派生，Quad/实验路径关闭。完整配置、镜像段、ELF、69 个依赖和现场完整擦除扇区回退已复核，专项测试 29/29 通过。源码参考资源与设备 E1.18 不同，不能执行通用构建 flash_args。

这些产物只具备离线候选身份；当时没有串口访问、重启或刷写，未测真实上半区 mmap、运行内存或 LCD。随后 E1.40 已用独立候选完成成对启动；本节仍是 E1.39 的历史证据，资源迁移、新动画及 C61 继续单独处理。

## E1.40 成对容量启动：已验收 / Accepted

2026-10-30 仅刷 COM4 bootloader `0x0` 和 App `0x10000`。两份镜像实际擦除范围回读一致；分区表、OTA data、PHY、E1.18 assets、语音模型和完整上半区与写前快照一致。刷写命令未触碰 NVS；刷后保护区回读显示 92 个有效条目中，唯一变化项为 `audio.output_volume`（80→100），发生原因和准确时间未知。启动日志确认 MXIC OPI_STR、16 MiB PSRAM、LCD、触摸、资源及模型初始化、联网和对话；用户于 2026-10-31 确认显示/菜单、对话中和结束后切菜单、摸头、睡眠/唤醒全部正常。

当前 App 为 4,476,944 B，SHA-256 `fa57fac6056be8b779a52e97cd1f7410c69d5af4c1798a52560f631ce352e4e5`；bootloader 为 15,504 B，SHA-256 `1b21ce721cae5f456511e4611d0a2fb61b9809108f39eb488d4eea314c0d0485`。正式分区表未改。驱动容量直接查询、CPU 跨 16 MiB 的 read/mmap、资源迁移及维修后底座回归仍是独立闸门。见 [实机记录](expression-capacity-boot-e1-40-live-20261030.md) 和 [机器结果](../artifacts/expression-capacity-boot-e1-40-20261030/live-result.json)。
