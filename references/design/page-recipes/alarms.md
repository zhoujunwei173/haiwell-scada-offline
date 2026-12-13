# 配方 · `alarms` 报警与事件

**主要任务**：区分当前报警与历史报警 → 定位报警对象与优先级 → 确认报警而不误清故障。
「确认」只改变确认状态，不清除故障条件，这条必须在设计里体现出来。

## 内容模块

| 优先级 | 模块 | role | 海为原生类型 | 检查 |
|---|---|---|---|---|
| 核心 | 当前 / 历史范围 | `navigation` | `WinOpBtn` / `MutiSw` | 实时与历史是两个独立范围，不能共用一个未标注的开关 |
| 核心 | 报警表 | `static` | `TxtBlock` | 时间 / 对象 / 描述 / 优先级 / 活动 / 确认 / 恢复 七列逐项登记 |
| 核心 | 报警详情 | `indicator` | `WordLamp` / `BitLamp` | 选中行与详情指向同一对象 |
| 按任务 | 筛选与确认 | `command` | `FunBtn` | 模拟确认只改确认状态，不清除故障条件 |
| 可选 | 趋势 / 历史曲线 | `graphic` | **无** | `deferred + reason`；不得映射到 `MoveShape` / `RotateShape` 后计完成 |

## 布局建议

`top-metrics` + `warm-grey`。顶部导航 `[0,80,1024,60]`，指标行 `[16,150,992,140]`，
内容区 `[0.24,1.0]` 归一化高度；指标卡容量下限 `180×80px`，放不下减卡片数，不压字号。

报警色只用 `warning` / `fault` 两个语义槽，并**同时**配文字或形状；
`warm-grey` 的 `fault` 为 `#C62828`，不要拿橙黄当故障色。

## 海为落点

- 报警表 / 详情 / 筛选在 15 类采集类型里没有「报警浏览」原生控件：
  用 `TxtBlock` 逐列登记内容、`FunBtn` 做确认动作，并在需求里如实写明
  「原生报警浏览能力 deferred」。
- 七列表头与每行文字各自 `TxtBlock`；不要把整张表画进底图 PNG。
- 确认按钮 `s0/s1` 同锚点；确认后只更新「已确认」文字与状态灯，故障灯保持。
- `requirements` 里的 deferred 条目：

```json
{ "id": "r21", "page_id": "alarms", "role": "graphic", "component_ids": [],
  "status": "deferred", "reason": "无原生趋势/报警浏览控件采集样本；仅以文字与按钮登记内容" }
```

## 内容检查

1. 实时与历史范围是否可区分？
2. 活动报警是否可被确认，确认后故障是否仍在？
3. 空列表时是否有明确的空态文字（不是空白区）？
4. 时间是否写清时区与来源？
5. 有没有把几何动画图形虚报成原生趋势控件？

## 补充：HPK 报警状态机契约

完整的数据契约、状态迁移、界面结构与海为落点见
[HPK 学习库 · 报警契约](../../../assets/design/style-hpk/style-hpk-alarm-contract.json)，
总览见 [画风与交互规范](../../../assets/design/style-hpk/style-hpk.md)。本配方与它是**互补**关系，
不冲突；以下几条是落到项目源时最容易漏掉、必须逐项核对的：

1. **活动报警必须由状态派生**：`trigger:{device:'<id>',state:'fault'}`，设备进入该状态才成为
   活动报警；`trigger:null` 的条目只是报警字典，永不触发。未被任何报警引用的设备注入故障不产生
   报警，这是正确行为，不要当缺陷修。
2. **确认 != 恢复**：确认只写确认状态，活动报警仍在、报警徽标仍在、对话框保持打开；
   故障条件消除后才离开活动列表。来源模板**没有持久化历史报警表**，不得把报警字典冒充历史记录。
3. **复位 != 清零产量、!= 自动启动**：复位只清故障与确认状态，并要求自动循环已停止。
4. **计数联动**：标题徽标、操作区报警按钮计数、DO `@alarm` 三者必须来自同一个活动报警集合，
   不能各写一份常量；这正是「IO 与报警只是装饰」的典型断点。
5. **门禁与反馈分离**：报警查看常显无门禁；确认按钮 `s0/s1` 只表示按下反馈，不得冒充故障已消除。
6. **静态占位如实标注**：无外部信号的报警源标 `*` 并注明「需外部信号，静态占位」，不假装有值。

曲线图 / 趋势页的对应配方见
[HPK 趋势配方](../../../assets/design/style-hpk/style-hpk-trend-recipe.json)：
来源技能没有趋势实现，本库按可迁移方法论重写新增，绘图区照旧 `deferred + reason`，
证据等级 `adapted_not_in_source`，`native_acceptance: unverified`。

复核：`python scripts/verify_style_hpk.py`；`python scripts/scan_style_hpk_gaps.py`；
`python scripts/hpk_design_advisor.py --source 项目/project.json`（会把报警契约、趋势 `deferred`
与本项目 `requirements` 实际登记情况一起对齐展开）；`python scripts/check_skill.py`。
设计审查报告 `design-review.json` 默认带 `hpk_guidance` 摘要。
