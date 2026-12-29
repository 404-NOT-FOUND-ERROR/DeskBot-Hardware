# 本体传感器实验

IMU、Wi-Fi CSI 与近场相认使用独立诊断候选。实验通过 USB 启动单次采样，设备记录传感器数据、运行内存和期间的圆屏状态。IMU 与 CSI 采样 18 秒，相认采样 7 秒。采样自动结束，也可关闭 USB 会话中止。数据写入本机 `tmp/agent-development/sensor-observations/`，与正式生活存档分开。

## 近场相认

两台桌宠通过当前 Wi-Fi 信道上的 ESP-NOW 广播互相发现。每轮使用临时编号，不经过云端，也不写入生活存档。双方都在主页待机时才发送。单轮持续 7 秒，每 240 毫秒广播一次。收到同一编号至少 3 次、跨度超过 1 秒且 RSSI 不低于 −58 dBm 时，触发一次现有的待机短表情。现阶段的 RSSI 门槛用于首轮对照，后续按真实摆放位置校准。

实机验证时，两台设备需连接到同一 2.4 GHz 接入点并运行同一试验版。先分别记录独处基线，再并排运行两端采样，最后移开一台重测。报告按设备、开机和采样编号关联收到的广播、RSSI、表情调度、丢帧和圆屏状态。不同位置的记录用于区分并排、同屋远处和隔墙表现。

```mermaid
flowchart LR
    A["桌宠 A 临时广播"] --> B["Wi-Fi 信道内直接收发"]
    B --> C["桌宠 B 筛选编号与 RSSI"]
    C --> D["连续包与停留时间门槛"]
    D --> E["主页待机短表情"]
    E --> F["ESP-NOW 关闭并恢复常态"]
```

### 双机试装结果

两台本体都安装了相认版 \`build-4fv7az6c\`。第二台从官方配置更新为配套的 32 MiB 引导程序、分区表和 8 MiB 表情包。两台的 App 回读和启动身份通过，第二台刷完在首次启动前的 NVS 回读一致。 [构建](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-4fv7az6c/report.json) · [第一台安装](../artifacts/agent-evidence/2026-12-27/e3c-live-20261214-wifi-peer-paired/install-result.json) · [第二台安装](../artifacts/agent-evidence/2026-12-27/e3c-live-20261214-wifi-peer-com17-live/matched-layout-write.json) · [第二台启动](../artifacts/agent-evidence/2026-12-27/e3c-live-20261214-wifi-peer-com17-live/matched-layout-boot.json)

分别开启单机采样时，两台都没有收到相认包或调度招呼。配套安装后，两台在 Wi-Fi 信道 11 完成两轮双机采样。每轮双方识别出的临时编号都与对端一致，两轮均未记录发送错误、接收队列丢弃和送屏错误。第二轮双方各记录 20 条对端广播，设备日志分别确认调度「开心」和「眨眼」各一次。 [第一台单机](../artifacts/agent-evidence/2026-12-27/agent-development/sensor-observations/peer-alone-4yvq3qej/report.json) · [第二台单机](../artifacts/agent-evidence/2026-12-27/agent-development/sensor-observations/peer-alone-0o58t0i1/report.json) · [双机第一轮](../artifacts/agent-evidence/2026-12-27/agent-development/sensor-observations/peer-dual-matched_layout-3w30bxui/report.json) · [双机第二轮与表情日志](../artifacts/agent-evidence/2026-12-27/agent-development/sensor-observations/peer-dual-playback-c3c3zdvs/report.json)

试装使用 USB 开启 7 秒采样窗口，沿用现场摆位，未量距离。实际圆屏观感和远处、隔墙触发情况待现场验证。

## 硬件和信号

本体在共享 I²C0（SCL GPIO1、SDA GPIO2）的地址 `0x68` 读取芯片 ID `0x24`。乐鑫 BMI270 组件借用原有控制器，加载配置后将加速度计与陀螺仪设为 50 Hz，量程分别为 ±4 g 和 ±500 °/s。采样报告记录总线、配置加载、配置读写、启用、待机和释放的返回值。

Wi-Fi CSI 在诊断构建中启用。采样期间，设备以 10 Hz 向当前 AP 网关发送短 ping，读取 AP 到本机的 20 MHz LLTF 数据，按信道、MAC 和接收方向过滤。每 40 ms 最多收一帧，16 项静态队列满时累计丢弃数。每帧记录序号、RSSI、无线格式、AGC／FFT 增益、首字无效标记和 8 个固定子载波的功率，报告当前无线信道。

IMU 每行给出原始三轴加速度与角速度。CSI 子载波功率从接收复数值平方后计算，同一报告按 Wi-Fi 格式与增益分组统计，并记录增益切换次数。报告把两种传感器各自的采样率、间隔、错误、丢帧、采样前后内部内存及显示错误放在一起。

CSI 采样保留最多 450 帧到 PSRAM。无线回调投递到静态队列，工作任务写入缓存并输出实时记录。停止 CSI 和 Ping 后，再输出一轮带相同序号与时间戳的缓存记录。电脑按序号合并，核对重复内容、连续序号和设备计数，报告实时收到、重传收到和补回的条数。原始解析行保存在 `display.log`。

```mermaid
flowchart LR
    gateway["网关下行包"] --> radio["信道与收发地址筛选"]
    radio --> queue["16 帧静态队列"]
    queue --> worker["采样工作任务"]
    worker --> retained["PSRAM 有界缓存"]
    worker --> live["USB 实时记录"]
    retained --> replay["停止采样后重传"]
    live --> host["序号合并与完整性核对"]
    replay --> host
    host --> report["同版采样报告"]
