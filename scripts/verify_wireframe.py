# -*- coding: utf-8 -*-
"""线稿 / 草稿版（wireframe / draft）基线：本库自检 + 真实项目源合规检查。

两种用法：

    python scripts/verify_wireframe.py                     # 本库自检（正例 + 每条规则一个反例）
    python scripts/verify_wireframe.py --project 项目目录 [--level draft]
                                                           # 查一份真实项目（project.json + assets/）

规则本体在 `assets/design/wireframe/wireframe-rules.json`：14 条机检判据 + 6 条人工看稿项
+ 5 条现场教训。自检用现场合成的正例跑通 14 条，再为每条规则造一个反例证明它 fail-closed，
反例覆盖数与规则数不一致就报错（加规则必须同时加反例，否则闸门会谎报）。

本脚本只读，不改任何文件；合成 fixture 写在系统临时目录并自动清理。
`native_acceptance: unverified` —— 通过只代表「符合线稿口径」，不代表海为端渲染正确。
"""
from __future__ import annotations

import argparse
import copy
import json
import shutil
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
RULES_PATH = SKILL / "assets" / "design" / "wireframe" / "wireframe-rules.json"
SCHEMA = "haiwell-wireframe-rules/1.0"
CANVAS = (1024, 600)
TEXTY = {"TxtBlock", "NumShowIput", "TxtShowIput", "DataShowIput"}
PICTURE_TYPES = {"Shape"}


# --------------------------------------------------------------- 基础工具 --
def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def need(ok, message):
    if not ok:
        raise AssertionError(message)
    return True


def ink_stats(path, tokens):
    """返回 (ink 像素数, 违例像素数, 尺寸)。墨色域：b>=g>=r 且 b-r<=60。

    逐字节读 tobytes()，不用 getdata()：后者在 Pillow 13 已弃用。
    """
    cut = tokens["ink_domain"]["alpha_cutoff"]
    min_ch = tokens["ink_domain"]["min_channel_cutoff"]
    im = Image.open(path).convert("RGBA")
    data = im.tobytes()
    ink = bad = 0
    for i in range(0, len(data), 4):
        r, g, b, a = data[i], data[i + 1], data[i + 2], data[i + 3]
        if a < cut or min(r, g, b) >= min_ch:
            continue
        ink += 1
        if not (b >= g and g >= r and (b - r) <= 60):
            bad += 1
    return ink, bad, im.size


def pictures(source, kinds=None):
    """(component, picture path) —— 只看带 picture 的 Shape。"""
    out = []
    for c in source["pages"][0]["components"]:
        if kinds and c.get("type") not in kinds:
            continue
        if c.get("picture"):
            out.append(c)
    return out


def readout_fit(item, tokens):
    """48px 宽的读数块能放几个字符：n × 0.60 × fs × 1.3333 <= 42px。"""
    r = tokens["readout"]
    fs = float(item.get("font_size") or 0)
    n = len(str(item.get("text", "")))
    return n * r["char_w_factor"] * fs * r["px_per_pt"] <= r["width_budget_px"] + 0.01


