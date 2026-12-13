# 按钮生成（PNG → 位设定 BitSw → 剪贴板）

> 与本技能主链路（项目源 → 编辑器 → `svgdata`）**并列的另一条路**：
> 不写项目源，直接出 PNG、改母版字节、进剪贴板。适合「只补几个操作按钮」的场景。
> 工具在 `C:\Users\<用户>\Desktop\海为按钮生成器-交付包\海为按钮生成器\`，本篇只记规则与结论。

---

## 1. 链路

```
文字/参数
  → btnart.py   出 PNG（SVG → Chrome headless）
  → btn.py      从 masters/bitsw-x5 现裁 N 块，重写每块 transform
  → clip.py     swap 六处 md5 → 落 ImageCache → 重算 varint → 断言 → 写剪贴板
  → 用户在画布 Ctrl+V
```

一次性粘多个控件、且每个图形不同时，**必须拿软件自己复制出来的多控件剪贴板当母版**
（`masters/<名字>/` 四个文件缺一不可），不能凭空造控件。

---

## 2. 位设定按钮（BitSw）的六处 md5 + transform

| # | 位置 | 作用 |
|---|---|---|
| 1 | `<image md5file>` | 编辑态显示 |
| 2 | `<image href="…\ImageCache\<md5>">` | 落盘路径 |
| 3 | `SymbolStateMd5Config` 的 `"0"`（`\&quot;0\&quot;` 与 `\"0\"` 两种转义） | **运行态**取图 |
| 4 | `ListSymbolLibrary[0].PicMd5` | 符号 → 图 |
| 5 | `ListPictureMd5[0].PicMd5` | 图片表主键 |
| 6 | `ListPictureMd5[0].SourcePicture` | base64 内嵌副本（解码后 md5 必须 == 5） |

- 坐标只有一处：`matrix(a, 0, 0, d, tx, ty)`，`a = 宽/100`、`d = 高/100`。
  **整条 transform 重写**，不要只换 `matrix(...)`（母版可能带 `translate(80 80)` 前缀）。
- 双状态：`--states 2` 只补 `SymbolStateMd5Config` 的 `"1"`（轻量方案），
  完整结构方案（补第二条 ListSymbolLibrary / ListPictureMd5）实测**粘成空白**，不要用。
- 双状态按钮必须 `ActnType=sw`（切换），`prs`（点动）只会闪一下回常态。
- 一张 190×52 的图落到 100×100 局部空间再被 `a=1.9, d=0.52` 拉回，
  **净效果 1:1**，所以 PNG 必须正好是 `w×h` 像素。

---

## 3. 出图规格（`btnart.py`）

### 三层结构

| 层 | 画法 |
|---|---|
| 壳 body | 内缩 1px 圆角矩形 + 纵向 4 段渐变 |
| 内倒角 rim | 内缩 1.1px、1.5px 宽描边，竖向 `白 → 透明 → 黑` |
| 内容 | 图标 + 文字，作为**一组**整体居中 |

壳占满控件矩形（只内缩 1px）：把壳缩进去给落影视留位置，按钮会比标称高度矮，整排对不齐。

### 三种观感

| look | 做法 | 用在 |
|---|---|---|
| `machined`（默认） | 深色面 + 顶部倒角高光 + 底沿压深 | 主操作条、底部导航 |
| `glass` | 亮顶高光带 + 深底（老观感精修） | 客户点名要「以前那种亮按钮」 |
| `flat` | 单色 + 1px 边，无渐变 | 密集按钮条、次级按钮 |

### 硬指标

1. **白字对比度 ≥ 4.6:1**，从底色本身拿。`_readable()` 会在导入时把基色压深到位。
   琥珀最危险：白字压在 `#E8A33C` 上只有 2.3:1。
2. 字号自适应：2 字 23px / 3 字 20 / 4 字 18 / 5+ 16，再用 `ImageFont.getlength()`
   实测宽度压到不溢出，且 ≤ 0.48×高。不要用「字数 × 字号」估（中英混排差 20%）。
3. 按下态必须一眼分出：压深 ≥30% + 顶部内阴影带 + 内容下移 1px。
   只压深 10% 在暗色面板上等于没做。
4. 体积：190×52 单张 3–5KB，5 个双状态控件整体 < 95KB。
5. 图标 `box = clamp(0.40h, 12, 22)`；`play` 右移 `0.06box` 做光学居中；
   `refresh` 缺口留右上（-90° 起顺时针 270°），箭头在正上方。

### 不要做

斜向渐变（PNG 压不动）· `<filter>` 高斯阴影（体积翻倍、缩放发糊）·
调色板量化（横向阶梯）· 透明区 RGB 留黑（渗黑边）· 靠描边救对比度。

---

## 4. 命令

```bash
python scripts\doctor.py                                   # 环境 + 端到端演练（不写剪贴板）
python scripts\btn.py 启动 停止 复位 --states 2            # 生成并写剪贴板
python scripts\btn.py 启动 停止 复位 --states 2 --look glass
python scripts\btn.py 进料 出料 报警 --center               # 整排居中
python scripts\btn.py 启动 停止 --w 160 --h 44 --no-write   # 只生成，先验证
python scripts\design_sheet.py                             # 三种观感 × 六色对照图
```

参数：`--color`（6 色）`--icon`（5 种）`--look`（3 种）`--w/--h/--x/--y/--step/--center`
`--states 1|2` `--actn sw|prs` `--scale` `--preview` `--png-only` `--no-write --out`。

---

## 5. 已核实 / 未核实

- 已核实：`doctor.py` 端到端通过（3 个双状态按钮 53.7KB，varint / md5 六处 / 缓存落盘 / transform 全过）；
  三种观感、六种配色、`160×44` 小尺寸、`--center` 均实跑通过。
- 未核实：**粘贴到海为画布后的显示与运行态**（`native_acceptance: unverified`）——本机没装海为，
  无法实机粘贴。粘贴后先核三点：数值/图形是否落位、文字在属性面板与多语言里是否一致、
  运行态是否按 `SymbolStateMd5Config` 取到新图。
- 剪贴板只能容纳一次：粘贴后软件会清空，要再贴就重跑命令或再点一次网页的「一键复制」。

---

## 6. 与主链路怎么选

| 场景 | 走哪条 |
|---|---|
| 整页画面、多控件、要设计审查 | 主链路（项目源 → 编辑器 → `svgdata`） |
| 只补 1–5 个操作按钮、要反复改文案 | 本链路（`btn.py`，改一个字重跑一次） |
| 要双状态按钮（常态/置位两张图） | 本链路（`--states 2`） |
