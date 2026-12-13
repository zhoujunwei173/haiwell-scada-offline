# 图片库文件：海为官方素材的全量学习结果

本文记录对本机 **Haiwell Cloud Scada Designer 3.50.1.19** 图片库文件的全量解析（不抽样），
以及把这些素材接进 `haiwell-project/1.0` 的可复现方法。所有结论由
`scripts/picture_library.py` 对磁盘实际文件逐份重算，`check_skill.py` 逐项复核。

**边界先说清楚**：本技能只建立**索引、字段字典与按需导出工具**，不把软件或用户缓存里的
图片字节复制进技能目录，不修改任何源文件。索引证明「这些文件长什么样」，**不证明**
海为会接受粘贴后的图片，所有报告一律带 `native_acceptance: unverified`。

## 一、四类图库文件与实测范围

本机安装根 `D:\海为触摸屏组态\123`，缓存根 `%USERPROFILE%\Documents\Haiwell Scada\Caches`。
工具支持自动发现，也可用 `HAIWELL_INSTALL_ROOT` / `HAIWELL_CACHE_ROOT` 或命令行显式指定。

| 层 | 文件 | 数量 | 实测结论 |
|---|---|---|---|
| 内置位图库 | `<安装根>\Scada.Develop.Symbol.dll` | 54.59 MB | 内嵌 **4694 张连续 PNG**，偏移 `5,454,946 .. 57,221,858`，PNG 净字节 46,915,328 B；逐张按 chunk 解析 **4694/4694 成功** |
| 矢量图库 | `<安装根>\Resources\ShapeSymbols\VectorDiagrams\*.sym` + `index.xml` | 3 份 `.sym` | XML（UTF-8 BOM），共 **126 个 `<symbol>`**；`index.xml` 声明 4 组，其中 `test.sym` 实际缺失 |
| 官方窗口样本 | `<安装根>\SystemWindow\*.hwExport` | **80 份** | XML（UTF-8 BOM），`NH/NV` 各 33、`SH/SV` 各 7；共 **867 个 `windowDocumentPicture` 记录** |
| 用户图库与缓存 | `<缓存根>\GraphCache\*.xml`、`ImageCache\*` | 5 份索引/库文件、**4843** 张顶层缓存、**371** 张符号预览 | 库文件是 UTF-8 BOM 的 JSON 数组；缓存文件没有扩展名，文件名通常是内容 MD5 |

内置库统计（全量计算，非抽样）：

- 像素格式 `RGBA(8,6)` 4692 张、`RGB(8,2)` 2 张；**787 种不同尺寸**；
  最多 `300×300` 531 张、`32×32` 432 张、`256×256` 201 张。
- 形状分类：图标 433 / 方形 736 / 横向 1045 / 纵向 941 / 一般矩形 1539。
- Alpha：部分透明 3987 / 全不透明 666 / 近乎全透明 41；缩略采样主色 `#00FFFF` 系最多。
- **4252** 张内置库图片的 MD5 作为文件名出现在 `ImageCache`；按内容 MD5 反查，缓存中
  **4159** 张确实来自内置库，**684** 张属于运行时生成或用户导入。两个口径不同，不要混用：
  前者按「文件名集合」计数，后者按「文件字节的内容 MD5」计数。
- 技能原有 `assets/pictures/` 的 **25 张 PNG 全部命中 `ImageCache`，0 张命中 DLL 内置库** ——
  它们是剪贴板载荷里 `ListPictureMd5` 采集到的图库/窗口位图，不是 DLL 里的矢量图缓存。

## 二、机读索引（8 份，随技能与 runtime 一起走）

| 文件 | 记录数 | 内容 |
|---|---|---|
| `assets/platform/picture-library/builtin-bitmaps.json` | 4694 | DLL 内偏移、长度、MD5、宽高、位深/色型、是否命中缓存、形状、alpha 比例与前 3 主色 |
| `assets/platform/picture-library/cache-images.json` | 5214 | 4843 张顶层缓存 + 371 张 `SymbolCache`：内容 MD5、键名是否自洽、PNG 本体长度、IEND 后尾随字节、来源分类 |
| `assets/platform/picture-library/vector-symbols.json` | 126 | 3 组分类（三语名称）、每个符号的三语标题、`appendMode`、图元计数、`localid` 参数名、颜色清单、XML 长度与 SHA256 |
| `assets/platform/picture-library/library-tree.json` | 4 | 2 份索引树的层级结构 + 3 个库文件的分组、状态数、`GroupConfig`、默认配色、图片与符号登记 |
| `assets/platform/picture-library/system-windows.json` | 80 | 每份窗口导出的变体、字节、全部 32hex 引用、`md5file` 引用、867 条图片记录的 `PicMd5` / `SourcePicture` 校验结果 |
| `assets/platform/picture-library/cross-reference.json` | 25 | 交叉命中、尺寸/主色/形状/透明分布、技能 25 PNG 与图库的关系、全部异常样本 |
| `assets/platform/picture-library/semantic-index.json` | 435 + 177 + 430 | 第 8 份：A 级可证明名称、B 级官方窗口语境、C 级符号词表、类别词表、12 条歧义标记；由 `picture_autoplace.py build` 生成 |
| `assets/platform/picture-library/manifest.json` | — | 各基础索引文件 SHA256 / 字节数 / 记录数、115 个源文件 SHA256、软件版本、验收边界 |

