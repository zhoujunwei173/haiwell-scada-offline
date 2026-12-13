# 验收分层与未验证项

## 原则

**每一层单独记录，不互相替代**。结构自检通过不代表海为接受；剪贴板字节回读一致不代表粘贴成功；网页能显示不等于画面能运行。

| 层 | 状态 | 证据 |
|---|---|---|
| 二进制格式解析 | PASS | 37/37 载荷固定头 / 前缀 / 尾字节 / JSON 长度实算一致 |
| 编解码回环 | PASS | decode→encode 37/37 字节级 round-trip |
| 模板库完整性 | PASS | 21 份去重载荷覆盖全部 15 类原生类型 |
| 数据资产 | PASS | 44 色令牌、25 唯一 PNG、65 符号文件、36 条 MD5 校验全真 |
| 项目源与覆盖检查 | PASS | 示例源 10 项需求 `complete`、0 错误、0 孤立组件 |
| 设计约束检查 | PASS（设计层 `proposed`） | `design_plan.py` 20 项对示例源实算 `pass`；14 个故意构造的坏样本全部 fail-closed；44 份设计文件与来源 154 文件零字节重复 |
| 载荷组装 | PASS | 每页 SVG 可被 XML 解析、1024×600、`downgraded_types: []`、载荷可 decode |
| 端到端构建 | PASS | CMD/PS1 纯 ASCII、runtime 自包含、`/api/config` / `/api/identity` / `/api/check` 正常、缺令牌 403 |
| 来源技能零改动 | PASS | 现行 154 文件 SHA256 与基线逐文件一致；旧 144 文件基线保留于 `legacy`，记录宿主外部升级（114 未变 / 30 改 / 10 增，均非本技能写入） |
| 图片库索引与逐条复核 | PASS（文件层） | 7 份基础索引 / 10143 条记录；`picture_library.py verify` 从真实软件文件重算 10263 项、0 失败；8 个篡改坏样本 fail-closed；图片字节不复制进技能 |
| 系统图元库索引与逐条复核 | PASS（文件层） | 7 份资产 / 481 个唯一图元 ID；`system_symbol_library.py verify` 对真实安装文件重算 1602 项、0 失败；6 类已知例外全部登记；图元 XML 只作研究，不进载荷 |
| 语义索引与自动选型 | PASS（文件层） | 第 8 份 `semantic-index.json`：435 named / 177 context / 430 terms / 4259 visual-only；`picture_autoplace.py verify` 447 项全过；6 个篡改坏样本 fail-closed；2 命中 / 2 拒绝 / 0 凭空放图的 `autoplace` 实跑 |
| **剪贴板写入与回读** | **默认未执行** | 需显式 `--with-clipboard`；会覆盖当前剪贴板 |
| **海为接受新生成 svgdata** | **unverified** | 未实测 |
| **粘贴 / 显示 / 保存 / 重开** | **unverified** | 未实测 |
| **编译 / 下载 / 运行** | **unverified** | 未实测 |
| **变量绑定与联锁** | **不适用** | 一律留空，不生成逻辑 |

## `native_acceptance: unverified` 出现位置

`SKILL.md`、`references/validation-status.md`、`assets/platform/profile.json`、`build-report.json`、`coverage.json`、`design-review.json`、设计资产 JSON、每页 `report.json`、每份 `receipt.json`、`index.html` 醒目提示、`/api/config` 响应、`/api/copy` 返回的 `next_step`。任何新增报告不得省略该字段。

## 未验证项清单（逐项）

1. 海为是否接受「新 GUID + 模板拼接」的 `svgdata` 载荷。
2. 粘贴后控件是否显示、类型是否保持 15 类原生身份（而非降级为图片/未知对象）。
3. 只发布 `svgdata` 是否足够；真实复制还带 `DataObject` / `Ole Private Data`。
4. 生成载荷体积（示例页约 212 KB，真实最大 118 KB）是否触发限制或性能问题。
5. 多控件时每份模板都带完整 `ListSymbolLibrary` / `SymbolGroupLibrary` / `ListPictureMd5`，是否与真实工程（通常只第一个控件携带）冲突。
6. 网页改写 `textBlock` / `Txt` 后，多语言字典 `DicSymText` 保留模板值会否导致显示不一致。
7. `hwkey` 全局替换后内部一致性（symCache 的 `Hwkey`、`SymbolName`、`ID`）是否满足海为要求。
8. 保存 / 重开 / 编译 / 下载到 A10-G 真机 / 运行时行为。
9. 变量绑定槽能否在海为内逐一填写并编译通过。

## 已实测通过（2026-11-08）

