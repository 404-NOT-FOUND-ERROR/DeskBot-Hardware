# DeskBot 固件开发

从 `python scripts/dev-module.py` 查找模块，再用模块 ID 打开对应源码、接口、测试和历史记录。`python scripts/dev-module.py display-menu check` 运行圆屏与菜单的电脑端专项检查。

本体默认使用 ESP32-S3 N32R16 配置。用 `python scripts/idf-build.py doctor` 核对环境，再用 `build --wifi-profile <本机配对配置目录>` 增量构建。构建失败时从摘要定位，再用 `inspect --run latest --grep 关键词` 展开相关行。

合并功能或更换固件底稿时，按[小智语音交接](docs/voice-handoff.md)核对应用会话、实际编译的 UDP 接收组件和同版实机问答。

实时表情查 `realtime-face`，小智会话和回复音频查 `xiaozhi-voice`。交付时按[同版证据汇总](docs/agent-development.md#同版证据汇总)核对构建、安装、自动回归与人工验收。

圆屏排查分别核对页面状态、触摸响应和像素传输。命令、构建配置和本轮验收记录见 [Agent 开发入口](docs/agent-development.md)。项目接续见 [当前开发主线](docs/project-mainline.md)。

圆屏工具以 [360 × 360 设计原稿](docs/round-ui/design-v2.1.html) 为准。在布局 JSON 定义坐标、样式和触区，再用固件预览核对相同参数。专项检查保留关键状态截图，再走构建和实机验收。[圆屏页面规范](docs/display-menu-layout.md#备忘录场景)

性能、显示及模块标准化的后续开发，以[固件架构与性能开发路线](docs/firmware-performance-architecture.md)和同版实机基线接续。
