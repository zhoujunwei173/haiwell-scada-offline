# Savior 控件中心 · 全量控件库索引

从 Savior 控件中心（`https://tool.savehmi.com/#kits`）全量学习的 **245 控件 / 17 视觉版本 / 10 大分类** 控件设计参考库。与 `../style-u3/`、`../style-v210-ro/`、`../style-renji/` 并列；只新增资产，不改动本技能既有设计系统、控件工厂与剪贴板链路。这是第三方控件设计参考（非厂商官方素材）。

| 文件 | 内容 |
|---|---|
| [style-savior.md](style-savior.md) | 完整规范：平台交互、10 类 245 控件全量清单、款式枚举、视觉令牌、伪 3D 造型语言、到项目源映射与禁用模板、边界 |
| [style-savior-tokens.json](style-savior-tokens.json) | 实测色值、17 版本、分类计数、语义色、到项目源映射与禁用模板 |
| [style-savior-source-manifest.json](style-savior-source-manifest.json) | 13 张来源截图的路径 / 字节数 / SHA256，来源 URL 与获取方式、边界说明 |

源截图：`../../savior-kit-source/screens/`（13 张 PNG）。放在 design 目录之外，避免 `check_skill.py` 对 design 文件的 UTF-8 逐项文本校验误读二进制 PNG；仅明文截图，无控件素材文件。

## 怎么用

1. 读 [style-savior.md](style-savior.md) 了解控件分类与造型语言；整页画风改看 `../style-renji/`（浅色工业蓝）、`../style-u3/`（深色仪表盘）、`../style-v210-ro/`（浅色清蓝五页）。
2. 从 [style-savior-tokens.json](style-savior-tokens.json) 取 `colors` / `semantic_colors` 填 `components[].colors`；这套色值与 `style-renji` 同源可交叉印证。
3. 借鉴组合控件结构（设备面板 / 启动条件 / 参数表单 / 事件时间轴 / 数据表格）组织页面内容。
4. 控件映射见 `mapping_to_project_source`：按钮 `FunBtn`、导航 `WinOpBtn`、灯 `BitLamp`、读数 `NumShowIput`；**手/自动切换必须 FunBtn switch，禁用 MutiSw/BitSw**（`state-count` 残层根因）。
5. 图标用 `▲ ● ■ ◆`；报警页对齐本技能 HPK 报警契约（确认 ≠ 恢复、复位独立）。

## 复核

```powershell
python scripts/verify_style_savior.py
python scripts/verify_style_savior.py --json report.json
```

`status: reference_only` · `native_acceptance: unverified`：设计态参考，不代表海为端已接受按此生成的 `svgdata`，也不代表粘贴 / 显示 / 保存 / 重开 / 编译 / 下载 / 运行已验证。
