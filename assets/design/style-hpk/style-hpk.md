# HMI 工艺画面学习库 · 画风与交互规范（重写适配）

> 第三套外部参考库。来源 `hmi-process-kit`（用户级技能，80 份作者文件）经**全量**解析后，
> 按 `haiwell-project/1.0` 的平台口径重写。本文件是**设计知识**，不是可导入的画面。
> 证据等级 `reference_only`；`native_acceptance: unverified`。
> 与既有 6 份机读资产、ui-u3、V210 RO 均为**补充关系，不是替换关系**。

---

## 0. 先说结论：这次学到了什么、没什么

| 用户关注项 | 来源技能里的真实情况 | 本库的处理 |
|---|---|---|
| 报警画面 | **完整实现**：报警状态机、确认/恢复分离、复位不清产量、徽标与计数联动、报警对话框、报警字典、60 项冒烟断言中的报警段 | 全量提炼成 [报警契约](style-hpk-alarm-contract.json)，并映射到 15 类原生控件与 `deferred` 口径 |
| 曲线图 / 趋势 | **来源没有实现**：80 份文件检索 `polyline/trend/chart/曲线/趋势` 命中 0；4 张渲染参考图无时序曲线；`.plot` 是工艺链 SVG，4 项指标只驱动数字读数 | 如实登记来源缺口，用可迁移的方法论**重写新增** [趋势配方](style-hpk-trend-recipe.json)，标注 `adapted_not_in_source`，不冒充来源功能 |
| 其余（第一轮） | 6 主题 × 14 槽位 + AA 替换、3 布局 × 4 区、5 模块 + 全局操作区 + 权限矩阵、61 份设备 SVG、数据契约、边界声明、五个断点 | 落到 tokens / layouts / modules / equipment / checklist / manifest 六份机读资产 |
| 其余（第二轮补齐） | 上一轮只做**登记统计**：设备语义索引、五页渲染细节与全部交互机制、60 项断言的实际语义、4 张预览视觉语言、来源工作流与生成器校验规则 | 重写成 [设备语义](style-hpk-equipment-semantics.json)、[五页蓝图](style-hpk-page-blueprints.json)、[门禁语义](style-hpk-gate-semantics.json)、[视觉语言](style-hpk-visual-language.json)、[工作流](style-hpk-workflow.json)，并用 [覆盖矩阵](style-hpk-coverage.json) 把 80 份文件逐份绑定 |

**不虚报**：来源的 `.plot` 是设备工艺链（P&ID 式活流程图），不是趋势曲线；来源的
`metrics` 正弦微动是数字读数，不是采样缓存。把这两者说成「曲线图」会构成能力虚报。

---

## 1. 三条不可妥协的规则（来源原文口径，改版不得退化）

1. **IO 必须由状态派生，不能靠猜。** DI 用 `from:'<设备id>'` 绑定设备通断；DO 用
   `maps:'<设备id>' | '@alarm' | '@ready'` 绑定语义对象。**禁止**按数组下标对齐设备、
   **禁止**用信号名正则猜 ON/OFF。确需外部信号的 DI 写 `from:null, fixed:true`，界面标 `*`
   并注明「静态占位」——**宁可标明，不可假装**。
2. **报警必须是状态机。** 活动报警由设备故障派生（`trigger:{device,state}`），确认（ack）
   与恢复分离：确认只表示已知悉，故障消除才转历史；复位清故障与确认，**不清零产量、不自动启动**。
3. **命令有门禁，反馈不等于执行。** 手动命令要求「手动模式 + 自动循环停止」；参数写入要求停机；
   DO 强制要求「手动 + 停止」。按钮 `s0/s1` 只表示按下反馈，不得冒充设备已执行。

这三条是本次学习最值得迁移的部分：它们针对的正是「IO 与报警只是装饰」这个常见陷阱。

---

## 2. 报警画面（重点）

### 2.1 数据契约

`PROC.alarms[]` 每条为 `{code, object, message, action, trigger}`。

- `trigger:{device:'<id>', state:'fault'}` → 参与状态机；设备进入该状态即成为活动报警。
- `trigger:null` → **仅作报警字典，永不触发**。
- 同一设备可被多条报警引用；**未被任何报警引用的设备注入故障不产生报警，这是正确行为，别当缺陷修**。
- `trigger.device` 必须存在于 `devices[].id`；`trigger.state ∈ {run, stop, fault}`。
- `id` 是全局引用键：DI 的 `from`、DO 的 `maps`、报警的 `trigger` 都靠它关联。

