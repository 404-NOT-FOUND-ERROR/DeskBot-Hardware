# DeskBot 统一工作台

统一工作台把创作、角色、外壳、设备和发布放在同一条可追踪的链路里。打开 [8782 工作台](http://127.0.0.1:8782/#overview) 后，从总览进入任意模块，页面状态、草稿和设备连接沿用同一个工作区。

![DeskBot 表情制作与设备发布链路](images/expression-pipeline.svg)

## 页面结构

| 页面 | 用途 |
| --- | --- |
| 总览 | 查看当前角色、设备、资源和最近一次发布 |
| 表达编排 | 以节点查看语义、资源、动作、镜像和过渡 |
| 素材库 | 预览 GIF、EAF、PNG 和已经编译的圆屏资源 |
| 我的角色 | 管理角色身份与表达映射 |
| 角色编辑 | 调整语义、动作和资源绑定 |
| 外壳 | 选择外壳、确认安装并同步角色形态 |
| 设备连接 | 查看 USB、网络、实时目录和设备回执 |
| 发布 | 核对容量、构建结果、安装包和恢复点 |
| 采样工具 | 记录磁场、显示和设备行为样本 |

角色页内嵌高清分层表情预览。预览读取和安装包相同的 DFM1 资源，支持完整进入、动作主体、收尾、途中换情绪、取消和逐表情镜像调整。

## 中英文切换

工作台右上角提供 `EN` 与 `中`。选择会保存到当前浏览器的 `localStorage`，刷新和切换页面后继续使用。切换时同步更新页面语言、按钮提示、动态状态和内嵌分层预览，浏览器的 `html lang` 也会随之更新。

## 生成与检查

```powershell
python scripts/build-deskbot-shell-workbench.py
python scripts/build-deskbot-shell-workbench.py --check
python scripts/check-workbenches.py
```

构建器把统一样式、动效和语言模块注入 `tmp/deskbot-shell-workbench-20261113/index.html`。共享工作台继续由 `scripts/serve-shared-shell-workbench.py` 挂载这份页面，USB 所有权和设备桥接保持原来的服务边界。

```mermaid
flowchart LR
    A[总览] --> B[表达编排]
    B --> C[素材库]
    C --> D[角色与外壳]
    D --> E[设备连接]
    E --> F[发布与恢复]
    B -. 内嵌 .-> G[高清分层预览]
    A --> H[采样工具]
```

4311 的桌宠与共同记忆客户端继续独立运行。它负责生活、记忆和小智工具，8782 工作台负责资源创作、设备连接和安装发布。
