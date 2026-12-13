# 设备图鉴：关系图 → 母版 → 实例

机读资产：[equipment-masters.json](../../assets/design/equipment-masters.json)。
目标不是「画好看的设备」，而是让每台设备、每段管路在海为里都是**可单独选中、拖动、替换**的对象。

## 一、三步顺序（不能倒过来）

1. **冻结系统 / 设备 / 零件关系图**：节点 `level ∈ {system, equipment, part}`、`parent_id`、
   `ports[]`；连接写全 `from_node / from_port / to_node / to_port / medium`。
   `part` 的父必须是 `equipment` 或 `part`，父链不得成环。
2. **逐台逐件做独立母版**：一台设备一张透明 PNG，母版只含机械本体。
3. **按端口层级拼装实例**：实例与端口保持映射；标签、灯、读数另起控件，共享同一套页面绝对坐标。

先整理关系再画图形，能避免「设备画好了但管线接错口」这类返工。纯 IO / 参数任务不强制加设备插画。

## 二、六个内置母版

| id | 设备 | 尺寸 px | 端口锚点（母版内坐标） |
|---|---|---|---|
| `tank` | 储水箱 / 调节池 | 112×164 | `inlet` (10,73) / `outlet` (106,100) |
| `pump` | 离心泵 / 提升泵 | 172×112 | `suction` (9,60) / `discharge` (62,12) |
| `valve` | 阀门 / 进水电磁阀 | 96×96 | `inlet` (4,48) / `outlet` (92,48) |
| `dosing_unit` | 加药单元 | 140×160 | `inlet` (8,72) / `outlet` (132,96) / `signal` (70,4) |
| `blower` | 风机 / 振动电机 | 160×110 | `inlet` (8,55) / `outlet` (152,55) |
| `filter` | 过滤器 / 格栅 | 120×160 | `inlet` (8,60) / `outlet` (112,120) |

端口锚点必须落在母版画布内，`check_skill.py` 的 `design token + layout invariants` 逐项实算。
新增母版只需在资产里加一条并保留 `size_px` / `ports` / `geometry_layers` 三字段。

统一风格：三分之四弱透视、左上柔光、中性金属、真 alpha 背景；图鉴审阅尺寸 192–320px，
UI 缩小时有意简化细节，不把审阅图直接塞进画面。

## 三、图层分离（母版不含什么）

| 层 | 内容 | 本技能落点 |
|---|---|---|
| geometry | 设备机械本体 | `Shape` + `picture` + `is_part: true` |
| indicator | 运行 / 故障 / 离线灯 | `BitLamp` / `WordLamp`，锚点取自端口或独立槽位 |
| label | 位号、名称 | `TxtBlock` |
| readout | 流量、液位、频率 | `NumShowIput` / `DataShowIput` |
| port | 连接点 | 只作装配依据，**不画进机械图** |
| external_pipe | 设备之间的管路 | **每段单独一件** `Shape` + `is_part: true` |

母版里禁止出现：名称、数值、灯、文字、品牌、外部管线。开 / 关、运行 / 停止用两份同锚点母版，
状态灯另用原生控件；不要只改颜色冒充机械档位。

## 四、切图五检查（拆件没画坏的唯一硬证据）

1. 在 **1024×600 全透明画布**上用**页面绝对坐标**只画这一件；
2. 裁到 alpha 包围盒，`rect` 直接取同一个包围盒（不另建坐标表）；
3. 四周留 1px 抗锯齿余量，PNG 存 RGBA；
4. 逐件断言 `rect` 宽高 == PNG 尺寸、非全透明、不越出画布；
5. 全部部件按 `rect` 拼回去，与「一次性画整张 P&ID」逐像素比对，**alpha 差异必须为 0**。

`is_part` 标记不能省：没有它，`compose(include_board=False)`（「只复制控件」档）会把整张
工艺图连同底图一起丢掉。回归闸门 `device parts survive controls-only` 会构造一个底图 + 一个部件并断言。

## 五、复用判定与实例登记

复用看**结构 / 端口 / 角色 / 风格**，不看行业名：同一台提升泵在总览页和手动页是不同实例，
共享同一母版，但标签、灯、读数各自独立登记。复用计划逐项写「沿用 / 修改 / 新增」及影响页面。

实例登记最少包含：`component_id`（稳定 ASCII）、母版 id、`page_id`、`rect`、
`picture` 路径、`is_part: true`、对应 `requirements` 条目 `role: "graphic"`，
以及该实例的 `indicator` / `label` / `readout` 层组件 ID。

### 从原厂图库选图形

[图片库文件](../picture-library.md) 的内置位图库有 4694 张 PNG、787 种尺寸，按
`lookup --shape … --size … --alpha partial --color …` 可定位设备与图标候选；导出后仍按本文的
透明 PNG + `Shape` + `is_part` 规则登记实例。图库素材是**图形来源**，不替代母版的端口锚点、
状态分层与实例登记，也不改变 `deferred` 判定：没有合适图形时如实登记缺项。

## 六、诚实边界

- 设备母版是**设计资产**，不是海为原生图元库；出图靠已验证的 `Shape + <image md5file href>`。
  `HWBoard4` 装不了外部图片，不能拿它替代。
- 拖动 `Shape` 的吸附 / 网格行为、替换图片后是否保持 1:1，仍未实测。
- 若某类设备图形没有合适母版，登记 `deferred`，不要用一张整页底图顶替。

## 七、HPK 学习库对照（选图意图，不是图元来源）

[设备语义图鉴](../../assets/design/style-hpk/style-hpk-equipment-semantics.json) 从来源
61 份 SVG 全量提炼：**43 台整机 × 6 部件（258 项）、16 个工艺分组、43 个工艺编号反查**。
它的用途是给出 `picture_query` 的**检索意图**（例如「提升泵 / 阀门 / 检测仪表」），
再走 `picture_autoplace.py autoplace --apply → Shape + picture + is_part` 用原厂 PNG 出图；
来源 SVG 是浏览器内联图形，含硬编码渐变与 `var()` 换肤，**绝不注入 `svgdata`**。

主监控画面优先用状态驱动的工艺链，整机静态图只放详情 / 图鉴弹窗；部件可单独嵌入、不必整套引用。
`python scripts/hpk_design_advisor.py --source 项目/project.json` 会把实际项目里的
`picture_query` 数量与设备语义一并写进 `project_alignment`。`native_acceptance: unverified`。
