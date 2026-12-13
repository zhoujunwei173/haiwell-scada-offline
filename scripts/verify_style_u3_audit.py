# -*- coding: utf-8 -*-
"""Recompute the full-coverage ui-u3 visual audit from installed files only.

The audit asset records 120 overview renders + 720 module states (no sampling).
This verifier never reads the originating zip, the browser, or screenshot files:
it re-derives every invariant from the 143 read-only source files, the six
existing style-u3 knowledge assets, and the audit JSON itself. Mutated copies
must fail closed.

native_acceptance: unverified. Browser renders are design-time evidence only.
"""
import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
LIB = SKILL / "assets" / "design" / "style-u3"
SRC = SKILL / "assets" / "style-u3-source"
AUDIT = LIB / "style-u3-visual-audit.json"

SCHEMA = "haiwell-style-u3-visual-audit/1.0"
MODULES = ("overview", "control", "quality", "trends", "alarms", "settings")
MODULE_NAMES = {"overview": "工艺总览", "control": "设备控制", "quality": "水质监测",
                "trends": "运行趋势", "alarms": "报警记录", "settings": "系统设置"}
BAD_CASES = (
    "overview row removed", "overview bg tampered", "module row removed",
    "module nav text tampered", "source digest tampered",
    "branch distribution tampered", "defect entry removed",
)


