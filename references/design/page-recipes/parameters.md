# 配方 · `parameters` 工艺参数

**主要任务**：按工艺分组找到参数 → 在约束范围内编辑 → 确认提交结果。
参数页最容易出的事故是「读到的值」和「正在编辑的值」混成一格，以及键盘弹出遮住下一行。

## 内容模块

| 优先级 | 模块 | role | 海为原生类型 | 检查 |
|---|---|---|---|---|
| 核心 | 参数分组列表 | `static` | `TxtBlock` | 分组标题与行标签分别可编辑，不烘进底图 |
| 核心 | 编辑与约束 | `parameter` | `NumShowIput` / `WordSw` | 读取值与编辑值分开；`min/max/step`、小数位逐项登记 |
| 核心 | 提交结果 | `indicator` | `WordLamp` / `BitLamp` | 输入中 / 未保存 / 已提交 / 已应用是四个不同状态 |
| 按任务 | 身份与条件 | `static` | `TxtBlock` | 权限不足时输入框显示只读并给原因，不隐藏对象 |
| 可选 | 配方 / 传输 | `command` | `FunBtn` | 取消不写入；有后果操作需二次确认文案 |

## 布局建议

`left-process` + `graphite`。左侧导航 `[0,84,180,516]`，主区 `[180,84,844,516]`，
工艺主栏 `[196,100,620,480]`、侧栏 `[828,100,180,480]`。
参数表每行高度 ≥ 48px（触区），行距 8px；一屏放不下就分组翻页，不压缩字号到 12px 以下。

深底主题下 `recolor` 把 `#C7E1F0` 换成 `#233444`、把 `#DDDDDD` 换成 `#2B3B48`；
**禁止**把 `#FFFFFF` 作为替换键，否则白字会被一起改掉。

## 海为落点

- 输入框 `NumShowIput` / `WordSw` 加 `frame`；`NumShowIput` 属性最多（70 键），
  数值 `min/max` 边界值按 `toFixed(digits)` 估算宽度（C09 只给预警）。
- `WordSw` 的 `textBlock` 是自闭合标签，改文字必须补齐开闭对并同步
  `SymbolStateTextConfig` 各状态各语种的 `"t"`。
- 分组标题、单位、量程文字全部 `TxtBlock`；单位在控件内或独立层，二选一不重复。
- 提交状态用 `WordLamp` + `TxtBlock`，不要用同一个灯只换颜色表达四种状态。
- 配方传输 / 批量下发没有采集样本时写 `deferred + reason`。

`requirements` 骨架：

```json
{ "id": "r09", "page_id": "parameters", "role": "parameter", "component_ids": ["level_high_set"] }
```

## 内容检查

1. 每个参数的单位、量程、步长、小数位是否写全？
2. 键盘弹出时是否遮住正在编辑的对象？
3. 取消后是否回到读取值，而不是保留编辑值？
4. 权限不足时是否明确显示只读与原因？
5. 提交失败 / 超时 / 结果未知是否分别可辨？

## HPK 学习库对照

[门禁语义](../../../assets/design/style-hpk/style-hpk-gate-semantics.json) 的
`parameter-two-stage-write` 段把来源 9 条断言逐条翻成中文意图，核心是**两段式写入**：
编辑值先落在本地草稿并显示脏标记，确认后才写目标值；取消回到读取值；
门禁「自动循环停止」不满足时提交按钮禁用并给文字原因。
[五页蓝图](../../../assets/design/style-hpk/style-hpk-page-blueprints.json) 的 `parameters` 条目
列了字段、15 类控件落点、派生与空态；[工作流](../../../assets/design/style-hpk/style-hpk-workflow.json)
的 10 条生成器校验规则（部分覆盖 `deep_merge`、括号深度定位等）在写项目源时同样适用。
数值键盘在 15 类采集类型中无原生控件，仍须 `deferred + reason`。
`native_acceptance: unverified`。
