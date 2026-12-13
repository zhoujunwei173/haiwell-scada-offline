# 海为离线 `.hwdev` 工程生成机制与操作指南

本手册说明 `haiwell-scada-offline` 底层离线编译管线（`scripts/build_hwdev.py` + `offline_runtime/`）的内部机理、参数用法、产出物与常见排障。

---

## 1. 八步离线编译与回读闭环

1. **输入识别与预处理**：自动识别 `haiwell-project/1.0` 项目源或 `hw_scene_spec` 声明式 JSON；若为项目源，先调用 `project_source.load()` 做结构与覆盖率校验，并用 `control_factory.image_face_pngs()` 渲染所有 `image_face` 的单态/多态 PNG（确保双态/多态控件各状态 MD5 互异）。
2. **基准库选型与校验**：校验 `offline_runtime/suite/assets/3.51.0.15/` 下三套原厂空白 SQLite（`1024x600` / `1280x800` / `1920x1080`）的 `manifest.json` SHA-256 以及 `reference.sqlite` SHA-256；按宽高欧氏距离自动匹配最近机型基准。
3. **控件克隆与防坑排布**：从 `reference.sqlite` 克隆真实原生控件母版，背景图（`bg`）强排底层，位图素材统一借壳空字 `BitLamp`（规避 `HWBoard4` 离线黑块），`WinOpBtn` 绑定真实目标页面 ID，`HWCursor12` 复用官方游标 9 样本。
4. **组装明文 SQLite（`hwgen.build_plain`）**：
   - 仅删除基准库原用户页（`HwSys <> 1`），**完整保留 19 个原厂系统窗口（`HwSys = 1`）**以防运行后台 `backmanage.exe` 启动崩溃；
   - 同步写入设计态 `Document`（剥离 `position*` 防双重平移）与运行态 `RuntimeDocument`（烘焙绝对坐标 + UTF-16 XML 头）；
   - 四表联动写入 `window`、`windowDocument`、`ProjectSymbol`、`ProjectSymbolText`，并按 `(WinId, SymbolGroupId)` 逐页展开重建 `ProjectSymbolGroupLibrary`；
   - 图片双写 `windowDocumentPicture` 与导出目录 `ImageCache/<md5>`，并重绑本机缓存路径。
5. **明文库首次审计**：执行 `PRAGMA quick_check`、版本元数据检查（`3.51.0.15`）、净空安全检查（零外部设备/MQTT/OPCUA/脚本/用户变量，`RemoteOperation=0`）与 `audit_project.audit()` 全面控件契约检查。
6. **32 位 DLL 加密打包**：通过 32 位 `SysWOW64\WindowsPowerShell` 执行 `hwdev_crypto.ps1`，加载本机海为 32 位 `System.Data.SQLite.dll`，将明文库逐表/索引/视图/触发器拷贝加密到 SQLCipher 容器 `.hwdev` 并验证加密头。
7. **解密回读与全等比对**：立即将 `.hwdev` 解密回 `restored.sqlite`，再次运行全量 `inspect_database` 与 `audit_project.audit()`，强制校验 `readback == authored`。
8. **交付输出与可选编辑器同源构建**：清理临时暂存，输出 `.hwdev`、`ImageCache/`、`hwdev-readback-report.json`、`hwdev-conversion-report.json`、`offline-build-summary.json`；若传入 `--with-editor`，同步在 `editor/` 下生成可拖拽预览与 `svgdata` 剪贴板备用通道。

---

## 2. `scripts/build_hwdev.py` 常用参数

