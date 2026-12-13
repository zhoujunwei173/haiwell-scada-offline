# 报警记录画面固定配方：一个原生「报警表-新」控件

**定式（长期有效，2026-11-21 学进技能）**：报警记录页 = **一个** `HWAlarmTableControlNew` 控件。
不是把表头、行、格子一个个拼出来的"看起来像表格"的画面。

用户连续两次否掉拼格子方案，原话：

> 这不是原生控件啊，这是你自己生成的
> 你生成的还不是原生控件，你看一下组态软件里面的原生控件是什么样子的

这两句话是本文件的判据：**只要报警表的格子是生成器摆出来的，就不合格**，无论配色多接近。

- 适用范围：报警记录 / 历史报警 / 操作记录 / 历史报表这类"由宿主控件整块绘制"的页面。
- 硬边界：`native_acceptance: unverified`。本文只保证载荷结构与原厂实例同构，**不保证**海为端粘贴、显示、保存、编译、下载、运行通过。

---

## 1. 为什么必须用控件本体

`HWAlarmTableControlNew` 自己带这些能力，拼格子一个都拿不到：

| 能力 | 控件自身 | 拼格子 |
|---|---|---|
| 四个标签页（实时 / 未确认 / 已确认 / 历史） | 属性 `HwAlarmTableStyle="multiple"` + `HWAlarmTypeMultiple` | 得自己画、自己写跳转，且海为里没有"切标签页"的本地动作 |
| 表头带 + 行分隔线 + 列分隔线 | 宿主按 `HwTableStyle` 重绘 | 每一根线都是一个 Shape，改主题要全改 |
| 滚动条 | 内置（`ScrollBars`） | 无法实现 |
| 行号定位 / 翻页 | 内置 | 无法实现 |
| 报警中 / 已确认 / 已恢复三套文字色 | 根属性 `HwAlarmingColor` / `HwAlarmConfirmColor` / `HwRecoverColor` | 静态色，运行态不随状态变 |
| 列宽 / 列顺序 | 属性 `HWAlarmContent` | 改列要重排所有 rect |
| 运行态数据 | 绑定报警组后自动填 | 永远是死数据 |

拼格子方案还额外制造了两个问题：36 个控件让页面载荷从 200 KB 涨到 1 MB 级；每个格子都要 `image_face` 烘 PNG，图一张都不能少，否则运行后丢整层。

---

## 2. 控件本体：三层结构与来源

真实实例来自本机工程库 `windowDocument` 中的一页（非编造）：根 `<g>` 上

```
sym-type="HWAlarmTableControlNew"  v="0.2"  id=…  hwkey=…
HwTableStyle='{…33 键…}'
HWAlarmContent='{&#xD;&#xA;  &quot;AlarmTime&quot;: &quot;10&quot;, …}'
HwAlarmTableStyle="multiple"
HWAlarmTypeMultiple="realtime,history,noConfirmAlarm,confirmAlarm"
ScrollBars="0"
```

内部是三层：

```
<g sym-type="HWAlarmTableControlNew" v="0.2" …>        ← 属性层（真正决定外观）
  <hwsymbol control="HWAlarmTableControlNew"
            ChangeToPicture="true" name=… />           ← 控件声明
    <collection selectIndex="0">                       ← 属性面板的数据源
      <NewHWAlarmContent>   每列一个 item（Checked / InputCharas）
      <NewHWAlarmTypeSingle>    单标签页模式勾选
      <NewHWAlarmTypeMultiple>  多标签页模式勾选
    </collection>
    <g><g localid="HWAlarmTable">                      ← 设计态快照
        5 × rect   外框 / 面 / 活动标签 / 表体 / 表头带
        13 × line  4 根列线 + 8 根行线 + 1 根表头下划线
        14 × text  标签页字 + 表头字 + 示例行
```

**快照只是"当前样式的渲染结果"**，运行态由宿主（`HWAlarmTableControlNewLoad()`）按
`HwTableStyle` 重画，快照仅作初值。所以改样式必须**同时**改属性 JSON 和快照图元，
只改一边会出现"设计器里是新色、一运行跳回旧色"。

