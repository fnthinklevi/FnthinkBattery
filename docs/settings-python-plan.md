# 纯 Python 设置窗口迁移计划

状态：待评审
目标版本：1.1.0
分支：`feat/settings-python`（按 AGENTS.md，PR 指向 `pre-release`）

## 0. 结论

把 C#/WinUI 3 设置程序（246 个文件 / 76.05 MB，占安装包 54%，压缩后约 18 MB）替换为 tkinter 实现，与托盘共用同一套 Python、同一套设计 token、同一套打包链路。

预期收益：

- 安装包 52.35 MB → 约 34 MB（图标库不动的前提下）
- 删除 .NET SDK 10.0.404 固定、AOT ILCompiler 工具链、5 个 NuGet lock、`release.yml` 里 16 处 .NET 步骤
- 构建产物只剩 PyInstaller 一条链路，签名/校验面缩小一半

明确不追求（真实损失，见 §5）：Mica 壁纸联动、WinUI 原生控件动画曲线、完整 UIA 无障碍。

## 1. 现状盘点（迁移清单）

- 页面：`general` / `devices` / `icons` / `notifications` / `advanced` / `about`，页面清单由后端 `state.pages` 下发
- C# 规模：36 个交付文件 / 6,553 行；其中效果与自绘 2,730 行（42%）
- IPC：JSON Lines，消息类型 `hello` / `welcome` / `state` / `show` / `navigate` / `preview` / `catalog` / `command` / `visibility` / `closing` / `shutdown`（`SettingsProtocol.cs:139-334`）
- Python 侧已有：`fnthink/settings_model.py`（`SettingsController`，475 行）、`fnthink/settings_host.py`（子进程管理，637 行）
- 打包：`FnthinkBattery.spec` 显式加入 settings-ui 的 246 个文件；iss 的 `InstallDelete` 已负责升级清理
- 测试：设置相关 Python 测试 12 个文件约 3,100 行，其中 909 行只测 C# 构建，随工程删除

## 2. 目标架构

进程模型不变：托盘主进程 → 子进程 `FnthinkBattery.exe --settings` → stdin/stdout JSON Lines。保留崩溃隔离，`settings_host.py` 只改启动参数，协议不动。

新增包 `fnthink/settings/`：

```
fnthink/settings/
  window.py       窗口壳、标题栏、导航栏、页面容器
  theme.py        颜色/字号/圆角/间距 token（从 flyout 抽出，单一来源）
  effects.py      阴影九宫格缓存、淡入位移、主题交叉淡入
  protocol.py     与 settings_host 的 JSON Lines 客户端（复用现有消息类型）
  widgets/        card / toggle / combo / scroll / expander / slider / infobar / button
  pages/          general / devices / icons / notifications / advanced / about
```

窗口材质：acrylic（沿用 `flyout.py` 的 `SetWindowCompositionAttribute`）+ DWM 圆角与暗边 + 系统主题跟随；Win11 额外从壁纸/`DwmGetColorizationColor` 取 tint 近似 Mica。Win10 保持纯色回退，与现状一致。

## 3. 分阶段计划（单人 11 周）

### Stage 0 基础（1 周）

- 抽 `fnthink/win32_window.py`：acrylic、圆角、暗色边框、DPI 感知、主题判断（现在 flyout / whatsnew / dashboard 各有一份）
- 建包结构、空壳窗口、6 页导航、标题栏按钮（汉堡/最小化/最大化/关闭）
- 视觉对照基线：与 C# 版并排截图（Win11 深/浅、150% DPI）
- 特性开关 `FNTHINK_SETTINGS_PY=1`，默认仍走 C#，随时回退

验收：空壳窗口的圆角、acrylic、标题栏、导航与现版一致。

### Stage 1 控件库（2 周）

- `CardView`：圆角卡片 + 预渲染阴影九宫格 + 标题/说明/图标/右侧控件槽
- `SettingToggle`：40×22，拇指 16px + 4px 阴影贴图
- `ComboBox`：下拉、键盘上下、Esc 取消、焦点环
- `ScrollFrame`：滚轮步进、惯性、回弹（移植 `MainWindow.Overscroll.cs` 的物理）
- `Expander`、`Slider`/`NumberBox`、`InfoBar`、Text/Icon 按钮
- 控件纯逻辑单测（几何、状态机、键盘映射），目标 ≥60 条

验收：控件陈列页与 C# 版逐像素对比（允许 1–2px 差异）。

### Stage 2 页面迁移（4 周）

| 页面 | 内容 | 工期 |
|---|---|---|
| general | 自启动、语言、更新、检查更新 | 1 天 |
| devices | 设备选择、重命名/重置、显示隐藏、图标入口、品牌/颜色、低电量阈值、每设备开关 | 1.5 周 |
| icons | Iconify 搜索（50/页）、双尺寸预览、应用/恢复默认、许可展示（依赖 §6 决策） | 1 周 |
| notifications | 通知开关、静音时段 | 3 天 |
| advanced | 日志、诊断、更新通道、重置 | 3 天 |
| about | 版本、致谢、许可 | 1 天 |

每页完成即补齐 12 语言文案键（`fnthink/locales/*.py`，键集必须一致）。

### Stage 3 效果层（2 周）

- 页面入场：300 ms 淡入 + 位移，按页挑元素（对应 `MainWindow.Transitions.cs` 的遍历规则）
- 主题切换：`PrintWindow` 截图 + 300 ms 覆盖层淡出，避免闪白
- 导航高亮位移、启动 splash + 窗口淡入、设备预览弧线动画
- 尊重系统“减少动画”（`SPI_GETCLIENTAREAANIMATION`）

