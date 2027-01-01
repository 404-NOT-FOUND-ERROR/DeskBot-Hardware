# 在哪儿开始，都能接着做

早上，你在手机里说「帮我做一个 25 分钟的阅读专注钟」。点开始，桌上的 Ulemii 笑了一下，圆屏亮起一行字。翻了几页，你起身接电话，顺手在圆屏上按暂停。回来打开电脑，剩下的时间还在。另一天，你也可以让小智先开一轮，再从手机接着用。

## 01 · 一次专注

| 内容 | 由谁保存或决定 | 其他端看见什么 |
| --- | --- | --- |
| 个人空间、应用和版本 | Ulemii 的工作区 | 手机与电脑打开同一个应用 |
| 设备、绑定和操作回执 | 本机连接服务 | 已连接、暂时离线、已断开 |
| 轮次、剩余时间与进度 | 圆屏番茄钟 | 同一轮的状态快照 |
| 语音、字幕、眼神和提醒 | 固件现有播放器和小智 | 应用显示进度，声音留在桌边 |
| 生活与记忆 | 洄水镇的个人存档 | 开启分享后，展示近况，完成一轮才留下经历 |

## 02 · 找到彼此

```mermaid
flowchart LR
  Phone[手机] <--> U[Ulemii 工作区]
  PC[电脑] <--> U
  U <-->|应用版本与操作号| Host[本机连接服务]
  Host <-->|USB 会话| Clock[圆屏番茄钟]
  Tap[圆屏触摸] --> Clock
  Voice[小智语音] --> Clock
  Host <-->|经授权的近况与完成记录| Town[洄水镇]
```

同一台设备一次只交给一个已配对的应用。手机和电脑共用这个应用。重连先读取设备当前状态。主动断开立即撤销控制权，桌上的计时继续，下一次连接需要新的配对码。

## 03 · 让一轮专注走完

- 开始时，桌宠空闲才接过表达。交谈、菜单与响铃有自己的优先级。
- 每个动作都带上配对代次、启动标记、轮次和进度版本。暂停与继续各自独立。过期操作返回当前进度。
- 设备确认后界面才更新。请求重发沿用操作号，超时先查状态，恢复连接后不补播表情。
- 计时自然结束可以给洄水镇留下一次时长。暂停、取消与重新连接各自保持原意。

## 每个标记回答一个问题

| 问题 | 字段 | 作用 |
| --- | --- | --- |
| 哪份应用 | `workspace + app_id`、`version` | 本机个人空间持久化随机标记，服务端计算应用归属，核对当前版本 |
| 谁有权操作 | `owner`、`binding` | 一个应用持有一次配对。手机与电脑可以共同打开它。配对码 5 分钟有效，连续 5 次输错后换码 |
| 哪台身体 | `target_id`、`boot_id`、`app_elf_sha256` | 先核对 ESP-Vocat、32 MiB Flash、16 MiB PSRAM 和完整 ELF 摘要。换板或重启后重新核验 |
| 哪次会话 | `client_nonce`、`session_id`、`sequence` | 使用既有 Studio USB 会话。租期 30 秒，最小回包间隔 250 ms，主机留足 280 ms |
| 哪一轮 | `round`、`revision`、`completed` | 新开始增加轮次，暂停和继续只改进度版本。记录最后一次自然完成的轮次 |
| 是否已经执行 | `op_id`、`stamp`、`tag` | 服务端将配对代次与操作号组合去重，设备比较轮次和版本。快照印记包含设备、开机、轮次和版本 |

设备端沿用 [USB 会话](../firmware/body/main/boards/esp_vocat/studio_usb_session.h) 与 [时钟](../firmware/body/main/boards/esp_vocat/customer_ui/clock_state.h)。[编解码实现](../firmware/body/main/boards/esp_vocat/studio_focus.h) 只接受下面五个操作。外层报文使用 `deskbot.studio_session/v1`，响应使用 `ulemii.focus/v1`。数字为十进制，操作标签为 16 位小写十六进制。

```text
focus.read
focus.start:<round>:<revision>:<tag>:<minutes>
focus.pause:<round>:<revision>:<tag>
focus.resume:<round>:<revision>:<tag>
focus.cancel:<round>:<revision>:<tag>
```

