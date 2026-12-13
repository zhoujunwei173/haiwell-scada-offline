# 随动控件基线：一个变量推着一个可见量走（A10-G · 2026-12-01 学进技能）

「液面随动」这件事在这套工具链里有三条路，只有一条能直接用。这份基线把三条路的
取证结果、游标9 实例的硬结构、以及适配器改写了什么，一次写清——下次遇到「罐里
的液位要跟着变量升降」「阀位要跟着开度走」，先看这里，不要再从 MoveShape 试起。

## 什么时候用哪一条

| 需求 | 机制 | 状态 | 说明 |
|---|---|---|---|
| 罐/桶/池里的液面、料位、储量随变量升降 | `level` → 游标9（`HWCursor12`） | **available** | 绑 1 个 `HWNumVar` + 上下限，填充自己从底部长上来 |
| 整块图形随变量平移 | `travel` → `MoveShape` | blocked | `XYVarChg` 是绝对坐标；改尺寸还要 `HwHeigthVar` + `HwAdjustSizeEnable`，且必须宽高双绑 |
| 整块图形随变量旋转 | `rotate` → `RotateShape` | blocked | 没有干净实例，旋转中心未取证 |

登记表在 `assets/design/follow/follow-kinds.json`。`status` 一字不能借：`blocked`
的机制在 `follow_factory.normalize()` 里直接抛错，不会生成一个"看着像能用"的控件。

## 三条路的取证账

| 路线 | 结论 | 依据 |
|---|---|---|
| 件图画死液面 | 不成立 | r3 就是这样：液面画在桶件图里，PLC 怎么变画面都不动（用户 2026-12-01 指出「重新填充到水箱里面」） |
| `MoveShape` + `YVar` | 未定案 | 只绑 `YVar` 会把图甩到 x=0（`XYVarChg` 绝对坐标）；pixel 分支外层有 `if(wVarId>0)`，宽高必须双绑；`HwAdjustSizeEnable` 默认 false。三格探针已交付，用户未回报 |
| 游标9 `HWCursor12` | **可用** | 用户 2026-12-01 亲手在 Designer 里拖出并绑定变量，实例存档 `seq900101`（13961 B，1 个控件） |

## 游标9 实例的硬结构

逐字节核对过的五条，改任何一条前先看这里：

1. **符号框 = 图形层里那个唯一的 `<rect width height>`**。`<g>` 上没有宽高，所以改尺寸
   只能改这个 rect。不能用 `place_root`——它会按采集尺寸 45×222 等比缩放，78×147 的
   槽会缩成 33×146，液面块变成一根细条。
2. **填充不画在图形层**：实例里没有填充 rect，运行期按变量值绘制。想在预览里看到液面，
   只能自己按量程算比例画（`surface_y()`）。
3. **填充色有三份副本**：`symCache` 双重转义 JSON、`DynamicColorConfiguration` 属性、
   `<collection><item BackgroundColor>`。只改一处，属性面板一套、画面另一套。
4. **`EnabledBackgroundColor` 出现两次，语义不同**：`<g>` 上是**槽底色**，`<item>` 上是
   **填充是否生效**。关槽底色只能动第一处；关错第二处，液面整个消失。
5. **记录 ID 有两套**：`symCache` 里转义（`\&quot;ID\&quot;:1338`）、`<symdata>` 里明文
   （`\"ID\":1338`）。克隆两份必须整体平移（+1000 / +2000），否则两桶撞号。

另有一条容易踩的：`SymbolVariableUsing` 里的 `VariableID` 是原工程的变量记录号（实例
里是 **176**）。留着它，粘到别的工程可能挂到别人的变量上——必须归零，两种转义都要覆盖。

## 项目源怎么写

只写"要什么"，不写"用哪个控件"：

```json
{
  "id": "lvl_t101",
  "rect": [231, 152, 309, 299],
  "follow": {"kind": "level", "min": 0, "max": 1.5, "points": 2,
             "fill": "#9CC2E4", "var": "LT101_LEVEL"}
}
```

编译后自动变成原生节点：

```text
type      HWCursor12
template  seq900101:Cursor12_1
cursor    {min:0, max:1.5, points:2, fill:#9CC2E4, border:false, groove:false}
slots     ["HWNumVar"]        # 仍为 unbound，载荷里不留绑定
```

也可以直接写原生 `type: "HWCursor12"` + `cursor` 块，但 `follow` 与 `cursor` 不能同时写
（两个真值源）。参数范围：`min < max`、`points` 0–4、`fill` 必须 `#rrggbb`、槽位至少
8×20。`border` / `groove` 想开会被拒——液位条要贴壁，带边框会在罐里画出一个框，看着像
另一台设备。

## 适配器改了哪六处（`scripts/cursor9_factory.py`）

| 项 | 做法 | 踩错会怎样 |
|---|---|---|
| 身份 | `Cursor12_1` → 新 id；hwkey 保留尾号 `_513` | 长串先换，否则 id 把 hwkey 打碎 |
| 记录 ID | `id_offset` 整体平移，两种转义都扫 | 两份实例撞号 |
| 符号框 | 改 rect 宽高 + 根 `matrix(1,0,0,1,x,y)` | 用 place_root 就缩小，不是放大 |
| 量程 | `MinRange` / `MaxRange` / `HWPoints`，色段 `Max/MinValue` 同步 | 不同步，色段还按 0..100 判 |
| 填充/边框/槽底 | 三处颜色一起换；只关第一处 `EnabledBackgroundColor` | 关错液面消失；只改一处颜色不一致 |
| 变量槽 | 写设计意图名，`HWNumVar-id=0`，`VariableID` 归零 | 粘到别的工程挂到别人变量上 |

## 两条现场教训

1. **液面块会盖住搅拌轴**。载荷里所有件图一律排在控件之下，搅拌轴留在搅拌机件图里就会
   被液面块整根盖掉，罐里只剩一截断轴。做法是把**轴和桨搬进罐件图**（在液面块之下），
   露出液面的那段透出来、浸在液面下的那段被填充色盖住；搅拌机件图只留电机+法兰。
2. **填充色必须与罐底静态存液同色**。锥底是斜的，矩形块放进去会溢出罐壁，所以锥底那段
   仍由件图填色；两者不同色，接口处就是一道水平色带断层。

## 边界

- `native_acceptance: unverified`：游标9 的**粘贴 / 显示 / 运行**都还没在真屏上验过。
  模板进库是为了让全技能只有一个定义，不代表已经验收。
- 量程是设计参数，不是设备参数：`0–1.5 m` 只是占位，出图前按液位计铭牌改
  `follow.min/max`，并让读数块与液面块用同一个量程（两套比例会差出十几像素）。
- 磁翻板翻板列仍是静态件图（deferred）：液面动了，翻板不会跟着翻。
- `travel` / `rotate` 保持 blocked，直到有干净实例 + 实机回报；不要把探针结论当验收。
