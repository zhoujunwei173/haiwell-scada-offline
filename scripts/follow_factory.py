# -*- coding: utf-8 -*-
"""Follow options — one variable driving one visible quantity.

A project source may describe a control by *what it should do* instead of by
which native control happens to implement it::

    {"id": "lvl_t101", "rect": [231, 152, 309, 299],
     "follow": {"kind": "level", "min": 0, "max": 1.5,
                "fill": "#9CC2E4", "var": "LT101_LEVEL"}}

``normalize`` turns that into the native node the compose chain understands
(``HWCursor12`` + ``cursor`` block + ``seq900101`` template). The point is not
saving keystrokes: it puts the *mechanism* in one place, so a future control
that also fills from a variable joins the registry instead of getting another
one-off patcher.

``follow-kinds.json`` is the registry, and its ``status`` field is the honest
part:

    level   available  cursor 9, cloned from a real instance the user drew
    travel  blocked    MoveShape — absolute XY, needs both size vars, probe
                       never reported back
    rotate  blocked    RotateShape — no clean instance captured yet

A blocked kind raises instead of producing something that looks plausible and
fails on the panel.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
sys.path.insert(0, str(HERE))

REGISTRY = SKILL / "assets" / "design" / "follow" / "follow-kinds.json"
_COLOR = re.compile(r"#[0-9A-Fa-f]{6}\Z")


def registry() -> dict:
    return json.loads(REGISTRY.read_text(encoding="utf-8"))


def kinds() -> dict:
    """``{kind: definition}`` in registry order."""
    return {row["kind"]: row for row in registry()["kinds"]}


def resolve(kind: str) -> dict:
    table = kinds()
    if kind not in table:
        raise ValueError("unknown follow kind %r; known: %s"
                         % (kind, ", ".join(sorted(table))))
    row = table[kind]
    if row["status"] != "available":
        raise ValueError("follow kind %r is %s: %s"
                         % (kind, row["status"],
                            (row.get("verification") or {}).get("blocked_reason", "no reason recorded")))
    return row


def _need(cond, message):
    if not cond:
        raise ValueError(message)


def _fill(value, raw: dict, kind: str, name: str) -> str:
    if value is None:
        return None
    _need(isinstance(value, str) and _COLOR.match(value),
          "%s: follow.fill must be #rrggbb, got %r" % (name, value))
    return value.upper()


def normalize(node: dict) -> dict:
    """Expand a ``follow`` block into the native node. Returns a new dict.

    A node without ``follow`` is returned untouched (a caller may declare the
    native control directly, with its own ``cursor`` block).
    """
    if not isinstance(node, dict) or "follow" not in node:
        return node
    follow = node["follow"]
    _need(isinstance(follow, dict), "%s: follow must be an object" % node.get("id"))
    kind = follow.get("kind")
    spec = resolve(kind)          # blocked kinds raise here, before any writing

    out = dict(node)
    out.pop("follow", None)
    ident = out.get("id") or "?"
    _need("cursor" not in out,
          "%s: declare follow or cursor, not both (two sources of truth)" % ident)

    out.setdefault("type", spec["native_type"])
    _need(out["type"] == spec["native_type"],
          "%s: follow kind %r is %s, but the node declares %s"
          % (ident, kind, spec["native_type"], out["type"]))
    template = spec["template"]
    if isinstance(template, str) and template.startswith("seq"):
        out.setdefault("template", template)

    rect = out.get("rect")
    _need(isinstance(rect, (list, tuple)) and len(rect) == 4, "%s: rect required" % ident)
    rect = [int(round(v)) for v in rect]
    cons = spec.get("constraints") or {}
    w, h = rect[2] - rect[0], rect[3] - rect[1]
    _need(w >= cons.get("min_width", 8) and h >= cons.get("min_height", 20),
          "%s: %dx%d slot is too small for a %s follow (needs >= %dx%d)"
          % (ident, w, h, kind, cons.get("min_width", 8), cons.get("min_height", 20)))
    out["rect"] = rect

    params = spec["params"]
    cfg = {}
    for key in ("min", "max"):
        _need(key in follow, "%s: follow.%s is required for kind %r" % (ident, key, kind))
        cfg[key] = float(follow[key])
    _need(cfg["max"] > cfg["min"],
          "%s: follow.max (%g) must exceed follow.min (%g)" % (ident, cfg["max"], cfg["min"]))
    cfg["points"] = int(follow.get("points", params["points"].get("default", 2)))
    _need(0 <= cfg["points"] <= 4,
          "%s: follow.points must be 0..4, got %d" % (ident, cfg["points"]))
    cfg["fill"] = _fill(follow.get("fill"), follow, kind, ident)
    _need(cfg["fill"] is not None, "%s: follow.fill is required" % ident)

    for flag in ("border", "groove"):
        if follow.get(flag):
            raise ValueError("%s: follow.%s must stay false — %s"
                             % (ident, flag, cons.get("why", "the level bar has to hug its container")))
        cfg[flag] = False
    out["cursor"] = cfg

    name = follow.get("var") or (out.get("variable") or {}).get("name")
    _need(isinstance(name, str) and name.strip(),
          "%s: follow.var is required; a level bar with no variable is a static block" % ident)
    out["variable"] = {"name": name.strip(), "kind": "num"}
    out["unbound_variable_keys"] = list(spec.get("slots") or [])
    return out


def apply(source: dict) -> dict:
    """Expand every ``follow`` node in a whole project source (deep copy).

    The design review reads the source, not the compiled model, so it has to
    see the native type too — otherwise a page full of level bars looks like a
    page with two typeless components.
    """
    import copy
    out = copy.deepcopy(source)
    for page in out.get("pages") or []:
        if isinstance(page, dict):
            page["components"] = [normalize(n) for n in (page.get("components") or [])]
    return out


def problems(node: dict) -> list:
    """Review-time findings for one node. Empty list means it is well formed.

    Deliberately re-checks the *normalized* node, not the source: by the time
    the design review runs, ``follow`` has already been expanded, so a missing
    ``cursor`` block means somebody bypassed ``normalize``.
    """
    if not isinstance(node, dict):
        return ["component is not an object"]
    ctype = node.get("type")
    table = {row["native_type"]: row for row in registry()["kinds"]}
    if ctype not in table:
        return []
    spec = table[ctype]
    ident = "%s(%s)" % (node.get("id"), ctype)
    out = []
    if spec["status"] != "available":
        out.append("%s: follow kind is %s" % (ident, spec["status"]))
        return out
    cfg = node.get("cursor")
    if not isinstance(cfg, dict):
        out.append("%s: no cursor block (was normalize skipped?)" % ident)
        return out
    cons = spec.get("constraints") or {}
    rect = node.get("rect") or [0, 0, 0, 0]
    w, h = rect[2] - rect[0], rect[3] - rect[1]
    if h < cons.get("min_height", 20) or w < cons.get("min_width", 8):
        out.append("%s: %dx%d slot too small" % (ident, w, h))
    if not float(cfg.get("max", 0)) > float(cfg.get("min", 0)):
        out.append("%s: range %s..%s is not increasing" % (ident, cfg.get("min"), cfg.get("max")))
    if not _COLOR.match(str(cfg.get("fill") or "")):
        out.append("%s: fill %r is not #rrggbb" % (ident, cfg.get("fill")))
    if not (node.get("variable") or {}).get("name"):
        out.append("%s: no variable name" % ident)
    for flag in ("border", "groove"):
        if cfg.get(flag):
            out.append("%s: %s must be false" % (ident, flag))
    return out


def make(ident: str, rect, kind: str, var: str, lo: float, hi: float,
         fill: str, points: int = 2, id_offset: int = 0) -> dict:
    """Build a project-source node that already uses the ``follow`` block."""
    return {"id": ident, "rect": [int(round(v)) for v in rect],
            "follow": {"kind": kind, "min": lo, "max": hi, "points": points,
                       "fill": fill, "var": var},
            "id_offset": int(id_offset)}


def selfcheck():
    """One positive expansion, and the mistakes that must be refused."""
    good = make("lvl_t101", [231, 152, 309, 299], "level", "LT101_LEVEL", 0, 1.5, "#9cc2e4")
    out = normalize(good)
    assert out["type"] == "HWCursor12" and out["template"] == "seq900101:Cursor12_1"
    assert out["cursor"] == {"min": 0.0, "max": 1.5, "points": 2,
                             "fill": "#9CC2E4", "border": False, "groove": False}
    assert out["unbound_variable_keys"] == ["HWNumVar"]
    assert not problems(out), problems(out)
    assert "follow" not in out

    bad = [
        ("blocked kind", {"id": "a", "rect": [0, 0, 50, 100],
                          "follow": {"kind": "travel", "x": 1, "y": 2}}),
        ("unknown kind", {"id": "a", "rect": [0, 0, 50, 100],
                          "follow": {"kind": "melt", "min": 0, "max": 1, "fill": "#112233"}}),
        ("max <= min", {"id": "a", "rect": [0, 0, 50, 100],
                        "follow": {"kind": "level", "min": 1, "max": 1, "fill": "#112233"}}),
        ("short slot", {"id": "a", "rect": [0, 0, 50, 60],
                        "follow": {"kind": "level", "min": 0, "max": 1.5, "fill": "#112233"}}),
        ("bad colour", {"id": "a", "rect": [0, 0, 50, 100],
                        "follow": {"kind": "level", "min": 0, "max": 1.5, "fill": "blue"}}),
        ("no var", {"id": "a", "rect": [0, 0, 50, 100],
                    "follow": {"kind": "level", "min": 0, "max": 1.5, "fill": "#112233"}}),
        ("border asked", {"id": "a", "rect": [0, 0, 50, 100],
                          "follow": {"kind": "level", "min": 0, "max": 1.5, "fill": "#112233",
                                     "var": "L", "border": True}}),
        ("two sources", {"id": "a", "rect": [0, 0, 50, 100], "cursor": {"min": 0},
                         "follow": {"kind": "level", "min": 0, "max": 1.5, "fill": "#112233",
                                    "var": "L"}}),
        ("type mismatch", {"id": "a", "rect": [0, 0, 50, 100], "type": "Shape",
                           "follow": {"kind": "level", "min": 0, "max": 1.5, "fill": "#112233",
                                      "var": "L"}}),
    ]
    refused = []
    for label, node in bad:
        try:
            normalize(node)
        except ValueError:
            refused.append(label)
        else:
            raise AssertionError("normalize accepted a broken node: " + label)
    assert len(refused) == len(bad)
    return out, refused


if __name__ == "__main__":
    out, refused = selfcheck()
    for kind, row in kinds().items():
        print("%-7s %-14s %-9s %s" % (kind, row["native_type"], row["status"], row["title"]))
    print("normalized:", out["id"], out["type"], out["template"], out["cursor"])
    print("refused %d/%d bad nodes: %s" % (len(refused), len(refused), ", ".join(refused)))
    print("随动表自检通过：正例展开成原生节点，反例全部拒绝")
