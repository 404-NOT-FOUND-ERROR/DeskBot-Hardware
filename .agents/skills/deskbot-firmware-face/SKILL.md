---
name: deskbot-firmware-face
description: 将实时姿态或分层表情接入 DeskBot 当前固件，诊断渲染时序并交接同版语音和设备证据。整套风格创作使用 deskbot-expression-workflow。
---

# DeskBot 表情固件接入

从当前 Git 工作树、`docs/baseline-status.md` 和构建记录选择底稿。需要操作设备时，再核对现场 HELLO、安装回执及授权。

- 跨版本移植先读[角色能力核对](references/procedural-realtime.md#角色能力核对)，确认目标树支持的动作格式、语音和绘制路径。
- 实时姿态查[生成与接入](references/procedural-realtime.md)。JSON 与生成器共同定义表演和别名，按本次编译清单核对语义和生命周期。
- DFM1 素材查[分层交接](references/device-handoff.md)。保留母版、圆屏派生、资源图和 App 的对应关系。
- 新造型、口型联动和道具接入时按[局部刷新](references/rendering-performance.md#新角色的局部刷新)核对独立轮廓和两帧边界。实机卡顿按[性能复验](references/rendering-performance.md#性能复验)拆分绘制、接管、送屏和音频。

沿已登记的触发、循环、收尾、途中换情绪和取消行为完成适用验证。预览读取实际候选。跨显示与会话修改包含语音并发和菜单返回。

合入可用补丁、提交或逐文件处理，保护当前主线与其他 Agent 的成果。按任务影响选择专项和构建。设备交付依 `docs/voice-handoff.md` 关联实际编译的 UDP、看门狗、会话清理、安装回读、现场三轮问答与回退点。纯素材和预览任务交付对应范围的结果。
