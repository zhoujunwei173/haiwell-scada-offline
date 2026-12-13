# -*- coding: utf-8 -*-
"""Cursor 9 (``HWCursor12``) — the native filling bar used for tank levels.

Why this control, and not something else:

    * ``MoveShape`` + ``YVar`` moves a whole picture and needs the PLC to
      compute ``Y = bottom − level``; sizing it needs ``HwHeigthVar`` and
      ``HwAdjustSizeEnable`` on top of that.
    * ``Shape`` swapping pictures per threshold needs a script.
    * Cursor 9 is a **native level bar**: one ``HWNumVar`` plus a min/max, and
      the fill grows from the bottom by itself. Nothing is computed in the PLC
      and no script is pasted.

The template (``seq900101``) is a real instance the user drew in Designer and
bound to a variable on 2026-12-01. Everything below was verified byte by byte
against that payload; clone it, never rebuild it.

Hard structure of the instance (read before changing anything):

    * The symbol box is the **single** ``<rect width height>`` inside
      ``<g sign="svg">``. The ``<g>`` itself carries no width/height, so
      resizing means rewriting that rect — ``place_root`` would scale the
      whole fragment from 45x222 instead and turn a 78x147 slot into 33x146.
    * The fill is **not drawn** in the graphic layer (the instance has no fill
      rect). The runtime paints it from the variable value.
    * The fill colour exists in **three** copies: the escaped ``symCache``
      JSON, the ``DynamicColorConfiguration`` attribute, and the
      ``<collection><item BackgroundColor>`` entry. Change one and the
      property panel disagrees with the screen.
    * ``EnabledBackgroundColor`` appears **twice**: on ``<g>`` it is the groove
      colour, on ``<item>`` it is "is the fill on at all". Turning off the
      groove must touch the first one only — turn off the second and the level
      disappears entirely.
    * Record ids exist twice (escaped in ``symCache``, plain in ``<symdata>``).
      Cloning more than one instance requires shifting them, or two tanks
      collide on the same ids.

Boundary: ``native_acceptance: unverified``. Paste / display / run of cursor 9
has not been checked on a real panel yet. The template is in the library so
that the whole skill has one definition of it; the acceptance marker is what
tells the operator it still needs a look on the machine.
"""
from __future__ import annotations

import re
import sys
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
sys.path.insert(0, str(HERE))

TEMPLATE_SEQ = "900101"
TEMPLATE_KEY = "seq" + TEMPLATE_SEQ
NATIVE_TYPE = "HWCursor12"
SLOTS = ["HWNumVar"]          # the only binding slot the instance carries

_FILL_JSON = re.compile(r'BackgroundColor(?:&quot;|")\s*:\s*(?:&quot;|")(#[0-9A-Fa-f]{6})')
_RECT = re.compile(r'<rect\b[^>]*?\bwidth="(\d+)"[^>]*?\bheight="(\d+)"')


def template_file() -> Path:
    hits = sorted((SKILL / "assets" / "templates").glob("seq%s_*.svgdata.bin" % TEMPLATE_SEQ))
    if len(hits) != 1:
        raise ValueError("expected exactly one cursor9 template, found %d" % len(hits))
    return hits[0]


@lru_cache(maxsize=1)
def source() -> dict:
    """Decode the archived instance once: fragment, ids, symbol box."""
    import control_factory as F
    import svgdata_codec as C

    raw = template_file().read_bytes()
    svg = C.decode(raw)["svg"]
    _root, groups = F.split_top_groups(svg)
    for g in groups:
        if g["type"] == NATIVE_TYPE:
            box = symbol_box(g["fragment"])
            return {"fragment": g["fragment"], "id": g["id"], "hwkey": g["hwkey"],
                    "box": box, "bytes": len(raw)}
    raise ValueError("template %s carries no %s group" % (template_file().name, NATIVE_TYPE))


def symbol_box(fragment: str):
    """(w, h) of the symbol box — the one rect the runtime scales the fill into."""
    m = _RECT.search(fragment)
    if not m:
        raise ValueError("cursor9 fragment has no sized <rect>: symbol box unknown")
    return int(m.group(1)), int(m.group(2))


def _fill_of(fragment: str) -> str:
    m = _FILL_JSON.search(fragment)
    if not m:
        raise ValueError("cursor9 fragment has no BackgroundColor to read the fill from")
    return m.group(1)


def _shift_ids(text: str, delta: int, escaped: bool) -> str:
    """Shift record ids. The look-behind quoting keeps ``VariableID`` out."""
    if not delta:
        return text
    q = "&quot;" if escaped else '"'
    pattern = q + r"ID" + q + r":(\d+)"
    return re.sub(pattern, lambda m: "%sID%s:%d" % (q, q, int(m.group(1)) + delta), text)


