# 声源、眼动与底座联动

主人从桌宠侧边说话时，眼睛先望向声源，底座随后跟过去。这个场景用来检验 `daily-interaction` 的开发流程。Agent 可以从模块入口定位代码，在电脑端复跑，再从同版设备记录中找到最早缺少证据的一步。

```mermaid
flowchart LR
    A[侧向声源] --> B[三个新鲜的同侧样本]
    B --> C[对应眼动帧完成送屏]
    C --> D[本体请求底座转向]
    D --> E[C61 接收并执行]
    E --> F[观察实体先看后转]
```

## 电脑端回归

```powershell
python scripts/dev-module.py daily-interaction
python scripts/dev-module.py daily-interaction check
```

检查复用生产代码的方向滤波、眼动呈现判断和 LCD 分块完成回执，并用固定日志覆盖正前方、侧向缺失、保底转向、过期和跨开机。结果进入模块检查目录的 `report.json` 与 `tests.log`。 [模块登记](../contracts/dev-modules.v1.json) · [开发入口](agent-development.md#阶段-7--日常交互回归)

## 同版实机观察

使用带 pyserial 的 ESP-IDF Python，在固件仓库根目录运行。`$deskbotApp` 取自当前装机的构建报告。先让桌宠回到主页并保持正常入座，每轮用一个实体声源说一句话。

```powershell
$deskbotApp = '<当前装机构建报告中的 app_elf_sha256>'
python scripts/dev-module.py daily-interaction observe --port COM4 --app $deskbotApp --side left --seconds 60
```

看到 `Device and App matched` 后点脸开聊，从桌宠左侧说一句话，等它答完。观察眼睛是否先看向你、底座是否随后起转。也可用同一段慢动作视频同时拍到圆屏和底座。第二轮将 `--side` 改为 `right`，换到实体另一侧。两份报告应对应同一设备、App ELF 和开机 ID。原始串口与报告会保存在 `tmp/agent-development/device-observations/voice-gaze-*/`。

`Voice turn` 中的时间戳来自本体同一个时钟，分别记录眼动帧传输完成和角度接口调用。`lcd_done_ms=0` 表示保底转向。`ESP_OK` 是本体角度接口的结果。C61 串口可补充核对目标接收和电机函数完成，两块板各自计时。实物起转顺序由现场观察或同一段视频确认。

## 回放同一轮证据

```powershell
python scripts/voice-gaze-turn.py replay --log '<本体 serial.log>' --app $deskbotApp
python scripts/voice-gaze-turn.py replay --log '<本体 serial.log>' --app $deskbotApp --side left `
  --base-log '<同一轮的 C61 串口记录>' --physical passed --note '眼睛先看向左侧，底座随后左转'
```

`--side` 指实体声源位置。C61 日志与现场观察按实际证据填写，两项均可省略。C61 使用同一轮的单次本体角度请求、底座接收和完成日志按角度及顺序核对。现有 UART 协议无跨板请求 ID，报告将这种结果标为日志一致。`Action done` 对应底座预设动作。

| 串口证据 | 报告停在哪一步 |
| --- | --- |
| 缺少方向输出，或只有正前方角度 | 侧向方向 |
| 已有侧向跟踪输出，缺少对应的 `Voice turn` | 眼动与转向接续 |
| `lcd_done_ms=0`，或帧完成晚于调用 | 眼动送屏 |
| 眼动帧已完成，角度接口报错或缺少对应调用 | 本体角度请求 |
| 随附 C61 日志中接收或完成记录缺失 | 底座接收或执行 |
| 已有本体时序，实际动作顺序待观察 | 实机观察 |

`Estimated direction` 来自方向跟踪器。原始双麦方向样本和待转向取消原因未出现在当前串口日志中。

## 跨模块事件回放

一次摸头可能经过触摸回调、表情播放器与小智会话。从统一入口选定正在排查的动作，Agent 就能读到各环节的状态所有者和源码。ESPDesign 用相同定义展示链路，并用固定输入演示完整接续与中途等待。 [可视化回放](../artifacts/esp-design/index.html#interaction-trace)

```mermaid
flowchart LR
    touch[头顶按下] --> expression[短表情派发] --> screen[现场看圆屏]
    touch --> gesture[三连触] --> wake[小智唤醒] --> listening[聆听状态] --> voice[现场听回复]
    direction[侧向方向] --> lcd[眼动帧完成] --> angle[本体角度请求]
    angle --> receipt[C61 接收] --> completion[电机函数完成] --> motion[现场看起转]
```

| 场景 ID | 采集方式 | 报告中的观察终点 |
| --- | --- | --- |
| `head-touch` | 主页待机，头顶轻触一次 | 表情派发后观察圆屏回应 |
| `touch-chat` | 主页待机，1.5 秒内三连触一次 | 唤醒与聆听后观察字幕和声音 |
| `voice-turn` | 主页聆听，从指定侧开口一次 | 送屏、角度请求和 C61 执行后观察实际动作 |

```powershell
python scripts/dev-module.py daily-interaction trace
python scripts/dev-module.py daily-interaction trace --scenario touch-chat --step listening
python scripts/dev-module.py daily-interaction trace --scenario touch-chat --log '<本体 serial.log>' --app $deskbotApp --output tmp/agent-development/touch-chat-trace.json
python scripts/dev-module.py daily-interaction trace --scenario voice-turn --log '<本体 serial.log>' --app $deskbotApp --side left --base-log '<C61 serial.log>' --output tmp/agent-development/voice-turn-trace.json
```

用前面的 `daily-interaction observe` 命令保存串口原始记录。先等 HELLO 确认，再做一次动作。三种场景的回放都读取该目录下的 `serial.log`。回放沿用装机身份检查，要求设备、App ELF 和开机保持一致，周期 HELLO 保持新鲜。日志按块读取，最多保留 64 个相关事件。多次触发、截断或身份变化会指出需要重采的窗口。`--step` 用于局部查阅，导入 ESPDesign 时使用完整报告。

本体事件保留原始行号和本体时间，C61 保留底座时间。两板按单次角度与收发顺序关联。报告中的 `expression_dispatch` 对应短表情派发，`listening` 对应会话状态，`base_execution` 对应电机函数完成。圆屏观感、有声问答和实际起转各有现场观察步骤，随同版装机记录验收。

完整回放会计算原始日志的 SHA-256，输出 `first_missing_step`、`reason` 和各步骤事件。成功读取且仍待补采时返回 0，已发现异常或采集身份需重核时返回 1，参数错误返回 2。CI 运行专项并归档已登记的路径契约。[模块登记](../contracts/dev-modules.v1.json) · [CI 配置](../.github/workflows/host-checks.yml)

## 已有证据

| 记录 | 结果 |
| --- | --- |
| 主人此前的实机观察 | 从桌宠侧边说话时，看到眼睛转向说话的一侧。对应的固件与开机身份待补录，眼睛与底座动作的先后留给同轮实测。 |
| 电脑左右声道回放 | 两轮小智均完成播放并回到聆听，串口无方向事件。 [回放报告](../artifacts/agent-evidence/2026-12-27/agent-development/device-observations/voice-gaze-replay-sc28w6t7/report.json) · [原对话记录](../artifacts/agent-evidence/2026-12-27/agent-development/device-observations/voice-turn-directional-pi7u_t4w/directional-retest.json) |
| 另一轮对话回放 | 记录到 90° 正前方输出和对应角度调用。 [回放报告](../artifacts/agent-evidence/2026-12-27/agent-development/device-observations/voice-gaze-replay-cte62n2a/report.json) |
| COM4 装机只读采集 | HELLO 确认为 `build-io2g5g46`，跟踪器输出 97.5°，落在正前方区间。左右实体声源与实际动作顺序待验收。 [现场报告](../artifacts/agent-evidence/2026-12-27/agent-development/device-observations/voice-gaze-capture-4uha1fdm/report.json) · [构建记录](baseline-status.md) |
