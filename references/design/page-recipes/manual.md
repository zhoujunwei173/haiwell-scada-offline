# 配方 · `manual` 手动 / 点动

**主要任务**：选择对象并切换手/自动 → 执行点动与保持动作 → 确认动作被接受与实际生效。
这一页的核心是「请求、反馈、生效」三者分开，而不是把按钮摆满。

## 内容模块

| 优先级 | 模块 | role | 海为原生类型 | 检查 |
|---|---|---|---|---|
| 核心 | 对象选择与模式 | `command` | `MutiSw` / `BitSw` | 手/自动档位必须有文字，不能只靠颜色或旋钮位置 |
| 核心 | 动作与反馈 | `command` | `FunBtn` / `BitSw` | 按住点动；松开/取消/失焦/切页停止请求；请求已发与实际生效分开 |
| 核心 | 操作条件 | `indicator` | `BitLamp` / `WordLamp` | 禁止条件在附近可见；权限不足显示只读 |
| 按任务 | 位置 / 工况 | `reading` | `NumShowIput` / `DataShowIput` | 数值单位与量程边界值逐项核对 |
| 可选 | 操作事件 | `alarm` | `TxtBlock` / `FunBtn` | 只做设计登记，不伪造已发生的成功 |

## 布局建议

`bottom-balanced` + `clear-blue`。左侧放对象与模式，右侧放动作组与条件反馈；
底部导航保持 6 项、单项 ≥ 48px 高。互斥动作（正转 / 反转、启动 / 停止）成组且热区不相交，
`design_plan.py` 的 C08 会两两实算。

## 海为落点

- 瞬时命令用 `FunBtn` / `BitSw`，设计变量初值必须 `false`，且不得兼作保持开关（交互契约第 7 条）。
- 手/自动用 `MutiSw`（三状态三份独立几何），档位文字另用 `TxtBlock`；不能只改色冒充档位。
- 条件灯用 `BitLamp` / `WordLamp`，文字原因另起 `TxtBlock`；灯与文字共享同一对象 ID 前缀。
- 所有按钮 `s0` 常态 / `s1` 反馈态同锚点同文字位置，按下即时，不等现场回执。
- 变量绑定槽留空；网页的按住 / 释放只是本地模拟，不生成海为脚本或 PLC 地址。

`requirements` 骨架：

```json
{ "id": "r07", "page_id": "manual", "role": "command", "component_ids": ["pump_sw"] }
```

## 内容检查

1. 当前选中的是哪台设备、哪种模式？
2. 按住后切页再回来，瞬时请求是否已复位？
3. 条件不满足时，按钮附近是否有可见原因？
4. 「请求已发」「对端已接收」「实际生效」是否分开表达？
5. 软件停止按钮是否被误当成安全急停？（不允许）

## HPK 学习库对照

[五页蓝图](../../../assets/design/style-hpk/style-hpk-page-blueprints.json) 的 `manual` 条目与
[门禁语义](../../../assets/design/style-hpk/style-hpk-gate-semantics.json) 的
`manual-gates`（4 条）给出硬口径：**单机命令 = 手动模式 且 自动循环停止**，
四道门禁任一不满足时按钮必须禁用并给出文字原因，只置灰不解释会被误认为死机。
[报警契约](../../../assets/design/style-hpk/style-hpk-alarm-contract.json) 的三条不变式在此页同样成立：
确认报警 ≠ 故障恢复、复位 ≠ 清零产量 / 自动启动、自动停止 ≠ 解除已有强制。
[20 条全局机制](../../../assets/design/style-hpk/style-hpk-page-blueprints.json) 里的切页保持状态、
瞬时请求释放与消息条也在蓝图内。`design_plan.py` 的审查报告默认附带 `hpk_guidance` 摘要。
`native_acceptance: unverified`。

## clear-blue 固定样式对照（默认出图口径）

本配方只规定「有哪些内容、怎么排逻辑」；**视觉一律按 clear-blue 样式库出**，不要另起一套：

- [样式库索引](../../../assets/design/style-manual-clearblue/README.md)：两个变体（A 双段头部 / B 单段深色头部）、
  文件清单、命令与判据。
- [画风规范](../../../assets/design/style-manual-clearblue/style-manual-clearblue.md)：三级按钮语义分色
  （`primary #16305A▶` / `stop #FBEDEA■` / `neutral #EAF1F7`）、卡片 8 个元素的相对落位、
  底栏 5 个等宽按钮、字号层级。
- 导航是**一个 `WinOpBtn` 装下图标与文字**（`image_face.shape="nav"` + `text_box=[0,0.52,1,0.48]`），
  图标 5 枚语义固定，报警不进导航；用 `TxtBlock` 做导航点不动。

```text
python scripts/verify_style_manual.py --source 项目/project.json.with-pictures.json
```

样式闸门与本节的内容检查不重叠：前者查"是不是这套样子"，后者查"内容是否说清楚了"。
`native_acceptance: unverified`。
