# 借鉴架构：机制借用，平台独立

用户约束：**借鉴 `hmi-ui-design` 的功能，但不改变其结构，另建全新技能**。后续追加要求：把它的**设计能力**也学进来。本文件逐项记录哪些被借用、哪些被替换、隔离如何证明；设计方法论层的追加记录见第七节。

## 一、隔离边界（可验证）

| 项 | 本技能做法 |
|---|---|
| 来源技能文件 | 全程只读；不 import、不复制其 `native_codec/`、不引用其运行时代码 |
| 设计知识 | 以**重写适配**方式落到本技能 `references/design/` 与 `assets/design/`，运行时不读取来源技能任何文件 |
| 目录 | 独立 `~/.workbuddy/skills/haiwell-scada-import/`，与来源技能无软链、无相对引用 |
| 运行时 | `add_runtime()` 只复制**本技能自己**的 `scripts/` + `assets/editor-kit/` + `assets/templates/` + `assets/platform/` + `assets/design/` 到项目 `runtime/` |
| 证据 | `assets/reference-integrity.json` 记录来源技能**现行 154 个文件**的 SHA256（`legacy` 字段另存旧 144 文件基线及外部升级审计：114 未变 / 30 改 / 10 增）；`check_skill.py` 每次重新扫描并逐文件比对，任何改动即 FAIL；另比对设计文件与来源 154 文件 SHA256 交集为空 |
| 依赖 | 仅 Python 3.9+ 标准库；不要求来源技能存在、不要求 Pillow、不要求 ACE/Jet、不要求 MCP 或浏览器自动化 |

来源技能的平台专属序列化内核（MFC CArchive 风格二进制、窗口归档、控件原型库）**完全不适用**于海为，因此没有移植价值；本技能改用真实采集模板的字符串级改写。

## 二、借用的 8 项机制

| # | 机制 | 来源形态 | 本技能形态 |
|---|---|---|---|
| 1 | 单一项目源 | `hmi-ui-project/1.0` | `haiwell-project/1.0`；`type` 直接用海为 15 类原生类型 |
| 2 | 需求独立登记 + 覆盖检查 | `check_coverage` / `check_project_coverage.py` | 同构重写：缺对象 / 错原生类型 / 孤立组件 / deferred 分别报告，退出码 0/3/1 |
| 3 | 一键可迁移启动器 | `open-editor.cmd` + `.ps1` + `add_runtime` | 同构重写：纯 ASCII、相对路径、探测 Python 3.9+（不要求 Pillow） |
| 4 | 会话身份与端口独占 | `Session.identity` + `SO_EXCLUSIVEADDRUSE` + `/api/identity` | 同构重写；身份含 config + catalog + runtime revision |
| 5 | Loopback 安全 | Host / Origin / Token / revision / 字段白名单 / CSP | 同构重写；新增 `native_types` 白名单校验与请求体 8 MB 上限 |
| 6 | 网页点选 + 局部编辑 | 补丁 / 撤销 / 页签 | 精简重写：文字、矩形、配色三类补丁，逐页还原 |
| 7 | 剪贴板安全 | 按名称注册、写前序号、写后全字节回读 + SHA | 同构重写；白名单只含 `svgdata`， receipts 记 `native_paste: not_checked` |
| 8 | 验收分层 | 内存回环 / 剪贴板回读 / 浏览器 / 原厂分别记录 | `check_skill.py` 全量实算 + 端到端 HTTP 冒烟；原厂一律 `unverified` |

## 三、替换的 5 项平台内容

| 项 | 来源技能 | 本技能 |
|---|---|---|
| 剪贴板格式 | 两个按名称注册的业务格式 | **`svgdata` 一个**；观测到格式 ID 49758 / 49829，禁止硬编码 |
| 载荷 | 原生控件二进制归档 + 窗口归档 | **38 B 固定头 + 变长 7-bit 长度前缀 + UTF-8 JSON `{Id,Text}` + 0x0b**；`Text` 为完整 SVG 控件树 |
| 控件库 | 12 类中性默认结构 | **15 类海为原生类型**，来自 21 份真实采集模板，零降级 |
| 绑定 | 默认 unbound / 可选 names | **一律 unbound**；按属性名启发式登记待绑定变量键，不写 names 模式，避免伪造工程身份 |
| 原厂验收 | 局部已验、部分分支未验 | **整体 `unverified`**，逐项列出未验证清单 |

## 四、为什么不融合进来源技能

融合需要把海为的 15 类塞进来源技能的 12 类 `kind` 枚举，会丢掉 5 类（HWBoard4、MoveShape、RotateShape、MutiSw、DataShowIput 等），并把单一平台的序列化内核改成双平台分支，破坏其现行 154 文件的验收基线（旧基线 144 文件保留在 `legacy` 审计字段）。独立技能保留全部原生类型，且来源技能零改动，是唯一不损失能力的方案。

## 五、本技能新增的 4 项能力（非借鉴）

