# 15 类海为原生控件与风格令牌

数据来源：`assets/platform/control-map.json`（跨 payload 累计的属性键并集）、`style-tokens.json`、`asset-index.json`、`templates/`。下表数字由 `check_skill.py` 从磁盘实算。

> **这 15 类只是采集样本，不是软件支持范围（2026-11-21 更正）。**
> `D:\海为触摸屏组态\123\Scada.Develop.Symbol.dll` 里有 **465 个 `<symbol>` 控件定义**，
> 本表只是历史载荷里凑巧出现过的那 15 个。样本外至少已有两个实际用到：
> `HWAlarmTableControlNew`（报警表-新，v0.2，见[报警页定式](alarm-page-recipe.md)）与
> `HWHistoricalDataTable` / `HWOperationLog`。判"软件不支持某类型"之前，先去 DLL 里查 `sym-type`，
> 不要拿这张表当白名单；`runtime_context.Session.native_types` 已经改成
> `control-map` ∪ 模板 `types`，就是为了不再把它当全集。

## 1. 类型清单

| 类型 | 累计属性键 | 采集实例 | 子标签数 | 说明 |
|---|---:|---:|---:|---|
| TxtBlock | 23 | 6 | 4 | 文本块；多语言开 / 关两形态，也走图形符号组通道 |
| FunBtn | 54 | 4 | 5 | 功能按钮；54 是配置态累计值，默认基线为 48 |
| WinOpBtn | 40 | 4 | 5 | 画面操作按钮 |
| Shape | 8 | 4 | 7 | 图形；8 键是公共子集 |
| BitLamp | 15 | 2 | 8 | 位指示灯 |
| BitSw | 40 | 3 | 10 | 位设定 |
| WordLamp | 30 | 2 | 5 | 字显示 |
| WordSw | 41 | 2 | 5 | 字设定 |
| MutiSw | 38 | 2 | 6 | 多状态切换 |
| NumShowIput | 70 | 2 | 5 | 数值显示输入（属性最多） |
| TxtShowIput | 37 | 2 | 5 | 文本显示输入 |
| DataShowIput | 37 | 2 | 5 | 实时数据显示输入 |
| MoveShape | 21 | 2 | 9 | 移动图形 |
| RotateShape | 21 | 2 | 9 | 旋转图形 |
| HWBoard4 | 30 | 2 | 7 | 图片面板，路径类属性为主 |

**口径提醒**：`attribute_keys` 是同一类型所有历史载荷的**累计并集**，不是某一个实例的属性数。判断「同型载荷是否换了配置」必须做归一化逐字节等价（去冗余 `xmlns`、归一化 `hwkey` / `Id` / `transform`），不能比较体积或原始 SHA。

## 2. 同源关系（实算共享键数）

| 关系 | 共享键 | 结论 |
|---|---:|---|
| FunBtn ↔ WinOpBtn | 33 | 按钮类同源 |
| WordSw ↔ BitSw | 33 | 写入类同源 |
| TxtShowIput ↔ NumShowIput | 36 | 显示输入同源 |
| TxtShowIput ↔ DataShowIput | 37 | 逐值同构克隆（仅类型名 / 组 ID / 配色 / MD5 / 图片 ID 不同） |
| MoveShape ↔ RotateShape | 11 | 同源兄弟，仅 21 属性中共享 11 键 |
| Shape 的 8 键 | — | 是 15 类中 13 类的子集，属公共属性 |
| HWBoard4 | 最少 7 | 图片路径类，与其余类型基本不共享 |

## 3. 状态切换四种范式

1. **纯改色**：`HWButton1/7/12/13/14/26` 六套 schema 归一化后逐字节相同；只改 `fill` 或 `rx/ry`。
2. **双目标改色**：`HWButtonSymbol15/16`，同时改渐变 `stop-color` 与箭头 `fill`；16 是 15 的拼写修正副本。
3. **不同几何**：`MutiSw` 三状态三份独立 path / 旋钮。
4. **零状态**：`HWBoard4` 无符号组（`StateCount=0`）。

共 13 套唯一 schema。换色靠 `SelectByLocalId(...).SetAttr("fill"/"stroke"/"stop-color"/"rx"/"ry", value)`。

## 4. 符号组与素材