`manifest.json` 的 `sources` 记录绝对路径，因此索引**绑定本机安装状态**：换机器、软件升级或
用户清理缓存后，`verify` 会明确指出哪些源文件变化；此时用 `scan` 重建索引，不要手改 JSON。

## 三、字段字典与两条硬规则

### 3.1 `PicMd5` 是源图内容 MD5，不是缓存文件名

官方窗口导出里 `<PicMd5>` 与同一记录 `<SourcePicture>`（base64 PNG）逐条对应：
**867 条记录中 843 条 `md5(SourcePicture) == PicMd5`**，共 177 张唯一源图，其中 66 张能在本机
`ImageCache` 找到。但 **307 条记录的 `<PicPath>` 末尾文件名 ≠ `PicMd5`** ——软件会把「派生缓存副本」
的路径写进 `PicPath`，副本字节仍可能等于源图，也可能不等。

因此给 `Shape` 写 `<image md5file="…" href="…\ImageCache\<同名>">` 时，
**`md5file` 必须取实际 PNG 字节的 MD5**（与 `ListPictureMd5[].SourcePicture` 一致），
不能照抄 `PicPath` 的文件名。技能里的 `control_factory.adapt_board()` 走的正是这个口径。

### 3.2 缓存有四类已知例外（全部登记在 `cross-reference.json`）

| 例外 | 数量 | 事实 |
|---|---|---|
| 键名漂移 | 2 | `e4a90d…` 的内容 MD5 是 `0b9aa85a…`（且正本 `0b9aa85a…` 同时存在，两份字节完全相同）；`1af999…` 的内容 MD5 是 `296486…`，该正本不存在 |
| IEND 后带尾随数据 | 4 | PNG 本体完整可解码，但文件在 `IEND` 之后多出字节；索引用 `png_length` / `trailing_bytes` 区分，不误判为损坏 |
| 残片 | 1 | `c451d158…` 只有 16 B：PNG 签名 + `tank.png` 字符串，不是有效 PNG |
| `SymbolCache` 命名 | 371 | 全部是 PNG，但**没有一个**文件名等于内容 MD5；该目录按符号 ID 之类的键寻址，不能套用 `ImageCache` 规则 |

另外 `index.xml` 声明了 `test` 组却没有 `test.sym`，索引如实记为 `missing_files: ["test"]`，不补造数据。

### 3.2b `ImageCache` 只做单向校验（2026-11-19 调整）

`cache/count` 原先要求「磁盘文件集合 == 索引集合」。这条不变量**在正常机器上不可能成立**：
`ImageCache` 是产品自己的缓存目录，而本技能每生成一个图片符号都会往里写一张 PNG
（见 SKILL.md「PNG 同时写进 `~/Documents/Haiwell Scada/Caches/ImageCache/<md5>`」），
操作员每开一次 Designer 也会再长一批。2026-11-19 实测索引 4843 份、磁盘 5796 份，
于是自检长期挂着一条 FAIL —— 它报的不是问题，是「这台机器在用这个软件」。

现在改成单向：**索引里的每一条必须仍然存在且逐字节一致**（下面逐项 md5 / 长度 / 尺寸仍然照查），
多出来的文件只作为 `new N` 计数上报，不判失败。删文件、改字节、换内容依旧 fail-closed。

要更新快照跑 `python scripts/picture_library.py scan`（重写 7 份索引 + manifest），
注意 SKILL.md 与本文里引用的缓存条数（4843 / 5214）是**当时快照**，重建后要一并改口径。

### 3.3 矢量图库字段

`<symbols text="…" language="zh-cn,zh-tw,en" text-zh-cn/text-zh-tw/text-en>` 下每个
`<symbol id title appendMode="directAppend" title-zh-cn title-zh-tw title-en>` 是一枚可换色的
SVG 图元，内部 `localid`（如 `HWIDType1`、`symcolor1`、`HWSafetyType1`）是配色锚点。