# ------------------------------------------------------------------ 检查 --
def inspect(project_dir, rules, level="wireframe"):
    """对一份项目目录跑全部判据，返回 {rule_id: [failure, ...]}（只含失败项）。"""
    project_dir = Path(project_dir)
    tokens = rules["tokens"]
    lv = rules["levels"][level]
    fails = {}

    def fail(rid, msg):
        fails.setdefault(rid, []).append(msg)

    source = load(project_dir / "project.json")
    comps = source["pages"][0]["components"]
    board = next((c for c in comps if c.get("id") == "board"), None)

    # ---- 底图
    base_rel = (board or {}).get("picture")
    base_path = project_dir / base_rel if base_rel else None
    if not base_path or not base_path.is_file():
        fail("W01", "底图文件缺失：%s" % base_rel)
        fail("W14", "board 未指向存在的底图")
    else:
        ink, bad, size = ink_stats(base_path, tokens)
        # W01 尺寸
        if tuple(size) != tuple(tokens["canvas"]):
            fail("W01", "底图 %dx%d，应 %dx%d" % (size[0], size[1], *tokens["canvas"]))
        # W02 墨色域
        ratio = bad / float(ink) if ink else 0.0
        if ratio > tokens["ink_domain"]["base_bad_ratio_max"] + 1e-9:
            fail("W02", "底图 %.2f%% 像素非冷灰蓝（上限 %.1f%%）"
                 % (ratio * 100, tokens["ink_domain"]["base_bad_ratio_max"] * 100))
        # W03 墨量
        ink_ratio = ink / float(size[0] * size[1])
        if ink_ratio > lv["base_ink_ratio_max"] + 1e-9:
            fail("W03", "底图墨量 %.2f%%（%s 上限 %.1f%%）"
                 % (ink_ratio * 100, level, lv["base_ink_ratio_max"] * 100))

    # ---- 件图：墨色域 / 尺寸 == rect / 一一对应
    pics = pictures(source, PICTURE_TYPES)
    referenced = set()
    for c in pics:
        rel = c["picture"]
        if not rel.startswith("assets/parts/"):
            continue
        referenced.add(Path(rel).name)
        p = project_dir / rel
        if not p.is_file():
            fail("W06", "%s 引用的件图不存在：%s" % (c.get("id"), rel))
            continue
        ink, bad, size = ink_stats(p, tokens)
        r = bad / float(ink) if ink else 0.0
        if r > tokens["ink_domain"]["part_bad_ratio_max"] + 1e-9:
            fail("W04", "%s 件图 %.1f%% 像素非冷灰蓝" % (Path(rel).name, r * 100))
        rect = c.get("rect") or [0, 0, 0, 0]
        want = (rect[2] - rect[0], rect[3] - rect[1])
        if tuple(size) != want:
            fail("W05", "%s 件图 %dx%d ≠ rect %dx%d"
                 % (Path(rel).name, size[0], size[1], want[0], want[1]))
    parts_dir = project_dir / "assets" / "parts"
    if parts_dir.is_dir():
        on_disk = {p.name for p in parts_dir.glob("*.png")}
        orphans = sorted(on_disk - referenced)
        if orphans:
            fail("W06", "未引用的件图：%s" % ", ".join(orphans))

    # ---- 预算
    txt = [c for c in comps if c.get("type") == "TxtBlock"]
    if len(txt) > lv["text_budget"]:
        fail("W07", "TxtBlock %d 条（%s 上限 %d）" % (len(txt), level, lv["text_budget"]))
    if len(comps) > lv["control_budget"]:
        fail("W08", "控件 %d 个（%s 上限 %d）" % (len(comps), level, lv["control_budget"]))

    # ---- 读数块
    for c in comps:
        if c.get("type") != "NumShowIput":
            continue
        rect = c.get("rect") or [0, 0, 0, 0]
        w, h = rect[2] - rect[0], rect[3] - rect[1]
        if abs(w - tokens["readout"]["num"]) > 1 or abs(h - tokens["readout"]["num"]) > 1:
            fail("W09", "%s 数值块 %dx%d，应 48x48" % (c.get("id"), w, h))
        if not readout_fit(c, tokens):
            n = len(str(c.get("text", "")))
            fs = c.get("font_size")
            fail("W09", "%s 「%s」%d 字符 @%spt 超 42px 预算（应 ≤ %dpt）"
                 % (c.get("id"), c.get("text"), n, fs,
                    int(tokens["readout"]["width_budget_px"]
                        / (tokens["readout"]["char_w_factor"] * tokens["readout"]["px_per_pt"] * max(1, n)))))
        face = c.get("image_face") or {}
        if str(face.get("border", "")).upper() != str(face.get("fill", "")).upper():
            fail("W09", "%s image_face 边框 %s ≠ 底色 %s（线稿应无框）"
                 % (c.get("id"), face.get("border"), face.get("fill")))

    # ---- 图层顺序
    first_texty = next((i for i, c in enumerate(comps) if c.get("type") in TEXTY), None)
    if first_texty is not None:
        late = [c.get("id") for c in comps[first_texty:]
                if c.get("type") in PICTURE_TYPES and c.get("picture")]
        if late:
            fail("W10", "图片层排在控件之后：%s" % ", ".join(late[:6]))

    # ---- 版面占位（不含 board）
    rects = [c["rect"] for c in comps if c.get("id") != "board" and c.get("rect")]
    if rects:
        top = min(r[1] for r in rects)
        bottom = max(r[3] for r in rects)
        left = min(r[0] for r in rects)
        right = max(r[2] for r in rects)
        gap = tokens["canvas"][1] - bottom
        if top > tokens["bbox"]["top_max"]:
            fail("W11", "最上控件 y=%d，应 ≤ %d" % (top, tokens["bbox"]["top_max"]))
        if not tokens["bbox"]["bottom_gap_min"] <= gap <= tokens["bbox"]["bottom_gap_max"]:
            fail("W11", "底部留白 %dpx，应 %d–%dpx"
                 % (gap, tokens["bbox"]["bottom_gap_min"], tokens["bbox"]["bottom_gap_max"]))
        if left < tokens["bbox"]["side_min"] or \
           tokens["canvas"][0] - right < tokens["bbox"]["side_min"]:
            fail("W11", "左右压边：left=%d right=%d（各需 ≥ %d）"
                 % (left, tokens["canvas"][0] - right, tokens["bbox"]["side_min"]))

    # ---- requirements
    covered = set()
    for req in source.get("requirements", []):
        ids = req.get("component_ids") or []
        if req.get("status") != "deferred" and not ids:
            fail("W12", "%s 是空组（既非 deferred 又没有控件）" % req.get("id"))
        covered.update(ids)
    known = {c.get("id") for c in comps}
    missing = sorted(known - covered)
    if missing:
        fail("W12", "未被任何 requirement 引用：%s" % ", ".join(missing[:6]))
    ghosts = sorted(covered - known)
    if ghosts:
        fail("W12", "requirement 引用了不存在的控件：%s" % ", ".join(ghosts[:6]))

    # ---- 未取证的控件与属性
    bad_types = set(tokens["forbidden"]["types"])
    for c in comps:
        if c.get("type") in bad_types:
            fail("W13", "%s 使用禁用控件 %s" % (c.get("id"), c.get("type")))
        for attr in tokens["forbidden"]["attrs"]:
            if c.get(attr):
                fail("W13", "%s 带禁用属性 %s" % (c.get("id"), attr))

    # ---- 底图控件
    if board:
        rect = board.get("rect") or [0, 0, 0, 0]
        if [rect[2] - rect[0], rect[3] - rect[1]] != list(tokens["canvas"]):
            fail("W14", "board rect %s 未铺满画布" % rect)
        if base_rel and "base" not in Path(base_rel).name:
            fail("W14", "board picture 是 %s，应为 base*.png" % base_rel)
    else:
        fail("W14", "缺少 id=board 的底图控件")
    return fails


