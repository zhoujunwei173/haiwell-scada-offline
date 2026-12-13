# CMD 网页导入工作流

## 全链路

```
设计记录 / 配方 (assets/design/*, references/design/*)
        │  design_plan.py --suggest / --source
        ▼
design-review.json (20 项设计审查)
        │
        ▼
project.json (haiwell-project/1.0，含 picture_query)
        │  picture_autoplace.py autoplace --apply  【生成画面时默认必做】
        ▼
project.json.with-pictures.json + assets/picture-library/<md5>.png + picture-plan.json
        │  build_project.py --allow-copy --asset-root <导出目录>
        ▼
coverage.json + pages.json + source/project.json
        │  prepare_session.py
        ▼
session/session.json + session/pages.json
        │  create_launcher.py (add_runtime)
        ▼
runtime/{scripts,assets} + open-editor.cmd + open-editor.ps1
        │  双击
        ▼
127.0.0.1:<port> 网页编辑器（点选 / 改文字位置配色）
        │  /api/check 或 /api/copy
        ▼
control_factory.compose -> svgdata_codec.encode -> clipboard_win.publish("svgdata")
        │  用户手动
        ▼
Haiwell Cloud Scada Designer 画布 Ctrl+V   [未验证]
```

## 步骤 0：先定内容，再选控件

新项目或大幅改版先按 [设计引导](design/design-intake.md) 走七步顺序：行业/场景 → 设备工艺关系 →
操作者任务与页面 → 画布与现场约束 → 素材复用计划 → 代表页布局色调 → 全套页面。
填 [设计记录模板](../assets/design/design-brief.template.md)，不要一上来问配色。

```powershell
python scripts/design_plan.py --suggest overview          # 列模块 + requirements 骨架
python scripts/design_plan.py --source 项目/project.json --out 项目/design-review.json
```

`design_plan.py` 对**实际项目源**逐项重算 20 项检查（`C01..C20`），退出码 `0 pass / 3 warn / 1 fail`；
`warn` 不阻断构建但必须写进交付说明，`fail` 必须修好。它不修改项目源、不写剪贴板，
报告固定带 `native_acceptance: unverified`。规则见 [质量审查](design/quality-review.md)，
资产见 [设计能力层](design/design-capability.md)。

## 步骤 1：准备项目源

复制 `assets/project-source.example.json`，按实际设备、位号、页面改写。必须显式列出 `requirements`，它独立于 `components` 登记，覆盖检查才能发现「漏了需求」而不是「只列已生成对象」。
`context` 至少写 `equipment` / `tasks`；可选 `context.design = {theme, layout, recipe}` 与
顶层 `design_simulation`（只被设计校验读取，不进载荷），见 [交互契约](design/interaction-contract.md)。

组件 `template` 用 `seqNNNNNN:<原控件ID>` 精确定位一份真实模板；写 `auto` 时按 `type` 取该类型第一份模板。可用键见 `assets/templates/template-index.json` 与 `check_skill.py` 的模板索引断言。

## 步骤 1.2：自动调用原厂图库（默认必做）

只要画面里需要厂图（设备、阀门、图标、指示灯），就在组件上写 `picture_query`，
不要写死 MD5、不要用占位图、不要凭空绘制。技能自己检索、选型、导出真实 PNG：

```powershell
python scripts/picture_autoplace.py autoplace --source 项目/project.json `
  --asset-root 项目/assets/picture-library --out 项目/picture-plan.json --apply
