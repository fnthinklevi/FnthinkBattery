# 纯 Python 设置窗口改造清单

状态：已确认，按 A → F 顺序实施；PR1 骨架已落地（分支 `feat/settings-python-stage0`）
关联：`docs/settings-python-plan.md`（阶段与工期）、`AGENTS.md`（分支与提交规则）
基线：2026-12-05，`main` @ `0d0168c`

## 0. 范围

把 C#/WinUI 3 设置程序换成仓库内的 tkinter 实现，设置窗口作为同一个 exe 的 `--settings` 子进程运行。

不动的部分：115 个 provider、托盘与飞窗、图标数据、JSON Lines 协议语义、6 个页面 ID、`settings-window.json` 与配置文件格式、115 条 `settings.*` 文案。

不再追求（与计划 §5 一致）：Mica 壁纸采样（用 acrylic + 取色近似）、WinUI 原生控件动画曲线、完整 UIA 无障碍。

## 1. 基线数字

| 项目 | 现状 |
|---|---|
| C# 源文件 | 66 个 `.cs` / 12,935 行（含 29 个 `*Verification.cs` / 4,143 行，发布构建不编译） |
| 实际发布代码 | 37 个文件 / 约 8,800 行 |
| 发布产物 | 303 个文件 / 84.4 MB 解压，安装包内约 18 MB |
| Python 侧已有 | `settings_model.py` 475 行、`settings_host.py` 637 行 |
| 协议 | 11 类消息、7 个命令、5 个 Iconify 动作 |
| 文案 | 115 条 `settings.*` × 12 语言 |
| 当前安装包 | 52.3 MB（图标与 AVIF 精简前） |

## 2. A 新增：`fnthink/settings/` 包

| 编号 | 文件 | 内容 | 估时 |
|---|---|---|---|
| A1 | `window.py` | 无边框窗口壳、标题栏（汉堡/最小化/最大化/关闭）、左侧导航、页面容器、DPI 感知、窗口状态持久化（沿用 `settings-window.json` 格式） | 4d |
| A2 | `theme.py` | 颜色/字号/圆角/间距 token，深浅主题与高对比度，从 `flyout.py` 抽成单一来源 | 2d |
| A3 | `effects.py` | 卡片阴影九宫格预渲染、页面淡入位移、主题交叉淡入、启动 splash、滚动回弹物理（移植 `MainWindow.Overscroll.cs`） | 5d |
| A4 | `protocol.py` | JSON Lines 客户端：`hello`/`welcome`/`state`/`show`/`navigate`/`preview`/`catalog`/`command`/`visibility`/`closing`/`shutdown` | 2d |
| A5 | `widgets/` | card、toggle、combo、scroll frame、expander、slider/numberbox、infobar、text/icon button | 8d |
| A6 | `pages/general.py` | 自启动、语言、显示位置（托盘/任务栏）、合并图标 | 1d |
| A7 | `pages/devices.py` | 设备列表与选择、重命名/重置、显示与隐藏、低电量阈值、控制器 logo 与品牌色、图标入口（含本地 SVG/PNG/ICO 导入） | 7d |
| A8 | `pages/icons.py` | 百分比/图标/仅圆环、圆环粗细、Iconify 搜索（50/页）、双尺寸预览、应用/恢复默认、许可列表 | 6d |
| A9 | `pages/notifications.py` | 提醒开关、声音、全屏静音 | 2d |
| A10 | `pages/advanced.py` | provider 家族开关、状态文件、数据目录、重置（不做"实验"分组标题与 `playstation_full_mode` 开关） | 2d |
| A11 | `pages/about.py` | 版本、检查更新、致谢、许可、字体说明（不做 What's new 入口） | 1d |
| A12 | `uia.py` | 无障碍桥（方案见 §8 G1） | 3d |

## 3. B 修改：现有 Python

