#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Semantic retrieval and automatic picture placement for haiwell-scada-import.

This module answers one operational question: when a new HMI picture is being
generated, which real factory-library PNG should be used, WITHOUT the human
having to supply an MD5?

Evidence policy (strict, fail-closed):

  level A `named`   - a DLL-embedded PNG whose immediately PRECEDING bytes
                      carry a .NET multi-language record (title-zh-cn /
                      title-en). This is a provable name-to-picture
                      association; the first 16 records match the 15 native
                      control types exactly.
  level B `context` - a picture referenced by one of the 80 official
                      SystemWindow/*.hwExport windows. The window name is a
                      provable usage context, not an object name.
  level C `terms`   - the DLL-embedded vector symbol vocabulary (pump, valve,
                      tank, ...). Used ONLY to normalize Chinese/English user
                      words into a category. Not a picture and never claimed
                      to identify one.
  level D `visual`  - size / shape / alpha / dominant color. Used ONLY as a
                      ranked suggestion. A picture with no name or context is
                      NEVER auto-placed, because calling it "a pump" would be
                      an invention.

Every exported byte comes from the real installation or the real user cache;
the module never generates, synthesizes or recolors an image. All reports carry
native_acceptance: unverified.

Commands:
  build      build assets/platform/picture-library/semantic-index.json
  lookup     search by Chinese/English word (e.g. --query 提升泵)
  autoplace  read a project source, pick + export PNGs, emit a picture plan
  verify     recompute every semantic item against the real DLL (fail-closed)
"""

import argparse
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import picture_library as PL  # noqa: E402

SKILL = Path(__file__).resolve().parent.parent
INDEX_DIR = SKILL / "assets" / "platform" / "picture-library"
SEMANTIC_FILE = "semantic-index.json"
SCHEMA = "haiwell-picture-semantics/1.0"
PLAN_SCHEMA = "haiwell-picture-plan/1.0"
# The multi-language name record sits immediately BEFORE its PNG, within this
# many bytes. 700 covers the observed 395..504 byte records with headroom.
NAME_WINDOW = 700

CN_RUN = re.compile(rb"(?:[\xe4-\xe9][\x80-\xbf][\x80-\xbf]){2,24}")
ASCII_RUN = re.compile(rb"[ -~]{2,90}")
SYMBOL_ROOT = re.compile(rb'<symbols\s+[^>]*text="([^"]+)"')
SYMBOL_DECL = re.compile(rb'<symbol\s+id="([^"]+)"[^>]*title="([^"]+)"')

# Normalization vocabulary. Keys are canonical categories; the words are
# Chinese/English surface forms found in the factory's own symbol titles.
CATEGORIES = {
    "pump": ["泵", "水泵", "提升泵", "潜水泵", "pump", "water pump"],
    "valve": ["阀", "阀门", "电磁阀", "valve"],
    "tank": ["罐", "罐体", "池", "调节池", "反应罐", "反应器", "tank", "reactor"],
    "pipe": ["管", "管道", "管路", "pipe", "channel", "duct"],
    "mixer": ["搅拌", "搅拌机", "搅拌器", "mixer", "agitator"],
    "fan": ["风机", "风扇", "扇叶", "fan", "blade"],
    "motor": ["电机", "马达", "电动机", "motor"],
    "switch": ["开关", "切换", "switch"],
    "lamp": ["灯", "指示灯", "lamp", "light", "indicator"],
    "arrow": ["箭头", "arrow"],
    "gauge": ["仪表", "游标", "gauge", "meter"],
    "sensor": ["传感器", "sensor"],
    "alarm": ["报警", "警报", "标志", "alarm", "sign"],
    "button": ["按钮", "button"],
    "numeric": ["数值", "数值显示输入", "numeric", "number"],
    "text": ["文本", "文字", "text"],
    "graphic": ["图形", "图形显示", "graphic", "shape"],
    "screen": ["画面", "窗口", "screen", "window"],
    "login": ["登录", "密码", "口令", "login", "password", "passcode"],
    "control": ["控制", "控制中心", "control", "center"],
    "monitor": ["监控", "监视", "monitoring", "surveillance"],
    "network": ["网络", "4g", "热点", "热点", "network", "hotspot", "server"],
}

WINDOW_HINTS = {
    "login": ["Password_Login", "Passcode_Verification", "Change_Password",
              "Change_Passcode", "Scan_Code_Login", "User_Management"],
    "control": ["Control_Center", "Remote_Centralized_Control", "Public_Screen"],
    "monitor": ["Monitoring_Center", "Surveillance_Footage", "Surveillance_Snapshot"],
    "network": ["4G", "Hotspot", "AP", "Channel_Server"],
    "alarm": ["Log_Center", "Alarm"],
}


# ---------------------------------------------------------------------------
# small helpers


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _jload(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _jdump(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def _decode(b):
    return b.decode("utf-8", "replace")


def _gap_record(gap):
    """Extract the multi-language name record that follows an embedded PNG."""
    if not gap or len(gap) > 2000:
        return None
    zh = [_decode(x) for x in CN_RUN.findall(gap)]
    variants = list(dict.fromkeys(zh))
    runs = [x.decode("ascii", "replace").strip() for x in ASCII_RUN.findall(gap)]
    en = None
    if "title-en" in runs:
        i = runs.index("title-en")
        nxt = runs[i + 1] if i + 1 < len(runs) else ""
        if nxt and nxt != "title-portuguese" and not nxt.startswith("System."):
            en = nxt
    if not variants and not en:
        return None
    # A .NET KeyValuePair marker is required: without it a random string in a
    # gap is not evidence of a name.
    if b"KeyValuePair" not in gap and b"title-en" not in gap:
        return None
    return {"name_zh": variants[0] if variants else None,
            "name_variants": variants,
            "name_en": en}


def _category_of(text):
    """Normalize a free-form Chinese/English word into canonical categories."""
    if not text:
        return []
    low = str(text).lower()
    hit = []
    for cat, words in CATEGORIES.items():
        for w in words:
            if w.lower() in low:
                hit.append(cat)
                break
    return list(dict.fromkeys(hit))


def _name_categories(name_zh, name_en):
    return _category_of((name_zh or "") + " " + (name_en or ""))


# ---------------------------------------------------------------------------
# build / verify the semantic index


def build_semantics(install=None, cache=None, index_dir=INDEX_DIR, write=True):
    install, cache = PL.discover_roots(install, cache)
    dll_path = install / "Scada.Develop.Symbol.dll"
    dll = dll_path.read_bytes()
    payloads = PL.load_index(index_dir)
    bitmaps = payloads["builtin-bitmaps.json"]["items"]
    windows = payloads["system-windows.json"]["items"]

    # .NET BinaryFormatter serializes KeyValuePair<string, Bitmap> as
    # NAME RECORD FIRST, then the PNG bytes. Verified against the first 16
    # embedded PNGs, whose names are exactly the 15 native control types
    # (Bit lamp / Bit switch / Word lamp / ... / HWBoard4). Reading the gap
    # AFTER a PNG would shift every name by one image.
    named = []
    prev_end = 0
    for k, item in enumerate(bitmaps):
        start = item["offset"]
        seg = dll[max(prev_end, start - NAME_WINDOW):start] if start > prev_end else b""
        rec = _gap_record(seg) if seg else None
        if rec:
            rec.update({
                "md5": item["md5"], "bitmap_index": k,
                "w": item["w"], "h": item["h"], "bytes": item["bytes"],
                "name_gap_offset": start - len(seg),
                "name_gap_bytes": len(seg),
                "categories": _name_categories(rec["name_zh"], rec["name_en"]),
                "evidence": "dll_prior_multilang_record",
            })
            named.append(rec)
        prev_end = item["offset"] + item["bytes"]
    names_by_md5 = {}
    for rec in named:
        names_by_md5.setdefault(rec["md5"], set()).add(
            rec["name_zh"] or rec["name_en"] or "")
    for rec in named:
        rec["ambiguous"] = len(names_by_md5[rec["md5"]]) > 1

    context = {}
    for w in windows:
        label = re.sub(r"_(NH|NV|SH|SV)\.hwExport$", "", w["file"])
        for pic in w.get("pictures", []):
            md5 = pic.get("source_md5") or pic.get("pic_md5")
            if not md5:
                continue
            row = context.setdefault(md5, {
                "md5": md5, "windows": [], "declared_equals_source": [],
                "evidence": "official_system_window"})
            if label not in row["windows"]:
                row["windows"].append(label)
            if pic.get("source_matches_pic_md5") is not None:
                row["declared_equals_source"].append(bool(pic["source_matches_pic_md5"]))
    for row in context.values():
        row["windows"] = sorted(row["windows"])
        cats = set()
        for label in row["windows"]:
            for cat, hints in WINDOW_HINTS.items():
                if any(h.lower() in label.lower() for h in hints):
                    cats.add(cat)
        row["categories"] = sorted(cats)
        row["declared_equals_source"] = all(row["declared_equals_source"])
        row["window_count"] = len(row["windows"])

    groups = []
    for m in SYMBOL_ROOT.finditer(dll):
        groups.append({"text": _decode(m.group(1))})
    decls = [(a.decode("utf-8", "replace"), _decode(b))
             for a, b in SYMBOL_DECL.findall(dll)]
    by_id = {}
    for sid, title in decls:
        by_id.setdefault(sid, title)
    for g in groups:
        g["categories"] = sorted(set(_category_of(g["text"])))
    terms = sorted(set(by_id.values()))
    term_categories = {t: _category_of(t) for t in terms}

    out = {
        "schema": SCHEMA,
        "generated_at": _now(),
        "source": {
            "dll": str(dll_path), "dll_bytes": len(dll),
            "dll_sha256": PL.sha256(dll),
            "system_windows": len(windows),
            "embedded_symbol_groups": len(groups),
            "embedded_symbol_declarations": len(decls),
            "embedded_symbol_ids": len(by_id),
        },
        "levels": {
            "named": len(named),
            "context": len(context),
            "symbol_terms": len(terms),
            "visual_only": len(bitmaps) - len(named),
        },
        "categories": CATEGORIES,
        "window_hints": WINDOW_HINTS,
        "named_items": named,
        "context_items": sorted(context.values(), key=lambda x: x["md5"]),
        "symbol_groups": groups,
        "symbol_terms": [{"title": t, "categories": term_categories[t]}
                         for t in terms if term_categories[t]],
        "evidence_policy": {
            "named": "provable DLL multi-language record immediately BEFORE the PNG",
            "context": "provable official SystemWindow picture reference",
            "terms": "vocabulary only; never identifies a PNG",
            "visual": "never auto-placed without named/context evidence",
            "ambiguous": "one md5 with conflicting names is downgraded and not auto-placed",
        },
        "native_acceptance": "unverified",
    }
    if write:
        _jdump(Path(index_dir) / SEMANTIC_FILE, out)
    return out


def verify_semantics(install=None, cache=None, index_dir=INDEX_DIR, report=None):
    install, cache = PL.discover_roots(install, cache)
    dll = (install / "Scada.Develop.Symbol.dll").read_bytes()
    sem = _jload(Path(index_dir) / SEMANTIC_FILE)
    payloads = PL.load_index(index_dir)
    bitmaps = payloads["builtin-bitmaps.json"]["items"]
    checks = []

    def check(cid, ok, detail):
        checks.append({"id": cid, "status": "pass" if ok else "fail",
                       "detail": str(detail)})

    check("schema", sem["schema"] == SCHEMA, sem["schema"])
    check("dll_sha256", sem["source"]["dll_sha256"] == PL.sha256(dll),
          "dll bytes=%d" % len(dll))
    check("dll_bytes", sem["source"]["dll_bytes"] == len(dll), len(dll))
    check("levels/named", sem["levels"]["named"] == len(sem["named_items"]),
          len(sem["named_items"]))
    check("levels/context", sem["levels"]["context"] == len(sem["context_items"]),
          len(sem["context_items"]))
    unique_titles = len(set(_decode(b) for _, b in SYMBOL_DECL.findall(dll)))
    check("levels/terms", sem["levels"]["symbol_terms"] == unique_titles,
          "unique titles %d / indexed %d" % (unique_titles,
                                             sem["levels"]["symbol_terms"]))
    check("levels/declarations",
          sem["source"]["embedded_symbol_declarations"] == len(SYMBOL_DECL.findall(dll)),
          len(SYMBOL_DECL.findall(dll)))
    check("levels/groups",
          sem["source"]["embedded_symbol_groups"] == len(list(SYMBOL_ROOT.finditer(dll))),
          len(list(SYMBOL_ROOT.finditer(dll))))
    check("native_acceptance", sem["native_acceptance"] == "unverified", "unverified")

    def name_seg(i):
        start = bitmaps[i]["offset"]
        prev_end = (bitmaps[i - 1]["offset"] + bitmaps[i - 1]["bytes"]) if i else 0
        if start <= prev_end:
            return b""
        return dll[max(prev_end, start - NAME_WINDOW):start]

    indexed = {r["bitmap_index"]: r for r in sem["named_items"]}
    for row in sem["named_items"]:
        i = row["bitmap_index"]
        item = bitmaps[i]
        seg = name_seg(i)
        rec = _gap_record(seg) if seg else None
        end = item["offset"] + item["bytes"]
        ok = (item["md5"] == row["md5"]
              and rec is not None
              and rec["name_zh"] == row["name_zh"]
              and rec["name_en"] == row["name_en"]
              and row["name_gap_bytes"] == len(seg)
              and row["name_gap_offset"] == item["offset"] - len(seg)
              and hashlib.md5(dll[item["offset"]:end]).hexdigest() == row["md5"]
              and row["categories"] == _name_categories(rec["name_zh"], rec["name_en"]))
        check("named/%d/%s" % (i, row["md5"]), ok,
              "%s / %s" % (row["name_zh"], row["name_en"]))

    missing = 0
    for i in range(len(bitmaps)):
        seg = name_seg(i)
        rec = _gap_record(seg) if seg else None
        if rec and i not in indexed:
            missing += 1
            check("named/completeness/%d" % i, False, "provable name not indexed")
    check("named/completeness", missing == 0,
          "all %d provable name records indexed" % len(indexed))
    computed = {}
    for r in sem["named_items"]:
        computed.setdefault(r["md5"], set()).add(r["name_zh"] or r["name_en"] or "")
    check("named/ambiguity",
          all(r["ambiguous"] == (len(computed[r["md5"]]) > 1)
              for r in sem["named_items"]),
          "%d md5 with conflicting names" % sum(
              1 for v in computed.values() if len(v) > 1))

    win_md5 = set()
    for w in payloads["system-windows.json"]["items"]:
        for pic in w.get("pictures", []):
            m = pic.get("source_md5") or pic.get("pic_md5")
            if m:
                win_md5.add(m)
    check("context/completeness",
          set(x["md5"] for x in sem["context_items"]) == win_md5,
          "%d window picture md5s" % len(win_md5))

    failed = [c for c in checks if c["status"] != "pass"]
    result = {"schema": PLAN_SCHEMA, "command": "verify", "generated_at": _now(),
              "total": len(checks), "failed": len(failed),
              "status": "pass" if not failed else "fail",
              "native_acceptance": "unverified", "checks": checks}
    if report:
        _jdump(report, result)
    print("semantic verify: %d checked, %d failed" % (len(checks), len(failed)))
    print("%s %d/%d" % ("ALL_PASS" if not failed else "FAILED",
                        len(checks) - len(failed), len(checks)))
    return 0 if not failed else 1


# ---------------------------------------------------------------------------
# retrieval


def _visual_rows(index_dir=INDEX_DIR):
    payloads = PL.load_index(index_dir)
    return PL._all_pictures(payloads)


def search(query, size=None, level="any", limit=20, index_dir=INDEX_DIR):
    sem = _jload(Path(index_dir) / SEMANTIC_FILE)
    cats = _category_of(query)
    low = (query or "").lower()
    target = None
    if size:
        try:
            target = tuple(int(v) for v in size.lower().split("x"))
        except ValueError:
            pass
    rows = []
    for r in sem["named_items"]:
        if level not in ("any", "named"):
            continue
        name = ((r.get("name_zh") or "") + " " + (r.get("name_en") or "")).lower()
        score = 0
        if any(c in r["categories"] for c in cats):
            score += 100
        if any(w.lower() in name for c in cats for w in CATEGORIES.get(c, [])):
            score += 20
        if low and low in name:
            score += 40
        if not score:
            continue
        amb = bool(r.get("ambiguous"))
        rows.append({"md5": r["md5"], "level": "named", "score": score - (50 if amb else 0),
                     "name_zh": r["name_zh"], "name_en": r["name_en"],
                     "evidence": r["evidence"] + ("+md5_name_conflict" if amb else ""),
                     "w": r["w"], "h": r["h"], "ambiguous": amb,
                     "confidence": "low" if amb else "high"})
    for r in sem["context_items"]:
        if level not in ("any", "context"):
            continue
        score = 0
        if any(c in r["categories"] for c in cats):
            score += 50
        if any(low in w.lower() for w in r["windows"]) and low:
            score += 30
        if not score:
            continue
        rows.append({"md5": r["md5"], "level": "context", "score": score,
                     "name_zh": None, "name_en": ", ".join(r["windows"][:3]),
                     "evidence": r["evidence"], "w": None, "h": None,
                     "confidence": "medium"})
    fill_visual = level in ("any", "visual")
    vis = {}
    if rows or fill_visual:
        for v in _visual_rows(index_dir):
            vis[v["md5"]] = v
    for r in rows:
        v = vis.get(r["md5"])
        if v:
            r["w"] = r["w"] or v["w"]
            r["h"] = r["h"] or v["h"]
            r["bytes"] = v["bytes"]
            r["origin"] = v["origin"]
            r["alpha_class"] = v["alpha_class"]
        if target and r["w"] and r["h"]:
            r["score"] += max(0, 30 - (abs(r["w"] - target[0])
                                       + abs(r["h"] - target[1])) // 20)
        if r.get("alpha_class") in ("partial", "transparent"):
            r["score"] += 10
    if fill_visual and not rows:
        for v in vis.values():
            if target and (v["w"], v["h"]) != target:
                continue
            rows.append({"md5": v["md5"], "level": "visual", "score": 0,
                         "name_zh": None, "name_en": None,
                         "evidence": "visual_features_only",
                         "w": v["w"], "h": v["h"], "bytes": v["bytes"],
                         "origin": v["origin"], "alpha_class": v["alpha_class"],
                         "confidence": "low"})
    rows.sort(key=lambda x: (-x["score"], x["md5"]))
    return {"query": query, "categories": cats, "target_size": target,
            "total": len(rows), "rows": rows[:limit],
            "note": "visual-level rows are suggestions only; never auto-placed"}


def cmd_lookup(args):
    r = search(args.query, args.size, args.level, args.limit,
               Path(args.index) if args.index else INDEX_DIR)
    print("query=%r categories=%s matched=%d" % (r["query"], r["categories"], r["total"]))
    for x in r["rows"]:
        print("  %-8s %-6s %4d %s %-5sx%-5s %-9s %s" % (
            x["level"], x["confidence"], x["score"], x["md5"],
            x.get("w") or 0, x.get("h") or 0, x.get("origin") or "-",
            (x.get("name_zh") or x.get("name_en") or "-")))
    return 0


def cmd_build(args):
    out = build_semantics(args.install_root, args.cache_root,
                          Path(args.index) if args.index else INDEX_DIR)
    print("SEMANTIC_INDEX_OK named=%d context=%d symbol_terms=%d visual_only=%d"
          % (out["levels"]["named"], out["levels"]["context"],
             out["levels"]["symbol_terms"], out["levels"]["visual_only"]))
    print("file %s" % ((Path(args.index) if args.index else INDEX_DIR) / SEMANTIC_FILE))
    return 0


def cmd_verify(args):
    return verify_semantics(args.install_root, args.cache_root,
                            Path(args.index) if args.index else INDEX_DIR,
                            args.report)


# ---------------------------------------------------------------------------
# automatic placement


def _source_blob(md5, payloads, install, cache):
    """Return (bytes, source_label) for a real library PNG, or (None, None)."""
    for item in payloads["builtin-bitmaps.json"]["items"]:
        if item["md5"] == md5:
            dll = (install / "Scada.Develop.Symbol.dll").read_bytes()
            return dll[item["offset"]:item["offset"] + item["bytes"]], "builtin-dll"
    cache_dir = cache / "ImageCache"
    direct = cache_dir / md5
    if direct.is_file():
        return direct.read_bytes(), "runtime-cache-by-name"
    for item in payloads["cache-images.json"]["items"]:
        if item["content_md5"] == md5:
            p = cache_dir / item["name"]
            if p.is_file():
                return p.read_bytes(), "runtime-cache-by-content-md5"
    return None, None


def _slots(source):
    """Find components that explicitly ask the library for a picture."""
    slots = []
    for page in source.get("pages", []):
        for comp in page.get("components", []):
            q = comp.get("picture_query")
            if not q:
                continue
            if isinstance(q, dict):
                query = q.get("query") or q.get("text") or ""
                size = q.get("size")
            else:
                query, size = str(q), None
            slots.append({"page_id": page.get("id"), "component_id": comp.get("id"),
                          "query": query, "size": size,
                          "rect": comp.get("rect"), "type": comp.get("type"),
                          "existing_picture": comp.get("picture")})
    return slots


def autoplace(source_path, asset_root, out_path=None, apply=False,
              install=None, cache=None, index_dir=INDEX_DIR):
    install, cache = PL.discover_roots(install, cache)
    payloads = PL.load_index(index_dir)
    src = _jload(source_path)
    asset_root = Path(asset_root)
    asset_root.mkdir(parents=True, exist_ok=True)
    slots = _slots(src)
    placements, unplaced, exports = [], [], []

    for slot in slots:
        cid = slot["component_id"]
        if slot["type"] == "HWBoard4":
            unplaced.append({"component_id": cid, "query": slot["query"],
                             "reason": "HWBoard4 cannot display a picture; use Shape"})
            continue
        found = search(slot["query"], slot["size"], "named", 1, index_dir)
        clear = [x for x in found["rows"] if x["confidence"] != "low"]
        if clear:
            hit = clear[0]
        else:
            ctx = search(slot["query"], slot["size"], "context", 1, index_dir)
            hit = ctx["rows"][0] if ctx["rows"] and ctx["rows"][0]["confidence"] != "low" else None
        if not hit or hit["confidence"] == "low":
            visual = search(slot["query"], slot["size"], "visual", 5, index_dir)
            unplaced.append({
                "component_id": cid, "query": slot["query"],
                "reason": "no provable name/context hit; refusing to invent an object name",
                "visual_candidates": [x["md5"] for x in visual["rows"][:5]],
            })
            continue
        blob, origin = _source_blob(hit["md5"], payloads, install, cache)
        if blob is None or hashlib.md5(blob).hexdigest() != hit["md5"]:
            unplaced.append({"component_id": cid, "query": slot["query"],
                             "reason": "indexed md5 not reproducible from real files"})
            continue
        meta = PL.png_meta(blob)
        png_len = PL.png_walk(blob)
        if meta is None or png_len is None:
            unplaced.append({"component_id": cid, "query": slot["query"],
                             "reason": "source is not a complete PNG"})
            continue
        name = hit["md5"] + ".png"
        dest = asset_root / name
        if not dest.is_file() or hashlib.md5(dest.read_bytes()).hexdigest() != hit["md5"]:
            dest.write_bytes(blob)
        rect = slot["rect"] or [0, 0, meta["w"], meta["h"]]
        patch = {"picture": name, "is_part": True}
        if not slot["rect"]:
            patch["rect"] = rect
        if not slot["type"]:
            patch["type"] = "Shape"
        placements.append({
            "page_id": slot["page_id"], "component_id": cid,
            "query": slot["query"], "categories": _category_of(slot["query"]),
            "md5": hit["md5"], "file": name, "source": origin,
            "bytes": len(blob), "png_length": png_len,
            "trailing_bytes": len(blob) - png_len,
            "width": meta["w"], "height": meta["h"],
            "name_zh": hit.get("name_zh"), "name_en": hit.get("name_en"),
            "level": hit["level"], "evidence": hit["evidence"],
            "confidence": hit["confidence"], "score": hit["score"],
            "rect": rect, "component_patch": patch,
            "native_acceptance": "unverified",
        })
        exports.append({"md5": hit["md5"], "file": name,
                        "exported_md5": hashlib.md5(dest.read_bytes()).hexdigest(),
                        "matches_index": hashlib.md5(dest.read_bytes()).hexdigest() == hit["md5"]})

    equipment = (src.get("context") or {}).get("equipment") or ""
    suggestions = []
    for word in re.split(r"[、,，;；\s]+", str(equipment)):
        word = word.strip()
        if len(word) < 2:
            continue
        r = search(word, None, "any", 5, index_dir)
        suggestions.append({"word": word, "categories": r["categories"],
                            "named_hits": sum(1 for x in r["rows"] if x["level"] == "named"),
                            "candidates": r["rows"][:5]})

    plan = {
        "schema": PLAN_SCHEMA, "command": "autoplace", "generated_at": _now(),
        "source": str(source_path), "asset_root": str(asset_root),
        "slots": len(slots), "placed": len(placements), "unplaced": len(unplaced),
        "status": "complete" if slots and not unplaced else
                  "partial" if placements else "no_auto_placement",
        "placements": placements, "unplaced_slots": unplaced,
        "equipment_suggestions": suggestions,
        "exports": exports,
        "notes": [
            "Every exported byte is a real factory-library PNG; nothing was generated.",
            "Only named/context evidence is auto-placed. Visual-only pictures are suggestions.",
            "Pass --asset-root to build_project.py; `picture` is relative to that root.",
            "control_factory.adapt_board() writes md5file/href and the three registrations.",
            "A cache PNG with trailing bytes keeps them so exported_md5 == index md5.",
        ],
        "native_acceptance": "unverified",
    }

    applied = None
    if apply and placements:
        patched = json.loads(json.dumps(src))
        by_id = {(p["page_id"], p["component_id"]): p for p in placements}
        for page in patched.get("pages", []):
            for comp in page.get("components", []):
                key = (page.get("id"), comp.get("id"))
                p = by_id.get(key)
                if p:
                    comp.update(p["component_patch"])
                # picture_query is a build-time request, never part of the
                # haiwell-project/1.0 model. Strip it from every component so
                # unplaced slots cannot leak an unknown field downstream.
                comp.pop("picture_query", None)
        applied = Path(str(source_path) + ".with-pictures.json")
        _jdump(applied, patched)
        plan["applied_source"] = str(applied)
    out_path = Path(out_path) if out_path else asset_root / "picture-plan.json"
    _jdump(out_path, plan)
    return plan, out_path


def cmd_autoplace(args):
    plan, path = autoplace(args.source, args.asset_root, args.out, args.apply,
                           args.install_root, args.cache_root,
                           Path(args.index) if args.index else INDEX_DIR)
    print("AUTOPLACE %s slots=%d placed=%d unplaced=%d" % (
        plan["status"], plan["slots"], plan["placed"], plan["unplaced"]))
    for p in plan["placements"]:
        print("  + %-22s %-9s %-6s %s %s" % (
            p["component_id"], p["level"], p["confidence"], p["md5"],
            p["name_zh"] or p["name_en"] or ""))
    for u in plan["unplaced_slots"]:
        print("  - %-22s %s" % (u["component_id"], u["reason"]))
    if plan.get("applied_source"):
        print("applied source %s" % plan["applied_source"])
    print("plan %s" % path)
    return 0 if plan["placed"] or not plan["slots"] else 3


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command")
    common = {"install_root": "--install-root", "cache_root": "--cache-root",
              "index": "--index"}

    def add(name, help_text, func):
        p = sub.add_parser(name, help=help_text)
        for attr, flag in common.items():
            p.add_argument(flag, dest=attr)
        p.set_defaults(func=func)
        return p

    p = add("build", "build the semantic index from real software files", cmd_build)
    p = add("verify", "recompute every semantic item (fail-closed)", cmd_verify)
    p.add_argument("--report")

    p = add("lookup", "search by Chinese/English word", cmd_lookup)
    p.add_argument("--query", required=True)
    p.add_argument("--size", help="WxH")
    p.add_argument("--level", choices=("any", "named", "context", "visual"),
                   default="any")
    p.add_argument("--limit", type=int, default=20)

    p = add("autoplace", "pick and export real PNGs for a project source", cmd_autoplace)
    p.add_argument("--source", required=True)
    p.add_argument("--asset-root", required=True)
    p.add_argument("--out")
    p.add_argument("--apply", action="store_true",
                   help="also write <source>.with-pictures.json (never overwrites)")

    args = ap.parse_args(argv)
    if not args.command:
        ap.print_help()
        return 2
    try:
        return args.func(args)
    except PL.SourceMissing as exc:
        print("SOURCE_MISSING %s" % exc)
        return 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("ERROR %s: %s" % (type(exc).__name__, exc))
        return 1


if __name__ == "__main__":
    sys.exit(main())
