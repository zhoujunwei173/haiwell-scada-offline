---
name: haiwell-scada-offline
description: 海为离线工程一体化生成技能（融合设计体系 + .hwdev 离线编译加密）：既完整继承 haiwell-project/1.0 设计方法论、3D 光追数字孪生全拆件基准、clear-blue 手动页、metal-light 浅色金属风、线稿拓扑、P&ID 布管、image_face 图形源与本地可拖拽网页编辑器，又内置海为 3.51.0.15 原厂三套基准库（A7 1024×600 / A10 1280×800 / A15 1920×1080）与 SQLCipher 离线打包回读管线，无需启动海为设计器或走 MCP，即可直接离线生成可打开的加密 .hwdev 工程文件 + ImageCache + 解密回读审计报告（并可选同步输出本地网页预览编辑器与 svgdata 剪贴板备用通道）。当用户要离线生成海为 .hwdev 工程、免粘贴直出海为项目文件、同时需要高颜值 HMI 设计与离线 .hwdev 交付时使用。
metadata:
  version: "1.0.0"
  updated: "2026-12-09"
  base_scada_version: "3.51.0.15"
  native_acceptance: roundtrip_audited_offline
---

# 海为离线工程一体化技能 · Haiwell Offline `.hwdev` Studio

本技能将**海为 HMI 设计与可视化编辑体系**（`haiwell-project/1.0` + 3D 光追全拆件 + `image_face` + `clear-blue` + 载荷审计 + 本地拖拽编辑器）与**海为 3.51.0.15 原生离线 `.hwdev` 编译加密引擎**深度融合为一个**完全独立、自包含**的技能：

