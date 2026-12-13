# 设计能力层：借鉴了什么、怎么落到海为

本目录是本技能的**设计能力层**。它回答的是「这张 1024×600 画面该有哪些内容、怎么分层、
控件该选哪一类、怎么检查」，而 `references/import-workflow.md` 回答的是「怎么把定好的内容编译成
`svgdata`」。两者用同一份 `haiwell-project/1.0` 项目源衔接，不另建第二套控件清单。

## 一、借鉴边界（先读）

| 项 | 做法 |
|---|---|
| 来源技能文件 | 保持零改动：不 import、不复制、不在运行时读取；`check_skill.py` 的 154 文件现行 SHA256 基线逐次比对（旧 144 基线保留作外部升级审计） |
| 设计知识 | **重写适配**后写入本技能 `references/design/` 与 `assets/design/`；字段、枚举、色值、坐标契约均按海为平台重做 |
| 字节级隔离证明 | `check_skill.py` 的 `design assets are rewritten, not copied` 闸门：新增设计文件的 SHA256 与来源技能 154 文件 SHA256 求交集，必须为空 |
| 运行时 | 设计资产与 `design_plan.py` 一起打进 `runtime/`，但编辑器服务不依赖来源技能；平台层仍完全独立 |
| 证据状态 | 全部 `status: proposed`；设计检查通过 ≠ 海为渲染通过，报告一律带 `native_acceptance: unverified` |

来源技能的机制层借用见 [借鉴架构](../borrowed-architecture.md)；本次新增的是**方法论层与设计素材层**，
不是把来源技能的控件工厂、页面模板或剪贴板实现搬过来。

## 二、九组能力及落点

| # | 能力 | 来源形态 | 本技能落点 | 必须替换的部分 |
|---|---|---|---|---|
| 1 | 行业 / 工艺 / 任务引导 | 七步引导 + 项目记录表 | [设计引导](design-intake.md)、[设计记录模板](../../assets/design/design-brief.template.md) | 引导结果写进 `context`，不是写进问卷文件；`equipment`/`tasks` 缺失直接拒绝构建 |
| 2 | 页面类型与内容配方 | 6 个配方 + 1024×600 槽位 | [页面配方](page-recipes/README.md)、`assets/design/page-recipes.json` | 推荐控件换成 15 类；`role` 换成 `ROLES`；无原生类型的模块标 `deferred` |
| 3 | 设计系统 | 3 主题 × 15 色槽 + 3 布局 + 8px 栅格 | [设计系统](design-system.md)、`assets/design/design-tokens.json`、`assets/design/layouts.json` | 色槽映射到 44 色令牌；`recolor` 键必须命中令牌表；字号受 10/12/16/20 实测值约束 |
| 4 | 组件先行与状态契约 | 背景只载底色、s0/s1、11 个状态词 | [组件先行](component-first.md)、`assets/design/control-semantics.json` | 交付方式换成「原生控件 / 拆件 Shape」；仪表、填充、报警浏览如实标缺项 |
| 5 | 设备母版与端口 | 流程关系图 → 母版 → 实例 | [设备图鉴](equipment-atlas.md)、`assets/design/equipment-masters.json` | 母版输出为透明 PNG + `Shape` + `is_part`，不是 SVG 图元库 |
| 6 | 交互预览契约 | 9 种 interaction kind | [交互契约](interaction-contract.md) | 7 种映射到 15 类原生控件；`gauge`/`bar` 无原生落点，`deferred` |
| 7 | 质量审查与覆盖 | 4 组质量检查 + 双向覆盖 | [质量审查](quality-review.md)、`scripts/design_plan.py` | 校验收敛到项目源与磁盘实际文件，退出码 0/3/1 与覆盖检查一致 |
| 8 | 增量制作与交付不变量 | 追加式批次、失败留证 | 沿用 `build_project.py` 的「输出目录必须不存在」+ `copies/<时间戳>/` | 不新增删除逻辑；同一根因连续两次未解决即停止自动改稿 |
| 9 | 原厂图库素材的检索与复用 | 内置位图库 / 矢量图库 / 用户图库索引 | [图片库文件](../picture-library.md)、`assets/platform/picture-library/`、`scripts/picture_library.py` | 图元只作研究；出图仍走 `Shape` + 透明 PNG + `is_part`；`md5file` 取字节 MD5 |