| 组 | 文件 | 符号数 | 中文名 | 图元特征 |
|---|---|---|---|---|
| 按钮·图标 | `buttonsign.sym` | 17 | 按钮 1–12 等 | 渐变为主：`radialGradient` 110、`linearGradient` 35、`ellipse` 91 |
| 日常·其它 | `other.sym` | 78 | 球、坐标轴、螺帽、螺丝刀等 | `path` 197、`rect` 76、`circle` 62、`text` 5 |
| 安全·标志 | `safetysign.sym` | 31 | 禁止触摸、当心触电等 | `path` 208、`line` 5，几乎纯路径、无渐变 |

这些是**软件图元定义**，不是本技能 `svgdata` 的模板。技能只借用它们的命名、分类与配色锚点思路；
要放进画面，仍须走已验证的 `Shape` + 透明 PNG 拆件路径，不能把 `.sym` 直接塞进载荷。

### 3.4 GraphCache 库文件

`IMGIndex.xml` / `SVGIndex.xml` 是两层 `<item name guid>` 树：自定义图片库 → 图片图库；
自定义矢量图库 → 矢量图库、新建。每个 GUID 对应一份同名 `.xml`，内容是 JSON 数组，
关键字段：`windowDocumentPictureLst[].{PicMd5,PicPath,PicFileName,HwSys}`、
`ProjectSymbolLibraryLst[].{SymbolId,SymbolType,PicMd5,SymbolXml}`、
`ListSymbolModel[]`、`ProjectSymbolGroupLibrary.{SymbolGroupId,GroupConfig,DefaultDisplaySetting,StateCount}`。
本机 3 份库文件共 4 个 entry；矢量库示例是 2 状态开关（`sw201_0` / `sw201_1`，绿/红配色），
图片库示例是单状态 `image` 符号。

## 四、官方窗口导出给出的 `<image>` 佐证

80 份 `.hwExport` 里的 SVG 片段被转义成 `&lt;image … /&gt;`，实际形态是：

```xml
<image localid="si" x="0" y="0" width="100" height="100"
       md5file="f5509f86b889b8ed17ee8e424d466c1f" newsym="true"
       href="C:\...\Documents\Haiwell Scada\Caches\ImageCache\f5509f86b889b8ed17ee8e424d466c1f" />
```

这与 [控件类型](control-types.md) 中「底图必须用 `Shape`、不能用 `HWBoard4`」的结论一致：
**`md5file` + `href` 两个属性同时存在才能出图**，并需 `SymbolStateMd5Config`、
`ListPictureMd5[]`（含 `SourcePicture` base64）、`ListSymbolLibrary` + `SymbolGroupLibrary`
三处登记。官方样本还直接携带 `<SourcePicture>`，是校核 `md5file` 的最好参照。

## 五、复用流程（默认：自动选型 → 导出 → 项目源 → 构建）

**生成画面时默认走自动选型**，不要人工挑 MD5。完整契约见
[自动调用原厂图库](picture-autoplace.md)：在项目源里写 `picture_query`，由
`picture_autoplace.py autoplace --apply` 按语义检索、导出真实 PNG、写回干净项目源。

```powershell
# 0) 默认必做：按设备词自动选型 + 导出 + 写回
python scripts/picture_autoplace.py autoplace --source 项目/project.json --asset-root 项目/assets/picture-library --out 项目/picture-plan.json --apply
#    -> 项目/project.json.with-pictures.json；复核 picture-plan.json 的 evidence/confidence

# 1) 手工精挑（补充手段）：按尺寸 / 透明度 / 形状 / 主色找素材
python scripts/picture_library.py lookup --size 300x300 --alpha partial --limit 10
python scripts/picture_library.py lookup --shape icon --color "#368236" --limit 10

# 2) 导出真实 PNG 到项目 asset-root（按内容 MD5 从 DLL 或缓存取字节并回验）
python scripts/picture_library.py export --md5 <32hex> --out 项目/assets/picture-library

# 3) 项目源里登记成可单独拖动的拆件，不是烧进底图
#    {"id":"dev_p101","type":"Shape","rect":[120,180,220,280],
#     "picture":"picture-library/<32hex>.png","is_part":true,"template":"auto"}

# 4) 设计审查与同源构建（用自动选型写回后的源；asset-root 指向导出目录）
python scripts/design_plan.py --source 项目/project.json.with-pictures.json --out 项目/design-review.json
python scripts/build_project.py --source 项目/project.json.with-pictures.json --out 项目/build-r1 --port 18790 --allow-copy --asset-root 项目/assets/picture-library
python scripts/check_project_coverage.py --source 项目/project.json.with-pictures.json --pages 项目/build-r1/pages.json --out 项目/coverage-check.json

# 5) 矢量符号研究与复核
python scripts/picture_library.py vector --list
python scripts/picture_library.py vector --id HWBall --out 项目/HWBall.symbol.xml
```

