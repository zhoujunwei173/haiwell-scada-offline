# -*- coding: utf-8 -*-
"""Turn the 17-file hmi-process-kit study library into usable design guidance.

    python scripts/hpk_design_advisor.py
    python scripts/hpk_design_advisor.py --source project.json --json advice.json
    python scripts/hpk_design_advisor.py --page alarms --summary-only

This is the *execution* half of the study library. ``verify_style_hpk.py`` and
``scan_style_hpk_gaps.py`` only prove that the evidence did not drift; this
module is what a real design review consumes. Every fact is re-derived from
the files in ``assets/design/style-hpk/`` on disk, item by item, and a missing
or mutated asset fails closed.

Hard boundaries (inherited from the skill):
  * no read of, import from, or write to the source skill at runtime;
  * 15 native control types only, canvas 1024x600, variable slots unbound;
  * browser DOM/SVG never injected into svgdata;
  * native_acceptance is always unverified; design checks do not prove that
    the native application accepts a generated payload.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HPK = ROOT / "assets" / "design" / "style-hpk"
GUIDANCE_SCHEMA = "haiwell-hpk-guidance/1.0"

# The 14 machine-readable assets + 3 documents = the complete 17-file library.
JSON_ASSETS = {
    "style-hpk-alarm-contract.json": "haiwell-hpk-alarm-contract/1.0",
    "style-hpk-trend-recipe.json": "haiwell-hpk-trend-recipe/1.0",
    "style-hpk-modules.json": "haiwell-hpk-modules/1.0",
    "style-hpk-tokens.json": "haiwell-hpk-tokens/1.0",
    "style-hpk-layouts.json": "haiwell-hpk-layouts/1.0",
    "style-hpk-equipment.json": "haiwell-hpk-equipment/1.0",
    "style-hpk-verify-checklist.json": "haiwell-hpk-verify-checklist/1.0",
    "style-hpk-source-manifest.json": "haiwell-hpk-source-manifest/1.0",
    "style-hpk-coverage.json": "haiwell-hpk-coverage/1.0",
    "style-hpk-equipment-semantics.json": "haiwell-hpk-equipment-semantics/1.0",
    "style-hpk-page-blueprints.json": "haiwell-hpk-page-blueprints/1.0",
    "style-hpk-gate-semantics.json": "haiwell-hpk-gate-semantics/1.0",
    "style-hpk-visual-language.json": "haiwell-hpk-visual-language/1.0",
    "style-hpk-workflow.json": "haiwell-hpk-workflow/1.0",
}
DOCS = ("README.md", "style-hpk.md", "style-hpk-gap-policy.md")

NATIVE_TYPES = (
    "TxtBlock", "FunBtn", "WinOpBtn", "Shape", "BitLamp", "BitSw",
    "WordLamp", "WordSw", "MutiSw", "NumShowIput", "TxtShowIput",
    "DataShowIput", "MoveShape", "RotateShape", "HWBoard4",
)
# Source blueprints have 5 pages; this skill has 6 recipes (the extra one is
# alarms). The mapping is explicit so nothing is silently dropped or invented.
PAGE_TO_RECIPE = {
    "overview": "overview",
    "manual": "manual",
    "parameters": "parameters",
    "io": "io",
    "maintenance": "maintenance",
}


def need(ok, message):
    if not ok:
        raise ValueError(message)
    return True


def jload(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


class Recorder:
    def __init__(self):
        self.items = []

    def check(self, item, fn):
        try:
            detail = fn() or "OK"
            self.items.append({"item": item, "status": "pass", "detail": str(detail)})
        except Exception as error:  # fail-closed: any error is a failed item
            self.items.append({"item": item, "status": "fail",
                               "detail": "%s: %s" % (type(error).__name__, error)})

    def info(self, item, detail):
        self.items.append({"item": item, "status": "info", "detail": str(detail)})

    def result(self):
        passed = sum(r["status"] == "pass" for r in self.items)
        failed = sum(r["status"] == "fail" for r in self.items)
        return {"schema": "haiwell-hpk-advisor-verification/1.0",
                "status": "fail" if failed else "pass",
                "total": passed + failed, "passed": passed, "failed": failed,
                "items": self.items, "native_acceptance": "unverified"}


def load_all():
    """Load and minimally validate all 17 assets. Never touches the source skill."""
    need(HPK.is_dir(), "study library directory missing: %s" % HPK)
    data = {}
    for name, schema in JSON_ASSETS.items():
        path = HPK / name
        need(path.is_file(), "missing asset: " + name)
        value = jload(path)
        need(isinstance(value, dict), "asset is not an object: " + name)
        need(value.get("schema") == schema,
             "schema drift in %s: %r" % (name, value.get("schema")))
        data[name] = value
    for name in DOCS:
        path = HPK / name
        need(path.is_file(), "missing document: " + name)
        need(len(path.read_text(encoding="utf-8")) > 100, "document too short: " + name)
        data[name] = path.read_text(encoding="utf-8")
    return data


def A(data, name):
    return data[name]


def guidance(source=None, page=None):
    """Build a structured design brief from the study library.

    ``source`` is an optional parsed haiwell-project/1.0 dict. When supplied,
    the brief is aligned against the pages and requirements actually present
    in that project, instead of being a generic handout.
    """
    d = load_all()
    blue = A(d, "style-hpk-page-blueprints.json")
    alarm = A(d, "style-hpk-alarm-contract.json")
    trend = A(d, "style-hpk-trend-recipe.json")
    gate = A(d, "style-hpk-gate-semantics.json")
    equip = A(d, "style-hpk-equipment-semantics.json")
    checklist = A(d, "style-hpk-verify-checklist.json")
    visual = A(d, "style-hpk-visual-language.json")
    tokens = A(d, "style-hpk-tokens.json")
    layouts = A(d, "style-hpk-layouts.json")
    modules = A(d, "style-hpk-modules.json")
    workflow = A(d, "style-hpk-workflow.json")
    coverage = A(d, "style-hpk-coverage.json")

    wanted = {page} if page else None
    pages = []
    for p in blue["pages"]:
        if wanted and p["id"] not in wanted and PAGE_TO_RECIPE.get(p["id"]) not in wanted:
            continue
        pages.append({
            "id": p["id"], "name": p["name"], "entry": p["entry"],
            "haiwell_recipe": PAGE_TO_RECIPE[p["id"]],
            "structure": p["structure"], "fields": p["fields"],
            "components": p["components"], "gates": p["gates"],
            "state_derivation": p["state_derivation"],
            "empty_states": p["empty_states"], "deferred": p["deferred"],
            "content_checks": p["content_checks"],
        })

    # 54 call sites carry three severities (blocking 27 / major 26 / minor 1).
    # All three are listed; dropping major would silently lose half the gates.
    blocking = [a for a in gate["assertions"] if a["haiwell_gate"]]
    manual = [a for a in gate["assertions"] if a["relation"] == "manual_review"]

    brief = {
        "schema": GUIDANCE_SCHEMA,
        "basis": {
            "library_files": len(JSON_ASSETS) + len(DOCS),
            "source_files_covered": coverage["covered"],
            "learned_facts": coverage["learned_fact_count"],
            "evidence_level": "reference_only",
            "note": "blueprints/workflow adapted_from_source; trend adapted_not_in_source",
        },
        "pages": pages,
        "global_mechanisms": blue["global_mechanisms"],
        "hard_rules": blue["hard_rules"],
        "alarm": {
            "source_status": alarm["source_status"],
            "state_machine": alarm["state_machine"],
            "ui_structure": alarm["ui_structure"],
            "gates": alarm["gates"],
            "haiwell_landing": alarm["haiwell_landing"],
            "content_checks": alarm["content_checks"],
            "headline_rule": alarm["design_record"]["headline_rule"],
            "anti_pattern": alarm["design_record"]["core_anti_pattern"],
        },
        "trend": {
            "source_gap": trend["source_gap"],
            "transferable_principles": trend["transferable_principles"],
            "page_recipe": trend["page_recipe"],
            "deferred_registration": trend["deferred_registration"],
            "forbidden": trend["deferred_registration"]["forbidden"],
            "content_checks": trend["content_checks"],
            "adaptation_boundary": trend["adaptation_boundary"],
        },
        "gates": {
            "static_call_sites": gate["static_call_sites"],
            "runtime_assertions_measured": gate["runtime_assertions_measured"],
            "runtime_fail": gate["runtime_fail"],
            "mapped_gates": blocking,
            "severity_counts": {s: sum(1 for a in gate["assertions"] if a["severity"] == s)
                                for s in ("blocking", "major", "minor")},
            "manual_review_count": len(manual),
            "haiwell_usage": gate["haiwell_usage"],
            "mapping_policy": gate["mapping_policy"],
            "limitations": gate["limitations"],
            "checklist_sections": checklist["sections"],
        },
        "equipment": {
            "count": equip["count"], "assembly_count": equip["assembly_count"],
            "part_count": equip["part_count"],
            "group_count": len(equip["groups"]),
            "groups": equip["groups"],
            "process_link_count": len(equip["process_links"]),
            "usage_rules": equip["usage_rules"],
            "landing": "picture_query -> picture_autoplace.py autoplace --apply -> Shape + picture + is_part",
        },
        "visual": {
            "style_verdict": visual["style_verdict"],
            "global_tokens": visual["global_tokens"],
            "touch_conflict": visual["touch_conflict"],
            "previews": [{"file": p.get("file"), "theme": p.get("theme"),
                          "layout": p.get("layout"), "module": p.get("module"),
                          "visual_point_count": len(p.get("visual_points", []))}
                         for p in visual["previews"]],
            "haiwell_adaptation": visual["haiwell_adaptation"],
        },
        "tokens": {"slot_count": tokens["slot_count"], "rules": tokens["rules"],
                   "haiwell_adaptation": tokens["haiwell_adaptation"]},
        "layouts": {"coordinate_contract": layouts["coordinate_contract"],
                    "minimum_sizes_px": layouts["minimum_sizes_px"],
                    "fit_rule": layouts["fit_rule"],
                    "haiwell_adaptation": layouts["haiwell_adaptation"]},
        "modules": {"architecture": modules["architecture"],
                    "global_action_bar": modules["global_action_bar"],
                    "permission_matrix": modules["permission_matrix"],
                    "boundaries": modules["boundaries"],
                    "haiwell_landing_summary": modules["haiwell_landing_summary"]},
        "workflow": {"task_entries": workflow["task_entries"],
                     "source_workflow": workflow["source_workflow"],
                     "generator_rules": workflow["generator_rules"],
                     "three_hard_rules": workflow["three_hard_rules"],
                     "boundaries_must_declare": workflow["boundaries_must_declare"],
                     "haiwell_workflow": workflow["haiwell_workflow"]},
        "requirements_advice": [
            "报警浏览：15 类采集类型中无原生控件 -> status=deferred + 非空 reason + component_ids=[]",
            "趋势/历史曲线：来源亦无实现 -> 同上 deferred，禁止把 MoveShape/RotateShape 或静态曲线 PNG 计为实现",
            "确认报警 != 故障恢复；复位 != 清零产量、!= 自动启动；自动停止 != 解除已有强制",
            "四道门禁任一不满足时按钮禁用并给出文字原因，只置灰不解释会被误认为死机",
            "可点击控件触区按本技能 C07 >=48x48，不引用来源紧凑表格的 24/29px 作为豁免",
            "设备图只用原厂 PNG 图库，浏览器 SVG/DOM 不注入 svgdata",
            "颜色键必须命中 44 色 recolor 白名单；故障红必须同时写成文字/图形，不能只靠颜色",
        ],
        "boundaries": list(blue["haiwell_boundaries"]) + [
            "native_acceptance: unverified；设计检查通过 != 海为渲染通过",
            "本库与 style-u3 / style-v210-ro 并列，不替换本技能既有 6 份机读资产",
        ],
        "native_acceptance": "unverified",
    }

    if source is not None:
        brief["project_alignment"] = align_project(source, brief)
    return brief


def compact(source=None, page=None):
    """Report-friendly view consumed by ``design_plan.review()``.

    The full ``guidance()`` is ~100 KB of reference material; a design review
    only needs the actionable summary plus the alignment against this project.
    """
    g = guidance(source, page)
    return {
        "schema": "haiwell-hpk-guidance-summary/1.0",
        "status": "ok",
        "basis": g["basis"],
        "page_blueprints": [
            {"id": p["id"], "recipe": p["haiwell_recipe"],
             "fields": len(p["fields"]), "components": len(p["components"]),
             "gates": len(p["gates"]), "deferred": len(p["deferred"]),
             "content_checks": len(p["content_checks"])}
            for p in g["pages"]],
        "global_mechanism_count": len(g["global_mechanisms"]),
        "hard_rules": g["hard_rules"],
        "alarm": {"source_status": g["alarm"]["source_status"],
                  "headline_rule": g["alarm"]["headline_rule"],
                  "anti_pattern": g["alarm"]["anti_pattern"],
                  "invariants": g["alarm"]["state_machine"]["invariants"],
                  "gate_rule": g["alarm"]["gates"]["rule"],
                  "content_checks": g["alarm"]["content_checks"]},
        "trend": {"source_gap": g["trend"]["source_gap"]["finding"],
                  "deferred": g["trend"]["deferred_registration"]["requirement"],
                  "forbidden": g["trend"]["forbidden"]},
        "gates": {"static_call_sites": g["gates"]["static_call_sites"],
                  "mapped": len(g["gates"]["mapped_gates"]),
                  "severity_counts": g["gates"]["severity_counts"],
                  "haiwell_usage": g["gates"]["haiwell_usage"]},
        "equipment": {"count": g["equipment"]["count"],
                      "groups": g["equipment"]["group_count"],
                      "process_links": g["equipment"]["process_link_count"],
                      "landing": g["equipment"]["landing"]},
        "visual": {"style_verdict": g["visual"]["style_verdict"]["category"],
                   "is_pseudo_3d": g["visual"]["style_verdict"]["is_pseudo_3d"],
                   "touch_rule": g["visual"]["touch_conflict"]["haiwell_rule"]},
        "workflow": [{"request": t["request"], "mapping": t["haiwell_mapping"]}
                     for t in g["workflow"]["task_entries"]],
        "requirements_advice": g["requirements_advice"],
        "project_alignment": g.get("project_alignment"),
        "boundaries": g["boundaries"],
        "native_acceptance": "unverified",
        "advisory_only": "HPK guidance never changes the pass/fail verdict of a design review",
    }


def align_project(source, brief):
    """Align the brief against an actual project source. Advisory only.

    Nothing here changes the pass/fail verdict of a design review: a project
    is allowed to have fewer pages than the reference template.
    """
    need(isinstance(source, dict), "project source must be an object")
    src_pages = source.get("pages", [])
    reqs = source.get("requirements", [])
    components = []
    for p in src_pages:
        for c in p.get("components", []):
            components.append(c)
    recipe_ids = [p["haiwell_recipe"] for p in brief["pages"]]
    matched, unmatched = [], []
    for p in src_pages:
        pid = str(p.get("id", ""))
        hit = next((r for r in recipe_ids
                    if r == pid or r in pid.lower() or pid.lower() in r), None)
        (matched if hit else unmatched).append({"page_id": pid, "blueprint": hit})
    deferred = [r for r in reqs if r.get("status") == "deferred"]
    trend_like = [r for r in reqs
                  if re.search(r"trend|curve|趋势|曲线|历史|alarm|报警",
                               json.dumps(r, ensure_ascii=False), re.I)]
    deferred_ok = [r for r in trend_like if r.get("status") == "deferred" and r.get("reason")]
    picture_queries = [c.get("picture_query") for c in components if c.get("picture_query")]
    native_used = sorted({c.get("type") for c in components if c.get("type")})
    unknown = [t for t in native_used if t not in NATIVE_TYPES]
    return {
        "source_schema": source.get("schema"),
        "source_pages": len(src_pages), "source_components": len(components),
        "source_requirements": len(reqs),
        "blueprint_matches": matched, "pages_without_blueprint": unmatched,
        "blueprint_note": "五页蓝图不含独立 alarms 页；本技能第 6 份配方 alarms.md 单独承载报警契约",
        "deferred_requirements": len(deferred),
        "trend_or_alarm_requirements": len(trend_like),
        "deferred_with_reason": len(deferred_ok),
        "deferred_note": "无原生类型的需求必须 status=deferred + 非空 reason + component_ids=[]",
        "picture_query_count": len(picture_queries),
        "picture_query_note": "设备检索意图按 equipment-semantics 的 16 组 / 43 个工艺编号反查后填 picture_query",
        "native_types_used": native_used,
        "unknown_native_types": unknown,
        "canvas": source.get("canvas"),
        "canvas_note": "1024x600 固定；来源 A10-G 1280x800 不写进载荷",
        "advisory_only": True,
        "native_acceptance": "unverified",
    }


def run():
    """Re-derive the whole library item by item. Any drift fails closed."""
    rec = Recorder()
    try:
        d = load_all()
    except Exception as error:
        rec.check("library load", lambda: (_ for _ in ()).throw(error))
        return rec.result()

    for name, schema in JSON_ASSETS.items():
        rec.check("asset " + name, lambda n=name, s=schema: (
            need(d[n]["schema"] == s, "schema drift"), "schema OK")[1])
    for name in DOCS:
        rec.check("doc " + name, lambda n=name: "%d chars" % len(d[n]))

    cov = A(d, "style-hpk-coverage.json")
    man = A(d, "style-hpk-source-manifest.json")
    eq = A(d, "style-hpk-equipment.json")
    eqs = A(d, "style-hpk-equipment-semantics.json")
    blue = A(d, "style-hpk-page-blueprints.json")
    gate = A(d, "style-hpk-gate-semantics.json")
    chk = A(d, "style-hpk-verify-checklist.json")
    alarm = A(d, "style-hpk-alarm-contract.json")
    trend = A(d, "style-hpk-trend-recipe.json")
    vis = A(d, "style-hpk-visual-language.json")
    tok = A(d, "style-hpk-tokens.json")
    lay = A(d, "style-hpk-layouts.json")
    mod = A(d, "style-hpk-modules.json")
    wf = A(d, "style-hpk-workflow.json")

    counts = [
        ("coverage authored files", cov["authored_file_count"], 80),
        ("coverage rows", len(cov["files"]), 80),
        ("coverage covered", cov["covered"], 80),
        ("coverage uncovered", len(cov["uncovered"]), 0),
        ("coverage knowledge targets", cov["knowledge_target_count"], 14),
        ("coverage learned facts", cov["learned_fact_count"], 251),
        ("manifest authored files", man["authored_file_count"], 80),
        ("equipment count", eq["count"], 61),
        ("equipment assemblies", eq["assembly_count"], 43),
        ("equipment parts", eq["part_count"], 18),
        ("equipment var refs", eq["total_var_refs"], 1631),
        ("equipment items", len(eq["items"]), 61),
        ("semantics count", eqs["count"], 61),
        ("semantics assemblies", eqs["assembly_count"], 43),
        ("semantics parts total", eqs["assembly_parts_total"], 258),
        ("semantics groups", len(eqs["groups"]), 16),
        ("semantics process links", len(eqs["process_links"]), 43),
        ("semantics items", len(eqs["items"]), 61),
        ("page blueprints", len(blue["pages"]), 5),
        ("blueprint native types", len(blue["native_types_allowed"]), 15),
        ("global mechanisms", len(blue["global_mechanisms"]), 20),
        ("gate static call sites", gate["static_call_sites"], 54),
        ("gate runtime assertions", gate["runtime_assertions_measured"], 60),
        ("gate runtime fails", gate["runtime_fail"], 0),
        ("gate assertions", len(gate["assertions"]), 54),
        ("gate blocking", sum(1 for a in gate["assertions"] if a["severity"] == "blocking"), 27),
        ("gate major", sum(1 for a in gate["assertions"] if a["severity"] == "major"), 26),
        ("gate minor", sum(1 for a in gate["assertions"] if a["severity"] == "minor"), 1),
        ("checklist static call sites", chk["assertion_call_sites"], 54),
        ("checklist runtime assertions", chk["runtime_assertions_measured"], 60),
        ("trend principles", len(trend["transferable_principles"]), 9),
        ("visual previews", len(vis["previews"]), 4),
        ("token slots", tok["slot_count"], 14),
        ("token themes", len(tok["themes"]), 6),
        ("layout variants", len(lay["layouts"]), 3),
        ("modules", len(mod["modules"]), 5),
        ("workflow task entries", len(wf["task_entries"]), 6),
        ("workflow generator rules", len(wf["generator_rules"]), 10),
    ]
    for label, actual, expected in counts:
        rec.check("count " + label,
                  lambda a=actual, e=expected, l=label: (
                      need(a == e, "%s = %r, expected %r" % (l, a, e)), "%s" % a)[1])

    rec.check("canvas 1024x600", lambda: (
        need(blue["canvas"]["width"] == 1024 and blue["canvas"]["height"] == 600,
             "blueprint canvas drift"), "1024x600")[1])
    rec.check("native types identical to platform", lambda: (
        need(set(blue["native_types_allowed"]) == set(NATIVE_TYPES),
             "native type set drift"), "15/15")[1])
    rec.check("trend source gap honest", lambda: (
        need(trend["evidence_level"] == "adapted_not_in_source", "trend evidence drift"),
        need("0" in str(trend["source_gap"]) or "无" in str(trend["source_gap"]),
             "source gap not stated"), "adapted_not_in_source")[1])
    rec.check("visual style verdict honest", lambda: (
        need(vis["style_verdict"]["is_pseudo_3d"] is False, "style verdict drift"),
        "flat thin-outline, not pseudo-3D")[1])
    rec.check("touch target not relaxed", lambda: (
        need("48" in str(vis["touch_conflict"]["haiwell_rule"]), "C07 rule missing"),
        "C07 >=48x48 retained")[1])
    rec.check("alarm source status", lambda: (
        need(alarm["source_status"] == "fully_implemented_in_source", "alarm status drift"),
        alarm["source_status"])[1])
    rec.check("alarm three-state rules", lambda: (
        need(any("确认" in s and "恢复" in s for s in mod["boundaries"]["three_state_rules"]),
             "ack!=recover missing"),
        need(any("复位" in s and "清零" in s for s in mod["boundaries"]["three_state_rules"]),
             "reset!=clear missing"), "3 rules")[1])
    rec.check("trend deferred registration", lambda: (
        need(trend["deferred_registration"]["requirement"]["status"] == "deferred",
             "trend not deferred"),
        need(trend["deferred_registration"]["requirement"]["component_ids"] == [],
             "trend deferred carries components"), "deferred + reason + empty ids")[1])

    for key in sorted(cov["files"]):
        row = cov["files"][key]
        rec.check("coverage " + key, lambda k=key, r=row: (
            need(r["status"] == "learned", "not learned"),
            need(r["knowledge_targets"], "no knowledge target"),
            need(all(t in JSON_ASSETS or t in DOCS for t in r["knowledge_targets"]),
                 "target does not exist in library"),
            need(r["learned_facts"], "no learned facts"),
            need(all(len(f) >= 10 for f in r["learned_facts"]), "vague fact"),
            need(re.fullmatch(r"[0-9a-f]{64}", r["sha256"]), "bad sha256"),
            "%d facts / %d targets" % (len(r["learned_facts"]), len(r["knowledge_targets"])))[1])
    for idx, fact in enumerate(f for r in cov["files"].values() for f in r["learned_facts"]):
        rec.check("fact %03d" % (idx + 1),
                  lambda v=fact: (need(len(v) >= 10, "fact too short"), v[:44])[1])
    for t in cov["knowledge_targets"]:
        rec.check("target " + t, lambda n=t: (
            need(n in JSON_ASSETS or n in DOCS, "target missing"), "exists")[1])

    for p in blue["pages"]:
        for field in ("structure", "fields", "components", "gates",
                      "state_derivation", "empty_states", "deferred", "content_checks"):
            rec.check("blueprint %s/%s" % (p["id"], field), lambda p=p, f=field: (
                need(isinstance(p[f], list), "not a list"),
                "%d items" % len(p[f]))[1])
        rec.check("blueprint %s/recipe" % p["id"], lambda p=p: (
            need(p["id"] in PAGE_TO_RECIPE, "no recipe mapping"),
            PAGE_TO_RECIPE[p["id"]])[1])
        for c in p["components"]:
            rec.check("blueprint %s/component %s" % (p["id"], c["native"]),
                      lambda c=c: (need(c["variable_binding"] == "unbound", "bound variable"),
                                   "unbound")[1])
    for m in blue["global_mechanisms"]:
        rec.check("mechanism " + m["id"], lambda m=m: (
            need(m["haiwell_landing"], "no native landing"),
            need(m["variable_binding"] == "unbound", "bound"), m["id"])[1])

    for a in gate["assertions"]:
        rec.check("gate line %d" % a["line"], lambda a=a: (
            need(a["intent"], "no Chinese intent"),
            need(a["severity"] in ("blocking", "major", "minor"), "bad severity"),
            need(a["relation"] in ("analogue", "manual_review", "not_transferable"),
                 "bad relation"),
            need(a["haiwell_gate"] is None or re.fullmatch(r"C\d{2}", a["haiwell_gate"]),
                 "bad gate id"),
            "%s / %s" % (a["haiwell_gate"] or "manual", a["severity"]))[1])
    for s, n in gate["sections"].items():
        rec.check("gate section " + s, lambda s=s, n=n: (
            need(sum(1 for a in gate["assertions"] if a["section"] == s) == n,
                 "section count drift"), "%d" % n)[1])

    for item in eq["items"]:
        rec.check("equipment " + item["file"], lambda i=item: (
            need(re.fullmatch(r"[0-9a-f]{64}", i["sha256"]), "bad sha256"),
            need(i["family"] in ("assembly", "part"), "bad family"),
            "%d var refs" % i["var_refs"])[1])
    for g, row in eqs["groups"].items():
        rec.check("equipment group " + g, lambda g=g, r=row: (
            need(r["count"] == len(r["files"]), "group count drift"),
            "%d files" % r["count"])[1])
    for pid, row in eqs["process_links"].items():
        # Some assemblies genuinely have no parts in the source index; that is
        # recorded as 0, not treated as an error.
        rec.check("process link " + pid, lambda r=row: (
            need(r["assembly"] and isinstance(r["parts"], list), "incomplete link"),
            "%d parts%s" % (len(r["parts"]), " (none in source)" if not r["parts"] else ""))[1])

    for t in wf["task_entries"]:
        rec.check("workflow entry " + t["request"][:18], lambda t=t: (
            need(t["haiwell_mapping"], "no haiwell mapping"), t["haiwell_mapping"])[1])
    for r in wf["generator_rules"]:
        rec.check("generator rule " + r["id"], lambda r=r: (need(r["rule"], "empty"), "OK")[1])
    for v in vis["previews"]:
        rec.check("preview " + str(v.get("file")), lambda v=v: (
            need(v.get("visual_points"), "no visual points"),
            need(v.get("module_cross_check"), "no module cross check"),
            "%d visual points" % len(v["visual_points"]))[1])
    for p in trend["transferable_principles"]:
        rec.check("trend principle " + p["principle"][:16], lambda p=p: (
            need(p["trend_use"], "no application note"), "OK")[1])
    for c in alarm["content_checks"] + trend["content_checks"]:
        rec.check("content check " + c[:18], lambda c=c: (
            need(len(c) > 6, "empty check"), "OK")[1])

    for name, value in JSON_ASSETS.items():
        if "native_acceptance" in d[name]:
            rec.check("acceptance " + name, lambda n=name: (
                need(d[n]["native_acceptance"] == "unverified", "acceptance overstated"),
                "unverified")[1])
    for b in blue["haiwell_boundaries"]:
        rec.check("boundary " + b[:16], lambda b=b: (need(len(b) > 8, "empty"), "OK")[1])
    for b in wf["boundaries_must_declare"]:
        rec.check("must declare " + str(b)[:16], lambda b=b: (need(b, "empty"), "OK")[1])

    # The advisor must be self-contained: no runtime dependency on either of
    # the installed skills, and no machine-specific absolute path.
    source_text = Path(__file__).read_text(encoding="utf-8")
    rec.check("no hardcoded machine path", lambda: (
        need(not re.search(r"[A-Za-z]:[/\\]Users[/\\]", source_text),
             "absolute machine path found"), "relative ROOT only")[1])
    rec.check("no external skill import", lambda: (
        need(not re.search(r"^\s*(import|from)\s+hmi[_-]", source_text, re.M),
             "external skill imported at runtime"), "self-contained")[1])
    return rec.result()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, help="optional haiwell-project/1.0 source to align")
    p.add_argument("--page", help="limit guidance to one blueprint/recipe id")
    p.add_argument("--json", type=Path, help="write the full guidance + verification JSON")
    p.add_argument("--summary-only", action="store_true")
    a = p.parse_args()
    result = run()
    src = None
    try:
        if a.source:
            src = jload(a.source)
        brief = guidance(src, a.page)
    except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError) as error:
        print("hpk_design_advisor: %s: %s" % (type(error).__name__, error), file=sys.stderr)
        return 1
    if not a.summary_only:
        for row in result["items"]:
            if row["status"] != "info":
                print("[%s] %s: %s" % (row["status"].upper(), row["item"], row["detail"]))
    print("VERIFY %s %d/%d (failed %d)" %
          (result["status"].upper(), result["passed"], result["total"], result["failed"]))
    if src is not None:
        al = brief["project_alignment"]
        print("ALIGN pages=%d components=%d requirements=%d deferred=%d picture_query=%d "
              "unknown_native_types=%d" %
              (al["source_pages"], al["source_components"], al["source_requirements"],
               al["deferred_requirements"], al["picture_query_count"],
               len(al["unknown_native_types"])))
        for m in al["blueprint_matches"]:
            print("  page %-18s -> blueprint %s" % (m["page_id"], m["blueprint"]))
        for m in al["pages_without_blueprint"]:
            print("  page %-18s -> no blueprint (alarms 走第 6 份配方)" % m["page_id"])
    if a.json:
        a.json.write_text(json.dumps({"verification": result, "guidance": brief},
                                     ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("WROTE " + str(a.json))
    return 0 if result["status"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
