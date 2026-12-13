# 人机大师风格 · 来源截图明文副本

本目录存放《加药系统 (2)》（`https://hmi2d.renjihmi.com/f/vrE3sl0K`）的 10 张真实画布截图，作为 `../design/style-renji/` 风格库的视觉证据。

- `screens/01_flow.png` ~ `09_io1.png`：9 个页面的纯画布截图（对 `g.frame-container` 截图后 2 倍放大，2048×1200 左右）。
- `screens/ALL_PAGES.png`：九页汇总预览。
- 每页的字节数与 SHA256 记录在 `../design/style-renji/style-renji-source-manifest.json`，可用 `scripts/verify_style_renji.py` 逐张重算复核。

## 为什么放在 design 目录之外

`check_skill.py` 会对 `assets/design/**` 下每个文件做 UTF-8 文本读取（`one_design_file`）。PNG 是二进制，放进 design 目录会触发解码失败。因此截图放在这里，design 目录只放 Markdown / JSON 文本资产。

## 边界

作品数据需登录访问；截图经本机已登录浏览器 profile 副本 + CDP 真实打开取得。画面中的位号与数值（1234.0 等）为作品演示占位值。本目录仅存截图，**不含原作品工程文件**；风格库为设计态参考，`native_acceptance: unverified`。