三条必须遵守：

1. `rect` 用页面槽位坐标，宽高与 PNG 像素尺寸**成比例**（默认 1:1）；`export` 回执里的
   `rect:[0,0,w,h]` 只是原生尺寸提示，不要直接当页面坐标。
2. `is_part: true` 不能省，否则「只复制控件」档会把设备图连同底图一起丢掉。
3. 图库图片只做**图形层**：位号、单位、状态灯、读数仍用原生控件；优先选 `alpha_class=partial`
   的透明图，避免把大片不透明底色盖住底图。

`vector` 导出的 `.symbol.xml` 仅供研究图元与配色锚点；本技能不生成 PLC 脚本、变量地址或
其他组态平台的图元脚本，也不把 SVG 图元冒充原生控件。

## 六、命令与自检

| 命令 | 作用 | 退出码 |
|---|---|---|
| `scan --install-root … --cache-root …` | 从真实软件文件重建 7 份索引 | 0 成功 |
| `verify [--deep] [--report 文件.json]` | 逐条重算索引与磁盘文件；`--deep` 额外重算视觉特征 | 0 全通过 / 1 有失败 |
| `lookup …` | 按 MD5 / `WxH` / 形状 / 透明度 / 来源 / 主色检索 | 0 |
| `export --md5 … --out …` | 导出一张真实 PNG + 回执（含 `Shape` 组件骨架与 `unverified`） | 0 / 1 找不到或字节不自洽 |
| `vector --list|--group|--id|--out` | 列出 3 组 126 符号，或导出一枚符号 XML | 0 |

`verify` 默认对 **10263 项**逐项复算：4694 张 DLL 内 PNG 的偏移/MD5/尺寸/缓存命中、
5214 张缓存文件的 MD5/名实/PNG 长度/尾随字节、126 枚矢量符号、3 份矢量库、
3 份 GraphCache 库、80 份窗口导出、25 张技能 PNG、7 份索引 SHA256 与 115 个源文件 SHA256。
`--report` 写出逐条明细（约 0.9 MB），`--deep` 用图像库重新计算 4694 张的 alpha 与主色。
`check_skill.py` 把这套复算、8 个图库坏样本、447 项语义复核与 6 个语义坏样本纳入全量自检。

> 2026-11-10 复核：上一轮端到端实跑向 `ImageCache` 写入了 2 张导出 PNG
> （`04590fa3…` / `271b232f…`），缓存由 4824 变为 4826。按本文约定不手改 JSON，
> 已用 `scan` 重建 7 份基础索引，计数同步为 5197 / 10246；这两张文件仍在用户缓存中，
> 未删除。缓存内容再变化时同样先 `scan` 再 `verify`。
>
> 2026-11-11 复核：本机 `ImageCache` 顶层文件由 4826 增至 **4843**（+17，用户缓存自然增长），
> 技能自检的 `picture library recomputed` 如实报出 `cache/count` 漂移。按同一约定用 `scan`
> 重建 7 份基础索引，计数同步为 **5214 / 10263**，`picture_library.py verify` 得
> `ALL_PASS 10263/10263`；缓存文件本身未删除、未修改，仅刷新索引。
> 同轮新增的系统图元库索引见 [系统图元库](system-symbol-library.md)，它不依赖缓存目录。

## 七、验收分层（不得互相替代）

| 已实测 | 未验证 |
|---|---|
| 四类图库文件的格式、数量、字段与内容寻址规则 | 粘贴后海为是否显示该图片 |
| 4694 张内置 PNG 可逐张定位、解码、算 MD5/尺寸/主色 | 保存 / 关闭 / 重开工程后图片缓存是否被重新键控 |
| 官方窗口导出中 `<image md5file href>` 的真实写法 | 编译 / 下载 / 运行态是否复用同一缓存键 |
| `Shape` + 三处登记在本技能载荷内自洽 | 变量绑定槽自动填充（仍 `unbound`） |

设计检查通过 ≠ 海为渲染通过；图库索引通过 ≠ 导入通过。任何交付报告都必须保留
`native_acceptance: unverified`。