## 三、机读资产（六份）

| 文件 | schema | 内容 |
|---|---|---|
| `assets/design/design-tokens.json` | `haiwell-design-tokens/1.0` | 栅格 / 字号 / 对比度 / `recolor` 规则 + 3 套主题（15 语义槽 + 原厂色替换表 + frame + 对比度对） |
| `assets/design/layouts.json` | `haiwell-design-layouts/1.0` | 3 套布局，归一化 regions + 1024×600 绝对 slots + 导航项容量公式 |
| `assets/design/page-recipes.json` | `haiwell-design-recipes/1.0` | 6 个配方，模块 → `role` → 推荐原生类型 → 检查项 |
| `assets/design/control-semantics.json` | `haiwell-control-semantics/1.0` | 15 类控件逐一定义角色、交互 kind、状态、最小尺寸；9 种交互契约与 14 个组件家族 |
| `assets/design/equipment-masters.json` | `haiwell-equipment-masters/1.0` | 6 个设备母版，尺寸 / 端口锚点 / 图层拆分 / 切图检查 |
| `assets/design/design-brief.template.md` | — | 引导记录 → `context` / `pages` / `requirements` 的填写模板 |

坐标契约：资产里的 slots 是 `[x,y,w,h]`，项目源 `components[].rect` 是 `[l,t,r,b]`，
换算 `r=x+w, b=y+h`。**两处坐标不共用一套数值表**，落位后必须由 `design_plan.py` 实算越界。

## 四、怎么用（三条命令）

```powershell
# 1) 列配方模块与 requirements 骨架
python scripts/design_plan.py --suggest manual

# 2) 对实际项目源做设计审查（逐项展开，退出码 0 pass / 3 warn / 1 fail）
python scripts/design_plan.py --source 项目/project.json --out 项目/design-review.json

# 3) 覆盖检查 + 构建（原有链路不变）
python scripts/check_project_coverage.py --source 项目/project.json --pages 项目/build-r1/pages.json --out 项目/coverage-check.json
python scripts/build_project.py --source 项目/project.json --out 项目/build-r2 --port 18790 --allow-copy
```

`--theme` / `--layout` 可覆盖项目源 `context.design` 的选择；未指定时按配方默认值。
设计审查是**构建前的独立闸门**，不修改项目源，也不写剪贴板。

## 五、自检纳入情况

`check_skill.py` 新增四个汇总闸门，并在 `--with-import` 的逐项展开中把每份设计资产、
每套主题、每套布局、每个配方、每个设备母版、每类控件语义单独列一行：

- `design assets schema + counts`：6 份资产解析、3 主题 / 3 布局 / 6 配方 / 15 类语义 / 6 母版。
- `design token + layout invariants`：色值合法、`recolor` 键命中 44 色令牌白名单、禁改纯白纯黑、
  regions 不越界不重叠、端口锚点在母版尺寸内、对比度实算达标。
- `design review logic`：示例源 → pass；故意构造的越界 / 错类型 / 重叠热区 / 虚报 deferred 样本 → fail-closed。
- `design assets are rewritten, not copied`：与来源技能 154 文件 SHA256 交集为空。

## 六、外部画风参考库（补充层）

[ui-u3 风格库](../../assets/design/style-u3/README.md) 是用户提供的 1024×600 水处理 HMI 预览包
（143 文件 / 40 主题 / 6 模块 / 3 方案 / 720 状态 / 64 设备）经全量解析后提炼的**参考画风**，
与上面的 6 份机读资产是**补充关系，不是替换关系**：

