# HMI 工艺画面学习库（hmi-process-kit → 海为）

第三套外部参考库，与 `style-u3/`、`style-v210-ro/` 并列，**互不替换**。
定位：把用户级技能 `hmi-process-kit` 的 **80 份作者文件全量学习**后，重写适配到
`haiwell-project/1.0` 的设计能力层。第一轮覆盖报警画面、曲线图与机读登记；
第二轮把「只登记统计」的部分也变成可用的设计知识：**设备语义、五页蓝图、全局交互机制、
断言语义、4 张预览视觉语言、来源工作流**，并建立自动缺口发现机制。

## 边界（先读）

| 项 | 口径 |
|---|---|
| 证据等级 | `reference_only`（蓝图 / 工作流为 `adapted_from_source`，趋势为 `adapted_not_in_source`），不替换既有 6 份机读资产 |
| 验收状态 | `native_acceptance: unverified`；不写成「已支持导入」 |
| 来源技能 | 只读；不 import、不执行、不修改其任何文件；运行时不依赖它 |
| 字节级证据 | `../../style-hpk-source.zip` 是 80 份作者文件的**逐字节只读归档**，不是运行时素材 |
| 设计文件 | 全部重写；与本技能对 `hmi-ui-design` 的 154 文件基线比对通过（零字节重复） |
| 平台层 | 仍用 15 类原生控件、`svgdata`、44 色令牌；浏览器 DOM/SVG 绝不注入载荷 |
| 变量 | 绑定槽一律 `unbound`；不生成 PLC 地址、变量绑定或脚本 |

## 全量覆盖证据

- 作者文件 **80 份**逐份 SHA256 登记在 [源清单](style-hpk-source-manifest.json)；
  `scripts/node_modules/**` 的 1860 份第三方 npm 依赖明确排除（非技能知识）。
- [覆盖矩阵](style-hpk-coverage.json) 把这 80 份**逐份**绑定到 14 份知识资产、
  251 条具体事实：9 类文件、零抽样、零空标记；每份都要求「至少 1 个真实存在的知识目标
  + 至少 1 条事实」。
- 61 份设备 SVG 逐份统计 `var()` 引用数（合计 1631）**并**逐份登记语义：
  43 整机 × 6 部件（258 项）、工艺族、43 个工艺编号反查。
- 6 套主题 × 14 槽位、3 套布局 × 4 区、5 模块、20 条全局机制、
  54 个断言调用点逐条语义、4 张 1024×600 预览逐张视觉要点全部机读化。
- 归档 80 条目与清单一一对应；复核脚本逐条重算。

## 目录（17 份）

| 文件 | 内容 |
|---|---|
| `style-hpk.md` | 画风与交互规范全文：三条硬规则、报警状态机、曲线图来源缺口与新增配方、配色/几何/设备/边界 |
| `style-hpk-alarm-contract.json` | ★ 报警画面完整契约：数据契约、状态机、界面结构、门禁、海为落点、内容检查 |
| `style-hpk-trend-recipe.json` | ★ 曲线图/趋势：来源缺口逐条举证、九条可迁移原则、海为趋势页配方、`deferred` 登记 |
| `style-hpk-modules.json` | 五模块字段、全局操作区、权限矩阵、PROC 数据契约、边界声明、五个断点 |
| `style-hpk-tokens.json` | 6 主题 × 14 槽位、AA 替换、对比度实测、海为适配约束 |
| `style-hpk-layouts.json` | 3 布局四区矩形、组件最小尺寸、IO 三栏分配、坐标换算契约 |
| `style-hpk-equipment.json` | 61 份 SVG 逐份哈希 / `var()` 计数 / 分组统计 |
| `style-hpk-verify-checklist.json` | `verify.cjs` 54 个静态断言调用点（实跑 60 项 / FAIL 0）分段登记 |
| `style-hpk-source-manifest.json` | 80 份源文件 SHA256 + 字节数 + 排除说明 |
| `style-hpk-coverage.json` | ★ 80 文件 × 知识资产覆盖矩阵，251 条事实，自动缺口判定依据 |
| `style-hpk-equipment-semantics.json` | ★ 61 份设备语义图鉴、258 项部件、43 工艺编号反查、海为图库检索意图 |
| `style-hpk-page-blueprints.json` | ★ 五页蓝图（字段 / 15 类控件 / 门禁 / 派生 / 空态 / deferred）+ 20 条全局机制 |
| `style-hpk-gate-semantics.json` | ★ 54 个断言调用点逐条中文意图与 `C01..C20` 映射关系 |
| `style-hpk-visual-language.json` | ★ 4 张预览逐张视觉要点、字号/描边/圆角层级、画风结论、触摸目标冲突 |
| `style-hpk-workflow.json` | ★ 6 条任务入口映射、7 步流程、生成器 10 条校验规则、四项边界与未做项 |
| `style-hpk-gap-policy.md` | ★ 自动缺口发现策略与补学流程 |
| `README.md` | 本文件 |

## 三个必须如实说明的结论

1. **报警画面：来源完整实现，已全量提炼。** 活动报警由设备 `trigger` 派生，确认与恢复分离，
   复位不清产量不自动启动；60 项冒烟断言实跑 PASS 60 / FAIL 0。