python scripts/picture_autoplace.py verify --report 项目/picture-semantics-verify.json
```

产出 `project.json.with-pictures.json`（**不覆盖原源**，且已剥离所有 `picture_query`），
后续设计审查与构建都改用这份源。`picture-plan.json` 逐条给出 `level` / `evidence` /
`confidence`；`unplaced > 0` 时看 `unplaced_slots`，如实把对应需求记为 `deferred + reason`，
**不得从 `visual_candidates` 里挑一张无名图片冒充设备**。契约见
[自动调用原厂图库](picture-autoplace.md)，格式取证见 [图片库文件](picture-library.md)。

`Shape` + `picture` + `is_part` 的写法不变；复制时 `adapt_board()` 自动写入
`md5file` / `PicFileName` / `ListPictureMd5` 与 `SourcePicture`。

## 步骤 1.5：把设备与管路切成部件（可单独拖动）

底图只保留**画不出来的东西**（图框、面板、卡片底色、槽位虚线）。设备与管路要拆成
一件一张透明 PNG，各装一个 `Shape` 控件，组件上写 `picture` + `is_part: true`：

```python
{"id": "ov_dev_t101", "type": "Shape", "rect": [81,159,158,292],
 "text": "", "picture": "parts/dev_t101.png", "is_part": True}