- **默认同源双产（`.hwdev` + `editor\`）**：一份 `project.json` 默认同时输出**加密 `.hwdev` 工程 + `ImageCache` + 解密回读审计报告**，以及 **`editor/open-editor.cmd` 本地可拖拽预览编辑器（默认开启 `svgdata` 剪贴板复制）**，兼顾直接打开工程和单件/整页复制粘贴；如需仅出 `.hwdev` 可传 `--no-editor`；
- **同时兼容轻量声明式 JSON**：也可直接编译 `hw_scene_spec` 风格 JSON（见 `offline_runtime/examples/minimal.json`）快速离线直出 `.hwdev`。

> **文件级完全隔离**：本技能独立部署在 `D:\Antigravity\skills\haiwell-scada-offline\`，运行时**不依赖、不改动**原有的 `haiwell-scada-import` 或 `HMI Studio` 目录。完整离线底层机理见 [离线 `.hwdev` 机制与对照手册](references/offline-hwdev-guide.md)，完整设计细则见 [完整技能手册](references/skill-handbook.md)。

---

## 1. 核心定位与六条硬边界

1. **原厂克隆法（严禁手拼 XML/SQL）**：离线工程基于 3.51.0.15 三套原厂空白 SQLite（A7 `1024×600` / A10 `1280×800` / A15 `1920×1080`）+ `reference.sqlite` 母版克隆，同步写齐 `windowDocument`（设计态 `Document` + 运行态 `RuntimeDocument`）、`ProjectSymbol`、`ProjectSymbolText`、`ProjectSymbolGroupLibrary`（按页×组展开）与 `windowDocumentPicture`。
2. **完整保留 19 个系统窗口（`HwSys=1`）**：仅替换用户画面（`HwSys<>1`），严禁删除系统窗口，防止海为运行后台 `backmanage.exe` 启动崩溃。
3. **强制加密→解密全等回读闸门**：通过本机海为 32 位 `System.Data.SQLite.dll` + 32 位 Windows PowerShell 将明文 SQLite 打包为 SQLCipher `.hwdev` 后，**必须立刻解密回读**，与加密前明文快照及 `audit_project.py` 结构审计逐项全等（`roundtrip_verified: true`、`audit_errors: 0`）。
4. **未绑定净空 / 有点表必连报警原则**：
   - 未提供 PLC 点表时，保持未绑定净空交付（不伪造地址、通信、脚本或业务读数，`RemoteOperation=0`）；
   - **只要用户提供了 PLC 型号、报警点位或故障变量，必须通过 `--plc-config` 将 PLC 设备、变量表与报警配置（`alertVariable` + `ProjectAlertText` + `allAlertSetting`）完整连通写入 `.hwdev`**；
   - **海为报警变量管理器防丢硬规矩**：写入 `alertVariable` 时，`AlertGroupId` 和 `AlertLevelId` **必须为空字符串 `''`（或有效分组/级别 ID），严禁写入 `NULL`**（否则海为按 `AlertGroupId = ''` 查默认分组时会把报警过滤成空白），并同步写齐 `ProjectAlertText`（`zh_0` + `single`）与 `allAlertSetting.EnableAlertRecord = 1`、`device.OpcHost/OpcName = ''`、`variable.InitValue/IntervalType = ''`。
   - **版本自动匹配**：默认 `--target-version auto` 自动识别本机安装的海为组态版本（如 `3.50.1.19` 自动对齐 `DbSchemaCode`、`peripheral` 表与 `promptLang_0/1` 表，或 `3.51.0.15` 原生基准）。
5. **全图元独立可拖动修改铁律**：整页底图仅保留纯净壳体/地坪、零文字；所有设备图元、管段拆为独立透明 `Shape(is_part=true)`（离线自动借壳空字 `BitLamp` 规避 `HWBoard4` 黑块），所有可见文字走原生 `TxtBlock`。
6. **项目交付严格落盘 D 盘**：所有生成的工程、批次目录与 `.hwdev` 必须输出到技能目录之外的 D 盘路径（如 `D:\Antigravity\projects\<project-name>\`）。

---

## 2. 标准工作流（两种模式）

> **新建画面前置确认（必做）**：当用户发起新的海为 HMI 画面生成任务且未明确指定风格/管道样式/屏型/页面范围时，**必须先调用 `ask_question` 弹出选项卡片**：
> 1. **阶段与画风**：`先出线稿/草稿确认拓扑 (Recommended)` / `3D 光追全拆件版 · 深海科技大屏` / `3D 光追全拆件版 · 浅色科技大屏` / `扁平/浅色金属工业风 (metal-light / clear-blue)`；
> 2. **管道样式**（工艺含管路且提示词未指定时必问）：
>    - `海为无痕管道 (Recommended)`：海为原厂 `HWChannel1` 同款对称白芯圆柱高光 + 45° 斜接无缝弯角，清爽立体、无接缝无法兰（默认纯净无虚线，可按需叠加流动动画）；
>    - `普通清爽扁平管道`：工业实心扁平细管 + 直管段流向小箭头，极简清晰、不抢设备视觉焦点（默认纯净无虚线）；
>    - `3D 金属法兰管道（含水流动画）`：立体金属高光圆管 + 拐角法兰环 + 落地阴影 + 自动叠加海为原生 `Polyline_Water` 水流动画；
> 3. **屏型与原生分辨率**（提示词已指明则自动匹配免问）：`A10 10.1" (1280×800)` / `A7 7" (1024×600)` / `A15 15.6" (1920×1080)`；
> 4. **页面范围**（提示词已明确则免问）：`完整多页套装` / `仅工艺总览单页` / `总览 + 手动操作精简版`。

### 模式 A：完整设计融合模式（推荐 · `haiwell-project/1.0` → 加密 `.hwdev` + 本地编辑器）

