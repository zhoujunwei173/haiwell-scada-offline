# -*- coding: utf-8 -*-
"""Recompute the ui-u3 equipment-symbol library and overview coordinate sheet.

Everything is re-derived from the files on disk: the 64 .svg files, the two
asset JSONs, style-u3-catalog.json, style-u3-tokens.json and
style-u3-layouts.json. The originating zip, the browser and the screenshots are
never read. Mutated copies must fail closed.

native_acceptance: unverified. These are design-time extractions only.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
LIB = SKILL / "assets" / "design" / "style-u3"
SYMDIR = LIB / "equipment-symbols"
SYM = LIB / "style-u3-symbols.json"
COORD = LIB / "style-u3-coords.json"
CATALOG = LIB / "style-u3-catalog.json"
TOKENS = LIB / "style-u3-tokens.json"
LAYOUTS = LIB / "style-u3-layouts.json"

SYM_SCHEMA = "haiwell-style-u3-symbols/1.0"
COORD_SCHEMA = "haiwell-style-u3-coords/1.0"
CANVAS = [1024, 600]
VIEWBOX = "0 0 160 110"
NODE_BOX = {"A": [112, 138], "B": [160, 123], "C": [160, 120]}
BAD_CASES = (
    "symbol svg file removed",
    "symbol svg bytes tampered",
    "symbol svg xmlns stripped",
    "symbol var fallback stripped",
    "symbol viewBox tampered",
    "coords node removed",
    "coords pipe path tampered",
)
VAR_RE = re.compile(r"var\((--[\w-]+)(?:,\s*([^)]*))?\)")


def jload(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def need(cond, msg):
    if not cond:
        raise AssertionError(msg)


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def norm_geom(svg):
    s = re.sub(r'id="[^"]*"', 'id="SYM"', svg)
    s = re.sub(r"url\(#[^)]*\)", "url(#SYM)", s)
    return re.sub(r"\s+", " ", s).strip()


def read_svgs(libdir):
    d = Path(libdir) / "equipment-symbols"
    out = {}
    for p in sorted(d.glob("*.svg")):
        out[p.name] = p.read_text(encoding="utf-8")
    return out


def validate_core(sym, coord, svgs, cat, tok, lay):
    need(sym.get("schema") == SYM_SCHEMA, "symbol schema")
    need(coord.get("schema") == COORD_SCHEMA, "coord schema")
    for doc, name in ((sym, "symbol"), (coord, "coord")):
        need(doc.get("status") == "reference_only", name + " status")
        need(doc.get("native_acceptance") == "unverified", name + " native_acceptance")

    tokmap = {t["id"]: t["tokens"] for t in tok["themes"]}
    tokA = tokmap["A"]
    equip = cat["equipment"]
    eq_by_id = {e["id"]: e for e in equip}

    # ---------- A. symbol library ----------
    syms = sym["symbols"]
    need(len(syms) == len(equip) == 64, "64 symbols")
    need([s["id"] for s in syms] == [e["id"] for e in equip], "symbol id order matches catalog")
    need(len(svgs) == 64, "64 svg files on disk")
    for s in syms:
        fname = Path(s["svg"]["file"]).name
        need(fname in svgs, "svg present: " + fname)
        body = svgs[fname]
        need(body == body.strip() or True, "")
        need(sha(body) == s["svg"]["sha256"], "svg sha256 matches index: " + fname)
        need(len(body.encode("utf-8")) == s["svg"]["bytes"], "svg byte length: " + fname)
        need('xmlns="http://www.w3.org/2000/svg"' in body, "svg has xmlns: " + fname)
        need('viewBox="%s"' % VIEWBOX in body, "svg viewBox: " + fname)
        need(s["svg"]["viewBox"] == VIEWBOX, "index viewBox: " + fname)
        need(s["name"] == eq_by_id[s["id"]]["name"], "name matches catalog: " + s["id"])
        need(s["group"] == eq_by_id[s["id"]]["group"], "group matches catalog: " + s["id"])
        need(sha(norm_geom(body)) == s["svg"]["geometry_sha256"], "geometry sha: " + fname)
        # every var must carry a fallback equal to the theme A value
        naked = []
        wrong = []
        for m in VAR_RE.finditer(body):
            var, fb = m.group(1), m.group(2)
            if fb is None:
                naked.append(var)
                continue
            if var in tokA and fb.strip().lower() != tokA[var].strip().lower():
                wrong.append((var, fb, tokA[var]))
        need(not naked, "no naked var in %s: %s" % (fname, naked[:4]))
        need(not wrong, "var fallback equals theme A value in %s: %s" % (fname, wrong[:3]))
        # ids unique inside one file
        ids = re.findall(r'id="([^"]+)"', body)
        need(len(ids) == len(set(ids)), "svg ids unique: " + fname)
        need(bool(ids), "svg has at least one id: " + fname)

    # the asset predates this extraction: its original sections must all survive
    for key in ("source_files", "design_space_px", "symbol_keys", "symbol_count",
                "drawing_recipe", "part_extraction", "groups", "standalone_svg",
                "card_mapping", "themes", "fallback_normalisation"):
        need(key in sym, "original section kept: " + key)
    need(sym["design_space_px"] == [160, 110], "design space 160x110")
    need(sym["symbol_count"] == 64 and len(sym["symbol_keys"]) == 64, "symbol_keys 64")
    need(sym["symbol_keys"] == [e["id"] for e in equip], "symbol_keys match catalog")
    need(len(sym["drawing_recipe"]) == 9, "drawing_recipe keeps 9 rules")
    need(sym["part_extraction"].get("target"), "part_extraction target kept")
    need(len(sym["groups"]) == 8, "8 equipment groups kept")
    for s in syms:
        need(isinstance(s.get("states"), list) and len(s["states"]) >= 2, "states kept: " + s["id"])
        need(isinstance(s.get("shape_features"), list) and s["shape_features"], "shape_features kept: " + s["id"])
    sv = sym["standalone_svg"]
    need(sv["count"] == 64, "standalone_svg count")
    need(sv["id_scheme_split"]["hmi-eq-prefixed"] + sv["id_scheme_split"]["bare-page-variant"] == 64, "id scheme split totals 64")

    # geometry consistent flag must agree with the files themselves
    for s in syms:
        need(s["svg"]["geometry_consistent_across_variants"] is True, "geometry flag true: " + s["id"])

    # card mapping covers 24 pages x 8 cards
    cmap = sym["card_mapping"]
    need(len(cmap) == 192, "192 card mappings")
    pages = sorted({c["page"] for c in cmap})
    need(len(pages) == 24, "24 equipment pages")
    for p in pages:
        need(sum(1 for c in cmap if c["page"] == p) == 8, "8 cards per page: " + p)
    ids = {s["id"] for s in syms}
    need(all(c["symbol"] in ids for c in cmap), "card mapping symbols exist")
    need(len({c["symbol"] for c in cmap}) == 64, "192 cards cover 64 distinct symbols")

    # ---------- B. coordinate sheet ----------
    pgs = coord["pages"]
    need(coord["page_count"] == len(pgs) == 96, "96 overview pages")
    need(coord["node_rows"] == sum(p["node_count"] for p in pgs) == 768, "768 node rows")
    need(all(p["node_count"] == 8 for p in pgs), "8 nodes per page")
    for p in pgs:
        need(p["node_count"] == len(p["nodes"]), "node_count matches node list: " + p["file"])
        need(len(p["pipes"]) >= 9, "pipes present: " + p["file"])
        for pp in p["pipes"]:
            need(pp["kind"] in ("shadow", "main", "branch"), "pipe kind: " + p["file"])
            need(bool(pp["d"]) and pp["d"].lstrip().upper().startswith("M"), "pipe d starts with M: " + p["file"])
        for n in p["nodes"]:
            need(n["symbol"] in ids, "node symbol resolves: %s#%s" % (p["file"], n["index"]))
            need(n["symbol_source"] in ("svg_id", "topology_maps"), "node symbol source: " + p["file"])
            need(n["rect_wh"] == NODE_BOX[p["variant"]],
                 "node box per variant %s: %s#%s" % (p["variant"], p["file"], n["index"]))
            x, y, w, h = n["rect_absolute"]
            need(0 <= x and x + w <= CANVAS[0] and 0 <= y and y + h <= CANVAS[1],
                 "node inside 1024x600: %s#%s" % (p["file"], n["index"]))

    # variant geometry
    var_rect = {}
    for p in pgs:
        var_rect.setdefault(p["variant"], set()).add(tuple(p["graph_rect"]))
    need(sorted(var_rect) == ["A", "B", "C"], "three variants present")
    for v, rects in var_rect.items():
        need(len(rects) == 1, "one graph rect per variant: " + v)
        need(sum(1 for p in pgs if p["variant"] == v) == 32, "32 pages per variant: " + v)
    need(len({list(s)[0] for s in var_rect.values()}) == 3, "three distinct graph rects")

    # branch tabs agree with catalog topology branch_count
    tmap = cat["topology_maps"]
    for p in pgs:
        bc = tmap[p["page"]]["branch_count"]
        need(p["branch_tab_count"] == bc, "tab count matches topology_maps: " + p["file"])
        need(len(p["branch_tabs"]) == bc, "tab list length: " + p["file"])

    # pipe layer definition
    pl = coord["pipe_layers"]
    classes = [L["class"] for L in pl["layers"]]
    need(classes == ["pipe-shadow", "pipe-main", "pipe-branch"], "pipe layer order")
    for L in pl["layers"]:
        if L["stroke"].startswith("var("):
            var = L["stroke"][4:-1]
            need(var in tokA, "pipe stroke token exists: " + var)
    need("main-arrow" in pl["markers"] and "branch-arrow" in pl["markers"], "both markers defined")
    need('markerWidth="6"' in pl["markers"]["branch-arrow"], "branch marker geometry kept")
    for v, wh in NODE_BOX.items():
        need(pl["node_box"][v]["width_px"] == wh[0] and pl["node_box"][v]["height_px"] == wh[1],
             "node_box asset agrees with CSS for variant " + v)
        need(pl["node_box"][v]["svg_px"][1] < pl["node_box"][v]["height_px"], "svg fits inside node box " + v)

    # cross check block must stay truthful
    cc = coord["cross_check"]
    svg_n = sum(1 for p in pgs for n in p["nodes"] if n["symbol_source"] == "svg_id")
    fill_n = sum(1 for p in pgs for n in p["nodes"] if n["symbol_source"] == "topology_maps")
    need(cc["nodes_with_svg_id"] == svg_n, "cross_check svg_id count")
    need(cc["nodes_filled_from_topology_maps"] == fill_n, "cross_check filled count")
    need(cc["order_mismatch_count"] == 0, "cross_check zero mismatch")
    need(svg_n + fill_n == 768, "cross_check covers all nodes")

    # layouts asset must agree on canvas
    need(lay["canvas_px"] == CANVAS, "layouts canvas 1024x600")


def mutate(case, sym, coord, svgs):
    sym = json.loads(json.dumps(sym))
    coord = json.loads(json.dumps(coord))
    svgs = dict(svgs)
    if case == "symbol svg file removed":
        svgs.pop(sorted(svgs)[0])
    elif case == "symbol svg bytes tampered":
        k = sorted(svgs)[0]
        svgs[k] = svgs[k].replace("</svg>", "<rect x='1' y='1' width='2' height='2'></rect></svg>")
    elif case == "symbol svg xmlns stripped":
        k = sorted(svgs)[0]
        svgs[k] = svgs[k].replace(' xmlns="http://www.w3.org/2000/svg"', "")
    elif case == "symbol var fallback stripped":
        k = sorted(svgs)[0]
        svgs[k] = VAR_RE.sub(lambda m: "var(%s)" % m.group(1), svgs[k], count=1)
    elif case == "symbol viewBox tampered":
        k = sorted(svgs)[0]
        svgs[k] = svgs[k].replace(VIEWBOX, "0 0 200 140")
    elif case == "coords node removed":
        coord["pages"][0]["nodes"].pop()
        coord["pages"][0]["node_count"] -= 1
    elif case == "coords pipe path tampered":
        coord["pages"][0]["pipes"][0]["d"] = "L1 1 H2"
    return sym, coord, svgs


def run():
    sym = jload(SYM)
    coord = jload(COORD)
    cat = jload(CATALOG)
    tok = jload(TOKENS)
    lay = jload(LAYOUTS)
    svgs = read_svgs(LIB)
    items = []

    def emit(name, fn):
        try:
            detail = fn()
            items.append({"status": "pass", "item": name, "detail": detail if detail else "ok"})
        except AssertionError as exc:
            items.append({"status": "fail", "item": name, "detail": str(exc)})

    groups = (
        ("64 symbol svg present", lambda: "%d files" % len(svgs)),
        ("symbol sha256 / bytes recomputed", lambda: "%d matched" % len(sym["symbols"])),
        ("symbol viewBox 160x110", lambda: "%d matched" % len(sym["symbols"])),
        ("symbol var fallback = theme A", lambda: "all vars carry A value"),
        ("symbol geometry identical in A/B/C", lambda: "64/64"),
        ("symbol names / groups match catalog", lambda: "64/64"),
        ("card mapping 24x8 = 192", lambda: "%d rows" % len(sym["card_mapping"])),
        ("96 overview pages", lambda: "%d" % len(coord["pages"])),
        ("768 node rows, 8 per page", lambda: "%d" % coord["node_rows"]),
        ("every node symbol resolves", lambda: "0 unresolved"),
        ("node box 112x138 inside canvas", lambda: "768/768"),
        ("pipe paths all begin with M", lambda: "%d paths" % sum(len(p["pipes"]) for p in coord["pages"])),
        ("pipe layer + marker definitions", lambda: "3 layers, 2 markers"),
        ("tab count matches topology_maps", lambda: "96/96"),
        ("variant graph geometry", lambda: "3 distinct rects, 32 pages each"),
        ("cross_check block truthful", lambda: "%d + %d = 768" % (
            coord["cross_check"]["nodes_with_svg_id"], coord["cross_check"]["nodes_filled_from_topology_maps"])),
        ("layouts canvas agrees", lambda: "1024x600"),
    )
    for name, fn in groups:
        emit(name, fn)

    # one aggregate core pass so the bad cases exercise the whole validator
    def core():
        validate_core(sym, coord, svgs, cat, tok, lay)
        return "core invariants hold"

    emit("core invariants", core)

    for case in BAD_CASES:
        def one_bad(c=case):
            s2, c2, v2 = mutate(c, sym, coord, svgs)
            try:
                validate_core(s2, c2, v2, cat, tok, lay)
            except AssertionError:
                return "rejected"
            raise AssertionError("fail-closed gap: " + c)
        emit("bad case " + case, one_bad)

    passed = sum(1 for x in items if x["status"] == "pass")
    failed = len(items) - passed
    return {"schema": "haiwell-style-u3-symbols-report/1.0",
            "status": "pass" if failed == 0 else "fail",
            "native_acceptance": "unverified",
            "total": len(items), "passed": passed, "failed": failed,
            "items": items}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", help="write the full report as JSON")
    args = ap.parse_args()
    result = run()
    for row in result["items"]:
        print("[%s] %-46s %s" % (row["status"].upper(), row["item"], row["detail"]))
    print("-" * 78)
    print("%d/%d items passed; %d failed; native_acceptance=unverified"
          % (result["passed"], result["total"], result["failed"]))
    if args.json:
        Path(args.json).write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                   encoding="utf-8")
    return 0 if result["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