- 126 条原始符号记录 → 26 唯一 SymbolXml / 13 schema / 25 张唯一 PNG；`picture_md5_checks` 36 条全部 `match: true`。
- 唯一符号组 ID 13 个，例如 `btn207`→`HWButton7 #DB9019/#EACF02`、`lamp013`→`HWLight8 #006000/#28FF28`、`sw006`→`HWNewSwitch2 #750000/#FF2D2D`、`btn201`→`HWButton1 #2E68AA/#0080FF`。
- `shap001` 对应 `HWNumIntervalImage` 单状态，PNG 为 200×151 / 2529 B（不是按钮类的 200×200）。
- `Shape` 与 `HWBoard4` 共享 `rect 256×192 #DDDDDD` + 两座山 path `#C1A075` + circle；`HWBoard4` 去掉边框与 `textBlock`，改用 `<image name="HWPicture">` 占位。
- **`HWBoard4` 装不了图片（2026-11-08 实测，重要）**：它的 `<image localid="HWBoard4Change" name="HWPicture">` **既无 `md5file` 也无 `href`**，
  海为渲染时只认这两个属性，因此 `HWPicture` / `<image xlink:href="data:...">` 填什么都不出图，只会画上面那四个占位图元。
  要显示图片必须用 `Shape` + `<image md5file="<32hex>" href="…\ImageCache\<同名文件>">`，并同步三处登记：
  `Symbol.SymbolStateMd5Config`、`ListPictureMd5[0]`（`PicMd5` / `PicPath` / `PicFileName` / `SourcePicture`=base64 PNG）、
  `ListSymbolLibrary[0].SymbolId`（32 位无连字符 hex）+ `SymbolGroupLibrary.SymbolGroupId`/`GroupConfig`。
  真实样本存于 `assets/templates/board-shape/board_shape.svgdata.bin`，由 `control_factory.adapt_board()` 改写。
- 海为图片缓存按内容寻址：`%USERPROFILE%\Documents\Haiwell Scada\Caches\ImageCache\<md5>`（文件名 = 内容 MD5）。

## 5. 风格令牌（44 色）

`style-tokens.json` 的 44 项来自符号组 `SymbolGroupDisplayConfig`，例如 `HWBackColor` 系列（`#0080FF`、`#2E68AA`、`#C7E1F0`、`#DB9019`、`#EACF02`、`#77C34F`…）、`HWStateColor` 系列（`#006000/#28FF28`、`#750000/#FF2D2D`）、`HWBorder*`、`TxtColor`、`textBlock.*`。

- 字体：宋体 / SimSun；字号 10 / 12 / 16 / 20；对齐 center / left；语言 `zh_0` / `en_0`。
- **无符号组、颜色直写 SVG 图元的控件（如 `HWBoard4` 的 `#D90D0D`）不进令牌库**，需单独补采。
- 原生 `#0080FF` 配白字对比度仅 3.80:1（未达 AA），画面设计默认改用令牌中已有的 `#2E68AA`（5.71:1）。

## 6. 在本技能中的用法

`project_source.py` 依据 `type` 取该类型的属性键，启发式筛出含 `Var` 的键作为 `unbound_variable_keys`（待绑定提示，不写值、不造地址）。`control_factory.py` 依据 `template` 取真实控件片段，保留全部原生属性与符号库，只登记替换：身份（`id` / `hwkey`）、`transform` 位置、文字（见下）、配色 `#RRGGBB`。

**写文字必须覆盖两种模板形态。** 15 类里有 12 类的 `<textBlock>` 是成对标签
（`<textBlock …></textBlock>`），另外 3 类 —— `Shape`、`WinOpBtn`、`WordSw` —— 写成**自闭合**
`<textBlock … />`。只按"标签内已有内容"替换的实现会对这 3 类静默失配：载荷照样生成、`changes` 里
也不会报错，粘进海为就是一个空壳色块（`画面操作按钮` 丢字就是这么来的）。正确做法是把自闭合补成
开闭对，并且同时改写 `SymbolStateTextConfig` 里每个状态（`0`/`1`…）、每个语种（`single`/`zh_0`/`en_0`）
的 `"t"`。真实样本 `TxtBlock` 里 `<textBlock>` 内容与各状态 `"t"` 同为「测试」，说明海为自身就是两处同步。

