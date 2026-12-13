#!/usr/bin/env python3
"""Structural audit for Haiwell Scada .hwdev projects.

This tool verifies the file/control contract only. It does not judge visual
design, layout quality, colors, themes, or artwork.

Supported inputs:
  * plain SQLite project (header: "SQLite format 3")
  * encrypted .hwdev (decrypted through scripts/hwdev_crypto.ps1)

Exit codes:
  0  audit passed
  1  audit found structural errors
  2  input/tooling error (cannot decrypt, missing tables, bad arguments)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
sys.dont_write_bytecode = True
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

VAR_PROPS = (
    "RdVar", "WrtVar", "StVar", "LockVar", "SwCtrlVar",
    "LhVar", "CurveVar", "ControlVar", "QueryVar", "HWNumVar", "MinRangeVar", "MaxRangeVar",
)
VAR_IDS = tuple(p + "-id" for p in VAR_PROPS)
# Only WinOpBtn is a page-navigation control.  FunBtn carries system
# functions (login, settings, scripts, ...) whose Fun/Pic fields are not
# page jumps; applying the navigation rule to it rejects valid projects.
NAV_TYPES = ("WinOpBtn",)
OLD_ALARM_TYPES = ("HWAlarmTableControl", "HWAlarmTable")
NEW_ALARM_TYPE = "HWAlarmTableControlNew"
NUMBER_TYPE = "NumShowIput"
MULTI_STATE_TYPES = ("WordLamp", "BitSw", "MutiSw")
FLAT_STATE_TYPES = ("WinOpBtn", "FunBtn", "BitLamp", "BitSw", "MutiSw", "WordLamp")
OPAQUE_TYPES = ("HWAlarmTableControlNew", "BarChart", "PieChart", "HwTrendCurve")
NUM_MASK_RE = re.compile(r"^-?8+(?:\.8+)?$")
HEAD_PLAIN = b"SQLite format 3\x00"

# A page whose name says "alarm" must show the real alarm table.  Drawing
# alarm rows with pictures and text blocks produces a screen that looks
# right but has no data behind it, so it is treated as a build error.
ALARM_PAGE_HINTS = ("报警", "報警", "alarm")
ALARM_PAGE_EXCLUDE = ("设置", "設定", "参数", "參數", "config", "setting")


def is_alarm_display_page(name):
    low = str(name or "").lower()
    if not any(h in low for h in ALARM_PAGE_HINTS):
        return False
    return not any(x in low for x in ALARM_PAGE_EXCLUDE)

ATTR_RE = re.compile(r'([A-Za-z0-9_:\-]+)="([^"]*)"')


def env_value(name):
    """Return a non-empty environment value, or None.

    Other agents often clear optional overrides with ``NAME=`` instead of
    removing them.  Passing that empty string to CreateProcess produces
    WinError 87, so treat it exactly like an unset variable.
    """
    value = os.environ.get(name)
    if value is None:
        return None
    value = value.strip()
    return value or None


def attrs(head: str) -> dict[str, str]:
    return dict(ATTR_RE.findall(head))


def _g_depth_scan(doc: str, start: int) -> int:
    depth = 0
    i = start
    n = len(doc)
    while i < n:
        a = doc.find("<", i)
        if a < 0:
            return n
        if doc.startswith("<!--", a):
            e = doc.find("-->", a)
            if e < 0:
                return n
            i = e + 3
            continue
        if doc.startswith("<?", a) or doc.startswith("<!", a):
            e = doc.find(">", a)
            if e < 0:
                return n
            i = e + 1
            continue
        m = re.match(r"</?g\b", doc[a:])
        if not m:
            e = doc.find(">", a)
            if e < 0:
                return n
            i = e + 1
            continue
        e = doc.find(">", a)
        if e < 0:
            return n
        if doc.startswith("</", a):
            depth -= 1
        elif not doc[a:e].rstrip().endswith("/"):
            depth += 1
        i = e + 1
        if depth == 0:
            return i
    return n


def top_fragments(doc: str):
    """Yield (head, fragment) for top-level symbolic <g> elements."""
    out = []
    i = 0
    n = len(doc)
    while True:
        m = re.search(r'<g\s[^>]*\bhwkey="[^"]*"[^>]*>', doc[i:])
        if not m:
            break
        start = i + m.start()
        head_end = doc.find(">", start)
        if head_end < 0:
            break
        end = _g_depth_scan(doc, start)
        out.append((doc[start:head_end + 1], doc[start:end]))
        i = max(end, start + 1)
    return out


def all_fragments(doc: str):
    out = []
    i = 0
    while True:
        m = re.search(r'<g\s[^>]*\bsym-type="[^"]*"[^>]*>', doc[i:])
        if not m:
            break
        start = i + m.start()
        head_end = doc.find(">", start)
        if head_end < 0:
            break
        end = _g_depth_scan(doc, start)
        out.append((doc[start:head_end + 1], doc[start:end]))
        i = max(end, start + 1)
    return out


def json_obj(value, label, errors, hwkey="", warnings=None):
    if value is None or str(value).strip() == "":
        return None
    try:
        obj = json.loads(value)
    except Exception as exc:
        errors.append(f"{hwkey} {label}: invalid JSON ({exc})")
        return None
    if isinstance(obj, str):
        errors.append(f"{hwkey} {label}: JSON scalar string, expected object/array")
        return None
    return obj


def mask_for(int_num: int, decimals: int) -> str:
    int_num = max(1, int(int_num))
    if decimals <= 0:
        return "8" * int_num
    if int_num <= 1:
        return "8." + ("8" * decimals)
    return ("8" * (int_num - 1)) + "." + ("8" * decimals)

def image_cache_dir(conn=None) -> Path:
    """Return the explicit cache, or infer a consistent generated one.

    A build run may set HAIWELL_IMAGECACHE to a custom directory while the
    later audit runs in a separate shell without that variable.  Inferring
    the cache from the project's own existing picture paths keeps the
    audit portable.  Stale paths from another machine fail later because
    their files are absent, so those are not accepted.
    """
    value = os.environ.get("HAIWELL_IMAGECACHE")
    if value:
        return Path(value)
    if conn is not None:
        paths = []
        try:
            rows = conn.execute(
                "SELECT PicMd5, PicPath FROM windowDocumentPicture")
            for md5, raw in rows:
                if not md5 or not raw:
                    continue
                p = Path(str(raw))
                if p.name.lower() != str(md5).lower():
                    continue
                if p.is_file():
                    paths.append(p)
        except sqlite3.Error:
            paths = []
        if paths:
            parents = {str(p.parent.resolve()).lower() for p in paths}
            if len(parents) == 1:
                return paths[0].parent
    return Path(os.environ.get("USERPROFILE") or Path.home()) / \
        "Documents" / "Haiwell Scada" / "Caches" / "ImageCache"


def _same_path(a, b) -> bool:
    try:
        return os.path.normcase(os.path.abspath(str(a))) == \
            os.path.normcase(os.path.abspath(str(b)))
    except Exception:
        return False


def check_image_paths(conn: sqlite3.Connection, errors, warnings):
    """Require every absolute ImageCache reference to use this machine."""
    cache = image_cache_dir(conn)
    bad = []
    for pic_id, md5, path in conn.execute(
            "SELECT ID, PicMd5, PicPath FROM windowDocumentPicture"):
        if not md5:
            continue
        expected = cache / str(md5).lower()
        if path and not _same_path(path, expected):
            bad.append(("windowDocumentPicture.PicPath", pic_id, str(path)))

    for wid, bg in conn.execute(
            "SELECT ID, CanvasBackground FROM window "
            "WHERE CanvasBackground IS NOT NULL AND CanvasBackground <> ''"):
        text = str(bg)
        if "ImageCache" not in text:
            continue
        m = re.search(r"([0-9a-fA-F]{32})\s*$", text)
        if not m:
            continue
        expected = cache / m.group(1).lower()
        if not _same_path(text, expected):
            bad.append(("window.CanvasBackground", wid, text))

    for wid, doc, runtime in conn.execute(
            "SELECT ID, Document, RuntimeDocument FROM windowDocument"):
        for field, text in (("Document", doc), ("RuntimeDocument", runtime)):
            if not text or "ImageCache" not in text:
                continue
            for href, md5 in re.findall(
                    r'([A-Za-z]:[^"<>]*?ImageCache[\\/]+([0-9a-fA-F]{32}))',
                    text):
                expected = cache / md5.lower()
                if not _same_path(href, expected):
                    bad.append(("windowDocument." + field, wid, href))

    if bad:
        sample = "; ".join("%s[%s]=%s" % (t, i, p[:120])
                          for t, i, p in bad[:5])
        errors.append(
            "%d image path(s) point outside the current ImageCache (%s); %s"
            % (len(bad), cache, sample))
    return len(bad)

def find_crypto_script() -> Path:
    here = Path(__file__).resolve().parent
    p = here / "hwdev_crypto.ps1"
    if p.is_file():
        return p
    raise FileNotFoundError(f"missing crypto helper: {p}")


def powershell_command() -> str:
    """Locate a PowerShell that can launch the 32-bit crypto helper.

    Relying on PATH is not portable: a clean agent environment may have a
    minimal PATH or a different shell wrapper.  Prefer the explicit
    override, then the standard 32-bit Windows PowerShell, then the PATH
    lookup as a final fallback.
    """
    explicit = env_value("HAIWELL_POWERSHELL")
    if explicit:
        return explicit
    windir = env_value("WINDIR") or r"C:\Windows"
    candidates = [
        Path(windir) / "SysWOW64" / "WindowsPowerShell" / "v1.0" /
        "powershell.exe",
        Path(windir) / "System32" / "WindowsPowerShell" / "v1.0" /
        "powershell.exe",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return "powershell.exe"


def decrypt_to_temp(hwdev: Path) -> Path:
    script = find_crypto_script()
    fd, tmp_name = tempfile.mkstemp(prefix="hwdev_audit_", suffix=".sqlite")
    os.close(fd)
    os.unlink(tmp_name)
    tmp = Path(tmp_name)
    ps = powershell_command()
    cmd = [
        ps, "-NoProfile", "-ExecutionPolicy", "Bypass",
        "-File", str(script),
        "-Mode", "dec",
        "-InPath", str(hwdev),
        "-OutPath", str(tmp),
    ]
    prop = env_value("HAIWELL_SQLITE_DLL")
    if prop:
        cmd.extend(["-ProviderPath", prop])
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.stdout:
        for line in proc.stdout.splitlines():
            if line.startswith(("DONE ", "TABLE-FAIL", "OBJ-FAIL")):
                print("  [crypto] " + line, file=sys.stderr)
    if proc.returncode != 0 or not tmp.is_file():
        msg = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"decrypt failed ({proc.returncode}): {msg[-1200:]}")
    return tmp


def schema_tables(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}


def attr_number(head: str, name: str, default=0.0) -> float:
    try:
        return float(attrs(head).get(name, default) or default)
    except (TypeError, ValueError):
        return float(default)


def matrix3(head: str):
    m = re.search(r'transform="matrix\(([^"]*)\)"', head)
    if not m:
        return None
    try:
        parts = [float(x) for x in re.split(r"[,\s]+", m.group(1).strip()) if x]
    except ValueError:
        return None
    return parts if len(parts) == 6 else None


def element_box(head: str, frag: str):
    """Estimate a control box in document coordinates.

    Designer documents use matrix(a,0,0,d,e,f) with a local 100x100 canvas.
    TxtBlock uses an identity matrix and stores its real box on textBlock.
    Runtime documents use position* plus absolute inner boxes.
    """
    a = attrs(head)
    px = a.get("positionLeft")
    py = a.get("positionTop")
    pw = a.get("positionWidth")
    ph = a.get("positionHeight")
    if px is not None and py is not None and pw is not None and ph is not None:
        try:
            return (float(px), float(py), float(px) + float(pw),
                    float(py) + float(ph))
        except ValueError:
            return None
    mat = matrix3(head)
    if not mat:
        return None
    sx, sy, tx, ty = abs(mat[0]), abs(mat[3]), mat[4], mat[5]
    if a.get("sym-type") == "TxtBlock":
        tb = re.search(r'<textBlock\b[^>]*>', frag)
        if tb:
            t = attrs(tb.group(0))
            if t.get("x") not in (None, "") and t.get("y") not in (None, ""):
                try:
                    x, y = float(t["x"]), float(t["y"])
                    w = float(t.get("width") or 0)
                    h = float(t.get("height") or 0)
                    return (x, y, x + w, y + h)
                except ValueError:
                    pass
        w = float(a.get("MultiLangWidth") or 100)
        h = float(a.get("MultiLangHeight") or 100)
    elif a.get("sym-type") == "HWCursor12":
        rect = re.search(r'<rect\b[^>]*>', frag)
        if not rect:
            return None
        w, h = (attr_number(rect.group(0), key) for key in ("width", "height"))
    else:
        w = h = 100.0
        mm = re.search(r'<image\b[^>]*localid="si"[^>]*>', frag)
        if not mm:
            mm = re.search(r'<textBlock\b[^>]*localid="(?:st|at)"[^>]*>', frag)
        if mm:
            t = attrs(mm.group(0))
            try:
                w = float(t.get("width") or 100)
                h = float(t.get("height") or 100)
            except ValueError:
                pass
    return (tx, ty, tx + sx * w, ty + sy * h)


def check_runtime_geometry(wid, rt, errors):
    """Reject runtime documents whose control layers do not follow the box.

    Every non-opaque runtime control stores positionLeft/Top/Width/Height
    on its root <g>, and repeats the absolute box on every image and
    textBlock layer.  If only the root is fixed and the layers stay at
    their local (0,0), the runtime paints all state artwork in the
    top-left corner -- the classic "everything piled at the left" defect.
    """
    checked = 0
    misplaced = []
    for head, frag in top_fragments(rt):
        a = attrs(head)
        if a.get("sym-type") in OPAQUE_TYPES:
            continue
        try:
            x = float(a.get("positionLeft"))
            y = float(a.get("positionTop"))
            w = float(a.get("positionWidth"))
            h = float(a.get("positionHeight"))
        except (TypeError, ValueError):
            continue
        drawing_layers = r"<(?:image|textBlock|rect)\b[^>]*>" if a.get("sym-type") == "HWCursor12" else r"<(?:image|textBlock)\b[^>]*>"
        for m in re.finditer(drawing_layers, frag):
            tag = m.group(0)
            b = attrs(tag)
            if not all(k in b for k in ("x", "y", "width", "height")):
                continue
            checked += 1
            try:
                dx = abs(float(b["x"]) - x)
                dy = abs(float(b["y"]) - y)
                dw = abs(float(b["width"]) - w)
                dh = abs(float(b["height"]) - h)
            except ValueError:
                continue
            if dx > 1.0 or dy > 1.0 or dw > 1.0 or dh > 1.0:
                misplaced.append((a.get("id") or "?", b.get("localid") or "?"))
    if misplaced:
        sample = ", ".join("%s/%s" % item for item in misplaced[:6])
        errors.append(
            "window %s: %d runtime layer(s) do not match the root box "
            "(%s); simulation will stack them at the left/top"
            % (wid, len(misplaced), sample))
    return checked, len(misplaced)


def audit(conn: sqlite3.Connection, *, binding_policy="unbound",
          require_new_alarm=True, expect_page_ids=None,
          require_types=None, max_pages_outside=0, enforce_named_alarm=True):
    errors: list[str] = []
    warnings: list[str] = []
    stats: dict = {}

    tables = schema_tables(conn)
    needed = ["project", "window", "windowDocument", "ProjectSymbol",
              "ProjectSymbolText", "ProjectSymbolGroupLibrary",
              "ProjectSymbolLibrary", "windowDocumentPicture"]
    missing = [t for t in needed if t not in tables]
    if missing:
        return {"errors": [f"missing tables: {', '.join(missing)}"],
                "warnings": warnings, "stats": stats}

    if "haiwell" in tables:
        n = conn.execute('SELECT COUNT(*) FROM "haiwell"').fetchone()[0]
        stats["haiwell_rows"] = n
        if n < 1:
            errors.append("haiwell table is empty")

    project = conn.execute("SELECT * FROM project LIMIT 1").fetchone()
    if project is None:
        errors.append("project table has no row")
        pcols = []
    else:
        pcols = [d[0] for d in conn.execute("SELECT * FROM project LIMIT 0").description]
        prow = dict(zip(pcols, project))
        stats["project"] = {k: prow.get(k) for k in
                            ("Name", "Width", "Height", "ScreenSize",
                             "StartWindowId", "IsCompiled")}

    wins = [dict(zip([d[0] for d in conn.execute(
        "SELECT * FROM window LIMIT 0").description], r))
        for r in conn.execute("SELECT * FROM window ORDER BY ID")]
    user = [w for w in wins if (w.get("HwSys") or 0) != 1]
    system = [w for w in wins if (w.get("HwSys") or 0) == 1]
    stats["windows_total"] = len(wins)
    stats["user_pages"] = len(user)
    stats["system_pages"] = len(system)
    stats["user_ids"] = [w.get("ID") for w in user]
    if not user:
        errors.append("no user pages")
    if not system:
        warnings.append("no system pages (HwSys=1); official bases normally require them")

    if expect_page_ids is not None:
        got = [int(w["ID"]) for w in user]
        if got != list(expect_page_ids):
            errors.append(f"user page ids {got} != expected {list(expect_page_ids)}")
        if project is not None:
            start = dict(zip(pcols, project)).get("StartWindowId")
            if got and int(start or -1) != got[0]:
                errors.append(f"StartWindowId {start} != first user page {got[0]}")

    if project is not None:
        prow = dict(zip(pcols, project))
        start = prow.get("StartWindowId")
        ids = {str(w.get("ID")) for w in wins}
        if start is None or str(start) not in ids:
            errors.append(f"StartWindowId {start} does not exist")

    docs = {}
    for r in conn.execute("SELECT ID,Document,RuntimeDocument FROM windowDocument"):
        docs[str(r[0])] = (r[1] or "", r[2] or "")

    for w in wins:
        wid = str(w.get("ID"))
        doc, rt = docs.get(wid, ("", ""))
        if not doc:
            errors.append(f"window {wid} has empty Document")
            continue
        if not rt:
            errors.append(f"window {wid} has empty RuntimeDocument")
        try:
            parse_xml_text(doc)
        except Exception as exc:
            errors.append(f"window {wid} Document is not valid XML: {exc}")
        if rt:
            try:
                parse_xml_text(rt)
            except Exception as exc:
                errors.append(f"window {wid} RuntimeDocument is not valid XML: {exc}")

    sym_rows = list(conn.execute("SELECT * FROM ProjectSymbol"))
    scols = [d[0] for d in conn.execute("SELECT * FROM ProjectSymbol LIMIT 0").description]
    syms = {}
    for r in sym_rows:
        row = dict(zip(scols, r))
        hk = row.get("Hwkey") or ""
        if not hk:
            errors.append(f"ProjectSymbol {row.get('ID')} has empty Hwkey")
            continue
        if hk in syms:
            errors.append(f"duplicate ProjectSymbol.Hwkey {hk}")
        syms[hk] = row

    texts = defaultdict(list)
    for r in conn.execute("SELECT * FROM ProjectSymbolText ORDER BY ID"):
        row = dict(zip([d[0] for d in conn.execute(
            "SELECT * FROM ProjectSymbolText LIMIT 0").description], r))
        texts[row.get("Hwkey") or ""].append(row)

    for hk in texts:
        if hk and hk not in syms:
            errors.append(f"ProjectSymbolText.Hwkey has no ProjectSymbol: {hk}")

    group_rows = defaultdict(list)
    gcols = [d[0] for d in conn.execute(
        "SELECT * FROM ProjectSymbolGroupLibrary LIMIT 0").description]
    for r in conn.execute("SELECT * FROM ProjectSymbolGroupLibrary"):
        row = dict(zip(gcols, r))
        group_rows[row.get("SymbolGroupId") or ""].append(row)

    lib_pictures = {}
    for r in conn.execute("SELECT SymbolId,PicMd5 FROM ProjectSymbolLibrary"):
        lib_pictures[str(r[0] or "")] = (r[1] or "").lower()

    picture_md5 = set()
    for r in conn.execute("SELECT PicMd5 FROM windowDocumentPicture"):
        picture_md5.add(str(r[0] or "").lower())

    check_image_paths(conn, errors, warnings)

    # ProjectSymbolGroupLibrary has no WinId column. Haiwell stores one
    # duplicate group row per distinct page that uses the group, so the
    # required row count is the number of distinct WinId values per group.
    need = Counter(s.get("SymbolGroupId") or "" for s in syms.values()
                   if s.get("SymbolGroupId"))
    page_sets = defaultdict(set)
    for s in syms.values():
        gid = s.get("SymbolGroupId") or ""
        if gid:
            page_sets[gid].add(str(s.get("WinId") or ""))
    have = Counter(g.get("SymbolGroupId") or ""
                   for rows in group_rows.values() for g in rows)
    for gid in sorted(need):
        want_rows = len(page_sets[gid])
        if have.get(gid, 0) != want_rows:
            errors.append(
                f"group {gid}: {have.get(gid, 0)} library rows for "
                f"{want_rows} distinct page(s)")

    seen_ids = {}
    total_controls = 0
    type_counts = Counter()
    outside = []
    alarm_new = []
    alarm_old = []
    runtime_layers = 0
    runtime_misplaced = 0

    for w in user:
        wid = str(w.get("ID"))
        doc, rt = docs.get(wid, ("", ""))
        if not doc:
            continue
        if rt:
            layers, bad = check_runtime_geometry(wid, rt, errors)
            runtime_layers += layers
            runtime_misplaced += bad
        page_w = float(w.get("Width") or 0)
        page_h = float(w.get("Height") or 0)
        page_types = Counter()
        for head, frag in top_fragments(doc):
            a = attrs(head)
            typ = a.get("sym-type") or ""
            hk = a.get("hwkey") or ""
            cid = a.get("id") or ""
            if not hk or not cid:
                errors.append(f"page {wid}: control without id/hwkey ({typ})")
                continue
            total_controls += 1
            type_counts[typ] += 1
            page_types[typ] += 1
            if not hk.startswith(cid + "_"):
                errors.append(f"page {wid}: hwkey {hk} does not start with id {cid}_")
            if hk in seen_ids:
                errors.append(f"duplicate hwkey {hk}")
            seen_ids[hk] = wid
            if hk not in syms:
                errors.append(f"page {wid}: {hk} has no ProjectSymbol")
            else:
                s = syms[hk]
                if (s.get("Name") or "") != typ:
                    errors.append(f"{hk}: ProjectSymbol.Name {s.get('Name')} != sym-type {typ}")
                if str(s.get("WinId") or "") != wid:
                    errors.append(f"{hk}: ProjectSymbol.WinId {s.get('WinId')} != page {wid}")
            prefix = "Cursor12" if typ == "HWCursor12" else typ
            if not hk.startswith(prefix + "_"):
                errors.append(f"page {wid}: hwkey {hk} does not start with {prefix}_")

            # binding policy
            for k, v in a.items():
                if k in VAR_PROPS and binding_policy == "unbound" and v not in ("", "null"):
                    errors.append(f"{hk}: bound variable {k}={v!r}")
                if k in VAR_IDS and binding_policy == "unbound" and v not in ("", "null"):
                    errors.append(f"{hk}: residual variable id {k}={v!r}")
            if binding_policy == "unbound":
                srow = syms.get(hk)
                if srow:
                    su = srow.get("SymbolVariableUsing")
                    if su is not None and str(su).strip() not in ("", "[]", "null"):
                        errors.append(f"{hk}: SymbolVariableUsing not empty")

            # navigation
            if typ in NAV_TYPES:
                if a.get("Fun") != "show_spef_pic":
                    errors.append(f"{hk}: navigation Fun={a.get('Fun')!r}, expected show_spef_pic")
                if a.get("SubPic", "") != "":
                    errors.append(f"{hk}: navigation SubPic={a.get('SubPic')!r}, expected empty")
                target = a.get("Pic") or ""
                names = {w2.get("Name") for w2 in user}
                if target not in names:
                    errors.append(f"{hk}: navigation target page {target!r} does not exist")
                pid = a.get("Pic-id") or ""
                ids = {str(w2.get("ID")) for w2 in wins}
                if pid and pid not in ids:
                    errors.append(f"{hk}: navigation Pic-id {pid!r} does not exist")

            if typ == NEW_ALARM_TYPE:
                alarm_new.append(hk)
            if typ in OLD_ALARM_TYPES:
                alarm_old.append(hk)

            if typ == NUMBER_TYPE:
                check_number(hk, a, frag, syms.get(hk), texts.get(hk, []),
                             errors, warnings)
            if typ == "WordLamp":
                check_wordlamp(hk, a, frag, syms.get(hk), texts.get(hk, []),
                               group_rows, lib_pictures, picture_md5, errors)
            if typ in ("BitSw", "MutiSw"):
                check_switch(hk, a, syms.get(hk), texts.get(hk, []),
                             group_rows, lib_pictures, picture_md5, errors)
            if typ in FLAT_STATE_TYPES:
                for tr in texts.get(hk, []):
                    if tr.get("TextLocalId") != "st":
                        continue
                    cfg = json_obj(tr.get("ContentConfig"), "ProjectSymbolText.ContentConfig",
                                   errors, hk, warnings)
                    if isinstance(cfg, dict) and cfg:
                        if all(isinstance(v, dict) and ("zh_0" in v or "single" in v)
                               for v in cfg.values()):
                            errors.append(f"{hk}: TextLocalId=st stores nested language objects; expected flat state map")

            box = element_box(head, frag)
            if box and page_w > 0 and page_h > 0:
                if (box[0] < -1 or box[1] < -1 or
                        box[2] > page_w + 1 or box[3] > page_h + 1):
                    outside.append((wid, typ, hk, tuple(round(v, 1) for v in box)))

        pname = str(w.get("Name") or "")
        if enforce_named_alarm and is_alarm_display_page(pname) and not page_types.get(NEW_ALARM_TYPE):
            errors.append(
                f"page {wid} {pname}: alarm page has no {NEW_ALARM_TYPE}; "
                f"picture/text fake alarms are not allowed")

    # alarm
    stats["alarm_new"] = len(alarm_new)
    stats["alarm_old"] = len(alarm_old)
    if require_new_alarm:
        if len(alarm_new) != 1:
            errors.append(f"expected exactly one {NEW_ALARM_TYPE}, found {len(alarm_new)}")
    if alarm_old:
        errors.append(f"legacy alarm table present: {', '.join(alarm_old)}")

    if outside:
        warnings.append(f"{len(outside)} control box(es) outside page bounds")
        if max_pages_outside is not None and len(outside) > max_pages_outside:
            for wid, typ, hk, box in outside[:20]:
                errors.append(f"page {wid}: {hk} outside canvas at {box}")

    stats["controls"] = total_controls
    stats["types"] = dict(type_counts)
    stats["symbols"] = len(syms)
    stats["text_rows"] = sum(len(v) for v in texts.values())
    stats["pictures"] = len(picture_md5)
    stats["runtime_layers"] = runtime_layers
    stats["runtime_misplaced"] = runtime_misplaced

    if require_types:
        for typ in require_types:
            if type_counts.get(typ, 0) < 1:
                errors.append(f"required control type missing: {typ}")

    return {"errors": errors, "warnings": warnings, "stats": stats}

def check_number(hk, a, frag, sym, text_rows, errors, warnings):
    if sym is None:
        return
    try:
        stct = int(float(a.get("StCt") or 1))
    except ValueError:
        stct = 1
    int_num = int(attr_number(a, "IntNum", 3))
    decimals = int(attr_number(a, "DcmPls", 0))
    expected_mask = mask_for(int_num, decimals)
    try:
        state_count = int(float(sym.get("StateCount") or 0))
    except (TypeError, ValueError):
        state_count = 0
    if state_count != 2:
        errors.append(f"{hk}: NumShowIput StateCount={state_count}, official shape requires 2")
    if str(sym.get("IsSingle")) != "0":
        errors.append(f"{hk}: NumShowIput IsSingle={sym.get('IsSingle')!r}, expected 0")
    cfg = json_obj(sym.get("SymbolStateTextConfig"),
                   "SymbolStateTextConfig", errors, hk, warnings)
    if not isinstance(cfg, dict):
        errors.append(f"{hk}: NumShowIput missing state text config")
    else:
        if set(cfg.keys()) != {"0", "1"}:
            errors.append(f"{hk}: NumShowIput state text keys {sorted(cfg)} != ['0','1']")
        for st, obj in cfg.items():
            if not isinstance(obj, dict):
                errors.append(f"{hk}: state {st} text config is not an object")
                continue
            for lang in ("single", "zh_0", "en_0"):
                if not isinstance(obj.get(lang), dict):
                    errors.append(f"{hk}: state {st} missing {lang} font object")
                else:
                    t = obj[lang].get("t")
                    if t not in (None, "") and not NUM_MASK_RE.match(str(t)):
                        errors.append(f"{hk}: state {st} {lang} placeholder {t!r} is not an all-8 mask")
    md5cfg = json_obj(sym.get("SymbolStateMd5Config"), "SymbolStateMd5Config",
                      errors, hk, warnings)
    if isinstance(md5cfg, dict) and not md5cfg:
        errors.append(f"{hk}: NumShowIput has empty SymbolStateMd5Config")
    if not text_rows:
        errors.append(f"{hk}: NumShowIput has no ProjectSymbolText rows")
    langs = set()
    for tr in text_rows:
        langs.add(tr.get("Language"))
        if tr.get("Name") != "Font":
            errors.append(f"{hk}: NumShowIput text Name={tr.get('Name')!r}, expected Font")
        if tr.get("TextLocalId") is not None:
            errors.append(f"{hk}: NumShowIput TextLocalId={tr.get('TextLocalId')!r}, expected NULL")
        cfg2 = json_obj(tr.get("ContentConfig"), "ProjectSymbolText.ContentConfig",
                        errors, hk, warnings)
        if isinstance(cfg2, dict):
            t = cfg2.get("t")
            if t is not None and str(t) not in ("", expected_mask) and not NUM_MASK_RE.match(str(t)):
                errors.append(f"{hk}: text placeholder {t!r} is not mask {expected_mask!r}")
    if not {"zh_0", "en_0"}.issubset(langs):
        errors.append(f"{hk}: NumShowIput languages {sorted(langs)} missing zh_0/en_0")
    mm = re.search(r'<textBlock\b[^>]*>(.*?)</textBlock>', frag, re.S)
    if mm:
        visible = re.sub(r"<[^>]+>", "", mm.group(1)).strip()
        if visible and not NUM_MASK_RE.match(visible):
            errors.append(f"{hk}: visible numeric text {visible!r} is not an all-8 mask")


def check_wordlamp(hk, a, frag, sym, text_rows, group_rows,
                   lib_pictures, picture_md5, errors):
    if sym is None:
        return
    try:
        n_frag = int(float(a.get("StCt") or 0))
        n_state = int(float(sym.get("StateCount") or 0))
    except (TypeError, ValueError):
        n_frag = n_state = 0
    if n_state < 2:
        errors.append(f"{hk}: WordLamp StateCount={n_state}, expected >= 2")
    if n_frag and n_state and n_frag != n_state:
        errors.append(f"{hk}: WordLamp fragment StCt={n_frag} != StateCount={n_state}")
    n = n_state or n_frag
    gid = sym.get("SymbolGroupId") or ""
    rows = group_rows.get(gid, [])
    if not rows:
        errors.append(f"{hk}: WordLamp group {gid!r} missing from ProjectSymbolGroupLibrary")
    for grow in rows:
        cfg = json_obj(grow.get("GroupConfig"), "GroupConfig", errors, hk)
        if not isinstance(cfg, dict):
            continue
        if n and len(cfg) != n:
            errors.append(f"{hk}: WordLamp group has {len(cfg)} states, expected {n}")
        ids = [str(v) for v in cfg.values()]
        if len(ids) != len(set(ids)):
            errors.append(f"{hk}: WordLamp group reuses a SymbolId")
        md5s = []
        for state, sid in cfg.items():
            if sid == "NoDisplay":
                continue
            if sid not in lib_pictures:
                errors.append(f"{hk}: WordLamp state {state} SymbolId {sid} missing from ProjectSymbolLibrary")
                continue
            md5 = lib_pictures[sid]
            if not md5:
                errors.append(f"{hk}: WordLamp state {state} has no PicMd5")
                continue
            md5s.append(md5)
            if md5 not in picture_md5:
                errors.append(f"{hk}: WordLamp state {state} picture {md5} missing from windowDocumentPicture")
        if len(md5s) != len(set(md5s)):
            errors.append(f"{hk}: WordLamp states share duplicate artwork")
    md5cfg = json_obj(sym.get("SymbolStateMd5Config"), "SymbolStateMd5Config", errors, hk)
    if isinstance(md5cfg, dict):
        if n and len(md5cfg) != n:
            errors.append(f"{hk}: WordLamp SymbolStateMd5Config has {len(md5cfg)} states, expected {n}")
        for st, md5 in md5cfg.items():
            if str(md5).lower() not in picture_md5:
                errors.append(f"{hk}: WordLamp md5 {md5} missing from windowDocumentPicture")
    stc = json_obj(sym.get("SymbolStateTextConfig"), "SymbolStateTextConfig", errors, hk)
    if isinstance(stc, dict) and n and len(stc) != n:
        errors.append(f"{hk}: WordLamp text states {len(stc)} != {n}")
    if not text_rows:
        errors.append(f"{hk}: WordLamp has no ProjectSymbolText rows")
    for tr in text_rows:
        if tr.get("TextLocalId") != "st":
            errors.append(f"{hk}: WordLamp TextLocalId={tr.get('TextLocalId')!r}, expected st")
            continue
        cfg = json_obj(tr.get("ContentConfig"), "ProjectSymbolText.ContentConfig", errors, hk)
        if isinstance(cfg, dict) and n and len(cfg) != n:
            errors.append(f"{hk}: WordLamp text config has {len(cfg)} states, expected {n}")


def check_switch(hk, a, sym, text_rows, group_rows, lib_pictures,
                 picture_md5, errors):
    if sym is None:
        return
    try:
        n_frag = int(float(a.get("StCt") or 0))
        n_state = int(float(sym.get("StateCount") or 0))
    except (TypeError, ValueError):
        n_frag = n_state = 0
    if n_state and n_frag and n_frag != n_state:
        errors.append(f"{hk}: switch fragment StCt={n_frag} != StateCount={n_state}")
    n = n_state or n_frag
    gid = sym.get("SymbolGroupId") or ""
    for grow in group_rows.get(gid, []):
        cfg = json_obj(grow.get("GroupConfig"), "GroupConfig", errors, hk)
        if isinstance(cfg, dict) and n and len(cfg) != n:
            errors.append(f"{hk}: switch group has {len(cfg)} states, expected {n}")
    md5cfg = json_obj(sym.get("SymbolStateMd5Config"), "SymbolStateMd5Config", errors, hk)
    if isinstance(md5cfg, dict):
        vals = [str(v).lower() for v in md5cfg.values() if v]
        if n and len(md5cfg) != n:
            errors.append(f"{hk}: switch SymbolStateMd5Config has {len(md5cfg)} states, expected {n}")
        if n > 1 and len(vals) != len(set(vals)):
            errors.append(f"{hk}: switch states share duplicate artwork")
        for md5 in vals:
            if md5 not in picture_md5:
                errors.append(f"{hk}: switch md5 {md5} missing from windowDocumentPicture")
    for tr in text_rows:
        if tr.get("TextLocalId") != "st":
            continue
        cfg = json_obj(tr.get("ContentConfig"), "ProjectSymbolText.ContentConfig", errors, hk)
        if isinstance(cfg, dict) and n and len(cfg) != n:
            errors.append(f"{hk}: switch text config has {len(cfg)} states, expected {n}")


def parse_xml_text(text: str):
    """Parse an SVG string whose declaration may say UTF-16 while SQLite
    has already decoded it to a Python str (or vice versa)."""
    body = re.sub(r"^\s*<\?xml[^>]*\?>", "", text or "", count=1)
    return ET.fromstring(body.encode("utf-8"))


def load(path: Path):
    with path.open("rb") as fh:
        head = fh.read(16)
    if head.startswith(HEAD_PLAIN):
        return sqlite3.connect(path), None
    tmp = decrypt_to_temp(path)
    return sqlite3.connect(tmp), tmp


def render_text(result, source):
    lines = [f"== {source}", f"   encrypted={result.get('stats',).get('encrypted')}"]
    st = result.get("stats") or {}
    if st:
        lines.append("   stats: " + json.dumps(st, ensure_ascii=False, default=str))
    lines.append(f"   errors={len(result.get('errors', []))} warnings={len(result.get('warnings', []))}")
    for w in result.get("warnings", [])[:30]:
        lines.append("   WARN " + w)
    for e in result.get("errors", [])[:200]:
        lines.append("   ERR  " + e)
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Audit Haiwell .hwdev structural contract")
    ap.add_argument("--input", required=True, help="plain .sqlite or encrypted .hwdev")
    ap.add_argument("--binding-policy", choices=("unbound", "allow"), default="unbound")
    ap.add_argument("--require-new-alarm", action="store_true")
    ap.add_argument("--expect-page-ids", default="")
    ap.add_argument("--require-types", default="")
    ap.add_argument("--max-pages-outside", type=int, default=0)
    ap.add_argument("--json-out", default="")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    src = Path(args.input).resolve()
    if not src.is_file():
        print(f"input not found: {src}", file=sys.stderr)
        return 2
    expect_ids = None
    if args.expect_page_ids.strip():
        expect_ids = [int(x.strip()) for x in args.expect_page_ids.split(",") if x.strip()]
    require_types = [x.strip() for x in args.require_types.split(",") if x.strip()]

    conn = None
    tmp = None
    try:
        conn, tmp = load(src)
        conn.row_factory = sqlite3.Row
        result = audit(
            conn,
            binding_policy=args.binding_policy,
            require_new_alarm=args.require_new_alarm,
            expect_page_ids=expect_ids,
            require_types=require_types,
            max_pages_outside=args.max_pages_outside,
        )
        with src.open("rb") as fh:
            head = fh.read(16)
        result.setdefault("stats", {})["encrypted"] = not head.startswith(HEAD_PLAIN)
        result["input"] = str(src)
        if args.json_out:
            Path(args.json_out).write_text(
                json.dumps(result, ensure_ascii=False, indent=2, default=str),
                encoding="utf-8")
        if not args.quiet:
            print(render_text(result, src))
        return 0 if not result["errors"] else 1
    except Exception as exc:
        print(f"AUDIT ERROR: {exc}", file=sys.stderr)
        return 2
    finally:
        if conn is not None:
            conn.close()
        if tmp is not None:
            try:
                Path(tmp).unlink()
            except OSError:
                pass


if __name__ == "__main__":
    sys.exit(main())