### Stage 4 接线与删除（1 周）

- `--settings` 子进程接线，跑通全部 11 种消息；`settings_host.py` 的启动参数从 exe 改为自身
- 默认切到 Python 窗口，特性开关保留一个版本周期
- 删除：
  - `ui/`（66 个 .cs、`global.json`、`NuGet.Config`）
  - `scripts/build_settings.ps1`、`scripts/settings-aot-toolchain.lock.json`
  - `tools/get_settings_aot_toolchain.py`
  - `ui/FnthinkBattery.Settings/packages*.lock.json`（5 个）
  - `tests/nativeconsole/`
  - `tests/test_build_settings.py`、`test_native_settings_build.py`、`test_native_settings_wire_contract.py`、`test_settings_aot_toolchain.py`
  - `FnthinkBattery.spec` 里 settings-ui 的 246 条 datas
  - `docs/building.md` 的 Native Settings 章节、`docs/features.md` 相关描述
  - `release.yml` 的 .NET 构建步骤

### Stage 5 打包与验收（1 周）

- spec：`PIL._avif` 已提前排除（`tools/build_exe.py`，省 7.5 MB 解压 / 约 1.8 MB 安装包），按需精简 Tcl `encodings`/`msg` 目录
- 体积目标：解压 ≤68 MB，安装包 ≤35 MB
- 矩阵：Win10 19041 / Win11 22H2 / Win11 24H2；DPI 100/125/150/200；深/浅；12 语言；断网
- 性能基线：设置窗口冷启动 ≤1.5 s（延迟导入 PIL/iconify），页面切换 ≤150 ms

## 4. 里程碑

| 里程碑 | 时间 | 可交付 |
|---|---|---|
| M1 | 第 3 周 | 空壳 + 控件库，可跑 `FNTHINK_SETTINGS_PY=1` |
| M2 | 第 7 周 | 6 页功能对齐，内部试用 |
| M3 | 第 11 周 | C# 删除、包体达标、发布候选 |

两人并行（控件/页面 与 效果/打包）约 7 周。

## 5. 风险与对策

| 风险 | 影响 | 对策 |
|---|---|---|
| Mica 缺失 | Win11 观感差异 | acrylic + 壁纸取色 tint；只影响窗口边缘与页面间隙 |
| ThemeShadow 缺失 | 卡片阴影静态 | Pillow 预渲染九宫格阴影，卡片本身不移动，差异可忽略 |
| 原生控件动画缺失 | Expander/ComboBox 手感 | Stage 1 手写缓动，对齐 300 ms/曲线 |
| UIA 无障碍退化 | 屏幕阅读器不可用 | 键盘全可达 + 高对比度；如不可接受，需重新评估本方案 |
| tkinter 重绘性能 | 滚动卡顿 | 静态层缓存为 `PhotoImage`，只动画变化层 |
| 冷启动变慢 | 可感知 | 延迟导入、复用托盘已加载模块、预热窗口 |
| 迁移期双线维护 | 返工 | 特性开关隔离，C# 版在 Stage 4 前保持可用 |
| 12 语言键漂移 | 构建/测试失败 | 每页完成即同步，`test_settings_locales.py` 兜底 |

## 6. 验收标准

- 6 页功能逐项对齐清单 100%（含空状态、错误态、禁用态）
- 安装包 ≤35 MB；图标库精简后 ≤20 MB
- 全套测试通过，新增控件/协议测试 ≥80 条
- 12 语言键集一致，`test_settings_locales.py` 通过
- DPI 100/125/150/200 无模糊、无错位；深/浅主题切换无闪烁
- 断网可用（图标搜索按选定方案降级）

## 7. 需要拍板的四件事

1. 进程隔离保留？（建议保留，崩溃不影响托盘）
2. 图标库走 A / A+C / B？
3. 是否接受失去 Mica 与 UIA？
4. C# 工程删除是否单独一个 PR？（建议是，便于回滚）

## 8. 图标库 16 MB（最后处理，可独立决策）

现状（2026-12-05 已执行 A）：24 个图标集、99,843 个图标、**3.81 MB** manifest。原 207 套 / 15.72 MB，删除 183 套 / 11.92 MB；原始数据备份在 `.build/iconify-data-backup-20261205`（gitignore，不入库）。

三个方向：

**A. 简化（已执行）**
保留 24 个常用集（3.81 MB），完全离线搜索不变；其余集不再打包。安装包预计 −11～12 MB，待下一次构建复核。

**B. 在线**
只保留 registry，manifest 按需从 `api.iconify.design` 拉取并缓存。安装包 −16 MB，但离线搜索失效，需改 `docs/features.md` 的 “Selections work offline” 承诺与 UI 提示。工作量 5–7 天（缓存、超时、失败降级）。

**C. 自定义图标**
允许导入 SVG/PNG/ICO 并保存到配置；需 SVG 消毒（禁 script/foreignObject/外链）、尺寸与体积上限、失败回退。安装包 ±0，但补上“图标集少”的体验缺口。工作量 7–10 天。

建议组合：**A + C**，B 作为“更多图标”的在线扩展（可选）。图标页在 Stage 2 实现，因此 **Stage 1 结束前必须拍板**；实现时留 `IconCatalogSource` 抽象，三种来源可切换。

验收：精简后安装包 ≤20 MB；图标页搜索、预览、应用、恢复默认全通；自定义图标通过 SVG 消毒用例；断网时按方案降级并有明确提示。