控件定义在 `D:\海为触摸屏组态\123\Scada.Develop.Symbol.dll`，同一份 DLL 里共有 **465 个 `<symbol>`**。15 类只是历史采集样本，不是软件支持范围——本控件就是样本外的第 16 类。

### 模板

| 项 | 值 |
|---|---|
| 文件 | `assets/templates/seq900001_20261121-120000-000_nativealarm.svgdata.bin` |
| 索引名 | `seq900001:HWAlarmTableControlNew_1` |
| sha256 | `54c1ea3a9134925260db34cd6045fe4de64748c373de8b7f7c726e7873c6b332` |
| 字节 | 11411 |
| 覆盖类型 | `["HWAlarmTableControlNew"]` |

模板由真实实例派生，做了四件归一化：`id` / `hwkey` 去实例化、根 `transform` 归 identity、`HwTableStyle` 回原生默认、占位文字改中文（实时 / 未确认 / 已确认 / 历史、报警时间 / 变量名 / 报警内容 / 类型 / 变量全名 / 确认时间）。

**不要**为了"看起来更整齐"新建第二个报警表模板；一个类型一个模板，改外观走属性。

---

## 3. 项目源写法

```json
{
  "id": "al_al_table",
  "type": "HWAlarmTableControlNew",
  "template": "auto",
  "rect": [137, 99, 1006, 440],
  "table_style": {
    "HeaderColorHexStr": "#216BB1", "HeaderTxtColorHexStr": "#FFFFFF",
    "FillColorHexStr": "#FFFFFF", "TxtColorHexStr": "#243B58",
    "LineColorHexStr": "#CCD8E8", "BorderColorHexStr": "#8FA6C0",
    "TitleBackColorHexStr": "#216BB1", "TitleTxtColorHexStr": "#FFFFFF",
    "TitleBorderColorHexStr": "#8FA6C0",
    "HwAlarmingColor": "#A5342B", "HwAlarmConfirmColor": "#C77A16",
    "HwRecoverColor": "#237F4B",
    "HeaderFontSize": 14, "InnerFontSize": 12
  },
  "columns": {
    "AlarmTime": 16, "AlarmValue": 7, "AlarmText": 20,
    "AlarmType": 10, "VarFullName": 14, "ConfirmTime": 10
  }
}
```

四条硬规矩：

1. **不许写 `text`**。表格控件没有 `<textBlock>`，`control_factory.compose()` 遇到 `_FREE_SCALE_TYPES` 且带 `text` 会直接 `raise ValueError`。标题、列名全在控件内部。
2. **矩形是显示槽位，不是内画布**。`rect = [x0, y0, x1, y1]`（右下角坐标，不是宽高），必须落在内容区 `x ∈ [137, 1006]`。
3. **`columns` 的值是相对份数（字符串语义）**，不是像素。宿主按总和等分槽位宽度。
4. **`frame` / `hw_backcolor` / `image_face` 都不给**。控件自带白底与外框，再叠一层就是双线；表格不是单色矩形，`hw_backcolor` 只认两态背景，语义不对。

---

## 4. 样式：33 键里真正要动的 14 个

`HwTableStyle` 共 **33 键**，每个颜色都有**两份**：`XxxColor`（`#RRGGBB`）与 `XxxColorHexStr`（同值）。Designer 的属性面板读 `HexStr`，渲染与快照读裸键，**必须成对写**。

| 角色 | 键 | clear-blue 取值 |
|---|---|---|
| 外框 | `BorderColorHexStr` | `#8FA6C0` |
| 表体面 | `FillColorHexStr` | `#FFFFFF` |
| 正文 | `TxtColorHexStr` | `#243B58` |
| 网格线 | `LineColorHexStr` | `#CCD8E8` |
| 表头面 | `HeaderColorHexStr` | `#216BB1` |
| 表头字 | `HeaderTxtColorHexStr` | `#FFFFFF` |
| 标签栏面 | `TitleBackColorHexStr` | `#216BB1` |
| 标签栏字 | `TitleTxtColorHexStr` | `#FFFFFF` |
| 标签栏边 | `TitleBorderColorHexStr` | `#8FA6C0` |
| 表头字号 | `HeaderFontSize` | `14` |
| 正文字号 | `InnerFontSize` | `12` |
| 报警中 | `HwAlarmingColor` | `#A5342B` |
| 已确认 | `HwAlarmConfirmColor` | `#C77A16` |
| 已恢复 | `HwRecoverColor` | `#237F4B` |

