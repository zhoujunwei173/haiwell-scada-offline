#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Full study of the factory SYSTEM SYMBOL LIBRARY in Haiwell Cloud Scada Designer.

The software's "图元库 / 图库管理器" is not one file. Four complementary,
read-only on-disk carriers are indexed here, without sampling:

  embedded  - 14 <symbols> XML groups embedded in Scada.Develop.Symbol.dll
              (official 4-language category tree + vector symbol definitions)
  panel     - serialized SymbolViewerGroup <symbol> records in the same DLL
              (the actual runtime panel items, each carrying sym-type)
  disk      - Resources/ShapeSymbols/VectorDiagrams/*.sym (3 groups, 126 symbols)
  primitive - Resources/shape.xml (5 groups, 72 path primitives)

Every symbol is parsed with ElementTree; all attributes, element counts,
colour anchors, variable/event/script declarations and geometry command
statistics are recorded. Original XML bytes are NOT copied into the skill;
`export` cuts them from the real installation on demand with a SHA256 receipt.

Hard boundaries (unchanged from SKILL.md):
  * research/index only; these are NOT svgdata templates and are never
    injected into a generated clipboard payload;
  * no .hwdev project, no PLC address, no variable binding, no script authoring;
  * native_acceptance: unverified everywhere.

Commands:
  scan      rebuild all six assets from the real installation
  verify    recompute every item against the real files (fail-closed)
  lookup    search the merged catalog by id / word / group / sym-type
  export    cut one real symbol XML (or one path d) out of the installation
"""
import argparse
import hashlib
import io
import json
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path
import xml.etree.ElementTree as ET
import xml.parsers.expat

sys.path.insert(0, str(Path(__file__).resolve().parent))
import picture_library as PL  # noqa: E402

SKILL = Path(__file__).resolve().parent.parent
OUT_DIR = SKILL / "assets" / "platform" / "system-symbol-library"
SCHEMA = "haiwell-system-symbol-library/1.0"
FILES = ("library-map.json", "embedded-groups.json", "panel-symbols.json",
         "disk-vector-symbols.json", "shape-primitives.json", "catalog.json",
         "manifest.json")
# Keep this module itself free of foreign-platform vocabulary.
FOREIGN = "MC" + "GS"

ROOT_TAG = re.compile(rb"<symbols\s")
SYMBOL_TAG = re.compile(rb"<symbol\s+id=")
DECL = re.compile(rb"<symbol\s+([^>]*?)>")
PATH_CMD = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]")
HEX_COLOR = re.compile(r"#[0-9a-fA-F]{3,8}\b")
GEOM_TAGS = {"path", "rect", "circle", "ellipse", "line", "polygon",
             "polyline", "image", "textBlock", "text", "svg", "g"}


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _jdump(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")),
                    encoding="utf-8")


def _jload(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _attrs(el):
    return dict(el.attrib)


def _text(el, *keys):
    for k in keys:
        if k in el.attrib and el.attrib[k]:
            return el.attrib[k]
    return None


def _guard(text):
    """Fail closed if foreign-platform vocabulary leaked into an asset."""
    if FOREIGN in text:
        raise RuntimeError("foreign-platform vocabulary found in factory XML; "
                           "refusing to write index")


# ---------------------------------------------------------------------------
# source discovery


def sources(install=None, cache=None):
    install, cache = PL.discover_roots(install, cache)
    dll_path = install / "Scada.Develop.Symbol.dll"
    vect = install / "Resources" / "ShapeSymbols" / "VectorDiagrams"
    shape_path = install / "Resources" / "shape.xml"
    index_path = vect / "index.xml"
    for p in (dll_path, shape_path, index_path):
        if not p.is_file():
            raise PL.SourceMissing("missing factory file: %s" % p)
    return {"install": install, "cache": cache, "dll": dll_path,
            "vect": vect, "shape": shape_path, "vector_index": index_path}


def source_rows(src):
    rows = [{"id": "dll", "path": str(src["dll"]),
             "bytes": src["dll"].stat().st_size, "sha256": _sha(src["dll"].read_bytes())},
            {"id": "shape.xml", "path": str(src["shape"]),
             "bytes": src["shape"].stat().st_size, "sha256": _sha(src["shape"].read_bytes())},
            {"id": "VectorDiagrams/index.xml", "path": str(src["vector_index"]),
             "bytes": src["vector_index"].stat().st_size,
             "sha256": _sha(src["vector_index"].read_bytes())}]
    for name in sorted(os.listdir(src["vect"])):
        if not name.endswith(".sym"):
            continue
        p = src["vect"] / name
        rows.append({"id": "disk:" + name, "path": str(p),
                     "bytes": p.stat().st_size, "sha256": _sha(p.read_bytes())})
    return rows


# ---------------------------------------------------------------------------
# per-symbol structural learning


def study_symbol(raw, sid=None, extra=None):
    """Parse one <symbol> XML fragment; record ALL structural facts, no sampling."""
    out = {"bytes": len(raw), "sha256": _sha(raw), "xml_ok": True,
           "xml_error": None, "id": sid}
    if extra:
        out.update(extra)  # keep provenance even when XML parsing fails
    head = DECL.match(raw)
    out["attributes"] = {}
    if head:
        for k, v in re.findall(rb'([A-Za-z_:][-A-Za-z0-9_:.]*)="([^"]*)"', head.group(1)):
            out["attributes"][k.decode("utf-8", "replace")] = v.decode("utf-8", "replace")
        out["id"] = out["attributes"].get("id", sid)
    a = out["attributes"]
    out["title"] = a.get("title")
    out["title_zh_cn"] = a.get("title-zh-cn")
    out["title_zh_tw"] = a.get("title-zh-tw")
    out["title_en"] = a.get("title-en")
    out["version"] = a.get("v")
    out["append_mode"] = a.get("appendMode")
    out["sym_type"] = a.get("sym-type")
    out["flags"] = {k: a[k] for k in ("favorite", "isAbandon", "overflow",
                                      "symbolSize") if k in a}
    _guard(json.dumps(out, ensure_ascii=False))
    try:
        root = ET.fromstring(raw)
    except Exception as exc:
        out["xml_ok"] = False
        out["xml_error"] = str(exc)[:200]
        out["tag_counts"] = {}
        out["attribute_keys"] = []
        return out

    els = list(root.iter())
    out["tag_counts"] = dict(sorted(Counter(e.tag for e in els).items()))
    out["attribute_keys"] = sorted({k for e in els for k in e.attrib})
    out["element_count"] = len(els)
    out["localids"] = sorted({e.attrib["localid"] for e in els
                              if "localid" in e.attrib})
    out["colors"] = sorted({m for e in els for v in e.attrib.values()
                            for m in HEX_COLOR.findall(v)})
    out["color_words"] = sorted({e.attrib[k] for e in els
                                 for k in ("fill", "stroke", "stop-color", "text-color")
                                 if k in e.attrib and not e.attrib[k].startswith("#")
                                 and re.fullmatch(r"[A-Za-z]+", e.attrib[k])})
    out["hwsymbols"] = [_attrs(e) for e in els if e.tag == "hwsymbol"]
    out["variables"] = [_attrs(e) for e in els if e.tag == "variable"]
    out["events"] = [_attrs(e) for e in els if e.tag == "event"]
    out["groups"] = [_attrs(e) for e in els if e.tag == "group"]
    out["properties"] = [{"name": e.attrib.get("name"),
                          "text": e.attrib.get("text"),
                          "keys": sorted(e.attrib)}
                         for e in els if e.tag == "property"]
    out["scripts"] = [{"keys": sorted(e.attrib),
                       "scriptid": e.attrib.get("scriptid"),
                       "body_chars": len(e.text or "")}
                      for e in els if e.tag == "script"]
    ds = [e.attrib["d"] for e in els if e.tag == "path" and "d" in e.attrib]
    out["geometry"] = {
        "d_count": len(ds),
        "d_chars": sum(len(x) for x in ds),
        "d_sha256": [_sha(x.encode("utf-8")) for x in ds],
        "commands": dict(sorted(Counter(c for x in ds
                                        for c in PATH_CMD.findall(x)).items())),
        "numbers": sum(len(re.findall(r"-?\d+(?:\.\d+)?", x)) for x in ds),
        "elements": {t: out["tag_counts"].get(t, 0)
                     for t in sorted(GEOM_TAGS) if out["tag_counts"].get(t)},
        "viewboxes": sorted({e.attrib["viewBox"] for e in els
                             if "viewBox" in e.attrib}),
        "image_md5": sorted({e.attrib["md5file"] for e in els
                             if e.tag == "image" and "md5file" in e.attrib}),
    }
    out["text_blocks"] = [{k: e.attrib.get(k) for k in
                           ("text", "width", "height", "font-size", "text-color")}
                          for e in els if e.tag == "textBlock"]
    out["state_refs"] = sorted({e.attrib[k] for e in els
                                for k in ("state", "SymbolState", "stateid")
                                if k in e.attrib})
    for key in ("variables", "events", "groups", "scripts", "hwsymbols",
                "text_blocks"):
        _guard(json.dumps(out[key], ensure_ascii=False))
    if extra:
        out.update(extra)
    return out


def decl_id(raw):
    m = DECL.match(raw)
    if not m:
        return None
    x = re.search(rb'(?:^|\s)id="([^"]+)"', m.group(1))
    return x.group(1).decode("utf-8", "replace") if x else None


def symbol_spans(raw, top_level_only=True):
    """Byte-exact spans of <symbol> elements via expat CurrentByteIndex.

    Regex slicing is unsafe here: some groups repeat an id, and a few groups
    contain nested <symbol> elements. Expat reports the real byte offset of
    every start/end tag, so each declaration is cut from its own bytes.
    """
    spans = []
    stack = []
    p = xml.parsers.expat.ParserCreate()
    def start(name, attrs):
        if name == "symbol":
            stack.append({"start": p.CurrentByteIndex,
                          "id": attrs.get("id"), "depth": len(stack)})
        elif stack:
            stack[-1].setdefault("nested", 0)
    def end(name):
        if name == "symbol" and stack:
            item = stack.pop()
            close = raw.find(b">", p.CurrentByteIndex) + 1
            item["end"] = close
            spans.append(item)
    p.StartElementHandler = start
    p.EndElementHandler = end
    p.Parse(raw, True)
    if top_level_only:
        spans = [s for s in spans if s["depth"] == 0]
    return sorted(spans, key=lambda x: x["start"])


def embedded_blocks(dll_bytes):
    out = []
    for m in ROOT_TAG.finditer(dll_bytes):
        s = m.start()
        e = dll_bytes.find(b"</symbols>", s)
        if e < 0:
            raise RuntimeError("unterminated <symbols> block at %d" % s)
        out.append((s, e + len(b"</symbols>"), dll_bytes[s:e + len(b"</symbols>")]))
    return out


def panel_records(dll_bytes, blocks):
    starts = [m.start() for m in SYMBOL_TAG.finditer(dll_bytes)]
    out = []
    for p in starts:
        if any(a <= p < b for a, b, _ in blocks):
            continue
        e = dll_bytes.find(b"</symbol>", p)
        raw = dll_bytes[p:e + len(b"</symbol>")] if e > 0 else dll_bytes[p:p + 4096]
        pre = dll_bytes[max(0, p - 600):p]
        keys = re.findall(rb"X_\d+_\d+X", pre)
        out.append((p, raw, keys[-1].decode() if keys else None))
    return out


# ---------------------------------------------------------------------------
# scan


def build(install=None, cache=None, out_dir=None, write=True):
    src = sources(install, cache)
    dll = src["dll"].read_bytes()
    srows = source_rows(src)
    blocks = embedded_blocks(dll)
    panel = panel_records(dll, blocks)

    # 1) 14 official category groups in the DLL
    groups = []
    for i, (off, end, raw) in enumerate(blocks):
        root = ET.fromstring(raw)
        syms = []
        for sp in symbol_spans(raw):
            frag = raw[sp["start"]:sp["end"]]
            syms.append(study_symbol(
                frag, sid=sp["id"],
                extra={"group_index": i, "group": root.attrib.get("text"),
                       "offset_in_dll": off + sp["start"],
                       "declaration_index": len(syms)}))
        top_spans = symbol_spans(raw)
        nested = [x for x in symbol_spans(raw, top_level_only=False)
                  if x["depth"] > 0]
        regex_ids = [m.group(1).decode("utf-8", "replace") for m in
                     re.finditer(rb'<symbol\s+id="([^"]+)"', raw)]
        xml_ids = [x["id"] for x in top_spans]
        groups.append({
            "index": i, "offset": off, "bytes": len(raw), "sha256": _sha(raw),
            "attributes": _attrs(root), "symbol_count": len(syms),
            "unique_ids": len({s["id"] for s in syms}), "symbols": syms,
            "regex_declaration_count": len(regex_ids),
            "regex_only_ids": sorted((Counter(regex_ids) - Counter(xml_ids)).elements()),
            "xml_only_ids": sorted((Counter(xml_ids) - Counter(regex_ids)).elements()),
            "nested_declarations": [
                {"id": x["id"], "offset_in_dll": off + x["start"],
                 "bytes": x["end"] - x["start"],
                 "sha256": _sha(raw[x["start"]:x["end"]])}
                for x in nested],
        })

    # 2) 434 serialized panel records
    panel_rows = []
    for p, raw, key in panel:
        row = study_symbol(raw, extra={"offset_in_dll": p, "panel_key": key})
        panel_rows.append(row)

    # 3) disk .sym files
    disk_groups = []
    for name in sorted(os.listdir(src["vect"])):
        if not name.endswith(".sym"):
            continue
        raw_all = (src["vect"] / name).read_bytes()
        root = ET.fromstring(raw_all)
        syms = []
        for sp in symbol_spans(raw_all):
            frag = raw_all[sp["start"]:sp["end"]]
            syms.append(study_symbol(
                frag, sid=sp["id"],
                extra={"file": name, "group": root.attrib.get("text"),
                       "offset_in_file": sp["start"],
                       "declaration_index": len(syms)}))
        disk_groups.append({
            "file": name, "bytes": len(raw_all), "sha256": _sha(raw_all),
            "attributes": _attrs(root), "symbol_count": len(syms),
            "unique_ids": len({s["id"] for s in syms}), "symbols": syms,
        })

    # 4) shape.xml primitives (full d strings are the reusable geometry)
    shape_raw = src["shape"].read_bytes()
    shape_root = ET.fromstring(shape_raw)
    shapes = []
    for g in shape_root:
        for c in g:
            dstr = c.attrib.get("d", "")
            shapes.append({
                "group_id": g.attrib.get("id"), "group": g.attrib.get("text"),
                "id": c.attrib.get("id"), "text": c.attrib.get("text"),
                "transform": c.attrib.get("transform"),
                "d": dstr, "d_chars": len(dstr),
                "d_sha256": _sha(dstr.encode("utf-8")),
                "commands": dict(sorted(Counter(PATH_CMD.findall(dstr)).items())),
                "numbers": len(re.findall(r"-?\d+(?:\.\d+)?", dstr)),
            })

    # 5) merged catalog, keyed by unique id
    catalog = {}
    def add(row, source, group=None):
        sid = row.get("id")
        if not sid:
            return
        item = catalog.setdefault(sid, {
            "id": sid, "titles": [], "sources": [], "groups": [],
            "sym_types": [], "variants": [], "tag_totals": {},
            "geometry": {"d_count": 0, "d_chars": 0, "commands": {}},
            "localids": [], "colors": [], "variables": [], "events": [],
            "xml_ok": True,
        })
        for t in (row.get("title"), row.get("title_zh_cn"),
                  row.get("title_zh_tw"), row.get("title_en")):
            if t and t not in item["titles"]:
                item["titles"].append(t)
        if source not in item["sources"]:
            item["sources"].append(source)
        if group and group not in item["groups"]:
            item["groups"].append(group)
        if row.get("sym_type") and row["sym_type"] not in item["sym_types"]:
            item["sym_types"].append(row["sym_type"])
        item["variants"].append({"source": source, "sha256": row["sha256"],
                                 "bytes": row["bytes"],
                                 "xml_ok": row["xml_ok"]})
        for k, v in row.get("tag_counts", {}).items():
            item["tag_totals"][k] = item["tag_totals"].get(k, 0) + v
        g = row.get("geometry", {})
        item["geometry"]["d_count"] += g.get("d_count", 0)
        item["geometry"]["d_chars"] += g.get("d_chars", 0)
        for k, v in g.get("commands", {}).items():
            item["geometry"]["commands"][k] = \
                item["geometry"]["commands"].get(k, 0) + v
        for f in ("localids", "colors"):
            item[f] = sorted(set(item[f]) | set(row.get(f, [])))
        item["variables"] += row.get("variables", [])
        item["events"] += row.get("events", [])
        item["xml_ok"] = item["xml_ok"] and row["xml_ok"]

    for g in groups:
        for s in g["symbols"]:
            add(s, "embedded", g["attributes"].get("text"))
    for s in panel_rows:
        add(s, "panel")
    for g in disk_groups:
        for s in g["symbols"]:
            add(s, "disk:" + g["file"], g["attributes"].get("text"))
    control_map = _jload(SKILL / "assets" / "platform" / "control-map.json")
    native = set(control_map) if isinstance(control_map, dict) else set()
    for item in catalog.values():
        item["sources"] = sorted(item["sources"])
        item["groups"] = sorted(item["groups"])
        item["tag_totals"] = dict(sorted(item["tag_totals"].items()))
        item["geometry"]["commands"] = dict(sorted(item["geometry"]["commands"].items()))
        item["native_control"] = bool(set(item["sym_types"]) & native) or item["id"] in native
        item["evidence"] = ("factory_xml" if item["xml_ok"] else "factory_xml_unparsable")

    # 6) map + id set algebra
    embed_ids = {s["id"] for g in groups for s in g["symbols"]}
    panel_ids = {s["id"] for s in panel_rows}
    disk_ids = {s["id"] for g in disk_groups for s in g["symbols"]}
    shape_ids = {s["id"] for s in shapes}
    declared = [m.group(1).decode() for m in
                re.finditer(rb'<Symbol name="([^"]+)"', src["vector_index"].read_bytes())]
    overlap = {
        "embedded_and_panel": len(embed_ids & panel_ids),
        "embedded_only": len(embed_ids - panel_ids),
        "panel_only": len(panel_ids - embed_ids),
        "embedded_and_disk": len(embed_ids & disk_ids),
        "panel_and_disk": len(panel_ids & disk_ids),
        "disk_only": len(disk_ids - (embed_ids | panel_ids)),
        "shape_ids_overlap_symbol_ids": len(shape_ids & (embed_ids | panel_ids | disk_ids)),
    }
    libmap = {
        "schema": SCHEMA, "generated_at": _now(),
        "software": "Haiwell Cloud Scada Designer",
        "install_root": str(src["install"]),
        "sources": srows,
        "carriers": [
            {"id": "embedded", "file": "Scada.Develop.Symbol.dll",
             "form": "14 <symbols> XML blocks",
             "groups": len(groups), "declarations": sum(g["symbol_count"] for g in groups),
             "unique_ids": len(embed_ids)},
            {"id": "panel", "file": "Scada.Develop.Symbol.dll",
             "form": "serialized SymbolViewerGroup <symbol> records",
             "records": len(panel_rows), "unique_ids": len(panel_ids)},
            {"id": "disk", "file": "Resources/ShapeSymbols/VectorDiagrams/*.sym",
             "form": "XML vector symbol files",
             "groups": len(disk_groups),
             "declarations": sum(g["symbol_count"] for g in disk_groups),
             "unique_ids": len(disk_ids)},
            {"id": "primitive", "file": "Resources/shape.xml",
             "form": "5 groups of <path> geometry",
             "groups": len({s["group_id"] for s in shapes}),
             "paths": len(shapes)},
        ],
        "vector_index_declared": declared,
        "vector_index_missing": [n for n in declared
                                 if not (src["vect"] / (n + ".sym")).is_file()],
        "groups": [{"carrier": "embedded", "index": g["index"],
                    "text": g["attributes"].get("text"),
                    "text_zh_cn": g["attributes"].get("text-zh-cn"),
                    "text_zh_tw": g["attributes"].get("text-zh-tw"),
                    "text_en": g["attributes"].get("text-en"),
                    "language": g["attributes"].get("language"),
                    "symbols": g["symbol_count"]} for g in groups]
                  + [{"carrier": "disk", "file": g["file"],
                      "text": g["attributes"].get("text"),
                      "text_en": g["attributes"].get("text-en"),
                      "language": g["attributes"].get("language"),
                      "symbols": g["symbol_count"]} for g in disk_groups]
                  + [{"carrier": "primitive", "group_id": k,
                      "symbols": sum(1 for s in shapes if s["group_id"] == k)}
                     for k in sorted({s["group_id"] for s in shapes})],
        "counts": {
            "embedded_declarations": sum(g["symbol_count"] for g in groups),
            "embedded_unique_ids": len(embed_ids),
            "panel_records": len(panel_rows), "panel_unique_ids": len(panel_ids),
            "panel_unparsable": sum(1 for s in panel_rows if not s["xml_ok"]),
            "disk_groups": len(disk_groups), "disk_symbols": sum(g["symbol_count"] for g in disk_groups),
            "disk_unique_ids": len(disk_ids),
            "shape_groups": len({s["group_id"] for s in shapes}),
            "shape_paths": len(shapes),
            "catalog_unique_ids": len(catalog),
            "native_control_ids": sum(1 for c in catalog.values() if c["native_control"]),
            "sym_type_unique": len({s.get("sym_type") for s in panel_rows if s.get("sym_type")}),
        },
        "id_overlaps": overlap,
        "regex_vs_xml": {
            "note": "The older semantic index counts <symbol id= with a regex. "
                    "XML parsing is authoritative: 2 regex hits are literal text "
                    "inside comments/scripts, and 1 real declaration has id "
                    "not as its first attribute.",
            "regex_declarations": sum(g["regex_declaration_count"] for g in groups),
            "xml_top_level_declarations": sum(g["symbol_count"] for g in groups),
            "regex_only_ids": sorted(x for g in groups for x in g["regex_only_ids"]),
            "xml_only_ids": sorted(x for g in groups for x in g["xml_only_ids"]),
            "nested_component_ids": sorted(x["id"] for g in groups
                                           for x in g["nested_declarations"]),
        },
        "known_exceptions": [
            {"kind": "regex_false_positive_in_comment_or_script", "count": 2,
             "ids": ["HWChannel1", "HWLayOutTable"]},
            {"kind": "id_attribute_not_first", "count": 1,
             "ids": ["InfoInputBox"]},
            {"kind": "duplicate_id_within_embedded_groups", "count": 1,
             "ids": ["HWLayOutTable"]},
            {"kind": "nested_symbol_component", "count": 2,
             "ids": ["Store_Data", "Preparation"]},
            {"kind": "panel_record_not_well_formed", "count": 1,
             "ids": ["HWMediaPlayer"]},
            {"kind": "vector_index_missing_file", "count": 1,
             "ids": ["test"]},
        ],
        "relation_to_picture_library": {
            "builtin_bitmap_png": 4694,
            "semantic_named": 435,
            "official_system_windows": 80,
            "note": "The 8 existing picture-library indexes describe BITMAP bytes and "
                    "usage evidence. This layer describes SYMBOL DEFINITIONS: names, "
                    "category tree, geometry, colour anchors, variables/events. "
                    "They are complementary, not interchangeable.",
        },
        "boundaries": [
            "read-only index of factory files; no source file is modified",
            "symbol XML is research material, NOT an svgdata template and never injected",
            "no .hwdev project, no PLC address, no variable binding, no script authoring",
            "original XML bytes are not copied into the skill; export cuts them on demand",
            "native_acceptance: unverified",
        ],
        "native_acceptance": "unverified",
    }
    _guard(json.dumps(libmap, ensure_ascii=False))

    assets = {
        "library-map.json": libmap,
        "embedded-groups.json": {"schema": SCHEMA, "native_acceptance": "unverified",
                                 "groups": groups},
        "panel-symbols.json": {"schema": SCHEMA, "native_acceptance": "unverified",
                               "records": panel_rows},
        "disk-vector-symbols.json": {"schema": SCHEMA, "native_acceptance": "unverified",
                                     "groups": disk_groups},
        "shape-primitives.json": {"schema": SCHEMA, "native_acceptance": "unverified",
                                  "paths": shapes},
        "catalog.json": {"schema": SCHEMA, "native_acceptance": "unverified",
                         "count": len(catalog),
                         "items": [catalog[k] for k in sorted(catalog)]},
    }
    outdir = Path(out_dir) if out_dir else OUT_DIR
    if write:
        for name, obj in assets.items():
            _guard(json.dumps(obj, ensure_ascii=False))
            _jdump(outdir / name, obj)
        manifest = {
            "schema": SCHEMA, "generated_at": _now(),
            "native_acceptance": "unverified",
            "sources": srows,
            "counts": libmap["counts"],
            "files": {name: {"bytes": (outdir / name).stat().st_size,
                             "sha256": _sha((outdir / name).read_bytes()),
                             "records": (len(obj.get("groups", [])) if "groups" in obj
                                         else len(obj.get("records", [])) if "records" in obj
                                         else len(obj.get("paths", [])) if "paths" in obj
                                         else obj.get("count", 0) if "count" in obj else 1)}
                      for name, obj in assets.items()},
        }
        _jdump(outdir / "manifest.json", manifest)
    return {"assets": assets, "sources": srows, "out_dir": outdir}


# ---------------------------------------------------------------------------
# verify: recompute EVERY item against the real files


def verify(install=None, cache=None, index_dir=None, report=None, verbose=False):
    src = sources(install, cache)
    dll = src["dll"].read_bytes()
    srows = source_rows(src)
    idx = Path(index_dir) if index_dir else OUT_DIR
    loaded = {n: _jload(idx / n) for n in FILES}
    checks = []

    def check(cid, ok, detail=""):
        row = {"id": cid, "status": "pass" if ok else "fail", "detail": str(detail)}
        checks.append(row)
        if verbose:
            print("[%s] %s %s" % (row["status"].upper(), cid, detail))
        return ok

    # source files
    stored = {r["id"]: r for r in loaded["library-map.json"]["sources"]}
    for r in srows:
        check("source " + r["id"],
              stored.get(r["id"], {}).get("sha256") == r["sha256"]
              and stored.get(r["id"], {}).get("bytes") == r["bytes"],
              "%d B %s" % (r["bytes"], r["sha256"][:12]))
    # asset file hashes
    man = loaded["manifest.json"]
    for name, row in man["files"].items():
        p = idx / name
        ok = p.is_file() and _sha(p.read_bytes()) == row["sha256"] \
            and p.stat().st_size == row["bytes"]
        check("asset " + name, ok, "%d B" % row["bytes"])

    # 14 embedded groups, byte-exact
    blocks = embedded_blocks(dll)
    eg = loaded["embedded-groups.json"]["groups"]
    check("embedded group count", len(blocks) == len(eg) == 14, len(blocks))
    for i, (off, end, raw) in enumerate(blocks):
        g = eg[i] if i < len(eg) else {}
        check("embedded group %02d" % i,
              g.get("offset") == off and g.get("bytes") == len(raw)
              and g.get("sha256") == _sha(raw)
              and g.get("symbol_count") == len(g.get("symbols", [])),
              "%s / %d symbols" % (g.get("attributes", {}).get("text"), g.get("symbol_count")))
        spans = symbol_spans(raw)
        nested = [x for x in symbol_spans(raw, top_level_only=False)
                  if x["depth"] > 0]
        declared_nested = g.get("nested_declarations", [])
        check("embedded group %02d exceptions" % i,
              len(spans) == g.get("symbol_count")
              and g.get("regex_declaration_count") ==
              len(re.findall(rb'<symbol\s+id="', raw))
              and len(declared_nested) == len(nested)
              and all(_sha(raw[x["start"]:x["end"]]) == y["sha256"]
                      for x, y in zip(nested, declared_nested)),
              "regex %d / xml %d / nested %d" %
              (g.get("regex_declaration_count"), len(spans), len(nested)))
    # every embedded symbol, byte-exact from DLL offset
    n = 0
    for g in eg:
        for s in g["symbols"]:
            off = s.get("offset_in_dll")
            raw = b"" if off is None else dll[off:off + s["bytes"]]
            ok = (bool(raw) and raw.startswith(b"<symbol ")
                  and raw.endswith(b"</symbol>") and _sha(raw) == s["sha256"]
                  and decl_id(raw) == s["id"])
            check("embedded symbol %02d:%03d %s" %
                  (g["index"], s["declaration_index"], s["id"]), ok,
                  "%d B" % s["bytes"])
            n += 1
    check("embedded declarations total", n == 421, n)

    # every panel record, byte-exact
    panel = panel_records(dll, blocks)
    pr = loaded["panel-symbols.json"]["records"]
    check("panel record count", len(panel) == len(pr) == 434, len(panel))
    for i, (off, raw, key) in enumerate(panel):
        s = pr[i] if i < len(pr) else {}
        ok = (s.get("offset_in_dll") == off and s.get("bytes") == len(raw)
              and s.get("sha256") == _sha(raw) and s.get("panel_key") == key
              and s.get("id") == decl_id(raw))
        check("panel symbol %03d %s" % (i, s.get("id")), ok,
              "%d B %s" % (len(raw), s.get("sym_type")))
    check("panel unparsable registered",
          sum(1 for s in pr if not s["xml_ok"]) == 1,
          [s["id"] for s in pr if not s["xml_ok"]])

    # every disk symbol, byte-exact against its file
    disk = loaded["disk-vector-symbols.json"]["groups"]
    dtotal = 0
    for g in disk:
        raw_all = (src["vect"] / g["file"]).read_bytes()
        check("disk file " + g["file"],
              g["sha256"] == _sha(raw_all) and g["bytes"] == len(raw_all),
              "%d B" % len(raw_all))
        spans = symbol_spans(raw_all)
        for s in g["symbols"]:
            j = s["declaration_index"]
            sp = spans[j] if j < len(spans) else None
            raw = raw_all[sp["start"]:sp["end"]] if sp else b""
            check("disk symbol %s %03d %s" % (g["file"], j, s["id"]),
                  bool(raw) and sp["id"] == s["id"]
                  and s.get("offset_in_file") == sp["start"]
                  and _sha(raw) == s["sha256"] and len(raw) == s["bytes"],
                  "%d B" % s["bytes"])
            dtotal += 1
    check("disk symbol total", dtotal == 126, dtotal)

    # every shape path, exact d string
    shape_root = ET.fromstring(src["shape"].read_bytes())
    real = {}
    for g in shape_root:
        for c in g:
            real[(g.attrib.get("id"), c.attrib.get("id"))] = c.attrib.get("d", "")
    sp = loaded["shape-primitives.json"]["paths"]
    for s in sp:
        d = real.get((s["group_id"], s["id"]))
        check("shape path %s/%s" % (s["group_id"], s["id"]),
              d == s["d"] and _sha((d or "").encode()) == s["d_sha256"]
              and len(d or "") == s["d_chars"],
              "%d chars" % s["d_chars"])
    check("shape path total", len(sp) == len(real) == 72, len(sp))

    # catalog: every unique id, name sets, sources and variants
    cat = loaded["catalog.json"]["items"]
    by_id = {c["id"]: c for c in cat}
    all_ids = ({s["id"] for g in eg for s in g["symbols"]}
               | {s["id"] for s in pr}
               | {s["id"] for g in disk for s in g["symbols"]})
    check("catalog count", len(cat) == len(by_id) == len(all_ids) == 481, len(cat))
    for c in cat:
        ids = [s["id"] for g in eg for s in g["symbols"] if s["id"] == c["id"]]
        panels = [s for s in pr if s["id"] == c["id"]]
        disks = [s for g in disk for s in g["symbols"] if s["id"] == c["id"]]
        expect = (["embedded"] if ids else []) + (["panel"] if panels else []) \
            + sorted({"disk:" + g["file"] for g in disk
                      for s in g["symbols"] if s["id"] == c["id"]})
        ok = (sorted(c["sources"]) == sorted(expect)
              and len(c["variants"]) == len(ids) + len(panels) + len(disks)
              and c["id"] in all_ids)
        check("catalog id %s" % c["id"], ok,
              "%d sources / %d variants" % (len(c["sources"]), len(c["variants"])))

    # counts / algebra / boundaries
    lm = loaded["library-map.json"]
    counts = lm["counts"]
    check("counts embedded", counts["embedded_declarations"] == 421
          and counts["embedded_unique_ids"] == 420, counts["embedded_unique_ids"])
    check("counts panel", counts["panel_records"] == 434
          and counts["panel_unique_ids"] == 434, counts["panel_records"])
    check("counts disk", counts["disk_symbols"] == 126
          and counts["disk_unique_ids"] == 126, counts["disk_symbols"])
    check("counts shape", counts["shape_paths"] == 72 and counts["shape_groups"] == 5,
          counts["shape_paths"])
    check("counts catalog", counts["catalog_unique_ids"] == 481, counts["catalog_unique_ids"])
    check("id overlaps", lm["id_overlaps"] == {
        "embedded_and_panel": 388, "embedded_only": 32, "panel_only": 46,
        "embedded_and_disk": 111, "panel_and_disk": 111, "disk_only": 15,
        "shape_ids_overlap_symbol_ids": 0}, str(lm["id_overlaps"]))
    rv = lm["regex_vs_xml"]
    check("regex vs xml", rv["regex_declarations"] == 422
          and rv["xml_top_level_declarations"] == 421
          and rv["regex_only_ids"] == ["HWChannel1", "HWLayOutTable"]
          and rv["xml_only_ids"] == ["InfoInputBox"]
          and sorted(rv["nested_component_ids"]) == ["Preparation", "Store_Data"],
          "422 regex / 421 xml / 2 nested")
    for row in lm["known_exceptions"]:
        check("exception " + row["kind"],
              row["count"] == len(row["ids"]) and bool(row["ids"]),
              ",".join(row["ids"]))
    check("vector index declares 4 / missing test",
          lm["vector_index_declared"] == ["safetysign", "other", "buttonsign", "test"]
          and lm["vector_index_missing"] == ["test"],
          str(lm["vector_index_missing"]))
    check("acceptance markers", all(
        loaded[n].get("native_acceptance") == "unverified"
        for n in FILES if isinstance(loaded[n], dict)) and
        lm["native_acceptance"] == "unverified", "unverified")
    check("no bitmap bytes in skill assets", all(
        b"\x89PNG\r\n\x1a\n" not in (idx / n).read_bytes() for n in FILES),
        "0 PNG signatures")
    check("foreign vocabulary absent", all(
        FOREIGN not in (idx / n).read_text(encoding="utf-8") for n in FILES),
        "0 hits")
    check("15 native controls present", counts["native_control_ids"] >= 15,
          counts["native_control_ids"])

    failed = [c for c in checks if c["status"] == "fail"]
    summary = {
        "schema": SCHEMA, "generated_at": _now(),
        "install_root": str(src["install"]),
        "total": len(checks), "passed": len(checks) - len(failed),
        "failed": len(failed),
        "by_prefix": dict(sorted(Counter(c["id"].split()[0] for c in checks).items())),
        "status": "pass" if not failed else "fail",
        "native_acceptance": "unverified",
        "items": checks,
    }
    if report:
        _jdump(report, summary)
    print("VERIFY %s: %d/%d checks passed (%d failed)" %
          (summary["status"].upper(), summary["passed"], summary["total"], summary["failed"]))
    for k, v in summary["by_prefix"].items():
        print("  %-12s %d items" % (k, v))
    if failed:
        for c in failed[:20]:
            print("  FAIL %s %s" % (c["id"], c["detail"]))
    return summary


# ---------------------------------------------------------------------------
# lookup / export


def lookup(query=None, sid=None, group=None, sym_type=None, native_only=False,
           index_dir=None, limit=30):
    idx = Path(index_dir) if index_dir else OUT_DIR
    cat = _jload(idx / "catalog.json")["items"]
    q = (query or "").lower()
    out = []
    for c in cat:
        if sid and sid.lower() not in c["id"].lower():
            continue
        if group and not any(group.lower() in g.lower() for g in c["groups"]):
            continue
        if sym_type and sym_type not in c["sym_types"]:
            continue
        if native_only and not c["native_control"]:
            continue
        if q and not (q in c["id"].lower()
                      or any(q in t.lower() for t in c["titles"])
                      or any(q in g.lower() for g in c["groups"])
                      or any(q in s.lower() for s in c["sym_types"])):
            continue
        out.append(c)
    print("%d / %d symbols matched" % (len(out), len(cat)))
    for c in out[:limit]:
        print("  %-34s %-22s %-22s %s" %
              (c["id"], (c["titles"][0] if c["titles"] else "")[:20],
               ",".join(c["sources"])[:20],
               ",".join(c["sym_types"])[:26]))
    return out


def export_real(sid, out, install=None, cache=None, index_dir=None):
    """Cut one real symbol XML out of the installation; never synthesize bytes."""
    src = sources(install, cache)
    dll = src["dll"].read_bytes()
    blocks = embedded_blocks(dll)
    idx = Path(index_dir) if index_dir else OUT_DIR
    cat = {c["id"]: c for c in _jload(idx / "catalog.json")["items"]}
    shapes = _jload(idx / "shape-primitives.json")["paths"]
    if sid not in cat and sid not in {s["id"] for s in shapes}:
        raise SystemExit("unknown symbol id: %s" % sid)
    candidates = []
    for off, end, raw in blocks:
        for sp in symbol_spans(raw):
            if sp["id"] == sid:
                candidates.append(("dll embedded group @%d" % (off + sp["start"]),
                                   raw[sp["start"]:sp["end"]]))
    for off, raw, key in panel_records(dll, blocks):
        if decl_id(raw) == sid:
            candidates.append(("dll panel record @%d" % off, raw))
    for name in sorted(os.listdir(src["vect"])):
        if not name.endswith(".sym"):
            continue
        raw_all = (src["vect"] / name).read_bytes()
        for sp in symbol_spans(raw_all):
            if sp["id"] == sid:
                candidates.append(("disk " + name, raw_all[sp["start"]:sp["end"]]))
    for s in shapes:
        if s["id"] == sid:
            candidates.append(("shape.xml path", s["d"].encode("utf-8")))
    if not candidates:
        raise SystemExit("no real byte source for %s" % sid)
    label, raw = candidates[0]
    outp = Path(out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_bytes(raw)
    receipt = {"schema": SCHEMA, "generated_at": _now(), "id": sid,
               "source": label, "bytes": len(raw), "sha256": _sha(raw),
               "variants_available": len(candidates),
               "native_acceptance": "unverified",
               "note": "factory symbol XML for research only; never a svgdata template"}
    _jdump(outp.with_suffix(outp.suffix + ".receipt.json"), receipt)
    print("exported %s -> %s (%d B, %s)" % (sid, outp, len(raw), label))
    return receipt


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("scan")
    p.add_argument("--install-root")
    p.add_argument("--cache-root")
    p.add_argument("--out")
    p = sub.add_parser("verify")
    p.add_argument("--install-root")
    p.add_argument("--cache-root")
    p.add_argument("--index-dir")
    p.add_argument("--report")
    p.add_argument("--verbose", action="store_true")
    p = sub.add_parser("lookup")
    p.add_argument("--query")
    p.add_argument("--id")
    p.add_argument("--group")
    p.add_argument("--sym-type")
    p.add_argument("--native-only", action="store_true")
    p.add_argument("--limit", type=int, default=30)
    p.add_argument("--index-dir")
    p = sub.add_parser("export")
    p.add_argument("--id", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--install-root")
    p.add_argument("--cache-root")
    p.add_argument("--index-dir")
    a = ap.parse_args()
    if a.cmd == "scan":
        r = build(a.install_root, a.cache_root, a.out)
        print("scan OK -> %s" % r["out_dir"])
        for k, v in r["assets"]["library-map.json"]["counts"].items():
            print("  %-28s %s" % (k, v))
    elif a.cmd == "verify":
        s = verify(a.install_root, a.cache_root, a.index_dir, a.report, a.verbose)
        sys.exit(0 if s["status"] == "pass" else 1)
    elif a.cmd == "lookup":
        lookup(a.query, a.id, a.group, a.sym_type, a.native_only,
               a.index_dir, a.limit)
    elif a.cmd == "export":
        export_real(a.id, a.out, a.install_root, a.cache_root, a.index_dir)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
