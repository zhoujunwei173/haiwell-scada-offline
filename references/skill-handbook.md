
# 海为画面导入 · Haiwell Cloud Scada Designer

独立技能：把一份画面项目源，经本地网页编辑器，导出成海为私有剪贴板格式 `svgdata`，供用户在 Haiwell Cloud Scada Designer 画布粘贴。

## 定位与硬边界（先读）

1. **与 `hmi-ui-design` 保持文件级隔离**。借鉴分两层：**机制层**（项目源、同源构建、一键 CMD、loopback 编辑器、按名称注册剪贴板格式、写后回读、覆盖检查、验收分层）与**设计方法论层**（行业/工艺/任务引导、六类页面配方、设计系统、组件先行、设备母版、交互契约、质量审查）；两者都以**重写适配**方式落在本技能内，平台层（15 类原生控件、`svgdata`、44 色令牌）全部重写。**不 import、不复制、不在运行时读取、不修改来源技能的任何文件**；`check_skill.py` 内置来源技能 **154 文件** SHA256 现行基线比对（零改动；旧 144 文件基线保留在 `legacy` 字段，用于审计宿主对来源技能 V2.11 test6 的外部升级），并新增「设计文件与来源文件零字节重复」比对。设计能力入口见 [设计能力层](./design/design-capability.md)。
2. **零降级**：保留 15 类采集控件（TxtBlock / FunBtn / WinOpBtn / Shape / BitLamp / BitSw / WordLamp / WordSw / MutiSw / NumShowIput / TxtShowIput / DataShowIput / MoveShape / RotateShape / HWBoard4）**外加由工程库真实实例派生的报警表** `HWAlarmTableControlNew`（第 16 类，2026-11-21 起）。载荷由 22 份真实模板按**字符串级改写**生成，不做 XML 重序列化、不把动态控件压成图片或静态文字。
3. **`native_acceptance: unverified` 是硬约束**。海为是否接受新生成的 `svgdata`、粘贴 / 显示 / 保存 / 重开 / 编译 / 下载 / 运行，全部**未实测**。所有报告、网页、文档不得写成「已支持导入」。
4. 不写 `.hwdev` 工程，不生成 PLC 地址、变量绑定或脚本，不替代安全回路。变量绑定槽一律留空（`unbound`）。
5. 网页画布是**设计视图**，不是海为渲染结果。

## 快速开始

```powershell
# 0) 先定内容：按引导填设计记录，列配方模块与 requirements 骨架
python scripts/design_plan.py --suggest overview
#    assets/design/design-brief.template.md  ->  项目/design-brief.md

# 1) 复制示例项目源到工作目录并按需修改
#    assets/project-source.example.json  ->  项目/project.json

# 1.5) 【默认必做】生成画面时自动调用原厂图库，不需要人工给 MD5
#     项目源里凡需要厂图的组件写 picture_query: "提升泵" / "阀门" / "指示灯" ...
python scripts/picture_autoplace.py lookup --query 提升泵 --limit 5
python scripts/picture_autoplace.py autoplace --source 项目/project.json --asset-root 项目/assets/picture-library --out 项目/picture-plan.json --apply
#    -> 真实 PNG 落到 asset-root；产出 project.json.with-pictures.json（不覆盖原源）
#    -> picture-plan.json 逐条记录 md5 / 名称 / 证据等级 / 置信度；无证据则拒绝放图

# 2) 设计审查（对写回后的实际项目源逐项展开；退出码 0 pass / 3 warn / 1 fail）
#    报告默认带 hpk_guidance：五页蓝图 / 报警契约 / 趋势 deferred / 54 条门禁 / 设备检索意图
python scripts/design_plan.py --source 项目/project.json.with-pictures.json --out 项目/design-review.json

# 2.5) 把 HPK 全量学习库对齐到本项目，产出可执行设计简报（推荐）
python scripts/hpk_design_advisor.py --source 项目/project.json.with-pictures.json --json 项目/hpk-advice.json

# 2.6) 【线稿 / 草稿档必跑】拓扑确认阶段：先过线稿基线再审查（见「线稿 / 草稿版基线」章）
python scripts/verify_wireframe.py --project 项目 --level draft

# 3) 同源构建（务必在技能目录之外输出；--asset-root 必须指向 1.5 的目录）
python scripts/build_project.py --source 项目/project.json.with-pictures.json --out 项目/build-r1 --port 18790 --allow-copy --asset-root 项目/assets/picture-library

# 4) 双击 项目/build-r1/open-editor.cmd
#    浏览器打开 127.0.0.1:18790；点选控件改文字/位置/配色/变量名 -> 应用修改
#    -> 「检查结构」或三档复制之一 -> 到海为画布 Ctrl+V（粘完先 Esc 取消全选）
#       整页（底图+控件） / 只控件（不含底图） / 只底图
#    单个控件：画布控件 hover 右上角「复制」角标，或清单每行右侧「复制」

# 5) 覆盖检查（独立入口，退出码 0 完整 / 3 部分 / 1 失败）
python scripts/check_project_coverage.py --source 项目/project.json --pages 项目/build-r1/pages.json --out 项目/coverage-check.json
```

`--allow-copy` 才启用真实剪贴板写入；省略时仅预览与结构检查。输出目录必须不存在，且不能位于已安装的技能目录内（保留历史批次）。

## 项目源 `haiwell-project/1.0`

| 字段 | 说明 |
|---|---|
| `schema` / `revision` | 固定 `haiwell-project/1.0`；修订号变更会生成新的模型版本 |
| `canvas` | 必须 `{"width":1024,"height":600}`（37 份实测载荷恒定；硬件分辨率 A7: 1024×600 / A10: 1280×800 / A15: 1920×1080，均不写进载荷；完整型号表见 `assets/platform/profile.json`） |
| `context` | 行业、设备用途、操作任务、假设。缺失 `equipment` / `tasks` 时拒绝构建 |
| `pages` | 1–6 页，每页 `id` / `name` / `components` |
| `components[]` | `id`（唯一 ASCII）、`type`（15 类采集类型之一，或 `HWAlarmTableControlNew`，见 [控件类型](./control-types.md)）、`template`（`seqNNNNNN:控件ID` 或 `auto`）、`rect:[l,t,r,b]`、可选 `text` / `colors` / `image_face`（**按钮 / 输入框 / 位显示 / 位设定必填**，自包含图片符号；两态类型要写 `states` 数组）/ `hw_backcolor`（两态背景，与 `image_face`、`frame` 互斥）/ `frame`；`TxtBlock` 另可写 `font_size` / `text_color` / `align` / `bold`；报警表另可写 `table_style` / `columns`（**不能写 `text`**） |
| `requirements[]` | **独立登记**的预期内容，含 `id` / `page_id` / `role` / `component_ids`；能力未实现时写 `status:"deferred"` + `reason`，不得虚报 |

`type` 决定原生身份，`template` 决定用哪一份真实控件模板。构建时自动按属性名启发式登记 `unbound_variable_keys`（仅作待绑定提示，需人工确认）。

### 文字控件（TxtBlock）：别把字画进底图

底图只该承载**画不出控件的东西**（图框、管路、设备轮廓、槽位虚线、卡片底色）。标题、页签、
表格行、位号、槽位标签这些文字一律用 `TxtBlock`，这样用户能单独复制、单独改字/字号/字色/对齐——
把文字烧进 PNG，用户拿到的就是"一张图"，改一个字要重画底图。

`_apply_text()` 同时写四处，缺一处就会「画面对了、属性面板还是旧字」：

| 位置 | 形态 | 说明 |
|---|---|---|
| `<g sign="text">` 内的 `<textBlock>` | 每个控件 1 处 | 真正绘制的文字；同时写 `font-size` / `text-color` / `text-anchor` / `font-weight` / `sh` |
| `Txt="…"` 标签属性 | 1 处 | 编辑器标签栏读数 |
| `SymbolStateTextConfig` | `single`/`zh_0`/`en_0` × 2 容器 | 属性面板与多语言；`t`/`s`/`sh`/`c`/`fs` 一起写 |
| `ListSymbolText[].ContentConfig` | 每语种 1 处 | 多语言字典 |

三个必踩的坑（`verify_text_payload.py` 与 `check_skill.py` 都会兜住）：

1. **注释里的假 textBlock**：TxtBlock 模板前两个 `<textBlock>` 在 `<!-- -->` 内，按"第一个"改会改到注释。
2. **`<g sign="text">` 里有嵌套 `<g>`**：用非贪婪 `.*?</g>` 会切到子节点闭合标签，整份载荷变成非法 XML。
3. **两套转义**：`symCache` 属性内要 `&amp;`/`&lt;`，`<symdata>` 文本节点要另一套；文字里出现 `&`（如 `P&ID`）就会暴露。

`TxtBlock` 模板外层是 `matrix(2.58,…)`：把它收敛成 `matrix(1,0,0,1,x,y)`，让 `<textBlock>` 的
`width`/`height` 直接承载像素尺寸（与 `Shape` 底图已验证的手法同一条）。

### 几何改写只碰根 `<g>`，并且要按槽位缩放

**踩过的坑（2026-11-08，代价是用户连续 5 轮反馈"只有一个底图"）**：旧逻辑用
`if 'transform="matrix(' in fragment` 决定改 matrix 还是改 translate。但 `BitLamp`、`BitSw`、
`MutiSw`、`Shape` 这四类模板里**同时**有一个子元素的 `matrix` 和根 `<g>` 的 `translate`，
所以它们全部走 matrix 分支 → 改错对象 → 根节点仍停在采集坐标。一页 5 个灯因此全部叠在
画布 (399,103) 一处，槽位框里空无一物，看起来"只有底图"。

现在的做法（`control_factory.place_root`）：

1. 定位片段里**第一个 `<g>`**（模板片段不含 `<svg>` 根，那个根由 `compose` 拼），只替换它的 `transform`；
2. 缩放分母用**符号声明的框**，不是绘制包围盒 —— 见下节；
3. `TxtBlock` **不缩放**（`scale_to_rect=False`），它的 `<textBlock width height>` 已经在承载像素尺寸。

### 缩放分母必须是 `<textBlock width height>`，不是绘制包围盒

这是同一个槽位上的第二次踩坑（2026-11-08，用户原话"你只是在这几个底图上贴了一个图片"）。

每枚控件模板都带一行 `<textBlock width="100" height="100">`，**那才是海为眼里的原生尺寸**；
绘制内容（`BitLamp` 的球是 205×205、`BitSw` 是 120×125 且从 (20,40) 起笔）会被编辑器先归一化
进这个 100×100，然后再乘根矩阵的缩放。所以：

```
上报尺寸 = 声明框 × k          上报原点 = matrix 的 (ox, oy)
```

用绘制包围盒当分母（`k = 100/205 = 0.4878`）得到的是 `100 × 0.4878 = 48.8` px 的对象，
不是 `205 × 0.4878 = 100` px。实机量到的是 `宽:49 高:49`（槽位 100×100），
灯看起来就像"往卡片中间贴了一个绿色小球图"。

正确做法：槽位 100×100 → `k = 1.0` → 写 `matrix(1,0,0,1,x,y)`，**不做任何缩放**。
槽位不等于 100×100 时才 `k = min(rect_w/canon_w, rect_h/canon_h)`。

同理，**不要减包围盒原点**。海为把内容归一化进声明框，模板自带的偏移（`BitSw` 的 20,40）
已经被吃掉；再减一次会把控件整体推出槽位。原点一律写 `rect` 左上角。

回归闸门 `tools/verify_placement.py`（交付项目里）按海为口径断言，两个口径都要过：

```
python tools/verify_placement.py <build>            # 从 pages.json 重新组合
python tools/verify_placement.py --payload <build>  # 校验已落盘的剪贴板载荷
```

第二轮实算：293 个控件全部 `k=1`、落位与尺寸全对；拿 r19 的旧载荷跑会指名报
`reported 48.8x48.8 vs rect 100x100 (declared 100x100, k=0.4878)`。

## 目录

