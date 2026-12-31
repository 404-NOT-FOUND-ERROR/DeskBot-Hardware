# Character lab · 双角色工作台

[English](../README.en.md) · [简体中文](../README.md) · [中文说明](#中文)

Open [characters.html](../artifacts/round-face-v2/characters.html) from your local copy. Select **EN** or append `?lang=en#funny` to start with Playful. The single file contains both compiled players, all poses and the acting notes. It runs offline.

The acting workflow follows `Face_Expression_Parametric_Workbench` at `cc1915a`. Start with a character's revealing gesture, then give each semantic its own intention, beat, reaction and finish. The two roles share voice input and semantic names while keeping their own acting, props and timing.

## Rebuild the preview

Use Python 3.11+, Node.js 22 and Zig 0.15.2. Run from the repository root. The compiler can come from `DESKBOT_ZIG`, the `ziglang` Python package or `PATH`. The browser test uses Playwright and Chromium.

```sh
python -m pip install ziglang==0.15.2
python scripts/build-theme-previews.py
node tests/round-face-characters.cjs
python scripts/test-characters.py
npm install --no-save --package-lock=false playwright
npx playwright install chromium
node tests/round-face-speech-browser.cjs
```

- Edit the [character poses](../assets/procedural-face/themes) and [acting notes](../artifacts/round-face-v2/direction.json). The builder compiles each motion table with the [C++ player](../firmware/body/main/boards/esp_vocat) into WebAssembly, then embeds both players in the page. Use `--regenerate` when rebuilding both JSON files from the [authored scores](../scripts/character_scores.py).
- Each v3 theme has 27 acts and 29 names. `neutral` uses `idle`. `sleepy` loops the movement called `tried` in the firmware, while `tried` plays once. Each new cue starts a 360 ms transition from the current pose. Idle and Listening accept gaze input.
- The lab feeds both faces the same synthetic speech cues every 40 ms. The [audio adapter](../firmware/body/main/boards/esp_vocat/studio_voice_mouth.h) measures the speaker samples on the device. The [firmware skill](https://github.com/404-NOT-FOUND-ERROR/DeskBot-Hardware/tree/main/.agents/skills/deskbot-firmware-face) covers transferring a theme to the matching device build.
- To compare two renderer builds, keep their `vampire.wasm` and `cowboy.wasm` files in separate directories and run `node tests/round-face-equivalence.cjs before after`. This export matched the candidate player pixel for pixel across 15,441 frames.

## Measurements

Three independent **cowboy idle** recordings on DeskBot’s ESP32-S3 and 360 × 360 LCD. Mean intervals are weighted by the number of completed updates in each window. The last row takes the largest window P95. Drawing and compositing overlap.

| Device measurement · 实机指标 | Initial · 初版 | Faster draw · 绘制优化 | Outline updates · 轮廓送屏 |
| --- | ---: | ---: | ---: |
| Intervals · 有效间隔数 | 1,764 | 2,655 | 4,721 |
| Complete updates/s · 每秒完整更新 | 15.97 | 18.85 | 22.40 |
| Mean interval · 平均更新间隔 | 62.62 ms | 53.06 ms | 44.65 ms |
| Drawing · 后台绘制 | 43.08 ms | 26.10 ms | 24.90 ms |
| Highest window P95 · 最慢窗口 P95 | 105.01 ms | 80 ms | 75 ms |

The last revision reduced mean compositing copy time from 14.19 to 4.89 ms. In a separate run, 12 requests for Idle, Listening and Neutral produced 67 completed intervals across nine transition windows, averaging 44.47 ms. Commands arrived at least 580 ms apart. Mid-transition cuts were checked in software. A fresh conversation recording is still needed to measure speech on this revision.

**Desktop pixel tests.** The native test alternates two buffers and applies updates to a simulated LCD. It compares the result with a full redraw after each of 1,392 frames per character. The counts below measure submitted pixels across the replay.

The full-character mirror check covers every semantic and adds speaker-driven mouth poses to Happy, Playful and Loving. Rounded RGB565 edges may differ by one level per channel, up to four pixels per semantic and twenty across a character. Larger or wider differences fail the check.

| Character · 角色 | Previous · 原方案 | Outlines · 轮廓送屏 | Reduction · 减少 |
| --- | ---: | ---: | ---: |
| Dust Trail · 流金沙丘 | 139,802,647 | 60,231,466 | 56.9% |
| Crimson Night · 绯夜 | 180,403,200 | 51,467,000 | 71.5% |

## 中文

从本地打开 [characters.html](../artifacts/round-face-v2/characters.html) 就能离线体验。要重建预览，请在仓库根目录运行[上方命令](#rebuild-the-preview)，使用 Python 3.11 以上版本、Node.js 22 和 Zig 0.15.2。最后三行用于浏览器测试。

表演流程同步自 `Face_Expression_Parametric_Workbench` 的 `cc1915a`。从角色的性格动作出发，为每个语义安排自己的意图、节拍、反应和收尾。两套角色共用语音输入与语义入口，各自保留表演方式、道具和时序。

- **改动作**　在[角色动作表](../assets/procedural-face/themes)里调姿态和时机，在[表演提示](../artifacts/round-face-v2/direction.json)里写下每段的意图。构建脚本用 C++ 播放器生成两个 WebAssembly 模块，嵌进同一个 HTML。加 `--regenerate` 会从[编排脚本](../scripts/character_scores.py)重新生成两份 JSON。
- **查语义**　每个 v3 角色有 27 段表演、29 个入口。「平静」共用「待机」，「困倦」循环播放「疲惫」的动作，固件中的 `tried` 表示单次疲惫。转场为 360 毫秒，从当前姿态接续。待机和聆听响应追视。
- **查口型**　预览每 40 毫秒给两位角色相同的模拟语音信号，设备从扬声器播放的音频取样。移植前按[固件接入 Skill](https://github.com/404-NOT-FOUND-ERROR/DeskBot-Hardware/tree/main/.agents/skills/deskbot-firmware-face)核对目标程序的动作格式、口型和刷新能力。
- **读实测**　[上表](#measurements)来自三次独立的牛仔待机录制。平均值按窗口样本数加权，P95 取各窗口的最大值。绘制和合成可以并行，最后一轮合成复制从 14.19 降到 4.89 毫秒。另一次实机测试发送 12 次待机、聆听和平静请求，9 个转场窗口记录到 67 次完整更新间隔，平均 44.47 毫秒。命令最短间隔 580 毫秒。中途快切已在软件端验证，同版说话流畅度仍待真实问答采样。
- **查像素**　电脑端用双缓冲和模拟屏幕回放，每位角色检查 1,392 帧，局部刷新结果与整帧绘制一致。上表的百分比表示累计提交的像素量减少比例。另用 `node tests/round-face-equivalence.cjs before after` 对照候选和发布版的 WebAssembly 模块，15,441 帧逐像素一致。
- **查镜像**　每个语义都进行整角色水平镜像检查，并给开心、搞怪和喜欢叠加扬声器口型。RGB565 抗锯齿边缘每个通道最多相差一级，每段最多 4 个边缘像素，整套不超过 20 个。