**多语言字典 `DicSymText` 保留模板原值**；网页改文字会同步 `SymbolStateTextConfig` 的 `single` / `zh_0` / `en_0` 三个键，其余语种条目不动。

## 7. 尺寸与图层：两条会"整块丢内容"的硬规则

**矩形面控件按槽位撑满，圆形符号才等比缩放。** `place_root` 的 `k = min(sx, sy)` 是为圆形符号
（`BitLamp` 的 205 球体、`BitSw` 的方形开关）准备的；套到矩形面上会把 196×52 的功能按钮画成
52×52 的方块，16px 字缩到 8px，现场读作"按钮没有文字"。`_STRETCH_TYPES`（`FunBtn`、`WinOpBtn`、
`NumShowIput`、`TxtShowIput`、`DataShowIput`）走 `stretch_body`：把这 5 类模板里的 `<rect>` 的
`x/y/width/height` 按 `sx/sy` 改写、`rx/ry` 不动（7px 圆角保持 7px）、`<textBlock>` 盒改为槽位尺寸、
根 `transform` 用单位矩阵，字号绝不缩放。这 5 类的模板只有 2 个 `<rect>` + 2 个 `<textBlock>`
（21 份样本逐一核过），所以改本体是安全的；`BitLamp`/`BitSw`/`MutiSw`/`WordLamp` 仍走等比缩放。

**图片必须排在控件之前。** 粘贴后的图层顺序等于组件顺序，`Shape`（整页底图）若排在标题之后，
1024×600 的不透明底图会把顶部一排文字整块盖住——载荷里字都在，但人看到的是"顶部文字没有被复制
进去"。`project_source.picture_first()` 在编译时做稳定分区（图片在前、控件在后，各自内部顺序不变），
`design_plan` 的 C21 用矩形相交检查兜底（只挑真正重叠的，不误报错位的零件与标签）。

## 8. 数值贴框线：`text_inset`

`stretch_body` 把 `<textBlock>` 的盒设成整个槽位，所以 `align="right"` 的数值右边缘正好压
在 1px 边框上——在 1024×600 上看起来像"数字被裁掉了"。控件可带 `text_inset`（px）：

```json
{"id": "pr_r1_v", "type": "DataShowIput", "rect": [30, 380, 194, 432],
 "text": "0.62", "font_size": 32, "align": "right", "text_inset": 6}
```

`text_inset: 6` 让合成的 caption 盒 `x=6, width=W-12`，右对齐时数字右缘落在框内 6px 处；
居中对齐不受影响（两侧同时内缩）。不要用 `align="center"` 去规避压线：短数字会在框里
显得空荡，而且与紧随其后的单位脱节。

配套排版：单位单独成列（不与数值同框），数值与单位之间留 10~16px；卡内左右内边距取同值，
状态灯与单位列收在同一条右边界上。

## 9. 文字居中：`vertical-align` 必须抄海为的拼写 `milldle`

`<textBlock>` 的水平对齐在 `text-anchor`（`left` / `center` / `right`），垂直对齐在
`vertical-align`。21 份真实采集里，这个属性只有两种状态：

| 写法 | 出现次数 | 含义 |
|---|---|---|
| 无该属性 | 39 | 顶端对齐（模板默认） |
| `vertical-align="milldle"` | 6 | 垂直居中（海为自己的拼写错误） |
| `vertical-align="middle"` | 0 | 海为从不产出 |

写成正确的英文 `middle` 会得到一个渲染器不认识的 token，粘贴后的文字回到盒顶——
1024×600 上读起来就是"文字没有居中"。本技能因此固定输出 `_V_ALIGN_CENTER = "milldle"`
（见 `control_factory.py`）。**保真优先于拼写正确**：这一层是字符串级改写真实采集，不是重画。

配套约定（本技能生成画面时默认遵守）：

1. 除页标题（左下角有色块的品牌行）外，**所有 caption 在自己的矩形里水平居中**；
   数值框、计数、判定大字、按钮、换页按钮一律 `align="center"`，不再用右对齐回避压线。
2. 单位单独成列，居中在自己的列里，不与数值同框。
3. 「位显示」(BitLamp) 与「位设定」(BitSw) **不套 `frame`**：`_apply_frame` 会在符号底下叠
   一层主题色方砖，圆球读成方按钮、旋钮读成贴纸。它们的图形现在是自包含图片（§11），
   形状由 `shape` 决定，不需要 `frame` 也不需要 `colors`。