```powershell
# 0) 规划内容与页面配方
python D:\Antigravity\skills\haiwell-scada-offline\scripts\design_plan.py --suggest overview

# 1) 编写项目源 project.json（A7=1024x600 / A10=1280x800 / A15=1920x1080，落盘到 D:\Antigravity\projects\<项目名>\）
#    3D 光追版须先参照 assets/design/style-3d-twin/ 基准图并按实际工艺重绘与拆件

# 1.5) （可选）原厂图库自动配图
python D:\Antigravity\skills\haiwell-scada-offline\scripts\picture_autoplace.py autoplace --source D:\Antigravity\projects\<项目>\project.json --asset-root D:\Antigravity\projects\<项目>\assets\picture-library --out D:\Antigravity\projects\<项目>\picture-plan.json --apply

# 2) 设计审查 + 专项闸门 + 载荷审计
python D:\Antigravity\skills\haiwell-scada-offline\scripts\design_plan.py --source D:\Antigravity\projects\<项目>\project.json --out D:\Antigravity\projects\<项目>\design-review.json
python D:\Antigravity\skills\haiwell-scada-offline\scripts\payload_audit.py --source D:\Antigravity\projects\<项目>\project.json

# 3) 一键离线编译加密 .hwdev + 解密回读审计 + 同步生成本地可拖拽预览编辑器
python D:\Antigravity\skills\haiwell-scada-offline\scripts\build_hwdev.py `
  --source D:\Antigravity\projects\<项目>\project.json `
  --out D:\Antigravity\projects\<项目>\build-hwdev-r1 `
  --name "<工程名称>" `
  --with-editor --allow-copy --port 18790 --sync-user-cache
```

执行成功后，在 `build-hwdev-r1\` 下直接得到：
- `<工程名称>.hwdev` — 可直接用 Haiwell Cloud Scada Designer 3.51.0.15 打开的加密原生工程；
- `ImageCache\` — 与工程同步的图片缓存目录（加 `--sync-user-cache` 会同时写入本机海为缓存目录）；
- `hwdev-readback-report.json` & `hwdev-conversion-report.json` & `offline-build-summary.json` — 解密回读报告、控件映射表与待绑定清单；
- `editor\open-editor.cmd` — 本地 loopback 网页编辑器（支持鼠标拖动定位、双击改字、60fps 管道流光预览与 `svgdata` 剪贴板备用复制；构建完成后自动启动供预览）。

### 模式 B：轻量声明式直出模式（`hw_scene_spec` JSON → 加密 `.hwdev`）

适合无需复杂 `haiwell-project/1.0` 编排、直接按坐标清单快速批量生成 `.hwdev`：

```powershell
python D:\Antigravity\skills\haiwell-scada-offline\scripts\build_hwdev.py `
  --source D:\Antigravity\skills\haiwell-scada-offline\offline_runtime\examples\minimal.json `
  --out D:\Antigravity\projects\demo-offline-r1 `
  --name "DemoOffline" `
  --sync-user-cache