2. **曲线图：来源没有实现。** 80 份文件检索曲线/趋势关键词命中 0，4 张渲染参考图无时序曲线，
   `.plot` 是工艺链 SVG，指标正弦微动只驱动数字读数。本库的趋势页是**按可迁移方法论重写新增**
   （标记 `adapted_not_in_source`），不是从来源搬来的现成曲线图；绘图区在海为侧照旧 `deferred + reason`。
3. **来源画风是扁平细描边，不是伪 3D。** 1px 线、6px 圆角、纯色卡片、无渐变无投影；
   仅工艺链设备图形有轻微金属体积感。若项目要伪 3D 设备，须走原厂 PNG 图库，
   不得把浏览器 CSS 效果说成原生立体控件。

## 怎么用

1. 策划报警页时读 [报警契约](style-hpk-alarm-contract.json) 与本技能
   [报警配方](../../../references/design/page-recipes/alarms.md)；两者互补，不冲突。
2. 策划趋势页时读 [趋势配方](style-hpk-trend-recipe.json)；先接受「无原生趋势控件」这一事实，
   再按 `deferred` 口径登记 `requirements`。
3. 排五页内容 / 查门禁时读 [五页蓝图](style-hpk-page-blueprints.json)；
   写验收说明时读 [门禁语义](style-hpk-gate-semantics.json)，`analogue` 不等于已实现。
4. 选设备图时读 [设备语义图鉴](style-hpk-equipment-semantics.json) 取检索意图，
   再走 `picture_query → autoplace --apply → Shape + picture + is_part`，不用浏览器 SVG。
5. 取色/取布局时以本技能 `design-tokens.json` / `layouts.json` 为准，本库只作参考，
   颜色键必须命中 44 色令牌 `recolor` 白名单；画风细节看 [视觉语言](style-hpk-visual-language.json)。
6. **源技能有更新、或想确认「还有没学的」**：读 [缺口策略](style-hpk-gap-policy.md)，
   跑 `python scripts/scan_style_hpk_gaps.py --source <源技能路径>`；
   新增 / 删除 / 变更文件会自动列为待学习项，不需要人工点名。
7. **真正开始做一个项目时**：跑 `python scripts/hpk_design_advisor.py --source 项目/project.json`，
   把五页蓝图、报警契约、趋势 `deferred`、门禁、设备检索意图与实际项目源对齐后输出完整设计简报。

## 执行层：知识如何进入实际画面（2026-11-12 第三轮）

前两轮的成果只被「自证」脚本读取，不能影响任何一张生成的画面。第三轮补齐执行层：

| 落点 | 接入方式 |
|---|---|
| `scripts/hpk_design_advisor.py` | 统一加载本库 17 份资产 → 输出 `guidance` / `compact`；逐项复算 742 项，漂移 fail-closed |
| `scripts/design_plan.py` | **每次**审查报告新增 `hpk_guidance` 摘要；`--suggest` 输出新增 `hpk_reference` |
| `scripts/create_launcher.py` | 顾问脚本 + 本库 17 份资产随 `runtime/` 一起打包，离线项目同样可用 |
| `scripts/check_skill.py` | 新增「顾问 742/742」与「审查集成」两道闸门；端到端在 portable runtime 实跑顾问 |

顾问是**只读参考层**：不改变 C01..C20 判定、不修改项目源、不注入 `svgdata`、不读写源技能。
`design_plan.py` 若发现本库缺失会明确写 `hpk_guidance.status = unavailable`，由自检闸门 fail-closed，
不会静默略过。`native_acceptance: unverified`。

## 复核

```powershell
python scripts/verify_style_hpk.py
python scripts/verify_style_hpk.py --source "$env:USERPROFILE\.workbuddy\skills\hmi-process-kit"
python scripts/scan_style_hpk_gaps.py
python scripts/scan_style_hpk_gaps.py --source "$env:USERPROFILE\.workbuddy\skills\hmi-process-kit"
python scripts/hpk_design_advisor.py                  # 执行层：17 资产逐项复算（742 项）
python scripts/hpk_design_advisor.py --source 项目/project.json --json 项目/hpk-advice.json
python scripts/check_skill.py
```

`verify_style_hpk.py` 默认逐项展开 **751 项**，`--source` 追加真实源技能 80 文件哈希复算后
共 **832 项**；`scan_style_hpk_gaps.py` 默认 490 项、带 `--source` 491 项；
`hpk_design_advisor.py` **742 项**（17 资产 / 80 覆盖行 / 251 事实 / 54 门禁 / 61 设备 /
43 工艺编号 / 20 机制 / 5 页蓝图逐字段）。任一缺口即 fail-closed。
已用注入实证：临时源副本新增 1 文件、篡改 1 文件均报缺口并退出码 1，恢复后自动转 pass。

退出码 0 只表示学习库、覆盖矩阵与证据未漂移；**不代表海为端接受按它生成的 `svgdata`**，
也不代表粘贴 / 显示 / 保存 / 重开 / 编译 / 下载 / 运行已验证。`native_acceptance: unverified`。