多页画面的换页入口用 `WinOpBtn`（ROLES 里只有 `navigation` 收它），按钮脸取 `#77C34F` 的
映射色（导航蓝/青），动作按钮 `FunBtn` 取 `#DB9019` 的映射色（琥珀），两类按钮不要同色。

## 10. 图形源：svg 型引用符号库，image 型自带图片

### 10.1 运行后丢图的真正原因

21 份采集里的每个控件都是 **svg 型符号**：

| 字段 | 值 | 含义 |
|---|---|---|
| `SymbolGroupLibrary.SymbolType` | `svg` | 图形由符号库定义 |
| `SymbolGroupLibrary.GroupConfig` | `{"0":"btn214_0","1":"btn214_1"}` | 引用组内两个状态定义 |
| `ListSymbolLibrary[].SymbolXml` | `<symbol hwsymbolId="HWButton14" …>` | **内置符号的 ID** |
| `ListSymbolLibrary[].HwSymbolContent` | `<hwsymbol id="HWButton14">…` | 内置符号的图形内容 |

设计态：海为按 SVG 图元直接画 → 看着完全正常。
运行态：拿 `hwsymbolId` 去符号库加载 → 工程/环境里没有这个定义 → **没有图形**。
2026-11-12 现场："导入进去没问题，但是运行了，就显示不对了，运行后是图源丢了。"

### 10.2 image 型：把图带在载荷里

真实软件里改过一次的符号会变成 image 型（用户从剪贴板导出的样本可证）：

```json
"Symbol": { "SymbolGroupId": "<32 hex>", "SymbolStateMd5Config": "{\"0\": \"<md5>\"}",
            "SymbolGroupDisplayConfig": null }
"SymbolGroupLibrary": { "SymbolType": "image", "StateCount": 1,
                        "GroupConfig": "{\"0\": \"<32 hex>\"}" }
"ListSymbolLibrary": [{ "SymbolType": "image", "PicMd5": "<md5>",
                        "SymbolXml": null, "HwSymbolContent": null }]
"ListPictureMd5": [{ "PicMd5": "<md5>", "PicPath": "...ImageCache/<md5>",
                     "SourcePicture": "<base64 png>" }]
```

SVG 侧只剩一个图形元素：

```xml
<image localid="si" x="0" y="0" width="196" height="52"
       md5file="<md5>" href="C://Users//<user>//Documents//Haiwell Scada//Caches//ImageCache//<md5>" />
```

**哈希是一条链**（用真实导出验证过，md5 完全相等）：

```
md5(PNG 字节) == PicMd5 == <image md5file> == SymbolStateMd5Config["0"]
```

`href` 指向的缓存文件也必须存在，文件名就是内容 md5（`ImageCache` 里 6777 个文件抽样
24/25 成立）。模板里的 `PicPath` 写的是**采集机**的用户名（`C://Users//<采集机用户名>//…`），
直接搬过来在别的机器上必然找不到——这可能就是"丢图"的另一半。

### 10.3 本技能的做法

```json
"image_face": { "fill": "#2E68AA", "border": "#1D4E86", "radius": 6, "shade": 0.16 }
```

`image_symbol.convert()` 一次完成：渲染 PNG → 算 md5 → 写缓存 → 换 `<image>` → 重写
`symdata` 四个节点 → 重建 `symCache` 属性。要点：

1. **ID 由内容派生，不用随机值**。`group_id = md5(hwkey|png_md5|group)`，否则同一次构建
   两次结果不同，`decode(encode(x)) == x` 的断言会抖。
2. **`symCache` 属性里的换行必须是字面 `\r\n`**。用 `re.sub` 替换整段文本时，替换串里的
   `\r` 会被当成反向引用变成真正的回车符，XML 属性直接非法——用 lambda 返回。
3. **`textBlock` 的闭合形式不能改**。数值框是 `<textBlock …>-88888</textBlock>`（占位符在
   元素体里）；强行写成 `/>` 会让占位符变成游离文本，整包解析失败。
