# 自动调用原厂图库：契约与默认流程

本文件定义「**下次生成 HMI 画面时，技能必须自己调用图库图片**」的可执行契约。
它是对 [SKILL.md](../SKILL.md)「生成画面时的默认行为」的展开，与
[图片库文件](picture-library.md) 的格式取证部分互补：那里讲「图片库是什么」，
这里讲「生成画面时怎么自动用」。

## 一、触发条件

满足任一条件即必须执行本流程：

- 任务包含生成 / 修改 HMI 画面、画设备图、做预览图，且使用本技能；
- 项目源 `context.equipment` 里出现设备名（提升泵、阀门、搅拌机、罐体……）；
- 需要为 `Shape` 部件配图，或需要图标、按钮、指示灯、报警标记等视觉素材。

**禁止的替代做法**：写死一个 MD5、用色块或占位图代替、用 ImageGen 凭空画一张「设备图」、
把无名图片按尺寸猜成某设备。这些都会让画面看起来有图，但无法证明它是原厂素材。

## 二、`picture_query` 契约

`picture_query` 是**构建期请求字段**，只出现在原始项目源里，不是 `haiwell-project/1.0`
的模型字段。`autoplace --apply` 会把所有 `picture_query` 从写回源中移除。

| 形式 | 示例 | 说明 |
|---|---|---|
| 字符串 | `"picture_query": "提升泵"` | 中文设备词，最常用 |
| 字符串 | `"picture_query": "valve"` | 英文设备词 |
| 对象 | `"picture_query": {"query": "阀门", "size": "32x32"}` | 附带目标尺寸，用于打分 |

允许写在 `Shape` 上；写在其上时会补 `picture` + `is_part: true`，其它字段不动。
写在 `HWBoard4` 上会被拒绝（该控件不能显示图片），见 [图片库文件](picture-library.md)。
每个 `picture_query` 槽位都应有对应 `requirements` 条目；无命中时把该条目改为
`status: deferred` + `reason`，不要虚报已完成。

## 三、四层证据（决定能不能自动放）

| 级别 | 条数 | 证据来源 | 自动放置 |
|---|---|---|---|
| A `named` | 435 | `Scada.Develop.Symbol.dll` 中，PNG **之前**的 .NET `KeyValuePair` 多语言记录（`title-zh-cn` / `title-en`） | 是，`confidence: high` |
| B `context` | 177 | 80 份官方 `SystemWindow/*.hwExport` 的 `windowDocumentPicture` 引用 | 是，`confidence: medium` |
| C `terms` | 430 | DLL 内嵌 14 组矢量符号的中文标题，仅用于关键词归一 | 否 |
| D `visual` | 4259 | 尺寸 / 形态 / 主色 / 透明度 | 否，只列 `visual_candidates` |

**归属方向是关键**：名称记录在图片**之前**，不是之后。前 16 张 32×32 图标的名称依次为
「位显示 / Bit lamp、位设定 / Bit switch、字显示 / Word lamp、字设定 / Word switch、
多状态切换、数值显示输入、文本显示输入、实时数据显示输入、功能按钮、画面操作按钮、
配方操作按钮、图形、文本、移动图形、旋转图形、图片面板」，与本技能 15 类原生控件一一对应，
据此可证明关联方向。若按「图片之后的间隙」读，会整体错位一格，把「位设定」图标误标成「阀门」。

同一 MD5 有多语言之外的**冲突名称**时标 `ambiguous`（12 条），降为 `confidence: low`，
`autoplace` 跳过。繁简变体（水泵 / 水泵）不算冲突。

## 四、命令

```powershell
# 换机器或软件升级后：重建语义索引
python scripts/picture_autoplace.py build --install-root "D:\海为触摸屏组态\123" --cache-root "%USERPROFILE%\Documents\Haiwell Scada\Caches"

# 生成前先看候选（可选）
python scripts/picture_autoplace.py lookup --query 提升泵 --limit 5
python scripts/picture_autoplace.py lookup --query 阀门 --level named --size 32x32

# 默认必做：自动选型 + 导出 + 写回
python scripts/picture_autoplace.py autoplace --source 项目/project.json --asset-root 项目/assets/picture-library --out 项目/picture-plan.json --apply

# 逐项复核（447 项，fail-closed）
python scripts/picture_autoplace.py verify --report 项目/picture-semantics-verify.json
```

