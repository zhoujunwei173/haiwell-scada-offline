# -*- coding: utf-8 -*-
"""Compose Haiwell svgdata payloads from real captured control templates.

Only string-level substitutions are applied: the original SVG bytes of a
captured native control are preserved verbatim except for the explicitly
logged changes (identity, position, text, colors). No XML re-serialization
is performed, because a serializer would rewrite namespaces, attribute
order and escaped nested JSON strings that Haiwell relies on.

All 15 native control types are kept -- no downgrade to a generic shape.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import uuid
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

from svgdata_codec import decode, encode
import image_symbol

SKILL = Path(__file__).resolve().parent.parent
TPL_DIR = SKILL / "assets" / "templates"
INDEX_FILE = TPL_DIR / "template-index.json"
BOARD_TPL_FILE = TPL_DIR / "board-shape" / "board_shape.svgdata.bin"

# Haiwell keeps every picture it has ever seen as a content-addressed file in
# this cache; ``<image href>`` and ``ListPictureMd5[].PicPath`` both point into it.
IMAGE_CACHE_DIR = Path.home() / "Documents" / "Haiwell Scada" / "Caches" / "ImageCache"
_SYM_NS = uuid.UUID("6f9619ff-8b86-d011-b42d-00c04fc964ff")

_GROUP_OPEN = re.compile(r"<g(?=[\s>])")
_HEX = re.compile(r"#[0-9A-Fa-f]{6}\Z")


def _tag_end(s: str, lt: int) -> int:
    """End of a tag, ignoring '>' inside quoted attribute values."""
    quote = None
    i = lt + 1
    while i < len(s):
        c = s[i]
        if quote:
            if c == quote:
                quote = None
        elif c in ('"', "'"):
            quote = c
        elif c == ">":
            return i
        i += 1
    return len(s) - 1


def split_top_groups(svg: str):
    """Return (root_tag, [group dict]) for every top-level <g sym-type=...>.

    Depth counting is required because a control contains nested <g> nodes.
    Attribute values with escaped JSON are handled by _tag_end.
    """
    root_end = svg.find(">") + 1
    root_tag = svg[:root_end]
    body = svg[root_end:]
    close = body.rfind("</svg>")
    if close >= 0:
        body = body[:close]
    groups, i = [], 0
    while True:
        m = _GROUP_OPEN.search(body, i)
        if not m:
            break
        lt = m.start()
        gt = _tag_end(body, lt)
        opening = body[lt:gt + 1]
        depth = 0 if opening.rstrip().endswith("/>") else 1
        j = gt + 1
        while depth > 0:
            nxt = body.find("<", j)
            if nxt < 0:
                raise ValueError("unbalanced <g> in captured template")
            ng = _tag_end(body, nxt)
            tag = body[nxt:ng + 1]
            if tag.startswith("</g"):
                depth -= 1
            elif _GROUP_OPEN.match(tag) and not tag.rstrip().endswith("/>"):
                depth += 1
            j = ng + 1
        fragment = body[lt:j]
        mt = re.search(r'\ssym-type="([^"]+)"', opening)
        mi = re.search(r'\sid="([^"]+)"', opening)
        mh = re.search(r'\shwkey="([^"]+)"', opening)
        groups.append({
            "type": mt.group(1) if mt else None,
            "id": mi.group(1) if mi else None,
            "hwkey": mh.group(1) if mh else None,
            "fragment": fragment,
            "root_tag": root_tag,
        })
        i = j
    return root_tag, groups


@lru_cache(maxsize=1)
def template_catalog() -> dict:
    """Index every distinct real template by 'seq:group_id' and by type."""
    index = json.loads(INDEX_FILE.read_text(encoding="utf-8"))
    by_key, by_type, files = {}, {}, []
    for row in index["templates"]:
        path = SKILL / row["file"]
        decoded = decode(path.read_bytes())
        root_tag, groups = split_top_groups(decoded["svg"])
        match = re.search(r"seq(\d+)", row["file"])
        seq = match.group(1) if match else str(row["seq"])
        for g in groups:
            if not g["type"] or not g["id"]:
                continue
            item = dict(g)
            item.update({"file": row["file"], "seq": seq,
                         "payload_sha256": row["sha256"], "root_tag": root_tag})
            by_key["seq%s:%s" % (seq, g["id"])] = item
            by_type.setdefault(g["type"], []).append(item)
        files.append(row["file"])
    return {"by_key": by_key, "by_type": by_type, "template_files": files,
            "template_count": len(files)}


def _choose(catalog: dict, key: str, ctype: str) -> dict:
    if key in ("auto", "", None):
        options = catalog["by_type"].get(ctype)
        if not options:
            raise ValueError("no captured template available for native type: " + ctype)
        return options[0]
    item = catalog["by_key"].get(key)
    if not item:
        raise ValueError("unknown template key: " + str(key))
    if item["type"] != ctype:
        raise ValueError("template %s is %s, but component declares %s"
                         % (key, item["type"], ctype))
    return item


def _attr_escape(value: str) -> str:
    return xml_escape(value, {'"': "&quot;", "'": "&apos;"})


# A captured caption lives in several places and all of them are kept in sync:
#   <g sign="text"><textBlock localid="st">参数</textBlock>         <- what is drawn
#   Txt="参数"  (label attribute of the symbol)                     <- editor caption
#   SymbolStateTextConfig -> "0" -> single/zh_0/en_0 -> "t": "参数"  <- what the
#                                                                     editor edits
#   ListSymbolText[].ContentConfig -> "t": "参数"                    <- multi-language
#
# Two escaping levels exist for the same value: the ``symCache`` attribute is
# HTML-escaped *and* JSON-escaped (``\&quot;t\&quot;``), while ``<symdata>`` is
# only JSON-escaped (``\"t\"``). Both are rewritten, otherwise the caption shows
# in the drawing but the property panel keeps the old text.
#
# Two traps proved by real payloads:
#   * TxtBlock ships its first two <textBlock> nodes inside XML comments - a
#     naive "first textBlock" rewrite hits the comment and changes nothing.
#   * Shape / WinOpBtn / WordSw ship the textBlock *self-closing*, so an
#     inner-text-only rewrite finds nothing and the pasted control shows a bare
#     coloured rectangle - exactly what happened to 画面操作按钮.
_TEXT_GROUP = re.compile(r'<g sign="text">', re.S)


def _group_span(s: str, start: int):
    """End index of the <g sign="text"> group beginning at ``start``.

    A non-greedy ``.*?</g>`` is wrong here: label-bearing controls nest further
    <g> nodes inside the text group, so the first ``</g>`` belongs to a child.
    Slicing there duplicates a closing tag and the whole payload stops being
    well-formed XML (caught as "mismatched tag" by the skill self-check).
    """
    pos, depth = start + len('<g sign="text">'), 1
    while depth > 0:
        nclose = s.find("</g>", pos)
        if nclose < 0:
            return None
        nopen = s.find("<g", pos)
        if 0 <= nopen < nclose:
            gt = _tag_end(s, nopen)
            if s[nopen:gt + 1].rstrip().endswith("/>"):
                pos = gt + 1
            else:
                depth += 1
                pos = gt + 1
        else:
            depth -= 1
            pos = nclose + len("</g>")
    return (start, pos)


def _first_live_textblock(s: str, start: int = 0, end: int | None = None):
    """Index of the first <textBlock> that is NOT inside an XML comment.

    TxtBlock ships its first two candidates commented out. Rewriting the first
    match therefore edits a comment and the pasted control keeps the template
    caption - the exact silent failure that made 画面操作按钮 look empty.
    """
    limit = len(s) if end is None else end
    pos = start
    while True:
        i = s.find("<textBlock", pos)
        if i < 0 or i >= limit:
            return None
        opened = s.rfind("<!--", 0, i)
        closed = s.rfind("-->", 0, i)
        if opened > closed:            # inside a comment
            pos = i + 1
            continue
        return i


def _canonical_box(fragment: str):
    """Haiwell's own size for a symbol: the ``<textBlock width height>`` box.

    This - not the drawing's bounding box - is what the editor multiplies by
    the root matrix scale. A BitLamp draws a 205x205 sphere but declares
    100x100, so scaling by 100/205 produced a 49x49 object inside a 100x100
    slot: in the running editor the status bar read "宽:49 高:49" and the lamp
    looked like a small picture stuck in the middle of the card (2026-11-08
    field feedback: "你只是在这几个底图上贴了一个图片"). Everything the
    factory emits (BitSw 120x125 at offset 20,40; WordLamp 120 at -10,-10)
    declares 100x100, so 100x100 slots need scale 1.
    """
    i = _first_live_textblock(fragment)
    if i is None:
        return None
    m = re.search(r"<textBlock\b([^>]*)>", fragment[i:i + 800])
    if not m:
        return None
    w = re.search(r'\swidth="([-\d.]+)"', m.group(1))
    h = re.search(r'\sheight="([-\d.]+)"', m.group(1))
    if not w or not h:
        return None
    try:
        w0, h0 = float(w.group(1)), float(h.group(1))
    except ValueError:
        return None
    return (w0, h0) if w0 > 0 and h0 > 0 else None


def _retag(opening: str, values: dict) -> str:
    """Overwrite the named attributes of one opening tag, keeping the rest."""
    out = opening
    for name, value in values.items():
        if value is None:
            continue
        pattern = r'(\s%s=")[^"]*(")' % re.escape(name)
        if re.search(pattern, out):
            out = re.sub(pattern, lambda m, v=str(value): m.group(1) + v + m.group(2),
                         out, count=1)
        else:
            cut = out.rfind("/>")
            if cut < 0:
                cut = out.rfind(">")
            out = out[:cut] + ' %s="%s"' % (name, value) + out[cut:]
    return out

# key -> (escaping kind, value builder). "str" values are quoted in the JSON,
# "num" values are bare (``"sh": 21.328``).
_STATE_TEXT_KEYS = (("t", "str"), ("s", "str"), ("sh", "num"),
                    ("c", "str"), ("fs", "str"))
_PAIR_DOUBLE = r'(\\&quot;%s\\&quot;\s*:\s*\\&quot;)([^&]*?)(\\&quot;)'
_PAIR_SINGLE = r'(\\"%s\\"\s*:\s*\\")([^"\\]*?)(\\")'
_NUM_DOUBLE = r'(\\&quot;%s\\&quot;\s*:\s*)([\d.]+)'
_NUM_SINGLE = r'(\\"%s\\"\s*:\s*)([\d.]+)'


def _line_height(size: int) -> float:
    """Haiwell keeps ``sh`` (line height) at 1.333x the font size."""
    return round(size * 1.333, 3)


def image_face_png(face: dict, size, state: int | None = None) -> bytes:
    """Render the picture that becomes an ``image_face`` symbol's graphic.

    ``face["states"]`` is a list of per-state overrides (index = state number),
    which is how a bit lamp gets an off picture and an on picture out of one
    declaration. Anything the state does not override (``radius``, ``shape``,
    ``density``) is inherited from the top level.
    """
    spec = dict(face)
    if spec.get("shape") in ("valve_h", "valve_v"):
        st = spec.get("states") or []
        n = 2 if len(st) == 2 else 3
        pngs = _valve_state_pngs(str(spec["shape"]), size, state_count=n)
        idx = int(spec.get("design_state", 0) if state is None else state)
        return pngs[max(0, min(idx, len(pngs) - 1))]
    states = spec.pop("states", None)
    if states:
        if state is None:
            state = 0
        if not 0 <= state < len(states):
            raise ValueError("image_face has no state %d" % state)
        if not isinstance(states[state], dict):
            raise ValueError("image_face state %d must be an object" % state)
        spec.update(states[state])
    arc = spec.get("arc")
    if spec.get("shape") in ("switch", "segment") and arc is None:
        # Off sits left, on sits right; more than two states land on the right.
        # For a segment this means state 0 lights the left cell (手动) and
        # state 1 the right (自动) - the same left/right convention as a knob.
        arc = 0.0 if not state else 1.0
    return image_symbol.render_face(
        size, spec["fill"],
        radius=spec.get("radius", 6),
        border=spec.get("border"),
        shade=spec.get("shade", 0.0),
        density=spec.get("density", 3),
        border_width=spec.get("border_width", 1),
        shape=spec.get("shape", "face"),
        knob=spec.get("knob"),
        arc=arc or 0.0,
        glow=spec.get("glow", 0.55),
        scale=spec.get("scale", 0.70),
        icon=spec.get("icon"),
        icon_color=spec.get("icon_color"),
        bar=spec.get("bar"))


def _scale_face_for_ratio(face: dict, ratio: int) -> dict:
    """Scale pixel-based face geometry (radius, border_width, glow_pad) for HiDPI rendering."""
    if ratio <= 1:
        return face
    scaled = dict(face)
    for key in ("radius", "border_width", "glow_pad"):
        if key in scaled and isinstance(scaled[key], (int, float)):
            scaled[key] = scaled[key] * ratio
    if isinstance(scaled.get("states"), list):
        new_states = []
        for st in scaled["states"]:
            if isinstance(st, dict):
                st2 = dict(st)
                for key in ("radius", "border_width", "glow_pad"):
                    if key in st2 and isinstance(st2[key], (int, float)):
                        st2[key] = st2[key] * ratio
                new_states.append(st2)
            else:
                new_states.append(st)
        scaled["states"] = new_states
    return scaled


def _transparent_png_bytes(w: int, h: int) -> bytes:
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGBA", (max(1, int(w)), max(1, int(h))), (0, 0, 0, 0)).save(buf, format="PNG")
    return buf.getvalue()


def _valve_state_pngs(shape: str, size, state_count: int = 3) -> list:
    """Render modern 3D flanged electric valve PNGs.

    3-state WordLamp default (bit_cmb / num):
      0 = idle / neither open nor closed (metallic slate gray + 45 deg bar)
      1 = open in position (emerald green + pass-through bar)
      2 = closed in position (alert red + perpendicular block bar)
    Legacy 2-state BitLamp fallback (state_count == 2):
      0 = closed red, 1 = open green
    """
    import io
    from PIL import Image
    vdir = SKILL / "assets" / "design" / "style-3d-twin" / "valves"
    w, h = max(1, int(round(size[0]))), max(1, int(round(size[1])))
    if state_count == 2:
        fnames = (f"{shape}_closed_red.png", f"{shape}_open_green.png")
    else:
        fnames = (f"{shape}_idle_gray.png", f"{shape}_open_green.png", f"{shape}_closed_red.png")
    out = []
    for fname in fnames:
        im = Image.open(vdir / fname).convert("RGBA")
        scale = min(w / max(1, im.width), h / max(1, im.height))
        nw, nh = max(1, int(round(im.width * scale))), max(1, int(round(im.height * scale)))
        resized = im.resize((nw, nh), Image.LANCZOS)
        canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        canvas.alpha_composite(resized, ((w - nw) // 2, (h - nh) // 2))
        buf = io.BytesIO()
        canvas.save(buf, format="PNG")
        out.append(buf.getvalue())
    return out


def image_face_pngs(face: dict, size, ratio: int = 1) -> list:
    """One picture per declared state (a single picture for a plain face)."""
    if face.get("shape") in ("valve_h", "valve_v"):
        st = face.get("states") or []
        n = 2 if len(st) == 2 else 3
        return _valve_state_pngs(str(face["shape"]), size, state_count=n)
    states = face.get("states") or []
    if not states:
        return [image_face_png(face, size)]
    return [image_face_png(face, size, i) for i in range(len(states))]


#: Vertical centring token, spelled exactly as the native application ships it.
#: Across the 21 captures, ``<textBlock>`` carries either no ``vertical-align``
#: at all (39 boxes, all top-aligned) or the misspelled ``milldle`` (6 boxes, all
#: anchored centre). Writing the correct English ``middle`` produced a token the
#: renderer does not know, so pasted captions sat at the top of their box and the
#: operator reported "粘贴板里面的文字没有居中显示" on the 2026-11-12 四传感器
#: paste. Fidelity beats spelling here: copy the native string.
_V_ALIGN_CENTER = "milldle"


def _text_block(width, height, text, size, color, align, bold):
    """One clean <textBlock>. Rebuilt because the captured one is commented out."""
    return ('<textBlock localid="at" x="0" y="0" width="%d" height="%d" '
            'fill="#778899" stroke="none" text-color="%s" fill-opacity="0" '
            'text-anchor="%s" vertical-align="%s" font-family="宋体" fonten="SimSun" '
            'font-size="%d" sh="%s" wrap="nowrap" font-weight="%s" font-style="normal" '
            'text-decoration="normal">%s</textBlock>'
            % (width, height, color, align, _V_ALIGN_CENTER, size,
               _line_height(size), "bold" if bold else "normal",
               xml_escape(text)))


# The captured template typesets in 宋体 / SimSun. Every delivered base picture
# is drawn with 微软雅黑, which is both narrower and the shape the operator has
# already reviewed on screen. Pasting 宋体 made neighbours collide: on the
# 2026-11-08 paste the title "加药装置" grew right into "DOSING UNIT".
# The family lives in TWO places - the <textBlock> attributes and every
# language entry of SymbolStateTextConfig - so both are written.
_FONT_FAMILY = "微软雅黑"
_FONT_FAMILY_EN = "Microsoft YaHei"


def _apply_text(fragment: str, text: str, size=None, color=None,
                align=None, bold=False, box=None,
                family=_FONT_FAMILY, family_en=_FONT_FAMILY_EN):
    """Write a caption where the native control actually keeps it.

    When the control owns a ``<g sign="text">`` group (TxtBlock and every
    label-bearing native type) that group is rebuilt from scratch: the captured
    copy carries commented-out candidates, and rewriting only a comment is a
    silent no-op. Font size / colour / alignment are written at the same time,
    because they live on the same node.
    """
    changes = []
    json_safe = text.replace("\\", "\\\\").replace('"', '\\"')
    variants = (xml_escape(text), _attr_escape(json_safe), xml_escape(json_safe))

    group = _TEXT_GROUP.search(fragment)
    span = _group_span(fragment, group.start()) if group else None
    position = _first_live_textblock(fragment, group.start(), span[1]) if span else None
    if group and span and position is not None:
        # Keep the group's own nesting (a label-bearing control may wrap the
        # text block in transforms). Only the textBlock element is rewritten.
        gt = _tag_end(fragment, position)
        opening = fragment[position:gt + 1]
        self_closing = opening.rstrip().endswith("/>")
        cur = {}
        for name in ("width", "height", "font-size", "text-color", "text-anchor"):
            found = re.search(r'\s%s="([^"]*)"' % name, opening)
            cur[name] = found.group(1) if found else None
        width = (box[0] if box else int(float(cur["width"] or 60)))
        height = (box[1] if box else int(float(cur["height"] or 24)))
        size = int(size or cur["font-size"] or 16)
        color = color or cur["text-color"] or "black"
        align = align or cur["text-anchor"] or "left"
        if align not in ("left", "center", "right"):
            align = "left"
        new_open = _retag(opening, {
            "width": width, "height": height, "font-size": size,
            "sh": _line_height(size), "text-color": color, "text-anchor": align,
            "vertical-align": _V_ALIGN_CENTER,
            "font-family": family, "fonten": family_en,
            "font-weight": "bold" if bold else "normal"})
        if self_closing:
            # <textBlock .../> becomes <textBlock ...>text</textBlock>
            opened = new_open.rstrip()
            if opened.endswith("/>"):
                opened = opened[:-2].rstrip() + ">"
            fragment = (fragment[:position] + opened + xml_escape(text)
                        + "</textBlock>" + fragment[gt + 1:])
        else:
            close = fragment.find("</textBlock>", gt + 1)
            if close < 0:
                raise ValueError("unclosed <textBlock> in captured template")
            fragment = (fragment[:position] + new_open + xml_escape(text)
                        + fragment[close:])
        changes.append({"op": "text_block", "count": 1, "to": text,
                        "font_size": size, "color": color, "align": align,
                        "bold": bool(bold), "box": [width, height],
                        "self_closing": self_closing})
    else:
        m = re.search(r"<textBlock\b([^>]*?)(/?)>", fragment)
        if m:
            if m.group(2) == "/":
                fragment = (fragment[:m.start()] + "<textBlock%s>%s</textBlock>"
                            % (m.group(1), variants[0]) + fragment[m.end():])
                changes.append({"op": "textBlock", "count": 1, "to": text,
                                "form": "self-closing"})
            else:
                close = fragment.find("</textBlock>", m.end())
                if close != -1:
                    fragment = fragment[:m.end()] + variants[0] + fragment[close:]
                    changes.append({"op": "textBlock", "count": 1, "to": text})

    # State / language copies. Only write size, colour and weight when asked,
    # so non-text controls keep every other template value untouched.
    #
    # Each key carries two payloads because the two containers escape
    # differently: inside the ``symCache`` *attribute* an ``&`` or ``"`` must
    # become an entity, while inside ``<symdata>`` (a text node) only the XML
    # entities are needed. Sending the attribute form to both - or neither -
    # produced "invalid token" the first time a caption contained ``&``
    # (``P&ID · 单元 2100``), which killed the whole payload at XML parse time.
    attr_safe = _attr_escape(json_safe)
    text_safe = xml_escape(json_safe)
    values = {"t": (("str", attr_safe), ("str", text_safe)),
              "f": (("str", _attr_escape(family)), ("str", xml_escape(family))),
              "fe": (("str", _attr_escape(family_en)), ("str", xml_escape(family_en))),
              "fs": (("str", "Bold" if bold else "Regular"),
                     ("str", "Bold" if bold else "Regular"))}
    if size:
        values["s"] = (("str", str(int(size))), ("str", str(int(size))))
        values["sh"] = (("num", str(_line_height(int(size)))),
                        ("num", str(_line_height(int(size)))))
    if color and _HEX.fullmatch(color):
        values["c"] = (("str", color), ("str", color))
    for key, ((kind_attr, value_attr), (kind_text, value_text)) in values.items():
        if key in ("fs", "s", "sh", "c") and not (size or (color and _HEX.fullmatch(color))):
            continue
        total = 0
        for pattern, value, has_tail in (
                ((_NUM_DOUBLE if kind_attr == "num" else _PAIR_DOUBLE) % key,
                 value_attr, kind_attr != "num"),
                ((_NUM_SINGLE if kind_text == "num" else _PAIR_SINGLE) % key,
                 value_text, kind_text != "num")):
            replacement = ((lambda mm, v=value: mm.group(1) + v + mm.group(3))
                           if has_tail else
                           (lambda mm, v=value: mm.group(1) + v))
            fragment, n = re.subn(pattern, replacement, fragment)
            total += n
        if total:
            changes.append({"op": "state_" + key, "count": total, "to": value_attr})

    fragment, n = re.subn(r'(Txt=")([^"]*)(")',
                          lambda mm: mm.group(1) + _attr_escape(text) + mm.group(3),
                          fragment, count=1)
    if n:
        changes.append({"op": "label_attr", "count": n, "to": text})
    # The control's root tag carries the same colour as the svg text: every
    # capture that has ``TxtColor`` keeps it in lockstep with the drawing
    # (seq000012 ``black`` + ``#000000``, seq000093 ``black`` + ``black``,
    # seq000024 ``white`` + ``white``). Only the drawing was being rewritten,
    # so a navy-on-white table cell still reported ``TxtColor="white"`` in the
    # property panel - the two disagreed and the operator could not tell which
    # one the runtime honours. Rewrite it when a colour was actually asked for;
    # controls without the attribute (FunBtn, WinOpBtn, BitLamp) are untouched.
    if color and _HEX.fullmatch(color):
        fragment, n = re.subn(r'\bTxtColor="[^"]*"', 'TxtColor="%s"' % color.upper(),
                              fragment)
        if n:
            changes.append({"op": "txt_color_attr", "count": n, "to": color.upper()})
    return fragment, changes


@lru_cache(maxsize=1)
def board_template() -> dict:
    """Real captured picture control: ``Shape`` + ``<image md5file href>``.

    ``HWBoard4`` cannot carry a picture. Its ``<image localid="HWBoard4Change"
    name="HWPicture">`` node has neither ``md5file`` nor ``href``, so no matter
    what ``HWPicture`` is set to, Haiwell paints the built-in placeholder
    (grey rect + two hills + red dot). Verified 2026-11-08 with four variants:
    HWPicture=md5, HWPicture=filename, ListPictureMd5 with inline base64, and
    ``<image xlink:href="data:...">`` -- all four still showed the placeholder.

    This template was copied out of the designer after setting a picture by
    hand (``assets/templates/board-shape/board_shape.svgdata.bin``). Only the
    identity, the geometry and the four picture-registration fields are
    rewritten; every other byte is the captured original.
    """
    raw = BOARD_TPL_FILE.read_bytes()
    info = decode(raw)
    root_tag, groups = split_top_groups(info["svg"])
    if len(groups) != 1 or groups[0]["type"] != "Shape":
        raise ValueError("board template must hold exactly one Shape control")
    # The sample was copied from a 1280x800 window; every delivered page is
    # 1024x600, so normalise the root tag to match the rest of the payload.
    root_tag = re.sub(r'(<svg[^>]*\swidth=")\d+("[^>]*\sheight=")\d+(")',
                      lambda m: "%s1024%s600%s" % (m.group(1), m.group(2), m.group(3)),
                      root_tag, count=1)
    fragment = groups[0]["fragment"]
    match = re.search(r'<image\b[^>]*\smd5file="([0-9a-f]{32})"', fragment)
    if not match:
        raise ValueError("board template is missing <image md5file=...>")
    href = re.search(r'<image\b[^>]*\shref="([^"]*)"', fragment)
    cache_dir = None
    if href:
        cache_dir = href.group(1).rsplit("\\", 1)[0] if "\\" in href.group(1) else None
    return {
        "fragment": fragment,
        "root_tag": root_tag,
        "id": groups[0]["id"],
        "hwkey": groups[0]["hwkey"],
        "md5": match.group(1),
        "cache_dir": cache_dir,
        "payload_sha256": hashlib.sha256(raw).hexdigest(),
    }


def adapt_board(comp: dict, asset_root, ordinal: int):
    """Render a board picture through the Shape template (see board_template).

    Four rewrites, all logged: identity, ``transform``/sizes to the component
    rect, the picture's md5 + cache path, and the base64 payload used by
    ``ListPictureMd5[].SourcePicture``. ``SymbolId``/``SymbolGroupId`` are
    derived from the md5 so several page boards never alias each other.
    """
    meta = board_template()
    if asset_root is None:
        raise ValueError("board picture needs an asset root (--asset-root)")
    root = Path(asset_root).resolve()
    rel = str(comp["picture"]).replace("\\", "/").lstrip("/")
    png_path = (root / rel).resolve()
    png_path.relative_to(root)
    if not png_path.is_file():
        raise ValueError("board picture not found: %s" % rel)
    png = png_path.read_bytes()
    md5 = hashlib.md5(png).hexdigest()
    b64 = base64.b64encode(png).decode("ascii")

    fragment, changes = meta["fragment"], []
    new_id = comp["id"]
    suffix = meta["hwkey"].rsplit("_", 1)[-1] if meta["hwkey"] else str(500 + ordinal)
    new_hwkey = "%s_%s" % (new_id, suffix)
    # hwkey first: it contains the id, so the short rule would corrupt it.
    if meta["hwkey"] and meta["hwkey"] != new_hwkey:
        fragment = fragment.replace(meta["hwkey"], new_hwkey)
        changes.append({"op": "hwkey", "from": meta["hwkey"], "to": new_hwkey})
    if meta["id"] and meta["id"] != new_id:
        fragment = fragment.replace(meta["id"], new_id)
        changes.append({"op": "id", "from": meta["id"], "to": new_id})

    x0, y0, x1, y1 = comp["rect"]
    width, height = x1 - x0, y1 - y0
    fragment, n = re.subn(r'transform="matrix\([^"]*\)"',
                          'transform="matrix(1,0,0,1,%d,%d)"' % (x0, y0),
                          fragment, count=1)
    if not n:
        raise ValueError("board template lost its matrix transform")
    changes.append({"op": "transform", "to": [x0, y0], "scale": 1.0})
    for sig in ('image localid="si"', 'textBlock localid="st"'):
        pattern = r'(<%s[^>]*?\swidth=")(\d+)(")([^>]*?\sheight=")(\d+)(")' % sig
        fragment, n = re.subn(
            pattern,
            lambda m: "%s%d%s%s%d%s" % (m.group(1), width, m.group(3),
                                        m.group(4), height, m.group(6)),
            fragment, count=1)
        if not n:
            raise ValueError("board template lost its <%s> size" % sig.split()[0])
    changes.append({"op": "size", "to": [width, height]})

    old_md5 = meta["md5"]
    if md5 != old_md5:
        fragment = fragment.replace(old_md5, md5)
        changes.append({"op": "pic_md5", "from": old_md5, "to": md5})

    # Cache directory differs between machines; keep href (plain) and PicPath
    # (JSON-escaped, therefore doubled backslashes) in sync.
    cache_file = IMAGE_CACHE_DIR / md5
    new_dir_plain = str(IMAGE_CACHE_DIR)
    if meta["cache_dir"] and meta["cache_dir"] != new_dir_plain:
        fragment = fragment.replace(meta["cache_dir"], new_dir_plain)
        fragment = fragment.replace(meta["cache_dir"].replace("\\", "\\\\"),
                                    new_dir_plain.replace("\\", "\\\\"))
        changes.append({"op": "cache_dir", "from": meta["cache_dir"], "to": new_dir_plain})

    cache_written = False
    if not cache_file.is_file():
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_bytes(png)
        cache_written = True
    changes.append({"op": "cache_file", "path": str(cache_file),
                    "written": cache_written})

    fragment, n = re.subn(r'("PicFileName":\s*")[^"]*(")',
                          lambda m: m.group(1) + png_path.name + m.group(2),
                          fragment, count=1)
    if not n:
        raise ValueError("board template lost PicFileName")
    changes.append({"op": "pic_file_name", "to": png_path.name})

    fragment, n = re.subn(r'("SourcePicture":\s*")[^"]*(")',
                          lambda m: m.group(1) + b64 + m.group(2), fragment, count=1)
    if not n:
        raise ValueError("board template lost SourcePicture")
    changes.append({"op": "source_picture", "chars": len(b64)})

    sym_id = uuid.uuid5(_SYM_NS, "sym:" + md5).hex
    grp_id = uuid.uuid5(_SYM_NS, "grp:" + md5).hex
    for old_guid in set(re.findall(r'"SymbolId":"([0-9a-f]{32})"', fragment)):
        fragment = fragment.replace(old_guid, sym_id)
    for old_guid in set(re.findall(r'"SymbolGroupId":"([0-9a-f]{32})"', fragment)):
        fragment = fragment.replace(old_guid, grp_id)
    changes.append({"op": "symbol_ids", "symbol_id": sym_id, "group_id": grp_id})

    return fragment, changes


_DRAWN = re.compile(r"<(circle|ellipse|rect|line|image)\b([^>]*)>")


def _num(attrs: str, name: str, default=None):
    m = re.search(r'\s%s="([-\d.]+)"' % name, attrs)
    return float(m.group(1)) if m else default


def _content_bbox(fragment: str):
    """Bounding box of what the control actually draws.

    Haiwell records no explicit width/height for a symbol: a pasted control is
    as big as its drawing. To drop a captured control into a differently sized
    slot the drawing has to be measured. Comments are stripped first because a
    couple of templates carry sample shapes inside `<!-- -->`.

    A captured fragment starts at the control's own <g>; it has no <svg> root
    (that root is added by compose), so measure from the first group.
    """
    g0 = fragment.find("<g")
    if g0 < 0:
        return None
    gt = _tag_end(fragment, g0)
    stop = fragment.find("<symdata", gt)
    body = fragment[gt + 1: stop if stop > 0 else len(fragment)]
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    xs, ys = [], []
    for m in _DRAWN.finditer(body):
        tag, attrs = m.group(1), m.group(2)
        if tag == "circle":
            cx, cy, r = _num(attrs, "cx", 0), _num(attrs, "cy", 0), _num(attrs, "r", 0)
            xs += [cx - r, cx + r]
            ys += [cy - r, cy + r]
        elif tag == "ellipse":
            cx, cy = _num(attrs, "cx", 0), _num(attrs, "cy", 0)
            rx, ry = _num(attrs, "rx", 0), _num(attrs, "ry", 0)
            xs += [cx - rx, cx + rx]
            ys += [cy - ry, cy + ry]
        elif tag == "rect":
            x, y = _num(attrs, "x", 0), _num(attrs, "y", 0)
            xs += [x, x + (_num(attrs, "width", 0) or 0)]
            ys += [y, y + (_num(attrs, "height", 0) or 0)]
        elif tag == "line":
            xs += [_num(attrs, "x1", 0), _num(attrs, "x2", 0)]
            ys += [_num(attrs, "y1", 0), _num(attrs, "y2", 0)]
        elif tag == "image":
            x, y = _num(attrs, "x", 0), _num(attrs, "y", 0)
            w, h = _num(attrs, "width"), _num(attrs, "height")
            if w and h:
                xs += [x, x + w]
                ys += [y, y + h]
    if not xs or not ys:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


#: Native symbols whose face is a plain rectangle: rewrite the body to the slot
#: instead of scaling the symbol to fit inside it.
#:
#: ``place_root`` keeps the aspect ratio (``k = min(sx, sy)``) because a lamp is
#: a circle and must stay round, and because a symbol captured at 200x200 inside
#: a 100x100 slot must not spill over its neighbours. Applied to a rectangle
#: face that rule is wrong: a 196x52 button was drawn as a 52x52 square and its
#: 16px caption came out at 8px, so the operator reported "底部4个功能按钮没有
#: 文字显示" on the 2026-11-12 四传感器 paste. The five types below carry
#: nothing but two <rect> and a <textBlock> (verified across the 21 captures),
#: so the body can be rewritten to the slot exactly - which is also what
#: dragging the control wider does inside Haiwell itself.
_STRETCH_TYPES = frozenset({"FunBtn", "WinOpBtn", "NumShowIput",
                           "TxtShowIput", "DataShowIput"})

# Complex controls (a whole table / log / trend drawn by a host control class)
# are NOT proportionally scaled by the Designer: a real project instance of
# ``HWAlarmTableControlNew`` sits at ``matrix(1.138167,0,0,0.660241,160,232)``
# - 1.138 x against 0.660 y. Using min(sx, sy) like a lamp leaves a 57px gap on
# the right of an 869x461 slot. These types therefore scale each axis on its
# own. Keep the list explicit: applying free scaling to a lamp would squash the
# circle into an ellipse.
_FREE_SCALE_TYPES = frozenset({"HWAlarmTableControlNew"})


def stretch_body(fragment: str, rect, text_inset: float = 0.0):
    """Resize a rectangle-only symbol body to ``rect`` without a matrix scale.

    ``x``/``y``/``width``/``height`` of every <rect> are multiplied by
    ``sx``/``sy``; ``rx``/``ry`` are left untouched so a 7px corner stays 7px
    rather than becoming an ellipse. The live ``<textBlock>`` box is resized to
    the slot, while the *font size* is never scaled - scaling it is what made
    the captions unreadable in the first place.

    ``text_inset`` keeps a right-aligned value off the 1px frame: the caption
    box is inset on both sides, so a digit column lands ``text_inset`` px inside
    the border instead of sitting on top of it. Centred text is unaffected
    (both margins shrink equally).
    """
    canon = _canonical_box(fragment)
    if not canon:
        return fragment, None
    sx = (rect[2] - rect[0]) / float(canon[0])
    sy = (rect[3] - rect[1]) / float(canon[1])
    if abs(sx - 1.0) < 0.01 and abs(sy - 1.0) < 0.01 and not text_inset:
        return fragment, None

    # Only the drawing region is rewritten; <symdata> is the control's JSON
    # state blob and must stay byte-identical or the paste loses its config.
    cut = fragment.find("<symdata")
    head, tail = (fragment, "") if cut < 0 else (fragment[:cut], fragment[cut:])

    def resize(match):
        tag = match.group(0)
        for name, factor in (("x", sx), ("y", sy), ("width", sx), ("height", sy)):
            found = re.search(r'\s%s="([-\d.]+)"' % name, tag)
            if found:
                tag = _set_attr(tag, name, _short(float(found.group(1)) * factor))
        return tag

    head = re.sub(r"<rect\b[^>]*/>", resize, head)

    # The caption box declares the symbol size, so it has to follow the body;
    # _apply_text rewrites it again right after with the same numbers.
    position = _first_live_textblock(head)
    if position is not None:
        end = _tag_end(head, position)
        inset = max(0.0, float(text_inset or 0.0))
        head = (head[:position]
                + _retag(head[position:end + 1],
                         {"x": inset,
                          "width": max(8.0, rect[2] - rect[0] - 2 * inset),
                          "height": rect[3] - rect[1]})
                + head[end + 1:])
    return head + tail, {"op": "stretch_body", "count": 1,
                         "sx": round(sx, 4), "sy": round(sy, 4),
                         "canonical": [round(canon[0], 1), round(canon[1], 1)],
                         "text_inset": round(float(text_inset or 0.0), 2)}


def place_root(fragment: str, rect, scale_to_rect: bool = True,
               free: bool = False):
    """Rewrite the *outer* <g> transform so the control lands on ``rect``.

    The earlier version keyed off `'transform="matrix(' in fragment`, which is
    wrong for BitLamp / BitSw / MutiSw / Shape: those templates carry one
    `matrix` on an inner element *plus* the real `translate` on the root <g>.
    The matrix branch then rewrote the inner element and left the root at the
    capture coordinates, so every lamp of a page stacked on one point
    (399,103) instead of sitting in its slot (2026-11-08 field feedback:
    "这几个还是只有底图"). Only the root tag may be touched here.

    Scaling is expressed as `matrix(k,0,0,k,ox,oy)` because that is exactly how
    Haiwell itself records a resized control (TxtBlock ships matrix(2.58,...)).

    ``k`` is measured against the symbol's declared box (``_canonical_box``),
    never against the drawing extent. Measured in the running editor: a lamp
    scaled by 100/205 was reported as 宽:49 高:49 and rendered as a small sphere
    floating in its 100x100 card, which the operator read as "a picture pasted
    onto the background". With k = 100/100 = 1 the symbol fills its slot.
    """
    g0 = fragment.find("<g")
    if g0 < 0:
        return fragment, None
    start = g0
    end = _tag_end(fragment, start)
    tag = fragment[start:end + 1]
    existing = re.search(r'\stransform="([^"]*)"', tag)

    baked = 1.0
    if existing:
        mm = re.match(r"matrix\(\s*([-\d.]+)\s*,", existing.group(1))
        if mm:
            baked = float(mm.group(1)) or 1.0

    target_w = rect[2] - rect[0]
    target_h = rect[3] - rect[1]
    canon = _canonical_box(fragment)
    box = _content_bbox(fragment)
    k = 1.0
    kx = ky = 1.0
    if free:
        # Two independent factors. ``baked`` divides out whatever scale the
        # template itself carries, so the finished control measures exactly
        # target_w x target_h in symbol space.
        base = canon or ((box[2] - box[0], box[3] - box[1]) if box else None)
        if scale_to_rect and base and base[0] > 0 and base[1] > 0:
            kx = target_w / (base[0] * abs(baked))
            ky = target_h / (base[1] * abs(baked))
            for v in (kx, ky):
                if abs(v - 1.0) < 0.002:
                    pass
    elif scale_to_rect and baked == 1.0 and canon:
        k = min(target_w / canon[0], target_h / canon[1])
        if abs(k - 1.0) < 0.02:          # a 2% mismatch is not worth rescaling
            k = 1.0
    elif scale_to_rect and baked == 1.0 and box:
        # No declared box (a plain drawing): fall back to the drawn extent.
        w0, h0 = box[2] - box[0], box[3] - box[1]
        if w0 > 0 and h0 > 0:
            k = min(target_w / w0, target_h / h0)
            if abs(k - 1.0) < 0.02:
                k = 1.0

    # The editor normalises the drawing into the declared box, so the box -
    # not the ink - is anchored on the rect origin. No bbox subtraction here:
    # with scale 1 it would shift the symbol by the template's own padding
    # (BitSw ink starts at 20,40) and push it out of its slot.
    if free:
        new_tf = "matrix(%s,0,0,%s,%d,%d)" % (round(kx, 4), round(ky, 4),
                                             rect[0], rect[1])
    else:
        new_tf = "matrix(%s,0,0,%s,%d,%d)" % (round(k, 4), round(k, 4),
                                             rect[0], rect[1])

    if existing:
        new_tag = tag[:existing.start()] + ' transform="%s"' % new_tf + tag[existing.end():]
    else:
        cut = len(tag) - 1
        new_tag = tag[:cut].rstrip() + ' transform="%s"' % new_tf + tag[cut:]
    fragment = fragment[:start] + new_tag + fragment[end + 1:]

    change = {"op": "transform_root", "count": 1, "to": [rect[0], rect[1]]}
    if free and (kx != 1.0 or ky != 1.0):
        base = canon or (box[2] - box[0], box[3] - box[1])
        change.update({"scale": [round(kx, 4), round(ky, 4)],
                       "canonical": [round(base[0], 1), round(base[1], 1)],
                       "target": [target_w, target_h]})
    elif k != 1.0:
        change.update({"scale": round(k, 4),
                       "canonical": [round(canon[0], 1), round(canon[1], 1)] if canon
                       else [round(box[2] - box[0], 1), round(box[3] - box[1], 1)],
                       "target": [target_w, target_h]})
    return fragment, change


_FRAME_DEFAULTS = {"color": "#D8E2EF", "width": 1, "radius": 6, "inner": "#FFFFFF"}


# --------------------------------------------------------------------------
# Native table controls (alarm table / history report)
#
# A real project instance at 1024x600 carries, on its root <g>:
#   sym-type="HWAlarmTableControlNew" v="0.2"
#   HwTableStyle='{"BorderColorHexStr":"#33404E", ... "HeaderFontSize":16,
#                  "InnerFontSize":14, ...}'
# and inside <g localid="HWAlarmTable"> a design-time snapshot of the grid:
# 5 rects (outer frame / fill / active tab / body / header band), 13 lines
# (4 column separators + 8 row separators + 1 header underline) and 14 texts.
#
# The snapshot is exactly the style JSON painted out, one rect per colour
# role. Changing the JSON alone would leave the snapshot showing the old
# colours until the host control repaints, so both are written here. Roles are
# matched by geometry, never by attribute value: four different roles share
# "#000000" in the default theme, and a value-based replace would recolour the
# header text whenever the border changed.
# --------------------------------------------------------------------------

_RECT_ROLES = (
    # (expected x, y, w, h, style key) - drawn order in the snapshot
    (0, 0, "BorderColorHexStr"),
    (1, 1, "FillColorHexStr"),
    (3, 3, "TitleBackColorHexStr"),
    (3, 53, "FillColorHexStr"),
    (3, 53, "HeaderColorHexStr"),
)

# HWAlarmContent keys, in the order the control shows them.
_TABLE_COLUMNS = ("AlarmTime", "AlarmValue", "AlarmText",
                  "AlarmType", "VarFullName", "ConfirmTime")


def _attr_unescape(text: str) -> str:
    """Undo the entity escaping Haiwell puts inside a JSON-in-attribute.

    A real instance stores ``HWAlarmContent`` as::

        {&#xD;&#xA;  &quot;AlarmTime&quot;: &quot;10&quot;, ... }

    - quotes as ``&quot;`` and the line breaks as *numeric* entities. Feeding
    that straight to ``json.loads`` raises "Expecting property name enclosed in
    double quotes: line 1 column 2". ``&amp;`` must be expanded last, or
    ``&amp;quot;`` would turn into a quote that was never escaped.
    """
    for entity, char in (("&quot;", '"'), ("&apos;", "'"),
                         ("&lt;", "<"), ("&gt;", ">"),
                         ("&#xD;", ""), ("&#xA;", ""),
                         ("&#13;", ""), ("&#10;", "")):
        text = text.replace(entity, char)
    return text.replace("&amp;", "&")


def _attr_escape_json(text: str) -> str:
    """Inverse of :func:`_attr_unescape`, minus the cosmetic line breaks."""
    return text.replace("&", "&amp;").replace('"', "&quot;")


def apply_table_columns(fragment: str, columns: dict):
    """Rewrite HWAlarmContent - the list of columns and their relative widths.

    Values are the control's own strings ("10" = ten units), not pixels: the
    host divides the slot width by their sum. Keeping them as text is what the
    Designer writes back when the operator edits 报警内容 in the property grid.

    The same table ships **three** times inside one control, and the Designer
    reads the newer two:

    ==========================================  ============================
    ``HWAlarmContent="{...}"``                  legacy / renderer
    ``<NewHWAlarmContent><item InputCharas>``    property-grid child collection
    ``NewHWAlarmContentItems="[{...}]"``         JSON mirror of the same items
    ==========================================  ============================

    Writing only the attribute left the property grid showing the factory
    10/8/20/12/15/10 while the canvas showed 16/7/20/10/14/10 - and the next
    edit in Designer would write the defaults back over the delivery
    (2026-11-21).
    """
    match = re.search(r'\sHWAlarmContent="([^"]*)"', fragment)
    if not match:
        raise ValueError("template carries no HWAlarmContent attribute")
    current = json.loads(_attr_unescape(match.group(1)))
    for key, value in (columns or {}).items():
        if key not in _TABLE_COLUMNS:
            raise ValueError("unknown alarm column: " + str(key))
        if value is None:
            continue
        current[key] = str(value)
    encoded = _attr_escape_json(
        json.dumps(current, separators=(",", ":"), ensure_ascii=False))
    fragment = (fragment[:match.start(1)] + encoded + fragment[match.end(1):])

    widths = {k: str(v) for k, v in current.items() if v is not None}
    synced = ["HWAlarmContent"]

    # --- 2) the child collection the property grid edits ---------------------
    def _sync_items(block):
        def fix(tag_match):
            tag = tag_match.group(0)
            key = re.search(r'AlarmKey="([^"]*)"', tag)
            if key is None or key.group(1) not in widths:
                return tag
            want = 'InputCharas="%s"' % widths[key.group(1)]
            if re.search(r'InputCharas="[^"]*"', tag):
                return re.sub(r'InputCharas="[^"]*"', want, tag)
            return tag.replace("<item", "<item " + want, 1)
        return re.sub(r"<item\b[^>]*/>", fix, block)

    block = re.search(r"(<NewHWAlarmContent\b[^>]*>)(.*?)(</NewHWAlarmContent>)",
                      fragment, re.S)
    if block:
        fragment = (fragment[:block.start(2)] + _sync_items(block.group(2))
                    + fragment[block.end(2):])
        synced.append("NewHWAlarmContent")

    # --- 3) the JSON mirror of those items -----------------------------------
    mirror = re.search(r'\sNewHWAlarmContentItems="([^"]*)"', fragment)
    if mirror:
        items = json.loads(_attr_unescape(mirror.group(1)))
        if not isinstance(items, list):
            raise ValueError("NewHWAlarmContentItems is not a list")
        for item in items:
            key = item.get("AlarmKey")
            if key in widths:
                item["InputCharas"] = widths[key]
        fragment = (fragment[:mirror.start(1)]
                    + _attr_escape_json(json.dumps(items, separators=(",", ":"),
                                                   ensure_ascii=False))
                    + fragment[mirror.end(1):])
        synced.append("NewHWAlarmContentItems")

    return fragment, {"op": "table_columns", "to": current, "paths": synced}


def _style_hex(value):
    text = str(value or "").strip()
    return text if re.fullmatch(r"#[0-9A-Fa-f]{6}", text) else None


def apply_table_style(fragment: str, style: dict):
    """Merge ``style`` into HwTableStyle and repaint the snapshot to match."""
    match = re.search(r'\sHwTableStyle="([^"]*)"', fragment)
    if not match:
        raise ValueError("template carries no HwTableStyle attribute")
    before = json.loads(_attr_unescape(match.group(1)))
    after = dict(before)
    for key, value in (style or {}).items():
        if value is None:
            continue
        after[key] = value
    # Every colour role ships twice in the real payload: a plain key and a
    # ``*HexStr`` twin, both holding "#RRGGBB" (a live instance from a project
    # windowDocument has BorderColor == BorderColorHexStr == "#33404E"). Write
    # both or the appearance dialog and the drawing disagree.
    for key in list(after):
        if not key.endswith("HexStr"):
            continue
        plain = key[:-6]
        if plain in after and _style_hex(after[key]):
            after[plain] = after[key]
    encoded = _attr_escape_json(
        json.dumps(after, separators=(",", ":"), ensure_ascii=False))
    fragment = (fragment[:match.start(1)] + encoded + fragment[match.end(1):])

    changes = []

    # --- rects, in draw order ------------------------------------------------
    rects = list(re.finditer(r"<rect\b[^>]*/>", fragment))
    for idx, m in enumerate(rects[:len(_RECT_ROLES)]):
        tag = m.group(0)
        want_x, want_y, key = _RECT_ROLES[idx]
        got = _num(tag, "x", -1), _num(tag, "y", -1)
        if abs(got[0] - want_x) > 1.5 or abs(got[1] - want_y) > 1.5:
            continue
        colour = _style_hex(after.get(key))
        if not colour:
            continue
        new_tag = re.sub(r'fill="[^"]*"', 'fill="%s"' % colour, tag, count=1)
        if idx == 2:  # the active tab also keeps a 1px outline
            edge = _style_hex(after.get("TitleBorderColorHexStr"))
            if edge:
                new_tag = re.sub(r'stroke="[^"]*"', 'stroke="%s"' % edge,
                                 new_tag, count=1)
        if new_tag != tag:
            fragment = fragment.replace(tag, new_tag, 1)
            changes.append({"op": "table_rect", "role": key, "to": colour})

    # --- separator lines -----------------------------------------------------
    colour = _style_hex(after.get("LineColorHexStr"))
    if colour:
        n = 0
        for m in list(re.finditer(r"<line\b[^>]*/>", fragment)):
            tag = m.group(0)
            new_tag = re.sub(r'stroke="[^"]*"', 'stroke="%s"' % colour, tag, count=1)
            if new_tag != tag:
                fragment = fragment.replace(tag, new_tag, 1)
                n += 1
        if n:
            changes.append({"op": "table_lines", "count": n, "to": colour})

    # --- texts, by row band --------------------------------------------------
    # The snapshot has three bands: tab captions (y=38), the header row
    # (y=88) and two sample data rows (y=140 alarming / y=191 confirmed).
    header_size = after.get("HeaderFontSize")
    inner_size = after.get("InnerFontSize")
    head_txt = _style_hex(after.get("HeaderTxtColorHexStr"))
    tab_txt = _style_hex(after.get("TitleTxtColorHexStr")) or head_txt
    body_txt = _style_hex(after.get("TxtColorHexStr"))
    alarm_txt = _style_hex(after.get("HwAlarmingColor"))
    confirm_txt = _style_hex(after.get("HwAlarmConfirmColor"))
    # The two row colours are root attributes (HwAlarmingColor / HwAlarmConfirmColor),
    # not members of HwTableStyle - a live instance carries
    # HwAlarmingColor="#FF0000" on the <g> while the snapshot paints #FF6B6B.
    # Read them off the root tag, and rewrite the attributes when the caller
    # supplies new ones, otherwise only the snapshot would change.
    root_start = fragment.find("<g")
    root_tag = fragment[root_start:_tag_end(fragment, root_start) + 1]
    def _root_hex(name):
        found = re.search(r'\s%s="([^"]*)"' % name, root_tag)
        return _style_hex(found.group(1)) if found else None
    old_alarm = _root_hex("HwAlarmingColor")
    old_confirm = _root_hex("HwAlarmConfirmColor")
    for name, new_value in (("HwAlarmingColor", alarm_txt),
                            ("HwAlarmConfirmColor", confirm_txt)):
        if new_value and new_value.upper() != (_root_hex(name) or "").upper():
            root_tag = re.sub(r'(\s%s=")[^"]*(")' % name,
                              lambda m, v=new_value: m.group(1) + v + m.group(2),
                              root_tag, count=1)
            fragment = fragment[:root_start] + root_tag + fragment[
                _tag_end(fragment, root_start) + 1:]
    for m in list(re.finditer(r"<text\b[^>]*>[^<]*</text>", fragment)):
        tag = m.group(0)
        y = _num(tag, "y", -1)
        fill = (re.search(r'fill="([^"]*)"', tag) or [None, ""])[1]
        cap = re.search(r"font-size=\"([^\"]*)\"", tag)
        new_tag = tag
        if y >= 0 and y < 60:
            if tab_txt:
                new_tag = re.sub(r'fill="[^"]*"', 'fill="%s"' % tab_txt, new_tag, count=1)
        elif y < 110:
            if head_txt:
                new_tag = re.sub(r'fill="[^"]*"', 'fill="%s"' % head_txt, new_tag, count=1)
            if header_size:
                new_tag = re.sub(r'font-size="[^"]*"', 'font-size="%s"' % header_size,
                                 new_tag, count=1)
        else:
            target = body_txt
            if old_alarm and str(fill).upper() == old_alarm.upper():
                target = alarm_txt or body_txt
            elif old_confirm and str(fill).upper() == old_confirm.upper():
                target = confirm_txt or body_txt
            if target:
                new_tag = re.sub(r'fill="[^"]*"', 'fill="%s"' % target, new_tag, count=1)
            if inner_size:
                new_tag = re.sub(r'font-size="[^"]*"', 'font-size="%s"' % inner_size,
                                 new_tag, count=1)
        if new_tag != tag:
            fragment = fragment.replace(tag, new_tag, 1)
    changes.append({"op": "table_style", "keys": sorted(style or {}),
                    "from": before, "to": after})
    return fragment, changes


def _short(value):
    """Shortest exact decimal for an SVG attribute (6.0 -> "6", 1.5 -> "1.5")."""
    text = ("%.3f" % float(value)).rstrip("0").rstrip(".")
    return text if text not in ("", "-") else "0"


def _set_attr(tag: str, name: str, value: str):
    pattern = re.compile(r'\s%s="[^"]*"' % re.escape(name))
    if pattern.search(tag):
        return pattern.sub(' %s="%s"' % (name, value), tag, count=1)
    close = tag.rfind("/>")
    if close < 0:
        return tag
    return tag[:close].rstrip() + ' %s="%s" />' % (name, value)


def _face_fill(fragment: str):
    """Return the fill of the symbol's face rect (the first one under sign="svg")."""
    anchor = fragment.find('sign="svg"')
    if anchor < 0:
        return None
    match = re.search(r"<rect\b[^>]*/>", fragment[anchor:])
    if not match:
        return None
    found = re.search(r'\sfill="(#[0-9A-Fa-f]{6})"', match.group(0))
    return found.group(1).upper() if found else None


def _hw_state_colors(fragment: str):
    """Unique ``HWBackColor`` literals in capture order: state 0, then state 1."""
    seen = []
    for match in re.finditer(r"HWBackColor[^#]{0,40}?(#[0-9A-Fa-f]{6})", fragment):
        value = match.group(1).upper()
        if value not in seen:
            seen.append(value)
    return seen


def apply_hw_backcolor(fragment: str, states: dict):
    """Repaint *both* symbol states, in the svg face and in ``symdata``.

    Haiwell keeps a control's background in two places: the captured
    ``<rect fill>`` paints the design-time face, and
    ``SymbolGroupDisplayConfig.HWBackColor`` paints the same face again at
    runtime, once per state. A stacked ``frame`` rect only reaches the first
    one, so a value box that looked like card colour in the editor came back
    in the template's original hue after the paste - the operator saw a green
    slab where a readout should be (2026-11-12 field report: "背景颜色运行后
    显示不对"). Both spots hold the same literal, so replacing the literal
    keeps them identical by construction; nothing is redrawn and no symbol
    geometry moves.
    """
    targets = [str(states["0"]).upper(), str(states["1"]).upper()]
    current = _hw_state_colors(fragment)
    face = _face_fill(fragment)
    if not current:
        raise ValueError("symbol has no HWBackColor to repaint")
    if face and face not in current:
        # The face is the design-time truth; if it disagrees with the first
        # capture literal, repaint it as state 0 rather than trusting order.
        current.insert(0, face)
    changes = 0
    for old, new in zip(current[:2], targets):
        if old.lower() == new.lower():
            continue
        fragment, count = re.compile(re.escape(old), re.I).subn(new, fragment)
        changes += count
    if _face_fill(fragment) != targets[0]:
        raise ValueError("face rect did not take the state-0 background")
    # Compare *sets* of literals, not the raw pair: a static readout cell has no
    # state transition, so both states legitimately carry the same fill, and
    # ``_hw_state_colors`` de-duplicates. Comparing the de-duplicated list with
    # the undeduplicated ``targets`` rejected every same-colour cell as "state 1
    # missing" (2026-11-21, native alarm table). Distinct colours still have to
    # appear in capture order, so a half-applied repaint is still caught.
    if _hw_state_colors(fragment) != list(dict.fromkeys(targets)):
        raise ValueError("symdata did not take both state backgrounds")
    return fragment, {"op": "hw_backcolor", "count": changes, "states": targets}


def _apply_frame(fragment: str, frame: dict):
    """Draw a real border *inside* the symbol by nesting two filled rects.

    Haiwell's own symbol library never expresses a border with SVG stroke:
    all 48 rect/path/circle elements across the captured templates ship with
    ``stroke="none"``, and ``stroke-width`` does not occur once. Writing a
    stroke would therefore bet on a renderer path that no shipped symbol has
    ever exercised - it might be honoured, or silently ignored, and the
    operator would only find out after pasting.

    Two stacked fills use exactly the machinery the templates already prove
    (a lamp sphere, a button face): an outer rect in the border colour with an
    inner rect in the card colour inset by the border width. Because they are
    geometry rather than CSS, they travel inside the symbol's svg payload, so
    the border is present in the design view, after a paste, and after the
    control is dragged or resized - unlike a background painted on the board,
    which any opaque fill would cover.

    ``width`` and ``radius`` are symbol units, the same units as the declared
    100x100 box, so the border scales with the control exactly as the drawing
    does.
    """
    cfg = dict(_FRAME_DEFAULTS)
    for key, value in (frame or {}).items():
        if value is not None:
            cfg[key] = value
    border = float(cfg["width"])
    radius = float(cfg["radius"])
    if border <= 0:
        raise ValueError("frame width must be > 0")

    anchor = fragment.find('sign="svg"')
    if anchor < 0:
        return fragment, []
    head, tail = fragment[:anchor], fragment[anchor:]
    match = re.search(r"<rect\b[^>]*/>", tail)
    if not match:
        return fragment, []
    tag = match.group(0)
    geometry = {}
    for name in ("x", "y", "rx", "ry", "width", "height"):
        found = re.search(r'\s%s="([-\d.]+)"' % name, tag)
        if found:
            geometry[name] = float(found.group(1))
    if "width" not in geometry or "height" not in geometry:
        return fragment, []
    width, height = geometry["width"], geometry["height"]
    x0, y0 = geometry.get("x", 0.0), geometry.get("y", 0.0)
    if width <= 2 * border or height <= 2 * border:
        raise ValueError("frame is too wide for a %gx%g symbol" % (width, height))

    inner_radius = max(0.0, radius - border)
    outer = _set_attr(tag, "rx", _short(radius))
    outer = _set_attr(outer, "ry", _short(radius))
    outer = _set_attr(outer, "fill", cfg["color"])
    inner = ('<rect x="%s" y="%s" rx="%s" ry="%s" width="%s" height="%s" '
             'stroke="none" fill="%s" />'
             % (_short(x0 + border), _short(y0 + border), _short(inner_radius),
                _short(inner_radius), _short(width - 2 * border),
                _short(height - 2 * border), cfg["inner"]))
    tail = tail[:match.start()] + outer + inner + tail[match.end():]
    change = {"op": "frame", "count": 1, "color": cfg["color"],
              "width": border, "radius": radius, "inner": cfg["inner"]}
    return head + tail, [change]


def adapt(fragment: str, comp: dict, meta: dict, ordinal: int):
    """Apply minimal, fully logged substitutions to one captured control."""
    if meta.get("type") == "HWCursor12":
        # Cursor 9 keeps its own adapter: its symbol box *is* the single rect in
        # the fragment, so place_root would rescale instead of resize, and its
        # fill lives in three escaped copies plus a groove/fill pair of
        # same-named attributes. Everything about that is in cursor9_factory.
        import cursor9_factory
        return cursor9_factory.adapt_cursor(fragment, comp, meta, ordinal)

    changes = []
    old_id, old_hwkey = meta["id"], meta["hwkey"]
    new_id = comp["id"]
    suffix = old_hwkey.rsplit("_", 1)[-1] if old_hwkey and "_" in old_hwkey else str(500 + ordinal)
    new_hwkey = "%s_%s" % (new_id, suffix)

    # Replace the longer hwkey first so the shorter id cannot corrupt it.
    if old_hwkey and old_hwkey != new_hwkey:
        count = fragment.count(old_hwkey)
        fragment = fragment.replace(old_hwkey, new_hwkey)
        changes.append({"op": "hwkey", "count": count, "from": old_hwkey, "to": new_hwkey})
    if old_id and old_id != new_id:
        count = fragment.count(old_id)
        fragment = fragment.replace(old_id, new_id)
        changes.append({"op": "id", "count": count, "from": old_id, "to": new_id})

    rect = comp["rect"]
    width, height = rect[2] - rect[0], rect[3] - rect[1]

    # TxtBlock keeps scale 1: _apply_text rewrites the textBlock box to the real
    # pixel size, which only lines up when the outer matrix is identity. A
    # rectangle-face control (button / numeric field) is stretched the same way
    # - body rewritten, matrix identity - otherwise min(sx, sy) turns a 196x52
    # button into a 52x52 square with an 8px caption. Everything else is scaled
    # into the slot - a lamp captured at 200x200 inside a 100x100 slot would
    # otherwise spill over its neighbours.
    stretch = meta["type"] in _STRETCH_TYPES
    text_inset = max(0.0, float(comp.get("text_inset") or 0.0))
    face = comp.get("image_face")
    if face:
        # Self-contained image symbol: the graphic is a PNG we render, so the
        # runtime never has to resolve a library symbol by HWButton id (which is
        # what made the panel show an empty hole after the paste - "运行后图源
        # 丢了"). Everything else about the control stays native; only the face
        # changes from a placeholder rect to an <image> plus a real picture.
        if comp.get("frame") or comp.get("hw_backcolor"):
            raise ValueError("image_face replaces frame/hw_backcolor: " + new_id)
        face = dict(face)
        use = comp.get("font_size") or 12
        # The picture is drawn in the slot's own pixel box and the root matrix is
        # left at identity. That is the same rule the stretched face types
        # follow, and it is what keeps a lamp inside its card: rendering the
        # sphere in symbol space (205px) and letting place_root scale it by
        # 100/205 produced a 49x49 dot floating in a 100x100 slot - the
        # 2026-11-08 complaint "你只是在这几个底图上贴了一个图片".
        #
        # A lamp is the exception to "box = slot": its symbol box has to hug the
        # disc. Drawing a 26px lamp inside a 48x38 box left 10px of transparent
        # margin on each side, so the operator saw a small circle floating in a
        # big frame - "矩形框太大了，图形大小是正确的" (2026-11-12). The box is
        # therefore the disc plus the halo margin, centred in the slot.
        box = (width, height)
        place = rect
        # ``layered`` (one <g sign="img"> per state) is a lamp-only drawing
        # form, taken from the clipboard sample that runs correctly. Every
        # other image_face control keeps its captured <g sign="svg"> wrapper;
        # BitSw still carries both pictures and state metadata -
        # the 2026-11-12 report "你只能改指示灯，现在界面运行后都乱了" was this
        # fix leaking into buttons and value boxes.
        is_lamp = face.get("shape") == "lamp"
        is_valve = face.get("shape") in ("valve_h", "valve_v")
        layered = is_lamp or is_valve
        if is_lamp:
            disc = min(width, height) * float(face.get("scale", 0.70))
            margin = float(face.get("glow_pad", 3.0))
            side = max(6, int(round(disc + 2 * margin)))
            box = (side, side)
            face["scale"] = round(disc / side, 4)
            for row in face.get("states") or []:
                if isinstance(row, dict):
                    row.pop("scale", None)
            fx = rect[0] + (width - side) / 2.0
            fy = rect[1] + (height - side) / 2.0
            place = [fx, fy, fx + side, fy + side]
        # Render 2x HD state skins (matching offline .hwdev pixel_ratio=2) while
        # keeping symbol-space box 1:1 in screen pixels.
        skin_ratio = 2
        hd_box = (max(1, int(round(box[0] * skin_ratio))),
                  max(1, int(round(box[1] * skin_ratio))))
        hd_face = _scale_face_for_ratio(face, skin_ratio)
        pngs = image_face_pngs(hd_face, hd_box)
        if comp.get("off_transparent") and len(pngs) >= 2:
            # State 0 = 100% transparent (invisible when var == 0); State 1 = active color (e.g. yellow fault)
            pngs = [_transparent_png_bytes(hd_box[0], hd_box[1])] + list(pngs[1:])
        fragment, info = image_symbol.convert(
            fragment, states=pngs,
            text=comp.get("text"),
            text_color=comp.get("text_color"),
            font_size=comp.get("font_size"),
            line_height=_line_height(use),
            size=box,
            family=_FONT_FAMILY, family_en=_FONT_FAMILY_EN,
            # A lamp that is lit on the finished screen has to land lit: the
            # drawing layer hides the other states and shows this one.
            design_state=int(face.get("design_state") or 0),
            # A lamp's textBlock has to match the picture box, or the symbol's
            # declared size (what the editor multiplies by the root matrix) and
            # the drawing disagree - that mismatch is what made a native lamp
            # read as "a picture stuck in the middle of the card".
            fit_text=True,
            # Lamp-only: per-state <g sign="img"> layers. See the note above.
            layered=layered,
            # Optional sub-region for the caption (e.g. lower half of a nav
            # button whose icon sits above). None keeps full-box centring.
            text_box=face.get("text_box"),
            store=not comp.get("image_face", {}).get("no_store"))
        changes.append({"op": "image_face", "count": len(pngs),
                        "pic_md5": info["pic_md5"],
                        "pic_md5s": info["pic_md5s"],
                        "states": info["states"],
                        "size": info["size"],
                        "box": [round(v, 1) for v in box],
                        "op_id": info["group_id"]})
        # StCt on the control element is how many state figures the Designer
        # "选择图形" dialog lists. The captured FunBtn template hard-codes
        # StCt="1"; copying it for a two-picture switch left the editor showing
        # only figure 0 even though symdata carried states 0/1 (field report
        # 2026-11-18: "还是只有0"). Native two-state samples carry StCt equal
        # to their state count (BitLamp/BitSw 2, MutiSw 3). Rewrite it from the
        # actual picture count; single-picture controls stay at the template
        # value so the 30 plain buttons are untouched.
        if len(pngs) >= 2:
            fragment, st_n = re.subn(r'\bStCt="\d+"',
                                     'StCt="%d"' % len(pngs), fragment)
            changes.append({"op": "state_count", "count": st_n,
                            "value": len(pngs)})
        if meta["type"] == "WordLamp":
            show_type = comp.get("show_type") or ("bit_cmb" if is_valve else None)
            if show_type:
                fragment, show_n = re.subn(r'\bShowType="[^"]*"',
                                           'ShowType="%s"' % show_type, fragment)
                changes.append({"op": "wordlamp_show_type", "count": show_n,
                                "value": str(show_type)})
            design_st = max(0, min(int(face.get("design_state") or 0), max(0, len(pngs) - 1)))
            fragment, sp_n = re.subn(r'\bSpcfSt="[^"]*"',
                                     'SpcfSt="%d"' % design_st, fragment)
            if sp_n:
                changes.append({"op": "wordlamp_spcf_st", "count": sp_n,
                                "value": design_st})
        # The captured <textBlock> is self-closing: the label lives in the
        # element body, which only _apply_text writes. Skipping it left every
        # button and every readout blank - a solid face with no caption.
        if comp.get("text") is not None:
            # Honour an optional caption sub-region (e.g. lower half of a nav
            # button with an icon above) so this second text write cannot undo
            # the text_box placement image_symbol.convert just applied.
            face_tb = face.get("text_box")
            text_size = ((width * face_tb[2], height * face_tb[3])
                         if face_tb and len(face_tb) == 4 else None)
            fragment, text_changes = _apply_text(
                fragment, str(comp["text"]),
                size=comp.get("font_size"), color=comp.get("text_color"),
                align=comp.get("align"), bold=bool(comp.get("bold")),
                box=text_size if text_size else (
                    (width - 2 * text_inset, height) if stretch else None))
            changes.extend(text_changes)
        fragment, geo = place_root(fragment, place, scale_to_rect=False)
        if geo:
            changes.append(geo)
        return fragment, changes

    if stretch:
        fragment, body = stretch_body(fragment, rect, text_inset=text_inset)
        if body:
            changes.append(body)
        fragment, geo = place_root(fragment, rect, scale_to_rect=False)
    else:
        free = meta["type"] in _FREE_SCALE_TYPES
        fragment, geo = place_root(fragment, rect,
                                   scale_to_rect=meta["type"] != "TxtBlock",
                                   free=free)
    if geo:
        changes.append(geo)

    # A native table (alarm table / log / history report) has no <textBlock>:
    # its rows are drawn by the host control from HwTableStyle at run time.
    # Writing a caption into it would either fail silently or punch a stray
    # text node into the grid, so the caller is told instead.
    if meta["type"] in _FREE_SCALE_TYPES and comp.get("text") is not None:
        raise ValueError("a native table takes no caption; set its columns "
                         "through table_style instead: " + new_id)

    if meta["type"] in _FREE_SCALE_TYPES and comp.get("table_style"):
        fragment, table_changes = apply_table_style(fragment, comp["table_style"])
        changes.extend(table_changes)

    # Column widths live in HWAlarmContent as ``{"AlarmTime":"10", ...}``; the
    # host lays the grid out from it, so a 869px-wide slot with the default
    # 10/8/20/12/15/10 split cuts the timestamp off ("2026-11-21 10:24...", seen
    # in the first preview). The snapshot's 4 painted columns cannot express
    # six real columns anyway - only this attribute can.
    if meta["type"] in _FREE_SCALE_TYPES and comp.get("columns"):
        fragment, col_change = apply_table_columns(fragment, comp["columns"])
        changes.append(col_change)

    if comp.get("text") is not None:
        fragment, text_changes = _apply_text(
            fragment, str(comp["text"]),
            size=comp.get("font_size"), color=comp.get("text_color"),
            align=comp.get("align"), bold=bool(comp.get("bold")),
            box=(width - 2 * text_inset, height)
            if (meta["type"] == "TxtBlock" or stretch) else None)
        changes.extend(text_changes)

    for old, new in (comp.get("colors") or {}).items():
        if not _HEX.fullmatch(str(old)) or not _HEX.fullmatch(str(new)):
            raise ValueError("colors must map #RRGGBB -> #RRGGBB")
        fragment, n = re.compile(re.escape(old), re.I).subn(new, fragment)
        changes.append({"op": "color", "count": n, "from": old, "to": new})

    # Frame last: it repaints the outer rect in the border colour and inserts
    # the inner rect on top, so a colour swap that whitened the face must not
    # run afterwards or the border would be erased.
    if comp.get("hw_backcolor"):
        # Properties beat paint: the runtime repaints the face from
        # HWBackColor, so a frame stacked underneath is silently discarded and
        # the two states disagree with the editor. Refuse the combination
        # instead of shipping a control that changes colour after the paste.
        if comp.get("frame"):
            raise ValueError("hw_backcolor and frame are mutually exclusive: " + new_id)
        fragment, hw_changes = apply_hw_backcolor(fragment, comp["hw_backcolor"])
        changes.append(hw_changes)
    if comp.get("frame"):
        fragment, frame_changes = _apply_frame(fragment, comp["frame"])
        changes.extend(frame_changes)
    return fragment, changes


def _bright_flow_stroke(hex_color: str) -> str:
    """Lighten pipe flow color so Polyline_Water dashes pop crisply inside a 3D pipe."""
    s = str(hex_color or "#38BDF8").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        return "#E0F2FE"
    try:
        r, g, b = int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    except ValueError:
        return "#E0F2FE"
    mix = 0.55
    nr = min(255, int(round(r + (255 - r) * mix)))
    ng = min(255, int(round(g + (255 - g) * mix)))
    nb = min(255, int(round(b + (255 - b) * mix)))
    return "#%02X%02X%02X" % (nr, ng, nb)


def _load_matching_flow_pipes(asset_root, comp_ids: set) -> list:
    """Load flow_paths.json entries whose pipe id matches exported components."""
    if not asset_root or not comp_ids:
        return []
    root = Path(asset_root)
    cand = root / "assets" / "flow_paths.json"
    if not cand.is_file():
        cand = root / "flow_paths.json"
    if not cand.is_file():
        return []
    try:
        data = json.loads(cand.read_text(encoding="utf-8-sig"))
    except Exception:
        return []
    pages = data.get("pages") if isinstance(data, dict) else None
    if not isinstance(pages, dict):
        return []
    matched, seen = [], set()
    for _pkey, entries in pages.items():
        if not isinstance(entries, list):
            continue
        for fp in entries:
            if not isinstance(fp, dict):
                continue
            fid = str(fp.get("id") or "")
            pts = fp.get("points")
            if fid and fid in comp_ids and fid not in seen and isinstance(pts, list) and len(pts) >= 2:
                seen.add(fid)
                matched.append(fp)
    return matched


def _build_polyline_water_fragment(fp: dict, seq_num: int) -> tuple:
    """Emit a Haiwell 3.50.1.19 native Polyline_Water (水流动画) SVG element."""
    pts = fp["points"]
    pts_str = " " + " ".join(
        "%d %d" % (int(round(float(p[0]))), int(round(float(p[1]))))
        for p in pts
    )
    stroke = fp.get("stroke") or fp.get("flow_color") or _bright_flow_stroke(fp.get("color") or "#38BDF8")
    sw = max(3, min(6, int(round(float(fp.get("stroke_width") or (float(fp.get("width") or 3.2) * 1.25))))))
    dash = str(fp.get("dasharray") or "10 10")
    dir_val = "back" if str(fp.get("direction") or "").lower() in ("back", "reverse", "backward") else "forward"
    expr = str(fp.get("express") or fp.get("variable") or "").strip()
    en = "true" if (bool(fp.get("enable", False)) or expr) else "false"
    el_id = "polyline_%d" % seq_num
    hwkey = "polyline_%d_%d" % (seq_num, 700 + seq_num)
    attrs = [
        'points="%s"' % xml_escape(pts_str, {'"': "&quot;"}),
        'stroke="%s"' % xml_escape(str(stroke), {'"': "&quot;"}),
        'fill="none"',
        'text-color="#000000"',
        'text-anchor="center"',
        'vertical-align="middle"',
        'id="%s"' % el_id,
        'hwkey="%s"' % hwkey,
        'titleType="Polyline_Water"',
        'stroke-width="%d"' % sw,
        'stroke-dasharray="%s"' % xml_escape(dash, {'"': "&quot;"}),
        'hw-waterAmimation="true"',
        'animate-flow-Enable="%s"' % en,
    ]
    if expr:
        attrs.append('animate-flow-StartExpress="%s"' % xml_escape(expr, {'"': "&quot;"}))
    attrs.append('animate-flow-Direction="%s"' % dir_val)
    attrs.append('transform="matrix(1, 0, 0, 1, 0, 0)"')
    frag = "<polyline " + " ".join(attrs) + " ></polyline>"
    xs = [float(p[0]) for p in pts]
    ys = [float(p[1]) for p in pts]
    rect = [int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))]
    rec = {
        "id": str(fp.get("id") or el_id) + "_flow",
        "native_type": "Polyline_Water",
        "rect": rect,
        "template": "native:Polyline_Water",
        "fragment_chars": len(frag),
        "changes": ["native Polyline_Water overlay"],
        "unbound_variable_keys": [] if expr else ["animate-flow-StartExpress"],
        "variable": {"name": expr, "kind": "bool"} if expr else None,
    }
    return frag, rec


