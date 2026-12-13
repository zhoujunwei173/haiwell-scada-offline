# 自动缺口发现策略（不再靠点名学习）

`hmi-process-kit` 的全量学习不是一次性的。本库用
[覆盖矩阵](style-hpk-coverage.json) 把 **80 份作者文件**逐份绑定到具体知识资产：
每份文件都要有至少一个 `knowledge_target`（目标资产必须真实存在）、至少一条具体的
`learned_fact`（禁止写「已学习」这类空标记），以及逐条重算的 `sha256` / `bytes`。

## 以后怎么自动发现「还有没学的」

```powershell
python scripts/scan_style_hpk_gaps.py
python scripts/scan_style_hpk_gaps.py --source "$env:USERPROFILE\.workbuddy\skills\hmi-process-kit"
python scripts/scan_style_hpk_gaps.py --json 报告.json
```

不带 `--source` 时只比对技能内 80 条目归档（自包含、可移植）；带 `--source` 时会额外
扫描磁盘上真实的源技能，自动列出三类待学习项：

| gap 类型 | 含义 | 处理 |
|---|---|---|
| `unregistered_source_file` | 源技能新增了作者文件，覆盖矩阵里没有 | 读它、写知识资产、补覆盖矩阵该行 |
| `missing_source_file` | 矩阵里登记的文件在源技能已不存在 | 复核后更新矩阵与归档口径 |
| `source_changed` | 文件 sha256 / 字节数与矩阵不一致 | 重新学习变更内容并更新对应资产 |

另外还有库内一致性缺口：目标资产缺失、`learned_facts` 为空、状态不是 `learned`、
覆盖率不足 80/80 —— 任一命中即退出码 1（fail-closed）。
`scripts/node_modules/**` 的 1860 份第三方 npm 依赖永久排除，不计入作者文件，
排除理由写在 [源清单](style-hpk-source-manifest.json)。

## 本轮补齐了什么

上一轮覆盖了报警画面、曲线图来源缺口、6 主题 / 3 布局 / 5 模块 / 61 份 SVG 统计 /
60 项断言清单，但**设备语义、五页蓝图、全局交互机制、断言语义、4 张预览的视觉语言、
来源工作流与生成器校验规则**只做了登记，没有变成可用的设计知识。本轮新增：

| 资产 | 补齐内容 |
|---|---|
| [设备语义图鉴](style-hpk-equipment-semantics.json) | 61 份逐份语义、43 整机 × 6 部件、9+ 工艺族、43 个工艺编号反查、海为图库检索意图 |
| [五页蓝图](style-hpk-page-blueprints.json) | 5 页逐页字段 / 控件 / 门禁 / 状态派生 / 空态 / deferred + 20 条全局机制 |
| [门禁语义](style-hpk-gate-semantics.json) | 54 个断言调用点逐条中文意图，映射到 C01..C20 或人工复核 |
| [视觉语言](style-hpk-visual-language.json) | 4 张预览逐张视觉要点 + 画风结论（扁平细描边，**非伪 3D**）+ 触摸目标冲突 |
| [工作流](style-hpk-workflow.json) | 6 条任务入口映射、7 步流程、生成器 10 条校验规则、四项边界 |
| [覆盖矩阵](style-hpk-coverage.json) | 80 份文件逐份绑定知识资产，零抽样 |

## 边界

`evidence_level: reference_only`（蓝图 / 工作流为 `adapted_from_source`）；
`native_acceptance: unverified`；变量槽一律 `unbound`；不生成 PLC 地址、变量绑定或脚本；
浏览器 DOM/SVG 绝不注入 `svgdata`；无原生类型的模块一律 `deferred + reason`。
扫描脚本退出码 0 只证明**学习库与证据未漂移**，不代表海为端接受按它生成的
`svgdata`，也不代表粘贴 / 保存 / 重开 / 编译 / 下载 / 运行已验证。
