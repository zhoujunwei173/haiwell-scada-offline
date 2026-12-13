# haiwell-scada-offline

**海为 HMI 离线工程一体化技能** — 设计体系 + 原生 `.hwdev` 离线编译，一份 `project.json` 直出可直接打开的海为工程文件。

[![Haiwell](https://img.shields.io/badge/Haiwell%20Scada-3.51.0.15-0A7AFF)](#环境要求)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB)](#环境要求)
[![License](https://img.shields.io/badge/license-see%20NOTICE-lightgrey)](#来源与许可声明)

本技能把**海为 HMI 设计方法论**（`haiwell-project/1.0` + 3D 光追数字孪生全拆件 + `image_face` 图形源 + `clear-blue` 手动页 + 线稿拓扑 + P&ID 布管 + 本地可拖拽网页编辑器）与**海为 3.51.0.15 原生离线 SQLCipher 编译引擎**融合为一个**完全自包含**的工作台：无需启动海为设计器、无需走 MCP 或手工粘贴，即可直接生成可被 Haiwell Cloud Scada Designer 打开的**加密 `.hwdev` 工程**，并附带 `ImageCache` 与解密回读审计报告。

---

## 核心能力

| 能力 | 说明 |
|---|---|
| **原厂克隆法** | 基于 3.51.0.15 三套原厂空白 SQLite（A7 `1024×600` / A10 `1280×800` / A15 `1920×1080`）+ `reference.sqlite` 母版克隆，严禁手拼 XML/SQL |
| **加密 → 解密全等回读闸门** | 经本机 32 位 `System.Data.SQLite.dll` + 32 位 PowerShell 打包为 SQLCipher `.hwdev` 后**强制解密回读**，须与明文快照及结构审计逐项全等（`roundtrip_verified: true` / `audit_errors: 0`） |
| **系统窗口完整保留** | 原厂 19 个 `HwSys=1` 系统窗口全部保留，仅替换用户画面，避免海为后台 `backmanage.exe` 启动崩溃 |
| **全图元独立可拖动** | 整页底图仅保留纯净壳体、零文字；设备与管段拆为独立透明 `Shape(is_part=true)`，可见文字统一走原生 `TxtBlock` |
| **三款管道样式** | `seamless`（原厂 `HWChannel1` 同款白芯圆柱高光 + 45° 斜接）、`plain`（扁平实心 + 流向箭头）、`3d_flanged`（金属高光圆管 + 法兰环 + 落地阴影） |
| **原生水流动画** | 自动在 3D 管道上方叠加海为原生 `Polyline_Water`，点选管道即选中动画，支持按泵运行点位自动绑定启动表达式 |
| **点表即连通** | 提供 PLC 型号 / 报警点位时，经 `--plc-config` 一次写齐设备、变量表与报警配置（`alertVariable` + `ProjectAlertText` + `allAlertSetting`） |
| **本地拖拽编辑器** | 同步输出 `editor/open-editor.cmd`：鼠标拖动定位、双击改字、60fps 管道流光预览、`svgdata` 剪贴板备用通道 |

### 可复用母件库

`assets/design/style-3d-twin/parts-library/parts-index.json` 内置 **25 类透明 3D 设备母件**（污水池 / 粗格栅 / 集水井 / 厌氧塔 / CASS 曝气池 / A²O+沉淀 / 污泥池 / 清水池 / 巴氏槽 / 鼓风机 / 加药撬 / 生物塔 / 洗涤塔 / 沼气球罐 / 火炬 …）与 **6 套 256×256 三态 3D 电动法兰阀母件**（水平/竖直 × 3 态），离线通道与剪贴板通道共用同一套缓存，零重绘开销。

---

## 环境要求

- **Python 3.12+**，依赖 `Pillow`（`pip install -r requirements.txt`）
- **Windows**（离线加密步骤依赖 32 位 Windows PowerShell，系统自带）
- **本机海为设计器自带的 32 位 `System.Data.SQLite.dll`**

DLL 自动查找顺序（通常无需手动配置）：

1. 命令行显式参数 `--sqlite-dll <路径>`
2. 环境变量 `HAIWELL_SQLITE_DLL`
3. 注册表 `HKLM\...\Uninstall\HaiwellScada3` 的 `InstallLocation`
4. 常见默认安装路径（`C:\Program Files (x86)\Haiwell\...`、`D:\Haiwell\...`）

> 本技能本身不含该 DLL，需由已安装的海为组态软件提供。

---

## 快速开始

克隆到本地任意目录，下文以 `<SKILL_ROOT>` 代指该目录。

```bash
git clone https://github.com/zhoujunwei173/haiwell-scada-offline.git
cd haiwell-scada-offline
pip install -r requirements.txt
```

### 模式 A · 完整设计融合（推荐）

`haiwell-project/1.0` → 加密 `.hwdev` + 本地可拖拽编辑器。

```bash
# 0) 规划页面内容与配方
python scripts/design_plan.py --suggest overview

# 1) 编写项目源 project.json
#    A7=1024x600 / A10=1280x800 / A15=1920x1080
#    可参考 assets/project-source.example.json

# 2) （可选）原厂图库自动配图
python scripts/picture_autoplace.py autoplace \
  --source <OUT_DIR>/project.json \
  --asset-root <OUT_DIR>/assets/picture-library \
  --out <OUT_DIR>/picture-plan.json --apply

# 3) 设计审查 + 专项闸门 + 载荷审计
python scripts/design_plan.py  --source <OUT_DIR>/project.json --out <OUT_DIR>/design-review.json
python scripts/payload_audit.py --source <OUT_DIR>/project.json

# 4) 一键离线编译加密 .hwdev + 解密回读审计 + 本地编辑器
python scripts/build_hwdev.py \
  --source <OUT_DIR>/project.json \
  --out    <OUT_DIR>/build \
  --name   "MyProject" \
  --with-editor --allow-copy --sync-user-cache
```

### 模式 B · 轻量声明式直出

无需完整编排，直接按坐标清单批量生成：

```bash
python scripts/build_hwdev.py \
  --source offline_runtime/examples/minimal.json \
  --out    ./demo-offline \
  --name   "DemoOffline" \
  --sync-user-cache
```

---

## 产出物

编译成功后，`--out` 目录下得到：

```
build/
├── MyProject.hwdev                  # 加密原生工程，可直接用海为 3.51.0.15 打开
├── ImageCache/                      # 与工程同步的图片缓存
├── hwdev-readback-report.json       # 解密回读全等报告（roundtrip_verified）
├── hwdev-conversion-report.json     # 控件映射表
├── offline-build-summary.json       # 待绑定清单
└── editor/open-editor.cmd           # 本地 loopback 网页编辑器
```

---

## 目录结构

```
├── SKILL.md                     # 技能主文档：硬边界、工作流、控件映射速查
├── INSTALL.md                   # 安装与部署说明
├── references/                  # 18 份细则：离线机理、页面配方、线稿、P&ID、现场教训…
├── scripts/                     # 32 个脚本：编译、审查、验算、母件渲染、剪贴板通道
│   ├── build_hwdev.py           # ★ 统一离线编译器入口
│   ├── twin3d_renderer.py       # 3D 光追渲染器（抠图、科技外壳、管路流光、阀门母件）
│   └── verify_*.py              # 各设计基线的自检闸门
├── assets/                      # 设计资产：3D 母件库、图元、按钮、编辑器套件、图库索引
├── offline_runtime/             # 离线编译运行时（原厂基准库 + 库表写入 + SQLCipher 打包）
│   ├── build.py                 # ★ build_hwdev.py 实际调用的编译内核
│   ├── suite/assets/3.51.0.15/  # 三套原厂空白 SQLite + reference.sqlite 母版
│   └── clipboard_compat/        # svgdata 剪贴板兼容层
└── examples/                    # 用法示例
```

---

## 文档索引

| 场景 | 文档 |
|---|---|
| 技能总纲、六条硬边界、工作流、控件映射 | [SKILL.md](SKILL.md) |
| 离线 `.hwdev` 内部机理、库表结构、排障 | [references/offline-hwdev-guide.md](references/offline-hwdev-guide.md) |
| 设计引导、页面配方、质量审查 | [references/skill-handbook.md](references/skill-handbook.md) |
| 机型分辨率与报警页定式 | [references/hmi-models.md](references/hmi-models.md) · [references/alarm-page-recipe.md](references/alarm-page-recipe.md) |
| P&ID 布管 / 线稿基线 / 现场教训 | [references/](references/) |
| 离线运行时来源溯源 | [offline_runtime/PROVENANCE.md](offline_runtime/PROVENANCE.md) |

---

## 来源与许可声明

**Important — 请在使用或再分发前阅读。**

1. `offline_runtime/suite/` 为**第三方源代码**，据 [offline_runtime/PROVENANCE.md](offline_runtime/PROVENANCE.md) 自述，取自上游分发包 `haiwell-hmi-suite(1).zip`（内标版本 1.1，原包 SHA-256 `6b4b5113...f5b9b9`）。**该上游包仅附使用说明，未附独立许可证文件。**
2. `offline_runtime/suite/assets/reference.sqlite` 与 `3.51.0.15/*.sqlite` 为海为（Haiwell）组态软件的**原厂工程基准数据库**，其权利归原厂所有。
3. 本仓库**不包含** `System.Data.SQLite.dll`、海为设计器本体或任何安装包；这些须由用户自行合法获取。
4. 上述文件在此按其原始形态存放，**本仓库不对其授予任何许可**。若你是权利人并认为此处存放不妥，请开 Issue，将立即移除。
5. `assets/`、`references/`、`scripts/`（除 `offline_runtime/` 内脚本）中的原创设计体系与代码，由仓库作者创作。

本技能面向**自有海为设备的工程交付**场景，请勿用于规避原厂授权。

---

## 说明

- 本仓库为个人工作台技能，按实际工程需求持续演进，接口可能变动。
- 技能主入口为 `SKILL.md`，其 frontmatter 遵循 Claude Skill / WorkBuddy 技能规范，可直接放入 `~/.workbuddy/skills/` 或 `{project}/.workbuddy/skills/` 使用。
- 文档中示例路径请按自身环境替换。