- **粘贴**：整页载荷可粘进画布，15 类原生控件全部落位、可正常显示。
- **几何落位（2026-11-08，第 5 轮反馈后修）**：用户截图指出"实时指标那一排 5 个框里什么都没有，
  还是只有底图"。真因不是分层失败，而是 `adapt()` 按"片段含不含 `matrix`"选分支，
  而 `BitLamp`/`BitSw`/`MutiSw`/`Shape` 四类模板**同时**有子元素 `matrix` 和根 `<g>` 的 `translate`，
  于是改错对象、5 个灯全叠在 (399,103)。修法见 SKILL.md「几何改写只碰根 `<g>`」。
  **载荷层已实测**：293 个控件逐个核对"变换后包围盒 == rect"全部通过（15 个需要等比缩放）。
  **未实测**：海为是否按 `matrix` 的缩放分量渲染 —— 若灯变成压住邻居的大圆，说明缩放被忽略，
  改走"槽位框按 200×200 重画"的方案。
- **尺寸口径（2026-11-08 第 6 轮反馈后修）**：用户原话"你只是在这几个底图上贴了一个图片"。
  在**运行中的海为云组态软件**里选中那枚灯，状态栏读数 `类型:位显示 坐标(489,400) 宽:49 高:49`，
  槽位是 100×100 —— 灯只有一半大，居中摆着，所以看起来像贴上去的小图。
  `49 = 100 × 0.4878`，据此确定：**海为对象的上报尺寸 = `<textBlock width height>` 声明框 × 根矩阵 k**，
  不是绘制包围盒 × k（球的圆是 205×205）。修法：分母改用声明框，100×100 槽位 → `k=1`；
  同时**不再减包围盒原点**（内容会归一化进声明框，`BitSw` 的 20,40 偏移已被吃掉，再减会推出槽位）。
  见 SKILL.md「缩放分母必须是 `<textBlock width height>`」。
  **已实测**：`verify_placement.py` 新口径下 293/293 通过（全部 k=1）；`--payload` 复核总览页 67/67。
  拿 r19 旧载荷跑会报 `reported 48.8x48.8 vs rect 100x100`，与状态栏 `宽:49` 吻合 —— 这条是回归闸门。
  **仍未实测**：`k=1` 时海为把 205×205 归一化进 100×100 框属编辑器内部行为，无官方说明；
  粘贴后若灯变成压住邻居的大圆，说明不归一化，需改走 205×205 槽位方案。
- **粘贴后的状态（2026-11-08 现场反馈）**：整页粘完，用户看到"还是一张底图、不是可编辑控件"。
  实查三次：载荷无 `dasharray`/`FF4500`、底图 PNG 无橙红像素、截图里聚类出 41 个独立橙红虚线框
  （每个控件一个选中框）。结论是**全选态造成的错觉**，符号确为独立对象；底图那枚 1024×600 `Shape`
  在最底层。对策：三档复制（整页 / 只控件 / 只底图）+ 交付文档写明 Esc 取消全选。
  **不要**因此把"整页粘贴"当成分层失败去改载荷结构。
- **字体归属**：模板文字默认 `宋体/SimSun`，底图是微软雅黑，同字号下宋体更宽，导致相邻文字压字。
  现写入 `font-family="微软雅黑" / fonten="Microsoft YaHei"` 并同步 `SymbolStateTextConfig` 的 `f`/`fe`。
  **未验证**：海为端是否真的按该字段换字体（需现场看一眼字形）。
- **底图**：`Shape` + `<image md5file href>` 载荷粘贴后底图正常出图（4 页各自命中正确 md5）。
  `HWBoard4` 不行 —— 见 control-types 第 4 节，四种写法实测全部只画占位。
- 反推方法：`tools/read_clip.py` 读取剪贴板里的真实控件 → 解码 → 比对字段差异。
  遇到"某属性怎么填都不生效"时，优先让宿主软件自己产出一份，而不是穷举猜测。
- **单控件复制**（编辑器层，真实浏览器点击）：`selection: [id]` → 载荷 `control_count = 1`，
  BitSw 46,792 B，剪贴板回读一致，SHA 有值。画布角标与清单按钮两处入口都实测过。
  变量名 patch 走 `/api/model` 回传、清单显示、`report.variables`、`variables.md` 四点一致。
  **未验证**：单控件载荷粘进海为后的落点与外观（通道与整页相同，仍建议实机粘一次）。
- **文字（2026-11-08 现场事故后修）**：`画面操作按钮` 粘进海为是空壳绿块。原因是 `WinOpBtn`
  的 `<textBlock/>` 自闭合，旧实现只匹配成对标签，静默失配且不报错。现改为自闭合补齐 + 同步
  `SymbolStateTextConfig` 各状态各语种的 `"t"`，53 个控件逐个核对一致。
  **未验证**：海为端按哪一处渲染（`<textBlock>` 内容还是 state config），需实机复测一次。

