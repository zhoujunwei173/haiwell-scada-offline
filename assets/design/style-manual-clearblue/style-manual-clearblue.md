# clear-blue 手动操作画面 · 画风规范

来源：`uf-ro-hmi` 项目两张用户认可的效果图（变体 A = build-r7 定稿，变体 B = 2026-11-17 追加）。
机读版在 `manual-clearblue-tokens.json` / `manual-clearblue-layouts.json`，本文是给人看的解释与判据。
`native_acceptance: unverified`。

## 0. 一句话

**深蓝单色骨架 + 浅蓝灰工作区 + 白卡 + 三级语义按钮**，导航是不可拆的「图标 + 文字」整块，
卡片里每个字都是能单独选中改字的原生控件，底栏一排等宽图标按钮收口。

## 1. 画布

| 项 | 值 |
|---|---|
| 载荷画布 | **1024×600**（恒定，37 份实测载荷同口径） |
| 硬件 | Haiwell A10-G 1280×800，由屏体等比缩放 |
| 坐标 | `rect = [l, t, r, b]`，原点画布左上角，与项目源 `components[].rect` 同一口径 |

把 1280×800 写进载荷是最常见的错；视觉上"看起来对"，导出后整页按错误比例缩放。

## 2. 骨架：两个变体

| 区域 | A（r7） | B（新效果图） |
|---|---|---|
| 头部 | `[0,0,1024,64]` 深色条 | `[0,0,1024,44]` 深色条 |
| 活动报警行 | `[0,64,1024,96]` 浅带 + 一行提示 | 无（提示挪到底栏上方） |
| 标题区 | `[0,96,1024,176]`，标题 + 副标题 + 循环停止 | 标题紧贴头部下沿，右上一对 ghost 工具按钮 |
| 导航 | `[0,64,160,600]`，条目 `[8,98,152,196]` 起，144×98，步距 100，圆角 8 | `[0,44,120,600]`，条目 `[0,46,120,156]` 起，120×110，步距 110，无圆角 |
| 内容区 | `[180,176,1008,600]` | `[137,44,1006,600]` |
| 卡片 | 2×3，266×148，起点 (184,216)，行距 156 / 列距 274 | 2×3，282×169，起点 (137,151)，行距 180 / 列距 294 |
| 底栏 | 两行状态文字 + 5 个等宽按钮，高 48 | 状态卡 360×50 + 5 个图标按钮，高 50 |

选型：**宽度紧、要 2×3 大卡 → B；要长期活动报警条与标题带背景 → A**。两者不许混搭（上半 B 下半 A 会立刻看出错位）。

## 3. 配色（当前基准 = 变体 B 实测）

| 令牌 | 色值 | 用在哪 | 不许用在哪 |
|---|---|---|---|
| `HEADER_BG` | `#203C60` | 头部条、导航条底 | 不要用于卡片或按钮 |
| `NAV_SEL_BG` | `#364F70` | 导航选中条目底 | 不要用于按钮 |
| `ACCENT` | `#216BB1` | 导航选中左亮条、标题左竖条、底栏启动、已打开徽章 | 不要当"信息文字"色铺大段 |
| `PAGE_BG` | `#EAF0F7` | 工作区底色、卡片间隙 | 不要用于控件面 |
| `CARD_BG` | `#FFFFFF` | 卡片、状态卡、白底按钮 | — |
| `CARD_BORDER` | `#CCD8E8` | 卡片描边、ghost 按钮描边 | 不要描在底图槽位上（双线） |
| `INK` | `#243B58` | 标题、设备名、数值、按钮字 | — |
| `MUTED` | `#596D85` | 条件、单位、说明、未选中徽章字 | 不要用于主操作按钮 |
| `OK_GREEN` | `#237F4B` | 当前生效模式（手动模式） | 不要当"运行中"到处铺 |
| `STOP_TEXT` | `#A5342B` | 停止类按钮字 | 不要当正文色 |
| `DISABLED_BG/TEXT` | `#F2F6FA` / `#9AA6B2` | 条件不满足的按钮 | 不许承载唯一可达的操作 |

