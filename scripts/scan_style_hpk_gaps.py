#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Automatic gap discovery for the hmi-process-kit study library.

The point of this script is that new/changed knowledge in the source skill is
discovered WITHOUT anyone naming it. It compares the byte-exact evidence
archive (and optionally the live source skill directory) against the 80-row
coverage matrix, and expands every invariant as its own item.

    python scripts/scan_style_hpk_gaps.py
    python scripts/scan_style_hpk_gaps.py --source "$env:USERPROFILE\.workbuddy\skills\hmi-process-kit"
    python scripts/scan_style_hpk_gaps.py --json report.json

Exit 0 = no gaps; exit 1 = at least one gap (fail-closed).
Exit 0 proves only that the study library and its evidence have not drifted.
It does NOT prove haiwell accepts svgdata built from it: native_acceptance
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
COVERAGE = LIB / "style-hpk-coverage.json"
EXCLUDED_DIR = "node_modules"
VALID_CLASSES = {"skill-doc", "reference-doc", "template", "data", "equipment-svg",
                 "preview-png", "generator", "verifier", "package-meta"}
VALID_EVIDENCE = {"reference_only", "adapted_from_source", "adapted_not_in_source"}
EMPTY_FACT_MARKERS = ("已学习", "同上", "略", "无", "待补", "TODO", "TBD")
FORBIDDEN = "MC" + "GS"


