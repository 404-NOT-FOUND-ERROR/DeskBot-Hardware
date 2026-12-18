# 圆屏与菜单布局

工具界面以 [圆屏设计 2.1](round-ui/design-v2.1.html) 为准。固件构建和电脑回归预览使用同一份布局 JSON 定位页面、控件和主页叠层。[布局 JSON](../firmware/body/main/boards/esp_vocat/display-menu-layout.json) · [Mosaico 电脑预览](https://github.com/esp-mosaico/esp-mosaico-utils/tree/f58f4f9e5363f908b17a8e1ea8fdf4dd77561ef1/mosaico-tools/tools/gsp-sim)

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

## 共享颜色与控件

`shared.colors` 定义颜色值。颜色字段可写为 `{"color_token":"surface"}`，编译器将引用展开成颜色。备忘录、番茄钟、睡眠和到时提醒共用底色，三个计时场景共用读数前景色。原来直接写颜色的布局也可以生成。

`shared.components` 可声明对象类型和默认样式。新版页面按 172 px 安全半径布置内容，主要触区至少 48 × 48 px。备忘录删除操作复用胶囊按钮。

## 备忘录场景

布局 JSON 给出标题、待办数、列表矩形、行高、勾选、外圈弧和紫藤主题。构建时将色晕采样为 120 × 120 RGB565 贴图，固件和预览读取同一份像素。右侧圆弧的长度和位置随列表可见比例及滚动量更新。

列表、空态、删除说明与两个按钮共用同一份场景描述。读取旧 v7 布局时补齐缺失的场景与间距参数，按原列表宽度计算按钮。用宽 181 px 的旧布局副本验证迁移，点击旧按钮位置、两按钮间的间隔和边界外像素均保留确认页，新触点可取消或删除。C++ 主机测试使用迁移后生成的头文件及固件的定位和触摸检查函数。[备忘录数据规则](device-memo.md#列表版需求) · [备忘录专项](../tests/test_device_memo.py)

N32R16 候选 `build-gc1s636_` 已构建并安装。App 为 3,680,352 B，分区余 2,463,648 B。备忘录通过 9 项主机测试与 38 项浏览器检查，圆屏专项通过 110 项主机测试与 105 项浏览器检查。同版 16 步自动回归与主人报告的实屏操作均通过。[构建报告](../tmp/agent-development/build-runs/build-gc1s636_/report.json) · [备忘录回归](../tmp/agent-development/module-checks/device-memo-hgmjttv3/report.json) · [同版实机记录](baseline-status.md#12-月-18-日圆屏工具版)

## 木鱼和形象工作台

木鱼沿用原稿的檀金鱼身、木纹和槌子。短点一次立即计数并播放原来的声音，动画期间保持固定触区。底座按键复用同一条敲击入口。停止敲击约两秒后，将累计次数写入本体 NVS，切页和重启可继续计数。

形象工作台显示当前角色，并可打开「外壳识别」和「登记档案」。识别页只在可见时每 500 ms 查询一次底座，显示实际三轴读数和识别状态。档案栏读取本体识别器的登记值。现有 A/B Demo 档案存于电脑，换壳登记及角色采用由电脑工作台确认。预览展示底座未连接时的状态。[现有 A/B 档案](shell-field-calibration-20261117.md)

鱼身、槌子、通用外壳轮廓和图标从原稿一次性栅格化，固件与预览共用同一组 RGB565A8 像素。修改原稿图形或配色后运行 `node scripts/render-round-tool-art.cjs` 更新资源。常规固件构建直接从生成的资源打包，浏览器只用于更新图形和运行预览。[资源生成](../scripts/render-round-tool-art.cjs)

2026-12-12，当前实机 `build-x70rq1c3` 已通过包含木鱼的 16 步圆屏回归。形象、外壳识别和登记档案首次进入时各创建一套控件，之后复用。切换时保留同一背景，识别页仅在可见时刷新。子页实屏观感和底座实际读数在同版集中验收。 [固件预览](../tmp/agent-development/display-menu-preview/firmware.html) · [架构与回归](firmware-performance-architecture.md#2026-12-12--音频与工具页优化)

## 主页叠层

主页叠层按对象名解析到 r8 的 `index.json`。`listen_anim` 使用配套聆听动画，`toast_label` 承载字幕、通知和配网提示。状态图标、电量、充电与时钟沿用同一份 GFX 布局。配网提示入口为 `WifiBoard::EnterWifiConfigMode`，浏览器使用示例热点名和网址。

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

`build-xn1rssdl` 使用 N32R16 本机配对与 r8 资源。App 为 3,674,624 B，应用分区余 2,469,376 B，ELF 为 `2142d92667cd…`。上一候选在聆听中首次打开闹钟后只剩 23 B 内部空闲、连续 DMA 块为 0 B，已恢复原 App。修复版将 LVGL 控件的通用分配优先放入 PSRAM，按 SDK 默认能力回退。显示适配器独立管理 DMA 缓冲。[内存记录](display-menu-device.md#内存阶段对照) · [构建报告](../tmp/agent-development/build-runs/build-xn1rssdl/report.json)

部署、圆屏观察、布局、闹钟及语音看门狗的 44 项主机测试通过。COM4 装机回读及五步圆屏回归通过，62 份样本记录 0 次显示错误、0 个未完成送屏块。实机确认文字和按钮完整、切页与触控正常。番茄钟可调时、暂停和继续，离页持续计时，到时有提示音并可停止。闹钟调时可保存，同版三轮小智问答正常。番茄钟在对话期间到时播放提示音，回主页待机后再次计时，确认到时有提示音和小智播报。首次创建表盘的内存前后值待补采。可用 `deploy-wifi-trial.py recover --run e3c-live-20261211-wifi-clock-psram-live` 回到 `5d9076acfcc5…`。[安装回执](../tmp/e3c-live-20261211-wifi-clock-psram-live/install-result.json) · [自动回归](../tmp/e3c-live-20261211-wifi-clock-psram-live/display-regression/run-g2ba0df7/report.json) · [回退点](../tmp/e3c-live-20261211-wifi-grok-transition-live/install-result.json)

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