变体 A 的历史浅差色值（`#EDF2F7` / `#E6EFFA` / `#193C5A` / `#286DC3` / `#17212B` / `#455A64`）
登记在 `tokens.legacy`，**只用于复核既有交付，新画面不许照抄**。

## 4. 字号层级

| 槽位 | px | 字重 | 色 |
|---|---|---|---|
| 品牌名 | 18 | bold | `#FFFFFF` |
| 工程编号 / 中部说明 / 时钟 | 12 | normal | `#A9C0D4` / `#C7D6E4` / `#FFFFFF` |
| 导航文字 | 12 | 选中 bold | 选中 `#FFFFFF`，未选中 `#A9C0D4` |
| 页标题 | 22 | bold | `#243B58`（配 4px `ACCENT` 左竖条） |
| 页副标题 | 11 | normal | `#596D85` |
| 分区标题 / 说明 | 14 / 12 | bold / normal | `#243B58` / `#596D85` |
| 设备名 | 15 | bold | `#243B58` |
| 数值 | 28 | bold | `#243B58`（单位另起 11px `#596D85`） |
| 条件行 | 11 | normal | `#596D85` |
| 徽章字 | 11 | normal | 亮态 `#FFFFFF`、常态 `#596D85` |
| 按钮字 | 13 | bold | 按面取 |
| 底栏状态第一行 / 第二行 | 13 / 10 | bold / normal | `#243B58` / `#596D85` |
| 提示行 | 11 | normal | `#596D85` |

触摸屏 10 寸在 1024 宽下，**正文最小 11px、可读正文别低于 12px**；28px 数值是这块屏的视觉锚点，不要为了塞字缩小。

## 5. 按钮分级（只有这几套，不许自创第五种蓝）

| 面 | fill | border | radius | shade | 字色 | 字形 | 语义 |
|---|---|---|---|---|---|---|---|
| `primary` | `#16305A` | `#2E68AA` | 10 | 0.14 | `#FFFFFF` | `▶` | 启动 / 投运 / 进料 |
| `stop` | `#FBEDEA` | `#DCA79F` | 10 | 0.10 | `#A5342B` | `■` | 停止 / 停运 / 关闭 |
| `neutral` | `#EAF1F7` | `#AFC2D3` | 10 | 0.08 | `#243B58` | 无 | 故障 / 自动模式 / 次操作 |
| `accent` | `#216BB1` | `#1A5793` | 6 | 0.12 | `#FFFFFF` | `▶` | 底栏主操作 |
| `mode_on` | `#237F4B` | `#1B6B3A` | 6 | 0.12 | `#FFFFFF` | 无 | 当前生效模式 |
| `ghost` | `#FFFFFF` | `#CCD8E8` | 6 | 0.04 | `#243B58` | 无 | 右上角工具、复位、报警页 |
| `disabled` | `#F2F6FA` | `#E1E9F2` | 6 | 0.00 | `#9AA6B2` | `■` | 条件不满足（对比度故意压低） |
| `badge_live` | `#216BB1` | `#19588F` | 4 | 0.10 | `#FFFFFF` | — | 已打开 / 运行中 |
| `badge_off` | `#F2F7FB` | `#CCD8E8` | 4 | 0.04 | `#596D85` | — | 停止 / 就绪 |

三条硬语义：

1. **停止绝不铺大红块**。浅粉底 + 红字 + `■`，红只出现在字上。用户现场把大红块读过"急停"。
2. **字形进文字，不进图标**：`▶启动`/`■停止` 是「字形 + 文案」的同一个 `textBlock`，不是另加一个图片。
3. **`shade` 就是那块渐变**：实测主按钮上端 `#2B588B`、下端 `#183965`，由 `shade` 生成，灯片与预览必须同参数。

## 6. 开关与指示灯

**手/自动 = 一个两态轨道旋钮**（`FunBtn` + `image_face.shape="switch"`），不是两个并列按钮。
两态：关灰轨 `#E3EAF1` + 钮 `#8C9AA8` + `arc 0.0`；开绿轨 `#CFEAD9` + 钮 `#237F4B` + `arc 1.0`。
`design_state` 只决定画布上先显示哪一态。

