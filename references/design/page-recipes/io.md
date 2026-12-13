# 配方 · `io` IO 通道

**主要任务**：按 DI / DO / AI / AO 定位通道 → 区分基础值与有效值 → 执行并解除强制。
通道页的三种风险：把断线读成 0、把强制值当基础值、解除强制后停在 on。

## 内容模块

| 优先级 | 模块 | role | 海为原生类型 | 检查 |
|---|---|---|---|---|
| 核心 | 通道类型与对象选择 | `navigation` | `WinOpBtn` / `MutiSw` | 四类切换后表头同步变化 |
| 核心 | 通道清单 | `static` | `TxtBlock` | 位号 / 名称 / 类型 / 基础值 / 有效值逐列可编辑 |
| 核心 | 输出来源与强制 | `command` | `BitSw` / `WordSw` | auto / on / off 三态；解除强制回基础值 |
| 按任务 | 模拟量 | `reading` | `NumShowIput` / `DataShowIput` | 断线、超量程、未知单独表达，不显示为 0 |
| 可选 | 通道质量 | `indicator` | `BitLamp` / `WordLamp` | 离线 / 陈旧与正常值分开 |

## 布局建议

`left-process` + `graphite`。左侧固定通道类型导航，右侧通道表；
每行高 ≥ 48px，强制按钮与对应行同一水平带，热区不跨行（`design_plan.py` C08）。

## 海为落点

- 通道文字逐列 `TxtBlock`；`BitLamp` 只表达位状态，`WordLamp` 表达字状态，
  两者不要共用同一 ID 前缀造成归属混乱。
- 强制三态 auto / on / off 用 `BitSw` / `WordSw` + `TxtBlock` 文字，
  **不能只用颜色**；解除强制的设计变量回到 `auto`（基础值），不是回到 `on`。
- 模拟量用 `NumShowIput`，`0` / 无数据 / 无效 / 超量程 / 陈旧五种状态分别写文字。
- 变量绑定槽留空：通道地址、强制逻辑、联锁都在海为工程内另行绑定，本技能不生成。

`requirements` 骨架：

```json
{ "id": "r31", "page_id": "io", "role": "command", "component_ids": ["do_p101_force"] }
```

## 内容检查

1. 当前看的是哪一类通道、哪一个对象？
2. 强制状态是否醒目，解除后是否回到基础值？
3. 断线 / 超量程是否被误读为 0？
4. 基础值与有效值是否分列显示？
5. 强制动作是否有权限 / 条件提示，而不是无条件可执行？

## HPK 学习库对照

[布局几何](../../../assets/design/style-hpk/style-hpk-layouts.json) 的 `three_column_io` 给出
DI / DO / AI 三栏分配与最小尺寸；[门禁语义](../../../assets/design/style-hpk/style-hpk-gate-semantics.json)
的 `io-derivation-and-force` 段 9 条断言强调：**基础值与有效值分列、强制状态醒目、
解除后回到基础值、断线 / 超量程不得读成 0**，全部由状态派生而不是靠信号名正则猜。
[五页蓝图](../../../assets/design/style-hpk/style-hpk-page-blueprints.json) 的 `io` 条目列出
LED / 位号 / 强制按钮的 15 类控件落点。

一处必须如实保留的冲突：来源紧凑表格行高 24/29px 低于其 40px 声明，
本技能 C07 要求可点击控件触区 ≥48×48 且**不引用来源尺寸作为豁免**；手套 / 强振动场景
宁可滚动或拆页，见 [视觉语言](../../../assets/design/style-hpk/style-hpk-visual-language.json)。
`native_acceptance: unverified`。
