# DeskBot 全实时表情流程

DeskBot 使用 360 × 360 ST77916 圆屏。角色姿态表由固件 C++ 播放器绘制，转场从当前画面接续。待机与聆听支持追视。角色动作、实际扬声器 PCM 口型与局部轮廓刷新共享同一帧状态。

## 从角色动机到圆屏表演

角色创作从性格中的小动作开始。逐项写清每个语义下角色想做什么、观众先看到什么、哪里停一下以及怎样收场。保留每个角色自己的节拍和道具行为，不要求同一语义演成同一种动作。

- 先看无声表演，再叠加同一组语音输入。让眼睛、嘴角、上唇、胡须或道具按角色习惯先后响应。
- 固定头与眼检查发音部位。对照原稿、收圆、展开、重音、停顿、句中收口和句末恢复。
- 关掉表情标签，用小屏确认首帧、关键反应和收尾仍能读懂。快速切换与取消时检查身份特征和道具是否自然退出。
- 用实际扬声器 PCM 的短时响度与明亮度驱动口型。预览使用同一 C++ 播放器、绘制器和语音适配器。

## 角色能力核对

对照 29 个语义与 27 段表演，分别验证两套主题的别名、口型和道具。ESPDesign 读取双语表演台发布的两份 WebAssembly，重建动作表并核对固件绘制源、编译器记录与播放器指纹。修改绘制代码后先重建表演台，再更新离线指南。

## 动作源与双角色预览

1. 从活跃检出的 `docs/baseline-status.md` 和构建记录确定当前固件基线。确认本轮语义入口、角色、动作源和实际安装状态。
2. 两套角色分别维护在 `assets/procedural-face/themes/cowboy.json` 与 `assets/procedural-face/themes/vampire.json`。`assets/procedural-face/motion.json` 是当前固件动作表入口，部署哪个角色就从对应主题更新该文件。
3. 运行 `python scripts/build-procedural-face.py` 生成固件姿态表。运行 `--check` 核对生成文件；构建报告中的 `procedural_face_generation.output` 与 SHA-256 说明本次固件实际编入了哪套动作。
4. 运行 `python scripts/build-theme-previews.py`，为两套主题各编译一次 DeskBot 生产 C++ 玩家与圆屏绘制器，并嵌入双语离线表演台。ESPDesign 与离线工作台使用同一批生成摘要。
5. 每段动作检查进入、主体、反应或余震、收场、循环规则、别名路由、追视、途中换情绪和取消。`sleepy` 复用 `tried` 的疲惫视觉，循环与单次行为仍按各自语义执行。

```powershell
python scripts/build-procedural-face.py
python scripts/build-procedural-face.py --check
python scripts/build-theme-previews.py
node tests/round-face-characters.cjs
python scripts/test-characters.py
node tests/round-face-speech-browser.cjs
```

镜像测试逐一覆盖 29 个语义，并对开心、搞怪和喜欢的口型采样检查。几何与说话动作必须保持水平镜像关系。RGB565 抗锯齿边缘每个通道最多容许一级量化差异，每段不超过 4 个边缘像素，整套不超过 20 个。局部重绘还要与整帧重画逐像素一致。

## N32R16 构建与交接

诊断候选沿现有任务入口完成模块检查、目标预检和构建。构建后核对目标板、分区、生成的角色表、渲染源码、App、ELF、资源余量、实际编译的 UDP 接收代码与日志看门狗。保留同版安装回读和可恢复的 App。

```powershell
python scripts/dev-module.py realtime-face check
python scripts/dev-module.py display-menu check
python scripts/dev-module.py xiaozhi-voice check
python scripts/dev-task.py start realtime-face --recipe diagnostic --wifi-profile $deskbotWifiProfile
python scripts/dev-task.py check <运行编号> --batch
```

设备验证分开记录动作回执、圆屏观感、语音与转头。转场途中改向要确认新目标在上次过渡完成前生效。表情画面检查开心、惊讶、思考、说话与回待机；小智检查三轮短问答、字幕、声音开头与尾音、播完续听及一次结束后重开。语音链路按 `docs/voice-handoff.md` 核对会话清理、看门狗和实际编译的 UDP 接收组件。

帧异常按同一帧号关联姿态推进、后台绘制、GFX 接管、提交和 LCD 末块完成。说话停顿对齐 UDP 到包、解码、PCM 队列及 I2S 写入。电脑构建、安装回读、自动回归、实屏观感和有声问答分别写明证据范围。