def digest(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def need(cond, msg):
    if not cond:
        raise AssertionError(msg)


def jload(p: Path):
    return json.loads(p.read_text(encoding="utf-8-sig"))


class Recorder:
    def __init__(self):
        self.items: list[dict] = []
        self.gaps: list[dict] = []

    def check(self, name, fn):
        try:
            detail = fn()
            self.items.append({"item": name, "status": "pass", "detail": str(detail or "ok")})
        except Exception as exc:  # noqa: BLE001 - collect every failure
            self.items.append({"item": name, "status": "fail",
                               "detail": "%s: %s" % (type(exc).__name__, exc)})

    def gap(self, kind, path, detail):
        self.gaps.append({"kind": kind, "path": path, "detail": detail})

    def result(self):
        passed = sum(1 for r in self.items if r["status"] == "pass")
        failed = sum(1 for r in self.items if r["status"] == "fail")
        return {
            "schema": "haiwell-hpk-gap-report/1.0",
            "status": "pass" if failed == 0 and not self.gaps else "fail",
            "passed": passed, "failed": failed, "total": passed + failed,
            "gaps": self.gaps,
            "coverage": {"covered": COVERAGE_ROWS, "total": 80},
            "native_acceptance": "unverified",
            "items": self.items,
        }


COVERAGE_ROWS = 0


def archive_bytes():
    need(ARCHIVE.is_file(), "evidence archive missing: " + str(ARCHIVE))
    with zipfile.ZipFile(ARCHIVE) as zf:
        return {n: zf.read(n) for n in zf.namelist()}


def scan(source_root: Path | None = None) -> dict:
    global COVERAGE_ROWS
    rec = Recorder()
    cov = jload(COVERAGE)
    rows = cov["files"]
    COVERAGE_ROWS = len(rows)

    # ------------------------------------------------------------ 1. matrix shape
    def shape():
        need(cov["schema"] == "haiwell-hpk-coverage/1.0", "coverage schema")
        need(cov["authored_file_count"] == 80 == len(rows), "80 authored rows")
        need(cov["excluded_third_party_file_count"] == 1860, "third-party exclusion count")
        need(cov["native_acceptance"] == "unverified", "acceptance marker")
        need(cov["covered"] == 80 and cov["uncovered"] == [], "coverage 80/80")
        need(sum(cov["class_counts"].values()) == 80, "class counts sum")
        need(cov["learned_fact_count"] == sum(len(v["learned_facts"]) for v in rows.values()),
             "learned fact total")
        need(len(cov["coverage_policy"]) >= 4, "coverage policy")
        return "80 rows / %d facts / %d classes" % (
            cov["learned_fact_count"], len(cov["class_counts"]))
    rec.check("coverage matrix shape", shape)

    arc = archive_bytes()

    def archive_set():
        need(len(arc) == 80, "archive has %d entries" % len(arc))
        need(set(arc) == set(rows), "archive/coverage key set drift")
        return "80/80 archive entries match coverage keys"
    rec.check("archive entry set", archive_set)

    # ------------------------------------------------- 2. per-file, item by item
    for rel, row in sorted(rows.items()):
        def hashes(r=rel, m=row):
            raw = arc[r]
            need(len(raw) == m["bytes"], "byte drift: %s (%d vs %d)" % (r, len(raw), m["bytes"]))
            need(digest(raw) == m["sha256"], "sha256 drift: " + r)
            return "%d B sha %s" % (len(raw), m["sha256"][:8])
        rec.check("hash " + rel, hashes)

        def targets(r=rel, m=row):
            need(m["class"] in VALID_CLASSES, "unknown class: " + str(m["class"]))
            need(m["knowledge_targets"], "no knowledge target: " + r)
            for t in m["knowledge_targets"]:
                need((LIB / t).is_file(), "missing target %s for %s" % (t, r))
            return "%d targets" % len(m["knowledge_targets"])
        rec.check("targets " + rel, targets)

        def facts(r=rel, m=row):
            fs = m["learned_facts"]
            need(isinstance(fs, list) and len(fs) >= 1, "no learned facts: " + r)
            for f in fs:
                need(isinstance(f, str) and len(f) >= 8, "fact too short: " + r)
                need(not any(f.strip() == x for x in EMPTY_FACT_MARKERS),
                     "empty placeholder fact: " + r)
            return "%d facts" % len(fs)
        rec.check("facts " + rel, facts)

        def status(r=rel, m=row):
            need(m["status"] == "learned", "not learned: " + r)
            need(m["evidence_level"] in VALID_EVIDENCE, "evidence level: " + r)
            return m["status"] + " / " + m["evidence_level"]
        rec.check("status " + rel, status)

    # --------------------------------------------- 3. knowledge targets exist & clean
    all_targets = cov["knowledge_targets"]
    need(len(all_targets) >= 10, "too few knowledge targets")
    for t in sorted(all_targets):
        def one_target(name=t):
            p = LIB / name
            need(p.is_file(), "target missing: " + name)
            text = p.read_text(encoding="utf-8")
            need(len(text) > 100, "target too short: " + name)
            need(FORBIDDEN not in text, "foreign platform literal in " + name)
            need("unverified" in text, "missing unverified marker: " + name)
            if name.endswith(".json"):
                need(jload(p).get("schema"), "json lacks schema: " + name)
            return "%d B" % p.stat().st_size
        rec.check("knowledge asset " + t, one_target)

    def declared_targets_complete():
        declared = {t for v in rows.values() for t in v["knowledge_targets"]}
        need(declared == set(all_targets), "declared targets != coverage.knowledge_targets")
        return "%d targets declared and listed" % len(all_targets)
    rec.check("declared target set", declared_targets_complete)

    # ---------------------------------------------- 4. semantic facts re-derived
    index = json.loads(arc["assets/equipment-index.json"].decode("utf-8"))
    equip = jload(LIB / "style-hpk-equipment.json")
    semantics = jload(LIB / "style-hpk-equipment-semantics.json")

    def semantics_shape():
        need(semantics["schema"] == "haiwell-hpk-equipment-semantics/1.0", "semantics schema")
        need(semantics["count"] == 61 == len(semantics["items"]), "61 semantic entries")
        need(semantics["assembly_count"] == 43 and semantics["part_count"] == 18, "43+18")
        need(len(semantics["process_links"]) == 43, "43 process links")
        need(semantics["assembly_parts_total"] == 258, "43 assemblies x 6 parts")
        need(len(semantics["usage_rules"]) == 6, "6 usage rules")
        return "61 entries / %d parts / 43 process links" % semantics["assembly_parts_total"]
    rec.check("equipment semantics shape", semantics_shape)

    equip_rows = {r["file"]: r for r in equip["items"]}
    for fname, item in sorted(index["items"].items()):
        def one_semantic(f=fname, src=item):
            s = semantics["items"][f]
            need(s["id"] == src["id"] and s["name"] == src["name"], "identity drift: " + f)
            need(s["group"] == src["group"] and s["kind"] == src["kind"], "class drift: " + f)
            need(s["related_process_ids"] == src["related"], "related drift: " + f)
            need(s["parts"] == src["parts"], "parts drift: " + f)
            need(s["var_refs"] == equip_rows[f]["var_refs"], "var refs drift: " + f)
            need(s["sha256"] == equip_rows[f]["sha256"], "svg sha drift: " + f)
            need(s["haiwell_selection_intent"]["svgdata_injection"] is False,
                 "svgdata injection must be false: " + f)
            need(s["haiwell_selection_intent"]["variable_binding"] == "unbound",
                 "variable binding: " + f)
            need(s["haiwell_selection_intent"]["query_terms"], "empty query terms: " + f)
            return "%s / %d parts" % (s["name"], len(s["parts"] or []))
        rec.check("semantic " + fname, one_semantic)

    def process_links_recomputed():
        for num, link in semantics["process_links"].items():
            expected_a = sorted(f for f, v in index["items"].items()
                                if num in v["related"] and v["kind"] == "assembly")
            expected_p = sorted(f for f, v in index["items"].items()
                                if num in v["related"] and v["kind"] == "part")
            need(link["assembly"] == expected_a, "assembly links drift: " + num)
            need(link["parts"] == expected_p, "part links drift: " + num)
        return "43 process ids x 2 link lists recomputed"
    rec.check("process link reverse index", process_links_recomputed)

    # ------------------------------------------------------------- 5. gate semantics
    verify_js = arc["scripts/verify.cjs"].decode("utf-8").splitlines()
    gates = jload(LIB / "style-hpk-gate-semantics.json")
    checklist = jload(LIB / "style-hpk-verify-checklist.json")

    def gate_shape():
        need(gates["schema"] == "haiwell-hpk-gate-semantics/1.0", "gate schema")
        need(len(gates["assertions"]) == 54 == gates["static_call_sites"], "54 assertions")
        need(gates["runtime_assertions_measured"] == 60 and gates["runtime_fail"] == 0,
             "runtime measurement")
        need(sum(gates["sections"].values()) == 54, "section totals")
        need(gates["sections"] == checklist["sections"], "sections differ from checklist")
        return "54 call sites / 60 runtime / 8 sections"
    rec.check("gate semantics shape", gate_shape)

    for a in gates["assertions"]:
        def one_gate(x=a):
            n = x["line"]
            need("ok(" in verify_js[n - 1], "line %d is not an ok() call" % n)
            need(x["source_expression"] and x["intent"], "empty expression/intent: %d" % n)
            need(len(x["intent"]) >= 8, "intent too short: %d" % n)
            need(x["relation"] in ("analogue", "manual_review", "not_transferable"),
                 "relation: %d" % n)
            need(x["severity"] in ("blocking", "major", "minor"), "severity: %d" % n)
            need(x["haiwell_gate"] is None or
                 re.fullmatch(r"C\d\d", x["haiwell_gate"]), "bad gate id: %d" % n)
            return "%s / %s" % (x["haiwell_gate"] or "manual", x["relation"])
        rec.check("gate line %d" % a["line"], one_gate)

    # ------------------------------------------------------------ 6. blueprints
    bp = jload(LIB / "style-hpk-page-blueprints.json")

    def blueprint_shape():
        need(bp["schema"] == "haiwell-hpk-page-blueprints/1.0", "blueprint schema")
        need([p["id"] for p in bp["pages"]] ==
             ["overview", "manual", "parameters", "io", "maintenance"], "5 page ids")
        need(len(bp["global_mechanisms"]) == 20, "20 global mechanisms")
        need(bp["canvas"] == {"width": 1024, "height": 600, "statusbar_px": 44}, "canvas")
        need(len(bp["native_types_allowed"]) == 15, "15 native types")
        need(len(bp["hard_rules"]) == 4, "4 hard rules")
        need(bp["permission_matrix"]["能看到不等于能操作"] is True, "visibility rule")
        return "5 pages / 20 mechanisms / 15 native types"
    rec.check("page blueprint shape", blueprint_shape)

    for p in bp["pages"]:
        def one_page(x=p):
            need(x["fields"] and x["components"] and x["gates"], "incomplete page " + x["id"])
            need(x["state_derivation"] and x["empty_states"] and x["content_checks"],
                 "missing derivation/empty/check: " + x["id"])
            allowed = set(bp["native_types_allowed"])
            native_words = ("TxtBlock", "FunBtn", "WinOpBtn", "Shape", "BitLamp", "BitSw",
                            "WordLamp", "WordSw", "MutiSw", "NumShowIput", "TxtShowIput",
                            "DataShowIput", "MoveShape", "RotateShape", "HWBoard4")
            for c in x["components"]:
                need(any(w in c["native"] for w in native_words if w in allowed),
                     "unknown native type in %s: %s" % (x["id"], c["native"]))
                need(c["variable_binding"] == "unbound", "binding: " + x["id"])
            for d in x["deferred"]:
                need(d["status"] == "deferred" and d["reason"], "empty deferred reason")
            return "%d components / %d deferred" % (len(x["components"]), len(x["deferred"]))
        rec.check("page " + p["id"], one_page)

    for m in bp["global_mechanisms"]:
        def one_mech(x=m):
            need(x["source_behavior"] and x["haiwell_landing"], "empty mechanism " + x["id"])
            need(x["status"] in ("adapted", "deferred"), "status: " + x["id"])
            need(x["variable_binding"] == "unbound", "binding: " + x["id"])
            return x["status"]
        rec.check("mechanism " + m["id"], one_mech)

    # --------------------------------------------------------- 7. visual language
    vis = jload(LIB / "style-hpk-visual-language.json")

    def visual_shape():
        need(vis["schema"] == "haiwell-hpk-visual-language/1.0", "visual schema")
        need(len(vis["previews"]) == 4, "4 previews")
        need(vis["style_verdict"]["is_pseudo_3d"] is False,
             "source is flat, must not be claimed pseudo-3D")
        need(vis["review_method"] == "human_visual_review", "review method")
        need(vis["global_tokens"]["dual_channel"], "dual channel rule")
        need(vis["touch_conflict"]["declared_minimum_px"] == [40, 40], "touch conflict")
        return "4 previews / flat style / touch conflict declared"
    rec.check("visual language shape", visual_shape)

    for p in vis["previews"]:
        def one_preview(x=p):
            raw = arc["assets/preview/" + x["file"]]
            need(len(raw) == x["bytes"] and digest(raw) == x["sha256"],
                 "preview bytes drift: " + x["file"])
            need(len(x["visual_points"]) >= 5, "too few visual points: " + x["file"])
            need(x["theme"] and x["layout"] and x["module"], "missing combo: " + x["file"])
            return "%s/%s/%s, %d points" % (x["theme"], x["layout"], x["module"],
                                            len(x["visual_points"]))
        rec.check("preview " + p["file"], one_preview)

    # --------------------------------------------------------------- 8. workflow
    wf = jload(LIB / "style-hpk-workflow.json")

    def workflow_shape():
        need(wf["schema"] == "haiwell-hpk-workflow/1.0", "workflow schema")
        need(len(wf["task_entries"]) == 6, "6 task entries")
        need(len(wf["source_workflow"]) == 6, "6 workflow steps")
        need(len(wf["generator_rules"]) == 10, "10 generator rules")
        need(len(wf["three_hard_rules"]) == 3, "3 hard rules")
        need(len(wf["five_breakpoints_fixed"]) == 5, "5 breakpoints")
        need(len(wf["boundaries_must_declare"]) == 4, "4 declarations")
        need(len(wf["not_done_not_passed"]) == 5, "5 not-done items")
        return "6 entries / 10 generator rules / 4 declarations"
    rec.check("workflow shape", workflow_shape)

    def policy_linked():
        md = (LIB / "style-hpk-gap-policy.md").read_text(encoding="utf-8")
        need("unverified" in md, "policy lacks acceptance marker")
        need("scan_style_hpk_gaps.py" in md, "policy lacks scan command")
        return "gap policy documented"
    rec.check("gap policy documented", policy_linked)

    # ------------------------------------------------- 9. optional live source scan
    if source_root is None:
        rec.check("live source gap scan", lambda: "skipped (pass --source to detect new/changed files)")
    else:
        root = Path(source_root)
        need(root.is_dir(), "source root not found: " + str(root))

        def live_files():
            found = {p.relative_to(root).as_posix() for p in root.rglob("*")
                     if p.is_file() and EXCLUDED_DIR not in p.parts}
            return found
        found = live_files()
        known = set(rows)
        added = sorted(found - known)
        missing = sorted(known - found)

        def file_set():
            # Register gaps BEFORE any assertion, so a count mismatch can never
            # hide the actual list of files that still need to be learned.
            for a in added:
                rec.gap("unregistered_source_file", a,
                        "源技能新增作者文件，覆盖矩阵无对应行；须读它并补知识资产")
            for m in missing:
                rec.gap("missing_source_file", m,
                        "矩阵登记的文件在源技能已不存在；须复核并更新矩阵与归档口径")
            need(not added, "%d unregistered source files" % len(added))
            need(not missing, "%d missing source files" % len(missing))
            need(len(found) == 80, "live source has %d authored files (expected 80)" % len(found))
            return "80/80 live authored files registered"
        rec.check("live source file set", file_set)

        def live_hashes():
            drift = []
            for rel in sorted(known & found):
                raw = (root / rel).read_bytes()
                m = rows[rel]
                if len(raw) != m["bytes"] or digest(raw) != m["sha256"]:
                    drift.append(rel)
                    rec.gap("source_changed", rel,
                            "源文件内容或字节数已变；须重新学习并更新对应知识资产与矩阵")
            need(not drift, "%d changed source files" % len(drift))
            return "%d/%d sha256 match coverage" % (len(known & found), len(known & found))
        rec.check("live source hashes", live_hashes)

    # ------------------------------------------------------------- 10. gap gate
    def no_gaps():
        need(not rec.gaps, "%d gap(s): %s" % (
            len(rec.gaps), "; ".join(g["kind"] + ":" + g["path"] for g in rec.gaps[:5])))
        return "0 gaps / coverage %d/80" % COVERAGE_ROWS
    rec.check("gap gate", no_gaps)

    return rec.result()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", help="live source skill root to auto-detect new/changed files")
    ap.add_argument("--json", dest="report", help="write the full item + gap list as JSON")
    args = ap.parse_args()
    result = scan(Path(args.source) if args.source else None)
    for row in result["items"]:
        print("[%s] %-46s %s" % (row["status"].upper(), row["item"], row["detail"]))
    for g in result["gaps"]:
        print("[GAP]  %-46s %s" % (g["kind"] + " " + g["path"], g["detail"]))
    print("-" * 78)
    print("%s  %d/%d checks  %d gaps  (native_acceptance: unverified)" %
          ("NO_GAPS" if result["status"] == "pass" else "GAPS_FOUND",
           result["passed"], result["total"], len(result["gaps"])))
    if args.report:
        Path(args.report).write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n",
                                     encoding="utf-8")
    return 0 if result["status"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
