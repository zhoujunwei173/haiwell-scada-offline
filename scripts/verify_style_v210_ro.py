"""Independent, item-by-item verification of the V210 RO style library.

Recomputes everything from the byte-exact source archive bundled in the skill and
from the on-disk style assets. Does not trust any value produced at build time.

Usage:
    python scripts/verify_style_v210_ro.py
    python scripts/verify_style_v210_ro.py --json report.json
Exit code 0 = every item passed.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
STYLE = SKILL / "assets" / "design" / "style-v210-ro"
ZIP = SKILL / "assets" / "style-v210-ro-source.zip"
PAGES = ["overview", "manual", "parameters", "io", "maintenance"]
HEX = re.compile(r"#[0-9a-fA-F]{6}\b")
GRAD = re.compile(r'<linearGradient[^>]*id="([^"]+)"[^>]*>(.*?)</linearGradient>', re.S)
STOP = re.compile(r'<stop[^>]*stop-color="(#[0-9a-fA-F]{6})"', re.I)
GROUP = re.compile(r'<g[^>]*id="([^"]+)"')

ITEMS: list[dict] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    ITEMS.append({"name": name, "status": "pass" if ok else "fail",
                  "detail": str(detail)[:300]})


def eq(name: str, actual, expected) -> None:
    check(name, actual == expected, f"actual={actual!r} expected={expected!r}")


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def jload(name: str) -> dict:
    return json.loads((STYLE / name).read_text(encoding="utf-8"))


def zread(z: zipfile.ZipFile, name: str) -> bytes:
    return z.read(name)


def main() -> int:
    # ---------------------------------------------------------- assets exist
    assets = {
        "tokens": "style-v210-ro-tokens.json",
        "layouts": "style-v210-ro-layouts.json",
        "pages": "style-v210-ro-pages.json",
        "symbols": "style-v210-ro-symbols.json",
        "components": "style-v210-ro-components.json",
        "manifest": "style-v210-ro-source-manifest.json",
    }
    A = {}
    for key, fn in assets.items():
        p = STYLE / fn
        check(f"asset exists: {fn}", p.is_file())
        if not p.is_file():
            return finish()
        try:
            A[key] = json.loads(p.read_text(encoding="utf-8"))
            check(f"asset parses: {fn}", isinstance(A[key], dict))
            check(f"asset has schema: {fn}", bool(A[key].get("schema")))
            check(f"asset non-trivial: {fn}", len(p.read_text(encoding="utf-8")) > 100)
        except Exception as exc:
            check(f"asset parses: {fn}", False, exc)
            return finish()

    for doc in ("style-v210-ro.md", "README.md"):
        p = STYLE / doc
        check(f"doc exists: {doc}", p.is_file())
        if p.is_file():
            check(f"doc non-trivial: {doc}", len(p.read_text(encoding="utf-8")) > 100)

    # ---------------------------------------------------------- archive
    check("archive exists", ZIP.is_file())
    if not ZIP.is_file():
        return finish()
    z = zipfile.ZipFile(ZIP)
    names = sorted(n for n in z.namelist() if not n.endswith("/"))
    man = A["manifest"]
    eq("archive entry count", len(names), man["file_count"])
    eq("archive entry count == manifest rows", len(names), len(man["files"]))
    eq("archive field in manifest", man["archive"], "../../style-v210-ro-source.zip")
    eq("manifest file_count", man["file_count"], 75)
    eq("manifest total_bytes", man["total_bytes"],
       sum(r["bytes"] for r in man["files"]))
    eq("archive name set == manifest path set", names,
       sorted(r["path"] for r in man["files"]))
    for row in man["files"]:
        data = z.read(row["path"])
        check(f"sha256 {row['path']}", sha(data) == row["sha256"],
              f"bytes={len(data)}")
        eq(f"bytes {row['path']}", len(data), row["bytes"])

    # ---------------------------------------------------------- exclusions
    needle = "MC" + "GS"
    foreign = []
    for n in names:
        if Path(n).suffix.lower() in {".md", ".py", ".json", ".html", ".js",
                                      ".css", ".ps1", ".cmd", ".cjs"}:
            try:
                if needle in z.read(n).decode("utf-8"):
                    foreign.append(n)
            except UnicodeDecodeError:
                pass
    eq("foreign-vocabulary file set", foreign,
       sorted(man["plaintext_exclusions"]["files"]))
    plain = sorted(p.name for p in (STYLE / "equipment").glob("*.svg"))
    eq("plain SVG copy count", len(plain), 8)
    eq("plain SVG copy list", plain,
       sorted(Path(p).name for p in man["plain_svg_copies"]))
    for p in sorted((STYLE / "equipment").glob("*.svg")):
        eq(f"plain SVG byte-identical {p.name}", sha(p.read_bytes()),
           sha(z.read("equipment/" + p.name)))
        check(f"plain SVG well-formed {p.name}",
              "<svg" in p.read_text(encoding="utf-8") and "</svg>" in p.read_text(encoding="utf-8"))

    # ---------------------------------------------------------- source objects
    models = {p: json.loads(zread(z, f"models/{p}.json").decode("utf-8")) for p in PAGES}
    pages_json = json.loads(zread(z, "pages.json").decode("utf-8"))
    catalog = json.loads(zread(z, "equipment-catalog.json").decode("utf-8"))
    inventory = json.loads(zread(z, "component-inventory.json").decode("utf-8"))
    source_inv = json.loads(zread(z, "source-element-inventory.json").decode("utf-8"))
    browser = json.loads(zread(z, "checks/browser-report.json").decode("utf-8"))
    ownership = json.loads(zread(z, "checks/ownership-and-ports.json").decode("utf-8"))
    flow_atlas = json.loads(zread(z, "checks/flow-and-atlas.json").decode("utf-8"))
    startup = json.loads(zread(z, "checks/startup-portability-report.json").decode("utf-8"))
    preview_js = zread(z, "preview.js").decode("utf-8")
    bundle = json.loads(zread(z, "models.js").decode("utf-8")[
        len("window.HMI_DATA="):].rstrip().rstrip(";"))
    brief = zread(z, "project-brief.md").decode("utf-8")
    reuse = json.loads(zread(z, "reuse-record.json").decode("utf-8"))

    allc = []
    for p in PAGES:
        for c in models[p]["components"]:
            allc.append(dict(c, _page=p))
    by_id = {(c["_page"], c["id"]): c for c in allc}

    eq("pages.json order", [x["id"] for x in pages_json["pages"]], PAGES)
    eq("page count", A["pages"]["page_count"], 5)
    eq("page_order asset", A["pages"]["page_order"], PAGES)
    for p in PAGES:
        eq(f"models.js bundle == models/{p}.json", bundle["models"][p], models[p])
        eq(f"canvas width {p}", models[p]["width"], 1024)
        eq(f"canvas height {p}", models[p]["height"], 600)
    eq("component total", len(allc), 369)
    eq("component inventory total", len(inventory), 369)
    eq("source native_object_instances", source_inv["native_object_instances"], 369)
    eq("source_elements", source_inv["source_elements"], 615)
    eq("production_assets", source_inv["production_assets"], 0)
    eq("asset component_total", A["components"]["component_total"], 369)
    eq("asset per_page", A["components"]["per_page"],
       dict(collections.Counter(c["_page"] for c in allc)))

    kinds = dict(collections.Counter(c["kind"] for c in allc))
    eq("asset kinds", A["components"]["kinds"], kinds)
    eq("kind count", len(kinds), 9)
    for k, n in kinds.items():
        eq(f"kind count {k}", n, sum(1 for c in allc if c["kind"] == k))

    # ---------------------------------------------------------- tokens
    T = A["tokens"]
    eq("approved color name", T["approved_color_name"], reuse["approved_color"])
    eq("canvas_wh", T["canvas_wh"], [1024, 600])
    eq("rect_convention", T["rect_convention"], "ltrb")
    eq("status", T["status"], "reference_only")
    eq("native_acceptance", T["native_acceptance"], "unverified")
    themes = {p: models[p]["project"]["theme"] for p in PAGES}
    for p in PAGES:
        for k, v in themes["overview"].items():
            eq(f"theme {p}/{k}", themes[p].get(k), v)
            eq(f"token theme/{k}", T["theme"].get(k), v)
    eq("theme consistent across pages", T["theme_consistent_across_pages"],
       len({json.dumps(t, sort_keys=True) for t in themes.values()}) == 1)
    eq("theme token count", len(T["theme"]), 8)

    def svg_hex(s):
        return [x.upper() for x in HEX.findall(s)]

    def from_preview(pattern):
        m = re.search(pattern, preview_js)
        assert m, pattern
        return m.group(1).upper()

    switch = next(c for c in allc if c["kind"] == "bit_switch")
    lamp = next(c for c in allc if c["kind"] == "lamp")
    nav_a = by_id[("overview", "nav_overview")]
    nav_i = by_id[("overview", "nav_manual")]
    pipe = by_id[("overview", "pipe_0")]
    level = next(c for c in allc if c["kind"] == "percentage_fill")
    strip = by_id[("overview", "alarm_strip")]
    expected_semantic = {
        "alarm_strip_normal": {"background": strip["background_color"],
                               "text": from_preview(r":forceCount\?'#[0-9A-Fa-f]{6}':'(#[0-9A-Fa-f]{6})'")},
        "alarm_strip_active_alarm": {
            "background": from_preview(r"e\.style\.background=alarm\?'(#[0-9A-Fa-f]{6})'"),
            "text": from_preview(r"e\.style\.color=alarm\?'(#[0-9A-Fa-f]{6})'")},
        "alarm_strip_force_hint": {
            "background": from_preview(r":forceCount\?'(#[0-9A-Fa-f]{6})':n\.background_color"),
            "text": from_preview(r":forceCount\?'(#[0-9A-Fa-f]{6})':'#537493'")},
        "pending_parameter_text": from_preview(r"dirty\?'(#[0-9A-Fa-f]{6})':D\.theme\.muted"),
        "forced_source_text": from_preview(r"force\[d\]===null\?D\.theme\.muted:'(#[0-9A-Fa-f]{6})'"),
        "button_idle": {"face": svg_hex(switch["states"]["s0"])[0],
                        "border": svg_hex(switch["states"]["s0"])[1],
                        "text": switch["state_colors"]["s0"]},
        "button_active": {"face": svg_hex(switch["states"]["s1"])[0],
                          "text": switch["state_colors"]["s1"]},
        "navigation_idle": {"face": svg_hex(nav_i["states"]["s0"])[0],
                            "text": nav_i["font"]["color"]},
        "navigation_active": {"face": svg_hex(nav_a["states"]["s0"])[0],
                              "text": nav_a["font"]["color"]},
        "navigation_hover_face": svg_hex(nav_a["states"]["s1"])[0],
        "lamp_off": svg_hex(lamp["states"]["s0"])[0],
        "lamp_on": svg_hex(lamp["states"]["s1"])[0],
        "pipe_shadow": svg_hex(pipe["svg"])[0],
        "pipe_highlight": svg_hex(pipe["svg"])[1],
        "level_fill": level["fill_color"],
        "level_track": level["background_color"],
    }
    for k, v in expected_semantic.items():
        eq(f"semantic color {k}", T["semantic_colors"].get(k), v)
    card = by_id[("overview", "kpi_card0")]
    eq("semantic card_face", T["semantic_colors"]["card_face"], svg_hex(card["svg"])[0])
    eq("semantic card_radius_px", T["semantic_colors"]["card_radius_px"],
       float(re.search(r'\brx="([\d.]+)"', card["svg"]).group(1)))

    # typography recount
    fs = collections.Counter()
    fw = collections.Counter()
    fc = collections.Counter()
    fam = collections.Counter()
    for c in allc:
        f = c.get("font")
        if f:
            fs[f["size_px"]] += 1
            fw[f["weight"]] += 1
            fc[f["color"].upper()] += 1
            fam[f["family"]] += 1
    eq("typography sizes", T["typography"]["sizes_px_with_counts"],
       {str(k): v for k, v in sorted(fs.items())})
    eq("typography weights", T["typography"]["weights_with_counts"],
       {str(k): v for k, v in sorted(fw.items())})
    eq("typography colors", T["typography"]["text_colors_with_counts"],
       dict(fc.most_common()))
    eq("typography family", T["typography"]["family"], fam.most_common(1)[0][0])
    eq("font field total", sum(fs.values()), 246)
    for key, cid in (("system_title_px", "system_title"), ("page_title_px", "page_title"),
                     ("section_title_px", "process_title")):
        eq(f"ladder {key}", T["typography"]["ladder"][key],
           by_id[("overview", cid)]["font"]["size_px"])
    eq("ladder reading_px", T["typography"]["ladder"]["reading_px"],
       next(c["font"]["size_px"] for c in allc if c["kind"] == "numeric_output"))
    for px in (10, 11, 12):
        check(f"ladder size {px} present in source", px in fs)

    # geometry recount
    def rx(s):
        return float(re.search(r'\brx="([\d.]+)"', s).group(1))

    strokes = [float(x) for x in re.findall(r'stroke-width="([\d.]+)"', pipe["svg"])]
    equip_svg = zread(z, "equipment/raw_tank.svg").decode("utf-8")
    outline_mode = float(collections.Counter(
        re.findall(r'stroke-width="([\d.]+)"', equip_svg)).most_common(1)[0][0])
    heights = [c["rect"][3] - c["rect"][1] for c in allc
               if c["kind"] in ("bit_switch", "navigation")]
    sep = next(c for c in allc if c.get("role") == "separator")
    nav0, nav1 = nav_a["rect"], by_id[("overview", "nav_manual")]["rect"]
    kpi0 = by_id[("overview", "kpi_card0")]["rect"]
    kpi1 = by_id[("overview", "kpi_card1")]["rect"]
    kpi3 = by_id[("overview", "kpi_card3")]["rect"]
    proc = by_id[("overview", "process_card")]["rect"]
    geo_expected = {
        "page_margin_x_px": by_id[("overview", "system_title")]["rect"][0],
        "content_left_px": by_id[("overview", "page_title")]["rect"][0],
        "content_right_px": kpi3[2],
        "content_top_px": kpi0[1],
        "content_bottom_px": proc[3],
        "status_bar_h_px": by_id[("overview", "status_background")]["rect"][3],
        "alarm_strip_h_px": strip["rect"][3] - strip["rect"][1],
        "sidebar_w_px": by_id[("overview", "sidebar")]["rect"][2],
        "card_radius_px": rx(card["svg"]),
        "button_radius_px": rx(switch["states"]["s0"]),
        "button_min_height_px": min(heights),
        "button_max_height_px": max(heights),
        "separator_height_px": sep["rect"][3] - sep["rect"][1],
        "pipe_stroke_px": max(strokes),
        "pipe_highlight_px": min(strokes),
        "equipment_outline_mode_px": outline_mode,
        "kpi_card_wh": [kpi0[2] - kpi0[0], kpi0[3] - kpi0[1]],
        "kpi_gap_x_px": kpi1[0] - kpi0[2],
        "navigation_button_wh": [nav0[2] - nav0[0], nav0[3] - nav0[1]],
        "navigation_step_y_px": nav1[1] - nav0[1],
    }
    for k, v in geo_expected.items():
        eq(f"geometry {k}", T["geometry"][k], v)
    eq("geometry key count", len(T["geometry"]), len(geo_expected))

    # ---------------------------------------------------------- layouts
    L = A["layouts"]
    eq("layouts rect_convention", L["rect_convention"], "ltrb")
    eq("layouts canvas", L["canvas_wh"], [1024, 600])
    eq("brief geometry recorded", L["brief_geometry_from_project_brief"],
       {"status_bar": [0, 0, 1024, 64], "alarm_strip": [0, 64, 1024, 28],
        "sidebar": [0, 92, 160, 508], "content_left": 180, "content_right": 1004})
    for token in ("[0,0,1024,64]", "[0,64,1024,28]", "[0,92,160,508]", "x180", "1004"):
        check(f"brief text contains {token}", token.replace(" ", "") in brief.replace(" ", ""))
    frame_ids = ["background", "status_background", "alarm_strip", "sidebar",
                 "sim_badge", "footer_plate"]
    public = {
        "background": "background", "status_bar": "status_background",
        "alarm_strip": "alarm_strip", "sidebar": "sidebar", "sim_badge": "sim_badge",
        "footer_plate": "footer_plate", "page_title": "page_title",
        "page_caption": "page_caption",
    }
    for key, cid in public.items():
        eq(f"public_frame {key}", L["public_frame"][key], by_id[("overview", cid)]["rect"])
    for p in PAGES:
        for cid in frame_ids:
            eq(f"frame {p}/{cid}", L["pages"][p]["frame"][cid], by_id[(p, cid)]["rect"])
            eq(f"frame identical {p}/{cid}", by_id[(p, cid)]["rect"],
               by_id[("overview", cid)]["rect"])
    eq("public_frame_identical_on_all_pages", L["public_frame_identical_on_all_pages"], True)
    nav_rects = [by_id[("overview", f"nav_{p}")]["rect"] for p in PAGES]
    eq("navigation button_rects", L["navigation"]["button_rects_ltrb"], nav_rects)
    eq("navigation icon rect", L["navigation"]["icon_rect_ltrb"],
       by_id[("overview", "icon_overview")]["rect"])
    for p in PAGES:
        regions = L["pages"][p]["regions"]
        expected = {}
        for c in models[p]["components"]:
            if (c["kind"] == "picture" and c.get("role") in
                    ("layout", "equipment", "pipe", "flow_arrow", "icon", "separator", "background")) or \
                    (c["kind"] == "label" and c.get("role") == "separator"):
                expected[c["id"]] = {"rect_ltrb": c["rect"], "role": c["role"], "z": c["z"]}
        eq(f"regions set {p}", sorted(regions), sorted(expected))
        for cid, info in expected.items():
            eq(f"region {p}/{cid}", regions.get(cid), info)
        eq(f"cards {p}", L["pages"][p]["cards"],
           {cid: i["rect_ltrb"] for cid, i in expected.items()
            if i["role"] == "layout" and cid not in frame_ids})
        eq(f"component_count {p}", L["pages"][p]["component_count"],
           len(models[p]["components"]))

    # ---------------------------------------------------------- components
    C = A["components"]
    eq("components rect_convention", C["rect_convention"], "ltrb")
    eq("components rows", len(C["components"]), 369)
    for i, (row, src) in enumerate(zip(C["components"], allc)):
        eq(f"component[{i}] page", row["page"], src["_page"])
        eq(f"component[{i}] id", row["id"], src["id"])
        eq(f"component[{i}] kind", row["kind"], src["kind"])
        eq(f"component[{i}] role", row["role"], src.get("role"))
        eq(f"component[{i}] rect", row["rect_ltrb"], src["rect"])
        eq(f"component[{i}] z", row["z"], src["z"])

    # ---------------------------------------------------------- symbols
    S = A["symbols"]
    eq("master_count", S["master_count"], 8)
    eq("masters in asset", len(S["masters"]), len(catalog["equipment"]))
    eq("process node count", S["process_flow"]["node_count"],
       len(catalog["process_flow"]["nodes"]))
    eq("process connection count", S["process_flow"]["connection_count"],
       len(catalog["process_flow"]["connections"]))
    eq("process nodes", S["process_flow"]["nodes"], catalog["process_flow"]["nodes"])
    eq("process connections", S["process_flow"]["connections"],
       catalog["process_flow"]["connections"])
    eq("draw rule representation", catalog["equipment"][0]["representation"],
       "refined_pseudo_3d")
    for row, e in zip(S["masters"], catalog["equipment"]):
        mid = e["id"]
        raw = zread(z, e["source_file"]).decode("utf-8")
        eq(f"master {mid} id", row["id"], mid)
        eq(f"master {mid} design_size", row["design_size_px"], e["design_size_px"])
        eq(f"master {mid} ui_size", row["ui_size_px"], e["ui_size_px"])
        eq(f"master {mid} layers", row["mechanical_layers"], e["mechanical_layers"])
        eq(f"master {mid} svg groups", row["svg_group_ids"], GROUP.findall(raw))
        eq(f"master {mid} gradient stops", row["gradient_stops"],
           {m.group(1): [x.upper() for x in STOP.findall(m.group(2))]
            for m in GRAD.finditer(raw)})
        eq(f"master {mid} ports", row["ports"], e["ports"])
        eq(f"master {mid} instances", row["instances"], e["instances"])
        eq(f"master {mid} sha256", row["sha256"], sha(raw.encode("utf-8")))
        eq(f"master {mid} source_file", row["source_file"], e["source_file"])
        eq(f"master {mid} plain copy", row["plain_svg_copy"], f"equipment/{mid}.svg")
        for inst in e["instances"]:
            c = by_id[(inst["page_id"], inst["component_id"])]
            r = inst["rect"]  # xywh in the catalog
            eq(f"instance {mid}/{inst['page_id']} xywh->ltrb",
               [r[0], r[1], r[0] + r[2], r[1] + r[3]], c["rect"])

    # ---------------------------------------------------------- page recipes
    P = A["pages"]
    eq("page recipe count", len(P["pages"]), 5)
    for row in P["pages"]:
        pid = row["id"]
        d = models[pid]
        eq(f"recipe {pid} name", row["name"],
           next(x["name"] for x in pages_json["pages"] if x["id"] == pid))
        eq(f"recipe {pid} model", row["model"], f"models/{pid}.json")
        eq(f"recipe {pid} revision", row["revision"], d["revision"])
        eq(f"recipe {pid} component_count", row["component_count"], len(d["components"]))
        eq(f"recipe {pid} kind_counts", row["kind_counts"],
           dict(collections.Counter(c["kind"] for c in d["components"])))
        eq(f"recipe {pid} variable_count", row["variable_count"], len(d["variables"]))
        eq(f"recipe {pid} texts", row["texts"],
           [c["text"] for c in d["components"] if isinstance(c.get("text"), str)])
        eq(f"recipe {pid} text_count", row["text_count"], len(row["texts"]))
        eq(f"recipe {pid} title", row["title"], by_id[(pid, "page_title")]["text"])
        eq(f"recipe {pid} caption", row["caption"], by_id[(pid, "page_caption")]["text"])
        eq(f"recipe {pid} cards", row["cards"], list(L["pages"][pid]["cards"].keys()))
        check(f"recipe {pid} has deferred", len(row["deferred_for_native_target"]) > 0)
    param_specs = [
        {"id": c["id"], "digits": c["digits"], "min": c["min"],
         "max": c["max"], "step": c["step"]}
        for c in allc if c["kind"] == "numeric_input"]
    eq("parameter specs", P["parameter_specs"], param_specs)

    # ---------------------------------------------------------- bundled checks
    eq("browser checks total", len(browser["results"]), 77)
    eq("browser checks passed", sum(1 for r in browser["results"] if r.get("passed")), 77)
    eq("browser errors", len(browser["errors"]), 0)
    eq("ownership status", ownership["status"], "pass")
    eq("ownership native_objects", ownership["native_objects"], 369)
    eq("ownership source_elements", ownership["source_elements"], 615)
    eq("ownership equipment_masters", ownership["equipment_masters"], 8)
    eq("flow status", flow_atlas["flow"]["status"], "pass")
    eq("atlas status", flow_atlas["atlas"]["status"], "pass")
    eq("startup checks total", len(startup["checks"]), 5)
    eq("startup checks passed", sum(1 for r in startup["checks"] if r.get("passed")), 5)
    eq("factory tested flag", browser["mcgs_factory_tested"], False)
    eq("production png flag", browser["production_png_exported"], False)
    eq("clipboard written flag", browser["clipboard_written"], False)
    z.close()
    return finish()


def finish() -> int:
    failed = [x for x in ITEMS if x["status"] == "fail"]
    report = {
        "schema": "haiwell-scada-import/style-v210-ro-verify/1.0",
        "status": "pass" if not failed else "fail",
        "items_total": len(ITEMS),
        "items_pass": len(ITEMS) - len(failed),
        "items_fail": len(failed),
        "failed": failed[:40],
        "items": ITEMS,
    }
    if ARGS.json:
        Path(ARGS.json).write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                   encoding="utf-8")
    print(f"V210 RO style library: {report['items_pass']}/{report['items_total']} passed, "
          f"{report['items_fail']} failed -> {report['status'].upper()}")
    for x in failed[:20]:
        print(f"  FAIL {x['name']}: {x['detail']}")
    return 0 if not failed else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", dest="json", default=None,
                        help="write the full item-by-item report here")
    ARGS = parser.parse_args()
    sys.exit(main())
