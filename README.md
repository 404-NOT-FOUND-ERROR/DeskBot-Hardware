# DeskBot Hardware

[简体中文](README.md) · [English](README.en.md)

**同一个体持续成长，让共同经历成为可触摸的形态。**

基于 ESP-VoCat 的桌宠固件与制作工作台。客户端负责生活、记忆与成长，桌宠负责感知和表达；工作台制作、预览并安装角色资源。换壳保留身份、记忆和关系，磁场提供候选，主人确认实际安装。

## 当前进度 · 2026-11-29

**当前进入日常陪伴集成：让页面、语音和文字交流接上同一段生活。** 统一日常上下文已部署，57 项自动回归、9 项浏览器流程通过。r8 分层表情与闹钟管理版已安装，素材工作台已完成电脑端验证。小智语音、共同记忆、联网摸头和主人确认换壳已有实机验收。见[当前主线](docs/project-mainline.md)、[架构](docs/architecture.md)与[本轮更新](docs/publication-20261129.md)。

| 部分 | 已有成果 | 接下来 |
| --- | --- | --- |
| 桌宠本体 | E3f-9d.7 日常交互、冷启动和充电切换已验收；闹钟修复已安装核对 | 语音查询／取消闹钟验收，持续运行与电量反馈 |
| 高清表情 | r8：29 种语义、480→360、完整表演与独立眼时序；修正聆听条和底座插入入口 | r8 实屏表演、聆听条及底座重连观察 |
| 制作工作台 | GIF/EAF/PNG 上传、镜像、360 预览、生产格式编译、容量检查、成对安装与恢复 | 网页安装和恢复上一版实机验收 |
| 身体与客户端 | USB／Wi-Fi 表情、摸头入档、安装同步；联网凭据换新和恢复已实测 | 热点重连、实际登录自启和长期运行 |
| 语音与日常 | 小智语音记事与记忆更正已验收；页面、小智近况和文字提示已共用日常上下文 | 新上下文实机问答、联网表达映射与恢复 |
| 外壳与成长 | A/B 主人确认已验收，模拟磁场基线已保存；自主生活由客户端开发 | 真实外壳制作、试装和拆装校准 |

当前设备为 **E3f-9d.7 基线 + 分层 r8 + 闹钟管理修复**，32 MiB Flash / 16 MiB PSRAM。29 种表情语义占用资源 3,993,973 B，8 MiB 分区余约 4.19 MiB；App 为 4,603,008 B。旧版每日 08:00 提醒已关闭并核对重启保存。新闹钟语音、r8 实屏、网页安装／恢复及新日常上下文安排集中验收。[表情接入](docs/layered-face-integration.md) · [闹钟管理](docs/alarm-management.md)

## 工作台与可视化

![DeskBot 日常接入、素材制作与设备表达链路](docs/images/expression-pipeline.svg)

![表情工作台：节点链路、逐素材镜像、圆屏预览与安装包](artifacts/base-insert-20261124/expression-workbench-desktop.png)

工作台截图（2026-11-24）：选择表情 → 上传素材 → 调整镜像 → 预览完整表演 → 生成并安装。圆屏预览与安装包读取同一份编译资源。

| 入口 | 用途 |
| --- | --- |
| [高清分层表情预览](artifacts/layered-face-20261124-r8/index.html) | 当前 29 种表情、左右眼节奏、途中切换与收尾 |
| [表情制作与替换](docs/expression-pipeline.md) | 上传素材、真实链路预览、编译、安装与恢复 |
| [日常陪伴集成](docs/daily-companion-integration.md) | 页面、小智和文字交流共用身份、形态与近况 |
| [当前工作台使用](docs/layered-face-integration.md) | 本机连接、资源预览、圆屏播放与验收 |
| [DeskBot Studio 历史预览](artifacts/deskbot-studio-e3d2-20261105/index.html) | 节点、素材、角色、发布、设备状态、快照与实时目录 |
| [节点预览](artifacts/expression-node-preview-e1-19-20261024/index.html) | 查看动画、替换前后效果及旧连接与新连接 |
| [角色表达编辑器](artifacts/role-expression-workbench-e1-31-20261029/index.html) | 为不同角色编辑语义与动画映射 |
| [资源目录与草稿对照](docs/deskbot-studio-e3d1-20261105.md) | 28 个表情语义、18 个 EAF、动作关联和逐项预览 |
| [设备实时目录](docs/deskbot-studio-e3d2-20261105.md) | 同一 USB 会话分页读取、完整摘要与连接状态 |
| [USB 使用说明](docs/deskbot-studio-e3c6-20261105.md) | 本机启动、状态查询与表情回执 |
| [完整可视化索引](docs/visualizations.md) | 各阶段的预览、审阅和机器报告 |

