# 组件先行：底图不是画面

机读资产：[control-semantics.json](../../assets/design/control-semantics.json)。
本技能已有 `is_part` 拆件与「只复制控件」档位，本文给出它们背后的设计契约。

## 一、硬约束：底图只承载画不出控件的东西

允许画进底图 PNG 的：页面图框、面板底色、卡片底色、槽位虚线、投影。

**禁止**烘进底图的：面板边框线、分隔线、导航按钮、图标、设备与管路、指示灯、任何文字。
原因很直接：本技能把底图作为**一枚** 1024×600 `Shape` 发布，烘进去的东西在现场
点不到、拖不动、换不了字。用户说「你只是贴了个图」，通常指的就是这一条。

以下理由**不能作为豁免**：

1. 「这个文字不会改」——改一个字就要重画底图；
2. 「设备只是装饰」——装饰也应是可独立隐藏的对象；
3. 「按钮太多，画一起省事」——省的是生成，丢的是可操作性；
4. 「海为里可以再叠一层」——叠层不等于原生成员可编辑；
5. 「预览看不出来」——预览是设计视图，不是验收证据；
6. 「这次只交一张效果图」——交付物是 `svgdata`，不是截图；
7. 「先把版式定下来」——版式用 slots 定，不用 PNG 定。

## 二、组件树与归属

```
system → equipment → part → graphic / indicator / text / command / reading
```

- 组件 ID 用稳定 ASCII（项目源限制 32 字符），换肤不换 ID；
- 背景、共享布局、文字、图片、图标、按钮、灯、动态值**分层建模**，逐项归属可追溯；
- 源层数量、资产数量、原生对象数量可以不同，但「源组件 → 独立/共享资产 → 原生对象」必须对账；
- 从同一组件源直接渲染，不从整页截图反切；缺某类原生控件时只把**该项**标 `deferred`，
  不缩减组件库存来凑覆盖检查通过。

### 文字的视觉层与工程归属

| 文字 | 归属 | 本技能类型 |
|---|---|---|
| 标题、页签、表头、位号、槽位标签 | 独立文字层 | `TxtBlock` |
| 数值控件的读数与单位 | 控件自身或独立单位层（二选一，不重复） | `NumShowIput` + `TxtBlock` |
| 按钮上的 caption | **属于按钮**，不是底板上的字 | `FunBtn` / `WinOpBtn` 的 `text` |
| 圆灯旁的状态文字 | 独立文字层 | `TxtBlock`；灯用 `BitLamp` |
| 数值框专属皮肤的标签 | 该数值控件的皮肤 owner | `NumShowIput` + `frame`，不写进底图 |

每个文字层输出 10 项属性：内容、字体、px 字号、字重、字色、对齐、行距、框尺寸、位置、状态。
`TxtBlock` 可写 `font_size` / `text_color` / `align` / `bold`；写入载荷时 `control_factory`
会同步 `<textBlock>`、`Txt`、`SymbolStateTextConfig`、`ListSymbolText` 四处，缺一处就会出现
「画面对了、属性面板还是旧字」。

## 三、按钮与状态契约

- 每个可点击按钮必须有 `s0` 常态与 `s1` 反馈态，**同画布、同锚点、同文字位置**；
  按下即时反馈，不等现场回执。
- 释放路径：鼠标松开、键盘释放、指针移出、取消、失焦、切页、页面隐藏，任一路径都要复位瞬时量。
- 导航持续选中是独立状态，不能与按下态共用编号。
- 按下 / 选中、运行 / 停止、故障 / 报警、离线 / 失联、数据陈旧 / 无效、权限不足是**不同维度**，
  不能用一个「状态 0/1」混装。
- 状态命名 11 词：`default / pressed / selected / disabled / pending / running / stopped /
  warning / fault / offline / stale`。
- 请求已发、对端已接收、实际生效、结果未知分开表达；软件停止按钮不等于安全急停。

