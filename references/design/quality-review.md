# 设计质量审查与增量制作

执行者：`scripts/design_plan.py`。所有断言对**磁盘上实际项目源**重算，不沿用上一次结论。
退出码与覆盖检查一致：`0 = pass`、`3 = warn`、`1 = fail`；报告 schema `haiwell-design-review/1.0`，
固定带 `native_acceptance: unverified`。

## 一、逐项检查表（20 项）

| ID | 检查 | 级别 | 依据 |
|---|---|---|---|
| C01 | `context.industry/equipment/tasks/assumptions` 完整 | warn（equipment/tasks 缺失 → fail） | `project_source.compile_source` |
| C02 | `canvas == 1024×600` | fail | 37 份实测载荷 |
| C03 | 页数 1–6、页 id / name 唯一 | fail | `model_validation` |
| C04 | 每枚 `rect` 是 `[l,t,r,b]` 且 `0≤l<r≤1024`、`0≤t<b≤600` | fail | `model_validation` |
| C05 | 组件 id 唯一 ASCII、`type` 属于 15 类 | fail | `control-map.json` |
| C06 | 组件落在所选布局的允许区域，不压导航 / 状态栏（全页底图 `picture` 豁免，它本就铺满画布；`is_part` 部件不豁免） | warn | `layouts.json` |
| C07 | 可点击控件（command / navigation / parameter）触区 ≥ 48×48px | warn | `design-tokens.json` |
| C08 | 可点击控件热区两两不相交（互斥动作） | fail | 组件先行契约 |
| C09 | 文字宽度估算不溢出 `rect`（标 `estimate: true`） | warn | 12/16/20px 阶梯 |
| C10 | 主题存在、`recolor` 键命中 44 色令牌、目标为 `#RRGGBB`、禁改纯白纯黑 | fail | `design-tokens.json` |
| C11 | 主题对比度对实算达标（正文 4.5:1 / 图形 3:1） | fail | WCAG 相对亮度 |
| C12 | 布局存在、regions 归一化合法、两两不重叠、不越界 | fail | `layouts.json` |
| C13 | `requirements` 逐项 role 合法、组件存在、`type` 与 ROLES 一致 | fail | `project_source.ROLES` |
| C14 | 孤立组件（未被任何 requirement 引用） | warn | 覆盖检查同源口径 |
| C15 | `is_part` 必须有 `picture`；`picture` 组件不越界；底图带 `text` 提示不可单独编辑 | fail / warn | 拆件契约 |
| C16 | 按钮 / 数值 / 灯类未写 `colors` 或 `frame`，残留出厂高饱和色 | warn | 44 色令牌 |
| C17 | `context.design.theme/layout/recipe` 存在于资产库 | fail | 三份机读资产 |
| C18 | `deferred` 需求有非空 `reason` 且 `component_ids` 为空 | fail | 覆盖检查 |
| C19 | `gauge/bar/报警浏览/趋势` 被映射到组件却未 deferred | fail | 能力缺项 |
| C20 | `design_simulation` 九条契约（变量、步长、必选特性、导航目标、瞬时量、跨页一致） | fail | [交互契约](interaction-contract.md) |

另有两条子项与父项同轮输出：`C01b`（`industry` / `assumptions` 缺失提示）、
`C15b`（底图组件带文字时提示该文字不可单独编辑）。因此报告通常含 22 行 `checks`，
编号仍按 `C01..C20` 的 20 项口径统计。

`warn` 不阻断构建，但必须写进交付说明；`fail` 必须修好再构建。
检查 C09 是**估算**，字宽真值须用浏览器 `measureText` 或原厂实测，不得写成已验证。

## 二、报告格式

```json
{
  "schema": "haiwell-design-review/1.0",
  "source": "项目/project.json",
  "source_sha256": "...",
  "theme": "clear-blue",
  "layout": "bottom-balanced",
  "status": "pass | warn | fail",
  "checks": [ { "id": "C01", "status": "pass|warn|fail|not_applicable",
                 "detail": "...", "estimate": false } ],
  "native_acceptance": "unverified",
  "limitation": "checks declared design metadata only; compare with the real brief"
}
```

`not_applicable` 用于项目源未写可选字段的情况：`design_simulation`（C20）、`picture` 组件（C15b），
以及未声明 `context.design` / 未指定 `--theme` 时的出厂色残留检查（C16）——未声明主题时跳过外观检查，
**不等于控件已经换色**。示例项目源未声明主题，因此其设计审查为 `pass` 且这三项标 `not_applicable`；
显式传 `--theme clear-blue` 时 C16 生效，未写 `colors` / `frame` 的按钮与数值框会记 `warn`。
检查只证明**已声明**的内容，仍要人工核对需求清单有没有漏业务。