# ------------------------------------------------------------- 合成 fixture --
def _draw_base(path, canvas=CANVAS, ink="#55707F", line="#243B4E"):
    im = Image.new("RGBA", canvas, (255, 255, 255, 255))
    d = ImageDraw.Draw(im)
    w, h = canvas
    d.line([(w * 0.14, h * 0.30), (w * 0.86, h * 0.30)], fill=ink, width=4)
    d.line([(w * 0.30, h * 0.30), (w * 0.30, h * 0.86)], fill=ink, width=4)
    d.rectangle([w * 0.18, h * 0.36, w * 0.28, h * 0.60], outline=line, width=2)
    im.save(path, "PNG")


def _draw_part(path, size, ink="#243B4E"):
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle([1, 1, size[0] - 2, size[1] - 2], outline=ink, width=2)
    im.save(path, "PNG")


def build_fixture(root, rules):
    """现场合成一份合规的最小项目：2 件图 + 1 读数 + 2 文字 + 1 灯。"""
    root = Path(root)
    (root / "assets" / "parts").mkdir(parents=True, exist_ok=True)
    _draw_base(root / "assets" / "base.png")
    _draw_part(root / "assets" / "parts" / "tank.png", (100, 190))
    _draw_part(root / "assets" / "parts" / "valve.png", (16, 18))
    comps = [
        {"id": "board", "type": "Shape", "rect": [0, 0, 1024, 600],
         "picture": "assets/base.png", "text": ""},
        {"id": "p_tank", "type": "Shape", "rect": [220, 141, 320, 331],
         "picture": "assets/parts/tank.png", "is_part": True, "text": ""},
        {"id": "v1", "type": "Shape", "rect": [262, 348, 278, 366],
         "picture": "assets/parts/valve.png", "is_part": True, "text": ""},
        {"id": "lt101_rd", "type": "NumShowIput", "rect": [176, 231, 224, 279],
         "text": "1.24", "font_size": 13,
         "image_face": {"fill": "#FFFFFF", "border": "#FFFFFF", "shape": "face"}},
        {"id": "hdr_name", "type": "TxtBlock", "rect": [52, 9, 240, 35],
         "text": "加药装置", "font_size": 15},
        {"id": "t1_tag", "type": "TxtBlock", "rect": [232, 212, 308, 228],
         "text": "T-101", "font_size": 7},
        {"id": "bt_note", "type": "TxtBlock", "rect": [150, 500, 340, 516],
         "text": "线稿", "font_size": 7},
        {"id": "lamp_p1", "type": "BitLamp", "rect": [246, 112, 262, 128],
         "image_face": {"shape": "lamp"}},
    ]
    source = {
        "schema": "haiwell-project/1.0",
        "revision": "fx",
        "canvas": {"width": 1024, "height": 600},
        "pages": [{"id": "overview", "name": "工艺流程", "components": comps}],
        "requirements": [
            {"id": "r01", "page_id": "overview", "role": "static",
             "component_ids": ["hdr_name", "t1_tag", "bt_note"]},
            {"id": "r02", "page_id": "overview", "role": "graphic",
             "component_ids": ["board", "p_tank", "v1"]},
            {"id": "r03", "page_id": "overview", "role": "reading",
             "component_ids": ["lt101_rd"]},
            {"id": "r04", "page_id": "overview", "role": "indicator",
             "component_ids": ["lamp_p1"]},
            {"id": "r05", "page_id": "overview", "role": "reading",
             "status": "deferred", "reason": "趋势曲线未取证"},
        ],
        "native_acceptance": "unverified",
    }
    (root / "project.json").write_text(
        json.dumps(source, ensure_ascii=False, indent=2), encoding="utf-8")
    return source


