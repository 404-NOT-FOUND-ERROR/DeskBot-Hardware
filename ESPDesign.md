# ESPDesign

面向 Agent 的 ESP 固件开发规范。从目标体验或可复现的现象出发，用模块 ID 找到实现和验证。Agent 自主选择调查与执行路径，交付保留可复跑的结果。

```mermaid
flowchart TD
    A[描述触发条件与可感知结果] --> B[定位模块 · 状态所有者 · 接口]
    B --> C[复现 · 修改源定义或实现 · 跑专项]
    C --> D{改动进入固件？}
    D -->|是| E[板型预检 · 构建与产物摘要]
    D -->|仅文档 / 电脑工具| F[记录适用的验证结果]
    E -->|需要装机| G[核对目标 · 安装回读 · 保存回退点]
    E -->|候选构建| F
    G --> H[自动观测 · 现场验收]
    H --> F
```

## 协作与执行

用户的目标和授权决定本轮范围。讨论或只读排查给出结论与依据。开发任务可自行研究、比较、规划、实现、补测试并修复工具。方案涉及新的产品取舍、外部发送或不可逆操作时，先核对已有授权，仅就未决事项询问。等待实机或用户反馈时，继续独立可做的工作。

从当前 Git 检出和未提交差异开始。源码与实际编译输入说明实现，设备回执说明装机，现场反馈说明体验。带日期的实验步骤只适用于对应条件。可以用补丁、提交或逐文件合入，保留并行修改。以一项可验证的行为组织改动，做因果判断或性能对照时再隔离变量。

| 任务 | Agent 可以完成 | 交付依据 |
| --- | --- | --- |
| 讨论与诊断 | 搜索源码、比较方案、回放已有记录 | 判断、证据和待验证的假设 |
| 文档与电脑工具 | 修改源头、更新示例、运行相关检查 | 链接、生成结果或受影响的测试 |
| 固件候选 | 联动修改、专项回归、目标构建与产物核对 | 本轮构建编号、组件来源和归档摘要 |
| 实机交付 | 在授权范围内核对设备、安装、回读与自动观测 | 同版现场反馈、缺项与可用回退点 |