| 项 | 既有设计资产 | ui-u3 风格库 |
|---|---|---|
| 定位 | 本技能的设计系统、配方、控件语义与审查闸门 | 现成画面的取色 / 取布局 / 取内容参考 |
| 主题 | 3 主题 × 15 语义槽（受 44 色令牌与 `recolor` 白名单约束） | 3 方案 × 16 语义令牌（浏览器 CSS 变量原值） |
| 布局 | 归一化 regions + 绝对 slots + 8px 栅格 | 三套实测像素矩形 `[x,y,w,h]` |
| 控件 | 15 类原生控件 + 拆件 `Shape` | 网页 DOM/CSS/SVG 组件，**需映射后才能落到项目源** |
| 证据 | `proposed`（设计审查闸门） | `reference_only`，`native_acceptance: unverified` |

三套方案可直接取用的差异：A 深蓝青蓝 / 底部六项导航 / 8 节点单排；
B 浅灰青绿 / 左侧 132px 导航 / 折返两排；C 石墨灰橙 / 顶部导航 / 指标卡置顶。
设备线稿统一 160×110 设计空间、金属三段渐变 + 半透明液位 + 1.6px 描边；
主线双层描边带箭头，支路 `--waste` 虚线。详见 [画风规范](../../assets/design/style-u3/style-u3.md)。

复核入口 `python scripts/verify_style_u3.py`：对磁盘上 143 份源文件重算 SHA256、
3×16 令牌、3×12 区域几何、64 符号、32 工艺、120 入口与 720 状态，逐项展开（当前 386 项）。
该脚本独立于生成过程，退出码 0 才表示风格库与源素材未漂移。
风格库通过验证 ≠ 海为端接受按它生成的 `svgdata`。

### 第二套参考画风：V210 RO 五页（浅色清蓝商务风）

[V210 RO 风格库](../../assets/design/style-v210-ro/README.md) 来自用户提供的
小型 RO 纯水系统五页交互评审包（75 文件 / 369 组件 / 8 伪 3D 设备母版），
全量解析后提炼，与 ui-u3 并列、**互不替换**：

| 项 | ui-u3 | V210 RO |
|---|---|---|
| 基调 | 深色仪表盘（A/C）或浅灰青绿（B） | 浅灰蓝底 `#EDF2F7` + 白卡 + 深蓝页眉/侧栏 |
| 强调色 | 三方案各一 | 单色 `#286DC3`，贯穿读数/按钮/液位/导航选中 |
| 导航 | A 底部 / B 左侧 132px / C 顶部 | 固定左侧 160px 深蓝竖栏，5 项 |
| 几何约定 | `[x,y,w,h]` | **`[l,t,r,b]`**；注意设备目录的实例仍用 `[x,y,w,h]` |
| 设备图 | 扁平线稿，160×110 | 伪 3D，5 段金属渐变 + 椭圆地影 + 3px 轮廓，8 个透明 SVG 母版 |
| 内容规模 | 40 主题 × 6 模块 × 3 方案 = 720 状态 | 5 页真实不同业务（总览/手动/参数/IO/维护） |
| 证据 | `reference_only` | `reference_only`，`native_acceptance: unverified` |

两套都遵守「状态颜色 + 文字双通道」，落到项目源时都要把颜色写进
`components[].colors`、设备按 `picture + is_part` 拆件、无原生类型的
趋势/仪表/报警浏览/数字键盘如实 `deferred`。

源包以 `../../style-v210-ro-source.zip` 逐字节归档保存：其中 12 个文本文件含另一
组态平台的字面名称，纯净度闸门禁止这类词汇出现在明文交付物里，故完整包用归档、
画风素材用明文 JSON/SVG，**没有改动任何源字节**。

复核入口 `python scripts/verify_style_v210_ro.py`：直接对技能内的 75 文件字节归档
重算 SHA256，并逐项展开 8 令牌、18 组状态色、22 项几何、369 组件、8 母版、
9 节点 / 7 连接、五页配方与随包检查记录（当前 2974 项）。
该脚本独立于生成过程；退出码 0 只表示风格库与源素材未漂移，
**不代表海为端接受按它生成的 `svgdata`**，也不代表粘贴 / 编译 / 运行已验证。

### 第三套：hmi-process-kit 学习库（报警画面 / 曲线图）