三个行状态色**是根属性、不在 `HwTableStyle` 里**——它们决定运行态每行的文字颜色。拼格子做不到这件事。

快照图元按**几何角色**重涂，绝不按色值匹配：原生默认主题里外框、网格线、正文、表头字四个角色共用 `#000000`，按值替换会把表头字一起改掉。`_RECT_ROLES` 就是这张几何表：

```
(0, 0)   → BorderColorHexStr     外框
(1, 1)   → FillColorHexStr       面（内缩 1px）
(3, 3)   → TitleBackColorHexStr  活动标签
(3, 53)  → FillColorHexStr       表体
(3, 53)  → HeaderColorHexStr     表头带（同原点，后画的盖住前者）
```

---

## 5. 列宽：官方默认会把时间截断

官方默认 `10 / 8 / 20 / 12 / 15 / 10`（总和 75）在 869 px 宽的槽位里，第一列只剩约 116 px，`2026-11-21 10:24:05` 被截成 `2026-11-21 10:24...`。

定稿 `16 / 7 / 20 / 10 / 14 / 10`（总和 77）：

| 列 | 份数 | 869 px 下约宽 | 理由 |
|---|---:|---:|---|
| `AlarmTime` 报警时间 | 16 | 180 | 必须放得下 `YYYY-MM-DD HH:MM:SS` |
| `AlarmValue` 报警值 | 7 | 79 | 数字短 |
| `AlarmText` 报警内容 | 20 | 226 | 最长文本 |
| `AlarmType` 类型 | 10 | 113 | 二到四字 |
| `VarFullName` 变量全名 | 14 | 158 | 通常 `设备_变量` |
| `ConfirmTime` 确认时间 | 10 | 113 | 允许截断，可接受 |

改列宽只影响 `HWAlarmContent`，不动任何几何。

### 列宽必须同时写三处（2026-11-21 实测）

同一个列表在控件里存了三份，Designer 的属性面板读的是**后两份**：

| # | 位置 | 形态 |
|---|---|---|
| 1 | `HWAlarmContent` 属性 | `{"AlarmTime":"16",…}`（转义 JSON） |
| 2 | `<NewHWAlarmContent>` 子集合 | 每列一个 `<item Checked="true" AlarmKey="AlarmTime" InputCharas="16" />` |
| 3 | `NewHWAlarmContentItems` 属性 | `[{"Checked":"true","AlarmKey":"AlarmTime","InputCharas":"16",…}]` |

只改第 1 处的后果：画布按新列宽排，但打开「报警内容」属性面板看到的是出厂
`10/8/20/12/15/10`；操作员在面板里点一下确定，出厂值就被写回，交付的列宽失效。

`apply_table_columns()` 现在三处同写，返回的改动记录带 `paths` 字段：
`["HWAlarmContent", "NewHWAlarmContent", "NewHWAlarmContentItems"]`。
`Ordinal`（行号列，`Checked="false"`，`InputCharas="4"`）不在 `columns` 里，保持原值。

校验：`verify_alarm_page.py --payload` 会把三处读出来逐列比对，任何一处不一致直接 fail。

---

## 6. 页面级配合（否则控件再对也不像样）

| 项 | 要求 |
|---|---|
| 骨架 | 44 px 头部 `#203C60` + 120 px 导航 + 底栏，与其它页同一套 clear-blue |
| 表体槽位 | `[137, 99, 1006, 440]`，即 869 × 341；高度留给 10 行左右 |
| 底图 | **不画表头带、不铺网格、不画行列线**。控件自带白底外框，底图再画就是双线 |
| `make_graphics.extra_alarms` | **清空**。早期为拼格子绘制的表格底图必须删掉，否则残留在底图里 |
| 说明行 | 表体下方两条 `TxtBlock`：`note1 [143,444,1006,460]`、`note2 [143,462,1006,478]`，写"双击行可查看报警详情""标签页可切换实时/历史"之类操作提示 |
| 统计行 | **不另做**。"活动报警 N 条 / 已确认 N 条"由通用底栏状态卡承载，页面里再放一行就是重复 |
| 页面控件总数 | 报警页约 **21 个**（1 表 + 标题 + 说明 + 导航 + 底栏）。超过 30 个基本可以判定又回去拼格子了 |

