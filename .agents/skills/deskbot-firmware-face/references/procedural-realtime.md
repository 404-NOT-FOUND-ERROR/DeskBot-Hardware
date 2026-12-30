# DeskBot 全实时表情流程

DeskBot 在 ST77916 360 × 360 圆屏上由姿态表绘制眼形、瞳孔、底色和装饰。当前实现用 360 ms 过渡接续到新动作，待机和聆听支持追视。 [渲染链路图](https://github.com/404-NOT-FOUND-ERROR/Face_Expression_Parametric_Workbench/blob/main/docs/images/deskbot-live-rendering-zh.svg)

## 角色能力核对

核对 `motion.json` 的 `schema`、生成器、目标头文件与播放器。用 `git worktree list` 定位来源树，按该树的技能和构建记录复现预览。移植双角色 v3 至较早格式时，列出目标树还需接入的姿态字段、插值与镜像、绘制、语音回调、刷新区域和回归测试。目标构建以实际编译的角色与输入摘要为准。

有对白的角色从扬声器播放侧提取短时开度和明亮度，分别控制上下唇与嘴角。按角色选择有物理联系的跟随动作，分开句中收口与句末恢复。对照同一姿态下的圆口、横向展开、重音、停顿与打断，再叠加追视和道具。检查[局部刷新](rendering-performance.md#新角色的局部刷新)覆盖全部跟随部位。

## 从固件到双语预览

1. 从活跃检出的 `docs/baseline-status.md` 和 `docs/project-mainline.md` 锁定要交付的构建。动作源由 `assets/procedural-face/motion.json` 与 `scripts/build-procedural-face.py` 共同提供，按最终编译清单核对生成器加入的表演和别名。编辑后运行 `python scripts/build-procedural-face.py`，同步供主机检查的 `firmware/body/main/boards/esp_vocat/studio_procedural_motion.h`。
2. 用 N32R16 构建报告中的 `procedural_face_generation.output` 确认目标构建实际生成的头文件和 SHA-256。主机测试用的源码目录头文件也可用于编辑期间预览，发布预览从目标构建导出。
3. 在 [实时 ESP 反应工作台](https://github.com/404-NOT-FOUND-ERROR/Real-time-ESP-reaction-workspace) 运行下列命令。将浏览器资产的 `sourceSha256`、表演数量、姿态数量和别名数量与该构建报告对齐。

```powershell
python scripts/export-procedural-motion.py "<构建报告记录的 studio_procedural_motion.h 路径>"
python scripts/serve.py
```

4. 用[全实时对照](http://127.0.0.1:8769/demo/?lang=zh-CN&mode=procedural)逐项播放或播放全套。用[历代表情工作台](http://127.0.0.1:8769/history/?lang=zh-CN&compare=procedural)对齐时间或进度，检查原速、逐帧、镜像和中英切换。
5. 验证每个语义的进入、主体、返回和循环。表演、姿态和别名数量从本轮生成报告读取。`sleepy` 和 `tried` 共用疲惫动作，前者继续循环，后者播完回待机。待机与聆听时验证追视，动作途中检查眼睛、瞳孔和底色从当前帧接续。

## 运行主机检查与构建

在 DeskBot 活跃检出按影响选择专项。诊断候选可直接创建任务，任务已包含实时表情专项、预检、构建和产物核对。日常候选使用 `daily`，配对目录沿用本机配置。

```powershell
python scripts/dev-module.py display-menu check
python scripts/dev-module.py xiaozhi-voice check
python scripts/dev-task.py start realtime-face --recipe diagnostic --wifi-profile $deskbotWifiProfile
python scripts/dev-task.py check <运行编号> --batch
```

- 实时表情专项核对全部语义、途中改向与取消，并比较局部重绘与整帧像素。修改共享播放器时包含 `tests.test_layered_runtime`。
- 从构建报告核对实际编译源码、姿态表摘要、App 与 ELF、分区余量和受保护区。按当前安装回执核对设备身份、App 回读、NVS 和回退点。
- [主线安装和历史样本](https://github.com/404-NOT-FOUND-ERROR/Real-time-ESP-reaction-workspace/blob/main/docs/procedural-device-trial.md)记录了 12 月 17 日主线的 63 项主机检查、五步屏幕检查和 12 次派发。

## 同版实机复验

1. 跑菜单、木鱼、回主页、聆听与回待机。按当前映射选择表情。单测本体可用待机、聆听眼神和平静，联动测试再加入会触发底座的动作。分别记录正常切换和转场中改向。核对设备实际接收时刻、动作切换与播放阶段。只有新目标在上次转场结束前生效，才计入途中改向。检查眼睛连续性、道具消退和回到角色待机。
2. 点脸后先观察眼睛与聆听波形，再做三轮短问答，含一次点脸结束再开聊。记录字幕、首字、句中声音、尾音与播完续听。确认菜单往返、睡眠唤醒与触摸追视。
3. 用帧号关联表情异常和时序。回答播完卡屏时同时记录触摸与页面状态、GFX 接管、LCD 末块完成。声音短顿时对齐语音到包、解码、PCM 队列和 I2S 写入。 [圆屏诊断](rendering-performance.md)
4. 交接记录标明构建、安装、自动检查、实屏反馈与回退各自的证据。如果后续生成记录对应相同 App 与 ELF，沿用同一镜像的安装记录。