| 编号 | 文件 | 改动 |
|---|---|---|
| B1 | `fnthink_battery.pyw` | 新增 `--settings` 模式（参考现有 `--iconify-worker` 的写法）；冻结时复用 `sys.executable`，源码运行时拼脚本路径 |
| B2 | `fnthink/settings_host.py` | `executable_path()` 与 `_launch_args()` 改为启动自身；错误文案去掉 "WinUI companion" |
| B3 | `fnthink/branding.py` | 删除 `settings-ui/Assets/Fonts` 回退，字体只认 `assets/fonts` |
| B4 | `fnthink/settings_model.py` | 目标零改动；只在页面需要新命令时扩展（当前 7 个命令够用） |
| B5 | `fnthink/locales/*.py` | 目标零新增键；如界面必须新文案，12 语言同步补齐 |
| B6 | `docs/features.md`、`docs/building.md`、`updatelog.md` | 去掉 "Windows App SDK runtime / Native Settings" 描述，记录新体积 |

## 4. C 删除

| 编号 | 路径 | 说明 |
|---|---|---|
| C1 | `ui/` 整目录 | 66 个 `.cs`、`global.json`、`NuGet.Config`、5 个 `packages*.lock.json` |
| C2 | `scripts/build_settings.ps1`、`scripts/settings-aot-toolchain.lock.json` | AOT 发布脚本与工具链锁 |
| C3 | `tools/get_settings_aot_toolchain.py` | ILCompiler 下载与校验 |
| C4 | `tests/nativeconsole/` | 8 个文件，仅服务 C# fixture |
| C5 | `tests/test_build_settings.py`、`test_native_settings_build.py`、`test_settings_aot_toolchain.py` | 818 行，只测 C# 构建 |
| C6 | `tests/test_native_settings_wire_contract.py` | 91 行，改写为针对 Python `protocol.py` 的契约测试（语义保留） |

## 5. D 构建、CI、安装器

| 编号 | 位置 | 改动 |
|---|---|---|
| D1 | `tools/build_exe.py` | 删除 `native_payload_entries()` 与 303 条 datas、`--native-ui` 参数、发布前存在性检查 |
| D2 | `installer/FnthinkBattery.iss` | 删除 3 处 settings exe 的"正在运行"检测；`[Files]` 通配不变 |
| D3 | `tools/verify_installer_safety.py` | 期望文件列表（第 30/130 行）去掉 `_internal/settings-ui/FnthinkBattery.Settings.exe` |
| D4 | `.github/workflows/tests.yml`、`prerelease.yml`、`release.yml` | 删 `setup-dotnet`、`build_settings.ps1` 步骤、PDB 产物；`release.yml` 第 414/476 行的文件清单断言同步 |
| D5 | 体积目标 | 解压约 46 MB，安装包约 21 MB（52.3 − 18 − 11.4 图标 − 1.8 AVIF + UI 增量）；实测解压 43.01 MB，安装包 21.13 MB |
| D6 | 签名 | 少签一个 exe，`signing_pipeline.ps1` 与校验清单同步 |

## 6. E 测试与验收

| 编号 | 内容 |
|---|---|
| E1 | 把 29 个 `*Verification.cs` 的断言改写成 Python 测试：窗口状态、关闭目标、导航、滚动、图标页状态机、文案键 |
| E2 | 控件与协议单测 ≥80 条（几何、状态机、键盘映射、消息编解码） |
| E3 | 视觉对照矩阵：Win10 19041 / Win11 22H2 / Win11 24H2 × DPI 100/125/150/200 × 深/浅 × 12 语言 |
| E4 | 断网、图标缓存、更新检查、单实例与崩溃隔离 |
| E5 | 性能：冷启动 ≤1.5 s、页面切换 ≤150 ms、常驻内存基线 |
| E6 | 全量 4,289 项测试通过；`test_settings_host.py` 967 行不回归 |

## 7. 提交切分

| PR | 内容 | 对应阶段 |
|---|---|---|
| PR1 | A1、A2、A4 + B1 骨架，`--settings` 可跑空窗口 | Stage 0 |
| PR2 | A5 控件库 + A6–A11 六页 | Stage 1–2 |
| PR3 | A3 效果层补完 + A12 无障碍 | Stage 3 |
| PR4 | B2–B6、C1–C6、D1–D4（删除 C#，单独 PR 便于回滚） | Stage 4 |
| PR5 | D5–D6 打包瘦身与发布验收 | Stage 5 |

