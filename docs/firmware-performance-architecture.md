# DeskBot 固件架构与性能开发路线

记录更新至 2026-12-24 · ESP32-S3 N32R16，32 MiB Flash、16 MiB PSRAM，360 × 360 圆屏

主人在书桌前顺手摸一下，桌宠回一个小表情；想聊就三连触。主人开口时，眼睛先望过去，底座接着转向。聊完还能各忙各的，过几天再见，它也许有一件自己发现的事想讲。固件负责身体感知与即时回应，客户端推进聚形域的生活，小智接续交流，工作台把长出来的愿望做成可试装的形态。 [产品愿景](product-vision.md) · [私人书桌上的用户旅程](product-journey-20261116.md)

## 当前基线

| 版本 | 证据和用途 |
| --- | --- |
| **12 月 24 日实时形态诊断版 `build-ef17oq_6`** | COM4 诊断版。安装回读、基础 5 步、工具 16 步、表情派发 12 次均通过。实屏与问答待验。[同版状态](baseline-status.md#12-月-24-日实时形态版) · [实测](#12-月-24-日实时形态实测) |
| **12 月 24 日回环版 `build-ba95yjw7`** | `offline-ci` 含喝水样板。动作源、生成器、编译头、渲染器、情绪映射与装机版一致，单独核对 8 项产物。[回环构建](esp-design/release-offline-20261224.json) |
| **12 月 22 日主页电量诊断版 `build-jb9zw_oc`** | 本轮直接回退点。BQ27220 开机读到 100%。安装回读与 5 步、16 步自动回归通过。[同版状态](baseline-status.md#12-月-22-日主页电量版) · [性能实测](#12-月-22-日主页电量实测) |
| **12 月 20 日任务闭环日常版 `build-7v_17elq`** | 最近已验收装机版。任务 `task-vxziy1y5` 串起专项、构建、归档、身份、安装回读、重连和自动观察。主人确认圆屏与三轮有声问答正常。App 为 3,683,440 B，余 2,460,560 B，直接回退版本为 `build-4fv7az6c`。 [同版状态](baseline-status.md#12-月-20-日任务闭环日常版) |
| **12 月 19 日点屏对话重启修复 `build-io2g5g46`** | 该轮已验收日常版。安装回读、5 步圆屏回归和电脑播音对话通过，主人确认点屏开聊恢复正常。 [同版状态](baseline-status.md#12-月-19-日点屏对话重启修复) |
| **12 月 19 日摸头与眼动候选 `build-jle16e8u`** | 触摸与眼动初版。单触与三连触经主人确认，点屏对话后重启已在修复版处理。构建 0 条警告，App 为 3,689,584 B，分区余 2,454,416 B。安装回读、NVS、App 区外 Flash 与启动身份通过，同次开机通过 5 步基础回归、16 步工具回归与 12 次表情派发。 [同版状态](baseline-status.md#12-月-19-日摸头与眼动候选) |
| **12 月 18 日表情背景写入版 `build-fe_rs469`** | 本次性能对照使用的已验收基线。App 为 3,685,920 B，构建 0 条警告。回读、16 步工具回归、圆屏快切和三轮有声问答复测通过。 [同版状态](baseline-status.md#12-月-18-日表情背景写入版) |
| **12 月 18 日单次／每天闹钟版 `build-hy0nqf7j`** | 已验收的上一实机基线。回读、16 步工具回归和 12 次表情派发通过。主人确认表情快切、语音操作闹钟、单次响铃与自动关闭均正常。App 为 3,685,808 B，App 分区余 2,458,192 B。 [同版状态](baseline-status.md#12-月-18-日单次与每天闹钟候选) |
| **12 月 18 日圆屏工具版 `build-gc1s636_`** | 上一已验收实机基线，保留实时表情与帧期限调度。App 为 3,680,352 B，App 分区余 2,463,648 B。16 步自动回归和同版两轮工具往返通过，主人确认圆屏工具及三轮小智问答正常。 [同版验收与回退](baseline-status.md#12-月-18-日圆屏工具版) |
| **12 月 17 日主线候选 `build-ewxjund0`** | N32R16，启用实时表情、显示诊断和帧期限调度。构建 0 条警告，App 为 3,680,192 B，App 分区余 2,463,808 B。安装回读、设备身份、NVS 与 App 区外 Flash 均通过，启动 ELF 与构建、五步圆屏回归和 12 次表情请求一致。实屏观感与三轮有声问答待确认。 [构建报告](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-ewxjund0/report.json) · [安装回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261217-wifi-mainline-live/install-result.json) · [五步回归](../artifacts/agent-evidence/2026-12-27/e3c-live-20261217-wifi-mainline-live/display-regression/run-dfrha2gi/report.json) · [表情序列](../artifacts/agent-evidence/2026-12-27/e3c-live-20261217-wifi-mainline-live/face-sequence-20261217-193234/result.json) |
| **生成记录复核 `build-jbafai0h`** | 0 条警告，App 与 ELF 和已安装候选逐字节一致。补齐动作 JSON、生成器、编译头文件的摘要及同版证据后复核，未重刷。COM4 只读观察与同版自动证据通过。 [构建报告](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-jbafai0h/report.json) · [同版汇总](../artifacts/agent-evidence/2026-12-27/e3c-live-20261217-wifi-mainline-live/mainline-evidence.json) · [设备观察](../artifacts/agent-evidence/2026-12-27/agent-development/device-observations/display-menu-tdasuqj0/report.json) |
| **N32R16 隔离构建 `build-xvgmrh1f`** | 回环配对，App 为 3,680,288 B，分区余 2,463,712 B，ELF 为 `948eaa06cc9b…`。共 9 条构建警告，ESP-IDF `v5.5.5-dirty`（`b774170f…`）。用于核对当前源码、动作生成和全量编译。 [独立构建记录](agent-development.md#n32r16-独立构建记录) |
| **工具性能对照 `build-85znzbpb` + r8** | 60 行双缓冲、场景 JSON 与 PSRAM 背景预生成。同机 34 步已通过，保留作工具首开、重复进页和聆听中切页的时延与内存对照。 [工具实测](#2026-12-12--工具场景与背景预生成实测) |
| **历史性能对照 `build-3ys6cchx`、`build-yba7n2wy`、`build-zlsjwt5z`** | 分别为按需缓存、全屏绘图缓冲和 60 行条带方案。12 月 12 日预生成版先回到 `build-k7zut_e9`，再按该轮安装计划恢复至 `build-3ys6cchx`。 [历史回退](voice-handoff.md#工具场景与背景预生成) |
| **人工体验对照 `build-xn1rssdl`** | 圆屏工具、计时和三轮小智有声问答已有人工验收，可复用操作方法比较新版。 [人工验收记录](voice-handoff.md#圆屏-21-同版语音验收) |

12 月 17 日候选 ELF 为 `b3cbb82919532d4440f00ce890e1f4d86d5b72cbcc2fc7f156c90479ac190e98`，设备上报 `E3b / 2.0.5`。构建 App 为 3,680,192 B，安装回读包含擦除区尾部，共 3,682,304 B。该轮现场备份为同一 App。后续 `build-jbafai0h` 的 App 与 ELF 哈希一致，并补齐实时动作生成记录。需要再跨一版时，可沿五帧启播安装事务回到 `build-42257ljj`（ELF `0619268a1d83…`）。[同版证据](../artifacts/agent-evidence/2026-12-27/e3c-live-20261217-wifi-mainline-live/mainline-evidence.json) · [跨版本回退计划](../artifacts/agent-evidence/2026-12-27/e3c-live-20261217-wifi-audio-buffer5-live/plan.json)

## 模块与状态归属

主人在书桌上点一下脸就能继续聊，说过的话和共同经历留在同一个体里。设备重连、切页或换壳后，主人仍能认出这个伙伴。固件提供即时、连贯的身体反馈，客户端负责让聚形域的生活持续发生。 [产品愿景](product-vision.md)

```mermaid
flowchart LR
    world[外界见闻与主人分享] --> client[客户端 · 生活、共同记忆与身份]
    client <-->|近况与分享| voice[小智 · 中文交流]
    voice <-->|语音、会话和情绪语义| app[本体 · 交互与设备状态]
    sensors[头顶触摸、屏幕、底座] --> app
    app -->|设备事件与已采用形态| client
    app --> tools[LVGL · 本地工具与通知]
    app --> face[GFX · 表情与聆听反馈]
    tools --> lcd[面板传输和完成回执]
    face --> lcd
    client -->|成长愿望| studio[工作台 · 表情和外壳制作]
    studio -->|配套安装与主人确认| app
```

| 归属 | 对外接口与职责 |
| --- | --- |
| **本体交互与板级服务** | 触摸、睡眠、提醒和底座状态走既有事件入口。底座负责运动与采样，本体用磁场变化提示候选，主人确认后提交形态。驱动负责 LCD、I2S、UART 与各自的完成回执。 |
| **小智会话与音频** | 应用持有会话状态，MQTT／UDP 负责传输，音频任务持有缓冲、解码和播放。会话代次隔离旧包和迟到结束事件，进度看门狗负责无声或超时后的恢复。聆听、说话与情绪作为状态事件供显示订阅。 [语音交接](voice-handoff.md) |
| **圆屏与本地工具** | 页面桥接分配显示权。工具页由 LVGL 渲染，计时、备忘录和木鱼的业务状态留在各自控制器。主页表情从当前姿态接续，支持进入、主体、收尾、途中换情绪和取消。返回主页按当前有效状态完成首帧。 [圆屏布局](display-menu-layout.md) · [实时表情交接](mainline-handoff-20261217.md) |
| **工作台** | 共用设备会话与安装事务。节点呈现语义、素材、镜像、转场和设备实际采用的版本。GIF／EAF 沿现有资源编译发布，实时表情以动作与姿态描述作为构建输入。按产物类型解析预览、配套安装和回退。 [表情制作链路](expression-pipeline.md) |
| **客户端和持续身份** | 客户端保存生活、共同记忆和当前形态，接收事件并按 ID 去重。小智读取近况和写入主人分享。常驻部署就绪后，日常联网交流由设备直接继续，电脑承接制作和调试。 [产品旅程](product-journey-20261116.md) · [联网摸头](body-touch-wifi.md) |

改动先沿现有接口收敛。板型差异由目标配置处理，模块管理自己的状态、临时对象和释放时机。高频追视可以合并到最新值，用户输入、语音和提醒按自身时限处理。耗时的诊断导出交给后台读取，保持实时路径的工作有界。

## Flash、PSRAM 与内部 SRAM

| 区域 | 使用方式 | 每轮核对 |
| --- | --- | --- |
| **Flash** | 保存 App、字体与静态图形。角色包沿用独立资源分区，构建时处理缩放、镜像和去重。渐变保留当前小贴图，等新版设计稿再定表现与资源形式。 | 检查 App、角色资源各自的字节数。N32R16 构建合同要求 App 至少余 1 MiB，资源区 8 MiB、软目标 7 MiB。 [板级配置](../firmware/releases/esp_vocat_n32r16/target.json) |
| **PSRAM** | 延续 LVGL 常规堆、表情合成工作区和支持外部内存的显示缓冲。大对象由实际使用模块持有，容量在创建时确定。优先复用音频帧临时向量或渲染工作区等有实测收益的对象，等消费者与 DMA 完成后再复用。 | 记录实际分配归属、峰值、回退次数与释放时机。观察外存读写与音频、显示并行时的帧时，复用方案需同时降低分配波动。 [LVGL 分配补丁](../protocol/lvgl_psram_heap.py) · [内存归属记录](display-menu-device.md#内存归属与候选边界) |
| **内部 SRAM** | 留给驱动要求的 DMA 描述符、短传输缓冲和有时限的控制路径。按现有 QSPI 驱动的内存能力分配。页面只更新发生变化的控件，隐藏后暂停刷新。 | 在开机、首轮语音、首次进页和循环切页区分当前空闲、低水位和最大连续 DMA 块。结合分配失败及送屏完成情况判断压力。 [LCD 传输补丁](../protocol/lcd_spi_short_dma.py) · [实机内存阶段对照](display-menu-device.md#内存阶段对照) |

渲染、合成和送屏分别计时。保留完整的页面交接首帧，稳态只刷新发生变化的区域。页面首开成本和常驻成本用同一组动作比较，据此决定预先创建、首次创建或离开释放。按子系统合并边界清楚的优化，用同一版本完成构建、安装和回归。出现异常或需要归因时，再用独立改动复测。

工具页的静态背景由共用绘制入口管理。N32R16 使用两块 360 × 60 RGB565 绘图缓冲，合计 86,400 B PSRAM。小背景通过 LVGL Canvas 按原有中心、比例和抗锯齿参数缩放，后续绘制直接引用结果。五种背景最多占 1,296,000 B 像素缓存，闹钟与到时提醒共用同一份。上一版缓存按页面引用计数管理。当前批次将五种背景集中登记，在启动阶段预生成并保留至 LVGL 生命周期结束。可选像素缓存只申请 PSRAM，分配失败或容量已满时使用原有即时缩放。 [共用背景入口](../firmware/body/main/boards/esp_vocat/customer_ui/tool_face.cc)

```mermaid
flowchart LR
    art[Flash 小贴图登记] --> first[启动阶段 · LVGL 缩放]
    first --> cache[PSRAM · 有界背景缓存]
    cache --> draw[按脏区绘制控件与背景]
    draw --> buffers[PSRAM · 60 行双缓冲]
    buffers --> swap[RGB565 字节序转换]
    swap --> lcd[20 MHz QSPI · 完成回调]
    lcd --> report[按请求关联首块与整页时延]
```

本地触摸、音频和到时提醒的时限优先。高频追视和重复状态可以合并到最新值，后台上传和诊断按有界队列处理。队列满、资源读入失败或设备忙时，回执注明实际状态。菜单、对话和底座事件交叠时，优先把当前画面完整交还给该页的显示所有者。

## 2026-12-12 · 音频与工具页优化

| 改动 | 内存和生命周期 |
| --- | --- |
| **Opus 任务栈使用 PSRAM** | N32R16 编解码任务优先使用 26 KiB PSRAM 栈。任务只处理 PCM、数据包和队列通知，Flash 写入由内部栈任务发起。外存分配失败时尝试内部 SRAM。I2S 采集、播放及驱动内部缓冲沿用原有分配。 |
| **音频缓冲复用** | 16 kHz 采集向量跨帧复用。解码线程持有重采样暂存区，播放线程在同步写入结束后交还 PCM，最多保留两个空闲播放任务。解码器由编解码任务独占，重置后按代次丢弃此前正在解码的帧。 |
| **形象工作台子页复用** | 形象、外壳识别和登记档案各在首次打开时创建，后续只切换可见性并更新数据。三个控件树最多各保留一份，走现有 PSRAM 优先的 LVGL 堆。离开识别页后暂停采样刷新。 |
| **闹钟差量更新** | 拖动未改变读数时跳过刷新。时间、选中项、开关和模式变化时只更新对应控件，保持外圈标记及触区的现有算法。 |

`build-x70rq1c3` 的 App 为 3,659,312 B，比布局候选增加 896 B，分区余 2,484,688 B。360 px 场景、r8 资源与派生 UDP／LVGL 源码沿用同一摘要。显示专项 92 项、日常交互 15 项、浏览器 102 项及语音看门狗单测通过。构建记录 3 条第三方 `esp_video` ioctl 宏重定义警告。 [构建报告](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-x70rq1c3/report.json) · [语音与安装记录](voice-handoff.md#音频与工具页优化版)

同一台本体的开机日志确认，Opus 任务使用了 PSRAM 栈。与上一诊断版两次开机的采样对照如下。内部空闲和连续 DMA 块受并发分配影响，记录的是同一阶段的现场余量。 [上一版开机 1](../artifacts/agent-evidence/2026-12-27/e3c-live-20261211-wifi-display-tools2-live/logs/048-eat-boot-capture.log) · [上一版开机 2](../artifacts/agent-evidence/2026-12-27/e3c-live-20261211-wifi-display-tools2-live/logs/052-eat-boot-capture.log) · [本版开机](../artifacts/agent-evidence/2026-12-27/e3c-live-20261212-wifi-perf-live/logs/048-eat-boot-capture.log)

| 阶段 | 内部空闲 B · 上一版 → 本版 | 最大连续内部 DMA 块 B · 上一版 → 本版 |
| --- | ---: | ---: |
| Wi-Fi 启动前 | 84,575–84,587 → 111,207 | 36,864 → 63,488 |
| MQTT 连通 | 40,367–42,983 → 69,415 | 26,624 → 31,744 |
| WakeNet 初始化后 | 17,535–20,539 → 44,923 | 6,912–9,216 → 25,600 |

同版 16 步圆屏自动回归通过，90 份状态样本记录 0 个显示错误和 0 个未完成 LCD 块。两次返主页首帧各完成 129,600 像素、6 个 LCD 块。首次开闹钟、番茄钟到时与进入聆听时，最大连续内部 DMA 块均采到 25,600 B。触摸到首帧的延迟分布、形象工作台子页观感和三轮真人问答留待同版实机验证。 [16 步回归](../artifacts/agent-evidence/2026-12-27/e3c-live-20261212-wifi-perf-live/display-regression/run-owvtu5dq/report.json)

## 从 Mosaico 继续借什么

| Mosaico 的方法 | DeskBot 已有 | 接下来的工作 |
| --- | --- | --- |
| **项目配置与可复用组件** | `dev-modules.v1.json` 已登记实时表情、小智语音、圆屏、备忘录、表情工作台和日常交互。N32R16 目标有独立清单。 | 用备忘录与番茄钟验证实际复用，把两边共用的控件、触区和语义事件留在明确的模块入口。 [Mosaico 项目模板](https://github.com/esp-mosaico/esp-mosaico-utils/blob/main/mosaico-tools/docs/project-template.md) · [组件复用实例](https://github.com/esp-mosaico/mosaico-idea-usb-device) |
| **ESP-GSP 声明场景与电脑预览** | 360 × 360 布局 JSON、生成 C++ 和浏览器预览共用场景定义，部分 USB 触点按相同场景定位。表盘绘制、动态列表和主页表情有各自的运行器。 | 继续补齐常改的控件模板、状态和语义事件，让浏览器验证可操作状态。先用现有预览检验一项真实改动，有像素或回调差异再针对它补共享绘制或原生仿真。 [GSP 预览](https://github.com/esp-mosaico/esp-mosaico-utils/tree/main/mosaico-tools/tools/gsp-sim) · [圆屏布局](display-menu-layout.md) |
| **低噪构建与可检索日志** | 日常、诊断和 CI 回环配置由同一清单读取。任务关联专项、`doctor`、构建与归档核对，记录 App／ELF、源码输入和实际编译的 UDP／LVGL 组件。日常与回环两轮本机构建通过。 | 推送后核对托管 CI，再将安装回读与设备重连接到同一任务。 [Mosaico 构建工具](https://github.com/esp-mosaico/esp-mosaico-utils/blob/main/mosaico-tools/skills/idf-low-noise-build/scripts/idf_low_noise_build.py) · [两轮构建记录](agent-development.md#12-月-20-日构建配置与任务接续) |
| **ESP-Iris 设备会话与反馈** | 已有 USB 身份、状态、固定触控、内存、送屏诊断和带回读的安装事务。 | 复用工作台的串口所有者，按设备、开机、请求编号关联动作和完成回执。先用结构化状态定位，再沿失败动作展开日志。实屏回传排在后面。 [ESP-Iris](https://github.com/esp-mosaico/esp-mosaico-utils/tree/main/ESP-Iris) · [设备会话](https://github.com/esp-mosaico/esp-mosaico-utils/blob/main/mosaico-tools/docs/device-operations.md) · [圆屏观测](display-menu-device.md) |

DeskBot 沿用 ESP32-S3、ESP-IDF 5.5.5、LVGL 与 GFX。Mosaico 的 480 × 480 ESP32-S31 硬件和板级配置是各自的构建目标。开发入口、场景数据、诊断与证据契约可以独立复用这种工作方式。 [Mosaico 硬件文档](https://docs.espressif.com/projects/esp-dev-kits/zh_CN/latest/esp32s31/esp-mosaico/index.html) · [DeskBot 板级目标](../firmware/releases/esp_vocat_n32r16/target.json)

```mermaid
flowchart LR
    change[选模块与验收场景] --> manifest[源码、接口、配置和专项入口]
    manifest --> preview[共享场景预览和主机测试]
    preview --> build[工具链预检与候选构建]
    build -->|失败| diag[首个可定位错误和日志检索]
    diag --> change
    build -->|成功| install[设备身份、回退计划与安装回读]
    install --> device[USB 场景回归、时延和内存]
    install --> human[实屏、触摸和三轮有声问答]
    device --> record[同一候选的交付记录]
    human --> record
```

### Agent 标准化接续

相关模块可围绕同一目标一起改动，因果诊断与性能实验隔离变量。任务编号用于归档与交接，电脑端支持 `check --batch` 连续执行。设备安装核对写入范围、回读和同版现场结果。 [执行约定](../ESPDesign.md#协作与执行) · [环境体检](agent-environment-review.md)

`ESPDesign.md`、模块登记和构建配置共同约束开发入口，可视化指南读取相同源头。备忘录任务已验证跨进程接续，本轮实时表情与小智任务又完成实际构建和归档核对。

```mermaid
flowchart LR
    A[模块与场景] --> contract[查询对象契约与共用位置]
    contract --> B[同一任务编号]
    B --> C[专项与浏览器]
    C --> D[声明的构建配置]
    D --> E[预检、编译与归档核对]
    E --> F[安装、重连、回执与人工验收]
    F --> G[共享控件与固定场景性能比较]
```

任务安装闭环已由 `task-vxziy1y5` 完成同版实机验收。共享按钮已覆盖备忘录、番茄钟、闹钟、到时页和形象工作台，当前候选的人工观察随任务补齐。场景契约支持按对象读取求值后的触区、状态和事件，并列出共享组件的使用位置。跨模块回放覆盖单触、三连触开聊和侧向转头，沿同次触发查询日志、源码与首个待查步骤。指南读取相同结果，CI 配置导出契约。下一轮用固定场景比较语音、送屏和内存，区分页面首开与重复访问。 [事件回放](../artifacts/esp-design/index.html#interaction-trace) · [契约查询](../artifacts/esp-design/index.html#scene-contract) · [标准化顺序](agent-standardization-roadmap.md#接下来的开发顺序)

## 性能预算

同一台桌宠，照同一套顺序走过木鱼、备忘录、闹钟和番茄钟。小智开始聆听后再走一遍菜单，最后等提醒出现，点停止。每一步都能回到触发它的那份串口记录。 [ESPDesign 实测](../artifacts/esp-design/index.html#performance) · [预算参数](../contracts/performance-budget.v1.json) · [判定代码](../scripts/performance_budget.py)

```mermaid
flowchart LR
    A[基线与候选各一次开机] --> B[核对设备、端口、ELF、开机与步骤]
    B --> C[固定 16 步]
    B --> D[各自额外采集三轮问答]
    C --> E[首块与整屏 / 内存最低值 / 送屏完整性]
    D --> F[首写 / 间隔 / 解码 / 缺帧]
    E --> G[预算结果与首个待查位置]
    F --> G
    G --> H[按动作合并超限、关注与待采项]
    H --> I[独立问答或按基线状态重走一段]
    I --> J[ESPDesign 回看条件与前后读数]
```

首版参考同一台 N32R16 在 12 月 18–19 日五轮工具实测。基线来自闹钟模式、备忘录布局、两轮表情背景优化和眼动版。每次开机只有一组固定动作，单次时延用于定位。下表是工程复测尺度，持续积累实测后再调整。

| 观察项 | 历史实测 | 首版预算 |
| --- | --- | --- |
| 每轮最慢首块 / 整屏 | 69.9–101.8 / 157.8–173.3 ms | 120 / 200 ms |
| 活动送屏间隔，取最高窗口 P95 | 待机 70–80 ms | 待机、聆听、说话分别看 100 ms |
| 当前内部空闲 / 开机以来最低 | 最小 26,779 / 13,676 B | 至少 20 / 12 KiB |
| 最大连续内部 DMA 块 / 外部空闲 | 最小 4,352 / 13,364,916 B | 至少 4 KiB / 12 MiB |
| 回复首写 / 收包间隔 / 写入间隔 | 表情背景版三段最慢 2,905 / 184 / 3 ms | 3,500 / 350 / 120 ms |

固定步骤每步都要有内存采样。问答期间按设备报告的说话状态单列内存最低采样，内部低水位从本次开机累计。附加问答取最差一段，覆盖每段确实写出、解码、拒收、缺帧、补帧与有输入时播放队列见底。自动提醒独立于问答。首写包含网络等待，收包、首写超时及缺帧、补帧列为关注。显示错误、未完成送屏块、播放断流和解码错误等逐项检查。两版同场景耗时上升超过 25% 且超过 20 ms（音频 100 ms），或内存余量下降超过 25%，提示复测。绝对超限优先，随后是关注和待采集。仅有一次采样的动作显示 n=1。三轮字幕、声音首尾和续听另记现场反馈。

[闹钟模式](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-alarm-mode-live/display-regression/run-zpcreowu/report.json) · [备忘录](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-memo-layout-live/display-regression/run-zzyx58y3/report.json) · [背景优化](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-raster-opt-live/display-regression/run-8xejucpe/report.json) · [背景写入](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-raster-store-live/display-regression/run-xvunh4st/report.json) · [同次开机三轮](../artifacts/agent-evidence/2026-12-27/agent-development/device-observations/display-menu-vxzc1zqt/report.json) · [眼动版](../artifacts/agent-evidence/2026-12-27/e3c-live-20261219-wifi-touch-gaze-live/display-regression/run-l18o448o/report.json)

### 按动作复测

同一个「回主页」，小智在听和正在回答时，屏幕和声音承担的工作不同。[复测清单](../artifacts/esp-design/index.html#retest)按动作保留两侧原值，核对操作、起始状态、控件创建情况和计时起点。条件一致且样本齐全时才计算差值。

| 采集 | 计入的指标 | 保留的证据 |
| --- | --- | --- |
| 固定 16 步 | 工具内存、显示完整性、首次创建与各页时延 | 原始步骤、控件创建前后记录、首块和整屏 |
| 独立问答 | 说话时内存、各状态送屏窗口、回复音频 | 同次开机逐段累计，标出最差样本来源 |
| 回主页 4 步、停止提醒 3 步 | 各自目标动作的首块和整屏 | 重用已创建的控件。记录触发状态、画面完成和回待机，保留原路线读数 |

检查点核对同一设备、端口、安装计划、App 和开机编号。复测成功后，`page_steps` 同时保留原始与新读数。基线差值和本版前后差值各自判定，累计或沿用的样本标出原因。工具路线里的播报归在对应动作。切换基线、重跑完整路线或重启时重新核对适用范围。[执行入口](../DEVELOPMENT.md#按动作复测) · [动作分组](../scripts/performance_retest.py)

### 12 月 24 日实时形态实测

[诊断版](esp-design/release-candidate-20261224.json)沿用上一版 19 段动作和 10 个别名，更新实时播放器。App 增加 80 B。以下读数来自同次开机的[16 步工具回归](esp-design/performance-20261224.json)，按状态和统计窗口对照。

| 观察项 | 读数 | 采样口径 |
| --- | --- | --- |
| 内部 SRAM | 18,292 B | 启动至采样时的最低空闲量 |
| 连续 DMA | 6,912 B | 各采样点最大连续内部 DMA 块的最小值 |
| PSRAM | 13,367,104 B | 工具路线中观察到的最低空闲量 |
| 待机送屏间隔 | 65.0 ms | 13 个窗口、1,285 个动态间隔，各窗口 P95 中的最大值。最长单次间隔 100.715 ms。 |

[48 项预算](../artifacts/esp-design/index.html#performance)中 29 项通过。待采 19 项包括 9 项音频、4 项说话时内存、2 项表情送屏，以及回主页和停止提醒的首块、整屏时延各 2 项。[按动作复测](../DEVELOPMENT.md#按动作复测)会沿本次开机补齐缺口。

### 12 月 25 日同版复测

设备重启后未刷写固件，沿同一任务和 App ELF 接续采样。COM4 的新开机号为 `boot-d2f72752016ebc87e6abd62808d46e9f`。基础 5 步通过。工具报告的 16 项来自同次开机的两份记录，前 15 项来自一轮在最后一步中断的工具路线，最后一项由后续观察确认设备已回到待机。组合报告列出两份来源和摘要，16 项均无显示错误和未完成送屏块，记录口径为同开机分段覆盖。[组合报告](../artifacts/agent-evidence/2026-12-27/e3c-live-20261224-wifi-rxni81y--live/display-regression/run-resume-tools-15c6e1bb/report.json) · [12 次表情回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261224-wifi-rxni81y--live/face-sequence-20261225-150014/result.json)

第二轮 180 秒观察采到 4 段回复音频。首段写入 1,039–1,923 ms，最大收包间隔 277 ms、播放写入间隔 2 ms，解码错误、拒收帧和空播放队列均为 0。两段各记录 2 次缺帧，并由补帧覆盖。说话状态 SRAM 空闲最低 25,395 B，内部低水位 13,676 B，最大连续 DMA 4,096 B，PSRAM 空闲最低 13,364,708 B。聆听与说话的送屏间隔窗口 P95 上限分别为 55 ms 与 70 ms，均在 100 ms 预算内。[语音观察](../artifacts/agent-evidence/2026-12-27/agent-development/task-runs/task-rxni81y_/verify-voice-8mjyltm9/report.json) · [当前同版对照](esp-design/performance-20261224.json)

用户确认三轮字幕、声音与续听正常，表情完整流畅。48 项预算现为 45 项通过、3 项提示复查、无待采项。提示为木鱼整屏 110.356 ms（基线 86.788 ms），以及缺帧和补帧各 2 次。原始工具路线中的提醒停止在聆听状态，与基线说话状态不匹配。随后接入同次开机已通过的说话态焦点报告，首块 33.506 ms、整屏 67.722 ms，停止提醒两项现均通过。[说话态焦点报告](../artifacts/agent-evidence/2026-12-27/e3c-live-20261224-wifi-rxni81y--live/display-regression/run-0rzrqmzf/report.json) · [安装与现场状态](baseline-status.md#12-月-25-日同版性能复测) · [ESPDesign 性能面板](../artifacts/esp-design/index.html#performance)

### 同版重复测量入口

同一个 App 的完整回归和独立动作观测现在可以合并成一份同版分布报告。工具按动作、起始应用状态、控件是否首次创建和触发来源分组，逐项列出样本数、P50、P95、最大值及原始报告。设备、串口和 App ELF 必须一致。完全相同的观测文件按 SHA-256 去重，中断路线中的单项记录只有通过动作、身份和送屏完整性检查后才加入分布。

12 月 24 日实时形态版的木鱼打开动作已有 5 个独立样本，来自同一 App ELF 的两次开机。首块送屏 P50 为 14.855 ms、P95 为 31.874 ms、最大 31.874 ms。整屏完成 P50 为 84.121 ms、P95 和最大值为 110.356 ms。5 次读数分别为 84.121、100.196、79.653、110.356 和 78.896 ms，其中一条完全相同的回执只计一次。高值由整屏交接的阶段时延共同构成，尚不足以判定为稳定回归，后续继续积累重复样本。

[同版重复报告](esp-design/performance-repeat-20261224.json) · [性能复跑命令](agent-development.md#圆屏性能汇总) · [ESPDesign 同版重复视图](../artifacts/esp-design/index.html#performance)

### 单次交互与在线回执

第二阶段继续把性能数据旁边的单次交互补成可追溯证据。三连触的固件日志带有设备、开机、App ELF 与触发时刻。电脑端 USB 观察队列的 outbox 导出同样包含这四项、稳定事件编号、队列状态和回执摘要。只有四项完全一致，回放才把事件连到同一次手势；随后检查回执是否指向相同事件编号。固件直连 HTTPS 的重试队列属于另一条路径，单独按在线接收测试核验。

`python scripts/sync-head-touch.py --folder <同步目录> --export <outbox.json>` 以只读方式导出。接着运行 `python scripts/dev-module.py daily-interaction trace --scenario touch-chat --log <本体日志> --app <App ELF SHA-256> --outbox <outbox.json> --output <回放报告>`。报告把触摸、表情、小智唤醒、聆听、本机队列和在线回执按状态所有者展开。缺队列事件会留作待采，身份或时刻不匹配会标为待核对。

联网回执通过客户端真实 TLS 接收测试核验。掉回执、重开服务后重试仍使用原事件编号，归档只保留一条。电脑端 outbox 也通过环回 HTTP 联测验证请求体原样重发、有效回执匹配及完成后不再发送。本机队列在短暂断线时继续保存与退避重试，超过有效期则进入 expired。联机是摸头存档的工作条件，断网期间保留待送状态，不建立平行的离线存档流程。电脑端联测通过；本轮没有新做真机在线采样。USB 观察器仍固定绑定已测旧版 App `234334de…`，当前安装 App `d36e1b91…` 尚未纳入其设备配对，因而当前固件的同事件实机联测仍待更新配对并采样。

### 12 月 22 日主页电量实测

在同一台 N32R16 上，拿 12 月 18 日表情背景版和 12 月 22 日主页电量版走过相同的 16 步。[ESPDesign 交互对照](../artifacts/esp-design/index.html#performance)可以切换首块和整屏，展开任一指标查看阈值、样本数与采样位置。

| 观察项 | 主页电量版 | 采样位置 |
| --- | --- | --- |
| 最慢首块 | 86.444 ms | 点按木鱼 |
| 最慢整屏 | 156.953 ms | 首次进入番茄钟 |
| 待机表情活动送屏间隔 | 80 ms | 12 个窗口中最高 P95 |
| 内部 SRAM 空闲 / 启动以来低水位 | 26,059 / 17,260 B | 固定路线的最低值 |
| 最大连续 DMA 块 / PSRAM 空闲 | 8,192 / 13,366,852 B | 固定路线的最低值 |
| 回主页、停止提醒 | 每次 129,600 像素，6 块送完 | 显示错误与未完成送屏块均为 0 |

48 项预算中 29 项通过，已采项目没有超限或警告。19 项待采分两组。

- 说话时内存 4 项、聆听和说话时表情送屏 2 项、问答音频 9 项。待同次开机采集三轮问答，再核对各项样本数。
- 对话中回主页、停止提醒各有首块与整屏 2 项。两次触发在基线发生于说话时，在本版发生于聆听时。复测时对齐状态、触发方式和控件创建情况。

[本版 16 步](../artifacts/agent-evidence/2026-12-27/e3c-live-20261222-wifi-mbrn0j5r-live/display-regression/run-p_fi_4ai/report.json) · [性能汇总](../artifacts/agent-evidence/2026-12-27/e3c-live-20261222-wifi-mbrn0j5r-live/display-regression/run-p_fi_4ai/performance-summary.json) · [原始对照](../artifacts/agent-evidence/2026-12-27/e3c-live-20261222-wifi-mbrn0j5r-live/display-regression/run-p_fi_4ai/performance-comparison.json) · [随指南提供的实测数据](esp-design/performance-20261222.json)

## 后续开发管线

装机后的验证从[同一任务](../DEVELOPMENT.md#装机后接着验证)继续。安装事务保留回读和回退点，开机编号关联基础检查、工具回归与问答。复测工具时先保存待测状态，成功后按同次开机的样本重算预算。实屏和听感由现场反馈补齐。[查看两种接续情境](../artifacts/esp-design/index.html#verification)

面向 Agent 的工程建设沿[八步路线](agent-standardization-roadmap.md#接下来的开发顺序)推进。下表按桌边体验安排设备、客户端与外壳的联合验证。每项体验都可以从[能力地图](../artifacts/esp-design/index.html#capabilities)找到可复用的实现与待补接口。

COM4 装机记录为[实时形态版 `build-ef17oq_6`](baseline-status.md#12-月-24-日实时形态版)，直接回退点为 `build-jb9zw_oc`。最近完成画面与三轮语音验收的是 [`build-7v_17elq`](baseline-status.md#12-月-20-日任务闭环日常版)。点屏开聊、单触和三连触的历史验收沿既有记录查询。传感器实验沿两份独立诊断构建推进。

IMU 与 Wi-Fi CSI 分别使用诊断固件，通过 USB 触发 18 秒采样，记录设备身份、开机身份、内存和圆屏状态。BMI270 两轮静置的实际记录速率为 43.61 Hz。CSI 的三种摆位共 20 轮完整记录已接入离线回放，约两米摆位的两次穿行命中，普通桌面的六轮动作仍漏报。显示 DMA 启动双槽候选随后完成同次开机 12 轮资源共存采样，共 2,123 帧，显示错误、队列丢帧和未完成送屏块均为 0。动作判读继续沿独立校准和现场标注推进。 [实验结果与回放](sensor-lab.md#csi-离线回放) · [DMA 候选实测](sensor-lab.md#12-月-21-日连续采样)

| 阶段 | 交付 | 用户能感到的变化与验收 |
| --- | --- | --- |
| **1 · 摸头与面对面开聊** | 接入待机单触随机短表情、1.5 秒内三连触开聊，以及声源眼动和底座转向。主人确认单触、三连触和点屏开聊正常。 | `build-io2g5g46` 同次开机完成五轮电脑播音对话。侧向眼动与底座实际起转的先后仍待测量。 |
| **2 · 把聚形域的真实近况带回桌边** | 客户端选取一段由外界见闻引发、由角色自己选择并已产生结果的实际经历。电脑端先核对记录的来源、选择、结果与当前进展，再用原小智近况工具联测桌宠语音。 | 主人聊起近况时，它能讲出自己的发现、为什么这样选，以及后来怎样。隔天追问同一件事，它能接上已发生的进展或仍在等待的事。观察在私人书桌上是否有人愿意主动追问。 [产品愿景](product-vision.md) · [小智近况接入](xiaozhi-cloud-life-bridge.md) |
| **3 · 日常使用脱离制作电脑** | 沿现有客户端部署方式验证生活服务常驻、存档延续和设备连接。用同一个体贯通两天的记录和桌边回访。 | 制作电脑关机后，桌宠联网仍能继续日常交流。回来时能聊到新的经历，也能接上上次关心的事。 [日常陪伴集成](daily-companion-integration.md) |
| **4 · 愿望做成真实外壳** | 壳体小样可先验证装配和磁场采样。真实愿望就绪后，沿工作台预览、参数化制作、试装、主人确认和角色采用走通一轮。复用中英工作台及安装回退，分别用一次 GIF／EAF 替换和一次实时动作改动验证产物链路。 | 已知壳、未知壳、取下、重复装配和周边磁性物品干扰都有可理解的提示。磁场用于发现换壳和提示候选，主人确认后生效，同一个体带着原有记忆和关系继续生活。 [成长与实体化](product-experience-20261116.md) · [A/B 模拟采样](shell-field-calibration-20261117.md) · [表情制作链路](expression-pipeline.md) |

断网恢复、客户端重连、冷启动和睡眠唤醒纳入日常候选回归。核对本地表情和工具可用、恢复后能开聊、闹钟和备忘录保留，以及有效期内的三连触补传只存一次。 [联网摸头](body-touch-wifi.md)

磁吸滑块沿用现有用法，磁场识别的后续开发集中在外壳。实物小样和客户端生活可以并行推进，等实际愿望和试装件都就绪，再验收整套形态采用。

```mermaid
flowchart LR
    touch["1 · 摸头与开聊"] --> life["2 · 近况与后续"]
    client["客户端 · 外界见闻、选择和经历"] --> life
    life --> daily["3 · 日常服务常驻"]
    daily --> shell["4 · 真实愿望与换壳"]
    fit["实物小样 · 装配与磁场"] --> shell
    imu["IMU 可行性"] --> imucheck["独立实机验证"]
    csi["CSI 可行性"] --> csicheck["独立实机验证"]
```

### 后续体验扩展

| 方向 | 用户体验 | 开发与验收 |
| --- | --- | --- |
| **桌宠近场相认** | 两台桌宠并排放稳，各自抬眼或做一次短表情。 | 在现有 ESP-NOW 双机试装基础上，补测并排、同屋远处、隔墙及对话时的表现。现场确认招呼表情，按真实摆位校准触发门槛和重复招呼间隔，再决定日常开启方式。 [相认实验](sensor-lab.md#近场相认) |
| **米家书桌场景** | 说「把书桌灯打开」，小智根据灯的实际状态确认结果。 | 按手头设备型号核对 Home Assistant 接入，复用客户端的小智 MCP 桥接，开放用户选定设备的查询和开关。先验一盏灯的开关、状态回读和离线反馈，再验证桥接在常开设备上运行。 [小智桥接](xiaozhi-cloud-life-bridge.md) |

### 第一批 · 摸头与开聊实现

| 当前场景 | 当前实现 | 验收状态 |
| --- | --- | --- |
| 主页待机，摸一次或连摸两次 | 首次有效轻触从当前角色可用的短表演中随机选一项并在本地播放。第二触不会再触发第二个回应。 | 主机回放确认睡眠、叠层占屏、菜单及对话期间不会启动摸头表演。实机需观察反馈时机、短按与长按边界。 |
| 1.5 秒内三次轻触 | 第三触使用现有唤醒入口开启小智对话，并通过现有联网事件记录。 | 主机测试覆盖两触不唤醒、边界窗口和一组三触只唤醒一次。实机需确认连续触摸的手感与语音首轮接续。 [触摸与存档链路](body-touch-wifi.md) |
| 主人在对话中从左侧或右侧说话 | 双麦方向连续稳定后送给实时表情，LCD 完成对应眼动首帧后再调用原底座转向。等待眼动最多 250 ms，计时器不可用时立即执行原转向。 | 点屏对话已通过复测。左右声道回放未触发侧向转头，眼动完成与底座实际起转的时间仍待实测。 [现有声源与转向入口](../firmware/body/main/boards/esp_vocat/audio_analysis.cc) |

### IMU 与 CSI 分别验证

两项使用互不叠加的诊断构建。IMU 走已初始化的共享 I²C0 并按芯片 ID 确认 BMI270；CSI 仅在第二个候选的应用配置中打开 CSI，并限制采样时长和事件频率。目标均为读取信号与资源变化，采样记录绑定 App 和启动身份。诊断工具要求主页待机才开始，完成后需复查圆屏与小智日常链路。

| 实验 | 先研究什么 | 独立实机怎么判断 |
| --- | --- | --- |
| **IMU** | 主板文档列出 BMI270 和 GPIO21 中断。主候选保留共享总线与直接芯片 ID 读取，记录三轴加速度、角速度和实际采样间隔。 | 独立采样静置、拿起、轻倾、放回、头部轻触、桌面敲击、底座转动和语音。比较每种条件的信号幅度、时延与静置噪声。 [实验方法](sensor-lab.md) · [乐鑫硬件指南](https://docs.espressif.com/projects/esp-dev-kits/zh_CN/latest/esp32s3/esp-vocat/user_guide_v1.2.html) |
| **Wi-Fi CSI** | ESP32-S3 以 10 Hz Ping 产生下行 CSI，采样任务使用 PSRAM 栈，八个子载波功率进入有界缓存。显示在启动时预留两个 2 KiB DMA 槽，12 轮共存采样与前后圆屏自动回归通过。离线回放使用三种摆位的 3,525 帧和独立静置校准轮。 | 补长待机与语音并行采样，观察 DMA 余量和长帧；增加长静置、就坐和换摆位动作，再对照更多子载波、增益处理与采样率。现场判读稳定后，试做活动时短暂抬眼。 [回放与接续](sensor-lab.md#csi-接续管线) |

依次做静置基线与每种单一条件的 18 秒采样，同一条件重复三次后再比较。两个数据源先分别分析。实际信号区分度、环境稳定性及并发代价明确后，再选择值得继续验证的互动动作。

### 用第一批交互检验 Agent 开发闭环

1. **从模块找到改动范围。** `daily-interaction` 已登记声源跟踪、眼动滤波、LCD 完成回执、C61 接收与电脑端工具。页面布局和触区沿用共享场景 JSON。 [模块入口](agent-development.md#模块)
2. **先回归，再构建候选。** `daily-interaction check` 复用生产滤波、LCD 分块回执及固定日志，检查失效样本的诊断结果。改动固件时沿 `doctor → build → inspect` 核对实际编译文件、生成输入和 App ELF。 [低噪构建](agent-development.md#构建)
3. **从同版设备取得证据。** `daily-interaction observe` 核对 App ELF、设备和开机 ID，保存原始串口与单轮报告。已验证只读采集和历史回放。下一次左右各用一个实体声源，核对眼动与底座实际起转的顺序。 [声源联动流程](voice-gaze-turn.md) · [同版证据](agent-development.md#同版证据汇总)

把性能纳入每批实际交互。用相同动作和语音状态对照首帧、活动送屏间隔、解码、内部 SRAM 低水位和连续 DMA 余量。32 位背景写入的小幅收益已在两轮实机平均间隔中出现。再次遇到长帧时，沿帧号和块号拆查面板命令、SPI 排队和像素提交。 [表情背景写入实测](#12-月-18-日表情背景写入实测) · [交互时延与同版验收](#交互时延与同版验收)

### 12 月 18 日圆屏性能基线

`build-gc1s636_` 的 16 步工具回归中，备忘录、闹钟和番茄钟首次进入后的整页送屏分别用时 116.2、160.3 和 169.6 ms，均从触摸释放算起。内部 SRAM 低水位为 18,292 B，观测到的最大连续内部 DMA 块最小值为 8,704 B。两段设备回复记录均为 0 次解码错误、0 次播放队列见底。 [性能汇总](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-memo-layout-live/display-regression/run-zzyx58y3/performance-summary.json) · [复现命令](agent-development.md#圆屏性能汇总)

番茄钟在后台计时时，主页待机表情记录到 4 次至少 80 ms 的动态送屏间隔，最大 85.0 ms。4 个逐帧样本中，姿态就绪到开始绘制为 7.8–45.3 ms，绘制开始到末块完成为 18.7–39.2 ms。该轮采样中，聆听与说话的最大动态送屏间隔分别为 79.1 和 72.2 ms。[计时采样](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-memo-layout-live/display-regression/run-zzyx58y3/timer-test/report.json)

### 同版性能复测

`build-gc1s636_` 在 COM4 本体的开机 `boot-cbb8d806a03ed02dc3d653c713c6f406` 完成待机、两轮工具往返、12 次表情请求和真人对话采样。固件 ELF 与安装回读对应，复测在另一次开机取得。两轮工具共完成 16 次整屏送屏并回到主页，待机、工具、表情和语音采样的显示错误及未完成块均为 0。[同版证据汇总](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-memo-layout-live/same-firmware-performance-retest.json)

| 动作 | 第 1 轮首块／整页 | 第 2 轮首块／整页 |
| --- | ---: | ---: |
| 打开木鱼 | 13.7／87.6 ms | 14.1／79.9 ms |
| 进入备忘录 | 72.3／131.7 ms | 14.7／74.6 ms |
| 进入闹钟 | 16.4／96.0 ms | 33.1／114.6 ms |
| 进入番茄钟 | 33.6／114.1 ms | 34.3／114.2 ms |
| 返回主页 | 35.3／58.7 ms | 19.5／55.3 ms |

复测从已运行的设备开始。备忘录首次创建在约 30 ms 的日志区间内，增加 9,764 B PSRAM 用量，创建前后内部 SRAM 与最大连续 DMA 块读数一致。备忘录触摸释放到页面就绪由 62.2 ms 降至 5.2 ms。闹钟和番茄钟两轮均未记录新建控件。两轮工具和语音合计观测到的内部低水位为 18,292 B，连续 DMA 块最小为 10,752 B，最低 PSRAM 空闲为 13,415,644 B。[两轮工具](../artifacts/agent-evidence/2026-12-27/agent-development/device-observations/tool-revisit-y6wxddug/report.json) · [语音并发](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-memo-layout-live/voice-performance-20261218/report.json)

| 长帧 | 动态送屏间隔 | 上帧完成到姿态可用 | 姿态可用到开始绘制 | 开始绘制到末块完成 |
| --- | ---: | ---: | ---: | ---: |
| 表情序列 · 转场 `73096` | 91.6 ms | 17.2 ms | 21.1 ms | 53.3 ms |
| 表情序列 · 待机 `74018` | 90.0 ms | 53.5 ms | 2.0 ms | 34.6 ms |
| 开聊复测 · 聆听 `77542` | 80.3 ms | 42.0 ms | 13.8 ms | 24.5 ms |
| 开聊复测 · 说话 `77734` | 96.7 ms | 13.3 ms | 28.6 ms | 54.8 ms |

最长说话帧完成 10 块，其中 GFX 开始渲染到首次绘制表情用了 21.5 ms。下一版先沿这帧核对转场和说话的失效区域、条带数量与首次表情绘制前的工作，用固定序列 A/B 验证缩小刷新区域后的收益。待机长帧另查上帧完成到光栅任务开始的空档与光栅耗时。P95 沿用各固件窗口的统计，按场景保留窗口样本数和最大值。[逐帧数据](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-memo-layout-live/same-firmware-performance-retest.json) · [语音验收](voice-handoff.md#12-月-18-日圆屏工具版)

### 12 月 18 日闹钟版表情复测

`build-hy0nqf7j` 按 RGB565 判断底色是否需要整屏更新。底色量化后相同时，重绘范围保留双眼及混色边缘，局部重绘与全帧绘制的像素比对通过。两版在同一台本体、各自开机上执行相同的 12 次动作并核对设备回执。每版各有 8 个转场统计窗口，显示块全部送达。 [逐帧与窗口对照](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-alarm-mode-live/face-performance-comparison.json)

| 转场指标 | `build-gc1s636_` | `build-hy0nqf7j` |
| --- | ---: | ---: |
| 平均每帧已送像素 | 113,416 | 107,627 |
| 平均每帧已送块数 | 5.65 | 5.51 |
| 活动送屏间隔均值 | 52.8 ms（73 个间隔） | 58.8 ms（66 个间隔） |
| 单窗口最高 P95 | 91.6 ms | 88.5 ms |

主人确认开心、惊讶、思考及快速切换的实屏画面完整、切换流畅。这两次采样的送屏量下降，平均间隔增加。新版最长转场间隔为 88.5 ms，后台栅格耗时 52.4 ms，从开始绘制到末块完成耗时 58.4 ms，两段工作可以重叠。接续对照完整换色时的六块送屏与后台绘制，再用同组动作和实际对话复测。 [候选版帧日志](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-alarm-mode-live/face-sequence-20261218-185742/console.log) · [同版内存与语音采样](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-alarm-mode-live/display-regression/run-zpcreowu/performance-summary.json)

### 12 月 18 日整屏换色填充试验

`build-c5bg3xiu` 将连续的纯色背景区域按两个 RGB565 像素一组填充。29 种表情的像素回归通过。三轮电脑对照中，每轮有 2,508 个整屏换色样本，平均绘制耗时由 409–421 μs 降到 301–314 μs。ESP32-S3 的 `-Os` 构建在循环里仍为每组像素调用一次 4 B 的 `memcpy`，目标端的执行成本需要看实机数据。 [主机对照](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-alarm-mode-live/raster-optimization/host-comparison.json) · [目标端反汇编](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-alarm-mode-live/raster-optimization/esp32s3-fill-disassembly.txt)

| 同一 12 次表情序列 | 转场后台栅格均值 | 活动送屏间隔均值 | 最长活动送屏间隔 |
| --- | ---: | ---: | ---: |
| 闹钟版 | 29.1 ms | 58.8 ms（66 个间隔） | 88.5 ms |
| 填充试验第 1 轮 | 32.8 ms | 60.3 ms（67 个间隔） | 106.1 ms |
| 填充试验第 2 轮 | 34.2 ms | 58.4 ms（68 个间隔） | 100.0 ms |
| 恢复闹钟版 | 28.4 ms | 58.6 ms（71 个间隔） | 153.3 ms |

试验版构建 0 条警告，App 为 3,685,920 B。安装回读、16 步工具回归和两轮表情自动派发均通过。真机帧间隔未见稳定收益，实验补丁已移出当前源码，设备恢复已验收的闹钟版。恢复后第 13921 帧的后台栅格为 25.5 ms，六块画面的累计提交为 135.3 ms，提交后的完成通知等待为 4.6 ms。下一轮细分面板提交路径，并用固定序列测量长帧是否复现。 [构建报告](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-c5bg3xiu/report.json) · [同版自动证据](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-raster-opt-live/mainline-evidence.json) · [四轮对照](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-raster-opt-live/face-performance-comparison.json) · [设备恢复](baseline-status.md#12-月-18-日单次与每天闹钟候选)

### 12 月 18 日表情背景写入实测

第一次试验的目标汇编在每两个像素之间调用一次 `memcpy`。`build-fe_rs469` 在对齐时直接写入一对 RGB565 像素，两端的单像素用 16 位写入。目标 ELF 中的循环为 `s32i.n` 存储。覆盖 29 种语义的像素回归通过，包括不对齐的奇数宽度、行间填充和两种字节序。 [目标汇编](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-raster-store-live/esp32s3-fill-disassembly.txt) · [渲染回归](../artifacts/agent-evidence/2026-12-27/agent-development/module-checks/realtime-face-emt96zug/report.json)

| 同一 12 次表情序列 | 转场栅格均值 | 活动送屏间隔均值 | 单窗口最高 P95 |
| --- | ---: | ---: | ---: |
| 闹钟版第 1 轮 | 29.1 ms | 58.8 ms（66） | 88.5 ms |
| 闹钟版恢复后 | 28.4 ms | 58.6 ms（71） | 153.3 ms |
| 32 位写入第 1 轮 | 28.4 ms | 55.8 ms（66） | 94.5 ms |
| 32 位写入第 2 轮 | 28.3 ms | 57.5 ms（68） | 88.6 ms |

两轮均值略有下降，长帧波动仍在，待机平均间隔约 47 ms。16 步工具回归中内部 SRAM 低水位为 16,116 B，最大连续 DMA 块的最小采样值为 4,352 B。本轮样本均完整送屏，主人确认快切与回待机画面正常。后续随摸头和开聊的实际动作一起观察长帧。 [四轮性能对照](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-raster-store-live/face-performance-comparison.json) · [工具回归与内存](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-raster-store-live/display-regression/run-xvunh4st/performance-summary.json) · [回退计划](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-raster-store-live/preflight.json)

### 交互时延与同版验收

诊断版用同一个 USB 请求编号追踪触摸释放、目标页就绪、首个 LCD 块完成和该次刷新送完的时刻。工具页从 SPI 完成回调取时间。返回主页沿用 `FaceTiming`，在收到送屏完成通知后记时，整帧须覆盖 129,600 像素。两条路都用本体的微秒单调时钟。番茄钟从到时队列选中提醒开始计时。 [取证口径与命令](display-menu-device.md#交互时延回归)

`latency` 把形象、外壳识别和登记档案的三轮往返接入原有 16 步动作。控件创建和复用分开统计，保留每步的阶段时延、内部 SRAM 低水位、连续 DMA 块和 PSRAM 余量。只有按同一开机、动作和目的页核对完成的样本进入百分位。首轮结果用来定位开销，场景预算在多轮对照后确定。 [显示观察脚本](../scripts/display_menu_observation.py)

同版人工验收集中检查形象工作台往返、闹钟外圈拖动及三轮小智问答，逐轮看字幕、听完整回答、确认播完续听。至少一轮结束后回待机再开聊。 [语音操作卡](voice-handoff.md#主线合入操作卡)

### 2026-12-12 · 圆屏交互时延实测

`build-yba7n2wy` 同一次开机通过 34 步，获得 31 条关联送屏回执和 125 份状态样本，显示错误及未完成 LCD 块均为 0。最低采样内部空闲 44,403 B，内部低水位合计 33,468 B，最大连续内部 DMA 块最小值 25,600 B，PSRAM 空闲最小值 12,090,620 B。 [实机报告](../artifacts/agent-evidence/2026-12-27/e3c-live-20261212-wifi-latency4-live/display-regression/run-hmekydpb/report.json)

| 动作 | 页面就绪 | 首块完成 | 完整刷新 |
| --- | ---: | ---: | ---: |
| 待机进木鱼 | 3.5 ms | 262.9 ms | 262.9 ms |
| 木鱼敲击 | 35.3 ms | 109.5 ms | 154.1 ms |
| 首次进备忘录／闹钟／番茄钟 | 43.9–62.3 ms | 295.5–329.0 ms | 295.5–329.0 ms |
| 首次进形象／识别／档案 | 26.5–37.8 ms | 300.5–308.2 ms | 300.5–308.2 ms |
| 再进形象／识别／档案 | 0.8–4.2 ms | 240.7–260.1 ms | 240.7–260.1 ms |
| 待机／聆听中返主页 | 3.5–3.7 ms | 23.5–25.4 ms | 51.6–66.2 ms |
| 番茄钟到时 | 15.1 ms | 275.2 ms | 275.2 ms |

形象三个子页首次创建合计减少约 9.8 KiB PSRAM 空闲，各自创建前后内部空闲与连续 DMA 采样一致。每个首开场景各测一次，每个复用场景测两次。后续性能比较将增加重复轮次并继续观察工具页刷新和动态控件。工具页首开通常提交一个 129,600 像素的 LVGL 块，三个返回主页样本均完成 6 块和 129,600 像素。

### 2026-12-12 · 条带与背景缓存实测

三个版本在同一台 COM4 本体上各完成 34 步。仅调整缓冲高度时，木鱼首块从 262.9 ms 提前至 37.9 ms，完整刷新为 266.8 ms。分段回执将主要开销定位到重复缩放与绘制，随后接入背景缓存。本组缓存对照 App 为 `build-3ys6cchx`，构建 0 条警告，App 3,664,304 B，分区余 2,479,696 B。 [构建报告](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-3ys6cchx/report.json) · [全屏对照](../artifacts/agent-evidence/2026-12-27/e3c-live-20261212-wifi-latency4-live/display-regression/run-hmekydpb/report.json) · [仅条带对照](../artifacts/agent-evidence/2026-12-27/e3c-live-20261212-wifi-buffer60-live/display-regression/run-u6g3ci5x/report.json) · [缓存回归](../artifacts/agent-evidence/2026-12-27/e3c-live-20261212-wifi-bgcache2-live/display-regression/run-ra9c_rdf/report.json)

| 动作 | 原全屏缓冲 · 整页 | 仅 60 行条带 · 整页 | 条带＋缓存 · 首块／整页 |
| --- | ---: | ---: | ---: |
| 待机进木鱼 | 262.9 ms | 266.8 ms | 16.5／92.0 ms |
| 首次进备忘录 | 295.5 ms | 308.2 ms | 267.2／332.7 ms |
| 首次进闹钟 | 313.3 ms | 341.1 ms | 261.6／365.9 ms |
| 首次进番茄钟 | 329.0 ms | 357.8 ms | 255.5／362.7 ms |
| 首次进形象主页 | 304.3 ms | 312.6 ms | 248.0／320.9 ms |
| 重复进入形象三个子页 | 240.7–260.1 ms | 262.4–283.4 ms | 11.9–33.8／83.2–107.0 ms |
| 待机返主页 | 66.2 ms | 66.6 ms | 22.5／66.6 ms |
| 聆听中返主页 | 51.6 ms | 51.4 ms | 41.6／71.6 ms |
| 番茄钟到时 | 275.2 ms | 289.4 ms | 33.2／106.6 ms |

当前版本取得 31 条完整送屏回执和 126 份状态样本，显示错误与未完成 LCD 块均为 0。最低内部空闲 44,475 B，内部低水位合计 33,468 B，最大连续内部 DMA 块最小值 25,600 B，PSRAM 最低空闲 11,231,948 B。五种背景的像素缓存最多 1,296,000 B，条带双缓冲较原配置减少 432,000 B，两项合计增加约 864,000 B PSRAM 用量。 [同版安装与回退](voice-handoff.md#条带与背景缓存版)

缓存减少了重复进页的绘制成本。按需生成的备忘录、两个表盘和形象主页首开整页为 320.9–365.9 ms。后续以启动预生成同机数据比较启动、触摸和语音并发成本；两版各一轮，仍需重复采样评估稳定时延。实屏观感与三轮真人语音待当前同版验收。

同次开机随后完成 18 步缓存复用检查，包含回到主页及两轮工具页往返。两轮整页范围分别为 66.6–123.5 ms、67.2–124.2 ms，PSRAM 最低空闲均为 11,230,556 B，内部低水位合计仍为 33,468 B，最大连续 DMA 块最小值仍为 25,600 B。最后确认主页待机。首开套件要求创建前后采样，复用检查通过现有单动作观察入口单独记录。 [复用报告](../artifacts/agent-evidence/2026-12-27/e3c-live-20261212-wifi-bgcache2-live/display-regression/warm-620fkfx3/report.json) · [三版与源码对照](../artifacts/agent-evidence/2026-12-27/e3c-live-20261212-wifi-bgcache2-live/performance-comparison.json)

### 2026-12-12 · 工具场景与背景预生成实测

`build-85znzbpb` 已安装到 COM4，沿用 r8 资源。八组工具场景登记对象 ID、位置、状态和事件，背景登记声明预生成策略与预算。97 项圆屏专项、103 项浏览器检查、15 项日常交互及语音进度看门狗单测通过。App 为 3,665,824 B，分区余 2,478,176 B。构建有 3 条 `alarm_manager` 已有未使用变量或函数警告。 [构建报告](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-85znzbpb/report.json) · [场景规范](display-menu-layout.md#工具场景与背景资源)

两版在同一台本体上各跑一轮 34 步。下表记录从有效触摸释放至该次刷新全部送完的时间，番茄钟到时从提醒队列选中起算。

| 动作 | 按需生成 · `build-3ys6cchx` | 启动预生成 · `build-85znzbpb` |
| --- | ---: | ---: |
| 进入木鱼 | 92.0 ms | 105.9 ms |
| 木鱼敲击 | 116.9 ms | 122.7 ms |
| 首次进备忘录 | 332.7 ms | 165.2 ms |
| 首次进闹钟 | 365.9 ms | 121.3 ms |
| 首次进番茄钟 | 362.7 ms | 161.8 ms |
| 首次进形象主页 | 320.9 ms | 101.6 ms |
| 首次进外壳识别 | 143.1 ms | 141.2 ms |
| 首次进登记档案 | 146.5 ms | 135.0 ms |
| 待机返主页 | 66.6 ms | 95.9 ms |
| 聆听中返主页 | 71.6 ms | 60.9 ms |
| 番茄钟到时 | 106.6 ms | 125.5 ms |

预生成五张 360 × 360 RGB565 背景使用 1,296,000 B PSRAM，启动日志耗时 682,716 μs。菜单初始化从对照的约 159 ms 增至 700 ms，增加约 0.54 s。四种工具首开完整刷新由 320.9–365.9 ms 降至 101.6–165.2 ms。其他动作存在波动，待机返主页本轮增加 29.3 ms，各动作仍需通过后续多轮采样评估稳定时延。 [启动日志](../artifacts/agent-evidence/2026-12-27/e3c-live-20261212-wifi-scenes3-live/logs/048-eat-boot-capture.log) · [逐动作对照](../artifacts/agent-evidence/2026-12-27/e3c-live-20261212-wifi-scenes3-live/performance-comparison.json)

同一开机的 34 步全部通过，包含三轮形象子页往返、聆听中切页、计时到时、停止和返回待机。126 份状态样本、31 条完整送屏回执中，显示错误及未完成 LCD 块均为 0。形象子页重复进入为 85.8–127.4 ms。最低内部空闲 44,007 B，内部低水位合计 33,468 B，最大连续内部 DMA 块最小值 25,600 B，PSRAM 最低空闲 11,205,152 B。最后状态为主页待机。实屏观感、闹钟拖动和三轮有声问答待人工集中确认。 [34 步报告](../artifacts/agent-evidence/2026-12-27/e3c-live-20261212-wifi-scenes3-live/display-regression/run-7z2d24pm/report.json) · [同版交付与回退](voice-handoff.md#工具场景与背景预生成)

### 每批交付

从[模块检查](agent-development.md#模块)和低噪构建进入，部署后跑[圆屏回归](display-menu-device.md#圆屏工具回归)。同一候选记录 App／ELF、实际编译的 UDP、资源摘要、启动 ID、安装回读、自动回归、人工验收状态及回退点。可以并行推进电脑端工作，实机一次集中回归。出现失败时依据首个失败动作、原始日志和版本对照拆开定位。角色资源和渐变视觉进入对应的素材或设计迭代。