def _adapt_clock(fragment: str, comp: dict, ordinal: int) -> tuple:
    """Adapt captured native HWClock4 template to target rect, color, font & format."""
    rect = [float(v) for v in comp["rect"]]
    x, y = rect[0], rect[1]
    w, h = max(1.0, rect[2] - rect[0]), max(1.0, rect[3] - rect[1])
    new_id = "Clock4_%d" % ordinal
    new_num = 600 + ordinal
    new_key = "HWClock4_%d_%d" % (ordinal, new_num)
    frag = fragment
    frag = frag.replace("HWClock4_1_510", new_key)
    frag = frag.replace("Clock4_1", new_id)
    frag = frag.replace('"ID":510', '"ID":%d' % new_num)
    frag = frag.replace('&quot;ID&quot;:510', '&quot;ID&quot;:%d' % new_num)
    frag = re.sub(r'transform="translate\([^)]*\)\s*"',
                  'transform="translate(%g %g) "' % (x, y), frag, count=1)

    fmt = str(comp.get("clockFormat") or "YYYY-MM-DD HH:mm:ss")
    data_sign = "/" if "/" in fmt else "-"
    week_en = "true" if any(k in fmt for k in ("ddd", "周", "W")) else "false"
    frag = re.sub(r'\bDataSign="[^"]*"', 'DataSign="%s"' % data_sign, frag, count=1)
    frag = re.sub(r'\bWeekEnable="[^"]*"', 'WeekEnable="%s"' % week_en, frag, count=1)
    frag = re.sub(r'\bHWBackOpacity="[^"]*"', 'HWBackOpacity="100"', frag, count=1)

    col = str(comp.get("text_color") or comp.get("color") or "#1A385E")
    frag = re.sub(r'\bTxtColor="[^"]*"', 'TxtColor="%s"' % xml_escape(col, {'"': "&quot;"}), frag, count=1)

    fs = float(comp.get("font_size") or 10.0)
    sh = fs * 1.333
    align = str(comp.get("align") or "center")
    sample = str(comp.get("text") or ("2026%s12%s10 22:30:08" % (data_sign, data_sign)))

    def _fix_tb(m):
        tb = m.group(1)
        tb = re.sub(r'\bwidth="[^"]*"', 'width="%g"' % w, tb)
        tb = re.sub(r'\bheight="[^"]*"', 'height="%g"' % h, tb)
        tb = re.sub(r'\btext-color="[^"]*"', 'text-color="%s"' % xml_escape(col, {'"': "&quot;"}), tb)
        tb = re.sub(r'\btext-anchor="[^"]*"', 'text-anchor="%s"' % xml_escape(align, {'"': "&quot;"}), tb)
        tb = re.sub(r'\bfont-family="[^"]*"', 'font-family="微软雅黑"', tb)
        tb = re.sub(r'\bfonten="[^"]*"', 'fonten="Microsoft YaHei"', tb)
        tb = re.sub(r'\bfont-size="[^"]*"', 'font-size="%g"' % fs, tb)
        tb = re.sub(r'\bsh="[^"]*"', 'sh="%.4f"' % sh, tb)
        return tb + xml_escape(sample) + "</textBlock>"

    frag = re.sub(r'(<textBlock\b[^>]*>)[^<]*</textBlock>', _fix_tb, frag, count=1)
    changes = [
        {"op": "identity", "id": new_id, "hwkey": new_key},
        {"op": "clock", "rect": [x, y, w, h], "color": col, "size": fs, "format": fmt},
    ]
    return frag, changes