### 2.2 状态机

```
活动报警 = alarms.filter(trigger 存在 && S.dev[trigger.device].state === trigger.state)
未确认数 = 活动报警.filter(!ack).length
报警计数 = 活动报警.length        // 同时驱动标题 badge.warn 与操作区报警按钮 <span>
DO @alarm = 活动报警.length > 0
```

| 事件 | 效果 |
|---|---|
| 设备进入故障 | 对应 trigger 条目进入活动列表，计数 +1，徽标变红 |
| 确认 ack | 只写 `S.ack[code]`；未确认数归零，**活动报警仍在、徽标仍在、对话框保持打开** |
| 设备离开故障 | 报警自动离开活动列表 |
| 复位（要求 `!running`） | 所有 `fault → stop`，清空 `S.ack`；**不清零产量、不自动启动** |

来源模板**没有持久化的历史报警表**：对话框只展示活动报警 + 静态报警字典，文案写
「故障消除后自动变为历史」。落到海为时，历史范围必须单独声明，不得把字典冒充历史记录。

### 2.3 界面结构

- 状态栏 44px；标题区右侧在活动报警 > 0 时出现红色徽标「报警 N」。
- 全局操作区：消息条 + 启动 + 停止 + 复位 + 报警（带计数），报警按钮**常显无门禁**。
- 报警对话框宽 440px：标题「报警与事件 · <code>-01」；头部「活动 N · 未确认 M」；
  列表每条含 code / message / object / action / 确认按钮（已确认显示禁用「已确认」）；
  说明行「确认只表示已知悉，不等于故障消除」；底部**报警字典**列全部条目（含纯字典项）；
  空态文字「当前无活动报警。」；列表最大高 230px。

### 2.4 海为落点（重写，不是照搬）

15 类采集类型里**没有「报警浏览 / 报警表」原生控件**：

| 模块 | 原生类型 | role | 约束 |
|---|---|---|---|
| 当前 / 历史范围切换 | `WinOpBtn` / `MutiSw` | `navigation` | 两个范围必须分别标注 |
| 报警表七列（时间/对象/描述/优先级/活动/确认/恢复） | `TxtBlock` | `static` | 表头与每行各自控件，不把整张表画进底图 PNG |
| 报警详情 / 状态灯 | `BitLamp` / `WordLamp` | `indicator` | 选中行与详情指向同一对象 |
| 确认动作 | `FunBtn` | `command` | `s0/s1` 同锚点；确认后只改「已确认」文字与确认灯，**故障灯保持** |
| 空态文字 | `TxtBlock` | `static` | 必须有明确空态，不留空白区 |
| 趋势 / 历史曲线 | **无** | `graphic` | `deferred + reason`，不得映射到 `MoveShape` / `RotateShape` 后计完成 |

报警色只用 `warning` / `fault` 两个语义槽并**同时**配文字或形状；不要拿橙黄当故障色。
时间必须写清时区与来源。变量绑定槽一律 `unbound`，不生成 PLC 地址、变量绑定或脚本。

`verify.cjs` 报警段（142–174 行）逐条验证：注入故障后出现徽标、计数为 1、未映射设备不增计数、
对话框打开、确认后未确认数归零但仍保留活动报警、复位后徽标消失且产量不变、复位后可启动。
实跑 `node scripts/verify.cjs assets/template.html` 为 **PASS 60 / FAIL 0**。

---

## 3. 曲线图 / 趋势画面（来源缺口 + 重写新增）

### 3.1 来源如实核查结果

- 80 份作者文件全量检索 `polyline / trend / chart / 曲线 / 趋势 / 历史曲线`：**命中 0**。
- 61 份设备 SVG 命中 0；无坐标轴、网格线、折线元素。
- 4 张 1024×600 实际渲染参考图逐张看图复核：总览是设备工艺链 + 2×2 指标 + 配方卡，
  参数是表格，IO 是三栏点位表，手动是 3×2 设备卡，**均无时序曲线**。
- `assets/template.html` 的 `.plot` 是 `plotSvg()`，viewBox `0 0 680 292`，6 台设备等距
  （间距 97）、基线 y=134、名称 y+58、状态 y+77；管路在两端设备都运行时才亮。这是**活的工艺链图**。