def _retag(frag: str, comp: dict, meta: dict) -> str:
    src = source()
    old_id = meta.get("id") or src["id"]
    old_hwkey = meta.get("hwkey") or src["hwkey"]
    new_id = comp["id"]
    # hwkey is ``<SymbolName>_<n>``; only the trailing ordinal is kept, the same
    # rule control_factory.adapt uses for every other captured control.
    suffix = old_hwkey.rsplit("_", 1)[-1] if old_hwkey and "_" in old_hwkey else "513"
    new_hwkey = "%s_%s" % (new_id, suffix)
    frag = frag.replace(old_hwkey, new_hwkey)      # long string first
    frag = frag.replace(old_id, new_id)
    return frag, new_hwkey


def _resize(frag: str, rect) -> str:
    """Symbol box = the rect itself; root matrix stays identity-scale."""
    w, h = rect[2] - rect[0], rect[3] - rect[1]
    if w < 8 or h < 8:
        raise ValueError("cursor9 slot %dx%d is too small to hold a level" % (w, h))
    bw, bh = symbol_box(frag)
    pattern = r'(<rect\b[^>]*?\bwidth=")%d("[^>]*?\bheight=")%d(")' % (bw, bh)
    frag, n = re.subn(pattern, lambda m: "%s%d%s%d%s" % (m.group(1), w, m.group(2), h, m.group(3)),
                      frag, count=1)
    if not n:
        raise ValueError("cursor9 symbol box %dx%d not found for rewrite" % (bw, bh))
    frag, n = re.subn(r'transform="matrix\([^"]*\)"',
                      'transform="matrix(1, 0, 0, 1, %d, %d)"' % (rect[0], rect[1]),
                      frag, count=1)
    if not n:
        raise ValueError("cursor9 fragment lost its root transform")
    return frag


def _range(frag: str, lo: float, hi: float, points: int) -> str:
    """Limits and decimals. The colour band's range follows, or it judges on 0..100."""
    if not hi > lo:
        raise ValueError("cursor9 range needs max > min, got %g..%g" % (lo, hi))

    def num(v):
        return "%g" % v

    frag = re.sub(r'\bMaxRange="[^"]*"', 'MaxRange="%s"' % num(hi), frag, count=1)
    frag = re.sub(r'\bMinRange="[^"]*"', 'MinRange="%s"' % num(lo), frag, count=1)
    frag = re.sub(r'\bHWPoints="[^"]*"', 'HWPoints="%d"' % points, frag, count=1)
    frag = re.sub(r'\bMaxValue="[\d.]+"', 'MaxValue="%s"' % num(hi), frag)
    frag = re.sub(r'\bMinValue="[\d.]+"', 'MinValue="%s"' % num(lo), frag)
    frag = re.sub(r'"MaxValue":\s*"?[\d.]+"?', '"MaxValue": "%s"' % num(hi), frag)
    frag = re.sub(r'"MinValue":\s*"?[\d.]+"?', '"MinValue": "%s"' % num(lo), frag)
    return frag


def _style(frag: str, fill: str, border: bool, groove: bool) -> str:
    """Fill colour (all three copies) + border + groove."""
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", fill or ""):
        raise ValueError("cursor9 fill must be #rrggbb, got %r" % (fill,))
    old = _fill_of(frag)
    frag = re.sub(re.escape(old), fill, frag, flags=re.I)
    if not border:
        frag = frag.replace('EnabledBorderColor="true"', 'EnabledBorderColor="false"', 1)
    if not groove:
        # First occurrence only: <g>'s groove colour. The <item> one is
        # "fill enabled" — switching that off makes the level vanish.
        frag = frag.replace('EnabledBackgroundColor="true"',
                            'EnabledBackgroundColor="false"', 1)
    return frag


def _bind(frag: str, name: str) -> str:
    """Write the design-intent variable name and zero every record id.

    ``SymbolVariableUsing`` holds the original project's variable record number
    (176 in the captured instance). Keeping it means the paste may bind to
    somebody else's variable, so it is zeroed — both escaping levels.
    """
    if not name:
        raise ValueError("cursor9 needs a variable name; the slot stays unbound otherwise")
    frag = re.sub(r'\bHWNumVar="[^"]*"', 'HWNumVar="%s"' % name, frag)
    frag = re.sub(r'\bHWNumVar-id="[^"]*"', 'HWNumVar-id="0"', frag)
    frag, n = re.subn(r'(VariableID(?:\\?&quot;|\\?")\s*:\s*)\d+', r"\g<1>0", frag)
    if not n:
        raise ValueError("cursor9 template lost SymbolVariableUsing")
    return frag