```

## 乐鑫项目参考

参考固定提交 `8633d67152db2808f141cc1595970aa9cf406045`。路由器示例支持 ESP32-S3，使用网关 Ping 产生下行 CSI，记录帧序号、原始复数值、无线格式和增益。DeskBot 首轮沿用 10 Hz 流量与 8 个子载波功率，先测完整回传和静置重复性。官方示例使用 100 Hz，可在后续与语音共存实验中对照采样率。 [ESP-CSI 路由器示例](https://github.com/espressif/esp-csi/tree/8633d67152db2808f141cc1595970aa9cf406045/examples/get-started/csi_recv_router)

感知示例通过 FSM 管理信号源和活动状态，提供基线重置、进入／退出阈值、活动确认与保持时间，以及串口诊断入口。DeskBot 接续顺序为静置重复采样、动作对照、现场基线与活动阈值、语音共存测试，再将活动事件接入体验层。 [感知示例](https://github.com/espressif/esp-csi/tree/8633d67152db2808f141cc1595970aa9cf406045/examples/esp-radar/wifi_sensing_demo) · [校准与过滤说明](https://github.com/espressif/esp-csi/tree/8633d67152db2808f141cc1595970aa9cf406045/examples/esp-radar/console_test)

## 构建和检查

沿用最近装机候选生成的本机 Wi-Fi 配对目录。

```powershell
$deskbotPair = 'tmp/agent-development/build-runs/build-io2g5g46/wifi'
python scripts/idf-build.py doctor
python scripts/idf-build.py build --wifi-profile $deskbotPair --procedural-face --display-lab --frame-deadline --sensor-lab imu
python scripts/idf-build.py inspect --run latest
python scripts/idf-build.py build --wifi-profile $deskbotPair --procedural-face --display-lab --frame-deadline --sensor-lab csi
python scripts/idf-build.py inspect --run latest
python scripts/idf-build.py build --wifi-profile $deskbotPair --procedural-face --frame-deadline --sensor-lab peer
python scripts/idf-build.py inspect --run latest
python scripts/dev-module.py sensor-lab check
python scripts/dev-module.py sensor-lab check --browser
python scripts/dev-module.py xiaozhi-voice check
```

构建报告记录实验模式、App／ELF 和工具链。IMU 构建校验 `bmi270_sensor_create` 已链接，CSI 校验 `esp_wifi_set_csi`，相认校验 `esp_now_init` 与广播收发接口。CSI 只允许应用配置中的 `ESP_WIFI_CSI_ENABLED` 改变，其他生效配置按 N32R16 基线校验。

## 运行一项条件

将与采样器相同的构建报告路径传给工具。工具读取设备广播，核对芯片、内存、App 哈希和开机编号，通过 USB 查询圆屏状态，确认设备在主页待机后才启动采样。

```powershell
python -m scripts.sensor_lab --build-report 'tmp/agent-development/build-runs/<构建编号>/report.json' --port COM4 --label rest
```

IMU 条件使用 `rest`、`lift`、`tilt`、`replace`、`head_touch`、`table_tap`、`base_turn` 或 `voice`。CSI 条件使用 `quiet`、`seated`、`near_hand`、`pass`、`table_tap` 或 `voice`。相认条件使用 `alone`、`beside`、`across_room`、`behind_wall` 或 `voice`。每次运行只做一种动作。保持桌宠、底座、热点和人与桌面的距离固定，重复同一条件三次，再比较空场。

每次报告关联设备 ID、boot ID、固件 ELF、传感器芯片或信道、18 秒采样记录及开始和结束的显示观察。报告记录队列丢帧。重启、显示错误、App 不符或样本条数不符时，结果会标记异常。

## 实验次序

先测静止桌面，再测拿起、轻倾、放回、摸头、敲桌、底座旋转和语音时段。每项动作与静置基线使用相同位置和持续时间。结果看角速度、重力向量、RSSI、子载波变化、采样间隔、丢帧和内存余量，判断动作信号是否稳定、相邻条件是否容易区分。

CSI 另测手靠近与移开、旁人经过、不同热点和桌面空场。逐种条件重复观察后，再判断值得接入哪一段日常体验。实验固件版本、构建哈希、运行报告和回退事务一起归档。

## 首轮实机结果

IMU 与 Wi-Fi CSI 分别在同一台 COM4 本体试装。两份候选均通过 App 回读、启动身份检查和 5 步圆屏自动回归，随后执行静置采样并各自恢复日常版。

| 实验 | 静置采样结果 | 同版证据 |
| --- | --- | --- |
| IMU | 在地址 `0x68` 读到 BMI270 芯片 ID `0x24`。驱动初始化失败，六轴样本为 0。 | [构建](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-lrcfr95h/report.json) · [安装](../artifacts/agent-evidence/2026-12-27/e3c-live-20261214-wifi-imu-trial/install-result.json) · [采样](../artifacts/agent-evidence/2026-12-27/agent-development/sensor-observations/imu-rest-xl6dojw2/report.json) · [恢复](../artifacts/agent-evidence/2026-12-27/e3c-live-20261214-wifi-imu-trial/recover-result-001.json) |
| Wi-Fi CSI | 信道 1，采样 18 秒。设备计数 154 帧，电脑记录 153 帧，记录速率约 8.49 Hz，最大间隔 303 ms。设备报告队列丢帧为 0，整轮标记为 `capture_incomplete`。 | [构建](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-keiyrk4p/report.json) · [安装](../artifacts/agent-evidence/2026-12-27/e3c-live-20261214-wifi-csi-trial/install-result.json) · [采样](../artifacts/agent-evidence/2026-12-27/agent-development/sensor-observations/csi-quiet-45grncm_/report.json) · [恢复](../artifacts/agent-evidence/2026-12-27/e3c-live-20261214-wifi-csi-trial/recover-result-001.json) |

两次恢复均通过 App 区逐字节回读和 App 区外静态 Flash 校验。最终运行 `build-io2g5g46`，主页待机连续 6 次状态回读，显示错误和未完成送屏块均为 0。两次恢复的 NVS 有效项均无增减，闹钟和备忘录记录一致，变化项为木鱼计数和 WebSocket 令牌。 [恢复后观察](../artifacts/agent-evidence/2026-12-27/agent-development/device-observations/display-menu-uq56w3k2/report.json)

后续编号复测补全了样本序列，并定位到采样期间的显示 DMA 分配失败。 [CSI 编号复测](#csi-编号复测)

## BMI270 静置复测

首轮读到了芯片 ID，旧初始化路径返回失败。修复版 `build-1f4bq1hh` 改用乐鑫组件，在同一次开机完成两轮静置采样。每轮采 18 秒，设备与电脑均记录 782 条六轴数据，实际记录速率均为 43.61 Hz，最大采样间隔分别为 125 ms 和 137 ms。静置加速度模长均值分别为 0.999 g 和 0.998 g，读取错误和显示错误均为 0。 [构建](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-1f4bq1hh/report.json) · [第一轮采样](../artifacts/agent-evidence/2026-12-27/agent-development/sensor-observations/imu-rest-tkrf_but/report.json) · [第二轮采样](../artifacts/agent-evidence/2026-12-27/agent-development/sensor-observations/imu-rest-fe63_dq9/report.json)

同版通过 5 步圆屏回归。试装后恢复 `build-io2g5g46`，App 回读、App 区外静态 Flash、启动身份和主页待机观察通过。NVS 有效项无增减，闹钟和备忘录内容一致，变化项为木鱼计数和 WebSocket 令牌。 [安装](../artifacts/agent-evidence/2026-12-27/e3c-live-20261220-wifi-imu-init-live/install-result.json) · [圆屏回归](../artifacts/agent-evidence/2026-12-27/e3c-live-20261220-wifi-imu-init-live/display-regression/run-9bjztlgo/report.json) · [恢复](../artifacts/agent-evidence/2026-12-27/e3c-live-20261220-wifi-imu-init-live/recover-result-001.json) · [恢复后观察](../artifacts/agent-evidence/2026-12-27/agent-development/device-observations/display-menu-c73t7t4v/report.json) · [NVS 核对](../artifacts/agent-evidence/2026-12-27/e3c-live-20261220-wifi-imu-init-live/rollback-nvs-audit.json)

两轮静置记录可用于对照拿起、轻倾和放回。短动作识别、功耗和与小智语音并发的表现待实测。

## CSI 编号复测

候选 `build-p7_m8ne7` 的 App ELF 为 `45991ec5e3a04eac9104a1291ce36b6e3e2c6c49e8a150c9ede84ab3cc0d3fbe`。App 回读、App 外静态 Flash、安装时 NVS、启动身份和 5 步圆屏自动回归通过。实际编译的 UDP 源码摘要与日常版一致。 [构建](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-p7_m8ne7/report.json) · [安装](../artifacts/agent-evidence/2026-12-27/e3c-live-20261220-wifi-csi-numbered/install-result.json) · [圆屏回归](../artifacts/agent-evidence/2026-12-27/e3c-live-20261220-wifi-csi-numbered/display-regression/run-nwr6pg_z/report.json)

18 秒静置记录包含 179 帧，实际记录速率为 9.95 Hz，最大间隔为 155 ms。实时收到 159 帧，缓存重传收到 177 帧，合并后序号完整，补回 20 帧，队列丢帧为 0。6 行日志损坏使本轮状态为 `capture_incomplete`。AGC／FFT 增益切换 111 次，后续动作对照需同时检查增益变化。 [采样与完整性报告](../artifacts/agent-evidence/2026-12-27/agent-development/sensor-observations/csi-quiet-xq93psqy/report.json)

采样开始后出现 `Failed to allocate priv TX buffer` 和 `Blit area failed: ESP_ERR_NO_MEM`。连续内部 DMA 块的采样值从 9,728 B 降至最低 2,688 B。整轮记录 1,117 条显示错误与 376 个未完成送屏块，错误从实时采样阶段开始，并延续到缓存重传初期。当前证据指向 CSI、Ping 与采样任务并行时的内部 DMA 内存压力。 [现场日志](../artifacts/agent-evidence/2026-12-27/agent-development/sensor-observations/csi-quiet-xq93psqy/display.log)

随后恢复 `build-io2g5g46`。App 回读、App 外静态 Flash 和启动身份通过，主页待机连续 6 次回读均正常，显示错误及未完成送屏块均为 0。NVS 有效项无增减，闹钟与备忘录内容一致，变化项为木鱼计数和 WebSocket 令牌。 [恢复回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261220-wifi-csi-numbered/recover-result-001.json) · [恢复后观察](../artifacts/agent-evidence/2026-12-27/agent-development/device-observations/display-menu-2ppthcwa/report.json) · [NVS 核对](../artifacts/agent-evidence/2026-12-27/e3c-live-20261220-wifi-csi-numbered/rollback-nvs-audit.json)

## CSI 与圆屏共存实测

`build-0nosi7kf` 将 CSI 采样任务的 4 KiB 栈放入 PSRAM。采样工具发现送屏错误时会结束 USB 会话。候选通过 App 回读、App 外静态 Flash、启动身份核验和 5 步圆屏自动回归，实际编译的 UDP 源码摘要与日常版一致。 [构建](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-0nosi7kf/report.json) · [安装](../artifacts/agent-evidence/2026-12-27/e3c-live-20261220-wifi-csi-psram/install-result.json) · [圆屏回归](../artifacts/agent-evidence/2026-12-27/e3c-live-20261220-wifi-csi-psram/display-regression/run-idg8exje/report.json)

同一次开机完成三轮静置、三轮手靠近和三轮走过桌边，每轮采 18 秒，信道均为 1。九轮共 1,582 帧，实时与重传数据一致，队列丢帧、显示错误和未完成送屏块均为 0。各轮观测到的最大连续内部 DMA 块最低为 5,888 B，内部 SRAM 低水位为 15,216 B。动作按页面第 6–11 秒的提示执行，由体验者确认完成。一次重做前的记录留档。三轮静置由程序启动，现场人员状态未标注。 [动作确认](../artifacts/agent-evidence/2026-12-27/e3c-live-20261220-wifi-csi-psram/action-guide.json) · [九轮记录与对照](../artifacts/agent-evidence/2026-12-27/e3c-live-20261220-wifi-csi-psram/action-comparison.json)

将八个子载波的功率转成幅度，每帧除以幅度总和，再取每轮第 1–6 秒的中位谱形为基线。下表比较第 6–11 秒的谱形偏移和相邻帧变化，两项均使用欧氏距离，列出各轮 P90 的范围。

| 条件 | 三轮帧数 | 谱形偏移 P90 | 相邻帧变化 P90 |
| --- | --- | --- | --- |
| 静置 | 180 / 179 / 180 | 0.0176–0.0352 | 0.0209–0.0218 |
| 手靠近 | 154 / 178 / 180 | 0.0184–0.0272 | 0.0208–0.0230 |
| 走过桌边 | 180 / 180 / 171 | 0.0157–0.0186 | 0.0206–0.0227 |

手靠近时，三轮的偏移中位数均高于各自动作前的水平。两类动作的变化范围仍与静置对照重叠，现有指标不足以作为日常互动的触发依据。本轮采用 10 Hz 网关探测、八个子载波和页面时间提示，增益字段用于诊断。 [对照方法与数据](../artifacts/agent-evidence/2026-12-27/e3c-live-20261220-wifi-csi-psram/action-comparison.json)

实验后已恢复日常固件 `build-io2g5g46`。App 回读、App 外静态 Flash 和启动身份通过，主页待机连续 7 次回读均正常。闹钟与备忘录内容一致，NVS 有效项无增减，变化项为木鱼计数和 WebSocket 令牌。 [恢复回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261220-wifi-csi-psram/recover-result-001.json) · [恢复后观察](../artifacts/agent-evidence/2026-12-27/agent-development/device-observations/display-menu-z3u7lc0j/report.json) · [NVS 核对](../artifacts/agent-evidence/2026-12-27/e3c-live-20261220-wifi-csi-psram/rollback-nvs-audit.json)

## CSI 固定链路穿行对照

沿用将采样任务栈放入 PSRAM 的 `build-0nosi7kf`。手机热点、桌宠和底座保持原位，布置时建议间距 1.5–2 米，实际距离未测量。体验者在同一起点静止或按页面提示穿过两者之间，每轮结束确认动作。三组按「静止 → 穿行」交替，各采 18 秒。安装回读和同次开机的五步圆屏回归通过。 [现场布置](../artifacts/agent-evidence/2026-12-27/e3c-live-20261214-wifi-csi-path-r2/layout.json) · [安装回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261214-wifi-csi-path-r2/install-result.json) · [圆屏回归](../artifacts/agent-evidence/2026-12-27/e3c-live-20261214-wifi-csi-path-r2/display-regression/run-j7mq9i5s/report.json)

六轮均在同一次开机和 Wi-Fi 信道 11 完成，共 1,045 帧。USB 实时与重传记录一致，采样队列丢帧、圆屏错误及未完成送屏块均为 0。用八个子载波的归一化谱形，比较第 6–11 秒提示窗口的谱形偏移与相邻帧变化。偏移以各轮第 1–6 秒的中位谱形为基准。 [动作确认](../artifacts/agent-evidence/2026-12-27/e3c-live-20261214-wifi-csi-path-r2/action-guide.json) · [采样及对照数据](../artifacts/agent-evidence/2026-12-27/e3c-live-20261214-wifi-csi-path-r2/action-comparison.json)

| 组次 | 静止／穿行帧数 | 谱形偏移 P90（静止／穿行） | 相邻帧变化 P90（静止／穿行） |
| --- | --- | --- | --- |
| 1 | 178 / 154 | 0.1225 / 0.1554 | 0.0690 / 0.1449 |
| 2 | 178 / 179 | 0.0788 / 0.1172 | 0.0684 / 0.1366 |
| 3 | 180 / 176 | 0.0226 / 0.1141 | 0.0244 / 0.1465 |

三组穿行的谱形偏移均高于同组静止，第一轮静止仍高于后两轮穿行。六轮的相邻帧变化按条件分开，可作为下一轮复测指标。当前结果来自一套布置，浏览器提示与动作开始的时间差未测量，增益也未补偿。

实验后恢复日常固件 `build-io2g5g46`，App 和 App 外静态 Flash 回读一致，主页待机连续 6 次回读正常。闹钟和备忘录内容一致。NVS 中音量、亮度、木鱼计数和小智连接令牌有变化。 [恢复回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261214-wifi-csi-path-r2/recover-result-001.json) · [恢复后观察](../artifacts/agent-evidence/2026-12-27/agent-development/device-observations/display-menu-4ismk4f6/report.json) · [NVS 核对](../artifacts/agent-evidence/2026-12-27/e3c-live-20261214-wifi-csi-path-r2/rollback-nvs-audit.json)

## CSI 新摆位复测

主人将热点放到离桌约两米的位置，站在热点与桌宠之间。设备继续使用 `build-0nosi7kf`，五轮已确认的静置、穿行、就坐静止、静置、穿行共记录 898 帧。五轮均完成序号核对，队列丢帧、显示错误和未完成送屏块均为 0。第六轮就坐采样出现 7 条显示错误，有效样本为 0，现场采样结束。日志记录 `Failed to allocate priv TX buffer` 与 `ESP_ERR_NO_MEM`。 [现场布置](../artifacts/agent-evidence/2026-12-27/e3c-live-20261214-wifi-csi-layout-r3-live/layout.json) · [动作确认](../artifacts/agent-evidence/2026-12-27/e3c-live-20261214-wifi-csi-layout-r3-live/action-guide.json) · [异常轮日志](../artifacts/agent-evidence/2026-12-27/agent-development/sensor-observations/csi-seated-3dsr7_g9/display.log)

恢复事务返回 `original_restored`，对应实验前配套的相认基线 `build-4fv7az6c`，ELF 为 `79d893d6e0aa3be328417734942371fdb079d3338a2c5e84051114970b543734`。恢复器已校验回读与启动身份。 [恢复回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261214-wifi-csi-layout-r3-live/recover-result-001.json)

## CSI 显示 DMA 预留

新摆位异常轮在启动 CSI 前记录到最大连续内部 DMA 块为 3,712 B，圆屏当时允许每段提交 4,092 B。SPI 为 PSRAM 像素申请内部中转缓冲时返回 `ESP_ERR_NO_MEM`。本轮 CSI 诊断配置在面板初始化时预留两个各 2,048 B 的内部 DMA 槽，并为短命令预留 4 B 缓冲。每个事务独占一个槽，收到完成回执后复用，图像按槽容量连续分段提交。

```mermaid
flowchart LR
    pixels[PSRAM 像素缓冲] --> copy[复制至已预留的 DMA 槽]
    copy --> queue[SPI 双槽队列]
    queue --> done[对应事务完成]
    done --> copy
