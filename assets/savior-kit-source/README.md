# Savior 控件中心 · 来源截图明文副本

本目录存放 Savior 控件中心（`https://tool.savehmi.com/#kits`）的 13 张真实页面截图，作为 `../design/style-savior/` 控件库的视觉证据。

- `screens/00_kit_center_top.png` / `00_all_view.png`：控件中心首页与「全部」分类。
- `screens/01_nav_view.png` ~ `10_combo_view.png`：10 大分类逐一截图。
- `screens/11_chengtao_view.png`：「成套」标签页整页预览。
- 每张的字节数与 SHA256 记录在 `../design/style-savior/style-savior-source-manifest.json`，可用 `scripts/verify_style_savior.py` 逐张重算复核。

## 为什么放在 design 目录之外

`check_skill.py` 会对 `assets/design/**` 下每个文件做 UTF-8 文本读取（`one_design_file`）。PNG 是二进制，放进 design 目录会触发解码失败。因此截图放在这里，design 目录只放 Markdown / JSON 文本资产。

## 边界

控件中心页面需登录访问（短信验证码）；截图经本机已登录浏览器 profile 副本 + CDP 真实打开取得。控件示例中的位号与数值为站点演示占位值。本目录仅存截图，**不含任何控件 PNG / SVG 素材文件，也不含原工程文件**；控件库为设计态参考，`native_acceptance: unverified`。
