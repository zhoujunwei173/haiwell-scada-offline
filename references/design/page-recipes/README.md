# 页面配方索引（6 类）

机读版：[page-recipes.json](../../../assets/design/page-recipes.json)（`--suggest <id>` 直接输出模块与需求骨架）。
配方是**内容起点**，不是固定页面：页数、模块、布局、色调都可改；模板不适用就扩充模板，
不删业务来套模板。

| 配方 | 主要任务 | 建议布局 | 建议主题 | 文件 |
|---|---|---|---|---|
| `overview` | 看状态、读关键量、决定下一步 | bottom-balanced | clear-blue | [运行总览](overview.md) |
| `manual` | 选对象、切模式、点动与确认反馈 | bottom-balanced | clear-blue | [手动 / 点动](manual.md) |
| `parameters` | 找参数、按约束编辑、确认提交 | left-process | graphite | [工艺参数](parameters.md) |
| `alarms` | 区分实时/历史、定位、确认 | top-metrics | warm-grey | [报警与事件](alarms.md) |
| `io` | 定位通道、区分基础值/有效值、强制与解除 | left-process | graphite | [IO 通道](io.md) |
| `maintenance` | 核对设备信息、连接诊断、按权限维护 | top-metrics | warm-grey | [维护与诊断](maintenance.md) |

## 五条共性规则

1. 每页先写「操作任务 → 内容模块 → 数据/单位 → 状态 → 交互」五列，再挑控件。
2. 核心模块优先，按任务模块次之，装饰最后；放不下删装饰，不压缩字号和触区。
3. `role` 只能取 `static / graphic / reading / parameter / command / indicator / navigation / alarm / object`，
   与 `scripts/project_source.py` 的 `ROLES` 同一张表。
4. 每个模块都要在 `requirements[]` 里**独立登记**；缺原生类型的模块写 `deferred + reason`。
5. 坐标：资产 slots 是 `[x,y,w,h]`，项目源 `rect` 是 `[l,t,r,b]`；换算 `r=x+w, b=y+h` 后
   用 `design_plan.py` 实算越界与热区重叠。

## 状态与检查

配方全部 `version: 1.0.0 / status: proposed`。新增配方只需在 `page-recipes.json` 增加一条
并补一份同名 md；`check_skill.py` 会逐项展开校验它的 `role`、推荐类型与 deferred 标记。
配方通过 ≠ 海为渲染通过，报告一律带 `native_acceptance: unverified`。

**补充参考（不替换上面 6 类配方）**：[HPK 五页蓝图](../../../assets/design/style-hpk/style-hpk-page-blueprints.json)
来自外部技能的运行总览 / 手动 / 参数 / IO / 维护五页，逐页给出字段、15 类控件映射、
门禁、状态派生、空态与 `deferred`；另有 20 条全局机制（命令门禁、两阶段写入、强制三态等）。
它是 `reference_only` / `adapted_from_source` 的证据，取内容时用本目录的 `role` 与
`ROLES` 口径重新登记，不能直接照搬网页组件或把浏览器行为计为原生能力。

**每份配方末尾都有一节「HPK 学习库对照」**（2026-11-12 第三轮补齐），写明该页对应的
蓝图条目、门禁语义段落、视觉要点与必须如实保留的冲突，不是统一套话。
`python scripts/design_plan.py --suggest <配方>` 的输出带 `hpk_reference`；
`python scripts/design_plan.py --source 项目/project.json --out 设计审查.json` 的报告带
`hpk_guidance` 摘要；`python scripts/hpk_design_advisor.py --page <蓝图 id>` 打印单页完整蓝图。
注意 HPK 蓝图只有 5 页，`alarms` 是本目录第 6 份配方，内容由
[报警契约](../../../assets/design/style-hpk/style-hpk-alarm-contract.json) 单独承载。