- **设备/管路拆件（2026-11-08 r22 实测）**：23 件部件（13 段管路 + 10 台设备）各装一个
  `Shape`；载荷 `sym-type` 计数 `TxtBlock 52 / Shape 24 / BitLamp 5 / WinOpBtn 5 / NumShowIput 4`，
  `<image>` 共 24 个；逐件核对 `<image>` 宽高与 `matrix` 原点 == `rect`，**24/24 通过**；
  23 张部件按 rect 拼回，与整张 P&ID 逐像素比对 **alpha 差异 0**（无损）。
  「只复制控件」保留 23 件、只丢底图（89 控件 / 6,324,434 B）。
  **未验证**：海为里拖动 `Shape` 的吸附/网格行为、替换图片后是否保持 1:1。

- **数值框边框 `frame`（2026-11-09 r28 实测，设计层 + 载荷层）**：16 个 `NumShowIput`
  各带 1px 边框（`#B4C7DC` / 圆角 7 / 内白）。载荷实测：每个带 `frame` 的控件在
  `sign="svg"` 段内**恰好 2 个 `rect`**（外层 100×100 rx=7 边框色、内层 98×98 rx=6 白），
  四页边框色计数与 `frame` 控件数逐页精确对齐（4/4、8/8、4/4、0/0）。
  闸门 `check_skill.py::framed value boxes carry a border` 断言填充/内缩/圆角，
  并验证 `frame.width=0` 被拒；当次 `ALL_PASS 112/112`（设计能力纳入后全量自检为 177/177，项数以当次输出为准）。
  **为什么不是 `stroke`**：技能内 48 个 `rect`/`path`/`circle` 的 `stroke` 全为 `none`，
  `stroke-width` 零出现——描边是一条这套渲染器从没走过的路径。
  **未验证**：运行态是否用 `HWBackColor` 重绘整块背景盖掉边框；
  `SymbolStateMd5Config` 的两个缓存哈希未更新（内部算法，明文拼法反推不出）。
  兜底方案：透明中空边框 PNG + `Shape` 叠在控件之上（图片路径已由 23 件设备验证）。

## 一条可复用的排查套路

载荷"生成成功"不等于控件完整。字符级改写里最容易静默失配的三处：
自闭合标签、属性是"空字符串"而不是缺失、以及同一语义写在两处（`textBlock` 与 state config）。
**只要宿主软件里能看到一个"比预期少东西"的控件，先怀疑改写没命中，而不是怀疑宿主不兼容。**

## 建议的人工验收顺序

1. 用 `--allow-copy` 构建示例项目，网页点「检查结构」确认报告。
2. 在海为里**新建空白画面**（不要拿正在用的工程冒险），点「复制当前页控件」→ `Ctrl+V`。
3. 记录：是否出现对象、对象数量、类型名、位置、文字、配色、是否有报错弹窗。
4. 保存 → 重开 → 编译 → 下载到测试屏运行，每步单独记录。
5. 任一步失败，保留 `copies/<时间戳>/` 全批次作为证据，回到模板层面排查，不要在结论里写「部分支持」。

## 已知风险与取舍

- **不做未经验证的删减**：明知多控件载荷偏大、符号库重复，仍保留原样，因为删 `ListSymbolLibrary` 属于未验证的结构改动；风险显式登记优于隐式猜测。
- **不伪造绑定**：`names` 模式会引入未解析的工程身份，本技能只提供 `unbound`。
  属性面板的「变量名」是**命名意图**（清单 / 报告 / `variables.md`），不写 `StVar` / `WrtVar` /
  `SymbolVariableUsing`。要放开这条，必须先拿到"在海为里手工绑过变量的控件"样本，
  确认 `SymbolVariableUsing` 的登记结构与变量名解析方式；无样本而先写字段，等于产出"看起来绑了却没绑"的载荷。
- **不覆盖剪贴板**：默认自检不写剪贴板，避免打断用户正在进行的组态操作。
- **不承诺任意 HTML 转换**：只有 `haiwell-project/1.0` 的显式组件才会进入载荷；复杂 HTML 效果需逐项登记为 deferred。

## 图片库文件学习（2026-11-10）

新增一层**原厂素材索引**，来源与上面的借鉴链路无关，直接从本机软件文件全量解析：
`Scada.Develop.Symbol.dll` 内嵌 4694 张 PNG、3 份 `.sym` 矢量图库共 126 符号、
`GraphCache` 3 份库文件、80 份 `SystemWindow/*.hwExport`、`ImageCache` 4843 张顶层缓存
与 371 张符号预览（缓存计数以当次 `scan` 为准）。详见 [图片库文件](picture-library.md)。