```mermaid
sequenceDiagram
  participant A as 手机与电脑
  participant B as 本机连接服务
  participant C as 设备番茄钟
  participant D as 播放器
  A->>B: 开始，附操作号与当前印记
  B->>B: 写入待确认回执
  B->>C: 核对轮次与版本
  alt 主页空闲
    C-->>B: 已开始，返回剩余时间
    C->>D: 再核对显示权，提交表情和字幕
    B-->>A: 同步这一轮
  else 说话、切页或正在计时
    C-->>B: busy 或 active
    B-->>A: 说明原因，保留当前进度
  end
  C->>C: 用户在圆屏暂停
  B->>C: 读取同一时钟
  B-->>A: 已暂停，剩余时间固定
```

设备返回 `ready / running / paused / finished`。到点优先于暂停。推迟或丢失的写入回执先通过读回处理。最近 512 条操作收据保存在本机，已执行的同号动作只返回最新进度。旧请求即使落到新一轮也要经过设备的版本检查。主动断开释放 USB，会话关闭失败时设备按租期过期。物理断线期间本体继续走时，断电重启会重新初始化倒计时。

连接服务从收到上一个回包起留出 280 ms。完整指令发出后，等待 1.15 秒仍未收到匹配回执，就在同一会话读取设备。操作标记匹配且进度版本已更新，直接采用当前结果。轮次、版本和阶段都没变，才补发一次原指令。会话失效时先重新核验设备。

应用仅在可见时轮询，间隔 420 ms。连接服务合并 300 ms 内的重复读取。正常同步目标为 1 秒，单独统计配对、重新发现和应用重开。设备显示回执分为 `none / pending / presented / skipped`。其中 `presented` 表示向播放器提交了表情并调用短字幕接口，屏幕效果由现场目视记录。

## 说话时谁来回应

| 路线 | 优势 | 在这次联调中的选择 |
| --- | --- | --- |
| 小智原生计时工具 | 已有中文语音、字幕、续听与番茄钟，可直接对着身体说话 | 语音和触摸都写入现有时钟，按原来的到点规则播报 |
| 小智 MCP | 能根据问题查近况、调用已开放的能力 | 适合跨域查询。计时由实体执行，端间同步从设备读回 |
| 应用与身体之间的桥接 | 有明确的开始、暂停、继续、取消和操作结果 | 首轮使用 USB，本机连接服务只交换有限的计时命令。音频仍走原有链路 |
| 自管识别、推理与合成 | 能统一音色、上下文与打断策略 | 后续用中文识别率、首音延迟、打断和成本进行同条件比较 |

同一轮只由桌边负责发声。手机发起时，主页闲下来才接受新一轮。开始后应用任务再次检查页面、聆听和轮次，提交一次开心表情与「一起专注 N 分钟」。播放条件变化时跳过提示。结束时复用番茄钟提醒与小智对话优先级。[语音验收标准](voice-handoff.md)

## 开发与联测