| 参数 | 说明 |
|---|---|
| `--source <file>` | 必填。支持 `haiwell-project/1.0` JSON 或 `hw_scene_spec` JSON |
| `--out <dir>` | 必填。新建输出批次目录（必须不存在，且位于技能目录外） |
| `--name <str>` | 可选。导出的 `.hwdev` 工程名与文件名 |
| `--sqlite-dll <path>` | 可选。显式指定海为 32 位 `System.Data.SQLite.dll`（默认自动从注册表/环境变量探测） |
| `--asset-root <dir>` | 可选。项目源图片相对路径根目录（默认取 `source` 上级目录） |
| `--with-editor` / `--no-editor` | **默认开启**：`haiwell-project/1.0` 输入默认同步生成 `editor/open-editor.cmd` 本地拖拽网页编辑器；传 `--no-editor` 可跳过 |
| `--port <int>` | 可选。本地编辑器端口（默认 `18790`） |
| `--allow-copy` / `--no-copy` | **默认开启**：启用 `svgdata` 剪贴板复制粘贴通道；传 `--no-copy` 可禁用 |
| `--sync-user-cache` | 可选。自动将 `ImageCache/` 同步复制到 `%USERPROFILE%\Documents\Haiwell Scada\Caches\ImageCache` |
| `--theme <auto\|light\|dark>` | 可选。默认 `auto`，自动识别浅色（`metal-light` / `clear-blue` / 浅色 3D / 线稿）或深色科技大屏，同步画布底色、文字默认色、报警表及图表配色 |
| `--pixel-ratio <1\|2>` | 可选。默认 `2`，为按钮/开关/位灯生成 2× 高清状态图（提升 A10/A15 高分屏清晰度）并执行全像素回读 |
| `--target-version <auto\|3.50.1.19\|3.51.0.15>` | 可选。默认 `auto` 自动检测本机海为版本；`3.50.1.19` 模式自动降级 `haiwell` 元数据、重建无 `WorkStation` 列的 `peripheral` 表并补齐 `promptLang_0/1` |
| `--plc-config <file>` | 可选。传入 PLC 设备、变量与报警配置 JSON（已实测支持西门子 S7-200 SMART `Siemens.S7-200.TCP` + `I/Q/M/V` 位变量 + `alertVariable` / `ProjectAlertText` 报警连库） |
| `--flow-paths <file>` | 可选。指定管道中心线 `flow_paths.json`（默认自动读取 `<source_dir>/assets/flow_paths.json` 生成原生 `Polyline_Water` 水流动画） |
| `--no-flow-pipes` | 可选。同时在 `.hwdev` 与 CMD `editor` 中关闭原生 `Polyline_Water` 水流动画叠加（也可在 `project.json` 顶层写 `"flow_animation": false`） |

---

## 3. PLC 变量与报警变量自动连库硬规矩（已实机验证）

凡用户提供故障/报警点位时，**必须通过 `--plc-config` 将 PLC 设备、变量与报警配置一并连通写入 `.hwdev`**，并由 `offline_runtime/build.py` 解密回读强制校核以下 4 条红线：
1. **`alertVariable.AlertGroupId` / `AlertLevelId` 严禁为 `NULL`**：未指定分组/级别时必须写空字符串 `''`，否则海为 `3.50.1.19`「报警变量管理器」默认分组查不到记录；
2. **`ProjectAlertText` 必须成对写入 `zh_0` 与 `single`**，且 `AlertID` / `VarID` / `VarFullName` 与 `alertVariable`、`variable` 一一对应；
3. **`allAlertSetting` 必须启用记录**（`EnableAlertRecord = 1`、`EnableRecordTypeByAlert = 1`、`EnableRecordTypeByRecover = 1`）；
4. **配套空字符串字段对齐**：`device.OpcHost/OpcName = ''`、`variable.InitValue/IntervalType = ''`，并连同 10 个 `_comm*` 通讯变量一并建库。

---

## 4. 原生水流动画（`Polyline_Water`）管道流动规范

已通过海为 `3.50.1.19` 原厂 `.hwdev` 解密逆向确认：原生流动管道是独立 SVG `<polyline>` 矢量图元，无需 `ProjectSymbol` 附表即可被海为设计器与运行态原生识别。

### 4.1 原厂 XML 契约
```xml
<polyline points=" 89 277 147 294 195 304" stroke="#A5E2FC" fill="none"
  text-color="#000000" text-anchor="center" vertical-align="middle"
  id="polyline_1" hwkey="polyline_1_772" titleType="Polyline_Water"
  stroke-width="4" stroke-dasharray="10 10" hw-waterAmimation="true"
  animate-flow-Enable="true" animate-flow-StartExpress="$西门子S7_200CN_SMART_1.I0_0"
  animate-flow-Direction="forward" transform="matrix(1, 0, 0, 1, 0, 0)" ></polyline>
```
- **注意原厂字段拼写**：`hw-waterAmimation="true"`（海为原厂即为 `Amimation`，不得改成 `Animation`）。
- **图层顺序（Z-order）**：全部 `Polyline_Water` 统一插入在最后一条 3D 管道 `pix` 之后、所有文字与指示灯之前，确保鼠标点击任意管道优先选中原生「水流动画」，且不遮挡文字与指示灯。
- **未绑变量防报错**：无运行表达式时写 `animate-flow-Enable="false"` 且省略 `animate-flow-StartExpress`，保证编译/离线模拟 0 报错；提供 `express` 或 `variable` 时自动置 `animate-flow-Enable="true"`。

