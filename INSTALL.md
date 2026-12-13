# 安装说明 · haiwell-scada-import v1.0.1

本目录是一个完整的 Antigravity 用户级技能包（已适配 D 盘全局路径 `D:\Antigravity\skills\haiwell-scada-import`，通过 `~/.gemini/config/skills` 联接自动发现）：不编译、不联网、不读写其他技能、不写注册表。

---

## 1. 环境要求

| 项 | 要求 | 说明 |
|---|---|---|
| 操作系统 | Windows 10 / 11 | 剪贴板桥走 Win32 API；本地编辑器只绑 `127.0.0.1` |
| Python | 3.9 及以上（本包实测 3.13.14） | `open-editor.cmd` 自动探测解释器，不写死路径 |
| Pillow | ≥ 9.0（本包实测 13.0.0） | `image_face` 图形源渲染与文字墨迹实测必需；缺失时按钮 / 输入框 / 指示灯无法出图 |
| 中文字体 | 系统自带 `msyh.ttc` / `simhei.ttf` | 字形量测与出图使用；缺失时载荷审计报 warn |
| 海为组态软件 | Cloud Scada Designer 3.50.x（**可选**） | 只有"原厂图片库检索 / 自动配图"与 4 道图库自检闸门需要；不装也能做项目源、设计审查、构建控件与复制 |

装依赖：

```powershell
python -m pip install -r requirements.txt
```

---

## 2. 安装

确认路径形如 `D:\Antigravity\skills\haiwell-scada-import\SKILL.md`（并通过 `%USERPROFILE%\.gemini\config\skills` 联接指向 `D:\Antigravity\skills`），即 `haiwell-scada-import` 直接落在 `skills\` 下，不要再套一层同名目录。

> 用户级技能**新建后需新开一个会话**才会出现在技能列表：技能索引在会话启动时装载。

---

## 3. 安装后自检

```powershell
cd "D:\Antigravity\skills\haiwell-scada-import"
python scripts\check_skill.py --summary-only
```

期望 `ALL_PASS  42/42 checks`，退出码 0。逐项展开用 `python scripts\check_skill.py`；
再加 `--with-import` 会追加端到端构建与本地服务冒烟，汇总为 `43/43`。
自检全部针对磁盘实际文件重算，不沿用先前结论。

以下两类结果与**宿主环境**有关，属预期，不代表包损坏：

1. `donor skill baseline current` 显示 `host-skip: donor skill absent …`。
   该闸门只审计本机"被借鉴的来源技能"文件是否被改动；本机没有这个技能就没有审计对象，
   而本包是自包含的（运行时不 import、不读取来源技能）。
2. 未安装海为软件时，`picture library recomputed` / `picture semantic recomputed` /
   `system symbol library recomputed` 等图库闸门会失败：它们对软件安装目录内的真实
   DLL / 缓存逐条重算。装好软件后先重建索引：

```powershell
python scripts\picture_library.py scan --install-root "<海为安装目录>" --cache-root "$env:USERPROFILE\Documents\Haiwell Scada\Caches"
python scripts\picture_autoplace.py build
python scripts\system_symbol_library.py build --install-root "<海为安装目录>"
```

重建后索引与本包基线不再逐字节相同（软件版本与缓存不同），相关闸门以现场扫描结果为准；
"多少条记录"这类基线数字随本机文件变化是正常现象。

`assets/platform/picture-library/{manifest,cache-images,library-tree}.json` 里记录的是**采集机**的
`install_root` / `cache_root` 绝对路径——它是逐条复算的定位依据，不要手工改这三个文件，
换机器直接按上面的 `scan` 重建。

---

## 4. 最短可用路径

```powershell
# 1) 复制示例项目源到工作目录（技能目录之外）
copy assets\project-source.example.json D:\work\project.json

# 2) 有厂图需求时：在项目源里写 picture_query，再自动配图
python scripts\picture_autoplace.py autoplace --source D:\work\project.json --asset-root D:\work\assets\picture-library --out D:\work\picture-plan.json --apply

# 3) 设计审查（不改源、不写剪贴板）
python scripts\design_plan.py --source D:\work\project.json.with-pictures.json --out D:\work\design-review.json

# 4) 构建 + 允许复制（--allow-copy 才启用真实剪贴板写入）
python scripts\build_project.py --source D:\work\project.json.with-pictures.json --out D:\work\build-r1 --port 18790 --allow-copy --asset-root D:\work\assets\picture-library

