# 配方 · `maintenance` 维护与诊断

**主要任务**：确认设备与软件信息 → 查看连接诊断 → 按权限执行维护动作。
这一页最容易造假：把未知周期写成标准值、把未跑的检查写成「通过」。

## 内容模块

| 优先级 | 模块 | role | 海为原生类型 | 检查 |
|---|---|---|---|---|
| 核心 | 系统设备信息 | `static` | `TxtBlock` | 型号、版本、位号写实际值；未知写待核实，不编造 |
| 核心 | 连接诊断 | `indicator` | `BitLamp` / `WordLamp` | 通信质量与设备状态分开；不显示伪成功 |
| 按任务 | 维护项目 | `static` | `TxtBlock` | 周期未知时不虚构标准值 |
| 可选 | 会话与权限 | `indicator` | `WordLamp` | 权限不足显示只读与原因 |
| 可选 | 事件辅助 | `alarm` | `TxtBlock` / `FunBtn` | 导出 / 复位等动作只登记，不生成脚本 |

## 布局建议

`top-metrics` + `warm-grey`。顶部指标行放连接质量摘要，内容区左列放设备信息表、
右列放诊断与维护项；导航与总览保持同一套 6 项顺序，避免跨页位置漂移。

## 海为落点

- 信息表逐行 `TxtBlock`；不要为了「整齐」把整块表做进底图 PNG。
- 连接诊断灯 `BitLamp` + 状态文字 `TxtBlock`；离线 / 陈旧 / 正常三种都有文字。
- 维护动作 `FunBtn` 带 `s0/s1` 与二次确认文案；本技能不生成导出 / 复位脚本。
- 未跑过的检查一律写 `not_checked`，不能写 `pass`；`native_acceptance: unverified`
  必须在报告里保留。

`requirements` 骨架：

```json
{ "id": "r41", "page_id": "maintenance", "role": "indicator", "component_ids": ["comm_quality"] }
```

## 内容检查

1. 版本号 / 型号是否可与现场铭牌核对？
2. 连接失败能否定位到具体对象，而不是只亮一盏灯？
3. 未知维护周期是否写成待核实？
4. 是否存在「未验证却标成已通过」的检查项？
5. 报告是否带 `native_acceptance: unverified`？

## HPK 学习库对照

[门禁语义](../../../assets/design/style-hpk/style-hpk-gate-semantics.json) 的 `maintenance` 段
6 条断言逐条给出中文意图；[模块边界](../../../assets/design/style-hpk/style-hpk-modules.json)
列出**四项必须声明的边界**（不连 PLC / 位号不是 PLC 地址 / 设计数据待核实 /
软件启停不可替代安全回路）与 `not_done_is_not_pass` 清单——10 寸实机触控、手套操作、
强光可读性、内核兼容、全组合视觉复核、现场通信与厂商导入**都属未做，不得写成已通过**。
[五页蓝图](../../../assets/design/style-hpk/style-hpk-page-blueprints.json) 的 `maintenance` 条目
给出字段、控件落点与空态写法。`design_plan.py` 的审查报告默认带 `hpk_guidance`，
把这些边界逐条送进实际项目复核。`native_acceptance: unverified`。
