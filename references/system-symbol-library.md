# 系统图元库：Haiwell Cloud Scada Designer 官方图元定义的全量学习结果

本文记录对本机 **Haiwell Cloud Scada Designer 3.50.1.19** 系统图元库的全量解析（不抽样），
以及把这些**图元定义**接进本技能的可复现方法。所有数字由
`scripts/system_symbol_library.py` 对磁盘真实文件逐份重算，`verify` 逐项复核
（当前实测 **1602 项全部通过**）。

**首要结论**：软件界面里的「图元库 / 图库管理器」不是一个文件，而是**四类互补载体**。
此前 `assets/platform/picture-library/` 的 8 份索引描述的是**位图字节与使用证据**；
本文这一层描述的是**图元定义本身**——分类树、三语名称、几何、配色锚点、变量/事件/脚本声明。
两者互补，不能互相替代，也不能互相冒充。所有报告一律带 `native_acceptance: unverified`。

## 一、四类载体与实测计数

| 层 | 真实文件 | 形态 | 全量计数 |
|---|---|---|---|
| `embedded` | `Scada.Develop.Symbol.dll` 内嵌 | 14 个 `<symbols>` XML 分组块，共 2,911,517 B | **421** 条顶层 `<symbol>` 声明 / **420** 个唯一 ID |
| `panel` | 同一个 DLL | .NET `SymbolViewerGroup` 序列化记录，每条是独立 `<symbol>` XML | **434** 条记录 / **434** 个唯一 ID，433 条 XML 合法 |
| `disk` | `Resources/ShapeSymbols/VectorDiagrams/*.sym` | 3 份 UTF-8 BOM XML | **126** 枚符号 / 126 个唯一 ID |
| `primitive` | `Resources/shape.xml` | 5 组纯 `<path>` 几何 | **72** 条路径，`d` 合计 75,923 字符 |

三源 ID 去重后 **481 个唯一图元**（`catalog.json`），加上 72 条形状路径共 553 个图形定义。
`VectorDiagrams/index.xml` 声明 4 组（`safetysign` / `other` / `buttonsign` / `test`），
其中 `test.sym` 实际缺失，索引如实记为 `vector_index_missing: ["test"]`，不补造数据。

### 1.1 DLL 内嵌的 14 个官方分类（四语：zh-cn / zh-tw / en / portuguese）

| # | 中文组名 | English | 声明数 |
|---|---|---|---|
| 0 | 仪表·游标 | Instrument·Cursor | 17 |
| 1 | 罐体 | Tank | 26 |
| 2 | 无痕·管道 | Traceless·Pipe | 30 |
| 3 | 有痕·管道 | Trace·Pipe | 30 |
| 4 | 高级控件 | Advanced controls | 47 |
| 5 | 电机·扇叶 | Motor·Blade | 37 |
| 6 | 形状·面板 | Shape·Panel | 31 |
| 7 | 环境·自然 | Environment·Nature | 16 |
| 8 | 标记·符号 | Sign·Symbol | 27 |
| 9 | 日常·其它 | Daily·Other | 81 |
| 10 | 安全·标志 | Safety·Sign | 31 |
| 11 | 电气·符号 | Electrical·Symbol | 31 |
| 12 | 功能元件 | Functional components | 16 |
| 13 | 布局控件 | Layout controls | 1 |

`高级控件` 组内另有 2 个**嵌套子图元**（`Store_Data` / `Preparation`），单独登记在
`nested_declarations`，不重复计入 421 条顶层声明。

### 1.2 磁盘 3 组与基本形状 5 组

| 磁盘文件 | 组名 | 符号数 | 与 DLL 内嵌库的关系 |
|---|---|---|---|
| `buttonsign.sym` | 按钮·图标 | 17 | 仅 3 个 ID 与 DLL 重合，14 个 `HWButtonSymbol*` 为本文件独有 |
| `other.sym` | 日常·其它 | 78 | 77 个 ID 与 DLL 重合 |
| `safetysign.sym` | 安全·标志 | 31 | 31 个 ID 全部与 DLL 重合 |

`shape.xml` 的 5 组是另一套路径库：音乐 10、动物 9、自然 30、箭头 16、横幅 7，
共 72 条 `<path>`，其 ID 与 481 个图元 ID **零重合**。

## 二、字段字典：`study_symbol` 对每一枚图元记录什么

每枚图元都用 `xml.etree.ElementTree` 解析，按**原始字节片段**（expat `CurrentByteIndex`
给出的起止偏移）计算 SHA256，不使用重新序列化的 XML。记录字段：