# 5) 双击 D:\work\build-r1\open-editor.cmd，浏览器进 127.0.0.1:18790，点复制，到海为画布 Ctrl+V
```

输出目录必须不存在，且不得位于已安装的技能目录内（保留历史批次）。

---

## 5. 包里有什么（体积构成）

| 路径 | 体积 | 用途 |
|---|---|---|
| `SKILL.md` | ~8 KB | 精炼技能入口：定位边界、最短工作流、十条现场铁律与按需路由表（完整 96 KB 细则下沉至 `references/skill-handbook.md`） |
| `scripts/` | 0.9 MB | 30 个脚本（另有 editor-kit 4 个模块）：同源构建、编解码、图形源渲染、设计审查、载荷审计、样式库与图库校验、全量自检 |
| `references/` | 0.3 MB | 格式、控件、工作流、报警页定式、现场教训台账、三箱加药基准 |
| `assets/editor-kit/` | 0.1 MB | loopback 服务、剪贴板桥、会话身份、模型校验、网页编辑器 |
| `assets/platform/` | 6.4 MB | 平台档案、15 类控件映射、44 色令牌、原厂图片库 8 份索引、系统图元库 7 份索引 |
| `assets/design/` | 2.1 MB | 设计令牌 / 布局 / 配方 / 设备母版 + 5 套参考画风库（ui-u3、V210 RO、人机大师、Savior、clear-blue、HPK） |
| `assets/templates/` | 1.4 MB | 22 份真实 `svgdata` 模板 + 索引 |
| `assets/captures/` | 2.4 MB | 37 份原始载荷，作为编解码回归证据 |
| `assets/buttons/`、`assets/pictures/`、`assets/symbols/` | 0.5 MB | 按钮渲染器与视觉规范、25 张 PNG、65 个符号 |
| `assets/*-source/`、`assets/style-*-source.zip` | 12.6 MB | 第三方参考画风库的只读副本（截图 / 离线 HTML），供离线复核与取素材 |

说明：`assets/*-source*` 只作离线复核证据，运行时不读取。删除对应目录可把包压到约 14 MB，
但 `verify_style_u3.py` / `verify_style_renji.py` / `verify_style_savior.py` /
`verify_style_manual.py` / `verify_style_hpk.py` / `verify_style_v210_ro.py` 将无法复算，
自检中对应闸门会失败——这是删证据的代价，不是缺陷。

---

## 6. 硬边界（转述时不要摘掉）

- `native_acceptance: unverified`：海为是否接受新生成的 `svgdata`、粘贴 / 显示 / 保存 / 重开 /
  编译 / 下载 / 运行，全部未实测。任何材料不得写成"已支持导入"。
- 不写 `.hwdev` 工程，不生成 PLC 地址、变量绑定或脚本，不替代安全回路；变量绑定槽一律 `unbound`。
- 网页画布是**设计视图**，不是海为渲染结果；设计审查通过 ≠ 海为渲染通过。
- 本包**不包含**海为软件本体或其图库字节：图库索引只登记本机文件的位置与哈希，
  换机器或软件升级后需重建索引。

---

## 7. 卸载

删除整个 `haiwell-scada-import` 目录即可。技能不写注册表，也不在系统目录留文件；
它会写的外部位置只有三处，且都在你知情时发生：

1. 你指定的输出目录（构建产物、审查报告、`copies/` 批次）；
2. `%USERPROFILE%\Documents\Haiwell Scada\Caches\ImageCache\<md5>`：`image_face` 生成的 PNG，
   **只新增、不覆盖**，同名不同内容直接报错；
3. 系统剪贴板：仅在构建时带 `--allow-copy` 的会话里点"复制"才会写入，且只发布 `svgdata` 一种格式。

---

## 8. 常见问题

| 现象 | 原因 / 处理 |
|---|---|
| 技能列表里看不到 | 未新开会话；或目录多套了一层（应为 `.workbuddy\skills\haiwell-scada-import\SKILL.md`） |
| 复制按钮报"当前会话未启用原生复制" | 构建时漏了 `--allow-copy`；改 `session.json` 无效，需带参数重新构建 |
| 报 `belongs to a different or older session` | 改过 `session.json`，会话 identity 变了；换新端口重起，复用同端口必然报这个 |
| 粘贴后"只有底图" | 组件顺序里图片压住了控件（C21），或用了 `HWBoard4` 而非 `Shape`；查 `design-review.json` |
| 粘贴后是虚线框 / 运行时没图形 | 模板残层 `state-count="0"`；跑 `python scripts\payload_audit.py --source <项目源>`，按报告换干净模板 |
| 文字互相覆盖或超出边框 | `font-size` 单位是 pt，须 `fs = css_px / 1.3333`；跑 `payload_audit.py` 的 text 段 |
| 原厂图片库检索不到 | 未重建索引，或图库无 A/B 级证据；如实登记 `deferred + reason`，不要拿无名图片冒充设备 |