**运行灯 = `BitLamp` + `shape="lamp"`**：灯体纯色实心（不画渐变、不点高光），亮度全由 `glow` 表达，
灭 `#DCE4EB`/glow 0、亮 `#237F4B`/glow 0.40，`scale 0.48` 给光晕留边。
`BitLamp` 是**唯一**允许 `sign="img"` 每态一层的控件；其它控件必须 `<g sign="svg">` 单图、`state-count` 为空。

## 7. 导航：图标与文字必须是一个控件

这是用户明确提过两次的需求，也是这套样式最容易做坏的地方。

```
WinOpBtn  rect=[0, 156, 120, 266]      ← 整块可点
  image_face.shape="nav"                ← 图标画进图片面（on/off 两套底色 + 左亮条 + 图标）
    icon=1 (hand)  on_fill=#364F70  off_fill=#203C60  on_bar=#216BB1
  text  = "手动界面"                     ← 文字走同一个按钮的 textBlock
  text_box=[0, 0.52, 1, 0.48]           ← 压到下半部，给图标腾地方
```

- **不许用 `TxtBlock` 做导航**：静态控件点不动，用户原话"没有点击跳转控件"。
- **不许把图标留在底图**：底图是死的，拖动/换页时图标不跟，出现"两层皮"。
- 图标 5 枚语义固定：`0 grid 运行总览`、`1 hand 手动界面`、`2 sliders 参数`、`3 chip IO界面`、`4 wrench 系统维护`。
- 报警**不进导航**，走底栏「报警页」按钮；`select_map["alarms"] = -1`。
- 每个导航项都要在 `design_simulation.interactions` 里登记 `kind=navigation` + `target_page`，共 `页数 × 5` 条。
- 选中态：A 用 `#2A4E7A` 底 + `#4FA3F7` 内嵌竖条；B 用 `#364F70` 底 + 3px `#216BB1` 左侧亮条（贴画布左沿）。

## 8. 卡片解剖（B 变体，卡内相对坐标）

| 元素 | 控件 | 相对 rect | 规格 |
|---|---|---|---|
| 设备名 | `TxtBlock` | `[14,8,170,32]` | 15 bold `#243B58` |
| 状态徽章 | `TxtBlock`（role=static） | `[190,8,270,32]` | 11px，`badge_live/off`；**不许 `FunBtn + indicator`**（C13） |
| 数值 | `NumShowIput` | `[14,36,96,76]` | 28 bold |
| 单位 | `TxtBlock` | `[98,52,176,72]` | 11 `#596D85` |
| 条件行 | `TxtBlock` | `[14,96,272,120]` | 11 `#596D85`，"条件："+ 一句可判定的门槛 |
| 启动 | `FunBtn` | `[14,129,96,165]`（落地 177） | `primary` |
| 停止 | `FunBtn` | `[104,129,186,165]`（落地 177） | `stop` |
| 故障 | `FunBtn` | `[194,129,276,165]`（落地 177） | `neutral` |

**偏差登记**：截图里三按钮高 36px，低于 C07 的 48×48 触区硬约束。落地时统一抬到 48
（卡片 169 → 181，横向不变），`layouts.variants["b-screenshot-20261117"].deviations` 已登记，
校验器会拒绝"整改后仍低于 48"的方案。

## 9. 底栏

**A**：`hint` 一行 + 两行状态 + 5 个等宽按钮 `[536..1003, 542..590]`，启动 `primary`、其余 `neutral`。
**B**：状态卡 `[137,537,496,587]`（26px 圆底白色对勾 + 13px 主状态 + 10px 次状态），
右侧 `accent` 启动 91×50、`disabled` 停止、`ghost` 复位（↻）、`ghost` 报警（后挂计数徽章）、`ghost` 报警页。

五个按钮**等宽、单基线、间距 ≥6、右端与内容区右边界对齐（inset 0–8px）**；最后一个必须是报警页入口。

## 10. 控件映射