[HPK 学习库](../../assets/design/style-hpk/README.md) 来自用户级技能 `hmi-process-kit` 的
**全量学习**（80 份作者文件逐份 SHA256 登记；`scripts/node_modules/**` 1860 份第三方依赖明确排除）。
与 ui-u3、V210 RO 并列、互不替换，定位是**交互契约与内容配方**，不是又一套配色方案：

| 项 | ui-u3 / V210 RO | HPK 学习库 |
|---|---|---|
| 主贡献 | 取色、取布局、取设备外观 | 报警状态机、门禁矩阵、IO 语义派生、趋势页 `deferred` 口径、60 项冒烟断言 |
| 报警 | 画风参考 | **完整状态机契约**：活动报警由 `trigger` 派生，确认 != 恢复，复位不清产量不自动启动 |
| 趋势 / 曲线 | 如实 `deferred` | **来源无实现**，80 文件检索曲线关键词命中 0；本库按可迁移方法论重写新增趋势配方，标记 `adapted_not_in_source` |
| 证据 | `reference_only` + 源包归档 | `reference_only` + `assets/style-hpk-source.zip` 80 条目逐字节归档 |
| 验收 | `unverified` | `unverified`；设计检查通过 != 海为渲染通过 |

**必须如实说明的两点**：①来源的 `.plot` 是设备工艺链 SVG（`viewBox 680×292`），不是时序曲线；
②4 项指标的正弦微动只驱动数字读数，没有采样缓存。把这两者说成「曲线图」属于能力虚报。
因此 [趋势配方](../../assets/design/style-hpk/style-hpk-trend-recipe.json) 的证据等级是
`adapted_not_in_source`，绘图区在海为侧仍写 `deferred + reason`，禁止映射到
`MoveShape` / `RotateShape` 后计完成。

落到项目源的替换规则不变：控件换成 15 类原生类型，`role` 换成 `ROLES`，颜色键命中 44 色令牌
`recolor` 白名单，设备图走 `picture_query → autoplace → Shape + picture + is_part`，
浏览器 SVG/DOM 绝不注入 `svgdata`，变量槽 `unbound`。详见
[画风与交互规范](../../assets/design/style-hpk/style-hpk.md) 与
[报警契约](../../assets/design/style-hpk/style-hpk-alarm-contract.json)。

### 第二轮：把「只登记」的知识变成可用能力（2026-11-12）

第一轮把 80 份文件登记成清单，但设备语义、五页渲染细节、全局交互机制、断言语义、
4 张预览的视觉语言、来源工作流与生成器规则只是**统计**，尚未变成设计能力。第二轮逐份精读后补齐：

| 新增资产 | 从来源学到并重写的内容 |
|---|---|
| [设备语义图鉴](../../assets/design/style-hpk/style-hpk-equipment-semantics.json) | 61 份逐份语义、43 整机 × 6 部件（258 项）、9 类整机工艺族 + 8 类部件族、43 个工艺编号反查；翻译成 `picture_library` 检索意图，明确浏览器 SVG 不注入 `svgdata` |
| [五页蓝图](../../assets/design/style-hpk/style-hpk-page-blueprints.json) | 5 页逐页字段 / 15 类控件映射 / 门禁 / 状态派生 / 空态 / `deferred`，另加 20 条全局机制（命令门禁、两阶段写入、强制三态、缩放、URL 状态、全量重绘等） |
| [门禁语义](../../assets/design/style-hpk/style-hpk-gate-semantics.json) | `verify.cjs` 54 个断言调用点逐条中文意图，映射 `C01..C20` 或人工复核；`analogue` 不等于海为已实现 |
| [视觉语言](../../assets/design/style-hpk/style-hpk-visual-language.json) | 4 张 1024×600 预览逐张人工看图记录；**如实结论：来源为扁平细描边风，非伪 3D**；登记 ≥40×40 触摸门槛与 24–29px 紧凑行的冲突 |
| [工作流](../../assets/design/style-hpk/style-hpk-workflow.json) | 6 条任务入口映射、7 步流程、生成器 10 条校验规则、五个断点、四项边界与未做项 |
| [覆盖矩阵](../../assets/design/style-hpk/style-hpk-coverage.json) | 80 份作者文件逐份绑定 14 份知识资产、251 条具体事实，零抽样 |