| 验收层 | 状态 | 证据 |
|---|---|---|
| 四类文件的格式、数量、字段、内容寻址规则 | PASS（实算） | `picture_library.py scan` + 7 份基础索引（缓存变化后已重建） |
| 索引逐条与磁盘实际文件一致 | PASS（10263 项） | `picture_library.py verify [--deep] --report` |
| 官方 `<image md5file href>` 写法与 `Shape` 路径一致 | PASS（取证） | 867 个 `windowDocumentPicture` 记录 |
| 名称与 PNG 字节的关联方向（名称在图片之前） | PASS（文件层） | 前 16 条多语言名称与 15 类原生控件 + 图片面板逐一对齐；447 项语义复核 |
| 自动选型：命中 / 拒绝 / 导出字节 / 写回不覆盖 | PASS（文件层） | `check_skill.py` 的 `picture autoplace logic` 冒烟；提升泵 / 阀门命中，`HWBoard4` 与臆造词拒绝 |
| 索引、语义索引与两个 CLI 随 `runtime/` 离线可用 | PASS | `check_skill.py --with-import` 端到端闸门，portable runtime 内实跑图库与语义检索 |
| 导出图片粘贴后的显示 / 保存 / 重开 / 编译 / 下载 / 运行 | **unverified** | 未做真实导入；沿用全局验收边界 |

索引只描述文件，不复制图片字节进技能、不修改源文件；换机器、软件升级或缓存变化后必须 `scan` 重建 7 份基础索引、`build` 重建语义索引，再 `verify` 复核。自动选型通过只证明 PNG 是真实原厂字节且引用写法自洽，不代表海为接受该名称的语义。

## 系统图元库学习（2026-11-11）

新增**图元定义层**，与上面的位图索引互补：DLL 内嵌 14 个官方分类组（421 条声明 / 420 唯一 ID）、
DLL 内 434 条序列化面板图元、磁盘 3 份 `.sym` 共 126 枚、`shape.xml` 5 组 72 条路径，
去重后 481 个唯一图元 ID。详见 [系统图元库](system-symbol-library.md)。

| 验收层 | 状态 | 证据 |
|---|---|---|
| 四类载体的字节、分类树、三语名称、几何、配色锚点、参数声明 | PASS（实算） | `system_symbol_library.py scan` + 7 份资产 |
| 逐条与磁盘实际安装文件一致 | PASS（1602 项） | `system_symbol_library.py verify --verbose --report` |
| 6 类已知例外如实登记、不伪造结构 | PASS | `library-map.json` 的 `known_exceptions` 与 `regex_vs_xml` |
| 图元 XML 注入 `svgdata` 后的粘贴 / 显示 / 保存 / 重开 / 编译 / 下载 / 运行 | **unverified** | 未做真实导入；本层不生成载荷、变量绑定或脚本 |

## 载荷级两道闸门（2026-11-19 学进技能）

现场两轮反馈（「文字覆盖 / 超出边框」与「复制进组态以后有个黑框」）都不是配色或排版问题，
而是 **单位** 与 **图层** 问题；两者在浏览器预览里都看不出来，所以各自配了一道载荷级闸门。
逐条来龙去脉见 [现场教训台账](field-lessons.md) L4 / L6 / L7。

| 闸门 | 判据 | 实算方式 | 位置 |
|---|---|---|---|
| **C25** 模板残层 | 控件用到的模板带 `<g sign="svg" state-count="…">` 且类型需要图形 → fail | 逐份解码 21 份模板，数 `sign="svg"` 层里的 `state-count` | `design_plan.py` / `payload_audit.audit_layers` |
| **C26** 文字实测 | 墨迹比 rect 宽或高 > 2px，或两条文字墨迹相交 > 1.5px → fail | 真实中文字体按 `fs × 1.333` 逐条量 `getbbox` | `design_plan.py` / `payload_audit.audit_text` |
| `symbol layer map` | 脏模板集合固定（7 份）、替换路径模板必须干净、compose 出的载荷 0 残层 | `check_skill.py` | 自检汇总闸门 |
| `text ink fit gate` | 示例源 0 溢出；故意写长的样本必须被拒 | `check_skill.py` | 自检汇总闸门 |

交付前的人工命令（退出码 0 才算过）：

```text
python scripts/payload_audit.py --source 项目/project.json
```

`warn` 只出现在「本机没有中文字体」或「找不到模板目录」两种环境问题，需要人工确认后写进交付说明；
它不代表画面合格。仍然 `native_acceptance: unverified`：闸门只保证「按已知规则不会犯这两个错」，
不保证海为端接受这份 `svgdata`。
