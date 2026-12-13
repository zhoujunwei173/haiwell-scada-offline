# 交互契约：网页能模拟什么，载荷里有什么

机读资产：[control-semantics.json](../../assets/design/control-semantics.json) 的 `interaction_kinds`。
**核心边界**：网页里的条件、联动、按钮反馈都是本地设计模拟，`svgdata` 载荷里**不写绑定、
不生成海为脚本、不写 PLC 地址**。变量名只是命名意图，进清单与 `variables.md`。

## 一、九种交互契约与 15 类控件的落点

| kind | 变量类型 | 海为原生类型 | 状态 | 可点击 |
|---|---|---|---|---|
| `momentary` | bit | `BitSw` / `FunBtn` | s0/s1 | 是 |
| `toggle` | bit | `BitSw` / `MutiSw` | default/selected | 是 |
| `indicator` | bit | `BitLamp` / `WordLamp` | running/stopped/fault/offline | 否 |
| `io-input` | bit | `BitLamp` / `WordLamp` | running/offline/stale | 是（选中通道） |
| `output` | bit | `BitSw` / `WordSw` | auto/on/off | 是 |
| `navigation` | — | `WinOpBtn` | default/pressed/selected | 是 |
| `parameter` | num | `NumShowIput` / `TxtShowIput` / `DataShowIput` / `WordSw` | 输入中/未保存/已提交/已应用 | 是 |
| `gauge` | num | **无** | — | 否 |
| `bar` | num | **无** | — | 否 |

`gauge` / `bar` 必须标 `deferred`：`RotateShape` / `MoveShape` 只是几何动画，
不是原生仪表或百分比填充。把需求映射到它们再计 `complete` 属于虚报。

## 二、可选字段 `design_simulation`（只被设计校验读取）

它是项目源顶层的**可选设计元数据**，不进 `pages.json`、不进会话模型、不进 `svgdata` 载荷。
`design_plan.py` 校验它；`project_source.py` 的覆盖检查与 `control_factory.py` 的组装完全不依赖它。

```json
"design_simulation": {
  "variables": [
    { "id": "start_request", "type": "boolean", "initial": false },
    { "id": "level", "type": "number", "min": 0, "max": 5, "step": 0.01,
      "initial": 2.5, "unit": "m", "digits": 2 }
  ],
  "required_features": ["momentary", "toggle", "indicator", "navigation", "parameter"],
  "interactions": [
    { "component_id": "pump_start", "page_id": "manual", "kind": "momentary", "variable": "start_request" },
    { "component_id": "to_manual", "page_id": "overview", "kind": "navigation", "target_page": "manual" }
  ]
}
```

类型口径区分：`design_simulation.variables[].type` 用 `boolean / number`（设计契约），
网页属性面板的 `components[].variable.kind` 用 `bit / num / str`（命名意图），
两者**不是同一张表**；`design_simulation` 不进会话模型、不进载荷，也不需要两者逐项对齐。

### 校验规则（fail-closed）

1. 变量 ID 匹配 `[a-z][a-z0-9_-]{0,63}`，唯一。
2. `boolean` 只能有 `id/type/initial`；`number` 必须有 `min/max/step/initial`，
   `min < max`、`step > 0`、`min ≤ initial ≤ max`。
3. 数值步长对齐：`q = (value - min) / step`，`q` 须与 `round(q)` 相差 ≤ 1e-7（`initial` 与 `max` 都查）。
4. `required_features` 必须唯一，且每个都至少被一条 `interactions` 覆盖；`gauge/bar` 不允许出现在
   已实现的 required_features 里（应走 `deferred`）。
5. 每条 interaction 的 `component_id` + `page_id` 必须指向真实组件；`kind` 必须在九种之内。
6. `navigation` 只允许 `kind + target_page`，目标页必须存在；其余 kind 必须绑定变量且类型匹配
   （`parameter` → number，其余 → boolean）。
