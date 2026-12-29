# 圆屏真机观察

沿用 ESP-Iris 的做法，从电脑读取设备状态、跟踪日志并执行少量可重复的界面动作。DeskBot 使用已有 USB 会话与 LVGL 触控入口。[Mosaico 应用集成](https://github.com/esp-mosaico/esp-mosaico-utils/blob/be151ae047014e79a9c7ae0092dd203844499003/mosaico-tools/docs/application-integration.md)

```mermaid
flowchart LR
    host[模块命令] --> usb[USB 会话]
    usb --> state[页面与对话]
    usb --> action[诊断版固定触控]
    action --> lvgl[现有 LVGL 输入]
    lvgl --> logs[切页与送屏日志]
    state --> report[运行报告]
    logs --> report
```

| 接口 | 输入与结果 |
| --- | --- |
| `display-menu observe` | 通过本体广播核验 App 与开机身份，读取页面、对话、播放器状态和送屏日志。 |
| `--touch` | 通过现有 LVGL 输入执行固定动作。物理触摸优先，结束 USB 会话会取消待执行动作。 |
| 诊断版内存 | 每次显示查询记录内部空闲、内部低水位合计、最大连续内部 DMA 块和 PSRAM 空闲。 |

## 运行

在带 pyserial 的 ESP-IDF Python 环境运行。COM 口以本体的实际连接为准。主动测试使用 `--display-lab` 构建，并将构建报告中的 `app_elf_sha256` 赋给 `$deskbotApp`。

```powershell
python scripts/dev-module.py display-menu observe --port COM4
python scripts/dev-module.py display-menu observe --port COM4 --app $deskbotApp --touch menu-open
```

从主页待机依次运行 `menu-open`、`muyu-tap`、`menu-back`、`home-tap`。每次传入一个动作，在 `tmp/agent-development/device-observations/` 生成 `report.json` 和 `display.log`。执行结果按触控释放、事件日志与后续状态核对。送屏摘要记录已完成、未完成和菜单占用期间跳过的表情块。

## 安装后自动回归

`deploy-wifi-trial.py install` 完成 App 回读和启动核验后，自动检查启用 `--display-lab` 的候选。检查从已核验的安装回执读取本体、App 和开机身份，独占 COM4，依次测试进木鱼、敲击、返主页和进入聆听，最后回到待机。每步用新的 USB 会话，整轮沿用同一个串口和开机身份。

报告保存在安装目录的 `display-regression/` 下，包含安装计划 ID、开机 ID、各步回执、状态与送屏日志。开启帧时序时，返主页后的第二份及后续待机送屏摘要用于确认传输恢复。首个窗口可能包含进菜单前的数据。遇到异常时保留首个失败环节，命令返回非零状态。可从主页待机重新验证同一安装记录，复测以本轮首次读到的匹配开机为准。

```powershell
python scripts/deploy-wifi-trial.py verify-display --run $deskbotInstallRun
```

### 圆屏工具回归

安装后先运行五步检查。支持工具回归的诊断版可运行下列命令，从刚开机的主页待机开始，并保持设备联网。

```powershell
python scripts/deploy-wifi-trial.py verify-display --run $deskbotInstallRun --suite tools
```

1. 通过原有边缘手势打开备忘录、闹钟、番茄钟，逐页返回主页。记录每页首次创建前后的内部 SRAM、最大连续 DMA 块和 PSRAM，核对返主页后首帧的像素和 LCD 送屏块均完整。
2. 进入聆听，再往返木鱼与主页，检查对话仍可结束。
3. 从主页启动固定的一分钟测试计时。该计时沿用实际到时队列。已有计时在运行或暂停时，设备拒绝启动测试。测试计时保留用户预设，归零后核对提醒页，再用真实「停止」触区返回主页。

报告绑定安装 App 和开机身份。首次进页缺少前后任一采样时，`failed_step` 指出页面，`missing_memory_phases` 列出该步缺失的阶段。复跑首次创建需重启，日常视听验收沿用[语音交接](voice-handoff.md)。诊断动作仅在诊断 App 的 USB 会话开放。

### 交互时延回归

用带送屏计时的 `--display-lab` 固件，从本体刚开机的联网主页待机开始。回归在原有 16 步中加入三轮形象 → 外壳识别 → 登记档案 → 返回，合计 34 步。

```powershell
python scripts/deploy-wifi-trial.py verify-display --run $deskbotInstallRun --suite latency
```

| 阶段 | 取证位置 |
| --- | --- |
| 起点 | 原有 LVGL 输入回调给出有效释放。番茄钟提醒单独从到时队列选中该条提醒起算。 |
| 页面就绪 | UI 桥接完成页面可见性切换，或形象工作台完成子页切换。 |
| 渲染与转换 | `LV_EVENT_RENDER_START` 标记本轮绘制开始，适配器在 RGB565 字节序转换前记录首块绘制结束。各块转换时长单独累计。 |
| 提交与传输 | 首块提交 LCD 的时刻与完成回调使用同一微秒时钟。各块从提交到完成的时长单独累计，双缓冲允许绘制和传输交叠。 |
| 首块与首帧 | 工具页以 SPI 完成回调为准，最后一块完成表示该次 LVGL 刷新的全部提交区域送完。表情主页沿用 `FaceTiming`，阻塞等待返回后记录实际完成的块，完整帧需覆盖 129,600 像素。 |

每步保留 USB 请求编号、同一开机身份、动作前的对话状态、各阶段微秒值、像素与块数。形象工作台记录创建前后内存和重复进入时的采样。汇总保留尝试次数、成功次数、p50、p95、最大值及四项内存的采样最低值。重启、取消、超时和传输失败保留对应状态，缺少送屏回执会使该步失败。LCD 完成回执用于确认像素已送到面板，观感和声音按同版人工验收确认。

换页完成需覆盖 129,600 像素，木鱼敲击按局部刷新核对。主机兼容早期回执，带分段字段的版本另核对 `page ≤ render ≤ convert ≤ submit ≤ first ≤ frame`。报告增加渲染排队、首块绘制、转换累计和提交至完成累计。并行阶段的累计耗时与整页时长分别保存。 [解析与汇总](../scripts/display_menu_observation.py)

初版串口日志受 Newlib Nano 格式化影响，64 位微秒值输出成 `ld`。修复后沿用 USB 会话的 `Decimal64` 输出。同版 34 步回归取得 31 条完整送屏记录。 [修复前报告](../artifacts/agent-evidence/2026-12-27/e3c-live-20261212-wifi-latency-live/display-regression/run-cj_vmlde/report.json) · [实测汇总](firmware-performance-architecture.md#2026-12-12--圆屏交互时延实测)

#### 工具场景与启动预生成验证

`build-85znzbpb` 已安装到 COM4，配套 r8，App、NVS、范围外 Flash 与启动身份核对通过。同次开机完成 34 步，包含形象子页首次创建和三轮往返、聆听中切页、计时到时及停止。126 份状态样本、31 条完整送屏回执中，显示错误及未完成 LCD 块均为 0，最后回到主页待机。 [安装回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261212-wifi-scenes3-live/install-result.json) · [34 步报告](../artifacts/agent-evidence/2026-12-27/e3c-live-20261212-wifi-scenes3-live/display-regression/run-7z2d24pm/report.json)

固件和 USB 按钮动作共用场景矩形，预览同样读取求值后的坐标。实机发现旧按钮工厂的中心对齐会叠加绝对坐标，导致形象识别按钮未触达。修正工厂定位后，首次创建和复用动作全部通过。首开备忘录、闹钟、番茄钟及形象主页的完整刷新为 101.6–165.2 ms，形象子页重复进入为 85.8–127.4 ms。五张背景预生成耗时 0.683 s，菜单初始化比对照增加约 0.54 s。 [故障原报告](../artifacts/agent-evidence/2026-12-27/e3c-live-20261212-wifi-scenes2-live/display-regression/run-5a714zfo/report.json) · [逐动作对照](firmware-performance-architecture.md#2026-12-12--工具场景与背景预生成实测)

本轮最低内部空闲 44,007 B，内部低水位合计 33,468 B，最大连续内部 DMA 块最小值 25,600 B，PSRAM 最低空闲 11,205,152 B。安装后的五步基础检查在最后返回待机时因小智会话状态变化而未满足触摸前提，后续 34 步已覆盖并通过该动作。实屏、闹钟拖动和三轮有声问答待人工验收，恢复已验证性能基线需顺序执行两轮恢复。 [基础检查原记录](../artifacts/agent-evidence/2026-12-27/e3c-live-20261212-wifi-scenes3-live/display-regression/run-5fxxznsb/report.json) · [同版语音与回退](voice-handoff.md#工具场景与背景预生成)

#### 条带与背景缓存验证

`build-3ys6cchx` 已安装到 COM4，App、NVS、范围外 Flash 与启动身份核对通过。同一次开机通过 5 步基础和 34 步时延回归，31 条完整送屏回执、126 份状态样本中，显示错误和未完成块均为 0。随后用现有单动作观察入口做 18 步复用检查，每步核对相同 App、开机、触控回执与完整送屏，最后回到主页待机。 [安装回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261212-wifi-bgcache2-live/install-result.json) · [34 步报告](../artifacts/agent-evidence/2026-12-27/e3c-live-20261212-wifi-bgcache2-live/display-regression/run-ra9c_rdf/report.json) · [18 步报告](../artifacts/agent-evidence/2026-12-27/e3c-live-20261212-wifi-bgcache2-live/display-regression/warm-620fkfx3/report.json)

首开检查使用 `latency` 的创建前后内存记录。相同开机再次执行时，已创建页面会因缺少新的创建记录而停止。复用检查单独保存两轮数据。木鱼整页 92.0 ms，形象子页重复进入 83.2–107.0 ms；备忘录与表盘首次生成缓存仍为 332.7–365.9 ms。PSRAM 两轮复用的最低空闲均为 11,230,556 B，最大连续 DMA 块最小值为 25,600 B。 [三版数据及后续管线](firmware-performance-architecture.md#2026-12-12--条带与背景缓存实测) · [同版语音验收](voice-handoff.md#条带与背景缓存版)

#### 2026-12-12 工具回归实测

圆屏 2.1 已验收版重跑五步检查通过。兼容检查覆盖旧版缺少工具动作和新版首次进页缺采样。扩展检查在 COM4 单次开机上通过 16 步，收集 96 份状态样本，显示错误和未完成送屏块均为 0。从木鱼和到时页返回时，首帧分别完成 129,600 像素、6 个 LCD 送屏块。[旧版五步报告](../artifacts/agent-evidence/2026-12-27/e3c-live-20261211-wifi-clock-psram-live/display-regression/run-50aedkv1/report.json) · [扩展报告](../artifacts/agent-evidence/2026-12-27/e3c-live-20261211-wifi-display-tools2-live/display-regression/run-tlsnvp2a/report.json)

| 首次创建 | 内部空闲 B | 最大连续 DMA B | PSRAM 空闲 B |
| --- | ---: | ---: | ---: |
| 备忘录 | 28,791 → 28,791 | 6,912 → 6,912 | 12,284,968 → 12,275,028 |
| 闹钟 | 28,287 → 28,287 | 6,912 → 6,912 | 12,274,960 → 12,268,556 |
| 番茄钟 | 26,647 → 26,611 | 6,912 → 6,912 | 12,264,752 → 12,258,140 |
| 到时提醒 | 21,243 → 21,243 | 2,816 → 2,816 | 12,191,316 → 12,187,636 |

前三页轮巡时最大连续 DMA 块为 6,912 B。进入到时页前采到 2,816 B，建页后仍为 2,816 B。后续复测可按同一顺序对照聆听与播报期间的内存。

首轮复测确认 LCD 后续窗口正常送屏，首帧标记在动画计时与渲染分开执行时丢失。标记现在保留到实际渲染并随 LCD 回执输出。退出对话时，若设备在点击前转入说话并取消动作，工具回归会等到再次确认聆听、主页稳定后重试一次，记录第一次取消的回执。[首帧取证失败记录](../artifacts/agent-evidence/2026-12-27/e3c-live-20261211-wifi-display-tools-live/display-regression/run-i8edjopn/report.json) · [语音中取消点击记录](../artifacts/agent-evidence/2026-12-27/e3c-live-20261211-wifi-display-tools2-live/display-regression/run-ap2h62p7/return-idle/report.json)

## 内存阶段对照

圆屏设计 2.1 实机检查中，聆听期间依次打开备忘录和闹钟，闹钟首次创建后内部空闲降至 23 B，最大连续 DMA 块降至 0 B。N32R16 的 LVGL 通用堆优先使用 PSRAM，保留 SDK 默认分配作为回退。送屏缓冲仍由显示适配器按硬件能力分配。修复候选首次进入聆听时内部空闲 20,483 B，最大连续 DMA 块 2,944 B。用户已确认表盘、备忘录和小智正常；观察器曾遇到一次 USB 写超时，重连后在同一开机下取得 565 份样本，显示错误和未完成送屏块均为 0。三个页面首次创建的前后值待补采。[观察报告](../artifacts/agent-evidence/2026-12-27/agent-development/device-observations/display-menu-zi4t2lqs/report.json)[同版验收](display-menu-layout.md#圆屏-21-psram-修复候选)

诊断版在菜单和备忘录控件创建、Wi-Fi 启动、MQTT 连接及重连、唤醒和首次语音处理初始化前后记录 `DisplayLab: memory phase=…`。启动前段采自安装器的开机日志，USB 观察确认 App 和开机身份后才归入实时阶段样本。阶段前后的空闲量包含并行任务的分配。内部低水位是各内部堆区域自开机以来最低空闲量之和，各区域可能在不同时刻触底。

已绑定开机身份的 USB 观察遇到重启时结束本轮，保留该次开机的样本。

同一份源码、配对配置和 r8 资源构建两组诊断固件。A 在开机时创建备忘录控件。B 加 `--memo-first-open`，在首次切入备忘录时创建同一组控件并保留。两组共用页面根容器、JSON 布局、触摸、存取和小智接口。

```powershell
python scripts/idf-build.py build --wifi-profile $deskbotWifiProfile --display-lab
python scripts/idf-build.py build --wifi-profile $deskbotWifiProfile --display-lab --memo-first-open
```

在同一台本体和网络上，按待机、首次聆听、回待机、首次打开备忘录、再打开一次的顺序核对状态。`memo-widgets-before/after` 覆盖 LVGL 对象树和初始文字。进入备忘录后的 USB 查询另采集页面稳定后的空闲量，包含正文加载。重连时对照 MQTT 的阶段日志。验收沿用安装回读和圆屏回归，测量后恢复日常使用的版本。

## 12 月 9 日备忘录 A/B 内存实测

两版来自同一源码、有效配置、r8 资源和本机 Wi-Fi 配对。独立复核用 ELF 反汇编确认控件创建时机。A 为 `f1e99f50…`，B 为 `8b7063ab…`。App 分区各余 1,221,840 B。每版在同一 COM4 本体上完成安装回读、5 步菜单／聆听回归和 6 步备忘录往返。阶段日志与显示查询均按 App 和 `boot_id` 关联。两轮无显示错误或未完成送屏块。

| 阶段 | A 开机创建 | B 首次打开创建 |
| --- | ---: | ---: |
| 菜单初始化前的内部空闲 | 209,279 B | 209,279 B |
| 菜单初始化后内部空闲 | 192,731 B | 198,039 B |
| 菜单初始化后最大连续 DMA | 86,016 B | 90,112 B |
| MQTT 连接后内部空闲 | 22,583 B | 27,455 B |
| MQTT 连接后最大连续 DMA | 10,240 B | 13,824 B |
| WakeNet 初始化后内部空闲 | 10,743 B | 9,167 B |
| WakeNet 初始化后最大连续 DMA | 3,456 B | 1,984 B |
| 首次打开前后内部空闲 | 已在开机创建 | 12,631 → 7,255 B |

A 的 `memo-widgets-before/after` 为 201,195 → 195,887 B，最大连续 DMA 为 94,208 → 90,112 B。B 把约 5.2 KiB 控件创建开销移到了第一次进备忘录时，后续重进没有再次创建。这个延后释放了菜单、Wi-Fi 和 MQTT 初始化阶段的空间；本轮没有显示出 WakeNet 之后 DMA 余量的提升。两次启动的 Wi-Fi 和语音分配存在时序差异，单轮 A/B 用于定位，不作为稳定基准。

本机现有语音初始化将 AFE 分配偏向 PSRAM。WakeNet 初始化阶段与内部空闲和最大连续 DMA 明显下降同时发生，适合作为下一轮内存复用与分配归属排查的入口。各 heap 区域的低水位采样可能来自不同时间点，不能用它计算页面的净成本。

回执位于 `tmp/e3c-live-20261209-wifi-sram-boot/` 和 `tmp/e3c-live-20261209-wifi-sram-first-open/`。测量结束后，原 E3B App `6746079d…` 已恢复，App 逐字节回读、NVS、App 外 Flash 和周期身份校验通过，MQTT 重新连接。一次恢复启动在 WakeNet 后记录了 AES 内存分配及 TLS 写入失败，重试恢复启动后未再出现。Windows 串口采集子进程此前因 GBK 无法输出替换字符而中断，Runner 现固定 UTF-8，已有主机回归。

## AFE 配置生命周期审计

ESP-SR 的 `create_from_config` 会把配置复制到 AFE 实例。Mosaico 的语音唤醒示例在创建成功后立即释放配置，当前锁定的 ESP-SR 2.2.2 也包含同样的复制路径。两套 AFE 之前保留了创建阶段的配置对象，现已在打印配置、创建实例后释放，运行期不再占用这部分临时内存。

配置释放检查已接入 `display-menu` 主机专项。后续 `build-x70rq1c3` 在该基线上集中实施音频缓冲复用、Opus 栈迁移和工具页更新优化。开机、首次进页和聆听样本见同版实测。 [音频与工具页优化](firmware-performance-architecture.md#2026-12-12--音频与工具页优化)

## 内存归属与候选边界

```mermaid
flowchart LR
    boot[开机] --> cfg[AFE 配置与索引\n短命对象]
    cfg -->|create_from_config| afe[WakeNet / 对话 AFE\n运行期实例]
    cfg -.释放.-> free[回收临时配置]
    mic[音频输入帧] --> proc[AFE 处理]
    proc --> queues[编码、发送、播放队列]
    queues --> voice[小智语音与语音跟随]
    voice --> face[表情转场与追视]
    face --> psram[PSRAM 双帧缓冲]
    psram --> dma[内部 DMA 短命令与描述符]
```

本轮的候选只回收两份 `afe_config_t` 及其索引数组。声源方向检测在音频输入回调中把原始 PCM 复制到自己的流缓冲，AFE 的 VAD 回调提供语音状态。表情播放器从方向结果更新视线，渲染使用自己的 PSRAM 图层快照。

表情 Agent 的联调基线是 `build-qkp1awh8`。候选 `afe-retarget-uttlxtkj` 只替换 `afe_wake_word.cc` 与 `afe_audio_processor.cc` 两个对象，主程序归档中其余 131 份对象逐字节相同。候选保留以下已联调链路：

| 链路 | 保留内容 |
| --- | --- |
| 小智语音 | `application.cc` 的会话代次、UDP 接收、语音进度收尾与断线恢复 |
| 语音跟随 | `audio_analysis.cc` 的 VAD／声源方向回调与 `SetVoiceGaze` |
| 表情转场 | `studio_layered_runtime.inc`、`studio_layered_face.inc` 的进入、主体、收尾、途中切换和取消 |
| 网络与显示 | `mqtt_protocol.cc` 的会话保护、PSRAM 图层缓冲、LCD 内部 DMA 短写入 |

候选 App 为 4,927,008 B，应用分区余 1,216,992 B。构建、同源重链和主机回归已通过，实机 SRAM 测量待补。

## USB 回执缓冲与 SRAM

N32R16 以 16 kHz 双声道采集。唤醒每帧 1,024 采样点／声道，占 4 KiB，高于默认 `malloc` 的 512 B 内部优先阈值，优先分配到 PSRAM。音频向量复用暂列为减少分配次数的候选。此轮先处理已在链接图中确认的内部 SRAM 常驻对象。

USB 诊断任务独占 2,048 B 回执缓冲，命令处理和异步回执轮询依次写入，随即由日志接口输出。使用现有 `EXT_RAM_BSS_ATTR` 把同一个缓冲放进 PSRAM 的零初始化段。接口、容量和任务所有权照旧。未启用外部 BSS 的配置沿用普通静态存储。

以含小智会话、听声跟随和表情转场的 AFE 联调候选为对照，重编 USB 诊断对象，核对其他对象和配套产物的哈希。候选报告位于 `tmp/agent-development/build-runs/usb-sram-6f3i6wa7/report.json`，App 为 4,927,008 B，分区余 1,216,992 B。主机 88 项圆屏与菜单、15 项日常交互、48 项表情工作台和 34 项 USB／目录回执测试通过。实机用同一台 N32R16 对比待机、首轮聆听和连续切菜单时的内部空闲、最低空闲及最大连续 DMA 块。

本候选尚未刷写。刷写沿用小智基线流程，先核对源码差异、App／分区和保护产物，再指定端口安装，读取启动日志，最后做语音、听声跟随、表情转场、菜单和 USB 回执回归。

## 并行联调与实机对照

以表情联调版 `build-qkp1awh8` 的语音、触控追视和转场为合入依据。小智 MQTT 管理会话，锁定的 UDP 组件派生接收线程，语音进度超时通过现有会话接口发送结束消息。AFE 的 VAD 与声源方向共同驱动聆听时的视线。圆屏触点使用 LVGL 输入，播放器以已呈现的姿态接续新情绪与取消。圆屏场景、备忘录可见状态接口和分阶段内存日志沿用当前主线。

从同一份合入源码构建两个 N32R16 诊断 App。两版共用 AFE 配置释放、配对、r8 资源和分区。对照版的 USB 回执缓冲在内部 SRAM，候选版在 PSRAM。专项核对小智会话、追视、转场、菜单和 USB 回执。真机按开机、待机、首轮聆听和菜单往返采集内部空闲、最低空闲及最大连续 DMA 块，以 App 和开机身份关联数据。回退点为现场已验收 App。

## 2026-12-11 N32R16 USB 回执缓冲 A/B

同一份源码仅改变 USB 诊断回执缓冲的段归属。两版 App 均为 4,927,600 B，分区余 1,216,400 B。主程序 133 个对象中 132 个完全相同，唯一差异是 `studio_usb_diagnostic.cc.obj`。小智 MQTT／UDP 会话、断线处理、AFE、VAD 与声源追视、触控追视、表情播放器、r8 资源和构建配置均保持一致。

| 阶段 | A：缓冲位于内部 SRAM | B：缓冲位于 PSRAM |
| --- | ---: | ---: |
| `.dram0.bss` | 23,256 B | 21,208 B |
| `.ext_ram.bss` | 15,456 B | 17,504 B |
| WakeNet 初始化后内部空闲 | 10,795 B | 8,383 B |
| WakeNet 初始化后最大连续内部 DMA | 3,328 B | 1,280 B |
| 首次聆听状态内部空闲 | 11,771 B | 8,391 B |
| 首次聆听状态最大连续内部 DMA | 3,328 B | 1,856 B |

B 的静态段少占 2,048 B 内部 SRAM。两次启动的运行时采样没有显示出可用 DMA 余量提升，B 在 WakeNet 和首次聆听采样点的连续 DMA 块更小。A 的启动日志出现 517 次 `AFE(FEED) is full` 警告，B 的同一段启动日志没有该警告；两组各一次，尚不能把这项差异归因于缓冲位置。

两版都完成安装回读，App、NVS、应用区外 Flash 和周期启动身份通过。A、B 均通过五步圆屏回归，覆盖打开菜单、木鱼触发、返回主页、进入聆听状态和回到待机。两轮共 124 份状态样本，显示错误和未完成送屏块均为 0。日志确认两版都连接小智 MQTT。USB 自动触控进入聆听状态不等于真人语音回环，本轮没有人工说话确认 ASR、UDP 音频往返和 TTS。

两版测量后均恢复现场验收版 `6746079d…`。恢复时 App 字节、NVS、应用区外 Flash、设备身份与正常启动均通过。COM4 末次只读观察确认设备位于主页待机，显示错误和未完成送屏块均为 0。

证据位于 `tmp/e3c-live-20261210-wifi-sram-merge-a-live/`、`tmp/e3c-live-20261211-wifi-sram-merge-b-live/` 和 `tmp/agent-development/build-runs/sram-merged-ab-wyafzdd4/report.json`。本轮结果表明静态 SRAM 用量下降，但运行时 DMA 余量没有改善，现阶段不作为日常固件变更。

## 12 月 6 日验证

- 150 项主机回归通过，覆盖物理松手优先、USB 会话撤销、设备时钟关联和未完成的送屏块。独立复核提出的触控竞争、时间戳和聆听边界均已修正并复测。
- 本轮在 COM4 的 `0a5ed2eab3c5…` 上完成，App、NVS、范围外 Flash 和启动身份核对通过。同一次开机的四个动作获得 44 份状态。送屏记录中，2,049 个已提交的表情块全部完成，菜单接管时跳过 3 块。
- 本机证据在 `tmp/e3c-live-20261205-wifi-raster/install-result.json` 和上述观测目录。四个报告目录依次为 `display-menu-vhad__si`、`display-menu-g_zja7z3`、`display-menu-yxpec9v4`、`display-menu-4xintehg`。

| 场景 | 内部空闲 | 最大连续内部 DMA 块 |
| --- | ---: | ---: |
| 主页待机 | 18,075–20,739 B | 3,584–5,376 B |
| 木鱼页 | 18,079–20,739 B | 3,712–5,376 B |
| 主页聆听 | 10,623–10,627 B | 2,176 B |

此前测试版 `4bc1d74d…` 同组动作中测到 1,984 B 的最大连续内部 DMA 块。360 × 360 RGB565 完整帧需要 259,200 B。截屏后续单独评估，候选方案是按需在 PSRAM 汇集同一次完整刷新，再分块回传。

## 安装回归记录

- 163 项电脑端回归通过。安装联测覆盖日常版跳过、诊断版提交安装记录后触发、身份不符时中止、失败留证与非零退出。E3c-3a 查询版、E3f-9d.2 和 E3f-9d.3 的历史部署复演缺原 Flash 快照。
- COM4 复用已安装的 `0a5ed2eab3c5…` 运行 `verify-display`，68 份状态绑定同一次开机。送屏日志记录 5,945 个已提交块全部完成，其中返主页后的两个完整待机窗口共 756 块。末次状态是主页待机。本机报告为 `tmp/e3c-live-20261205-wifi-raster/display-regression/run-5o3rtk53/report.json`。
- 独立复核发现首份送屏摘要可能跨越切页，已从第二份待机摘要开始计数，并通过回归与实机复测。
- 2026-12-06 主人确认圆屏画面、木鱼声和小智说话时切菜单均正常。