4. **`</symdata>` 只写一次**。切分时 tail 要从闭合标签之后开始。
5. **文字仍走 `textBlock`**，图片只画底面。否则改字号要把图重画一遍。
6. 输入框的边框现在能画了：图片里可以画 1px 边与渐变，而采集的 48 个 svg 图元
   `stroke` 全是 `none`、`stroke-width` 一次都没出现过。

### 10.4 什么时候还需要 `hw_backcolor`

只有**矩形面、单图**的控件才用得上：

```json
"hw_backcolor": { "0": "<静止>", "1": "<输入/按下>" }
```

它改写 `SymbolGroupDisplayConfig[*].HWBackColor`（运行态按它重绘）与 `<rect fill>` 两处。
**与 `image_face`、`frame` 都互斥**：图片已经带了面，再叠一层只会互相覆盖。

`BitLamp` / `BitSw` 没有 `HWBackColor`（符号里没有矩形面），它们走下面 §11 的两态图片。

## 11. 两态图形：位显示 `BitLamp` / 位设定 `BitSw`

### 11.1 同一个病

这两个类型在采集模板里也是 svg 型引用符号：

| 类型 | `hwsymbolId` | 采集里画什么 |
|---|---|---|
| `BitLamp` | `HWLight8` | 三个同心圆：r=100 边框色 + r=90 径向渐变（白→状态色） |
| `BitSw` | `HWNewSwitch2` | 180×120 的滑块轨道 + 拨柄 |

所以运行时一样会去符号库找 `HWLight8` / `HWNewSwitch2`，找不到就整块没有图形。
2026-11-12 的现场先报了按钮和输入框，同一天追加"指示灯"——按 §10.1 的判据，它们必须一起改。

### 11.2 两态在原生符号里怎么存

原生 svg 型的 2 态符号（`Symbol.StateCount=2`、`StCt="2"`）：

```json
"SymbolGroupLibrary": {
  "SymbolType": "svg", "StateCount": 2,
  "GroupConfig": "{\"0\": \"lamp013_0\", \"1\": \"lamp013_1\"}"
}
"SymbolStateMd5Config": "{\"0\": \"b58e36…\", \"1\": \"015920…\"}"
"ListSymbolLibrary": [ {SymbolId:"lamp013_0", PicMd5:"b58e36…", SymbolXml:"…HWLight8…"}, {…1…} ]
```

- `GroupConfig` 每条 → 一个符号条目 → 一个 `PicMd5`；`SymbolStateMd5Config` 与之一一对应。
- 绘制层里**只有一个** `<g sign="svg" state-count="0">`——当前显示的那一态；另一态靠上面两张表解析。
- `SymbolStateMd5Config` 的 md5 **同时也是该态 PNG 的 md5**（`PicMd5` 与它逐字节相等）。

### 11.3 image 型照抄这个结构

```json
"image_face": {
  "shape": "lamp",
  "design_state": 1,
  "scale": 0.70,
  "states": [
    { "fill": "#2A3630", "border": "#3A4A42", "glow": 0.0 },
    { "fill": "#2E9E5B", "border": "#66C68C", "glow": 0.70 }
  ]
}
```

`scale` 是灯体直径占槽位短边的比例（默认 0.70），剩下的边距是留给光晕的；
`glow` 是光晕强度（0–1），灭态给 0 就是一颗无光的暗圆。

`image_symbol.convert(states=[png0, png1])` 产出：

```
SymbolGroupLibrary.SymbolType   = "image"
SymbolGroupLibrary.StateCount   = 2
GroupConfig                     = {"0": guid0, "1": guid1}
SymbolStateMd5Config            = {"0": md5(png0), "1": md5(png1)}
ListSymbolLibrary               = 2 条，SymbolXml / HwSymbolContent 均为 null，PicMd5 各自对应
ListPictureMd5                  = 2 条，PicPath 为空串、PicFileName ".png"，图在内嵌 base64 SourcePicture
ListSymbolText                  = 2 条（zh_0 / en_0），即使没有文字也留着
绘制层                           = 每态一个 <g sign="img" state-count="i">，非当前态 visibility="hidden"
```

绘制层是**照抄现场样本**的（2026-11-12 用户手工做的、运行正常的位显示）：

```html
<g sign="state">
  <g sign="img" state-count="0" visibility="hidden"><image …/></g>
  <g sign="img" state-count="1">                 <image …/></g>
  <g sign="text"><textBlock …/></g>
</g>
```

