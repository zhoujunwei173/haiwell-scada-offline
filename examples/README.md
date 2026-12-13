# 可复现示例

技能自带 `assets/project-source.example.json`（2 页 / 10 控件 / 10 条需求 / 7 类原生类型），用于验证全链路，不代表客户项目的默认行业或页数。

## 一键复现

在技能目录之外建一个工作目录，例如 `D:/haiwell-demo/`：

```powershell
$SKILL = "$env:USERPROFILE\.workbuddy\skills\haiwell-scada-import"
Copy-Item "$SKILL\assets\project-source.example.json" "D:\haiwell-demo\project.json"
python "$SKILL\scripts\build_project.py" --source "D:\haiwell-demo\project.json" --out "D:\haiwell-demo\build-r1" --port 18790 --allow-copy
D:\haiwell-demo\build-r1\open-editor.cmd
```

浏览器打开 `http://127.0.0.1:18790`：

1. 点画布中任一控件，改「文字」或把 `#C7E1F0` 换成 `#2E68AA`，点「应用修改」。
2. 点「检查结构」→ 右栏显示 `control_count`、`payload_bytes`、`substitution_count`、`downgraded_types: []`。
3. 点「复制当前页控件」→ 状态栏给出字节数、SHA 与回读结果。
4. 到 Haiwell Cloud Scada Designer 画布 `Ctrl+V`（**原厂验收未验证**）。

## 设计审查（新增能力）

```powershell
python "$SKILL\scripts\design_plan.py" --suggest manual
python "$SKILL\scripts\design_plan.py" --source "D:\haiwell-demo\project.json" --out "D:\haiwell-demo\design-review.json"
```

对实际项目源逐项展开 20 项检查（引导信息、越界、触区、热区重叠、文字估算、主题换色、
对比度、布局分区、需求类型、孤立组件、拆件、deferred 诚实性、交互契约等），
退出码 `0 pass / 3 warn / 1 fail`，报告带 `native_acceptance: unverified`。
示例源预期 `status=pass`。设计资产与脚本随 `runtime/` 打包，可用
`build-r1\runtime\scripts\design_plan.py` 在离线项目里复核。

## 覆盖检查

```powershell
python "$SKILL\scripts\check_project_coverage.py" --source "D:\haiwell-demo\project.json" --pages "D:\haiwell-demo\build-r1\pages.json" --out "D:\haiwell-demo\coverage-check.json"
```

示例源预期：`status=complete mapped=10 deferred=0 errors=0`，退出码 0。

## 图库素材复用（默认：自动选型）

生成画面时不要人工挑 MD5、不要用占位图。在项目源里给需要厂图的组件写 `picture_query`，
由技能自动检索、导出真实 PNG、写回一份干净项目源：

```powershell
# 默认必做：按设备词自动选型 + 导出 + 写回（不覆盖 project.json）
python "$SKILL\scripts\picture_autoplace.py" lookup --query 提升泵 --limit 5
python "$SKILL\scripts\picture_autoplace.py" autoplace --source "D:\haiwell-demo\project.json" `
  --asset-root "D:\haiwell-demo\assets\picture-library" `
  --out "D:\haiwell-demo\picture-plan.json" --apply
#    -> project.json.with-pictures.json；复核 picture-plan.json 的 evidence/confidence
python "$SKILL\scripts\picture_autoplace.py" verify --report "D:\haiwell-demo\picture-semantics-verify.json"

# 后续设计审查与构建都用写回后的源，--asset-root 指向导出目录
python "$SKILL\scripts\build_project.py" --source "D:\haiwell-demo\project.json.with-pictures.json" `
  --out "D:\haiwell-demo\build-r2" --port 18791 --allow-copy `
  --asset-root "D:\haiwell-demo\assets\picture-library"
```

`unplaced > 0` 时看 `unplaced_slots`：图库没有可证明的命中，应把对应需求登记为
`deferred + reason`，**不得挑一张无名图片冒充该设备**。契约见
`references/picture-autoplace.md`。

手工精挑是补充手段，用于按尺寸 / 透明度 / 形状 / 主色找素材：

```powershell
python "$SKILL\scripts\picture_library.py" lookup --size 300x300 --alpha partial --limit 10
python "$SKILL\scripts\picture_library.py" export --md5 "<32hex>" --out "D:\haiwell-demo\assets\picture-library"
python "$SKILL\scripts\picture_library.py" verify --report "D:\haiwell-demo\picture-library-verify.json"
```

导出的 PNG 在项目源里写成 `{"type":"Shape","picture":"<32hex>.png","is_part":true}`（`picture` 相对 `--asset-root`）。
字段口径与 4 类已知例外见 `references/picture-library.md`；所有回执带 `native_acceptance: unverified`。

## 技能自检

```powershell
python "$SKILL\scripts\check_skill.py" --with-import
```

`--with-import` 会在临时目录做一次完整构建 + 本地服务冒烟（不写剪贴板），随后清理。加 `--with-clipboard` 才会额外做一次真实剪贴板写入与回读——**这会覆盖当前剪贴板**，执行前请确认没有正在复制的组态内容。

## 示例里可以看到的边界

- 变量绑定槽由属性名启发式登记（`RdVar` / `WrtVar` / `StVar` …），全部留空。
- 网页画布是矩形 + 文字的设计视图，不是海为渲染。
- 生成载荷约 155–212 KB，大于真实采集载荷；原因与取舍见 `references/validation-status.md`。
- 所有报告都带 `native_acceptance: unverified`。