7. 瞬时命令变量初值必须 `false`，且不能同时被 `toggle/indicator/io-input/output` 引用。
8. 同一 `component_id` 跨页出现时行为签名（kind + 变量 / 目标）必须一致。
9. `interactions` 覆盖的可点击组件必须有显式 `text`（按钮 caption 不能为空）。

## 三、交互行为验收动作

| 组件 | 可操作行为 | 验收动作 |
|---|---|---|
| 瞬时按钮 | 按下置位，松开/移出/取消/失焦/切页复位 | 按住后切页再回来，变量必须为 false |
| 保持切换 | 单击翻转并保持 | 两次点击回到初值 |
| 指示灯 / IO 输入 | 只读显示，可切换选中通道 | 断线时显示离线文字，不显示 0 |
| 输出强制 | auto / on / off 三态 | 解除强制后回到基础值 |
| 导航 | 切到目标页真实内容 | 目标页存在，不是空白占位 |
| 参数 | 键盘输入，范围 / 步长 / 正则校验 | 超范围被拒；取消后回到读取值 |
| 数值与状态联动 | 同一变量在顶栏、总览、参数页一致 | 重置后全部回到初值 |

「模拟场景」面板与最终操作导航必须分开；模拟确认报警只改确认状态，不清除故障条件。

## 四、与既有能力的关系

- 网页编辑器的「变量名 + 类型（bit/num/str）」是**命名意图**：写进模型补丁、
  `report.variables` 与 `copies/<时间戳>/variables.md`，载荷绑定槽仍留空。
- `design_simulation.variables` 是设计层的模拟变量，与原生绑定槽不是一回事，
  不要把两者对齐成同一张表，更不要据此生成 `StVar` / `WrtVar` / `SymbolVariableUsing`。
- 放开自动绑定的前提是拿到「在海为里手工绑过变量的真实控件」样本；无样本先写字段等于
  产出「看起来绑了却没绑」的载荷。

## 五、命令

```powershell
python scripts/design_plan.py --source 项目/project.json --out 项目/design-review.json
```

报告里 `design_simulation` 相关检查逐项展开；任何违反上述 9 条都记 `fail`，退出码 1。
设计层通过仍不改变 `native_acceptance: unverified`。

## 六、与 HPK 学习库的交互规则对齐

[HPK 学习库](../../assets/design/style-hpk/README.md) 的三条硬规则与本契约同向，可作策划期的
补充检查清单（不改写上面 9 条校验规则）：

- **状态派生，不猜**：DI/DO/报警都得由设备状态或语义对象绑定，禁止按数组下标对齐、禁止用信号名
  正则猜 ON/OFF；无外部信号时标静态占位而非假装有值。
- **门禁四式**：手动命令 = 手动 ∧ 自动停止；参数写入 = 自动停止；DO 强制 = 手动 ∧ 自动停止；
  复位 = 自动停止。不满足时按钮禁用并给出文字原因，只置灰不解释会被误认为死机。
- **反馈 != 执行**：来源的 `s0/s1` 只表示按下反馈，与本技能「载荷绑定槽留空」一致；
  瞬时命令的五重释放（松开 / 取消 / 失焦 / 页面隐藏 / 切页）须在网页模拟层保留。

报警确认与恢复的分离、复位不清产量，见
[报警契约](../../assets/design/style-hpk/style-hpk-alarm-contract.json)；趋势绘图区无原生落点，
见 [趋势配方](../../assets/design/style-hpk/style-hpk-trend-recipe.json)。
复核入口 `python scripts/verify_style_hpk.py`、`python scripts/hpk_design_advisor.py`；
后者把上述 20 条全局机制、54 条门禁与 7 条 `requirements` 建议编译成对**实际项目源**的
设计简报，并由 `design_plan.py` 的 `hpk_guidance` 节带进每一次审查报告。
`native_acceptance: unverified`。
