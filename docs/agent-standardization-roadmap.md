# DeskBot Agent 开发标准化

从用户想做的事选择开发路径。Agent 可以直接查实现、运行专项或创建可接续的任务。交付实机版本时，用同一候选的构建、安装和验收记录说明结果。备忘录是第一个能验证真实存取的页面样板。 [开发入口](agent-development.md) · [当前管线](firmware-performance-architecture.md#后续开发管线)

12 月 12 日的 `build-85znzbpb` 已将共享表盘、木鱼和形象工作台的主要对象、状态、触区与事件接入布局 JSON。97 项圆屏专项、103 项浏览器检查、15 项日常交互、语音看门狗单测和同版 34 步实机自动回归通过。四种工具首开完整刷新从 320.9–365.9 ms 降至 101.6–165.2 ms，五张背景预生成使用 1,296,000 B PSRAM，菜单初始化增加约 0.54 s。 [场景用法](display-menu-layout.md#工具场景与背景资源) · [性能对照](firmware-performance-architecture.md#2026-12-12--工具场景与背景预生成实测)

12 月 24 日，[实时形态诊断版 `build-ef17oq_6`](baseline-status.md#12-月-24-日实时形态版)已完成安装回读、基础 5 步、工具 16 步和 12 次表情派发。[回环版 `build-ba95yjw7`](esp-design/release-offline-20261224.json)独立完成电脑构建。打开[发布页](../artifacts/esp-design/index.html#release-candidate)，可以逐项对照两份记录。

```mermaid
flowchart LR
    A[模块登记] --> B[场景 JSON]
    B --> contract[按对象查询契约与共用位置]
    contract --> C[浏览器预览与交互检查]
    contract --> D[生成固件参数]
    C --> E[专项回归]
    D --> E
    E --> F[32 MiB 候选构建]
    F --> G[安装回读与真机回归]
    G --> H[发布说明与 CI]
```

## 2026-12-27 · 阶段 3.0 · 干净构建与回归边界

Agent 构建依赖已集中到 `tests/requirements-agent-toolchain.txt`。Windows CI 使用独立 ESP-IDF 目录、回环配对和同一任务入口，完成 N32R16 预检、构建、产物检查与候选清单。电脑端任务 `task-0qk5zhwj` 的构建 `build-4lxnknmu` 与候选归档均通过；本轮没有写入设备。19 项 USB／Wi-Fi 测试、166 项 Agent 和模块测试、ESPDesign 与实时表情浏览器流程也通过。

全量套件跑完 1,355 项后，发现 9 项旧工作台产物复现不一致、3 项旧源码边界测试和 5 项历史锚点检查失败。它们属于 11 月发布记录和更早实验的来源追踪，原记录继续保留。12 月 27 日的来源审查把发布快照更新、历史回放、当前模块回归分开展示。旧报告沿当时输入重放，当前源码变化逐条保存前后摘要和原因。275 条文档回执链接现已指向 210 份仓库内证据副本，总量约 8 MB。公开副本去掉设备唯一标识、本机路径和 Wi-Fi 地址，清单同时保留原件摘要与副本摘要。完整发布检查恢复通过。[主线 34c7b03 的三项 CI](https://github.com/404-NOT-FOUND-ERROR/DeskBot-Hardware/actions/runs/52688976819) 已通过，覆盖 Linux 检查和 Windows 独立构建。

[构建与专项结果](agent-development.md#n32r16-独立构建记录) · [任务记录](../artifacts/agent-evidence/2026-12-27/agent-development/task-runs/task-0qk5zhwj/manifest.json) · [产物归档](../artifacts/agent-evidence/2026-12-27/agent-development/task-runs/task-0qk5zhwj/release-candidate.json) · [当前源码审查](../artifacts/publication-20261227/source-review.json)

## 2026-12-30 · 工程可复现性 · 从一次失败找到复查入口

点开[CI 与验收](../artifacts/esp-design/index.html#quality-and-proof)，选「试着排查一次预检失败」。同一个任务里，表情专项已经通过，构建却停在启动前。输入 `esptool`，能看到 ESP-IDF 要求的版本、当时安装的版本和今天使用的依赖清单。切回「编译出错」，再看 Agent 怎样找到具体的源码行。

切到「启动程序有差异」，看看编译结束后还有哪几步。第一次干净构建里，启动程序和原版一样长，版本标签却少了六个字节。沿着原始报告找到标签来源，单独重编一次，15,504 个字节全部吻合。

三条检查路线分别核对模块行为、历史记录和固件产物。Linux 在临时目录重放 E1.20，直接对照聆听条的 50 帧绘制结果。Windows 使用独立工具链和回环配对，归档核对六项保护产物。当前分层表情保留 87 个采样点，逐一核对参考画面和优化输出。[复测与来源](agent-development.md#构建与历史回放排查)

### 第三阶段 · 从一句想法到桌宠行为

以「专注时安静陪我，摸它时朝我笑一下」为例。先查清计时、触摸、表情和语音分别由谁负责，再组合一次可以体验的回应。

| 顺序 | 开发方向 | 创作者可以怎样验证 |
| --- | --- | --- |
| 3.0 | 工程可复现性与 CI | 从干净检出复跑电脑检查，核对固件产物。前期记录中的「阶段 3.1 来源审查」归在此项。 |
| 3.1 | 跨模块影响分析 | 从一次触摸改动找到牵涉的能力、共用源码和要复测的动作。 |
| 3.2 | 行为模板 | 沿用主页，定义什么时候回应、让谁接管、什么时候恢复。 |
| 3.3 | 统一桌宠模拟 | 快进专注时间，在说话时摸头，观察画面和语音的先后顺序。 |
| 3.4 | 运行时参数 | 临时调整回应时长，对照前后效果再决定是否保存。 |
| 3.5 | 资源预估与回归 | 对照预计开销、固件大小和实测的显示、语音与内存表现。 |
| 3.6 | ESPDesign 创作流程 | 从原始想法回到预览、改动、验收与恢复记录。 |
| 3.7 | 安静陪伴 | 在书桌上试一轮完整专注，观察打断、取消和结束后的恢复。 |

### 3.1 · 一次摸头，哪些地方要一起试

在[改动影响](../artifacts/esp-design/index.html#impact)里选「只改摸头手势」，先看轻触时的表情，再试三连触开聊。切到「改共用规则」，清单里多了番茄钟和闹钟。点开源码引用，能看到手势和提醒怎样经由 `interaction_ticket.h` 走到同一份判断。

Agent 和离线页面使用同一个索引。工具从模块登记和真实引用行找到代码，再从场景、能力和样板里取复测动作。可以先查一个文件，也可以在收尾时对照整次 Git 改动。[查询命令与覆盖范围](../DEVELOPMENT.md#查询改动影响)

下一步进入 3.2。沿用这份来源和复测清单，给「专注时摸摸它」定义回应时机、中断和恢复。

## 标准化里程碑

截至 12 月 12 日，圆屏设计 2.1 已覆盖五个工具。工具场景与主页资源索引各有明确入口，备忘录动态列表继续由现有存储控制器创建与更新。下表用于检查场景描述、真机工具与发布说明的覆盖度，后续批次按当前固件管线安排。 [备忘录验收记录](device-memo.md#验收记录) · [圆屏布局与预览](display-menu-layout.md)

| 阶段 | 进度 | 结果与下一步 |
| --- | --- | --- |
| 1. 番茄钟场景 | 已接入 | JSON 声明布局、状态与事件，浏览器和固件共用求值结果；按钮场景覆盖表盘与计时交互。 |
| 2. 木鱼与形象工作台 | 已接入 | 木鱼、形象主页、外壳识别和档案页的对象、触区与事件进入场景描述；USB 固定触控同步读取控件矩形。 |
| 3. 背景资源生命周期 | 已接入并实机测量 | 五种背景启动时预生成，RGB565 上限 1,296,000 B PSRAM。首开降低，启动初始化增加约 0.54 s。重复轮次继续观察性能稳定性。 |
| 4. 备忘录样板 | 实机已验证 | 共用场景已走通布局、浏览器、固件触区、待办完成和小智查询。删除与重启读取随下轮恢复场景补采。 [同版验收](baseline-status.md#12-月-18-日圆屏工具版) |
| 5. 构建与实机闭环 | 本机已验证 | 构建、安装、同版回归和人工观察可回查。圆屏模块可以生成性能汇总，新增 CI 作业步骤待 GitHub 执行。 [开发入口](agent-development.md#圆屏性能汇总) |
| 6. 任务预检与接续 | 备忘录试点通过 | 从模块登记生成任务单。两种满容量行为通过 9 项主机测试和 38 项浏览器检查。新进程凭运行编号接续到浏览器阶段，指南能回放任务记录。 [任务演示](../artifacts/esp-design/index.html#workflow) |
| 7. 显式构建配置与 CI | 日常与回环构建通过 | 三种配置由同一清单读取。全实时表情与小智语音任务走通预检、编译和归档核对。指南可选择配置、查看首条错误与检索日志。托管运行待采集。 [本轮记录](agent-development.md#12-月-20-日构建配置与任务接续) |
| 8. 同一任务的设备闭环 | 同版实机已验收 | `task-vxziy1y5` 关联设备身份、安装回读、重连、观察与回退。主人确认画面和三轮有声问答，任务人工验收为 `passed`。 [同版状态](baseline-status.md#12-月-20-日任务闭环日常版) |
| 9. 共享控件试点 | 装机与自动观测通过 | 15 个工具按钮共用固件入口。指南里的备忘录按钮从实际布局生成。现场体验待确认。 [共享按钮演示](../artifacts/esp-design/index.html#agent-demo) · [该版安装回执](baseline-status.md#12-月-21-日共享按钮版) |
| 10. 性能对照 | 历史报告已回放 | 从两轮独立开机比较首次进页、复用、内存和音频。指南能按首块或整屏查看，也能导入本地报告。 [性能对照](../artifacts/esp-design/index.html#performance) |
| 11. 场景契约查询 | 主机与浏览器验证通过 | 覆盖 9 个场景、58 个对象，按页或按对象查看触区、状态与事件，沿引用列表找到共用组件影响的页面。CI 已配置完整契约归档。 [交互查询](../artifacts/esp-design/index.html#scene-contract) |
| 12. 跨模块事件回放 | 主机与浏览器验证通过 | 单触、三连触与转向共用入口，查询状态所有者、源码和日志回执，报告指出首个待查步骤。指南支持固定输入与本机报告，历史实机日志导入已通过。 [事件回放](../artifacts/esp-design/index.html#interaction-trace) |
| 13. Agent 工作环境与规则 | 电脑端已验证 | 133 项项目回归与 9 项运行时检查通过。备忘录任务连续完成 10 项主机和 40 项浏览器检查，N32R16 工具链预检通过。规则与技能按影响接续，人工验收缺项保持待确认。 [评估与迁移](agent-environment-review.md) · [执行方式](../artifacts/esp-design/index.html#execution) |
| 14. 能力地图和功能样板 | 电脑端已验证 | 14 项能力与 7 个组合可以互查。备忘录与木鱼共用功能声明、预览和专项入口，覆盖待办满额、取消删除和拖动取消敲击。[圆屏试用](../artifacts/esp-design/index.html#feature-templates/memo) · [创建草稿](../DEVELOPMENT.md#从功能样板开始) |
| 15. 独立功能样板 | 电脑检查与回环构建通过 | [喝水计数](../artifacts/esp-design/index.html#feature-templates/sip-counter)从木鱼草稿起步，复用番茄钟的背景和共用按钮，独立计数与存储。当时共 15 项能力、8 个组合、3 个可试样板。 |
| 16. 行为同源与电脑模拟 | 电脑对照与回环构建通过 | 15 项能力可组成 10 个示例，其中 5 个可操作。备忘录、番茄钟、闹钟和喝水计数共用生产行为。[试用与来源](display-menu-layout.md#电脑模拟与固件共用行为) |
| 17. 跨模块交互与资源调度 | 电脑检查与回环构建通过 | 16 项能力、11 个组合、5 个可操作样板。可试[聊天时到点](../artifacts/esp-design/index.html#interaction-policy)和[聊完看电量](../artifacts/esp-design/index.html#standby-power)，查看触发、回应、取消与恢复。 |
| 18. 性能预算与自动回归 | 实机自动回归通过，预算待补采 | [主页电量版](baseline-status.md#12-月-22-日主页电量版)完成 5 步和 16 步。实测对照有 29 项通过、19 项待采，可在[性能页](../artifacts/esp-design/index.html#performance)逐项查看。 |
| 19. 实机验证接续 | 电脑端与装机记录回放通过 | 同一任务保存基础检查、工具回归、独立问答和预算进度。重启后按新的开机编号接续。[实测与模拟重启](../artifacts/esp-design/index.html#verification) |
| 20. 按动作复测 | 电脑端与装机记录回放，现场待采 | [复测清单](../artifacts/esp-design/index.html#retest)将 19 项待采指标合并为三组。两条工具路线能按基线状态分别重现，原始 16 步保留。 |
| 21. 创作工作台 | 电脑与浏览器验证通过 | [木鱼到喝水计数](../artifacts/esp-design/index.html#creator-workbench)可切换试用。五个样板可起草和重开想法，按功能版本核对专项，沿模块任务查看复测动作。 |
| 22. 离线功能分享 | 电脑与浏览器验证通过 | 五个样板可[导出清单并重新试用](../artifacts/esp-design/index.html#feature-share/sip-counter)。接收方能核对板型、容量与构建配置，版本变化时可对照两边的能力。 |
| 23. 配套形态 | 离线清单与本机试播 | [分享作品](../artifacts/esp-design/index.html#feature-share/sip-counter)可以附上高清分层角色。指南和命令行核对同一份资源引用，显示容量和差异。 |
| 24. 实时形态发布 | 电脑端已验证 | 用固件的 C++ 渲染器[试播 29 个语义](../artifacts/esp-design/index.html#motion-workbench)，覆盖完整表演、换情绪、取消、追视和草稿生成。 |
| 25. 构建与安装证据 | 回环构建和装机自动回归通过 | [候选记录](../artifacts/esp-design/index.html#release-candidate)按任务追踪动作、语音、产物、回读、性能和验收。实屏与三轮问答待验。 |
| 26. 同版恢复 | 模拟 Flash 验证通过 | [恢复流程](../DEVELOPMENT.md#实时形态发布)只写原 App，核对原设备、资源分区、运行中的 NVS 和新开机。真实设备保留当前版。 |

## 接下来的开发顺序

先让创作者看见桌宠能做什么，再让 Agent 把这些本领组合成新功能。以现有 S3 版本、360 × 360 圆屏、实时表情、小智语音和 C61 底座为起点。第一阶段已完成 01 至 07 和 08.1、08.2、08.5 至 08.7 的电脑端工作。08.3 跨版本分发、08.4 自由组合暂缓。现场进度沿各版回执查询。

| 顺序 | 方向 | 创作者的体验 | 完成依据 |
| --- | --- | --- | --- |
| 01 | 能力库与系统分层 | 点开一项本领，看到触发、回应、状态归属和可用条件。 | 将现有实现整理成可查询的能力接口，列出依赖、资源、取消和回执，逐项连接源码与验证。 |
| 02 | 统一功能模板 | 把几项能力组成新功能，用一个入口启动开发。 | 从备忘录抽取模板，用喝水计数走通新功能的草稿、实现、登记、预览和检查。 |
| 03 | 行为同源与电脑模拟 | 在电脑上试交互，能快进、重启和复现异常。 | 用同一组输入逐步核对备忘录、番茄钟、闹钟和喝水计数的原生 C++ 与 WebAssembly 结果。 |
| 04 | 跨模块交互与资源调度 | 说话、摸头、切页和到时提醒相遇时，回应依然自然。 | 表情、语音、菜单和底座明确占用、打断、恢复与超时，复跑并发用例。 |
| 05 | 性能预算与自动回归 | 加一个功能后，看得出画面和声音受到什么影响。 | 从同板型实测建立预算，自动对比首帧、音频、内部 SRAM、连续 DMA 和 PSRAM。 |
| 06 | 实机自主验证 | Agent 自行复现和排查，主人感受真实画面、动作与听感。 | 串起授权范围内的设备操作、观察、修正与复测，构建、回读、回退和现场反馈对应同一版本。 |
| 07 | ESPDesign 与创作工作台 | 从一句想法进入预览，再查看改动和实际验证结果。 | 工作台沿用每一步维护的能力和模板数据，串联编辑、预览、差异与证据。 |
| 08 | 功能与形态分享 | 把喜欢的本领和样子带到另一台兼容桌宠。 | 验证导出、依赖与容量检查、安装、恢复，保留接收方自己的身份、配对和存档。 |

**01 和 02 现在能试到哪里**　在[能力地图](../artifacts/esp-design/index.html#capabilities/timers/1)里切换聊天和待机，看看番茄钟到时小智什么时候会开口。进入[备忘录](../artifacts/esp-design/index.html#feature-templates/memo)勾掉一条待办，再到[木鱼](../artifacts/esp-design/index.html#feature-templates/knock)试试轻点和拖动。试试[喝水计数](../artifacts/esp-design/index.html#feature-templates/sip-counter)，点两次、拖开一次、减一杯。这几个样板通过同一个[开发入口](../DEVELOPMENT.md#从功能样板开始)查源码、启动预览、运行电脑检查和创建新功能草稿。

```mermaid
flowchart LR
    A[创作者描述一次交互] --> B[选样板并起草新需求]
    B --> C[接入状态、事件与检查]
    C --> D[register 核对实现并登记]
    E[模块登记和共享布局] --> F[解析功能]
    D --> F
    F --> G[ESPDesign 单页试用]
    F --> H[Agent 查实现与运行专项]
    F --> I[完整圆屏预览]
```

**02 的结果**　喝水计数从木鱼起草，使用独立的页面、手势和存档。登记后，Agent 的命令行、ESPDesign 试用和完整圆屏预览都读取同一份声明。[实现与试用](display-menu-layout.md#喝水计数样板)

回环构建 `build-0yk141zd` 通过归档核验。圆屏菜单 137 项检查含喝水专项 7 项，小智语音 17 项电脑检查均通过。日常版保留六页，喝水页的实屏、触摸和断电恢复留待上机验证。

**03 的结果**　在[备忘录](../artifacts/esp-design/index.html#feature-templates/memo)试存第九条，模拟丢失回执后重启读回。在[番茄钟](../artifacts/esp-design/index.html#feature-templates/timer)暂停后快进，在[闹钟](../artifacts/esp-design/index.html#feature-templates/alarm)改成单次，看看响过后开关是否关闭。[喝水计数](../artifacts/esp-design/index.html#feature-templates/sip-counter)让手指滑开再回来，看看数字还在不在原处。

[回环构建](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-sib3f8iq/report.json) `build-sib3f8iq` 已通过八项归档产物核对。App 3,691,104 B，分区余 2,452,896 B。小智语音电脑专项 17 项通过，实际编译的 `deskbot-display/esp_udp.cc` 摘要为 `b53f8600…37d33`。本轮为离线回环版，设备继续使用原装版本。安装回读、回退点、实屏与三轮问答随下次装机记录。

**04 的结果**　在[交互演示](../artifacts/esp-design/index.html#interaction-policy)里，试试番茄钟到点时你还在和小智聊天，或连网时已经点了停止。再看[聊完回主页](../artifacts/esp-design/index.html#standby-power)，把电量计从充电中切到已充满。两处演示分别复用固件的交互决策和电量判读。

[回环构建](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-2yejd45a/report.json) `build-2yejd45a` 通过八项产物核对。App 3,694,336 B，分区余 2,449,664 B。电脑端通过[日常交互 40 项](../artifacts/agent-evidence/2026-12-27/agent-development/module-checks/daily-interaction-xv2265sr/report.json)、[圆屏 139 项](../artifacts/agent-evidence/2026-12-27/agent-development/module-checks/display-menu-ouu3iqds/report.json)、[语音 21 项](../artifacts/agent-evidence/2026-12-27/agent-development/module-checks/xiaozhi-voice-s9drhdo4/report.json)和圆屏浏览器 115 项检查。实机结果见[同版记录](voice-handoff.md#交互调度与主页电量)。

**05 的结果**　性能预算已经接到 16 步工具回归、表情送屏、语音与内存报告。第二阶段先给同版重复测量建立分布入口，按设备、App、动作和起始状态聚合 P50、P95、最大值及证据来源。12 月 24 日实时形态版的木鱼打开已有 5 个有效样本，P50 为 84.121 ms，P95 为 110.356 ms；现在能看见中位表现和尾部波动，也能过滤同一回执的重复引用。[本轮记录](firmware-performance-architecture.md#同版重复测量入口) · [性能复跑命令](agent-development.md#圆屏性能汇总)

**第二阶段 · 2.1 同版性能分布已完成**　完整回归与独立动作按设备和 App ELF 汇总 P50、P95、最大值及来源，重复回执只计一次。木鱼打开的五次有效样本已进入性能视图。[样本报告](esp-design/performance-repeat-20261224.json)

**2.2 单次交互追踪**　三连触回放现可与只读导出的客户端 outbox 对接。设备、开机、固件摘要和触发时刻四项都相同，才会把队列事件连到这一次手势；再用稳定事件编号查看是否收到了在线回执。ESPDesign 已展示各环节状态、状态所有者和可复跑命令。现有 outbox 是电脑端 USB 观察队列；固件直接 HTTPS 队列由 2.3 联测单独覆盖。USB 观察器仍固定绑定 11 月已测固件摘要 `234334de…`，12 月 24 日当前装机为 `d36e1b91…`，两者没有合并成新的实机事件报告。[回放与示例](../artifacts/esp-design/index.html#interaction-trace) · [导出步骤与版本边界](agent-development.md#单次交互与联网回执)

**2.3 联网闭环**　联网入档按在线能力验收。电脑端联测覆盖 TLS 接收、回执丢失后的原编号重试、服务重开后的去重，以及摸头记录只入档一次。短暂断线时本机队列保留事件并重试，服务恢复后复用同一事件编号与回执。断网期间显示待送达，不提供另一套离线交互。固件工作台追加了本机环回 HTTP 联测，模拟服务已收事件但客户端没拿到回执的情况，验证退避后重发原事件并收敛到单条回执；另有 TLS 与存档事务测试。本轮电脑端 22 项 Python 及 6 项 Node 联测通过。客户端 Phase 6 工作树尚有未提交改动，合并后复跑。本轮没有新增真机在线采样，因此实机传输和现场体验沿用既有同版记录。[队列与回执规则](body-touch-wifi.md)

在[性能对照](../artifacts/esp-design/index.html#performance)里，点开一个值得复测的动作。能看到它在哪种状态下发生、等了多久、和上次差多少，以及采样来自哪一步。16 步工具、表情送屏和三轮问答一起出报告。内存按固定路线和说话状态分开，语音单独取同次开机的问答。 [预算依据](firmware-performance-architecture.md#性能预算) · [命令](agent-development.md#同板性能预算)

**06 的第一步**　离开桌前，桌宠已经跑完工具回归。回来时，Agent 先看它有没有重新开机。还在同一次开机就接着听问答，重启过就重新采集这一轮。主页电量版的 41 份输入报告已生成[验证检查点](../artifacts/esp-design/index.html#verification)，48 项预算与原记录逐项一致。[接续方法](../DEVELOPMENT.md#装机后接着验证)

**06 的第二步**　同样从木鱼页回到主页，上次小智正在说话，这次它在听。打开[复测清单](../artifacts/esp-design/index.html#retest)，两次触发时的状态和耗时并排显示。等它再次开口，Agent 就能在相同条件下重走这一段，再看首块和整屏的变化。[如何复测](../DEVELOPMENT.md#按动作复测)

**07 的结果**　写完一页，喝口水，顺手点一下。想起刚才已经记过了，还能减一杯。在[创作工作台](../artifacts/esp-design/index.html#creator-workbench)里，切换木鱼和喝水计数，试试同一次轻点怎样带来不同的回应。写下一句新想法，交给 Agent。功能登记后再打开原想法，试两版、对照验收动作、查电脑专项和同版记录。[怎样接手](../DEVELOPMENT.md#创作工作台)

**08 的第一步**　朋友想试试喝水计数。打开[功能清单](../artifacts/esp-design/index.html#feature-share/sip-counter)，她看到的杯数从零开始。换成日常配置，圆屏还能点，右侧会告诉她喝水页目前随回环版构建。[接收与核对](../DEVELOPMENT.md#离线分享)

**08 的第二步**　她也喜欢这双眼睛。分享时勾选「附上配套形态」，一份清单就能对照功能和角色。她可以在本机[试播分层表情](../artifacts/layered-face-20261124-r8/index.html)，看到资源包占了多少空间。想沿用自己的表情，就单独分享功能。[版本与容量](../DEVELOPMENT.md#离线分享)

**08.5 · 试眼神**　她想看看桌宠笑到一半听见动静，会怎样回头。在[实时预览](../artifacts/esp-design/index.html#motion-workbench)把开心切成惊讶，移动鼠标看它追视。改好颜色和镜像，导出动作，Agent 就能生成同一份固件姿态表。

**08.6 · 看版本**　打开[发布页](../artifacts/esp-design/index.html#release-candidate)，先看电脑构建用了哪一套动作，再切到装机记录，看 12 次派发、实测内存和待补的问答。沿[生成命令](../DEVELOPMENT.md#实时形态发布)也可以导入自己的任务。

**08.7 · 留住刚记的事**　换回上一版时，刚写的备忘也要留下。[模拟 Flash 测试](../tests/test_dev_task_device.py)在安装后向 NVS 区写入测试标记，再恢复原 App，核对标记与资源区保持一致。已装机版保留 `build-jb9zw_oc` 的直接回退点。

**第一轮检验**用备忘录验证存储和语音共用状态，用侧向声源验证眼动和转向的先后。专注陪伴作为新功能设想，验证模板能否跨领域复用。场景说明触发条件和可感知的结果，角色在聚形域的选择由客户端负责。

设计参考 [Mosaico 产品模板](https://github.com/esp-mosaico/mosaico-idea-sdk/tree/d154582d2110588acea65f331c779a64f3460f3e/examples/product_template) 与 [电脑端共用控制器](https://github.com/esp-mosaico/esp-mosaico-utils/tree/6dd96954673960832a04c0d0b315a72cff4a69e6/mosaico-tools/templates/hello_world/components/app_hello)。[八步路线图](../artifacts/esp-design/index.html#roadmap)从本表生成。

### 并行跟进的实机与 CI 事项

1. 接续实时形态版 `task-rxni81y_`，按设备身份、App 与开机编号关联三轮问答和工具回归。实屏核对表情快切、眼动与底座、电量、充电变化与对话后状态栏恢复。
2. 下一次推送后核对托管 CI，查看圆屏契约、模块专项、浏览器和 N32R16 构建的归档结果。
3. 沿同一台设备、同一套场景采集新一轮首开、复用和语音时序，在指南中对照内部 SRAM、连续 DMA 和 PSRAM。实屏回传按调试需求接入。
4. 用同一装机分别采集一次单触、三连触与侧向转头，回放到 ESPDesign。以首个待查步骤安排现场验证，继续补齐客户端入档与断网恢复的事件关联。

迁移使用现有 LVGL／GFX 和 ESP-IDF 工具链。实机观察使用 USB 状态、固定触控、送屏日志及实屏抽查。阶段进度见架构文档。 [现有模块与工具](agent-development.md) · [圆屏真机验证](display-menu-device.md) · [当前管线](firmware-performance-architecture.md#后续开发管线)

以当前实机版做性能对照。收到新的场景改动后，在 360 × 360 预览核对浏览器点击、LVGL 控件和 USB 回归触点一起跟随。用独立测试数据继续覆盖备忘录删除、满容量和重启读取。[当前管线](firmware-performance-architecture.md#后续开发管线)

下一批用摸头、实时表情、语音与底座联动验证跨模块开发。从 `daily-interaction` 找到输入、状态与用例，用主机回放复现手势和声源边界，再按同一事件追踪表情首帧、会话与底座动作。真机用实际轻触、开口和观察起转核对传感输入及物理表现。 [交互验收与开发入口](firmware-performance-architecture.md#用第一批交互检验-agent-开发闭环)

## 圆屏新版规范接入

以 [圆屏设计 2.1](round-ui/design-v2.1.html) 的 360 × 360 原型为准。原型确定版式、素材和交互。布局 JSON 把对应坐标和样式交给固件和电脑回归预览。

1. 直接预览五页原稿。以备忘录验证图标标题、底部色晕、待办行和外沿滚动弧。正文滚动、点击完成及长按删除用现有存储，容量仍为八条。[备忘录列表需求](device-memo.md#列表版需求)
2. 按原稿重建番茄钟与闹钟的共享表盘，再接木鱼与形象工作台。把计时及提醒状态、木鱼声音、角色与外壳识别接到实际设备服务。
3. 复用低噪构建、USB 诊断和回读，用同一组操作对照首次进页、轮巡后内存、连续 DMA 块和送屏耗时。实屏验收覆盖切页、语音、响铃和唤醒，截图能力放在末尾。
4. 用同一 App 记录构建、安装、回退和三轮有声问答，随后把页面开发示例更新到 README 和 CI。[语音交接](voice-handoff.md)

固件从主页进入工具。五个工具按备忘录、番茄钟、闹钟、木鱼、形象工作台的原稿顺序接入。闹钟的多个时刻与重复方式接到实际提醒记录后再显示。形象工作台的实时和档案读数来自识别服务的当前采样和登记快照。

## 备忘录验收样例

说「在桌宠备忘录里记下周六带充电线」，从木鱼再滑一页即可查看。保存两条后删除一条，断电重开，再用小智查询留下的那条。容量先按 8 条、每条 128 字节 UTF-8，实机记录当前 NVS 的写入余量。[接口与验收](device-memo.md)