# ------------------------------------------------------------------ 反例 --
def _mut_canvas(root, rules):
    _draw_base(root / "assets" / "base.png", canvas=(512, 300))
    return "W01"


def _mut_color_base(root, rules):
    p = root / "assets" / "base.png"
    im = Image.open(p).convert("RGBA")
    d = ImageDraw.Draw(im)
    d.rectangle([80, 80, 944, 200], fill=(200, 60, 50, 255))
    im.save(p, "PNG")
    return "W02"


def _mut_dense_base(root, rules):
    p = root / "assets" / "base.png"
    im = Image.open(p).convert("RGBA")
    d = ImageDraw.Draw(im)
    for y in range(40, 580, 4):
        d.line([(140, y), (1000, y)], fill=(85, 112, 127, 255), width=2)
    im.save(p, "PNG")
    return "W03"


def _mut_color_part(root, rules):
    _draw_part(root / "assets" / "parts" / "valve.png", (16, 18), ink="#C0392B")
    return "W04"


def _mut_part_size(root, rules):
    _draw_part(root / "assets" / "parts" / "tank.png", (101, 190))
    return "W05"


def _mut_orphan_part(root, rules):
    _draw_part(root / "assets" / "parts" / "orphan.png", (20, 20))
    return "W06"


def _mut_text_budget(root, rules, source):
    comps = source["pages"][0]["components"]
    for i in range(40):
        comps.append({"id": "extra_txt_%02d" % i, "type": "TxtBlock",
                      "rect": [300, 400 + i, 420, 410 + i], "text": "说明%d" % i,
                      "font_size": 6})
    source["requirements"][0]["component_ids"] += [c["id"] for c in comps[-40:]]
    return "W07"