```

---

## 3. 控件双轨映射速查（`haiwell-project/1.0` → 离线 `.hwdev`）

| `haiwell-project/1.0` 控件 | 离线 `.hwdev` 原生控件 | 关键处理规则 |
|---|---|---|
| `Shape` / `HWBoard4`（全画布底图 `is_part=false`） | `BitLamp` 空字借壳（最底层 `bg`） | 规避 `HWBoard4` 黑块，写入 `windowDocumentPicture` + `ImageCache` |
| `Shape`（独立拆件 `is_part=true` 或局部图） | `BitLamp` 空字借壳（`pix`） | 保持原顺序独立可移动；无图无 `image_face` 则为原生 `Shape` |
| `flow_paths.json`（3D 管道中心线） | **`Polyline_Water`（原生「水流动画」）** | 默认自动读取 `assets/flow_paths.json`，在所有 3D 管道上方叠放原生 `<polyline titleType="Polyline_Water" hw-waterAmimation="true">`（点选管道即选中水流动画，直接绑定流动变量；支持 `--flow-paths` / `--no-flow-pipes`） |
| `TxtBlock` | `TxtBlock` | 保持 pt 字号（`fs = max(6, min(26, int(css_px / 1.3333)))`）、颜色、粗细 |
| `NumShowIput` / `TxtShowIput` / `DataShowIput` / `WordSw` | `NumShowIput`（显示/输入） | 保留官方全 `8` 占位掩码与 `zh_0/en_0`；带 `image_face` 时底面单独垫图 + 透明面叠加 |
| `BitLamp` | `BitLamp` | `image_face` 渲染两态独立 PNG（MD5 唯一）写入状态图库 |
| `FunBtn` / `BitSw`（2 态，含 `segment` 手/自动开关） | `BitSw`（`sw` / `prs`） | 自动生成有区分度的 S0/S1 PNG（确保 MD5 不重复），`segment` 文字烘图置空原生字 |
| `FunBtn`（>2 态） / `MutiSw` | `MutiSw` | 按态数渲染独立 PNG 并同步写 `state_colors` 与 `ProjectSymbolGroupLibrary` |
| `WordLamp` | `WordLamp` | 按态数渲染独立 PNG 并同步写 `state_colors` |
| `WinOpBtn` | `WinOpBtn` | 优先按 `target_page`/`target` 绑定真实目标页 ID；缺省按按钮文字/ID 智能匹配，未命中落盘 `pending_nav_targets` |
| `HWAlarmTableControlNew` | `HWAlarmTableControlNew` | 唯一原生报警表，支持 `realtime` / `history` 模式回读核对 |
| `HWCursor12` / `follow:{kind:"level"}` | `HWCursor12`（游标 9） | 常量上下限 `-1000~1000` 整数，支持透明底与方向 |
| `HWClock4` / `TxtBlock(offline_kind="clock")` | **`HWClock4`（双通道原生时钟）** | 离线 `.hwdev` 与 CMD `svgdata`（`seq900003` 原厂母版）双通道均自动输出原生实时 `HWClock4`，支持透明底与 `YYYY-MM-DD HH:mm:ss` 格式 |
| `BarChart` / `PieChart` / `HwTrendCurve` | 同名原生图表 | 未绑定变量时自动附带“未绑定变量时仿真需删除”提示 |

---

## 4. 机型分辨率与设计铁律摘要

- **双通道同步演进铁律（离线 `.hwdev` 与 CMD `svgdata` 强制对齐）**：每次升级本技能的任意画面或控件能力（例如指示灯配色/隐身态、2× 高清状态图、`Polyline_Water` 原生水流动画、`HWCursor12` 液位条、新图元渲染、尺寸适配等），**必须同步更新两条通道**——离线通道（`scripts/build_hwdev.py` + `offline_runtime/`）与 CMD 剪贴板通道（`scripts/control_factory.py` + `scripts/cursor9_factory.py` + `scripts/build_project.py` + `assets/editor-kit/`），并在改完后对同一份 `project.json` 跑双通道一致性自检，绝不允许“离线改了、CMD 没改”。

| 基础型号 | 屏幕 | 原生分辨率 | 离线基准库 |
|---|---|---|---|
| A7 / A7 Pro（A7-G/W/GP/EP/EW） | 7" TFT | `1024 × 600` | `3.51.0.15/1024x600.sqlite` |
| A10 / A10 Pro（A10-G/W/EP/EW） | 10.1" TFT | `1280 × 800` | `3.51.0.15/1280x800.sqlite` |
| A15 / A15 Pro（A15-G/W/EP/EW） | 15.6" TFT | `1920 × 1080` | `3.51.0.15/1920x1080.sqlite` |

- **指示灯与阀门配色硬规矩（离线 `.hwdev` + CMD `svgdata` 双通道强制执行）**：
  - **动设备全配齐（严禁漏配，含池内双电机）**：工艺总览与手动页上**每一台肉眼可见的泵、风机、搅拌机、加药泵、回流泵、排泥泵**（包括池内左右双搅拌、上下双回流泵）都必须**逐台**成对配齐 **运行指示灯 + 故障指示灯**，绝不允许双泵共用一对灯或漏配；
  - **运行指示灯**：用绿色（状态 `1` 运行 = `#22C55E` / `#237F4B`，状态 `0` 停止 = 暗灰 `#94A3B8`）；
  - **故障指示灯**：一律采用**单色黄色隐身模式（`off_transparent: true`）**——变量 `= 0`（无故障）时为 100% 全透明隐藏（不显示灰色），仅当变量 `= 1`（故障）时显示高亮黄色（`#FACC15` + 描边 `#D97706` + 黄色发光 `glow: 0.72`）；若提供了具体故障 PLC 点位，必须在画面上直接绑定其 `RdVar`/`RdVar-id` 与 `SymbolVariableUsing`；
  - **现代 3D 三态电动法兰阀门生成与复用铁律（严禁画方块、严禁烘死在管道 PNG 里、严禁重复 AI 重绘）**：
    - **母件复用库**：6 张 `256×256` 高清透明 3D 电动阀母件已归档在 `assets/design/style-3d-twin/valves/` 并登记在 [parts-index.json](assets/design/style-3d-twin/parts-library/parts-index.json) 的 `valves` 节（水平管 `valve_h` × 3 态 + 竖直管 `valve_v` × 3 态，缓存直读，零重绘开销）。
    - **统一调用入口**：生成项目时一律调用 `twin3d_renderer.build_valve_wordlamp(vid, orient="h"|"v", pipe_x=cx, pipe_y=cy, size=32, design_state=0|1|2, show_type="bit_cmb")`，自动按阀体孔径中心比 `VALVE_BORE_RATIO = 0.6875`（`y_bore = top + 0.6875*h` / `x_bore = left + 0.6875*w`）像素级跨骑对齐管道中心线；预览图合成调用 `twin3d_renderer.load_valve_master(orient, state, size)` 直接复用同一套母件。
    - **原生控件与三态配色双编码**：双通道（离线 `.hwdev` + CMD `svgdata`）统一输出为海为原生三态 **`WordLamp`（多状态显示 / `template="seq000284:WordLamp_1"`、`StCt="3"`、默认 `ShowType="bit_cmb"` 位组合，公式 `状态 = RdBoolVar2×2 + RdBoolVar1`）**：
      - **`0`（未开到位也未关到位 / 过渡态，`RdBoolVar1=0, RdBoolVar2=0`）**：金属冷灰 `#64748B` + **45° 斜条**；
      - **`1`（开到位，`RdBoolVar1=1` 如 `I0.1`）**：翡翠绿 `#22C55E` + **顺管通流白条**（水平 `━` / 竖直 `┃`）；
      - **`2`（关到位，`RdBoolVar2=1` 如 `I0.0`）**：警示红 `#EF4444` + **横切截断白条**（水平 `┃` / 竖直 `━`）；
      - 如需绑定 PLC 单个整数状态字（`0/1/2`），只需将 `show_type` 改为 `"num"` 或在海为设计器中把「类型」切回「数值」，三态母件完全通用；离线 `--plc-config` 的 `plc_inject.py` 已支持对同一 `WordLamp` 合并写入 `RdBoolVar1` 与 `RdBoolVar2` 两条 `SymbolVariableUsing`。
