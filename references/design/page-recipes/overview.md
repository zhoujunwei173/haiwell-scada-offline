# 配方 · `overview` 运行总览

**主要任务**：确认当前对象与模式 → 读取关键工艺量并判断可信度 → 决定下一步去哪一页操作。
总览页不做参数编辑、不做点动；它只回答「现在怎么样、该不该动、去哪动」。

## 内容模块

| 优先级 | 模块 | role | 海为原生类型 | 检查 |
|---|---|---|---|---|
| 核心 | 对象与状态 | `indicator` | `BitLamp` / `WordLamp` | 每台设备一行：位号、运行/停止/故障、通信状态；颜色不是唯一通道 |
| 核心 | 关键工艺量 | `reading` | `NumShowIput` / `DataShowIput` | 数值 + 单位 + 小数位；失联标数据陈旧，不显示 0 |
| 按任务 | 主操作入口 | `command` | `FunBtn` / `BitSw` | 互斥动作成组、热区不相交、按下反馈即时 |
| 按任务 | 生产 / 任务摘要 | `static` | `TxtBlock` | 摘要文字可单独复制与改字 |
| 可选 | 设备简图 | `graphic` | `Shape` | 设备与管路逐件 `is_part: true`，不烧进底图 |
| 可选 | 诊断入口 | `navigation` | `WinOpBtn` | 目标 `page_id` 必须存在 |

数据来源、单位、量程、小数位逐项登记；未知参数标「模拟 / 待核实」，不编造值。

## 布局建议

`bottom-balanced` + `clear-blue`。状态栏 `[0,0,1024,56]`、报警带 `[0,56,1024,28]`、
导航 `[0,524,1024,76]`、主区左上 `[16,100,608,180]`、左下 `[16,296,608,212]`、
右上 `[640,100,368,244]`、右下 `[640,360,368,148]`（`[x,y,w,h]`）。

底部 6 项导航时单项宽约 `(1024-2×16-5×8)/6 ≈ 158.7px`，高 ≥ 48px。
右列 `640+368=1008` 仍在画布内但超出主区外框右沿 992，落 `rect` 前跑 `design_plan.py`
复核，不要凭目测。

## 海为落点

- 读数用 `NumShowIput`，配 `frame`（1px / 圆角 7 / 内白）与 `colors`；底图不再画同一个框。
- 状态灯 `BitLamp` 用 100×100 槽位（k=1），不要按绘制包围盒缩放。
- 标题、表头、位号、单位全部 `TxtBlock`；`WinOpBtn` 的 `textBlock` 是自闭合标签，
  写文字走补齐分支并同步 state config。
- 趋势 / 仪表 / 填充在当前 15 类中**没有原生采集样本**；总览页若需要，写 `deferred + reason`。

`requirements` 骨架（`design_plan.py --suggest overview` 可生成完整版）：

```json
{ "id": "r01", "page_id": "overview", "role": "reading", "component_ids": ["level_val"] }
```

## 内容检查

1. 什么设备、什么模式一眼可辨？
2. 读数是否可信（在线 / 陈旧 / 离线）？
3. 关键量是多少，单位与小数位是否正确？
4. 下一步该做什么，入口是否指向真实页面？
5. 有没有文字或设备被烧进底图 PNG？

## HPK 学习库对照

[五页蓝图](../../../assets/design/style-hpk/style-hpk-page-blueprints.json) 的 `overview` 条目给出
5 个字段 / 5 类控件落点 / 门禁 / 状态派生 / 空态 / `deferred` / 3 条内容检查，与本配方互补。
[4 张预览的第一张](../../../assets/design/style-hpk/style-hpk-visual-language.json) 逐条记录了
44px 状态栏、标题区 4px 竖条、6 台等距设备工艺链（`viewBox 680×292`）、2×2 指标网格、
4 步工序条与 1024×64 底部导航等视觉要点；结论是**扁平细描边风，不是伪 3D**。
状态派生一律「不猜」：读数来自已声明变量，工艺链点亮条件由相邻设备运行状态推导。
`python scripts/hpk_design_advisor.py --page overview` 打印该页完整蓝图。
`native_acceptance: unverified`。
