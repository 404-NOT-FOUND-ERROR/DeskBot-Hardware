# DeskBot 实时表情接入研究

## 实时动作原型

DeskBot N32R16 的独立候选已构建，主机像素和转场回归通过。实屏接续见 [固件候选与验收步骤](DEVICE-CANDIDATE.md)。

独立实验以当前 r8 配套生成 360 圆屏预览。按住拖动时，瞳孔追随触点，眼睑稍后跟上，松手后轻回弹。模拟聆听切换从最后绘制的姿态开始，收尾后渐入实时视线。关闭实时视线可以对照原 r8 画面。[互动预览](../../../tmp/deskbot-live-motion-preview.html)

动作层独立接收目标和经过时间，输出瞳孔位移和眼睑收缩。浏览器按 40 ms 的绘制目标取样。拖动、释放、中断、聆听交接、关闭偏移时的像素一致性及 390 px 宽的触摸页面已经过 Edge 自动检查。弹簧在本轮标准释放输入下的回弹峰值约为行程的 9.5%。这组结果证明电脑端交互可行。N32R16 上的生产 C++ 合成与实屏延时是独立成仓前的下一项判据。

从本目录执行 `python live-motion/build-preview.py` 可用当前工作台配套重新生成预览。首次原型使用的 DFM SHA-256 为 `25b39d74cd08e29c0a2c2b954ffde67f20054b9dec17c60560ed476f40742d73`。实验源码位于 [live-motion](live-motion/)。

## 接入背景

2026-12-08。目标为 DeskBot ESP32-S3 本体的 360×360 圆屏。推荐借鉴 Grok Bot 分开计算动作和绘制画面的方式，在 r8 表情上先做可随触点变化的眼神，再复用 DeskBot 的双麦声源方向。第一阶段为接入研究。

## Grok Bot 参考价值

| 上游模块 | 源码行为 | DeskBot 接法 |
| --- | --- | --- |
| Motion / Scene | 动作按固定 60 Hz 推进，视线目标可持续变更，眨眼与回弹可单独触发 | 自有状态根据单调时间驱动瞳孔和眼睑，按现有显示节拍采样 |
| Renderer | C++ 输出 Gray8，可另带 alpha，绘制区域由调用方指定 | 用现有 DFM1 彩色眼睛和逐眼遮罩做图层合成 |
| DisplayPort | S3 示例负责 PSRAM 和步进，显示初始化和送屏由接入者实现 | 沿 DeskBot 的 Emote/GFX 与 ST77916 提交 |
| 网页引擎 | SVG 独立呈现彩色、形状变化与粒子 | 用作动作节奏参考 |

