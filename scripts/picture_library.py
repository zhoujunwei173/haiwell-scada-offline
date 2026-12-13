#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Haiwell Cloud Scada Designer picture-library learning and reuse tool.

Read-only sources (never copied into the skill, never modified):

  <install>/Scada.Develop.Symbol.dll                     built-in bitmap library (embedded PNG stream)
  <install>/Resources/ShapeSymbols/VectorDiagrams/*.sym vector diagram libraries (XML)
  <install>/SystemWindow/*.hwExport                     official system window exports (XML)
  <cache>/GraphCache/*.xml                              user library tree + library bodies (JSON in .xml)
  <cache>/ImageCache/*                                  content-addressed PNG cache
  <cache>/ImageCache/SymbolCache/*                      symbol preview PNG cache

Generated indexes live in assets/platform/picture-library/. They describe real
files only; native_acceptance stays "unverified" because no claim is made about
Haiwell rendering, saving, compiling or downloading a pasted picture.

Commands:
  scan     rebuild every index from the actual software files
  verify   recompute every indexed item against the actual files (fail-closed)
  lookup   search pictures by md5 / size / shape / alpha / color / origin
  export   write one real PNG into a project asset root for `picture` + Shape
  vector   list or export one vector symbol definition
"""

import argparse
import base64
import hashlib
import io
import json
import os
import re
import struct
import sys
import time
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

SKILL = Path(__file__).resolve().parent.parent
INDEX_DIR = SKILL / "assets" / "platform" / "picture-library"
PNG_SIG = b"\x89PNG\r\n\x1a\n"
INDEX_FILES = (
    "builtin-bitmaps.json", "cache-images.json", "vector-symbols.json",
    "library-tree.json", "system-windows.json", "cross-reference.json",
    "manifest.json",
)
SCHEMA = "haiwell-picture-library/1.0"


class SourceMissing(Exception):
    pass


def jdump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")),
                    encoding="utf-8")


def jload(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_index(index_dir=INDEX_DIR):
    return {n: jload(Path(index_dir) / n) for n in INDEX_FILES}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def _dirs(path):
    try:
        for child in Path(path).iterdir():
            if child.is_dir():
                yield child
    except OSError:
        return


def _candidate_roots():
    for drive in ("C", "D", "E", "F", "G", "H"):
        root = Path(drive + ":\\")
        if not root.is_dir():
            continue
        yield root
        for d1 in _dirs(root):
            yield d1
            for d2 in _dirs(d1):
                yield d2


def discover_roots(install_arg=None, cache_arg=None):
    """Locate the installed software and its user cache without hardcoding a user name."""
    cache_text = cache_arg or os.environ.get("HAIWELL_CACHE_ROOT") or str(
        Path.home() / "Documents" / "Haiwell Scada" / "Caches")
    cache = Path(cache_text)
    install_text = install_arg or os.environ.get("HAIWELL_INSTALL_ROOT")
    install = None
    if install_text:
        candidate = Path(install_text)
        if (candidate / "Scada.Develop.Symbol.dll").is_file():
            install = candidate
        else:
            raise SourceMissing("HAIWELL_INSTALL_ROOT has no Scada.Develop.Symbol.dll: %s" % candidate)
    if install is None:
        for candidate in _candidate_roots():
            if (candidate / "Scada.Develop.Symbol.dll").is_file():
                install = candidate
                break
    if install is None:
        raise SourceMissing("Scada.Develop.Symbol.dll not found; pass --install-root")
    missing = []
    for rel in ("Resources/ShapeSymbols/VectorDiagrams", "SystemWindow"):
        if not (install / rel).is_dir():
            missing.append(rel)
    for rel in ("GraphCache", "ImageCache"):
        if not (cache / rel).is_dir():
            missing.append(str(cache / rel))
    if missing:
        raise SourceMissing("required source directories missing: " + ", ".join(missing))
    return install, cache


def png_meta(blob):
    if len(blob) < 26 or not blob.startswith(PNG_SIG):
        return None
    w, h, bd, ct = struct.unpack(">IIBB", blob[16:26])
    return {"w": w, "h": h, "bit_depth": bd, "color_type": ct}


def png_walk(blob, start=0):
    """Return the byte length of the PNG starting at `start`, or None if invalid."""
    n = len(blob)
    j = start + 8
    while True:
        if j + 8 > n:
            return None
        length = struct.unpack(">I", blob[j:j + 4])[0]
        typ = blob[j + 4:j + 8]
        # PNG allows private/ancillary chunks; any four ASCII letters is a
        # legal type. Length and IEND termination are the real constraints.
        if not all(65 <= b <= 90 or 97 <= b <= 122 for b in typ) or j + 12 + length > n:
            return None
        j += 12 + length
        if typ == b"IEND":
            return j - start


def iter_dll_pngs(data):
    """Yield every embedded PNG (offset, length, meta, blob) in the symbol DLL."""
    n = len(data)
    i = 0
    while True:
        i = data.find(PNG_SIG, i)
        if i < 0:
            return
        length = png_walk(data, i)
        if length is None:
            i += 8
            continue
        blob = data[i:i + length]
        meta = png_meta(blob)
        if meta is None:
            i += 8
            continue
        yield {"offset": i, "bytes": length, "blob": blob, "meta": meta}
        i += length


def _pil_backend():
    try:
        from PIL import Image
        import PIL
        return Image, getattr(PIL, "__version__", "unknown")
    except ImportError:
        return None, None


def visual_features(blob, meta):
    """Deterministic visual descriptors; None when Pillow is unavailable."""
    Image, version = _pil_backend()
    if Image is None:
        return None
    im = Image.open(io.BytesIO(blob))
    im.load()
    w, h = meta["w"], meta["h"]
    rgba = im.convert("RGBA")
    alpha_hist = rgba.getchannel("A").histogram()
    total = max(1, w * h)
    ratio = round(1.0 - alpha_hist[0] / total, 4)
    small = rgba.resize((16, 16))
    getter = getattr(small, "get_flattened_data", None) or small.getdata
    colors = Counter("#%02X%02X%02X" % (q[0], q[1], q[2])
                     for q in getter() if q[3] > 128)
    if max(w, h) <= 64:
        shape = "icon"
    elif w == h:
        shape = "square"
    elif w / max(1, h) > 1.5:
        shape = "wide"
    elif h / max(1, w) > 1.5:
        shape = "tall"
    else:
        shape = "box"
    return {
        "shape": shape,
        "alpha_ratio": ratio,
        "alpha_class": "opaque" if ratio > 0.98 else "transparent" if ratio < 0.02 else "partial",
        "top_colors": [c for c, _ in colors.most_common(3)],
    }


def parse_symbols(install):
    base = install / "Resources" / "ShapeSymbols" / "VectorDiagrams"
    index_path = base / "index.xml"
    declared = []
    if index_path.is_file():
        declared = re.findall(r'<Symbol\s+name="([^"]+)"',
                              index_path.read_bytes().decode("utf-8-sig"))
    groups = []
    for path in sorted(base.glob("*.sym")):
        raw = path.read_bytes()
        text = raw.decode("utf-8-sig")
        m = re.search(r"<symbols\s+([^>]+)>", text)
        root_attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', m.group(1))) if m else {}
        symbols = []
        for attrs, body in re.findall(r"<symbol\s+([^>]+)>(.*?)</symbol>", text, re.S):
            a = dict(re.findall(r'([\w-]+)="([^"]*)"', attrs))
            localids = list(dict.fromkeys(re.findall(r'localid="([^"]+)"', body)))
            colors = list(dict.fromkeys(re.findall(r"#[0-9A-Fa-f]{6}", body)))
            elements = {tag: len(re.findall(r"<" + tag + r"[ />]", body))
                        for tag in ("path", "rect", "circle", "ellipse", "line",
                                    "polygon", "polyline", "text", "image",
                                    "linearGradient", "radialGradient", "g", "defs", "use")}
            symbols.append({
                "id": a.get("id"), "title": a.get("title"),
                "title-zh-cn": a.get("title-zh-cn"), "title-zh-tw": a.get("title-zh-tw"),
                "title-en": a.get("title-en"), "appendMode": a.get("appendMode"),
                "text-en": a.get("text-en"),
                "localids": localids, "colors": colors, "elements": elements,
                "xml_bytes": len(body.encode("utf-8")),
                "xml_sha256": sha256(body.encode("utf-8")),
            })
        groups.append({
            "file": path.name, "bytes": len(raw), "sha256": sha256(raw),
            "root": root_attrs, "symbols": symbols,
        })
    return {
        "source": str(base), "index_declared": declared,
        "missing_files": [x for x in declared if not (base / (x + ".sym")).is_file()],
        "groups": groups,
        "count": sum(len(g["symbols"]) for g in groups),
    }


def _xml_node(elem):
    return {"name": elem.get("name"), "guid": elem.get("guid"),
            "children": [_xml_node(c) for c in elem.findall("item")]}


def parse_graphcache(cache):
    base = cache / "GraphCache"
    indexes = {}
    for name in ("IMGIndex.xml", "SVGIndex.xml"):
        path = base / name
        raw = path.read_bytes()
        root = ET.fromstring(raw.decode("utf-8-sig").encode("utf-8"))
        indexes[name] = [_xml_node(c) for c in root.findall("item")]
    libraries = []
    for path in sorted(base.glob("*.xml")):
        if path.name in indexes:
            continue
        raw = path.read_bytes()
        text = raw.decode("utf-8-sig").strip()
        data = json.loads(text)
        entries = []
        for e in data:
            pics = []
            for p in (e.get("windowDocumentPictureLst") or []):
                path_name = None
                pp = p.get("PicPath") or ""
                mm = re.search(r"([0-9a-fA-F]{32})(?:\s*)$", pp)
                if mm:
                    path_name = mm.group(1).lower()
                pics.append({
                    "PicMd5": (p.get("PicMd5") or "").lower() or None,
                    "path_name": path_name,
                    "path_matches_pic_md5": (path_name == (p.get("PicMd5") or "").lower())
                    if path_name else None,
                    "HwSys": p.get("HwSys"),
                    "PicFileName": p.get("PicFileName"),
                })
            syms = []
            for s in (e.get("ProjectSymbolLibraryLst") or []):
                xml = s.get("SymbolXml") or ""
                syms.append({
                    "SymbolId": s.get("SymbolId"), "SymbolType": s.get("SymbolType"),
                    "PicMd5": (s.get("PicMd5") or "").lower() or None,
                    "xml_bytes": len(xml.encode("utf-8")),
                    "xml_sha256": sha256(xml.encode("utf-8")),
                })
            models = []
            for s in (e.get("ListSymbolModel") or []):
                xml = s.get("SymbolXml") or ""
                models.append({
                    "SymbolId": s.get("SymbolId"), "SymbolType": s.get("SymbolType"),
                    "PicMd5": (s.get("PicMd5") or "").lower() or None,
                    "xml_bytes": len(xml.encode("utf-8")),
                    "xml_sha256": sha256(xml.encode("utf-8")),
                })
            g = e.get("ProjectSymbolGroupLibrary") or {}
            entries.append({
                "Guid": e.get("Guid"), "DisplayName": e.get("DisplayName"),
                "SymbolDisplayName": e.get("SymbolDisplayName"),
                "SymbolType": e.get("SymbolType"), "SymbolGroupId": e.get("SymbolGroupId"),
                "StateCount": e.get("StateCount"), "IsCollection": e.get("IsCollection"),
                "ListViewShowState": e.get("ListViewShowState"),
                "GroupConfig": g.get("GroupConfig"),
                "DefaultDisplaySetting": g.get("DefaultDisplaySetting"),
                "windowDocumentPictureLst": pics,
                "ProjectSymbolLibraryLst": syms,
                "ListSymbolModel": models,
            })
        libraries.append({
            "guid": path.stem, "file": path.name, "bytes": len(raw),
            "sha256": sha256(raw), "entries": entries,
        })
    return {"source": str(base), "indexes": indexes, "libraries": libraries}


def parse_windows(install):
    base = install / "SystemWindow"
    items = []
    for path in sorted(base.glob("*.hwExport")):
        raw = path.read_bytes()
        s = raw.decode("utf-8-sig", errors="replace")
        pictures = []
        for block in re.findall(r"<windowDocumentPicture>(.*?)</windowDocumentPicture>", s, re.S):
            m = re.search(r"<PicMd5>([0-9a-f]{32})</PicMd5>", block)
            src = re.search(r"<SourcePicture>([A-Za-z0-9+/=]+)</SourcePicture>", block)
            pp = re.search(r"<PicPath>[^<]*?([0-9a-f]{32})</PicPath>", block)
            raw_pic = None
            source_md5 = None
            if src:
                try:
                    raw_pic = base64.b64decode(src.group(1))
                    source_md5 = hashlib.md5(raw_pic).hexdigest()
                except (ValueError, TypeError):
                    pass
            pic_md5 = m.group(1) if m else None
            path_name = pp.group(1) if pp else None
            pictures.append({
                "pic_md5": pic_md5, "source_md5": source_md5,
                "path_name": path_name,
                "source_bytes": len(raw_pic) if raw_pic else 0,
                "source_matches_pic_md5": (source_md5 == pic_md5) if (source_md5 and pic_md5) else None,
                "path_matches_pic_md5": (path_name == pic_md5) if (path_name and pic_md5) else None,
            })
        stem = path.stem
        variant = stem.rsplit("_", 1)[-1] if "_" in stem else ""
        items.append({
            "file": path.name, "bytes": len(raw), "sha256": sha256(raw),
            "variant": variant,
            "window_keys": re.findall(r"<key>\s*<string>([^<]+)</string>", s)[:6],
            "md5_refs": sorted(set(x.lower() for x in re.findall(r"[0-9a-fA-F]{32}", s))),
            "image_md5file": sorted(set(x.lower() for x in
                                        re.findall(r'md5file="([0-9a-fA-F]{32})"', s))),
            "canvas_background": sorted(set(x.lower() for x in
                                            re.findall(r"<CanvasBackground>[^<]*?([0-9a-fA-F]{32})</CanvasBackground>", s))),
            "picture_blocks": len(pictures), "pictures": pictures,
        })
    return {"source": str(base), "count": len(items), "items": items}


def _cache_items(folder, builtin_md5s):
    items = []
    for path in sorted(folder.iterdir()):
        if not path.is_file():
            continue
        data = path.read_bytes()
        content_md5 = hashlib.md5(data).hexdigest()
        meta = png_meta(data)
        length = png_walk(data) if meta else None
        valid = bool(meta and length is not None)
        items.append({
            "name": path.name, "bytes": len(data), "content_md5": content_md5,
            "name_is_content_md5": (content_md5 == path.name.lower()),
            "w": meta["w"] if meta else None, "h": meta["h"] if meta else None,
            "bit_depth": meta["bit_depth"] if meta else None,
            "color_type": meta["color_type"] if meta else None,
            "valid_png": valid,
            "png_length": length,
            "trailing_bytes": (len(data) - length) if valid else None,
            "origin": "builtin" if content_md5 in builtin_md5s else "runtime",
        })
    return items


def _source_hashes(install, cache):
    out = {}
    files = [install / "Scada.Develop.Symbol.dll"]
    files += sorted((install / "Resources" / "ShapeSymbols" / "VectorDiagrams").glob("*"))
    files += sorted((cache / "GraphCache").glob("*.xml"))
    files += sorted((install / "SystemWindow").glob("*.hwExport"))
    files += sorted((SKILL / "assets" / "pictures").glob("*.png"))
    for p in files:
        if not p.is_file():
            continue
        raw = p.read_bytes()
        key = str(p).replace("\\", "/")
        out[key] = {"sha256": sha256(raw), "bytes": len(raw)}
    return out


def build_payloads(install, cache, with_visual=True):
    dll_path = install / "Scada.Develop.Symbol.dll"
    dll = dll_path.read_bytes()
    Image, pil_version = _pil_backend()
    backend = "Pillow %s" % pil_version if Image else "none"
    builtin = []
    for rec in iter_dll_pngs(dll):
        item = {
            "offset": rec["offset"], "bytes": rec["bytes"],
            "md5": hashlib.md5(rec["blob"]).hexdigest(),
            "w": rec["meta"]["w"], "h": rec["meta"]["h"],
            "bit_depth": rec["meta"]["bit_depth"], "color_type": rec["meta"]["color_type"],
        }
        if with_visual and Image:
            item["visual"] = visual_features(rec["blob"], rec["meta"])
        builtin.append(item)
    builtin_md5s = {x["md5"] for x in builtin}
    cache_dir = cache / "ImageCache"
    cache_items = _cache_items(cache_dir, builtin_md5s)
    symcache_items = _cache_items(cache_dir / "SymbolCache", builtin_md5s) \
        if (cache_dir / "SymbolCache").is_dir() else []
    cache_names = {x["name"].lower() for x in cache_items}
    for item in builtin:
        item["in_cache"] = item["md5"] in cache_names
    vectors = parse_symbols(install)
    tree = parse_graphcache(cache)
    windows = parse_windows(install)

    skill_pics = []
    for path in sorted((SKILL / "assets" / "pictures").glob("*.png")):
        raw = path.read_bytes()
        m = hashlib.md5(raw).hexdigest()
        meta = png_meta(raw)
        skill_pics.append({
            "file": path.name, "bytes": len(raw), "md5": m,
            "w": meta["w"] if meta else None, "h": meta["h"] if meta else None,
            "in_cache": m in cache_names, "in_builtin_dll": m in builtin_md5s,
        })

    drift = [x for x in cache_items if not x["name_is_content_md5"] and x["valid_png"]]
    trailing = [x for x in cache_items if x["valid_png"] and x["trailing_bytes"]]
    broken = [x for x in cache_items if not x["valid_png"]]
    symcache_named = sum(1 for x in symcache_items if x["name_is_content_md5"])
    win_refs = set()
    win_source = set()
    win_blocks = 0
    win_agree = 0
    win_drift = 0
    for w in windows["items"]:
        win_refs.update(w["md5_refs"])
        win_blocks += w["picture_blocks"]
        for p in w["pictures"]:
            if p["source_md5"]:
                win_source.add(p["source_md5"])
            win_agree += bool(p["source_matches_pic_md5"])
            win_drift += bool(p["path_matches_pic_md5"] is False)
    graph_refs = set()
    graph_drift = 0
    for lib in tree["libraries"]:
        for e in lib["entries"]:
            for p in e["windowDocumentPictureLst"]:
                if p["PicMd5"]:
                    graph_refs.add(p["PicMd5"])
                graph_drift += bool(p["path_matches_pic_md5"] is False)
            for s in e["ProjectSymbolLibraryLst"] + e["ListSymbolModel"]:
                if s["PicMd5"]:
                    graph_refs.add(s["PicMd5"])

    dims = Counter((x["w"], x["h"]) for x in builtin)
    shapes = Counter((x.get("visual") or {}).get("shape", "unknown") for x in builtin)
    alphas = Counter((x.get("visual") or {}).get("alpha_class", "unknown") for x in builtin)
    colors = Counter()
    for x in builtin:
        colors.update((x.get("visual") or {}).get("top_colors", []))

    cross = {
        "counts": {
            "builtin_dll_png": len(builtin),
            "cache_top_level": len(cache_items),
            "cache_symbol_preview": len(symcache_items),
            "vector_symbols": vectors["count"],
            "vector_groups": len(vectors["groups"]),
            "graphcache_libraries": len(tree["libraries"]),
            "system_windows": windows["count"],
            "system_window_picture_blocks": win_blocks,
            "skill_pictures": len(skill_pics),
        },
        "builtin_hit_cache": sum(1 for x in builtin if x["in_cache"]),
        "cache_from_builtin": sum(1 for x in cache_items if x["origin"] == "builtin"),
        "cache_runtime_only": sum(1 for x in cache_items if x["origin"] == "runtime"),
        "skill_pictures_hit_cache": sum(1 for x in skill_pics if x["in_cache"]),
        "skill_pictures_hit_dll": sum(1 for x in skill_pics if x["in_builtin_dll"]),
        "graphcache_unique_md5": len(graph_refs),
        "graphcache_md5_hit_cache": len(graph_refs & cache_names),
        "graphcache_picpath_drift": graph_drift,
        "system_window_unique_md5_refs": len(win_refs),
        "system_window_md5_refs_hit_cache": len(win_refs & cache_names),
        "system_window_source_pictures": len(win_source),
        "system_window_source_hit_cache": len(win_source & cache_names),
        "system_window_source_matches_pic_md5": win_agree,
        "system_window_picpath_drift": win_drift,
        "symbol_cache_name_is_content_md5": symcache_named,
        "cache_png_with_trailing_bytes": len(trailing),
        "top_dimensions": [{"w": k[0], "h": k[1], "count": v} for k, v in dims.most_common(20)],
        "shape_counts": dict(shapes), "alpha_counts": dict(alphas),
        "top_colors": [{"color": k, "count": v} for k, v in colors.most_common(20)],
        "skill_pictures": skill_pics,
        "anomalies": [
            {"kind": "cache_key_drift", "count": len(drift),
             "detail": "ImageCache file name differs from the MD5 of its bytes; "
                       "PicMd5 records the source picture, PicPath may name a derived cache file.",
             "samples": [{"name": x["name"], "content_md5": x["content_md5"]} for x in drift[:10]]},
            {"kind": "png_with_trailing_data", "count": len(trailing),
             "detail": "PNG ends at IEND but the cache file carries extra bytes after it; "
                       "the PNG body itself is complete and decodable.",
             "samples": [{"name": x["name"], "png_length": x["png_length"],
                          "trailing_bytes": x["trailing_bytes"]} for x in trailing[:10]]},
            {"kind": "broken_png_fragment", "count": len(broken),
             "detail": "Not a complete PNG (signature plus a filename stub, or broken chunks).",
             "samples": [{"name": x["name"], "bytes": x["bytes"]} for x in broken[:10]]},
            {"kind": "symbol_cache_naming", "count": len(symcache_items) - symcache_named,
             "detail": "SymbolCache PNG names are not the MD5 of their bytes."},
            {"kind": "vector_index_declared_but_missing", "count": len(vectors["missing_files"]),
             "samples": vectors["missing_files"]},
        ],
        "native_acceptance": "unverified",
    }

    payloads = {
        "builtin-bitmaps.json": {
            "schema": SCHEMA, "source_dll": str(dll_path),
            "dll_bytes": len(dll), "dll_sha256": sha256(dll),
            "visual_backend": backend, "count": len(builtin), "items": builtin,
        },
        "cache-images.json": {
            "schema": SCHEMA, "source_cache": str(cache_dir),
            "cache_fingerprint": sha256("\n".join(
                "%s:%s" % (x["name"], x["content_md5"]) for x in cache_items).encode("utf-8")),
            "count": len(cache_items), "symbol_cache_count": len(symcache_items),
            "items": cache_items, "symbol_cache_items": symcache_items,
        },
        "vector-symbols.json": dict(vectors, schema=SCHEMA),
        "library-tree.json": dict(tree, schema=SCHEMA),
        "system-windows.json": dict(windows, schema=SCHEMA),
        "cross-reference.json": dict(cross, schema=SCHEMA),
    }
    sources = _source_hashes(install, cache)
    manifest = {
        "schema": SCHEMA, "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "software": "Haiwell Cloud Scada Designer 3.50.1.19",
        "install_root": str(install), "cache_root": str(cache),
        "visual_backend": backend,
        "native_acceptance": "unverified",
        "boundaries": [
            "Indexes describe real files only; they do not prove Haiwell rendering after paste.",
            "No picture bytes from the software or the user cache are copied into the skill.",
            "PicMd5 is the MD5 of the source picture bytes, not necessarily the ImageCache file name.",
            "Use Shape + <image md5file + href> with three registrations; HWBoard4 cannot show pictures.",
        ],
        "counts": cross["counts"],
        "sources": sources,
        "files": {},
    }
    for name, obj in payloads.items():
        raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        manifest["files"][name] = {"sha256": sha256(raw), "bytes": len(raw),
                                   "records": _record_count(name, obj)}
    payloads["manifest.json"] = manifest
    return payloads


def _record_count(name, obj):
    if name == "builtin-bitmaps.json":
        return obj["count"]
    if name == "cache-images.json":
        return obj["count"] + obj["symbol_cache_count"]
    if name == "vector-symbols.json":
        return obj["count"]
    if name == "library-tree.json":
        return sum(len(x["entries"]) for x in obj["libraries"])
    if name == "system-windows.json":
        return obj["count"]
    if name == "cross-reference.json":
        return len(obj["skill_pictures"])
    return 1


def cmd_scan(args):
    install, cache = discover_roots(args.install_root, args.cache_root)
    out = Path(args.out) if args.out else INDEX_DIR
    payloads = build_payloads(install, cache, with_visual=not args.no_visual)
    for name, obj in payloads.items():
        jdump(out / name, obj)
    print("SCAN_OK %s" % out)
    print("counts %s" % json.dumps(payloads["manifest.json"]["counts"], ensure_ascii=False))
    print("visual_backend %s" % payloads["manifest.json"]["visual_backend"])
    for name, rec in payloads["manifest.json"]["files"].items():
        print("  %-26s records=%-6d bytes=%d" % (name, rec["records"], rec["bytes"]))
    return 0


def _check(checks, cid, ok, detail):
    checks.append({"id": cid, "status": "pass" if ok else "fail", "detail": detail})


def verify_payloads(payloads, install, cache, deep=False, groups=None):
    """Recompute every indexed item against actual files. Returns a per-item check list."""
    want = set(groups) if groups else {"manifest", "builtin", "cache", "vector", "library", "window", "cross"}
    checks = []
    man = payloads["manifest.json"]

    if "manifest" in want:
        for name, rec in man["files"].items():
            raw = json.dumps(payloads[name], ensure_ascii=False,
                             separators=(",", ":")).encode("utf-8")
            _check(checks, "manifest/" + name,
                   sha256(raw) == rec["sha256"] and len(raw) == rec["bytes"],
                   "sha256/bytes of %s" % name)
        for key, rec in man["sources"].items():
            p = Path(key)
            ok = False
            if p.is_file():
                raw = p.read_bytes()
                ok = sha256(raw) == rec["sha256"] and len(raw) == rec["bytes"]
            _check(checks, "source/" + p.name, ok, str(p))

    dll_path = install / "Scada.Develop.Symbol.dll"
    dll = dll_path.read_bytes() if want & {"builtin", "cache", "cross"} else b""
    builtin = payloads["builtin-bitmaps.json"]
    builtin_md5s = {x["md5"] for x in builtin["items"]}

    if "builtin" in want:
        fresh = list(iter_dll_pngs(dll))
        _check(checks, "builtin/count", len(fresh) == builtin["count"],
               "parsed %d, indexed %d" % (len(fresh), builtin["count"]))
        _check(checks, "builtin/dll_sha256", sha256(dll) == builtin["dll_sha256"],
               "symbol DLL sha256")
        Image, _ = _pil_backend()
        cache_names = {x["name"].lower() for x in payloads["cache-images.json"]["items"]}
        for idx, item in enumerate(builtin["items"]):
            blob = dll[item["offset"]:item["offset"] + item["bytes"]]
            meta = png_meta(blob)
            ok = (blob.startswith(PNG_SIG)
                  and hashlib.md5(blob).hexdigest() == item["md5"]
                  and meta is not None
                  and (meta["w"], meta["h"], meta["bit_depth"], meta["color_type"])
                  == (item["w"], item["h"], item["bit_depth"], item["color_type"])
                  and png_walk(blob) == len(blob)
                  and item["in_cache"] == (item["md5"] in cache_names))
            if ok and deep and Image is not None and item.get("visual"):
                ok = visual_features(blob, meta) == item["visual"]
            _check(checks, "builtin/%04d/%s" % (idx, item["md5"][:8]),
                   ok, "offset=%d bytes=%d %dx%d" % (item["offset"], item["bytes"], item["w"], item["h"]))

    cache_dir = cache / "ImageCache"
    if "cache" in want:
        ci = payloads["cache-images.json"]
        names = {x["name"].lower() for x in ci["items"]}
        fp = sha256("\n".join("%s:%s" % (x["name"], x["content_md5"])
                              for x in ci["items"]).encode("utf-8"))
        _check(checks, "cache/fingerprint", fp == ci["cache_fingerprint"], "cache index fingerprint")
        actual = sorted(p.name for p in cache_dir.iterdir() if p.is_file())
        # Set *equality* is not an achievable invariant: ImageCache is the
        # product's own cache and this skill writes every generated symbol into
        # it (see "PNG 同时写进 ~/Documents/Haiwell Scada/Caches/ImageCache" in
        # SKILL.md), so the directory grows every time a project is built and
        # once more whenever the operator opens the Designer. Requiring the
        # snapshot to match exactly turned a normal working machine into a
        # permanent FAIL (2026-11-19: 4843 indexed vs 5796 on disk).
        # What must hold is one-directional: every indexed file is still there
        # and still byte-identical (checked per item below). Extra files are
        # reported as counts, never as a failure - deleting or altering an
        # indexed entry still fails loudly.
        missing = sorted(names - set(actual))
        extra = len(set(actual) - names)
        _check(checks, "cache/count", not missing,
               "indexed %d, present %d, missing %d, new %d "
               "(new files are normal cache growth)"
               % (ci["count"], len(actual), len(missing), extra))
        for item in ci["items"]:
            p = cache_dir / item["name"]
            if not p.is_file():
                _check(checks, "cache/" + item["name"], False, "missing file")
                continue
            data = p.read_bytes()
            md5 = hashlib.md5(data).hexdigest()
            meta = png_meta(data)
            png_len = png_walk(data) if meta else None
            ok = (len(data) == item["bytes"] and md5 == item["content_md5"]
                  and item["name_is_content_md5"] == (md5 == item["name"].lower())
                  and item["origin"] == ("builtin" if md5 in builtin_md5s else "runtime")
                  and item["valid_png"] == bool(meta and png_len is not None)
                  and item["png_length"] == png_len
                  and item["trailing_bytes"] == ((len(data) - png_len) if png_len else None)
                  and (not meta or (meta["w"], meta["h"]) == (item["w"], item["h"])))
            _check(checks, "cache/" + item["name"], ok, "%d bytes" % len(data))
        sci = payloads["cache-images.json"]["symbol_cache_items"]
        sym_dir = cache_dir / "SymbolCache"
        _check(checks, "cache/symbol_count", len(sci) == payloads["cache-images.json"]["symbol_cache_count"]
               and (not sym_dir.is_dir() or len([p for p in sym_dir.iterdir() if p.is_file()]) == len(sci)),
               "symbol preview cache count")
        for item in sci:
            p = sym_dir / item["name"]
            if not p.is_file():
                _check(checks, "cache/symbol/" + item["name"], False, "missing symbol cache file")
                continue
            data = p.read_bytes()
            md5 = hashlib.md5(data).hexdigest()
            meta = png_meta(data)
            png_len = png_walk(data) if meta else None
            ok = (len(data) == item["bytes"] and md5 == item["content_md5"]
                  and item["name_is_content_md5"] == (md5 == item["name"].lower())
                  and item["valid_png"] == bool(meta and png_len is not None)
                  and item["png_length"] == png_len
                  and item["trailing_bytes"] == ((len(data) - png_len) if png_len else None)
                  and (not meta or (meta["w"], meta["h"]) == (item["w"], item["h"])))
            _check(checks, "cache/symbol/" + item["name"], ok, "%d bytes" % len(data))

    if "vector" in want:
        fresh = parse_symbols(install)
        cur = payloads["vector-symbols.json"]
        _check(checks, "vector/count", fresh["count"] == cur["count"],
               "parsed %d, indexed %d" % (fresh["count"], cur["count"]))
        _check(checks, "vector/index", fresh["index_declared"] == cur["index_declared"]
               and fresh["missing_files"] == cur["missing_files"], "index.xml declarations")
        cur_groups = {g["file"]: g for g in cur["groups"]}
        for g in fresh["groups"]:
            c = cur_groups.get(g["file"])
            _check(checks, "vector/group/" + g["file"],
                   bool(c) and c["sha256"] == g["sha256"] and c["root"] == g["root"]
                   and c["symbols"] == g["symbols"], "%d symbols" % len(g["symbols"]))
            if c:
                for s in g["symbols"]:
                    cs = next((x for x in c["symbols"] if x["id"] == s["id"]), None)
                    _check(checks, "vector/symbol/%s" % s["id"], cs == s, str(s.get("title")))

    if "library" in want:
        fresh = parse_graphcache(cache)
        cur = payloads["library-tree.json"]
        _check(checks, "library/indexes", fresh["indexes"] == cur["indexes"], "IMGIndex / SVGIndex trees")
        cur_libs = {x["guid"]: x for x in cur["libraries"]}
        _check(checks, "library/count", len(fresh["libraries"]) == len(cur["libraries"]),
               "parsed %d, indexed %d" % (len(fresh["libraries"]), len(cur["libraries"])))
        for lib in fresh["libraries"]:
            c = cur_libs.get(lib["guid"])
            _check(checks, "library/" + lib["guid"],
                   bool(c) and c["sha256"] == lib["sha256"] and c["entries"] == lib["entries"],
                   "%d entries" % len(lib["entries"]))

    if "window" in want:
        fresh = parse_windows(install)
        cur = payloads["system-windows.json"]
        _check(checks, "window/count", fresh["count"] == cur["count"],
               "parsed %d, indexed %d" % (fresh["count"], cur["count"]))
        cur_items = {x["file"]: x for x in cur["items"]}
        for w in fresh["items"]:
            c = cur_items.get(w["file"])
            _check(checks, "window/" + w["file"], c == w,
                   "%d picture blocks" % w["picture_blocks"])

    if "cross" in want:
        cross = payloads["cross-reference.json"]
        ci = payloads["cache-images.json"]["items"]
        cache_names = {x["name"].lower() for x in ci}
        b = builtin["items"]
        _check(checks, "cross/builtin_hit_cache",
               cross["builtin_hit_cache"] == sum(1 for x in b if x["in_cache"]), "builtin ∩ cache")
        _check(checks, "cross/cache_from_builtin",
               cross["cache_from_builtin"] == sum(1 for x in ci if x["origin"] == "builtin"),
               "cache items from DLL")
        pics = []
        for p in sorted((SKILL / "assets" / "pictures").glob("*.png")):
            raw = p.read_bytes()
            m = hashlib.md5(raw).hexdigest()
            meta = png_meta(raw)
            pics.append({"file": p.name, "bytes": len(raw), "md5": m,
                         "w": meta["w"] if meta else None, "h": meta["h"] if meta else None,
                         "in_cache": m in cache_names, "in_builtin_dll": m in builtin_md5s})
        _check(checks, "cross/skill_pictures", pics == cross["skill_pictures"],
               "%d skill PNG" % len(pics))
        _check(checks, "cross/native_acceptance",
               cross["native_acceptance"] == "unverified"
               and payloads["manifest.json"]["native_acceptance"] == "unverified",
               "acceptance marker")
        drift = [x for x in ci if not x["name_is_content_md5"] and x["valid_png"]]
        trailing = [x for x in ci if x["valid_png"] and x["trailing_bytes"]]
        broken = [x for x in ci if not x["valid_png"]]
        anomalies = {a["kind"]: a["count"] for a in cross["anomalies"]}
        _check(checks, "cross/key_drift", anomalies.get("cache_key_drift") == len(drift),
               "%d cache key drift files" % len(drift))
        _check(checks, "cross/trailing", anomalies.get("png_with_trailing_data") == len(trailing)
               and cross["cache_png_with_trailing_bytes"] == len(trailing),
               "%d PNG with trailing data" % len(trailing))
        _check(checks, "cross/broken", anomalies.get("broken_png_fragment") == len(broken),
               "%d broken PNG fragments" % len(broken))
        sci = payloads["cache-images.json"]["symbol_cache_items"]
        _check(checks, "cross/symbol_naming",
               cross["symbol_cache_name_is_content_md5"]
               == sum(1 for x in sci if x["name_is_content_md5"]),
               "symbol cache naming rule")
        vec = payloads["vector-symbols.json"]
        tree = payloads["library-tree.json"]
        wins = payloads["system-windows.json"]
        counts = {
            "builtin_dll_png": len(b),
            "cache_top_level": len(ci),
            "cache_symbol_preview": len(sci),
            "vector_symbols": vec["count"],
            "vector_groups": len(vec["groups"]),
            "graphcache_libraries": len(tree["libraries"]),
            "system_windows": wins["count"],
            "system_window_picture_blocks": sum(w["picture_blocks"] for w in wins["items"]),
            "skill_pictures": len(pics),
        }
        _check(checks, "cross/counts", cross["counts"] == counts, "all 9 declared counts")
        hits = {
            "builtin_hit_cache": sum(1 for x in b if x["in_cache"]),
            "cache_from_builtin": sum(1 for x in ci if x["origin"] == "builtin"),
            "cache_runtime_only": sum(1 for x in ci if x["origin"] == "runtime"),
            "skill_pictures_hit_cache": sum(1 for x in pics if x["in_cache"]),
            "skill_pictures_hit_dll": sum(1 for x in pics if x["in_builtin_dll"]),
            "cache_png_with_trailing_bytes": sum(
                1 for x in ci if x["valid_png"] and x["trailing_bytes"]),
            "symbol_cache_name_is_content_md5": sum(
                1 for x in sci if x["name_is_content_md5"]),
        }
        _check(checks, "cross/hit_counts",
               all(cross[k] == v for k, v in hits.items()), "declared hit counts")
        win_refs, win_src = set(), set()
        win_blocks = win_agree = win_drift = 0
        for w in wins["items"]:
            win_refs.update(w["md5_refs"])
            win_blocks += w["picture_blocks"]
            for pic in w["pictures"]:
                if pic["source_md5"]:
                    win_src.add(pic["source_md5"])
                win_agree += bool(pic["source_matches_pic_md5"])
                win_drift += bool(pic["path_matches_pic_md5"] is False)
        _check(checks, "cross/window_counts",
               cross["system_window_unique_md5_refs"] == len(win_refs)
               and cross["system_window_md5_refs_hit_cache"] == len(win_refs & cache_names)
               and cross["system_window_source_pictures"] == len(win_src)
               and cross["system_window_source_matches_pic_md5"] == win_agree
               and cross["system_window_picpath_drift"] == win_drift,
               "official window export cross counts")
        graph_refs = set()
        graph_drift = 0
        for lib in tree["libraries"]:
            for e in lib["entries"]:
                for pic in e["windowDocumentPictureLst"]:
                    if pic["PicMd5"]:
                        graph_refs.add(pic["PicMd5"])
                    graph_drift += bool(pic["path_matches_pic_md5"] is False)
                for sym in e["ProjectSymbolLibraryLst"] + e["ListSymbolModel"]:
                    if sym["PicMd5"]:
                        graph_refs.add(sym["PicMd5"])
        _check(checks, "cross/graphcache_counts",
               cross["graphcache_unique_md5"] == len(graph_refs)
               and cross["graphcache_md5_hit_cache"] == len(graph_refs & cache_names)
               and cross["graphcache_picpath_drift"] == graph_drift,
               "GraphCache cross counts")
    return checks


def cmd_verify(args):
    install, cache = discover_roots(args.install_root, args.cache_root)
    index_dir = Path(args.index) if args.index else INDEX_DIR
    payloads = load_index(index_dir)
    checks = verify_payloads(payloads, install, cache, deep=args.deep)
    failed = [c for c in checks if c["status"] == "fail"]
    groups = Counter(c["id"].split("/")[0] for c in checks)
    for g in sorted(groups):
        n = groups[g]
        bad = sum(1 for c in failed if c["id"].startswith(g + "/"))
        print("  %-10s %5d checked, %d failed" % (g, n, bad))
    if args.report:
        Path(args.report).write_text(json.dumps({
            "schema": SCHEMA, "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "total": len(checks), "failed": len(failed),
            "native_acceptance": "unverified", "checks": checks,
        }, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print("  report %s" % args.report)
    if failed:
        for c in failed[:20]:
            print("  [FAIL] %s %s" % (c["id"], c["detail"]))
        print("VERIFY_FAILED %d/%d" % (len(failed), len(checks)))
        return 1
    print("ALL_PASS %d/%d" % (len(checks), len(checks)))
    return 0


def _all_pictures(payloads):
    out = []
    seen = set()
    for x in payloads["builtin-bitmaps.json"]["items"]:
        vis = x.get("visual") or {}
        out.append({"md5": x["md5"], "w": x["w"], "h": x["h"], "bytes": x["bytes"],
                    "origin": "builtin-dll", "in_cache": x["in_cache"],
                    "shape": vis.get("shape"), "alpha_class": vis.get("alpha_class"),
                    "alpha_ratio": vis.get("alpha_ratio"), "top_colors": vis.get("top_colors", [])})
        seen.add(x["md5"])
    for x in payloads["cache-images.json"]["items"]:
        if x["content_md5"] in seen:
            continue
        out.append({"md5": x["content_md5"], "w": x["w"], "h": x["h"], "bytes": x["bytes"],
                    "origin": "runtime-cache", "in_cache": True,
                    "shape": None, "alpha_class": None, "alpha_ratio": None, "top_colors": []})
    return out


def cmd_lookup(args):
    payloads = load_index(Path(args.index) if args.index else INDEX_DIR)
    rows = _all_pictures(payloads)
    if args.md5:
        rows = [r for r in rows if args.md5.lower() in r["md5"]]
    if args.size:
        try:
            w, h = (int(v) for v in args.size.lower().split("x"))
            rows = [r for r in rows if r["w"] == w and r["h"] == h]
        except ValueError:
            print("invalid --size, use WxH")
            return 2
    if args.shape:
        rows = [r for r in rows if r["shape"] == args.shape]
    if args.alpha:
        rows = [r for r in rows if r["alpha_class"] == args.alpha]
    if args.origin:
        rows = [r for r in rows if r["origin"] == args.origin]
    if args.color:
        c = args.color.upper()
        rows = [r for r in rows if c in [x.upper() for x in r["top_colors"]]]
    print("matched %d" % len(rows))
    for r in rows[:args.limit]:
        print("  %s %4dx%-4d %7dB %-13s %-8s %-11s %s" % (
            r["md5"], r["w"] or 0, r["h"] or 0, r["bytes"], r["origin"],
            r["shape"] or "-", r["alpha_class"] or "-", ",".join(r["top_colors"])))
    return 0


def cmd_export(args):
    payloads = load_index(Path(args.index) if args.index else INDEX_DIR)
    md5 = args.md5.lower()
    if not re.fullmatch(r"[0-9a-f]{32}", md5):
        print("invalid md5")
        return 2
    install, cache = discover_roots(args.install_root, args.cache_root)
    blob = None
    source = None
    for item in payloads["builtin-bitmaps.json"]["items"]:
        if item["md5"] == md5:
            dll = (install / "Scada.Develop.Symbol.dll").read_bytes()
            blob = dll[item["offset"]:item["offset"] + item["bytes"]]
            source = "builtin-dll"
            break
    if blob is None:
        cache_dir = cache / "ImageCache"
        direct = cache_dir / md5
        if direct.is_file():
            blob = direct.read_bytes()
            source = "runtime-cache-by-name"
        else:
            for item in payloads["cache-images.json"]["items"]:
                if item["content_md5"] == md5:
                    blob = (cache_dir / item["name"]).read_bytes()
                    source = "runtime-cache-by-content-md5"
                    break
    if blob is None:
        print("md5 not found in built-in library or cache: %s" % md5)
        return 1
    if hashlib.md5(blob).hexdigest() != md5:
        print("exported bytes do not match requested md5")
        return 1
    meta = png_meta(blob)
    png_len = png_walk(blob) if meta else None
    if meta is None or png_len is None:
        print("source is not a complete PNG")
        return 1
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    name = args.name or (md5 + ".png")
    if not name.lower().endswith(".png"):
        name += ".png"
    (out / name).write_bytes(blob)
    notes = [
        "Place the PNG under the project --asset-root; `picture` is relative to that root.",
        "Set rect to the real slot; the suggested rect uses the native pixel size.",
        "control_factory.adapt_board() writes md5file/href and the three registrations.",
        "HWBoard4 cannot display a picture; use Shape.",
    ]
    trailing = len(blob) - png_len
    if trailing:
        notes.append("Cache file has %d trailing bytes after IEND; the PNG body is %d bytes. "
                     "Trim them if a byte-clean PNG is required." % (trailing, png_len))
    receipt = {
        "schema": SCHEMA, "md5": md5, "source": source,
        "bytes": len(blob), "png_length": png_len, "trailing_bytes": trailing,
        "width": meta["w"], "height": meta["h"], "file": name,
        "component": {"type": "Shape", "rect": [0, 0, meta["w"], meta["h"]],
                      "picture": name, "is_part": True, "template": "auto"},
        "notes": notes,
        "native_acceptance": "unverified",
    }
    jdump(out / "picture-library-export.json", receipt)
    print("EXPORT_OK %s (%dx%d, %d bytes, %s)" % (out / name, meta["w"], meta["h"], len(blob), source))
    print("receipt %s" % (out / "picture-library-export.json"))
    return 0


def cmd_vector(args):
    payloads = load_index(Path(args.index) if args.index else INDEX_DIR)
    data = payloads["vector-symbols.json"]
    if args.list or (not args.id and not args.group):
        for g in data["groups"]:
            print("%s  %s  %d symbols" % (g["file"], g["root"].get("text", ""), len(g["symbols"])))
        print("index declares %s; missing files %s" % (data["index_declared"], data["missing_files"]))
        return 0
    found = None
    group_file = None
    for g in data["groups"]:
        if args.group and args.group not in (g["file"], g["file"].replace(".sym", "")):
            continue
        for s in g["symbols"]:
            if not args.id or s["id"] == args.id or s["title"] == args.id:
                found = s
                group_file = g["file"]
                print("  %s | %s | %s | %s" % (s["id"], s["title"], s["title-en"], g["file"]))
    if args.id and found is None:
        print("symbol not found: %s" % args.id)
        return 1
    if args.out and found:
        install, _ = discover_roots(args.install_root, args.cache_root)
        p = install / "Resources" / "ShapeSymbols" / "VectorDiagrams" / group_file
        text = p.read_bytes().decode("utf-8-sig")
        m = re.search(r'<symbol\s+id="%s".*?</symbol>' % re.escape(found["id"]), text, re.S)
        if not m:
            print("symbol XML not found in source file")
            return 1
        Path(args.out).write_text(
            '<?xml version="1.0" encoding="utf-8"?>\n' + m.group(0) + "\n", encoding="utf-8")
        print("VECTOR_EXPORT_OK %s" % args.out)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command")

    p = sub.add_parser("scan", help="rebuild all indexes from real software files")
    p.add_argument("--install-root")
    p.add_argument("--cache-root")
    p.add_argument("--out")
    p.add_argument("--no-visual", action="store_true")
    p.set_defaults(func=cmd_scan)

    p = sub.add_parser("verify", help="recompute every indexed item (fail-closed)")
    p.add_argument("--install-root")
    p.add_argument("--cache-root")
    p.add_argument("--index")
    p.add_argument("--report")
    p.add_argument("--deep", action="store_true", help="also recompute visual descriptors")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("lookup", help="search pictures")
    p.add_argument("--index")
    p.add_argument("--md5")
    p.add_argument("--size", help="WxH, e.g. 300x300")
    p.add_argument("--shape", choices=("icon", "square", "wide", "tall", "box"))
    p.add_argument("--alpha", choices=("opaque", "partial", "transparent"))
    p.add_argument("--origin", choices=("builtin-dll", "runtime-cache"))
    p.add_argument("--color", help="#RRGGBB present in top colors")
    p.add_argument("--limit", type=int, default=20)
    p.set_defaults(func=cmd_lookup)

    p = sub.add_parser("export", help="export one real PNG into a project asset root")
    p.add_argument("--md5", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--name")
    p.add_argument("--index")
    p.add_argument("--install-root")
    p.add_argument("--cache-root")
    p.set_defaults(func=cmd_export)

    p = sub.add_parser("vector", help="list or export vector symbols")
    p.add_argument("--list", action="store_true")
    p.add_argument("--group")
    p.add_argument("--id")
    p.add_argument("--out")
    p.add_argument("--index")
    p.add_argument("--install-root")
    p.add_argument("--cache-root")
    p.set_defaults(func=cmd_vector)

    args = ap.parse_args(argv)
    if not args.command:
        ap.print_help()
        return 2
    try:
        return args.func(args)
    except SourceMissing as exc:
        print("SOURCE_MISSING %s" % exc)
        return 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("ERROR %s: %s" % (type(exc).__name__, exc))
        return 1


if __name__ == "__main__":
    sys.exit(main())