`autoplace` 退出码：`0` 全部槽位命中或本来就没有槽位；`3` 存在未放置槽位（部分命中或无命中）；
`1` 源文件 / 索引错误。退出码 3 **不是失败**，而是要求人工按 `unplaced` 登记 `deferred`。

## 五、产物字段字典

`picture-plan.json`（`haiwell-picture-plan/1.0`）：

| 字段 | 含义 |
|---|---|
| `slots` / `placed` / `unplaced` | 请求槽位数 / 自动放置数 / 拒绝数（整数） |
| `placements[]` / `unplaced_slots[]` | 已放置明细 / 拒绝明细（数组，两者与上面的计数分开存放） |
| `placements[].level` `evidence` `confidence` | A/B 级、证据类型、置信度；必须是可证明来源 |
| `placements[].name_zh` `name_en` | 原厂多语言名称，不是推测 |
| `placements[].md5` `file` `bytes` | 导出 PNG 的内容 MD5、文件名、字节数 |
| `placements[].component_patch` | 写回组件时合并的补丁（`picture` / `is_part` / 必要时 `rect` / `type`） |
| `unplaced_slots[].reason` | 无证明命中 / `HWBoard4` / 字节不可复现 / PNG 不完整 |
| `unplaced_slots[].visual_candidates` | 仅供参考的尺寸匹配候选，**不得**据此声称设备语义 |
| `equipment_suggestions` | 从 `context.equipment` 拆词给出的候选，不自动加组件 |
| `exports[].exported_md5` `matches_index` | 导出文件实际 MD5 与索引一致性 |
| `native_acceptance` | 固定 `unverified` |

`*.with-pictures.json`：由 `--apply` 生成的新文件，**从不覆盖原始项目源**；
所有 `picture_query` 已剥离，可直接交给 `design_plan.py` 与 `build_project.py`。

## 六、与构建链路的对接（已端到端验证）

```
project.json (含 picture_query)
   │ picture_autoplace.py autoplace --apply
   ├──> assets/picture-library/<md5>.png     （原厂真实字节）
   ├──> picture-plan.json                    （证据与置信度）
   └──> project.json.with-pictures.json      （干净的项目源）
          │ design_plan.py / build_project.py --asset-root assets/picture-library
          └──> adapt_board(): md5file + PicFileName + ListPictureMd5
                              + SourcePicture(base64) + SymbolId/SymbolGroupId
```

实测：提升泵 → `水泵 / Water pump 10`（1260 B）、阀门 → `阀门 / Valve12`（1039 B）；
`SourcePicture` 解码后 MD5 与索引一致，三处注册各 1 条，9 项改写全部记录。
`build_project.py` 报告 `assets.status: ok`、`assets.missing: []`、`downgraded_types: []`。

## 七、验收分层（不得互相替代）

- 语义索引通过 = 名称与图片字节的**文件层关联**可复算，不等于原厂认可该名称的语义；
- 自动放置通过 = 导出的 PNG 是真实原厂字节且引用写法自洽；
- **海为是否接受新生成的 `svgdata`、粘贴 / 显示 / 保存 / 重开 / 编译 / 下载 / 运行仍未实测**，
  所有报告固定带 `native_acceptance: unverified`；
- 图库图片不带变量绑定、不生成 PLC 地址或其它组态平台的脚本；变量槽仍 `unbound`。

## 八、自检闸门

`check_skill.py --with-import` 会把语义索引（四层计数、前 16 条名称与 15 类原生控件对齐、
22 个类别词表、14 组符号名、12 条歧义标记）、447 项语义复核逐条展开、6 个篡改坏样本、
以及一次真实 `autoplace` 冒烟（命中 / 拒绝 / 导出 MD5 / 写回不覆盖 / 无命中源拒绝放图）
逐项验证；portable runtime 内还会实跑一次 `lookup --query 提升泵`，证明离线也能自动选型。
任何一项不成立即 `FAILED`，不得通过放宽断言解决。