仓库的自有代码许可面向个人非商业研究，来源动画、数据和形象的授权各自适用。DeskBot 采用自己的圆屏图形和实现。若研究参考核心本身，最小接入是将标准 C++ 作为单独测试目标，提供单调时钟，让工作任务生成小块 Gray8，再通过现有显示层转为 RGB565。公开示例缺面板接入，直接搬整套需要另外处理像素转换、透明叠加与内存预算。[参考核心](https://github.com/legendtired/grok-bot-study/tree/dfe11400a51ae4b36948450e2bf8944251dcfeca/firmware/BotAnimationReference) · [屏幕接口](https://github.com/legendtired/grok-bot-study/blob/dfe11400a51ae4b36948450e2bf8944251dcfeca/firmware/BotAnimationReference/examples/BasicAnimation/DisplayPort.h) · [来源与授权](https://github.com/legendtired/grok-bot-study/blob/dfe11400a51ae4b36948450e2bf8944251dcfeca/RIGHTS.md)

上游 C++ 的 35 状态、6 种输出尺寸回归在 Windows 通过。另用 360×360 配置跟踪交替视线，关闭粒子绘制。Windows 共测 600 帧，灰度绘制中位数 1.10 ms，P95 为 1.46 ms。参考核心对象、三块工作面和一张 Gray8 合计 730,072 B，附透明面合计 859,672 B，均为 Windows ABI，未计 LCD 缓冲。上游有 S3 示例编译记录。目标 ABI、S3 运行耗时和面板帧率需要板端实测。[主机数据](host-benchmark.json) · [上游验证](https://github.com/legendtired/grok-bot-study/blob/dfe11400a51ae4b36948450e2bf8944251dcfeca/firmware/BotAnimationReference/VALIDATION.md)

## DeskBot 接入点

- **安装基线。** 最近已核验的本体安装回执为 `0a5ed2ea…` 与 r8。工作台指针指向同一配套。另有 12 月 8 日 `de0c8cfd…` 离线诊断候选及安装计划。设备上用哪一包以实际启动身份为准。[安装基线](../../../docs/baseline-status.md) · [候选构建记录](../../../docs/agent-development.md#n32r16-独立构建记录)
- **触点。** CST816S 通过 LVGL 适配器提供坐标。固件候选从输入读取回调取持续坐标，边缘起手走导航，屏幕内拖动走追视，点脸进入对话。松手、触点消失和离页清空目标。实测核对触控采样频率与可见追视延迟。[候选与实屏步骤](DEVICE-CANDIDATE.md)
- **动作与切换。** `deskbot_face::Player` 现有独立左右眼图层、背景 RGB 渐变和可打断的姿态快照。首版仅叠加待机和聆听的瞳孔偏移，夹在逐眼眼白范围内。将有效偏移带入实际绘制姿态、切换时的冻结姿态和变更区域计算，防止从盯向一侧突跳回中心。开心、惊讶、疲惫和摸头等事件照常触发完整表演，收尾后渐入当前实时目标。同一偏移在一次重绘中保持一致，值为零时原 r8 像素逐一相等。[圆屏播放器](../../../firmware/body/main/boards/esp_vocat/studio_layered_face.inc)
- **任务和送屏。** 视觉输入只保存最新坐标、有效期和来源。LVGL 与音频回调通过有界投递更新，后台 `FaceRaster` 拥有位移状态和播放器，Emote 提升完整前缓冲并提交现有局部条带。眼神更新独立于表情事件序号，连续拖动时仍能提交帧。合成区域对照后缓冲现有内容，送屏区域对照上一次实际显示姿态。保留既有 40 ms 素材采样、后台画脸和约 20 ms 的 Emote 查询，避免为了眼动提高刷新负担。[后台画脸](../../../firmware/body/main/boards/esp_vocat/studio_face_raster.inc) · [播放与显示交接](../../../firmware/body/main/boards/esp_vocat/studio_layered_runtime.inc)
- **素材和叠层。** `listening` 继续由小智状态选择，上方聆听波形独立绘制。r8 的眼白和瞳孔是分层资源，可实时调节。工作台导入的普通 GIF、EAF 或 PNG 属于完整画面，继续走其既有播放；需要实时眼动的新角色应交付独立眼部图层。[表情制作规则](../../../docs/expression-pipeline.md)

## 候选顺序

| 阶段 | 要看到的效果 | 验收 |
| --- | --- | --- |
| 1 · 圆屏电脑预览 | 手指向旁边拖动时瞳孔跟过去，松手后轻回弹，开心演完后接回待机 | 用现有 r8 预览展示节奏。生产 C++ 回归验证零偏移像素、左右眼遮罩、变化区重绘等于完整重绘、放手与中断连续性 |
| 2 · S3 本体 A/B | 同一圆屏实测拖动、对话和完整表演 | 沿 N32R16 构建和配套安装回退。测触点到可见眼动、合成和末块送屏的中位数与 P95，查 PSRAM、内部 DMA、快速切换、语音与木鱼。已有高反差转场平均 61.23 和 64.80 ms 是对照样本 |
| 3 · 双麦与摸头 | 说话时眼睛先朝声源看一眼。被摸头时先眯一下，再接既有反应 | 复用 `DoaTrackerResultCallback` 输出的角度，先校左右、静音失效和播报期间门控。摸头沿现有事件测眯眼节奏，原三连触判定、上报与底座命令继续使用既有入口 |

双麦方向用于左右视线提示。回调已有底座转向调用，眼睛使用同一份角度快照即可独立验证。乱指向时先查实际录音模式、有效语音窗口和角度符号。[音频方向回调](../../../firmware/body/main/boards/esp_vocat/audio_analysis.cc) · [触摸与送屏基线](../../../docs/display-menu-device.md)

接入前使用 r8 资源跑 DeskBot 生产播放器、圆屏像素和运行时回归，29 项通过。测试覆盖分层连续性、逐眼裁切、局部刷新重建和聆听、菜单暂停恢复。EFC 可按固定片段单独做编码对照。实时视线直接使用 DFM1 的图层。