### 自动缺口发现（不靠点名）

[缺口策略](../../assets/design/style-hpk/style-hpk-gap-policy.md) 与
`scripts/scan_style_hpk_gaps.py` 把「还有没学的」变成可自动判定的闸门：
不带 `--source` 比对技能内 80 条目归档；带 `--source` 时扫描真实源技能，
把**新增文件 / 删除文件 / 哈希漂移**自动列为待学习缺口并退出码 1。
库内还逐项校验每份文件至少有 1 个真实存在的知识目标、至少 1 条具体事实、
覆盖率恒为 80/80。已用注入实证：临时源副本新增 1 文件、篡改 1 文件均 fail-closed，
恢复后自动转 pass。两道闸门都已并入 `check_skill.py`。

复核入口 `python scripts/verify_style_hpk.py`：对 80 条归档逐条重算 SHA256、61 份 SVG
逐份 `var()` 计数与语义、6 主题 × 5 组对比度实算、54 个断言行号与语义、
五页蓝图 / 20 条机制 / 4 张预览 / 43 个工艺反查、17 份库文件与来源技能 154 文件零字节重复，
逐项展开（默认 **751 项**；`--source <路径>` 追加真实源技能 80 文件哈希复算，共 **832 项**）；
`python scripts/scan_style_hpk_gaps.py` 默认 490 项、带 `--source` 491 项。
脚本默认**不读取**源技能，保证本技能自包含。退出码 0 只表示学习库与证据未漂移，
`native_acceptance` 仍为 `unverified`。

### 执行层接入（2026-11-12 第三轮，知识不再只是附录）

上面两轮的学习成果原先只被「自证」脚本读取。第三轮新增
`scripts/hpk_design_advisor.py`，把 17 份资产编译成**可执行的设计顾问**：

| 入口 | 行为 |
|---|---|
| `python scripts/hpk_design_advisor.py` | 逐项展开复算 17 份资产（当前 742 项），任何漂移 fail-closed |
| `--source 项目/project.json` | 对**实际项目源**做 `project_alignment`：页数 / 控件 / 需求 / `deferred` / `picture_query` / 未知控件类型 |
| `--page <蓝图 id>` | 只打印某一页的字段、控件、门禁、派生、空态、`deferred` |
| `--json 报告.json` | 输出完整 `guidance`（五页蓝图 + 报警契约 + 趋势配方 + 54 条门禁 + 设备语义 + 视觉语言 + 工作流 + 7 条 `requirements` 建议） |

**已接进主链路**，不是孤立脚本：① `design_plan.py` 的每次审查报告新增 `hpk_guidance` 摘要，
`--suggest` 输出新增 `hpk_reference`；② `create_launcher.py` 把顾问脚本与 17 份资产一起打进离线
`runtime/`，端到端闸门会在**不依赖已安装技能目录**的前提下实跑顾问并断言 17/17 文件；
③ `check_skill.py` 新增两道汇总闸门（顾问 742/742、审查集成）。顾问只读、不改变 C01..C20 判定，
`native_acceptance: unverified`。

## 图片库素材层（2026-11-10 新增，属于平台层）

上面九组回答「怎么设计」，这一层回答「画面里的设备图、图标从哪来」。来源是**原厂软件文件**
而不是来源技能：`Scada.Develop.Symbol.dll` 内嵌 4694 张 PNG、3 份 `.sym` 共 126 个矢量符号、
`GraphCache` 3 份库文件、80 份官方窗口导出、`ImageCache` 5195 张缓存，全部逐份解析成
7 份机读索引 + 1 个 `scripts/picture_library.py`（scan / verify / lookup / export / vector）。

它与设计能力层的分工：**设计层**决定某页需要什么模块、角色与槽位，**图库层**提供可复用的真实
PNG 并证明字节自洽；接入方式仍是既有的 `Shape` + `picture` + `is_part`，不新增控件类型、
不改 `deferred` 判定。完整字段字典、四条已知例外与验收边界见 [图片库文件](../picture-library.md)。