[执行示例](artifacts/esp-design/index.html#execution) · [任务规模与执行](DEVELOPMENT.md#任务规模与执行) · [规则体检与迁移](docs/agent-environment-review.md)

## 能力与功能模板

从用户的动作与期望回应出发，查[能力目录](docs/esp-design/capability-plan.json)，沿 `module` 与 `sources` 到[模块登记](contracts/dev-modules.v1.json)定位实现。复用状态所有者，说明输入、输出、占用资源与中断后的去向。遇到客户端能力，区分本体入口与客户端持有的状态。

用 `python scripts/dev-feature.py` 查可运行样板。给定 `memo`、`timer`、`alarm`、`knock` 或 `sip-counter`，用 `show --json` 取实现、状态、事件、资源与验证入口，`preview` 生成完整圆屏预览，`check` 跑本功能的电脑专项。按需用 [draft](DEVELOPMENT.md#从功能样板开始) 起草新功能，沿样板复用代码，按新功能核定存储和验收。

**创作工作台**　接到[想法](artifacts/esp-design/index.html#creator-workbench)后，补全空白的名称和短 ID，用 `python scripts/dev-feature.py --from-idea <文件>` 导入。保留 `idea.json` 作对照，从 `reference.json` 查原行为，在 `template.json` 写新功能。沿所选能力核对状态、资源和中断，补上用户能复现的验收动作。登记并重建指南后，打开原想法试两版，交回新功能的 `check` 报告。[格式与验证](DEVELOPMENT.md#创作工作台)

**离线分享**　用 `python scripts/dev-feature.py <id> share` 导出[功能与高清分层形态](artifacts/esp-design/index.html#feature-share/sip-counter)的版本和依赖。仅分享功能加 `--feature-only`。接收时运行 `python scripts/dev-feature.py --validate-share <文件> --recipe <配置> --json`。按 `differences` 与 `shape.differences` 定位差异，`preview` 通过后使用本机实现。查 `compatible` 和 `recipes` 确认构建条件。形态摘要对应本地资源包，主页渲染方式看所选配置，实际安装查设备回执。[格式与用法](DEVELOPMENT.md#离线分享)

**行为同源**　先找持有状态的 C++ 控制器。备忘录存取和排序、番茄钟启停、闹钟到时和喝水手势由同一份生产代码生成固件与离线 WebAssembly。页面负责显示、转发输入和提供模拟时间或存储。木鱼继续用布局和手势参数驱动预览。[同源范围与测试](docs/display-menu-layout.md#电脑模拟与固件共用行为)

改行为时用相同输入对照原生与 WebAssembly 结果，再跑涉及的浏览器操作。预览读写隔离存档，设备 NVS、真实声画和触感按实际安装版本记录。[快进计时](artifacts/esp-design/index.html#feature-templates/timer) · [闹钟改重复方式](artifacts/esp-design/index.html#feature-templates/alarm) · [试存第九条](artifacts/esp-design/index.html#feature-templates/memo)

以[喝水计数](artifacts/esp-design/index.html#feature-templates/sip-counter)为例，先在模块登记源码与专项，连接场景、页面和预览，再补齐草稿的 `runtime`。运行 `python scripts/dev-feature.py <id> register` 校验并登记声明，再生成指南。样板页由 `sample_pages` 单独登记，随 `offline-ci` 链接。日常工具由 `scenes` 决定顺序。`show --json` 和指南按页面归属和[构建配置](contracts/build-recipes.v1.json)列出可用的 `build_recipes`，样板页展示实机验收计划。

功能在能力目录的 `templates` 中登记一次。接入圆屏实现时填写 `runtime`，引用模块来源键、场景对象及已有专项。触区取自编译后的场景。电脑模拟、生产代码测试和同版实机结果分别记录。沿[八步路线](docs/agent-standardization-roadmap.md#接下来的开发顺序)同步维护[单项演示](artifacts/esp-design/index.html#capabilities)和[组合试用](artifacts/esp-design/index.html#feature-templates/memo)。

## 定位模块

查[改动影响](artifacts/esp-design/index.html#impact)时，用 `python scripts/dev-impact.py --file touch_sensor.cc` 查单个文件，`--capability touch` 展开能力的全部来源，省略参数对照工作树与 HEAD。加 `--json` 取结构化计划。沿 `registrations` 查归属，`references` 查引用行，`scenarios` 查相关动作，`templates` 按场景选测。电脑工具看 `host_checks`。按需执行 `commands`，从源码和构建输入补查 `unmapped`。[用法与范围](DEVELOPMENT.md#查询改动影响)

已知模块可直接运行 `python scripts/dev-module.py <模块ID>`，查询全部模块时省略 ID。登记的接口和专项帮助缩小入口，源码搜索按依赖展开。排查跨模块问题时，从最后一个通过的回执继续追踪。

| 要改的行为 | 模块 ID | 可读的入口 |
| --- | --- | --- |
| 圆屏页面、滑动和备忘录 | `display-menu`、`device-memo` | [布局与页面行为](docs/display-menu-layout.md) · [V1 / V2 对照](docs/round-ui/index.html) · [点阵规范](docs/round-ui/DESIGN.md) |
| 实时眼神、表情过渡和素材替换 | `realtime-face`、`expression-workbench` | [表情管线](docs/expression-pipeline.md) |
| 小智聆听、播报和会话清理 | `xiaozhi-voice` | [语音交接](docs/voice-handoff.md) |
| 触摸、入座、声源眼动和底座转向 | `daily-interaction` | [声源联动示例](docs/voice-gaze-turn.md) |
| 传感器采样与现场判读 | `sensor-lab` | [传感器实验入口](docs/sensor-lab.md) |

[模块登记表](contracts/dev-modules.v1.json)使用 `id`、`name`、`build_profile`、`sources`、`interfaces`、`check`、`history`。模块已有预览、浏览器检查或设备观察时，登记对应的 `preview`、`browser_check`、`observation`。在模块文档中写清触发事件、状态所有者、可见结果，以及超时、取消或离页时的行为。落到生产接口和已有回归后，再补充确实缺失的验证。

交互指南同时展示模块的源码、接口、专项检查、历史记录、预览和设备观察入口。完整来源由登记表读取，常用路径用人能扫读的名称显示。

任务需要交接时，用 `dev-task.py start` 创建运行。`plan` 可提前只读查看。接手后用 `show <运行编号>` 查看结果和 `next_stage`，按 `next_command` 单步继续，或用 `check <运行编号> --batch` 连续完成电脑端阶段。场景预期与检查输入从模块登记读取。 [任务用法](DEVELOPMENT.md#任务预检与接续)

## 运行时与状态所有者

### 在几台设备上接续同一轮专注

从 [Ulemii 跨端契约](contracts/ulemii-focus.v1.json) 查输入、输出、时限与实现，再用[桌边演练](artifacts/esp-design/index.html#ulemii-focus)试一次断线和恢复。[交互与交付说明](docs/ulemii-focus.md) · [愿景与开发进度](docs/ulemii-roadmap.md)。

- 扩展跨端能力先写清执行者、触发、忙时处理和结果。每个动作同时写入 `actions`、交接条目 `handoff` 和来源 `sources`。在离线指南中分别演练正常路径、临时掉线、撤销与过期动作。
- 用 `tests/ulemii_transport.cc` 与 Ulemii 的 Python 连接服务联测串口实现。设备实测记录固件 ELF、安装回读、直接回退、手动观察与动作时间线。独立演练使用临时数据。
- 先从同一会话读回丢失回执的动作。标记与进度版本证明已执行时直接采用最新状态。轮次、版本、阶段均未变化时才用原标记补发一次。遇到新的本地操作，沿用桌上的进度。
- 将 USB 实测写入 `usb_trials`，固定应用提交与固件版本，分别记录暂停、重开和重连的毫秒数。标明暂停来源，分开记录播放器回执、屏幕观察和有声问答。设置 `ULEMII_USB_DEMO` 指向脱敏目录，运行 `node tests/esp-design-ulemii.cjs` 可以逐条核对。

- 同一工作区和应用对应一个操作范围。桌宠身份和固件匹配后才能建立 USB 会话。配对代次、启动标记、轮次和进度版本共同约束写入。
- 语音、圆屏和应用共享 `deskbot_clock::Countdown`。用户按暂停时先检查是否到点。手机与电脑从回执绘制进度，恢复前先读取当前状态。
- 播放沿用现有角色。应用队列在待机主页展示一次开始表情和短字幕，冲突时保留现场声音与画面。洄水镇只在授权后接收已完成的时长。
- 补充动作时一起更新契约、C++ 边界测试和演练。记录模拟结果、同版实机表现与回退依据，公开材料按轮次展示。

客户端持有持续身份、生活、共同记忆和已确认形态。小智主持当轮语音，需要时通过 MCP 查近况或保存主人分享。本体通过 Wi-Fi 上报身体事件，接收表现请求并返回执行结果。[产品数据流](docs/architecture.md) · [身体联网](docs/body-wifi-combined.md)

本体应用持有小智会话，音频任务负责编解码与播放。页面桥接在主页表情 GFX 和工具页 LVGL 之间交接显示权。闹钟、番茄钟与备忘录各自维护状态。C61 底座从 UART 接收角度请求，反馈运动与磁场。跨模块事件要能追到执行结果。 [状态归属](docs/firmware-performance-architecture.md#模块与状态归属) · [外壳确认](docs/shell-installation-confirmation.md)

### 两件事碰在一起时

- [摸头与提醒](artifacts/esp-design/index.html#interaction-policy)从触发时保留页面、待机代次和时间。应用处理队列时核对归属，联网后、发送语音请求前再核对页面、时限与取消状态。轻触和三连触有效 1.5 秒，三连触只上报一次。闹钟和番茄钟共用 5 秒的播报时限。聊天中到点只响提示音，停止或离页撤销待发的播报。
- [聊完看电量](artifacts/esp-design/index.html#standby-power)由本体采样，主页和设备状态查询共用最新读数。待机显示电量和时钟，充电时亮闪电，充满时收起。有效零电量显示 `0`，无效或超过 5 秒显示 `--`。对话和临时通知交还画面时取最新值。
- [交互决策](firmware/body/main/boards/esp_vocat/customer_ui/interaction_policy.h)和[电量判读](firmware/body/main/boards/esp_vocat/battery_state.h)由固件和浏览器 WebAssembly 共用。改规则时同步跑 `daily-interaction`、`display-menu` 和受影响的语音检查。演示使用模拟输入。[12 月 24 日装机记录](docs/baseline-status.md#12-月-24-日实时形态版)中 BQ27220 报告电量 99%，充放电标志均为 0。现场核对数字、实际充电时的闪电与对话后状态栏恢复。

## 声明、复用与硬件边界

- 把变化集中在实际维护的源头。圆屏的位置、触区和事件来自[共享布局 JSON](firmware/body/main/boards/esp_vocat/display-menu-layout.json)，固件与预览使用它的编译结果。实时表情以[流金沙丘动作表](assets/procedural-face/themes/cowboy.json)、[绯夜动作表](assets/procedural-face/themes/vampire.json)、[v3 生成器](scripts/build-procedural-face.py)和[角色栅格绘制器](firmware/body/main/boards/esp_vocat/character_raster.inc)为入口。角色动作经 C++ 播放器与圆屏绘制器进入 RGB565 缓冲，实际扬声器 PCM 经短时采样后驱动口型。构建记录保存角色、生成表和固件输入摘要。
- 复用现有控件、状态和事件接口。一个模块负责写入其状态，跨模块通过已登记的接口传递事件与结果。改变已有字段、默认值或持久化格式时，要核对旧布局、资源包或数据的读取路径。
- 圆屏按钮在 `tool_scenes` 引用 `shared.components`，由场景编译器生成触区与按压参数。固件共用 `deskbot_tool_face::Button`，浏览器共用相同的求值结果。改共享参数时，同时验证备忘录确认、计时操作、取消按压和旧布局迁移。 [共享按钮](docs/display-menu-layout.md#共享按钮组件)
- 从[实机目标配置](firmware/releases/esp_vocat_n32r16/target.json)读取板型、分区和容量。本体使用 32 MiB Flash 与 16 MiB PSRAM。涉及缓存、音频或送屏时，按实际分配能力选内存，分别观察内部 SRAM 低水位、最大连续内部 DMA 块、PSRAM 占用和交互延迟。用同板型、同场景进行前后对照。 [内存与性能口径](docs/firmware-performance-architecture.md)

## 源定义与生成链路

- 圆屏改动先用 `display-menu contract --scene <场景> --object <对象>` 查看求值后的触区、状态和事件。共用组件列出它在其他场景中的引用。用同一份布局修改、预览和生成固件参数，CI 归档完整的工具场景契约。 [交互查询](artifacts/esp-design/index.html#scene-contract) · [契约字段](docs/display-menu-layout.md#查看场景契约)
- 页面从共享场景生成布局头文件，由页面代码处理状态和事件。角色姿态 JSON 生成实时表情表，固件与浏览器工作台共用 C++ 玩家和绘制器。每个角色按自己的动机、节拍、表情与道具演绎同一语义，双语工作台将表演说明和圆屏预览一起呈现。上传的位图动画经工作台编成 DFM1。保留角色源、生成输入、输出和播放器验证入口。表情工作台以同一 SHA-256 指纹关联角色、动作源、编译表、生产绘制源码、语义映射、语音适配和预览产物。 [场景生成](firmware/body/scripts/display_menu_layout.py) · [实时角色工作台](artifacts/round-face-v2/characters.html) · [表情管线](docs/expression-pipeline.md)
- 板型和分区来自目标清单与分区表。变更语音或显示组件时，用构建报告与编译数据库核对实际编入的实现，再按相同配置复跑测试。 [构建命令](docs/agent-development.md#构建) · [语音交接](docs/voice-handoff.md)

## 复现与低噪构建

从最能验证当前假设的入口开始，复现困难时可先查相邻模块、编译输入与历史日志。圆屏可用 `device-memo preview` 或 `display-menu preview --firmware`，跨模块行为可用固定事件回放。运行 `python scripts/dev-module.py <模块ID> check` 后读本轮结果，布局交互按登记的入口加跑浏览器检查。

修改会进入固件时，从仓库根目录执行现有构建入口。`$deskbotWifiProfile` 指向本机配对目录，详细配置见 [构建命令](docs/agent-development.md#构建)。

```powershell
python scripts/idf-build.py recipes
python scripts/idf-build.py doctor --recipe daily
python scripts/idf-build.py build --recipe daily --wifi-profile $deskbotWifiProfile
python scripts/idf-build.py inspect --run <构建编号> --grep '关键词'
python scripts/idf-build.py verify --run <构建编号>
```

`doctor` 核对工具链、芯片和依赖，`build` 记录本次编译的输入和产物，`inspect` 从首个可定位的错误及前后文开始。上下文不足时按本轮编号和关键词检索，原始日志留在运行目录。并行构建和交付时使用本轮编号。

新建环境时，[Agent 依赖](tests/requirements-agent-toolchain.txt)固定 Zig，[固件依赖](tests/requirements-firmware-build.txt)固定镜像工具。预检同时核对当前 ESP-IDF 的版本要求。出现 `dependency` 时，先查该任务的 Python 路径、所需版本和已安装版本。保留原有串口环境，独立配置新构建环境。[试一次预检排查](artifacts/esp-design/index.html#quality-and-proof)

GitHub 的 Windows 作业在独立目录用 `offline-ci` 回环配对。按任务编号查看阶段、首个可定位错误与日志路径，再从归档核对 App、ELF 和分区表。Linux 测试在临时目录重放历史报告，核对报告内容和原件字节。表情转场按资源摘要、动作和时间点对照逐像素参考与优化输出。

遇到 `verification`，先读 `protected_equal` 和 `protected_sha256`，按文件对照[六项保护产物](artifacts/display-clock-e3f9d3/firmware-build-report.json)。N32R16 [启动程序描述](firmware/releases/esp_vocat_n32r16/bootloader_components/deskbot_release/CMakeLists.txt)沿用已验收的版本标签，报告用 `bootloader_idf_label` 记录镜像字段，用 `toolchain.idf.version` 和 `idf_revision` 记录实际编译环境。App 保留实际 SDK 版本。

```mermaid
flowchart LR
    A[干净检出] --> B[固定构建依赖]
    B --> C[Linux 模块与浏览器检查]
    B --> D[Windows N32R16 预检]
    D --> E[offline-ci 回环构建]
    C --> F[测试与契约报告]
    E --> G[App、ELF 与分区核对]
    F --> H[CI 归档]
    G --> H
```

交互指南用 `scripts/build_log.py` 对样例构建日志执行同一诊断器。示例用于说明摘要选择第一条错误，再检索相关上下文的工作方式。每轮交付依据真实构建报告和日志判断。

记录现有报告中的 `profile`、`idf_revision`、`app_elf_sha256`、`artifacts` 与 `app_headroom_bytes`，按改动补读实际组件和生成记录。App 镜像用于回读比对，App ELF 用于和设备 HELLO 对齐。 [构建器](scripts/idf-build.py)

固件任务在创建时选择 `daily`、`diagnostic` 或 `offline-ci`。[构建配置](contracts/build-recipes.v1.json)确定功能和配对方式。接手时读取 `task-xxxxxxxx` 的 `manifest.json`，按尚未通过的阶段继续。任务串起专项、浏览器、预检、构建和归档产物核对，保存每次尝试及对应的构建编号。连续检查遇到失败或输入变化即停，设备事务单独执行。构建进行中可按编号查看当前阶段。

任务按所选场景、执行配置和实际登记的代码、预览及观测输入判断能否接续。历史说明和设计参考由指南单独核对。电脑端检查按需探测已安装的依赖，浏览器检查同时核对进程与结果报告。直接构建和任务构建共用 IDF 解释器选择与预检。 [运行环境与接续](DEVELOPMENT.md#任务预检与接续)

固件输入摘要覆盖本体源码、协议、生成和构建脚本、板级配置与资源。本地配对记录目录和合并摘要。归档保存 App、ELF、分区表和实际编译的替换组件，逐项复核大小与 SHA-256，同时核对配置、App 余量和任务归属。LCD 驱动记录对应的 DMA 缓冲策略，CSI 诊断配置使用启动预留的双槽缓冲。归档文件使用相对路径供下载后复核。

## 自动化检查与设备回执

GitHub Actions 运行模块专项、原生核对、浏览器预览、规范和汇总工具检查。Linux 与 Windows 共用固定的 Agent 构建依赖；Windows 作业安装固定 ESP-IDF 与工具，通过同一任务入口构建 `offline-ci`，并在成功或失败后上传报告和产物。装机后用 USB 查询页面、会话、内存或送屏状态，诊断构建可走触控入口执行固定动作。按设备、开机和请求编号核对回执，现场查看画面、听回复及观察动作。 [CI 定义](.github/workflows/host-checks.yml) · [设备观察](docs/display-menu-device.md)

指南与当前登记的浏览器任务共用[运行时入口](scripts/browser-runtime.cjs)，优先显式配置，复用现有 Playwright 和浏览器。依赖缺失时返回设置线索，检查过程保持已有安装不变。 [环境用法](DEVELOPMENT.md#从规范生成预览)

历史页面与装机记录按当时输入和回执保留。源码继续演进时，用新的来源审查记录串起旧报告与当前版本；历史验收内容保持原样，当前构建从新一轮报告判断。12 月 27 日来源记录覆盖 11 月 29 日发布以来的主线变更，旧报告没有重写。

```mermaid
flowchart LR
    A[历史报告与来源摘要] --> B[对照当前源码]
    B --> C{来源是否变化}
    C -->|没有| D[保留原摘要]
    C -->|有| E[登记前后摘要与变更说明]
    D --> F[当前来源快照]
    E --> F
    F --> G[当前模块回归]
    A --> H[按原输入重放历史记录]
    H --> J[归档脱敏回执与摘要]
    G --> I[CI 汇总当前结果与历史复现]
    J --> I
```

更新来源记录使用 `python scripts/build-publication-20261227.py`。历史文档引用的本机运行回执由 `python scripts/publish-local-evidence.py --check` 核对，副本在发布前清除设备唯一标识、本机路径和网络地址，同时保留来源摘要与副本摘要。完整发布检查使用 `python scripts/check-publication.py`，复核报告来源、历史证据、链接、文件和隐私边界。历史现场记录保持原样，当前模块结果与早期回执分开查看。

追踪单触、三连触开聊或侧向转头时，可用 `daily-interaction trace --scenario <场景>` 查看事件、状态所有者与实际实现。用 `--log`、`--app` 回放同一次触发，按 `--step` 只读取需要的一环。报告保留装机身份、原始日志摘要、行号和首个待查步骤。关联依据采用单次触发窗口，C61 按角度与日志顺序核对，使用独立时钟。现场画面、声音和实际转动在对应步骤补录。 [事件回放](artifacts/esp-design/index.html#interaction-trace) · [采集方法](docs/voice-gaze-turn.md#跨模块事件回放)

## 安装、设备观察与交付

继续已装机的诊断任务，先用 `dev-task.py show <运行编号>` 查看 `verification_next`。`verify <运行编号>` 从本机回执生成检查点。实机接续用 `--live`，采问答加 `--listen <秒数>`。同次开机沿用完整回归和独立问答。重启后保留历史，重新核对同一设备与 App，再采集本次开机的基础、工具与语音记录。`accept` 按开机编号记录用户看到和听到的结果。[接续命令](DEVELOPMENT.md#装机后接着验证) · [试试重启](artifacts/esp-design/index.html#verification)

设备写入先匹配授权、当前配对和回退依据。保留已确认的触摸行为与底座 70° 中位。密钥及配对材料留在本机。从同一设备会话读取 HELLO，核对设备 ID、开机编号和 App ELF。发送诊断动作时再关联请求 ID 与完成回执。被动采集按设备、开机和日志时序回看。涉及写入时，保留安装范围、读回校验、原有 NVS 及对应回退包。小智改动用同版记录核对会话清理、看门狗、编译进固件的 UDP 接收组件和三轮有声问答。 [设备观察](docs/display-menu-device.md) · [语音交接](docs/voice-handoff.md)

交付记录逐项给出适用的源码检查、构建、安装、自动观测与现场验收结果。重启后的复测记录新开机编号。身份对不上时标出最早缺失的证据，保留原始记录。 [同版证据汇总](docs/agent-development.md#同版证据汇总) · [报告生成](scripts/mainline-evidence.py)

### 发布候选与恢复

[试眼神](artifacts/esp-design/index.html#motion-workbench)沿用本体的 C++ 渲染器。改动作时先查共享语义，从导出的 JSON 生成临时姿态表。采用草稿后更新动作源、头文件和预览，复测进入、主体、收尾、打断、取消及追视。[实时形态发布](DEVELOPMENT.md#实时形态发布)

用 `python scripts/release_candidate.py build --task <运行编号>` 导出本机候选，`check --task <运行编号>` 复核来源。核对动作源、生成器、编译头、播放器和情绪映射，再查 App、ELF、资源、看门狗、会话清理和实际编译的 UDP 组件。装机后按事务和开机编号追加回读、自动回归、表情派发、性能与现场反馈。[候选与恢复面板](artifacts/esp-design/index.html#release-candidate)可切换两份归档或导入本机记录。

恢复沿原安装任务，在设备写入授权内运行 `python scripts/dev-task.py recover <运行编号>`。只恢复原 App，保留资源分区与恢复前的 NVS。回执记录原 App 回读、设备身份和新开机编号。按新开机复验工具与语音。`python scripts/build-esp-design.py --check` 核对离线指南与公开快照。

比较页面、音频和显示资源时，用 `display-menu compare` 读取同一设备、同一串口、同一场景套件的两轮独立开机报告。分别观察首次创建与重复进入，保留应用状态、源报告和样本数。内部 SRAM 低水位、连续 DMA 和 PSRAM 余量逐项对照。图上缺少的实测数据标为「待采集」。

同一版本重复测量时，用 `display-menu repeat` 汇总完整回归与独立动作观测。按设备、App ELF、动作、起始状态、控件创建情况和触发来源分组，报告样本数、P50、P95、最大值与来源。原始观测按 SHA-256 去重，防止同一回执经多个检查点汇入后重复计数。 [性能对照与重复测量](artifacts/esp-design/index.html#performance) · [复跑命令](docs/agent-development.md#圆屏性能汇总)

一次三连触现在可以从本体日志追到客户端队列与在线回执。关联键由设备、开机、App ELF 和触发时刻共同组成。回放将 outbox 中对应的一条事件和回执接到同一条时间线上；身份或时刻不合时会显示待核对，不把相邻触摸误认成同一事件。`sync-head-touch.py --export` 只读导出最近 256 条必要事件编号、触发时刻、队列状态和回执摘要，不带本机凭证或其他内容；被省略的历史会标成待核对。联机接收是这项能力的工作条件，队列在短暂断线时保留原编号，服务恢复后重试并以相同回执收敛，不另造离线行为。[交互追踪](artifacts/esp-design/index.html#interaction-trace) · [导出与回放命令](docs/agent-development.md#单次交互与联网回执) · [联网摸头身份](docs/body-touch-wifi.md) · [第二阶段路线](docs/agent-standardization-roadmap.md#接下来的开发顺序)

N32R16 诊断版跑完 `tools`，给 `compare` 加 `--budget`。传入两侧各自的同次开机问答观察，读 `budget.first_issue` 定位原记录。先核对完整性，再看余量与时延。固定 16 步和额外问答分开，首块与整屏分开。对话状态不同或缺样本的动作按提示复测。中断后按 App 与开机编号接续，重启后重新配对当次工具和问答记录。待采项保留原因与来源。[同版示例](docs/firmware-performance-architecture.md#12-月-24-日实时形态实测)可在性能页与历史样例切换。需要自动阻断时使用 `--require-budget`。 [预算定义](contracts/performance-budget.v1.json) · [样本口径](docs/firmware-performance-architecture.md#性能预算)

传感器判读先回放原采样。CSI 按摆位保留静置校准轮，按动作区分伸手、走过桌边和穿过热点与桌宠之间。优先按观察者标记判定新触发，旧记录沿用动作提示。保留时间轴、缺口和排除原因。每次轮换校准都排除当前校准轮，固定阈值另行排除选取样本。用独立动作和静置对照验证命中、漏报与误报。模块的 `preview` 打开回放页面。 [CSI 回放](docs/sensor-lab.md#csi-离线回放) · [输入清单](contracts/csi-replay.v1.json)

定位复测动作时，读 `verify` 输出的 `retest`，按超限、关注、待采处理。检查点的 `retest.actions` 保留全部指标。对话中回主页和停止提醒可用 `--live --focus <动作 ID>` 单独重现。按基线的动作、应用状态、控件创建情况与计时起点核对首块和整屏。独立问答取同次开机累计样本，听感由主人确认。[动作与读数](artifacts/esp-design/index.html#retest) · [复测命令](DEVELOPMENT.md#按动作复测)

## 可视化规则

结构图标出事件、状态所有者、实际实现及完成回执。圆屏预览读共享布局，模块入口读登记表，运行结果从对应报告展示。把可点击的源码与复跑命令放在各自步骤旁。模拟场景标注输入，实机状态标注来源和版本，缺少回执的步骤显示待采集。

每次迭代改变模块入口、共用声明、构建接续、设备验收或性能读法时，同步更新适用的规则与架构指南。沿用户正在做的一件事，展示 Agent 从哪里开始、怎样找到实现、拿什么证明结果。已有演示随真实入口更新。 [备忘录按钮示例](artifacts/esp-design/index.html#agent-demo) · [指南维护](DEVELOPMENT.md#从规范生成预览)

### 示例 · 侧边说话时桌宠转向

```mermaid
flowchart LR
    A[侧边开口] --> B[声源方向 · audio_analysis.cc]
    B --> C[眼动目标 · studio_live_gaze.h]
    C --> D[对应帧送屏完成 · studio_frame_timing.inc]
    D --> E[本体请求底座角度]
    E --> F[C61 接收 · control_serial.c]
    F --> G[现场观察屏幕与底座的顺序]
```

从 `python scripts/dev-module.py daily-interaction check` 复跑现有主机用例。现场先核对声源样本，再看眼动帧与转向请求的时间戳，最后观察底座动作。`lcd_done_ms=0` 对应保底转向，须保留这一分支的结果。现场左右各测一轮。 [设备命令、日志字段与已有证据](docs/voice-gaze-turn.md)

## 接入项目

[AGENTS.md](AGENTS.md) 链接本规范。[DEVELOPMENT.md](DEVELOPMENT.md) 和 [Agent 开发手册](docs/agent-development.md) 提供仓库命令和接续记录。

[架构指南](artifacts/esp-design/index.html)展示产品数据流、运行时分工、源定义、硬件资源和同版验收示例。修改规范或指南输入后，用 `python scripts/build-esp-design.py` 更新页面，用 `python scripts/check-esp-design.py` 核对规范、模块登记和生成结果。

组织方式借鉴 S3 规范中规则、源码和样例的对应关系。声明式场景、低噪构建和设备反馈参考 Mosaico。 [Mosaico 项目工具](https://github.com/esp-mosaico/esp-mosaico-utils)
