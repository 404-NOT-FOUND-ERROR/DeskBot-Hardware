# DeskBot Hardware

[English](README.en.md) · 简体中文

**让一个会带着后续回来的伙伴，住进你的书桌。**

DeskBot 是一套面向 Agent 开发的 ESP 桌宠系统。客户端让同一个体在奇幻世界里持续生活，接住现实中的见闻、关系和偶然选择。桌宠固件把这些生活变成声音、字幕、表情、眼神、触摸回应和底座动作。角色想换一种形态时，工作台负责预览、编译、安装和恢复，换壳后记忆与关系继续延伸。

## 先看它怎样工作

桌宠从一次很小的相处开始。你在桌边说了一句话，它听见、看向你、回答，然后把这次经历留在共同的生活里。以后某个现实见闻折射到它的世界，可能成为一个新的喜欢，也可能长成一个想换上的形态。

```mermaid
flowchart LR
    reality[现实输入与主人交流] --> client[客户端 · 生活与记忆]
    client --> recent[经历 · 偏好 · 愿望]
    recent --> body[桌宠本体 · 感知与表达]
    body --> voice[声音 · 字幕 · 表情 · 眼神 · 动作]
    voice --> shared[下一次相处]
    recent --> studio[制作工作台 · 预览与编译]
    studio --> shell[外壳与角色资源]
    shell --> confirm[主人确认安装]
    confirm --> body
```

桌宠本体、客户端和制作工作台各自拥有清晰的状态边界，又通过统一的生活记录和事件回执接在一起。它们共同组成一段可以继续的生活。

## 三个入口

| 入口 | 你会看到什么 |
| --- | --- |
| [ESPDesign 可视化工作台](artifacts/esp-design/index.html) | 能力地图、场景契约、功能样板、性能预算、发布记录和 Agent 执行路径 |
| [当前主线](docs/project-mainline.md) | 当前固件、客户端、表情和实机证据正在推进什么 |
| [开发规范 ESPDesign.md](ESPDesign.md) | Agent 查询模块、复用状态所有者、构建、安装和验证的统一规则 |

### 和 Ulemii 一起专注

在手机上说「帮我做一个 25 分钟的阅读专注钟」。桌上的 Ulemii 笑了，圆屏亮起一行小字。接电话时，在圆屏上按暂停。等你回来，电脑还停在刚才那一秒。

