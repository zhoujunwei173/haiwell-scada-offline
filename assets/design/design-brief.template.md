# 海为画面项目设计记录（模板）

> 用途：在写 `project.json` 之前把「要做什么」定下来。填完本表再映射到
> `haiwell-project/1.0` 的 `context` / `pages` / `requirements`，避免先摆控件再倒推需求。
> 状态标记：`proposed`（候选）/ `validated`（有证据）/ `approved`（用户已确认）/ `deferred`（能力缺项）。
> 确认必须是用户真实消息；沉默、工具通过、默认高亮都不算确认。

## 0. 引导顺序（不要跳步）

行业 / 应用场景 → 设备与工艺关系 → 操作者任务与页面功能 → 画布及现场约束 →
素材与公共组件复用计划 → 代表页布局与色调 → 全套页面。

行业可由设备用途推断，但必须列为「待核实」。首轮只问影响方案的 2～3 组缺项；
只给「1024×600」或「做几张好看界面」不足以画主画面。页数由任务决定，不默认 3 页或 6 页。

## 1. 项目约束表

| 项 | 内容 | 状态 |
|---|---|---|
| 行业 / 应用场景 |  | proposed |
| 设备清单与位号 |  | proposed |
| 工艺关系（谁连到谁、介质） |  | proposed |
| 操作者任务（监视 / 操作 / 参数 / 处置） |  | proposed |
| 屏幕与现场（1024×600 工程画布；物理尺寸、观看距离、手套、光照） |  | proposed |
| 平台（Haiwell Cloud Scada 版本；`svgdata` 剪贴板） |  | validated |
| 交付边界（不写 `.hwdev`、不造 PLC 地址、绑定槽留空） |  | validated |
| 假设与待核实项 |  | proposed |

### 映射到项目源

```json
"context": {
  "industry": "……",
  "equipment": "……",
  "tasks": "……",
  "assumptions": "……",
  "design": { "theme": "clear-blue", "layout": "bottom-balanced", "status": "proposed" }
}
```

`equipment` / `tasks` 缺失时 `project_source.compile_source` 直接拒绝构建；`industry` / `assumptions`
缺失时 `design_plan.py` 记 warn，仍可构建但必须在交付说明里写明。

## 2. 页面与内容计划

| 页 ID | 页面名 | 主要任务 | 配方 ID | 核心模块 | 核心 / 按任务 / 可选 | 布局 | 主题 |
|---|---|---|---|---|---|---|---|
| overview | 运行总览 |  | overview |  |  | bottom-balanced | clear-blue |

每页按「操作任务 → 内容模块 → 数据与单位 → 状态 → 交互」五列展开；容量顺序是
**必须看到/操作 → 支持判断 → 装饰**，放不下就删装饰，不压缩字号和触区。

## 3. 设备关系与素材复用计划

1. 先画系统 / 设备 / 零件关系图（节点层级、父链、端口、连接介质）；
2. 逐台逐件做独立母版，机械图不含名称 / 数值 / 灯 / 文字 / 品牌 / 外部管线；
3. 复用判定看「结构 / 端口 / 角色 / 风格」，不看行业名；
4. 复用计划逐项写：沿用 / 修改 / 新增，以及影响到的页面；
5. 设备与管路一律拆件：`Shape` + `picture` + `is_part: true`，底图只留图框、卡片底色、槽位虚线。

母版尺寸与端口见 `assets/design/equipment-masters.json`。

## 4. 组件与状态契约

- 每个可点击控件 `s0` 常态 / `s1` 反馈态，同锚点同文字位置；按下即时，松开 / 取消 / 失焦 / 切页复位。
- 导航持续选中另加独立状态；按下、选中、运行、故障、权限不足、离线、数据陈旧是**不同维度**。
- 按钮 caption 属于按钮本身；数值用 `NumShowIput`，参数用输入类，位命令用 `BitSw`/`FunBtn`，导航用 `WinOpBtn`。
- 所有标题 / 页签 / 表格行 / 位号 / 单位用 `TxtBlock`，写清内容、字体、字号、字重、字色、对齐、行距、框尺寸、位置、状态。
- 颜色不是唯一通道：状态同时有文字或形状差异；正文对比度 ≥ 4.5:1，大字与图形 ≥ 3:1。
- 仪表 / 百分比填充 / 报警浏览 / 趋势在当前 15 类中**没有原生采集样本**，必须写 `deferred` + `reason`。

## 5. requirements 登记（独立于 components）

| id | page_id | role | 预期内容 | component_ids | status | reason |
|---|---|---|---|---|---|---|
| r01 | overview | reading | 调节池液位，m，2 位小数 | level_val | mapped |  |

`role` 只能取 `static / graphic / reading / parameter / command / indicator / navigation / alarm / object`；
`reading` / `parameter` / `command` / `indicator` 必须指向有候选绑定槽的原生类型（槽位仍留空）。
能力缺项写 `status: "deferred"` + 非空 `reason` + 空 `component_ids`，覆盖报告会记 `partial`。

## 6. 设计与验收记录

| 阶段 | 产物 | 状态 | 证据 |
|---|---|---|---|
| 参数与约束 | 本表 §1–§3 | proposed | 用户消息 / 项目文件 |
| 方向（代表页） | 主题 + 布局 + 一页项目源 | proposed | `design-review.json` |
| 全套页面 | 全部页面 + 覆盖报告 | proposed | `coverage.json` / `build-report.json` |
| 结构与剪贴板 | 载荷 / 回读收据 | validated | `check_skill.py` / `receipt.json` |
| 原厂粘贴 / 保存 / 编译 / 运行 | — | unverified | **未实测，不得写成已支持** |

## 7. 完成前勾选

- [ ] 行业、设备、任务、假设已填，待核实项已列
- [ ] 每页的核心模块都有对应的 `requirements` 条目
- [ ] 每枚控件都能追溯到需求，无孤立组件
- [ ] 无文字被烧进底图 PNG；无设备图形被烧进底图
- [ ] 控件已 `colors` 换色、数值框已 `frame`，预览与载荷一致
- [ ] `design_plan.py` 与 `check_project_coverage.py` 均已针对**本项目源**实跑
- [ ] 所有报告带 `native_acceptance: unverified`