| 路径 | 内容 |
|---|---|
| `scripts/` | 同源构建、项目源编译、覆盖检查、设计审查与配方建议、`svgdata` 编解码、模板改造工厂、会话 / 启动器 / 启动服务、全量自检 |
| `assets/editor-kit/` | loopback 服务、剪贴板桥、会话身份、模型校验、网页编辑器 |
| `assets/platform/` | 平台档案、15 类控件映射、44 色令牌、符号族、资产索引 |
| `assets/platform/picture-library/` | 原厂图片库 8 份全量索引：4694 内置 PNG / 126 矢量符号 / 5214 缓存 / 80 官方窗口样本 / 435 条可证明语义 |
| `assets/platform/system-symbol-library/` | 官方系统图元库 7 份全量索引：14 分类组 421 声明 / 434 面板图元 / 126 磁盘符号 / 72 条形状路径 / 481 个唯一 ID |
| `assets/design/` | 设计令牌 / 5 主题（含深钢 `metal-steel` 与银钢 `metal-light`）、3 布局、6 配方、15 类控件语义、6 设备母版、设计记录模板 |
| `assets/design/style-u3/` | ui-u3 参考画风库：3 方案 × 16 令牌、三套像素布局、六模块配方、64 设备符号、40 主题清单、143 文件 SHA256 清单、**120 入口 + 720 模块状态全量视觉复核**（含支路页签口径差异与 A/C 报警详情缺陷） |
| `assets/style-u3-source/` | ui-u3 预览包 143 文件只读副本（浏览器 HTML/CSS/JS，离线模拟），供复核与取素材 |
| `assets/design/style-v210-ro/` | V210 RO 五页参考画风库：8 主题令牌 + 18 组状态色、公共框架与五页几何（`rect=[l,t,r,b]`）、369 组件全量、8 伪 3D 设备母版、75 文件 SHA256 清单 |
| `assets/style-v210-ro-source.zip` | V210 源包 75 文件逐字节归档；12 个文本文件含另一平台字面名称，按纯净度闸门以归档而非明文保存，源字节未改动 |
| `assets/design/style-renji/` | 人机大师 PAM 加药参考画风库：实测色值（品牌蓝#0D98F4/数值深蓝#1564BD/信号绿#51FF00）、顶部状态栏+底部页签框架、七类页面排布、控件样式、三色语义与图标字体风险、到项目源映射与禁用模板 |
| `assets/style-renji-source/screens/` | 人机大师风格库 10 张真实画布截图（9 页 + 汇总）明文副本，放在 design 目录之外以避开 UTF-8 逐项文本校验；源清单含逐张 SHA256 |
| `assets/design/style-savior/` | Savior 控件中心全量控件参考库：245 控件 / 17 版本 / 10 类（导航14·按钮47·开关旋钮42·输入67·指示灯26·仪表14·图表8·报警5·弹窗8·组合14）、款式枚举、视觉令牌（与 renji 同源）、伪 3D 造型语言、到项目源映射与禁用模板 |
| `assets/savior-kit-source/screens/` | Savior 控件中心 13 张来源截图（首页 + 10 类 + 成套整页）明文副本，放在 design 目录之外以避开 UTF-8 逐项文本校验；源清单含逐张 SHA256 |
| `assets/design/style-manual-clearblue/` | **clear-blue 手动操作画面固定样式库（2026-11-17 学进技能）**：17 色令牌 / 9 个面 / 18 个字号槽 / 导航与头部与卡片与底栏的两套变体（`rect` 全部落位）/ 控件映射 / 10 条铁律 / 历史色值块；`scripts/verify_style_manual.py` 15 项复算 + 对真实项目源逐控件合规 |
| `assets/style-manual-clearblue-source/screens/` | 两张认可效果图明文副本（1024×600 定稿渲染 + 1060×700 第二张效果图），放在 design 目录之外以避开 UTF-8 逐项文本校验；清单含逐张 SHA256、13 个采样点与 2 个区域主体色 |
| `assets/design/style-hpk/` | hmi-process-kit 学习库（17 份）：报警状态机契约、趋势/曲线配方（来源无实现，重写新增）、6 主题 × 14 槽位、3 布局、5 模块、61 份 SVG 统计与**语义图鉴**、60 项冒烟断言清单与**逐条门禁语义**、**五页蓝图 + 20 条全局机制**、**4 张预览视觉语言**、**来源工作流**、**80 文件覆盖矩阵**与自动缺口策略。完整清单见 [HPK 学习库入口](../assets/design/style-hpk/README.md) 与本文「HPK 全量学习成果」章 |
| `assets/design/pfd-routing/` | **工艺流程图布管规则库（2026-11-23 学进技能）**：15 条机检规则（端口 / 端点 / 穿设备 / 压标签 / 泳道 / 线宽 / 碎段 / 套管 / 加药点 / 悬空口 / 取压点 / 读数落位 / 读数块不穿管）、几何令牌（线宽·色·套管·接管·读数偏移·阈值）、**17 路由正例**（从 A10-G 交付项目逐点导出）；`scripts/verify_pfd_routing.py` 33 项复算 + 15 反例 |
| `assets/design/wireframe/` | **线稿 / 草稿版基线（2026-12-01 学进技能）**：14 条机检判据（底图尺寸 / 冷灰蓝墨色域 / 墨量上限 / 件图一一对应 / 文字与控件预算 / 读数块字数上限 / 图层顺序 / 纵向占位 / requirements 覆盖 / 未取证控件）+ 两档预算（`wireframe` 40 文字 80 控件 / `draft` 18 文字 48 控件）+ 6 条人工看稿项 + 5 条现场教训；`scripts/verify_wireframe.py` 15 项复算（1 正例 + 14 反例） |
| `scripts/hpk_design_advisor.py` | 学习成果的**执行层**：把 17 份资产编译成设计简报，对齐实际项目源；已接入 `design_plan.py` 报告、`runtime/` 打包与自检闸门 |
| `assets/style-hpk-source.zip` | hmi-process-kit 源技能 80 份作者文件逐字节只读归档（`scripts/node_modules/**` 1860 份第三方依赖排除），供离线复核，运行时不读取 |
| `references/design/` | 设计能力索引、引导、设计系统、组件先行、设备图鉴、交互契约、质量审查、6 份页面配方 |
| `assets/templates/` | 22 份 SHA256 去重的真实 `svgdata` 模板 + 索引（21 份采集 + 1 份工程库派生的报警表）；`board-shape/` 是能显示图片的底图控件真实样本 |
| `assets/captures/` | 37 份原始载荷，作为回归证据 |
| `assets/symbols` / `assets/pictures` | 65 符号文件 / 25 PNG |
| `references/` | 格式、控件、工作流、借鉴架构、验收状态、**报警页定式**、**三箱加药已验收基准**、**线稿 / 草稿版基线**、现场教训台账 |
| `examples/` | 可复现示例说明 |

## 设计能力层（方法论，重写适配）

回答「这张画面该有哪些内容、怎么分层、选哪类控件、怎么检查」，与下面的编译链路共用同一份项目源：

| 能力 | 落点 |
|---|---|
| 行业 → 设备工艺 → 操作任务 → 画布约束 → 复用计划 → 代表页 → 全套页面 | [设计引导](./design/design-intake.md)、[设计记录模板](../assets/design/design-brief.template.md) |
| 六类页面配方（总览 / 手动 / 参数 / 报警 / IO / 维护） | [配方索引](./design/page-recipes/README.md)、`assets/design/page-recipes.json` |
| 设计系统：5 主题 × 15 语义槽、3 布局、8px 栅格、字号、对比度 | [设计系统](./design/design-system.md)、`assets/design/design-tokens.json`、`layouts.json` |
| 组件先行：底图只载底色、s0/s1、11 状态词、拆件 `is_part` | [组件先行](./design/component-first.md)、`assets/design/control-semantics.json` |
| 设备关系图 → 6 个母版 → 按端口拼装实例 | [设备图鉴](./design/equipment-atlas.md)、`assets/design/equipment-masters.json` |
| 9 种交互契约（7 种有原生落点，仪表 / 填充如实 `deferred`） | [交互契约](./design/interaction-contract.md) |
| 20 项设计审查 + 增量制作与停止条件 | [质量审查](./design/quality-review.md)、`scripts/design_plan.py` |
| 参考画风（补充，不替换既有设计系统） | [ui-u3 风格库](../assets/design/style-u3/README.md)、[ui-u3 画风规范](../assets/design/style-u3/style-u3.md)、[ui-u3 全量视觉复核](../assets/design/style-u3/style-u3-visual-audit.json)、[ui-u3 设备图元库](../assets/design/style-u3/equipment-symbols/e01.svg)、[ui-u3 逐节点坐标](../assets/design/style-u3/style-u3-coords.json)、[V210 RO 风格库](../assets/design/style-v210-ro/README.md)、[V210 RO 画风规范](../assets/design/style-v210-ro/style-v210-ro.md)、[人机大师 PAM 风格库](../assets/design/style-renji/README.md)、[人机大师画风规范](../assets/design/style-renji/style-renji.md)、[Savior 控件库](../assets/design/style-savior/README.md)、[Savior 控件规范](../assets/design/style-savior/style-savior.md) |
| HPK 全量学习（报警 / 曲线 / 设备语义 / 五页蓝图 / 门禁语义 / 视觉语言 / 工作流） | [HPK 学习库](../assets/design/style-hpk/README.md)、[画风与交互规范](../assets/design/style-hpk/style-hpk.md)、17 份资产逐份清单见本文专章、[报警契约](../assets/design/style-hpk/style-hpk-alarm-contract.json)、[趋势配方](../assets/design/style-hpk/style-hpk-trend-recipe.json)、[覆盖矩阵](../assets/design/style-hpk/style-hpk-coverage.json)、`scripts/verify_style_hpk.py` |
| **把学习成果变成可执行设计建议**（第三轮新增） | `scripts/hpk_design_advisor.py`：`--source 项目/project.json` 对齐实际项目、`--page <id>` 打印单页蓝图、742 项逐项复算；已接进 `design_plan.py` 报告与离线 `runtime/` |
| 源技能有更新、想确认「还有没学的」 | [自动缺口策略](../assets/design/style-hpk/style-hpk-gap-policy.md)、`python scripts/scan_style_hpk_gaps.py --source <源技能路径>`；新增 / 变更文件自动列为待学习项并让自检失败 |
| 原厂图库素材（自动选型 / 检索 / 导出 / 复核） | [图片库文件](./picture-library.md)、[自动选型契约](./picture-autoplace.md)、`scripts/picture_autoplace.py`、`scripts/picture_library.py` |
| 官方系统图元库（分类树 / 三语名称 / 几何 / 配色锚点 / 控件族） | [系统图元库](./system-symbol-library.md)、`scripts/system_symbol_library.py` |
| **手动操作画面固定样式（默认按它出，不要凭记忆重建）** | [clear-blue 样式库](../assets/design/style-manual-clearblue/README.md)、[画风规范](../assets/design/style-manual-clearblue/style-manual-clearblue.md)、[令牌](../assets/design/style-manual-clearblue/manual-clearblue-tokens.json)、[落位](../assets/design/style-manual-clearblue/manual-clearblue-layouts.json)、`scripts/verify_style_manual.py` |
| **工艺流程页怎么布管、读数怎么贴设备（P&ID 强制）** | [布管规则库](../assets/design/pfd-routing/README.md)、[规则本体](../assets/design/pfd-routing/pfd-routing-rules.json)、[17 路由正例](../assets/design/pfd-routing/example-ufnf-routes.json)、`scripts/verify_pfd_routing.py` |
| 零散操作按钮（PNG → 位设定 BitSw → 剪贴板，双状态、6 色 3 观感） | [按钮生成](./button-generation.md)、`assets/buttons/` |

**按钮另有独立链路**：不写项目源，直接出 PNG、改母版字节、进剪贴板（`BitSw` +
`masters/bitsw-x5` + 六处 md5 同步），适合「只补 1–5 个操作按钮、要反复改文案」。
规则与出图规范见 [按钮生成](./button-generation.md)，
渲染器在 `assets/buttons/btnart.py`（三种观感 machined / glass / flat，六色，双状态）。
判据：整页画面走主链路；零散按钮走这条，别为了三个按钮去建一整套项目源。

`design_plan.py` 是**构建前的独立闸门**：不修改项目源、不写剪贴板，对磁盘实际项目源逐项重算，
报告固定带 `native_acceptance: unverified`。设计资产与脚本随 `runtime/` 一起打包，离线项目可复核。
**仪表 / 百分比填充 / 报警浏览 / 趋势在已取证的模板里没有原生控件**（DLL 里有声明，
但还没有真实实例、没有模板、没有属性口径），必须写 `deferred + reason`，
不得映射到 `MoveShape` / `RotateShape` 后计为完成。设计检查通过 ≠ 海为渲染通过。
报警表是这条规则的第一个例外：已有真实实例、模板与属性口径，见
[报警页定式](./alarm-page-recipe.md)。

## HPK 全量学习成果（17 份，生成画面时应用）

来源技能 `hmi-process-kit` 的 **80 份作者文件全量学习**（`scripts/node_modules/**` 的 1860 份
第三方 npm 依赖明确排除，非技能知识），按 `haiwell-project/1.0` 口径**重写适配**；
与 `style-u3/`、`style-v210-ro/` 三套参考库并列，互不替换既有 6 份机读资产。
证据等级 `reference_only`；蓝图 / 工作流 `adapted_from_source`；趋势 `adapted_not_in_source`。

### 17 份资产逐份清单

