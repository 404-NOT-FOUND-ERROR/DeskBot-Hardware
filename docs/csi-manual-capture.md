# CSI 手动采集

这套脚本只负责启动一次采样和保存报告，不会刷写固件，也不会自动判断动作。
运行前需要先把 `build-8i2ghyjz` CSI 诊断版装到 COM4。当前设备已经恢复为日常版，直接运行会因 App 哈希不匹配而拒绝记录。

## 启动

在仓库目录打开 PowerShell：

```powershell
Set-Location <DeskBot-Hardware-checkout>
.\scripts\manual-csi-capture.ps1 -Label quiet
```

可用标签有 `quiet`、`seated`、`near_hand`、`pass`、`table_tap` 和 `voice`。
每次只采一项，报告会保存到 `tmp/agent-development/sensor-observations/`。

## 动作标记

`near_hand` 和 `pass` 可以用键盘记录真实动作区间：

```powershell
.\scripts\manual-csi-capture.ps1 -Label near_hand -MarkKeys
```

看到“正在采样”后先静置约 5 秒。动作开始时按 `1`，动作结束时按 `2`，两次按键都在当前 PowerShell 窗口完成。

- `near_hand`：手靠近圆屏约 20–30 cm，保持 3–4 秒后移开。
- `pass`：沿桌边走过，或穿过热点与桌宠之间。每种路线单独采一轮，采完在报告旁写明路线。

如果不使用键盘标记，也可以直接运行：

```powershell
.\scripts\manual-csi-capture.ps1 -Label pass
```

这种报告仍会保存原始帧，但动作区间按提示窗口处理，不能替代真实标记。

## 推荐顺序

1. `quiet`，桌面空场。
2. `seated`，坐在平常位置保持静止。
3. `near_hand -MarkKeys`，重复三轮。
4. `pass -MarkKeys`，沿桌边重复三轮。
5. `pass -MarkKeys`，穿过热点与桌宠之间重复三轮。
6. `quiet`，再做一轮长静置作为误报对照。

每轮结束后把输出的 `report.json` 路径发回即可。动作是否真的完成，以你的现场记录为准，工具不会替你补写动作。
