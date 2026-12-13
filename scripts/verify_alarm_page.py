# -*- coding: utf-8 -*-
"""报警记录画面定式：一个原生「报警表-新」控件（只读校验）。

三种用法，可叠加：

    python scripts/verify_alarm_page.py --source 项目/project.json
    python scripts/verify_alarm_page.py --catalog 项目/build-rN/session/pages.json
    python scripts/verify_alarm_page.py --payload 项目/build-rN/session/copies/<批次>/svgdata.bin

`--source` / `--catalog` 查"这一页是不是用控件本体搭的"；
`--payload` 查"真正进剪贴板的那份载荷有没有三处列宽打架、表体里混进图片"。

本脚本只读。任一项不合格返回 1。
`native_acceptance: unverified` —— 通过只代表参数与结构自洽，不代表海为端粘贴 / 渲染正确。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

TABLE_TYPE = "HWAlarmTableControlNew"
LEGACY_TYPE = "HWAlarmTableControl"
CANVAS = (1024, 600)
CONTENT_X0 = 137           # clear-blue 内容区左边界
CONTENT_X1 = 1006
MIN_W, MIN_H = 700, 260    # 只剩半页宽的表就不是这张表了

COLUMNS = ("AlarmTime", "AlarmValue", "AlarmText",
           "AlarmType", "VarFullName", "ConfirmTime")
COLUMN_MIN = {"AlarmTime": 14}     # 时间列再窄就会截断 "YYYY-MM-DD HH:MM:SS"
COLUMN_TOTAL_MIN = 60

STATE_COLOURS = ("HwAlarmingColor", "HwAlarmConfirmColor", "HwRecoverColor")

# HwTableStyle 的 30 个出厂键 + 3 个行状态色（行状态色在根上，不在 JSON 里）
STYLE_KEYS = {
    "Opacity", "BorderColor", "BorderColorHexStr", "LineColor", "LineColorHexStr",
    "FillColor", "FillColorHexStr", "RowSelColor", "RowSelColorHexStr",
    "HeaderColor", "HeaderColorHexStr", "HeaderTxtColor", "HeaderTxtColorHexStr",
    "TxtColor", "TxtColorHexStr", "RowNum", "ColNum", "BorderSize",
    "list", "font", "HeaderFont", "HeaderFontSize", "InnerFontSize", "TitleFontSize",
    "TitleTxtColor", "TitleTxtColorHexStr", "TitleBackColor", "TitleBackColorHexStr",
    "TitleBorderColor", "TitleBorderColorHexStr",
    "HwAlarmingColor", "HwAlarmConfirmColor", "HwRecoverColor",
}
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
GRID_TYPES = {"TxtShowIput", "NumShowIput", "DataShowIput"}
MAX_COMPONENTS = 30        # 报警页 21 个；超过 30 基本就是又回去拼格子了
FIXED_HEADER = 38


class Reject(AssertionError):
    pass


def need(ok, message):
    if not ok:
        raise Reject(message)
    return True


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


# --------------------------------------------------------------------- payload

def decode_svgdata(path):
    """38 B fixed header + .NET 7-bit length + UTF-8 JSON + 0x0b."""
    raw = Path(path).read_bytes()
    need(len(raw) > FIXED_HEADER + 3, "载荷太短")
    pos, value, shift = FIXED_HEADER, 0, 0
    while True:
        need(pos < len(raw), "长度前缀越界")
        byte = raw[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            break
        shift += 7
        need(shift <= 28, "长度前缀过长")
    body = raw[pos:pos + value]
    need(len(body) == value, "打印长度 %d 与实际 %d 不符" % (value, len(body)))
    need(raw[pos + value:pos + value + 1] == b"\x0b", "尾字节不是 0x0b")
    envelope = json.loads(body.decode("utf-8"))
    need(isinstance(envelope, dict) and "Text" in envelope, "信封缺少 Text")
    return envelope["Text"]


def unescape_attr(text):
    for entity, char in (("&quot;", '"'), ("&apos;", "'"),
                         ("&lt;", "<"), ("&gt;", ">"),
                         ("&#xD;", ""), ("&#xA;", ""),
                         ("&#13;", ""), ("&#10;", "")):
        text = text.replace(entity, char)
    return text.replace("&amp;", "&")


# ------------------------------------------------------------------- 项目侧模型

def pick_page(pages, wanted):
    """pages: [(id, [component, ...])]

    没指定 --page 时按"最可能的原因"报错：先看旧版控件，再看拼格子，
    最后才是"没有报警页"——否则删掉表格的坏样本只会得到一句
    "没有任何页面使用 HWAlarmTableControlNew"，看不出错在哪。
    """
    if wanted:
        for page_id, comps in pages:
            if page_id == wanted:
                return page_id, comps
        raise Reject("找不到页面：%s（现有：%s）"
                     % (wanted, ", ".join(p for p, _ in pages)))
    for page_id, comps in pages:
        if any(c.get("type") == TABLE_TYPE for c in comps):
            return page_id, comps
    for page_id, comps in pages:
        if any(c.get("type") == LEGACY_TYPE for c in comps):
            raise Reject("页面 %s 用的是已废弃的 %s（isAbandon），应改用 %s"
                         % (page_id, LEGACY_TYPE, TABLE_TYPE))
    for page_id, comps in pages:
        # 只在"像报警页"的页面上推断拼格子，否则参数页里一排同尺寸输入框
        # 会被误判成报警表（parameters 页就有 8 个）。
        if "alarm" not in str(page_id).lower():
            continue
        buckets = {}
        for c in comps:
            if c.get("type") not in GRID_TYPES:
                continue
            rect = c.get("rect")
            if isinstance(rect, list) and len(rect) == 4:
                buckets.setdefault((rect[2] - rect[0], rect[3] - rect[1]),
                                   []).append(c.get("id"))
        if not buckets:
            continue
        (width, height), ids = max(buckets.items(), key=lambda kv: len(kv[1]))
        if len(ids) >= 6:
            raise Reject("页面 %s 疑似把报警表拼成格子：%d 个同尺寸（%sx%s）输入框，如 %s"
                         % (page_id, len(ids), width, height,
                            ", ".join(str(i) for i in ids[:4])))
    raise Reject("没有任何页面使用 %s（共 %d 页）" % (TABLE_TYPE, len(pages)))


def source_pages(path):
    doc = load_json(path)
    need(isinstance(doc, dict) and isinstance(doc.get("pages"), list),
         "项目源缺少 pages")
    cv = doc.get("canvas") if isinstance(doc.get("canvas"), dict) else {}
    canvas = (int(cv.get("width") or CANVAS[0]), int(cv.get("height") or CANVAS[1]))
    return [(p.get("id"), p.get("components") or []) for p in doc["pages"]], canvas


def catalog_pages(path):
    doc = load_json(path)
    need(isinstance(doc, dict) and isinstance(doc.get("pages"), list),
         "pages.json 缺少 pages")
    first_m = (doc["pages"][0].get("model") or {}) if doc["pages"] else {}
    canvas = (int(first_m.get("width") or CANVAS[0]), int(first_m.get("height") or CANVAS[1]))
    return ([(p.get("id"), (p.get("model") or {}).get("components") or [])
             for p in doc["pages"]], canvas)


# --------------------------------------------------------------------- 检查项

def check_component(comps):
    """逐控件检查，返回表格组件。"""
    tables = [c for c in comps if c.get("type") == TABLE_TYPE]
    legacy = [c for c in comps if c.get("type") == LEGACY_TYPE]
    need(not legacy, "出现已废弃的 %s（isAbandon），应改用 %s"
         % (LEGACY_TYPE, TABLE_TYPE))
    need(len(tables) == 1, "应有且仅有 1 个 %s，实际 %d 个"
         % (TABLE_TYPE, len(tables)))
    table = tables[0]
    for field in ("text", "image_face", "frame", "hw_backcolor", "colors"):
        need(table.get(field) in (None, "", {}, []),
             "报警表不该声明 %s：控件自带 %s" % (
                 field, {"text": "标题与列名", "image_face": "表体图形",
                         "frame": "外框", "hw_backcolor": "白底面",
                         "colors": "整套配色"}[field]))
    return table


def check_rect(table, canvas=CANVAS):
    rect = table.get("rect")
    need(isinstance(rect, list) and len(rect) == 4,
         "rect 必须是 [x0, y0, x1, y1]")
    x0, y0, x1, y1 = rect
    need(all(isinstance(v, (int, float)) for v in rect), "rect 必须是数字")
    w, h = x1 - x0, y1 - y0
    cw, ch = canvas
    cx0 = int(round(CONTENT_X0 * cw / CANVAS[0]))
    cx1 = int(round(CONTENT_X1 * cw / CANVAS[0]))
    need(w > 0 and h > 0, "rect 宽高必须为正（得到 %dx%d）" % (w, h))
    need(w >= MIN_W, "表体太窄：%d < %d" % (w, MIN_W))
    need(h >= MIN_H, "表体太矮：%d < %d" % (h, MIN_H))
    need(x0 >= cx0, "左边界 %s 落在内容区外（应 ≥ %d）" % (x0, cx0))
    need(x1 <= cx1, "右边界 %s 超出内容区（应 ≤ %d）" % (x1, cx1))
    need(0 <= y0 < y1 <= ch, "纵向超出画布：%s" % (rect,))
    return w, h


def check_columns(table, width):
    columns = table.get("columns")
    need(isinstance(columns, dict) and columns, "缺少 columns（列宽只能走属性）")
    missing = [k for k in COLUMNS if k not in columns]
    need(not missing, "columns 缺列：%s" % ", ".join(missing))
    unknown = [k for k in columns if k not in COLUMNS]
    need(not unknown, "columns 有未知列：%s" % ", ".join(unknown))
    numbers = {}
    for key, value in columns.items():
        try:
            number = float(str(value))
        except (TypeError, ValueError):
            raise Reject("列 %s 的宽度不是数字：%r" % (key, value))
        need(number > 0, "列 %s 的宽度必须为正：%r" % (key, value))
        numbers[key] = number
    for key, floor in COLUMN_MIN.items():
        need(numbers[key] >= floor,
             "%s 太窄：%s < %s，时间会被截成 \"2026-11-21 10:24...\""
             % (key, numbers[key], floor))
    total = sum(numbers.values())
    need(total >= COLUMN_TOTAL_MIN, "列宽总和 %s < %s" % (total, COLUMN_TOTAL_MIN))
    return numbers, total, width


def check_style(table):
    style = table.get("table_style")
    need(isinstance(style, dict) and style, "缺少 table_style")
    unknown = sorted(set(style) - STYLE_KEYS)
    need(not unknown, "table_style 有未知键：%s" % ", ".join(unknown))
    for key, value in style.items():
        if key.endswith("HexStr") and value not in (None, ""):
            need(HEX.match(str(value)),
                 "%s 不是 #RRGGBB：%r" % (key, value))
            plain = key[:-6]
            twin = style.get(plain)
            if twin not in (None, ""):
                need(str(twin).upper() == str(value).upper(),
                     "双份键不一致：%s=%s 而 %s=%s（面板读 HexStr，渲染读裸键）"
                     % (plain, twin, key, value))
    for key in STATE_COLOURS:
        need(key in style, "缺少行状态色 %s（运行态每行文字不会变色）" % key)
        need(HEX.match(str(style[key])),
             "%s 不是 #RRGGBB：%r" % (key, style[key]))
    for key in ("HeaderFontSize", "InnerFontSize"):
        need(key in style, "缺少 %s" % key)
        try:
            size = float(style[key])
        except (TypeError, ValueError):
            raise Reject("%s 不是数字：%r" % (key, style[key]))
        need(6 <= size <= 26, "%s 超出 6..26：%s" % (key, size))
    return style


def check_no_grid(comps):
    """拼格子的特征：一页里 ≥6 个同尺寸输入/显示框。"""
    buckets = {}
    for c in comps:
        if c.get("type") not in GRID_TYPES:
            continue
        rect = c.get("rect")
        if not (isinstance(rect, list) and len(rect) == 4):
            continue
        key = (rect[2] - rect[0], rect[3] - rect[1])
        buckets.setdefault(key, []).append(c.get("id"))
    if not buckets:
        return len(comps)
    (width, height), ids = max(buckets.items(), key=lambda kv: len(kv[1]))
    need(len(ids) < 6,
         "疑似把报警表拼成格子：%d 个同尺寸（%sx%s）输入框，如 %s"
         % (len(ids), width, height, ", ".join(str(i) for i in ids[:4])))
    return len(comps)


def check_component_count(comps):
    need(len(comps) <= MAX_COMPONENTS,
         "本页 %d 个控件，超过 %d —— 典型报警页是 1 表 + 标题 + 说明 + 导航 + 底栏"
         % (len(comps), MAX_COMPONENTS))
    return len(comps)


def check_notes(table, comps):
    """说明行必须落在表体下方，不能被表压住。"""
    x0, y0, x1, y1 = table["rect"]
    overlapping = []
    for c in comps:
        if c is table or c.get("type") != "TxtBlock":
            continue
        rect = c.get("rect")
        if not (isinstance(rect, list) and len(rect) == 4):
            continue
        if rect[0] < x1 and rect[2] > x0 and rect[1] < y1 and rect[3] > y0:
            overlapping.append(c.get("id"))
    need(not overlapping,
         "这些文字压在表体上：%s" % ", ".join(str(i) for i in overlapping))
    return True


def check_payload_text(text):
    """载荷级：一个原生表、三处列宽一致、表体内零图片、零残层。"""
    need(text.count('sym-type="%s"' % TABLE_TYPE) == 1,
         "载荷里 %s 出现 %d 次（应为 1）"
         % (TABLE_TYPE, text.count('sym-type="%s"' % TABLE_TYPE)))
    need('sym-type="%s"' % LEGACY_TYPE not in text,
         "载荷里混进了已废弃的 %s" % LEGACY_TYPE)

    attr = re.search(r'\sHWAlarmContent="([^"]*)"', text)
    need(attr is not None, "载荷缺少 HWAlarmContent")
    primary = json.loads(unescape_attr(attr.group(1)))

    paths = {"HWAlarmContent": {k: str(v) for k, v in primary.items() if v is not None}}

    block = re.search(r"<NewHWAlarmContent\b[^>]*>(.*?)</NewHWAlarmContent>", text, re.S)
    if block:
        pairs = re.findall(r'AlarmKey="([^"]*)"\s+InputCharas="([^"]*)"', block.group(1))
        paths["NewHWAlarmContent"] = dict(pairs)

    mirror = re.search(r'\sNewHWAlarmContentItems="([^"]*)"', text)
    if mirror:
        items = json.loads(unescape_attr(mirror.group(1)))
        paths["NewHWAlarmContentItems"] = {
            i.get("AlarmKey"): str(i.get("InputCharas")) for i in items
            if i.get("AlarmKey")}

    reference = paths["HWAlarmContent"]
    for name, table in paths.items():
        for key, value in reference.items():
            if key not in table:
                continue
            need(str(table[key]) == str(value),
                 "三处列宽打架：%s 的 %s=%s，而 HWAlarmContent 是 %s —— "
                 "属性面板会显示旧值并在下次编辑时写回" % (name, key, table[key], value))

    body = re.search(r'<g localid="HWAlarmTable"', text)
    need(body is not None, "载荷缺少 localid=\"HWAlarmTable\" 的设计态快照")
    table_block = text[body.start():]
    need("<image" not in table_block,
         "表体里混进了 <image>：报警表应由宿主绘制，不应烘图")

    leftovers = len(re.findall(r'sign="svg"[^>]*state-count', text))
    need(leftovers == 0,
         "载荷里有 %d 个带 state-count 的图形层（原厂会丢掉整层）" % leftovers)
    return sorted(paths)


# ------------------------------------------------------------------------ 主流程

def run_model(comps, page_id, canvas=CANVAS):
    table = check_component(comps)
    width, height = check_rect(table, canvas)
    numbers, total, _ = check_columns(table, width)
    style = check_style(table)
    check_no_grid(comps)
    check_component_count(comps)
    check_notes(table, comps)
    print("页面：%s" % page_id)
    print("  表格控件：%s  rect=%s  %dx%d" % (table.get("id"), table["rect"], width, height))
    print("  列宽：%s  总和 %g  时间列约 %.0f px"
          % (" / ".join("%s=%g" % (k, numbers[k]) for k in COLUMNS),
             total, width * numbers["AlarmTime"] / total))
    print("  样式：%d 键，表头 %s，正文 %s，状态色 %s / %s / %s"
          % (len(style), style.get("HeaderFontSize"), style.get("InnerFontSize"),
             style.get("HwAlarmingColor"), style.get("HwAlarmConfirmColor"),
             style.get("HwRecoverColor")))
    print("  本页控件：%d 个" % len(comps))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="项目源 project.json")
    parser.add_argument("--catalog", type=Path, help="构建产物 session/pages.json")
    parser.add_argument("--payload", type=Path, help="复制批次里的 svgdata.bin")
    parser.add_argument("--page", help="页面 id，默认自动找含表格控件的页")
    args = parser.parse_args(argv)
    if not (args.source or args.catalog or args.payload):
        parser.error("至少给一个：--source / --catalog / --payload")

    try:
        if args.source:
            pages, canvas = source_pages(args.source)
            page_id, comps = pick_page(pages, args.page)
            run_model(comps, page_id, canvas)
        if args.catalog:
            pages, canvas = catalog_pages(args.catalog)
            page_id, comps = pick_page(pages, args.page)
            run_model(comps, page_id, canvas)
        if args.payload:
            text = decode_svgdata(args.payload)
            paths = check_payload_text(text)
            print("载荷：%s" % args.payload)
            print("  列宽三处一致：%s" % " / ".join(paths))
            print("  表体零 <image>，零 state-count 残层")
    except Reject as error:
        print("FAIL  " + str(error))
        return 1
    except (OSError, ValueError, KeyError) as error:
        print("FAIL  " + type(error).__name__ + ": " + str(error))
        return 1
    print("PASS  报警页定式全项通过（native_acceptance: unverified）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
