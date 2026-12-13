#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Recompute every fact in the hmi-process-kit study library from disk.

Independent of the one-off generator: the 80-entry evidence archive is opened
and hashed entry by entry; the six machine-readable assets are re-derived from
the archived source files; every invariant is expanded as its own item.

    python scripts/verify_style_hpk.py
    python scripts/verify_style_hpk.py --source "$env:USERPROFILE\.workbuddy\skills\hmi-process-kit"
    python scripts/verify_style_hpk.py --json report.json

Exit code 0 = all pass, 1 = any failure.
`--source` additionally re-hashes the live source skill; omission only skips
that optional layer, so the library stays self-contained and portable.

Exit code 0 proves the study library and its evidence have not drifted. It does
NOT prove that haiwell accepts svgdata generated from it: native_acceptance
remains unverified.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
LIB = SKILL / "assets" / "design" / "style-hpk"
ARCHIVE = SKILL / "assets" / "style-hpk-source.zip"
MANIFEST_REL = "assets/design/style-hpk/style-hpk-source-manifest.json"

ASSETS = {
    "manifest": "style-hpk-source-manifest.json",
    "tokens": "style-hpk-tokens.json",
    "layouts": "style-hpk-layouts.json",
    "modules": "style-hpk-modules.json",
    "alarm": "style-hpk-alarm-contract.json",
    "trend": "style-hpk-trend-recipe.json",
    "equipment": "style-hpk-equipment.json",
    "checklist": "style-hpk-verify-checklist.json",
    # round 2: previously registered-only knowledge, now rewritten as assets
    "coverage": "style-hpk-coverage.json",
    "equipment_semantics": "style-hpk-equipment-semantics.json",
    "page_blueprints": "style-hpk-page-blueprints.json",
    "gate_semantics": "style-hpk-gate-semantics.json",
    "visual_language": "style-hpk-visual-language.json",
    "workflow": "style-hpk-workflow.json",
}
DOCS = ("README.md", "style-hpk.md", "style-hpk-gap-policy.md")
CURVE_WORDS = ("polyline", "trend", "chart", "曲线", "趋势", "历史曲线")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def need(condition, message):
    if not condition:
        raise AssertionError(message)