| 文件（`assets/design/style-hpk/`） | 学到的内容 / 何时用 |
|---|---|
| `style-hpk.md` | 画风与交互规范全文：三条硬规则、报警状态机、曲线图来源缺口、配色 / 几何 / 设备 / 边界 |
| `README.md` | 库入口、边界、覆盖证据、逐份目录、用法与复核命令 |
| `style-hpk-alarm-contract.json` ★ | 报警完整契约：数据契约、`trigger` 派生状态机、确认≠恢复、复位不清产量、四道门禁、海为落点、7 条内容检查 |
| `style-hpk-trend-recipe.json` ★ | 曲线图 / 趋势：来源缺口逐条举证、9 条可迁移原则、趋势页配方、`deferred` 登记与 4 条禁止虚报 |
| `style-hpk-modules.json` | 五模块字段、全局操作区、权限矩阵、PROC 数据契约、四项必须声明的边界、五个断点 |
| `style-hpk-tokens.json` | 6 主题 × 14 槽位、AA 替换值、对比度实测、44 色令牌适配约束 |
| `style-hpk-layouts.json` | 3 布局四区矩形、`[x,y,w,h] → rect` 换算、最小尺寸、IO 三栏分配、缩放规则 |
| `style-hpk-equipment.json` | 61 份 SVG 逐份哈希 / `var()` 计数（合计 1631）/ 分组统计 |
| `style-hpk-equipment-semantics.json` ★ | 61 份逐份语义、43 整机 × 6 部件（258 项）、16 工艺组、43 个工艺编号反查 → `picture_query` 检索意图 |
| `style-hpk-page-blueprints.json` ★ | 五页逐页字段 / 15 类控件 / 门禁 / 状态派生 / 空态 / `deferred` + **20 条全局机制** |
| `style-hpk-gate-semantics.json` ★ | `verify.cjs` 54 个断言调用点逐条中文意图、`C01..C20` 映射、严重度（27/26/1）与 3 条使用口径 |
| `style-hpk-verify-checklist.json` | 54 个静态断言调用点分段登记；实跑 60 项 / FAIL 0 |
| `style-hpk-visual-language.json` ★ | 4 张 1024×600 预览逐张人工看图要点、字号 / 描边 / 圆角层级、画风结论、触摸目标冲突 |
| `style-hpk-workflow.json` ★ | 6 条任务入口映射、7 步流程、生成器 10 条校验规则、四项边界与未做项 |
| `style-hpk-coverage.json` ★ | 80 文件 × 14 份知识资产覆盖矩阵、251 条具体事实，自动缺口判定依据 |
| `style-hpk-source-manifest.json` | 80 份源文件 SHA256 + 字节数 + 排除说明 |
| `style-hpk-gap-policy.md` ★ | 自动缺口发现策略与补学流程 |

### 三条必须如实说明的结论

1. **报警画面：来源完整实现，已全量提炼。** 活动报警由 `trigger` 派生，确认与恢复分离，
   复位不清产量 / 不自动启动；60 项冒烟断言实跑 PASS 60 / FAIL 0。
2. **曲线图：来源没有实现。** 80 份文件检索曲线 / 趋势关键词命中 0，4 张渲染预览无时序曲线，
   `.plot` 是工艺链 SVG，指标正弦微动只驱动数字读数。本库趋势页按可迁移方法论**重写新增**，
   绘图区在海为侧照旧 `deferred + reason`。
3. **来源画风是扁平细描边，不是伪 3D。** 1px 线、6px 圆角、纯色卡片、无渐变无投影；
   仅工艺链设备图形有轻微金属体积感。要伪 3D 设备须走原厂 PNG 图库，
   不得把浏览器 CSS 效果说成原生立体控件。

### 执行层：知识不是只读附录

前两轮成果只被「自证」脚本读取，不能影响任何一张生成的画面。第三轮补齐执行链：

| 落点 | 接入方式 |
|---|---|
| `scripts/hpk_design_advisor.py` | 统一加载 17 份资产 → `guidance()` 完整简报 / `compact()` 报告摘要；逐项复算 **742 项**，漂移 fail-closed |
| `scripts/design_plan.py` | **每次**审查报告新增 `hpk_guidance`（含对实际项目源的 `project_alignment`）；`--suggest` 输出新增 `hpk_reference` |
| `scripts/create_launcher.py` | 顾问脚本 + 17 份资产随 `runtime/` 打包；端到端闸门在不依赖已安装技能目录时实跑并断言 17/17 |
| `scripts/check_skill.py` | 新增「顾问 742/742」「审查集成」「作者文档相对链接」闸门，逐项展开 |
| `references/design/` | 6 份页面配方 + 设计系统 / 组件先行 / 设备图鉴 / 设计引导 / 质量审查 / 交互契约各补**针对性**对照小节 |

```powershell
python scripts/hpk_design_advisor.py                              # 742 项逐项展开
python scripts/hpk_design_advisor.py --page overview              # 单页完整蓝图
python scripts/hpk_design_advisor.py --source 项目/project.json --json 项目/hpk-advice.json
python scripts/scan_style_hpk_gaps.py --source <源技能路径>        # 源技能更新自动列出待学项
```

顾问**只读**、不改变 C01..C20 判定、不修改项目源、不注入 `svgdata`、运行时不读取源技能。
本库缺失时审查报告明确写 `hpk_guidance.status = unavailable`，由自检 fail-closed 捕获。
`native_acceptance: unverified`。

## 原厂图片库：全量索引，不复制字节

`scripts/picture_library.py` 对**本机软件文件**逐份解析并生成 7 份索引：
`Scada.Develop.Symbol.dll` 内嵌 4694 张 PNG、3 份 `.sym` 共 126 个矢量符号、
`GraphCache` 3 份库文件、80 份 `SystemWindow/*.hwExport`、`ImageCache` 4843 张顶层缓存 +
371 张符号预览。`verify` 逐条重算 10263 项；`lookup` / `export` 按 MD5、尺寸、透明度、
主色检索并把真实 PNG 导出到项目 `--asset-root`，供 `Shape` + `picture` + `is_part` 使用。

两条硬规则：**`md5file` 取实际 PNG 字节的 MD5**（不是 `PicPath` 的文件名）；
矢量 `.sym` 图元只作研究，不冒充原生控件。四条已知例外（键名漂移、IEND 后尾随字节、
残片、`SymbolCache` 命名）与验收分层见 [图片库文件](./picture-library.md)。
图片字节不复制进技能、不修改源文件；换机器或软件升级后用 `scan` 重建索引。

### 语义索引：四层证据，不臆造设备名

`scripts/picture_autoplace.py` 从 DLL 实际字节重建第 8 份索引 `semantic-index.json`：

| 级别 | 条数 | 证据 | 可否自动放置 |
|---|---|---|---|
| A `named` | 435 | .NET 多语言名称记录在 PNG **之前**（前 16 张与 15 类原生控件名逐一对齐验证），如「位显示 / Bit lamp」「水泵 / Water pump 10」「阀门 / Valve12」 | 是 |
| B `context` | 177 | 图片被 80 份官方 `SystemWindow/*.hwExport` 引用；窗口名是**使用语境**而非物体名 | 是（中等置信度） |
| C `terms` | 430 | DLL 内嵌矢量符号词表，只把中英文词归一到类别，**不指认任何 PNG** | 否 |
| D `visual` | 4259 | 无名图片只有尺寸 / 形态 / 主色 / 透明度 | 否，仅列候选 |

同一 MD5 对应多个名称的 12 条标 `ambiguous` 并降级。`autoplace` 只放置 A/B 级且非歧义的图片；
`verify` 对 447 项逐条重算（名称归属、偏移、MD5、歧义标记），篡改名称 / 删除条目 / 改 DLL 哈希均 fail-closed。

## 系统图元库：图元定义层（与图片库互补）

`scripts/system_symbol_library.py` 对软件界面「图元库 / 图库管理器」的**四类载体**全量解析（不抽样）：
`Scada.Develop.Symbol.dll` 内嵌 14 个 `<symbols>` 分类组（421 条声明 / 420 个唯一 ID）、
同 DLL 内 434 条 `SymbolViewerGroup` 序列化面板图元（带 `sym-type`，
前 16 条即 15 类原生控件 + 配方操作按钮）、磁盘 3 份 `.sym` 共 126 枚符号、
`Resources/shape.xml` 5 组 72 条 `<path>` 几何。去重后 **481 个唯一图元 ID**，
逐枚登记三语名称、全部属性名、元素计数、配色锚点、变量 / 事件 / 脚本声明与几何命令统计。

三条硬规则：① 这是**图元定义索引**，不是 21 份真实 `svgdata` 模板，
绝不注入生成的剪贴板载荷；② 原始 XML 字节不复制进技能，`export` 按偏移从真实安装文件切出并附 SHA256 回执；
③ 不据此生成变量绑定、PLC 地址或脚本。`verify` 对真实软件文件逐项重算 **1602 项**，
含 6 类已知例外（注释假匹配、属性顺序、重复 ID、嵌套子图元、1 条不合法 XML、缺失 `test.sym`）。
详见 [系统图元库](./system-symbol-library.md)。生成画面的默认链路**不变**，
仍走 `picture_query` → `autoplace --apply`；本层只作选型、命名与控件族参考。`native_acceptance: unverified`。

## 生成画面时的默认行为（必须执行）

后续任何「生成 HMI 画面 / 画设备图 / 做预览图」的任务，只要涉及本技能，按以下顺序执行，不得跳过：

1. 在项目源里为每处需要厂图的组件写 `picture_query`（中文或英文设备词），**不要写死 MD5、不要用占位图、不要凭空绘制**。
2. 跑 `picture_autoplace.py autoplace --apply`，由技能自动检索、选型、导出真实 PNG，并写回 `*.with-pictures.json`（不覆盖原源）。
3. 复核 `picture-plan.json` 的 `evidence` / `confidence`；`unplaced > 0` 时看 `unplaced_slots`，表示图库无可证明命中，必须如实保留 `deferred + reason`，**不得挑一张无名图片冒充该设备**。
4. 用写回后的源跑设计审查与 `build_project.py --asset-root`；审查报告**自带 `hpk_guidance`**；编辑器复制时 `adapt_board()` 写入 `md5file` / `PicFileName` / `ListPictureMd5` 与 `SourcePicture`（已逐字节验证）。
5. 跑 `python scripts/hpk_design_advisor.py --source <写回后的源> --json 项目/hpk-advice.json`，把 **HPK 全量学习成果对齐本项目**：五页蓝图、报警状态机、趋势 `deferred`、54 条门禁、设备语义检索意图与 7 条 `requirements` 建议；`--page <id>` 可只取单页。源技能若有更新，跑 `python scripts/scan_style_hpk_gaps.py --source <源技能路径>`，新增 / 删除 / 变更文件会自动列为待学项，不需要人工点名。
6. 换机器或软件升级后先跑 `build` 重建语义索引，再跑 `verify` 复核。
7. **手动操作画面必须过样式库闸门**：`python scripts/verify_style_manual.py --source <写回后的源>`。
   默认只查 id 含 `manual` 的页；失败项逐条按 [画风规范](../assets/design/style-manual-clearblue/style-manual-clearblue.md) §12 改。
   复核 2026-11-17 第一版定稿（`build-r7`）时加 `--allow-legacy` 放行历史浅差色值。
