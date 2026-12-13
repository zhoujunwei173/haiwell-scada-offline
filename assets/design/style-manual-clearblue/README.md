# clear-blue 手动操作画面样式库（2026-11-17 学进技能）

从「超滤 + 反渗透纯水系统 HMI（A10-G）」两张用户认可的效果图里拆出来的**手动页固定样式**。
不是文档摆设：配色 / 圆角 / shade / 落位 / 控件映射全部可机读，`scripts/verify_style_manual.py` 逐项复算。

> 以后做手动操作画面，**默认按本库出**，不要再凭记忆重建。
> 用户原话：「以后手动界面都生成这个样式的」「我需要把左侧导航栏里文字和对应的图标做成一个整体」
> 「生成的左侧导航栏，没有点击跳转控件，需要增加」「这个图也要学习进去」。

## 两张证据图

| 变体 | 截图 | 特征 | 定稿状态 |
|---|---|---|---|
| A `a-approved-r7` | [a-approved-look-r7.png](../../style-manual-clearblue-source/screens/a-approved-look-r7.png) | 双段头部（深色条 + 活动报警行 + 白底标题区）、内缩圆角导航 144×98、卡片 266×148 | 2026-11-17 第一版定稿，已下发 `build-r7` |
| B `b-screenshot-20261117` | [b-manual-page-20261117.png](../../style-manual-clearblue-source/screens/b-manual-page-20261117.png) | 单段 44px 深色头部（图标徽章 + 品牌 + 工程编号 + 时钟）、全高导航 120×110、卡片 282×169、底部状态卡 + 图标按钮条 | 2026-11-17 14:09 用户直发，要求一并学习 |

两变体**共用同一套按钮面、开关、灯与控件映射**，只换头部、导航形态、卡片密度与底栏。
按钮面被校验器锁死：`primary #16305A / stop #FBEDEA / neutral #EAF1F7 / mode_on #237F4B` 在两个变体里必须一致。

## 文件

| 文件 | 内容 |
|---|---|
| [style-manual-clearblue.md](style-manual-clearblue.md) | 画风规范全文：骨架、配色、字号、按钮分级、导航构造、卡片解剖、底栏、铁律、坑、边界 |
| `manual-clearblue-tokens.json` | schema `haiwell-manual-clearblue-tokens/1.0`：17 色令牌、9 个面、18 个字号槽、开关/灯、导航两变体、控件映射、10 条铁律、历史色值块 |
| `manual-clearblue-layouts.json` | schema `haiwell-manual-clearblue-layouts/1.0`：两变体的区域、头部元素、导航条目、卡片网格、底栏按钮全部 `rect`（`[l,t,r,b]`，与项目源同口径） |
| `manual-clearblue-source-manifest.json` | schema：两张截图的 SHA256 / 字节 / 像素、13 个采样点与色值、2 个区域主体色、推导几何 |
| `../../../scripts/verify_style_manual.py` | 只读校验器：样式资产 15 项 + 对真实项目源的手动页逐控件合规 |
| [../../style-manual-clearblue-source/README.md](../../style-manual-clearblue-source/README.md) | 来源截图目录说明（为什么放在 `assets/design/` 之外） |

## 怎么用

```bash
S=C:/Users/<你>/.workbuddy/skills/haiwell-scada-import/scripts

# 1) 样式库自检（15 项，含 13 个篡改坏样本必须被拒）
python $S/verify_style_manual.py

# 2) 生成手动页后，对真实项目源逐控件核对
python $S/verify_style_manual.py --source 项目/haiwell/project.json.with-pictures.json
#    默认只查 id 含 manual 的页；--page manual 可显式指定，--page 可重复

# 3) 复核 2026-11-17 第一版定稿（build-r7）时放行历史浅差色值
python $S/verify_style_manual.py --source .../project.json.with-pictures.json --allow-legacy

# 4) 出图（png）——仍然走主链路，样式库不替代生成器
python tools/generate.py && python $S/picture_autoplace.py autoplace ... --apply
python $S/design_plan.py --source ... --theme clear-blue --layout left-process --out design-review.json
python $S/build_project.py --source ... --out build-rN --port 188xx --allow-copy --asset-root ...
```

实测判据（2026-11-17，对 `uf-ro-hmi` 项目）：

| 检查 | 结果 |
|---|---|
| 样式库自检 | PASS 15 / FAIL 0 |
| r7 手动页合规（`--allow-legacy`） | PASS 312 / FAIL 0 |
| r7 手动页合规（不放行历史色值） | PASS 289 / FAIL 23 —— 23 条全是浅差色值，说明新旧配色确实是两套 |

## 和历史预设包的关系

`C:\Users\<你>\.workbuddy\hmi-presets\manual-page-clearblue\` 是这次学习的**前身**：只有变体 A 一份，
没有机读校验，也没有第二张效果图。现在**以本库为准**：预设包里的 `preset.json` 与 `generate.py`
仍可当生成器参考，配色与落位一律按本库 `tokens/layouts` 复核。

## 边界

`native_acceptance: unverified`。样式库证明的是「参数与几何自洽 + 与两张效果图逐点对得上」，
不证明海为端接受、粘贴后显示正确、运行态不丢图。变量全部未绑定，导航跳转只是 `design_simulation`
里的设计态登记，海为端需人工核对。软件按钮不替代安全回路与实体急停。
