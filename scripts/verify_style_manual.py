# -*- coding: utf-8 -*-
"""clear-blue 手动操作画面固定样式：资产自检 + 项目源合规检查。

两种用法：

    python scripts/verify_style_manual.py                  # 只算本库（样式资产逐项复算）
    python scripts/verify_style_manual.py --source 项目/project.json.with-pictures.json
                                                           # 追加：真实项目源是否符合本样式

本脚本只读，不改任何文件。样式资产自检失败返回 1；`--source` 模式下若项目源不合规也返回 1。
`native_acceptance: unverified` —— 通过只代表参数与几何自洽，不代表海为端接受或渲染正确。
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
STYLE_DIR = SKILL / "assets" / "design" / "style-manual-clearblue"
SOURCE_DIR = SKILL / "assets" / "style-manual-clearblue-source"
SCHEMA_TOKENS = "haiwell-manual-clearblue-tokens/1.0"
SCHEMA_LAYOUTS = "haiwell-manual-clearblue-layouts/1.0"
SCHEMA_MANIFEST = "haiwell-manual-clearblue-source-manifest/1.0"
NATIVE_TYPES = {"TxtBlock", "FunBtn", "WinOpBtn", "Shape", "BitLamp", "BitSw", "WordLamp",
                "WordSw", "MutiSw", "NumShowIput", "TxtShowIput", "DataShowIput",
                "MoveShape", "RotateShape", "HWBoard4"}
ROLES = {"static", "graphic", "reading", "parameter", "command", "indicator",
         "navigation", "alarm", "object"}
CLICKABLE = {"FunBtn", "WinOpBtn", "BitSw", "MutiSw", "WordSw"}
TOL = 2  # 截图采样容差（抗锯齿 / 缩放半像素）


class Reject(AssertionError):
    pass


def need(ok, message):
    if not ok:
        raise Reject(message)
    return True


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def hex_rgb(value):
    need(isinstance(value, str) and len(value) == 7 and value[0] == "#", "bad hex: %r" % (value,))
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))


def rel_luminance(rgb):
    def channel(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(fg, bg):
    a, b = rel_luminance(hex_rgb(fg)), rel_luminance(hex_rgb(bg))
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def inside(rect, canvas_w=1024, canvas_h=600):
    return (len(rect) == 4 and rect[0] >= 0 and rect[1] >= 0
            and rect[2] <= canvas_w and rect[3] <= canvas_h
            and rect[2] > rect[0] and rect[3] > rect[1])


def size(rect):
    return (rect[2] - rect[0], rect[3] - rect[1])


def overlap(a, b, pad=0):
    return not (a[2] - pad <= b[0] or b[2] - pad <= a[0]
                or a[3] - pad <= b[1] or b[3] - pad <= a[1])


def shift(base, offset):
    return [base[0] + offset[0], base[1] + offset[1],
            base[2] + offset[0], base[3] + offset[1]]


# --------------------------------------------------------------------------
# 校验主体：任何一条不满足都 raise，供坏样本共用
# --------------------------------------------------------------------------
def validate(tokens, layouts, manifest, shots):
    need(tokens.get("schema") == SCHEMA_TOKENS, "tokens schema")
    need(layouts.get("schema") == SCHEMA_LAYOUTS, "layouts schema")
    need(manifest.get("schema") == SCHEMA_MANIFEST, "manifest schema")
    need(tokens.get("native_acceptance") == "unverified", "tokens acceptance overstated")
    need(manifest.get("native_acceptance") == "unverified", "manifest acceptance overstated")

    # ---- 1. 画布口径 ----
    canvas = tokens["canvas"]
    need(canvas["payload_px"] == [1024, 600], "payload canvas must stay 1024x600")
    need(canvas["hardware_px"] == [1280, 800], "hardware size drifted")
    need(layouts["canvas"] == [1024, 600], "layouts canvas mismatch")

    # ---- 2. 调色板与对比度 ----
    palette = tokens["palette"]
    for key, value in palette.items():
        hex_rgb(value)
    for pair in tokens["contrast_pairs"]:
        ratio = contrast_ratio(pair["foreground"], pair["background"])
        need(ratio >= pair["min"], "contrast %.2f < %.1f for %s" % (ratio, pair["min"], pair["use"]))
    need(contrast_ratio(palette["INK"], palette["CARD_BG"]) >= 4.5, "ink on card")
    need(contrast_ratio(palette["MUTED"], palette["CARD_BG"]) >= 4.5, "muted on card")

    # ---- 3. 面（faces）：语义分色与形状约束 ----
    faces = tokens["faces"]
    for name in ("primary", "stop", "neutral", "accent", "mode_on", "ghost", "disabled",
                 "badge_live", "badge_off"):
        need(name in faces, "missing face: " + name)
        face = faces[name]
        for key in ("fill", "border"):
            hex_rgb(face[key])
        need(face["text_color"] in palette.values() or hex_rgb(face["text_color"]), "face text color")
        need(0 <= float(face.get("radius", 0)) <= 12, "face radius out of range: " + name)
        need(0.0 <= float(face.get("shade", 0.0)) <= 0.30, "face shade out of range: " + name)
        ratio = contrast_ratio(face["text_color"], face["fill"])
        if face.get("exempt_from_contrast"):
            # 禁用态故意压低对比度表达"不可操作"；但它必须是浅底灰字，不能变成一块看不清的深色
            need(1.5 <= ratio <= 3.0,
                 "exempt face %s must stay low-contrast on purpose (got %.2f)" % (name, ratio))
            need(rel_luminance(hex_rgb(face["fill"])) >= 0.80,
                 "exempt face %s must keep a near-white fill" % name)
        else:
            need(ratio >= 4.5, "face %s text contrast too low (%.2f)" % (name, ratio))
    # 停止面必须是浅底红字，禁止大红块
    stop = faces["stop"]
    need(rel_luminance(hex_rgb(stop["fill"])) >= 0.75, "stop face must stay light (no solid red block)")
    need(hex_rgb(stop["text_color"])[0] > 120 and hex_rgb(stop["text_color"])[1] < 90,
         "stop face text must be red")
    for name in ("primary", "accent", "mode_on"):
        need(rel_luminance(hex_rgb(faces[name]["fill"])) <= 0.35,
             "face %s should be a dark solid fill" % name)
    need(faces["primary"].get("glyph") == "▶", "primary button glyph must be ▶")
    need(faces["stop"].get("glyph") == "■", "stop button glyph must be ■")
    need(faces["neutral"].get("glyph") in (None, ""), "neutral button must not carry a glyph")

    # ---- 4. 开关 / 指示灯 ----
    switch = tokens["switch"]
    need(switch["control"] == "FunBtn" and switch["shape"] == "switch",
         "hand-auto must be one FunBtn with shape=switch")
    need(len(switch["states"]) == 2, "switch needs exactly 2 states")
    arcs = [s["arc"] for s in switch["states"]]
    need(arcs == [0.0, 1.0], "switch travel must be 0.0 -> 1.0")
    need(contrast_ratio(faces["mode_on"]["fill"], "#FFFFFF") >= 4.5, "open-state green contrast")
    lamp = tokens["lamp"]
    need(lamp["control"] == "BitLamp" and lamp["shape"] == "lamp", "lamp must be BitLamp/lamp")
    need(len(lamp["states"]) == 2 and lamp["states"][0]["glow"] == 0.0, "lamp off state must not glow")
    need(0.3 <= float(lamp["scale"]) <= 0.7, "lamp scale out of range")

    # ---- 5. 导航：一个控件装下图标与文字 ----
    nav = tokens["nav"]
    need(len(nav["labels"]) == 5, "navigation must have 5 items")
    need(len(nav["targets"]) == 5, "navigation targets must be 5")
    need(nav["select_map"].get("alarms") == -1, "alarms must stay out of the navigation")
    need(len(nav["icons"]) == 5, "icon set must have 5 entries")
    control = nav["control"]
    need(control["type"] == "WinOpBtn" and control["role"] == "navigation",
         "nav must be WinOpBtn + role=navigation")
    need(control["face_shape"] == "nav", "nav face shape must be nav")
    tb = control["text_box"]  # 归一化 [x, y, w, h]（不是 rect 的 l/t/r/b）
    need(len(tb) == 4, "nav text_box must be 4 numbers")
    need(0.45 <= tb[1] <= 0.58, "nav text_box must push text into the lower half")
    need(abs(tb[0]) <= 0.01 and abs(tb[2] - 1.0) <= 0.01,
         "nav text_box must span the full width")
    need(0.40 <= tb[3] <= 0.52, "nav text_box height must stay near half the item")
    for i, label in enumerate(nav["labels"]):
        need(isinstance(label, str) and label.strip(), "empty nav label at %d" % i)
    variants = nav["variants"]
    need(set(variants) == {"a", "b"}, "nav must keep exactly two variants (a / b)")
    for key, v in variants.items():
        for slot in ("on_fill", "off_fill", "on_bar", "on_text", "off_text"):
            hex_rgb(v[slot])
        need(v["on_fill"] != v["off_fill"], "nav %s selected state must differ" % key)
        need(v["on_bar"] != v["on_fill"], "nav %s accent bar must differ from the band" % key)
        need(contrast_ratio(v["on_text"], v["on_fill"]) >= 4.5, "nav %s selected text contrast" % key)
        need(contrast_ratio(v["off_text"], v["off_fill"]) >= 4.5, "nav %s idle text contrast" % key)
        need(v["radius"] in (0, 8), "nav %s radius must be 0 or 8" % key)

    # ---- 5b. 历史批次只作复核，不许回流成新默认 ----
    legacy = tokens["legacy"]
    need(legacy["build"] == "build-r7", "legacy build reference drift")
    need(legacy["allowed_for_existing_builds"] is True, "legacy audit path removed")
    need(legacy["forbidden_for_new_pages"] is True, "legacy palette must stay forbidden for new pages")
    for name, value in legacy["button_faces"].items():
        need(faces[name]["fill"] == value,
             "button face %s drifted between the two approved variants" % name)
    for fill, texts in legacy["fills"].items():
        hex_rgb(fill)
        need(isinstance(texts, list) and texts, "legacy fill without text colours: " + fill)
        for text in texts:
            hex_rgb(text)

    # ---- 6. 布局：两套变体都在画布内、互不重叠 ----
    for key, variant in layouts["variants"].items():
        label = "layout " + key
        for name, rect in variant["regions"].items():
            need(inside(rect), "%s region %s out of canvas: %r" % (label, name, rect))
        regions = variant["regions"]
        need(not overlap(regions["header"], regions["nav"], pad=1),
             label + ": header overlaps nav")
        need(not overlap(regions["content"], regions["nav"], pad=1),
             label + ": content overlaps nav")
        need(regions["content"][0] >= regions["nav"][2], label + ": content starts inside nav")
        header_items = variant.get("header_items", {})
        for name, rect in header_items.items():
            need(inside(rect), "%s header item %s out of canvas" % (label, name))
        names = list(header_items)
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                need(not overlap(header_items[names[i]], header_items[names[j]], pad=1),
                     "%s: header items %s / %s overlap" % (label, names[i], names[j]))

        # 导航条目：等距、等高、满幅可点
        navs = variant["nav"]
        items = navs["items"]
        need(len(items) == len(nav["labels"]), label + ": nav item count != 5")
        need(all(inside(r) for r in items), label + ": nav item out of canvas")
        widths = {size(r)[0] for r in items}
        heights = {size(r)[1] for r in items}
        need(len(widths) == 1 and len(heights) == 1, label + ": nav items not uniform")
        w, h = widths.pop(), heights.pop()
        need(w >= 48 and h >= 48, "%s: nav item %dx%d below 48x48" % (label, w, h))
        if navs.get("radius", 0) == 0:
            need(navs["step"] == h, label + ": flush nav bands must have step == item height")
        else:
            need(h <= navs["step"] <= h + 4,
                 label + ": nav step must stay within 4px of the item height")
        for a, b in zip(items, items[1:]):
            need(abs(b[1] - a[1] - navs["step"]) <= 1, label + ": nav pitch drift")
            need(not overlap(a, b, pad=1), label + ": nav items overlap")
        need(items[0][1] >= regions["nav"][1] - 2, label + ": nav starts above its rail")
        need(items[-1][3] <= regions["nav"][3] + 4, label + ": nav runs past the rail")

        # 卡片网格 2x3：按 origin + i*pitch 复算，且不压导航 / 不压底栏
        grid = variant["card_grid"]
        need(grid["rows"] * grid["cols"] == 6, label + ": card grid must be 2x3")
        cells = []
        for i in range(grid["rows"] * grid["cols"]):
            col, row = i % grid["cols"], i // grid["cols"]
            origin = [grid["origin"][0] + col * grid["pitch"][0],
                      grid["origin"][1] + row * grid["pitch"][1]]
            cell = [origin[0], origin[1], origin[0] + grid["size"][0], origin[1] + grid["size"][1]]
            need(inside(cell), "%s: card %d out of canvas: %r" % (label, i, cell))
            need(cell[0] >= regions["content"][0] - 1, "%s: card %d starts before content" % (label, i))
            need(cell[2] <= regions["content"][2] + 1, "%s: card %d ends past content" % (label, i))
            cells.append(cell)
        for i in range(len(cells)):
            for j in range(i + 1, len(cells)):
                need(not overlap(cells[i], cells[j], pad=1),
                     "%s: card %d overlaps card %d" % (label, i, j))
        opbar_top = variant["opbar"]["status_card"][1] if "status_card" in variant["opbar"] \
            else variant["opbar"]["buttons"][0]["rect"][1]
        need(cells[-1][3] <= opbar_top, label + ": cards run into the op bar")

        # 卡内元素必须在卡内
        internals = grid["internals"]
        need(set(internals) == set(tokens["card"]["anatomy"]),
             label + ": card anatomy mismatch")
        for name, off in internals.items():
            need(off[2] <= grid["size"][0] and off[3] <= grid["size"][1],
                 "%s: card internal %s escapes the card" % (label, name))

        # 底栏：5 个等宽按钮，触区 >=48，间距 >=6，右端对齐内容区
        buttons = variant["opbar"]["buttons"]
        need(len(buttons) == 5, label + ": op bar must have 5 buttons")
        need([b["id"] for b in buttons][-1] == "op_alarm_page", label + ": last op button must open alarms")
        widths = {size(b["rect"])[0] for b in buttons}
        heights = {size(b["rect"])[1] for b in buttons}
        need(len(heights) == 1, label + ": op buttons not equal height")
        need(max(widths) - min(widths) <= 3, label + ": op button widths drift")
        need(min(widths) >= 48 and heights.copy().pop() >= 48,
             label + ": op button below 48x48")
        inset = regions["content"][2] - buttons[-1]["rect"][2]
        need(0 <= inset <= 8, label + ": op bar must align to the content edge (inset %d)" % inset)
        for a, b in zip(buttons, buttons[1:]):
            need(b["rect"][0] - a["rect"][2] >= 6, label + ": op button gap too tight")
            need(not overlap(a["rect"], b["rect"], pad=1), label + ": op buttons overlap")
            need(abs(a["rect"][1] - b["rect"][1]) <= 1, label + ": op buttons not on one baseline")
        for b in buttons:
            need(inside(b["rect"]), "%s: op button %s out of canvas" % (label, b["id"]))
            need(b["face"] in faces, "%s: op button %s uses unknown face %s"
                 % (label, b["id"], b["face"]))

        # 已知偏差必须登记，且给出的整改方案要能过 48 触区
        for dev in variant.get("deviations", []):
            need(dev.get("gate") and dev.get("measured") and dev.get("resolved"),
                 label + ": deviation must carry gate / measured / resolved")
            for name, rect in dev["resolved_rects"].items():
                w, h = size(rect)
                need(w >= 48 and h >= 48,
                     "%s: resolved %s is %dx%d, still below 48x48" % (label, name, w, h))

    # ---- 7. 控件映射只落到 15 类原生类型与合法角色 ----
    for name, row in tokens["control_map"].items():
        need(row["type"] in NATIVE_TYPES, "control_map %s uses non-native type %s"
             % (name, row["type"]))
        need(row["role"] in ROLES, "control_map %s uses unknown role %s" % (name, row["role"]))
        raw = row.get("face") or []
        face_list = [raw] if isinstance(raw, str) else list(raw)
        for face in face_list:
            if face in ("nav", "switch", "segment", "lamp", "face"):
                continue
            need(face in faces, "control_map %s references unknown face %s" % (name, face))
    need(tokens["control_map"]["nav item"]["role"] == "navigation", "nav mapping role drift")
    need(tokens["control_map"]["status badge"]["type"] == "TxtBlock", "badge must be TxtBlock (C13)")

    # ---- 8. 来源截图：哈希、字节、像素尺寸逐张复算 ----
    need(len(manifest["screens"]) == 2, "manifest must carry 2 screenshots")
    for row in manifest["screens"]:
        path = SOURCE_DIR / "screens" / row["file"]
        need(path.is_file(), "missing screenshot: " + row["file"])
        need(sha256(path) == row["sha256"], "screenshot hash drift: " + row["file"])
        need(path.stat().st_size == row["bytes"], "screenshot size drift: " + row["file"])
        info = shots.get(row["file"])
        need(info is not None, "cannot decode screenshot: " + row["file"])
        need(list(info["px"]) == list(row["px"]), "screenshot px drift: " + row["file"])

    # ---- 9. 采样点复算：色值与渐变方向 ----
    px = shots["b-manual-page-20261117.png"].get("px_at")
    need(callable(px), "pixel reader unavailable")
    for row in manifest["sampling"]:
        actual = px(*row["at"])
        for got, want in zip(actual, hex_rgb(row["value"])):
            need(abs(got - want) <= TOL, "sample %s at %r = #%02X%02X%02X, expected %s"
                 % (row["purpose"], row["at"], actual[0], actual[1], actual[2], row["value"]))
    top = px(200, 334)
    bottom = px(200, 346)
    need(rel_luminance(top) > rel_luminance(bottom),
         "primary button gradient must run light-top -> dark-bottom")

    # ---- 10. 区域主体色：绿按钮 / 已打开徽章 ----
    dominant = shots["b-manual-page-20261117.png"].get("dominant")
    for row in manifest["region_dominant"]:
        counts = dominant(*row["box"])
        need(counts.get(hex_rgb(row["value"]), 0) >= row["count_min"],
             "dominant colour missing in %r: %s" % (row["box"], row["value"]))

    # ---- 11. 铁律不许被改写 ----
    hard = tokens["rules"]["hard"]
    need(len(hard) >= 10, "hard rules were trimmed")
    joined = "".join(hard)
    for phrase in ("底图零文字", "48x48", "TxtBlock(static)", "bar_", "shape=switch",
                   "浅粉底红字", "WinOpBtn", "sign=img", "不写脚本", "单独改字"):
        need(phrase in joined, "hard rule lost: " + phrase)
    need(tokens["rules"].get("native_acceptance", tokens["native_acceptance"]) == "unverified",
         "rules acceptance overstated")
    return True


# --------------------------------------------------------------------------
# 截图解码与像素读取
# --------------------------------------------------------------------------
def load_shots():
    shots = {}
    try:
        from PIL import Image
    except Exception:  # pragma: no cover - PIL is a hard dependency elsewhere
        return shots
    for row in _manifest()["screens"]:
        path = SOURCE_DIR / "screens" / row["file"]
        if not path.is_file():
            continue
        im = Image.open(path).convert("RGB")
        entry = {"px": list(im.size)}

        def px(x, y, _im=im):
            return _im.getpixel((x, y))

        def dominant(x0, y0, x1, y1, _im=im):
            counts = {}
            for x in range(x0, x1):
                for y in range(y0, y1):
                    counts[_im.getpixel((x, y))] = counts.get(_im.getpixel((x, y)), 0) + 1
            return counts

        entry["px_at"] = px
        entry["dominant"] = dominant
        shots[row["file"]] = entry
    return shots


def _manifest():
    return load(STYLE_DIR / "manual-clearblue-source-manifest.json")


def _assets():
    return (load(STYLE_DIR / "manual-clearblue-tokens.json"),
            load(STYLE_DIR / "manual-clearblue-layouts.json"),
            _manifest())


# --------------------------------------------------------------------------
# 坏样本：每条都必须被拒，否则说明校验有洞
# --------------------------------------------------------------------------
def bad_cases():
    tokens, layouts, manifest = _assets()

    def edit(node, path, value):
        cur = node
        for key in path[:-1]:
            cur = cur[key]
        cur[path[-1]] = value

    return [
        ("canvas widened to 1280x800", tokens, ("canvas", "payload_px"), [1280, 800]),
        ("six nav labels", tokens, ("nav", "labels"), ["a", "b", "c", "d", "e", "f"]),
        ("nav text_box back to full box", tokens, ("nav", "control", "text_box"), [0, 0, 1, 1]),
        ("alarms pulled into the nav", tokens, ("nav", "select_map", "alarms"), 5),
        ("nav item switched to TxtBlock", tokens, ("nav", "control", "type"), "TxtBlock"),
        ("stop face turned into a solid red block", tokens, ("faces", "stop", "fill"), "#C62828"),
        ("switch states collapsed to one", tokens, ("switch", "states"),
         [{"fill": "#E3EAF1", "border": "#B7C6D4", "knob": "#8C9AA8", "arc": 0.0, "label": "手动"}]),
        ("badge mapped to FunBtn", tokens, ("control_map", "status badge", "type"), "FunBtn"),
        ("card grid pushed out of canvas", layouts,
         ("variants", "b-screenshot-20261117", "card_grid", "origin"), [900, 151]),
        ("op button narrowed below 48", layouts,
         ("variants", "a-approved-r7", "opbar", "buttons", 0, "rect"), [536, 542, 570, 590]),
        ("nav step desynchronised from item height", layouts,
         ("variants", "b-screenshot-20261117", "nav", "step"), 90),
        ("deviation resolution still below 48", layouts,
         ("variants", "b-screenshot-20261117", "deviations", 0, "resolved_rects", "btn_start"),
         [14, 129, 96, 165]),
        ("screenshot hash rewritten", manifest, ("screens", 0, "sha256"), "0" * 64),
    ]


def _case_value(case):
    _, root, path, value = case
    cur = copy.deepcopy(root)
    target = cur
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = copy.deepcopy(value)
    return cur


def run():
    items = []

    def item(name, fn, detail=""):
        try:
            info = fn()
            items.append({"item": name, "status": "pass",
                          "detail": detail or (info if isinstance(info, str) else "ok")})
        except (Reject, AssertionError, ValueError, KeyError, TypeError) as exc:
            items.append({"item": name, "status": "fail", "detail": str(exc)})

    tokens, layouts, manifest = _assets()
    shots = load_shots()
    need_shots = item("screenshots decoded", lambda: "%d images" % len(shots))
    item("style assets recomputed",
         lambda: (validate(tokens, layouts, manifest, shots) and
                  "palette %d / faces %d / 2 layout variants / %d screenshots"
                  % (len(tokens["palette"]), len(tokens["faces"]), len(manifest["screens"]))))
    for idx, (name, root, path, value) in enumerate(bad_cases()):
        def check(case=(name, root, path, value)):
            _, r, p, v = case
            toks, lays, man = copy.deepcopy(tokens), copy.deepcopy(layouts), copy.deepcopy(manifest)
            bucket = {SCHEMA_TOKENS: toks, SCHEMA_LAYOUTS: lays, SCHEMA_MANIFEST: man}[r["schema"]]
            target = bucket
            for key in p[:-1]:
                target = target[key]
            target[p[-1]] = copy.deepcopy(v)
            try:
                validate(toks, lays, man, shots)
            except (Reject, AssertionError, ValueError, KeyError, TypeError):
                return "rejected"
            raise Reject("fail-closed gap: %s was accepted" % name)
        item("reject " + name, check)

    failed = sum(1 for r in items if r["status"] == "fail")
    return {
        "schema": "haiwell-manual-clearblue-verification/1.0",
        "status": "pass" if failed == 0 else "fail",
        "passed": len(items) - failed,
        "failed": failed,
        "total": len(items),
        "items": items,
        "native_acceptance": "unverified",
    }


# --------------------------------------------------------------------------
# 可选：对真实项目源做样式合规检查
# --------------------------------------------------------------------------
def check_source(path, allow_legacy=False, page_ids=None):
    src = load(path)
    tokens, layouts, _ = _assets()
    palette = tokens["palette"]
    faces = tokens["faces"]
    allowed = {}
    for f in faces.values():
        allowed.setdefault(f["fill"], set()).add(f["text_color"])
    for v in tokens["nav"]["variants"].values():
        allowed.setdefault(v["on_fill"], set()).add(v["on_text"])
        allowed.setdefault(v["off_fill"], set()).add(v["off_text"])
    # A two-state hand/auto knob is declared in tokens["switch"], not in faces.
    # Its fills are legal library colours; without registering them here every
    # switch would be reported as "面色属于样式库 FAIL" even though the knob is
    # built straight from the library token.
    knob_text = {tokens["palette"]["MUTED"], "#FFFFFF",
                 tokens["palette"]["OK_GREEN"]}
    for st in tokens["switch"]["states"]:
        allowed.setdefault(st["fill"], set()).update(knob_text)
    if allow_legacy:
        for fill, texts in tokens["legacy"]["fills"].items():
            allowed.setdefault(fill, set()).update(texts)
    rows = []

    def ok(cond, label, detail=""):
        rows.append({"item": label, "status": "pass" if cond else "fail", "detail": detail})

    canvas = src.get("canvas", {})
    ok((canvas.get("width"), canvas.get("height")) in {(1024, 600), (1280, 800), (1920, 1080)},
       "canvas 合法分辨率", str(canvas))

    pages = src.get("pages", [])
    if page_ids:
        pages = [p for p in pages if p.get("id") in page_ids]
    else:
        manual = [p for p in pages if "manual" in str(p.get("id", "")).lower()]
        pages = manual or pages
    rows.append({"item": "检查页", "status": "pass",
                 "detail": ", ".join(str(p.get("id")) for p in pages)})
    role_of = {}
    for req in src.get("requirements", []):
        for cid in req.get("component_ids", []):
            role_of[cid] = req.get("role")

    for page in pages:
        comps = page.get("components", [])
        pid = page.get("id")
        navs = [c for c in comps if role_of.get(c["id"]) == "navigation"]
        if navs:
            ok(len(navs) == 5, "%s 导航 5 项" % pid, str(len(navs)))
            for c in navs:
                ok(c["type"] == "WinOpBtn", "%s 导航控件 WinOpBtn" % c["id"], c["type"])
                ok(c.get("image_face", {}).get("shape") == "nav",
                   "%s 导航面 shape=nav" % c["id"], str(c.get("image_face", {}).get("shape")))
                tb = c.get("image_face", {}).get("text_box") or []
                ok(len(tb) == 4 and 0.45 <= tb[1] <= 0.55,
                   "%s 文字压到下半部" % c["id"], str(tb))
                ok(bool(str(c.get("text", "")).strip()), "%s 导航文字非空" % c["id"])
        boards = [c for c in comps if c.get("picture") and c.get("is_part") is False]
        if boards:
            ok(comps[0].get("picture") is not None,
               "%s 底图排在控件之前（C21）" % pid, comps[0].get("id"))
        for c in comps:
            face = c.get("image_face", {}) or {}
            if face.get("fill"):
                ok(face["fill"] in allowed, "%s 面色属于样式库" % c["id"], face["fill"])
                wants = allowed.get(face["fill"], set())
                ok(c.get("text_color") in (None,) or c.get("text_color") in wants,
                   "%s 字色与面配套" % c["id"], str(c.get("text_color")))
                ok(face["fill"] != palette["FAULT"], "%s 未铺大红块" % c["id"], face["fill"])
            if c["type"] in CLICKABLE:
                w, h = size(c["rect"])
                ok(w >= 48 and h >= 48, "%s 触区 >=48x48" % c["id"], "%dx%d" % (w, h))
            ok("bar_" not in c["id"], "%s id 不含过报词 bar_" % c["id"])
            ok(face.get("shape") in (None, "face", "lamp", "switch",
                                     "segment", "nav"),
               "%s shape 合法" % c["id"], str(face.get("shape")))

    failed = sum(1 for r in rows if r["status"] == "fail")
    return {"schema": "haiwell-manual-clearblue-conformance/1.0",
            "source": str(path), "status": "pass" if failed == 0 else "fail",
            "passed": len(rows) - failed, "failed": failed, "total": len(rows),
            "items": rows, "native_acceptance": "unverified"}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", help="项目源 json；给出时追加样式合规检查")
    ap.add_argument("--allow-legacy", action="store_true",
                    help="复核 2026-11-17 第一版定稿（build-r7）时放行其历史色值")
    ap.add_argument("--page", action="append", default=None,
                    help="只检查指定页 id，可重复；缺省为 id 含 manual 的页，没有则查全部")
    ap.add_argument("--json", help="把结果写到该路径")
    args = ap.parse_args()

    result = run()
    if not args.source:
        print("clear-blue 手动样式库：%d 项 → PASS %d / FAIL %d"
              % (result["total"], result["passed"], result["failed"]))
        for row in result["items"]:
            print("  [%s] %-46s %s" % ("PASS" if row["status"] == "pass" else "FAIL",
                                       row["item"], row["detail"]))
        print("结论：%s（native_acceptance: unverified）"
              % ("样式库自洽" if result["status"] == "pass" else "样式库校验失败"))
        if args.json:
            Path(args.json).write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                       encoding="utf-8")
        return 0 if result["status"] == "pass" else 1

    conf = check_source(args.source, allow_legacy=args.allow_legacy, page_ids=args.page)
    print("项目源：%s" % args.source)
    for row in conf["items"]:
        if row["item"] == "检查页":
            print("检查页：%s" % row["detail"])
    print("样式合规：%d 项 → PASS %d / FAIL %d"
          % (conf["total"], conf["passed"], conf["failed"]))
    for row in conf["items"]:
        if row["status"] == "fail":
            print("  FAIL %-40s %s" % (row["item"], row["detail"]))
    print("结论：%s（native_acceptance: unverified）"
          % ("符合 clear-blue 手动样式" if conf["status"] == "pass" else "不符合 clear-blue 手动样式"))
    if args.json:
        Path(args.json).write_text(json.dumps({"library": result, "conformance": conf},
                                              ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if conf["status"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