8. **构建后必须过载荷审计**：`python scripts/payload_audit.py --source 项目/project.json`，退出码 0
   （文字 0 溢出 0 重叠、没有用上带残层的模板）才允许交付；`warn` 须人工确认并写进交付说明。
   这条对应审查里的 **C25 / C26**，判据见[两条现场铁律](#两条现场铁律字号是-pt图形层要干净2026-11-19-学进技能)。
   只跑浏览器预览不算验过：预览按 CSS px 画字、按我们的 rect 画框，`fs` 单位错和模板残层都看不见。

详见 [自动选型契约](./picture-autoplace.md)。

## 借鉴清单（机制层，10 项）

1. 一份项目源驱动预览、覆盖报告与原生导出，避免先写 HTML 再手抄一份控件清单。
2. 需求单独声明 + 覆盖检查：缺对象 / 错类型 / 孤立组件 / 漂移分别报错，不能只列已生成对象凑完整。
3. 可迁移一键启动器：`open-editor.cmd` → `open-editor.ps1` → 探测 Python 3.9+ → 相对路径启动，不写死用户名或技能路径。
4. 会话身份 SHA256 + 端口独占（`SO_EXCLUSIVEADDRUSE`）；已有服务必须 `/api/identity` 完全匹配才复用，否则换端口且不误开页面。
5. 本地安全：仅绑 `127.0.0.1`，校验 Host / Origin / 随机令牌 / 模型修订 / 请求字段白名单 / 请求体上限，CSP 与 `no-store`。
6. 网页点选、局部编辑（补丁）、撤销式还原、页签切换；`--allow-copy` 才开放复制。
7. **单控件粒度复制**：画布控件 hover 角标与清单行按钮都只发 `selection: [id]`，载荷里只有这一个控件（不含底图），粘贴后落回原绝对坐标，可单独绑变量、单独拖动。
8. **变量命名意图**：属性面板可填变量名 + 类型（bit/num/str），写进模型、复制报告 `report.variables` 与 `copies/<时间戳>/variables.md`；**载荷绑定槽位仍留空**，海为端照样点选。等拿到"手工绑过变量的真实控件"样本后，才考虑写 `StVar`/`WrtVar`/`SymbolVariableUsing`。
9. 剪贴板按**名称**注册（格式 ID 每次会话会变），写前核对序号，写后全字节回读 + SHA256 + 尾部零断言，`copies/` 批次留痕。
10. 验收分层：编解码回环 / 结构检查 / 剪贴板回读 / 浏览器检查 / 原厂验收各自独立记录，不互相替代。

替换点见 [借鉴架构](./borrowed-architecture.md)。

## 底图（图片）必须用 Shape，不能用 HWBoard4

`HWBoard4` 的 `<image localid="HWBoard4Change" name="HWPicture">` 没有 `md5file` / `href`，
海为只认这两个属性，所以它永远画内置占位（灰底 + 两座山 + 红点）。2026-11-08 四变体实测
（HWPicture=md5 / 文件名 / 带 base64 的 ListPictureMd5 / data URI）全部失败。

能出图的写法是 `Shape` + `<image md5file="<32hex>" href="…\ImageCache\<同名>">`，配合三处登记：
`SymbolStateMd5Config`、`ListPictureMd5[]`（含 `SourcePicture`=base64 PNG）、
`ListSymbolLibrary[].SymbolId` + `SymbolGroupLibrary`。组件模型里仍只写 `picture` 一个字段，
`control_factory.compose(model, asset_root=…)` 会自动走 `adapt_board()` 生成。

排查同类问题的通用手段：`tools/read_clip.py` 反向读取剪贴板里的真实控件，
让宿主软件自己产出一份正确样本，再比对差异 —— 比穷举属性值快得多。

## 设备与管路：`picture` + `is_part`（拆件，别只做成一张底图）

底图只该画**画不出来的东西**：图框、面板、卡片底色、槽位虚线。溶药箱、泵、阀、管路
这类图形如果烧进底图 PNG，现场就点不到、拖不动、换不了 —— 用户的一句"你只是贴了个图"
往往指的就是这个。做法是把每件设备/每段管路单独渲染成一张**透明 PNG**，各自装一个 `Shape` 控件：

```python
{"id": "ov_dev_t101", "type": "Shape", "rect": [81,159,158,292],
 "text": "", "picture": "parts/dev_t101.png", "is_part": True}
```

三个约定：

1. **`picture` 是路径**（相对 `--asset-root`），底图与部件走**同一个** `adapt_board()`，
   不新增控件类型，前端渲染路径也不分叉；
2. **`is_part: true`** 表示"这是设备图形，不是底图"。`compose(include_board=False)`
   （即"只复制控件"）**只丢底图那一个 `Shape`**，所有部件照旧保留；
   没有这个标记就会把整张 P&ID 一起丢掉；
3. **`rect` 必须等于 PNG 的像素尺寸**。切图时在全透明画布上用**页面绝对坐标**只画这一件，
   再裁到 alpha 包围盒 —— rect 直接取同一个包围盒，不另建坐标表，就不会"图裁歪了"。

切图工具不入技能（每个项目的图元不一样），参考实现见交付项目的 `tools/make_parts.py`：
`--check` 逐件核对 PNG md5 / RGBA / rect==尺寸 / 非全透明 / 不越出画布。
回归闸门在 `check_skill.py` 的 `device parts survive controls-only`：一个底图 + 一个部件，
断言"只复制控件"后底图消失、部件留下、`<image>` 宽高与 matrix 原点等于 rect。

## 图形源铁律：任何原生控件都必须 `image_face`（否则运行后丢图）

这是最重要的一条，先于任何配色。21 份采集里每个控件都是 **svg 型符号**：

```json
"SymbolGroupLibrary": { "SymbolType": "svg", "GroupConfig": {"0": "btn214_0", "1": "btn214_1"} }
"ListSymbolLibrary": [{ "SymbolType": "svg", "SymbolXml": "<symbol hwsymbolId=\"HWButton14\" …>" }]
```

粘贴时海为把 svg 图元画出来，**设计态看着完全正常**；运行时它拿 `hwsymbolId` 去符号库加载
那个内置符号，加载不到就**没有图形**——现场原话是"导入进去没问题，但是运行了……图源丢了"。

自包含的 image 型符号没有这个问题，它把图形本身带在载荷里：

```json
"image_face": { "fill": "#2E68AA", "border": "#1D4E86", "radius": 6, "shade": 0.16 }
```

`control_factory` 用 PIL 按这组参数渲染一张 PNG，再由 `image_symbol.convert()` 把符号改成
image 型：`<image md5file=… href=…>` 成为唯一图形，`ListSymbolLibrary` 的
`SymbolXml`/`HwSymbolContent` 置空。哈希链路是一条（已用真实软件的剪贴板导出验证）：

```
md5(PNG 字节) == PicMd5 == <image md5file> == SymbolStateMd5Config["0"]
```

PNG 同时写进 `~/Documents/Haiwell Scada/Caches/ImageCache/<md5>`——运行态按 `href` 读这个文件，
文件名就是内容哈希（目录里 6777 个文件抽样 24/25 成立）。**只新增、不覆盖**：同名不同内容直接报错。

例外：`Shape`（整页底图）与 `TxtBlock`（空 `<g sign="svg" />` 占位）**保留 `sign="svg"` 层**。
底图是一态整页图、现场单独粘贴，从未反馈过丢图；文本控件那层本来就是空的。改这两类没有收益，
只会引入回归——验收时看到 `sign="svg"` 先确认是不是它们。

**注意区分两种 `sign="svg"`**：验证时别把"没改干净"和"本来就该这样"看反了。

| 形态 | 用在哪 | 是否正常 |
|---|---|---|
| `<g sign="svg"><image …/></g>`（单图） | 按钮 / 输入框 / 数值框 / 位设定 | ✅ 正确，这就是它们的形态 |
| `<g sign="img" state-count="N">`（每态一层） | **只有**位显示 `BitLamp` | ✅ 正确 |
| `<g sign="svg">` 里没图，还是 `<rect>` | 任何 image_face 控件 | ❌ 漏改，运行态丢图 |

2026-11-12 把第三行的修法（位显示的每态 `sign="img"`）套到了第一行所有控件上，设计态无差异、
运行态整屏错乱，用户原话"你只能改指示灯，现在界面运行后都乱了"。**证据只覆盖位显示，改动就只覆盖位显示。**

### 一态：矩形面（按钮 / 输入框）

适用 `FunBtn` / `WinOpBtn` / `DataShowIput` / `NumShowIput` / `TxtShowIput`，闸门 **C23** 强制。
可选键：`fill` / `border` / `radius` / `shade` / `density` / `border_width` / `no_store`。

### 两态：位显示 / 位设定

`BitLamp`（内置 `HWLight8`）和 `BitSw`（内置 `HWNewSwitch2`）是**同一个病**：图形也是符号库引用，
运行后一样丢。区别只在于它们要切两个状态，所以给 `states`——下标就是状态号：

```json
"image_face": {
  "shape": "lamp",            // face（默认）| lamp（扁平发光圆）| switch（胶囊轨道+拨柄）
  "border_width": 1,
  "scale": 0.70,              // 灯体直径 / 槽位短边；余下边距留给光晕
  "design_state": 1,          // 画布上先落哪一态；灯默认落"亮"
  "states": [
    { "fill": "#2A3630", "border": "#3A4A42", "glow": 0.0 },        // 状态 0：灭，不发光
    { "fill": "#2E9E5B", "border": "#66C68C", "glow": 0.70 }        // 状态 1：亮，泛光
  ]
}
```

`switch` 每态另可写 `knob`（拨柄色）与 `arc`（行程 0=左/1=右，缺省按状态号给）。

**灯的观感是「扁平发光」，不是立体球**：灯体是纯色实心圆（不画渐变、不点高光），亮度全部
由外圈光晕表达，`glow` 控制强度、`scale` 控制灯体大小。两条硬约束：

- 光晕必须在图片内部衰减到 0（逐环降 alpha 到短边 0.94 处）。用"大圆 + 高斯模糊"会溢出边界，
  被裁后出现**方形硬边**。
- 编辑器端用 `radial-gradient(circle closest-side, …)`，不要用 `box-shadow` 的像素半径——
  槽位尺寸未知，固定 px 不会随缩放变化。
状态数量 2..8，闸门 **C24** 强制：位显/位设定没有 `image_face` 或 `states` 不足两个都 fail。

两态的载荷结构与原生 svg 型**逐字段对应**，只是把"符号库条目"换成"我们自己的图"：

| 字段 | 原生 svg 型（2 态） | 我们的 image 型（2 态） |
|---|---|---|
| `SymbolGroupLibrary.SymbolType` | `svg` | `image` |
| `SymbolGroupLibrary.StateCount` | `2` | `2` |
| `GroupConfig` | `{"0":"lamp013_0","1":"lamp013_1"}` | `{"0":"<guid0>","1":"<guid1>"}` |
| `ListSymbolLibrary[]` | 2 条，每条带 `SymbolXml`/`hwsymbolId` | 2 条，`SymbolXml`/`HwSymbolContent` 为 `null` |
| `SymbolStateMd5Config` | `{"0":md5,"1":md5}` | 同（各等于该态 PNG 的 md5） |
| `ListPictureMd5[]` | 通常缺（要现成缓存文件） | 2 条，各带 base64 `SourcePicture` |

> **作用域（2026-11-12 现场教训，硬约束）**：下面这套"每态一个 `sign="img"` 层"**只用于位显示
> `BitLamp`**。按钮、数值框、输入框、位设定等一律保持模板原有的 `<g sign="svg">` 包裹 + 单张
> `<image>`（`_replace_face` 路径，`layered=False`）。把它推广到全部 `image_face` 控件时，
> 设计态看着没差、运行态整屏错乱——用户原话"你只能改指示灯，现在界面运行后都乱了"。
> 证据只对位显示有效，就只改位显示。

绘制层**每态一层**，层名是 `sign="img"`（不是 `sign="svg"`），非当前态挂 `visibility="hidden"`：

```html
<g sign="state">
  <g sign="img" state-count="0" visibility="hidden"><image …/></g>
  <g sign="img" state-count="1">                 <image …/></g>
  <g sign="text"><textBlock …/></g>
</g>
```

这一条是从现场剪贴板样本抄的（用户手工搭的、运行正常的位显示），三条都不能省：

- **层名 `sign="img"`**：运行时按层名认图形；写成 `sign="svg"` 时设计态照画、运行态不认，
  就是"导入没问题、运行后显示异常"。
- **两态都在，非当前态 `visibility="hidden"`**：运行态靠切 visibility 换态，不会用
  `SymbolStateMd5Config` 重绘。只放一态等于另一态永远出不来。
- **`<image>` 尺寸 = `<textBlock>` 尺寸 = 符号声明尺寸**：编辑器按声明尺寸画控件外框。三者不一致
  就会出现"图形大小对、矩形框大一圈"（2026-11-12 反馈）。

`design_state` 只决定哪一层不带 `hidden`（画布上先显示哪一态）。

文字不进图片。`<textBlock>` 仍是自闭合/带占位符的原生节点，由 `_apply_text` 写入内容、字号、
颜色与 `vertical-align="milldle"`，所以标签照旧可改。

### 流程（新增控件类型时照这个顺序做，不许跳步）

1. **判形态**：模板 `symCache`→`SymbolGroupLibrary.SymbolType` 是 `svg` 就**必然**要在运行时
   解析内置符号，一律改 image 型；只有 `Shape` / `TxtBlock` 这类纯图元可以留原样。
2. **定态数**：`Symbol.StateCount` / `GroupConfig` 有几条就几态。>1 态必须给 `states`。
3. **选形状**：矩形→`face`；圆灯→`lamp`（扁平发光，配 `scale`/`glow`）；开关→`switch`。
4. **加闸门**：`design_plan.py` 里补一条 `C2x`，把"还引用内置符号"变成 fail，并在
   `check_skill.py` 的 `DESIGN_BAD_CASES` 加反例（删 `image_face` / 删 `states` 各一条）。
5. **同步三处预览**：`assets/editor-kit/app.js`（浏览器设计视图）、`assets/editor-kit/model_validation.py`
   （字段白名单：`shape` / `states` / `design_state` / `glow` / `scale` 少一个就报错）、交付项目的
   `render_preview.py`。预览与载荷用**同一份参数**，否则"预览好看、粘贴不对"。
6. **重建并逐项验**：`hwsymbolId` 必须为 0；每个 `<image md5file>` 都要能在 ImageCache 找到
   同名文件且内容 md5 相符；**位显示**的图形层必须是每态一个 `sign="img"`（除当前态外都带
   `visibility="hidden"`），且 `<image>` 与 `<textBlock>` 的 width/height 必须相等；其余控件
   必须仍是 `<g sign="svg"><image …/></g>` 形态——两类混了就是运行态错乱。
   直接查 `compose()` 出来的 svg，不要只看 `_payload_*.html`——后者是给浏览器看的替换版
   （`textBlock` 被换成 `<text>`），结构与真实载荷不同。
7. **存档现场结论**：本条结论写进 SKILL.md 与 `references/control-types.md`，并在记忆文件记一笔。
8. **声明边界**：`native_acceptance: unverified` 不许摘——网页预览 ≠ 海为运行态。


## 外观：`colors` 换色、`hw_backcolor` 定背景、`frame` 加边框

模板自带的颜色是**出厂高饱和色**（导航绿 `#77C34F`、功能键橙 `#DB9019`、数值框淡蓝
`#C7E1F0`、数据显示框墨绿 `#5E8579`）。底图做得再干净，控件还是出厂色就会破功。

**`colors`** 是逐字节替换模板里的十六进制色值：`{"#77C34F": "#16305A"}`。
它按字面量全局替换，所以只要映射表里**有那个原色**，`symCache` 里的 `HWBackColor`
会一起被改，设计态与运行态同色。预览层 `app.js` 套同一份映射。

**`hw_backcolor`** 给矩形类符号显式声明两态背景：

```json
"hw_backcolor": { "0": "#E7EDF5", "1": "#BED0E4" }
```

`0` 是静止面，`1` 是按下/输入面。`apply_hw_backcolor()` 把两态色同时写进
`<g sign="svg">` 的第一个 `<rect fill>` 与 `symdata` 的
`SymbolGroupDisplayConfig[*].HWBackColor`——这两层是同一个字面量，只改一层就会出现
"编辑器里是卡片色、运行后跳回墨绿"（2026-11-12 现场）。输入框（`DataShowIput` /
`NumShowIput` / `TxtShowIput`）**必须**声明它，闸门 C22 会拦下没声明的。

**`frame`** 给矩形类符号加可见边框：

```json
"frame": {"color": "#B4C7DC", "width": 1, "radius": 7, "inner": "#FFFFFF"}
```

实现方式是**在 `sign="svg"` 段里嵌第二个 `rect`**——外层填边框色、内层填面色、四周内缩
`width`，圆角减 `width`。不是描边，原因很硬：

| 属性 | 技能内 48 个图形元素里的取值 |
|---|---|
| `stroke` | `none` × 48，**没有一处例外** |
| `stroke-width` | **一次都没出现过** |

海为这套渲染器从来没用描边表达过边框（按钮＝实心块，灯球＝实心 `circle`/`path`）。
写 `stroke` 语法合法，但没有任何已装机样本能证明它会被画出来。两层 `fill` 走的是
模板自己验证过的路，而且是几何、不是背景色，**跟着符号一起被拖动/复制/缩放**。

四条配套约定：

1. **`hw_backcolor` 与 `frame` 互斥**。运行态按 `HWBackColor` 重绘整块面，`frame`
   的边框会被盖掉——2026-11-12 已由现场证实，所以两者并存等于许诺一个跑起来就消失的
   边框。`model_validation.py` 与 `adapt()` 都直接拒绝这种组合。
2. **输入框不要靠边框辨认**。没有 `stroke` 可用，静止态底色要比卡面深一档，
   输入态往 `accent` 偏 16–22%；预览层（`app.js` / `render_preview.py`）只画状态 0
   且**不描边**，否则又是"预览有边、运行没边"。
3. **底图别再画同一个框**。控件自带白底+边框时，底图槽位只留投影，否则两线叠成双线。
   本项目 `make_bg.py` 的 `kind="field"` 就是这个用途。
4. **校验 fail-closed**（`model_validation.py`）：`frame` 只收
   `color/width/radius/inner`，`width ∈ (0, 12]`，不许挂在 `picture` 控件上；
   `hw_backcolor` 必须恰好两态、等宽十六进制、两态不同。`check_skill.py` 的
   `framed value boxes carry a border` 断言两个 `rect` 的填充/内缩/圆角，
   `design review logic` 用两条反例（缺声明 / 用 frame 代替）验证 C22。

`BitLamp` / `BitSw` 没有 `HWBackColor`（符号里没有矩形面），只换 `colors`，也不套 `frame`。

## 手动操作画面固定样式：clear-blue（强制，2026-11-17 学进技能）

用户对「超滤 + 反渗透纯水系统」手动页连续四轮改版后定稿，并明确要求
「以后手动界面都生成这个样式的」。样式已从两张效果图拆成机读资产，**不再凭记忆重建**：

| 落点 | 内容 |
|---|---|
| [样式库索引](../assets/design/style-manual-clearblue/README.md) | 两个变体、文件清单、命令、判据、与历史预设包的关系 |
| [画风规范](../assets/design/style-manual-clearblue/style-manual-clearblue.md) | 骨架 / 配色 / 字号 / 按钮分级 / 导航构造 / 卡片解剖 / 底栏 / 铁律 / 坑 / 边界 |
| `manual-clearblue-tokens.json` | 17 色令牌、9 个面、18 个字号槽、开关与灯、导航两变体、控件映射、历史色值块 |
| `manual-clearblue-layouts.json` | 两变体全部 `rect`（区域 / 头部元素 / 导航条目 / 卡片网格 / 底栏按钮），与项目源同口径 |
| `scripts/verify_style_manual.py` | 15 项复算（13 个坏样本 fail-closed）+ `--source` 逐控件合规 |

两个变体共用同一套按钮面与控件映射，只换头部、导航形态、卡片密度与底栏：

| | A `a-approved-r7` | B `b-screenshot-20261117` |
|---|---|---|
| 头部 | 64px 深色条 + 活动报警行 + 白底标题区 | 44px 深色条（图标徽章 + 品牌 + 竖线编号 + 时钟） |
| 导航 | `[0,64,160,600]`，条目 144×98，步距 100，圆角 8 | `[0,44,120,600]`，条目 120×110，步距 110，无圆角 |
| 卡片 | 2×3，266×148，起点 (184,216) | 2×3，282×169，起点 (137,151) |
| 底栏 | 两行状态 + 5 个等宽按钮（48 高） | 状态卡 360×50 + 5 个图标按钮（50 高） |

**按钮只有这 7 套面**（`primary #16305A▶` / `stop #FBEDEA■` / `neutral #EAF1F7` /
`accent #216BB1▶` / `mode_on #237F4B` / `ghost #FFFFFF` / `disabled #F2F6FA`），
`shade` 生成那块上浅下深的渐变，灯片与预览必须同参数。停止**绝不铺大红块**。

**导航必须是「一个控件装下图标和文字」**：

```text
WinOpBtn [0,156,120,266]  + role=navigation
  image_face.shape="nav"  icon=1  on_fill=#364F70 off_fill=#203C60 on_bar=#216BB1
  text="手动界面"  text_box=[0, 0.52, 1, 0.48]   # 归一化 [x,y,w,h]，把字压到下半部
```

用 `TxtBlock` 做导航 = 点不动（用户原话「没有点击跳转控件」）；图标留在底图 = 两层皮。
每页 5 项都要在 `design_simulation.interactions` 登记 `kind=navigation` + `target_page`；报警不进导航。

```text
python scripts/verify_style_manual.py                     # 样式库自检：15 项，含 13 个坏样本
python scripts/verify_style_manual.py --source 项目/project.json.with-pictures.json
python scripts/verify_style_manual.py --source ... --allow-legacy   # 复核 build-r7 老交付
```

实测：样式库 **15/15**；`uf-ro-hmi` 的 r7 手动页 **312/312**（`--allow-legacy`），
不放行历史色值时 289/312 —— 差的 23 条全是浅差色值（`#F5F9FE` / `#E6EFFA` / `#243B4E` 等），
说明新旧配色确实是两套，**新画面不许照抄旧色值**。

两条落地约束：卡内三按钮截图只有 36px 高，低于 C07 的 48×48，落地统一抬到 48（卡片 169→181），
`layouts` 的 `deviations` 已登记且校验器会拒绝"整改后仍不达标"的方案；
`native_acceptance: unverified` 照旧，样式通过 ≠ 海为端渲染通过。

## 报警记录画面固定配方：一个原生「报警表-新」控件（强制，2026-11-21 学进技能）

报警页只能这样做，**不再逐格摆控件**。用户连续两次否掉拼格子方案，原话：

> 这不是原生控件啊，这是你自己生成的
> 你生成的还不是原生控件，你看一下组态软件里面的原生控件是什么样子的

硬定式：**1 个 `HWAlarmTableControlNew`**（报警表-新，v0.2，旧的 `HWAlarmTableControl`
已 `isAbandon`），`rect = [137, 99, 1006, 440]`（869×341 显示槽位），
标题 / 表头 / 行列 / 滚动条 / 四个标签页 / 行状态色全由控件自己画。

| 落点 | 内容 |
|---|---|
| [完整配方](./alarm-page-recipe.md) | 三层结构 / 33 键样式 / 列宽 / 页面配合 / 实现要点 / 反例 / 未验证项 |
| `scripts/verify_alarm_page.py` | 三模式校验 `--source` / `--catalog` / `--payload`，9 类坏样本 fail-closed |
| `assets/templates/seq900001_20261121-120000-000_nativealarm.svgdata.bin` | 由真实工程库实例派生的唯一模板（sha `54c1ea3a…`，11411 B） |

三条最容易漏的：

1. **列宽写在三处，必须同时改**。`HWAlarmContent` 属性、`<NewHWAlarmContent>` 子集合的
   `InputCharas`、`NewHWAlarmContentItems` 的 JSON 镜像。属性面板读后两处——只改属性会出现
   "画布是新列宽、面板显示出厂 10/8/20/12/15/10"，下一次在 Designer 里编辑又把默认值写回来
   （2026-11-21 实测载荷确认三处打架）。
2. **样式双份键 + 快照按几何重涂**。每个颜色有 `XxxColor` 与 `XxxColorHexStr` 两份；
   改样式要同时重涂设计态快照的 5 rect / 13 line / 14 text，且**按几何角色匹配**，
   不能按色值——原生默认主题里外框 / 网格线 / 正文 / 表头字共用 `#000000`。
   三个行状态色 `HwAlarmingColor` / `HwAlarmConfirmColor` / `HwRecoverColor` 是**根属性**。
3. **底图不许再画表头带和网格**。控件自带白底外框，底图再画就是双线；早期拼格子用的
   `extra_alarms` 底图必须清空。说明行用两条 `TxtBlock` 放表体下方，统计行交给底栏状态卡。

```bash
python scripts/verify_alarm_page.py --source 项目/project.json
python scripts/verify_alarm_page.py --catalog 项目/build-rN/session/pages.json
python scripts/verify_alarm_page.py --payload 项目/build-rN/session/copies/<批次>/svgdata.bin
```

实测（build-r29，报警页 21 控件）：`--source` / `--catalog` / `--payload` 三模式 PASS，
载荷 10849 B、列宽三处一致 16/7/20/10/14/10、时间列约 181 px、表体零 `<image>`、零残层；
11 个坏样本（双份键不一致 / 时间列 8 / 表体 363 宽 / 带 text / 缺状态色 / 字号 40 /
缺 columns / 拼 8 个同尺寸格子 / 旧版控件类型 / 两个表格 / 文字压表体）全部 rc=1。
`native_acceptance: unverified` 照旧——没在 Designer 里实地粘贴过就不算通过。

设计审查里对应 **C27**：报警页出现 ≥6 个同尺寸输入框、或用了已废弃的 `HWAlarmTableControl`、
或给表格声明 `text` / `image_face` / `frame` / `hw_backcolor`，一律 fail。
`check_skill.py` 用两个坏样本（拼 6 格 / 废弃类型）钉住这条判据。

## 工艺流程图（P&ID）布管与设备旁读数：强制规则（2026-11-23 学进技能）

只要页面里**同时有设备件图与管路**（工艺总览 / 流程页 / 撬装流程页），就按这一章做。
起因是两句现场反馈：**「有的管子没连起来」**、**「参考PID图的管路走向」**——前一版把设备纵向居中、
进出管口统一画在 `y = h/2`，管路成了一条贯穿全场的水平直线，设备侧面根本没有管口；
反洗 / 循环 / 浓排三条支路也整条缺失。改成**端口命名 + 折线路由表**之后，
这类问题才从「看图画得像不像」变成「脚本算得对不对」。

| 落点 | 内容 |
|---|---|
| [规则库索引](../assets/design/pfd-routing/README.md) | 适用判据、路由表写法、几何令牌、非机检项、已知偏差 |
| `assets/design/pfd-routing/pfd-routing-rules.json` | **15 条规则**（id / 判据名 / 为什么 / 怎么修）+ 几何令牌 + 阈值 |
| `assets/design/pfd-routing/example-ufnf-routes.json` | 正例：14 设备 / **17 条路由** / 6 测点 / 6 套管，从交付项目逐点导出，不是示意 |
| `scripts/verify_pfd_routing.py` | 自检 **33 项**（15 规则 + 正例复算 + 15 反例）+ `--routes` 查真实路由表 |

```powershell
python scripts/verify_pfd_routing.py                        # 本库自检，ALL_PASS 才继续
python scripts/verify_pfd_routing.py --routes 项目/routes.json  # 新画面先过这关，再渲染底图
```

### 三条先于一切的约定

1. **接管有名字**：`port(pid, side, frac)` 是唯一入口，`l/r` 沿高度、`t/b` 沿宽度。
   件图管嘴画在同一个 `frac` 上，画布坐标也由它反算——**两边各写一套坐标，差几像素就是断口**。
   罐体左右各留 9px 空档放侧接管，这 9px 也是管路允许靠近的边界。
2. **管路是一张表，不是一堆手画线**：`routes[]` 每条写 `from` / `to`（`dev:side@frac` 或 `boundary`）
   与正交折点；首末点必须等于端口坐标。加药 / 取样这类「骑在管上」的设备进 `inline_devices.tap`。
3. **顺序不许反**：件图 → 路由表 → `--routes` → 渲染底图 → 生成控件。
   先画底图再肉眼对位，就是返工那条路。

### 必须守住的画法（判据号对应规则库）

| 判据 | 规则 | 现场依据 |
|---|---|---|
| P02 | 端点接端口、每段正交 | 断口藏在 9px 管嘴空档里，肉眼看不见 |
| P03 | 管段不得进别的设备墨迹框 | 「一条管贯穿所有设备」的病根 |
| P04 | 管段不得压标签**墨迹带** | 竖直下折穿位号；命中框有 10px padding，要用墨迹判 |
| P07 | 主线 3.8 / 支路 3.2 / 浓水 3.0 | 支路用主线宽，反洗会被读成主管 |
| P09 / P11 | 出画面必压套管、端口必被使用 | 裸线=断头管；有管嘴没管=悬空口 |
| P13 / P14 | 读数贴设备 ≤60px、块 48×48 | 右侧读数面板要来回跳视线（用户第 2 轮反馈） |
| P15 | 管段不得穿过读数块（按数字本体判，四边各留 12px padding） | 竖管穿框时数字字缝里会看见水在跑（LT-101 / PT-201 实际发生） |

### 读数块怎么「贴设备又看不见边界」

三行竖排（位号 6pt / 值 14pt / 单位 6pt）+ 左侧 2.2px 测量类型色条 + 取压引线 + 圆点骑管心；
**面填泳道底色 `#FAFDFF`、下沿停在管路上方 3px**，于是 48×48 的触区（C07）在画面上不可见，
管路也不会被切。`up`（标注在管上）/ `down`（管下，上沿距管心 15px）两套偏移表在规则库里，
不逐点手调。**数值控件先 add、位号文字后 add**——顺序反了位号整行消失（第二轮实际踩到）。

### 两个非机检项

1. **底图零文字**：位号 / 名称 / 单位 / 步序全是 `TxtBlock`，底图只画面与线。
2. **件图 `rect == PNG` 且 `is_part: true`**：管路烧在底图里，设备必须是独立可拖的件图。

`native_acceptance: unverified`：本库只保证路由表自洽、几何可复算；管路是底图 PNG，
「粘进 Designer 后长什么样」仍未验证。

## 线稿 / 草稿版基线：先出拓扑，再谈观感（强制，2026-12-01 学进技能）

只要用户说「**线稿 / 草图 / 草稿 / 先出个大概 / 拓扑确认**」，或 P&ID 拓扑还没被用户认可，
就按这一章出，**不许**直接上深色金属风 + 伪 3D + 介质分色——配色一旦先给出去，用户就会拿配色讨论，
拓扑反而没人看。两轮现场反馈把它压成了一个可执行口径：
第一轮「先生成一个线稿版本」，第二轮「这个线稿能否再精简一点，类似草稿类型的」。

| 落点 | 内容 |
|---|---|
| [线稿基线](./wireframe-baseline.md) | 两档口径、可抄数值、6 条人工看稿项、5 条现场教训、闸门基线数 |
| `assets/design/wireframe/wireframe-rules.json` | **14 条机检判据**（id / 为什么 / 怎么修）+ 墨色域 / 字号 / 占位令牌 |
| `scripts/verify_wireframe.py` | 自检 **15 项**（1 合规正例 + 14 反例）+ `--project` 查真实项目，`--level wireframe\|draft` |

```powershell
python scripts/verify_wireframe.py                                   # 本库自检 15/15 才继续
python scripts/verify_wireframe.py --project 项目 --level draft       # 出图后、build 前必跑
```

### 两档口径

| 档位 | 保留 | 预算（文字 / 控件） | 底图墨量 |
|---|---|---|---|
| `wireframe` 线稿 | 图例、底栏配置、副标题、设备中文名 | ≤ 40 / ≤ 80 | ≤ 6% |
| `draft` 草稿 | 标题 + 设备位号 + 读数位号/单位 | ≤ 18 / ≤ 48 | ≤ 5% |

### 线稿口径的六条硬约束

1. **只准冷灰蓝墨色**：底图与件图像素必须 `b ≥ g ≥ r` 且 `b − r ≤ 60`。介质分色、翻板红、状态绿
   全部留给正式版；红色只允许出现在 `BitLamp` 的两态图里。
2. **单色单线**：删护套管、水平高光、流向 chevron、面板圆角框、内嵌浅色框、图例样线、底栏四格；
   管路宽度仍按介质成对（main 3.8 / branch 3.2，P07 不许改）。
3. **件图只画轮廓**：不画剖面细线、散热片、联轴器、红/粉翻板列，**也不画细管嘴**——
   1.2px 管嘴叠在 3.8px 管线上会变「双线幽灵」，让管线自己接到 rect 边。
4. **读数块无框**：`image_face.fill ≡ border`（视觉无框）；48×48 恒不变；值宽 `n×0.60×fs×1.3333 ≤ 42px`
   ⇒ **4 个字符封顶 13pt**；色条在底图里不画（`bar_rect` 仍留在路由表里过 P14）。
5. **删东西要重排**：删掉底栏后下方会留 150px 死白，必须把泵组 / 集管 / 泳道 `cy` 一起下移
   （top ≤ 24、底留白 40–120）；删文案必须同步重排 `requirements`，否则空组直接报错。
6. **止回阀骑立管时阀座水平、箭头向上**：按水平流向画是错——本轮实际抓到并修掉的缺陷。

## 浅色金属版：深色模板翻浅色（强制，2026-12-01 学进技能）

用户说「**做成浅色背景**」「浅色版」「白底」时走这一章。这不是换一套色值：深底靠**提亮**
把设备浮出来，浅底靠**压暗 + 贴地投影**把设备压住，明暗关系整个反过来。直接换色只会得到
"发灰发脏的深色版"。

| 落点 | 内容 |
|---|---|
| [浅色基线](./metal-light-baseline.md) | 双表结构、深/浅对照数值、五个浅底专属陷阱、三条回归纪律 |
| `assets/design/design-tokens.json` | `metal-steel`（深钢）+ `metal-light`（银钢）两套正式主题，未登记的theme 名会被 C10/C11/C17 拦 |
| `scripts/check_skill.py` | 主题数闸门 `len(themes) == 5` |

### 双表结构（改之前先照这个拆）

绘制函数里**一个颜色字面量都不许留**：颜色走 `TM.C[...]`、立体参数走 `TM.P[...]`，
`TM.use("dark"|"light")` 同时换两张表。拆完必须能证明**另一套零像素差异**——这是"没顺手
改坏深色版"的唯一硬证据。

### 五个浅底专属陷阱（深底上看不见，浅底上一眼就错）

1. **桶内腔**：横向圆柱曲线在 78px 空腔里被两侧亮边一夹，读成"桶里竖着两根管子"→ 改**垂直
   渐变**（桶口亮 1.06×、深处 0.86×）；压到 0.66 会变"上半截水泥"。
2. **铭牌**：`motor`（`#7E92A4`）比桶壁（`#B4C4D2`）深两档 → 桶腰横出一条箍；且液面高的桶
   被盖住、液面低的桶露出，**同屏两桶不一致** → 退成桶壁同色，只留位号文字。
3. **读数块色条**：浅底上不承载信息，只会读成第二道边框或悬空竖线 → **不画**；`bar_rect`
   仍保留（P14 按原几何校验）。
4. **搅拌轴**：`shaft_k` 0.50 → 0.86、宽 2.0 → 1.6px、高光 alpha 255 → 60（满不透明拉双线）。
5. **网格与投影**：浅底 `grid_a=12` 就是瓷砖墙（可 `grid_step=0` 直接不画）；接触影
   `#000000/62` 是"地上五团污渍"，改蓝灰 `#3B4E60`/26，且只给落地设备。

## 随动控件：一个变量推着一个可见量走（强制，2026-12-01 学进技能）

只要用户说「**液面跟着液位升降**」「储量随变量走」「阀位跟着开度动」，就走这一章。
关键词是**随动**：控件本身要随变量变，不是把某个值画在图上。
r3 的罐内液面就是画在件图里的静态色块，PLC 怎么变画面都不动——用户当轮的原话是
「**重新填充到水箱里面**」。

| 落点 | 内容 |
|---|---|
| [随动基线](./follow-baseline.md) | 三条路的取证账、游标9 实例的五条硬结构、六处改写、两条现场教训 |
| `assets/design/follow/follow-kinds.json` | **随动选项表**：`level`/`travel`/`rotate` + 各自 status / 参数 / 边界 |
| `scripts/follow_factory.py` | `normalize()` 把 `follow` 块展开成原生节点；blocked 机制直接抛错 |
| `scripts/cursor9_factory.py` | 游标9 适配器：符号框、三处填充色、槽底/边框、量程、变量槽 |
| `assets/templates/seq900101_*.svgdata.bin` | 用户亲手拖出并绑变量的实例（13961 B），全技能唯一副本 |

```powershell
python scripts/follow_factory.py          # 随动表自检：1 正例 + 9 反例
python scripts/cursor9_factory.py         # 游标9 适配器自检：两份克隆逐条断言
python scripts/check_skill.py --summary-only   # 含 follow 闸门
```

### 三条机制，state 一字不能借

| kind | 原生控件 | 状态 | 能用的条件 |
|---|---|---|---|
| `level` | `HWCursor12`（游标9） | **available** | 有 `HWNumVar` + 上下限即可，填充自己从底部长 |
| `travel` | `MoveShape` | blocked | `XYVarChg` 是绝对坐标；改尺寸要 `HwHeigthVar`+`HwAdjustSizeEnable` 且宽高双绑 |
| `rotate` | `RotateShape` | blocked | 无干净实例，旋转中心未取证 |

`blocked` 在 `normalize()` 里直接抛错，并带上 `blocked_reason`——不许生成"看着能用"的控件。

### 项目源只写"要什么"

```json
{"id": "lvl_t101", "rect": [231, 152, 309, 299],
 "follow": {"kind": "level", "min": 0, "max": 1.5, "points": 2,
            "fill": "#9CC2E4", "var": "LT101_LEVEL"}}
```

编译后是 `HWCursor12` + `template seq900101:Cursor12_1` + `cursor` 块 + 槽位 `["HWNumVar"]`
（仍 unbound）。`follow` 与 `cursor` 不许同时写；槽位至少 8×20；`min < max`；`fill` 必须
主题语义色（与容器静态存液同色，否则接口处出现色带断层）。

### 五条不许改的实例结构

1. 符号框就是图形层里那个唯一的 `<rect width height>` —— 改尺寸改它，**不能用 place_root**
   （会按 45×222 等比缩放，78×147 缩成 33×146）。
2. 填充不在图形层，运行期绘制；预览要自己按量程算比例。
3. 填充色三份副本（`symCache` / `DynamicColorConfiguration` / `<item BackgroundColor>`）一起换。
4. `EnabledBackgroundColor` 两处语义不同：`<g>` 是槽底色、`<item>` 是"填充是否生效"，
   关槽底色只动第一处。
5. 记录 ID 两套（转义 + 明文）整体平移；`SymbolVariableUsing.VariableID` 必须归零（原值 176
   会挂到别人变量上）。

**图层顺序**：件图在下、控件在上。罐里的搅拌轴必须搬进罐件图（画在液面块之下），否则会被
液面块整根盖掉，只剩一截断轴。

## 已验收基准：三箱加药六页（2026-11-23 用户确认，同类需求直接套）

用户原话「**这次生成的没错了，可以**」——这是第一套被完整认可的「深色金属风 + 伪 3D + clear-blue
三件套」多页工程画面，**定为加药 / 水处理 / 撬装类画面的基准版**，下次照它出，别从零推。
完整口径（骨架几何 / 六页构成 / 九条硬规则 / 复现命令 / 边界）见
[三箱加药已验收基准](./dosing-3tank-baseline.md)。

| 骨架 | 数值 |
|---|---|
| 画布 / 机型 | 载荷 **1024×600** 恒定；A10-G 硬件 1280×800 由屏体等比缩放，**1280 不进载荷** |
| 头部 | `[0,0,1024,44]` `#203C60`；**只有**左装置名 `[52,9,300,35]` 15pt + 右时钟 `[860,12,1008,34]` 10pt |
| 导航 | `[0,44,120,600]` 全高 5 项，每项 **120×110**（步距 110），`WinOpBtn` + `shape="nav"` |
| 内容区 | 恒定 `l=137 / r=1006`（869 宽）；提示行 y 501–517；底栏状态卡 + 5 个 89×50 按钮 y 537–587 |
| 手动卡阵 | `137,99` 起，卡 **284×93**，gap 8，3 列 × 4 行；卡内分段槽 **104×48** + 三个 48×48 按钮 |
| 报警表 | 一个 `HWAlarmTableControlNew`，槽 **869×341**，6 列和 77，本页零 `<image>` |
| 规模 | **424 控件**（76/91/82/88/66/21）、27 requirements、68 交互、43 仿真变量 |

**九条不许改**（原文见基准文档 §四）：① 头部只留两锚点，副标题不许出现屏型；② 底图零文字；
③ 手/自动是一个 104×48 分段 `FunBtn` + 两态 PNG，禁两并列按钮 / 轨道旋钮 / `BitSw` / `MutiSw`；
④ 报警页只一个原生表；⑤ 报警表 `#C2D9F2` + `#203C60`、选中标签 `#F5B301` + 黑字；
⑥ 字号 `fs = css_px / 1.3333`；⑦ 件图 `rect == PNG` 且 `is_part` 独立可拖；
⑧ 按钮只有 7 套面，停止用浅粉底红字不铺大红块；⑨ 变量 `unbound`、不写 `.hwdev` / 脚本。

**闸门基线**：design **28 pass / 1 warn / 0 fail**（C26 368 条 0 溢出）、样式六页 **1464 PASS**、
覆盖 **27/27**、逐页 compose **6/6**（204–901 KB）、报警表 PASS、分段 `StCt="2"` ×7 且
`state-count` **0 次**。**那个 warn 是布局元数据口径差**（审查按 180px 导航槽判，clear-blue 实际
120px、内容区从 137 起），已核对 x<120 无业务控件——别为消 warn 挪控件。

**四处已修正、不许回退**：报警表配色（旧深蓝 `#216BB1` → 浅蓝 `#C2D9F2`）、总览副标题删掉屏型、
搅拌机名牌 `1#搅拌机`、工程信息版本行去掉项目代号。改版必须**新批次目录 + 新端口**
（改 `session.json` 后 identity 变，复用同端口报 "belongs to a different or older session"）。

## 两条现场铁律：字号是 pt、图形层要干净（2026-11-19 学进技能）

这两条来自同一个项目连着两次现场反馈（「文字覆盖 / 文字超出边框」→「复制进组态以后有个黑框」）。
都不是配色或排版偏好问题，而是**单位**和**图层**问题；**两者在浏览器预览里都看不出来**，
所以只能靠载荷级实测兜住，不能靠看图确认。

### 铁律一：`font-size` 是 pt，渲染像素 = fs × 1.333

海为 `<textBlock>` 的 `font-size` 单位是 **pt**（1pt = 1.333px @96dpi），而浏览器量出来的
`rect` 是 **CSS px**。把 CSS px 原样写进 `font-size`，每条文字都会被放大 1.333 倍：

```text
设计 11px 的字  →  组态画成 14.7px  →  比自己的框宽 33%
```

两种后果正好对上现场两次反馈：

| 现象 | 机理 |
|---|---|
| **文字互相覆盖** | 同一行并列的两段，各自宽 33% → 右边那段压到左边那段（「模式」被「条件」压） |
| **文字超出边框** | 单段文字墨迹比胶囊/卡片/单元格宽 33% → 顶出边框、被右边界切掉 |

判据是**比例恒定**：实测 358 条文字里 334 条墨迹 / rect = **1.33~1.37**。比例发散才是"某几条文案
太长"；比例恒定只能是单位错，这时删字、拆行、删列都只是治症状，换个页面又回来。

```python
fs = max(6, min(26, int(css_px / 1.3333)))     # 向下取整：永远不比设计宽
```

三条配套（缺一条仍会压字）：

1. **控件 caption 同样换算**（`FunBtn` / `WinOpBtn` / `NumShowIput` / `MutiSw` 的 `text`）。
2. **唯一例外 `image_face.shape="segment"`**：双格图元里两个词是 `render_segment` 烘进 PNG 的
   像素字，不乘 1.333，换算会把字缩小一圈。
3. **rect 要撑到包住墨迹**（左对齐右扩 / 右对齐左扩 / 居中对称扩），墨迹不动、视觉零变化，
   只是修掉"字比框宽"这个几何事实。

### 铁律二：`<g sign="svg" state-count="0">` 会让原厂丢掉整层图形

采集来的模板可能留着采集会话的残层：

```xml
<g sign="svg" state-count="0"><g><rect .../></g></g>
```

`state-count="0"` 等于告诉 Designer「这一层没有状态图形」，于是**整层图形被丢弃**，只剩：

1. `text` 层（白字落白底 → 现场看不见）；
2. 一个**按模板声明盒 100×100 画的虚线占位框**（不乘控件矩阵）——所以它比控件 22×14 大好几倍、
   跨两行，多个控件叠成一列纵线。

**诊断特征**：看到「虚线框远大于控件本身、且多个控件叠在同一列」就先查模板残层，不要去调尺寸或绑定。

21 份采集模板全量实测（`python scripts/payload_audit.py --templates assets/templates`）：

| 带残层（图形会被丢） | 干净（图形正常，作替换路径） |
|---|---|
| `seq000048` MoveShape、`seq000060` RotateShape、`seq000234` BitLamp、`seq000238`/`seq000250` BitSw、`seq000284` WordLamp、`seq000308` MutiSw | `seq000122` FunBtn、`seq000158` WinOpBtn、`seq000012` NumShowIput、`seq000093` TxtBlock、`seq000186` Shape 等 14 份 |

替换映射（换类型名不行，残层在模板头里，必须换模板）：

| 想做什么 | 不要用 | 改用 |
|---|---|---|
| 按钮 / 功能键 | （本来就干净） | `FunBtn(seq000122)` |
| 两态开关（手/自动） | `BitSw`、`MutiSw` | `FunBtn` + `image_face.shape="switch"` + `states` 2 条 |
| 多态选择（自动/强制ON/强制OFF） | `MutiSw` | `FunBtn` + `states` 3 条 + `StCt="3"` |
| 位显示（灯） | `WordLamp` | `BitLamp`（唯一允许走每态 `sign="img"` 的类型） |

`BitLamp` 是唯一例外：`image_symbol` 给它写**每态一个 `<g sign="img" state-count="N">`** 并
**整层替换**掉采集层，残层进不了载荷（现场手搭样机验证过）。其余任何控件都不许走这条路。

多态（3 态）的四件套必须齐，少一件 Designer 只列一张图：

```json
{ "id": "force_io_0", "type": "FunBtn", "template": "seq000122:FunBtn_1",
  "rect": [705, 145, 727, 159], "text": "强制", "font_size": 6, "bold": true,
  "text_color": "#FFFFFF",
  "image_face": { "radius": 3, "border": "#C9D6E2", "design_state": 0,
                  "states": [ { "fill": "#7A8CA0" },
                              { "fill": "#2FAE66", "border": "#28985A" },
                              { "fill": "#E74C3C", "border": "#C0392B" } ] } }
```

| 字段 | 要求 |
|---|---|
| `StCt` | = 图片张数（3） |
| `SymbolGroupDisplayConfig` | 每态一条、`HWBackColor` **互不相同**（编辑器按它枚举图形） |
| `SymbolStateMd5Config` | 每态一条（各等于该态 PNG 的 md5） |
| `SymbolStateTextConfig` | 行数 = **图片张数**，不是 `StateCount`（后者被强制 ≥2） |

语义差异要跟用户说清：`MutiSw` 点一下在三态间轮转；`FunBtn` 是功能按钮，**点击动作要在
Designer 里配**（置位/复位/取反），显示状态跟随 `StVar`。本项目交付时变量本来全未绑定，
这步属于绑定阶段工作，不是缺陷。

### 生成完必须跑的一条命令

```text
python scripts/payload_audit.py --source 项目/project.json
  text   pass  427 strings, font msyh.ttc        <- 按 fs×1.333 实测墨迹
  layers pass  21 templates scanned, dirty=...    <- 残层模板一个都没被用上
  RESULT PASS
```

退出码 0 才算可以交付；`warn`（字体缺失 / 模板找不到）要人工确认后写进交付说明。
同一套判据已内置到审查：**C25**（模板残层）与 **C26**（文字实测）都是 fail 级。
逐条现场教训与诊断命令另见 [现场教训台账](./field-lessons.md)。

## 尺寸与图层：两条会"整块丢内容"的坑

**① 矩形面控件按槽位撑满，只有圆形符号才等比缩放。** `place_root` 的 `k = min(sx, sy)` 是为
`BitLamp` 的 205 球体、`BitSw` 的方形开关准备的。套到矩形面上会出事：196×52 的功能按钮被画成
52×52 的方块，16px 字缩到 8px，现场读作「底部按钮没有文字」。`_STRETCH_TYPES`（`FunBtn`、
`WinOpBtn`、`NumShowIput`、`TxtShowIput`、`DataShowIput`，模板只有 2 个 `<rect>` + 2 个
`<textBlock>`）走 `stretch_body`：`<rect>` 的 `x/y/width/height` 按 `sx/sy` 改写、`rx/ry` 不动、
`<textBlock>` 盒改为槽位尺寸、根 `transform` 用单位矩阵，**字号绝不缩放**。

**② 图片必须排在控件之前。** 粘贴后的 z 序 = 组件顺序。整页底图 `Shape` 若排在标题之后，
1024×600 的不透明底图会把顶部一排文字整块盖住，而载荷完全合法、`changes` 一条不缺——只能靠
人看画面才发现（现场读作「顶部文字没有被复制进去」）。`project_source.picture_first()` 编译期做
稳定分区（图片在前、控件在后，各自内部顺序不变），`design_plan` 的 **C21** 用矩形相交检查兜底。

## 验收

```powershell
python scripts/check_skill.py                 # 全量实算，退出码 0 = ALL_PASS
python scripts/check_skill.py --with-import  # 追加端到端构建 + 本地服务冒烟
```

分发、环境要求、宿主依赖与卸载说明见 [INSTALL.md](../INSTALL.md)：`donor skill baseline current`
在未安装来源技能的机器上显示 `host-skip`（该闸门只审计宿主，不是包属性）；图库 4 道闸门需要
本机装有海为软件并先重建索引。两者都属宿主条件，不代表包损坏。

### 出口判据：`--summary-only` 必须 **42/42 ALL_PASS**（2026-12-01 实测：41/42，唯一未过项是宿主侧 `donor skill baseline current`）

加 `--with-import` 再追加端到端构建与服务冒烟，汇总为 **43/43**：该闸门断言 runtime 目录
**17 类控件 / 23 份模板**（15 类采集 + 报警表 + 游标9；21 份采集模板 + 2 份派生模板），
数字随模板目录变化时以 `TEMPLATE_TOTAL` / `CATALOG_TYPES` 常量为准，不要再硬编码。

改完任何文件都先跑这一条。**新增文档 / 改 SKILL.md 不会破坏基线**（哈希基线锁的是来源技能
`hmi-ui-design` 的 154 份文件，不是本技能自身）；真正会红的是相对链接、`required file set`
与 `design assets are rewritten, not copied`。

| 分组 | 道数 | 闸门 |
|---|---|---|
| 安装与完整性 | 5 | required file set / donor skill baseline current / platform purity / scripts compile / relative links |
| 格式与模板 | 6 | codec constants / 37 real captures / template-evidence index / platform data / template coverage / example project coverage |
| 编译与载荷 | 7 | compose + encode / substitution logging / device parts / framed value boxes / acceptance markers / clipboard whitelist / static assets |
| 设计与载荷门禁 | 6 | design assets schema / design token+layout / design review logic（24 坏样本）/ symbol layer map / text ink fit gate / design not byte-copy |
| 参考画风库 | 10 | ui-u3 ×2 / clear-blue manual style / picture library ×2 + semantic ×2 + autoplace / system symbol library ×2 |
| 工艺布管契约 | 1 | pfd routing contract（15 规则 / 17 路由 / 6 读数 / 15 反例） |
| 线稿 / 草稿基线 | 1 | wireframe / draft baseline（14 规则 / 1 正例 / 14 反例 / 2 档预算） |
| 随动控件 | 1 | follow options + cursor9 clone（3 机制 / 1 可用 / 9 反例 / 4 条铁律逐条量） |
| 作者文档链接 | 1 | authored markdown relative links（29 份文档 / 258 条链接） |
| HPK 学习库 | 4 | study library / coverage-gap scan / design advisor / guidance integrated |

自检全部针对磁盘实际文件重算，默认**逐项展开**（当前 `--with-import` 实测 **2025 项**，项数以当次输出为准）：37 份载荷逐份验证 38 B 固定头 / 前缀值 / 尾字节 / 字节级 round-trip、23 份模板逐份哈希与控件组解析、15 类控件逐类属性与模板、31 个 Python 模块逐个编译、14 处 `unverified` 标记逐处核对；全部设计文件逐项展开（含 17 份 HPK 资产与新增顾问脚本）、5 主题 / 3 布局 / 6 配方 / 6 设备母版 / 15 类控件语义逐项展开，以及 24 个设计坏样本逐项验证 fail-closed。图库层：7 份基础索引 / 10143 条记录逐份解析（4694 张内置 PNG、4843 个缓存文件、126 个矢量符号、80 份系统窗口导出），从真实软件文件逐条重算 10263 项，用 8 个篡改坏样本验证 fail-closed。语义层：第 8 份索引的四层证据计数、前 16 条名称与 15 类原生控件对齐、22 个类别词表、14 组符号名、447 项语义复核逐条展开、6 个篡改坏样本，以及一次真实 `autoplace` 冒烟（命中 / 拒绝 / 导出字节 MD5 / `--apply` 不覆盖 / 无命中源拒绝放图）。外加 44 色 / 25 PNG / 65 符号 / 36 条 MD5、相对链接、来源技能 154 文件现行基线零改动哈希比对（旧 144 基线作外部升级审计）、设计文件与来源零字节重复、示例源覆盖完整、载荷可解码且 SVG 合法、端到端构建与服务冒烟（含 runtime 内设计复核、图库检索与语义检索实跑）。系统图元库层另设两道闸门：7 份资产与 6 个源文件哈希比对，以及调用 `system_symbol_library.verify` 对真实安装文件重跑 1602 项逐条复算。`--summary-only` 跳过逐项展开，仅保留汇总闸门。HPK 学习库共设**四道闸门**：① `python scripts/verify_style_hpk.py` 对 80 条归档逐条重算 SHA256、61 份 SVG 逐份 `var()` 计数与语义、6 主题 × 5 组对比度实算、54 个断言行号与语义、5 页蓝图 / 20 条机制 / 4 张预览 / 43 个工艺反查，逐项展开（默认 **751 项**；`--source` 追加 80 文件哈希复算共 **832 项**）；② `python scripts/scan_style_hpk_gaps.py` 复核 80 行覆盖矩阵、14 份知识目标、251 条具体事实（默认 490 项、带 `--source` 491 项），新增 / 删除 / 变更文件自动列为待学缺口并 fail-closed；③ `python scripts/hpk_design_advisor.py` 把 17 份资产编译成设计简报并逐项复算 **742 项**（80 覆盖行 / 251 事实 / 54 门禁 / 61 设备 / 43 工艺编号 / 20 机制 / 5 页蓝图逐字段）；④ `hpk_guidance_in_review` 断言每次设计审查与 `--suggest` 都携带 HPK 知识且对齐实际项目源。另有**作者文档相对链接闸门**（29 份作者文档、258 条相对链接逐条校验；本轮据此修掉 `alarms.md` 3 处历史坏链）。端到端闸门在 portable runtime 内、**不依赖已安装技能目录**实跑顾问并断言 17/17 资产。四个脚本默认不读取源技能，本技能保持自包含；退出码 0 只表示学习库、覆盖矩阵、执行链与证据未漂移，不代表海为端接受按它生成的 `svgdata`。

clear-blue 手动样式库另设一道闸门 `clear-blue manual style recomputed`（`scripts/verify_style_manual.py`
的 15 项：调色板 17 色逐个十六进制、9 个面 wording-free 对比度实算（`disabled` 走"故意低对比"分支）、
18 个字号槽、导航两变体的选中/未选中对比度与圆角、13 个采样点逐像素对色、2 个区域主体色计数、
两套布局的导航等距/卡片不重叠/底栏等宽与 48 触区、历史色值块与"按钮面不许漂移"不变量、
13 个篡改坏样本 fail-closed），并在逐项展开里以 `manual-style *` 前缀复跑一遍。

P&ID 布管契约另设一道闸门 `pfd routing contract recomputed`（`scripts/verify_pfd_routing.py` 的 33 项：
规则资产的 15 条 id / 判据名 / 令牌逐项复算、正例 14 设备 / 17 路由 / 6 读数 / 6 套管逐条过 15 条判据、
**每条规则一个反例**证明 fail-closed、以及"15 条规则是否都被反例覆盖"的自检），
逐项展开里以 `pfd-route *` 前缀复跑一遍。规则资产少一条、判据改名、正例几何漂移都会在这里红。

线稿 / 草稿版基线另设一道闸门 `wireframe / draft baseline recomputed`（`scripts/verify_wireframe.py` 的 15 项：
现场合成一份合规最小项目跑通 14 条判据、**每条判据一个反例**证明 fail-closed、反例覆盖数与规则数逐条对齐，
外加两档预算的包含关系（`draft` 不得比 `wireframe` 更松）与「48px 块 + 4 字符」字号公式的双向断言
——13pt 必须过、14pt 必须不过，公式被改松或改坏都会在这里红），逐项展开里以 `wireframe *` 前缀复跑一遍。

随动控件另设一道闸门 `follow options + cursor9 clone recomputed`：登记表 3 条机制逐条校验
（可有机制的类型必须在模板目录里、模板键必须在 catalog 里、适配器必须可调用；blocked 机制必须带
`blocked_reason` 且不许挂适配器），再把游标9 模板重新解码、克隆两份，逐条量 4 条铁律——符号框必须
被改成槽位尺寸、`EnabledBackgroundColor` 只能关一处、`VariableID` 必须归零、两份实例的记录 ID 不许相交，
并实跑一遍 `follow` → `HWCursor12` → 载荷、断言示例源的 C28 为 `not_applicable`。设计审查的 **C28**
管语义完整性（有控件、有变量、有量程、无边框），两者一硬一软。

载荷层另设**两道闸门**，算法都在 `scripts/payload_audit.py`（审查 C25 / C26 复用同一份）：
`symbol layer map` 固定 23 份模板的残层集合（7 脏 / 16 干净）、断言替换路径模板必须保持干净、
并证明 compose 出的示例载荷 **0 个带 `state-count` 的 `sign="svg"` 层**；
`text ink fit gate` 用真实中文字体按 `fs×1.333` 逐条量墨迹，示例源必须 0 溢出，
故意写长的样本必须被拒（fail-closed）。模板残层变化、字体度量被换掉都会在这里红。

ui-u3 参考画风库另设三道闸门：`python scripts/verify_style_u3.py` 对 143 份源副本重算 386 项；
`python scripts/verify_style_u3_audit.py` 对 120 张入口 + 720 个模块状态的全量复核数据逐条重算
**1063 项**（含 7 个篡改坏样本 fail-closed），并以 `ui-u3 full-coverage visual audit` 汇总闸门接入
`check_skill.py`；`python scripts/verify_style_u3_symbols.py` 对 64 个独立设备 `.svg` 与
96 页 / 768 节点坐标重算 **25 项**（同样含 7 个坏样本），并拒绝「原资产字段被整体覆盖」的回归，
以 `ui-u3 symbols + overview coords` 闸门接入。三者都不读取用户原压缩包、不启动浏览器；
截图仅是外部证据，`native_acceptance: unverified`。

可选 `--with-clipboard` 才会做**真实剪贴板写入**（会覆盖当前剪贴板内容），默认不执行，避免在用户正在使用组态软件时误清剪贴板。

## 已知风险

- 多控件拼接时每个模板片段都携带完整符号库，生成载荷显著大于真实采集载荷（单枚 `TxtBlock` 约 109 KB，67 个控件的页约 6 MB）。真实工程里通常只有第一个控件携带 `ListSymbolLibrary` 等三列表；本技能**不做未经验证的删减**，保留原样并在此登记。要压体积就分组复制。
- 真实海为复制时剪贴板还带 `DataObject` / `Ole Private Data`；本技能只发布 `svgdata`，是否足够未验证。
- 文字写入四处（`textBlock` / `Txt` / `SymbolStateTextConfig` / `ListSymbolText`）已逐字节自洽，但**海为端最终渲染未实测**；`en_0` 与 `zh_0` 写同一文字，切英文界面时不会变回模板英文。
- 用户级技能**新建后需新开一个会话**才会出现在技能列表。

## 任务入口

| 任务 | 读取 |
|---|---|
| 设计能力总览与机读资产 | [设计能力层](./design/design-capability.md) |
| 新项目引导 / 页面内容策划 | [设计引导](./design/design-intake.md)、[页面配方](./design/page-recipes/README.md) |
| 配色、布局、字号、状态维度 | [设计系统](./design/design-system.md) |
| 参考现成画风（A 深蓝 / B 浅灰青绿 / C 石墨灰橙） | [风格库索引](../assets/design/style-u3/README.md)、[画风规范](../assets/design/style-u3/style-u3.md)、[全量视觉复核](../assets/design/style-u3/style-u3-visual-audit.json)、[64 个设备图元](../assets/design/style-u3/equipment-symbols/e01.svg)、[逐节点坐标清单](../assets/design/style-u3/style-u3-coords.json)、`scripts/verify_style_u3.py`、`scripts/verify_style_u3_audit.py`、`scripts/verify_style_u3_symbols.py` |
| **手动操作画面怎么排、按钮怎么分级、导航怎么做成一块** | [clear-blue 样式库](../assets/design/style-manual-clearblue/README.md)、[画风规范](../assets/design/style-manual-clearblue/style-manual-clearblue.md)、`python scripts/verify_style_manual.py` |
| 参考浅色清蓝五页风（RO 纯水：左导航 + 白卡 + 伪 3D 设备） | [V210 RO 风格库](../assets/design/style-v210-ro/README.md)、[画风规范](../assets/design/style-v210-ro/style-v210-ro.md)、`scripts/verify_style_v210_ro.py` |
| 参考浅色工业蓝风（人机大师 PAM 加药：顶部状态栏 + 底部页签 + 三色语义） | [人机大师风格库](../assets/design/style-renji/README.md)、[画风规范](../assets/design/style-renji/style-renji.md)、[令牌](../assets/design/style-renji/style-renji-tokens.json)、`scripts/verify_style_renji.py` |
| 挑选控件款式 / 借鉴组合控件结构（Savior 控件中心：245 控件 10 类、伪 3D 造型、报警分级） | [Savior 控件库](../assets/design/style-savior/README.md)、[控件规范](../assets/design/style-savior/style-savior.md)、[令牌](../assets/design/style-savior/style-savior-tokens.json)、`scripts/verify_style_savior.py` |
| 报警状态机 / 趋势页配方 / 设备语义 / 五页蓝图 / 门禁语义 / 视觉语言 / 工作流（17 份资产逐份清单见本文专章） | [HPK 学习库](../assets/design/style-hpk/README.md)、[画风与交互规范](../assets/design/style-hpk/style-hpk.md)、[设备语义图鉴](../assets/design/style-hpk/style-hpk-equipment-semantics.json)、[五页蓝图](../assets/design/style-hpk/style-hpk-page-blueprints.json)、[门禁语义](../assets/design/style-hpk/style-hpk-gate-semantics.json)、`scripts/verify_style_hpk.py` |
| 把上述学习成果对齐到**实际项目源**、取单页蓝图、拿 `requirements` 建议 | `python scripts/hpk_design_advisor.py --source 项目/project.json --json 项目/hpk-advice.json`；`--page overview`；`design_plan.py` 报告的 `hpk_guidance` 节 |
| 确认源技能还有没有没学的 | [自动缺口策略](../assets/design/style-hpk/style-hpk-gap-policy.md)、[覆盖矩阵](../assets/design/style-hpk/style-hpk-coverage.json)、`scripts/scan_style_hpk_gaps.py` |
| 组件分层、设备拆件、交互契约 | [组件先行](./design/component-first.md)、[设备图鉴](./design/equipment-atlas.md)、[交互契约](./design/interaction-contract.md) |
| 设计审查与验收命令 | [质量审查](./design/quality-review.md) |
| **加药 / 撬装类画面怎么整套排（已验收基准，优先套这套）** | [三箱加药已验收基准](./dosing-3tank-baseline.md)（骨架几何 / 六页构成 / 九条硬规则 / 闸门基线 / 复现命令） |
| **工艺流程页怎么布管、接管怎么落位、读数怎么贴设备** | [P&ID 布管规则库](../assets/design/pfd-routing/README.md)、[规则本体](../assets/design/pfd-routing/pfd-routing-rules.json)、`python scripts/verify_pfd_routing.py --routes 项目/routes.json` |
| 现场踩过的坑逐条台账（症状 / 根因 / 修法 / 闸门） | [现场教训台账](./field-lessons.md)、`python scripts/payload_audit.py --source 项目/project.json` |
| 二进制格式与编解码 | [剪贴板格式](./clipboard-format.md) |
| 15 类控件与状态范式 | [控件类型](./control-types.md) |
| 完整导入工作流 | [导入工作流](./import-workflow.md) |
| 借鉴点 / 替换点 / 隔离边界 | [借鉴架构](./borrowed-architecture.md) |
| 原厂图片库文件、寻址规则与素材复用 | [图片库文件](./picture-library.md) |
| 系统图元库分类树、图元定义、控件族与逐项复核 | [系统图元库](./system-symbol-library.md) |
| 验收分层与未验证项 | [验收状态](./validation-status.md) |

