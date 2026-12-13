# -*- coding: utf-8 -*-
"""Payload-level audit: text ink vs box, and symbol-layer cleanliness.

Two defects kept coming back from the field, and both are invisible in a
browser preview:

1. **Text drawn 1.333x wider than its box.**  Haiwell's ``<textBlock>``
   ``font-size`` is in **points**; the payload canvas is in **CSS pixels**.
   Writing a CSS px value straight into ``font-size`` makes every string 33%
   wider than the rect it was measured against, so neighbouring strings
   collide and single strings spill out of their card.  Measured on a real
   five-page project: 334 of 358 strings were 1.33-1.37x their rect - a
   *constant* ratio, which is the signature of a unit error, not of text that
   happens to be too long.

2. **A dirty symbol layer throws the whole picture away.**  A captured
   template may keep ``<g sign="svg" state-count="0">`` from its capture
   session. ``state-count="0"`` tells the Designer that the layer holds no
   state figure, so it drops the picture entirely and paints a dashed
   placeholder box at the *declared* 100x100 symbol size (it does not apply
   the control matrix, so the box looks several times larger than the
   control and overlaps its neighbours).  2026-11-19 field report: eight IO
   page "force" buttons pasted as eight black dashed boxes.

This module is the gate for both.  It recomputes everything from the files on
disk and never writes to the project source.

    python scripts/payload_audit.py --source 项目/project.json
    python scripts/payload_audit.py --source 项目/project.json --out 项目/audit.json
    python scripts/payload_audit.py --templates assets/templates      # layer scan only

Exit codes: 0 = clean, 3 = warnings only (font missing / template unknown),
1 = overflow, collision or dirty layer found.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "assets" / "templates"

PT = 1.3333          # 1pt (CSS/96dpi) -> px; Haiwell draws font-size as pt
TOL = 2.0            # px of slack before a string counts as overflowing
COLLIDE_TOL = 1.5    # px of overlap before two strings count as colliding

# A caption that is baked into the PNG by image_symbol.render_segment must not
# be measured here: it is pixels, it is not scaled by 1.333, and the native
# caption is intentionally left empty.
_BAKED_SHAPES = {"segment"}

_FONT_CANDIDATES = (
    (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyhbd.ttc"),
    (r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\simhei.ttf"),
    (r"C:\Windows\Fonts\simsun.ttc", r"C:\Windows\Fonts\simsun.ttc"),
    ("/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/PingFang.ttc"),
    ("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
     "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc"),
)

_RESIDUAL = re.compile(r'<g[^>]*sign="svg"[^>]*state-count="(\d+)"')

# Types whose picture travels inside the payload.  A dirty template makes the
# Designer drop it, so these are the ones the gate must stop.
_GRAPHIC_TYPES = {"FunBtn", "WinOpBtn", "BitLamp", "BitSw", "WordLamp", "WordSw",
                  "MutiSw", "NumShowIput", "TxtShowIput", "DataShowIput"}
# BitLamp is exempt on purpose: image_symbol writes one <g sign="img"> per
# state and replaces the whole captured layer, so the residual never reaches
# the payload (verified against a hand-built lamp that runs on site).
_LAYER_SAFE = {"Shape", "TxtBlock", "BitLamp"}
# What to use instead when a template is dirty.
_REPLACEMENT = {"MutiSw": "FunBtn", "BitSw": "FunBtn", "WordSw": "FunBtn",
                "BitLamp": "FunBtn", "WordLamp": "FunBtn"}


# ---------------------------------------------------------------- text ink --
_FONTS = {}


def font_pair():
    """(regular, bold) TrueType paths, or ``None`` when no CJK font exists."""
    if "pair" in _FONTS:
        return _FONTS["pair"]
    pair = None
    for regular, bold in _FONT_CANDIDATES:
        if Path(regular).is_file():
            pair = (regular, bold if Path(bold).is_file() else regular)
            break
    _FONTS["pair"] = pair
    return pair


def _font(size_px, bold=False):
    from PIL import ImageFont
    pair = font_pair()
    if pair is None:
        raise RuntimeError("no CJK font available for ink measurement")
    size_px = max(4, int(round(size_px)))
    key = (size_px, bool(bold))
    if key not in _FONTS:
        _FONTS.clear()
        _FONTS["pair"] = pair
        _FONTS[key] = ImageFont.truetype(pair[1] if bold else pair[0], size_px)
    return _FONTS[key]


def ink(text, font_pt, bold=False):
    """Ink box of ``text`` at a font size expressed in points.

    Returns ``(width, height, bearing_x, bearing_y)`` in px, taken from the
    glyph bounding box (not the advance width) so letterspacing and the
    leading/trailing bearings do not inflate the number.
    """
    f = _font(float(font_pt or 12) * PT, bold)
    x0, y0, x1, y1 = f.getbbox(text or " ")
    return (x1 - x0, y1 - y0, x0, y0)


def text_items(source):
    """Every string the payload will draw, with the box it was laid out for."""
    items = []
    for page in source.get("pages") or []:
        pid = page.get("id")
        for node in page.get("components") or []:
            if not isinstance(node, dict):
                continue
            text = node.get("text")
            if not isinstance(text, str) or not text.strip():
                continue
            if node.get("picture") or node.get("type") == "Shape":
                continue          # picture captions are not drawn as text
            face = node.get("image_face")
            if isinstance(face, dict) and face.get("shape") in _BAKED_SHAPES:
                continue          # two words are baked into the PNG
            rect = node.get("rect")
            if not (isinstance(rect, list) and len(rect) == 4):
                continue
            items.append({
                "page": pid,
                "id": node.get("id"),
                "type": node.get("type"),
                "kind": "caption" if node.get("type") != "TxtBlock" else "text",
                "text": text,
                "rect": [float(v) for v in rect],
                "font_pt": float(node.get("font_size") or 12),
                "bold": bool(node.get("bold")),
                "align": str(node.get("align") or "left").lower(),
            })
    return items


def _align_left(item, width):
    rect = item["rect"]
    box_w = rect[2] - rect[0]
    if item["align"] in ("center", "centre", "middle", "1"):
        return rect[0] + (box_w - width) / 2.0
    if item["align"] in ("right", "end", "2"):
        return rect[2] - width
    return rect[0]


def audit_text(source):
    """Overflow / collision report at the *rendered* (pt x 1.333) size."""
    items = text_items(source)
    if font_pair() is None:
        return {"status": "unavailable", "items": len(items),
                "reason": "no CJK font on this machine; install one and re-run",
                "overflow": [], "collisions": []}

    overflow, boxes = [], []
    for item in items:
        w, h, bx, by = ink(item["text"], item["font_pt"], item["bold"])
        rect = item["rect"]
        box_w, box_h = rect[2] - rect[0], rect[3] - rect[1]
        if w > box_w + TOL:
            overflow.append({"page": item["page"], "id": item["id"],
                             "text": item["text"], "ink": round(w, 1),
                             "box": round(box_w, 1),
                             "over_by": round(w - box_w, 1),
                             "font_pt": item["font_pt"]})
        if h > box_h + TOL:
            overflow.append({"page": item["page"], "id": item["id"],
                             "text": item["text"], "ink_h": round(h, 1),
                             "box_h": round(box_h, 1),
                             "over_by": round(h - box_h, 1),
                             "font_pt": item["font_pt"], "axis": "height"})
        left = _align_left(item, w)
        cy = (rect[1] + rect[3]) / 2.0
        boxes.append({"page": item["page"], "id": item["id"], "kind": item["kind"],
                      "text": item["text"], "box": [left, cy - h / 2.0,
                                                    left + w, cy + h / 2.0]})

    collisions = []
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            if a["page"] != b["page"]:
                continue
            ax0, ay0, ax1, ay1 = a["box"]
            bx0, by0, bx1, by1 = b["box"]
            ox = min(ax1, bx1) - max(ax0, bx0)
            oy = min(ay1, by1) - max(ay0, by0)
            if ox > COLLIDE_TOL and oy > COLLIDE_TOL:
                collisions.append({"page": a["page"],
                                   "a": "%s %r" % (a["id"], a["text"][:18]),
                                   "b": "%s %r" % (b["id"], b["text"][:18]),
                                   "overlap": [round(ox, 1), round(oy, 1)]})

    status = "fail" if (overflow or collisions) else "pass"
    return {"status": status, "items": len(items),
            "font": Path(font_pair()[0]).name,
            "overflow": overflow, "collisions": collisions}


# ------------------------------------------------------------ symbol layers --
def scan_templates(directory=None):
    """``{seq: {type, residual, clean}}`` for every captured template on disk."""
    directory = Path(directory or TEMPLATES)
    out = {}
    if not directory.is_dir():
        return out
    for path in sorted(directory.glob("seq*.svgdata.bin")):
        seq = path.name.split("_", 1)[0]
        raw = path.read_bytes()
        start = raw.find(b'{"Id"')
        if start < 0:
            continue
        try:
            data, _ = json.JSONDecoder().raw_decode(
                raw[start:].decode("utf-8", errors="replace"))
        except ValueError:
            continue
        svg = data.get("Text") or ""
        kind = re.search(r'sym-type="([^"]+)"', svg)
        residual = _RESIDUAL.findall(svg)
        out[seq] = {"type": kind.group(1) if kind else "?",
                    "file": path.name,
                    "residual": len(residual),
                    "values": sorted(set(residual)),
                    "clean": not residual}
    return out


def audit_layers(source, directory=None):
    """Flag every pasted control whose template will lose its picture layer."""
    templates = scan_templates(directory)
    if not templates:
        return {"status": "unavailable", "flagged": [],
                "reason": "no templates found at %s" % (directory or TEMPLATES),
                "dirty_templates": []}
    dirty = {seq: info for seq, info in templates.items() if not info["clean"]}
    flagged = []
    for page in source.get("pages") or []:
        for node in page.get("components") or []:
            if not isinstance(node, dict) or node.get("type") in _LAYER_SAFE:
                continue
            if node.get("type") not in _GRAPHIC_TYPES:
                continue
            seq = str(node.get("template") or "").split(":")[0]
            info = templates.get(seq)
            if info is None or info["clean"]:
                continue
            flagged.append({"page": page.get("id"), "id": node.get("id"),
                            "type": node.get("type"), "template": seq,
                            "residual": info["residual"],
                            "suggest": _REPLACEMENT.get(node.get("type"),
                                                        "FunBtn/WinOpBtn")})
    return {"status": "fail" if flagged else "pass",
            "flagged": flagged,
            "dirty_templates": sorted(dirty),
            "clean_templates": sorted(s for s, i in templates.items() if i["clean"]),
            "scanned": len(templates)}


def audit(source, templates_dir=None):
    layers = audit_layers(source, templates_dir)
    text = audit_text(source)
    statuses = {layers["status"], text["status"]}
    if "fail" in statuses:
        status = "fail"
    elif "unavailable" in statuses:
        status = "warn"
    else:
        status = "pass"
    return {"schema": "haiwell-payload-audit/1.0",
            "native_acceptance": "unverified",
            "status": status,
            "note": "Design-time gate only: the native Designer still has to "
                    "accept the paste. A pass here is NOT a claim that Haiwell "
                    "renders it.",
            "text": text, "layers": layers}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", type=Path, help="haiwell-project/1.0 JSON")
    ap.add_argument("--templates", type=Path, help="template directory override")
    ap.add_argument("--out", type=Path, help="write the full report here")
    ap.add_argument("--json", action="store_true", help="print the raw report")
    args = ap.parse_args(argv)

    if not args.source:
        templates = scan_templates(args.templates)
        dirty = {s: i for s, i in templates.items() if not i["clean"]}
        print("templates scanned: %d, dirty: %d" % (len(templates), len(dirty)))
        for seq, info in sorted(dirty.items()):
            print("  %s %-10s residual=%d values=%s"
                  % (seq, info["type"], info["residual"], info["values"]))
        return 0 if templates else 1

    source = json.loads(Path(args.source).read_text(encoding="utf-8-sig"))
    report = audit(source, args.templates)
    if args.out:
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        text, layers = report["text"], report["layers"]
        print("text   %-11s %d strings, font %s"
              % (text["status"], text["items"], text.get("font", "-")))
        for row in text.get("overflow", [])[:10]:
            print("  OVERFLOW %s/%s %r ink=%s box=%s (+%s)"
                  % (row["page"], row["id"], row["text"][:20], row.get("ink"),
                     row.get("box"), row["over_by"]))
        for row in text.get("collisions", [])[:10]:
            print("  COLLIDE  %s %s vs %s %s"
                  % (row["page"], row["a"], row["b"], row["overlap"]))
        print("layers %-11s %d templates scanned, dirty=%s"
              % (layers["status"], layers.get("scanned", 0),
                 ",".join(layers.get("dirty_templates") or []) or "-"))
        for row in layers.get("flagged", [])[:10]:
            print("  DIRTY    %s/%s(%s on %s) -> use %s"
                  % (row["page"], row["id"], row["type"], row["template"],
                     row["suggest"]))
        print("RESULT", report["status"].upper())
    return 1 if report["status"] == "fail" else 3 if report["status"] == "warn" else 0


if __name__ == "__main__":
    sys.exit(main())
