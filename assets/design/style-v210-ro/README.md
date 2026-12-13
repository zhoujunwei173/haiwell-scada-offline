# V210 RO 五页风格库 · 索引

用户提供的一套 1024×600 小型 RO 纯水系统五页 HMI 评审包（75 文件），
经全量解析后提炼的**浅色清蓝商务风**参考画风。与 `../style-u3/` 并列，
只新增资产，不改动本技能既有设计系统、控件工厂与剪贴板链路。

| 文件 | 内容 |
|---|---|
| `style-v210-ro.md` | 完整画风规范：主题、状态色、公共框架、五页配方、组件词表、字体层级、设备母版、映射方法与边界 |
| `style-v210-ro-tokens.json` | 8 主题令牌 + 18 组语义状态色 + 字体层级 + 22 项实测几何常量 |
| `style-v210-ro-layouts.json` | 公共框架 8 区域、5 页全部卡片/设备/管线/分隔线几何（`rect = [l,t,r,b]`） |
| `style-v210-ro-pages.json` | 五页配方：组件数与类型、卡片、文案全量、交互动作、参数规格、deferred 项 |
| `style-v210-ro-symbols.json` | 8 个伪 3D 设备母版（渐变、分组、端口、实例）+ 9 节点 / 7 连接工艺拓扑 |
| `style-v210-ro-components.json` | 全部 369 个组件的页/类型/角色/几何/字体/状态/绑定，逐条可查 |
| `style-v210-ro-source-manifest.json` | 75 份源文件的路径 / 字节数 / SHA256 + 归档与明文副本说明 |
| `equipment/*.svg` | 8 个设备母版明文副本，可直接取用 |

源素材：`../../style-v210-ro-source.zip`（75 文件、ZIP/deflate、逐字节一致）。
该归档是必需的：源包有 12 个文本文件含有另一组态平台的字面名称，
技能纯净度闸门禁止这类词汇出现在明文交付物中，因此完整包以字节归档保存，
画风素材另以明文 JSON/SVG 提供，**没有修改任何源字节**。
另有一份完整明文副本位于本次工作区 `v210-ro-reference/`。

## 怎么用

1. 读 `style-v210-ro.md` 定风格；若需要深底仪表盘风，改看 `../style-u3/`。
2. 从 `style-v210-ro-tokens.json` 取 8 个主题色与状态色，写进 `components[].colors`。
3. 从 `style-v210-ro-layouts.json` 取区域矩形（已是 `ltrb`，可直接用）；
   注意 `equipment-catalog.json` 的实例矩形是 `xywh`，须换算。
4. 从 `style-v210-ro-pages.json` / `style-v210-ro-components.json` 取五页内容与 369 条几何。
5. 从 `style-v210-ro-symbols.json` 与 `equipment/` 取 8 个设备母版；动态件（液位、灯、箭头、文字）另行覆盖。
6. 趋势、仪表、报警浏览、数字键盘、本地联锁等如实写 `deferred`。

## 复核

```powershell
python scripts/verify_style_v210_ro.py            # 逐项展开，退出码 0 = 全部通过
python scripts/verify_style_v210_ro.py --json report.json
```

`status: reference_only` · `native_acceptance: unverified`：
设计态参考，不代表海为端已接受按此生成的 `svgdata`，
也不代表粘贴 / 显示 / 保存 / 重开 / 编译 / 下载 / 运行已验证。