| 字段 | 内容 |
|---|---|
| `id` / `title` / `title_zh_cn` / `title_zh_tw` / `title_en` | 官方三/四语名称 |
| `attributes` / `attribute_keys` | 该图元出现过的**全部**属性名与根属性值 |
| `version` / `append_mode` / `sym_type` / `flags` | `v`、`appendMode`（多为 `directAppend`）、`sym-type`、`favorite` / `isAbandon` / `symbolSize` |
| `tag_counts` / `element_count` | 全部子元素标签计数（全量，非抽样） |
| `localids` / `colors` / `color_words` | 配色锚点与十六进制/命名色清单 |
| `hwsymbols` / `variables` / `events` / `scripts` / `groups` / `properties` | 原生运行时声明的**原始属性字典**（研究报告用，不用于生成） |
| `geometry` | `d` 条数/字符数/逐条 SHA256、SVG 命令计数、几何元素计数、`viewBox`、`image` 的 `md5file` |
| `text_blocks` / `state_refs` / `xml_ok` / `xml_error` | 文本块、状态引用、解析状态 |

全量汇总（981 条声明记录，其中 980 条 XML 合法）：23,093 个元素、2,019 个 `property`、
1,185 个 `script`、623 个 `group`、280 个 `variable`、198 个 `event`、203 个 `textBlock`、
1,547 条 `path@d`（308,621 字符）、313 种十六进制色值。
`localid` 高频锚点为 `one1`(236) / `one2`(216) / `HWSymbolChange1`(145) /
`HWSymbolChange2`(142) / `st`(110) / `HWSafetyType1..4` 系列。

## 三、关键发现

1. **15 类原生控件的原始定义找到了**。`panel` 层前 16 条依次是
   `BitLamp` 位显示、`BitSw` 位设定、`WordLamp` 字显示、`WordSw` 字设定、`MutiSw` 多状态切换、
   `NumShowIput`、`TxtShowIput`、`DataShowIput`、`FunBtn`、`WinOpBtn`、`BomOpBtn` 配方操作按钮、
   `Shape`、`TxtBlock`、`MoveShape`、`RotateShape`、`HWBoard4`。
   前 15 个与本技能 `control-map.json` 的 15 类逐一对齐；多出的 `BomOpBtn` 不在已采集模板内。
   这解释了技能语义索引「前 16 个名称与 15 类控件对齐」的证据来源。
2. **`sym-type` 是控件族标签，不是图元名**。434 条面板记录有 370 个不同 `sym-type`；
   其中 **79 条**落在 15 类控件族内（`BitSw` 32、`BitLamp` 30、`Shape` 5 等），
   说明大量外观不同的开关/指示灯共用同一原生控件类型。`catalog.json` 的
   `native_control` 字段表示这一归类，**不表示**该图元等于 21 份 `svgdata` 模板之一。
3. **磁盘 `.sym` 与 DLL 内嵌库是不同版本/不同用途的副本**：126 枚中 111 枚与 DLL 重合，
   15 枚只存在于磁盘（14 个按钮图标 + `HWNut1`）。因此「按钮·图标」这一类必须走磁盘文件，
   单靠 DLL 会缺件。
4. **两套计数口径不可混用**。旧的 `semantic-index.json` 用正则 `<symbol id=` 统计 DLL，
   得到 422 条 / 419 唯一 ID；XML 解析的权威口径是 421 条 / 420 唯一 ID。差异来自：
   注释/脚本正文里的 2 处字面假匹配（`HWChannel1`、`HWLayOutTable`），
   以及 1 条 `id` 不在首属性的真实声明（`InfoInputBox`）。
   `library-map.json` 的 `regex_vs_xml` 字段把两种口径同时登记，便于对照。
5. **6 类已知例外全部登记，不静默丢弃**：注释/脚本假匹配 2、`id` 非首属性 1、
   组内重复 ID 1（`HWLayOutTable`）、嵌套子图元 2、面板记录 XML 不合法 1（`HWMediaPlayer`）、
   `index.xml` 缺文件 1。不合法的 `HWMediaPlayer` 仍按原始字节登记 SHA256 与偏移，
   只是 `xml_ok: false`、无结构字段，绝不伪造结构。

## 四、与既有 8 份图库索引的关系