| 语义 | 类型 | 角色 | image_face |
|---|---|---|---|
| 导航项 | `WinOpBtn` | `navigation` | `shape=nav` + `icon` + `text_box` |
| 设备指令 | `FunBtn` | `command` | `primary` / `stop` / `neutral` |
| 模式选择 | `FunBtn` | `command` | `neutral` + `mode_on` |
| 手/自动 | `FunBtn` | `command` | `shape=switch` |
| 状态徽章 | `TxtBlock` | `static` | 无（C13） |
| 读数 | `NumShowIput` | `reading` | 面 |
| 运行灯 | `BitLamp` | `indicator` | `shape=lamp` |
| 静态文字 | `TxtBlock` | `static` | 无 |
| 设备图形 | `Shape` | `graphic` | `is_part=true`，rect = PNG 尺寸 |
| 整页底图 | `Shape` | `static` | `is_part=false`，**排在控件之前**（C21） |

## 11. 落地流程

```bash
S=<skill>/scripts
python tools/generate.py                                  # 按 tokens/layouts 出项目源
python $S/picture_autoplace.py autoplace --source ... --apply
python $S/design_plan.py --source ... --theme clear-blue --layout left-process --out design-review.json
python $S/build_project.py --source ... --out build-rN --port 188xx --allow-copy --asset-root ...
python $S/check_project_coverage.py --source ... --pages .../pages.json --out coverage-check.json
python $S/verify_style_manual.py --source ...              # ← 本库闸门，手动页逐控件
```

`design_plan.py` 的 C07/C09/C13/C19/C21/C22/C23/C24 与样式库不重叠：前者查"能不能显示、
能不能点、会不会丢图"，本库查"是不是这套样子"。

## 12. 十条铁律

1. 底图零文字：所有文字必须是独立原生控件，禁止烧进 PNG。
2. 可点击控件触区 ≥48×48（C07）；文字不得溢出（C09）。
3. 状态徽章用 `TxtBlock(static)`，不用 `FunBtn + indicator`（C13 只收 `BitLamp`/`WordLamp`）。
4. id 禁用 `bar_` 前缀（C19 过报词）。
5. 手/自动合并为单个两态轨道旋钮，禁止两个并列按钮。
6. 停止浅粉底红字，禁止铺大红块。
7. 导航文字必须挂在 `WinOpBtn` 上，禁用 `TxtBlock`。
8. 导航图标进 `image_face.shape=nav`，与文字同属一个控件。
9. `BitLamp` 是唯一 `sign="img"` 分层控件，其它必须 `sign="svg"` 且 `state-count` 为空。
10. 载荷不写脚本、不写变量绑定、不写 PLC 地址；跳转只登记 `design_simulation`。

## 13. 已知坑

| 坑 | 现象 | 正解 |
|---|---|---|
| `FunBtn + indicator` 做徽章 | 设计审查 C13 fail | 改 `TxtBlock(static)` |
| id 带 `bar_` | C19 当成柱状图过报 | 用 `op_` / 业务前缀 |
| 报警页按钮太窄 | C09 文字溢出 | 底栏 5 按钮等宽，最小 88×48 |
| `text_box` 不生效 | 文字仍居中、盖住图标 | `adapt()` 的 `_apply_text` 二次写入会覆盖，必须传 `(w*fw, h*fh)` 二元组 |
| 手/自动用 `MutiSw`/`BitSw` | 原厂只画文字、剩虚线框 | 这两个模板头带 `state-count` 残层，改用 `FunBtn` 干净头 |
| 卡片按钮高 36 | 过不了 C07 | 抬到 48，卡片同步 +12 |
| 底图槽位又描一遍边 | 双线 | 控件自带白底+边框时，底图只留投影 |

## 14. 判据

| 命令 | 期望 |
|---|---|
| `python scripts/verify_style_manual.py` | PASS 15 / FAIL 0（13 个坏样本必须被拒） |
| `--source <r7 项目> --allow-legacy` | PASS 312 / FAIL 0 |
| `--source <新项目>` | FAIL 0；若有 FAIL，逐条按 §12 改 |

## 15. 边界

`native_acceptance: unverified`。样式库只保证参数与几何自洽、与两张效果图逐点对得上；
海为端的粘贴 / 显示 / 保存 / 重开 / 编译 / 下载 / 运行仍未实测。变量全部未绑定，导航跳转与
文字绑定需在海为端人工核对。软件按钮不替代安全回路与实体急停。