```

构建入口按 `--sensor-lab csi` 选择该策略，记录 `lcd_color_dma`，归档编译数据库中实际使用的 SPI 源文件及摘要。模块专项复用真实 SDK 函数，验证运行期间 DMA 分配失败时的像素一致性、全屏与条带传输、队列失败后的复用，以及启动时部分分配失败的清理。 [DMA 策略](../protocol/lcd_spi_short_dma.py) · [原生检查](../tests/test_display_psram_e3f9d2.py) · [构建核对](../scripts/idf-build.py)

### 12 月 21 日连续采样

`build-ervj7by2` 的 ELF 为 `01dc1eca83ce196b72606cb3900ff6f86cf7c21fdd4c751885bb4462870f4a7e`，App 为 3,696,816 B，分区余 2,447,184 B。构建与归档复核通过，保留 9 条依赖、`app_ifft` 和闹钟页面的编译警告。实际 UDP 接收源码摘要为 `b53f8600…37d33`。COM4 安装后的 App、NVS、应用区外静态 Flash、启动身份与 DMA 双槽启动日志均通过核对。 [构建报告](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-ervj7by2/report.json) · [安装回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261221-wifi-csi-dma-live/install-result.json)

同一次开机 `boot-21e841d5cb9e4959d203b9fe4a6bac3f` 连续完成 12 轮，每轮 18 秒，共记录 2,123 帧。每轮实时记录与缓存重传一致，序号完整，传感器错误、队列丢帧、显示错误与未完成送屏块均为 0。采样速率为 8.50–10.01 Hz。开始与结束时最大连续内部 DMA 块均为 12,800 B，期间显示状态采样的最低值为 9,728 B，内部 SRAM 低水位为 18,800 B。人员动作和环境条件记为未标注。 [逐轮报告与原始采样链接](../artifacts/agent-evidence/2026-12-27/e3c-live-20261221-wifi-csi-dma-live/pressure-report.json)

采样区间内完整包含的 48 个显示统计窗口，活动送屏间隔的窗口 P95 最高为 80.0 ms，单次最大间隔为 137.8 ms。5 步基础回归与采样后的 16 步工具回归均在同次开机通过，涵盖木鱼、备忘录、闹钟、番茄钟、聆听中切页和到时停止。实屏观感、三轮真人有声问答、CSI 与回复音频并行采样仍待现场确认。 [基础回归](../artifacts/agent-evidence/2026-12-27/e3c-live-20261221-wifi-csi-dma-live/display-regression/run-op4i4ke0/report.json) · [工具回归](../artifacts/agent-evidence/2026-12-27/e3c-live-20261221-wifi-csi-dma-live/display-regression/run-qmpd959_/report.json)

33 项传感器专项、24 项构建归档／DMA／安装回归及 17 项小智语音专项通过。 [传感器专项](../artifacts/agent-evidence/2026-12-27/agent-development/module-checks/sensor-lab-hrbfe_xs/report.json) · [语音专项](../artifacts/agent-evidence/2026-12-27/agent-development/module-checks/xiaozhi-voice-m2y8ci67/report.json)

试验后恢复 COM4 的配套相认版 `build-4fv7az6c`。恢复回执确认 App 回读、应用区外静态 Flash 和启动身份，随后 10 次读到主页待机，显示错误与未完成送屏块均为 0。安装前后 NVS 字节一致。工具回归后、恢复前的逻辑值比较显示木鱼计数和小智连接令牌发生运行时变化，备忘录、闹钟、外壳档案和联网配置记录保持一致；恢复事务只写 App 区。 [恢复回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261221-wifi-csi-dma-live/recover-result-001.json) · [恢复后观察](../artifacts/agent-evidence/2026-12-27/agent-development/device-observations/display-menu-5a3z6vjh/report.json) · [NVS 核对](../artifacts/agent-evidence/2026-12-27/e3c-live-20261221-wifi-csi-dma-live/nvs-audit.json)

## CSI 离线回放

打开工作台「CSI 实验」，选一个摆位，点击方法名就能对比伸手、走过桌边和穿过热点与桌宠之间的触发情况。逐秒图展示触发前后的有效数据、峰值距阈值的差距、信道和接收信号强度。下方可查看更换静置校准轮后，漏报和误报怎样变化。 [回放页面](../artifacts/csi-replay/index.html) · [输入清单](../contracts/csi-replay.v1.json) · [完整结果](../artifacts/csi-replay/report.json)

```mermaid
flowchart LR
    reports[原采样与动作确认] --> validate[身份、序号、显示核对]
    validate --> excluded[异常或重做记录及原因]
    validate --> grid[100 ms 时间格 · 空缺保留]
    grid --> windows[1 s 内的 P90 与中位数 · 覆盖检查]
    windows --> calibration[保留静置轮 · 现场校准]
    windows --> reference[固定链路 · 探索阈值]
    calibration --> replay[直接阈值与连续确认]
    reference --> replay
    replay --> evaluation[其他轮次 · 按动作统计新触发与静置误报]
    calibration --> rotate[轮换静置校准 · 其余轮次重新计算]
    rotate --> page
    evaluation --> page[可切换的回放页与 JSON]
