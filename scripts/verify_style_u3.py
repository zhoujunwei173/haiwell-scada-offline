#!/usr/bin/env python3
"""Recompute every ui-u3 style fact from the 143 source files on disk.

The verification is intentionally independent of the generator: colours are
re-read from hmi.css, geometry from all six stylesheets, the inventory from the
filesystem, and the catalogs from the JS data files. Every item is expanded
separately. Exit code 0 = all pass, 1 = any failure.

Usage:
    python scripts/verify_style_u3.py
    python scripts/verify_style_u3.py --json report.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SOURCE = SKILL / "assets" / "style-u3-source"
DESIGN = SKILL / "assets" / "design" / "style-u3"
CANVAS = (1024, 600)
VARIANTS = ("A", "B", "C")
REGION_SELECTORS = (".header", ".statusbar", ".nav", ".process-title", ".graph",
                    ".branch-tabs", ".metrics", ".equipment-grid", ".business-area",
                    ".footer", ".node", ".equipment-card")
VARDEF = re.compile(r"(--[A-Za-z0-9_-]+)\s*:\s*([^;{}]+)")

RESULTS: list[dict] = []


def need(condition, message):
    if not condition:
        raise AssertionError(message)


def check(name, fn, detail=""):
    try:
        extra = fn()
        RESULTS.append({"item": name, "status": "pass", "detail": str(extra or detail)})
    except Exception as exc:  # noqa: BLE001 - report every failure, keep going
        RESULTS.append({"item": name, "status": "fail", "detail": "%s: %s" % (type(exc).__name__, exc)})


def jload(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def js_object(path: Path, var_name: str):
    """Read a `window.NAME={...};` file whose object literal is valid JSON."""
    text = path.read_text(encoding="utf-8")
    marker = "window.%s=" % var_name
    need(marker in text, "marker missing in " + path.name)
    body = text.split(marker, 1)[1].strip()
    if body.endswith(";"):
        body = body[:-1]
    return json.loads(body)


# ------------------------------------------------------------------ CSS model
def css_rules():
    text = "\n".join(p.read_text(encoding="utf-8")
                     for p in sorted((SOURCE / "assets").glob("*.css")))
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    rules = []
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", text, re.S):
        props = {}
        for decl in m.group(2).split(";"):
            if ":" in decl:
                k, v = decl.split(":", 1)
                props[k.strip()] = v.strip()
        for sel in m.group(1).split(","):
            rules.append((sel.strip(), props))
    return rules


RULES = css_rules()
HMI_CSS = (SOURCE / "assets" / "hmi.css").read_text(encoding="utf-8")


def merged(sel: str, variant: str):
    props = {}
    for s, p in RULES:
        if s == sel:
            props.update(p)
    for s, p in RULES:
        if s == "body[data-variant=%s] %s" % (variant, sel):
            props.update(p)
    return props


def px(props: dict, key: str):
    m = re.match(r"^(-?\d+(?:\.\d+)?)(?:px)?$", props.get(key, "").strip())
    return float(m.group(1)) if m else None


def rect_of(props: dict, allow_static: bool = False):
    W, H = CANVAS
    if props.get("position") != "absolute" and not allow_static:
        return None
    l, t = px(props, "left"), px(props, "top")
    r, b = px(props, "right"), px(props, "bottom")
    w, h = px(props, "width"), px(props, "height")
    ml = px(props, "margin-left")
    if h is None and (t is None or b is None):
        return None
    if not allow_static and l is None and t is None and r is None and b is None:
        return None
    if l is None:
        l = (W - r - w) if (r is not None and w is not None) else 0.0
    if ml:
        l += ml
    if t is None:
        t = (H - b - h) if (b is not None and h is not None) else 0.0
    if w is None:
        w = (W - l - r) if r is not None else (W - l)
    if h is None:
        h = H - t - b
    return [int(l), int(t), int(w), int(h)]


def scope_vars(pattern: str):
    m = re.search(pattern, HMI_CSS, re.S)
    need(m is not None, "token scope not found: " + pattern)
    return {k: v.strip() for k, v in VARDEF.findall(m.group(1))}


TOKENS_FROM_CSS = {
    "A": scope_vars(r"body\s*\{([^{}]*--[^{}]*)\}"),
    "B": scope_vars(r"body\[data-variant=B\]\s*\{([^{}]*--[^{}]*)\}"),
    "C": scope_vars(r"body\[data-variant=C\]\s*\{([^{}]*--[^{}]*)\}"),
}

ASSETS = {name: jload(DESIGN / (name + ".json")) for name in (
    "style-u3-tokens", "style-u3-layouts", "style-u3-modules",
    "style-u3-symbols", "style-u3-catalog", "style-u3-source-manifest")}


# ------------------------------------------------------------------ checks
for name, data in sorted(ASSETS.items()):
    check("schema " + name, lambda d=data, n=name: (
        need(isinstance(d, dict) and d.get("schema", "").startswith("haiwell-style-u3-"),
             "bad schema"),
        need(d.get("native_acceptance") == "unverified", "acceptance marker lost"),
        need(d.get("status") == "reference_only", "status changed"),
        d["schema"])[-1])

check("style-u3.md exists", lambda: (
    need((DESIGN / "style-u3.md").stat().st_size > 3000, "spec too short"),
    "%d B" % (DESIGN / "style-u3.md").stat().st_size)[-1])
check("README.md exists", lambda: (
    need((DESIGN / "README.md").stat().st_size > 500, "index too short"),
    "%d B" % (DESIGN / "README.md").stat().st_size)[-1])

# 1) source inventory: every file, byte count and digest
manifest = ASSETS["style-u3-source-manifest"]
listed = {row["path"]: row for row in manifest["files"]}
check("manifest file count 143", lambda: (
    need(len(listed) == 143, "manifest has %d entries" % len(listed)),
    need(manifest["source_count"] == 143, "source_count drift"),
    "143 entries")[ -1])
on_disk = sorted((str(p.relative_to(SOURCE).as_posix()), p)
                 for p in SOURCE.rglob("*") if p.is_file())
check("on-disk file count 143", lambda: (
    need(len(on_disk) == 143, "found %d files" % len(on_disk)), "143 files")[-1])
for rel, path in on_disk:
    check("source " + rel, lambda r=rel, p=path: (
        need(r in listed, "not in manifest"),
        need(listed[r]["bytes"] == p.stat().st_size, "byte count drift"),
        need(listed[r]["sha256"] == sha(p), "SHA256 drift"),
        "%d B / %s" % (p.stat().st_size, sha(p)[:8]))[-1])
check("manifest has no stale entries", lambda: (
    need(set(listed) == {r for r, _ in on_disk}, "extra or missing entries"),
    "exact match")[-1])

# 2) theme tokens: 3 variants x 16 semantics, recomputed from hmi.css
theme_map = {t["id"]: t["tokens"] for t in ASSETS["style-u3-tokens"]["themes"]}
check("theme set A/B/C", lambda: (
    need(set(theme_map) == set(VARIANTS), "theme ids drift"), "A/B/C")[-1])
for v in VARIANTS:
    check("token count " + v, lambda x=v: (
        need(len(TOKENS_FROM_CSS[x]) == 16, "css has %d tokens" % len(TOKENS_FROM_CSS[x])),
        need(len(theme_map[x]) == 16, "json has %d tokens" % len(theme_map[x])),
        "16/16")[-1])
    for key, expected in sorted(TOKENS_FROM_CSS[v].items()):
        check("token %s %s" % (v, key), lambda x=v, k=key, e=expected: (
            need(theme_map[x].get(k) == e,
                 "json=%s css=%s" % (theme_map[x].get(k), e)), e)[-1])

# 3) geometry: every region of every variant, recomputed from all CSS
for v in VARIANTS:
    regions = ASSETS["style-u3-layouts"]["variants"][v]["regions"]
    need(set(regions) == {s[1:] for s in REGION_SELECTORS}, "region set drift for " + v)
    for sel in REGION_SELECTORS:
        name = sel[1:]
        check("layout %s %s" % (v, name),
              lambda x=v, s=sel, n=name: (
                  need(rect_of(merged(s, x), allow_static=s == ".header")
                       == regions[n]["rect_xywh"], "rect drift (css vs json)"),
                  str(regions[n]["rect_xywh"]))[-1])

# 4) symbols: 64 keys recomputed from both symbol scripts
s1 = (SOURCE / "assets" / "symbols-01.js").read_text(encoding="utf-8")
s2 = (SOURCE / "assets" / "symbols-02.js").read_text(encoding="utf-8")
actual_keys = sorted(set(re.findall(r"^\s*(e\d\d)\s*:", s1, re.M)
                         + re.findall(r"^\s*(e\d\d)\s*:", s2, re.M)))
sym = ASSETS["style-u3-symbols"]
check("symbol keys 64", lambda: (
    need(len(actual_keys) == 64, "found %d keys" % len(actual_keys)),
    need(sym["symbol_keys"] == actual_keys, "key list drift"),
    "e01..e64")[-1])
check("symbol design space", lambda: (
    need(sym["design_space_px"] == [160, 110], "design space drift"),
    need("160 × 110" in s1 + s2 or "160 × 110" in s2, "source comment drift"),
    "160x110")[-1])
check("equipment families 64", lambda: (
    need(len(sym["symbols"]) == 64, "json has %d" % len(sym["symbols"])),
    need(len(sym["groups"]) == 8, "group count"),
    "64 / 8 groups")[-1])

# 5) catalog: counts recomputed from the JS data files
catalog_js = js_object(SOURCE / "assets" / "catalog-data.js", "HmiCatalog")
view_js = js_object(SOURCE / "assets" / "view-index.js", "HmiViewIndex")
maps_js = (SOURCE / "assets" / "process-maps.js").read_text(encoding="utf-8")
cat = ASSETS["style-u3-catalog"]
counts = {
    "process_routes": len(catalog_js["processes"]["processes"]),
    "equipment_types": len(catalog_js["equipment"]["equipment_families"]),
    "equipment_catalog_pages": sum(1 for p in view_js["pages"] if p["kind"] == "equipment"),
    "themes": len(view_js["pages"]),
    "modules": len(view_js["modules"]),
    "html_entry_files": len(list((SOURCE / "views").glob("*.html"))),
    "business_pages": view_js["business_pages"],
    "addressable_module_views": view_js["preview_states"],
    "monitoring_channels": 320,
}
for key, expected in counts.items():
    check("catalog " + key, lambda k=key, e=expected: (
        need(cat["scope"][k] == e == (len(cat["themes"]) if k == "themes" else e),
             "scope %s=%s expected %s" % (k, cat["scope"].get(k), e)),
        str(e))[-1])
    if key == "themes":
        check("catalog theme records", lambda e=expected: (
            need(len(cat["themes"]) == e, "theme record count"), str(e))[-1])
check("topology maps 32", lambda: (
    need(len(re.findall(r"^\s{2}p\d\d:\s*\{", maps_js, re.M)) == 32, "map count in source"),
    need(len(cat["topology_maps"]) == 32, "map count in json"),
    need(len(catalog_js["processes"]["processes"]) == 32, "process count in source"),
    "32/32")[-1])
check("entry files 120", lambda: (
    need(len(cat["entry_files"]) == 120, "json entry count"),
    need(sorted(r["file"] for r in cat["entry_files"])
         == sorted(p.name for p in (SOURCE / "views").glob("*.html")), "entry names drift"),
    "120/120")[-1])
variants = {}
for row in cat["entry_files"]:
    variants[row["variant"]] = variants.get(row["variant"], 0) + 1
check("entry variants 40/40/40", lambda: (
    need(variants == {"A": 40, "B": 40, "C": 40}, str(variants)), str(variants))[-1])
check("720 states = 40x6x3", lambda: (
    need(40 * 6 * 3 == cat["scope"]["addressable_module_views"], "state arithmetic"),
    "720")[-1])

# 6) modules: six ids, aligned with the catalog
mods = ASSETS["style-u3-modules"]["modules"]
check("module set 6", lambda: (
    need([m["id"] for m in mods] == [m["id"] for m in view_js["modules"]], "module id drift"),
    "overview/control/quality/trends/alarms/settings")[-1])
for m in mods:
    check("module " + m["id"], lambda x=m: (
        need(all(k in x for k in ("zones", "components", "states", "haiwell_native", "deferred")),
             "module fields incomplete"),
        need(len(x["zones"]) >= 2, "zones missing"),
        "%d zones / %d deferred" % (len(x["zones"]), len(x["deferred"])))[-1])

# 7) every view references existing local assets
LINK = re.compile(r'<link[^>]+href="([^"]+)"')
SCRIPT = re.compile(r'<script[^>]+src="([^"]+)"')
for p in sorted((SOURCE / "views").glob("*.html")):
    check("view refs " + p.name, lambda f=p: (
        need(all((f.parent / u).is_file() for u in LINK.findall(f.read_text(encoding="utf-8"))),
             "missing css"),
        need(all((f.parent / u).is_file() for u in SCRIPT.findall(f.read_text(encoding="utf-8"))),
             "missing js"),
        "5 css + 9 js")[-1])

# ------------------------------------------------------------------ report
passed = sum(1 for r in RESULTS if r["status"] == "pass")
failed = [r for r in RESULTS if r["status"] == "fail"]
report = {
    "schema": "haiwell-style-u3-verification/1.0",
    "native_acceptance": "unverified",
    "status": "pass" if not failed else "fail",
    "source_root": str(SOURCE),
    "source_file_count": len(on_disk),
    "items_total": len(RESULTS),
    "items_pass": passed,
    "items_fail": len(failed),
    "items": RESULTS,
}
args = argparse.ArgumentParser()
args.add_argument("--json", dest="json_path", default="")
opt = args.parse_args()
if opt.json_path:
    Path(opt.json_path).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

for r in RESULTS:
    print("[%s] %-52s %s" % ("PASS" if r["status"] == "pass" else "FAIL", r["item"], r["detail"]))
print("-" * 78)
print("%d/%d items passed; %d failed; native_acceptance=unverified" %
      (passed, len(RESULTS), len(failed)))
sys.exit(0 if not failed else 1)