三条硬约束，缺一条运行就出问题：

1. **层名必须是 `sign="img"`**，不是 `sign="svg"`。运行时按层名认图形，`svg` 层的 image 它不认。
2. **两态都要在**，非当前态挂 `visibility="hidden"`。运行时靠切 visibility 换态，不会拿
   `SymbolStateMd5Config` 去重绘一张图。
3. **`<image>` 尺寸 = `<textBlock>` 尺寸 = 符号声明尺寸**，三者取同一个数。编辑器按声明尺寸
   画控件外框，图片按 `<image>` 尺寸贴，两者不一致就出现"图形对、框大一圈"。

> **这套结构只用于位显示 `BitLamp`**（`convert(..., layered=True)`）。它来自一份位显示的
> 剪贴板样本，证据只覆盖位显示。2026-11-12 曾把它套到全部 `image_face` 控件上，设计态毫无
> 差别、运行态整屏错乱——"你只能改指示灯，现在界面运行后都乱了"。按钮 / 输入框 / 数值框
> 一律走单图路径：`<g sign="svg"><image …/></g>`，`ListPictureMd5.PicPath` 是实路径、
> `PicFileName` 为空串（这是它们从引入 image 型起就没变过的形态）。
>
> 位设定 `BitSw` 保留原来的两条 `GroupConfig` / `SymbolStateMd5Config`、两张
> `ListPictureMd5` 图片及模板 `<g sign="svg">` 图形层。本轮只撤回误套的灯专属图形层，
> 不裁剪位设定第二态。位设定运行切换仍须用它自己的正确剪贴板样本实测确认。

`design_state` 决定画布上先显示哪一态（哪一层不带 `hidden`）。流程页的状态灯默认 `1`
（画布上是亮的）。

### 11.4 形状

| `shape` | 画法 | 用于 |
|---|---|---|
| `face`（默认） | 圆角矩形 + 可选渐变/1px 边 | 按钮、数值框 |
| `lamp` | **扁平**纯色圆 + 1px 边 + 外圈径向光晕（无渐变、无高光点）；符号框 = 圆外接框 + `glow_pad` 边距，居中于槽位 | 位显示 |
| `switch` | 1.5:1 胶囊居中 + 圆角拨柄，`arc` 0=左 1=右 | 位设定 |

四个光学/尺寸细节是踩出来的：

1. **灯走扁平发光，不要做球面**。第一版照 `HWLight8` 画了偏心径向渐变 + 高光点，在深色面板上
   读成一枚厚重的立体珠子，而且铺满整个槽位，一排下来像按钮。现在灯体是**纯色实心圆**，亮度
   全部交给外圈光晕；`scale` 把灯体缩到短边 70%，留出的边距正好给光晕。灭态 `glow: 0` 不发光，
   与亮态一眼可分。
2. **光晕必须在图片内部衰减到 0**。不要用"画一个大圆 + 高斯模糊"——模糊会溢出图片边界，
   被裁切后留下**可见的方形硬边**。正确做法是从灯体边缘向外逐环降低 alpha（`(1-t)^1.9`，
   到短边 0.94 处归零），既平滑又不出框。编辑器端同理，用 `radial-gradient(circle closest-side,
   rgba(fill,.42g) 0%, rgba(fill,.22g) 70%, transparent 100%)`，不要用 `box-shadow` 的像素半径
   （槽位尺寸未知，会不随缩放变化）。
3. **灯的符号框要贴住圆，不能等于槽位**。槽位常是 48×38 而圆只有 27，按槽位出图会留下两侧
   各 10px 透明边距，现场看到的就是"矩形框太大，图形大小是正确的"。现在 `box = 圆直径 + 2×glow_pad`
   （默认 3px），以槽位中心摆放，`<image>` / `<textBlock>` 都用这个边长；`scale` 再折算成
   `圆直径 / 边长`，保证圆本身的像素直径不变。
4. **拨动开关不能铺满方槽**。`BitSw` 的槽位常常是 48×48；按槽位画满会变成一个浅色大方块。
   轨道按 1.5:1 定宽高、居中放（原生也是 180×120 画在 100×100 声明框里），拨柄 0.64×轨高。