按 `AGENTS.md`，PR 指向 `pre-release`；该分支已存在（`0d0168c`）。

## 8. 风险

| 编号 | 风险 | 对策 |
|---|---|---|
| G1 | **UIA 无障碍**：Tk 没有原生 UIA 提供者 | 三选一：a) 只做键盘全可达 + 高对比度（0 成本）；b) MSAA/`WM_GETOBJECT` 桥（1–2 周，覆盖有限）；c) 保留一个极小 C# UIA 提供者（与"删 C#"冲突） |
| G2 | tkinter 滚动重绘 | 静态层缓存为 `PhotoImage`，只动画变化层 |
| G3 | 字体渲染差异 | Tk 不支持可变字体轴，现有 Outfit/Onest 静态字重已覆盖 |
| G4 | 冷启动变慢 | 延迟导入 PIL/iconify，复用托盘已加载模块 |
| G5 | 迁移期双线维护 | 特性开关保留一个版本周期 |

## 9. 已确认（2026-12-05）

- About 页去掉 What's new 入口。`fnthink/whatsnew.py` 与升级后自动弹出的窗口保留，不受影响。
- Advanced 页去掉"实验"分组与 `playstation_full_mode` 开关（默认 `False`）。底层配置键保留，已开启的用户只能改 `config.json` 关闭；PlayStation 兼容提示随开关一并移除。
- 目标版本 1.1.0，工期 11 周。
- `pre-release` 已建立并推送，起点 `0d0168c`，与 `main` 一致。
- G1 选 a：只做键盘全可达与高对比度，但控件必须是真实 Tk 控件（各自有 HWND），给将来 b 留接口。
- 提交按 5 个 PR 切分（见 §7）；删除 C# 单独 PR，便于回滚。

## 10. 实施进度

| PR | 内容 | 状态 |
|---|---|---|
| PR1 | `fnthink/settings/` 包骨架：`protocol.py`、`window_state.py`、`theme.py`、`window.py`、`app.py`；`--settings` 入口 | 已随 PR #3 合并 |
| PR2 | 控件库 A5 + 六页 A6–A11；Iconify 浏览器与 80 px 预览 | 已随 PR #3 合并 |
| PR3 | 效果层 A3 + 无障碍 A12 | DWM 效果、fade、高对比度、焦点环与键盘导航已实现；阴影/交叉淡入等待后续打磨 |
| PR4 | 接线与删除 C#（B2–B6、C1–C6、D1–D4） | 已随 PR #3 合并：设置始终走 Python，C# 工程/构建/打包与 CI 引用已删除；冻结包已用 Tk 8.6 构建并通过设置窗口冒烟 |
| PR5 | 打包瘦身与发布验收（D5–D6） | 进行中：纯 Python + Tk 解包 43.01 MB / 1,044 文件，安装包 21.13 MB（目标线已达成）；版本号已改为 1.1.0，未签名安装包已验证，签名与发布验收待 SignPath |

实际 GitHub PR 编号与本计划的对应关系：计划 PR1–PR4 全部由 PR #3 合并，计划 PR5 是 Release PR #4。`main` 仍停在 1.0.1；`pre-release` 已包含 1.1.0 的全部提交。

本地 1.1.0 未签名安装包：`dist/FnthinkBattery-1.1.0-setup.exe`，22,156,810 字节（21.13 MiB），SHA-256 `09872A4ABB3A3133BF41FCF607926C192C9DA4AB358CEF67CCE74CFF336F0430`。

PR1 的验收口径：`--settings` 由 `fnthink.settings` 绘制，协议握手、`visibility`、`shutdown`、窗口状态回写与 12 字段格式均有单测覆盖。
PR4 删除开关后不再保留 C# 回退；若需回滚，按 PR 粒度回退提交即可。构建脚本在 Analysis 前调用 `verify_tk()`，拒绝没有 Tcl/Tk 数据的解释器，避免再次产出无法打开设置窗口的包。