def jload(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def need(condition, message):
    if not condition:
        raise AssertionError(message)


def source_index():
    out = {}
    for path in sorted(SRC.rglob("*")):
        if path.is_file():
            rel = path.relative_to(SRC).as_posix()
            raw = path.read_bytes()
            out[rel] = (len(raw), hashlib.sha256(raw).hexdigest())
    return out


def concat_digest(index):
    h = hashlib.sha256()
    for rel in sorted(index):
        h.update(rel.encode("utf-8"))
        h.update(index[rel][1].encode("ascii"))
    return h.hexdigest()


def hex_rgb(value):
    s = value.lstrip("#")
    if len(s) in (3, 4):  # CSS shorthand, e.g. B --panel: #fff
        s = "".join(ch * 2 for ch in s[:3])
    need(len(s) >= 6, "invalid color literal: " + str(value))
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def in_range(value, pair):
    return pair[0] <= value <= pair[1]


def validate_core(asset, src, cat, tok, lay, emit=None):
    """Full recomputation. emit(name, callable) collects per-item evidence."""
    def one(name, fn):
        if emit is None:
            fn()
        else:
            emit(name, fn)

    one("schema", lambda: need(asset.get("schema") == SCHEMA, "schema drift"))
    one("status reference_only",
        lambda: need(asset.get("status") == "reference_only", "status drift"))
    one("native_acceptance unverified",
        lambda: need(asset.get("native_acceptance") == "unverified", "acceptance drift"))
    one("renderer recorded",
        lambda: need("Edge headless" in asset.get("renderer", ""), "renderer missing"))
    one("no-sampling statement",
        lambda: need("no sampling" in asset["coverage"]["statement"],
                     "coverage statement drift"))

    manifest = jload(LIB / "style-u3-source-manifest.json")
    entries = manifest["files"] if isinstance(manifest["files"], list) else None
    one("source file count 143",
        lambda: need(len(src) == 143 and asset["source"]["file_count"] == 143,
                     "source count drift"))
    one("source concat digest",
        lambda: need(asset["source"]["sha256_concat"] == concat_digest(src),
                     "source digest drift"))
    if entries is not None:
        for row in entries:
            rel = row["path"]
            one("source sha " + rel, lambda r=rel, e=row: need(
                rel in src and src[rel][0] == e["bytes"] and src[rel][1] == e["sha256"],
                "source bytes drift: " + rel))

    cov = asset["coverage"]
    one("coverage 120 overview renders",
        lambda: need(cov["overview_renders"] == 120 and cov["overview_failed"] == 0,
                     "overview coverage drift"))
    one("coverage 720 module states",
        lambda: need(cov["module_states"] == 720 and cov["module_failed"] == 0,
                     "module coverage drift"))
    one("coverage scope",
        lambda: need([cov["themes"], cov["process_routes"],
                      cov["equipment_catalog_pages"], cov["html_entry_files"],
                      cov["addressable_module_views"], len(cov["modules"])] ==
                     [40, 32, 8, 120, 720, 6], "scope drift"))

    themes = {t["id"] for t in cat["themes"]}
    token_by_id = {t["id"]: t["tokens"] for t in tok["themes"]}
    geom = asset["variant_geometry"]
    for v in "ABC":
        one("geometry " + v + " measured once per region", lambda v=v: need(
            all(geom[v][k] == 1 for k in
                ("header_unique", "status_unique", "nav_unique", "bg_unique"))
            and geom[v]["render_count"] == 40, "geometry not uniform"))
        for key, region in (("header", "header"), ("status", "statusbar"),
                            ("nav", "nav")):
            one("geometry " + v + "." + key, lambda v=v, key=key, region=region: need(
                list(geom[v][key]) == lay["variants"][v]["regions"][region]["rect_xywh"],
                "rendered geometry disagrees with layout asset"))
        one("geometry " + v + ".bg is panel", lambda v=v: need(
            tuple(geom[v]["bg"]) == hex_rgb(token_by_id[v]["--panel"]),
            "dominant background is not --panel"))
        one("token recheck " + v, lambda v=v: need(
            asset["token_recheck"][v]["panel"] == token_by_id[v]["--panel"]
            and asset["token_recheck"][v]["bg"] == token_by_id[v]["--bg"]
            and asset["token_recheck"][v]["accent"] == token_by_id[v]["--accent"],
            "token recheck drift"))

    ov = asset["overview_rows"]
    one("overview row count", lambda: need(len(ov) == 120, "overview rows != 120"))
    ov_keys = set()
    for row in ov:
        label = "overview " + row["file"]
        one(label, lambda r=row: need(
            _one_overview(r, themes, cat, geom, token_by_id, ov_keys),
            "overview row inconsistent: " + r["file"]))

    mod = asset["module_rows"]
    one("module row count", lambda: need(len(mod) == 720, "module rows != 720"))
    fp = asset["module_fingerprints"]
    mod_keys = set()
    for row in mod:
        label = "state " + row["view"] + " " + row["module"]
        one(label, lambda r=row: need(
            _one_module(r, fp, token_by_id, mod_keys),
            "module state inconsistent: " + r["view"] + " " + r["module"]))

    one("overview combinations unique",
        lambda: need(len(ov_keys) == 120, "overview duplicates"))
    one("module combinations unique",
        lambda: need(len(mod_keys) == 720, "module state duplicates"))
    one("overview variant split 40/40/40",
        lambda: need({v: sum(1 for r in ov if r["variant"] == v) for v in "ABC"}
                     == {"A": 40, "B": 40, "C": 40}, "overview split"))
    one("module variant split 240/240/240",
        lambda: need({v: sum(1 for r in mod if r["variant"] == v) for v in "ABC"}
                     == {"A": 240, "B": 240, "C": 240}, "module split"))
    one("module state split 120 each",
        lambda: need(all(sum(1 for r in mod if r["module"] == m) == 120
                         for m in MODULES), "module split"))

    bt = asset["branch_tabs"]
    one("branch tab distribution 28/3/1", lambda: need(
        {int(k): v for k, v in bt["distribution"].items()} == {4: 28, 3: 3, 2: 1},
        "branch distribution drift"))
    one("branch caliber covers 32 processes",
        lambda: need(len(bt["by_process"]) == 32, "branch caliber incomplete"))
    for pid, row in sorted(bt["by_process"].items()):
        one("branch caliber " + pid, lambda p=pid, r=row: need(
            r["topology_branch_count"] == cat["topology_maps"][p]["branch_count"]
            and r["topology_branch_count"] == r["rendered_tab_count"]
            and r["descriptive_branches"] ==
            len(next(x for x in cat["processes"] if x["id"] == p)["branches"]),
            "branch caliber drift: " + p))
    one("descriptive vs rendered mismatch = 21", lambda: need(
        bt["descriptive_vs_rendered_mismatch_count"] == 21
        and len(bt["descriptive_vs_rendered_mismatch_ids"]) == 21,
        "caliber mismatch count drift"))
    one("branding covers all 120 views", lambda: need(
        asset["branding"]["overview_views_with_credit"] == 120
        and asset["branding"]["overview_views_total"] == 120
        and all(r["credit"] == 1 for r in ov), "branding drift"))
    one("defect registered with A/C only", lambda: need(
        len(asset["defects"]) == 1
        and asset["defects"][0]["variants_affected"] == ["A", "C"]
        and asset["defects"][0]["variant_ok"] == ["B"]
        and len(asset["defects"][0]["evidence"]) == 3, "defect record drift"))
    one("reuse notes present",
        lambda: need(len(asset["reuse_notes"]) >= 5, "reuse notes missing"))


def _one_overview(r, themes, cat, geom, token_by_id, keys):
    stem = r["file"][:-5]
    variant = stem[-1].upper()  # file suffix is lowercase, model variant is uppercase
    page = stem[:-2]
    need(variant in "ABC" and r["variant"] == variant, "variant")
    need(page in themes, "unknown theme")
    need((r["file"], variant) not in keys, "duplicate")
    keys.add((r["file"], variant))
    need((SRC / "views" / r["file"]).is_file(), "view file missing")
    need(tuple(r["nav"]) == tuple(geom[variant]["nav"]), "nav")
    need(tuple(r["header"]) == tuple(geom[variant]["header"]), "header")
    need(tuple(r["status"]) == tuple(geom[variant]["status"]), "status")
    need(tuple(r["bg"]) == hex_rgb(token_by_id[variant]["--panel"]), "bg")
    need(r["credit"] == 1, "branding credit")
    need(2000 <= r["colors"] <= 8000, "color count")
    need(0.25 <= r["nonbg"] <= 0.45, "ink density")
    if page.startswith("equipment-"):
        need([r["nodes"], r["metrics"], r["equipment_cards"], r["branch_tabs"],
              r["pipes"], r["svgs"]] == [0, 0, 8, 0, 0, 15], "catalog page shape")
    else:
        need([r["nodes"], r["metrics"], r["equipment_cards"], r["pipes"],
              r["svgs"]] == [8, 4, 0, 7, 16], "process page shape")
        need(r["branch_tabs"] == cat["topology_maps"][page]["branch_count"],
             "rendered tab count")
    return True


def _one_module(r, fp, token_by_id, keys):
    key = (r["view"], r["module"])
    need(key not in keys, "duplicate state")
    keys.add(key)
    need((SRC / "views" / r["view"]).is_file(), "view file missing")
    need(r["module"] in MODULES, "unknown module")
    need(r["nav_current"] == MODULE_NAMES[r["module"]], "nav current text")
    variant = r["view"][:-5][-1].upper()
    need(r["variant"] == variant, "variant")
    need(tuple(r["bg"]) == hex_rgb(token_by_id[variant]["--panel"]), "bg")
    f = fp[r["module"]]
    need(f["states"] == 120, "fingerprint state count")
    for field in ("text_chars", "buttons", "svgs", "cards", "colors", "nonbg"):
        need(in_range(r[field], f[field]), "fingerprint " + field)
    need(r["rows"] in f["rows"] and r["inputs"] in f["inputs"], "fingerprint controls")
    need(r["text_chars"] >= 120 and r["colors"] >= 150, "empty render")
    return True


def mutate(name, asset):
    a = copy.deepcopy(asset)
    if name == "overview row removed":
        a["overview_rows"].pop()
    elif name == "overview bg tampered":
        a["overview_rows"][0]["bg"] = [1, 2, 3]
    elif name == "module row removed":
        a["module_rows"].pop()
    elif name == "module nav text tampered":
        a["module_rows"][0]["nav_current"] = "错误页面"
    elif name == "source digest tampered":
        a["source"]["sha256_concat"] = "0" * 64
    elif name == "branch distribution tampered":
        a["branch_tabs"]["distribution"] = {"4": 32}
    elif name == "defect entry removed":
        a["defects"].clear()
    else:
        raise KeyError(name)
    return a


def run():
    asset = jload(AUDIT)
    src = source_index()
    cat = jload(LIB / "style-u3-catalog.json")
    tok = jload(LIB / "style-u3-tokens.json")
    lay = jload(LIB / "style-u3-layouts.json")
    items = []

    def emit(name, fn):
        try:
            detail = fn()
            items.append({"item": name, "status": "pass",
                          "detail": str(detail) if detail not in (None, True) else "ok"})
        except Exception as exc:
            items.append({"item": name, "status": "fail", "detail": str(exc)})

    validate_core(asset, src, cat, tok, lay, emit)

    for case in BAD_CASES:
        def one_bad(c=case):
            broken = mutate(c, asset)
            try:
                validate_core(broken, src, cat, tok, lay)
            except AssertionError:
                return "rejected"
            raise AssertionError("fail-closed gap: " + c)
        emit("bad case " + case, one_bad)

    passed = sum(1 for x in items if x["status"] == "pass")
    failed = len(items) - passed
    return {"schema": "haiwell-style-u3-visual-audit-report/1.0",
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
        print("[%s] %-62s %s" % (row["status"].upper(), row["item"], row["detail"]))
    print("-" * 78)
    print("%d/%d items passed; %d failed; native_acceptance=unverified"
          % (result["passed"], result["total"], result["failed"]))
    if args.json:
        Path(args.json).write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                   encoding="utf-8")
    return 0 if result["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
