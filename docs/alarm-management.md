# 语音闹钟管理

圆屏有两条独立闹钟。第一条继承明确保存的每日设置，未配置时显示 08:00、关闭。第二条显示 12:30、关闭。拖动时分后松手保存时刻，开关单独控制启用。每天、单次和稍后提醒写入 `deskbot_alarm`。

圆屏与小智操作同两条闹钟。单次闹钟在下一次到达指定时刻时响铃。比如现在是 15:00，说「设一个 16:00 的单次闹钟」会在今天响，设 14:00 或 15:00 会排到明天。响过一次后，单次闹钟自动关闭。

可以说「把 14:00 那条改成每天」「把 14:00 的闹钟改成单次」「把 14:00 的闹钟改到 14:30」「取消 14:30 的闹钟」。也可以在圆屏闹钟页选择对应的外圈点，再点「单次」或「每天」。问「有哪些闹钟」可核对设置和下次响铃。

| 小智工具 | 行为 |
| --- | --- |
| `self.alarm.set` | 新增闹钟。默认单次，`repeat=daily` 每天响铃。相同设置复用现有记录，两条都占用时提示已满。 |
| `self.alarm.update` | 按 `sleep` 或 `sleep2` 调整时刻、重复方式。单独改重复方式会保留时刻和稍后提醒。 |
| `self.alarm.list` | 查询已启用的闹钟、稍后提醒和番茄钟。闹钟返回下次响铃的本地日期与时间，校时前这两个字段为空。 |
| `self.alarm.cancel` | 按编号取消。用 `pomodoro` 取消番茄钟，用 `all` 取消全部。 |
| `self.sleep.start` | 兼容旧调用，设置并启用第一条每日闹钟。 |

番茄钟离页后继续计时，语音暂停和继续操作同一计时器。两条记录同时到期时依次展示。响铃页可停止当前提醒，或为该条安排五分钟后再响。到时正在聆听或说话时，番茄钟和闹钟均播放提示音。待机时，设备另向小智发送对应的到时事件。 [圆屏设计与验收](display-menu-layout.md#计时表盘)

## 2026-11-27 安装记录

2026-11-27：4 项闹钟专项与 7 项安装恢复测试通过，生产构建及独立 AI 复核完成。修复版已安装到 COM4，App ELF `1159e22b1cd21b7e4074fc4ec6dafee0a2f5619bd3f2f8e6816c7acf9e39e6a9`，App 擦除范围回读 4,603,904 B 一致，写后启动前 NVS 与范围外 Flash 一致。前轮已迁移关闭旧版默认闹钟，本轮启动再次读到 `enabled=0 time=08:00`、番茄钟为 0，两项语音工具已注册，小智云已连接。实际语音与日常交互待主人验收。[验证记录](../artifacts/alarm-management-20261126/verification.public.json)

桌面后台及 8782 工作台已采用新固件。原 USB 摸头登记、网络凭据、角色图与存档路径保留；电脑当前地址与原热点地址不同，两路 HTTPS 等待原网络。表情构建实测复用了新 App。当前组合引用为 `tmp/layered-face-reference-20261127-alarm/`，标为仅供构建读取，不能执行刷写或恢复。

验收：说“查询我有哪些闹钟”，应答当前没有启用闹钟；需要时可说“设置两分钟番茄钟”“暂停番茄钟”“继续番茄钟”“取消全部闹钟”，再查询核对。最后打开菜单并返回一次。无须固定测试时间窗口。

设备回退使用真实现场：`scripts/deploy-wifi-trial.py recover --run e3c-live-20261127-wifi-alarm-final` 恢复至首轮已关闭闹钟的修复版；再使用 `--run e3c-live-20261126-wifi-alarm-live` 可回到 r8 插入衔接 App。恢复后按对应现场的 `host-adoption/` 还原电脑配套并重开后台，工作台同时切回相应安装基线。原 r8 不含本次闹钟修复。

本对话清理：固定清单删除 20,061 个过期构建中间文件和浏览器测试产物，逻辑大小 2,461,866,353 B；312 个保护文件摘要一致。C 盘未发现可确认归属本对话、且可删除的大文件。[清理结果](../artifacts/alarm-management-20261126/cleanup-result.json)

## 2026-12-18 单次与每天闹钟候选

`build-hy0nqf7j` 已安装到 COM4。App ELF SHA-256 为 `157efefc9cc8e65b1564c408beee4d4fca2e2733172eed6c04bb1b70672ff137`，无构建警告，安装读回、NVS、App 区外 Flash 和启动身份通过。回退点为上一已验收版本 `build-gc1s636_`。 [构建报告](../artifacts/agent-evidence/2026-12-27/agent-development/build-runs/build-hy0nqf7j/report.json) · [安装回执](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-alarm-mode-live/install-result.json) · [回退计划](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-alarm-mode-live/preflight.json)

圆屏 116 项、实时表情 4 项和小智语音 13 项电脑端检查通过。数据线接回后，同一 ELF 完整通过 16 步圆屏工具回归，95 个状态样本中的显示错误和未完成送屏块均为 0。 [圆屏复测](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-alarm-mode-live/display-regression/run-zpcreowu/report.json) · [同版汇总](../artifacts/agent-evidence/2026-12-27/e3c-live-20261218-wifi-alarm-mode-live/mainline-evidence.json)

主人用小智把已过的 14:00 设为次日单次，在同一条记录上切成每天、切回单次并查询。改到约两分钟后，实机按时响起，点「停止」后回到主页，查询确认这条闹钟已关闭。字幕、声音、续听和响铃画面均通过人工验收。串口记录到 19:05:02 显示闹钟提醒、19:05:16 停止。 [实机观察报告](../artifacts/agent-evidence/2026-12-27/agent-development/device-observations/display-menu-phggcx_0/report.json) · [串口记录](../artifacts/agent-evidence/2026-12-27/agent-development/device-observations/display-menu-phggcx_0/display.log)
