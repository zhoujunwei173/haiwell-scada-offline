# -*- coding: utf-8 -*-
"""Full self-check. Every assertion is recomputed from files on disk.

    python scripts/check_skill.py                  # core checks
    python scripts/check_skill.py --with-import    # + end-to-end build/server
    python scripts/check_skill.py --with-import --with-clipboard
                                                   # + a REAL clipboard write

Exit code 0 = ALL_PASS, 1 = at least one failure.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "scripts"))
sys.path.insert(0, str(SKILL / "assets" / "editor-kit"))

RESULTS = []


def check(name, fn):
    try:
        value = fn()
        RESULTS.append((True, name, "" if value is True else str(value)))
    except Exception as error:
        RESULTS.append((False, name, "%s: %s" % (type(error).__name__, error)))


def need(ok, message):
    if not ok:
        raise AssertionError(message)
    return True


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def jload(rel):
    return json.loads((SKILL / rel).read_text(encoding="utf-8-sig"))


def require_files():
    required = [
        "SKILL.md", "examples/README.md",
        "references/clipboard-format.md", "references/control-types.md",
        "references/import-workflow.md", "references/borrowed-architecture.md",
        "references/validation-status.md", "references/button-generation.md",
        "assets/buttons/06-按钮视觉规范.md", "assets/buttons/btnart.py",
        "assets/buttons/design_sheet.py",
        "assets/platform/profile.json", "assets/platform/control-map.json",
        "assets/platform/style-tokens.json", "assets/platform/symbol-families.json",
        "assets/platform/asset-index.json", "assets/platform/symbol-library.json",
        "assets/templates/template-index.json", "assets/reference-integrity.json",
        "assets/project-source.example.json",
        "assets/editor-kit/server.py", "assets/editor-kit/clipboard_win.py",
        "assets/editor-kit/runtime_context.py", "assets/editor-kit/model_validation.py",
        "assets/editor-kit/index.html", "assets/editor-kit/app.js",
        "assets/editor-kit/style.css", "assets/editor-kit/preview_runtime.js",
        "assets/design/design-tokens.json", "assets/design/layouts.json",
        "assets/design/page-recipes.json", "assets/design/control-semantics.json",
        "assets/design/equipment-masters.json",
        "assets/design/design-brief.template.md",
        "references/picture-library.md",
        "assets/platform/picture-library/builtin-bitmaps.json",
        "assets/platform/picture-library/cache-images.json",
        "assets/platform/picture-library/vector-symbols.json",
        "assets/platform/picture-library/library-tree.json",
        "assets/platform/picture-library/system-windows.json",
        "assets/platform/picture-library/cross-reference.json",
        "assets/platform/picture-library/manifest.json",
        "assets/platform/picture-library/semantic-index.json",
        "references/picture-autoplace.md",
        "references/system-symbol-library.md",
        "scripts/system_symbol_library.py",
        "assets/platform/system-symbol-library/library-map.json",
        "assets/platform/system-symbol-library/embedded-groups.json",
        "assets/platform/system-symbol-library/panel-symbols.json",
        "assets/platform/system-symbol-library/disk-vector-symbols.json",
        "assets/platform/system-symbol-library/shape-primitives.json",
        "assets/platform/system-symbol-library/catalog.json",
        "assets/platform/system-symbol-library/manifest.json",
        "references/design/design-capability.md",
        "references/design/design-intake.md", "references/design/design-system.md",
        "references/design/component-first.md", "references/design/equipment-atlas.md",
        "references/design/interaction-contract.md", "references/design/quality-review.md",
        "references/design/page-recipes/README.md",
        "assets/design/style-hpk/README.md", "assets/design/style-hpk/style-hpk.md",
        "assets/design/style-hpk/style-hpk-source-manifest.json",
        "assets/design/style-hpk/style-hpk-alarm-contract.json",
        "assets/design/style-hpk/style-hpk-trend-recipe.json",
        "assets/design/style-hpk/style-hpk-modules.json",
        "assets/design/style-hpk/style-hpk-tokens.json",
        "assets/design/style-hpk/style-hpk-layouts.json",
        "assets/design/style-hpk/style-hpk-equipment.json",
        "assets/design/style-hpk/style-hpk-verify-checklist.json",
        "assets/design/style-hpk/style-hpk-coverage.json",
        "assets/design/style-hpk/style-hpk-equipment-semantics.json",
        "assets/design/style-hpk/style-hpk-page-blueprints.json",
        "assets/design/style-hpk/style-hpk-gate-semantics.json",
        "assets/design/style-hpk/style-hpk-visual-language.json",
        "assets/design/style-hpk/style-hpk-workflow.json",
        "assets/design/style-hpk/style-hpk-gap-policy.md",
        "assets/style-hpk-source.zip", "scripts/verify_style_hpk.py",
        "scripts/scan_style_hpk_gaps.py", "scripts/hpk_design_advisor.py",
        "assets/design/style-u3/README.md", "assets/design/style-u3/style-u3.md",
        "assets/design/style-u3/style-u3-catalog.json",
        "assets/design/style-u3/style-u3-layouts.json",
        "assets/design/style-u3/style-u3-modules.json",
        "assets/design/style-u3/style-u3-source-manifest.json",
        "assets/design/style-u3/style-u3-symbols.json",
        "assets/design/style-u3/style-u3-coords.json",
        "assets/design/style-u3/equipment-symbols/e01.svg",
        "assets/design/style-u3/equipment-symbols/e64.svg",
        "scripts/verify_style_u3_symbols.py",
        "assets/design/style-u3/style-u3-tokens.json",
        "assets/design/style-u3/style-u3-visual-audit.json",
        "scripts/verify_style_u3.py", "scripts/verify_style_u3_audit.py",
        "assets/design/style-renji/README.md", "assets/design/style-renji/style-renji.md",
        "assets/design/style-renji/style-renji-tokens.json",
        "assets/design/style-renji/style-renji-source-manifest.json",
        "assets/style-renji-source/README.md", "scripts/verify_style_renji.py",
        "assets/design/style-savior/README.md", "assets/design/style-savior/style-savior.md",
        "assets/design/style-savior/style-savior-tokens.json",
        "assets/design/style-savior/style-savior-source-manifest.json",
        "assets/savior-kit-source/README.md", "scripts/verify_style_savior.py",
        "assets/design/style-manual-clearblue/README.md",
        "assets/design/style-manual-clearblue/style-manual-clearblue.md",
        "assets/design/style-manual-clearblue/manual-clearblue-tokens.json",
        "assets/design/style-manual-clearblue/manual-clearblue-layouts.json",
        "assets/design/style-manual-clearblue/manual-clearblue-source-manifest.json",
        "assets/style-manual-clearblue-source/README.md",
        "assets/style-manual-clearblue-source/screens/a-approved-look-r7.png",
        "assets/style-manual-clearblue-source/screens/b-manual-page-20261117.png",
        "scripts/verify_style_manual.py",
        "references/alarm-page-recipe.md",
        "scripts/verify_alarm_page.py",
        "references/dosing-3tank-baseline.md",
        "references/field-lessons.md",
        "assets/design/pfd-routing/README.md",
        "assets/design/pfd-routing/pfd-routing-rules.json",
        "assets/design/pfd-routing/example-ufnf-routes.json",
        "assets/design/wireframe/wireframe-rules.json",
        "references/wireframe-baseline.md",
        "scripts/verify_wireframe.py",
        "assets/design/follow/follow-kinds.json",
        "references/follow-baseline.md",
        "scripts/follow_factory.py",
        "scripts/cursor9_factory.py",
    ]
    required += ["references/design/page-recipes/" + n + ".md" for n in (
        "overview", "manual", "parameters", "alarms", "io", "maintenance")]
    required += ["scripts/" + n for n in (
        "build_project.py", "project_source.py", "prepare_session.py",
        "create_launcher.py", "start_editor.py", "svgdata_codec.py",
        "control_factory.py", "image_symbol.py", "check_project_coverage.py",
        "check_skill.py",
        "design_plan.py", "payload_audit.py",
        "picture_library.py", "picture_autoplace.py",
        "system_symbol_library.py", "verify_style_hpk.py",
        "scan_style_hpk_gaps.py", "hpk_design_advisor.py",
        "verify_style_renji.py", "verify_style_savior.py",
        "verify_pfd_routing.py")]
    missing = [p for p in required if not (SKILL / p).is_file()]
    need(not missing, "missing: " + ", ".join(missing))
    return "%d required files present" % len(required)


def donor_integrity():
    """Current 154-file baseline is fail-closed; the retired 144-file baseline
    is kept as an audit of an external V2.11 test6 upgrade to the donor skill.
    One host-managed metadata file is known to flip between two recorded hashes.
    """
    baseline = jload("assets/reference-integrity.json")
    # The donor skill is expected to sit next to this one in the skill directory,
    # so the baseline stores a path relative to this skill folder: no
    # machine-specific absolute path travels with a distributed copy.
    root = (SKILL / baseline["root"]).resolve()
    if not root.is_dir():
        # Host-only audit: it checks whether the donor skill on THIS machine has
        # been modified. A host without that skill has nothing to audit; the
        # package itself is self-contained, so this must not read as a defect.
        return ("host-skip: donor skill not installed at %s; nothing to audit, "
                "package is self-contained" % root)
    actual = {p.relative_to(root).as_posix(): sha(p)
              for p in root.rglob("*") if p.is_file()}
    expected = baseline["files"]
    need(len(actual) == len(expected) == baseline["file_count"] == 154,
         "donor file count changed: actual %d / baseline %d" % (len(actual), len(expected)))
    legacy = baseline["legacy"]
    audit = legacy["audit"]
    need(legacy["baseline_file_count"] == 144 and len(legacy["files"]) == 144,
         "legacy 144-file audit baseline missing")
    need(audit["still_identical"] + audit["changed"] == 144
         and len(audit["changed_paths"]) == audit["changed"]
         and len(audit["added_paths"]) == audit["added"]
         and audit["removed"] == 0, "legacy audit counts inconsistent")
    host = "agents/openai.yaml"
    known = {legacy["files"][host], expected[host]}
    need(actual.get(host) in known, "unexpected host metadata rewrite: " + host)
    changed = [k for k, v in expected.items() if k != host and actual.get(k) != v]
    need(not changed, "donor skill MODIFIED since refreshed baseline: " +
         ", ".join(changed[:5]))
    return ("154/154 match current baseline; legacy 144 audit: %d identical / "
            "%d changed / %d added by external V2.11 test6 update" %
            (audit["still_identical"], audit["changed"], audit["added"]))


def purity():
    """No foreign-platform vocabulary in the deliverable text files."""
    needle = "MC" + "GS"  # keep this file itself free of the literal
    exts = {".md", ".py", ".json", ".html", ".js", ".css", ".ps1", ".cmd"}
    hits = []
    for path in SKILL.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in exts:
            continue
        if path.name == "check_skill.py":
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if needle in text:
            hits.append(path.relative_to(SKILL).as_posix())
    need(not hits, "foreign platform references: " + ", ".join(hits[:5]))
    return "0 foreign-platform references across text files"


def scripts_compile():
    files = sorted((SKILL / "scripts").glob("*.py")) + \
        sorted((SKILL / "assets" / "editor-kit").glob("*.py"))
    for path in files:
        compile(path.read_text(encoding="utf-8"), str(path), "exec")
    return "%d python modules compile" % len(files)


def relative_links():
    targets = []
    for rel in ("SKILL.md", "examples/README.md", "references/borrowed-architecture.md",
                "references/picture-library.md", "references/picture-autoplace.md"):
        text = (SKILL / rel).read_text(encoding="utf-8")
        targets += [(rel, m) for m in re.findall(r"\]\(([^)#]+\.(?:md|json|py))\)", text)
                    if not m.startswith(("http", "/"))]
    bad = []
    for source, link in targets:
        base = SKILL if source == "SKILL.md" else (SKILL / source).parent
        if not (base / link).is_file():
            bad.append("%s -> %s" % (source, link))
    need(not bad, "broken links: " + ", ".join(bad[:5]))
    return "%d relative links resolve" % len(targets)


def codec_layout():
    import svgdata_codec as C
    need(len(C.FIXED_HEADER) == 38, "fixed header is not 38 bytes")
    need(C.TAIL == b"\x0b", "trailing byte is not 0x0b")
    need(C.FORMAT_NAME == "svgdata", "format name changed")
    return "38-byte header / 0x0b tail / svgdata name"


def codec_captures():
    import svgdata_codec as C
    files = sorted((SKILL / "assets" / "captures").glob("*.bin"))
    need(len(files) == 37, "expected 37 captures, got %d" % len(files))
    heads, tails, prefixes, lengths, roundtrips = set(), set(), set(), 0, 0
    for path in files:
        raw = path.read_bytes()
        info = C.decode(raw)
        heads.add(info["fixed_header"])
        tails.add(info["suffix"])
        prefixes.add(info["prefix_bytes"])
        if info["length_prefix_value"] == info["json_utf8_bytes"]:
            lengths += 1
        if C.round_trip(raw):
            roundtrips += 1
    need(len(heads) == 1, "fixed header not unique")
    need(tails == {b"\x0b"}, "unexpected trailing bytes")
    need(prefixes <= {2, 3}, "unexpected prefix lengths: %s" % prefixes)
    need(lengths == 37, "prefix != JSON length in %d captures" % (37 - lengths))
    need(roundtrips == 37, "byte round-trip failed in %d captures" % (37 - roundtrips))
    return "37/37 header, tail, prefix, length and byte round-trip"


# 21 SHA256-distinct real svgdata captures + 2 derived templates: the native
# alarm table from a live project windowDocument instance (HWAlarmTableControlNew,
# 2026-11-21) and the cursor-9 level bar from an instance the user drew and
# variable-bound in Designer (HWCursor12, 2026-12-01). Neither derived control
# can be composed from the 15 captured types: an alarm table made of text boxes
# was rejected as "这不是原生控件", and a liquid level drawn as a static picture
# cannot follow the level variable.
TEMPLATE_TOTAL = 23
CAPTURED_TEMPLATES = 21
# 15 captured native types + 2 derived (alarm table, cursor9). The runtime
# catalog reports every type the Designer itself can produce a template for.
CATALOG_TYPES = 17


def template_index():
    index = jload("assets/templates/template-index.json")
    need(index["count"] == TEMPLATE_TOTAL,
         "distinct template count != %d" % TEMPLATE_TOTAL)
    need(index["capture_count"] == 37, "capture evidence count != 37")
    need(len(index["captures"]) == 37, "capture rows != 37")
    hashes = set()
    for row in index["captures"]:
        path = SKILL / row["file"]
        need(path.is_file(), "missing capture " + row["file"])
        need(sha(path) == row["sha256"], "capture sha mismatch " + row["file"])
        hashes.add(row["sha256"])
    need(len(hashes) == 21, "captures do not deduplicate to 21")
    for row in index["templates"]:
        path = SKILL / row["file"]
        need(path.is_file(), "missing template " + row["file"])
        need(sha(path) == row["sha256"], "template sha mismatch " + row["file"])
    return ("%d templates + 37 captures, all hashes match disk" % TEMPLATE_TOTAL)


def platform_data():
    control_map = jload("assets/platform/control-map.json")
    expected_attrs = {
        "TxtBlock": 23, "FunBtn": 54, "WinOpBtn": 40, "Shape": 8,
        "BitLamp": 15, "BitSw": 40, "WordLamp": 30, "WordSw": 41,
        "MutiSw": 38, "NumShowIput": 70, "TxtShowIput": 37,
        "DataShowIput": 37, "MoveShape": 21, "RotateShape": 21, "HWBoard4": 30,
    }
    need(set(control_map) == set(expected_attrs), "control type set changed")
    for name, count in expected_attrs.items():
        need(len(control_map[name]["attribute_keys"]) == count,
             "%s attribute count != %d" % (name, count))
    tokens = jload("assets/platform/style-tokens.json")
    need(len(tokens["colors"]) == 44, "color token count != 44")
    asset = jload("assets/platform/asset-index.json")
    for key, value in {"distinct_payloads": 21, "symbol_library_records": 126,
                       "unique_symbol_xml": 26, "unique_hwsymbol_schemas": 13,
                       "unique_pictures": 25, "symbol_group_records": 20}.items():
        need(asset[key] == value, "%s != %s" % (key, value))
    need(asset["all_picture_md5_valid"] is True, "picture MD5 validation false")
    need(len(asset["picture_md5_checks"]) == 36, "MD5 check rows != 36")
    need(all(r["match"] for r in asset["picture_md5_checks"]), "a picture MD5 mismatches")
    symbols = [p for p in (SKILL / "assets" / "symbols").rglob("*") if p.is_file()]
    pictures = [p for p in (SKILL / "assets" / "pictures").rglob("*") if p.is_file()]
    need(len(symbols) == 65, "symbol files != 65: %d" % len(symbols))
    need(len(pictures) == 25, "picture files != 25: %d" % len(pictures))
    profile = jload("assets/platform/profile.json")
    need(profile["picture_library"]["builtin_dll_png"] == 4694,
         "profile picture library count changed")
    return "15 types / 44 colors / 65 symbols / 25 PNG / 36 MD5 / 4694 builtin pictures"


def template_coverage():
    import control_factory as F
    catalog = F.template_catalog()
    control_map = jload("assets/platform/control-map.json")
    need(catalog["template_count"] == TEMPLATE_TOTAL,
         "template catalog count != %d" % TEMPLATE_TOTAL)
    # Coverage, not equality: every captured type must have a template, and
    # the derived alarm-table template is allowed to sit outside the 15.
    need(set(control_map) <= set(catalog["by_type"]),
         "templates do not cover all 15 captured native types")
    for key in ("seq000093:TxtBlock_1", "seq000186:Shape_1",
                "seq000012:NumShowIput_1", "seq000234:BitLamp_1",
                "seq000158:WinOpBtn_1", "seq000250:BitSw_1",
                "seq000308:MutiSw_1", "seq000296:WordSw_1"):
        need(key in catalog["by_key"], "example template key missing: " + key)
    return ("%d templates cover 15/15 native types; example keys valid"
            % catalog["template_count"])


def example_project():
    import project_source as P
    source, catalog, coverage = P.load(SKILL / "assets" / "project-source.example.json")
    need(coverage["status"] == "complete", "coverage != complete")
    need(coverage["mapped"] == 10 and not coverage["errors"], "requirements mismatch")
    need(not coverage["unmapped_components"], "unmapped components")
    need(len(catalog["pages"]) == 2, "page count != 2")
    return "example source: complete, 10/10 requirements, 0 unmapped"


def compose_payloads():
    import project_source as P
    import control_factory as F
    import svgdata_codec as C
    _, catalog, _ = P.load(SKILL / "assets" / "project-source.example.json")
    total = 0
    for page in catalog["pages"]:
        model = page["model"]
        svg, report = F.compose(model)
        root = ET.fromstring(svg)
        need(root.tag.split("}")[-1] == "svg", "SVG root is not svg")
        need([root.get("width"), root.get("height")] == ["1024", "600"], "canvas mismatch")
        need(report["downgraded_types"] == [], "types were downgraded")
        need(report["control_count"] == len(model["components"]), "control count mismatch")
        need(report["substitution_count"] > 0, "no substitutions were logged")
        need(report["native_acceptance"] == "unverified", "acceptance marker missing")
        payload, full = F.build_payload(model)
        decoded = C.decode(payload)
        need(decoded["svg"] == svg, "decoded SVG differs from composed SVG")
        need(full["clipboard_format"] == "svgdata", "wrong clipboard format")
        total += 1
    return "%d pages compose -> valid SVG -> decodable svgdata" % total


def adaptation_changes():
    import project_source as P
    import control_factory as F
    _, catalog, _ = P.load(SKILL / "assets" / "project-source.example.json")
    model = catalog["pages"][0]["model"]
    _, report = F.compose(model)
    ops = {c["op"] for r in report["controls"] for c in r["changes"]}
    need({"id", "hwkey"} <= ops and ({"transform", "transform_root"} & ops),
         "identity/position changes missing: %s" % ops)
    for record in report["controls"]:
        need(all("count" in c and c["count"] >= 0 for c in record["changes"]),
             "unlogged substitution in " + record["id"])
    return "all substitutions logged (ops: %s)" % ",".join(sorted(ops))



def framed_fields():
    """A value box asked for a border must carry it *inside* the symbol.

    Haiwell's symbol library never expresses a border with SVG stroke: all 48
    rect/path/circle elements across the captured templates ship
    ``stroke="none"`` and ``stroke-width`` does not occur once. ``frame``
    therefore nests two filled rects - an outer one in the border colour and an
    inner one in the face colour, inset by the border width.

    The failure this gate catches is silent: if the inner rect were dropped the
    control would still paste, still show the number, and merely read as a
    solid colour block again - which is exactly the "every parameter is just a
    square" complaint that started this change (2026-11-09).
    """
    import control_factory as F

    model = {
        "schema": "haiwell-editor-model/1.0", "revision": "frame_probe",
        "width": 1024, "height": 600, "variables": [],
        "components": [
            {"id": "val_probe", "type": "NumShowIput", "template": "auto",
             "rect": [40, 300, 140, 400], "text": "42", "font_size": 26,
             "text_color": "#16305A", "colors": {"#C7E1F0": "#FFFFFF"},
             "frame": {"color": "#B4C7DC", "width": 1,
                       "radius": 7, "inner": "#FFFFFF"}},
        ],
    }
    svg, report = F.compose(model)
    root = ET.fromstring(re.sub(r'xmlns="[^"]*"', "", svg, count=1))
    rects = [el for el in root.iter() if el.tag.split("}")[-1] == "rect"]
    need(len(rects) == 2,
         "framed control has %d rects, expected 2" % len(rects))
    outer, inner = rects
    need(outer.get("fill") == "#B4C7DC",
         "outer rect fill is %r, expected the border colour" % outer.get("fill"))
    need((outer.get("width"), outer.get("height")) == ("100", "100"),
         "outer rect must keep the declared 100x100 box: %r"
         % ((outer.get("width"), outer.get("height")),))
    need(outer.get("rx") == "7", "outer rx is %r, expected 7" % outer.get("rx"))
    need(inner.get("fill") == "#FFFFFF",
         "inner rect fill is %r, expected the face colour" % inner.get("fill"))
    face = (inner.get("x"), inner.get("y"), inner.get("width"), inner.get("height"))
    need(face == ("1", "1", "98", "98"),
         "inner rect must be inset by the border width, got %r" % (face,))
    ops = [c["op"] for c in report["controls"][0]["changes"]]
    need("frame" in ops, "frame substitution was not logged: %r" % (ops,))

    # Fail closed on nonsense instead of emitting a border of negative width.
    broke = dict(model)
    broke["components"] = [dict(model["components"][0],
                                frame={"color": "#B4C7DC", "width": 0})]
    try:
        F.compose(broke)
    except ValueError:
        pass
    else:
        raise AssertionError("frame with width 0 was accepted")
    return "2 nested rects, inset 1, rx 7; width 0 rejected"

def device_parts():
    """A device/pipe part is a picture, yet it must NOT be dropped with the board.

    ``include_board=False`` means "只复制控件". The base board has to go (it is
    the flat image that makes the paste look like one picture), but a tank or a
    pipe is a control the operator is meant to select and drag, so ``is_part``
    has to rescue it. Regression gate: a future edit that drops every picture
    component silently takes the whole P&ID away.
    """
    import tempfile
    import control_factory as F

    model = {
        "schema": "haiwell-editor-model/1.0", "revision": "parts_probe",
        "width": 1024, "height": 600, "variables": [],
        "components": [
            {"id": "bg_board", "type": "HWBoard4", "template": "auto",
             "rect": [0, 0, 1024, 600], "text": "", "picture": "board.png"},
            {"id": "dev_tank", "type": "Shape", "template": "auto",
             "rect": [100, 120, 180, 240], "text": "",
             "picture": "tank.png", "is_part": True},
        ],
    }
    with tempfile.TemporaryDirectory() as tmp:
        # adapt_board only hashes and base64s the bytes, so a stub is enough.
        for name in ("board.png", "tank.png"):
            (Path(tmp) / name).write_bytes(b"\x89PNG\r\n\x1a\n" + name.encode())
        svg, report = F.compose(model, include_board=False, asset_root=tmp)

    root = ET.fromstring(re.sub(r'xmlns="[^"]*"', "", svg, count=1))
    ids = [el.get("id") for el in root if el.get("id")]
    need("dev_tank" in ids, "device part dropped from 'controls only' export")
    need("bg_board" not in ids, "base board not dropped from 'controls only' export")
    need(report["control_count"] == 1, "control count != 1: %s" % report["control_count"])

    image = None
    for el in root:
        if el.get("id") != "dev_tank":
            continue
        for sub in el.iter():
            if sub.tag.split("}")[-1] == "image":
                image = sub
                break
    need(image is not None, "device part carries no <image>")
    size = [image.get("width"), image.get("height")]
    need(size == ["80", "120"], "device part image size != rect: %r" % (size,))
    need(el.get("transform") == "matrix(1,0,0,1,100,120)",
         "device part transform != its rect: %r" % el.get("transform"))
    return "part survives 'controls only', image 80x120 at (100,120)"


def acceptance_markers():
    files = ["assets/platform/profile.json", "assets/editor-kit/index.html",
             "assets/editor-kit/server.py", "scripts/build_project.py",
             "scripts/control_factory.py", "scripts/project_source.py",
             "scripts/picture_autoplace.py", "references/picture-library.md",
             "references/picture-autoplace.md",
             "assets/platform/picture-library/semantic-index.json",
             "SKILL.md", "references/validation-status.md",
             "assets/design/pfd-routing/README.md",
             "assets/design/pfd-routing/pfd-routing-rules.json"]
    missing = [p for p in files
               if "unverified" not in (SKILL / p).read_text(encoding="utf-8")]
    need(not missing, "missing unverified marker: " + ", ".join(missing))
    profile = jload("assets/platform/profile.json")
    need(profile["native_acceptance"] == "unverified", "profile acceptance changed")
    need(len(profile["unverified_items"]) >= 6, "unverified item list incomplete")
    return "native_acceptance=unverified in %d files + profile" % len(files)


def clipboard_whitelist():
    source = (SKILL / "assets" / "editor-kit" / "clipboard_win.py").read_text(encoding="utf-8")
    need("ALLOWED_FORMATS = (FORMAT_NAME,)" in source, "clipboard whitelist widened")
    need('FORMAT_NAME = "svgdata"' in source, "format name changed")
    need("hardcode" not in source.lower(), "unexpected hardcoded format hint")
    return "clipboard publishes svgdata only, by name"


def static_assets():
    source = (SKILL / "assets" / "editor-kit" / "server.py").read_text(
        encoding="utf-8").replace("'", '"')
    routes = (('"/": "index.html"', "index.html"),
              ('"/app.js": "app.js"', "app.js"),
              ('"/style.css": "style.css"', "style.css"),
              ('"/preview_runtime.js": "preview_runtime.js"', "preview_runtime.js"))
    for literal, name in routes:
        need(literal in source, "static route missing: " + name)
        need((SKILL / "assets" / "editor-kit" / name).is_file(),
             "static file missing: " + name)
    app_js = (SKILL / "assets" / "editor-kit" / "app.js").read_text(encoding="utf-8")
    need("shape === 'segment'" in app_js and "手动" in app_js and "自动" in app_js,
         "app.js missing segment (手/自动) renderer")
    need("shape === 'nav'" in app_js,
         "app.js missing nav icon renderer")
    return "4 static routes and files consistent (segment + nav preview enforced)"


# ---------------------------------------------------------------------------
# Original-factory picture library: every index is recomputed from the real
# installed software and user cache; broken payloads prove fail-closed.
# ---------------------------------------------------------------------------

PICTURE_LIBRARY_FILES = (
    "builtin-bitmaps.json", "cache-images.json", "vector-symbols.json",
    "library-tree.json", "system-windows.json", "cross-reference.json",
    "manifest.json",
)

PICTURE_BAD_CASES = (
    "builtin md5 tampered", "builtin offset tampered", "cache md5 tampered",
    "vector symbol removed", "graphcache entry altered", "window bytes altered",
    "cross count tampered", "manifest sha256 tampered",
)


def picture_library_index():
    import picture_library as PL
    folder = SKILL / "assets" / "platform" / "picture-library"
    man = jload("assets/platform/picture-library/manifest.json")
    need(man["schema"] == PL.SCHEMA == "haiwell-picture-library/1.0",
         "picture library schema")
    need(man["native_acceptance"] == "unverified", "picture library acceptance marker")
    need(set(man["files"]) == set(PICTURE_LIBRARY_FILES) - {"manifest.json"},
         "picture library manifest file set")
    for name, rec in man["files"].items():
        path = folder / name
        need(path.is_file(), "missing picture index " + name)
        need(sha(path) == rec["sha256"] and path.stat().st_size == rec["bytes"],
             "picture index hash drift " + name)
        need(PL._record_count(name, jload("assets/platform/picture-library/" + name))
             == rec["records"], "picture index record count " + name)
    profile = jload("assets/platform/profile.json")
    need(profile["picture_library"]["builtin_dll_png"]
         == man["counts"]["builtin_dll_png"] == 4694,
         "profile / manifest builtin count mismatch")
    donor = set(jload("assets/reference-integrity.json")["files"].values())
    local = {sha(folder / n) for n in PICTURE_LIBRARY_FILES}
    need(not (local & donor), "picture indexes byte-identical to donor files")
    return "7 indexes / %d records / 0 donor byte duplicates" % sum(
        r["records"] for r in man["files"].values())


def picture_library_verify():
    import picture_library as PL
    install, cache = PL.discover_roots()
    payloads = PL.load_index(PL.INDEX_DIR)
    checks = PL.verify_payloads(payloads, install, cache)
    failed = [c for c in checks if c["status"] == "fail"]
    need(not failed, "picture library verify failed: " +
         ", ".join(c["id"] for c in failed[:3]))
    need(len(checks) >= 10246, "unexpected verify item count %d" % len(checks))
    return "ALL_PASS %d/%d items recomputed from real software files" % (
        len(checks), len(checks))


def one_picture_bad_case(name):
    import copy
    import picture_library as PL
    install, cache = PL.discover_roots()
    payloads = copy.deepcopy(PL.load_index(PL.INDEX_DIR))
    group = "builtin"
    if name == "builtin md5 tampered":
        payloads["builtin-bitmaps.json"]["items"][0]["md5"] = "0" * 32
    elif name == "builtin offset tampered":
        payloads["builtin-bitmaps.json"]["items"][0]["offset"] += 1
    elif name == "cache md5 tampered":
        payloads["cache-images.json"]["items"][0]["content_md5"] = "0" * 32
        group = "cache"
    elif name == "vector symbol removed":
        payloads["vector-symbols.json"]["groups"][0]["symbols"].pop()
        group = "vector"
    elif name == "graphcache entry altered":
        payloads["library-tree.json"]["libraries"][0]["entries"][0]["StateCount"] = 99
        group = "library"
    elif name == "window bytes altered":
        payloads["system-windows.json"]["items"][0]["bytes"] += 1
        group = "window"
    elif name == "cross count tampered":
        payloads["cross-reference.json"]["builtin_hit_cache"] += 1
        group = "cross"
    elif name == "manifest sha256 tampered":
        key = sorted(payloads["manifest.json"]["files"])[0]
        payloads["manifest.json"]["files"][key]["sha256"] = "0" * 64
        group = "manifest"
    else:
        raise AssertionError("unknown bad case " + name)
    checks = PL.verify_payloads(payloads, install, cache, groups=(group,))
    failed = [c for c in checks if c["status"] == "fail"]
    need(failed, "fail-closed gap: " + name)
    return "rejected (%d failed items)" % len(failed)


def one_picture_index_file(name):
    folder = SKILL / "assets" / "platform" / "picture-library"
    path = folder / name
    man = jload("assets/platform/picture-library/manifest.json")
    need(path.is_file() and path.stat().st_size > 100, "missing/small index " + name)
    if name == "manifest.json":
        need(man["native_acceptance"] == "unverified" and len(man["sources"]) >= 100,
             "manifest incomplete")
        return "manifest / %d sources" % len(man["sources"])
    rec = man["files"][name]
    need(sha(path) == rec["sha256"] and path.stat().st_size == rec["bytes"],
         "index hash drift " + name)
    return "%d records / %d B" % (rec["records"], rec["bytes"])


def one_picture_vector_group(name):
    data = jload("assets/platform/picture-library/vector-symbols.json")
    group = next(x for x in data["groups"] if x["file"] == name)
    ids = [s["id"] for s in group["symbols"]]
    need(ids and len(ids) == len(set(ids)), "duplicate/missing symbol id in " + name)
    need(all(s["title"] and s["title-en"] and s["xml_sha256"] for s in group["symbols"]),
         "incomplete symbol metadata in " + name)
    return "%d symbols / %s" % (len(ids), group["root"].get("text", ""))


def one_picture_graphcache(guid):
    data = jload("assets/platform/picture-library/library-tree.json")
    lib = next(x for x in data["libraries"] if x["guid"] == guid)
    need(lib["sha256"] and lib["entries"], "empty library " + guid)
    need(all(e["GroupConfig"] and e["StateCount"] >= 1 for e in lib["entries"]),
         "incomplete library entry " + guid)
    return "%d entries / %d B" % (len(lib["entries"]), lib["bytes"])


def one_picture_window(name):
    data = jload("assets/platform/picture-library/system-windows.json")
    win = next(x for x in data["items"] if x["file"] == name)
    need(win["sha256"] and win["variant"] in ("NH", "NV", "SH", "SV"),
         "window metadata incomplete " + name)
    need(len(win["image_md5file"]) == len(set(win["image_md5file"])),
         "duplicate md5file refs " + name)
    return "%s / %d picture blocks" % (win["variant"], win["picture_blocks"])


def one_picture_dimension(row):
    need(row["w"] > 0 and row["h"] > 0 and row["count"] > 0, "bad dimension row")
    return "%dx%d: %d" % (row["w"], row["h"], row["count"])


def one_picture_color(row):
    need(re.fullmatch(r"#[0-9A-Fa-f]{6}", row["color"]) and row["count"] > 0,
         "bad color row")
    return "%s: %d" % (row["color"], row["count"])


# ---------------------------------------------------------------------------
# Automatic picture placement: the 8th (semantic) index is recomputed from the
# real DLL, autoplace is smoke-tested end to end, and deliberately broken
# indexes prove the retrieval chain is fail-closed.
# ---------------------------------------------------------------------------

SEMANTIC_BAD_CASES = (
    "named name tampered", "named gap offset tampered", "named item removed",
    "dll sha256 tampered", "ambiguity flag flipped", "context item removed",
)
SEMANTIC_VERIFY_CHECKS = []


def _semantic_copy(tmp):
    """A private index directory: 7 base indexes + one semantic index."""
    import shutil
    src = SKILL / "assets" / "platform" / "picture-library"
    for name in PICTURE_LIBRARY_FILES:
        shutil.copy2(src / name, tmp / name)
    return jload("assets/platform/picture-library/semantic-index.json")


def _run_semantic_verify(index_dir, install, cache, report):
    import contextlib
    import io
    import picture_autoplace as PA
    sink = io.StringIO()
    with contextlib.redirect_stdout(sink):
        rc = PA.verify_semantics(install, cache, index_dir=Path(index_dir),
                                 report=Path(report))
    return rc, json.loads(Path(report).read_text(encoding="utf-8"))


def picture_semantic_index():
    import picture_autoplace as PA
    sem = jload("assets/platform/picture-library/semantic-index.json")
    need(sem["schema"] == PA.SCHEMA == "haiwell-picture-semantics/1.0",
         "semantic index schema")
    need(sem["native_acceptance"] == "unverified", "semantic acceptance marker")
    lv = sem["levels"]
    need(lv == {"named": 435, "context": 177, "symbol_terms": 430,
                "visual_only": 4259}, "semantic level counts drifted")
    need(len(sem["named_items"]) == 435 and len(sem["context_items"]) == 177,
         "semantic item counts drifted")
    need(len(sem["symbol_groups"]) == 14 and len(sem["categories"]) == 22,
         "symbol vocabulary drifted")
    need(sem["source"]["system_windows"] == 80
         and sem["source"]["embedded_symbol_declarations"] == 850,
         "semantic source summary drifted")
    # The first 16 embedded PNGs are named after the 15 native control types
    # plus the image panel. This is what proves that the name record sits
    # BEFORE its PNG; reading the gap after it would shift every name by one.
    first = [(r["bitmap_index"], r["name_en"]) for r in sem["named_items"][:16]]
    need([i for i, _ in first] == list(range(16)), "first 16 name records misaligned")
    need(first[0][1] == "Bit lamp" and first[15][1] == "Image panel",
         "native control name evidence broken")
    need(all(r["evidence"] == "dll_prior_multilang_record"
             for r in sem["named_items"]), "named evidence policy widened")
    need(all(r["evidence"] == "official_system_window"
             for r in sem["context_items"]), "context evidence policy widened")
    amb = [r for r in sem["named_items"] if r["ambiguous"]]
    need(len(amb) == 12 and len({r["md5"] for r in amb}) == 6,
         "ambiguous downgrade count drifted")
    policy = sem["evidence_policy"]
    need("never" in policy["terms"] and "never" in policy["visual"],
         "evidence policy no longer forbids invented object names")
    donor = set(jload("assets/reference-integrity.json")["files"].values())
    need(sha(SKILL / "assets" / "platform" / "picture-library" /
             "semantic-index.json") not in donor,
         "semantic index byte-identical to donor files")
    profile = jload("assets/platform/profile.json")
    need(profile["picture_semantics"]["levels"] == lv,
         "profile / semantic index level mismatch")
    return ("8th index: %d named / %d context / %d terms / %d visual-only / "
            "%d ambiguous rows, 0 donor duplicates" %
            (lv["named"], lv["context"], lv["symbol_terms"],
             lv["visual_only"], len(amb)))


def picture_semantic_verify():
    import tempfile
    import picture_library as PL
    install, cache = PL.discover_roots()
    SEMANTIC_VERIFY_CHECKS.clear()
    with tempfile.TemporaryDirectory(prefix="haiwell-sem-") as d:
        rc, result = _run_semantic_verify(PL.INDEX_DIR, install, cache,
                                          Path(d) / "semantic-verify.json")
        need(rc == 0 and result["status"] == "pass" and result["failed"] == 0,
             "semantic verify failed: " + ", ".join(
                 c["id"] for c in result["checks"] if c["status"] != "pass")[:200])
        need(result["total"] == 447, "semantic verify item count changed")
        need(result["native_acceptance"] == "unverified", "semantic verify marker")
        SEMANTIC_VERIFY_CHECKS.extend(result["checks"])
    return "ALL_PASS 447/447 semantic items recomputed from the real DLL"


def one_semantic_bad_case(name):
    import tempfile
    import picture_library as PL
    install, cache = PL.discover_roots()
    with tempfile.TemporaryDirectory(prefix="haiwell-sem-bad-") as d:
        tmp = Path(d)
        sem = _semantic_copy(tmp)
        if name == "named name tampered":
            sem["named_items"][0]["name_zh"] = "臆造设备"
        elif name == "named gap offset tampered":
            sem["named_items"][0]["name_gap_offset"] += 1
        elif name == "named item removed":
            sem["named_items"].pop()
        elif name == "dll sha256 tampered":
            sem["source"]["dll_sha256"] = "0" * 64
        elif name == "ambiguity flag flipped":
            next(r for r in sem["named_items"] if r["ambiguous"])["ambiguous"] = False
        elif name == "context item removed":
            sem["context_items"].pop()
        else:
            raise AssertionError("unknown semantic bad case " + name)
        (tmp / "semantic-index.json").write_text(
            json.dumps(sem, ensure_ascii=False), encoding="utf-8")
        rc, result = _run_semantic_verify(tmp, install, cache,
                                          tmp / "bad-verify.json")
        need(rc != 0 and result["status"] == "fail" and result["failed"] > 0,
             "fail-closed gap: " + name)
        return "rejected (%d failed items)" % result["failed"]


def one_semantic_item(row):
    need(row["status"] == "pass", "semantic item failed: " + row["id"])
    return row["detail"][:60]


def one_semantic_level(level):
    sem = jload("assets/platform/picture-library/semantic-index.json")
    value = sem["levels"][level]
    need(isinstance(value, int) and value > 0, "empty semantic level " + level)
    return "%d" % value


def one_semantic_category(cat):
    sem = jload("assets/platform/picture-library/semantic-index.json")
    words = sem["categories"][cat]
    need(words and all(isinstance(w, str) and w for w in words),
         "empty semantic category " + cat)
    return "%d surface forms" % len(words)


def one_semantic_symbol_group(group):
    need(group["text"] and "categories" in group, "empty symbol group")
    return group["text"][:40]


def picture_autoplace_logic():
    """A real autoplace run on a synthetic source: named hits, honest refusals,
    byte-exact exports, a non-overwriting --apply, and a no-hit source."""
    import tempfile
    import picture_autoplace as PA
    import picture_library as PL
    install, cache = PL.discover_roots()
    pump = "04590fa3bc9c4f83a7606e2c16eb22f6"
    valve = "271b232f7fd933f5f25b53ab28d5c13f"
    need(PA.search("提升泵", None, "named", 1)["rows"][0]["md5"] == pump,
         "named pump lookup drifted")
    need(PA.search("阀门", None, "named", 1)["rows"][0]["md5"] == valve,
         "named valve lookup drifted")
    need(not PA.search("__no_such_device__", None, "named", 5)["rows"],
         "invented name produced a named hit")
    need(not PA.search("__no_such_device__", None, "context", 5)["rows"],
         "invented name produced a context hit")
    visual = PA.search("__no_such_device__", None, "visual", 3)
    need(visual["rows"] and all(r["level"] == "visual"
                                and r["confidence"] == "low" for r in visual["rows"]),
         "visual-only rows are not clearly downgraded")
    with tempfile.TemporaryDirectory(prefix="haiwell-autoplace-") as d:
        root = Path(d)
        source = root / "project.json"
        components = [
            {"id": "dev_p101", "type": "Shape", "rect": [100, 100, 140, 140],
             "picture_query": "提升泵"},
            {"id": "dev_v201", "type": "Shape", "rect": [200, 100, 240, 140],
             "picture_query": {"query": "阀门", "size": "32x32"}},
            {"id": "dev_unknown", "type": "Shape", "rect": [300, 100, 340, 140],
             "picture_query": "__no_such_device__"},
            {"id": "bad_board", "type": "HWBoard4", "rect": [400, 100, 440, 140],
             "picture_query": "提升泵"},
        ]
        src = {"schema": "haiwell-project/1.0", "revision": 1,
               "canvas": {"width": 1024, "height": 600},
               "context": {"equipment": "提升泵、阀门"},
               "pages": [{"id": "overview", "name": "总览",
                          "components": components}], "requirements": []}
        original = json.dumps(src, ensure_ascii=False)
        source.write_text(original, encoding="utf-8")
        assets = root / "assets"
        plan, _ = PA.autoplace(source, assets, root / "picture-plan.json", True,
                               install, cache, PL.INDEX_DIR)
        need(plan["schema"] == PA.PLAN_SCHEMA
             and plan["native_acceptance"] == "unverified", "autoplace plan marker")
        need(plan["slots"] == 4 and plan["placed"] == 2 and plan["unplaced"] == 2
             and len(plan["unplaced_slots"]) == 2, "autoplace slot accounting")
        need({p["md5"] for p in plan["placements"]} == {pump, valve},
             "autoplace picked unexpected pictures")
        need(all(p["level"] in ("named", "context")
                 and p["confidence"] in ("high", "medium")
                 and "visual_features_only" not in p["evidence"]
                 for p in plan["placements"]), "autoplace used unproven evidence")
        reasons = [u["reason"] for u in plan["unplaced_slots"]]
        need(any("HWBoard4" in r for r in reasons)
             and any("refusing to invent" in r for r in reasons),
             "autoplace did not refuse unprovable slots")
        for e in plan["exports"]:
            path = assets / e["file"]
            need(e["matches_index"] and path.is_file()
                 and hashlib.md5(path.read_bytes()).hexdigest() == e["md5"],
                 "exported PNG bytes do not match the index")
        applied = Path(str(source) + ".with-pictures.json")
        need(plan.get("applied_source") == str(applied) and applied.is_file(),
             "--apply did not write a new source")
        need(source.read_text(encoding="utf-8") == original,
             "autoplace overwrote the original project source")
        comps = json.loads(applied.read_text(encoding="utf-8"))["pages"][0]["components"]
        need(all("picture_query" not in c for c in comps),
             "picture_query leaked into the built model")
        need(all(c.get("picture", "").endswith(".png") and c.get("is_part") is True
                 for c in comps if c["id"] in ("dev_p101", "dev_v201")),
             "placed slots missing picture/is_part")
        need(all("picture" not in c for c in comps
                 if c["id"] in ("dev_unknown", "bad_board")),
             "refused slots got a picture anyway")
        need(plan["equipment_suggestions"], "equipment vocabulary not surfaced")
        src2 = json.loads(original)
        src2["pages"][0]["components"] = [components[2]]
        s2 = root / "no-hit.json"
        s2.write_text(json.dumps(src2, ensure_ascii=False), encoding="utf-8")
        p2, _ = PA.autoplace(s2, assets, root / "no-hit-plan.json", True,
                             install, cache, PL.INDEX_DIR)
        need(p2["placed"] == 0 and p2["status"] == "no_auto_placement"
             and p2["unplaced"] == 1, "no-hit source still auto-placed a picture")
        need(not (root / "no-hit.json.with-pictures.json").exists(),
             "--apply wrote a source with zero placements")
    return "autoplace: 2 placed / 2 refused / 0 invented / exports byte-checked"


# ---------------------------------------------------------------------------
# Design capability gates: assets are rewritten, invariants are recomputed,
# and the reviewer is proven fail-closed against deliberately broken inputs.
# ---------------------------------------------------------------------------

def _framed_face(source):
    """Drop the picture route and fake the face with a frame plus a property."""
    node = source["pages"][0]["components"][2]
    node.pop("image_face", None)
    node["frame"] = {"color": "#B4C7DC", "inner": "#FFFFFF"}
    node["hw_backcolor"] = {"0": "#FFFFFF", "1": "#EEEEEE"}


def _alarm_cells(source):
    """Alarm page assembled from six same-size input boxes (C27)."""
    source["pages"].append({"id": "alarms", "components": [
        {"id": "cell%d" % i, "type": "TxtShowIput",
         "rect": [150 + i * 100, 120, 240 + i * 100, 140],
         "hw_backcolor": {"0": "#FFFFFF", "1": "#EEEEEE"}}
        for i in range(6)]})


def _alarm_legacy(source):
    """Alarm page still on the abandoned HWAlarmTableControl (C27)."""
    source["pages"].append({"id": "alarms", "components": [
        {"id": "tbl", "type": "HWAlarmTableControl", "rect": [137, 99, 1006, 440]}]})


DESIGN_BAD_CASES = {
    "rect outside canvas": (
        lambda s: s["pages"][0]["components"][0].update({"rect": [40, 24, 1200, 68]}), "C04"),
    "wrong role/type mapping": (
        lambda s: s["requirements"][0].update({"component_ids": ["level_val"]}), "C13"),
    "overlapping hot zones": (
        lambda s: s["pages"][1]["components"][1].update({"rect": [280, 140, 440, 214]}), "C08"),
    "deferred without reason": (
        lambda s: s["requirements"].append({"id": "r99", "page_id": "overview",
                                            "role": "graphic", "component_ids": [],
                                            "status": "deferred"}), "C18"),
    "gauge claimed as implemented": (
        lambda s: s.update({"design_simulation": {"variables": [],
                                                  "required_features": ["gauge"],
                                                  "interactions": []}}), "C20"),
    "trend claimed without deferred": (
        lambda s: s["requirements"].append({"id": "r98", "page_id": "overview",
                                            "role": "graphic", "notes": "趋势",
                                            "component_ids": ["tank_shape"]}), "C19"),
    "input face without both state backgrounds": (
        lambda s: s["pages"][0]["components"][2].pop("image_face", None), "C22"),
    "input face framed instead of declared": (_framed_face, "C22"),
    "value box still bound to a library symbol": (
        lambda s: s["pages"][0]["components"][2].pop("image_face", None), "C23"),
    "lamp still bound to a library symbol": (
        lambda s: s["pages"][0]["components"][3].pop("image_face", None), "C24"),
    "lamp with a single picture": (
        lambda s: s["pages"][0]["components"][3]["image_face"].pop("states"), "C24"),
    "switch still bound to a library symbol": (
        lambda s: s["pages"][1]["components"][1].pop("image_face", None), "C23"),
    "dirty template drops the picture layer": (
        lambda s: s["pages"][1]["components"][2].update(
            {"type": "MutiSw", "template": "seq000308:MutiSw_1"}), "C25"),
    "text wider than its own box": (
        lambda s: s["pages"][0]["components"][0].update({"rect": [40, 24, 120, 68]}), "C26"),
    "alarm page built from cells": (_alarm_cells, "C27"),
    "alarm page on the abandoned table": (_alarm_legacy, "C27"),
}


def symbol_layer_map():
    """A template whose graphic layer is dirty must never reach a payload.

    Captured templates can keep ``<g sign="svg" state-count="0">`` from the
    capture session. ``state-count="0"`` means "this layer holds no state
    figure", so the Designer drops the picture and paints a dashed placeholder
    at the declared 100x100 symbol size - the 2026-11-19 "IO page pasted as
    black boxes" report. This gate pins the dirty set (so a template change is
    noticed), pins the clean set used as the replacement path, and proves that
    a composed payload carries zero such layers.
    """
    import re as _re
    import control_factory as F
    import payload_audit as PA
    import project_source as P

    templates = PA.scan_templates()
    need(len(templates) == TEMPLATE_TOTAL,
         "template scan found %d files" % len(templates))
    dirty = {seq: info["type"] for seq, info in templates.items() if not info["clean"]}
    expected = {"seq000048": "MoveShape", "seq000060": "RotateShape",
                "seq000234": "BitLamp", "seq000238": "BitSw",
                "seq000250": "BitSw", "seq000284": "WordLamp",
                "seq000308": "MutiSw"}
    need(dirty == expected, "dirty template set drifted: %s" % dirty)
    for seq in ("seq000122", "seq000158", "seq000012", "seq000093", "seq000186"):
        need(templates[seq]["clean"],
             "%s is the replacement path but now carries a residual layer" % seq)

    _, catalog, _ = P.load(SKILL / "assets" / "project-source.example.json")
    for page in catalog["pages"]:
        svg, _ = F.compose(page["model"])
        need(not _re.search(r'<g[^>]*sign="svg"[^>]*state-count=', svg),
             "composed payload still carries a residual sign=svg layer: " + page["id"])
    return ("%d templates: %d dirty (all unused) / %d clean; composed example 0 residual"
            % (len(templates), len(dirty), len(templates) - len(dirty)))


def text_fit_gate():
    """Text is drawn at font-size x 1.333, so measure the ink at that size.

    A browser preview draws the CSS px value, which is why a layout can look
    perfect on screen and collide after the paste. ``payload_audit`` renders
    each string with the real font at fs x 1.333 and compares it with its rect;
    this gate proves the measurement works in both directions (clean source
    passes, an oversized string is rejected).
    """
    import copy
    import payload_audit as PA

    source = jload("assets/project-source.example.json")
    report = PA.audit_text(source)
    need(report["status"] == "pass",
         "example source text does not fit: %s" % (report["overflow"][:2] or
                                                   report["collisions"][:2]))
    bad = copy.deepcopy(source)
    bad["pages"][0]["components"][0].update(
        {"text": "污水处理 · 运行总览 · 这是一条故意写长了的标题",
         "rect": [40, 24, 200, 68]})
    answer = PA.audit_text(bad)
    need(answer["status"] == "fail", "oversized string was not caught")
    need(answer["overflow"], "oversized string produced no overflow row")
    return "%d strings fit at fs x 1.333; oversized sample rejected" % report["items"]


def design_assets():
    import design_plan as D
    assets = D.load_assets()
    for key, schema in (("tokens", "haiwell-design-tokens/1.0"),
                        ("layouts", "haiwell-design-layouts/1.0"),
                        ("recipes", "haiwell-design-recipes/1.0"),
                        ("semantics", "haiwell-control-semantics/1.0"),
                        ("masters", "haiwell-equipment-masters/1.0")):
        need(assets[key].get("schema") == schema, "design asset schema wrong: " + key)
    need(len(assets["tokens"]["themes"]) == 5, "5 themes required")
    need(len(assets["layouts"]["layouts"]) == 3, "3 layouts required")
    need(len(assets["recipes"]["recipes"]) == 6, "6 recipes required")
    need(len(assets["semantics"]["types"]) == 15, "15 control semantics required")
    need(len(assets["masters"]["masters"]) == 6, "6 equipment masters required")
    need(len(assets["semantics"]["interaction_kinds"]) == 9, "9 interaction kinds required")
    return "6 assets / 5 themes / 3 layouts / 6 recipes / 15 semantics / 6 masters"


def design_invariants():
    import design_plan as D
    assets = D.load_assets()
    D.validate_assets(assets)
    themes = assets["tokens"]["themes"]
    ratios = [round(D.contrast_ratio(p["foreground"], p["background"]), 2)
              for t in themes for p in t["contrast_pairs"]]
    need(min(ratios) >= 4.5, "a theme contrast pair is below 4.5")
    suggestion = D.suggest("manual", assets)
    need(suggestion["schema"] == "haiwell-design-suggestion/1.0", "suggestion schema wrong")
    need(suggestion["native_acceptance"] == "unverified", "suggestion acceptance marker missing")
    need(len(suggestion["requirements_skeleton"]) == len(suggestion["modules"]),
         "suggestion skeleton does not cover every module")
    return "all invariants recomputed; min contrast %.2f; --suggest manual OK" % min(ratios)


def _expect_rejected(label, fn):
    try:
        fn()
    except (ValueError, AssertionError, TypeError, KeyError):
        return
    raise AssertionError("fail-closed gap: " + label + " was accepted")


def design_review_logic():
    import copy
    import design_plan as D
    from project_source import ROLES
    assets = D.load_assets()
    source = jload("assets/project-source.example.json")
    report = D.review(source, assets, source_name="assets/project-source.example.json")
    need(report["status"] == "pass", "example source design review != pass")
    need(report["native_acceptance"] == "unverified", "design review acceptance marker missing")
    need(report["schema"] == "haiwell-design-review/1.0", "review schema wrong")
    rejected = 0
    for name, (mutate, expected) in DESIGN_BAD_CASES.items():
        broken = copy.deepcopy(source)
        mutate(broken)
        answer = D.review(broken, assets)
        failed = {c["id"] for c in answer["checks"] if c["status"] == "fail"}
        need(expected in failed, "%s: expected %s in %s" % (name, expected, sorted(failed)))
        need(answer["status"] == "fail", name + ": review did not fail")
        rejected += 1
    hexes = D.factory_hexes(assets["platform_tokens"])
    bad_theme = copy.deepcopy(assets["tokens"]["themes"][0])
    bad_theme["recolor"]["#123456"] = "#FFFFFF"
    _expect_rejected("recolor key outside token whitelist",
                     lambda: D.validate_theme(bad_theme, assets["tokens"], hexes))
    bad_contrast = copy.deepcopy(assets["tokens"]["themes"][0])
    bad_contrast["contrast_pairs"][0].update({"foreground": "#777777",
                                              "background": "#888888", "min_ratio": 4.5})
    _expect_rejected("contrast below threshold",
                     lambda: D.validate_theme(bad_contrast, assets["tokens"], hexes))
    bad_layout = copy.deepcopy(assets["layouts"]["layouts"][0])
    bad_layout["regions"]["content"] = [0, 0.14, 1, 0.86]
    _expect_rejected("overlapping layout regions", lambda: D.validate_layout(bad_layout))
    bad_recipe = copy.deepcopy(assets["recipes"]["recipes"][0])
    bad_recipe["modules"][0]["role"] = "not_a_role"
    _expect_rejected("unknown recipe role",
                     lambda: D.validate_recipe(bad_recipe, ROLES, set(assets["control_map"])))
    bad_masters = copy.deepcopy(assets["masters"])
    bad_masters["masters"][0]["ports"][0]["anchor_px"] = [500, 500]
    _expect_rejected("port anchor outside master", lambda: D.validate_masters(bad_masters))
    bad_semantics = copy.deepcopy(assets["semantics"])
    bad_semantics["types"].pop("HWBoard4")
    _expect_rejected("missing control semantics type",
                     lambda: D.validate_semantics(bad_semantics, set(assets["control_map"])))
    bad_simulation = {"variables": [{"id": "level", "type": "number", "min": 0,
                                     "max": 5, "step": 0.3, "initial": 1.0}],
                      "required_features": [], "interactions": []}
    _expect_rejected("number variable not aligned to step",
                     lambda: D.validate_simulation(bad_simulation, {"overview"}, {},
                                                   assets["semantics"]["interaction_kinds"]))
    _expect_rejected("unknown recipe suggestion", lambda: D.suggest("nope", assets))
    rejected += 8
    return "example source PASS; %d/%d deliberately broken inputs rejected" % (rejected, rejected)


def design_not_bytecopy():
    baseline = jload("assets/reference-integrity.json")
    donor = set(baseline["files"].values())
    local = []
    for folder in ("assets/design", "references/design"):
        for path in sorted((SKILL / folder).rglob("*")):
            if path.is_file():
                local.append((path.relative_to(SKILL).as_posix(), sha(path)))
    need(len(local) >= 20, "design file set incomplete: %d" % len(local))
    duplicated = [rel for rel, digest in local if digest in donor]
    need(not duplicated, "design files byte-identical to donor: " + ", ".join(duplicated[:5]))
    return "%d design files, 0 byte-identical to the donor's 154 files" % len(local)


def u3_visual_audit():
    """Full-coverage ui-u3 visual recomputation: 120 entry renders + 720 states."""
    import verify_style_u3_audit as A
    result = A.run()
    need(result["status"] == "pass" and result["failed"] == 0,
         "%d failed: %s" % (result["failed"],
                            "; ".join(r["item"] + ": " + r["detail"]
                                      for r in result["items"] if r["status"] == "fail")[:300]))
    need(result["native_acceptance"] == "unverified", "acceptance marker lost")
    return "%d/%d recomputed (143 source files, 120 overview renders, " \
           "720 module states, 7 bad cases)" % (result["passed"], result["total"])


def u3_symbols_verified():
    """Standalone equipment symbols + overview coordinate sheet, recomputed from disk."""
    import verify_style_u3_symbols as S
    result = S.run()
    need(result["status"] == "pass" and result["failed"] == 0,
         "%d failed: %s" % (result["failed"],
                            "; ".join(r["item"] + ": " + r["detail"]
                                      for r in result["items"] if r["status"] == "fail")[:300]))
    need(result["native_acceptance"] == "unverified", "acceptance marker lost")
    return "%d/%d recomputed (64 standalone svg + 96 pages / 768 nodes, 7 bad cases)" % (
        result["passed"], result["total"])


def hpk_study_library():
    """The hmi-process-kit study library is recomputed from its own evidence
    archive, never from the other installed skill at runtime.
    """
    import verify_style_hpk as H
    result = H.run()
    need(result["status"] == "pass" and result["failed"] == 0,
         "%d failed: %s" % (result["failed"],
                            "; ".join(r["item"] + ": " + r["detail"]
                                      for r in result["items"] if r["status"] == "fail")[:300]))
    need(result["native_acceptance"] == "unverified", "acceptance marker lost")
    return "%d/%d recomputed (80 archived files, 14 assets, 0 donor duplicates)" % (
        result["passed"], result["total"])


def hpk_gap_scan():
    """Coverage matrix + automatic gap discovery are a separate fail-closed gate.

    A new or changed file in the source skill becomes a listed gap here, so
    unlearned knowledge surfaces without anyone naming it explicitly.
    """
    import scan_style_hpk_gaps as G
    result = G.scan()
    need(result["status"] == "pass" and result["failed"] == 0,
         "%d failed: %s" % (result["failed"],
                            "; ".join(r["item"] + ": " + r["detail"]
                                      for r in result["items"] if r["status"] == "fail")[:300]))
    need(not result["gaps"],
         "unlearned source content: " + "; ".join(
             g["kind"] + ":" + g["path"] for g in result["gaps"][:5]))
    need(result["coverage"]["covered"] == 80 == result["coverage"]["total"],
         "coverage is not 80/80")
    return "%d/%d gap checks, 0 gaps, 80/80 covered" % (result["passed"], result["total"])


def hpk_advisor():
    """The execution half: 17 assets are re-derived item by item into guidance."""
    import hpk_design_advisor as A
    result = A.run()
    need(result["status"] == "pass" and result["failed"] == 0,
         "%d failed: %s" % (result["failed"],
                            "; ".join(r["item"] + ": " + r["detail"]
                                      for r in result["items"] if r["status"] == "fail")[:300]))
    need(result["native_acceptance"] == "unverified", "acceptance marker lost")
    return "%d/%d advisor checks (17 assets, 80 covered files, 251 facts, 54 gates)" % (
        result["passed"], result["total"])


def manual_style_library():
    """The clear-blue manual-page style is a first-class asset: 15 checks that
    recompute palette contrast, both layout variants, the nav control shape and
    the 13 tampered bad cases, plus pixel-level sampling of the two screenshots.
    """
    import verify_style_manual as M
    result = M.run()
    need(result["status"] == "pass" and result["failed"] == 0,
         "%d failed: %s" % (result["failed"],
                            "; ".join(r["item"] + ": " + r["detail"]
                                      for r in result["items"] if r["status"] == "fail")[:300]))
    need(result["native_acceptance"] == "unverified", "acceptance marker lost")
    need(result["total"] >= 15, "manual style checks shrank to %d" % result["total"])
    return "%d/%d recomputed (2 screenshots, 2 layout variants, %d bad cases)" % (
        result["passed"], result["total"],
        sum(1 for r in result["items"] if r["item"].startswith("reject ")))


def pfd_routing_rules():
    """The P&ID routing contract: machine-checkable rules, a real 17-route
    example exported from the delivered A10-G project, and one tampered bad case
    per rule so every rule is proven fail-closed.
    """
    import verify_pfd_routing as R
    result = R.run()
    need(result["status"] == "pass" and result["failed"] == 0,
         "%d failed: %s" % (result["failed"],
                            "; ".join(r["item"] + ": " + r["detail"]
                                      for r in result["items"] if r["status"] == "fail")[:300]))
    need(result["native_acceptance"] == "unverified", "acceptance marker lost")
    need(result["total"] >= 29, "routing checks shrank to %d" % result["total"])
    # 数字一律现场数，不写死 —— 加一条规则就得让这行跟着变，否则闸门会谎报
    rules = R.load(R.RULES_PATH)
    example = R.load(R.EXAMPLE_PATH)
    covered = {rid for _, _, rid in R.bad_cases()}
    need(len(covered) == len(rules["rules"]), "bad cases %d != rules %d"
         % (len(covered), len(rules["rules"])))
    return "%d/%d recomputed (%d rules, %d routes, %d readouts, %d bad cases)" % (
        result["passed"], result["total"], len(rules["rules"]),
        len(example["routes"]), len(example["readouts"]), len(covered))


def wireframe_baseline():
    """线稿 / 草稿版基线：14 条机检判据，用一个合规正例跑通，再为每条规则配一个反例。
    加规则必须同时加反例——反例覆盖数与规则数不一致时这里直接 FAIL，闸门不许谎报。
    两档预算的包含关系也现场核：draft 必须比 wireframe 更紧（更少文字 / 更少控件 / 更少墨）。
    """
    import verify_wireframe as W
    result = W.run("wireframe")
    need(result["status"] == "pass" and result["failed"] == 0,
         "%d failed: %s" % (result["failed"],
                            "; ".join(r["item"] + ": " + r["detail"]
                                      for r in result["items"] if r["status"] == "fail")[:300]))
    need(result["native_acceptance"] == "unverified", "acceptance marker lost")
    rules = W.load(W.RULES_PATH)
    need(rules["schema"] == W.SCHEMA, "wireframe rules schema drifted")
    covered = {rid for _, _, rid in W.bad_cases()}
    need(len(covered) == len(rules["rules"]),
         "bad cases %d != rules %d" % (len(covered), len(rules["rules"])))
    need(result["total"] >= 15, "wireframe checks shrank to %d" % result["total"])
    lv = rules["levels"]
    need(lv["draft"]["text_budget"] <= lv["wireframe"]["text_budget"]
         and lv["draft"]["control_budget"] <= lv["wireframe"]["control_budget"]
         and lv["draft"]["base_ink_ratio_max"] <= lv["wireframe"]["base_ink_ratio_max"],
         "draft 档预算不得比 wireframe 档更松")
    # 字数上限这条是本轮实测出来的：48px 块 + 4 字符，14pt 要 44.8px > 42px 预算
    r = rules["tokens"]["readout"]
    need(4 * r["char_w_factor"] * 13 * r["px_per_pt"] <= r["width_budget_px"],
         "13pt x 4 字符已超预算，公式被改坏了")
    need(4 * r["char_w_factor"] * 14 * r["px_per_pt"] > r["width_budget_px"],
         "14pt x 4 字符不该通过预算，公式被改松了")
    return "%d/%d recomputed (%d rules, %d bad cases, 2 levels)" % (
        result["passed"], result["total"], len(rules["rules"]), len(covered))


def follow_baseline():
    """随动选项表：登记表自洽 + 游标9 的克隆链逐条复算。

    游标9（HWCursor12）是本技能里唯一「一个变量推着一个可见量走」的可用机制，
    它的实例来自用户 2026-12-01 在 Designer 里亲手拖出并绑变量的抓包。这里不
    复用适配器自己的断言，而是从模板二进制重新解码、重新克隆两份，再把四条
    铁律当场量一遍 —— 适配器改坏了要红，模板被换了也要红。
    """
    import importlib
    import control_factory as F
    import cursor9_factory as C9
    import follow_factory as FF
    import project_source as P

    reg = FF.registry()
    need(reg.get("schema") == "haiwell-follow-kinds/1.0", "follow registry schema drifted")
    kinds = FF.kinds()
    need(len(kinds) == len(reg["kinds"]), "duplicate follow kind in registry")
    need("level" in kinds and kinds["level"]["status"] == "available",
         "cursor9 level follow must stay available")
    need(list(kinds["level"]["slots"]) == ["HWNumVar"],
         "cursor9 binds exactly one numeric variable")

    native = set(P.native_types())
    catalog = F.template_catalog()
    for kind, row in kinds.items():
        need(row.get("status") in ("available", "blocked"),
             "%s: unknown status %r" % (kind, row.get("status")))
        if row["status"] == "blocked":
            # A blocked mechanism is allowed to stay unknown, never to stay silent.
            need((row.get("verification") or {}).get("blocked_reason"),
                 "%s is blocked but records no reason" % kind)
            need(not row.get("adapter"), "%s is blocked yet ships an adapter" % kind)
            continue
        need(row["native_type"] in native,
             "%s: %s is not a template-backed native type" % (kind, row["native_type"]))
        need(row["template"] in catalog["by_key"],
             "%s: template %s missing from catalog" % (kind, row["template"]))
        need(row.get("slots"), "%s: no binding slot declared" % kind)
        module, _, func = str(row["adapter"]).partition(".")
        need(callable(getattr(importlib.import_module(module), func, None)),
             "%s: adapter %s is not callable" % (kind, row["adapter"]))
        for key in ("min", "max", "fill"):
            need(key in row["params"], "%s: params.%s not documented" % (kind, key))

    # The template itself: decoded, one group, symbol box as captured.
    src = C9.source()
    need(src["fragment"].count('sym-type="HWCursor12"') == 1,
         "cursor9 template lost its sym-type marker")
    need(src["box"] == (45, 222),
         "cursor9 symbol box drifted to %r (was 45x222)" % (src["box"],))
    need(src["fragment"].count("<hwsymbol") == 1, "cursor9 template lost hwsymbol")

    # Clone it twice the way two tanks would, and measure the four hard rules.
    rows = C9.selfcheck()
    need(len(rows) == 2, "cursor9 self-check must clone two instances")
    ids = []
    for comp, frag, changes in rows:
        w = comp["rect"][2] - comp["rect"][0]
        h = comp["rect"][3] - comp["rect"][1]
        need('width="%d"' % w in frag and 'height="%d"' % h in frag,
             "%s: symbol box not rewritten to %dx%d" % (comp["id"], w, h))
        need(frag.count(comp["id"]) >= 3, "%s: identity not written everywhere" % comp["id"])
        need('EnabledBorderColor="false"' in frag, "%s: border still on" % comp["id"])
        # Exactly one: the groove. Hitting the second copy switches the fill off.
        need(frag.count('EnabledBackgroundColor="false"') == 1,
             "%s: groove toggle hit the fill flag" % comp["id"])
        need('HWNumVar="%s"' % comp["variable"]["name"] in frag,
             "%s: variable slot not written" % comp["id"])
        need(not re.search(r'VariableID(?:\\?&quot;|\\?")\s*:\s*(?!0)\d', frag),
             "%s: original variable record id survived" % comp["id"])
        fill = comp["cursor"]["fill"]
        # Three copies exist (symCache / DynamicColorConfiguration / item) and
        # they are all rewritten to one spelling, so the old colour must be gone
        # entirely and the new one present three times.
        need(frag.lower().count("1e90ff") == 0, "%s: template fill survived" % comp["id"])
        need(frag.count(fill) >= 3,
             "%s: fill written %d times, expected 3 copies" % (comp["id"], frag.count(fill)))
        need('MinRange="%g"' % comp["cursor"]["min"] in frag
             and 'MaxRange="%g"' % comp["cursor"]["max"] in frag,
             "%s: range not applied" % comp["id"])
        # Record ids only: quoted "ID":<n>. An unquoted tail would also catch
        # VariableID, and that one is deliberately zero on both clones.
        ids.append(set(re.findall(r'(?:\\?&quot;|\\?")ID(?:\\?&quot;|\\?")\s*:\s*(\d+)', frag)))
    need(not (ids[0] & ids[1]), "two cloned cursor9 instances share record ids")

    # A broken follow node must be refused before it can reach a payload.
    out, refused = FF.selfcheck()
    need(len(refused) >= 6, "follow self-check kept only %d bad cases" % len(refused))
    need(out["type"] == "HWCursor12" and out["template"].startswith("seq900101:"),
         "follow level did not expand to the cursor9 template")

    # The compile path, not just the factory: a follow node becomes a native one.
    probe = {
        "schema": "haiwell-project/1.0", "revision": "check-follow",
        "canvas": {"width": 1024, "height": 600},
        "context": {"equipment": "tank", "tasks": "read level"},
        "pages": [{"id": "overview", "name": "总览", "components": [
            {"id": "p_tank", "type": "Shape", "rect": [100, 100, 200, 290],
             "fill": "#FFFFFF", "stroke": "#24405A"},
            {"id": "lvl_t1", "rect": [111, 111, 189, 258],
             "follow": {"kind": "level", "min": 0, "max": 1.5, "points": 2,
                        "fill": "#9CC2E4", "var": "LT101_LEVEL"}},
            {"id": "cap", "type": "TxtBlock", "rect": [100, 300, 200, 320], "text": "T-101"},
        ]}],
        "requirements": [
            {"id": "r1", "role": "graphic", "page_id": "overview", "component_ids": ["p_tank"]},
            {"id": "r2", "role": "reading", "page_id": "overview", "component_ids": ["lvl_t1"]},
            {"id": "r3", "role": "static", "page_id": "overview", "component_ids": ["cap"]},
        ],
    }
    _raw, catalog2, coverage = P.compile_source(probe)
    need(coverage["status"] == "complete", "follow probe coverage: %s" % coverage["errors"])
    node = catalog2["pages"][0]["model"]["components"][1]
    need(node["type"] == "HWCursor12" and node["template"] == "seq900101:Cursor12_1",
         "follow block did not expand: %r / %r" % (node.get("type"), node.get("template")))
    need(node["unbound_variable_keys"] == ["HWNumVar"], "cursor9 slot list drifted")
    need("follow" not in node, "follow block left in the compiled model")
    svg, report = F.compose(catalog2["pages"][0]["model"])
    need(report["native_types"].count("HWCursor12") == 1, "cursor9 missing from the payload")
    ET.fromstring(svg)

    # C28 must exist and must not fire on a source with no follow control.
    import design_plan as D
    plain = D.review(jload("assets/project-source.example.json"), D.load_assets())
    verdict = {c["id"]: c["status"] for c in plain["checks"]}
    need(verdict.get("C28") == "not_applicable",
         "C28 fired on a project with no follow control: %r" % verdict.get("C28"))

    return ("%d follow kinds (%d available), cursor9 %d B: symbol box / border / groove / "
            "fill x3 / range / slot / ids recomputed; %d bad follow nodes refused"
            % (len(kinds), sum(r["status"] == "available" for r in kinds.values()),
               src["bytes"], len(refused)))


def hpk_guidance_in_review():
    """A real design review and a recipe suggestion must both carry the study
    library. Without this, learned knowledge would stay a read-only appendix.
    """
    import design_plan as D
    source = jload("assets/project-source.example.json")
    report = D.review(source, D.load_assets())
    g = report.get("hpk_guidance")
    need(isinstance(g, dict) and g.get("status") == "ok",
         "design review lost HPK guidance: %r" % (g or {}).get("reason"))
    need(g["native_acceptance"] == "unverified", "guidance acceptance overstated")
    need(len(g["page_blueprints"]) == 5, "five blueprints missing from review")
    need(g["project_alignment"]["source_pages"] == len(source["pages"]),
         "guidance not aligned against the real project source")
    need(g["trend"]["deferred"]["status"] == "deferred", "trend not deferred")
    need(g["trend"]["deferred"]["reason"], "trend deferred has no reason")
    need(g["visual"]["is_pseudo_3d"] is False, "flat-outline verdict was rewritten")
    need(len(g["requirements_advice"]) >= 7, "requirements advice missing")
    s = D.suggest("alarms", D.load_assets())
    need("advisor" in s.get("hpk_reference", {}), "recipe suggestion lost HPK reference")
    return "review + suggestion carry HPK; aligned to %d real pages, %d gates mapped" % (
        g["project_alignment"]["source_pages"], g["gates"]["mapped"])


def markdown_link_rows():
    """Authored Markdown only; archived read-only source copies are excluded."""
    import re
    docs = [SKILL / "SKILL.md"]
    for folder in ("references", "assets/design", "assets/platform", "examples"):
        base = SKILL / folder
        if base.is_dir():
            docs += sorted(p for p in base.rglob("*.md") if p.is_file())
    rows = []
    for doc in docs:
        text = doc.read_text(encoding="utf-8")
        for m in re.finditer(r"\[[^\]]*\]\(([^)#]+)(?:#[^)]*)?\)", text):
            link = m.group(1).strip().split("?")[0]
            if not link or link.startswith(("http:", "https:", "mailto:", "data:", "/", "#")):
                continue
            rows.append((doc, link))
    return rows


def one_markdown_link(doc, link):
    need((doc.parent / link).exists(), "broken relative link: " + link)
    return "resolves"


def markdown_links():
    rows = markdown_link_rows()
    bad = ["%s -> %s" % (d.relative_to(SKILL), l) for d, l in rows
           if not (d.parent / l).exists()]
    need(not bad, "broken relative links: " + "; ".join(bad[:5]))
    return "%d authored docs, %d relative links resolve" % (
        len({d for d, _ in rows}), len(rows))


def one_hpk_item(row):
    need(row["status"] == "pass", row["detail"])
    return row["detail"]


def one_design_file(path):
    text = path.read_text(encoding="utf-8")
    need(len(text) > 100, "design file too short: " + path.name)
    if path.suffix.lower() == ".json":
        data = json.loads(text)
        need(isinstance(data, dict) and data.get("schema"), "design json needs a schema")
    return "%d B" % path.stat().st_size


def one_design_bad_case(name):
    import copy
    import design_plan as D
    mutate, expected = DESIGN_BAD_CASES[name]
    source = copy.deepcopy(jload("assets/project-source.example.json"))
    mutate(source)
    report = D.review(source, D.load_assets())
    failed = {c["id"] for c in report["checks"] if c["status"] == "fail"}
    need(expected in failed and report["status"] == "fail",
         "%s was not rejected by %s" % (name, expected))
    return "rejected by " + expected


def one_equipment_master(master):
    size = master["size_px"]
    ports = {p["id"]: p["anchor_px"] for p in master["ports"]}
    need(len(ports) == len(master["ports"]), "duplicate port id: " + master["id"])
    for name, anchor in ports.items():
        need(0 <= anchor[0] < size[0] and 0 <= anchor[1] < size[1],
             "port outside master: %s/%s" % (master["id"], name))
    return "%dx%d, %d ports" % (size[0], size[1], len(ports))


def one_semantic_type(name, semantics):
    from project_source import ROLES
    row = semantics["types"][name]
    need(set(row["roles"]) <= set(ROLES), "unknown role on " + name)
    need(row["interaction_kind"] is None
         or row["interaction_kind"] in semantics["interaction_kinds"],
         "unknown interaction kind on " + name)
    need(isinstance(row["states"], list) and isinstance(row["min_rect_px"], list)
         and len(row["min_rect_px"]) == 2, "incomplete semantics: " + name)
    return "%s / %s" % (",".join(row["roles"]), row["interaction_kind"] or "none")


def end_to_end(port=18877):
    import shutil
    import tempfile
    import build_project
    tmp = Path(tempfile.mkdtemp(prefix="haiwell-check-"))
    out = tmp / "build-r1"
    proc = None
    try:
        result = build_project.build(
            SKILL / "assets" / "project-source.example.json", out, port, True)
        need(result["coverage"] == "complete", "build coverage failed")
        for rel in ("open-editor.cmd", "open-editor.ps1", "session/session.json",
                    "runtime/scripts/start_editor.py",
                    "runtime/assets/editor-kit/server.py",
                    "runtime/assets/templates/template-index.json",
                    "runtime/assets/platform/control-map.json",
                    "runtime/assets/design/design-tokens.json",
                    "runtime/scripts/design_plan.py",
                    "runtime/scripts/picture_library.py",
                    "runtime/scripts/picture_autoplace.py",
                    "runtime/scripts/hpk_design_advisor.py",
                    "runtime/assets/platform/picture-library/manifest.json",
                    "runtime/assets/platform/picture-library/semantic-index.json"):
            need((out / rel).is_file(), "missing build output " + rel)
        # The learned library must survive into the portable runtime, otherwise
        # an offline project would silently lose its HPK guidance.
        hpk_runtime = out / "runtime/assets/design/style-hpk"
        need(hpk_runtime.is_dir(), "portable runtime has no style-hpk library")
        hpk_files = sorted(p.name for p in hpk_runtime.iterdir() if p.is_file())
        need(len(hpk_files) == 17,
             "portable runtime has %d style-hpk files, expected 17" % len(hpk_files))
        need(all(b < 128 for b in (out / "open-editor.cmd").read_bytes()),
             "open-editor.cmd is not ASCII")
        need(all(b < 128 for b in (out / "open-editor.ps1").read_bytes()),
             "open-editor.ps1 is not ASCII")
        report = json.loads((out / "build-report.json").read_text(encoding="utf-8"))
        need(report["native_acceptance"] == "unverified", "build report marker missing")
        need(report["downgraded_types"] == [], "build report shows downgrades")
        env = dict(os.environ)
        env["PYTHONPATH"] = ""
        # The portable runtime must be able to re-review a real project source
        # without the installed skill directory being on sys.path.
        runtime_review = tmp / "runtime-review.json"
        probe = subprocess.run(
            [sys.executable, "-X", "utf8", str(out / "runtime/scripts/design_plan.py"),
             "--source", str(SKILL / "assets" / "project-source.example.json"),
             "--out", str(runtime_review)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, timeout=60)
        need(probe.returncode == 0,
             "portable design review failed: " + (probe.stdout or "")[-300:])
        reviewed = json.loads(runtime_review.read_text(encoding="utf-8"))
        need(reviewed["status"] == "pass" and reviewed["native_acceptance"] == "unverified",
             "portable design review report inconsistent")
        need(reviewed.get("hpk_guidance", {}).get("status") == "ok",
             "portable design review lost HPK guidance")
        need(len(reviewed["hpk_guidance"]["page_blueprints"]) == 5,
             "portable HPK guidance has no blueprints")
        # Run the advisor from the portable runtime, with the installed skill
        # directory deliberately absent from sys.path.
        advisor_probe = subprocess.run(
            [sys.executable, "-X", "utf8",
             str(out / "runtime/scripts/hpk_design_advisor.py"), "--summary-only"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, timeout=60)
        need(advisor_probe.returncode == 0,
             "portable HPK advisor failed: " + (advisor_probe.stdout or "")[-300:])
        need("VERIFY PASS" in advisor_probe.stdout,
             "portable HPK advisor did not report a full pass")
        # The portable runtime carries picture-library indexes too; lookup must
        # work with no installed skill directory and no original software files.
        lookup = subprocess.run(
            [sys.executable, "-X", "utf8",
             str(out / "runtime/scripts/picture_library.py"),
             "lookup", "--size", "300x300", "--limit", "2"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, timeout=60)
        need(lookup.returncode == 0 and "matched 531" in lookup.stdout,
             "portable picture lookup failed: " + (lookup.stdout or "")[-300:])
        # The 8th (semantic) index and its CLI must also run from the portable
        # runtime with no installed skill directory and no original software.
        semantic = subprocess.run(
            [sys.executable, "-X", "utf8",
             str(out / "runtime/scripts/picture_autoplace.py"),
             "lookup", "--query", "提升泵", "--level", "named", "--limit", "2"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env,
            timeout=60)
        need(semantic.returncode == 0
             and "04590fa3bc9c4f83a7606e2c16eb22f6" in semantic.stdout
             and "named" in semantic.stdout,
             "portable semantic lookup failed: " + (semantic.stdout or "")[-300:])
        proc = subprocess.Popen(
            [sys.executable, "-X", "utf8", str(out / "runtime/scripts/start_editor.py"),
             "--session", str(out / "session/session.json"), "--no-open"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
        base = "http://127.0.0.1:%d" % port
        cfg = None
        for _ in range(40):
            try:
                with urllib.request.urlopen(base + "/api/config", timeout=1) as r:
                    cfg = json.loads(r.read())
                break
            except Exception:
                time.sleep(0.25)
        need(cfg is not None, "editor server did not become ready")
        need(cfg["native_ready"] is True, "native_ready false")
        need(len(cfg["native_types"]) == CATALOG_TYPES
             and cfg["template_count"] == TEMPLATE_TOTAL,
             "runtime catalog inconsistent: %d native types / %d templates "
             "(expected %d / %d)" % (len(cfg["native_types"]), cfg["template_count"],
                                     CATALOG_TYPES, TEMPLATE_TOTAL))
        need(cfg["native_acceptance"] == "unverified", "config marker missing")
        ident = json.loads(urllib.request.urlopen(base + "/api/identity", timeout=2).read())
        need(ident["schema"] == "haiwell-editor-identity/1.0", "identity schema mismatch")
        body = json.dumps({"revision": cfg["model"]["revision"],
                           "page_id": cfg["pageId"],
                           "sequence": cfg["sequence"], "patches": []}).encode()
        req = urllib.request.Request(
            base + "/api/check", data=body, method="POST",
            headers={"Content-Type": "application/json",
                     "X-Local-Token": cfg["token"], "Origin": base})
        with urllib.request.urlopen(req, timeout=20) as r:
            answer = json.loads(r.read())
        need(answer["ok"] and answer["check_only"], "check endpoint failed")
        need(answer["report"]["payload_bytes"] > 0, "empty payload")
        need(answer["native_acceptance"] == "unverified", "check marker missing")
        bad = urllib.request.Request(
            base + "/api/check", data=body, method="POST",
            headers={"Content-Type": "application/json", "Origin": base})
        try:
            urllib.request.urlopen(bad, timeout=3)
            raise AssertionError("missing token was accepted")
        except urllib.error.HTTPError as e:
            need(e.code == 403, "wrong status for missing token: %d" % e.code)
        return "build + CMD + runtime + /api/config + /api/check + 403 guard"
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
        shutil.rmtree(tmp, ignore_errors=True)


def clipboard_write():
    import project_source as P
    import control_factory as F
    from clipboard_win import Sequence, publish
    _, catalog, _ = P.load(SKILL / "assets" / "project-source.example.json")
    payload, _ = F.build_payload(catalog["pages"][0]["model"])
    receipt = publish(payload, Sequence(), "svgdata")
    need(receipt["exact_readback"] is True, "readback mismatch")
    need(receipt["sha256"] == hashlib.sha256(payload).hexdigest(), "sha mismatch")
    need(receipt["format"] == "svgdata", "wrong format published")
    return "real clipboard write + full byte readback (%d B)" % receipt["bytes"]


# ---- per-item expansion: no sampling, every disk object gets its own line ----

def one_capture(path):
    import svgdata_codec as C
    raw = path.read_bytes()
    info = C.decode(raw)
    need(info["fixed_header"] == C.FIXED_HEADER, "header mismatch")
    need(info["suffix"] == C.TAIL, "tail mismatch")
    need(info["length_prefix_value"] == info["json_utf8_bytes"], "prefix mismatch")
    need(info["prefix_bytes"] in (2, 3), "prefix length")
    need(C.round_trip(raw), "byte round-trip")
    return "%d B / prefix %d B / %d JSON B" % (
        info["total_bytes"], info["prefix_bytes"], info["json_utf8_bytes"])


def one_template(row):
    import svgdata_codec as C
    import control_factory as F
    path = SKILL / row["file"]
    need(path.is_file(), "missing file")
    need(sha(path) == row["sha256"], "sha mismatch")
    svg = C.decode(path.read_bytes())["svg"]
    _, groups = F.split_top_groups(svg)
    need(bool(groups), "no top-level control groups")
    need(all(g["type"] and g["id"] for g in groups), "incomplete group metadata")
    return "%d groups / %s" % (len(groups), ",".join(sorted({g["type"] for g in groups})))


def one_control_type(name):
    import control_factory as F
    control_map = jload("assets/platform/control-map.json")
    row = control_map[name]
    need(row["count"] > 0, "no captured instances")
    need(bool(row["attribute_keys"]) and bool(row["child_tags"]), "empty schema")
    need(name in F.template_catalog()["by_type"], "no template")
    return "%d attrs / %d instances / %d child tags" % (
        len(row["attribute_keys"]), row["count"], len(row["child_tags"]))


def one_module(path):
    compile(path.read_text(encoding="utf-8"), str(path), "exec")
    return "%d B compiles" % path.stat().st_size


def one_marker(rel):
    text = (SKILL / rel).read_text(encoding="utf-8")
    need("unverified" in text, "missing unverified marker")
    return "marked"


def system_symbol_library_assets():
    """The factory symbol-definition layer is a first-class deliverable."""
    import system_symbol_library as S
    base = SKILL / "assets" / "platform" / "system-symbol-library"
    need(all((base / n).is_file() for n in S.FILES), "missing system symbol asset")
    man = jload("assets/platform/system-symbol-library/manifest.json")
    for name, row in man["files"].items():
        p = base / name
        need(sha(p) == row["sha256"] and p.stat().st_size == row["bytes"],
             "asset drift: " + name)
    lm = jload("assets/platform/system-symbol-library/library-map.json")
    need(lm["schema"] == S.SCHEMA and lm["native_acceptance"] == "unverified",
         "system symbol acceptance marker")
    need(lm["counts"]["catalog_unique_ids"] == 481, "catalog count drift")
    return "7 assets / %d unique ids / %d source hashes" % (
        lm["counts"]["catalog_unique_ids"], len(man["sources"]))


def system_symbol_library_verify():
    """Re-run the full 1602-item recomputation against the real installation."""
    import contextlib
    import io
    import system_symbol_library as S
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        result = S.verify()
    need(result["status"] == "pass" and result["failed"] == 0,
         "%d failed; tail=%s" % (result["failed"], buf.getvalue()[-160:]))
    return "%d/%d real-file checks" % (result["passed"], result["total"])


def per_item_checks():
    import design_plan as D
    from project_source import ROLES
    assets = D.load_assets()
    native_types = set(assets["control_map"])
    hexes = D.factory_hexes(assets["platform_tokens"])
    for folder in ("assets/design", "references/design"):
        for path in sorted((SKILL / folder).rglob("*")):
            if path.is_file():
                check("design " + path.name, lambda p=path: one_design_file(p))
    for doc, link in markdown_link_rows():
        check("link %s -> %s" % (doc.name, link[:48]),
              lambda d=doc, l=link: one_markdown_link(d, l))
    import verify_style_hpk as H
    for row in H.run()["items"]:
        if row["status"] != "info":
            check("hpk " + row["item"], lambda r=row: one_hpk_item(r))
    import verify_style_manual as M
    for row in M.run()["items"]:
        check("manual-style " + row["item"], lambda r=row: one_hpk_item(r))
    import verify_pfd_routing as R
    for row in R.run()["items"]:
        check("pfd-route " + row["item"], lambda r=row: one_hpk_item(r))
    for theme in assets["tokens"]["themes"]:
        check("theme " + theme["id"],
              lambda t=theme: D.validate_theme(t, assets["tokens"], hexes)
              or "15 slots / recolor / contrast OK")
    for layout in assets["layouts"]["layouts"]:
        check("layout " + layout["id"],
              lambda l=layout: D.validate_layout(l) or "4 regions / slots OK")
    for recipe in assets["recipes"]["recipes"]:
        check("recipe " + recipe["id"],
              lambda r=recipe: D.validate_recipe(r, ROLES, native_types)
              or "%d modules" % len(r["modules"]))
    for master in assets["masters"]["masters"]:
        check("master " + master["id"], lambda m=master: one_equipment_master(m))
    for name in sorted(assets["semantics"]["types"]):
        check("semantics " + name,
              lambda n=name: one_semantic_type(n, assets["semantics"]))
    for name in DESIGN_BAD_CASES:
        check("reject " + name, lambda n=name: one_design_bad_case(n))
    for path in sorted((SKILL / "assets" / "captures").glob("*.bin")):
        check("capture " + path.name[:30], lambda p=path: one_capture(p))
    index = jload("assets/templates/template-index.json")
    for row in index["templates"]:
        check("template " + row["seq"] + " " + row["sha256"][:8],
              lambda r=row: one_template(r))
    control_map = jload("assets/platform/control-map.json")
    for name in sorted(control_map):
        check("type " + name, lambda n=name: one_control_type(n))
    modules = (sorted((SKILL / "scripts").glob("*.py"))
               + sorted((SKILL / "assets" / "editor-kit").glob("*.py")))
    for path in modules:
        check("module " + path.name, lambda p=path: one_module(p))
    for rel in ("assets/platform/profile.json", "assets/editor-kit/index.html",
                "assets/editor-kit/server.py", "scripts/build_project.py",
                "scripts/control_factory.py", "scripts/project_source.py",
                "scripts/picture_autoplace.py", "references/picture-library.md",
                "references/picture-autoplace.md",
                "assets/platform/picture-library/semantic-index.json",
                "SKILL.md", "references/validation-status.md"):
        check("marker " + rel.split("/")[-1], lambda r=rel: one_marker(r))
    sem = jload("assets/platform/picture-library/semantic-index.json")
    for level in sorted(sem["levels"]):
        check("semantic-level " + level, lambda l=level: one_semantic_level(l))
    for cat in sorted(sem["categories"]):
        check("semantic-category " + cat, lambda c=cat: one_semantic_category(c))
    for i, group in enumerate(sem["symbol_groups"]):
        check("semantic-symbol-group %02d" % i,
              lambda g=group: one_semantic_symbol_group(g))
    for row in SEMANTIC_VERIFY_CHECKS:
        check("semantic-item " + row["id"], lambda r=row: one_semantic_item(r))
    for name in SEMANTIC_BAD_CASES:
        check("semantic-reject " + name, lambda n=name: one_semantic_bad_case(n))
    picture = jload("assets/platform/picture-library/cross-reference.json")
    for name in PICTURE_LIBRARY_FILES:
        check("picture-index " + name, lambda n=name: one_picture_index_file(n))
    for group in jload("assets/platform/picture-library/vector-symbols.json")["groups"]:
        check("picture-vector " + group["file"],
              lambda n=group["file"]: one_picture_vector_group(n))
    for lib in jload("assets/platform/picture-library/library-tree.json")["libraries"]:
        check("picture-graphcache " + lib["guid"][:8],
              lambda g=lib["guid"]: one_picture_graphcache(g))
    for win in jload("assets/platform/picture-library/system-windows.json")["items"]:
        check("picture-window " + win["file"],
              lambda n=win["file"]: one_picture_window(n))
    for row in picture["top_dimensions"][:10]:
        check("picture-dimension %dx%d" % (row["w"], row["h"]),
              lambda r=row: one_picture_dimension(r))
    for row in picture["top_colors"][:10]:
        check("picture-color " + row["color"], lambda r=row: one_picture_color(r))
    for name in PICTURE_BAD_CASES:
        check("picture-reject " + name, lambda n=name: one_picture_bad_case(n))


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--with-import", action="store_true")
    p.add_argument("--with-clipboard", action="store_true")
    p.add_argument("--summary-only", action="store_true",
                   help="skip the per-capture/per-type/per-template expansion")
    a = p.parse_args()

    check("required file set", require_files)
    check("donor skill baseline current", donor_integrity)
    check("platform purity", purity)
    check("scripts compile", scripts_compile)
    check("relative links", relative_links)
    check("codec constants", codec_layout)
    check("37 real captures", codec_captures)
    check("template/evidence index", template_index)
    check("platform data", platform_data)
    check("template coverage", template_coverage)
    check("example project coverage", example_project)
    check("compose + encode", compose_payloads)
    check("substitution logging", adaptation_changes)
    check("device parts survive controls-only", device_parts)
    check("framed value boxes carry a border", framed_fields)
    check("acceptance markers", acceptance_markers)
    check("clipboard whitelist", clipboard_whitelist)
    check("static assets", static_assets)
    check("design assets schema + counts", design_assets)
    check("design token + layout invariants", design_invariants)
    check("design review logic", design_review_logic)
    check("symbol layer map", symbol_layer_map)
    check("text ink fit gate", text_fit_gate)
    check("design assets are rewritten, not copied", design_not_bytecopy)
    check("ui-u3 full-coverage visual audit", u3_visual_audit)
    check("ui-u3 symbols + overview coords", u3_symbols_verified)
    check("hmi-process-kit study library recomputed", hpk_study_library)
    check("hmi-process-kit coverage / gap scan", hpk_gap_scan)
    check("hmi-process-kit design advisor recomputed", hpk_advisor)
    check("HPK guidance integrated into design review", hpk_guidance_in_review)
    check("authored markdown relative links", markdown_links)
    check("clear-blue manual style recomputed", manual_style_library)
    check("pfd routing contract recomputed", pfd_routing_rules)
    check("wireframe / draft baseline recomputed", wireframe_baseline)
    check("follow options + cursor9 clone recomputed", follow_baseline)
    check("picture library indexes", picture_library_index)
    check("picture library recomputed", picture_library_verify)
    check("picture semantic index", picture_semantic_index)
    check("picture semantic recomputed", picture_semantic_verify)
    check("picture autoplace logic", picture_autoplace_logic)
    check("system symbol library assets", system_symbol_library_assets)
    check("system symbol library recomputed", system_symbol_library_verify)
    if not a.summary_only:
        per_item_checks()
    if a.with_import:
        check("end-to-end build/server", end_to_end)
    if a.with_clipboard:
        check("real clipboard publish", clipboard_write)

    passed = sum(1 for ok, _, _ in RESULTS if ok)
    for ok, name, detail in RESULTS:
        print("[%s] %-30s %s" % ("PASS" if ok else "FAIL", name, detail))
    print("-" * 78)
    print("%s  %d/%d checks" % ("ALL_PASS" if passed == len(RESULTS) else "FAILED",
                                passed, len(RESULTS)))
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
