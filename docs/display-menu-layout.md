# 圆屏与菜单布局

[圆屏样机](round-ui/index.html)可切换 V1 柔光和 V2 点阵。现行固件沿用 [V1 原稿（历史编号 2.1）](round-ui/design-v2.1.html)。[V2 迁移规范](round-ui/DESIGN.md)说明新样式与实机控件的对应关系。固件构建和电脑回归预览使用同一份布局 JSON 定位页面、控件和主页叠层。[布局 JSON](../firmware/body/main/boards/esp_vocat/display-menu-layout.json) · [Mosaico 电脑预览](https://github.com/esp-mosaico/esp-mosaico-utils/tree/f58f4f9e5363f908b17a8e1ea8fdf4dd77561ef1/mosaico-tools/tools/gsp-sim)

## 接口与数据流

| 输入 | 字段 | 使用位置 |
| --- | --- | --- |
| `screen` | 360 × 360 的坐标空间 | 固件与板级尺寸核对，预览裁成圆形 |
| `swipe` | 最小位移、边缘宽度、中轴范围 | 固件现有手势判定与预览拖动 |
| `home` | 对话热区宽高、相对屏幕中心的偏移 | 主页透明点击区 |
| `shared` | 命名颜色和可复用的控件类型、默认样式 | 生成固件与预览前展开 |
| `tool_ui.woodfish` | 敲击区、计数、槌子枢轴、动效与延迟保存 | 木鱼页 LVGL 控件与电脑预览 |
| `tool_ui.shell_face` | 形象、识别、档案的坐标与读数刷新周期 | 形象工作台 LVGL 控件与电脑预览 |
| `tool_ui.memo_face` | 图标和标题、待办行常量、色晕与滚动弧 | 备忘录 LVGL 控件与电脑预览 |
| `scenes` | 页面 ID、名称、源码、布局段及滑动顺序 | 模块索引与预览导航 |
| `tool_ui.clock` | 主题颜色、刻度、圆环和时间参数 | 番茄钟、闹钟和响铃的动态绘制 |
| `tool_scenes` | 稳定 ID、矩形、可见状态、数据绑定和事件回调 | 共享表盘、木鱼、形象工作台、预览与诊断触点 |
| `backgrounds` | 静态底图源尺寸、PSRAM 预算和预热策略 | 固件背景缓存，启动时记录耗时与实际用量 |
| `home_overlays` | 资源包、GFX 对象名、事件与源码入口 | 预览读取资源包内的布局与素材 |

```mermaid
flowchart LR
    json[布局 JSON] --> gen[Python 校验]
    gen --> cpp[C++ 常量与事件绑定] --> ui[LVGL 圆屏页面]
    gen --> html[电脑预览]
    assets[固件图像与动画] --> html
    gfx[r8 资源包的 index.json] --> html
    gfx --> home[GFX 主页]
```

坐标和偏移用像素，缩放值 256 表示原尺寸，动效时长用毫秒。固件构建生成 `deskbot_display_menu_layout.h`。预览打包器复用校验并解码 RGB565A8 图像与 EAF。场景索引按 LVGL 的页面注册顺序校验。旧布局副本读取时会补齐已新增的默认场景和参数。

## 电脑模拟与固件共用行为

你在电脑上给番茄钟按下暂停，屏幕就停在那一秒。快进一分钟，读数依旧。再点继续，时间从刚才的地方往下走。电脑和圆屏把这些动作交给同一个倒计时控制器。

```mermaid
flowchart LR
    input[触摸、时间、存档] --> core[生产 C++ 控制器]
    core --> device[ESP-IDF 编译] --> board[LVGL · 本机时钟 · NVS]
    core --> browser[Zig 编译 WebAssembly] --> html[离线圆屏 · 模拟时间与存档]
    native[原生测试] --> compare[逐步核对结果]
    html --> compare
```

| 试用 | 共用的生产行为 | 电脑提供的环境 |
| --- | --- | --- |
| [备忘录](../artifacts/esp-design/index.html#feature-templates/memo) | `memo_store.cc` 和 `memo_rows.h` 处理记录、容量、替换和顺序 | 输入框、模拟 NVS、写入故障与重启读回 |
| [番茄钟](../artifacts/esp-design/index.html#feature-templates/timer) | `clock_state.h` 的 `Countdown` 负责暂停、继续、复位和到时 | 单调时钟，可快进一分钟或到下次提醒 |
| [闹钟](../artifacts/esp-design/index.html#feature-templates/alarm) | `NextDay` 与 `Alarm` 判断日期、重复、稍后提醒和到时关闭 | 浏览器本地日历和两条临时记录 |
| [喝水计数](../artifacts/esp-design/index.html#feature-templates/sip-counter) | `sip_counter.h` 的 `Counter` 接收按下、移动、取消和短按 | 浏览器指针与长按判定，单页重置清零，完整预览用浏览器本地存储 |
| [木鱼](../artifacts/esp-design/index.html#feature-templates/knock) | 共用场景触区、容差、动画参数和音效 | 浏览器演示敲击与保存 |

完整预览里，快进让倒计时和本地时间一起走，遇到第一条提醒就停。两个闹钟同一时刻到点，停止第一条后再显示第二条。单页试用结束提醒后回到原工具，完整预览回主页。提醒页面由浏览器绘制，声音、实际调度和存储时延在桌宠上观察。

[编译器](../scripts/build-preview-wasm.py) · [计时与喝水适配](../scripts/tools_wasm.cc) · [原生对照](../tests/test_preview_controllers.py) · [备忘录对照](../tests/test_device_memo.py) · [浏览器操作](../tests/esp-design-browser.cjs)

## 共享颜色与控件

`shared.colors` 定义颜色值。颜色字段可写为 `{"color_token":"surface"}`，编译器将引用展开成颜色。备忘录、番茄钟、睡眠和到时提醒共用底色，三个计时场景共用读数前景色。原来直接写颜色的布局也可以生成。

`shared.components` 可声明对象类型和默认样式。新版页面按 172 px 安全半径布置内容，主要触区至少 48 × 48 px。备忘录删除操作复用胶囊按钮。

## 备忘录场景

布局 JSON 给出标题、待办数、列表矩形、行高、勾选、外圈弧和紫藤主题。构建时将色晕采样为 120 × 120 RGB565 贴图，固件和预览读取同一份像素。右侧圆弧的长度和位置随列表可见比例及滚动量更新。

列表、空态、删除说明与两个按钮共用同一份场景描述。读取旧 v7 布局时补齐缺失的场景与间距参数，按原列表宽度计算按钮。用宽 181 px 的旧布局副本验证迁移，点击旧按钮位置、两按钮间的间隔和边界外像素均保留确认页，新触点可取消或删除。C++ 主机测试使用迁移后生成的头文件及固件的定位和触摸检查函数。[备忘录数据规则](device-memo.md#列表版需求) · [备忘录专项](../tests/test_device_memo.py)

N32R16 候选 `build-gc1s636_` 已构建并安装。App 为 3,680,352 B，分区余 2,463,648 B。备忘录通过 9 项主机测试与 38 项浏览器检查，圆屏专项通过 110 项主机测试与 105 项浏览器检查。同版 16 步自动回归与主人报告的实屏操作均通过。[构建报告](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-gc1s636_/report.json) · [备忘录回归](../artifacts/agent-evidence/2026-12-27/agent-development/module-checks/device-memo-hgmjttv3/report.json) · [同版实机记录](baseline-status.md#12-月-18-日圆屏工具版)

## 木鱼和形象工作台

木鱼沿用原稿的檀金鱼身、木纹和槌子。短点一次立即计数并播放原来的声音，动画期间保持固定触区。底座按键复用同一条敲击入口。停止敲击约两秒后，将累计次数写入本体 NVS，切页和重启可继续计数。

形象工作台显示当前角色，并可打开「外壳识别」和「登记档案」。识别页只在可见时每 500 ms 查询一次底座，显示实际三轴读数和识别状态。档案栏读取本体识别器的登记值。现有 A/B Demo 档案存于电脑，换壳登记及角色采用由电脑工作台确认。预览展示底座未连接时的状态。[现有 A/B 档案](shell-field-calibration-20261117.md)

鱼身、槌子、通用外壳轮廓和图标从原稿一次性栅格化，固件与预览共用同一组 RGB565A8 像素。修改原稿图形或配色后运行 `node scripts/render-round-tool-art.cjs` 更新资源。常规固件构建直接从生成的资源打包，浏览器只用于更新图形和运行预览。[资源生成](../scripts/render-round-tool-art.cjs)

2026-12-12，当前实机 `build-x70rq1c3` 已通过包含木鱼的 16 步圆屏回归。形象、外壳识别和登记档案首次进入时各创建一套控件，之后复用。切换时保留同一背景，识别页仅在可见时刷新。子页实屏观感和底座实际读数在同版集中验收。 [固件预览](../artifacts/agent-evidence/2026-12-27/agent-development/display-menu-preview/firmware.html) · [架构与回归](firmware-performance-architecture.md#2026-12-12--音频与工具页优化)

## 主页叠层

主页叠层按对象名解析到 r8 的 `index.json`。`listen_anim` 使用配套聆听动画，`toast_label` 承载字幕、通知和配网提示。状态图标、电量、充电与时钟沿用同一份 GFX 布局。配网提示入口为 `WifiBoard::EnterWifiConfigMode`，浏览器使用示例热点名和网址。

待机时看左上角，电池框内显示 0 到 100，闪电随实际充电电流和电量计状态亮起，充满后收起。收到临时通知，计时结束后恢复待机栏。若中途开聊，先显示聆听或字幕，结束对话后再显示最新读数。

[电量计](../firmware/body/main/boards/esp_vocat/charge.cc)在 I²C `0x55` 查询设备号，匹配 BQ27220 的 `0x0220` 后，每秒读取电压、状态、电流和剩余百分比。本体缓存一份结果供主页和设备查询使用。电池缺席、读数无效或超过 5 秒，屏幕显示 `--`，收到有效值后恢复。电池框、数字和闪电复用现有 GFX 对象。位置、30 px 标签宽度和字形沿用资源布局及 SDK 字体。

[聊完看电量](../artifacts/esp-design/index.html#standby-power)和完整圆屏预览通过 WebAssembly 调用[固件判读](../firmware/body/main/boards/esp_vocat/battery_state.h)。浏览器使用模拟读数。上机时先看 `Battery` 日志的设备号，再对照电池供电、接线充电、充满和拔线后的状态，核对通知、对话和工具页返回。 [主机用例](../tests/test_battery_status.py)

## 本地预览

```powershell
python scripts/dev-module.py display-menu preview
python scripts/dev-module.py display-menu preview --firmware
python scripts/dev-module.py display-menu check
node tests/display-menu-layout-browser.cjs
```

打开 `tmp/agent-development/display-menu-preview/index.html` 操作五个设计原稿。打开同目录 `firmware.html` 核对当前实现与主页叠层。闹钟页可上下划动时、分，也可点「模拟本条闹钟响铃」体验停止和稍后提醒。[备忘录](device-memo.md)

勾选「显示触控范围」查看热区，用 `preview --layout <文件>` 试验布局副本。浏览器检查使用 Node.js、Playwright 和 Chromium。

## 2026-12-11 圆屏设计 2.1

五页原稿已通过 360 × 360 浏览器加载检查。固件先完成备忘录重建，圆屏专项通过 88 项，整屏浏览器通过 100 项，备忘录专项另通过 9 项和 30 项浏览器检查。

N32R16 候选 `build-csml6j_f` 构建通过。App 为 3,628,064 B，分区余 2,515,936 B，启动 ELF 为 `30b3e27a03d8…`。使用本地实验配对，安装回读、圆屏操作和三轮有声问答待实机版验收。回退参照已恢复的实机版 `6746079d8685…`。[回退记录](display-menu-device.md#2026-12-11-n32r16-usb-回执缓冲-ab) · [语音交接](voice-handoff.md)

### 计时表盘

番茄钟、闹钟和到时页共用 72 px 数字、刻度、胶囊和色晕。LVGL 与电脑预览读取同一份坐标和 RGB565 底光。固件首次进入时创建控件，读数按秒更新，进度弧只在角度变化时重绘。

- 番茄钟以单调时间计算剩余量。专注和休息分别保存设定，进入页面显示当前计时状态。小智启动的时长单独用于当轮计时。
- 闹钟提供两条可独立编辑的记录。第一条继承现有的每日设置，第二条初始关闭。时分、重复方式、启用状态及稍后提醒一并保存。小智查询和取消读取同一份记录。
- 外圈的圆点按 24 小时时间落在 164 px 圆线上。48 px 触控区沿同一角度内收 20 px。时间接近时，两个点沿外圈对称错开，跨午夜也能分别点选。
- 到时页用「停止」和「5 分钟后」处理当前记录。并发到期按顺序展示，新增提醒只影响它对应的记录。

**构建与验收。** N32R16 候选 `build-a5e7ocoe` 使用本机实际设备配对，App 为 3,671,872 B，App 分区余 2,472,128 B，ELF 为 `cf237fad0a85…`。87 项圆屏专项与 89 项浏览器检查通过，覆盖调时边界、触摸取消、切页计时、两条闹钟同时到期及稍后再响。备忘录另通过 9 项专项与 30 项浏览器检查。

同版装机待核对 App 回读、开机身份、表盘首次打开时的内存、圆屏触摸、语音查询与取消，以及三轮有声问答。已验证回退点为 `6746079d8685…`。[回退记录](display-menu-device.md#2026-12-11-n32r16-usb-回执缓冲-ab) · [语音交接](voice-handoff.md)

### 圆屏 2.1 PSRAM 修复候选

`build-xn1rssdl` 使用 N32R16 本机配对与 r8 资源。App 为 3,674,624 B，应用分区余 2,469,376 B，ELF 为 `2142d92667cd…`。上一候选在聆听中首次打开闹钟后只剩 23 B 内部空闲、连续 DMA 块为 0 B，已恢复原 App。修复版将 LVGL 控件的通用分配优先放入 PSRAM，按 SDK 默认能力回退。显示适配器独立管理 DMA 缓冲。[内存记录](display-menu-device.md#内存阶段对照) · [构建报告](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-xn1rssdl/report.json)

部署、圆屏观察、布局、闹钟及语音看门狗的 44 项主机测试通过。COM4 装机回读及五步圆屏回归通过，62 份样本记录 0 次显示错误、0 个未完成送屏块。实机确认文字和按钮完整、切页与触控正常。番茄钟可调时、暂停和继续，离页持续计时，到时有提示音并可停止。闹钟调时可保存，同版三轮小智问答正常。番茄钟在对话期间到时播放提示音，回主页待机后再次计时，确认到时有提示音和小智播报。首次创建表盘的内存前后值待补采。可用 `deploy-wifi-trial.py recover --run e3c-live-20261211-wifi-clock-psram-live` 回到 `5d9076acfcc5…`。[安装回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261211-wifi-clock-psram-live/install-result.json) · [自动回归](../artifacts/agent-evidence/2026-12-27/e3c-live-20261211-wifi-clock-psram-live/display-regression/run-g2ba0df7/report.json) · [回退点](../artifacts/agent-evidence/2026-12-27/e3c-live-20261211-wifi-grok-transition-live/install-result.json)

## 圆屏 v3 验证记录

- 2026-12-07，79 项电脑端测试和 97 项浏览器检查通过。覆盖睡眠拖动取消、松手保存、边缘切页、两种提醒、主页叠层及替换布局的触点边界。同行复核发现的拖动状态和切页差异已修正并回归。
- N32R16 诊断候选 `build-xzevjpfu` 已构建。App 为 4,611,712 B，分区余 1,532,288 B。App ELF 为 `ff4fac2cd2f0…`，r8 资源包、分区表和六项基线产物已核对。16 MiB 公开版 `build-xgwon6bn` 通过兼容构建，两版生成的布局头文件哈希一致。
- 独立检出的 `build-kxrafb0j` 完成 v3 候选验证。下一次装机采用含备忘录的 v4 候选，同轮抽查睡眠设时、到时操作和主页聆听。[构建记录](agent-development.md#n32r16-独立构建记录) · [备忘录验收](device-memo.md#验收记录)

## 番茄钟验证记录

- 2026-12-07，电脑端专项 76 项通过。生成器拒绝越界、无效回调与页面重排。C++ 测试使用生产按钮注册和计时回调，验证热区边界、离页计时、归零和到时只提醒一次。
- Chromium 54 项通过。布局副本将暂停热区由 `x=[80,280), y=[130,230)` 移到 `x=[157,308), y=[180,253)`。预览边框和生产按钮的边界同时移动，旧触点失效。独立复核后补齐了圆环纹理、读数位置和页面顺序检查。
- N32R16 诊断候选 `build-4thw7_te` 完成构建并核对 App、场景哈希、分区表和 r8。App 为 4,611,872 B，App 分区余 1,532,128 B。后续实机验收使用圆屏 v3 候选。

## 主页与木鱼验证记录

- 38 项电脑端专项检查和 33 项浏览器检查通过，覆盖点击边界、滑动、木鱼反馈、计数和返主页。用替代布局验证了两端参数同步。
- 16 MiB O2f2 公开版与 32 MiB N32R16 实验版构建通过，生成头文件一致。公开版 App 分区余量 27%，实验版的六项保护产物与基线一致。
- 独立评审发现预览存在重复动画循环、奇数宽度的热区错一像素和敲击时序遗漏。修正后三项均已复测。相关回归通过 115/116 项，余下一项是已有的 `emote_display.cc` 历史哈希断言。实屏刷新与 DMA 纳入第三阶段真机验证。

## 工具场景与背景资源

`tool_scenes` 将共享表盘、番茄钟、闹钟、到时页、木鱼和形象工作台三个子页的对象放在同一份布局中。每个对象有固定 ID、控件类型和矩形，可带文字、数据绑定、状态及事件。坐标支持整数和布局 token 的加减乘、整除，生成器先求值并检查 360 × 360 边界，再生成 C++ 常量与事件注册。浏览器和 USB 固定触控读取同一组求值结果。 [布局 JSON](../firmware/body/main/boards/esp_vocat/display-menu-layout.json) · [场景编译器](../firmware/body/scripts/tool_scenes.py)

```mermaid
flowchart LR
    json[布局 JSON · 对象、触区、状态、事件] --> compiler[校验并求值]
    compiler --> cpp[C++ 常量与事件绑定]
    compiler --> preview[浏览器绘制和点击]
    cpp --> widgets[LVGL 共享控件]
    cpp --> touch[USB 测试触点]
    widgets --> controller[计时、存储与采样控制器]
```

例如 `shell_home.recognition` 控制形象页的「外壳识别」。修改它的 `rect` 会同步移动按钮与触区，`text` 更新文案，`event` 连接固件回调，`next` 指向预览目标页。编译器检查目标页与回调对应。番茄钟的 `show` 状态生成位掩码，固件和预览据此控制复位按钮及调时触区。读数、倒计时和传感器信息由页面控制器更新。

`backgrounds` 登记木鱼、备忘录、番茄钟、闹钟和形象五种小贴图，闹钟与到时页共用背景。`max_bytes` 限制完整 RGB565 缓存，当前上限 1,296,000 B，`policy` 可选 `startup` 或 `on_demand`。N32R16 在 LVGL 生命周期内复用缓存，像素只分配到 PSRAM。分配失败或达到预算时由 LVGL 即时缩放。启动日志记录成功数量、实际像素字节和生成时间。 [共用背景入口](../firmware/body/main/boards/esp_vocat/customer_ui/tool_face.cc)

当前场景描述覆盖主要控件、触区与事件。表盘刻度、闹钟动态标记和木鱼动画由现有绘图算法根据布局 token 计算，备忘录列表继续使用现有动态行与存储控制器。主页叠层从配套资源索引解析。

## 共享按钮组件

备忘录确认、番茄钟、闹钟、到时页和形象工作台的 15 个按钮引用 `shared.components.pill_button`。修改它的 `style.pressed_opacity`，场景编译器把求值结果写入 C++ 对象和浏览器数据。默认值为 178，范围为 0–255。读取早期 v7 布局时补齐组件引用，已有坐标、文案和回调继续按原描述求值。

```mermaid
flowchart LR
    shared[共享按钮参数] --> scene[场景矩形、事件与状态]
    scene --> cpp[C++ 常量]
    scene --> preview[浏览器求值结果]
    cpp --> widget[tool_face::Button]
    preview --> browser[共享绘制与按压反馈]
    widget --> check[触区边界、释放和取消检查]
    browser --> check
```

固件的 `deskbot_tool_face::Button` 共用定位、胶囊样式和标签创建。时钟工具使用 34 px 外观和 48 px 触区，外观位于第一个子对象、标签位于第二个子对象。备忘录确认保留完整 48 px 胶囊和一个标签子对象。页面通过原接口更新文字与选中态，保存、删除、计时和提醒由页面回调处理。默认样式只创建一份，按钮对象数沿用原有结构。

电脑验证沿现有两个模块入口执行。备忘录专项包含生成头文件、共用 C++ 按钮、容量与重启读取。浏览器专项将共享透明度改为 199，同时移动按钮，核对备忘录与番茄钟的按压效果、旧触点、完整触区和取消后的恢复。 [模块入口](agent-development.md#模块) · [布局专项](../tests/test_display_menu_layout.py) · [浏览器专项](../tests/display-menu-layout-browser.cjs)

## 查看场景契约

要调整备忘录里的「取消」，先查 `memo.cancel`。JSON 给出求值后的触区、处理事件、按下时的不透明度，以及共用组件在其他页面的使用位置。新增或调整布局时，也可以用 `--layout` 读取一份布局副本。

```powershell
python scripts/dev-module.py display-menu contract --scene memo --object cancel
python scripts/dev-module.py display-menu contract --output tmp/agent-development/display-menu-contract.json
```

`--scene` 输出整页，带 `--object` 时只输出指定对象。`source_sha256` 记录输入文件的字节摘要，`compiled_sha256` 记录全部工具场景的求值结果。按对象筛选时，全场景摘要与共用组件的引用列表仍可用来核对改动的范围。触区采用 `[x, y, width, height]`，单位为像素。

指南读取相同的产物来展示参数。圆屏专项验证布局和触控，CI 将完整契约随专项报告一起归档。 [控件契约查询](../artifacts/esp-design/index.html#scene-contract) · [CI 作业](../.github/workflows/host-checks.yml)

## 喝水计数样板

在[电脑上试一杯](../artifacts/esp-design/index.html#feature-templates/sip-counter)。短按两次「喝一杯」，再按住拖开，仍是两杯。点「减一杯」就剩一杯。长按、移出、切页取消当次操作。当前设计累计 0 到 9999 杯，手势容差为 10 px，取自 `tool_ui.sip`。

`sample_pages` 单独描述样板。用 `offline-ci` 构建时，沿木鱼方向翻过形象工作台，下一页就是喝水计数，再翻一页回到主页。页面管理器把新页面插到队首，所以源码中先注册 `SIP`，再注册 `SHELL`。日常版与设备诊断版沿用原有六页。

`tool_scenes.sip` 定义标题、数字、单位和加减触区。番茄钟和喝水页共用背景、数字字体与按钮组件，五张背景的缓存上限仍为 1,296,000 B。旧版 v7 布局沿用已有时钟尺寸，读取时补上样板。

`sip_counter.h` 管理手势与杯数，`sip_store.h` 读写 `deskbot_sip/cups`。连续点按时，后台取走最新杯数再写入。写入期间的新点按会排到下一次保存。即使前一次写入失败，后一次仍能执行。显示锁只用于更新失败提示。

ESPDesign 内嵌试用重新开始时归零。运行 `python scripts/dev-feature.py sip-counter preview` 生成完整预览，杯数单独保存在浏览器，滑动到主页再返回或刷新即可检查。电脑 C++ 专项使用固件计数与存储代码，模拟 NVS 驱动。实机的触摸、显示和断电恢复随同版安装验收。
