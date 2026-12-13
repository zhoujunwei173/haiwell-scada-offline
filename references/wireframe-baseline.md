# 线稿 / 草稿版基线：先出拓扑，再谈观感（A10-G · 2026-12-01 学进技能）

> **状态**：用户在「2 桶 3 泵加药装置」上连着两轮修正——第一轮「先生成一个线稿版本」，
> 第二轮「这个线稿能否再精简一点，类似草稿类型的」。两轮都是**设计稿**层面的确认，
> 边界照旧 `native_acceptance: unverified`：粘贴、显示、编译、运行均未实测。
> 用途：凡是要「线稿 / 草图 / 草稿 / 先出个大概 / 拓扑确认」的工艺页，按这套出；
> 机检部分是硬约束，`verify_wireframe.py` 不通过不许进 build。

## 什么时候用哪一档

| 场景 | 档位 | 保留 | 删掉 |
|---|---|---|---|
| 工艺拓扑待确认、要向用户/现场解释流程 | `wireframe` | 图例、底栏配置、副标题、设备中文名 | 深色金属风、伪 3D、介质分色 |
| 用户明说「草稿 / 草图 / 再简单点」 | `draft` | 标题 + 设备位号 + 读数位号/单位 | 图例、底栏、副标题、时钟、设备中文名 |
| 已验收、要交付运行画面 | 都不适用 | 走 [三箱加药基准](dosing-3tank-baseline.md) | — |

判据：**观众的问题是「这条管连哪儿」还是「这个界面好不好看」**。前者出线稿，后者才谈风格。

## 生成链（顺序不可颠倒）

```
tools/spec.py            唯一几何源：rect + side + frac → port()；route_plan() 导出路由表
  ↓ routes.json
verify_pfd_routing.py --routes routes.json      P01–P15 必须 0 violations（先过这关再画图）
  ↓
tools/make_graphics.py   底图 + 件图（PIL 3× 超采样，rect == PNG 像素，底图零文字）
  ↓
tools/generate.py        出 project.json（Shape / NumShowIput / BitLamp / TxtBlock）
  ↓
verify_wireframe.py --project . --level draft   本文件这一套（W01–W14）
  ↓
design_plan.py → payload_audit.py → build_project.py --allow-copy → verify_build.py
```

先画底图再肉眼对位＝返工那条路；两套坐标各写一遍＝断口藏在 9px 管嘴空档里，肉眼看不见。

## 可直接抄的数值（2 桶 3 泵，1024×600）

| 部件 | rect | 备注 |
|---|---|---|
| 药液桶 ×2 | `[220,141,320,331]` `[372,141,472,331]` | 100×190；拱顶 apex 落在 rect 顶边 |
| 磁翻板液位计 ×2 | `[148,175,168,297]` `[524,175,544,297]` | 20×122，桶外侧，取压口 y=214 / 282 |
| 搅拌机 ×2 | `[246,100,294,212]` `[398,100,446,212]` | 安装法兰压在桶顶口（别悬空） |
| 加药泵 ×3 | `[540,420,636,484]` `[668,…]` `[796,…]` | 96×64，泵头圆心 x=30 → 端口 `b/t@0.3125` |
| 出口流量计 | `[900,192,944,232]` | 出口集管抬到 y=212，占住右上走管区 |
| 吸入集管 / 出口集管 | y=520 / y=212 | 三泵吸入立管 x 间距 128 等距 |
| 读数块 | 48×48，`pin` 落取压点 | 偏移表 in `wireframe-rules.json` / `pfd-routing-rules.json` |
| 内容占位 | top ≤ 24 / 底留白 40–120 / 左右 ≥ 24 | 删底栏后必须整体下移重排 |

## 一、14 条机检判据（`scripts/verify_wireframe.py`）

| 判据 | 名称 | 一句话 | 现场依据 |
|---|---|---|---|
| W01 | base_size | 底图恒 1024×600 | 1280×800 是屏体缩放，不进载荷 |
| W02 | base_ink_domain | 底图只用冷灰蓝墨色（b≥g≥r 且 b−r≤60，违例 ≤0.5%） | 介质分色 / 翻板红会被读成终稿配色 |
| W03 | base_ink_ratio | 墨量 ≤ 线稿 6% / 草稿 5% | 护套+高光+chevron+面板框+底栏一上，墨量翻倍 |
| W04 | part_ink_domain | 件图同样只用墨色（违例 ≤1%） | 磁翻板红/粉交替列还会误导液位 |
| W05 | part_size_matches_rect | 件图 PNG 尺寸 == rect | 差 1px，端口 frac 与画布坐标就对不上 |
| W06 | part_files_bijective | 件图与控件一一对应 | 孤儿件图是上一版方案残骸 |
| W07 | text_budget | TxtBlock ≤ 40（草稿 ≤ 18） | 副标题/时钟/中文名/图例/底栏都可删 |
| W08 | control_budget | 控件 ≤ 80（草稿 ≤ 48） | 控件数＝粘贴后对象数 |
| W09 | readout_fit | 48×48 + 值宽 ≤42px + 面 border==fill | 4 字符 14pt 实测 44.8px 会贴边 |
| W10 | layer_order | 图片层排在文字/数值/灯之前 | 顺序反了文字被图盖住 |
| W11 | content_bbox | top≤24 / 底留白 40–120 / 左右≥24 | 删底栏不重排＝150px 死白 |
| W12 | requirements_cover | 无空组、全覆盖、无幽灵 id | 删文案不改 requirements＝空组报错 |
| W13 | no_unverified_types | 禁 HWBoard4 / MoveShape / RotateShape / hwsymbolId | 都没有原生取证 |
| W14 | board_is_canvas | board 铺满画布且指向 base.png | 局部图当底板会让预览与粘贴错位 |