### 4.2 `flow_paths.json` 与声明式 `hw_scene_spec` 写法
- **`flow_paths.json`**（由 `twin3d_renderer.build_pipes_and_flows()` 一键生成，也可手写）：
  ```json
  {
    "pages": {
      "overview": [
        {
          "id": "pipe_air_ao1_main",
          "points": [[1172, 224], [668, 224], [668, 314]],
          "color": "#FACC15",
          "width": 3.6,
          "direction": "forward",
          "express": "$西门子S7_200CN_SMART_1.M0_0"
        }
      ]
    }
  }
  ```
- **声明式 `hw_scene_spec`**：直接使用 `"kind": "flowpipe"`（别名 `"waterflow"` / `"flow"`），传入 `points`、`color`、`width`、`dasharray`、`enable`、`express`、`direction`。

---

## 5. 三态 3D 电动阀（`WordLamp` 位组合）与母件渲染复用规范

已通过海为 `3.50.1.19` `Scada.Develop.Symbol.dll` 原厂内核验证：海为原生 `WordLamp`（多状态显示）内置 `ShowType="bit_cmb"`（位组合）与 `ShowType="num"`（数值）两种模式；当 `ShowType="bit_cmb"` 且 `StCt="3"` 时，运行态自动执行：
```js
value = (RdBoolVar2 ? 1 : 0) * 2 + (RdBoolVar1 ? 1 : 0)
```

### 5.1 三态配色与点位映射
| 状态号 | 含义 | 位组合 (`bit_cmb`) | 数值 (`num`) | 复用母件（`assets/design/style-3d-twin/valves/`） |
|---|---|---|---|---|
| `0` | 未开到位也未关到位（中间态） | `RdBoolVar1=0, RdBoolVar2=0` | `0` | `valve_{h\|v}_idle_gray.png`（冷灰 `#64748B` + 45°斜条） |
| `1` | 开到位 | `RdBoolVar1=1`（如 `I0.1`） | `1` | `valve_{h\|v}_open_green.png`（翡翠绿 `#22C55E` + 顺管白条） |
| `2` | 关到位 | `RdBoolVar2=1`（如 `I0.0`） | `2` | `valve_{h\|v}_closed_red.png`（警示红 `#EF4444` + 横切白条） |

### 5.2 代码渲染复用接口（零重绘、自动对中）
- 6 套 `256×256` RGBA 母件已登记在 `assets/design/style-3d-twin/parts-library/parts-index.json` 的 `valves` 节；
- 在画面生成脚本中直接调用 `twin3d_renderer.build_valve_wordlamp(vid, orient="h"|"v", pipe_x=cx, pipe_y=cy, size=32, design_state=0|1|2)`，内部按孔径中心比 `0.6875` 自动跨骑对齐管道中心线，并在离线 `.hwdev`（`build_hwdev.py` + `hw_controls.py`）与 CMD `svgdata`（`control_factory.py` + `image_symbol.py`）双通道输出完全一致的三态 `WordLamp`（`StCt="3"`、`ShowType="bit_cmb"`、3 组互异 2× 高清状态图与完整 3 态文本配置）；
- 若提供阀门 I/O 表，可在 `--plc-config` 的 `bindings` 中对同一 `WordLamp` 坐标分别绑定 `prop: "RdBoolVar1"`（开到位）与 `prop: "RdBoolVar2"`（关到位），`plc_inject.py` 会自动合并写入 `SymbolVariableUsing`。

---

## 6. 常见排障

- **提示找不到 `System.Data.SQLite.dll`**：确认本机已安装 Haiwell Cloud Scada Designer，或用 `--sqlite-dll "D:\海为触摸屏组态\123\System.Data.SQLite.dll"` 显式指定（必须是 32 位海为安装目录下的版本）。
- **海为软件打开 `.hwdev` 后个别图片显示空白**：运行构建时加上 `--sync-user-cache`，或将输出目录下的 `ImageCache\*` 复制到 `文档\Haiwell Scada\Caches\ImageCache\` 后重新打开工程。
- **提示“cannot overwrite ... it is open in Scada Designer”**：目标 `.hwdev` 正被海为设计器占用，请关闭工程或改用新的 `--out` 批次目录。
- **提示 `switch states share duplicate artwork`**：双态/多态开关的各状态图片 MD5 必须互异；`build_hwdev.py` 对 `haiwell-project/1.0` 会自动区分状态图，若手写声明式 `hw_scene_spec` JSON，请勿在 `state_images` 中给两个状态填同一张 PNG。