---

## 7. 实现要点（改技能代码时看这节）

| 位置 | 行为 |
|---|---|
| `control_factory._FREE_SCALE_TYPES` | 含 `HWAlarmTableControlNew`，走 `place_root(free=True)`：**双轴独立缩放**（`matrix(1.1888,0,0,0.8217,137,99)`），不是等比 |
| `control_factory.apply_table_style()` | 按 `_RECT_ROLES` 重涂 5 rect、13 line、14 text，并把每个颜色写成**双份键** |
| `control_factory.apply_table_columns()` | **三处同写** `HWAlarmContent` / `<NewHWAlarmContent>` 的 `InputCharas` / `NewHWAlarmContentItems`，值统一转字符串 |
| `control_factory._attr_unescape()` | 属性里是 JSON-in-attribute：`&quot;` + `&#xD;&#xA;` 数字实体；`&amp;` 必须**最后**展开，否则 `&amp;quot;` 会被多解一层 |
| `project_source.ROLES["table"]` | 含 `HWAlarmTableControlNew` / `HWHistoricalDataTable*` / `HWOperationLog`；**别塞进 `reading`**——那正是"36 个格子也算报警表"的漏洞 |
| `runtime_context.Session.native_types` | `control-map` ∪ 模板 `types`，否则 `server.py` 启动即报 `unsupported native type` |
| `design_plan` 类型白名单 | C05 同样改用 `project_source.native_types()`；三处（`project_source` / `design_plan` / `runtime_context`）必须同步 |
| `app.js nativeTableNode()` | 预览层画标签页 / 表头 / 行 / 滚动条，列由 `columns` 驱动；`paintNative` 对表格**不加**编辑器自带的 4 px 圆角和 3 px padding（那是给控件壳的） |
| `design_plan` C16 | 认 `hw_backcolor`；表格不声明它 |
| `design_plan` C23 | 允许声明两态背景的 `TxtShowIput`——**但这不意味着报警表可以用 TxtShowIput 拼**，见下节反例 |

---

## 8. 反例（这两条已经踩过，别再踩）

| 反例 | 用户判定 | 原因 |
|---|---|---|
| 36 个格子全走 `image_face` 烘 PNG | 否 | 图是生成器画的，不是控件；运行后全靠图，缺一张丢一层 |
| 36 个 `TxtShowIput` + `hw_backcolor` 填色 | 否 | 颜色对了、结构仍是拼的；没有标签页、滚动条、行状态色 |
| 用 `MutiSw` / `BitSw` 做切换 | 否 | 模板头带 `<g sign="svg" state-count="0">` 残层，原厂整层丢图 |
| 给表格传 `text` 当标题 | 报错 | 表格无 `<textBlock>` |
| 只改 `XxxColorHexStr` 不改裸键 | 隐性问题 | 快照保持旧色，设计器与运行态不一致 |

---

## 9. 验收

```bash
# 项目源级：报警页定式（原生表控件、列宽、双份键、无拼格子、无图元残留）
python scripts/verify_alarm_page.py --source 项目/project.json

# 构建产物级：载荷里真的只有一个原生表、零 <image>、零残层
python scripts/verify_alarm_page.py --catalog 项目/build-rN/session/pages.json

# 技能自检（含本文件存在性与模板登记）
python scripts/check_skill.py
```

三项都过只代表**参数与结构自洽**。真机仍需在 Haiwell Designer 里粘贴一次，确认属性面板显示「报警表-新」、四个标签页存在、行能滚动。

---

## 10. 已知未验证

- 属性面板是否显示为「报警表-新」（模板从工程库派生，未在 Designer 里实地打开属性面板核对）。
- 运行态列宽是否按 `HWAlarmContent` 的份数精确分配（设计态快照只有 6 列 8 行示例）。
- `ScrollBars="0"` 的实际含义（关闭 / 自动），当前取值来自真实实例。
- 报警组绑定方式（本技能不生成变量绑定，槽位全部 `unbound`）。