```

功率开方得到幅度，每帧除以幅度总和。样本落入最近的 100 ms 时间格，同格保留距标称时刻最近的一帧。每秒计算同格式、相邻非空时间格间的谱形欧氏距离，分别取第 90 百分位数（P90）和中位数。样本格和相邻对的有效覆盖都达到 70% 才产生分数。断流窗口显示「数据不足」并清除活动累计，后续样本保留原时间位置。

现场方法按特征分别校准。对一整轮静置的逐秒分数取中位数，加 6 倍绝对中位差（MAD）作为进入阈值，加 3 倍作为退出阈值，MAD 下限为 `0.000001`。单窗方法越线即触发。连续确认需要连续两次越线进入、两次回落退出，保持 2 秒。判定在窗口结束时生效。每处摆位留出一轮静置校准，轮换校准时始终排除当次校准轮。

动作轮优先使用观察者的起止标记。旧记录沿用第 6–11 秒提示区间。与区间相交的窗口参与计分，只统计区间内的新触发。延续自区间前的活动状态不计命中。静置和就坐对照检查第 1–17 秒。有效窗口占比低于 70% 时单列「覆盖不足」，区间前后也分别检查覆盖。以提示为起点计算的时间差包含人的反应时间。

三处摆位共纳入 20 轮、3,525 帧，另有一次重做和一次显示异常已排除。现场方法用 3 轮校准，10 轮动作可评估，另有 1 轮穿行覆盖不足。6 轮短时对照中有 1 轮就坐静止。下表按清单原选校准轮统计，每格为触发轮数 / 可评估轮数。

| 方法 | 伸手 | 走过桌边 | 穿过热点与桌宠之间 | 静置或就坐误报 |
| --- | --- | --- | --- | --- |
| 固定阈值 | 0/3 | 0/3 | 0/2 | 0/6 |
| 现场 P90 | 1/3 | 1/3 | 4/4 | 2/6 |
| 现场 P90＋连续确认 | 0/3 | 0/3 | 4/4 | 0/6 |
| 现场中位数 | 1/3 | 1/3 | 4/4 | 0/6 |
| 现场中位数＋连续确认 | 0/3 | 0/3 | 3/4 | 0/6 |

固定阈值用固定链路的 6 轮选取，表中只评估另外两处摆位。它的 6 轮对照与现场方法组成不同。中位数方法来自本批记录的事后探索，轮换校准也复用同一批记录。

**穿行最值得复测。** 现场 P90 加连续确认的 4 次触发都出现在提示开始后 3–4 秒。把提示区间整体提前或推后 1 秒，仍然命中 4 次。固定链路用第 5 轮校准时，另两轮静置却都出现误报。热点约两米的摆位换用任一静置轮校准，均为穿行 2/2、对照误报 0/2。

普通桌面的中位数单窗法只触发两次。第 4 轮伸手前有 0/5 个有效窗口，提示区间有 4/5 个。第 8 轮走过桌边的峰值仅高出阈值 0.6%。依次用第 1、2、3 轮校准，动作命中分别为 2/6、1/6、3/6，静置误报为 0/2、0/2、1/2。普通桌面使用信道 1，各轮 RSSI 中位数在 −27 至 −26 dBm，另两处为信道 11、−60 至 −45 dBm。摆位、信道与信号强度一起变化，现场人员状态也有缺项。下一轮保持同一摆位和信道，交替对照伸手、桌边走过、穿行和就坐，另补长静置。

```powershell
python -m scripts.csi_replay
python scripts/dev-module.py sensor-lab preview
python scripts/dev-module.py sensor-lab check --browser
```

`--manifest` 选择输入清单，`--output` 指定结果目录。重算需要清单引用的本机原始采样，已生成页面可直接离线打开。结果记录输入 SHA-256、参数和逐轮数据，合成测试只用于检查时间格、状态机与统计流程。

本轮 41 项主机检查和 188 项浏览器检查通过，覆盖五种方法与 20 轮记录的 100 个组合、校准轮换、中英切换、下载，以及 1,360、390 和 320 像素宽度。 [专项结果](../artifacts/agent-evidence/2026-12-27/agent-development/module-checks/sensor-lab-v39as5d3/report.json) · [浏览器结果](../artifacts/agent-evidence/2026-12-27/agent-development/module-checks/sensor-lab-v39as5d3/browser-results.json)

下一次实机采样可在 Windows 交互终端为 `python -m scripts.sensor_lab` 的 `--label near_hand` 或 `--label pass` 加上 `--mark-keys`。沿用匹配的 CSI 实验版构建报告和端口。让观察者坐在链路外，开始时按 1、结束时按 2。单人测试仍可沿用提示区间。首批实时 USB 数据的时间戳用于对齐，按键时间包含 USB 延迟和观察者反应时间。标记须在第 1–17 秒内依次完成，缺项单列为 `action_marks_incomplete`。本批旧记录的按键标记数为零。

回放前把采样报告路径、实际动作与确认结果写入同次开机的 `guide.attempts`。同一摆位可在每次 `pass` 的动作记录中设置 `pass_kind`，用 `desk_pass` 表示走过桌边，用 `crossing` 表示穿过热点与桌宠之间。省略时沿用摆位设置。动作确认与按键标记分别记录。工具核对设备、开机、固件、信道、序号、队列和显示状态，保留排除原因。

时间覆盖、现场基线和活动确认的方法参考 ESPectre，来源固定为 `9da5532bdbd8885b368ab5c7f4316e9329417207`。本轮使用独立 Python 统计实现与 DeskBot 实采数据。ESPectre 数据集的子载波布局和常用 100 Hz 采样率需要适配后再接入回放，公共数据与模型授权随具体文件核对。 [ESPectre 算法](https://github.com/francescopace/espectre/blob/9da5532bdbd8885b368ab5c7f4316e9329417207/docs/ALGORITHMS.md)

## CSI 接续管线

### 2026-12-26 手动采样接续

CSI 诊断构建 `build-8i2ghyjz` 已在 COM4 完成一次安静基线、一次就坐静止、两次手靠近／走过／穿行的采样和一轮长静置。所有报告均收到连续帧，设备侧队列丢帧为 0，实时与停止后的重传一致，圆屏错误为 0。主人随后确认三项动作实际上都没有执行，因此 `near_hand` 和 `pass` 报告只保留作原始记录，不能用于动作命中率或阈值结论。完整索引见 [`manual-session-summary.json`](../artifacts/agent-evidence/2026-12-27/agent-development/csi-path-20261226/manual-session-summary.json)。

本轮已恢复 COM4 的日常 App `d36e1b9134d3df47c5522a8701763d9135876388c55d68b64e1ec618f30f8e6e`。App 回读、NVS 保留、App 区外 Flash 和恢复后的启动身份均通过，回执见 [`recover-result-001.json`](../artifacts/agent-evidence/2026-12-27/e3c-live-20261226-wifi-csi-path-live/recover-result-001.json)。之后可重新安装同一 CSI 诊断版，再用 [`手动采集脚本`](csi-manual-capture.md) 逐轮记录真实动作。

1. 显示 DMA 启动双槽已通过同次开机 12 轮采样与前后圆屏回归。下一轮补测长时间待机、重复开关采样以及小智回复音频期间的内存和送屏记录。
2. 优先复测同一摆位下的穿行与就坐，交替加入桌边走动、伸手和静置。保留 P90 连续确认和中位数单窗两套参数，先用新动作轮评估，再换摆位验证。用分段采样补长静置，记录有效时长与每小时误报。
3. 对照更多 LLTF 子载波、增益处理和采样率，沿同一回放入口检查漏报与误报。公共数据先核对布局、时间轴和标签，再抽取小样本回放。
4. 候选通过后实测小智语音、圆屏交互、睡眠唤醒和功耗，确定采样频率与开启时长。
5. 用通过检验的活动事件试做待机短暂抬眼，BMI270 标记机身移动。桌边长期试用的误报与打扰频率决定日常接入方式。
