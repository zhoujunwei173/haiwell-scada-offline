# -*- coding: utf-8 -*-
"""Compile one Haiwell project source into the exact models used by the
HTML editor, the coverage report and the native svgdata clipboard export.

Coverage compares separately declared requirements against real components.
It cannot discover requirements missing from both the brief and the source.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "assets" / "editor-kit"))
sys.path.append(str(Path(__file__).resolve().parent))   # follow_factory lives here
from model_validation import need, validate  # noqa: E402
import follow_factory  # noqa: E402

SOURCE_SCHEMA = "haiwell-project/1.0"
MODEL_SCHEMA = "haiwell-editor-model/1.0"
CATALOG_SCHEMA = "haiwell-editor-pages/1.0"
_ID = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,31}\Z")

ROLES = {
    "static": {"TxtBlock", "Shape", "HWBoard4"},
    "graphic": {"Shape", "HWBoard4", "MoveShape", "RotateShape"},
    # HWCursor12 (cursor 9) is a readout, not an input: one numeric variable in,
    # a filled bar out. A requirement that maps to it must not be served by a
    # static picture, which is exactly the r3 failure ("液面是画上去的").
    "reading": {"NumShowIput", "TxtShowIput", "DataShowIput", "WordLamp", "BitLamp",
                "HWCursor12"},
    "parameter": {"NumShowIput", "TxtShowIput", "DataShowIput", "WordSw"},
    "command": {"BitSw", "WordSw", "MutiSw", "FunBtn"},
    "indicator": {"BitLamp", "WordLamp"},
    "navigation": {"WinOpBtn"},
    "alarm": {"TxtBlock", "FunBtn"},
    # A whole table drawn by one host control: alarm table, history report,
    # operation log. It is a display surface, not a readout - lumping it into
    # "reading" let a 36-cell TxtShowIput grid pass as an alarm table
    # (2026-11-21: "这不是原生控件啊，这是你自己生成的").
    "table": {"HWAlarmTableControlNew", "HWHistoricalDataTable",
              "HWHistoricalDataTableNew", "HWOperationLog"},
    "object": None,  # any native type
}


def canonical(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def native_types() -> tuple:
    """Every type the Designer really has, not only the ones we captured.

    ``control-map.json`` is the attribute union of 15 captured control types -
    it is a capture log, not the product's feature list. The Designer ships
    several hundred (``HWAlarmTableControlNew``, ``HWHistoricalDataTable``,
    ``HWOperationLog``, ``HWTableSimple``...). Treating the capture log as the
    whitelist rejected the native alarm table as "unsupported" (2026-11-21).
    Template types are added because a template can only come from a control
    the Designer itself produced.
    """
    path = SKILL / "assets" / "platform" / "control-map.json"
    need(path.is_file(), "missing control-map.json")
    types = set(json.loads(path.read_text(encoding="utf-8")).keys())
    index = SKILL / "assets" / "templates" / "template-index.json"
    if index.is_file():
        for row in json.loads(index.read_text(encoding="utf-8")).get("templates", []):
            types.update(row.get("types") or [])
    return tuple(sorted(types))


def control_map() -> dict:
    return json.loads((SKILL / "assets" / "platform" / "control-map.json")
                      .read_text(encoding="utf-8"))


# Types that are not in control-map.json. That file is the attribute union of
# 15 captured controls, and a derived template can be a type outside it: the
# native alarm table (2026-11-21) and cursor 9 (2026-12-01) both arrived that
# way. Their slots are read off the archived instance instead of guessed.
EXTRA_VARIABLE_SLOTS = {
    "HWCursor12": ["HWNumVar"],
}


def candidate_variable_keys(ctype: str) -> list:
    """Heuristic: attribute names containing 'Var' are candidate binding slots.

    These are left UNBOUND. The list is advisory and must be confirmed in the
    Haiwell designer; it is never used to invent a PLC address or a value.
    """
    if ctype in EXTRA_VARIABLE_SLOTS:
        return list(EXTRA_VARIABLE_SLOTS[ctype])
    keys = control_map().get(ctype, {}).get("attribute_keys", [])
    return sorted(k for k in keys if "Var" in k)


def picture_first(nodes: list) -> list:
    """Stable partition: picture components first, every control after them.

    The pasted page keeps the source order as its z-order (later = on top), so
    a 1024x600 board emitted after the title row paints straight over it. On the
    2026-11-12 四传感器 paste that read as "顶部文字没有被复制进去": the title,
    shift line and alarm strip were in the payload but underneath the board.
    Only the group order changes - relative order inside each group is kept, so
    the equipment parts still stack in the order they were drawn.
    """
    pictures = [n for n in nodes if isinstance(n, dict) and n.get("picture")]
    rest = [n for n in nodes if not (isinstance(n, dict) and n.get("picture"))]
    return pictures + rest


ALLOWED_CANVASES = {(1024, 600), (1280, 800), (1920, 1080)}


def compile_source(raw: dict) -> tuple:
    need(isinstance(raw, dict) and raw.get("schema") == SOURCE_SCHEMA,
         "expected " + SOURCE_SCHEMA)
    need(isinstance(raw.get("revision"), str) and raw["revision"].strip(),
         "project revision required")
    canvas = raw.get("canvas")
    need(isinstance(canvas, dict) and (canvas.get("width"), canvas.get("height")) in ALLOWED_CANVASES,
         "engineering canvas must be 1024x600, 1280x800, or 1920x1080")
    cw, ch = int(canvas["width"]), int(canvas["height"])
    context = raw.get("context", {})
    need(isinstance(context, dict) and context.get("equipment") and context.get("tasks"),
         "record equipment and operator tasks before building")
    allowed = native_types()
    digest = hashlib.sha256(canonical(raw).encode("utf-8")).hexdigest()
    pages_raw = raw.get("pages")
    need(isinstance(pages_raw, list) and 1 <= len(pages_raw) <= 6,
         "current native batch supports 1..6 pages")
    pages, page_ids, page_names = [], set(), set()
    for page in pages_raw:
        pid, name = page.get("id"), page.get("name")
        need(isinstance(pid, str) and _ID.fullmatch(pid) and pid not in page_ids,
             "unique ASCII page id required")
        need(isinstance(name, str) and 0 < len(name) <= 30
             and name.casefold() not in page_names, "unique page name required")
        page_ids.add(pid)
        page_names.add(name.casefold())
        # A node may describe the behaviour (``follow``) instead of the native
        # control; expand it before anything looks at ``type``. Blocked kinds
        # raise here, so a half-verified mechanism never reaches a payload.
        nodes = [follow_factory.normalize(n)
                 for n in picture_first(copy.deepcopy(page.get("components")))]
        need(isinstance(nodes, list) and nodes, "explicit components required: " + pid)
        for node in nodes:
            need(isinstance(node, dict), "component must be an object")
            ctype = node.get("type")
            need(ctype in allowed, "unsupported native type: " + str(ctype))
            node.setdefault("template", "auto")
            node["unbound_variable_keys"] = candidate_variable_keys(ctype)
        model = {
            "schema": MODEL_SCHEMA,
            "revision": "%s_%s_%s" % (raw["revision"], pid, digest[:12]),
            "title": name,
            "width": cw, "height": ch,
            "pipe_style": raw.get("pipe_style"),
            "flow_animation": raw.get("flow_animation", True),
            "variables": [],
            "components": nodes,
            "source_project": {"schema": SOURCE_SCHEMA, "revision": raw["revision"],
                               "sha256": digest, "page_id": pid},
            "binding_mode": "unbound",
            "native_acceptance": "unverified",
        }
        validate(model, allowed)
        pages.append({"id": pid, "name": name, "model": model})
    catalog = {"schema": CATALOG_SCHEMA,
               "revision": "%s_%s" % (raw["revision"], digest[:12]),
               "pages": pages}
    coverage = check_coverage(raw, catalog)
    coverage.update({"source_sha256": digest,
                     "native_application_validation": "not_run",
                     "native_acceptance": "unverified",
                     "binding_default": "unbound"})
    return raw, catalog, coverage


def check_coverage(source: dict, catalog: dict) -> dict:
    requirements = source.get("requirements")
    need(isinstance(requirements, list) and bool(requirements),
         "declare content requirements separately before mapping components")
    actual = {(p["id"], c["id"]): c for p in catalog["pages"]
              for c in p["model"]["components"]}
    covered, seen, errors, rows = set(), set(), [], []
    for item in requirements:
        ident, role = item.get("id"), item.get("role")
        need(item.get("status", "mapped") in ("mapped", "deferred"),
             "requirement status supports mapped/deferred only")
        need(isinstance(ident, str) and ident and ident not in seen and role in ROLES,
             "requirement id/role invalid or duplicate")
        seen.add(ident)
        refs = item.get("component_ids", [])
        need(isinstance(refs, list) and len(refs) == len(set(refs)),
             "component_ids must be a unique list")
        if item.get("status") == "deferred":
            need(isinstance(item.get("reason"), str) and item["reason"].strip() and not refs,
                 "deferred requirement needs a reason and no false mapping")
            rows.append({"id": ident, "role": role, "status": "deferred",
                         "reason": item["reason"]})
            continue
        problems = []
        if not refs:
            problems.append("no mapped components")
        for cid in refs:
            key = (item.get("page_id"), cid)
            node = actual.get(key)
            if node is None:
                problems.append("missing component: %s/%s" % key)
                continue
            covered.add(key)
            allowed_kinds = ROLES[role]
            if allowed_kinds is not None and node["type"] not in allowed_kinds:
                problems.append("wrong native type for %s: %s/%s" % (role, cid, node["type"]))
            if role in ("reading", "parameter", "command", "indicator"):
                if not node.get("unbound_variable_keys"):
                    problems.append("no candidate binding slot: " + cid)
        rows.append({"id": ident, "role": role,
                     "status": "missing" if problems else "mapped",
                     "problems": problems})
        errors.extend(ident + ": " + text for text in problems)
    unmapped = [{"page_id": p, "component_id": c}
                for p, c in sorted(actual.keys() - covered)]
    errors.extend("unmapped component: %s/%s" % (r["page_id"], r["component_id"])
                  for r in unmapped)
    pending = sum(r["status"] == "deferred" for r in rows)
    return {
        "schema": "haiwell-project-coverage/1.0",
        "status": "fail" if errors else "partial" if pending else "complete",
        "requirements_total": len(rows),
        "mapped": sum(r["status"] == "mapped" for r in rows),
        "deferred": pending, "requirements": rows, "errors": errors,
        "unmapped_components": unmapped,
        "limitation": "checks declared requirements only; compare with the real brief",
        "native_acceptance": "unverified",
    }


def load(path) -> tuple:
    p = Path(path)
    return compile_source(json.loads(p.read_text(encoding="utf-8-sig")))


def save_json(path, value):
    Path(path).write_text(
        json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8")