def _mut_control_budget(root, rules, source):
    comps = source["pages"][0]["components"]
    # 不带 picture 的空 Shape：只压控件总数，不牵动 W05/W06 与内容包围盒
    extra = [{"id": "filler_%02d" % i, "type": "Shape", "rect": [600, 300, 616, 316],
              "text": ""} for i in range(90)]
    comps[1:1] = extra
    source["requirements"][1]["component_ids"] += [c["id"] for c in extra]
    return "W08"


def _mut_readout_font(root, rules, source):
    for c in source["pages"][0]["components"]:
        if c.get("type") == "NumShowIput":
            c["font_size"] = 14
    return "W09"


def _mut_layer_order(root, rules, source):
    comps = source["pages"][0]["components"]
    comps.append({"id": "late_part", "type": "Shape", "rect": [600, 400, 716, 464],
                  "picture": "assets/parts/valve.png", "is_part": True, "text": ""})
    source["requirements"][1]["component_ids"].append("late_part")
    return "W10"


def _mut_bbox(root, rules, source):
    for c in source["pages"][0]["components"]:
        if c.get("id") == "board":
            continue
        r = c["rect"]
        c["rect"] = [r[0], r[1] - 140, r[2], r[3] - 140]
    return "W11"


def _mut_requirements(root, rules, source):
    source["requirements"][2]["component_ids"] = []
    return "W12"


def _mut_forbidden(root, rules, source):
    source["pages"][0]["components"].insert(
        1, {"id": "hw_board", "type": "HWBoard4", "rect": [0, 0, 1024, 600]})
    source["requirements"][1]["component_ids"].append("hw_board")
    return "W13"


def _mut_board(root, rules, source):
    for c in source["pages"][0]["components"]:
        if c.get("id") == "board":
            c["rect"] = [0, 0, 1024, 560]
    return "W14"


BAD_CASES = [
    ("底图尺寸改成 512x300", _mut_canvas),
    ("底图刷一块红色", _mut_color_base),
    ("底图铺满密集横线", _mut_dense_base),
    ("件图改用红色", _mut_color_part),
    ("件图尺寸改成 101x190", _mut_part_size),
    ("多放一张未引用件图", _mut_orphan_part),
    ("文字加到 43 条", _mut_text_budget),
    ("控件加到 98 个", _mut_control_budget),
    ("读数块字号提到 14pt", _mut_readout_font),
    ("图片层挪到控件之后", _mut_layer_order),
    ("整体上移 140px（底部死白）", _mut_bbox),
    ("把一条 requirement 置空", _mut_requirements),
    ("塞一个 HWBoard4", _mut_forbidden),
    ("底图控件改成 1024x560", _mut_board),
]


EXPECT_ORDER = ["W01", "W02", "W03", "W04", "W05", "W06", "W07",
                "W08", "W09", "W10", "W11", "W12", "W13", "W14"]


def bad_cases():
    """(描述, 变异函数, 期望失败的规则 id) —— 一条规则一个反例，顺序即规则顺序。"""
    return [(text, fn, rid) for (text, fn), rid in zip(BAD_CASES, EXPECT_ORDER)]


# ------------------------------------------------------------------ 主流程 --
def run(level="wireframe"):
    try:
        return _run(level)
    except Exception as error:  # 规则库损坏 / fixture 画不出来，都要变成一条可读的 FAIL
        return {"status": "fail", "passed": 0, "total": 1, "failed": 1, "rules": 0,
                "level": level, "native_acceptance": "unverified",
                "items": [{"item": "自检未跑完", "status": "fail",
                           "detail": "%s: %s" % (type(error).__name__, error)}]}