预览脚本 `render_preview.py` 里灯是 3 倍超采样后 LANCZOS 缩小的：PIL 的 `ellipse` 没有抗锯齿，
直接画 26px 的灯会有明显毛边，超采样这一层不能省。

### 11.5 闸门

- **C24**：`BitLamp` / `BitSw` 没有 `image_face` → fail（"仍引用内置符号，运行后丢图"）；
  有 `image_face` 但 `states` 不足两项 → fail（"缺少两态图片，只会亮不会灭"）。
- 反例在 `check_skill.py` 的 `DESIGN_BAD_CASES`：删 `image_face`、删 `states` 各一条。
- 交付项目的 `render_preview.py` 与 `assets/editor-kit/app.js` 都必须读 `design_state`，
  否则"预览是亮的、粘贴是灰的"。

## 12. 模板洁净度与选型（2026-11-19 新增，选型前必看）

类型名相同 ≠ 能用。**21 份采集模板里有 7 份带着采集会话留下的残层**
`<g sign="svg" state-count="0">`；`state-count="0"` 等于告诉 Designer「这一层没有状态图形」，
原厂会**把整层图形丢掉**，现场只剩一个按声明盒 100×100（不乘控件矩阵）画的虚线占位框，
外加看不见的白字。逐条现场记录见 [现场教训台账](field-lessons.md) 的 L4 / L7。

### 12.1 干净 / 脏模板清单（`python scripts/payload_audit.py --templates assets/templates`）

| 状态 | 模板 |
|---|---|
| **脏（图形会被丢）** | `seq000048` MoveShape、`seq000060` RotateShape、`seq000234` BitLamp、`seq000238` BitSw、`seq000250` BitSw、`seq000284` WordLamp、`seq000308` MutiSw |
| **干净（可作替换路径）** | `seq000122` FunBtn、`seq000158` WinOpBtn、`seq000012` NumShowIput、`seq000093` TxtBlock、`seq000186` Shape 等 14 份 |

`BitLamp` 虽在脏名单里，但它是**唯一**走「每态一个 `<g sign="img">`、整层替换」的类型，
残层进不了载荷（现场手搭样机验证过）。其余脏类型一律不许用在需要图形的控件上。

### 12.2 选型映射

| 想要的效果 | 直接禁用 | 正确做法 |
|---|---|---|
| 普通按钮 / 功能键 | — | `FunBtn(seq000122)` + `image_face` |
| 手/自动两态开关 | `BitSw`、`MutiSw` | `FunBtn` + `image_face.shape="switch"` + `states` 2 条 |
| 三态选择（自动 / 强制ON / 强制OFF） | `MutiSw` | `FunBtn` + `states` 3 条 + `StCt="3"` |
| 位状态灯 | `WordLamp` | `BitLamp`（允许每态 `sign="img"`） |
| 数值显示 | — | `NumShowIput(seq000012)` |

**语义差异必须告知用户**：`MutiSw` 点击在三态间轮转；`FunBtn` 是功能按钮，点击动作要在 Designer
里配（置位/复位/取反），显示状态跟随 `StVar`。变量槽本来就是 `unbound`，这属于交付后的绑定工作。

### 12.3 多态（≥2 态）四件套

```json
"image_face": { "radius": 3, "border": "#C9D6E2", "design_state": 0,
                "states": [ {"fill": "#7A8CA0"}, {"fill": "#2FAE66"}, {"fill": "#E74C3C"} ] }
```

| 载荷字段 | 要求 | 少写会怎样 |
|---|---|---|
| `StCt` | = 图片张数 | 属性面板只认一张图 |
| `SymbolGroupDisplayConfig` | 每态一条、`HWBackColor` 互不相同 | 「选择图形」只列状态 0 |
| `SymbolStateMd5Config` | 每态一条（= 该态 PNG md5） | 切态无图 |
| `SymbolStateTextConfig` | 行数 = **图片张数** | 多语言/属性面板文字缺态 |

### 12.4 闸门

- **C25**：源里出现「脏模板 + 需要图形的类型」→ fail，并给出应换的类型。
- `symbol layer map`（`check_skill.py`）：固定脏模板集合、断言替换路径模板保持干净、
  断言 compose 出的载荷 **0 个带 `state-count` 的 `sign="svg"` 层**。
- 自查：`python scripts/payload_audit.py --source 项目/project.json`，`layers` 必须 `pass`。