[试试三端接续](artifacts/esp-design/index.html#ulemii-focus) · [怎样接入](docs/ulemii-focus.md) · [愿景与开发进度](docs/ulemii-roadmap.md)

### 试一双新眼睛

在 ESPDesign 的实时表情工作台里，从「开心」切到「惊讶」，再切到「聆听」，看同一个播放器怎样处理进入、动作主体、途中换情绪和收尾。调整后的动作会写入同一份声明，电脑预览与固件构建读取同一条资源链路。

[![ESPDesign 实时表情工作台](docs/images/espdesign-motion.png)](artifacts/esp-design/index.html#motion-workbench)

**双角色实时表演** · [打开离线工作台](artifacts/round-face-v2/characters.html) · [创作流程与测量](docs/characters.md)

同一个「搞怪」，绯夜放出蝙蝠却被吓了一跳，流金沙丘抛接雪茄险些失手。角色共享语义和语音输入，各自保留动作节拍与道具。打开「模拟说话」，看同一句声音怎样带动眼睛、嘴角和胡梢。接入本体时，按[固件表情技能](.agents/skills/deskbot-firmware-face/SKILL.md)核对动作表版本、口型、局部刷新和语音。

[![绯夜与流金沙丘的双角色动态对照](https://raw.githubusercontent.com/404-NOT-FOUND-ERROR/Real-time-ESP-reaction-workspace/main/artifacts/round-face-v2/duet.gif)](https://github.com/404-NOT-FOUND-ERROR/Real-time-ESP-reaction-workspace/blob/main/README.zh-CN.md)

### 看见从素材到设备的链路

![DeskBot 表情制作、角色编辑、设备连接与发布链路](docs/images/expression-pipeline.svg)

表情工作台、角色编辑、设备连接、发布和恢复都留在同一个可追查的流程里。每次安装都关联构建产物、设备身份、开机编号、回读结果和回退点。

## 当前主线

当前主线基于 ESP32-S3 N32R16，使用 360 × 360 圆屏、16 MiB PSRAM、C61 底座和小智语音。实机基线 `build-ef17oq_6` 通过了安装回读、基础 5 步、工具 16 步、12 次表情派发和三轮语音验收。

V2 把时间写成点阵，让进度沿着圆屏边缘走。打开交互样机，可以和当前固件使用的 V1 柔光风格对照。

![圆屏设计的六个示例](docs/round-ui/dials.png)

[圆屏设计 · 试用 V2 点阵与 V1 柔光](docs/round-ui/index.html) · [迁移规范](docs/round-ui/DESIGN.md)

| 能力 | 当前状态 |
| --- | --- |
| 日常工具 | 备忘录、闹钟、番茄钟、木鱼和形象工作台共用场景声明与控件契约 |
| 表情系统 | 实时表情播放器保留左右眼独立时序，支持换情绪、取消、追视和底座联动 |
| 语音链路 | 小智负责中文识别、对话和发声，固件负责会话清理、看门狗、字幕和设备表现 |
| Agent 工作流 | 从能力登记、电脑预览、专项检查、构建，到安装回读和同版实机证据贯通 |
| 性能观察 | 48 项预算中 45 项通过，3 项进入下一轮复查，当前没有待采指标 |

性能面板会保留木鱼整屏刷新耗时和两组音频缺帧补偿记录，方便下一轮沿同一动作继续测量。所有现场结论以[基线状态](docs/baseline-status.md)和[同版性能记录](docs/firmware-performance-architecture.md)为准。

## Agent 如何高效开发

DeskBot 把项目的结构、行为和证据放在 Agent 能快速读取的位置。

1. **能力登记**　模块声明触发、回应、状态所有者、资源、取消和回执。
2. **场景同源**　布局 JSON 同时服务固件绘制、电脑预览和浏览器检查。
3. **功能样板**　从备忘录、木鱼或番茄钟起草新能力，沿用已有控件、存储和测试入口。
4. **精简构建**　工具链预检、实际编译文件核对、首条错误提取和产物摘要都进入任务记录。
5. **同版验收**　构建、安装回读、设备身份、开机编号、自动回归、实屏和三轮问答对应同一个版本。

从[开发入口](DEVELOPMENT.md)开始，沿[标准化路线](docs/agent-standardization-roadmap.md#接下来的开发顺序)查看每一步如何在 ESPDesign 里可视化。

## 下一段旅程

接下来会把工程能力继续推向桌边体验。

- 让摸头、声源眼动、表情、语音和底座转向沿同一次事件互相接上。
- 让断网、重连、睡眠、唤醒和长时间运行都能留下可回查的生活记录。
- 用一个新的陪伴功能检验 Agent 从一句想法到多模块交付的完整路径。
- 让客户端把外界见闻、自主选择和后续经历带回桌边。
- 让角色愿望经过形象工作台、外壳制作和主人确认，最终拥有可以触摸的形态。

完整愿景见[产品愿景](docs/product-vision.md)，用户旅程见[理想体验](docs/deskbot-ideal-journey.md)。

## 历史档案

较早的 E3f-9d.7 验收、分层表情接入和发布快照继续保存在[2026-11-29 发布记录](docs/publication-20261129.md)与[表情接入档案](docs/layered-face-integration.md)中。它们为当前主线提供时间线和回退依据。

## 快速开始

```powershell
# 查询模块、接口、资源和测试
python scripts/dev-module.py device-memo check

# 预检 ESP-IDF 与目标板型
python scripts/idf-build.py doctor --recipe daily

# 运行电脑端回归
python scripts/run-offline-checks.py
```

固件使用 ESP-IDF 5.5.5，具体依赖见 [firmware/body/README.md](firmware/body/README.md)。设备写入由一个进程独占串口，安装记录会保存身份核对、回读、回退点和同版验收结果。

## 目录

| 目录 | 内容 |
| --- | --- |
| `firmware/body` | ESP32-S3 固件与板型配置 |
| `firmware/base` | C61 底座协议与历史增量 |
| `protocol` | 身体事实、角色、外壳、表情和 USB 契约 |
| `scripts` / `tests` | 构建、工作台、诊断与回归 |
| `contracts` | 构建、性能和场景契约 |
| `artifacts` / `docs` | 可视化入口、架构、验收和路线 |

## 相关项目

- [DeskBot 客户端](https://github.com/404-NOT-FOUND-ERROR/DeskBot)　负责生活、记忆、世界状态和角色演化。
- [Espressif Mosaico](https://github.com/esp-mosaico)　提供面向 Agent 的硬件开发方法参考。

## 许可与来源

本项目新增的文档、协议和工具使用 [MIT](LICENSE)。ESP-VoCat、小智、ESP-IDF 组件、字体和第三方动画沿用各自许可证，详见 [THIRD_PARTY.md](THIRD_PARTY.md)。