```

切图要点（参考交付项目的 `tools/make_parts.py`）：

1. 在 **1024×600 全透明画布**上用**页面绝对坐标**只画这一件；
2. 裁到 alpha 包围盒，`rect` 直接取同一包围盒（不要另建坐标表，否则早晚对不上）；
3. 四周留 1px 抗锯齿余量，PNG 存 RGBA；
4. 断言 `rect` 宽高 == PNG 尺寸、非全透明、不越出画布；
5. 把 23 张部件按 `rect` 拼回去，与"一次性画整张 P&ID"逐像素比对，**alpha 差异必须为 0** ——
   这一步是"拆件没画坏"的唯一硬证据。

底图生成侧加拆件开关（如 `--split-parts`）：有工艺图的页面只输出设备标签文字，
一件图形都不画，底图 PNG 会从 21 KB 降到 5 KB 量级。

> 没有 `is_part` 标记，`include_board=False`（「只复制控件」）会把整张 P&ID 一起丢掉，
> 用户拿到的就只剩卡片。`check_skill.py` 已把这条做成闸门。

## 步骤 2：同源构建

```powershell
python scripts/build_project.py --source 项目/project.json.with-pictures.json --out 项目/build-r1 --port 18790 --allow-copy --asset-root 项目/assets/picture-library
```

- 没有 `picture_query` 的纯控件项目，直接用 `项目/project.json` 即可。
- `--asset-root` 必须指向步骤 1.2 的导出目录，否则 `picture` 路径解析不到，`assets.missing` 会列出缺失文件。

- 输出目录必须不存在，且不能位于技能安装目录内；历史批次保留不覆盖。
- 覆盖状态 `fail` 时**停止生成**，并保留 `coverage.json` 供排查；`partial`（有 deferred）允许继续查看与复制已实现内容。
- 省略 `--allow-copy` 时 `copy_authorized=false`，网页只能预览与结构检查。
- 端口被占用时 `start_editor.py` 会先探测并校验 `/api/identity`；不匹配就报错并提示换端口，不会误连别的服务或打开错误页面。

产物：

| 文件 | 用途 |
|---|---|
| `coverage.json` | 需求映射报告 |
| `pages.json` | 每页完整模型（同源） |
| `source/project.json` | 项目源快照 |
| `session/session.json` | 会话配置（catalog / port / copy_authorized） |
| `session/pages.json` | 会话内页面模型 |
| `runtime/` | 可迁移运行时（脚本 + 编辑器 + 模板 + 平台数据） |
| `open-editor.cmd` / `.ps1` | 纯 ASCII 相对路径启动器 |
| `build-report.json` | 源哈希、覆盖状态、页数、原生类型、边界声明 |

## 步骤 3：网页编辑

双击 `open-editor.cmd`。启动器探测 Python 3.9+（排除商店别名），以 `-X utf8` 启动本地服务并把日志写入 `launcher.log`。

网页能力：

- 页签切换；画布按 1024×600 缩放显示**设计视图**（矩形 + 类型 + 文字），不是海为渲染。
- 点选控件后改文字、X/Y/W/H、原色→新色、变量名 + 变量类型；「应用修改」生成补丁，逐条累计，复制时一并提交。
- 「还原本页」清空补丁并回到源模型。
- 「检查结构」：`/api/check` 只生成载荷并回报体积 / 替换次数 / 原生类型，**不写剪贴板**。
- 三档复制（`/api/copy`）：**整页（底图＋控件）** 默认；**只控件** 传 `include_board: false`，
  载荷里去掉 picture 控件（`compose(..., include_board=False)`）；**只底图** 传 `selection: ["<底图id>"]`。
  三档都写 `svgdata`，且都接受 `include_board` 字段（`/api/check` 同样支持，便于核对数量）。
- **单控件复制**：每个控件自带入口——画布上 hover 出现右上角「复制」角标，清单每行右侧也有「复制」。
  两者都只发 `selection: [id]`，载荷里只有这一个控件（没有底图、没有邻居），粘贴后落回原绝对坐标，
  选中即可绑变量、拖动或再复制一份。
- **粘完"像一张图"不是图**：整页粘贴后所有符号处于选中态，海为给每个对象画一圈橙红虚线，
  包围盒并集等于整张画布，于是看上去像一张图片（且底图那枚 1024×600 `Shape` 永远在最底层）。
  判定依据：`compose()` 产物里 `dasharray` / `FF4500` 均为 0，底图 PNG 里橙红像素为 0。
  交给用户时必须写明：**先 Esc 或点空白处取消选择，再单击单个文字**；要一次看清分层，
  用「只控件（不含底图）」粘一次。
- **变量名**：只登记命名意图，进清单、`report.variables` 和 `copies/<时间戳>/variables.md`；
  载荷里的绑定槽位保持空，粘贴后在海为里点选。原因见 validation-status「不伪造绑定」。

## 步骤 4：粘贴（未验证）

到 Haiwell Cloud Scada Designer 画布按 `Ctrl+V`。**注意：中途不要在 WorkBuddy 页面按 Ctrl+C**，网页复制会覆盖剪贴板中的 `svgdata`。

复制成功后 `copies/<时间戳>/` 落盘：`svgdata.bin`、`model.json`、`patches.json`、`report.json`、`receipt.json`；有变量命名时多一份 `variables.md`。`receipt` 含 SHA256、`exact_readback: true`、写入前后剪贴板序号，以及 `native_paste: not_checked`。

## 安全约束

- 服务只绑 `127.0.0.1`；POST 必须带正确 Host / Origin / 随机令牌 / 模型修订，字段白名单为 `revision / sequence / patches / selection / page_id`。
- 每次复制前重新取 `/api/status` 的剪贴板序号；服务端写前再核对一次，不一致就拒绝。
- `clipboard_win.publish` 白名单只允许 `svgdata`；不发布其它格式、不重放 OLE 指针。
- 请求体上限 8 MB；载荷上限 16 MB。

## 验收命令

```powershell
python scripts/design_plan.py --source 项目/project.json --out 项目/design-review.json
python scripts/check_project_coverage.py --source 项目/project.json --pages 项目/build-r1/pages.json --out 项目/coverage-check.json
python scripts/check_skill.py --with-import
```

## 不要做的事

- 不要把生成的 `svgdata.bin` 当成 `.hwdev` 工程，也不要试图直接改写加密工程文件。
- 不要在未验证前宣称「已支持导入海为」。
- 不要自动填变量 / 造 PLC 地址 / 写脚本或联锁逻辑。
- 不要在用户正在组态软件里复制东西时替他执行真实剪贴板写入（默认关闭，需 `--with-clipboard`）。
- 不要把「设计审查 pass / 覆盖检查 complete / 载荷结构 PASS」当成海为原厂验收；三层各自独立记录。
- 不要把仪表、百分比填充、报警浏览、趋势映射到几何动画控件后计为完成，必须写 `deferred + reason`。