def _run(level="wireframe"):
    rules = load(RULES_PATH)
    need(rules["schema"] == SCHEMA, "规则库 schema 不符：%s" % rules["schema"])
    rule_ids = [r["id"] for r in rules["rules"]]
    need(len(rule_ids) == len(set(rule_ids)), "规则 id 重复")
    need(level in rules["levels"], "未知 level：%s" % level)

    items = []
    tmp = Path(tempfile.mkdtemp(prefix="wireframe-fx-"))
    try:
        # 正例
        root = tmp / "ok"
        root.mkdir()
        build_fixture(root, rules)
        fails = inspect(root, rules, level)
        items.append({
            "item": "正例：合规最小项目",
            "status": "pass" if not fails else "fail",
            "detail": "14 条全过" if not fails else
                      "; ".join("%s %s" % (k, v[0]) for k, v in sorted(fails.items())),
        })

        # 反例：每条规则一个
        expect_order = list(EXPECT_ORDER)
        for idx, (desc, fn) in enumerate(BAD_CASES):
            bad_root = tmp / ("bad%02d" % idx)
            bad_root.mkdir()
            source = build_fixture(bad_root, rules)
            if fn.__code__.co_argcount >= 3:
                rid = fn(bad_root, rules, source)
            else:
                rid = fn(bad_root, rules)
            (bad_root / "project.json").write_text(
                json.dumps(source, ensure_ascii=False, indent=2), encoding="utf-8")
            got = inspect(bad_root, rules, level)
            want = expect_order[idx]
            ok = want in got and rid == want
            items.append({
                "item": "%s %s ← %s" % (want, rules_by_id(rules, want)["name"], desc),
                "status": "pass" if ok else "fail",
                "detail": ("被 %s 拒绝（%d 项）" % (want, len(got[want]))) if ok
                          else "期望 %s 失败，实际失败项 %s" % (want, sorted(got) or "无"),
            })
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    passed = sum(1 for i in items if i["status"] == "pass")
    return {
        "status": "pass" if passed == len(items) else "fail",
        "passed": passed,
        "total": len(items),
        "failed": len(items) - passed,
        "items": items,
        "rules": len(rule_ids),
        "level": level,
        "native_acceptance": rules["native_acceptance"],
    }


def rules_by_id(rules, rid):
    for r in rules["rules"]:
        if r["id"] == rid:
            return r
    raise KeyError(rid)


def check_project(path, level="wireframe"):
    rules = load(RULES_PATH)
    fails = inspect(Path(path), rules, level)
    order = [r["id"] for r in rules["rules"]]
    print("wireframe baseline: %s  level=%s" % (path, level))
    for rid in order:
        r = rules_by_id(rules, rid)
        if rid in fails:
            print("  [FAIL] %s %-24s %s" % (rid, r["name"], "; ".join(fails[rid])))
        else:
            print("  [PASS] %s %s" % (rid, r["name"]))
    print("-" * 78)
    if fails:
        print("FAILED  %d/%d rules violated" % (len(fails), len(order)))
        return 1
    print("PASS  %d/%d rules  native_acceptance: unverified" % (len(order), len(order)))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project", help="项目目录（含 project.json 与 assets/）")
    ap.add_argument("--level", default="wireframe", choices=["wireframe", "draft"],
                    help="线稿档（默认）或草稿档")
    args = ap.parse_args(argv)
    if args.project:
        return check_project(args.project, args.level)
    result = run(args.level)
    for it in result["items"]:
        print("  [%s] %-56s %s" % ("PASS" if it["status"] == "pass" else "FAIL",
                                   it["item"], it["detail"]))
    print("-" * 78)
    print("%s  %d/%d  (%d rules)" % ("ALL_PASS" if result["status"] == "pass" else "FAILED",
                                     result["passed"], result["total"], result["rules"]))
    return 0 if result["status"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