- **三款可选管道样式（离线 `.hwdev` 与 CMD `svgdata` 双通道同步支持）**：
  - `twin3d_renderer.build_pipes_and_flows(..., pipe_style=...)` 内置 3 种管道渲染器：`seamless`（海为 `HWChannel1` 同款对称白芯圆柱高光 + 45° 斜接无缝弯角）、`plain`（清爽扁平实心工业管 + 直管流向小箭头）、`3d_flanged`（3D 金属圆管 + 拐角法兰环 + 落地阴影）。
  - 通过 `project.json` 顶层 `"pipe_style"` 与 `"flow_animation": true|false`（或 CLI `--no-flow-pipes`）双通道统一控制是否叠加原生 `Polyline_Water` 水流动画，确保离线 `.hwdev` 与 CMD `svgdata` 严格一致。
- **原生管道流动动画（`Polyline_Water`）硬规矩（已按 `3.50.1.19` 原厂实测验证）**：
  - 凡含 `flow_paths.json` 的工艺管道，`scripts/build_hwdev.py` 默认**自动在所有 3D 管道 PNG 上方（文字标签与指示灯下方）叠放一层海为原生「水流动画 (`Polyline_Water`)」**（`<polyline titleType="Polyline_Water" hw-waterAmimation="true" stroke-dasharray="10 10">`），既保留 3D 管道高光外壳，又保证在海为画布中点选任意管道直接选中「水流动画」而非底层 `BitLamp`；
  - `points` 必须严格按介质实际流向排序（默认 `animate-flow-Direction="forward"`）；
  - **变量绑定规则**：提供泵/风机运行点位时自动设置 `animate-flow-Enable="true"` 并写入 `animate-flow-StartExpress`（单机如 `$西门子S7_200CN_SMART_1.I0_0`，多机并联母管用 `||` 或 PLC 汇总 `M` 位）；未提供运行点位时默认 `animate-flow-Enable="false"`，确保离线模拟 0 报错且用户在海为中一键勾选「启用」即可选变量；
  - 离线回读会自动统计并核验 `flow_pipe_count`，支持通过 `--flow-paths <json>` 显式指定或 `--no-flow-pipes` 关闭。
