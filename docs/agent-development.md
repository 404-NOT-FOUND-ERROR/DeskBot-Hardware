# DeskBot Agent 开发入口

模块登记表把源码、接口、专项测试和文档放在一个入口。圆屏、实时表情和小智会话都能从这里找到，构建沿用 Mosaico 的分阶段诊断方法。[Mosaico 构建工具](https://github.com/esp-mosaico/esp-mosaico-utils/blob/f58f4f9e5363f908b17a8e1ea8fdf4dd77561ef1/mosaico-tools/skills/idf-low-noise-build/scripts/idf_low_noise_build.py)

圆屏场景覆盖主页、木鱼、备忘录、闹钟、番茄钟、形象工作台和到时提醒。N32R16 已从独立检出完成构建，备忘录已走通模块登记、预览、专项和候选构建。工具和交互时延回归都从同一安装回执核验设备身份。 [标准化路线](agent-standardization-roadmap.md) · [固件开发管线](firmware-performance-architecture.md#后续开发管线)

表情、内存和日常固件联调共用小智语音基线。按本次 App 记录会话源码差异、UDP 补丁摘要、实际编译输入、回退点与三轮真人问答。[语音交接步骤](voice-handoff.md#交付步骤)

## 模块

| 入口 | 输入 | 输出 |
| --- | --- | --- |
| `python scripts/dev-module.py` | 模块登记表 | 模块列表 |
| `python scripts/dev-module.py display-menu` | 模块 ID | 源码、协议、专项测试和历史修复记录 |
| `python scripts/dev-module.py display-menu check` | 模块 ID、电脑端 Python 和 C++ 编译器 | 专项测试结果及日志路径 |
| `python scripts/dev-module.py display-menu preview` | 圆屏设计 2.1 HTML 原稿 | 五个可操作的 360 × 360 工具 |
| `python scripts/dev-module.py display-menu preview --firmware` | 布局 JSON、LVGL 素材及 r8 资源包 | 当前固件的圆屏页面与主页叠层 |
| `python scripts/dev-module.py display-menu observe --port COM4` | 本体 USB 串口和带 pyserial 的 Python | 页面、对话、内存和送屏日志的采集报告 |
| `python scripts/dev-module.py display-menu summarize --display-report <报告>` | 一轮完整通过的圆屏设备回归 | 同次开机的交互时延、内存、长帧和语音统计 |
| `python scripts/deploy-wifi-trial.py verify-display --run <安装标签> --suite tools` | 支持工具回归的诊断版、本体联网 | 首次进页内存、返主页首帧、聆听切页和番茄钟到时报告 |
| `python scripts/deploy-wifi-trial.py verify-display --run <安装标签> --suite latency` | 带送屏计时的诊断版、刚开机联网的本体 | 工具页和形象工作台的首次进入、再次进入、返主页和提醒时延，附内存采样 |
| `python scripts/dev-module.py device-memo check --browser` | 生产存取、MCP、共享布局和 Chromium | 容量、异常写入、翻看与删除回归报告 |
| `python scripts/dev-module.py expression-workbench check --browser` | r8、固定 GIF、Playwright 与 Chromium | 打包、安装事务、动画播放和菜单返回的回归报告 |
| `python scripts/dev-module.py daily-interaction check` | r8、固定事件、电脑端 Python 和 C++ 编译器 | 小智、摸头、入座和菜单交接的回归报告 |
| `python scripts/dev-module.py realtime-face check` | 动作描述、生成器和 C++17 编译器 | 动作表与生产渲染器回归 |
| `python scripts/dev-module.py xiaozhi-voice check` | 会话、音频任务、UDP 派生逻辑和观测用例 | 会话清理、回复进度与音频回归 |

本体采用 360 × 360 圆屏。UI 桥接处理手势和切页，LVGL 显示菜单，表情显示层提交动画画面，USB 查询读取运行状态快照。E3c-3a 曾在滑动后正常切到木鱼页并响应触摸，圆屏却因 DMA 发送失败停在主页，E3c-3b 修复了这条发送路径。排查时分别核对页面状态、触摸响应和像素传输。[显示故障记录](display-dma-repair-e3c3b-20261107.md)

`check` 使用带 `jsonschema` 的 Python 和 C++17 编译器。可用 `DESKBOT_ZIG` 或 `DESKBOT_CXX` 指定编译器。用例覆盖布局校验、显示状态、会话和显示观察开关。预览与固件共用布局描述。[圆屏布局与预览](display-menu-layout.md)

## 构建

在 Windows 的 ESP-IDF 5.5.5、Python 3.11 环境运行。`$deskbotWifiProfile` 指向检出目录 `tmp/` 下包含 `expression/` 和 `touch/` 的本机配对配置。实机安装使用设备当前的配对资料。电脑端可按下面的命令生成一套回环配对。

```powershell
python scripts/idf-build.py doctor
python scripts/idf-build.py build --wifi-profile $deskbotWifiProfile
python scripts/idf-build.py inspect --run latest
python scripts/idf-build.py inspect --run latest --grep "undefined reference"
python scripts/idf-build.py analyze --log '历史构建日志路径'
```

```powershell
$deskbotLab = 'tmp/n32r16-lab-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
$deskbotResource = Get-Content -Raw 'artifacts/layered-face-20261124-r8/report.json' | ConvertFrom-Json
$deskbotDevice = 'device-' + ('0' * 32)
python scripts/prepare-wifi-expression.py --profile "$deskbotLab/seed" --host 127.0.0.1 --device $deskbotDevice --character lab --graph $deskbotResource.graph_sha256 --role $deskbotResource.role_ids[0] --lab
python scripts/prepare-body-wifi.py --profile "$deskbotLab/pair" --expression-binding "$deskbotLab/seed/receiver.json" --network-settings
python scripts/idf-build.py build --profile body-n32r16 --wifi-profile "$deskbotLab/pair" --procedural-face --display-lab --frame-deadline
```

```mermaid
flowchart LR
    module[模块入口] --> test[专项测试] --> doctor[工具链预检] --> build[增量构建]
    build -->|成功| artifact[产物和摘要]
    build -->|失败| clue[首条可定位错误]
    clue --> inspect[按关键词检索完整日志]
```

- `doctor` 核对 ESP-IDF 提交、工具版本、目标芯片和依赖锁。默认 `body-n32r16` 使用 32 MiB Flash、16 MiB PSRAM，角色资源位于 `0x1000000` 的 8 MiB 分区。[硬件配置](../firmware/releases/esp_vocat_n32r16/target.json)
- `build` 从 `firmware/body` 暂存源码，应用 N32R16 配置和分区，由 ESP-IDF 按锁解析组件。`--component-cache <原版 managed_components 目录>` 可复用已下载的组件。构建核对组件内容和实际生效的配置，在构建目录生成驱动补丁，再编译固件。
- `--procedural-face` 在本轮构建目录生成实时动作头文件，记录动作 JSON、生成器和头文件的 SHA-256。`--frame-deadline` 启用按帧期限调度。源目录的动作头文件供主机测试核对。
- 每次在 `tmp/agent-development/build-runs/` 留存 App、ELF、分区表、源码摘要、基线指纹、布局和 r8 资源哈希。`--display-lab` 启用 USB 诊断触控。16 MiB 兼容构建使用 `--profile body-public-o2f2`。
- 失败摘要返回实际退出码、错误类别、行号及上下文。`inspect` 按运行编号查看，`--grep` 最多展开三处匹配，`--full` 读取完整日志。`analyze` 直接读取旧日志。

隔离复验从一份包含当前改动和新增源码的 Git 快照运行上面的命令。可用 `--component-cache` 指向原检出的组件目录，独立配置并全量编译。构建报告与快速日志检索均以快照根目录为起点。

## 同版证据汇总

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

汇总读取表情序列旁的 `events.jsonl`，按设备、开机和请求 ID 核验派发回执。安装校验复用部署计划，逐段校验 App 回读、App 区外 Flash、NVS 记录和备份。重启后可复测同一 ELF，报告保留安装和复测的开机 ID，圆屏步骤与表情回执须来自同一次复测开机。收到实屏和三轮有声问答结果后，用 `--screen-status` 与 `--voice-status` 回填，省略时为 `pending`。闹钟改动可用 `--alarm-status` 回填同版人工验收。重复安装同一 App 时，报告仍会标识现场备份的实际 ELF。新构建在主报告与归档报告中同时保存动作描述、生成器和输出头文件摘要，汇总再对照实际编译清单与保留头文件。两份报告的生成记录缺失或不一致都会使自动验收失败。历史构建没有完整记录时保留 `not_recorded`，自动结果为 `failed`。 [重连后同版汇总](../tmp/e3c-live-20261218-wifi-alarm-mode-live/mainline-evidence.json)

## 圆屏性能汇总

```powershell
$deskbotDisplayRun = 'tmp/e3c-live-20261218-wifi-memo-layout-live/display-regression/run-zzyx58y3'
python scripts/dev-module.py display-menu summarize --display-report "$deskbotDisplayRun/report.json"
```

命令读取回归记录和各步观测，按端口、设备 ID、开机 ID 与 ELF 校验后写入同目录的 `performance-summary.json`。可重复传入 `--observation <报告>` 加入同次开机的独立采样。每个长帧保留帧号、阶段时延和报告路径。P95 为各固件统计窗口的最高 P95，样本数随指标一并保留。[实测口径与结果](firmware-performance-architecture.md#12-月-18-日圆屏性能基线)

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

| 场景 | 验证结果 |
| --- | --- |
| 三连触 → 小智聆听 → 回答 | 待机三连触唤醒。对话中的三连触上报一次，当前对话继续 |
| 答话时切菜单 → 新情绪抵达 → 返主页 | 菜单接管圆屏。返回首帧发出全屏重绘请求，中心行的像素与最新情绪一致。答完按会话模式回聆听或待机 |
| 菜单中入座 → 连续心跳 → 超时后再入座 | 每次离线转在线触发一次表演。菜单打开时暂停表情送帧，返主页接续当前表演 |

同一入口验证联网表情仅在主页待机时提交，以及摸头发送队列的顺序、失败重试与过期。结果写入 `tmp/agent-development/module-checks/daily-interaction-*/`。真机交互与送屏沿用现场验收入口。[圆屏实测](display-menu-device.md) · [联网摸头](body-touch-wifi.md)

2026-12-07 的源码副本通过 13 项检查，记录为 `daily-interaction-_g8kyay1`。同轮复跑圆屏菜单 69 项及表情工作台 48 项和 Chromium 全流程，均通过。独立复核核对了触摸、底座和小智回调的装机来源。CI 配置通过本机检查，托管运行随下次推送。[CI 工作流](../.github/workflows/host-checks.yml)

## N32R16 独立构建记录

- 2026-12-17，增量构建 `build-jbafai0h` 补齐实时动作表的生成记录，记录 0 条警告。App 为 3,680,192 B，分区余 2,463,808 B。两个构建的 App 和 ELF 逐字节相同，因此沿用 `build-ewxjund0` 对应的设备回读和自动回归。生成记录覆盖 19 段表演、148 个姿态和 10 个别名，动作 JSON、生成器和头文件的 SHA-256 均写入构建输入清单。同版自动检查通过，实屏观感与三轮有声问答待主人确认。 [构建报告](../tmp/agent-development/build-runs/build-jbafai0h/report.json) · [同版汇总](../tmp/e3c-live-20261217-wifi-mainline-live/mainline-evidence.json)
- 2026-12-17，源码快照 `clean-source-21a89bb72cb4` 以 3,853 个文件的清单完成校验。回环配对的全量构建 `build-xvgmrh1f` 通过。App 为 3,680,288 B，分区余 2,463,712 B，ELF 为 `948eaa06cc9b…`。构建记录 9 条警告，涉及触摸与视频组件、FFT 段属性和未使用的圆屏变量。ESP-IDF 报 `v5.5.5-dirty`，Git 提交为 `b774170f…`。 [本机构建报告](../tmp/agent-development/clean-source-21a89bb72cb4/tmp/agent-development/build-runs/build-xvgmrh1f/report.json) · [源码清单](../tmp/agent-development/clean-source-21a89bb72cb4/SNAPSHOT-MANIFEST.json)
- 隔离构建与实机配对构建的生成头文件和实际编译的 UDP 派生源码摘要一致。最初安装用的动作头文件采用 CRLF，换行统一为 LF 后与生成结果逐字节相同。本轮归档清单在既有 1,144 项上增加动作 JSON 与生成器，共 1,146 项。隔离构建使用回环配对，App 与 ELF 有独立摘要，用于电脑端全量复验。 [隔离版生成清单](../tmp/agent-development/clean-source-21a89bb72cb4/tmp/agent-development/build-runs/build-xvgmrh1f/procedural-face-generation.json) · [同版实机证据](../tmp/e3c-live-20261217-wifi-mainline-live/mainline-evidence.json)
- 2026-12-07，独立检出以 ESP-IDF `b774170f…` 和按锁校验的原版组件缓存完成全量编译。Windows 工具链报告 `v5.5.5-dirty`，Registry 首次下载待复测。圆屏 79 项电脑端测试、97 项浏览器检查、日常交互 13 项、表情工作台 48 项及其浏览器流程通过。16 MiB 兼容构建 `build-np99zlie` 通过。
- 回环构建 `build-ukj8643c` 与恢复后增量构建 `build-s3_zmhe_` 的 App、ELF 和分区表 SHA-256 一致。故障演练 `build-vohreg80` 保留非零退出码，摘要指到 `alarm_muyu.cc:205`，关键词可展开上下文。
- 实机配对诊断候选 `build-kxrafb0j` 的 App ELF 为 `de0c8cfd4622…`。App 为 4,611,760 B，分区余 1,532,240 B。App 内嵌 ELF 身份、布局、r8、有效配置和六项保护产物通过核对。独立复核检查了构建与安装契约，修正了回环配对生成时两路设备 ID 不一致的问题。
- 2026-12-08，离线安装计划 `e3c-live-20261208-wifi-clean-build` 已核对。设备连接后运行 App 回读、菜单往返、木鱼触控和聆听检查。历史触摸部署复演缺少 11 月 13 日 Flash 快照。[实机验证](display-menu-device.md)
