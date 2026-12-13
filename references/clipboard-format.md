# `svgdata` 剪贴板格式

数据来源：工作区 37 份真实复制载荷（`assets/captures/`），SHA256 去重后 21 份（`assets/templates/`）。以下所有结论均由 `check_skill.py` 从磁盘实算，不沿用历史报告。

## 1. 外壳布局

```
+----------------------------------------------------+
| 38 B FIXED_HEADER                                  |
+----------------------------------------------------+
| .NET 7-bit 编码长度前缀（2 或 3 B）                  |
+----------------------------------------------------+
| UTF-8 JSON  {"Id":"<guid>","Text":"<svg ...>..."}   |
+----------------------------------------------------+
| 1 B  0x0b                                          |
+----------------------------------------------------+
```

固定头（37/37 逐字节一致）：

```
96a79efd133b7043a67956106bb288fb0001000000ffffffff01000000000000000601000000
```

实算结论：

| 检查 | 结果 |
|---|---|
| 载荷总数 / 去重数 | 37 / 21 |
| 观测格式 ID | 49758、49829（同一次会话内固定，跨会话会变） |
| 固定头长度 / 唯一值数 | 38 B / 1 |
| 尾字节 | 恒为 `0b` |
| 前缀长度 | 2 B（<16384 B JSON）或 3 B |
| 前缀值 == JSON UTF-8 字节数 | 37 / 37 |
| 载荷体积 | 6130 – 118285 B |
| decode→encode 字节级 round-trip | 37 / 37 |

## 2. 长度前缀

.NET `BinaryWriter.Write7BitEncodedInt`：低 7 位组在前，除末组外每字节高位为 1。

```python
def encode_7bit(v):
    out = bytearray()
    while True:
        g = v & 0x7F
        v >>= 7
        out.append(g | 0x80 if v else g)
        if not v:
            return bytes(out)
```

解析必须**从 JSON 起点往前回溯**（`{"Id"` 标记往回扫描高位），不能固定取前 3 字节当作前缀——短载荷只有 2 字节前缀。本技能 `decode()` 改为从 `len(FIXED_HEADER)` 正向读取 7-bit 前缀，并断言读完的位置正好等于 JSON 起点。

## 3. JSON 信封

- 键恰好两个：`Id`、`Text`；序列化为 `json.dumps(o, ensure_ascii=False, separators=(',',':'))`，中文不转义。
- `Id` 是 GUID，**每次复制都可能变化**；信封 `Id` 变化**不代表换了工程**。判断工程身份要看 `symdata` 里的 `ProjectMd5`，37 份载荷恒为 `235af3ab4e3b9dbdd91e4779d123a4f0`。
- `Text` 是完整 SVG 控件树，根为 `<svg width="1024" height="600" ...>`，其下直接是若干顶层 `<g sym-type="...">...</g>`。

## 4. SVG 控件树结构

每个顶层 `<g>` 携带：顶层属性（`st` 业务字段、`hwkey`、`id`、`sym-type`、`symCache`、`transform` 等）+ `<hwsymbol>` + `<textBlock>` + `<symdata>` + 几何图元。

- `symCache`、`symdata` 内是**嵌套 JSON 字符串**（属性中是 `&quot;` 转义，元素文本中是 `\"` 转义），需二次解析。
- 渐变 id 内嵌实例 `hwkey`（`url(#...one/two)` 形式）属实例标识，不能判为业务差异。
- 画布恒 1024×600、`WinId=22`。

**因此不能用 XML 序列化器重写**：`ElementTree`/`lxml` 会改命名空间前缀、属性顺序与转义形式，破坏海为依赖的字节结构。本技能 `control_factory.py` 用字符串扫描提取顶层 `<g>` 片段（带深度计数与引号感知），只做登记过的字符串替换。

## 5. 剪贴板发布

`clipboard_win.publish(data, expected_sequence, "svgdata")`：

1. `RegisterClipboardFormatW("svgdata")` **按名称**注册，白名单只允许这一个名字。
2. `GlobalAlloc(GMEM_MOVEABLE|GMEM_ZEROINIT)` + `GlobalLock` + `memmove`。
3. `OpenClipboard` 最多重试 10 次（每次 50 ms），失败报错而不强清。
4. 写前 `GetClipboardSequenceNumber()` 必须等于网页传入的序号，否则拒绝（防止生成期间用户复制了别的东西）。
5. `EmptyClipboard` → `SetClipboardData` → `GetClipboardData` 回读**全部字节**，断言前 N 字节完全一致且尾部全零。
6. 返回 `sha256` / `bytes` / `allocated_bytes` / `exact_readback` / `sequence_after`，并落盘 `copies/<时间戳>/`。

## 6. 未验证项

- 真实海为复制时剪贴板同时含 `DataObject`、`Ole Private Data` 等格式；本技能**只发布 `svgdata`**，是否足够未验证。
- 海为是否接受「新 `Id` + 模板拼接」的载荷、粘贴后控件是否显示、能否保存/重开/编译/下载/运行，全部未验证。
- 生成载荷示例页约 212 KB，大于真实最大 118 KB（每个模板片段都带完整符号库）。本技能不做未经验证的删减，风险已登记。

## 7. 图层顺序就是数组顺序

载荷里各顶层 `<g>` 的先后 = 粘贴后控件的 z 序（后者在上）。所以整页底图 `Shape` 必须是**第一个**
片段；一旦排在标题/报警条之后，底图的实色矩形就把这些文字盖住，而载荷本身完全合法、`changes`
一条不缺——只能靠人工看画面才发现。`project_source.picture_first()` 与审查闸门 C21 就是为此加的。
