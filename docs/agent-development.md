# DeskBot Agent 开发入口

按 [开发规范](../DEVELOPMENT.md) 选择模块、验证步骤和交付证据。本页提供具体命令和已有记录。按[协作与执行](../ESPDesign.md#协作与执行)选择调查深度，规则和环境的评估见[体检记录](agent-environment-review.md)。

模块登记表把源码、接口、专项测试和文档放在一个入口。圆屏、实时表情和小智会话都能从这里找到，构建沿用 Mosaico 的分阶段诊断方法。[Mosaico 构建工具](https://github.com/esp-mosaico/esp-mosaico-utils/blob/f58f4f9e5363f908b17a8e1ea8fdf4dd77561ef1/mosaico-tools/skills/idf-low-noise-build/scripts/idf_low_noise_build.py)

圆屏场景覆盖主页、木鱼、备忘录、闹钟、番茄钟、形象工作台和到时提醒。N32R16 已从独立检出完成构建，备忘录已走通模块登记、预览、专项和候选构建。工具和交互时延回归都从同一安装回执核验设备身份。 [标准化路线](agent-standardization-roadmap.md) · [固件开发管线](firmware-performance-architecture.md#后续开发管线)

表情、内存和日常固件联调共用小智语音基线。按本次 App 记录会话源码差异、UDP 补丁摘要、实际编译输入、回退点与三轮真人问答。[语音交接步骤](voice-handoff.md#交付步骤)

## 模块

| 入口 | 输入 | 输出 |
| --- | --- | --- |
| [`python scripts/dev-impact.py`](../DEVELOPMENT.md#查询改动影响) | 工作树变更，可用 `--base` 指定比较起点 | 模块、引用链、待追查文件与建议检查 |
| `python scripts/dev-impact.py --file interaction_policy.h --json` | 文件名或路径，可重复 `--file` | [摸头和到点提醒](../artifacts/esp-design/index.html#impact)共用的规则、引用行及复测动作 |
| `python scripts/dev-impact.py --capability touch` | [能力 ID](../artifacts/esp-design/index.html#impact/capability/touch) | 从全部实现来源展开受影响的行为 |
| `python scripts/dev-feature.py` | [功能样板](../DEVELOPMENT.md#从功能样板开始) | 可运行功能、圆屏起始页及所属模块 |
| `python scripts/dev-feature.py memo show` | 功能 ID | 状态、触区、源码、预览、检查和实机观察方法 |
| `python scripts/dev-module.py` | 模块登记表 | 模块列表 |
| `python scripts/dev-module.py display-menu` | 模块 ID | 源码、协议、专项测试和历史修复记录 |
| `python scripts/dev-module.py display-menu check` | 模块 ID、电脑端 Python 和 C++ 编译器 | 专项测试结果及日志路径 |
| `python scripts/dev-module.py display-menu preview` | 圆屏设计 2.1 HTML 原稿 | 五个可操作的 360 × 360 工具 |
| `python scripts/dev-module.py display-menu preview --firmware` | 布局 JSON、LVGL 素材及 r8 资源包 | 当前固件的圆屏页面与主页叠层 |
| `python scripts/dev-module.py display-menu contract --scene memo --object cancel` | 共享布局与场景编译器，可用 `--layout` 指定布局副本 | 对象矩形、状态、事件及共用组件的全部引用 |
| `python scripts/dev-module.py display-menu observe --port COM4` | 本体 USB 串口和带 pyserial 的 Python | 页面、对话、内存和送屏日志的采集报告 |
| `python scripts/dev-module.py display-menu summarize --display-report <报告>` | 一轮完整通过的圆屏设备回归 | 同次开机的交互时延、内存、长帧和语音统计 |
| `python scripts/deploy-wifi-trial.py verify-display --run <安装标签> --suite tools` | 支持工具回归的诊断版、本体联网 | 首次进页内存、返主页首帧、聆听切页和番茄钟到时报告 |
| `python scripts/deploy-wifi-trial.py verify-display --run <安装标签> --suite latency` | 带送屏计时的诊断版、刚开机联网的本体 | 工具页和形象工作台的首次进入、再次进入、返主页和提醒时延，附内存采样 |
| `python scripts/dev-module.py device-memo check --browser` | 生产存取、MCP、共享布局和 Chromium | 容量、异常写入、翻看与删除回归报告 |
| `python scripts/dev-module.py expression-workbench check --browser` | r8、固定 GIF、Playwright 与 Chromium | 打包、安装事务、动画播放和菜单返回的回归报告 |
| `python scripts/dev-module.py daily-interaction check` | r8、固定事件与日志、电脑端 Python 和 C++ 编译器 | 小智、摸头、入座、眼动和菜单交接的回归报告 |
| `python scripts/dev-module.py daily-interaction trace --scenario touch-chat` | 模块登记的场景 | 事件、状态所有者、实际源码及观察步骤 |
| `python scripts/dev-module.py daily-interaction trace --scenario touch-chat --log <日志> --app <ELF SHA-256>` | 一次触发的本体原始日志与预期 App | 各环节结果、行号、输入摘要和首个待查步骤，可用 `--output` 导出完整报告 |
| `python scripts/sync-head-touch.py --folder <同步目录> --export <outbox.json>` | 已运行的摸头同步目录 | 只读导出最近 256 条事件编号、设备与开机身份、触发时刻、投递状态和回执摘要 |
| `python scripts/dev-module.py daily-interaction trace --scenario touch-chat --log <日志> --app <ELF SHA-256> --outbox <outbox.json>` | 同次触摸的本体日志与客户端 outbox 导出 | 以设备、开机、App ELF 和触发时刻关联队列事件及在线回执 |
| `python scripts/dev-module.py daily-interaction observe --port COM4 --app <ELF SHA-256> --side left` | 已装机固件、带 pyserial 的 Python 和一次单侧说话 | 绑定设备与开机的短报告及原始串口记录 |
| `python scripts/dev-module.py realtime-face check` | 动作描述、生成器和 C++17 编译器 | 动作表与生产渲染器回归 |
| `python scripts/dev-module.py xiaozhi-voice check` | 会话、音频任务、UDP 派生逻辑和观测用例 | 会话清理、回复进度与音频回归 |

本体采用 360 × 360 圆屏。UI 桥接处理手势和切页，LVGL 显示菜单，表情显示层提交动画画面，USB 查询读取运行状态快照。E3c-3a 曾在滑动后正常切到木鱼页并响应触摸，圆屏却因 DMA 发送失败停在主页，E3c-3b 修复了这条发送路径。排查时分别核对页面状态、触摸响应和像素传输。[显示故障记录](display-dma-repair-e3c3b-20261107.md)

模块检查按登记的导入项选择本机 Python，环境覆盖与依赖见[开发手册](../DEVELOPMENT.md#任务预检与接续)。圆屏专项需要 `jsonschema` 和 C++17 编译器。可用 `DESKBOT_ZIG` 或 `DESKBOT_CXX` 指定编译器。用例覆盖布局校验、显示状态、会话和显示观察开关。预览与固件共用布局描述。[圆屏布局与预览](display-menu-layout.md)

`contract` 读取同一场景编译结果。省略筛选时输出全部工具场景，`--output` 可将结果保存为 JSON。查询单个对象时保留完整布局摘要与共享组件引用，便于核对改动范围。CI 圆屏作业配置了契约导出与归档。 [字段说明](display-menu-layout.md#查看场景契约) · [交互查询](../artifacts/esp-design/index.html#scene-contract)

## 构建

普通终端可直接调用 `idf-build.py doctor/build`。它与 `dev-task.py` 共用 Windows 预检脚本选择 ESP-IDF 5.5.5 的 Python 3.11。`$deskbotWifiProfile` 指向检出目录 `tmp/` 下包含 `expression/` 和 `touch/` 的本机配对配置。主机专项依赖见 `tests/requirements-body-facts-validation.txt`，构建依赖固定在 `tests/requirements-firmware-build.txt`。 [构建配置与接续](../DEVELOPMENT.md#任务预检与接续)

```powershell
python scripts/idf-build.py doctor --recipe daily
python scripts/idf-build.py build --recipe daily --wifi-profile $deskbotWifiProfile
python scripts/idf-build.py inspect --run <构建编号>
python scripts/idf-build.py inspect --run <构建编号> --grep "undefined reference"
python scripts/idf-build.py analyze --log '历史构建日志路径'
```

```powershell
python scripts/dev-task.py start realtime-face --recipe offline-ci
python scripts/dev-task.py check <任务编号> --batch
```

```mermaid
flowchart LR
    module[模块与构建配置] --> task[任务编号] --> test[专项测试] --> doctor[工具链预检] --> build[增量构建]
    build -->|成功| artifact[归档产物核对]
    artifact --> receipt[同一任务的构建与组件记录]
    build -->|失败| clue[首条可定位错误]
    clue --> inspect[按关键词检索完整日志]
```

- `doctor` 核对 ESP-IDF 提交、工具版本、目标芯片和依赖锁。默认 `body-n32r16` 使用 32 MiB Flash、16 MiB PSRAM，角色资源位于 `0x1000000` 的 8 MiB 分区。[硬件配置](../firmware/releases/esp_vocat_n32r16/target.json)
- `build` 从 `firmware/body` 暂存源码，应用 N32R16 配置和分区，由 ESP-IDF 按锁解析组件。`--component-cache <原版 managed_components 目录>` 可复用已下载的组件。构建核对组件内容和实际生效的配置，在构建目录生成驱动补丁，再编译固件。
- `--procedural-face` 在本轮构建目录生成实时动作头文件，记录动作 JSON、生成器和头文件的 SHA-256。`--frame-deadline` 启用按帧期限调度。源目录的动作头文件供主机测试核对。
- 每次在 `tmp/agent-development/build-runs/` 留存 App、ELF、分区表、源码摘要、基线指纹、布局和 r8 资源哈希。`--display-lab` 启用 USB 诊断触控。16 MiB 兼容构建使用 `--profile body-public-o2f2`。
- 失败摘要返回实际退出码、错误类别、行号及上下文。`inspect` 按运行编号查看，`--grep` 最多展开三处匹配，`--full` 读取完整日志。`analyze` 直接读取旧日志。

隔离复验从一份包含当前改动和新增源码的 Git 快照运行上面的命令。可用 `--component-cache` 指向原检出的组件目录，独立配置并全量编译。构建报告与快速日志检索均以快照根目录为起点。

`daily` 启用全实时表情和帧时限调度，`diagnostic` 加上 USB 诊断触控与送屏观察。`offline-ci` 自动生成回环实验配对，并使用诊断功能。三者由[同一配置表](../contracts/build-recipes.v1.json)读取。构建按预检、准备、配置、编译和核对更新进度，报告保存配置快照、任务编号和实际产物路径。

任务内的 `artifact-check` 自动核对归档。单独复查时，用 `python scripts/idf-build.py verify --run <构建编号>` 核对 App、ELF、分区表、实际替换组件的源码与摘要、App 余量及安装候选记录。归档附带相对路径，下载后也能复核。Windows CI 作业通过相同任务入口运行 `offline-ci`。 [工作流](../.github/workflows/host-checks.yml)

### 12 月 20 日构建配置与任务接续

两轮均从任务专项开始，在后续独立进程凭运行编号完成预检、构建和产物核对。归档各保存七项文件，包含实际编译的 UDP 接收及两个 LVGL 替换组件。

| 任务 | 配置与候选 | 电脑验证 | App 与分区余量 |
| --- | --- | --- | --- |
| [`task-x2h2lph3`](../artifacts/agent-evidence/2026-12-27/agent-development/task-runs/task-x2h2lph3/manifest.json) | `offline-ci` · [`build-b6uwwh_g`](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-b6uwwh_g/report.json) | 全实时表情专项 5 项、工具链预检、构建和归档核对通过。 | App 3,689,584 B，余 2,454,416 B。 |
| [`task-vxziy1y5`](../artifacts/agent-evidence/2026-12-27/agent-development/task-runs/task-vxziy1y5/manifest.json) | `daily` · [`build-7v_17elq`](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-7v_17elq/report.json) | 小智专项 17 项、工具链预检、构建和归档核对通过。 | App 3,683,440 B，余 2,460,560 B。 |

两版的 `deskbot-display/esp_udp.cc` 摘要均为 `b53f8600…37d33`，与已验收基线一致。保护产物及分区核对通过。两轮各记录八条编译警告，来自视频组件的宏重定义、IFFT 的 IRAM 属性冲突和工具页未使用符号。完整上下文保存在各轮 `clean.log`。

任务、配置、构建入口、同版证据和架构指南共 53 项回归通过。Chromium 验证配置选择、报告导入、接续命令和四种宽度，也读取了真实表情任务的四阶段记录。工作流通过本机 `actionlint`。GitHub 托管执行随推送采集。

`task-vxziy1y5` 随后完成设备身份、安装回读、同版重连与自动观察。主人确认画面完整、表情切换正常，三轮字幕、声音首尾与续听正常。任务 `acceptance` 为 `passed`。直接回退入口和装机摘要保存在该任务。 [同版状态](baseline-status.md#12-月-20-日任务闭环日常版)

实时表情回环任务在 `task-y21pouqn` 完成重新验证。5 项专项、工具链预检、`build-rvgnswtj` 与七项归档核对通过，App 为 3,689,584 B、余 2,454,416 B，记录 8 条警告。离线专项使用已安装 `jsonschema` 的 Python，构建和串口阶段使用固定 ESP-IDF Python。 [回环构建](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-rvgnswtj/report.json)

### 共享按钮接续

场景在 `component` 字段引用共享样式，15 个工具按钮统一到 `deskbot_tool_face::Button`。组件、生成器与实现均登记到模块卡片。备忘录确认与计时操作共用创建和按压入口，业务状态沿对应页面与存储控制器维护。 [组件规则](display-menu-layout.md#共享按钮组件)

```powershell
python scripts/dev-module.py device-memo check --browser
python scripts/dev-module.py display-menu check
python scripts/dev-module.py display-menu preview --firmware
node tests/display-menu-layout-browser.cjs
```

本轮候选从 `daily` 配置和已验收配对目录构建。构建报告、专项、浏览器与安装状态集中在[共享按钮交付记录](../artifacts/agent-evidence/2026-12-27/agent-development/shared-button-summary.json)。下一次实机围绕备忘录确认、番茄钟启停、闹钟模式、形象页往返和三轮语音集中验收。

## 同版证据汇总

从[实时形态发布](../DEVELOPMENT.md#实时形态发布)接手，运行 `python scripts/release_candidate.py build --task <运行编号>`，再运行 `python scripts/release_candidate.py check --task <运行编号>`。把任务目录中的 `release-candidate.json` 导入[发布页](../artifacts/esp-design/index.html#release-candidate)，核对编译输入、安装范围、问答进度和回退点。恢复后重新导出，回执会切换到原 App 和恢复后的开机编号。

接入实时表情和小智会话后，用一条命令核对构建、安装、五步圆屏回归与表情请求。以下命令复验 12 月 17 日已安装的同一 App 与 ELF，并采用补齐动作生成记录后的构建报告。

```powershell
$deskbotRun = 'tmp/e3c-live-20261217-wifi-mainline-live'
python scripts/mainline-evidence.py `
  --build-report 'tmp/agent-development/build-runs/build-jbafai0h/report.json' `
  --install-run $deskbotRun `
  --display-report "$deskbotRun/display-regression/run-dfrha2gi/report.json" `
  --face-sequence "$deskbotRun/face-sequence-20261217-193234/result.json" `
  --output "$deskbotRun/mainline-evidence.json"
```

汇总读取表情序列旁的 `events.jsonl`，按设备、开机和请求 ID 核验派发回执。安装校验复用部署计划，逐段校验 App 回读、App 区外 Flash、NVS 记录和备份。重启后可复测同一 ELF，报告保留安装和复测的开机 ID，圆屏步骤与表情回执须来自同一次复测开机。收到实屏和三轮有声问答结果后，用 `--screen-status` 与 `--voice-status` 回填，省略时为 `pending`。闹钟改动可用 `--alarm-status` 回填同版人工验收。重复安装同一 App 时，报告仍会标识现场备份的实际 ELF。新构建在主报告与归档报告中同时保存动作描述、生成器和输出头文件摘要，汇总再对照实际编译清单与保留头文件。两份报告的生成记录缺失或不一致都会使自动验收失败。历史构建没有完整记录时保留 `not_recorded`，自动结果为 `failed`。 [重连后同版汇总](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-alarm-mode-live/mainline-evidence.json)

## 圆屏性能汇总

```powershell
$deskbotDisplayRun = 'tmp/e3c-live-20261218-wifi-memo-layout-live/display-regression/run-zzyx58y3'
python scripts/dev-module.py display-menu summarize --display-report "$deskbotDisplayRun/report.json"
```

命令读取回归记录和各步观测，按端口、设备 ID、开机 ID 与 ELF 校验后写入同目录的 `performance-summary.json`。可重复传入 `--observation <报告>` 加入同次开机的独立采样。每个长帧保留帧号、阶段时延和报告路径。P95 为各固件统计窗口的最高 P95，样本数随指标一并保留。[实测口径与结果](firmware-performance-architecture.md#12-月-18-日圆屏性能基线)

同一 App 的多次完整回归可用 `repeat` 汇总。第一份用 `--display-report`，其余重复传入 `--repeat-report`。设备、串口和 App ELF 必须一致，开机编号可以不同。报告按动作、起始应用状态、控件首次创建情况与触发来源分组，给出首块、整屏等时延的样本数、P50、P95、最大值和原始路径。完全相同的观测文件按 SHA-256 去重，并在报告中保留去重来源。

```powershell
python scripts/dev-module.py display-menu repeat `
  --display-report 'tmp/<第一轮>/display-regression/report.json' `
  --repeat-report 'tmp/<另一份完整回归>/display-regression/report.json' `
  --observation 'tmp/<单项观测>/report.json' `
  --output 'tmp/agent-development/display-menu-performance-repeat.json'
```

也可以用 `--observation <单项观测>` 加入已完成的独立动作。完整回归与单项观测都按端口、设备 ID 和 App ELF 校验。中断回归里的有效单项可以计入分布，失败整轮仍不会成为回归样本。报告会显示报告数、单项数、开机数与来源。完全相同的观测文件只统计一次。这份报告可导入 ESPDesign 的「同版重复」视图。不同页面或聆听状态会分开展示，样本数不足时仍保留实际数量，不把其他动作并进同一分布。

前后版本用独立的完整回归报告比较。两份报告必须来自同一设备和同一套场景，工具会再次核对每个观测的端口、设备、开机编号和 App ELF。输出会按页面动作、首次创建或复用、内存低水位、送屏错误、表情统计窗口和回复音频列出基线、候选与差值。

```powershell
$deskbotBaseline = 'tmp/e3c-live-20261212-wifi-latency4-live/display-regression/run-hmekydpb/report.json'
$deskbotCandidate = 'tmp/e3c-live-20261212-wifi-scenes3-live/display-regression/run-7z2d24pm/report.json'
python scripts/dev-module.py display-menu compare `
  --baseline-report "$deskbotBaseline" `
  --display-report "$deskbotCandidate" `
  --output 'tmp/agent-development/display-menu-performance-comparison.json'
```

比较报告保留两版的原始报告路径。在指南的「性能对照」中选择输出的 JSON，就能切换查看首块和整屏时延。缺少某一版的页面或音频样本时标为待采集。内置示例摘自 12 月 12 日的两轮实测。 [性能对照](../artifacts/esp-design/index.html#performance) · [内置样本](esp-design/performance-example.json) · [比较器测试](../tests/test_display_menu_performance.py)

### 同板性能预算

已装机的诊断任务用 [`dev-task.py verify`](../DEVELOPMENT.md#装机后接着验证) 直接接续。任务绑定安装计划、USB 端口、设备、App ELF 与开机编号。工具报告逐步核对，独立问答按同次开机的日志时间去重。任务保留原始输入和生成报告的摘要，接手时能沿 [ESPDesign 的进度图](../artifacts/esp-design/index.html#verification) 找到下一项。单独比较两份报告时使用下面的命令。

用两版各自的 `tools` 报告和同次开机的额外问答生成预算。每版至少三段独立回复。普通对照仍支持 `basic` 和 `latency`。

    python scripts/dev-module.py display-menu compare --budget --baseline-report <基线16步> --baseline-observation <基线问答> --display-report <本版16步> --observation <本版问答>

输出到本版 16 步报告旁的 `performance-comparison.json`。在 [ESPDesign](../artifacts/esp-design/index.html#performance) 导入后按切页、内存、表情和问答筛选。批量验证用 `--require-budget`，报告落盘后仅全部通过返回 0。先看 `budget.first_issue.source`，按原场景补采或调整。 [预算口径与来源](firmware-performance-architecture.md#性能预算)

## 阶段 1 · 模块入口与构建

- 圆屏与菜单 34 项专项检查和构建入口 7 项回归通过。用历史 `idf.py` 日志复测后，工具定位到 `continuous_mmap_probe.h:122` 的格式参数类型错误。
- 16 MiB 试点通过 Windows 预检、完整构建及同输入增量复跑。App 为 4,481,424 B，分区余量 27%。App、ELF 和分区表的 SHA-256 一致。本机 ESP-IDF 报 `v5.5.5-dirty`，运行报告保留了版本与 Git 提交。
- 独立复核后补齐分区报错识别，将产物登记放在校验之后，并按运行保留副本。

## 阶段 2 · 共享布局与电脑预览

备忘录是新增页面的样例。场景 JSON 声明对象树、样式、显示状态与事件，构建生成 LVGL 对象表，浏览器读取同一编译结果。改动后先看原尺寸预览，再核对点击范围、关键状态截图和固件余量。主页 GFX 叠层的布局来自配套资源。[圆屏页面规范](display-menu-layout.md#备忘录场景)

## 阶段 3 · 真机观察与交互验证

电脑已在本体上完成木鱼页进入、敲击、回主页及进入聆听，状态与日志绑定到同一次开机。[命令与实测记录](display-menu-device.md)

## 阶段 4 · 安装后自动回归

诊断候选完成回读和启动核验后，安装器自动运行圆屏回归，并记录本体、App 和开机身份。已有安装可通过 `deploy-wifi-trial.py verify-display --run <安装标签>` 复测。现有候选已通过实机自动回归与主人验收。[安装回归与实测记录](display-menu-device.md#安装后自动回归)

## 阶段 5 · 32 MiB 本体构建与 CI

- 本机日常版和诊断版均构建通过。诊断版 App、ELF 和分区表与已验收的 `0a5ed2ea…` 一致，App 分区余 1,532,144 B。记录为 `build-o96512e_` 和 `build-nvigodme`。
- CI 增加圆屏专项作业，覆盖布局、触控、送屏观测、安装事务和浏览器交互。本机无旧缓存的源码副本通过 69 项专项和 33 项浏览器检查，工作流通过 `actionlint`。GitHub 执行随下一次推送，原发布作业需同步 11 月 29 日之后的源码归档。[CI 工作流](../.github/workflows/host-checks.yml)
- 独立复核后，构建只复制固件所需的凭据，编译与恢复同时失败时保留首次失败及恢复日志。

## 阶段 6 · 表情工作台回归

`python scripts/dev-module.py expression-workbench check` 在电脑上运行资源、播放器和安装事务检查。加 `--browser` 可用 Playwright 对隔离工作台执行实际上传、绑定、构建、预览和下载，在同一次运行目录保存结果。

固定输入为当前装机配套的 r8 资源与一段非对称 GIF。测试用模拟的 32 MiB Flash 和 App 生成安装记录。浏览器核对预览与下载包内 DFM 的哈希，再检查进入、完整表演、途中切换、取消、收尾和镜像像素。

本体 C++ 测试将同一素材装入生产播放器的同步渲染分支，核对菜单接管、返主页后首帧铺满和播放恢复。后台栅格与 LCD 送屏已有实机验收记录。[32 MiB 真机记录](display-menu-device.md#安装后自动回归)

本机结果写入 `tmp/agent-development/module-checks/expression-workbench-*/`，包含 `report.json`、`tests.log` 和 `browser-results.json`。CI 跨模块复用 Playwright 和 Chromium，报告统一上传为 `firmware-module-checks`。[CI 工作流](../.github/workflows/host-checks.yml)

2026-12-07 的源码副本通过 48 项专项和 Chromium 全流程，记录为 `expression-workbench-ry28gtn0`。圆屏与菜单复跑 69 项通过。独立复核与 `actionlint` 通过，GitHub 执行随下次里程碑推送。

## 阶段 7 · 日常交互回归

`python scripts/dev-module.py daily-interaction check` 用固定时钟和 r8 资源，把触摸回调、小智消息处理和底座心跳分支接到生产播放器的同步渲染路径。测试模拟按键、网络和音频，菜单按生产接口请求接管。

## 单次交互与联网回执

三连触回放与客户端 outbox 按设备 ID、boot ID、App ELF SHA-256 和触发 `uptime_ms` 关联。先从正在运行的同步目录生成不含凭证和其他内容的事件视图，再把它交给同一轮串口日志的回放：

```powershell
python scripts/sync-head-touch.py --folder '<同步目录>' --export '<本轮>/outbox.json'
python scripts/dev-module.py daily-interaction trace `
  --scenario touch-chat `
  --log '<本轮>/body-serial.log' `
  --app '<App ELF SHA-256>' `
  --outbox '<本轮>/outbox.json' `
  --output '<本轮>/interaction-trace.json'
```

回放分别显示本机队列和在线回执。导出最多包含最近 256 条，若省略了较早记录，报告会提醒补充更窄范围的队列快照。`pending` 表示已经入队、正在等待在线服务。`recorded` 只有在回执编号与同一触摸事件一致时才算完成。`expired`、重复身份以及触发时刻不一致会留下明确原因。联网入档依赖在线接收服务，断线时保留原事件并按已有退避策略重试，服务恢复后按同一编号收敛，不生成离线存档记录。

本机 USB 观察器当前固定绑定 `234334de…` 版本；12 月 24 日已验收安装的 `d36e1b91…` 尚未加入该观察器与客户端配对。因此这版可复跑示例和同事件关联器已通过电脑验证，当前 App 的新摸头记录还没有真实 outbox 对照。本轮 TLS 测试验证的是固件直连 HTTPS 接收路径，和 USB 观察器队列分开记录。更新配对后再为当前 App 采一条同事件日志，才可补上这一段实机闭环。

客户端 TLS、真实存档事务与丢回执后的服务端防重由客户端的 `head-touch-wifi.test.mjs` 和 `body-wifi-combined.test.mjs` 覆盖。固件工作台的 SQLite 队列、只读导出、事件身份关联、浏览器呈现和回执丢失后的真实 HTTP 重试由 `tests/test_client_head_touch.py` 与 `tests/test_interaction_trace.py` 覆盖，22 项通过；HTTP 重试在本机环回接收器中验证，TLS 与存档事务在客户端 Node 联测中验证。客户端 Phase 6 工作树的两项 Node 测试 6 项通过；该工作树仍有未提交开发，合并后复跑。本轮没有新增真机在线采样。

| 场景 | 验证结果 |
| --- | --- |
| 三连触 → 小智聆听 → 回答 | 待机三连触唤醒。对话中的三连触上报一次，当前对话继续 |
| 答话时切菜单 → 新情绪抵达 → 返主页 | 菜单接管圆屏。返回首帧发出全屏重绘请求，中心行的像素与最新情绪一致。答完按会话模式回聆听或待机 |
| 菜单中入座 → 连续心跳 → 超时后再入座 | 每次离线转在线触发一次表演。菜单打开时暂停表情送帧，返主页接续当前表演 |
| 侧边说话 → 眼动送屏 → 请求底座转向 | 同侧方向须稳定，眼动帧须完成送屏才有呈现回执。回放会标出最早缺少的证据，实体起转待实测。 [实机流程](voice-gaze-turn.md) |

同一入口验证联网表情仅在主页待机时提交，以及摸头发送队列的顺序、失败重试与过期。结果写入 `tmp/agent-development/module-checks/daily-interaction-*/`。真机交互与送屏沿用现场验收入口。[圆屏实测](display-menu-device.md) · [联网摸头](body-touch-wifi.md)

声源联动用 `observe` 采集当前装机日志。`voice-gaze-turn.py replay` 可重复核对同一次采集，并录入 C61 日志与观察结果。 [声源联动](voice-gaze-turn.md)

2026-12-07 的源码副本通过 13 项检查，记录为 `daily-interaction-_g8kyay1`。同轮复跑圆屏菜单 69 项及表情工作台 48 项和 Chromium 全流程，均通过。独立复核核对了触摸、底座和小智回调的装机来源。CI 配置通过本机检查，托管运行随下次推送。[CI 工作流](../.github/workflows/host-checks.yml)

## 构建与历史回放排查

打开 [ESPDesign 的 CI 与验收](../artifacts/esp-design/index.html#quality-and-proof)，沿 [12 月 29 日的运行](https://github.com/404-NOT-FOUND-ERROR/DeskBot-Hardware/actions/runs/52497907246)试一次排查。每项检查先确认输入，再定位第一个有差异的结果。

| 现象 | 先查什么 | 如何复测 |
| --- | --- | --- |
| `doctor` 报 `dependency` | 从日志找到实际 Python 和 ESP-IDF 约束。那次新环境要求 `esptool~=4.14`，安装项目依赖时又降到了 4.12.0。 | 独立构建环境按[固件清单](../tests/requirements-firmware-build.txt)安装，运行 `python scripts/idf-build.py doctor --recipe offline-ci`。原有 4.12.0 环境按本机 IDF 约束预检，历史串口工具保留原版本。 |
| Linux 重放后报告摘要变化 | E1.20 和聆听条的原件保留 CRLF。E1.20 在临时目录重建，聆听条直接用 50 帧绘制结果核对存档。 | 运行 `python tests/test-expression-e1-20-mapping.py` 和 `python -m unittest tests.test_listen_overlay`。所有回放结束后，在干净检出用 `git diff --exit-code --stat HEAD -- artifacts/` 核对归档。 |
| 构建结束后只有启动程序不匹配 | [首次干净编译](https://github.com/404-NOT-FOUND-ERROR/DeskBot-Hardware/actions/runs/52685295063)用了 `v5.5.5`，参考镜像的 SDK 标签是 `v5.5.5-dirty`。本机控制变量重编时，偏移 46–51 的六个标签字节、末尾校验字节和 32 字节摘要随之变化。 | [N32R16 启动组件](../firmware/releases/esp_vocat_n32r16/bootloader_components/deskbot_release/CMakeLists.txt)只为启动程序描述保留原标签。核对 `bootloader_idf_label`、实际 `idf_revision` 和 `protected_sha256`。参考镜像 15,504 B，完整摘要见[原始报告](../artifacts/display-clock-e3f9d3/firmware-build-report.json)。 |
| 分层表情只有部分转场不同 | 固定 DFM、动作序列和时刻。沿用旧背景插值后，27 处差异中有 26 处恢复一致。再移除眼部速度延续，取消后 120 ms 的最后一处也恢复一致。 | 运行 `python -m unittest tests.test_layered_face`。保留 [v1](../tests/fixtures/layered-face-pixels-v1.json) 的 87 个采样点，用 [v2](../tests/fixtures/layered-face-pixels-v2.json) 核对现有 RGB 转场。r8 直接对照逐像素参考。 |

更新开发工具后，若历史工作台报告引用了改动的文件，先核对 `python scripts/archived_products.py --check`。确认差异只涉及来源后，在保有原始输入的工作区复现生成记录，逐项检查原件摘要。最后运行 `python scripts/build-publication-20261227.py --check` 和 `python scripts/check-publication.py` 验证当前源码与归档。

## N32R16 独立构建记录

- 2026-12-30，实时表情主线升至 v3。Cowboy 与 Vampire 各有 27 段动作和 29 个语义入口，姿态点分别为 247、248。双语离线工作台和 ESPDesign 预览均使用生产 C++ 播放器、角色绘制器及语音口型适配器。`task-wiu0dqpr` 的 `offline-ci` 构建 `build-9gcc08z0` 与产物核对通过，App 3,742,064 B、分区余 2,401,936 B、编译警告 0。实际 UDP 接收组件摘要与实机基线一致。未连接串口，未写入设备。 [双主题源与电脑验证](characters.md) · [接入链路](expression-pipeline.md#双角色实时表演)

- 2026-12-30，本机回环任务 `task-x1loa68m` 以 `esptool 4.12.0` 完成增量构建 `build-gsu5v9ye` 和八项产物核对。App 3,694,416 B，分区余 2,449,584 B。六项保护产物与基线一致，实际编译的 `esp_udp.cc` 摘要为 `b53f8600…37d33`。小智语音专项 21 项通过。候选处于电脑构建阶段，托管运行按[提交记录](https://github.com/404-NOT-FOUND-ERROR/DeskBot-Hardware/actions/workflows/host-checks.yml)查询。

- 2026-12-27，干净任务 `task-0qk5zhwj` 按 `offline-ci` 完成模块检查、工具链预检、全量回环构建和产物检查。构建 `build-4lxnknmu` 的 App 分区余量为 2,449,584 B，记录 9 条编译警告；候选 `candidate-build-4lxnknmu-25b39d74cd` 已生成并复核，设备写入为 0。CI 固定依赖集中在 `tests/requirements-agent-toolchain.txt`。USB 维护和 Wi-Fi 部署的 19 项测试通过；Agent 任务、发布候选、指南和传感器模块 166 项测试通过，ESPDesign 与实时表情两个浏览器流程通过。全量 1,355 项离线套件仍有 9 项历史工作台产物复现失败、3 项旧源码边界测试失败和 5 项历史锚点错误。阶段 3.1 已为 11 月 29 日之后的来源变化建立独立审查，历史报告保持原样。[阶段 3.0 / 3.1 复核](agent-standardization-roadmap.md) · [当前 CI 来源检查](../scripts/check-publication.py)
- 阶段 3.1 为 11 月 29 日之后的主线建立了新来源快照与审查记录，按每份历史报告保存旧摘要、当前摘要和变更说明。另将 275 条回执链接收拢为 210 份仓库内证据副本，公开副本清除了设备唯一标识、本机路径和网络地址，并以双摘要记录来源和副本完整性。15 项来源审查与归档专项通过，完整发布扫描核对了 4,188 个文件，链接、JSON、源码摘要和离线页面均通过。[来源生成器](../scripts/build-publication-20261227.py) · [回执归档工具](../scripts/publish-local-evidence.py) · [来源审查](../artifacts/publication-20261227/source-review.json) · [证据清单](../artifacts/agent-evidence/2026-12-27/manifest.json)
- 2026-12-17，增量构建 `build-jbafai0h` 补齐实时动作表的生成记录，记录 0 条警告。App 为 3,680,192 B，分区余 2,463,808 B。两个构建的 App 和 ELF 逐字节相同，因此沿用 `build-ewxjund0` 对应的设备回读和自动回归。生成记录覆盖 19 段表演、148 个姿态和 10 个别名，动作 JSON、生成器和头文件的 SHA-256 均写入构建输入清单。同版自动检查通过，实屏观感与三轮有声问答待主人确认。 [构建报告](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-jbafai0h/report.json) · [同版汇总](../artifacts/agent-evidence/2026-12-27/e3c-live-20261217-wifi-mainline-live/mainline-evidence.json)
- 2026-12-17，源码快照 `clean-source-21a89bb72cb4` 以 3,853 个文件的清单完成校验。回环配对的全量构建 `build-xvgmrh1f` 通过。App 为 3,680,288 B，分区余 2,463,712 B，ELF 为 `948eaa06cc9b…`。构建记录 9 条警告，涉及触摸与视频组件、FFT 段属性和未使用的圆屏变量。ESP-IDF 报 `v5.5.5-dirty`，Git 提交为 `b774170f…`。 [本机构建报告](../artifacts/agent-evidence/2026-12-27/agent-development/clean-source-21a89bb72cb4/tmp/agent-development/build-runs/build-xvgmrh1f/report.json) · [源码清单](../artifacts/agent-evidence/2026-12-27/agent-development/clean-source-21a89bb72cb4/SNAPSHOT-MANIFEST.json)
- 隔离构建与实机配对构建的生成头文件和实际编译的 UDP 派生源码摘要一致。最初安装用的动作头文件采用 CRLF，换行统一为 LF 后与生成结果逐字节相同。本轮归档清单在既有 1,144 项上增加动作 JSON 与生成器，共 1,146 项。隔离构建使用回环配对，App 与 ELF 有独立摘要，用于电脑端全量复验。 [隔离版生成清单](../artifacts/agent-evidence/2026-12-27/agent-development/clean-source-21a89bb72cb4/tmp/agent-development/build-runs/build-xvgmrh1f/procedural-face-generation.json) · [同版实机证据](../artifacts/agent-evidence/2026-12-27/e3c-live-20261217-wifi-mainline-live/mainline-evidence.json)
- 2026-12-07，独立检出以 ESP-IDF `b774170f…` 和按锁校验的原版组件缓存完成全量编译。Windows 工具链报告 `v5.5.5-dirty`，Registry 首次下载待复测。圆屏 79 项电脑端测试、97 项浏览器检查、日常交互 13 项、表情工作台 48 项及其浏览器流程通过。16 MiB 兼容构建 `build-np99zlie` 通过。
- 回环构建 `build-ukj8643c` 与恢复后增量构建 `build-s3_zmhe_` 的 App、ELF 和分区表 SHA-256 一致。故障演练 `build-vohreg80` 保留非零退出码，摘要指到 `alarm_muyu.cc:205`，关键词可展开上下文。
- 实机配对诊断候选 `build-kxrafb0j` 的 App ELF 为 `de0c8cfd4622…`。App 为 4,611,760 B，分区余 1,532,240 B。App 内嵌 ELF 身份、布局、r8、有效配置和六项保护产物通过核对。独立复核检查了构建与安装契约，修正了回环配对生成时两路设备 ID 不一致的问题。
- 2026-12-08，离线安装计划 `e3c-live-20261208-wifi-clean-build` 已核对。设备连接后运行 App 回读、菜单往返、木鱼触控和聆听检查。历史触摸部署复演缺少 11 月 13 日 Flash 快照。[实机验证](display-menu-device.md)
