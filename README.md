# FnthinkBattery

Windows 托盘无线外设电量监控。


## 本分支的改动

- **单图标聚合**：多台设备合并成一个托盘图标，圆环按设备分段显示电量，中心显示设备数量；
  单台设备时保持原来的单环样式。
- **新的设备面板**：右键菜单按设备分行，显示设备图形、名称、`2.4G`/`蓝牙`、充电状态、
  电量环和百分比；充电中为绿色，100% 充电显示“已充满”。
- **自动检测**：监听 `WM_DEVICECHANGE`（含 `DBT_DEVNODES_CHANGED`），USB / 蓝牙设备接入或移除后
  2 秒内刷新，不必等下一次轮询。
- **开机自启**：托盘菜单提供“随 Windows 启动”，写入当前用户的 `Run` 键，可勾选/取消。
- **MCHOSE G98 2.4G 支持**：新增 `3554:FA09` 接收器的 Compx 键盘 provider，先发 MCHOSE
  `0x4A` getBattery 读电量与充电位，再回退 Compx `0x05`；修复了原版 Pulsar provider 用 17 字节
  鼠标帧写 20 字节集合导致的 `ERROR_INVALID_PARAMETER (87)`。
- **任务栏配色自适应**：`icon_theme: auto` 时采样任务栏实际底色，避免浅色任务栏上白图标看不见。
- **任务栏常驻条与卡片弹窗**：通知区左侧常驻“耳机 30% / 鼠标 93%”条，左键点击打开
  “外设电量”卡片弹窗（每台设备一张卡，含设置、立即刷新、设备页入口和上次刷新时间）。
  在“设置 > 图标”中可在“任务栏常驻条”和“通知区图标”之间切换；通知区模式还可选择
  每设备一个图标或所有设备共用一个图标，切换即时生效。
- **中文界面**：补全 `zh-CN` 文案，并同步了全部语言目录的键集合。

## 运行

需要 Windows 10/11 x64 与 Python 3.12：

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements\requirements.txt
.venv\Scripts\pythonw.exe fnthink_battery.pyw
```

若目录中存在 `portable.txt`，配置、日志和历史会留在程序目录；否则使用
`%APPDATA%\FnthinkBattery`。

默认配置文件 `config.json` 已关闭上游更新检查，并打开聚合图标与“保留休眠设备”：

```json
{
  "language": "zh-CN",
  "group_icons": true,
  "keep_disconnected": true,
  "update_check": false
}
```

## 目录

- `fnthink_battery.pyw`：托盘应用入口、菜单、聚合图标、自启。
- `fnthink/group_icon.py`：聚合圆环绘制。
- `fnthink/devicenotify.py`：`WM_DEVICECHANGE` 监听。
- `fnthink/flyout.py`：托盘弹出面板与设备行。
- `providers/compx_kb.py`：MCHOSE / Compx 2.4G 键盘电量。
- `providers/pulsar.py`：原 Pulsar 系列鼠标 provider。
- `tests/`：单元测试；本分支相关测试见 `tests/test_compx_kb.py`。

## 许可与署名
Apache-2.0 License

<p align="center">
<a href="docs/code-signing.md"><img src="https://raw.githubusercontent.com/fnthinklevi/FnthinkBattery/docs/readme-download-stats/signpath.svg" alt="SignPath code signing policy"></a>
</p>