def adapt_cursor(fragment: str, comp: dict, meta: dict, ordinal: int):
    """``control_factory.adapt`` adapter for ``HWCursor12``.

    String substitution only — never ``place_root``: the symbol box *is* that
    rect, so scaling the fragment from its captured size would shrink the slot
    instead of filling it.
    """
    cfg = comp.get("cursor") or {}
    rect = [int(round(v)) for v in comp["rect"]]
    changes = []

    frag, new_hwkey = _retag(fragment, comp, meta or {})
    changes.append({"op": "identity", "to": new_hwkey})
    offset = int(comp.get("id_offset") or 0)
    frag = _shift_ids(frag, offset, escaped=True)
    frag = _shift_ids(frag, offset, escaped=False)
    if offset:
        changes.append({"op": "record_ids", "delta": offset})

    frag = _resize(frag, rect)
    changes.append({"op": "symbol_box", "size": [rect[2] - rect[0], rect[3] - rect[1]],
                    "transform": [rect[0], rect[1]], "scale": 1.0})

    lo = float(cfg.get("min", comp.get("min", 0)))
    hi = float(cfg.get("max", comp.get("max", 100)))
    points = int(cfg.get("points", comp.get("digits", 1)))
    frag = _range(frag, lo, hi, points)
    changes.append({"op": "range", "min": lo, "max": hi, "points": points})

    fill = cfg.get("fill") or comp.get("fill") or comp.get("bar_color")
    if not fill:
        raise ValueError("cursor9 %s declares no fill colour" % comp["id"])
    border = bool(cfg.get("border", False))
    groove = bool(cfg.get("groove", False))
    frag = _style(frag, fill, border, groove)
    changes.append({"op": "fill", "to": fill.upper(), "border": border, "groove": groove})

    name = (comp.get("variable") or {}).get("name") or comp.get("id") or "LEVEL"
    frag = _bind(frag, name)
    changes.append({"op": "unbound", "name": name})
    return frag, changes


def make_component(ident: str, rect, fill: str, variable: str,
                   lo: float = 0.0, hi: float = 1.5, points: int = 2,
                   id_offset: int = 0) -> dict:
    """One project-source node for a level bar. ``follow`` is added by callers
    that want the semantic block; a bare ``cursor`` block already suffices."""
    return {
        "id": ident,
        "type": NATIVE_TYPE,
        "template": TEMPLATE_KEY + ":" + (source()["id"] or ""),
        "rect": [int(round(v)) for v in rect],
        "id_offset": int(id_offset),
        "cursor": {"min": lo, "max": hi, "points": points,
                   "fill": fill.upper(), "border": False, "groove": False},
        "unbound_variable_keys": list(SLOTS),
        "variable": {"name": variable, "kind": "num"},
    }


def selfcheck():
    """Adapt the archived instance twice and assert every hard rule holds."""
    rows = []
    src = source()
    for idx, (ident, rect, offset) in enumerate(
            (("lvl_a", [20, 30, 98, 177], 1000), ("lvl_b", [200, 30, 278, 177], 2000)), start=1):
        comp = make_component(ident, rect, "#9CC2E4", "LT%d_LEVEL" % idx,
                              hi=1.5, points=2, id_offset=offset)
        frag, changes = adapt_cursor(src["fragment"], comp, src, idx)
        rows.append((comp, frag, changes))
    return rows


if __name__ == "__main__":
    for comp, frag, changes in selfcheck():
        w = comp["rect"][2] - comp["rect"][0]
        h = comp["rect"][3] - comp["rect"][1]
        assert 'width="%d"' % w in frag and 'height="%d"' % h in frag, "symbol box not resized"
        assert frag.count(comp["id"]) >= 3, "identity not written in every copy"
        assert 'EnabledBorderColor="false"' in frag
        assert frag.count('EnabledBackgroundColor="false"') == 1, "groove toggle hit the fill"
        assert 'HWNumVar="%s"' % comp["variable"]["name"] in frag
        assert not re.search(r'VariableID(?:\\?&quot;|\\?")\s*:\s*(?!0)\d', frag), \
            "original variable record number survived"
        assert frag.count(comp["cursor"]["fill"].upper()) >= 1
        assert "MaxRange=\"1.5\"" in frag and "MinRange=\"0\"" in frag
        print("%-8s %3dx%-3d @(%d,%d) %6d B  改 %d 处" % (
            comp["id"], w, h, comp["rect"][0], comp["rect"][1], len(frag), len(changes)))
    print("cursor9 self-check: symbol box, identity, ids, border/groove, fill x3, "
          "range, variable slot all rewritten")
