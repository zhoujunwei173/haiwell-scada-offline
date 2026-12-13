# 人机大师 PAM 加药风格库 · 索引

从人机大师分享作品《加药系统 (2)》（10.1 寸屏 1024×600）逐页真实截取画布后提炼的**浅色工业蓝 · 蓝色科技感**参考画风。与 `../style-u3/`、`../style-v210-ro/` 并列；只新增资产，不改动本技能既有设计系统、控件工厂与剪贴板链路。适合 PAM / 加药 / 水处理 / 制药配液类浅色工业监控画面。

| 文件 | 内容 |
|---|---|
| `style-renji.md` | 完整画风规范：三色语义、顶部状态栏 + 底部页签框架、七类页面排布、控件样式、字体层级、迁移方法、图标字体风险与边界 |
| `style-renji-tokens.json` | 实测色值（品牌蓝/数值深蓝/信号绿/报警橙红/导航灰）、三色语义、字体层级、框架常量、控件样式、到项目源的映射与禁用模板 |
| `style-renji-source-manifest.json` | 9 页 + 汇总预览截图的路径 / 字节数 / SHA256，来源 URL 与获取方式、边界说明 |

源截图：`../../style-renji-source/screens/`（10 张 PNG）。放在 design 目录之外，避免 `check_skill.py` 对 design 文件的 UTF-8 逐项文本校验误读二进制 PNG；仅明文截图，无原工程文件。

## 怎么用

1. 读 `style-renji.md` 定风格；深色仪表盘风改看 `../style-u3/`，浅色清蓝五页风改看 `../style-v210-ro/`。
2. 从 `style-renji-tokens.json` 取 `colors` / `semantic_colors` 填 `components[].colors`；严守三色语义。
3. 按 `frame` 先搭顶部状态栏 + 底部页签导航骨架，再填各页内容卡。
4. 控件映射见 `mapping_to_project_source`：按钮 `FunBtn`、导航 `WinOpBtn`、灯 `BitLamp`、读数 `NumShowIput`；**手/自动切换必须 FunBtn switch，禁用 MutiSw/BitSw**。
5. 图标用 `▲ ● ■ ◆` 等基础几何符号；`▶ ⏻ ⟳ ♨ ⚠` 在本机字体下为方框乱码，迁移时需在原厂字体下复核。
6. 报警页对齐本技能 HPK 报警契约（确认 ≠ 恢复、复位独立）。

## 复核

```powershell
python scripts/verify_style_renji.py
python scripts/verify_style_renji.py --json report.json
```

`status: reference_only` · `native_acceptance: unverified`：设计态参考，不代表海为端已接受按此生成的 `svgdata`，也不代表粘贴 / 显示 / 保存 / 重开 / 编译 / 下载 / 运行已验证。