- 4 项 `metrics` 以 `count` / `drift` 模式在 250ms tick 驱动**数字读数**（`|value|×0.006` 正弦微动），
  没有采样缓存、没有时间轴、没有绘图。
- 五模块为 运行总览 / 手动界面 / 参数 / IO界面 / 系统维护，**没有趋势或报警独立页面**。
- 来源自身的报警配方把「趋势 / 历史曲线」列为可选 `graphic` 并标注**无原生落点、需 deferred + reason**；
  `boundaries.md` 的未做项同样没有趋势实现。

### 3.2 可迁移的方法论（九条）

状态派生不猜 · 宁可标明不可假装 · 报警状态机 · 门禁与反馈分离 · 14 槽位令牌取色 ·
四区矩形切换只换数组 · 色+文字双通道 · 值框按符号+最大位数+小数位预留 ·
参数范围与报警策略为设计推拟须核实。

### 3.3 海为趋势页配方（本技能新增适配）

- 画布 1024×600；四区沿用 `bottom` 布局矩形，坐标 `[x,y,w,h]` 换算成项目源 `rect=[l,t,r,b]`。
- 内容区：工具栏 36px + 左侧绘图卡（`1fr`）+ 右侧 300px 信息卡 + 底部 52px 图例/操作行。
- 绘图卡含曲线绘图区、时间轴、纵轴刻度、图例；信息卡含当前值、量程、采样周期、游标读数、
  报警线、事件标记列表。
- **绘图区本身 `deferred`**：15 类采集类型无原生趋势控件；只登记文字、位号、按钮与底图槽位，
  `requirements` 写 `status:"deferred" + reason`。禁止把静态曲线 PNG、`MoveShape` / `RotateShape`
  几何动画或指标数字漂移计为实现趋势图。
- 曲线数据模型：每条系列登记 id / 名称 / 单位 / 量程 / 采样周期 / 小数位 / 线型 / 语义槽；
  时间轴写清时区、来源、窗口与刻度；采样周期与刷新周期分开声明；
  **未取得真实历史数据时不得伪造采样点**，须标 `*` 与「需外部历史数据，静态占位」。
- 事件标记（故障 / 确认 / 恢复）按状态机派生，**确认 != 恢复**。
- 多系列必须「色 + 文字/线型」双通道；刻度与游标读数不得出现 `####` 或截断。
- 量程、采样周期、报警线标注为设计推拟，须由工艺与设备负责人核实。

---

## 4. 配色：6 主题 × 14 槽位

槽位：`bg / paper / soft / ink / muted / line / nav / accent / on / metal / metal2 / edge / material / flow`。
后五个**专供设备图取色**，换主题即改色，一套图服务多套配色。

| key | 名称 | 基调 | accent |
|---|---|---|---|
| `navy` | 深蓝青蓝 | 最深 | `#42bdd0` |
| `light` | 浅灰青绿 | 最浅 | `#218a78` |
| `graphite` | 石墨灰橙 | 深 | `#dfaa62` |
| `warm` | 暖灰琥珀 | 中 | `#97741d` |
| `blue` | 蓝白精密 | 浅 | `#216bb1` |
| `sage` | 灰绿洁净 | 浅 | `#427b53` |

**对比度实测（WCAG 2.1）**：主文字 `ink/bg` 六套全部 8.40–14.69，远超 AA；但四套浅色的
`muted/bg` 落在 4.22–4.47，`light` / `warm` 的 `on/accent` 仅 4.22 / 4.35，低于正文 AA 4.5。
来源给出压深到 ≥4.6 的 AA 替换值（阈值取 4.6 留复算余量）：
`light.muted #597167` / `light.accent #1f8372`；`warm.muted #6d6a59` / `warm.accent #916f1c`；
`blue.muted #596d85`；`sage.muted #5a7264`。

约束：一切颜色只能来自槽位；状态「色 + 文字」双通道；不要把「运行必绿 / 故障必红」当跨设备通用标准
（模板 `accent` 只表示「当前/可操作/运行」，故障用独立红 `#b3261e`）；值框不允许出现 `####`。