1. `svgdata_codec.py`：从 37 份真实载荷反推并验证的编解码器，decode→encode 37/37 字节级 round-trip。
2. `control_factory.py`：模板级字符串改写，逐处登记替换（身份 / 位置 / 文字 / 配色），保持嵌套 JSON 与命名空间字节不变。
3. 21 份去重模板 + 37 份原始载荷回归证据 + 15 类控件映射 / 44 色令牌 / 65 符号 / 25 PNG，技能自包含。
4. 剪贴板写入默认关闭（`--with-clipboard` 显式开启），避免覆盖用户正在使用的组态软件剪贴板。

## 六、必须保持的诚实边界

- 网页预览 ≠ 海为画面；`svgdata` 载荷 ≠ `.hwdev` 工程。
- 结构检查通过 ≠ 海为接受；剪贴板回读一致 ≠ 粘贴成功。
- 变量键留空 ≠ 已绑定；模板改写 ≠ 已编译运行。
- 来源技能零改动哈希通过 ≠ 来源技能功能被复用；只是证明隔离。

## 七、设计能力借鉴（重写适配，2026-11-10 追加）

用户要求把来源技能的**设计能力**学进本技能。做法不是建立运行时依赖，而是把平台无关的方法论
按海为平台重写成自有的 5 份机读 JSON + 1 份设计记录模板 + 14 份设计文档 + 1 个校验脚本
（合计 20 份新增设计文件），见 [设计能力层](design/design-capability.md)。

| 来源能力（平台无关部分） | 本技能形态 | 必须替换的部分 |
|---|---|---|
| 七步需求引导 + 项目记录表 | [设计引导](design/design-intake.md)、[设计记录模板](../assets/design/design-brief.template.md) | 结果写进 `context`，`equipment/tasks` 缺失直接拒绝构建 |
| 6 类页面配方 + 1024×600 槽位 | [配方索引](design/page-recipes/README.md)、[page-recipes.json](../assets/design/page-recipes.json) | `role` 换成 `ROLES`；推荐类型换成 15 类；无原生类型标 deferred |
| 3 主题 × 15 色槽 + 3 布局 + 8px 栅格 | [设计系统](design/design-system.md)、[design-tokens.json](../assets/design/design-tokens.json)、[layouts.json](../assets/design/layouts.json) | 色槽映射到 44 色令牌；`recolor` 键必须命中令牌白名单、禁改纯白纯黑；字号受 10/12/16/20 实测值约束 |
| 组件先行 + s0/s1 + 11 状态词 | [组件先行](design/component-first.md)、[control-semantics.json](../assets/design/control-semantics.json) | 交付方式换成「原生控件 / 拆件 Shape」；仪表、填充、报警浏览、趋势如实标 deferred |
| 流程关系图 → 设备母版 → 实例 | [设备图鉴](design/equipment-atlas.md)、[equipment-masters.json](../assets/design/equipment-masters.json) | 母版输出为透明 PNG + `Shape` + `is_part`，不是 SVG 图元库 |
| 9 种交互契约 + 数值步长对齐 | [交互契约](design/interaction-contract.md) | 7 种映射到 15 类；`gauge/bar` 无原生落点；网页模拟不写绑定槽 |
| 4 组质量检查 + 双向覆盖 | [质量审查](design/quality-review.md)、[design_plan.py](../scripts/design_plan.py) | 校验收敛到项目源，退出码 0/3/1 与覆盖检查一致 |
| 追加式批次 + 失败留证 + 10 条交付不变量 | 沿用 `build_project.py` 的「输出目录必须不存在」+ `copies/<时间戳>/` | 不新增删除逻辑；同一根因连续两次未解决即停止 |

**隔离证明（可由 `check_skill.py` 复算）**：

1. `donor skill baseline current`：来源技能 154/154 文件 SHA256 与现行基线逐文件一致；`legacy` 旧 144 文件基线保留作宿主外部升级审计（114 未变 / 30 改 / 10 增，均非本技能写入）。
2. `design assets are rewritten, not copied`：44 份新增设计文件与来源 154 文件 SHA256 交集为空。
3. `design review logic`：示例项目源设计审查 `pass`；14 个故意构造的坏样本全部被 fail-closed 拒绝。
4. `end-to-end build/server`：设计资产与 `design_plan.py` 随 `runtime/` 打包，
   在技能目录之外用 portable 脚本对实际项目源实跑通过。

**边界不变**：设计能力全部 `status: proposed`，设计检查通过不等于海为接受；
网页模拟不生成工程脚本，变量绑定槽仍留空，所有报告带 `native_acceptance: unverified`。
本技能只借方法论与机制，不借来源技能的控件工厂、页面模板、序列化内核或原厂证据。

**补充边界**：图库能力（[图片库文件](picture-library.md)）来自**原厂软件安装文件与用户缓存**，
不是来源技能的内容。它与上面的「借鉴清单」并列但互不引用：7 份基础索引 + 1 份语义索引、
2 个工具脚本（`picture_library.py` / `picture_autoplace.py`）、2 份参考文档，
对来源技能 154 文件依旧零改动、零运行时依赖，图片字节也不复制进本技能。
自动选型是**本技能自己新增的行为**：生成画面时按 `picture_query` 检索并导出原厂 PNG，
该链路完全建立在原厂文件解析之上，与来源技能的设计方法论没有数据或代码耦合。
