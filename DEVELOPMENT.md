# DeskBot 开发规范

[ESPDesign](ESPDesign.md) 记录项目约定。本页提供命令、模块入口与示例。

## 任务规模与执行

小改动可直接跑有关专项。需要交接或构建归档时使用任务编号。调查可从报错、源码、用户操作或历史日志开始，按影响范围展开。一次目标涉及多个模块时，一起完成配套改动。当前工作树、生产接口和回执决定实现与结论。

```mermaid
flowchart LR
    A[用户目标] --> B{本轮交付}
    B -->|讨论与诊断| C[查证与比较]
    B -->|文档与电脑工具| D[修改与相关检查]
    B -->|固件候选| E[专项与构建归档]
    E -->|已授权装机| F[身份与回退核对] --> G[安装回读与现场验收]
```

## 开发流程

| 阶段 | 入口 | 完成条件 |
| --- | --- | --- |
| 找模块 | `python scripts/dev-module.py <模块>` | 找到实际源码、状态负责模块、接口和专项检查。 |
| 查影响 | [`python scripts/dev-impact.py`](#查询改动影响) | 对照工作树，找到共用代码、现场动作与建议复测的模块。 |
| 复现 | 圆屏预览、固定事件回放或已有设备记录 | 写清输入、预期结果和一条关键边界，复现当前表现。 |
| 跑专项 | `python scripts/dev-module.py <模块> check` | 查阅本轮结果。若失败，从摘要定位第一处错误，再展开相关日志。 |
| 构建候选 | `dev-task.py start <模块ID> --recipe <配置>` | 沿同一任务编号核对板型、实际编译组件、App 和 ELF。 |
| 验收 | 模块观测入口与现场观察 | 关联本轮证据。涉及实机时核对设备、App ELF 与开机编号，记录首个缺口及人工观察。 |

构建和验收按改动范围执行。文档及电脑端工具可用现有装机做只读观察。涉及小智语音时，按语音交接核对会话清理、看门狗、实际编译的 UDP 接收代码，并在同一固件上记录三轮有声问答。 [构建与同版证据](docs/agent-development.md) · [语音交接](docs/voice-handoff.md)

## 查询改动影响

你想让它轻轻一碰就笑。改的是 [手势识别](firmware/body/main/boards/esp_vocat/touch_sensor.cc)，先试一次轻触，再试三连触。若改到[共用规则](firmware/body/main/boards/esp_vocat/customer_ui/interaction_policy.h)，还要让闹钟在待机和聊天时各响一次。两处都要判断当前页面和会话是否允许小智开口。

在 [ESPDesign](artifacts/esp-design/index.html#impact) 切换这两处改动，展开引用行和场景，复制复测清单。指南随源码生成。在本地直接查正在改的文件，可以用下面的命令。

```powershell
python scripts/dev-impact.py --file touch_sensor.cc
python scripts/dev-impact.py --file interaction_policy.h --file clock_state.h --json
python scripts/dev-impact.py --capability touch
python scripts/dev-impact.py
python scripts/dev-impact.py --base HEAD~1 --json
```

- 文件可用唯一文件名或仓库相对路径。按能力查询会包含该能力的全部来源。多文件合并时，每个模块的检查只列一次。
- Git 模式默认以 HEAD 为基准，比较当前工作树，包含暂存、未暂存和未忽略的新文件。改名保留新旧两条路径。已移除的登记文件列在 `missing`，登记范围外的文件列在 `unmapped`。
- `registrations` 区分实现、接口、测试输入、预览和观察工具。`references` 在登记的 C/C++ 源文件中反查双引号包含，优先同目录，再取唯一匹配的路径后缀，每个引用方保留一条最短路径。宏、编译条件与实际编入的文件由构建报告核对。
- `capabilities` 是文件直接对应的能力，`via_includes` 是固件引用方对应的能力。`scenarios` 从场景步骤和补充来源找到复测动作，`related` 标出一起观察的能力。`templates` 只沿直接能力或样板文件查一层组合，用 `runnable` 区分可运行功能和场景建议。
- `host_checks` 单列开发工具、指南与来源快照的检查。`commands` 给出电脑检查计划。实际结果看每条命令产出的报告。语音、动作与屏幕表现沿用同版验收记录。

新增场景时，在[模块登记表](contracts/dev-modules.v1.json)写好 `capabilities` 和 `trace_steps[].source`。补充文件可用 `impact_sources` 引用当前模块的源码或接口键。功能组合沿用[能力库](docs/esp-design/capability-plan.json)的声明。用 `python scripts/build-esp-design.py` 更新离线指南。

## 任务预检与接续

以备忘录的满容量场景为例，`start` 会生成计划并返回 `run_id`。把编号交给下一位 Agent，就能接着检查。想先看板型、源码、接口和场景预期时，可用 `plan` 代替 `start` 只读预览。

```powershell
python scripts/dev-task.py start device-memo --scenario memo-capacity
python scripts/dev-task.py check <运行编号> --batch
```

`show <运行编号>` 显示 `next_stage`、结果与单步命令。`check` 跑下一阶段，`check --batch` 连续执行剩余电脑端检查，直到完成、失败或输入变化。每一步保留日志。重试沿用已通过的步骤，输入变化后按 `show` 提供的命令创建新一轮，旧记录可回查。

连续检查适用于尚未关联设备的 `host` 和 `firmware` 任务。设备事务用单阶段入口。任务摘要跟踪选中的场景、检查配置、源码、接口、专项、执行用的预览与观测文件。改模块名称、历史索引、设计参考或其他场景可继续原任务。新增依赖写入模块的 `check_inputs`。指南校验单独检查导航链接。

模块专项优先复用当前 Python。登记 `check_python_imports` 后，入口会先试导入。缺依赖时按解释器版本查找已有的 `tmp/agent-development/python<主次版本>-host-deps`，Windows 还可复用 IDF Python。可用 `DESKBOT_HOST_PYTHON` 指定解释器，`DESKBOT_HOST_PYTHONPATH` 指定补充目录。显式路径有误时直接报错，补充路径仅在测试子进程中生效。新环境按[主机依赖](tests/requirements-body-facts-validation.txt)准备。浏览器检查同时核对退出码与本轮报告的 `result`。

Windows 直接运行 `idf-build.py doctor/build` 和通过任务构建时共用 `preflight-deskbot-toolchain.ps1 -Mode IdfPython` 选择解释器。构建沿用工具版本、目标芯片与依赖锁校验。`recipes`、`inspect`、`verify` 和 `analyze` 可从普通终端运行。

涉及固件时，在创建任务时选择构建配置。日常与诊断配置传入本机配对目录。 [配置源头](contracts/build-recipes.v1.json)

| 配置 | 功能与配对 |
| --- | --- |
| `daily` | 全实时表情、帧时限调度和日常工具，使用本机设备配对。 |
| `diagnostic` | 日常功能加 USB 固定触控与送屏观测，使用本机设备配对。 |
| `offline-ci` | 诊断功能和自动生成的回环实验配对，用于本机和 CI 的构建与产物核对。 |

```powershell
python scripts/dev-task.py start realtime-face --recipe offline-ci
python scripts/dev-task.py start device-memo --scenario memo-capacity --recipe diagnostic --wifi-profile $deskbotWifiProfile
python scripts/dev-task.py check <运行编号> --batch
```

`check --batch` 依次完成模块专项、已登记的浏览器检查、`doctor`、`build` 和 `artifact-check`。任务记录保存每次尝试与准确的构建编号，产物核对读取该轮归档。固件任务同时计算板级源码、协议、构建脚本、配置、资源和本机配对摘要。输入发生变化时创建新一轮。

记录保存在 `tmp/agent-development/task-runs/<运行编号>/manifest.json`。在 ESPDesign 的「定位模块」选择这份文件，可以看到阶段状态和证据入口。在「构建候选」可以选择配置并复制创建命令。装机后另有同版验收记录。 [架构指南](artifacts/esp-design/index.html#workflow) · [实机证据](docs/agent-development.md#同版证据汇总)

### 装机后接着验证

桌宠已经装好诊断版，问答可以晚些再测。用原任务编号查进度。在 [ESPDesign](artifacts/esp-design/index.html#verification) 打开同一份 `manifest.json`，可以查看本次开机的结果，也可以模拟重启后哪些步骤需要重做。

```powershell
python scripts/dev-task.py show task-rxni81y_
python scripts/dev-task.py verify task-rxni81y_
```

`show` 读取任务。`verify` 复核归档构建、安装回读、基础 5 步及同次开机的工具 16 步，在本机保存检查点。相同输入沿用已有检查点。预算规则更新后，重新执行 `verify` 即可用原始样本重算。`result` 表示任务阶段结果，`verification_next` 指出下一步，`acceptance` 记录现场验收。

| 现场情况 | 继续方式 |
| --- | --- |
| 已有本机报告 | 用 `--display-report` 选择本次安装的工具报告，可多次传 `--observation` 追加独立问答。用 `--baseline-report` 和 `--baseline-observation` 指定同机另一次开机的对照样本。 |
| 回到桌边 | `python scripts/dev-task.py verify task-rxni81y_ --live --listen 300` 核对 USB、设备和 App，补齐缺失的诊断步骤，再开启 300 秒观察。看到 `Listening` 后开始问答，观察窗口可设为 12 至 600 秒。 |
| 设备已重启 | 保留装机回执和回退点。把上一轮观察和现场反馈归档，重新连接并采集新开机的 5 步、16 步和问答。设备或 App 换了时，先找到与它匹配的任务。 |
| 需要复测工具 | `--live --rerun-tools` 重新走完整的 16 步。途中断开时，下一次 `--live` 从工具回归开始，同次开机已核对的问答仍可用。 |
| 收到现场反馈 | `accept <运行编号> --boot-id <本次开机编号> --screen-status <状态> --voice-status <状态>` 分别记录画面和三轮听感。状态取 `pending`、`passed` 或 `failed`。 |

检查点目录包含 `report.json`、可用的 `performance-summary.json` 和 `performance-comparison.json`。先看 `budget.first_issue`，再沿 `source` 找到当时的动作。固定工具路线中的播报与独立问答分开统计。[判断逻辑](scripts/dev_task_verify.py) · [采样口径](docs/agent-development.md#同板性能预算)

### 按动作复测

先执行第一行，查看本机记录里的动作、目标状态和样本缺口。其余三行各自独立，按需要选择。每次从主页待机开始。

```powershell
python scripts/dev-task.py verify task-rxni81y_
python scripts/dev-task.py verify task-rxni81y_ --live --listen 300
python scripts/dev-task.py verify task-rxni81y_ --live --focus listening-menu-back
python scripts/dev-task.py verify task-rxni81y_ --live --focus reminder-stop
```

- 看到 `Listening` 后连问两句，点脸结束，再点脸开聊问第三句。观察字幕、首尾和续听，回主页看电量与时钟。
- 复测回主页时，Agent 开聊并打开木鱼。看到 `waiting for speaking` 时说一句话，小智开口后 Agent 返回主页。
- 复测停止提醒时，Agent 启动一分钟测试计时，等到时播报再点停止。两条路线都按基线选择触发状态，并核对回到待机。

目标状态等待窗口为 45 秒。超时或断线时，失败记录留在该次运行目录。先让桌宠回主页再重试。若已重启，先用 `--live` 完成本次开机的检查。在 [ESPDesign](artifacts/esp-design/index.html#verification) 读取任务的 `manifest.json`，选择动作和指标查看基线、上次和本次读数。[复测判定](scripts/performance_retest.py)

## 规则如何维护

新增约定先写明适用任务和实际依据。长期接口、硬件条件和用户偏好进入 ESPDesign，实验步骤随对应版本保留。项目内可逆工作由 Agent 自主推进，发现过时假设时修正其维护源，并验证受影响的工具和示例。环境复核记录见[本轮体检](docs/agent-environment-review.md)。

## 改动写在哪里

| 改动 | 维护入口 |
| --- | --- |
| 模块源码、接口、测试或设备工具 | [模块登记表](contracts/dev-modules.v1.json)与对应代码。新增入口时，核对 Agent 能从登记表找到它。 |
| 圆屏布局、样式、触区和事件 | 共享布局 JSON 与 360 × 360 预览。新增控件时，先查共享场景和现有控件，核对浏览器与固件是否使用同一参数。 [圆屏布局](docs/display-menu-layout.md) |
| 表情动作、过渡和资源 | 从 `realtime-face` 或 `expression-workbench` 定位描述、生成和安装入口。用现有预览核对完整动作、途中切换、取消和返回待机。 [表情管线](docs/expression-pipeline.md) |
| 调整页面、音频或渲染的内存路径 | 按实机目标核对内部 SRAM 低水位、连续 DMA 空间和相关交互延迟。PSRAM 与内部内存分别取样。 [固件架构](docs/firmware-performance-architecture.md) |

调整圆屏对象前，可以只读取它的场景契约。输出包含求值后的矩形、事件、状态和共用组件引用。布局副本通过 `--layout` 指定，完整结果通过 `--output` 保存。 [字段与摘要](docs/display-menu-layout.md#查看场景契约)

```powershell
python scripts/dev-module.py display-menu contract --scene memo --object cancel
python scripts/dev-module.py display-menu contract --scene timer
python scripts/dev-module.py display-menu contract --output tmp/agent-development/display-menu-contract.json
```

单触、三连触开聊和侧向转头共用回放入口。用同版日志追踪其中一次触发，报告把阶段结果对应到源码、日志行和设备身份。 [交互回放](docs/voice-gaze-turn.md#跨模块事件回放)

```powershell
python scripts/dev-module.py daily-interaction trace --scenario touch-chat
python scripts/dev-module.py daily-interaction trace --scenario touch-chat --step listening
python scripts/dev-module.py daily-interaction trace --scenario touch-chat --log '<本体 serial.log>' --app $deskbotApp --output tmp/agent-development/touch-chat-trace.json
```

## 从源码提炼规范

样式数值从 CSS 或布局数据读取，行为规则从生产接口、状态处理和同版观察归纳。每项约束保留实现路径、适用设备和验证入口。说明页承载设计意图，实际参数沿用运行时代码，设备结论引用对应构建与报告。

| 约束范围 | 当前实现源头 | 预览与验证 |
| --- | --- | --- |
| 圆屏位置、样式与事件 | `display-menu-layout.json` 与 `display_menu_layout.py` | 固件预览、浏览器交互检查、USB 触控与送屏观察 |
| 表情动作和过渡 | `motion.json`、动作生成器与生产渲染器 | 动画预览、C++ 播放器测试、同版表情回归 |
| 模块责任与接口 | `dev-modules.v1.json`、协议 schema 与固件接口 | `python scripts/dev-module.py <模块> show/check` |
| 硬件边界与构建条件 | `target.json`、分区表和 `build-recipes.v1.json` | 同一任务的预检、构建报告与归档产物核对 |
| 实机状态 | USB 设备观察器和模块专属采集器 | 同设备、同 App ELF、同 boot ID 的串口报告和现场观察 |

## 从功能样板开始

打开[离线指南](artifacts/esp-design/index.html#feature-templates/timer)即可试用。重新生成预览时，使用 Zig 0.15.2。可用 `python -m pip install ziglang==0.15.2`，也可以用 `DESKBOT_ZIG` 指向现有编译器。重放对照还需要 Node.js 和本机 C++ 工具链。

喝完一杯水，在[喝水计数](artifacts/esp-design/index.html#feature-templates/sip-counter)轻点一下。要给点按加上声音和波纹，可以参考[木鱼](artifacts/esp-design/index.html#feature-templates/knock)。需要小智和圆屏一起维护记录，就从[备忘录](artifacts/esp-design/index.html#feature-templates/memo)开始。页面里的「用这个样板做新功能」可以把想法和代码入口一起复制给 Agent。

```powershell
python scripts/dev-feature.py
python scripts/dev-feature.py knock show --json
python scripts/dev-feature.py knock preview
python scripts/dev-feature.py knock check
python scripts/dev-feature.py timer preview
python scripts/dev-feature.py alarm check
python scripts/dev-feature.py sip-counter preview
python scripts/dev-feature.py sip-counter draft --id lap-counter --name "记圈" --request "每跑一圈点一下，误点能减一圈。"
```

| 命令 | 产物与用途 |
| --- | --- |
| `show` | 默认打印开发说明。`--json` 供 Agent 读取源码路径、事件、触区和状态归属。 |
| `preview` | 在 `tmp/agent-development/features/<id>/` 生成 `index.html`、`feature.json`、`README.md`。圆屏从对应页面启动，可滑动离开再返回。 |
| `check` | 运行模块中选定的电脑专项，输出独立目录与 `report.json`。浏览器交互用下方 ESPDesign 检查，实机观察按版本记录。 |
| `draft` | 在 `tmp/agent-development/feature-drafts/<id>/` 新建 `template.json`、`reference.json` 和开发说明。前者承载新需求，后者留作样板对照。相同 ID 的草稿保留原文件。 |
| `register` | 用 `python scripts/dev-feature.py lap-counter register` 校验并追加草稿。重复 ID 或缺少实现时保留原目录。 |
| `share` | 将已登记功能的[离线清单](#离线分享)写入 `tmp/agent-development/features/<id>/<id>.share.json`。带 `--json` 时直接输出清单。 |

新功能先写清发生了什么、谁持有状态、怎样取消和验收。接好页面、模块来源、场景、预览与测试后，在草稿的 `template.json` 补齐 `runtime`。`register` 核对所用能力、源码入口、存储键、事件和测试，写入[能力目录](docs/esp-design/capability-plan.json)。登记后即可用 `show`、`preview`、`check`，按下方步骤生成 ESPDesign。命令行和离线页共用[模板解析器](scripts/dev_features.py)。

- `page` 对应布局的页面 ID，`scene` 对应工具场景。`source`、`owner`、`entries`、`shared` 引用[模块登记](contracts/dev-modules.v1.json)里的来源或接口键。模块可用 `preview_feature` 指定默认样板。
- `bindings` 和 `events` 分别指向场景对象的数据绑定和回调。`parameters` 从工具主题取值。触区按共享布局求值，电脑试用与完整预览共用绘制、手势和素材。
- `state`、`cancel`、`resources` 与 `try` 解释运行方式。持久化功能用 `storage` 标明 NVS 命名空间和键。`checks` 引用模块的测试文件或 `文件::类.方法`。新增行为先接入实现、预览器和相应用例。

### 创作工作台

打开[创作工作台](artifacts/esp-design/index.html#creator-workbench)。先敲一次木鱼，再切到喝水计数。两边都能轻点和滑开，喝水多了一个「减一杯」，杯数也有自己的存档。右侧可以沿所用能力回查源码。

点「做个新功能」，写下想法，选一个能试的动作。可以增减能力，补上希望怎样验收。圆屏此时演示参考样板。直接复制给 Agent，或填好名称和短 ID 保存到本机。打开保存的文件即可继续，刷新页面会清空暂存内容。

例如，想把喝水计数改成记圈，保存的 `lap-counter.idea.json` 如下。

```json
{
  "schema": "deskbot.feature_idea/v1",
  "base": "sip-counter",
  "id": "lap-counter",
  "name": "记圈",
  "request": "每跑完一圈点一下，点多了能减一圈。",
  "capabilities": ["screen", "cup-count"],
  "check": "点两次，拖开一次，再减一次，最后是 1 圈。"
}
```

在仓库根目录运行 `python scripts/dev-feature.py --from-idea lap-counter.idea.json`。导入器从本地目录解析 `base` 和所选能力，核对短 ID 与已有功能。草稿保存在 `tmp/agent-development/feature-drafts/lap-counter/`，同名目录保留原内容。按草稿的 README 完成实现、登记和指南生成。再次打开原想法时，工作台会按 ID 找到登记的功能，展示原定验收、实际动作和两版预览。

| 在工作台打开 | 能看到的结果 |
| --- | --- |
| `python scripts/dev-feature.py sip-counter check` 输出的 `report.json` | 功能、模块、专项清单和版本相符时显示电脑结果。版本摘要来自功能声明、共享布局、登记的实现文件和测试文件。示例附[喝水计数的 8 项电脑检查](docs/esp-design/sip-counter-check.json)。 |
| 同模块任务的 `manifest.json` | 按模块和构建配置查看阶段与日志。已核对设备、App、安装计划及开机编号的检查点可继续查看复测动作。实屏和听感见同版现场记录。 |

### 离线分享

在[分享作品](artifacts/esp-design/index.html#feature-share/sip-counter)里点两次「喝一杯」。勾选「附上配套形态」，下载作品清单。在另一份同版指南里打开，杯数从零开始。点「试播分层表情」，在动作中途换个心情。回到分享页切换构建配置，日常版可以在电脑上试用喝水页，CI 回环构建会把这一页编进固件。

```powershell
$shareFile = python scripts/dev-feature.py sip-counter share
python scripts/dev-feature.py --validate-share $shareFile --recipe offline-ci --json
python scripts/dev-feature.py --validate-share $shareFile --recipe daily --json
python scripts/dev-feature.py sip-counter share --feature-only --json
```

[清单生成器](scripts/feature_share.py)从功能目录、共享布局、[板型目标](firmware/releases/esp_vocat_n32r16/target.json)、[分区表](firmware/releases/esp_vocat_n32r16/partitions.csv)与[构建配置](contracts/build-recipes.v1.json)提取公开字段。功能 ID 定位本机实现，接收方逐项比对版本、模块、能力、圆屏、板型、分区和构建开关。

| 分享选择 | 清单 | 接收方看到什么 |
| --- | --- | --- |
| 功能与配套形态，默认勾选 | `deskbot.feature_share/v2` | 用 `shape` 对照本机角色、母版与圆屏画布、动作、播放能力和资源包。点击[分层预览](artifacts/layered-face-20261124-r8/index.html)试播。 |
| 仅功能，取消勾选或加 `--feature-only` | `deskbot.feature_share/v1` | 继续使用原有功能清单，沿用自己的形态。 |

形态来自表情工作台登记的 [r8 报告](artifacts/layered-face-20261124-r8/report.json)。生成时读取 8 MiB 资源镜像，核对包内角色和 DFM1 动作。480 × 480 母版适配到 360 × 360，共 29 个表情语义。动作文件 2,218,897 B 已计入资源包 3,993,973 B，分区余 4,394,635 B。`binary_sha256`、`package_sha256`、`image_sha256` 分别对应动作、有效包和完整分区镜像。

浏览器读取生成指南时的校验结果。修改功能或素材后重新生成指南。命令行每次重读本机文件。`shape.matched` 表示形态同版，`shape.differences` 列出差异字段，`shape.compatible` 核对目标与资源配置。主页沿用构建配置的渲染方式，三个现有配置均启用全实时表情。

| 接收结果 | 下一步 |
| --- | --- |
| `preview=true`、`compatible=true`，退出码 0 | 本机同版，所选配置收录这页。可执行本机的 `preview` 和 `check`。实际 App 余量随本次构建核对。 |
| `preview=true`、`compatible=false`，退出码 1 | 电脑可试用，查 `recipes` 选择构建配置。喝水计数在 `daily` 下就是这种情况。 |
| `preview=false` | 退出码 1 时按 `differences` 定位差异。版本有变化时用 `received_revision` 对照本机版本。能力有变化时用 `capability_delta` 查看双方各自多用到的能力。退出码 2 时按 `error` 检查文件或补齐本机登记。 |

省略 `--recipe` 时取作品支持的首个配置。清单只传引用和构建条件，源码、形态资源、预览和专项由接收方的项目提供。配对、NVS 存档、固件和回退点归各自设备。安装状态以同版设备回执为准。

### 实时形态发布

在[试眼神](artifacts/esp-design/index.html#motion-workbench)选 Cowboy 或 Vampire，再选「开心」，中途换「惊讶」，也可以取消、追视和模拟扬声器口型。两个 v3 角色使用同一组 29 个语义，各有 27 段表演，Dust Trail 有 247 个姿态点，Crimson Night 有 248 个。困倦沿用疲惫动作并循环，疲惫播完回待机。网页与 C++ 固件使用同一套角色栅格和嘴部跟随代码。

先把 `deskbot-motion.json` 放在本机工作目录，在项目根目录运行下面的命令。生成器会创建临时输出目录。

```powershell
python scripts/build-procedural-face.py --input deskbot-motion.json --output tmp/agent-development/draft/studio_procedural_motion.h --summary-json tmp/agent-development/draft/motion-summary.json
```

决定采用后，把草稿合入[动作源](assets/procedural-face/motion.json)。运行生成器更新项目头文件，再用回环配置验证。把 `start` 返回的 `run_id` 代入后续三条命令。

```powershell
python scripts/build-procedural-face.py
python scripts/build-procedural-face.py --check
python scripts/build-theme-previews.py
node tests/round-face-characters.cjs
node tests/round-face-speech-browser.cjs
python scripts/dev-module.py xiaozhi-voice check
python scripts/dev-task.py start realtime-face --recipe offline-ci
python scripts/dev-task.py check <运行编号> --batch
python scripts/release_candidate.py build --task <运行编号>
python scripts/release_candidate.py check --task <运行编号>
```

在[发布页](artifacts/esp-design/index.html#release-candidate)导入 `tmp/agent-development/task-runs/<运行编号>/release-candidate.json`。对照动作源、生成器、编译头、播放器和情绪映射。更新动作后[重新生成指南](#从规范生成预览)。`offline-ci` 使用回环配对，保留独立构建记录。[电脑构建](docs/esp-design/release-offline-20261224.json)与[装机归档](docs/esp-design/release-candidate-20261224.json)分别提供示例。

| 阶段 | 原任务如何接续 |
| --- | --- |
| 准备实机 | 用 `python scripts/dev-task.py start realtime-face --recipe diagnostic --wifi-profile $deskbotWifiProfile` 创建配对任务。完成 `check --batch` 后，用 `attach-device <运行编号> --baseline-run <原安装目录> --rollback-edition <原构建编号> --port <头部端口>` 关联原设备。 |
| 授权安装 | 按 `show` 的提示逐次运行 `check <运行编号>`。核对设备、配对、App 和资源摘要，保存回退点后写入 App，再查回读和重连。资源发生变化时另走[配套资源安装](docs/expression-pipeline.md)。 |
| 现场验收 | 用 `verify <运行编号> --live` 对齐开机和工具回归。回主页后运行 `python scripts/face-sequence.py <运行编号>`。随后按[装机后接着验证](#装机后接着验证)采集三轮问答和现场反馈，再导出本任务的候选记录。 |
| 需要恢复 | 在原设备授权范围内运行 `python scripts/dev-task.py recover <原安装任务编号>`，只写原 App。回读核对 App、资源区和恢复前的 NVS，再核对启动身份。中断后查看原任务日志，沿同一恢复事务接续。完成后重新导出记录，按新开机编号复测角色、菜单、备忘录、闹钟、语音和底座。 |

[模拟恢复测试](tests/test_dev_task_device.py)在安装后向模拟 Flash 的 NVS 区写入测试标记，再恢复原 App，核对标记与资源区。现场验收时，打开备忘录确认最近的记录仍在。结果记入[同版记录](docs/baseline-status.md#12-月-24-日实时形态版)。

### 复现行为差异

在[番茄钟](artifacts/esp-design/index.html#feature-templates/timer)暂停后快进，或在[闹钟](artifacts/esp-design/index.html#feature-templates/alarm)选择单次并启用。点「到下一次提醒」，预览会推进到最近一次到时。完整预览可以在不同页面同时启用计时和闹钟。

[编译入口](scripts/build-preview-wasm.py)把备忘录和其他控制器分别编译成两个模块，随 HTML 内嵌。生成器把中间文件放在本轮临时目录。单独排查时用 `python scripts/build-preview-wasm.py --target tools` 或 `--target memo`。前者提供计时、闹钟和喝水动作，后者提供模拟 NVS、提交结果与启动快照。

`python -m unittest tests.test_preview_controllers tests.test_device_memo` 对照原生 C++ 和 WebAssembly 的固定输入。前者覆盖倒计时回绕、重复方式、稍后提醒和手势取消，后者核对每步记录、顺序、提交次数及快照字节。页面操作用 `node tests/esp-design-browser.cjs` 和 `node tests/esp-design-face-browser.cjs` 验证。完整菜单先执行 `python scripts/dev-module.py display-menu preview --firmware`，再执行 `node tests/display-menu-layout-browser.cjs`。

## 从规范生成预览

[能力地图与功能模板](artifacts/esp-design/index.html#capabilities)从[能力目录](docs/esp-design/capability-plan.json)生成。能力引用模块 ID 和来源键，模板引用能力 ID，页面沿登记表解析真实文件。编辑[路线表](docs/agent-standardization-roadmap.md#接下来的开发顺序)同步更新八步路线图。修改后按下方命令生成和检查。

能力的 `demos` 按「情境按钮、预期回应、示意姿态」填写。优先选择能看出差别的情境，如待机和对话中到时。姿态可选 `smile / listen / left / right / look / still`。每项能力至少关联一个场景，模板用 `existing` 写实测或实现范围，`next` 写目标，`check` 写能复现的验收动作。浏览器检查双向跳转和交给 Agent 的说明。

指南跟随工作方式和可观察能力更新。局部改动按影响维护相关内容。读者先看到桌宠表现，再沿图解打开对应源码、复跑命令和结果。改动已经有演示时，在原处更新。新增链路或观测方法时，补上最能说明它的一段操作。

状态与事件名称沿用生产接口。预览、测试和图解引用同一份布局、模块登记和报告字段。展示运行状态时写明来源及适用版本。模拟复现、串口观测和现场反馈分别记录。

共享按钮演示读取场景编译结果。控件契约可按场景和对象查询，并显示共用位置及对应命令。跨模块回放以固定输入运行生产日志解析器，展示事件、源码和首个待查步骤，也可导入本机完整报告。同版安装示例标明任务、构建和验收记录。性能图读取对照 JSON，随报告显示样本数与缺项。公开示例保留一份带来源的历史摘录，离线打开即可复现。 [指南示例](artifacts/esp-design/index.html#agent-demo) · [契约查询](artifacts/esp-design/index.html#scene-contract) · [事件回放](artifacts/esp-design/index.html#interaction-trace)

指南用深藏蓝开场、白底技术区和浅色数据强调。卡片与按钮用 4 px 圆角，代码、版本和测量值用等宽排版。全页渐变集中于开场的分隔线，图表颜色始终与文字和值一起出现。交互响应沿用缓出动效，并尊重系统减少动态效果的设置。 [Together AI DESIGN.md](https://getdesign.md/together.ai/design-md)

更新模板、规范或示例后，运行以下命令。浏览器检查覆盖交互、报告回放和窄屏布局。

```powershell
python scripts/build-esp-design.py
python scripts/check-esp-design.py
node tests/esp-design-browser.cjs
node tests/esp-design-face-browser.cjs
```

指南、圆屏、表情工作台与 CSI 回放共用 `scripts/browser-runtime.cjs`。它优先读取 `DESKBOT_PLAYWRIGHT_MODULE`，随后查询普通 Node 模块与项目已有的两处 `tmp/` 安装。浏览器优先读取 `DESKBOT_BROWSER_EXECUTABLE`，兼容旧的 `DESKBOT_BROWSER_PATH`，再复用配套 Chromium 或 Windows 已装的 Edge／Chrome。已有安装可直接运行上面的命令。首次配置可沿 CI 中固定的 Playwright 安装方式，或显式指定已有路径。用 `node --test tests/browser-runtime.cjs` 检查发现规则。

表情工作台专项还需要所选 Python 中的 Pillow，版本见 `tests/requirements-body-facts-validation.txt`。复用本机依赖目录时，确认其 Python 版本一致，再通过该进程的 `PYTHONPATH` 引入。浏览器运行时的发现与 Python 图像依赖分别处理。

## 样例 · 从侧边开口

主人从桌宠一侧说话，曾看到眼睛转向自己。沿 `daily-interaction` 可以定位方向滤波、送屏回执和底座角度接口，也可以复跑声源与眼动的回归。需要验收先看后转时，用同一装机各采一轮左侧与右侧，记录眼睛与底座的方向和动作先后。 [声源联动流程](docs/voice-gaze-turn.md)

规范以 `AGENTS.md` 为入口，日常命令与历史记录见 [Agent 开发入口](docs/agent-development.md)。文档结构参考 [Together AI DESIGN.md](https://getdesign.md/together.ai/design-md)，构建和设备观察参考 [Mosaico 项目工具](https://github.com/esp-mosaico/esp-mosaico-utils)。