**海为适配**：这 14 个槽位是浏览器 CSS 变量，**不是**平台 44 色令牌表。落到项目源时
`components[].colors` 的键必须命中 `recolor` 白名单，并针对目标主题重算对比度；
故障红必须同时配文字或形状。

---

## 5. 版面几何

画布固定 1024×600，状态栏恒定 44px。四区用 `[x,y,w,h]` 绝对像素声明，切换布局只替换四个数组，
区域天然不重叠。

| 布局 | head | content | actions | nav | 内容高 |
|---|---|---|---|---|---|
| `bottom` 底部导航 | 16,44 · 992×54 | 16,98 · 992×362 | 16,472 · 992×52 | 0,536 · 1024×64 | 362 |
| `left` 左侧导航 | 136,44 · 872×54 | 136,98 · 872×426 | 136,536 · 872×52 | 0,44 · 120×556 | **426** |
| `top` 顶部导航 | 16,100 · 992×54 | 16,164 · 992×360 | 16,536 · 992×52 | 0,44 · 1024×56 | 360 |

组件最小尺寸：主命令 92×52；次按钮高 28；设备卡内按钮高 29（三等分）；参数值按钮高 26；
DO 强制按钮 58×24；IO 行高 24–26；LED 9×9；**触摸目标 ≥40×40**（10 寸屏硬门槛）。
IO 三栏在 992 宽减去两处 9px 间隙后每栏约 324px；超长名称用 `title` 悬浮提示 + 省略号，
不靠缩字号硬塞。自适应 `scale = min(innerWidth/1024, innerHeight/600, 1)`，上限钳到 1 不放大。

**海为适配**：1024×600 与项目源 canvas 完全一致；这些矩形只是几何参考，不是原生窗口控件。
换算 `r=x+w, b=y+h` 后必须由 `design_plan.py` 实算越界。

---

## 6. 设备资产（61 份 SVG）

43 套整机（`eq-01` … `eq-43`）+ 18 种可复用部件（`part01` … `part18`）。
全量统计：**1631 处 `var(--…)`**；60 份用了 CSS 变量，1 份（`eq-01.svg`）完全硬编码换主题无效；
分布为 ≥60 引用 10 份 / 20–59 引用 15 份 / 1–19 引用 35 份 / 0 引用 1 份。
主要引用 `edge`（轮廓）、`accent`、`ink`、`muted`、`line`、`soft`。

限制：填充渐变多为硬编码 `#hex`，换深色主题后设备本体仍是浅金属色 —— 这是正确的，设备是实物，
不该随界面明暗变。嵌入页面时**必须去掉 SVG 的 `style` 属性**才能继承页面变量；用 `<img>` 拿不到变量。

**海为适配**：这些是浏览器 SVG，不是海为原生控件，只作画风研究，**绝不注入 `svgdata` 载荷**。
需要设备图时走既有链路 `picture_query → picture_autoplace.py autoplace --apply → Shape + picture + is_part`，
`rect` 等于 PNG 像素尺寸，`is_part:true` 才能在「只复制控件」时保留。

---

## 7. 自检与边界

- 来源自检 `node scripts/verify.cjs <index.html>`（jsdom）：**PASS 60 / FAIL 0**；
  静态 `ok()` 调用点 54 处，经 `forEach` 展开与条件分支后实跑 60 项。分段计数见
  [断言清单](style-hpk-verify-checklist.json)。**jsdom 通过只代表逻辑与 DOM 结构正确，不代表排版正确**，
  排版必须真实浏览器截图确认。
- 交付必带四项声明：不连 PLC；位号不是 PLC 地址；参数范围/步长/报警策略/维护周期为设计推拟；
  软件启停不可替代安全回路、实体急停与能量隔离。
- 三条状态规则：自动停止 != 解除已有强制；确认报警 != 故障恢复；复位 != 清零产量、!= 自动启动。
- **未做项不记为通过**：10 寸实机触控、手套/强光、目标内核兼容、全页面×全配色×全布局视觉复核、
  现场网络与 PLC 联调、厂商工程软件导入。
- 本技能口径追加：网页画布是设计视图，不是海为渲染结果；变量槽 `unbound`；
  `native_acceptance: unverified`；设计检查通过 != 海为渲染通过；不得写成「已支持导入」。

---

## 8. 第二轮全量补齐（2026-11-12）

第一轮的 manifest / tokens / layouts / equipment / checklist 主要是**事实登记**，还不足以
直接指导一张海为画面怎么排。第二轮逐份精读剩余源内容，补齐六类能力：