自检口径：**15/15**（1 个合规正例跑通 14 条 + 14 个反例各拒绝一条）。
**加规则必须同时加反例**——反例覆盖数与规则数不一致时 `check_skill.py` 直接 FAIL。

## 二、6 条人工看稿项（脚本判不了，出图后必看）

1. 放大流量计区：单位是否被块边框裁切、引线圆点是否落在管上。
2. 放大液位计区：上下取压支管是否与桶体、液位计都连通；读数块是否压住支管。
3. 放大泵区：件图管嘴是否与 3.8 管路形成「双线幽灵」。
4. 止回阀骑立管时阀座必须**水平**、箭头向上；按水平流向画就是错。
5. 桶口 / 搅拌机法兰是否贴合，桨叶是否落进桶内。
6. 删过底栏的版本，第一眼是否觉得「下半截空」。

## 三、五条现场教训（都已写进规则，别回退）

1. **件图不要画细管嘴**：26/34 两根 1.2px 线与 3.8px 管线叠加＝双线幽灵，肉眼像管子裂了。
   让管线自己接到 rect 边。
2. **48px 宽的读数块放 4 个字符，13pt 才留 3px 余量**；14pt 实测 44.8px > 42px 预算。
3. **读数块左侧色条会落在设备墨迹上**（紧贴桶壁时读成桶体多一道竖线）。线稿/草稿档干脆不画色条，
   但 `bar_rect` 必须留在路由表里过 P14。
4. **删掉底栏四格后下方 150px 死白**，只改文字不改几何会更空；要把泵组、吸入集管、泳道 `cy` 一起下移。
5. **requirements 按前缀 `pick` 出组**，删文案不同步就会留下空组或孤儿控件。

## 四、闸门基线数（新做一套照这个量级核对）

| 闸门 | 线稿档 | 草稿档（本次 r2） |
|---|---|---|
| `verify_pfd_routing --routes` | 15/15，0 violations | 同（几何未改） |
| `verify_wireframe --project` | 14/14 | 14/14 |
| `design_plan` | 27 pass / 0 warn / 0 fail | 27 / 0 / 0 |
| `payload_audit` | text pass 0 溢出 + layers pass | 18 条 0 溢出 |
| `check_project_coverage` | errors 0（deferred 3） | mapped 10 / deferred 3 / errors 0 |
| `verify_build` | 7/7 | 7/7（42/42 控件） |
| 规模 | 64 控件 / 37 文字 | **42 控件 / 15 文字**（Shape 19 / Num 3 / Lamp 5 / Txt 15） |

## 五、复现命令

```powershell
python scripts/verify_wireframe.py                                   # 本库自检 15/15
python scripts/verify_wireframe.py --project 项目 --level draft       # 查真实项目（草稿档）
python scripts/verify_pfd_routing.py --routes 项目/routes.json        # 布管契约
python scripts/design_plan.py --source 项目/project.json --out 项目/design-review.json
python scripts/payload_audit.py --source 项目/project.json --out 项目/payload-audit.json
python scripts/build_project.py --source 项目/project.json --out 项目/build-r2 --port 18841 --allow-copy --asset-root 项目
```

## 六、边界（照抄到交付说明里）

- `native_acceptance: unverified`：所有判据只保证「几何自洽 + 符合线稿口径」，不代表海为端接受或渲染正确。
- 变量全 `unbound`（`LT101_LEVEL` / `FT101_FLOW` / `P101_RUN` 之类只是占位名），不写 `.hwdev`、不生成 PLC 地址。
- 阀门位号、联锁阈值、量程须按工艺图与设备表核实——线稿只表达「谁连谁」。
- 趋势曲线、液位动态填充、泵启停/手自动一律 `deferred`，不用 MoveShape / RotateShape 冒充。
- 草稿档删掉了设备中文名，现场若需要中文名再加回，但**加回来就要同步 `text_budget` 与 requirements**。