海为落点：按钮类 `FunBtn` / `BitSw` / `MutiSw` / `WinOpBtn`，灯 `BitLamp` / `WordLamp`。
载荷里变量绑定槽一律留空，网页里的这些状态只是**本地模拟**，不生成海为脚本。

## 四、设备与管路：一件一控件

```json
{ "id": "ov_dev_p101", "type": "Shape", "rect": [81,159,158,292],
  "text": "", "picture": "parts/dev_p101.png", "is_part": true }
```

- `picture` 是相对 `--asset-root` 的路径；底图与部件走同一个 `adapt_board()`，不新增控件类型；
- `is_part: true` 让「只复制控件」只丢底图那**一枚** Shape，设备与管路全部保留；
- `rect` 必须等于 PNG 的像素尺寸；切图在 1024×600 全透明画布上用页面绝对坐标只画这一件，
  再裁到 alpha 包围盒，不另建坐标表；
- 状态灯、位号、读数与机械母版分层，母版不含名称 / 数值 / 灯 / 文字 / 品牌 / 外部管线。

### 图库素材接进拆件（原厂素材，不是设计稿）

软件自带图片库已全量建索引，见 [图片库文件](../picture-library.md)。找设备或图标时先用
`picture_library.py lookup --size … --alpha partial` 筛透明图，再用
`export --md5 … --out 项目/assets/picture-library` 导出真实 PNG，项目源里登记为
`Shape` + `picture` + `is_part: true`。三个不要：不要把整张工艺图烧进底图；
不要把 `.sym` 矢量图元当原生控件塞进载荷；不要用 `PicPath` 的文件名当 `md5file`
（取实际 PNG 字节的 MD5）。图库图片只承载图形，位号、状态灯、读数仍走 15 类原生控件。

## 五、外观与可读性

- 数值框用 `frame` 加两层填充矩形实现边框（外层边框色、内层面色、四周内缩 `width`），
  不写 SVG `stroke`；底图别再画同一个框，否则双线。
- 出厂高饱和色用 `colors` 逐字节替换，键必须命中 44 色令牌；预览层与载荷用同一映射。
- 预览层必须照画 `border` + `background` + 同圆角 + `box-sizing: border-box`，
  否则「预览有框、粘贴没框」。
- 单位在数值控件内或独立 `TxtBlock`，二选一；数值右对齐，小数位固定。

## 六、检查分工（不要互相替代）

| 检查 | 能证明 | 不能证明 |
|---|---|---|
| `design_plan.py` | 已登记内容的设计约束（越界、触区、对比度、类型语义、状态声明） | 视觉盘点是否完整 |
| `check_project_coverage.py` | 已声明 `requirements` 是否被正确映射 | 需求清单有没有漏写业务 |
| `check_skill.py` | 载荷结构、模板、编解码、剪贴板回读 | 海为是否接受 |
| 人工视觉复核 | 有没有文字被烧进底图、有没有截断 | 原厂渲染 |
| 原厂粘贴 / 保存 / 编译 / 运行 | 真实行为 | — |

`visual_inventory_verified` 恒为 false：登记内容通过不等于画面上每个可见元素都被盘点过。
报表要写「位置 → 观察事实 → 对操作/交付的影响 → 可执行改法」，问题分阻断 / 主要 / 次要三级。

## 七、HPK 学习库对照（全量学习后接入）

[五页蓝图](../../assets/design/style-hpk/style-hpk-page-blueprints.json) 逐页列出 `components[].native`，
全部落在 15 类原生控件内，设备图形统一写 `Shape + picture + is_part`，与本节的拆件口径一致；
[4 张预览视觉语言](../../assets/design/style-hpk/style-hpk-visual-language.json) 的如实结论是
**扁平细描边（1px 线 / 6px 圆角 / 无渐变无投影），不是伪 3D**，要做立体设备必须走原厂 PNG 图库，
不得把浏览器 CSS 或来源 SVG 说成原生立体控件。`python scripts/hpk_design_advisor.py --page overview`
可按页打印蓝图组件清单；`design_plan.py` 的审查报告默认带 `hpk_guidance` 摘要。
`native_acceptance: unverified`。
