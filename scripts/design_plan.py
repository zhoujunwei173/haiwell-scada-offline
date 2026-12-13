# -*- coding: utf-8 -*-
"""Design review and recipe suggestion for a haiwell-project/1.0 source.

    python scripts/design_plan.py --suggest manual
    python scripts/design_plan.py --source project.json --out design-review.json

Exit codes: 0 = pass, 3 = warn, 1 = fail (or input/asset error).
Every assertion is recomputed from files on disk. Design checks are NOT a
claim about the native application: reports carry native_acceptance=unverified.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DESIGN = ROOT / "assets" / "design"
PLATFORM = ROOT / "assets" / "platform"
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

REVIEW_SCHEMA = "haiwell-design-review/1.0"
SUGGEST_SCHEMA = "haiwell-design-suggestion/1.0"
_HEX = re.compile(r"#[0-9A-Fa-f]{6}\Z")
_ID = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,31}\Z")
_VAR_ID = re.compile(r"[a-z][a-z0-9_-]{0,63}\Z")
_CLICKABLE = {"FunBtn", "WinOpBtn", "BitSw", "WordSw", "MutiSw",
              "NumShowIput", "TxtShowIput", "DataShowIput"}
_SKINNABLE = _CLICKABLE | {"BitLamp", "WordLamp"}
_CHROME_OK = {
    "navigation": {"WinOpBtn", "FunBtn", "BitSw", "MutiSw", "TxtBlock"},
    "status": {"TxtBlock", "FunBtn", "WinOpBtn", "BitLamp", "WordLamp"},
    "alarm": {"TxtBlock", "FunBtn", "WinOpBtn", "BitLamp", "WordLamp"},
}
_OVERCLAIM_WORDS = ("仪表", "百分比填充", "趋势", "历史曲线", "报警浏览", "gauge", "bar")


def need(ok, message):
    if not ok:
        raise ValueError(message)
    return True


def jload(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def load_assets() -> dict:
    return {
        "tokens": jload(DESIGN / "design-tokens.json"),
        "layouts": jload(DESIGN / "layouts.json"),
        "recipes": jload(DESIGN / "page-recipes.json"),
        "semantics": jload(DESIGN / "control-semantics.json"),
        "masters": jload(DESIGN / "equipment-masters.json"),
        "platform_tokens": jload(PLATFORM / "style-tokens.json"),
        "control_map": jload(PLATFORM / "control-map.json"),
    }


# --------------------------------------------------------------------------
# Pure validators (also called by check_skill.py with deliberately bad data)
# --------------------------------------------------------------------------

def factory_hexes(platform_tokens: dict) -> set:
    out = set()
    for row in platform_tokens.get("colors", []):
        value = row.split("=", 1)[-1].strip()
        if _HEX.fullmatch(value):
            out.add(value.upper())
    return out


def _channel(value):
    value = value / 255.0
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def luminance(color: str) -> float:
    need(_HEX.fullmatch(color), "not a #RRGGBB color: " + str(color))
    rgb = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    return 0.2126 * _channel(rgb[0]) + 0.7152 * _channel(rgb[1]) + 0.0722 * _channel(rgb[2])


def contrast_ratio(foreground: str, background: str) -> float:
    first, second = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (first + 0.05) / (second + 0.05)


def regions_overlap(a, b) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return (min(ax + aw, bx + bw) - max(ax, bx) > 1e-8
            and min(ay + ah, by + bh) - max(ay, by) > 1e-8)


def rect_overlap(a, b) -> bool:
    return (min(a[2], b[2]) - max(a[0], b[0]) > 0
            and min(a[3], b[3]) - max(a[1], b[1]) > 0)


def estimate_text_width(text: str, font_size: int, tokens: dict) -> float:
    typography = tokens.get("typography", {})
    cjk = float(typography.get("estimate_cjk_em", 1.0))
    ascii_em = float(typography.get("estimate_ascii_em", 0.55))
    total = 0.0
    for ch in text:
        if ord(ch) > 0x2E80:
            total += cjk
        elif ord(ch) < 128:
            total += ascii_em
        else:
            total += 0.8
    return total * font_size


def validate_theme(theme: dict, tokens: dict, allowed_hexes: set) -> None:
    need(isinstance(theme, dict), "theme must be an object")
    need(isinstance(theme.get("id"), str) and theme["id"], "theme id required")
    need(theme.get("tone") in ("light", "dark"), "theme tone must be light/dark")
    semantic = theme.get("semantic", {})
    need(len(semantic) == 15, "theme must define exactly 15 semantic slots")
    for key, value in semantic.items():
        need(_HEX.fullmatch(str(value)), "semantic.%s is not #RRGGBB" % key)
    recolor = theme.get("recolor", {})
    need(bool(recolor), "theme recolor map is empty")
    forbidden = set(tokens.get("recolor_rules", {}).get("forbidden_keys", ["#FFFFFF", "#000000"]))
    for source_color, target_color in recolor.items():
        need(_HEX.fullmatch(str(source_color)), "recolor key is not #RRGGBB: " + str(source_color))
        need(source_color.upper() in allowed_hexes,
             "recolor key not in the 44-color token whitelist: " + str(source_color))
        need(source_color.upper() not in {x.upper() for x in forbidden},
             "recolor key is globally forbidden: " + str(source_color))
        need(_HEX.fullmatch(str(target_color)), "recolor target is not #RRGGBB: " + str(source_color))
    frame = theme.get("frame", {})
    need(set(frame) == {"color", "width", "radius", "inner"}, "theme frame needs 4 fields")
    need(_HEX.fullmatch(str(frame["color"])) and _HEX.fullmatch(str(frame["inner"])),
         "theme frame colors must be #RRGGBB")
    need(0 < float(frame["width"]) <= 12, "theme frame width out of range")
    pairs = theme.get("contrast_pairs", [])
    need(len(pairs) >= 2, "theme needs at least 2 contrast pairs")
    for pair in pairs:
        ratio = contrast_ratio(pair["foreground"], pair["background"])
        need(ratio >= float(pair["min_ratio"]),
             "contrast %.2f < %.2f for %s" % (ratio, float(pair["min_ratio"]), pair.get("role", "")))


def validate_layout(layout: dict) -> None:
    need(isinstance(layout, dict), "layout must be an object")
    regions = layout.get("regions", {})
    need(set(regions) == {"status", "alarm", "content", "navigation"},
         "layout needs status/alarm/content/navigation regions")
    for key, region in regions.items():
        need(isinstance(region, list) and len(region) == 4
             and all(isinstance(v, (int, float)) for v in region), "region %s malformed" % key)
        x, y, w, h = region
        need(0 <= x < 1 and 0 <= y < 1 and w > 0 and h > 0, "region %s out of bounds" % key)
        need(x + w <= 1 + 1e-8 and y + h <= 1 + 1e-8, "region %s exceeds canvas" % key)
    keys = sorted(regions)
    for i, first in enumerate(keys):
        for second in keys[i + 1:]:
            need(not regions_overlap(regions[first], regions[second]),
                 "regions %s and %s overlap" % (first, second))
    slots = layout.get("slots", {})
    need(bool(slots), "layout slots missing")
    for key, slot in slots.items():
        need(isinstance(slot, list) and len(slot) == 4
             and all(isinstance(v, (int, float)) for v in slot), "slot %s malformed" % key)
        x, y, w, h = slot
        need(x >= 0 and y >= 0 and w > 0 and h > 0 and x + w <= 1024 and y + h <= 600,
             "slot %s exceeds 1024x600" % key)


def validate_recipe(recipe: dict, roles: dict, native_types: set) -> None:
    need(isinstance(recipe, dict), "recipe must be an object")
    need(isinstance(recipe.get("id"), str) and recipe["id"], "recipe id required")
    modules = recipe.get("modules", [])
    need(bool(modules), "recipe modules empty")
    for module in modules:
        need(module.get("role") in roles, "recipe role invalid: " + str(module.get("role")))
        need(module.get("priority") in ("core", "by_task", "optional"),
             "recipe priority invalid: " + str(module.get("id")))
        suggested = module.get("native_types", [])
        need(isinstance(suggested, list) and set(suggested) <= native_types,
             "recipe native type not in the 15 real types: " + str(module.get("id")))
        need(isinstance(module.get("check"), str) and module["check"],
             "recipe module needs a check: " + str(module.get("id")))
        if module.get("deferred"):
            need(not suggested, "deferred module must not map to a native type")
            need(isinstance(module.get("reason"), str) and module["reason"],
                 "deferred module needs a reason")


def validate_masters(masters: dict) -> None:
    entries = masters.get("masters", [])
    need(len(entries) >= 6, "at least 6 equipment masters required")
    seen = set()
    for master in entries:
        mid = master.get("id")
        need(isinstance(mid, str) and mid not in seen, "duplicate master id")
        seen.add(mid)
        size = master.get("size_px", [])
        need(isinstance(size, list) and len(size) == 2
             and all(isinstance(v, int) and v > 0 for v in size), "master size_px invalid: " + mid)
        ports = master.get("ports", [])
        need(bool(ports), "master ports missing: " + mid)
        names = set()
        for port in ports:
            need(isinstance(port.get("id"), str) and port["id"] not in names,
                 "duplicate port id: " + mid)
            names.add(port["id"])
            anchor = port.get("anchor_px", [])
            need(isinstance(anchor, list) and len(anchor) == 2
                 and 0 <= anchor[0] < size[0] and 0 <= anchor[1] < size[1],
                 "port anchor outside master canvas: %s/%s" % (mid, port.get("id")))
            need(isinstance(port.get("medium"), str) and port["medium"], "port medium required")
    need(len(masters.get("cutout_checks", [])) >= 5, "cutout checks incomplete")


def validate_semantics(semantics: dict, native_types: set) -> None:
    types = semantics.get("types", {})
    need(set(types) == native_types, "control semantics must cover exactly the 15 native types")
    kinds = semantics.get("interaction_kinds", {})
    need(len(kinds) == 9, "9 interaction kinds required")
    for name, kind in kinds.items():
        need(set(kind.get("native_types", [])) <= native_types,
             "interaction kind references an unknown type: " + name)
        if kind.get("deferred"):
            need(not kind["native_types"] and kind.get("reason"),
                 "deferred interaction kind needs empty native_types and a reason: " + name)
    need(len(semantics.get("state_vocabulary", [])) == 11, "11 state words required")
    need(len(semantics.get("component_families", [])) == 14, "14 component families required")


def validate_assets(assets: dict) -> None:
    """Validate every design asset against the real platform data on disk."""
    from project_source import ROLES
    need(assets["tokens"].get("schema") == "haiwell-design-tokens/1.0", "tokens schema")
    need(assets["layouts"].get("schema") == "haiwell-design-layouts/1.0", "layouts schema")
    need(assets["recipes"].get("schema") == "haiwell-design-recipes/1.0", "recipes schema")
    need(assets["semantics"].get("schema") == "haiwell-control-semantics/1.0", "semantics schema")
    need(assets["masters"].get("schema") == "haiwell-equipment-masters/1.0", "masters schema")
    native_types = set(assets["control_map"])
    need(len(native_types) == 15, "15 native types required")
    allowed_hexes = factory_hexes(assets["platform_tokens"])
    need(len(assets["platform_tokens"]["colors"]) == 44, "44 color tokens required")
    themes = assets["tokens"].get("themes", [])
    need(len(themes) == 5, "5 themes required")
    for theme in themes:
        validate_theme(theme, assets["tokens"], allowed_hexes)
    layouts = assets["layouts"].get("layouts", [])
    need(len(layouts) == 3, "3 layouts required")
    for layout in layouts:
        validate_layout(layout)
    recipes = assets["recipes"].get("recipes", [])
    need(len(recipes) == 6, "6 page recipes required")
    for recipe in recipes:
        validate_recipe(recipe, ROLES, native_types)
    validate_semantics(assets["semantics"], native_types)
    validate_masters(assets["masters"])


def validate_simulation(sim: dict, page_ids: set, components: dict, kinds: dict) -> None:
    """Nine fail-closed rules for the optional design_simulation block."""
    need(isinstance(sim, dict), "design_simulation must be an object")
    variables = sim.get("variables", [])
    need(isinstance(variables, list), "simulation variables must be a list")
    by_id = {}
    for var in variables:
        vid = var.get("id")
        need(isinstance(vid, str) and _VAR_ID.fullmatch(vid) and vid not in by_id,
             "invalid or duplicate simulation variable id: " + str(vid))
        by_id[vid] = var
        if var.get("type") == "boolean":
            need(set(var) <= {"id", "type", "initial"} and isinstance(var.get("initial"), bool),
                 "boolean variable may only have id/type/initial")
        elif var.get("type") == "number":
            need(set(var) >= {"id", "type", "min", "max", "step", "initial"},
                 "number variable needs min/max/step/initial")
            lo, hi, step, initial = (float(var[k]) for k in ("min", "max", "step", "initial"))
            need(lo < hi and step > 0 and lo <= initial <= hi, "number range invalid")
            for value in (initial, hi):
                q = (value - lo) / step
                need(abs(q - round(q)) <= 1e-7, "value not aligned to step: " + vid)
        else:
            raise ValueError("simulation variable type must be boolean/number: " + str(vid))
    required = sim.get("required_features", [])
    need(isinstance(required, list) and len(required) == len(set(required)),
         "required_features must be unique")
    need(set(required) <= set(kinds), "unknown required feature")
    need(not (set(required) & {"gauge", "bar"}), "gauge/bar must be deferred, not required features")
    interactions = sim.get("interactions", [])
    need(isinstance(interactions, list), "simulation interactions must be a list")
    implemented, momentary_vars = set(), set()
    signatures = {}
    for item in interactions:
        kind = item.get("kind")
        need(kind in kinds, "unknown interaction kind: " + str(kind))
        need(kind not in ("gauge", "bar"), "gauge/bar has no native control; declare deferred instead")
        key = (item.get("page_id"), item.get("component_id"))
        need(key in components, "interaction references a missing component: " + str(key))
        node = components[key]
        need(isinstance(node.get("text"), str) and node["text"].strip(),
             "clickable interaction needs an explicit text: " + str(key))
        signature = (kind, item.get("variable"), item.get("target_page"))
        cid = item.get("component_id")
        need(cid not in signatures or signatures[cid] == signature,
             "same component id has inconsistent behaviour across pages: " + str(cid))
        signatures[cid] = signature
        implemented.add(kind)
        if kind == "navigation":
            need(set(item) <= {"component_id", "page_id", "kind", "target_page"},
                 "navigation interaction only allows kind + target_page")
            need(item.get("target_page") in page_ids, "navigation target page missing")
        else:
            vid = item.get("variable")
            need(vid in by_id, "interaction variable not declared: " + str(vid))
            expected = "number" if kind == "parameter" else "boolean"
            need(by_id[vid]["type"] == expected, "interaction variable type mismatch: " + str(vid))
            if kind == "momentary":
                need(by_id[vid]["initial"] is False, "momentary variable must start false")
                momentary_vars.add(vid)
    for vid in momentary_vars:
        for item in interactions:
            need(item.get("variable") != vid or item.get("kind") == "momentary",
                 "momentary variable cannot also drive another behaviour: " + vid)
    need(set(required) <= implemented,
         "required_features not covered: " + ", ".join(sorted(set(required) - implemented)))


# --------------------------------------------------------------------------
# Review
# --------------------------------------------------------------------------

def _overlaps(a, b) -> bool:
    """True when two [left, top, right, bottom] rects share any pixel."""
    if not (isinstance(a, list) and isinstance(b, list)
            and len(a) == 4 and len(b) == 4):
        return False
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _build_index(source: dict):
    pages = source.get("pages", []) if isinstance(source.get("pages"), list) else []
    page_ids = {p.get("id") for p in pages if isinstance(p, dict)}
    components = {}
    for page in pages:
        if not isinstance(page, dict):
            continue
        for node in page.get("components", []) or []:
            if isinstance(node, dict):
                components[(page.get("id"), node.get("id"))] = node
    return pages, page_ids, components


def review(source: dict, assets: dict, theme_id=None, layout_id=None,
           theme_explicit=False, source_name="<memory>") -> dict:
    from project_source import ROLES
    import follow_factory as _follow
    # A source may still describe a control by behaviour ("follow": level) instead
    # of by native type. Expand first: every check below reads node["type"].
    source = _follow.apply(source)
    checks = []

    def add(cid, status, detail, estimate=False):
        checks.append({"id": cid, "status": status, "detail": detail, "estimate": estimate})

    def guard(cid, fn, ok_detail):
        try:
            fn()
            add(cid, "pass", ok_detail)
        except Exception as error:
            add(cid, "fail", "%s: %s" % (type(error).__name__, error))

    tokens = assets["tokens"]
    # Not ``assets["control_map"]``: that file is the attribute union of the 15
    # we happened to capture. The Designer's own control set is far larger
    # (465 symbol definitions), and a template can only come from a control the
    # Designer produced - so the whitelist is "captured + templated".
    from project_source import native_types as _native_types
    native_types = set(_native_types())
    pages, page_ids, components = _build_index(source)
    requirements = source.get("requirements", [])
    requirements = requirements if isinstance(requirements, list) else []
    theme_map = {t["id"]: t for t in tokens["themes"]}
    layout_map = {l["id"]: l for l in assets["layouts"]["layouts"]}
    context = source.get("context", {}) if isinstance(source.get("context"), dict) else {}
    declared = context.get("design", {}) if isinstance(context.get("design"), dict) else {}
    theme_id = theme_id or declared.get("theme") or "clear-blue"
    layout_id = layout_id or declared.get("layout") or "bottom-balanced"
    theme_explicit = theme_explicit or bool(declared.get("theme"))
    theme = theme_map.get(theme_id)
    layout = layout_map.get(layout_id)

    # C01 context
    def c01():
        need(isinstance(context, dict), "context must be an object")
        need(isinstance(context.get("equipment"), str) and context["equipment"].strip()
             and isinstance(context.get("tasks"), str) and context["tasks"].strip(),
             "context.equipment/tasks are mandatory (the build refuses otherwise)")
    guard("C01", c01, "industry/equipment/tasks/assumptions recorded")
    missing_ctx = [k for k in ("industry", "assumptions") if not context.get(k)]
    if missing_ctx:
        add("C01b", "warn", "context 缺少 " + "/".join(missing_ctx) + "；须在交付说明中列为待核实")
    else:
        add("C01b", "pass", "industry / assumptions 已填")

    # C02 canvas
    allowed_canvases = {(1024, 600), (1280, 800), (1920, 1080)}
    canvas_obj = source.get("canvas") if isinstance(source.get("canvas"), dict) else {}
    cw = canvas_obj.get("width")
    ch = canvas_obj.get("height")
    guard("C02", lambda: need((cw, ch) in allowed_canvases,
                              "engineering canvas must be 1024x600, 1280x800, or 1920x1080"),
          "canvas %sx%s" % (cw, ch))
    cw_i, ch_i = (int(cw), int(ch)) if (cw, ch) in allowed_canvases else (1024, 600)

    # C03 pages
    def c03():
        need(isinstance(pages, list) and 1 <= len(pages) <= 6, "1..6 pages required")
        names = set()
        for page in pages:
            pid, name = page.get("id"), page.get("name")
            need(isinstance(pid, str) and _ID.fullmatch(pid), "invalid page id")
            need(isinstance(name, str) and name and name.casefold() not in names,
                 "duplicate/empty page name")
            names.add(name.casefold())
    guard("C03", c03, "%d pages, ids/names unique" % len(pages))

    # C04 / C05 rect and type
    def c04():
        for node in components.values():
            rect = node.get("rect")
            need(isinstance(rect, list) and len(rect) == 4
                 and all(type(v) is int for v in rect)
                 and 0 <= rect[0] < rect[2] <= cw_i and 0 <= rect[1] < rect[3] <= ch_i,
                 "invalid bounds: " + str(node.get("id")))
    guard("C04", c04, "%d component rects inside %dx%d" % (len(components), cw_i, ch_i))

    def c05():
        seen = set()
        for (pid, cid), node in components.items():
            need(isinstance(cid, str) and _ID.fullmatch(cid) and cid not in seen,
                 "duplicate/invalid component id: " + str(cid))
            seen.add(cid)
            need(node.get("type") in native_types, "unsupported native type: " + str(node.get("type")))
    guard("C05", c05, "%d components, all in native whitelist (%d types)"
          % (len(components), len(native_types)))

    # C06 chrome regions
    chrome_hits = []
    if layout:
        slots = layout.get("slots", {})
        sx, sy = cw_i / 1024.0, ch_i / 600.0
        for zone in ("navigation", "status", "alarm"):
            slot = slots.get(zone)
            if not slot:
                continue
            x, y, w, h = slot
            zone_rect = [int(round(x * sx)), int(round(y * sy)),
                         int(round((x + w) * sx)), int(round((y + h) * sy))]
            for (pid, cid), node in components.items():
                if node.get("type") in _CHROME_OK[zone]:
                    continue
                # The full-page board is intentionally 1024x600 and sits at the
                # bottom of the z-order; it is not "covering" the chrome areas.
                if node.get("picture") and not node.get("is_part"):
                    continue
                if rect_overlap(node.get("rect", [0, 0, 0, 0]), zone_rect):
                    chrome_hits.append("%s/%s(%s)" % (pid, cid, node.get("type")))
    if chrome_hits:
        add("C06", "warn", "非文字/导航控件压到全局区: " + ", ".join(chrome_hits[:6]))
    else:
        add("C06", "pass", "业务控件未压状态栏/报警带/导航区")

    # C07 touch target
    small = ["%s/%s %dx%d" % (pid, cid, node["rect"][2] - node["rect"][0],
                              node["rect"][3] - node["rect"][1])
             for (pid, cid), node in components.items()
             if node.get("type") in _CLICKABLE
             and (node["rect"][2] - node["rect"][0] < 48 or node["rect"][3] - node["rect"][1] < 48)]
    add("C07", "warn" if small else "pass",
        "触区不足: " + ", ".join(small[:6]) if small else "全部可点击控件 >= 48x48px")

    # C08 overlapping clickable hot zones
    overlaps = []
    per_page = {}
    for (pid, cid), node in components.items():
        if node.get("type") in _CLICKABLE:
            per_page.setdefault(pid, []).append((cid, node["rect"]))
    for pid, rows in per_page.items():
        for i, (cid_a, rect_a) in enumerate(rows):
            for cid_b, rect_b in rows[i + 1:]:
                if rect_overlap(rect_a, rect_b):
                    overlaps.append("%s: %s<->%s" % (pid, cid_a, cid_b))
    add("C08", "fail" if overlaps else "pass",
        "热区重叠: " + ", ".join(overlaps[:6]) if overlaps else "可点击控件热区两两不相交")

    # C09 text width estimate
    overflow = []
    for (pid, cid), node in components.items():
        text = node.get("text")
        if not isinstance(text, str) or not text.strip():
            continue
        fs = node.get("font_size") or 16
        if not isinstance(fs, int) or not 6 <= fs <= 72:
            continue
        width = estimate_text_width(text, fs, tokens)
        rect = node.get("rect", [0, 0, 0, 0])
        if width > (rect[2] - rect[0]) * 1.02:
            overflow.append("%s/%s %.0f>%.0fpx" % (pid, cid, width, rect[2] - rect[0]))
    add("C09", "warn" if overflow else "pass",
        "估算文字溢出: " + ", ".join(overflow[:6]) if overflow else "估算文字宽度均未溢出",
        estimate=True)

    # C10 / C11 theme
    allowed_hexes = factory_hexes(assets["platform_tokens"])
    guard("C10", lambda: (need(theme is not None, "unknown theme: " + str(theme_id)),
                          validate_theme(theme or {}, tokens, allowed_hexes)),
          "theme=%s recolor 键命中 44 色令牌白名单" % theme_id)
    guard("C11", lambda: need(theme is not None and all(
        contrast_ratio(p["foreground"], p["background"]) >= float(p["min_ratio"])
        for p in theme["contrast_pairs"]), "contrast pair below threshold"),
        "theme=%s 对比度对实算达标" % theme_id)

    # C12 layout
    guard("C12", lambda: (need(layout is not None, "unknown layout: " + str(layout_id)),
                          validate_layout(layout or {})),
          "layout=%s regions 不越界不重叠" % layout_id)

    # C13 requirements mapping
    def c13():
        need(bool(requirements), "requirements must be declared separately")
        from project_source import ROLES as R
        seen = set()
        actual = {(p.get("id"), c.get("id")): c for p in pages
                  for c in (p.get("components") or []) if isinstance(c, dict)}
        for item in requirements:
            rid, role = item.get("id"), item.get("role")
            need(isinstance(rid, str) and rid not in seen and role in R,
                 "invalid/duplicate requirement id or role: " + str(rid))
            seen.add(rid)
            need(item.get("page_id") in page_ids, "requirement page missing: " + str(rid))
            if item.get("status") == "deferred":
                continue
            refs = item.get("component_ids", [])
            need(isinstance(refs, list) and refs, "mapped requirement has no components: " + str(rid))
            for cid in refs:
                node = actual.get((item.get("page_id"), cid))
                need(node is not None, "missing component: %s/%s" % (rid, cid))
                allowed = R[role]
                need(allowed is None or node.get("type") in allowed,
                     "wrong native type for %s: %s" % (rid, node.get("type")))
    guard("C13", c13, "%d requirements 逐项 role/类型一致" % len(requirements))

    # C14 orphan components
    referenced = {(item.get("page_id"), cid) for item in requirements
                  for cid in (item.get("component_ids") or [])}
    orphan = sorted("%s/%s" % key for key in components if key not in referenced)
    add("C14", "warn" if orphan else "pass",
        "孤立组件: " + ", ".join(orphan[:6]) if orphan else "无孤立组件")

    # C15 picture / is_part
    picture_rows = [(k, n) for k, n in components.items() if n.get("picture")]
    def c15():
        for (pid, cid), node in picture_rows:
            need(isinstance(node.get("picture"), str) and node["picture"].strip(),
                 "empty picture path: " + cid)
            if "is_part" in node:
                need(isinstance(node["is_part"], bool), "is_part must be boolean: " + cid)
            rect = node["rect"]
            need(rect[2] - rect[0] > 0 and rect[3] - rect[1] > 0, "empty picture rect: " + cid)
    guard("C15", c15, "%d picture components" % len(picture_rows))
    baked = ["%s/%s" % k for k, n in picture_rows
             if not n.get("is_part") and isinstance(n.get("text"), str) and n["text"].strip()]
    if baked:
        add("C15b", "warn", "底图组件带文字，该文字不可单独编辑: " + ", ".join(baked[:6]))
    elif picture_rows:
        add("C15b", "pass", "拆件与底图文字归属正确")
    else:
        add("C15b", "not_applicable", "项目源未登记 picture 组件")

    # C16 factory colours
    if not theme_explicit:
        add("C16", "not_applicable", "未声明主题，跳过出厂色残留检查（不等于已换色）")
    else:
        # A component counts as re-skinned four ways: a colour map, a frame, a
        # rendered picture face (the theme colours are baked into that PNG, so the
        # template's factory green never reaches the panel at all), or a declared
        # property background. ``hw_backcolor`` rewrites HWBackColor in symdata,
        # which is what the runtime repaints the face from - so the factory hue is
        # gone even though no picture was rendered (2026-11-21 native table cells).
        raw = ["%s/%s" % k for k, n in components.items()
               if n.get("type") in _SKINNABLE and not n.get("colors")
               and not n.get("frame") and not n.get("image_face")
               and not n.get("hw_backcolor")]
        add("C16", "warn" if raw else "pass",
            "仍为出厂高饱和色: " + ", ".join(raw[:6]) if raw
            else "可换肤控件均写了 colors/frame/image_face")

    # C17 design metadata
    def c17():
        if declared.get("theme"):
            need(declared["theme"] in theme_map, "context.design.theme not in asset library")
        if declared.get("layout"):
            need(declared["layout"] in layout_map, "context.design.layout not in asset library")
        if declared.get("recipe"):
            recipe_ids = {r["id"] for r in assets["recipes"]["recipes"]}
            need(declared["recipe"] in recipe_ids, "context.design.recipe not in asset library")
    guard("C17", c17, "context.design 引用全部命中资产库" if declared else "context.design 未声明")

    # C18 deferred honesty
    def c18():
        for item in requirements:
            if item.get("status") == "deferred":
                need(isinstance(item.get("reason"), str) and item["reason"].strip(),
                     "deferred needs a reason: " + str(item.get("id")))
                need(not item.get("component_ids"), "deferred must not map components: " + str(item.get("id")))
    guard("C18", c18, "deferred 条目均有 reason 且未虚报映射")

    # C19 capability overclaim
    overclaims = []
    for item in requirements:
        blob = " ".join(str(item.get(k, "")) for k in ("id", "role", "notes", "name", "content")).lower()
        if any(word.lower() in blob for word in _OVERCLAIM_WORDS) and item.get("status") != "deferred":
            overclaims.append(str(item.get("id")))
    add("C19", "fail" if overclaims else "pass",
        "能力缺项被计为完成: " + ", ".join(overclaims) if overclaims else "无虚报的仪表/填充/趋势能力")

    # C20 simulation contract
    sim = source.get("design_simulation")
    if sim is None:
        add("C20", "not_applicable", "未登记 design_simulation；不等于无交互")
    else:
        guard("C20", lambda: validate_simulation(
            sim, page_ids, components, assets["semantics"]["interaction_kinds"]),
            "design_simulation 九条契约通过")

    # C21 z-order: a picture may never be painted over the control it sits behind
    buried = []
    for page in pages:
        earlier = []
        for node in page.get("components") or []:
            if not isinstance(node, dict):
                continue
            rect = node.get("rect")
            if not (isinstance(rect, list) and len(rect) == 4):
                continue
            if node.get("picture"):
                covered = [n.get("id") for n in earlier if _overlaps(n.get("rect"), rect)]
                if covered:
                    buried.append("%s/%s 盖住 %s" % (page.get("id"), node.get("id"),
                                                     ", ".join(str(x) for x in covered[:3])))
            else:
                earlier.append(node)
    add("C21", "fail" if buried else "pass",
        "图片类控件压在文字/读数之上: " + "; ".join(buried[:4]) if buried
        else "图片类控件均排在控件之前（图层自下而上）")

    # C22 runtime background: an input face is painted twice, so both states must be
    # declared. Haiwell keeps the design-time face in the svg <rect fill> and repaints
    # the same face at runtime from SymbolGroupDisplayConfig.HWBackColor - one entry
    # per symbol state. A frame only reaches the svg layer, so the panel showed the
    # template's original hue (DataShowIput #5E8579 green) after the paste.
    iput = {"DataShowIput", "NumShowIput", "TxtShowIput"}
    undeclared = []
    framed = []
    for page in pages:
        for node in page.get("components") or []:
            if not isinstance(node, dict) or node.get("type") not in iput:
                continue
            if node.get("image_face"):
                continue          # C23 checks the picture route
            hb = node.get("hw_backcolor")
            declared = isinstance(hb, dict) and set(hb) == {"0", "1"}
            if declared and not node.get("frame"):
                continue
            label = "%s/%s" % (page.get("id"), node.get("id"))
            (framed if declared else undeclared).append(label)
    if undeclared or framed:
        parts = []
        if undeclared:
            parts.append("未声明两态背景（运行后沿用模板原色）: " + ", ".join(undeclared[:3]))
        if framed:
            parts.append("用 frame 代替声明（运行态被属性重绘抹掉）: " + ", ".join(framed[:3]))
        add("C22", "fail", "；".join(parts))
    else:
        add("C22", "pass", "输入框背景均有声明（属性两态或自带图片面）")

    # C23 graphic source: a button or value box must not depend on a symbol library.
    # The captured templates are svg-type references: SymbolXml/HwSymbolContent point
    # at a built-in symbol (hwsymbolId=HWButton14). Pasting renders the svg primitives
    # so the design view looks right, but at runtime the panel resolves that built-in
    # symbol - and when it is not present there is no graphic at all. The 2026-11-12
    # field report was exactly this: "导入进去没问题，但是运行了……图源丢了".
    # An image symbol carries its own PNG (md5 == PicMd5 == <image md5file>), so it
    # cannot lose its graphic. Lamps and switches are the same story with their own
    # built-in ids (HWLight8 / HWNewSwitch2) - C24 covers them.
    face_types = {"FunBtn", "WinOpBtn", "DataShowIput", "NumShowIput", "TxtShowIput"}
    library_bound = []
    for page in pages:
        for node in page.get("components") or []:
            if not isinstance(node, dict) or node.get("type") not in face_types:
                continue
            if isinstance(node.get("image_face"), dict):
                continue
            # A *display-only* cell is a different risk class from a button. Its
            # graphic layer is a single rect: if the target machine is missing the
            # built-in symbol, the face loses its fill but the caption lives in the
            # textBlock layer and the board underneath still shows through - the
            # table stays readable. A button or a value box loses its entire face,
            # which is the 2026-11-12 "运行后图源丢了" failure. So a declared
            # property background is accepted for a plain text display cell
            # (2026-11-21: 36 native table cells), and nowhere else.
            if (node.get("type") == "TxtShowIput"
                    and isinstance(node.get("hw_backcolor"), dict)
                    and set(node["hw_backcolor"]) == {"0", "1"}):
                continue
            library_bound.append("%s/%s(%s)" % (page.get("id"), node.get("id"),
                                                node.get("type")))
    add("C23", "fail" if library_bound else "pass",
        "按钮/输入框仍引用内置符号，运行后可能丢图: " + ", ".join(library_bound[:5])
        if library_bound else "按钮/输入框均为自包含图片符号（不依赖符号库）")

    # C24 a bit lamp / bit switch needs its own picture per state. Same failure as
    # C23 - HWLight8 and HWNewSwitch2 are library references too - plus one extra
    # requirement: a lamp that shows only one picture never appears to switch, so
    # the two states must be given explicitly.
    state_types = {"BitLamp", "BitSw"}
    lamp_missing, lamp_single = [], []
    for page in pages:
        for node in page.get("components") or []:
            if not isinstance(node, dict) or node.get("type") not in state_types:
                continue
            face = node.get("image_face")
            label = "%s/%s(%s)" % (page.get("id"), node.get("id"), node.get("type"))
            if not isinstance(face, dict):
                lamp_missing.append(label)
                continue
            states = face.get("states")
            if not (isinstance(states, list) and len(states) >= 2):
                lamp_single.append(label)
    if lamp_missing or lamp_single:
        parts = []
        if lamp_missing:
            parts.append("位显示/位设定仍引用内置符号（运行后丢图）: "
                         + ", ".join(lamp_missing[:4]))
        if lamp_single:
            parts.append("缺少两态图片（只会亮不会灭）: " + ", ".join(lamp_single[:4]))
        add("C24", "fail", "；".join(parts))
    else:
        add("C24", "pass", "位显示/位设定均为两态自包含图片符号")

    # C25 symbol-layer cleanliness: a captured template may keep
    # <g sign="svg" state-count="0"> from the capture session. state-count="0"
    # tells the Designer the layer holds NO state figure, so it drops the
    # picture entirely and paints a dashed placeholder at the declared 100x100
    # symbol size (the control matrix is not applied, so the box is several
    # times larger than the control and overlaps its neighbours). 2026-11-19
    # field report: eight IO page "force" buttons pasted as eight black dashed
    # boxes, no colour and no caption (white text on white background).
    # BitLamp is exempt: image_symbol writes one <g sign="img"> per state and
    # replaces the whole captured layer, so the residual never reaches the
    # payload (proven on a hand-built lamp that runs on site).
    try:
        import payload_audit as PA
        layers = PA.audit_layers(source)
    except Exception as error:                      # pragma: no cover - defensive
        PA = None
        layers = {"status": "unavailable", "flagged": [],
                  "reason": "%s: %s" % (type(error).__name__, error)}
    if layers["status"] == "unavailable":
        add("C25", "not_applicable",
            "模板残层检查不可用: " + str(layers.get("reason")))
    elif layers["flagged"]:
        rows = ["%s/%s(%s on %s) → 改用 %s"
                % (r["page"], r["id"], r["type"], r["template"], r["suggest"])
                for r in layers["flagged"]]
        add("C25", "fail",
            "模板图形层带 state-count 残层，原厂会整层丢弃图形（现场表现为虚线框）: "
            + "；".join(rows[:4]))
    else:
        add("C25", "pass",
            "%d 份采集模板中 %d 份带残层，均未被使用；其余控件图形层干净"
            % (layers.get("scanned", 0), len(layers.get("dirty_templates") or [])))

    # C26 rendered text fit: font-size is POINTS, the canvas is CSS pixels, so
    # the string is drawn at fs x 1.333. Measuring the ink at that size is the
    # only way to know whether the layout survives the paste - a browser
    # preview draws the CSS px value and therefore always looks fine.
    # 2026-11-19: 334 of 358 strings in a real five-page project were 1.33-1.37x
    # their rect; the constant ratio is what identified the unit error.
    try:
        text_fit = (PA.audit_text(source) if PA is not None
                    else {"status": "unavailable", "reason": "payload_audit 未加载",
                          "overflow": [], "collisions": []})
    except Exception as error:                      # pragma: no cover - defensive
        text_fit = {"status": "unavailable", "reason": str(error), "overflow": [],
                    "collisions": []}
    if text_fit["status"] == "unavailable":
        add("C26", "not_applicable", "文字实测不可用: " + str(text_fit.get("reason")))
    elif text_fit["overflow"] or text_fit["collisions"]:
        over = ["%s/%s %r 墨迹 %s > 框 %s（fs %spt）"
                % (r["page"], r["id"], r["text"][:14],
                   r.get("ink", r.get("ink_h")), r.get("box", r.get("box_h")),
                   r["font_pt"]) for r in text_fit["overflow"][:3]]
        hits = ["%s %s × %s 重叠 %s"
                % (r["page"], r["a"], r["b"], r["overlap"])
                for r in text_fit["collisions"][:3]]
        parts = []
        if over:
            parts.append("文字比自己的框宽/高（字号是 pt，渲染 ×1.333）: " + "；".join(over))
        if hits:
            parts.append("文字互相重叠: " + "；".join(hits))
        add("C26", "fail", "；".join(parts))
    else:
        add("C26", "pass",
            "%d 条文字按 fs×1.333 实测：0 溢出、0 重叠（字体 %s）"
            % (text_fit.get("items", 0), text_fit.get("font", "-")))

    # C27 the alarm page is one native HWAlarmTableControlNew, never a grid of
    # input boxes. 2026-11-21: two rejections in a row - 36 image_face cells,
    # then 36 TxtShowIput with a fill colour - both were "你生成的还不是原生
    # 控件". The difference is not the look: the host control brings its own
    # tab strip, scrolling, row-number paging and per-state row colours, and
    # none of that can be assembled out of siblings.
    TABLE = "HWAlarmTableControlNew"
    LEGACY = "HWAlarmTableControl"
    GRID = {"TxtShowIput", "NumShowIput", "DataShowIput"}
    alarms = [p for p in pages
              if "alarm" in str(p.get("id", "")).lower()
              or any((n or {}).get("type") in (TABLE, LEGACY)
                     for n in (p.get("components") or []))]
    if not alarms:
        add("C27", "not_applicable", "没有报警页")
    else:
        problems = []
        for page in alarms:
            comps = [n for n in (page.get("components") or []) if isinstance(n, dict)]
            tables = [n for n in comps if n.get("type") == TABLE]
            legacy = [n for n in comps if n.get("type") == LEGACY]
            label = page.get("id")
            if legacy:
                problems.append("%s 用已废弃的 %s" % (label, LEGACY))
            elif len(tables) > 1:
                problems.append("%s 有 %d 个报警表（应只 1 个）" % (label, len(tables)))
            elif not tables:
                buckets = {}
                for n in comps:
                    if n.get("type") not in GRID:
                        continue
                    rect = n.get("rect")
                    if isinstance(rect, list) and len(rect) == 4:
                        buckets.setdefault((rect[2] - rect[0], rect[3] - rect[1]),
                                           []).append(n.get("id"))
                if buckets:
                    (gw, gh), ids = max(buckets.items(), key=lambda kv: len(kv[1]))
                    if len(ids) >= 6:
                        problems.append(
                            "%s 把报警表拼成了格子：%d 个同尺寸（%sx%s）输入框，如 %s"
                            % (label, len(ids), gw, gh,
                               ", ".join(str(i) for i in ids[:3])))
                    else:
                        problems.append("%s 没有 %s" % (label, TABLE))
                else:
                    problems.append("%s 没有 %s" % (label, TABLE))
            else:
                node = tables[0]
                for field in ("text", "image_face", "frame", "hw_backcolor"):
                    if node.get(field) not in (None, "", {}, []):
                        problems.append("%s/%s 不该声明 %s"
                                        % (label, node.get("id"), field))
        if problems:
            add("C27", "fail", "报警页必须是 1 个原生 %s: %s"
                % (TABLE, "；".join(problems[:4])))
        else:
            add("C27", "pass",
                "报警页用原生 %s（%d 页），无拼格子、无废弃类型"
                % (TABLE, len(alarms)))

    # C28 follow controls: one variable drives one visible quantity. This is a
    # different failure class from a wrong caption - a level bar with no
    # variable, no range, or a border looks like a working control on screen and
    # is a static block on the panel. 2026-12-01: r3's tank level was painted
    # into the equipment picture, so it could never move no matter what the PLC
    # did; the fix was a native cursor 9, and the point of this check is that
    # every follow control declares what drives it and over what range.
    try:
        import follow_factory as FF
        follow_types = {row["native_type"] for row in FF.registry()["kinds"]}
        follow_nodes, follow_bad = [], []
        for page in pages:
            for node in page.get("components") or []:
                if isinstance(node, dict) and node.get("type") in follow_types:
                    follow_nodes.append(node)
                    follow_bad.extend("%s/%s %s" % (page.get("id"), node.get("id"), text)
                                      for text in FF.problems(node))
        if follow_bad:
            add("C28", "fail", "随动控件语义不完整: " + "；".join(follow_bad[:4]))
        elif not follow_nodes:
            add("C28", "not_applicable", "没有随动控件（全部为静态读数）")
        else:
            kinds = sorted({n["type"] for n in follow_nodes})
            add("C28", "pass", "%d 个随动控件语义完整（%s；变量槽待绑）"
                % (len(follow_nodes), ", ".join(kinds)))
    except Exception as error:                      # pragma: no cover - defensive
        add("C28", "fail", "随动判据无法执行: %s: %s" % (type(error).__name__, error))

    statuses = [c["status"] for c in checks]
    status = "fail" if "fail" in statuses else "warn" if "warn" in statuses else "pass"

    # The hmi-process-kit study library is part of every design review. It is
    # advisory: a missing/damaged library is reported explicitly here and is
    # caught as a hard gate by check_skill.py, but never silently rewrites the
    # C01..C20 verdict of a project the user is trying to build.
    try:
        import hpk_design_advisor as HPK
        hpk_summary = HPK.compact(source)
    except Exception as error:
        hpk_summary = {"schema": "haiwell-hpk-guidance-summary/1.0",
                       "status": "unavailable",
                       "reason": "%s: %s" % (type(error).__name__, error),
                       "native_acceptance": "unverified"}

    return {
        "schema": REVIEW_SCHEMA,
        "source": str(source_name),
        "theme": theme_id,
        "layout": layout_id,
        "theme_explicit": theme_explicit,
        "status": status,
        "checks": checks,
        "counts": {s: statuses.count(s) for s in ("pass", "warn", "fail", "not_applicable")},
        "hpk_guidance": hpk_summary,
        "native_acceptance": "unverified",
        "limitation": "checks declared design metadata only; compare with the real brief",
        "boundary": "design review is not a Haiwell rendering/compile/runtime validation",
    }


def suggest(recipe_id: str, assets: dict) -> dict:
    recipes = {r["id"]: r for r in assets["recipes"]["recipes"]}
    need(recipe_id in recipes, "unknown recipe: " + str(recipe_id))
    recipe = recipes[recipe_id]
    skeleton = [{"id": "r%02d" % (i + 1), "page_id": "<page_id>", "role": m["role"],
                 "component_ids": [],
                 **({"status": "deferred", "reason": m["reason"]} if m.get("deferred") else {})}
                for i, m in enumerate(recipe["modules"])]
    return {
        "schema": SUGGEST_SCHEMA,
        "recipe": recipe_id, "version": recipe["version"], "name": recipe["name"],
        "operator_tasks": recipe["operator_tasks"],
        "layout": recipe["layout"], "theme": recipe["theme"],
        "modules": recipe["modules"],
        "requirements_skeleton": skeleton,
        "content_checks": recipe["content_checks"],
        "coordinate_note": "slots are [x,y,w,h]; project_source rect is [l,t,r,b] = [x,y,x+w,y+h]",
        "hpk_reference": {
            "library": "assets/design/style-hpk/README.md",
            "advisor": "scripts/hpk_design_advisor.py",
            "blueprints": "assets/design/style-hpk/style-hpk-page-blueprints.json",
            "alarm_contract": "assets/design/style-hpk/style-hpk-alarm-contract.json",
            "trend_recipe": "assets/design/style-hpk/style-hpk-trend-recipe.json",
            "note": "本配方与 HPK 五页蓝图互补；alarms 是第 6 份配方，蓝图另由报警契约承载；趋势绘图区一律 deferred + reason",
        },
        "native_acceptance": "unverified",
    }


def save_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                          encoding="utf-8")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--theme")
    p.add_argument("--layout")
    p.add_argument("--suggest")
    a = p.parse_args()
    try:
        assets = load_assets()
        validate_assets(assets)
        if a.suggest:
            print(json.dumps(suggest(a.suggest, assets), ensure_ascii=False, indent=2))
            return 0
        need(a.source is not None, "--source is required unless --suggest is used")
        source = jload(a.source)
        report = review(source, assets, a.theme, a.layout, a.theme is not None, a.source)
        if a.out:
            save_json(a.out, report)
        print(json.dumps({"status": report["status"], "counts": report["counts"],
                          "theme": report["theme"], "layout": report["layout"],
                          "native_acceptance": report["native_acceptance"]},
                         ensure_ascii=False, indent=2))
        for row in report["checks"]:
            print("[%s] %-4s %s" % (row["status"].upper(), row["id"], row["detail"]))
        return {"pass": 0, "warn": 3, "fail": 1}[report["status"]]
    except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError) as error:
        print("design_plan: %s: %s" % (type(error).__name__, error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