## 三、问题分级与报告写法

- **阻断**：越界、错类型、虚报 deferred、绑定槽伪造、载荷结构错误 —— 停止交付。
- **主要**：触区不足、文字明显溢出、出厂色残留、孤立组件 —— 修复后再交。
- **次要**：对齐、圆角、装饰密度 —— 交用户确认，不自动改稿。

每条写「位置 → 观察事实 → 对操作/交付的影响 → 可执行改法」。
规范检查 ≠ 图像检查 ≠ 载荷检查 ≠ 海为原厂验收，四者分别记录，不互相替代。

## 四、验收分层（沿用技能既有口径）

| 层 | 命令 / 证据 | 状态 |
|---|---|---|
| 设计约束 | `design_plan.py` | 本次新增 |
| 需求覆盖 | `check_project_coverage.py` | PASS（示例源 10/10） |
| 载荷结构 | `check_skill.py` | PASS |
| 端到端构建 + 服务 | `check_skill.py --with-import` | PASS |
| 剪贴板写入回读 | `--with-clipboard` | 默认未执行 |
| 原厂粘贴 / 保存 / 重开 / 编译 / 下载 / 运行 | 人工 | **unverified** |

## 五、增量制作与停止条件

- 追加式生成：`build_project.py` 要求输出目录**不存在**，旧批次、源快照、失败证据一律保留；
  `copies/<时间戳>/` 每次复制单独留痕。不写删除逻辑、不 `rmtree`。
- 先验证代表页再展开其余页面；复用按内容 / 尺寸 / 样式校验，仅重做变更及其依赖。
- 只修有证据的越界、截断、空图、字段/身份不一致；**同一根因连续两次未解决即停止自动改稿**，
  保留证据并报告，不靠反复全量重建或主观美化拖长任务。
- 最终交付只收当前成功批次实际存在的文件，不列未生成的资产。

## 六、自检纳入

`check_skill.py` 会把设计资产、主题、布局、配方、母版、控件语义在 `--with-import` 的
逐项展开里各列一行，并用**故意构造的坏样本**证明 `design_plan.py` 是 fail-closed：
越界 rect、错类型 requirement、重叠热区、虚报 deferred、对比度不足、主题键不在白名单。
另有 `design assets are rewritten, not copied` 闸门证明新增设计文件与来源技能 154 文件
无任何字节级重复。

图库素材**不并入**这 20 项：图片库索引与真实文件的逐条一致性由
`picture_library.py verify` 独立复核（10244 项、0 失败），见 [图片库文件](../picture-library.md)。
`design_plan.py` 只判断项目源里**已登记**的 `picture` / `is_part` 与拆件约束，不检查硬盘上
那张 PNG 是否存在、是否与索引相符；两条链路互不替代。

## 七、外部断言语义的映射（补充，不新增检查编号）

[HPK 门禁语义](../../assets/design/style-hpk/style-hpk-gate-semantics.json) 把来源
`verify.cjs` 的 54 个断言调用点逐条翻成中文意图，并标注与 `C01..C20` 的关系：

- `analogue` —— 本技能存在**同方向**的检查项，只用来对齐编号与验收说明，
  **不等于**海为端已实现或已通过；例如来源的「运行中参数写入被拒」对应 `C20`。
- `manual_review` —— 依赖浏览器 DOM / 模态框的行为，海为侧须人工复核，不写进自动闸门。
- `not_transferable` —— 来源的异常兜底分支，无对应设计检查，不计入完成数。

`python scripts/hpk_design_advisor.py` 会把 54 条断言（blocking 27 / major 26 / minor 1）
连同 `haiwell_gate` 与 `severity` 逐项复算，并输出可直接写进 `requirements` 验收说明的
7 条建议；`--source 项目/project.json` 再与实际项目的 `deferred` 登记对齐。
`design_plan.py` 的审查报告默认携带 `hpk_guidance` 摘要，`check_skill.py` 已设独立闸门，
知识缺失或漂移不会静默通过。顾问是**参考层**，不新增也不改写 C01..C20 的判定与编号。
`native_acceptance: unverified`。

`C19` 尤其要守住：报警浏览 / 趋势无原生控件，映射只用于审查 `deferred` 登记，
不得因来源原型 60 项冒烟 PASS 就宣称本平台已支持。来源自检是 jsdom 逻辑自检，
排版尚且要真实浏览器截图复核，更不构成海为渲染证据。
