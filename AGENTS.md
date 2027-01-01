# DeskBot 固件开发

从 [ESPDesign](ESPDesign.md) 按需查规则，`python scripts/dev-module.py <模块ID>` 查实现、接口与测试。命令见 [DEVELOPMENT](DEVELOPMENT.md)，进度见[当前主线](docs/project-mainline.md)。

- 按用户目标选择调查深度。讨论与只读诊断给出结论和依据。开发任务自主完成研究、计划、实现、验证和必要修正。已明确的选择与授权沿用到对应范围。
- 模块卡片提供起点。可沿源码、调用方、构建输入与回执跨模块追查，合并验证相互依赖的改动。需要判定原因或比较性能时隔离变量。
- 优先复用现有状态所有者、控件和生成器。接手时看工作树差异，保护并行的表情、语音与传感器改动。合并方式按实际差异选择。
- 直接跑受影响的检查。需要交接或候选归档时用 `dev-task.py`，电脑端可连续完成。设备写入遵循已有授权与安装事务，核对身份、范围、NVS、回读和可用回退。
- 固件合入按[语音交接](docs/voice-handoff.md)保留看门狗、会话清理和实际编译的 UDP 组件。构建、安装、自动观测、实屏及三轮有声问答分别标明同版证据。
- 中文沟通简洁自然，说明关键选择、验证结果与遗留事项。工作流或公共契约变化时，同步 [ESPDesign 规则与指南](ESPDesign.md#可视化规则)。

表情的固件接入和性能诊断见[项目技能](.agents/skills/deskbot-firmware-face/SKILL.md)。实装工具沿用 [V1 原稿](docs/round-ui/design-v2.1.html)与[共享布局](docs/display-menu-layout.md)。设计迭代见 [V2 点阵规范](docs/round-ui/DESIGN.md)和[交互示例](docs/round-ui/index.html)。