在 [ESPDesign](../artifacts/esp-design/index.html#ulemii-focus) 里先试三种发起方式。再到 [Ulemii](https://github.com/tongmd/ulemii) 运行 `examples/deskbot/bridge.py`。可选的[洄水镇接口](https://github.com/404-NOT-FOUND-ERROR/DeskBot/pull/1)使用独立的本地授权，接收已完成轮次的摘要和整数分钟。

```sh
board=firmware/body/main/boards/esp_vocat
c++ -std=c++17 -I"$board" tests/ulemii_focus.cc -o /tmp/focus-test
/tmp/focus-test
c++ -std=c++17 -I"$board" tests/ulemii_transport.cc -o /tmp/focus-peer
DESKBOT_TEST_PEER=/tmp/focus-peer python -B -m unittest discover -s ../ulemii/examples/deskbot -v
node tests/esp-design-ulemii.cjs
```

准备带配对的候选时，从[本机固件构建说明](agent-development.md#构建)取得自己的配置。N32R16 主线启用 USB 诊断、角色播放器和常用表情请求后才注册专注入口。诊断版另含自动触控与画面观测。保持当前设备、私有配对、NVS、资源区与可回退镜像一一对应。

```powershell
python scripts/idf-build.py doctor --recipe diagnostic
python scripts/idf-build.py build --recipe diagnostic --wifi-profile $deskbotWifiProfile
python scripts/idf-build.py verify --run $buildRun
```

按[安装事务](display-menu-device.md#安装后自动回归)完成应用分区回读和启动身份核对。工作台和连接服务轮流使用串口。真机模式传入本机报告里的完整 `app_elf_sha256`。

## 同版交付记录

以下构建采用 ESP-IDF v5.5.5 工具链，报告标记为 `v5.5.5-dirty`，实际 UDP 源文件均为 `deskbot-display/esp_udp.cc`，SHA-256 为 `b53f86000390bedd9aefb2a548d7986f24cab611274d5df835eaba6b51237d33`。

| 范围 | 固件 ELF SHA-256 | 核对结果 |
| --- | --- | --- |
| 最新公开源码 · `build-5lx12qp2` | `fba4f3c382f79984e19c37328a916f33929a7c65e33c59aaaa52a4e39ab69f1a` | [1db5666](https://github.com/404-NOT-FOUND-ERROR/DeskBot-Hardware/commit/1db5666ff2e148d5e70f7cf0b84620a252fec824) 同步实时表情和圆屏主线。回环构建 3,746,384 B，0 警告，8 项产物通过，保留在电脑端 |
| 初版公开基线 · `build-gnqsgm8j` | `3b7f1d8f203ded3162985080a3626d0ef03936e6d18761f708f513c802189ade` | 回环构建 3,696,736 B，8 项产物通过 |
| 本机候选 · `build-tm1bgy1v` | `e9ffbcefe432f2194e9065063866229695bff6fb2d4e1dfe6adb5a845561f512` | 诊断构建，3,744,640 B，应用分区余量 2,399,360 B。包含本机 Cowboy 口型修正和音频改动，8 项产物通过 |
| 直接回退 | `build-q6srij6r` | 本机 32 MiB 快照、原配对和应用回退计划已核对 |
| 安装 · `build-tm1bgy1v` | 与上方本机候选一致 | 安装前保存 32 MiB 快照。应用回读、NVS 对比、范围外静态数据、启动身份均通过。设备连上 Wi-Fi 和小智 MQTT |
| 自动触控 · 同次开机 | 5 步通过，16 项分段覆盖 | 长流程前 14 步通过，第 15 步计划点击时提醒已停止。单独复测计时、停止和回待机，3 步通过。原中断保留 |
| 人工体验 | 待现场确认 | 手机发起、圆屏表情和字幕、触摸或语音暂停、重开、重连与三轮有声问答 |

专注功能的五个固件文件与[硬件 PR](https://github.com/404-NOT-FOUND-ERROR/DeskBot-Hardware/pull/1)逐一核对。诊断版的 8 条编译警告与本机表情支线构建一致，涉及视频组件的 ioctl 宏、IFFT 的 IRAM 属性和闹钟页的未使用符号。主机回归通过圆屏 150 项、小智语音 21 项。

### 真机上的三次阅读

两个 Windows Chromium 窗口连同一台 ESP-Vocat。窄屏窗口发起 25 分钟阅读，桌面窗口按下暂停。关掉窄屏窗口，从新的浏览器环境打开同一份应用，再断开并重新配对。每次都能回到刚才那一秒。

| 丢失的消息 | 两个窗口显示开始 | 显示暂停 | 重新配对 | 暂停、重开、重配的剩余时间 |
| --- | ---: | ---: | ---: | ---: |
| [网页回执](https://github.com/tongmd/ulemii/blob/372ead0be4195be6ad26537cf4b84c54924d47f5/examples/deskbot/demo/usb/events.jsonl) | 245 ms | 479 ms | 11,096 ms | 1,494,805 ms |
| [网页回执和 USB 开始指令](https://github.com/tongmd/ulemii/blob/372ead0be4195be6ad26537cf4b84c54924d47f5/examples/deskbot/demo/usb/outbound/events.jsonl) | 1,813 ms | 552 ms | 9,115 ms | 1,494,715 ms |
| [网页回执和 USB 执行回执](https://github.com/tongmd/ulemii/blob/372ead0be4195be6ad26537cf4b84c54924d47f5/examples/deskbot/demo/usb/reply/events.jsonl) | 1,507 ms | 428 ms | 10,105 ms | 1,493,565 ms |

每行是一次独立实测，从点击到两个窗口显示相同状态，重新配对含等待设备身份广播。电脑端注入丢包，固件沿用已安装的诊断版。每轮实际只启动一次，设备返回 `presented`。第二份应用看到占用，旧授权的暂停请求返回 `revoked`。新授权继续并结束本轮，最终读回 `ready`。

[愿景与各阶段进度](ulemii-roadmap.md) · [能力与来源](../contracts/ulemii-focus.v1.json) · [Ulemii 演示与记录](https://github.com/tongmd/ulemii/blob/372ead0be4195be6ad26537cf4b84c54924d47f5/examples/deskbot/DEMO.md)