- **自定义尺寸**：离线模式支持 `1~8192 px` 任意整数分辨率，按欧氏距离自动匹配最近原厂机型基准，每页文档按原始尺寸 1:1 写入。
- **3D 光追数字孪生基准与 25 类设备 + 6 套三态阀门可复用母件库**：生成 3D 光追全拆件版（深海/浅色科技大屏）前，优先复用 [parts-index.json](assets/design/style-3d-twin/parts-library/parts-index.json) 内置的 **25 类透明 3D 设备母件 + 6 套 256×256 三态 3D 电动阀母件**（覆盖污水/粗格栅/集水井/三联池/厌氧塔/CASS 曝气池/A/O+沉淀/污泥池/清水池/巴氏槽/过滤器/双联泵组/罗茨风机/加药撬/汽水分离/生物塔/洗涤塔/沼气球罐/火炬燃烧炉/除臭风机/水平与竖直三态电动法兰阀，离线 `.hwdev` 与 CMD `svgdata` 双通道共用），新设备则按统一俯视轴测视角生成后调用 `twin3d_renderer.remove_concrete_floor_protected()`（保护罩 + 10px 指数接触影）抠图并自动生成 `flow_paths.json`。
- **手动页 `clear-blue`、报警页定式、P&ID 布管、线稿基线、浅色金属风**：全部与原设计体系保持一致，按需查阅 [完整技能手册](references/skill-handbook.md) 与 [现场教训台账](references/field-lessons.md)。

---

## 5. 环境依赖与自动探测

`scripts/build_hwdev.py` 仅需本机已装 Python 3.12+（含 `Pillow`）、Windows 32 位 PowerShell（系统自带）与**本机海为设计器自带的 32 位 `System.Data.SQLite.dll`**。DLL 查找顺序：
1. `--sqlite-dll <路径>` 显式参数；
2. 环境变量 `HAIWELL_SQLITE_DLL`；
3. Windows 注册表 `HaiwellScada3` 的 `InstallLocation`（自动定位，无需手动配置）；
4. 常见默认安装路径（`C:\Program Files (x86)\Haiwell\...`、`D:\Haiwell\...`）。

---

## 6. 按需查阅路由表

| 场景 | 查阅文件 |
|---|---|
| 离线 `.hwdev` 内部 8 步机理、库表结构、声明式 JSON 写法与排查 | [离线 `.hwdev` 机制与对照手册](references/offline-hwdev-guide.md) |
| 可复用 3D 光追渲染器（保护罩+10px接触影抠图、浅/深发光科技外壳、3D 管路与流光、25 类设备 + 6 套三态电动阀母件库） | [twin3d_renderer.py](scripts/twin3d_renderer.py)、[3D 母件与三态阀门索引](assets/design/style-3d-twin/parts-library/parts-index.json) |
| 设计引导、六类页面配方、3D 数字孪生基准、clear-blue、质量审查 | [完整技能手册](references/skill-handbook.md)、[3D 数字孪生基准](assets/design/style-3d-twin/README.md)、[clear-blue](assets/design/style-manual-clearblue/README.md) |
| 机型分辨率、报警页定式、随动液位、现场故障台账 | [机型与分辨率](references/hmi-models.md)、[报警页定式](references/alarm-page-recipe.md)、[随动基线](references/follow-baseline.md)、[现场教训台账](references/field-lessons.md) |
| 离线运行时溯源与声明式示例 | [PROVENANCE.md](offline_runtime/PROVENANCE.md)、[minimal.json](offline_runtime/examples/minimal.json)、[report_page.json](offline_runtime/examples/report_page.json) |