本机当前入口：[8782 工作台](http://127.0.0.1:8782/#connection) · [表情制作](http://127.0.0.1:8782/expressions/) · [高清表情](http://127.0.0.1:8782/layered-face/) · [4311 桌宠与共同记忆](http://127.0.0.1:4311/companion)。工作台使用唯一 USB 所有者；日常后台统一小智工具、正式存档、摸头和联网表情。客户端位于[独立仓库](https://github.com/404-NOT-FOUND-ERROR/DeskBot)。

仓库内公开 HTML 可直接查看。以下脚本启动早期 E3d2 公开预览，地址为 8772；当前接入流程见上方说明：

```powershell
python -m pip install -r tests/requirements-body-facts-validation.txt
& .\scripts\start-deskbot-studio-e3d2.ps1
```

启动脚本分别核对离线环境与串口环境。新电脑可使用 `serve-deskbot-studio-e3d2.py --public --serial-python <含 pyserial 的 Python 路径>` 启动公开版。页面保留官方资源预览、E1.18 历史快照与实时目录区域；素材来源与许可见 [THIRD_PARTY.md](THIRD_PARTY.md)。

## 完整产品链路

```mermaid
flowchart LR
    A[现实输入与主人交流] --> B[客户端：同一个体持续生活]
    B --> C[声音 / 字幕 / 表情 / 动作]
    C -->|实际互动与结果| B
    B --> D[经历 / 偏好 / 愿望]
    D --> E[讨论形象 / 参数化 / 打印]
    E --> F[主人确认安装 / 采用新形态]
    F --> B
    W[制作工作台] --> E
    M[磁场候选 / 手动入口] --> F
```

图中为完整产品目标。客户端推进自主生活与成长；本仓负责身体感知、表达执行、角色资源和制作工具。

## 后续开发顺序

1. **接通日常表达**：扩展联网情绪映射，统一对话、菜单和生活表达的优先级，补齐取消与重连；集中验收当前上下文、r8、闹钟和素材安装恢复。
2. **稳定日常运行**：验证热点重连、登录自启、持续运行和实板电量／充电反馈。
3. **部署常驻服务**：核对运行依赖、存档隔离、恢复与费用，再迁移后台，让日常使用逐步脱离开发电脑。
4. **接上生活与愿望**：与客户端联合验证实际经历、偏好和愿望，再进入形象讨论。
5. **完成实体采用**：参数化外壳、打印试装、匹配角色包、主人确认安装，继续原来的生活。

每轮完成：明确范围 → 离线测试 → 独立构建与差异核对 → 备份与部署 → 实机验收。见[完整开发计划](docs/development-plan-20261104.md)、[架构](docs/architecture.md)与[行动指南](docs/development-pipeline-20261102.md)。

开发沿用唯一串口所有者。版本、资源和恢复入口见[当前基线](docs/baseline-status.md)。GitHub 在较大版本稳定后同步。

## 开发与验证

```powershell
python scripts/check-publication.py
python scripts/run-offline-checks.py
```

离线检查使用 Python 3.11+；原生 C/C++ 测试需要编译器。固件使用 ESP-IDF 5.5.5，见 [firmware/body](firmware/body/README.md)。Windows 本机先运行 `scripts/preflight-deskbot-toolchain.ps1` 核对环境。测试、构建、安装记录和人工验收分别保存。

| 目录 | 内容 |
| --- | --- |
| `firmware/body` / `firmware/releases` | S3 固件、锁定依赖与 N32R16 目标配置 |
| `firmware/base` | C61 历史增量与上游说明 |
| `protocol` | 身体事实、外壳、角色、表达和 USB 契约 |
| `scripts` / `tools` / `tests` | 构建、工作台、诊断与回归测试 |
| `artifacts` / `docs` | 公开预览、结果、架构与路线 |
| `gateway` | 早期客户端连接原型 |

历史验收结论和源码按阶段归档。当前组合、最近回退和构建输入保存在本机；旧试验固件、过期回退和缓存已清理，D 盘实测净释放 **23.88 GiB**。[清理记录](docs/cleanup-20261128.md) · [本轮更新](docs/publication-20261129.md) · [上一轮发布](docs/publication-20261127.md)

## 许可与来源

本项目新增文档、协议与工具使用 [MIT](LICENSE)。ESP-VoCat、小智、ESP-IDF 组件、字体和第三方动画沿用各自许可证，见 [THIRD_PARTY.md](THIRD_PARTY.md)。