| 资产 | 关键内容 | 海为口径 |
|---|---|---|
| [设备语义](style-hpk-equipment-semantics.json) | 61 份逐份语义、43 整机 × 6 部件（258 项）、9+8 个工艺族、43 个工艺编号反查 | 只翻译成 `picture_library` 检索意图；浏览器 SVG 绝不注入 `svgdata`，变量槽 `unbound` |
| [五页蓝图](style-hpk-page-blueprints.json) | 5 页逐页字段 / 控件 / 门禁 / 状态派生 / 空态 / `deferred` + 20 条全局机制 | 控件限定 15 类；门禁对齐 `C20`；无原生类型的数字键盘、模态框、toast、tick 全部 `deferred` |
| [门禁语义](style-hpk-gate-semantics.json) | 54 个 `ok()` 调用点逐条中文意图、分段、严重度 | 映射 `C01..C20`；`analogue` 只表示同方向检查，不等于海为已实现 |
| [视觉语言](style-hpk-visual-language.json) | 4 张预览逐张人工看图要点、字号阶梯、1px 描边 / 6px 圆角、状态双通道 | **如实结论：来源为扁平细描边，非伪 3D**；登记 ≥40×40 触摸门槛与 24–29px 紧凑行的冲突 |
| [工作流](style-hpk-workflow.json) | 6 条任务入口、7 步流程、生成器 10 条校验规则、五个断点、四项边界 | 落到 `design_plan.py → build_project.py → 人工粘贴`；不生成 PLC 地址或脚本 |
| [覆盖矩阵](style-hpk-coverage.json) | 80 份源文件 × 14 份知识资产，251 条具体事实 | 覆盖率必须 80/80，任一文件无目标或无事实即 fail-closed |

### 自动缺口发现

[缺口策略](style-hpk-gap-policy.md) 与 `scripts/scan_style_hpk_gaps.py` 让「还有没学的」
不再依赖人工点名：比对归档与覆盖矩阵；`--source` 时额外扫描真实源技能，
把 `unregistered_source_file` / `missing_source_file` / `source_changed` 自动列为待学习缺口
并退出码 1。已用临时源副本实证：新增 1 文件、篡改 1 文件均 fail-closed，恢复后自动转 pass。
两道闸门都已并入 `check_skill.py` 的汇总闸门与逐项展开。

## 9. 复核

```powershell
python scripts/verify_style_hpk.py                       # 归档 + 全库一致性逐项展开（751 项）
python scripts/verify_style_hpk.py --source "$env:USERPROFILE\.workbuddy\skills\hmi-process-kit"  # 832 项
python scripts/scan_style_hpk_gaps.py                   # 覆盖矩阵 + 缺口（490 项）
python scripts/scan_style_hpk_gaps.py --source "$env:USERPROFILE\.workbuddy\skills\hmi-process-kit"  # 491 项
python scripts/hpk_design_advisor.py                    # 执行层逐项复算（742 项）
python scripts/hpk_design_advisor.py --source 项目/project.json --json 项目/hpk-advice.json
python scripts/check_skill.py                           # 全量自检含本库四道闸门
```

`--source` 会对磁盘上真实的 80 份源文件重算 SHA256 并与清单逐项比对；源技能缺位时
默认只做归档与库内校验，不因外部路径变化误判失败。退出码 0 只表示**学习库、覆盖矩阵与证据
未漂移**，`native_acceptance: unverified`，不代表海为端接受按它生成的 `svgdata`。

### 执行层（不是又一份文档）

`hpk_design_advisor.py` 是本库的**消费端**：`guidance()` 输出完整设计简报，
`compact()` 供 `design_plan.py` 的每次审查报告作为 `hpk_guidance` 节，
`--source` 会把五页蓝图、报警契约、趋势 `deferred`、门禁与设备检索意图对齐到实际项目源。
顾问脚本与本库 17 份资产一起打进离线 `runtime/`，`check_skill.py` 的端到端闸门会在
**不依赖已安装技能目录**的前提下实跑它并断言 17/17 文件。
`references/design/` 下 6 份页面配方、设计系统、组件先行、设备图鉴、设计引导、
质量审查与交互契约都已补上针对性对照小节，不是只在总索引里挂一个链接。
