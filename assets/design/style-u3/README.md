# ui-u3 风格库 · 索引

把一套现成的 1024×600 水处理 HMI 预览包，整理成可复用的**画风参考资产**。
只新增资产，不改动本技能既有的设计系统、控件工厂与剪贴板链路。

| 文件 | 内容 |
|---|---|
| `style-u3.md` | 完整画风规范：主题、布局、工艺图、设备线稿、六模块、状态通道、落到项目源的方法 |
| `style-u3-tokens.json` | 3 套方案 × 16 语义令牌 + 字号/圆角/状态通道 + `colors` 换色示例 |
| `style-u3-layouts.json` | A/B/C 三套像素几何（`[x,y,w,h]`）+ 节点尺寸 + 拓扑排布规则 |
| `style-u3-modules.json` | 六模块分区、组件、状态与 15 类原生控件映射建议 / deferred 项 |
| `style-u3-symbols.json` | 64 类设备清单、160×110 图形构造范式、拆件建议；并新增 64 个独立 SVG 图元的索引（`standalone_svg`：文件 / 字节 / SHA256 / viewBox / 跨方案几何一致性 / id 命名方案）与 192 张设备卡的抽取映射 |
| `equipment-symbols/` | **64 个独立设备图元 `.svg`**（`e01.svg`…`e64.svg`，共 170,877 字节）。每个文件自带 `xmlns`、`viewBox="0 0 160 110"`，`var(--x)` 一律带 A 方案实际色值作 fallback，可单独打开、可直接内联到画布，多个符号同页不冲突 |
| `style-u3-catalog.json` | 32 工艺路线、8 分组、40 主题、6 模块、120 入口、32 份拓扑映射、720 状态 |
| `style-u3-coords.json` | **逐节点坐标清单**：96 张总览 × 8 节点 = 768 行，含 `rect_absolute` / `rect_wh` / 位号 / 状态 / 符号与来源；另含 1,506 条管路 `<path d>`、三层管路样式表、箭头 marker 定义、各方案节点盒尺寸 |
| `style-u3-source-manifest.json` | 143 份源文件的路径 / 字节数 / SHA256，证明全量覆盖 |
| `style-u3-visual-audit.json` | 2026-11-13 全量视觉复核：120 张入口 + 720 个模块状态逐条记录、几何实测、六模块 DOM 指纹、支路页签口径差异、品牌署名与 A/C 报警详情缺陷 |

只读源素材：`../../style-u3-source/`（143 文件，浏览器 HTML/CSS/JS 预览包，离线本地模拟）。
用户再次提供的 `水处理32套工艺设计图-工控北极熊.zip` 与这 143 份文件逐字节一致，
无新素材；本轮只做全量复核与口径修正，结论见 `style-u3.md` 第十章。

## 怎么用

1. 先读 `style-u3.md` 定方案（A 深蓝底部导航 / B 浅灰青绿左侧导航 / C 石墨灰橙顶部导航）。
2. 从 `style-u3-tokens.json` 取 16 个色值，写进项目源 `components[].colors` 的替换目标。
3. 从 `style-u3-layouts.json` 取区域矩形，换算成 `rect:[l,t,r,b]`（`r=x+w, b=y+h`）。
4. 从 `style-u3-modules.json` / `style-u3-catalog.json` 取页面内容与数据。
5. 设备与管路按 `picture + is_part` 拆成透明 PNG + `Shape`；文字一律用 `TxtBlock`。
   设备图元可直接取 `equipment-symbols/eNN.svg`（与 `catalog.equipment[].id` 一一对应），
   换方案只替换文件内的 fallback 色值；管路按 `style-u3-coords.json` 的 `d` 原样使用，
   **不要用包围盒矩形近似**（斜线、虚线会退化成实心色块）。
6. 趋势、仪表、报警浏览、百分比填充没有原生控件类型，一律 `deferred`。

## 复核

```powershell
python scripts/verify_style_u3.py            # 逐项展开，386 项，退出码 0 = 全部通过
python scripts/verify_style_u3.py --json report.json
python scripts/verify_style_u3_audit.py      # 全量视觉复核，1063 项 + 7 个篡改坏样本
python scripts/verify_style_u3_audit.py --json audit-report.json
python scripts/verify_style_u3_symbols.py    # 图元与坐标，25 项 + 7 个篡改坏样本
python scripts/verify_style_u3_symbols.py --json symbols-report.json
```

三个脚本直接对磁盘上的 143 份源文件、64 个 `.svg`、两份资产重算 SHA256、令牌、几何、
清单与逐张统计，不沿用生成时的结论；`verify_style_u3_symbols.py` 还会拒绝「原资产字段被整体覆盖」
的回归（`drawing_recipe` / `part_extraction` / `groups` / `states` 必须仍在）。

`status: reference_only` · `native_acceptance: unverified`：这是设计态参考，不代表海为端已接受
按此生成的 `svgdata`，也不代表粘贴 / 显示 / 保存 / 重开 / 编译 / 下载 / 运行已验证。
