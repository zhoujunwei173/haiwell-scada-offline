# clear-blue 手动界面来源截图（只读）

两张用户认可的效果图，配套索引在
`assets/design/style-manual-clearblue/manual-clearblue-source-manifest.json`（SHA256 / 字节 / 像素 / 采样点）。

| 文件 | 像素 | 说明 |
|---|---|---|
| `screens/a-approved-look-r7.png` | 1024×600 | 2026-11-17 第一版定稿（build-r7）渲染图 |
| `screens/b-manual-page-20261117.png` | 1060×700 | 第二张效果图；板面 1024×610 内嵌在外层截图里，扣除 18px 左 / 50px 上偏移后代入 1024×600 坐标 |

## 为什么放在 `assets/design/` 之外

自检会把 `assets/design/` 下的**每个文件**当 UTF-8 文本逐份读取（要求 >100 字符、JSON 必须带 `schema`），
PNG 放进去必然失败。这与 `assets/style-renji-source/`、`assets/savior-kit-source/` 同一约定：
来源截图明文存放在 design 目录之外，靠清单里的 SHA256 与逐点采样保证"看到的图就是校验的图"。

## 边界

截图是**浏览器设计视图**，不是海为运行态画面；`native_acceptance: unverified`。
截图本身不参与载荷生成，运行时不读取，只作视觉证据与采样基线。