def compose(page_model: dict, selection=None, asset_root=None, include_board=True):
    """Return (svg_control_tree, report).

    ``include_board=False`` drops picture components. A page pasted as one
    payload keeps every symbol selected, and the base picture is a 1024x600
    ``Shape`` sitting under all of them - the union outline then covers the
    whole canvas, which reads as "one flat image" and hides the fact that the
    other 66 symbols are separate. Copying the controls on their own lets the
    operator click any single label straight away (2026-11-08 field feedback).
    """
    catalog = template_catalog()
    components = list(page_model["components"])
    if selection:
        wanted = set(selection)
        components = [c for c in components if c["id"] in wanted]
        if len(components) != len(wanted):
            raise ValueError("selection contains unknown component ids")
    if not include_board:
        # Only the full-page base board is dropped. ``is_part`` pictures are
        # device graphics (tank / pump / valve / pipe) that the operator is
        # meant to pick up and drag, so they must survive "只复制控件" mode.
        dropped = [c["id"] for c in components if c.get("picture") and not c.get("is_part")]
        components = [c for c in components
                      if not (c.get("picture") and not c.get("is_part"))]
        if dropped and not components:
            raise ValueError("本次选择只有底图，没有可单独复制的控件")
    if not components:
        raise ValueError("no components selected for export")

    parts, records, root_tag = [], [], None
    last_pipe_part_idx = -1
    exported_ids = {c["id"] for c in components}
    for ordinal, comp in enumerate(components, 1):
        if comp.get("picture"):
            # Board pictures are not native HWBoard4: that control cannot show
            # an image at all. Render them through the captured Shape template.
            # ``is_part`` marks a device graphic (tank/pump/valve/pipe) cut out
            # as a transparent PNG so it stays an individually selectable Shape.
            fragment, changes = adapt_board(comp, asset_root, ordinal)
            if root_tag is None:
                root_tag = board_template()["root_tag"]
            parts.append(fragment)
            if comp["id"].startswith("pipe_") or "pipe" in comp["id"].lower():
                last_pipe_part_idx = len(parts) - 1
            records.append({
                "id": comp["id"], "native_type": "Shape",
                "design_type": comp["type"], "rect": comp["rect"],
                "template": "board-shape/board_shape.svgdata.bin",
                "template_payload_sha256": board_template()["payload_sha256"],
                "fragment_chars": len(fragment), "changes": changes,
                "board_picture": comp["picture"],
                "picture_kind": "part" if comp.get("is_part") else "board",
                "unbound_variable_keys": [],
                "variable": comp.get("variable"),
            })
            continue
        if comp["type"] == "HWClock4" or (comp["type"] == "TxtBlock" and comp.get("offline_kind") == "clock"):
            tpl = _choose(catalog, "auto", "HWClock4")
            if root_tag is None:
                root_tag = tpl["root_tag"]
            fragment, changes = _adapt_clock(tpl["fragment"], comp, ordinal)
            parts.append(fragment)
            records.append({
                "id": comp["id"], "native_type": "HWClock4", "rect": comp["rect"],
                "template": "seq%s:%s" % (tpl["seq"], tpl["id"]),
                "template_payload_sha256": tpl["payload_sha256"],
                "fragment_chars": len(fragment), "changes": changes,
                "unbound_variable_keys": [],
                "variable": None,
            })
            continue
        tpl = _choose(catalog, comp.get("template") or "auto", comp["type"])
        if root_tag is None:
            root_tag = tpl["root_tag"]
        fragment, changes = adapt(tpl["fragment"], comp, tpl, ordinal)
        parts.append(fragment)
        records.append({
            "id": comp["id"], "native_type": comp["type"], "rect": comp["rect"],
            "template": "seq%s:%s" % (tpl["seq"], tpl["id"]),
            "template_payload_sha256": tpl["payload_sha256"],
            "fragment_chars": len(fragment), "changes": changes,
            "unbound_variable_keys": comp.get("unbound_variable_keys", []),
            "variable": comp.get("variable"),
            "text_style": ({k: comp[k] for k in ("font_size", "text_color", "align", "bold")
                            if comp.get(k) is not None} or None),
        })

    # Overlay native Haiwell Polyline_Water (水流动画) right above all pipe shells
    # and below labels/lamps, matching the offline .hwdev build (skipped when flow_animation is false).
    allow_flow = page_model.get("flow_animation", True) is not False
    matched_flows = _load_matching_flow_pipes(asset_root, exported_ids) if allow_flow else []
    if matched_flows:
        flow_parts, flow_recs = [], []
        for idx, fp in enumerate(matched_flows, 1):
            ffrag, frec = _build_polyline_water_fragment(fp, idx)
            flow_parts.append(ffrag)
            flow_recs.append(frec)
        insert_at = (last_pipe_part_idx + 1) if last_pipe_part_idx >= 0 else len(parts)
        parts[insert_at:insert_at] = flow_parts
        records[insert_at:insert_at] = flow_recs
    cw = int(page_model.get("width") or 1024)
    ch = int(page_model.get("height") or 600)
    if root_tag is not None:
        root_tag = re.sub(
            r'(<svg[^>]*\swidth=")\d+("[^>]*\sheight=")\d+(")',
            lambda m: "%s%d%s%d%s" % (m.group(1), cw, m.group(2), ch, m.group(3)),
            root_tag, count=1,
        )
    svg = root_tag + "".join(parts) + "</svg>"
    report = {
        "schema": "haiwell-svgdata-compose/1.0",
        "canvas": {"width": cw, "height": ch},
        "control_count": len(parts),
        "native_types": sorted({r["native_type"] for r in records}),
        "controls": records,
        "svg_chars": len(svg),
        "substitution_count": sum(len(r["changes"]) for r in records),
        "downgraded_types": [],
        "variables": [{"id": r["id"], "native_type": r["native_type"],
                       "name": (r.get("variable") or {}).get("name", ""),
                       "kind": (r.get("variable") or {}).get("kind", "")}
                      for r in records if r.get("variable")],
        "variable_note": ("Design-time names only. The payload keeps every binding slot "
                          "empty; bind them in Haiwell after pasting."),
        "native_acceptance": "unverified",
        "include_board": bool(include_board),
        "boundary": "Composed from real captured native controls. Haiwell paste/display/save/reopen/compile/run has NOT been validated.",
    }
    return svg, report


def build_payload(page_model: dict, selection=None, envelope_id=None,
                  asset_root=None, include_board=True):
    """Return (svgdata_bytes, report)."""
    svg, report = compose(page_model, selection, asset_root, include_board)
    payload = encode({"Id": envelope_id or str(uuid.uuid4()), "Text": svg})
    report.update({
        "clipboard_format": "svgdata",
        "payload_bytes": len(payload),
        "payload_sha256": hashlib.sha256(payload).hexdigest(),
        "envelope_id": envelope_id,
    })
    return payload, report