| 既有资产 | 回答的问题 | 本层是否替代 |
|---|---|---|
| `builtin-bitmaps.json`（4694 PNG） | 有哪些**图片字节**可用、MD5/尺寸/透明度/主色 | 否 |
| `semantic-index.json`（A/B/C/D 四级证据） | 哪张 PNG 可以**证明**是某设备，能否自动放置 | 否 |
| `system-windows.json`（80 窗口） | 官方系统窗口怎样引用图片 | 否 |
| **本层 `system-symbol-library/`** | 图元**叫什么、属于哪个组、由什么几何/配色锚点/参数构成** | 新增维度 |

生成 HMI 画面时的默认链路**不变**：仍用 `picture_query` →
`picture_autoplace.py autoplace --apply` → 设计审查 → 同源构建。
本层的用途是**选型与命名参考**（例如按「罐体 / 无痕·管道 / 安全·标志」找官方分类词、
按 `localid` 参考官方换色锚点、按 `sym-type` 判断该外观走哪类原生控件），
以及 `export` 取一枚真实图元 XML 做研究对照。

## 五、机读资产（7 份，随技能分发）

| 文件 | 记录数 | 内容 |
|---|---|---|
| `library-map.json` | — | 源文件 SHA256、分类树、计数、ID 集合代数、双口径差异、6 类例外、边界 |
| `embedded-groups.json` | 14 组 / 421 枚 | DLL 内每组的字节偏移、SHA256、四语名称、每枚图元完整结构 |
| `panel-symbols.json` | 434 条 | 面板图元的 DLL 偏移、序列化键、`sym-type`、结构、解析状态 |
| `disk-vector-symbols.json` | 3 组 / 126 枚 | 磁盘 `.sym` 每枚图元的字节与结构 |
| `shape-primitives.json` | 72 条 | 5 组 `<path>` 的完整 `d` 字符串、命令统计、SHA256 |
| `catalog.json` | 481 个 | 按 ID 去重的合并目录：多语标题、来源、控件族、几何与配色汇总 |
| `manifest.json` | 6 份资产 | 每份资产的字节数 / SHA256 / 记录数与 6 个源文件 SHA256 |

原始 XML 字节**不复制进技能**；`export` 按偏移从真实安装文件切出，附 SHA256 回执。

## 六、命令与复核

```powershell
# 换机器或软件升级后：从真实文件重建全部资产
python scripts/system_symbol_library.py scan

# 逐项复核（默认输出汇总；--verbose 逐项打印；--report 写全量明细 JSON）
python scripts/system_symbol_library.py verify --report 项目/symbol-verify.json --verbose

# 检索：--query 同时匹配 ID / 三语标题 / 官方分类名 / sym-type；也可按分类与控件族精筛
python scripts/system_symbol_library.py lookup --query 罐
python scripts/system_symbol_library.py lookup --group 安全·标志 --limit 40
python scripts/system_symbol_library.py lookup --sym-type BitSw --limit 40
python scripts/system_symbol_library.py lookup --native-only --limit 20

# 取一枚真实图元 XML 做研究（不进 svgdata 载荷）
python scripts/system_symbol_library.py export --id HWBarrel1 --out 项目/HWBarrel1.symbol.xml
```

`verify` 当前逐项展开 **1602 项**：6 个源文件哈希、6 份资产哈希、14 组字节与异常、
421 枚内嵌图元、434 条面板记录、126 枚磁盘符号、72 条形状路径、481 个目录 ID、
计数与集合代数、双口径差异、6 类例外、验收标记、无 PNG 字节、无外来平台词汇、
15 类控件族存在性。退出码 0 = 全部通过；任何源文件变化都会 fail-closed，
此时用 `scan` 重建，不要手改 JSON。

## 七、验收分层（不得互相替代）

| 已实测 | 未验证 |
|---|---|
| 四类载体的格式、字节、分类树、名称、几何、配色锚点、变量/事件/脚本声明 | 这些图元 XML 能否被本技能生成的 `svgdata` 载荷直接引用 |
| 481 个唯一图元 ID 与 72 条路径可逐一定位、解析、按真实字节导出 | 粘贴 / 显示 / 保存 / 重开 / 编译 / 下载 / 运行 |
| 15 类原生控件与面板图元 `sym-type` 的对应关系 | 变量绑定、脚本、状态切换在生成画面中的可用性 |

**硬边界**：本层是只读研究索引，不是 21 份真实采集模板的替代品；不写 `.hwdev` 工程，
不生成 PLC 地址、变量绑定或脚本，不把系统图元 XML 注入剪贴板载荷，
不把矢量图元冒充原生控件。设计检查通过 ≠ 海为渲染通过；图元索引通过 ≠ 导入通过。
`native_acceptance: unverified`。