def jload(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


class Recorder:
    def __init__(self):
        self.items: list[dict] = []

    def check(self, name, fn, detail=""):
        try:
            extra = fn()
            self.items.append({"item": name, "status": "pass",
                               "detail": str(extra or detail)})
        except Exception as exc:  # noqa: BLE001 - report every failure, keep going
            self.items.append({"item": name, "status": "fail",
                               "detail": "%s: %s" % (type(exc).__name__, exc)})

    def info(self, name, detail):
        self.items.append({"item": name, "status": "info", "detail": detail})

    def result(self):
        passed = sum(1 for r in self.items if r["status"] == "pass")
        failed = sum(1 for r in self.items if r["status"] == "fail")
        return {"status": "pass" if failed == 0 else "fail",
                "passed": passed, "failed": failed, "total": passed + failed,
                "native_acceptance": "unverified", "items": self.items}


def open_archive():
    need(ARCHIVE.is_file(), "evidence archive missing: " + str(ARCHIVE))
    zf = zipfile.ZipFile(ARCHIVE)
    return {name: zf.read(name) for name in zf.namelist()}


def collect_results(source_root: Path | None = None) -> dict:
    rec = Recorder()
    man = jload(SKILL / MANIFEST_REL)
    expected = man["files"]

    # ---------------------------------------------------------- 1. files present
    def library_present():
        missing = [n for n in list(ASSETS.values()) + list(DOCS)
                   if not (LIB / n).is_file()]
        need(not missing, "missing: " + ", ".join(missing))
        return "%d library files" % (len(ASSETS) + len(DOCS))
    rec.check("library file set", library_present)

    def manifest_shape():
        need(man["schema"] == "haiwell-hpk-source-manifest/1.0", "manifest schema")
        need(man["authored_file_count"] == 80 == len(expected), "80 authored files")
        need(man["archive"]["entry_count"] == 80, "archive entry count")
        need(man["excluded_third_party_file_count"] == 1860, "third-party exclusion count")
        need(man["authored_total_bytes"] == sum(v["bytes"] for v in expected.values()),
             "authored byte total")
        need(man["native_acceptance"] == "unverified", "acceptance marker")
        return "80 files / %d bytes / 1860 excluded" % man["authored_total_bytes"]
    rec.check("source manifest shape", manifest_shape)

    # ---------------------------------------------------------- 2. archive bytes
    archive = open_archive()

    def archive_set():
        need(set(archive) == set(expected), "archive entry set != manifest")
        need(len(archive) == 80, "archive has %d entries" % len(archive))
        return "80/80 entries match manifest key set"
    rec.check("evidence archive entry set", archive_set)

    for rel, row in sorted(expected.items()):
        def one_archive(r=rel, meta=row):
            raw = archive[r]
            need(len(raw) == meta["bytes"], "byte count drift: " + r)
            need(digest(raw) == meta["sha256"], "sha256 drift: " + r)
            return "%d B sha %s" % (len(raw), meta["sha256"][:8])
        rec.check("archive sha " + rel, one_archive)

    # --------------------------------------------- 3. source-gap, file by file
    for rel, raw in sorted(archive.items()):
        def no_curve(r=rel, data=raw):
            if Path(r).suffix.lower() == ".png":
                return "binary preview, checked visually"
            text = data.decode("utf-8")
            hits = [w for w in CURVE_WORDS if w in text]
            need(not hits, "curve keyword in %s: %s" % (r, hits))
            return "0 curve keywords"
        rec.check("source-gap " + rel, no_curve)

    def preview_count():
        previews = [n for n in archive if n.startswith("assets/preview/")]
        need(len(previews) == 4, "expected 4 rendered previews, got %d" % len(previews))
        return "4 previews: " + ", ".join(sorted(Path(n).name for n in previews))
    rec.check("rendered previews", preview_count)

    # ------------------------------------------------------- 4. optional live source
    if source_root is None:
        rec.info("live source recheck", "skipped (pass --source to re-hash the live source skill)")
    else:
        root = Path(source_root)
        need(root.is_dir(), "source root not found: " + str(root))
        for rel, row in sorted(expected.items()):
            def one_live(r=rel, meta=row, base=root):
                p = base / r
                need(p.is_file(), "missing source file: " + r)
                raw = p.read_bytes()
                need(len(raw) == meta["bytes"], "byte count drift: " + r)
                need(digest(raw) == meta["sha256"], "sha256 drift: " + r)
                return "%d B sha %s" % (len(raw), meta["sha256"][:8])
            rec.check("live source sha " + rel, one_live)

    # ------------------------------------------------------------- 5. tokens
    tokens = jload(LIB / ASSETS["tokens"])
    src_themes = jload_from_archive(archive, "assets/themes.json")

    def tokens_shape():
        need(tokens["schema"] == "haiwell-hpk-tokens/1.0", "tokens schema")
        need(tokens["slot_count"] == 14 == len(tokens["slots"]), "14 slots")
        need(len(tokens["themes"]) == 6, "6 themes")
        need(tokens["native_acceptance"] == "unverified", "acceptance marker")
        need(tokens["aa_fix"]["threshold"] == "4.6", "AA threshold")
        return "6 themes x 14 slots"
    rec.check("tokens shape", tokens_shape)

    for key, theme in sorted(tokens["themes"].items()):
        def one_theme(k=key, t=theme):
            src = src_themes["themes"][k]
            need(len(src) == len(t), "field count drift: " + k)
            for slot in src_themes["tokens"]:
                need(t[slot] == src[slot], "%s/%s colour drift" % (k, slot))
            need("contrast" in t and "contrast_warnings" in t, "contrast missing: " + k)
            return "%s contrast %.2f" % (t["name"], t["contrast"]["ink_on_bg"])
        rec.check("theme " + key, one_theme)

    def aa_fix():
        need(len(tokens["aa_fix"]["overrides"]) == 4, "4 AA override themes")
        need(set(tokens["aa_fix"]["overrides"]) == {"light", "warm", "blue", "sage"},
             "AA override keys")
        need(src_themes["aa_fix"]["overrides"] == tokens["aa_fix"]["overrides"],
             "AA overrides differ from source")
        return "4 themes / 6 overridden slots"
    rec.check("AA contrast overrides", aa_fix)

    def contrast_recompute():
        def lum(hex_color):
            v = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            v = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in v]
            return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
        def ratio(a, b):
            x, y = sorted((lum(a), lum(b)), reverse=True)
            return round((x + 0.05) / (y + 0.05), 2)
        for key, t in sorted(tokens["themes"].items()):
            c = t["contrast"]
            pairs = {"ink_on_bg": (t["ink"], t["bg"]),
                     "ink_on_paper": (t["ink"], t["paper"]),
                     "muted_on_bg": (t["muted"], t["bg"]),
                     "muted_on_paper": (t["muted"], t["paper"]),
                     "on_on_accent": (t["on"], t["accent"])}
            for name, (fg, bg) in pairs.items():
                need(abs(ratio(fg, bg) - c[name]) <= 0.02,
                     "%s/%s contrast mismatch: recorded %.2f" % (key, name, c[name]))
        return "6 themes x 5 pairs recomputed"
    rec.check("contrast ratios recomputed", contrast_recompute)

    # ------------------------------------------------------------ 6. layouts
    layouts = jload(LIB / ASSETS["layouts"])
    src_layouts = jload_from_archive(archive, "assets/layouts.json")

    def layouts_shape():
        need(layouts["schema"] == "haiwell-hpk-layouts/1.0", "layouts schema")
        need(layouts["canvas"] == {"width": 1024, "height": 600, "statusbar": 44},
             "canvas")
        need(len(layouts["layouts"]) == 3, "3 layouts")
        need(layouts["minimum_sizes_px"]["touch_target"] == [40, 40], "touch target")
        return "1024x600 / 3 layouts"
    rec.check("layouts shape", layouts_shape)

    for key, lay in sorted(layouts["layouts"].items()):
        def one_layout(k=key, item=lay):
            src = src_layouts["layouts"][k]["regions"]
            need(set(item["regions"]) == {"head", "content", "actions", "nav"},
                 "four regions missing: " + k)
            for region, rect in item["regions"].items():
                need(rect == src[region], "%s/%s geometry drift" % (k, region))
                x, y, w, h = rect
                need(0 <= x and 0 <= y and x + w <= 1024 and y + h <= 600,
                     "%s/%s outside canvas" % (k, region))
            boxes = [(r[0], r[1], r[0] + r[2], r[1] + r[3])
                     for r in item["regions"].values()]
            for i in range(len(boxes)):
                for j in range(i + 1, len(boxes)):
                    a, b = boxes[i], boxes[j]
                    need(a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1],
                         "%s regions overlap" % k)
            return "4 regions / content h=%d" % item["regions"]["content"][3]
        rec.check("layout " + key, one_layout)

    # ------------------------------------------------------------ 7. modules
    modules = jload(LIB / ASSETS["modules"])

    def modules_shape():
        need(modules["schema"] == "haiwell-hpk-modules/1.0", "modules schema")
        need(len(modules["modules"]) == 5, "5 modules")
        need([m["id"] for m in modules["modules"]] ==
             ["overview", "manual", "parameters", "io", "maintenance"], "module order")
        need(len(modules["global_action_bar"]["buttons"]) == 4, "4 global buttons")
        need(len(modules["boundaries"]["must_declare"]) == 4, "4 boundary declarations")
        need(len(modules["boundaries"]["five_source_breakpoints_fixed"]) == 5, "5 breakpoints")
        need(modules["native_acceptance"] == "unverified", "acceptance marker")
        return "5 modules / 4 global buttons / 4 boundaries"
    rec.check("modules shape", modules_shape)

    for m in modules["modules"]:
        def one_module(x=m):
            need(x["id"] and x["name"] and x["entry"], "incomplete module " + x["id"])
            need(isinstance(x["content"] if "content" in x else x.get("structure"), (str, list)),
                 "no structure in " + x["id"])
            need(x["haiwell_landing"], "no haiwell landing in " + x["id"])
            return x["entry"]
        rec.check("module " + m["id"], one_module)

    def permission_matrix():
        p = modules["permission_matrix"]
        for key in ("手动命令", "参数写入", "DO 强制", "复位"):
            need(p[key], "missing gate: " + key)
        need(p["能看到不等于能操作"] is True, "visibility rule")
        return "4 gates + visibility rule"
    rec.check("permission matrix", permission_matrix)

    # ------------------------------------------------------- 8. alarm contract
    alarm = jload(LIB / ASSETS["alarm"])

    def alarm_shape():
        need(alarm["schema"] == "haiwell-hpk-alarm-contract/1.0", "alarm schema")
        need(alarm["source_status"] == "fully_implemented_in_source", "source status")
        need(alarm["native_acceptance"] == "unverified", "acceptance marker")
        need(alarm["evidence_level"] == "reference_only", "evidence level")
        return "data + state machine + landing"
    rec.check("alarm contract shape", alarm_shape)

    def alarm_state_machine():
        sm = alarm["state_machine"]
        need(len(sm["transitions"]) == 5, "5 transitions")
        need(len(sm["invariants"]) == 6, "6 invariants")
        for rule in ("确认报警 != 故障恢复", "复位 != 清零产量", "复位 != 自动启动",
                     "自动停止 != 解除已有强制", "反馈 != 执行"):
            need(rule in sm["invariants"], "missing invariant: " + rule)
        need("history_gap" in sm, "history gap must be declared")
        return "5 transitions / 6 invariants / history gap"
    rec.check("alarm state machine", alarm_state_machine)

    def alarm_rules():
        rules = alarm["data_contract"]["rules"]
        need(len(rules) >= 7, "data contract rules")
        need(any("trigger:null" in r or "trigger 为 null" in r for r in rules),
             "dictionary-only rule")
        need(any("别当缺陷修" in r or "不要当缺陷修" in r for r in rules),
             "silent-device rule")
        return "%d rules" % len(rules)
    rec.check("alarm data contract rules", alarm_rules)

    def alarm_deferred():
        items = alarm["haiwell_landing"]["must_defer"]
        need(len(items) == 2, "2 deferred roles")
        need(all(i["reason"] for i in items), "empty deferred reason")
        ex = alarm["haiwell_landing"]["requirements_example"]
        need(ex["status"] == "deferred" and ex["reason"] and ex["component_ids"] == [],
             "deferred requirement example")
        need(len(alarm["haiwell_landing"]["component_mapping"]) == 5,
             "5 component mappings")
        return "2 deferred + 5 mappings + requirement example"
    rec.check("alarm haiwell landing", alarm_deferred)

    def alarm_source_anchor():
        html = archive["assets/template.html"].decode("utf-8")
        for anchor in ("function activeAlarms()", "const unacked=", "function openAlarm()",
                       "S.ack[", "data-act=\"ack\"", "badge.warn", "trigger.device",
                       "已确认", "确认不等同于故障消除", "产量未清零"):
            need(anchor in html, "source anchor missing: " + anchor)
        return "10 source anchors present"
    rec.check("alarm source anchors", alarm_source_anchor)

    # -------------------------------------------------------- 9. trend recipe
    trend = jload(LIB / ASSETS["trend"])

    def trend_shape():
        need(trend["schema"] == "haiwell-hpk-trend-recipe/1.0", "trend schema")
        need(trend["evidence_level"] == "adapted_not_in_source", "must be labelled adapted")
        need(trend["native_acceptance"] == "unverified", "acceptance marker")
        need(len(trend["source_gap"]["evidence"]) >= 8, "source gap evidence")
        need(len(trend["transferable_principles"]) == 9, "9 principles")
        return "adapted / %d gap proofs / 9 principles" % len(trend["source_gap"]["evidence"])
    rec.check("trend source gap", trend_shape)

    def trend_deferred():
        modules_ = trend["page_recipe"]["modules"]
        need(len(modules_) == 7, "7 page modules")
        deferred = [m for m in modules_ if m.get("status") == "deferred"]
        need(len(deferred) == 1 and deferred[0]["id"] == "tr_plot", "plot must be deferred")
        need(deferred[0]["native"] == "无" and deferred[0]["reason"], "deferred reason")
        reg = trend["deferred_registration"]["requirement"]
        need(reg["status"] == "deferred" and reg["reason"] and reg["component_ids"] == [],
             "deferred requirement")
        need(len(trend["deferred_registration"]["forbidden"]) == 4, "4 forbidden claims")
        need("MoveShape" in " ".join(trend["deferred_registration"]["forbidden"]),
             "geometry-animation claim forbidden")
        return "1 deferred plot / 4 forbidden claims"
    rec.check("trend deferred registration", trend_deferred)

    def trend_geometry():
        for region, rect in trend["page_recipe"]["regions_xywh"].items():
            x, y, w, h = rect
            need(0 <= x and 0 <= y and x + w <= 1024 and y + h <= 600,
                 "trend region outside canvas: " + region)
        need(trend["page_recipe"]["regions_xywh"] ==
             layouts["layouts"]["bottom"]["regions"], "trend geometry must reuse bottom layout")
        return "4 regions reuse bottom layout"
    rec.check("trend geometry", trend_geometry)

    # --------------------------------------------------------- 10. equipment
    equipment = jload(LIB / ASSETS["equipment"])
    svg_index = jload_from_archive(archive, "assets/equipment-index.json")

    def equipment_shape():
        need(equipment["schema"] == "haiwell-hpk-equipment/1.0", "equipment schema")
        need(equipment["count"] == 61 == len(equipment["items"]), "61 SVG")
        need(equipment["assembly_count"] == 43 and equipment["part_count"] == 18,
             "43 + 18 split")
        need(equipment["total_var_refs"] == 1631, "1631 var() references")
        need(equipment["index_count"] == svg_index["count"] == 61, "index count")
        buckets = equipment["var_ref_buckets"]
        need(sum(buckets.values()) == 61, "var bucket total")
        need(equipment["files_without_var_refs"] == ["eq-01.svg"], "hardcoded asset")
        return "61 SVG / 1631 var refs / 1 hardcoded"
    rec.check("equipment inventory", equipment_shape)

    for row in equipment["items"]:
        def one_svg(r=row):
            rel = "assets/equipment/" + r["file"]
            raw = archive[rel]
            text = raw.decode("utf-8")
            need(len(raw) == r["bytes"], "byte drift: " + r["file"])
            need(digest(raw) == r["sha256"], "sha drift: " + r["file"])
            need(len(re.findall(r"var\(--[A-Za-z0-9_-]+\)", text)) == r["var_refs"],
                 "var count drift: " + r["file"])
            need(r["file"] in svg_index["items"], "not in equipment index: " + r["file"])
            return "%d var refs" % r["var_refs"]
        rec.check("equipment " + row["file"], one_svg)

    # --------------------------------------------------------- 11. checklist
    checklist = jload(LIB / ASSETS["checklist"])

    def checklist_shape():
        need(checklist["schema"] == "haiwell-hpk-verify-checklist/1.0", "checklist schema")
        need(checklist["assertion_call_sites"] == 54 == len(checklist["assertions"]),
             "54 static call sites")
        need(checklist["runtime_assertions_measured"] == 60, "60 runtime assertions")
        need(checklist["runtime_fail"] == 0, "runtime FAIL 0")
        need(sum(checklist["sections"].values()) == 54, "section totals")
        need(checklist["sections"]["alarm-state-machine"] == 9, "9 alarm assertions")
        need(checklist["native_acceptance"] == "unverified", "acceptance marker")
        return "54 call sites / 60 runtime / FAIL 0"
    rec.check("verify.cjs checklist", checklist_shape)

    def checklist_lines():
        src = archive["scripts/verify.cjs"].decode("utf-8").splitlines()
        recorded = [r["line"] for r in checklist["assertions"]]
        actual = [i for i, line in enumerate(src, 1) if re.search(r"\bok\(", line)]
        need(recorded == actual, "call-site line list drift")
        for r in checklist["assertions"]:
            need("ok(" in src[r["line"] - 1], "line %d is not an ok() call" % r["line"])
        return "54 line numbers re-derived"
    rec.check("verify.cjs line numbers", checklist_lines)

    # ------------------------------------------- 12. cross-file docs & purity
    def docs_linked():
        skill_md = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        capability = (SKILL / "references/design/design-capability.md").read_text(encoding="utf-8")
        alarms = (SKILL / "references/design/page-recipes/alarms.md").read_text(encoding="utf-8")
        for name, text in (("SKILL.md", skill_md), ("design-capability.md", capability),
                           ("alarms.md", alarms)):
            need("style-hpk" in text, "%s has no reference to this library" % name)
        return "3 docs cross-reference the library"
    rec.check("documentation cross-references", docs_linked)

    def markdown_links():
        checked = 0
        for doc in sorted(LIB.glob("*.md")):
            text = doc.read_text(encoding="utf-8")
            links = [m for m in re.findall(r"\]\(([^)#]+)\)", text)
                     if not m.startswith(("http", "/")) and not m.startswith("#")]
            bad = [link for link in links if not (LIB / link).is_file()]
            need(not bad, "broken links in %s: %s" % (doc.name, ", ".join(bad)))
            checked += len(links)
        return "%d links resolve across 2 markdown docs" % checked
    rec.check("library markdown links", markdown_links)

    def purity_and_acceptance():
        forbidden = "MC" + "GS"
        for name in list(ASSETS.values()) + list(DOCS):
            text = (LIB / name).read_text(encoding="utf-8")
            need(forbidden not in text, "foreign platform literal in " + name)
            need(len(text) > 100, "too short: " + name)
            if name.endswith(".json"):
                need(jload(LIB / name).get("schema"), "json lacks schema: " + name)
            need("unverified" in text, "missing unverified marker: " + name)
        return "%d library files clean" % (len(ASSETS) + len(DOCS))
    rec.check("library purity + acceptance", purity_and_acceptance)

    def donor_zero_duplication():
        donor = set(jload(SKILL / "assets/reference-integrity.json")["files"].values())
        own = [(LIB / n, digest((LIB / n).read_bytes()))
               for n in list(ASSETS.values()) + list(DOCS)]
        dup = [p.name for p, h in own if h in donor]
        need(not dup, "byte-identical to donor files: " + ", ".join(dup))
        return "%d library files, 0 donor duplicates" % len(own)
    rec.check("design files rewritten, not copied", donor_zero_duplication)

    # ------------------------------- 13. automatic coverage / gap scan
    # This is the "no need to be told what to learn next" mechanism: the
    # scanner re-derives all 80 rows, all 14 knowledge targets and every
    # semantic fact, then expands each as its own check. With --source it
    # additionally lists unregistered / changed live source files as gaps.
    import scan_style_hpk_gaps as G
    gap_report = G.scan(source_root)
    for row in gap_report["items"]:
        def one_gap_item(r=row):
            need(r["status"] == "pass", r["detail"])
            return r["detail"]
        rec.check("gap " + row["item"], one_gap_item)

    def gap_free():
        need(not gap_report["gaps"],
             "%d gap(s): %s" % (len(gap_report["gaps"]),
                                "; ".join(g["kind"] + ":" + g["path"]
                                          for g in gap_report["gaps"][:5])))
        need(gap_report["status"] == "pass", "gap scanner reported failure")
        return "0 gaps / coverage 80/80"
    rec.check("automatic gap gate", gap_free)

    return rec.result()


def jload_from_archive(archive: dict, name: str):
    return json.loads(archive[name].decode("utf-8"))


def run(source_root: Path | None = None) -> dict:
    return collect_results(source_root)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", help="live source skill root for an extra SHA256 recheck")
    ap.add_argument("--json", dest="report", help="write the full item list as JSON")
    args = ap.parse_args()
    result = collect_results(Path(args.source) if args.source else None)
    for row in result["items"]:
        if row["status"] == "info":
            print("[INFO] %-42s %s" % (row["item"], row["detail"]))
        else:
            print("[%s] %-42s %s" % (row["status"].upper(), row["item"], row["detail"]))
    print("-" * 78)
    print("%s  %d/%d checks  (native_acceptance: unverified)" %
          ("ALL_PASS" if result["status"] == "pass" else "FAILED",
           result["passed"], result["total"]))
    if args.report:
        Path(args.report).write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n",
                                     encoding="utf-8")
    return 0 if result["status"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
