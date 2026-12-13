#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""hwgen - reliable Haiwell Scada3 project generator (clone based).

Design rules learned from the failed attempts
---------------------------------------------
1. Never hand-compose control markup.  A control lives in four places:
   window.Document / ProjectSymbol / ProjectSymbolText / group library.
   We clone all of them from a real official project in one step.
2. A control with ``StCt="2"`` needs ``SymbolStateTextConfig`` keys
   "0" and "1" *and* ProjectSymbolText rows whose ContentConfig has the
   same keys.  Missing them makes the designer throw
       Cannot access child value on Newtonsoft.Json.Linq.JValue
   in RunStatePictureTextDictionary.LoadProjectText (verified in log).
3. Every <image md5file=...> must resolve to ImageCache/<md5> and to a
   windowDocumentPicture row whose PicMd5 equals md5(SourcePicture).
4. .hwdev is SQLCipher with a fixed password; it can be written offline
   through the vendor's System.Data.SQLite.dll from a 32-bit process.

Commands
--------
    python hwgen.py build   --name Demo --out out/Demo.sqlite
    python hwgen.py package --in out/Demo.sqlite --out out/Demo.hwdev
    python hwgen.py verify  --in out/Demo.hwdev
    python hwgen.py demo    --name Demo --out-dir out
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
sys.dont_write_bytecode = True
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
ASSET_DIR = os.path.join(SKILL_ROOT, "assets")
REF_DIR = os.environ.get("HAIWELL_REF_DIR") or ASSET_DIR


def _ref_path(name):
    """Return a bundled reference path, or an explicit override."""
    return os.path.join(REF_DIR, name)


DEFAULT_REF = _ref_path("reference.sqlite")
CACHE = os.environ.get("HAIWELL_IMAGECACHE") or os.path.join(
    os.environ.get("USERPROFILE") or os.path.expanduser("~"),
    "Documents", "Haiwell Scada", "Caches", "ImageCache")
PS32 = os.environ.get("HAIWELL_POWERSHELL") or os.path.join(
    os.environ.get("WINDIR", r"C:\Windows"),
    "SysWOW64", "WindowsPowerShell", "v1.0", "powershell.exe")
CRYPT_PS1 = os.path.join(HERE, "hwdev_crypto.ps1")

# local drawing space of a cloned control, before its matrix()
BASE = {
    "text": (1.0, 1.0),
    "shape": (100.0, 100.0),
    "lamp": (100.0, 100.0),
    "switch": (100.0, 100.0),
    "mutisw": (100.0, 100.0),
    "wordlamp": (100.0, 100.0),
    "number": (100.0, 100.0),
    "input": (100.0, 100.0),
    "txtshow": (100.0, 100.0),
    "date": (163.0, 42.0),
    "clock": (255.0, 50.0),
    "nav": (100.0, 100.0),
    "func": (100.0, 100.0),
    "image": (256.0, 192.0),
    "alarmtable": (731.0, 415.0),
    "barchart": (340.0, 220.0),
    "piechart": (180.0, 180.0),
    "trend": (500.0, 460.0),
}

SYMTYPE = {
    "input": "NumInput",
    "text": "TxtBlock",
    "shape": "Shape",
    "lamp": "BitLamp",
    "switch": "BitSw",
    "mutisw": "MutiSw",
    "wordlamp": "WordLamp",
    "number": "NumShowIput",
    "txtshow": "TxtShowIput",
    "date": "HWDate",
    "clock": "HWClock4",
    "nav": "WinOpBtn",
    "func": "FunBtn",
    "image": "HWBoard4",
    "alarmtable": "HWAlarmTableControlNew",
    "barchart": "BarChart",
    "piechart": "PieChart",
    "trend": "HwTrendCurve",
}

# Only the page-navigation control may carry a binding (in fact it carries
# none either - it jumps by window id).  Every other control must stay
# unbound: empty variable attribute and no "<Prop>-id" attribute at all,
# which is exactly how official unbound controls are stored.
NAV_KINDS = ("nav",)

VAR_PROPS = ("RdVar", "WrtVar", "StVar", "LockVar", "SwCtrlVar",
             "LhVar", "CurveVar", "ControlVar", "QueryVar")



class GenError(RuntimeError):
    pass


# ------------------------------------------------------------------ utils
def fmt(v):
    f = float(v)
    if abs(f - round(f)) < 1e-9:
        return str(int(round(f)))
    return ("%.6f" % f).rstrip("0").rstrip(".")


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def md5b(b):
    return hashlib.md5(b).hexdigest()


def mix_hex(c1, c2, k):
    """Blend two "#rrggbb" colours; used for pressed-state artwork."""
    def parse(v):
        h = str(v or "#888888").lstrip("#")
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        try:
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
        except Exception:
            return (136, 136, 136)
    a, b = parse(c1), parse(c2)
    k = max(0.0, min(1.0, float(k)))
    return "#%02X%02X%02X" % tuple(
        int(a[i] + (b[i] - a[i]) * k) for i in range(3))


def attr(head, name):
    m = re.search(r'\b' + re.escape(name) + r'="([^"]*)"', head)
    return m.group(1) if m else None


def set_attr(text, name, value):
    pat = r'\b' + re.escape(name) + r'="[^"]*"'
    rep = '%s="%s"' % (name, value)
    if re.search(pat, text):
        return re.sub(pat, lambda _m: rep, text)
    return text


def drop_attr(text, name):
    return re.sub(r'\s+' + re.escape(name) + r'="[^"]*"', "", text)


def top_g_fragments(doc):
    """[(head, fragment)] for every top-level <g ...> element of an SVG."""
    out, i, n = [], 0, len(doc)
    while True:
        j = doc.find("<g ", i)
        if j < 0:
            break
        head_end = doc.find(">", j)
        if head_end < 0:
            break
        depth, k = 0, j
        while k < n:
            a = doc.find("<", k)
            if a < 0:
                k = n
                break
            if doc.startswith("<!--", a):
                k = doc.find("-->", a) + 3
                continue
            if doc.startswith("<?", a) or doc.startswith("<!", a):
                k = doc.find(">", a) + 1
                continue
            m = re.match(r"</?g\b", doc[a:])
            if m:
                e = doc.find(">", a)
                if doc.startswith("</", a):
                    depth -= 1
                elif doc[e - 1] != "/":
                    depth += 1
                k = e + 1
                if depth == 0:
                    break
            else:
                k = doc.find(">", a) + 1
        out.append((doc[j:head_end + 1], doc[j:k]))
        i = k
    return out


def all_g_fragments(doc):
    """[(head, fragment)] for every <g sym-type=...> at any nesting depth."""
    out = []
    n = len(doc)
    i = 0
    while True:
        m = re.search(r'<g\s[^>]*\bsym-type="', doc[i:])
        if not m:
            break
        start = i + m.start()
        head_end = doc.find(">", start)
        if head_end < 0:
            break
        depth, k = 0, start
        while k < n:
            a = doc.find("<", k)
            if a < 0:
                k = n
                break
            if doc.startswith("<!--", a):
                k = doc.find("-->", a) + 3
                continue
            mm = re.match(r"</?g\b", doc[a:])
            if mm:
                e = doc.find(">", a)
                if doc.startswith("</", a):
                    depth -= 1
                elif doc[e - 1] != "/":
                    depth += 1
                k = e + 1
                if depth == 0:
                    break
            else:
                k = doc.find(">", a) + 1
        out.append((doc[start:head_end + 1], doc[start:k]))
        i = k
    return out


def copy_png(src):
    """Copy a PNG into ImageCache keyed by its md5 and return (md5, bytes)."""
    with open(src, "rb") as f:
        data = f.read()
    md5 = md5b(data)
    os.makedirs(CACHE, exist_ok=True)
    dst = os.path.join(CACHE, md5)
    if not os.path.isfile(dst):
        with open(dst, "wb") as f:
            f.write(data)
    return md5, data


def ensure_cache(md5, data):
    os.makedirs(CACHE, exist_ok=True)
    dst = os.path.join(CACHE, md5)
    if not os.path.isfile(dst):
        with open(dst, "wb") as f:
            f.write(data)
    return dst

# ---------------------------------------------------------------- reference
DEFAULT_REFS = [DEFAULT_REF]
PACK_DB = DEFAULT_REF


class Reference:
    """Complete, official control definitions gathered from several projects.

    A control is only usable when its *whole* record set is present:
    the SVG fragment (windowDocument), the ProjectSymbol row, the
    ProjectSymbolText rows and - for multi-state controls - the group
    library rows.  Everything below copies those records verbatim.
    """

    def __init__(self, db_paths=None):
        if db_paths is None:
            db_paths = [PACK_DB] if os.path.isfile(PACK_DB) else DEFAULT_REFS
        if isinstance(db_paths, str):
            db_paths = [db_paths]
        self.paths = [p for p in db_paths if p and os.path.isfile(p)]
        if not self.paths:
            raise GenError("no reference database found (looked for %s)"
                           % PACK_DB)
        self.conns = []
        for p in self.paths:
            c = sqlite3.connect(p)
            c.row_factory = sqlite3.Row
            self.conns.append(c)
        self.templates = {}
        self.groups = {}
        self.library = {}
        self.source_of = {}
        self._collect_alarm_real()
        self._collect()
        missing = sorted({SYMTYPE[k] for k in SYMTYPE
                          if SYMTYPE[k] not in self.templates})
        if missing:
            raise GenError("reference is missing control templates: %s"
                           % ", ".join(missing))

    # -- helpers ------------------------------------------------------
    @staticmethod
    def _rows(conn, sql, args=()):
        return [dict(r) for r in conn.execute(sql, args).fetchall()]

    def _add_template(self, sym, frag, head, prow, texts, conn):
        if sym in self.templates:
            return
        hwkey = prow["Hwkey"]
        self.templates[sym] = {
            "fragment": frag,
            "head": head,
            "symbol": dict(prow),
            "texts": texts,
        }
        self.source_of[sym] = conn
        # multi-state: remember the group library + its per-state symbols
        gid = prow.get("SymbolGroupId")
        if gid:
            g = conn.execute(
                "SELECT * FROM ProjectSymbolGroupLibrary WHERE SymbolGroupId=?",
                (gid,)).fetchone()
            if g:
                self.groups.setdefault(gid, dict(g))
                cfg = g["GroupConfig"]
                try:
                    wanted = list(json.loads(cfg).values())
                except Exception:
                    wanted = []
                for sid in wanted:
                    if not sid or sid == "NoDisplay":
                        continue
                    if sid in self.library:
                        continue
                    it = conn.execute(
                        "SELECT * FROM ProjectSymbolLibrary WHERE SymbolId=?",
                        (sid,)).fetchone()
                    if it:
                        self.library[sid] = dict(it)

    def _doc_template(self, conn, sym, head, frag, hwkey):
        """Build a template straight from the document.

        Charts (BarChart / PieChart / alarm table) and the nested editable
        numeric input have no ProjectSymbol row in official projects - the
        designer stores them only inside the page document.  Synthesising
        the symbol row from the fragment keeps the clone path identical.
        """
        prow = conn.execute("SELECT * FROM ProjectSymbol WHERE Hwkey=?",
                            (hwkey,)).fetchone()
        if prow is not None:
            row = dict(prow)
        else:
            stct = attr(head, "StCt") or "0"
            row = {
                "HwSys": None, "SymbolName": attr(head, "id") or sym,
                "Name": sym, "Memo": None, "ClassifyId": "0",
                "Hwkey": hwkey, "WinId": None, "SymbolGroupId": None,
                "SymbolGroupDisplayConfig": None,
                "SymbolStateMd5Config": None,
                "SymbolStateTextConfig": None, "StateValueConfig": None,
                "IsSingle": "0", "DefaultGroupId": None,
                "StateCount": "0" if stct in ("", "0") else stct,
                "PropertyValue": None, "CollectionContent": None,
                "SymbolVariableUsing": None,
                "SymbolOperateDescribe": None, "IsPublicWindow": "0",
            }
        texts = self._rows(
            conn,
            "SELECT * FROM ProjectSymbolText WHERE Hwkey=? ORDER BY ID",
            (hwkey,))
        self.templates[sym] = {
            "fragment": frag, "head": head, "symbol": row, "texts": texts,
        }

    def _remember_group(self, conn, prow):
        gid = (prow or {}).get("SymbolGroupId")
        if not gid or gid in self.groups:
            return
        g = conn.execute(
            "SELECT * FROM ProjectSymbolGroupLibrary WHERE SymbolGroupId=?",
            (gid,)).fetchone()
        if not g:
            return
        self.groups[gid] = dict(g)
        try:
            wanted = list(json.loads(g["GroupConfig"]).values())
        except Exception:
            wanted = []
        for sid in wanted:
            if not sid or sid == "NoDisplay" or sid in self.library:
                continue
            it = conn.execute(
                "SELECT * FROM ProjectSymbolLibrary WHERE SymbolId=?",
                (sid,)).fetchone()
            if it:
                self.library[sid] = dict(it)

    def _collect_alarm_real(self):
        """Take the *new* alarm table from a real designer-authored project.

        alarm_real.sqlite comes from a project where the user dragged the
        "alarm table - new" control out of the gallery, so its window
        fragment plus ProjectSymbol row carry the full property set the
        designer needs (NewHWAlarmContent / HwTableStyle / per-column text
        config). Only this one control is taken from there; collecting the
        whole project would override the other verified templates.
        """
        for conn in list(self.conns):
            rows = conn.execute(
                "SELECT * FROM ProjectSymbol WHERE Name=?",
                ("HWAlarmTableControlNew",)).fetchall()
            for prow in rows:
                row = dict(prow)
                wid = row.get("WinId")
                hwkey = row.get("Hwkey")
                if wid is None or not hwkey:
                    continue
                doc = conn.execute(
                    "SELECT Document FROM windowDocument WHERE ID=?",
                    (wid,)).fetchone()
                if not doc or not doc[0]:
                    continue
                hit = None
                for h, fr in all_g_fragments(doc[0]):
                    if attr(h, "hwkey") == hwkey:
                        hit = (h, fr)
                        break
                if hit is None:
                    continue
                self.templates["HWAlarmTableControlNew"] = {
                    "fragment": hit[1], "head": hit[0], "symbol": row,
                    "texts": self._rows(
                        conn,
                        "SELECT * FROM ProjectSymbolText WHERE Hwkey=? "
                        "ORDER BY ID", (hwkey,)),
                }
                self.groups.clear()
                self.library.clear()
                return

    def _collect(self):
        wanted = set(SYMTYPE.values())
        for conn in self.conns:
            for prow in self._rows(conn, "SELECT * FROM ProjectSymbol"):
                sym = prow.get("Name")
                if not sym or sym in self.templates:
                    continue
                hwkey = prow.get("Hwkey")
                wid = prow.get("WinId")
                if wid is None:
                    continue
                doc = conn.execute(
                    "SELECT Document FROM windowDocument WHERE ID=?",
                    (wid,)).fetchone()
                if not doc or not doc[0]:
                    continue
                hit = None
                for h, fr in all_g_fragments(doc[0]):
                    if attr(h, "hwkey") == hwkey:
                        hit = (h, fr)
                        break
                if hit is None:
                    continue
                self.templates[sym] = {
                    "fragment": hit[1], "head": hit[0],
                    "symbol": dict(prow),
                    "texts": self._rows(
                        conn,
                        "SELECT * FROM ProjectSymbolText WHERE Hwkey=? "
                        "ORDER BY ID", (hwkey,)),
                }
                self._remember_group(conn, prow)

            # second pass: controls that only exist inside page documents
            for rec in self._rows(
                    conn, "SELECT ID, Document FROM windowDocument"):
                doc = rec["Document"]
                if not doc:
                    continue
                for head, frag in all_g_fragments(doc):
                    st = attr(head, "sym-type")
                    if not st or st not in wanted:
                        continue
                    key = st
                    if st == "NumShowIput" and attr(head, "IsIput") == "true":
                        key = "NumInput"
                    if key in self.templates:
                        continue
                    self._doc_template(conn, key, head, frag,
                                       attr(head, "hwkey"))
                    self._remember_group(conn,
                                         self.templates[key]["symbol"])

    # -- public -------------------------------------------------------
    def tpl(self, kind):
        t = self.templates.get(SYMTYPE[kind])
        if t is None:
            raise GenError("no template for %s" % kind)
        return t

    def has(self, kind):
        return SYMTYPE[kind] in self.templates

    def group(self, gid):
        return self.groups.get(gid)

    def state_symbol(self, sid):
        return self.library.get(sid)

    def defs_block(self):
        for conn in self.conns:
            for (doc,) in conn.execute("SELECT Document FROM windowDocument"):
                if not doc:
                    continue
                m = re.search(r"<defs>.*?</defs>", doc, re.S)
                if m:
                    return m.group(0)
        return ""

    def canvas_color(self):
        for conn in self.conns:
            row = conn.execute(
                "SELECT CanvasColor FROM window WHERE ID=1").fetchone()
            if row and row[0]:
                return row[0]
        return "#14181D"

    def close(self):
        for c in self.conns:
            try:
                c.close()
            except Exception:
                pass


# ---------------------------------------------------------------- geometry
def _set_textbox(frag, w, h):
    def rep(mm):
        tail = re.sub(r'\s+width="[^"]*"', "", mm.group(1))
        tail = re.sub(r'\s+height="[^"]*"', "", tail)
        return '<textBlock%s width="%s" height="%s"' % (
            tail, fmt(w), fmt(h))
    return re.sub(r'<textBlock([^>]*?)\s+width="[^"]*"\s+height="[^"]*"',
                  rep, frag)


def _set_font(frag, size):
    frag = re.sub(r'(<textBlock\b[^>]*?\bfont-size=")[\d.]+(")',
                  lambda m: m.group(1) + fmt(size) + m.group(2), frag)
    frag = re.sub(r'(<textBlock\b[^>]*?\bsh=")[\d.]+(")',
                  lambda m: m.group(1) + fmt(size * 1.3334) + m.group(2), frag)
    return frag


def _set_text(frag, value):
    return re.sub(r'(<textBlock\b[^>]*>)[^<]*(</textBlock>)',
                  lambda m: m.group(1) + esc(value) + m.group(2),
                  frag, count=1)


def _set_fill(frag, color):
    return re.sub(r'(<rect\b[^>]*?\bfill=")[^"]*(")',
                  lambda m: m.group(1) + color + m.group(2), frag, count=1)


def _luminance(value):
    v = (value or "").lstrip("#")
    try:
        r, g, b = int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16)
    except Exception:
        return 0.0
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255.0


def card_png(w, h, base="#1B2330", radius=14, border="#33404E",
             highlight=True):
    """平面卡片：纯色面 + 1px 发丝边 + 顶部 1px 提亮；整页面板走渐变底。"""
    from PIL import Image, ImageDraw
    light = _luminance(base) > 0.62
    wash = (radius == 0 and h >= 380)
    w = max(2, int(round(w)))
    h = max(2, int(round(h)))
    sc = 2
    W, H = w * sc, h * sc
    r = max(0, int(round(radius * sc)))
    body = _rgb(base)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))

    if wash:
        bot = tuple(int(v * 0.94) for v in body)
        grad = Image.new("RGBA", (W, H))
        gd = ImageDraw.Draw(grad)
        for y in range(H):
            k = y / float(max(1, H - 1))
            gd.line([(0, y), (W, y)],
                    fill=tuple(int(body[i] + (bot[i] - body[i]) * k) for i in range(3)) + (255,))
        img.paste(grad, (0, 0))
        return _png_bytes(img.resize((w, h), Image.LANCZOS))

    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, W - 1, H - 1], r, fill=body + (255,))
    if light and str(border).upper() in ("#33404E", "#D8E4EF"):
        border = "#D3E0EC"
    d.rounded_rectangle([0, 0, W - 1, H - 1], r,
                        outline=_rgb(border) + (255,), width=max(1, sc))
    if highlight:
        d.line([(r + sc, sc), (W - r - sc, sc)],
               fill=(255, 255, 255, 120 if light else 60), width=sc)
    return _png_bytes(img.resize((w, h), Image.LANCZOS))


def _rgb(hexstr):
    h = str(hexstr or "#888888").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return (136, 136, 136)


def _mix(c1, c2, k):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * k) for i in range(3))


def _png_bytes(img):
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def lamp_png(w, h, on, color="#3EC38A"):
    """Bit lamp: dark bezel when off, glowing disc when on."""
    from PIL import Image, ImageDraw
    w = max(4, int(round(w)))
    h = max(4, int(round(h)))
    scale = 3
    W, H = w * scale, h * scale
    cx, cy = W / 2.0, H / 2.0
    R = min(W, H) * 0.47
    c = _rgb(color)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if on:
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        for i in range(16, 0, -1):
            k = i / 16.0
            rr = R * (1.0 + 0.6 * k)
            gd.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                       fill=c + (int(40 * (1 - k) ** 2),))
        img = Image.alpha_composite(img, glow)
        d = ImageDraw.Draw(img)
        d.ellipse([cx - R, cy - R, cx + R, cy + R], fill=c + (255,))
        hi = _mix(c, (255, 255, 255), 0.6)
        d.ellipse([cx - R * 0.62, cy - R * 0.74, cx - R * 0.06,
                   cy - R * 0.18], fill=hi + (160,))
    else:
        d = ImageDraw.Draw(img)
        d.ellipse([cx - R, cy - R, cx + R, cy + R], fill=(38, 46, 60, 255))
        d.ellipse([cx - R, cy - R, cx + R, cy + R],
                  outline=_mix(c, (0, 0, 0), 0.55) + (255,),
                  width=max(2, int(scale * 1.4)))
        d.ellipse([cx - R * 0.58, cy - R * 0.68, cx - R * 0.1,
                   cy - R * 0.2], fill=(255, 255, 255, 24))
    return _png_bytes(img.resize((w, h), Image.LANCZOS))


def switch_png(w, h, on, accent="#3EC38A"):
    """Bit switch: pill track with a knob sitting left (off) / right (on)."""
    from PIL import Image, ImageDraw
    w = max(10, int(round(w)))
    h = max(8, int(round(h)))
    scale = 4
    W, H = w * scale, h * scale
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = max(1, int(H * 0.05))
    radius = (H - 2 * pad) // 2
    tr = _rgb(accent)
    track = _mix(tr, (0, 0, 0), 0.1) if on else (44, 52, 68)
    d.rounded_rectangle([pad, pad, W - 1 - pad, H - 1 - pad], radius,
                        fill=track + (255,))
    if on:
        d.rounded_rectangle([pad, pad, W - 1 - pad, H - 1 - pad], radius,
                            outline=_mix(tr, (255, 255, 255), 0.3) + (255,),
                            width=max(1, scale // 2))
    kr = radius - max(1, int(scale * 1.1))
    if kr < 2:
        kr = max(1, radius - 1)
    cy = H // 2
    cx = (W - pad - kr - pad) if on else (pad + kr + pad)
    cx = max(pad + kr, min(W - pad - kr, cx))
    d.ellipse([cx - kr, cy - kr, cx + kr, cy + kr], fill=(250, 252, 255, 255))
    d.ellipse([cx - kr, cy - kr, cx + kr, cy + kr],
              outline=(0, 0, 0, 45), width=max(1, scale // 3))
    return _png_bytes(img.resize((w, h), Image.LANCZOS))


ICON_NAMES = ("overview", "control", "param", "io", "alarm", "maint",
              "drop", "flask", "wind", "chart")


def _icon(d, cx, cy, size, name, color, lw):
    """Draw one navigation glyph with plain vector primitives.

    Everything is generated here at runtime - no bitmap asset from the
    skill pack and no image model is involved.  Coordinates live in a
    24x24 design grid scaled by ``u``.
    """
    u = size / 24.0

    def R(x, y, w, h, r=0, fill=None, outline=None, width=1):
        d.rounded_rectangle([cx + (x - 12) * u, cy + (y - 12) * u,
                             cx + (x - 12 + w) * u, cy + (y - 12 + h) * u],
                            radius=int(round(r * u)), fill=fill,
                            outline=outline, width=width)

    def L(x1, y1, x2, y2, w=1.8, col=None):
        d.line([cx + (x1 - 12) * u, cy + (y1 - 12) * u,
                cx + (x2 - 12) * u, cy + (y2 - 12) * u],
               fill=col or color, width=max(1, int(round(w * u))))

    def E(x, y, w, h, col=None):
        d.ellipse([cx + (x - 12) * u, cy + (y - 12) * u,
                   cx + (x - 12 + w) * u, cy + (y - 12 + h) * u],
                  fill=col or color)

    if name == "overview":
        # 四宫格仪表盘：一格实心表示当前焦点
        for gx, gy in ((3, 3), (13, 3), (3, 13), (13, 13)):
            R(gx, gy, 8, 8, 1.6, outline=color, width=lw)
        R(3, 3, 8, 8, 1.6, fill=color)
    elif name == "control":
        # 三路推子：轨道 + 不同位置的滑钮
        for i, kx in enumerate((6, 13, 17)):
            y = 4.5 + i * 7.5
            L(3, y, 21, y, 1.4)
            E(kx - 2.2, y - 2.4, 4.4, 4.8)
    elif name == "param":
        # 齿轮：外齿 + 内孔
        for ang in range(0, 360, 60):
            import math
            a = math.radians(ang)
            gx = 12 + 8.6 * math.cos(a) - 1.7
            gy = 12 + 8.6 * math.sin(a) - 1.7
            R(gx, gy, 3.4, 3.4, 0.8, fill=color)
        d.ellipse([cx - 6.2 * u, cy - 6.2 * u, cx + 6.2 * u, cy + 6.2 * u],
                  outline=color, width=lw)
        d.ellipse([cx - 2.6 * u, cy - 2.6 * u, cx + 2.6 * u, cy + 2.6 * u],
                  fill=color)
    elif name == "io":
        # 端口：本体 + 四个引脚 + 中心点
        R(6, 6, 12, 12, 2, outline=color, width=lw)
        for px in (9, 13):
            L(px, 2, px, 6, 1.6)
            L(px, 22, px, 18, 1.6)
            L(2, px, 6, px, 1.6)
            L(22, px, 18, px, 1.6)
        E(10.4, 10.4, 3.2, 3.2)
    elif name == "alarm":
        # 警示三角 + 感叹号
        L(12, 3, 21.4, 20, 1.9, color)
        L(21.4, 20, 2.6, 20, 1.9, color)
        L(2.6, 20, 12, 3, 1.9, color)
        L(12, 8.6, 12, 14.2, 2.0, color)
        E(11.1, 16.2, 1.9, 1.9)
    elif name == "drop":
        # 水滴：尖顶 + 圆腹
        import math
        pts = []
        for i in range(61):
            a = math.radians(-150 + i * 300 / 60.0)
            pts.append((cx + (5.6 * math.cos(a)) * u,
                        cy + (5.6 * math.sin(a)) * u + 3.4 * u))
        d.polygon([(cx, cy - 9.4 * u),
                   (cx - 5.4 * u, cy + 2.2 * u),
                   (cx + 5.4 * u, cy + 2.2 * u)], fill=color)
        d.ellipse([cx - 5.5 * u, cy - 2.6 * u, cx + 5.5 * u, cy + 8.4 * u],
                  fill=color)
        d.ellipse([cx - 3.4 * u, cy + 1.4 * u, cx - 0.6 * u, cy + 4.6 * u],
                  fill=(255, 255, 255, 130))
    elif name == "flask":
        # 锥形瓶：瓶颈 + 瓶身 + 液面
        R(9.4, 2.6, 5.2, 5.0, 0.6, outline=color, width=lw)
        d.polygon([(cx + (7.2 - 12) * u, cy + (7.4 - 12) * u),
                   (cx + (16.8 - 12) * u, cy + (7.4 - 12) * u),
                   (cx + (20.6 - 12) * u, cy + (20.6 - 12) * u),
                   (cx + (3.4 - 12) * u, cy + (20.6 - 12) * u)],
                  outline=color, width=lw)
        d.polygon([(cx + (5.4 - 12) * u, cy + (17.6 - 12) * u),
                   (cx + (18.6 - 12) * u, cy + (17.6 - 12) * u),
                   (cx + (19.9 - 12) * u, cy + (19.9 - 12) * u),
                   (cx + (4.1 - 12) * u, cy + (19.9 - 12) * u)],
                  fill=color)
    elif name == "wind":
        # 气流：三条长短弧线
        for yy, x2, st, en in ((7.5, 20.5, 190, 20), (12.0, 22.0, 190, 10),
                               (16.5, 18.5, 190, 30)):
            d.arc([cx + (3 - 12) * u, cy + (yy - 12 - 3.2) * u,
                   cx + (x2 - 12) * u, cy + (yy - 12 + 3.2) * u],
                  start=st, end=en, fill=color, width=max(1, int(1.8 * u)))
            L(x2 - 1.2, yy, x2, yy, 1.8, color)
    elif name == "maint":
        # 扳手：斜柄 + 开口头
        import math
        a = math.radians(45)
        hx, hy = 12, 12
        L(hx - 8.2 * math.cos(a), hy + 8.2 * math.sin(a),
          hx + 3.0 * math.cos(a), hy - 3.0 * math.sin(a), 3.4, color)
        hcx = 12 + 6.6 * math.cos(a)
        hcy = 12 - 6.6 * math.sin(a)
        d.arc([cx + (hcx - 12 - 5.2) * u, cy + (hcy - 12 - 5.2) * u,
               cx + (hcx - 12 + 5.2) * u, cy + (hcy - 12 + 5.2) * u],
              start=110, end=340, fill=color, width=max(2, int(round(2.6 * u))))
    elif name == "drop":
        # 水滴：尖顶 + 圆腹 + 高光
        d.polygon([(cx, cy - 9.4 * u),
                   (cx - 5.4 * u, cy + 2.2 * u),
                   (cx + 5.4 * u, cy + 2.2 * u)], fill=color)
        d.ellipse([cx - 5.5 * u, cy - 2.6 * u, cx + 5.5 * u, cy + 8.4 * u],
                  fill=color)
        d.ellipse([cx - 3.4 * u, cy + 1.4 * u, cx - 0.6 * u, cy + 4.6 * u],
                  fill=(255, 255, 255, 130))
    elif name == "flask":
        # 锥形瓶：瓶颈 + 瓶身 + 液面
        R(9.4, 2.6, 5.2, 5.0, 0.6, outline=color, width=lw)
        d.polygon([(cx + (7.2 - 12) * u, cy + (7.4 - 12) * u),
                   (cx + (16.8 - 12) * u, cy + (7.4 - 12) * u),
                   (cx + (20.6 - 12) * u, cy + (20.6 - 12) * u),
                   (cx + (3.4 - 12) * u, cy + (20.6 - 12) * u)],
                  outline=color, width=lw)
        d.polygon([(cx + (5.4 - 12) * u, cy + (17.6 - 12) * u),
                   (cx + (18.6 - 12) * u, cy + (17.6 - 12) * u),
                   (cx + (19.9 - 12) * u, cy + (19.9 - 12) * u),
                   (cx + (4.1 - 12) * u, cy + (19.9 - 12) * u)],
                  fill=color)
    elif name == "wind":
        # 气流：三条长短弧线
        for yy, x2, st, en in ((7.5, 20.5, 190, 20), (12.0, 22.0, 190, 10),
                               (16.5, 18.5, 190, 30)):
            d.arc([cx + (3 - 12) * u, cy + (yy - 12 - 3.2) * u,
                   cx + (x2 - 12) * u, cy + (yy - 12 + 3.2) * u],
                  start=st, end=en, fill=color, width=max(1, int(1.8 * u)))
            L(x2 - 1.2, yy, x2, yy, 1.8, color)
    elif name == "chart":
        # 报表：坐标轴 + 三根不同高度的柱
        L(3.4, 4.0, 3.4, 20.4, 1.8)
        L(3.4, 20.4, 21.2, 20.4, 1.8)
        for bx, bh in ((6.4, 6.0), (11.2, 10.0), (16.0, 13.6)):
            R(bx, 20.4 - bh, 3.6, bh, 0.6, fill=color)


def button_png(w, h, base="#243040", border="#3A4A5E", radius=None,
               icon=None, icon_color=None, icon_pos="left", icon_size=20):
    """Machined key cap: vertical gradient, inset bevel, soft top light.

    A flat fill reads as a web button; an operator panel key has a lit
    top face, a shaded lower lip and a thin inner bevel.  All of it is
    drawn here, so no bitmap asset is imported.
    """
    from PIL import Image, ImageDraw, ImageFilter
    light = _luminance(base) > 0.62
    w = max(8, int(round(w)))
    h = max(8, int(round(h)))
    sc = 4
    W, H = w * sc, h * sc
    r = int(round((radius if radius is not None else 4) * sc))
    face = _rgb(base)
    hi = mix_hex(base, "#FFFFFF", 0.30 if light else 0.22)
    hi2 = mix_hex(base, "#FFFFFF", 0.16 if light else 0.11)
    lo = mix_hex(base, "#000000", 0.20 if light else 0.34)
    edge = _rgb(mix_hex(base, "#FFFFFF", 0.55) if light else mix_hex(base, "#FFFFFF", 0.26))
    if str(border).upper() != "#3A4A5E":
        edge = _rgb(border)

    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # 落地投影：键帽浮起一点点
    d.rounded_rectangle([sc, sc * 2, W - 1, H - 1], r,
                        fill=(20, 34, 46, 46 if light else 70))

    # 键帽主体：垂直渐变（顶部受光 -> 底部压暗）
    top_c, bot_c = _rgb(hi), _rgb(lo)
    body_h = H - sc * 2
    for y in range(body_h):
        k = y / float(max(1, body_h - 1))
        kk = k ** 0.75
        c = tuple(int(top_c[i] + (bot_c[i] - top_c[i]) * kk) for i in range(3))
        d.line([(0, y + sc), (W, y + sc)], fill=c + (255,))

    # 圆角遮罩，让渐变服从外形
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, sc, W - 1, H - 1], r, fill=255)
    shaped = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    shaped.paste(img, (0, 0), mask)
    img = shaped
    d = ImageDraw.Draw(img)

    # 内倒角：上缘亮线 + 下缘暗线（1px，4x 下是 1 像素）
    d.arc([r // 2, sc, W - 1 - r // 2, H - 1 - r // 2], start=180, end=360,
          fill=(255, 255, 255, 150 if light else 96), width=sc)
    d.line([(r, H - sc - 1), (W - r, H - sc - 1)],
           fill=(0, 0, 0, 60 if light else 90), width=sc)

    # 顶部受光面：从高光渐变到透明，边界不硬
    gloss_h = int(H * 0.42)
    gloss = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(gloss)
    g0 = (255, 255, 255, 78 if light else 42)
    for y in range(gloss_h):
        a = int(g0[3] * (1 - y / float(gloss_h)) ** 1.4)
        gd.line([(0, y + sc), (W, y + sc)], fill=(255, 255, 255, a))
    gm = Image.new("L", (W, H), 0)
    ImageDraw.Draw(gm).rounded_rectangle([0, sc, W - 1, H - 1], r, fill=255)
    img = Image.alpha_composite(img, Image.composite(
        gloss, Image.new("RGBA", (W, H), (0, 0, 0, 0)), gm))
    d = ImageDraw.Draw(img)

    # 外描边
    d.rounded_rectangle([0, sc, W - 1, H - 1], r, outline=rgba_of(edge, 255),
                        width=max(1, sc))

    if icon:
        col = _rgb(icon_color or ("#12303F" if light else "#E8F2F7"))
        if icon_pos == "top":
            cx, cy = W / 2.0, H * 0.40
        else:
            cx, cy = max(13 * sc, W * 0.155), H / 2.0 + sc * 0.5
        _icon(d, cx, cy, icon_size * sc, icon, col + (255,), max(1, int(1.5 * sc)))
    return _png_bytes(img.resize((w, h), Image.LANCZOS))


def rgba_of(col, a):
    return (int(col[0]), int(col[1]), int(col[2]), int(a))


ICON_NAMES = ("overview", "control", "param", "io", "alarm", "maint",
              "drop", "flask", "wind", "chart")


def _icon(d, cx, cy, size, name, color, lw):
    """Draw one navigation glyph with plain vector primitives.

    Everything is generated here at runtime - no bitmap asset from the
    skill pack and no image model is involved.  Coordinates live in a
    24x24 design grid scaled by ``u``.
    """
    u = size / 24.0

    def R(x, y, w, h, r=0, fill=None, outline=None, width=1):
        d.rounded_rectangle([cx + (x - 12) * u, cy + (y - 12) * u,
                             cx + (x - 12 + w) * u, cy + (y - 12 + h) * u],
                            radius=int(round(r * u)), fill=fill,
                            outline=outline, width=width)

    def L(x1, y1, x2, y2, w=1.8, col=None):
        d.line([cx + (x1 - 12) * u, cy + (y1 - 12) * u,
                cx + (x2 - 12) * u, cy + (y2 - 12) * u],
               fill=col or color, width=max(1, int(round(w * u))))

    def E(x, y, w, h, col=None):
        d.ellipse([cx + (x - 12) * u, cy + (y - 12) * u,
                   cx + (x - 12 + w) * u, cy + (y - 12 + h) * u],
                  fill=col or color)

    if name == "overview":
        # 四宫格仪表盘：一格实心表示当前焦点
        for gx, gy in ((3, 3), (13, 3), (3, 13), (13, 13)):
            R(gx, gy, 8, 8, 1.6, outline=color, width=lw)
        R(3, 3, 8, 8, 1.6, fill=color)
    elif name == "control":
        # 三路推子：轨道 + 不同位置的滑钮
        for i, kx in enumerate((6, 13, 17)):
            y = 4.5 + i * 7.5
            L(3, y, 21, y, 1.4)
            E(kx - 2.2, y - 2.4, 4.4, 4.8)
    elif name == "param":
        # 齿轮：外齿 + 内孔
        for ang in range(0, 360, 60):
            import math
            a = math.radians(ang)
            gx = 12 + 8.6 * math.cos(a) - 1.7
            gy = 12 + 8.6 * math.sin(a) - 1.7
            R(gx, gy, 3.4, 3.4, 0.8, fill=color)
        d.ellipse([cx - 6.2 * u, cy - 6.2 * u, cx + 6.2 * u, cy + 6.2 * u],
                  outline=color, width=lw)
        d.ellipse([cx - 2.6 * u, cy - 2.6 * u, cx + 2.6 * u, cy + 2.6 * u],
                  fill=color)
    elif name == "io":
        # 端口：本体 + 四个引脚 + 中心点
        R(6, 6, 12, 12, 2, outline=color, width=lw)
        for px in (9, 13):
            L(px, 2, px, 6, 1.6)
            L(px, 22, px, 18, 1.6)
            L(2, px, 6, px, 1.6)
            L(22, px, 18, px, 1.6)
        E(10.4, 10.4, 3.2, 3.2)
    elif name == "alarm":
        # 警示三角 + 感叹号
        L(12, 3, 21.4, 20, 1.9, color)
        L(21.4, 20, 2.6, 20, 1.9, color)
        L(2.6, 20, 12, 3, 1.9, color)
        L(12, 8.6, 12, 14.2, 2.0, color)
        E(11.1, 16.2, 1.9, 1.9)
    elif name == "maint":
        # 扳手：斜柄 + 开口头
        import math
        a = math.radians(45)
        hx, hy = 12, 12
        L(hx - 8.2 * math.cos(a), hy + 8.2 * math.sin(a),
          hx + 3.0 * math.cos(a), hy - 3.0 * math.sin(a), 3.4, color)
        hcx = 12 + 6.6 * math.cos(a)
        hcy = 12 - 6.6 * math.sin(a)
        d.arc([cx + (hcx - 12 - 5.2) * u, cy + (hcy - 12 - 5.2) * u,
               cx + (hcx - 12 + 5.2) * u, cy + (hcy - 12 + 5.2) * u],
              start=110, end=340, fill=color, width=max(2, int(round(2.6 * u))))
    elif name == "drop":
        # 水滴：尖顶 + 圆腹 + 高光
        d.polygon([(cx, cy - 9.4 * u),
                   (cx - 5.4 * u, cy + 2.2 * u),
                   (cx + 5.4 * u, cy + 2.2 * u)], fill=color)
        d.ellipse([cx - 5.5 * u, cy - 2.6 * u, cx + 5.5 * u, cy + 8.4 * u],
                  fill=color)
        d.ellipse([cx - 3.4 * u, cy + 1.4 * u, cx - 0.6 * u, cy + 4.6 * u],
                  fill=(255, 255, 255, 130))
    elif name == "flask":
        # 锥形瓶：瓶颈 + 瓶身 + 液面
        R(9.4, 2.6, 5.2, 5.0, 0.6, outline=color, width=lw)
        d.polygon([(cx + (7.2 - 12) * u, cy + (7.4 - 12) * u),
                   (cx + (16.8 - 12) * u, cy + (7.4 - 12) * u),
                   (cx + (20.6 - 12) * u, cy + (20.6 - 12) * u),
                   (cx + (3.4 - 12) * u, cy + (20.6 - 12) * u)],
                  outline=color, width=lw)
        d.polygon([(cx + (5.4 - 12) * u, cy + (17.6 - 12) * u),
                   (cx + (18.6 - 12) * u, cy + (17.6 - 12) * u),
                   (cx + (19.9 - 12) * u, cy + (19.9 - 12) * u),
                   (cx + (4.1 - 12) * u, cy + (19.9 - 12) * u)],
                  fill=color)
    elif name == "wind":
        # 气流：三条长短弧线
        for yy, x2, st, en in ((7.5, 20.5, 190, 20), (12.0, 22.0, 190, 10),
                               (16.5, 18.5, 190, 30)):
            d.arc([cx + (3 - 12) * u, cy + (yy - 12 - 3.2) * u,
                   cx + (x2 - 12) * u, cy + (yy - 12 + 3.2) * u],
                  start=st, end=en, fill=color, width=max(1, int(1.8 * u)))
            L(x2 - 1.2, yy, x2, yy, 1.8, color)
    elif name == "chart":
        # 报表：坐标轴 + 三根不同高度的柱
        L(3.4, 4.0, 3.4, 20.4, 1.8)
        L(3.4, 20.4, 21.2, 20.4, 1.8)
        for bx, bh in ((6.4, 6.0), (11.2, 10.0), (16.0, 13.6)):
            R(bx, 20.4 - bh, 3.6, bh, 0.6, fill=color)


def button_png(w, h, base="#243040", border="#3A4A5E", radius=None,
               icon=None, icon_color=None, icon_pos="left", icon_size=20):
    """Industrial panel key: crisp square corner, flat face, 1px edge.

    The optional glyph is drawn from vector primitives so a navigation key
    never needs an imported bitmap.
    """
    from PIL import Image, ImageDraw
    light = _luminance(base) > 0.62
    w = max(8, int(round(w)))
    h = max(8, int(round(h)))
    sc = 3
    W, H = w * sc, h * sc
    r = int(round((radius if radius is not None else 3) * sc))
    face = _rgb(base)
    if str(border).upper() != "#3A4A5E":
        edge = _rgb(border)
    else:
        edge = _rgb(mix_hex(base, "#FFFFFF", 0.55) if light else mix_hex(base, "#FFFFFF", 0.22))

    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, W - 1, H - 1], r, fill=face + (255,),
                        outline=edge + (255,), width=max(1, sc))
    # 键面保持纯色：不加顶部受光带 / 顶部亮线（面板键不做装饰条）
    if icon:
        col = _rgb(icon_color or ("#12303F" if light else "#E8F2F7"))
        if icon_pos == "top":
            cx, cy = W / 2.0, H * 0.40
        else:
            cx, cy = max(13 * sc, W * 0.155), H / 2.0
        _icon(d, cx, cy, icon_size * sc, icon, col + (255,), max(1, int(1.5 * sc)))
    return _png_bytes(img.resize((w, h), Image.LANCZOS))


def _replace_image_md5(frag, md5):
    href = os.path.join(CACHE, md5).replace("\\", "/")
    frag = re.sub(r'\bmd5file="[^"]*"', 'md5file="%s"' % md5, frag)
    frag = re.sub(r'\bhref="[^"]*"', 'href="%s"' % href, frag)
    return frag


def _replace_rect_with_image(frag, md5):
    href = os.path.join(CACHE, md5).replace("\\", "/")
    img = ('<image localid="si" x="0" y="0" width="100" height="100" '
           'md5file="%s" href="%s" newsym="true" />' % (md5, href))
    if re.search(r"<rect\b[^>]*/>", frag):
        return re.sub(r"<rect\b[^>]*/>", lambda _m: img, frag, count=1)
    return re.sub(r'(<g sign="svg">)', r'\1' + img, frag, count=1)

# ---------------------------------------------------------------- records
def _json_load(s, default):
    if not s:
        return default
    try:
        return json.loads(s)
    except Exception:
        return default


def apply_state_text(cfg_json, value=None, color=None, size=None,
                     alignment=None, bold=None):
    """Rewrite human text/size/colour for *every* state of a state config.

    Keeps the key set untouched - that is what the designer walks.
    """
    cfg = _json_load(cfg_json, None)
    if not isinstance(cfg, dict):
        return cfg_json
    for state in cfg.values():
        if not isinstance(state, dict):
            continue
        for slot in ("single", "zh_0", "en_0"):
            node = state.get(slot)
            if not isinstance(node, dict):
                continue
            if value is not None:
                node["t"] = value
            if color is not None:
                node["c"] = color
            if size is not None:
                node["s"] = "%.6f" % float(size)
                node["sh"] = "%.6f" % (float(size) * 1.3334)
            if bold is not None:
                node["fs"] = "Bold" if bold else "Regular"
        if color is not None and "c" in state:
            state["c"] = color
    return json.dumps(cfg, ensure_ascii=False)


def apply_text_row(cfg_json, value=None, color=None, size=None, bold=None):
    cfg = _json_load(cfg_json, None)
    if not isinstance(cfg, dict):
        return cfg_json
    if "t" in cfg and not isinstance(cfg.get("t"), dict):
        # single text config (editable numeric input uses this shape)
        if value is not None:
            cfg["t"] = value
        if color is not None:
            cfg["c"] = color
        if size is not None:
            cfg["s"] = "%.6f" % float(size)
            cfg["sh"] = "%.6f" % (float(size) * 1.3334)
        if bold is not None:
            cfg["fs"] = "Bold" if bold else "Regular"
        return json.dumps(cfg, ensure_ascii=False)
    for state in cfg.values():
        if not isinstance(state, dict):
            continue
        if value is not None:
            state["t"] = value
        if color is not None:
            state["c"] = color
        if size is not None:
            state["s"] = "%.6f" % float(size)
            state["sh"] = "%.6f" % (float(size) * 1.3334)
        if bold is not None:
            state["fs"] = "Bold" if bold else "Regular"
    return json.dumps(cfg, ensure_ascii=False)


def _slug(name):
    """ASCII-safe page reference name; Chinese is transliterated to a hash."""
    s = re.sub(r'[^0-9A-Za-z_]+', "_", name).strip("_")
    if s and re.search(r"[A-Za-z]", s):
        return s
    return "Page_%s" % md5b(name.encode("utf-8"))[:8]


def svg_shell(width, height, body, lngtag="zh_0"):
    return (
        '<svg width="%d" height="%d" version="1.1" '
        'xmlns:xlink="http://www.w3.org/1999/xlink" '
        'xmlns:PerfectSVG="http://www.perfectsvg.com/PerfectSVG" '
        'xml:space="preserve" lngtag="%s" isupdate="false" '
        'xmlns="http://www.w3.org/2000/svg">\n%s\n</svg>'
        % (width, height, lngtag, body)
    )


def render_document(builder, page, defs):
    body = (defs or "") + "\n" + "\n".join(page.fragments)
    return svg_shell(page.width, page.height, body)


# Controls that carry their own scale matrix and table/layout geometry.
# They must not be baked: the alarm table in particular is resized by the
# runtime and would lose its column layout if its matrix were flattened.
_RUNTIME_OPAQUE = ("HWAlarmTableControlNew", "BarChart", "PieChart",
                   "HwTrendCurve")


def _root_tag(fragment):
    m = re.search(r"<g\b[^>]*>", fragment)
    return m


def _attr_in(tag, name):
    m = re.search(r"\b" + re.escape(name) + r'="([^"]*)"', tag)
    return m.group(1) if m else None


def _drop_attr(tag, name):
    return re.sub(r"\s+" + re.escape(name) + r'="[^"]*"', "", tag)


def _put_attr(tag, name, value):
    pat = r"\s+" + re.escape(name) + r'="[^"]*"'
    rep = ' %s="%s"' % (name, value)
    if re.search(pat, tag):
        return re.sub(pat, rep, tag, count=1)
    return tag[:-1].rstrip() + rep + ">"


def _expand_element_geometry(markup, x, y, w, h, resize_rect=False):
    """Rewrite every image/textBlock layer to absolute page pixels.

    A multi-state control repeats its ``image``/``textBlock`` pair once per
    state.  Expanding only the first match leaves the remaining states at
    their local (0,0), which is exactly what made simulated pages stack in
    the top-left corner while the root position* looked correct.

    SVG comments in official fragments contain example ``<textBlock>``
    markup.  They are not rendered and must not absorb the first match.
    """
    markup = re.sub(r"<!--.*?-->", "", markup, flags=re.S)

    def rep(m):
        tag = m.group(0)
        for name, value in (("x", x), ("y", y),
                            ("width", w), ("height", h)):
            tag = _put_attr(tag, name, value)
        return tag
    markup = re.sub(r'<image\b[^>]*>', rep, markup)
    markup = re.sub(r"<textBlock\b[^>]*>", rep, markup)
    if resize_rect:
        markup = re.sub(r"<rect\b[^>]*>", rep, markup, count=1)
    return markup


def _bake_fragment(fragment):
    """Turn a designer fragment into the compiler's runtime representation.

    Haiwell's designer stores symbols as a translation matrix around a
    small local template (usually 100x100).  Its own runtime exporter
    instead stores absolute positionLeft/Top/Width/Height with no
    transform, and repeats those absolute coordinates on the image and
    textBlock.  Keeping both forms distinct is what lets the designer
    paint the symbol at the right place *and* lets the compiler emit
    non-empty left/top/width/height.  Mixing the two made the designer
    apply the translation twice (everything piled up at the left edge).
    """
    m = _root_tag(fragment)
    if not m:
        return fragment
    tag = m.group(0)
    symtype = _attr_in(tag, "sym-type")
    if symtype in _RUNTIME_OPAQUE:
        return fragment
    box = {k: _attr_in(tag, "position" + k)
           for k in ("Left", "Top", "Width", "Height")}
    if not all(box.values()):
        return fragment
    tag = _drop_attr(tag, "transform")
    body = _expand_element_geometry(fragment[m.end():], box["Left"],
                                    box["Top"], box["Width"],
                                    box["Height"], resize_rect=symtype == "HWCursor12")
    if symtype == "HWIstrument1":
        # Instrument 1 rotates in its own local coordinate system. Move
        # the drawing as a group when the root matrix becomes a page box.
        body = body.replace('<g sign="svg">', '<g sign="svg" transform="translate(%s %s)">' %
                            (box["Left"], box["Top"]), 1)
    return fragment[:m.start()] + tag + body


def runtime_document(doc):
    """Build RuntimeDocument from the authored page document.

    Walk top-level symbols only; nested <g> elements inside a symbol are
    its state layers and must stay untouched.
    """
    out = []
    pos = 0
    for m in re.finditer(r"<g\b[^>]*>", doc):
        if m.start() < pos:
            continue
        tag = m.group(0)
        if not re.search(r"\bhwkey=", tag):
            continue
        depth = 1
        i = m.end()
        for t in re.finditer(r"<g\b[^>]*>|</g>", doc[i:]):
            token = t.group(0)
            if token == "</g>":
                depth -= 1
            elif not token.rstrip().endswith("/>"):
                depth += 1
            if depth == 0:
                end = i + t.end()
                out.append(doc[pos:m.start()])
                out.append(_bake_fragment(doc[m.start():end]))
                pos = end
                break
    out.append(doc[pos:])
    return "".join(out)

def strip_position_attrs(doc):
    """Remove cached page geometry from the authored document.

    The designer already has the translation in transform=...; leaving a
    second positionLeft/Top on the root makes it draw the symbol twice.
    Official page9 stores no position* on the authored document at all.
    """
    out = []
    pos = 0
    for m in re.finditer(r"<g\b[^>]*>", doc):
        if m.start() < pos:
            continue
        tag = m.group(0)
        if not re.search(r"\bhwkey=", tag):
            continue
        if _attr_in(tag, "sym-type") in _RUNTIME_OPAQUE:
            continue
        newtag = tag
        for name in ("positionLeft", "positionTop", "positionWidth",
                     "positionHeight"):
            newtag = _drop_attr(newtag, name)
        out.append(doc[pos:m.start()])
        out.append(newtag)
        pos = m.end()
    out.append(doc[pos:])
    return "".join(out)


def md5s_in_fragment(frag):
    out = set()
    for m in re.finditer(r'\bmd5file="([0-9a-fA-F]{32})"', frag):
        out.add(m.group(1).lower())
    for m in re.finditer(r'SymbolStateMd5Config|"(\d)"\s*:\s*"([0-9a-fA-F]{32})"', frag):
        if m.group(2):
            out.add(m.group(2).lower())
    return out


_FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
]


def _font(size):
    from PIL import ImageFont
    for p in _FONT_CANDIDATES:
        if os.path.isfile(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                continue
    return ImageFont.load_default()


def render_thumb(doc, width, height, title="", target_w=320):
    """Render a page thumbnail. cairosvg first, PIL fallback."""
    tw = max(64, int(target_w))
    th = max(1, int(round(tw * height / float(width))))
    try:
        import cairosvg
        patched = doc
        base = os.path.dirname(os.path.abspath(__file__))
        for m in set(re.findall(r'href="([^"]*)"', doc)):
            if not m:
                continue
            p = m.replace("\\", "/")
            if re.match(r"^[A-Za-z]:/", p):
                patched = patched.replace('href="%s"' % m, 'href="file:///%s"' % p)
        png = cairosvg.svg2png(bytestring=patched.encode("utf-8"),
                               output_width=tw, output_height=th)
        if png and len(png) > 200:
            return png
    except Exception:
        pass

    from PIL import Image, ImageDraw
    img = Image.new("RGB", (tw, th), (20, 24, 29))
    d = ImageDraw.Draw(img)
    for y in range(th):
        k = y / float(max(1, th - 1))
        d.line([(0, y), (tw, y)],
               fill=(int(24 + 8 * k), int(29 + 9 * k), int(36 + 11 * k)))
    d.rectangle([0, 0, tw - 1, th - 1], outline=(52, 64, 78))
    if title:
        d.text((8, max(2, th // 2 - 7)), title, font=_font(max(9, th // 18)),
               fill=(233, 239, 246))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def picture_rows(md5s, ref_conns, cache=CACHE, local=None):
    """Build windowDocumentPicture rows for every referenced image.

    ``ref_conns`` may be one connection or a list of them; every picture that
    a cloned template or a generated state references has to resolve to real
    bytes, otherwise the designer drops the control.
    """
    rows = []
    if isinstance(ref_conns, sqlite3.Connection):
        ref_conns = [ref_conns]
    local = dict(local or {})
    for md5 in sorted(md5s):
        data = local.get(md5)
        if data is None:
            for conn in ref_conns:
                try:
                    cur = conn.cursor()
                    cur.execute("SELECT SourcePicture FROM "
                                "windowDocumentPicture WHERE PicMd5=? AND "
                                "SourcePicture IS NOT NULL LIMIT 1", (md5,))
                    r = cur.fetchone()
                except sqlite3.Error:
                    r = None
                if r and r[0]:
                    data = r[0]
                    if isinstance(data, str):
                        data = data.encode("latin-1")
                    break
        if data is None:
            p = os.path.join(cache, md5)
            if os.path.isfile(p):
                with open(p, "rb") as f:
                    data = f.read()
        if data is None:
            raise GenError("image %s is missing from every reference and "
                           "from ImageCache" % md5)
        if md5b(data) != md5:
            raise GenError("image %s content hash mismatch" % md5)
        ensure_cache(md5, data)
        rows.append({
            "PicMd5": md5,
            "Picture": None,
            "PicPath": os.path.join(cache, md5),
            "PicFileName": "",
            "SourcePicture": data,
        })
    return rows


def rebind_image_paths(cur, cache=CACHE):
    """Rewrite absolute ImageCache paths copied from another machine."""
    cache = os.path.abspath(cache)
    os.makedirs(cache, exist_ok=True)
    changed = 0

    def local_path(md5):
        return os.path.join(cache, str(md5).lower())

    def trailing_md5(text):
        if "ImageCache" not in text:
            return None
        m = re.search(r"([0-9a-fA-F]{32})\s*$", text)
        return m.group(1) if m else None

    for md5, path in cur.execute(
            "SELECT PicMd5, PicPath FROM windowDocumentPicture").fetchall():
        if not md5:
            continue
        want = local_path(md5)
        if str(path or "") != want:
            cur.execute(
                "UPDATE windowDocumentPicture SET PicPath=? WHERE PicMd5=?",
                (want, md5))
            changed += 1

    for wid, bg in cur.execute(
            "SELECT ID, CanvasBackground FROM window "
            "WHERE CanvasBackground IS NOT NULL AND CanvasBackground <> ''"
    ).fetchall():
        text = str(bg)
        md5 = trailing_md5(text)
        if md5:
            want = local_path(md5)
            if text != want:
                cur.execute(
                    "UPDATE window SET CanvasBackground=? WHERE ID=?",
                    (want, wid))
                changed += 1

    for wid, doc in cur.execute(
            "SELECT ID, Document FROM windowDocument "
            "WHERE Document IS NOT NULL AND Document LIKE '%ImageCache%'"
    ).fetchall():
        new = re.sub(
            r'((?:[A-Za-z]:[^"<>]*?)?ImageCache[\\/]+)([0-9a-fA-F]{32})(?=")',
            lambda m: local_path(m.group(2)).replace("\\", "/"),
            str(doc))
        if new != doc:
            cur.execute(
                "UPDATE windowDocument SET Document=? WHERE ID=?", (new, wid))
            changed += 1

    for wid, doc in cur.execute(
            "SELECT ID, RuntimeDocument FROM windowDocument "
            "WHERE RuntimeDocument IS NOT NULL "
            "AND RuntimeDocument LIKE '%ImageCache%'"
    ).fetchall():
        new = re.sub(
            r'((?:[A-Za-z]:[^"<>]*?)?ImageCache[\\/]+)([0-9a-fA-F]{32})(?=")',
            lambda m: local_path(m.group(2)).replace("\\", "/"),
            str(doc))
        if new != doc:
            cur.execute(
                "UPDATE windowDocument SET RuntimeDocument=? WHERE ID=?",
                (new, wid))
            changed += 1
    return changed

def _legacy_dict_to_json(value):
    """Normalise legacy Python-repr dictionaries to strict JSON.

    Old Haiwell samples store DefaultDisplaySetting as
    ``{'HWBackColor':'#0099FF'}`` (single quotes).  The designer tolerates
    it, Newtonsoft does not.  Return None when the value cannot be
    recovered so callers can leave the row untouched instead of guessing.
    """
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        json.loads(text)
        return text
    except Exception:
        pass
    try:
        return json.dumps(json.loads(text.replace("'", '"')),
                          ensure_ascii=False)
    except Exception:
        return None


def normalize_library_settings(cur):
    """Rewrite legacy single-quoted JSON in ProjectSymbolLibrary."""
    changed = 0
    try:
        rows = list(cur.execute(
            "SELECT ID, DefaultDisplaySetting FROM ProjectSymbolLibrary "
            "WHERE DefaultDisplaySetting IS NOT NULL"))
    except sqlite3.Error:
        return 0
    for rid, value in rows:
        fixed = _legacy_dict_to_json(value)
        if fixed is not None and fixed != value:
            cur.execute(
                "UPDATE ProjectSymbolLibrary SET DefaultDisplaySetting=? "
                "WHERE ID=?", (fixed, rid))
            changed += 1
    return changed


def collapse_duplicate_system_states(cur):
    """Make inherited no-display galleries match their real content.

    A built-in placeholder group can list many states that all resolve to
    ``NoDisplay`` (or one repeated picture).  That is not a multi-state
    control; declaring StCt=2 makes the designer render a broken gallery.
    Only system windows are touched - generated pages are already built
    with distinct artwork per state.
    """
    live_system = {str(r[0]) for r in cur.execute(
        "SELECT ID FROM window WHERE IFNULL(HwSys,0)=1")}
    # 1. collapse NoDisplay placeholder groups
    group_changes = {}
    try:
        rows = list(cur.execute(
            "SELECT ID, SymbolGroupId, GroupConfig, StateCount "
            "FROM ProjectSymbolGroupLibrary"))
    except sqlite3.Error:
        rows = []
    for rid, gid, raw, count in rows:
        try:
            cfg = json.loads(raw or "")
        except Exception:
            continue
        if len(cfg) > 1 and cfg and all(v == "NoDisplay" for v in cfg.values()):
            cur.execute(
                "UPDATE ProjectSymbolGroupLibrary SET GroupConfig=?, "
                "StateCount=? WHERE ID=?",
                (json.dumps({"0": "NoDisplay"}), "1", rid))
            group_changes[gid] = {"0": "NoDisplay"}
    # 2. collapse duplicate-artwork symbols on system pages, and rewrite
    #    their fragments so StCt agrees with the one-state record.
    changed = []
    try:
        syms = list(cur.execute(
            "SELECT Hwkey, WinId, StateCount, SymbolStateMd5Config, "
            "SymbolStateTextConfig FROM ProjectSymbol"))
    except sqlite3.Error:
        syms = []
    for hk, win, count, md5raw, textraw in syms:
        if str(win) not in live_system or not md5raw:
            continue
        try:
            md5cfg = json.loads(md5raw)
        except Exception:
            continue
        vals = [str(v) for v in md5cfg.values() if v]
        if len(vals) < 2 or len(set(vals)) != 1:
            continue
        # one picture: a genuine 1-state placeholder
        cur.execute(
            "UPDATE ProjectSymbol SET StateCount=?, SymbolStateMd5Config=? "
            "WHERE Hwkey=?",
            ("1", json.dumps({"0": vals[0]}, indent=2), hk))
        try:
            textcfg = json.loads(textraw or "")
            keep = textcfg.get("0", next(iter(textcfg.values()),))
            cur.execute(
                "UPDATE ProjectSymbolText SET ContentConfig=? WHERE Hwkey=?",
                (json.dumps({"0": keep}, ensure_ascii=False), hk))
        except Exception:
            pass
        changed.append(hk)
    # 3. fragments carry the designer-visible StCt
    if changed:
        wanted = set(changed)
        for wid, doc in list(cur.execute(
                "SELECT w.ID, d.Document FROM window w "
                "JOIN windowDocument d ON d.ID=w.ID "
                "WHERE IFNULL(w.HwSys,0)=1")):
            if not doc:
                continue
            new = doc
            for head, frag in top_g_fragments(doc):
                hk = attr(head, "hwkey")
                if hk in wanted:
                    fixed = set_attr(frag, "StCt", "1")
                    new = new.replace(frag, fixed, 1)
            if new != doc:
                cur.execute(
                    "UPDATE windowDocument SET Document=? WHERE ID=?",
                    (new, wid))
    return {"groups": len(group_changes), "symbols": len(changed)}


def clear_variable_tables(cur):
    """Remove every user variable and binding, keep the system variables.

    The official project always carries the full ``variable`` set with
    ``HwSys=1`` (project/time/user built-ins).  Deleting those rows makes
    the runtime backend rebuild only a partial set, so keep them and drop
    only user-defined variables plus every binding row.
    """
    try:
        cur.execute('DELETE FROM "variable" WHERE IFNULL(HwSys, 0) <> 1')
    except sqlite3.Error:
        pass
    try:
        cur.execute('DELETE FROM "variableGroup"')
    except sqlite3.Error:
        pass
    try:
        cur.execute('DELETE FROM "variableUse"')
    except sqlite3.Error:
        pass


REQUIRED_SYSTEM_VARS = (
    "$ProjectName", "$ProjectFullName", "$ProjectMemo",
    "$ProjectLanguageId", "$Date", "$Time", "$CloudOnline",
)


def sync_system_variables(cur, conns):
    """Merge the complete built-in variable set into the output project.

    Old official samples (``water_plain.sqlite``) only carry 87 built-ins.
    Newer designer-authored projects carry 161/162, including
    ``$ProjectLanguageId`` which the alarm-table runtime reads on load.
    Without it the runtime throws
    ``Cannot read properties of undefined (reading 'Value')``.

    Variables are matched by *name*, never by row id: the two reference
    generations number the same built-ins differently.  Existing rows keep
    their id (so preserved system-page references stay valid) but receive the
    newer definition; missing rows are appended with fresh ids.
    """
    cols = _cols(cur, "variable")
    if not cols:
        return {"updated": 0, "inserted": 0}

    best_rows = []
    for conn in conns:
        try:
            rows = [dict(r) for r in conn.execute(
                "SELECT * FROM variable WHERE IFNULL(HwSys,0)=1")]
        except sqlite3.Error:
            continue
        names = {r.get("Name") for r in rows}
        if not set(REQUIRED_SYSTEM_VARS).issubset(names):
            continue
        if len(rows) > len(best_rows):
            best_rows = rows
    if not best_rows:
        raise GenError("no reference carries the complete system variables")

    by_name = {}
    for row in best_rows:
        name = row.get("Name")
        if name:
            by_name[name] = row
    existing = {}
    for row in cur.execute(
            "SELECT * FROM variable WHERE IFNULL(HwSys,0)=1"):
        row = dict(row)
        if row.get("Name"):
            existing[row["Name"]] = row

    sample = by_name[next(iter(by_name))]
    update_cols = [c for c in cols if c != "ID" and c in sample]
    updated = 0
    for name, src in by_name.items():
        row = existing.get(name)
        if row is None:
            continue
        cur.execute(
            "UPDATE variable SET %s WHERE ID=?" % ",".join(
                '"%s"=?' % c for c in update_cols),
            [src.get(c) for c in update_cols] + [row["ID"]])
        updated += 1

    next_id = cur.execute(
        "SELECT IFNULL(MAX(ID),0)+1 FROM variable").fetchone()[0]
    inserted = 0
    for name, src in by_name.items():
        if name in existing:
            continue
        row = {c: src.get(c) for c in cols}
        row["ID"] = next_id
        next_id += 1
        _insert(cur, "variable", row)
        inserted += 1

    present = {r[0] for r in cur.execute("SELECT Name FROM variable")}
    missing = [n for n in REQUIRED_SYSTEM_VARS if n not in present]
    if missing:
        raise GenError("system variables still missing: %s"
                       % ", ".join(missing))
    return {"updated": updated, "inserted": inserted}


def prune_symbol_references(cur):
    """Drop per-control bookkeeping rows that point at removed controls.

    ``projectFontUse`` and ``operateRecordConfig`` are copied verbatim from
    the reference project.  Their Hwkey/WinId still name controls and pages
    of *that* project, so after the page set is replaced they dangle.  The
    runtime backend walks these tables while loading a project and a
    dangling entry is fatal (ACCESS_VIOLATION in backmanage.exe).
    """
    live_syms = {r[0] for r in cur.execute(
        'SELECT Hwkey FROM ProjectSymbol') if r[0]}
    live_wins = {str(r[0]) for r in cur.execute('SELECT ID FROM window')}
    live_texts = {str(r[0]) for r in cur.execute(
        'SELECT ID FROM ProjectSymbolText')}

    try:
        rows = list(cur.execute(
            'SELECT ID, SymbolHwkey, UseID FROM projectFontUse'))
    except sqlite3.Error:
        rows = []
    drop = []
    fallback_text = min(live_texts, key=int) if live_texts else None
    for rid, hwkey, use_id in rows:
        if hwkey and str(hwkey).strip() and str(hwkey).strip() not in live_syms:
            drop.append(rid)
            continue
        if fallback_text is not None and str(use_id) not in live_texts:
            cur.execute('UPDATE projectFontUse SET UseID=? WHERE ID=?',
                        (fallback_text, rid))
    for rid in drop:
        cur.execute('DELETE FROM projectFontUse WHERE ID=?', (rid,))

    try:
        rows = list(cur.execute(
            'SELECT ID, WinId, Hwkey, SymbolId FROM operateRecordConfig'))
    except sqlite3.Error:
        rows = []
    for rid, win_id, hwkey, symbol_id in rows:
        if win_id is not None and str(win_id).strip() not in live_wins:
            cur.execute('DELETE FROM operateRecordConfig WHERE ID=?', (rid,))
        elif hwkey and str(hwkey).strip() and str(hwkey).strip() not in live_syms:
            cur.execute('DELETE FROM operateRecordConfig WHERE ID=?', (rid,))


def repair_system_window_links(cur):
    """Remove built-in system jumps whose target window no longer exists.

    Official sample projects carry auxiliary pages (monitoring centre, log
    centre, user login ...) whose buttons pop up sub-pictures that only
    exist inside that sample.  Reusing such a sample as the base for a
    different page set leaves those ids dangling and the compiler stops at
    the very end with ``未指定子画面`` without writing project.hsr.

    Retargeting is not safe in general (the target page may be gone), so
    the unusable control is removed together with its symbol/text rows.
    """
    live = {int(r[0]) for r in cur.execute("SELECT ID FROM window")}
    removed = []

    for wid, doc in list(cur.execute(
            "SELECT w.ID, d.Document FROM window w "
            "JOIN windowDocument d ON d.ID=w.ID "
            "WHERE IFNULL(w.HwSys,0)=1")):
        if not doc:
            continue
        new = doc
        for head, frag in top_g_fragments(doc):
            hk = attr(head, "hwkey")
            if not hk:
                continue
            if 'sym-type="WinOpBtn"' in head:
                sid = attr(head, "SubPic-id")
                if sid and str(sid).strip().isdigit() \
                        and int(sid) not in live:
                    new = new.replace(frag, "", 1)
                    removed.append(hk)
            elif 'sym-type="HWSuper"' in head:
                raw = attr(head, "SuperPrimitive") or ""
                vals = re.findall(
                    r'SpecifyTheScreenValue[^0-9]{0,40}(\d+)', raw)
                if any(int(v) not in live for v in vals):
                    new = new.replace(frag, "", 1)
                    removed.append(hk)
        if new != doc:
            cur.execute("UPDATE windowDocument SET Document=? WHERE ID=?",
                        (new, wid))

    for hk in removed:
        cur.execute("DELETE FROM ProjectSymbol WHERE Hwkey=?", (hk,))
        cur.execute("DELETE FROM ProjectSymbolText WHERE Hwkey=?", (hk,))
    return removed


RUNTIME_TABLES = ("promptLang_0", "promptLang_1")


def ensure_runtime_tables(cur, conns):
    """Guarantee the runtime prompt tables exist in the output project.

    The official sample that supplies most control templates
    (``water_plain.sqlite``) predates these tables: it has 86 tables while a
    designer-authored project has 88.  The runtime backend indexes the
    prompt language tables unconditionally while booting, so a compiled
    project without them dies before it can report readiness and the window
    stays on "Starting...".  Copy the schema and rows from any reference
    that has them (kiln_plain does).
    """
    for table in RUNTIME_TABLES:
        hit = cur.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
            (table,)).fetchone()
        if hit:
            continue
        for conn in conns:
            ddl = conn.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name=?",
                (table,)).fetchone()
            if not ddl or not ddl[0]:
                continue
            cur.execute(ddl[0])
            cols = [r[1] for r in conn.execute(
                'PRAGMA table_info("%s")' % table)]
            rows = [tuple(r) for r in conn.execute(
                'SELECT * FROM "%s"' % table)]
            if rows:
                cur.executemany(
                    'INSERT INTO "%s" (%s) VALUES (%s)'
                    % (table, ",".join('"%s"' % c for c in cols),
                       ",".join("?" * len(cols))), rows)
            break
# ---------------------------------------------------------------- database
KEEP_ALWAYS = ("window", "windowDocument", "ProjectSymbol",
               "ProjectSymbolText", "ProjectSymbolPicture",
               "windowDocumentPicture")


def _cols(cur, table):
    cur.execute('PRAGMA table_info("%s")' % table)
    return [r[1] for r in cur.fetchall()]


def _insert(cur, table, row):
    cols = [c for c in _cols(cur, table) if c in row]
    if not cols:
        raise GenError("no matching columns for %s" % table)
    sql = 'INSERT INTO "%s" (%s) VALUES (%s)' % (
        table, ",".join('"%s"' % c for c in cols),
        ",".join("?" * len(cols)))
    cur.execute(sql, [row[c] for c in cols])


def make_thumb(doc, page, idx, width=320):
    """Render a real thumbnail through headless Edge (None when unavailable)."""
    if os.environ.get("HWGEN_NO_THUMB") == "1":
        return None
    try:
        import hw_preview
        if not os.path.isfile(hw_preview.EDGE):
            return None
        cache_dir = os.path.join(tempfile.gettempdir(),
                                 "haiwell_hwgen_thumbs")
        os.makedirs(cache_dir, exist_ok=True)
        html = os.path.join(cache_dir, "thumb%d.html" % idx)
        png = os.path.join(cache_dir, "thumb%d.png" % idx)
        hw_preview.write_preview_html(doc, html, page.width, page.height)
        hw_preview.screenshot(html, png, page.width, page.height)
        from PIL import Image
        with Image.open(png) as im:
            im = im.convert("RGB")
            im.thumbnail((width, width * 3))
            buf = io.BytesIO()
            im.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return None


def build_plain(builder, out_path, project_name="Demo", ref_path=None,
                base_path=None):
    out_dir = os.path.dirname(os.path.abspath(out_path))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    if os.path.isfile(out_path):
        os.remove(out_path)
    # Keep the control templates coming from the reference pack, but use a
    # project that is known to open and simulate as the row-level base when
    # one is supplied.  System windows inherit their working definitions
    # from it (official samples differ in which auxiliary pages they carry).
    shutil.copy2(base_path or ref_path or builder.ref.paths[0], out_path)

    conn = sqlite3.connect(out_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # The official base project carries 19 built-in system windows
    # (public picture, login, user management, log centre, navigation
    # shell, ...).  backmanage.exe walks them while booting; deleting the
    # whole table makes it die with ACCESS_VIOLATION before it can print
    # "series:H", which is exactly why the runtime window stayed on
    # "Starting...".  Replace only the *user* pages and leave the system
    # windows, their documents, symbols, texts and picture rows intact.
    old_user_wins = [str(r[0]) for r in cur.execute(
        "SELECT ID FROM window WHERE IFNULL(HwSys,0) <> 1")]
    if old_user_wins:
        q = ",".join("?" * len(old_user_wins))
        cur.execute("DELETE FROM windowDocument WHERE ID IN (%s)" % q,
                    old_user_wins)
        cur.execute("DELETE FROM window WHERE ID IN (%s)" % q,
                    old_user_wins)
        cur.execute("DELETE FROM ProjectSymbol WHERE WinId IN (%s)" % q,
                    old_user_wins)
        cur.execute("DELETE FROM ProjectSymbolText WHERE WinId IN (%s)" % q,
                    old_user_wins)
    clear_variable_tables(cur)

    # An uncompiled 3.51 factory project has a designer-only system
    # navigation canvas. Materialise its runtime SVG from the same canvas.
    for wid, doc in cur.execute("""SELECT d.ID,d.Document FROM windowDocument d
            JOIN window w ON w.ID=d.ID WHERE w.HwSys=1 AND COALESCE(d.RuntimeDocument,'')=''
            AND length(d.Document)>0""").fetchall():
        cur.execute("UPDATE windowDocument SET RuntimeDocument=? WHERE ID=?",
                    (runtime_document(doc), wid))

    # Keep every existing state-group definition.  System pages use the
    # official galleries and would show a blank state picker if their
    # definitions disappeared.
    group_defs = {}
    for g in cur.execute("SELECT * FROM ProjectSymbolGroupLibrary"):
        gid = g["SymbolGroupId"]
        if gid and gid not in group_defs:
            group_defs[gid] = dict(g)
    existing_lib_sids = {r[0] for r in cur.execute(
        "SELECT SymbolId FROM ProjectSymbolLibrary") if r[0]}
    max_lib_id = cur.execute(
        "SELECT IFNULL(MAX(ID),0) FROM ProjectSymbolLibrary").fetchone()[0]
    max_pic_id = cur.execute(
        "SELECT IFNULL(MAX(ID),0) FROM windowDocumentPicture").fetchone()[0]
    existing_pic_md5 = {str(r[0]).lower() for r in cur.execute(
        "SELECT PicMd5 FROM windowDocumentPicture") if r[0]}

    # project meta
    cur.execute("SELECT * FROM project LIMIT 1")
    prow = dict(cur.fetchone())
    prow["Name"] = project_name
    prow["FullName"] = project_name
    prow["Width"] = builder.width
    prow["Height"] = builder.height
    prow["ScreenSize"] = "%dx%d" % (builder.width, builder.height)
    prow["StartWindowId"] = builder.pages[0].index
    prow["IsCompiled"] = 0
    prow["CompileTime"] = ""
    prow["CompileGuid"] = ""
    prow["ProjectSize"] = ""
    # The reference project's dock bar points at pages 22/23/24 which do
    # not exist in a generated six-page project.  Keep the dock disabled
    # and drop those dangling window ids.
    prow["DockBarLocation"] = "None"
    prow["DockBarConfig"] = "<Config />"
    prow["SystemBarConfig"] = ""
    cols = [c for c in _cols(cur, "project") if c in prow]
    cur.execute('UPDATE project SET %s WHERE ID=1' % ",".join(
        '"%s"=?' % c for c in cols), [prow[c] for c in cols])

    defs = builder.ref.defs_block()

    for page in builder.pages:
        idx = page.index
        doc = render_document(builder, page, defs)
        # Two representations, exactly like Haiwell's own exporter:
        #   Document        -> designer form (matrix + local 100x100 box)
        #   RuntimeDocument -> compiler form (absolute box, no matrix)
        # Keeping cached position* on the designer document makes the
        # designer draw the translation twice and the page overflows.
        runtime_full = runtime_document(doc)
        doc = strip_position_attrs(doc)
        thumb = make_thumb(doc, page, idx)
        wrow = {
            "ID": idx, "HwSys": 0, "WindowID": idx, "Name": page.name,
            "OrderId": idx - 1, "IsSubWindow": 0, "Memo": "",
            "Width": page.width, "Height": page.height,
            "CanvasColor": page.canvas, "CanvasBackground": "",
            "DockType": "", "PutDock": 0, "UserGroupId": 0,
            "UseProtectPassword": 0, "Disable": 0, "AlwaysCache": 0,
            "ClassifyId": 0, "DocumentId": idx, "OnlyService": 0,
            # Match what the designer itself writes for an authored page:
            # no window type, no hide flag, no nav-grid geometry and an
            # explicit "1.0" fill opacity.  Leaving these at the inherited
            # defaults produced pages the runtime skipped.
            "DisplayOpacity": 0, "EnablePublicWindow": 0,
            "TopPublicWindowId": 0, "EnableAddToNavWin": 1,
            "NavRowCount": 0, "NavColumnCount": 0,
            "NavHorizontalSpacing": 0, "NavVerticalSpacing": 0,
            "NavEnablePage": 0, "NavIconRadius": 0,
            "RelayDisplay": "", "FillOpacity": "1.0",
            "WindowType": None, "IsHide": None,
            "UsingVariables": "",
        }
        _insert(cur, "window", wrow)
        runtime_doc = re.sub(r'<defs>.*?</defs>', '', runtime_full,
                             flags=re.S)
        runtime_doc = ('<?xml version="1.0" encoding="utf-16"?>\r\n'
                       + runtime_doc)
        _insert(cur, "windowDocument", {
            "ID": idx, "HwSys": 0, "Document": doc,
            "ThumbImage": thumb, "CanvasBackground": None,
            "CanvasBackgroundMd5": None, "RuntimeDocument": runtime_doc,
            "RuntimePictureMd5s": None, "SourceThumbImage": None,
        })
        for sym in page.symbols:
            sym = dict(sym)
            sym["ID"] = None
            sym["SymbolVariableUsing"] = None
            _insert(cur, "ProjectSymbol", sym)
        for txt in page.texts:
            txt = dict(txt)
            txt["ID"] = None
            _insert(cur, "ProjectSymbolText", txt)

    # Group library: one row per (page, group), not one row per group.
    #
    # Haiwell resolves a control's state gallery with
    # ``SymbolGroupId + current WinId``.  A project that stores only the
    # distinct groups (instead of every page/group combination) opens in
    # the designer but fails to load pages after the first one that used
    # the group.  Expand the combinations from the rows just written.
    for g in builder.group_rows:
        gid = g.get("SymbolGroupId")
        if gid and gid not in group_defs:
            group_defs[gid] = dict(g)
    combos = [tuple(r) for r in cur.execute(
        "SELECT DISTINCT SymbolGroupId, WinId FROM ProjectSymbol "
        "WHERE SymbolGroupId IS NOT NULL AND SymbolGroupId <> '' "
        "ORDER BY CAST(WinId AS INTEGER), SymbolGroupId")]
    unknown = sorted({gid for gid, _wid in combos
                      if gid not in group_defs})
    if unknown:
        raise GenError("groups used by controls but missing a definition: %s"
                       % ", ".join(unknown))
    # Rebuild the table from the actual (page, group) pairs so system
    # pages and generated pages both have a complete gallery index.
    cur.execute("DELETE FROM ProjectSymbolGroupLibrary")
    for i, (gid, _wid) in enumerate(combos, start=1):
        row = dict(group_defs[gid])
        row["ID"] = i
        _insert(cur, "ProjectSymbolGroupLibrary", row)
    next_lib_id = max_lib_id + 1
    for it in builder.library_rows:
        if it.get("SymbolId") in existing_lib_sids:
            continue
        row = dict(it)
        row["ID"] = next_lib_id
        next_lib_id += 1
        existing_lib_sids.add(row.get("SymbolId"))
        _insert(cur, "ProjectSymbolLibrary", row)

    # --- base-project hygiene ---------------------------------------
    # A designer-authored base carries legacy rows that are harmless in
    # the designer UI but fail the strict project gate:
    #   * ProjectSymbolLibrary.DefaultDisplaySetting was written with
    #     Python-style single quotes, so Newtonsoft cannot parse it;
    #   * some built-in 2-state switches point both states at one image,
    #     which collapses the state gallery.
    # Fix those inherited rows here so the six generated pages and the
    # preserved system pages share one consistent, verifiable payload.
    normalize_library_settings(cur)
    collapse_duplicate_system_states(cur)
    sync_system_variables(cur, builder.ref.conns)
    # Compiled legacy donors include generated prompt dictionaries. The
    # uncompiled 3.51 project leaves their creation to its own compiler.
    if cur.execute("SELECT CloudScadaVersion FROM haiwell").fetchone()[0] != "3.51.0.15":
        ensure_runtime_tables(cur, builder.ref.conns)
    prune_symbol_references(cur)
    repair_system_window_links(cur)
    conn.commit()

    # pictures referenced by documents, state maps and group library
    md5s = set()
    local = {}
    for page in builder.pages:
        for md5, data in page.pictures:
            md5s.add(md5)
            local[md5] = data
        for sym in page.symbols:
            cfg = sym.get("SymbolStateMd5Config")
            if cfg:
                for m in re.finditer(r'"([0-9a-fA-F]{32})"', cfg):
                    md5s.add(m.group(1).lower())
    for it in builder.library_rows:
        if it.get("PicMd5"):
            md5s.add(str(it["PicMd5"]).lower())
    rows = picture_rows(md5s, builder.ref.conns, builder.cache, local)
    next_pic_id = max_pic_id + 1
    for r in rows:
        if r["PicMd5"] in existing_pic_md5:
            continue
        r["ID"] = next_pic_id
        next_pic_id += 1
        existing_pic_md5.add(r["PicMd5"])
        r["HwSys"] = 0
        _insert(cur, "windowDocumentPicture", r)

    # Make sure the preserved system pictures are also materialised in the
    # local ImageCache; the designer resolves href/md5file through it.
    for md5, src in cur.execute(
            "SELECT PicMd5, SourcePicture FROM windowDocumentPicture "
            "WHERE SourcePicture IS NOT NULL"):
        if isinstance(src, str):
            src = src.encode("latin-1")
        if src:
            ensure_cache(str(md5).lower(), src)

    # The reference was authored on another Windows profile.  Absolute
    # ImageCache paths in system pages and picture rows must follow the
    # current machine, or every non-generated page loses its artwork.
    rebind_image_paths(cur, builder.cache)

    conn.commit()
    cur.execute("SELECT COUNT(*) FROM window WHERE IFNULL(HwSys,0) <> 1")
    pages = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM ProjectSymbol s JOIN window w "
                "ON CAST(w.ID AS TEXT)=CAST(s.WinId AS TEXT) "
                "WHERE IFNULL(w.HwSys,0) <> 1")
    syms = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM ProjectSymbolGroupLibrary")
    groups = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM variable")
    variables = cur.fetchone()[0]
    conn.close()
    return {"path": out_path, "pages": pages, "symbols": syms,
            "pictures": len(rows), "groups": groups,
            "variables": variables}
# ---------------------------------------------------------------- crypto
def crypt(mode, in_path, out_path):
    if mode not in ("enc", "dec"):
        raise GenError("mode must be enc/dec")
    if not os.path.isfile(in_path):
        raise GenError("input not found: %s" % in_path)
    if not os.path.isfile(PS32):
        raise GenError(
            "32-bit PowerShell not found: %s (set HAIWELL_POWERSHELL)" % PS32)
    if not os.path.isfile(CRYPT_PS1):
        raise GenError("missing %s" % CRYPT_PS1)
    if os.path.isfile(out_path):
        try:
            with open(out_path, "r+b"):
                pass
        except OSError:
            raise GenError(
                "cannot overwrite %s - it is open in Scada Designer. "
                "Close the project (or the designer) and retry."
                % os.path.abspath(out_path))
    cmd = [PS32, "-NoProfile", "-ExecutionPolicy", "Bypass",
           "-File", CRYPT_PS1, "-Mode", mode,
           "-InPath", os.path.abspath(in_path),
           "-OutPath", os.path.abspath(out_path)]
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=45,
                       creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    out = (r.stdout or "") + (r.stderr or "")
    if r.returncode != 0 or "DONE" not in out:
        raise GenError("crypto failed:\n%s" % out[-4000:])
    if "tables_fail=0" not in out:
        raise GenError("crypto had table failures:\n%s" % out[-4000:])
    return out.strip().splitlines()[-1]


HEAD_ENC = bytes.fromhex("CC7845E047566B46D791")
HEAD_PLAIN = b"SQLite format 3\x00"


def head_of(path, n=16):
    with open(path, "rb") as f:
        return f.read(n)


def is_encrypted_head(head):
    """Return True for a Haiwell/SQLCipher container.

    The first bytes are stable for the verified vendor build, but the
    essential cross-version contract is simply that a .hwdev never exposes
    a plain SQLite header.  Keep the known signature as a fast path and
    use that contract as the fallback.
    """
    return bool(head) and not head.startswith(HEAD_PLAIN)


# ---------------------------------------------------------------- verify
def g_tag_balance(doc):
    """Count opening and closing <g> tags, ignoring comments/self-closing."""
    opens = closes = 0
    for m in re.finditer(r"<\s*/?\s*g\b", doc):
        tok = m.group(0)
        if tok.startswith("</"):
            closes += 1
        else:
            end = doc.find(">", m.end())
            if end > 0 and doc[end - 1] == "/":
                continue
            opens += 1
    return opens, closes


def document_state_counts(docs):
    """Map hwkey -> StCt declared by the control fragment itself.

    The designer resolves states from the fragment (StCt), not from
    ProjectSymbol.StateCount, so that is the value the gate must compare.
    """
    out = {}
    for _wid, doc in docs.items():
        for head, _frag in top_g_fragments(doc):
            hk = attr(head, "hwkey")
            st = attr(head, "StCt")
            if hk and st is not None:
                try:
                    out[hk] = int(st)
                except ValueError:
                    pass
    return out


BAD_JSON_HINT = ("SymbolStateTextConfig", "SymbolStateMd5Config",
                 "ContentConfig", "GroupConfig", "DefaultDisplaySetting")


def verify_project(db_path, expect_encrypted=None, strict=True):
    """Structural gates that predict whether the designer can open it."""
    report = {"path": db_path, "errors": [], "warnings": [], "stats": {}}
    head = head_of(db_path)
    encrypted = is_encrypted_head(head)
    report["stats"]["encrypted"] = encrypted
    if expect_encrypted is not None and encrypted != expect_encrypted:
        report["errors"].append("unexpected file kind (head=%s)" % head.hex().upper())

    tmp = None
    path = db_path
    if encrypted:
        tmp = db_path + ".verify.sqlite"
        try:
            crypt("dec", db_path, tmp)
        finally:
            pass
        path = tmp

    try:
        conn = sqlite3.connect(path)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        # 1. schema completeness
        cur.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'")
        report["stats"]["tables"] = cur.fetchone()[0]
        for t in ("project", "haiwell", "window", "windowDocument",
                  "ProjectSymbol", "ProjectSymbolText"):
            cur.execute('SELECT COUNT(*) FROM "%s"' % t)
            n = cur.fetchone()[0]
            report["stats"][t] = n
            need = 1 if t in ("project", "haiwell") else 0
            if n < need:
                report["errors"].append("%s has %d rows (need >= %d)"
                                        % (t, n, need))
        if report["stats"].get("window", 0) < 1:
            report["errors"].append("no windows")

        # 2. every window has a document
        cur.execute("SELECT w.ID,w.Name,d.Document FROM window w "
                    "LEFT JOIN windowDocument d ON d.ID=w.ID")
        docs = {}
        for row in cur.fetchall():
            if not row["Document"]:
                report["errors"].append("window %s has empty Document"
                                        % row["Name"])
            docs[row["ID"]] = row["Document"] or ""

        # 3. XML validity + balanced tags
        import xml.etree.ElementTree as ET
        for wid, doc in docs.items():
            try:
                ET.fromstring(doc.encode("utf-8"))
            except Exception as e:
                report["errors"].append("window %s XML: %s" % (wid, e))
            try:
                opens, closes = g_tag_balance(doc)
            except Exception as e:
                report["warnings"].append("window %s tag scan: %s" % (wid, e))
            else:
                if opens != closes:
                    report["errors"].append(
                        "window %s unbalanced <g> (%d open / %d close)"
                        % (wid, opens, closes))

        # 4. state config keys must match StCt for every symbol
        cur.execute("SELECT * FROM ProjectSymbol")
        syms = cur.fetchall()
        by_hwkey = {}
        for s in syms:
            hk = s["Hwkey"]
            if hk in by_hwkey:
                report["errors"].append("duplicate hwkey %s" % hk)
            by_hwkey[hk] = s
        frag_stct = document_state_counts(docs)
        for s in syms:
            hk = s["Hwkey"]
            stct = frag_stct.get(hk, s["StateCount"] or 0)
            text_cfg = s["SymbolStateTextConfig"]
            if text_cfg:
                try:
                    keys = set(json.loads(text_cfg).keys())
                except Exception as e:
                    report["errors"].append(
                        "%s SymbolStateTextConfig bad JSON: %s" % (hk, e))
                    keys = set()
                if stct and len(keys) < int(stct):
                    report["errors"].append(
                        "%s declares %s states but text config has %s"
                        % (hk, stct, sorted(keys)))
            md5_cfg = s["SymbolStateMd5Config"]
            if md5_cfg:
                cfg = _json_load(md5_cfg, {})

                # A multi-state control is useless when every state
                # draws the same picture: the gallery collapses to one
                # image. Reject duplicates so a regression cannot ship.
                if cfg and int(stct or 0) > 1:
                    vals = [str(v) for v in cfg.values() if v]
                    if len(vals) != len(set(vals)):
                        report["errors"].append(
                            "%s has %d states but duplicate state artwork"
                            % (hk, len(vals)))
                for state, md5 in (cfg or {}).items():
                    if not md5:
                        report["errors"].append(
                            "%s state %s has empty md5" % (hk, state))
                    elif not os.path.isfile(os.path.join(CACHE, str(md5))):
                        report["warnings"].append(
                            "%s state %s md5 not in ImageCache (%s)"
                            % (hk, state, md5))

        # 5. JSON columns parse
        cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [r[0] for r in cur.fetchall()]
        bad_json = 0
        for t in tables:
            if t.startswith("sqlite_"):
                continue
            cols = [r[1] for r in cur.execute('PRAGMA table_info("%s")' % t)]
            for col in cols:
                if col not in BAD_JSON_HINT and not col.endswith("Config"):
                    continue
                for (v,) in cur.execute(
                        'SELECT "%s" FROM "%s" WHERE "%s" IS NOT NULL '
                        'AND typeof("%s")=\'text\'' % (col, t, col, col)):
                    s2 = (v or "").strip()
                    if not s2 or s2[0] not in "{[":
                        continue
                    try:
                        json.loads(s2)
                    except Exception as e:
                        bad_json += 1
                        report["errors"].append(
                            "%s.%s bad JSON: %s" % (t, col, e))
        report["stats"]["bad_json"] = bad_json

        # 6. every referenced image resolves and matches its hash
        missing = 0
        for (md5,) in cur.execute("SELECT PicMd5 FROM windowDocumentPicture"):
            p = os.path.join(CACHE, str(md5))
            if not os.path.isfile(p):
                missing += 1
        report["stats"]["pictures_missing_in_cache"] = missing
        if missing:
            report["warnings"].append("%d pictures missing from ImageCache"
                                      % missing)

        for (md5, src) in cur.execute(
                "SELECT PicMd5,SourcePicture FROM windowDocumentPicture "
                "WHERE SourcePicture IS NOT NULL"):
            if isinstance(src, str):
                src = src.encode("latin-1")
            if md5b(src) != md5:
                report["errors"].append(
                    "picture %s payload hash mismatch" % md5)

        # 7. nothing may be bound to a variable on a generated user page.
        # Official system windows keep their built-in references; treating
        # those inherited rows as generation output is a false failure.
        bound = 0
        user_window_ids = {str(r[0]) for r in cur.execute(
            "SELECT ID FROM window WHERE IFNULL(HwSys,0) <> 1")}
        for wid, v in cur.execute(
                "SELECT WinId, SymbolVariableUsing FROM ProjectSymbol "
                "WHERE SymbolVariableUsing IS NOT NULL "
                "AND TRIM(SymbolVariableUsing) NOT IN ('', '[]', 'null')"):
            if str(wid) in user_window_ids:
                bound += 1
        for wid, v in cur.execute(
                "SELECT ID, UsingVariables FROM window "
                "WHERE UsingVariables IS NOT NULL "
                "AND TRIM(UsingVariables) NOT IN ('', 'null')"):
            if str(wid) in user_window_ids:
                bound += 1
        report["stats"]["variable_bindings"] = bound
        if bound:
            report["errors"].append("%d controls still carry variable bindings"
                                    % bound)
        report["stats"]["variables"] = cur.execute(
            "SELECT COUNT(*) FROM variable").fetchone()[0]
        user_vars = cur.execute(
            "SELECT COUNT(*) FROM variable WHERE IFNULL(HwSys,0) <> 1"
        ).fetchone()[0]
        report["stats"]["user_variables"] = user_vars
        if user_vars:
            report["errors"].append(
                "%d user variables remain (only HwSys=1 built-ins allowed)"
                % user_vars)
        sys_names = {r[0] for r in cur.execute(
            "SELECT Name FROM variable WHERE IFNULL(HwSys,0)=1")}
        missing_sys = [n for n in REQUIRED_SYSTEM_VARS if n not in sys_names]
        report["stats"]["missing_system_variables"] = missing_sys
        if missing_sys:
            report["errors"].append(
                "missing runtime system variables: %s"
                % ", ".join(missing_sys))

        # 7b. every per-control bookkeeping row must name a live control
        live_syms = {s2["Hwkey"] for s2 in syms
                     if "Hwkey" in s2.keys() and s2["Hwkey"]}
        live_wins = {str(w) for w in docs}
        dangling = 0
        if "projectFontUse" in tables:
            for (hk,) in cur.execute(
                    "SELECT SymbolHwkey FROM projectFontUse"):
                if hk and str(hk).strip() and str(hk).strip() not in live_syms:
                    dangling += 1
        if "operateRecordConfig" in tables:
            for (wid, hk) in cur.execute(
                    "SELECT WinId, Hwkey FROM operateRecordConfig"):
                if wid is not None and str(wid).strip() not in live_wins:
                    dangling += 1
                elif hk and str(hk).strip() and str(hk).strip() not in live_syms:
                    dangling += 1
        report["stats"]["dangling_records"] = dangling
        if dangling:
            report["errors"].append(
                "%d dangling per-control records (runtime crash risk)"
                % dangling)

        # 8. WinId must be the page the control actually lives on
        doc_state = {}
        for wid, doc in docs.items():
            for head, _fr in top_g_fragments(doc or ""):
                hk = attr(head, "hwkey")
                if hk:
                    doc_state[hk] = wid
        wrong = 0
        user_windows = {str(r[0]) for r in cur.execute(
            "SELECT ID FROM window WHERE IFNULL(HwSys,0) <> 1")}
        for s2 in syms:
            # The reference pack legitimately carries symbols for its
            # system pages.  Only generated user-page symbols must appear
            # in the generated page documents.
            if str(s2["WinId"]) not in user_windows:
                continue
            hk = s2["Hwkey"]
            wid = doc_state.get(hk)
            if wid is None:
                wrong += 1
                if wrong <= 5:
                    report["errors"].append(
                        "%s is not in any page document" % hk)
                continue
            if str(s2["WinId"]) != str(wid):
                wrong += 1
                if wrong <= 5:
                    report["errors"].append(
                        "%s WinId=%s but lives on window %s"
                        % (hk, s2["WinId"], wid))
        report["stats"]["winid_mismatch"] = wrong

        # 9. project-level window references must resolve and the start
        # window must exist.  A dangling id in a bar config is enough
        # for the runtime to abort while initialising the shell.
        win_ids = {str(r[0]) for r in cur.execute("SELECT ID FROM window")}
        start_id = cur.execute(
            "SELECT StartWindowId FROM project LIMIT 1").fetchone()
        if start_id is None or str(start_id[0]) not in win_ids:
            report["errors"].append(
                "StartWindowId %s is not an existing window"
                % (start_id[0] if start_id else None))
        import xml.etree.ElementTree as _ET
        for col in ("DockBarConfig",):
            for (raw,) in cur.execute('SELECT "%s" FROM project' % col):
                if not raw or not str(raw).strip():
                    continue
                try:
                    root = _ET.fromstring(str(raw))
                except Exception as e:
                    report["errors"].append("%s is not valid XML: %s"
                                            % (col, e))
                    continue
                for el in root.iter():
                    wid = el.get("id")
                    if wid and str(wid) not in win_ids:
                        report["errors"].append(
                            "%s references missing window %s" % (col, wid))

        # 10. group library must carry EVERY (page, group) combination.
        # The designer opens the project even when this table is sparse,
        # but the runtime then fails to resolve controls on all pages
        # except the first one using the group, leaving the window blank.
        combos = [tuple(r) for r in cur.execute(
            "SELECT DISTINCT SymbolGroupId, WinId FROM ProjectSymbol "
            "WHERE SymbolGroupId IS NOT NULL AND SymbolGroupId <> ''")]
        lib_counts = {}
        for (gid,) in cur.execute(
                "SELECT SymbolGroupId FROM ProjectSymbolGroupLibrary"):
            lib_counts[gid] = lib_counts.get(gid, 0) + 1
        need_counts = {}
        for gid, _wid in combos:
            need_counts[gid] = need_counts.get(gid, 0) + 1
        report["stats"]["group_pairs"] = len(combos)
        report["stats"]["group_rows"] = sum(lib_counts.values())
        for gid, need in sorted(need_counts.items()):
            have = lib_counts.get(gid, 0)
            if have != need:
                report["errors"].append(
                    "group %s: %d rows for %d page(s) - page dimension missing"
                    % (gid, have, need))
        for gid in sorted(set(lib_counts) - set(need_counts)):
            report["warnings"].append(
                "group %s is in the library but no control uses it" % gid)

        # 11. every state resolves: config -> library -> picture
        lib_groups = {}
        for g in cur.execute("SELECT * FROM ProjectSymbolGroupLibrary"):
            lib_groups[g["SymbolGroupId"]] = g["GroupConfig"] or ""
        lib_syms = {}
        for it in cur.execute("SELECT * FROM ProjectSymbolLibrary"):
            lib_syms[it["SymbolId"]] = it["PicMd5"]
        for s2 in syms:
            gid = s2["SymbolGroupId"]
            stct = int(s2["StateCount"] or 0)
            if not gid or stct < 2:
                continue
            raw = lib_groups.get(gid)
            if raw is None:
                report["errors"].append(
                    "%s state group %s missing from library" % (s2["Hwkey"], gid))
                continue
            try:
                cfg = json.loads(raw)
            except Exception as e:
                report["errors"].append(
                    "%s group config bad JSON: %s" % (s2["Hwkey"], e))
                continue
            if len(cfg) != stct:
                report["errors"].append(
                    "%s group has %d states, symbol says %d"
                    % (s2["Hwkey"], len(cfg), stct))
            md5cfg = _json_load(s2["SymbolStateMd5Config"], {}) or {}
            for st, sid in cfg.items():
                if sid == "NoDisplay":
                    continue
                if sid not in lib_syms:
                    report["errors"].append(
                        "%s state %s -> %s missing from symbol library"
                        % (s2["Hwkey"], st, sid))
                    continue
                md5 = lib_syms[sid]
                if not md5:
                    report["errors"].append(
                        "%s state %s has no picture" % (s2["Hwkey"], st))
                elif md5cfg.get(st) != md5:
                    report["errors"].append(
                        "%s state %s picture mismatch (md5 %s vs library %s)"
                        % (s2["Hwkey"], st, md5cfg.get(st), md5))

    finally:
        try:
            conn.close()
        except Exception:
            pass
        if tmp and os.path.isfile(tmp):
            for _ in range(3):
                try:
                    os.remove(tmp)
                    break
                except OSError:
                    time.sleep(0.3)
    report["ok"] = not report["errors"]
    return report




# ---------------------------------------------------------------- scenes
C_TEXT = "#E9EFF6"
C_DIM = "#94A4B6"
C_ACCENT = "#F0A63C"
C_OK = "#3EC38A"
C_CARD = "#1B2330"
C_WARN = "#E05C5C"


def scene_demo(builder):
    """A four-page demo that exercises every supported control kind."""
    p_over = builder.new_page("运行总览")
    p_man = builder.new_page("手动操作")
    p_par = builder.new_page("参数设置")
    p_alarm = builder.new_page("报警记录")

    # ---- page 1: overview
    builder.clone(p_over, "text", 32, 24, 520, 30, "暖通风柜 · 运行总览",
                  color=C_TEXT, size=20, bold=True, align="left")
    builder.clone(p_over, "text", 700, 30, 292, 20,
                  "Haiwell Cloud Scada 3.50", color=C_DIM, size=11,
                  align="right")

    cards = [
        ("柜内温度", "23.6", "°C", C_OK, "$AI_Temp"),
        ("风机转速", "1280", "rpm", C_ACCENT, "$AI_Fan"),
        ("面风速", "0.52", "m/s", C_OK, "$AI_Wind"),
        ("门开度", "0", "%", C_DIM, "$AI_Door"),
    ]
    for i, (label, value, unit, color, var) in enumerate(cards):
        x = 28 + i * 246
        builder.clone(p_over, "shape", x, 84, 226, 132, fill=C_CARD)
        builder.clone(p_over, "text", x + 16, 96, 194, 20, label,
                      color=C_DIM, size=12, align="left")
        builder.clone(p_over, "number", x + 14, 122, 210, 46, value,
                      color=color, size=30, variable=var)
        builder.clone(p_over, "text", x + 16, 176, 194, 18, unit,
                      color=C_DIM, size=11, align="left")
        builder.clone(p_over, "lamp", x + 186, 96, 26, 26,
                      variable=var, color=color)

    builder.clone(p_over, "shape", 28, 232, 466, 268, fill=C_CARD)
    builder.clone(p_over, "text", 44, 244, 300, 20, "运行状态",
                  color=C_TEXT, size=13, bold=True, align="left")
    rows = [
        ("系统通讯", True), ("风机运行", True), ("照明状态", False),
        ("阀门反馈", True), ("急停回路", False),
    ]
    for i, (label, on) in enumerate(rows):
        y = 276 + i * 42
        builder.clone(p_over, "text", 60, y, 220, 22, label,
                      color=C_DIM, size=12, align="left")
        builder.clone(p_over, "lamp", 300, y + 2, 22, 22,
                      variable="$DI_%d" % (i + 1),
                      color=C_OK if on else C_WARN)
        builder.clone(p_over, "text", 336, y, 120, 22,
                      "正常" if on else "停止",
                      color=C_OK if on else C_WARN, size=12, align="left")

    builder.clone(p_over, "shape", 510, 232, 486, 268, fill=C_CARD)
    builder.clone(p_over, "text", 526, 244, 300, 20, "最近报警",
                  color=C_TEXT, size=13, bold=True, align="left")
    alarms = [("10:24:11", "面风速偏低", C_WARN),
              ("10:31:02", "过滤器压差高", C_ACCENT),
              ("11:02:45", "照明回路断开", C_DIM)]
    for i, (t, msg, col) in enumerate(alarms):
        y = 280 + i * 40
        builder.clone(p_over, "text", 526, y, 90, 22, t,
                      color=C_DIM, size=11, align="left")
        builder.clone(p_over, "text", 620, y, 360, 22, msg,
                      color=col, size=12, align="left")

    # ---- page 2: manual
    builder.clone(p_man, "text", 32, 24, 520, 30, "手动操作",
                  color=C_TEXT, size=20, bold=True, align="left")
    ops = [("风机启停", "$M_FanRun"), ("照明开关", "$M_Light"),
           ("阀门开", "$M_ValveOpen"), ("阀门关", "$M_ValveClose"),
           ("报警消音", "$M_Buzzer"), ("复位", "$M_Reset")]
    for i, (label, var) in enumerate(ops):
        col = i % 2
        row = i // 2
        x = 60 + col * 470
        y = 110 + row * 130
        builder.clone(p_man, "shape", x, y, 430, 100, fill=C_CARD)
        builder.clone(p_man, "text", x + 24, y + 18, 220, 26, label,
                      color=C_TEXT, size=14, bold=True, align="left")
        builder.clone(p_man, "switch", x + 320, y + 24, 72, 52,
                      variable=var, text="")
        builder.clone(p_man, "lamp", x + 250, y + 38, 24, 24,
                      variable=var, color=C_OK)

    # ---- page 3: parameters
    builder.clone(p_par, "text", 32, 24, 520, 30, "参数设置",
                  color=C_TEXT, size=20, bold=True, align="left")
    params = [("温度上限", "$P_TempHigh", "26.0", "°C"),
              ("温度下限", "$P_TempLow", "18.0", "°C"),
              ("面风速设定", "$P_WindSet", "0.50", "m/s"),
              ("报警延时", "$P_Delay", "5", "s")]
    for i, (label, var, val, unit) in enumerate(params):
        y = 90 + i * 86
        builder.clone(p_par, "shape", 60, y, 900, 70, fill=C_CARD)
        builder.clone(p_par, "text", 84, y + 22, 260, 26, label,
                      color=C_TEXT, size=14, align="left")
        builder.clone(p_par, "number", 380, y + 14, 300, 42, val,
                      color=C_ACCENT, size=22, variable=var)
        builder.clone(p_par, "text", 700, y + 24, 120, 24, unit,
                      color=C_DIM, size=12, align="left")

    # ---- page 4: alarms
    # The alarm page must use the real HWAlarmTableControlNew.  Drawing a
    # fake table out of text blocks both misses the control contract and
    # pushes the last column outside the 1024px canvas.
    builder.clone(p_alarm, "text", 32, 24, 520, 30, "报警记录",
                  color=C_TEXT, size=20, bold=True, align="left")
    builder.clone(p_alarm, "alarmtable", 28, 76, 968, 400)

    # ---- navigation on every page
    for page in builder.pages:
        for i, target in enumerate([p_over, p_man, p_par, p_alarm]):
            x = 32 + i * 116
            builder.clone(page, "nav", x, 520, 108, 56,
                          text=["总览", "手动", "参数", "报警"][i],
                          color=C_TEXT, size=12, target_page=target)

# ---------------------------------------------------------------- CLI
def _print_report(rep):
    st = rep["stats"]
    print("  file      : %s" % rep["path"])
    print("  encrypted : %s | tables %s | windows %s | symbols %s"
          % (st.get("encrypted"), st.get("tables"), st.get("window"),
             st.get("ProjectSymbol")))
    print("  texts %s | pictures %s"
          % (st.get("ProjectSymbolText"), st.get("windowDocumentPicture")))
    for w in rep["warnings"][:10]:
        print("  WARN  %s" % w)
    for e in rep["errors"][:20]:
        print("  ERROR %s" % e)
    print("  RESULT    : %s" % ("PASS" if rep["ok"] else "FAIL"))


def cmd_build(args):
    ref = Reference(args.ref)
    try:
        b = ProjectBuilder(ref, args.width, args.height,
                           base_path=(getattr(args, "base", None)
                                      or getattr(ref, "paths", [None])[0]))
        if args.scene == "demo":
            scene_demo(b)
        elif args.scene == "custom":
            spec_path = getattr(args, "spec", None)
            if not spec_path:
                raise GenError(
                    "custom scene requires --spec <file.json>; "
                    "see examples/minimal.json")
            import hw_scene_spec
            hw_scene_spec.build(b, spec_path)
        else:
            raise GenError(
                "unsupported scene %r in the portable skill; use "
                "--scene custom --spec <file.json>" % args.scene)
        info = build_plain(b, args.out, args.name, args.ref,
                           getattr(args, "base", None))
    finally:
        ref.close()
    print("built  page=%d symbol=%d picture=%d" % (
        info["pages"], info["symbols"], info["pictures"]))
    print("plain  %s" % info["path"])
    return 0


def cmd_package(args):
    msg = crypt("enc", args.input, args.out)
    print(msg)
    return 0


def cmd_unpack(args):
    msg = crypt("dec", args.input, args.out)
    print(msg)
    return 0


def cmd_verify(args):
    """Run the documented structural audit instead of a second rule set."""
    if args.expect_encrypted is not None:
        actual = is_encrypted_head(head_of(args.input))
        if actual != bool(args.expect_encrypted):
            print("ERROR: expected encrypted=%s but file has encrypted=%s"
                  % (bool(args.expect_encrypted), actual), file=sys.stderr)
            return 1
    audit_py = os.path.join(HERE, "audit_project.py")
    cmd = [sys.executable, audit_py, "--input", args.input,
           "--binding-policy", "unbound"]
    if getattr(args, "require_new_alarm", False):
        cmd.append("--require-new-alarm")
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    print(proc.stdout, end="")
    if proc.returncode != 0:
        print(proc.stderr, end="", file=sys.stderr)
    return proc.returncode

def cmd_demo(args):
    """Build the built-in demo through the same make pipeline."""
    return cmd_make(argparse.Namespace(
        ref=args.ref, out_dir=args.out_dir, name=args.name,
        width=args.width, height=args.height, scene="demo",
        spec=None, base=None, theme="graphite",
        require_new_alarm=getattr(args, "require_new_alarm", False)))

def cmd_render(args):
    import hw_preview
    import sqlite3 as _sq
    src = args.input
    tmp = None
    if is_encrypted_head(head_of(src)):
        tmp = src + ".render.sqlite"
        crypt("dec", src, tmp)
        src = tmp
    os.makedirs(args.out_dir, exist_ok=True)
    try:
        conn = _sq.connect(src)
        rows = list(conn.execute(
            "SELECT d.ID, w.Name, w.Width, w.Height, d.Document "
            "FROM windowDocument d JOIN window w ON w.ID=d.ID "
            "WHERE IFNULL(w.HwSys,0) <> 1 ORDER BY d.ID"))
        for wid, name, width, height, doc in rows:
            html = os.path.join(args.out_dir, "page%02d.html" % wid)
            png = os.path.join(args.out_dir, "page%02d.png" % wid)
            hw_preview.write_preview_html(doc or "", html, width, height)
            hw_preview.screenshot(html, os.path.abspath(png), width, height)
            print("page %-2s %-14s %s" % (wid, name, os.path.abspath(png)))
        conn.close()
    finally:
        if tmp and os.path.isfile(tmp):
            os.remove(tmp)
    return 0


def cmd_audit(args):
    import hw_audit
    import sqlite3 as _sq
    src = args.input
    tmp = None
    if is_encrypted_head(head_of(src)):
        tmp = src + ".audit.sqlite"
        crypt("dec", src, tmp)
        src = tmp
    try:
        rows, probs = hw_audit.audit(src, args.width, args.height)
        print("pages: %d" % len(rows))
        for p in probs:
            print("  ", p)
        print("problems: %d" % len(probs))
        return 0 if not probs else 1
    finally:
        if tmp and os.path.isfile(tmp):
            os.remove(tmp)


def cmd_make(args):
    """Build, audit, package, audit and decrypt-audit in one command."""
    os.makedirs(args.out_dir, exist_ok=True)
    plain = os.path.join(args.out_dir, args.name + ".sqlite")
    hwdev = os.path.join(args.out_dir, args.name + ".hwdev")
    roundtrip = os.path.join(args.out_dir, args.name + ".roundtrip.sqlite")
    audit_py = os.path.join(HERE, "audit_project.py")

    def audit_one(label, target):
        print("\n%s" % label)
        cmd = [sys.executable, audit_py, "--input", target,
               "--binding-policy", "unbound"]
        if getattr(args, "require_new_alarm", False):
            cmd.append("--require-new-alarm")
        proc = subprocess.run(
            cmd,
            capture_output=True, text=True, encoding="utf-8",
            errors="replace")
        print(proc.stdout, end="")
        if proc.returncode != 0:
            print(proc.stderr, end="", file=sys.stderr)
            return False
        return True

    print("[1/5] build  scene=%s" % args.scene)
    rc = cmd_build(argparse.Namespace(
        ref=args.ref, out=plain, name=args.name, width=args.width,
        height=args.height, scene=args.scene, spec=args.spec,
        theme=getattr(args, "theme", "graphite"),
        base=getattr(args, "base", None)))
    if rc:
        return rc

    if not audit_one("[2/5] structural audit (plain)", plain):
        return 1

    print("\n[3/5] package")
    print(crypt("enc", plain, hwdev))

    if not audit_one("[4/5] structural audit (hwdev)", hwdev):
        return 1

    print("\n[5/5] decrypt round-trip audit")
    print(crypt("dec", hwdev, roundtrip))
    if not audit_one("[5/5] structural audit (round-trip)", roundtrip):
        return 1

    print("\nOK  %s" % os.path.abspath(hwdev))
    return 0

def main(argv=None):
    ap = argparse.ArgumentParser(prog="hwgen")
    sub = ap.add_subparsers(dest="cmd")

    def common(p):
        # None means "use every reference database" (see DEFAULT_REFS).
        # Passing a single file hides charts / alarm table / WordLamp.
        p.add_argument("--ref", default=None)
        p.add_argument("--base", default=None,
                       help="plain project used as the row-level base "
                            "(system windows, metadata); templates still "
                            "come from --ref")

    p = sub.add_parser("build")
    common(p)
    p.add_argument("--out", required=True)
    p.add_argument("--name", default="Demo")
    p.add_argument("--width", type=int, default=1024)
    p.add_argument("--height", type=int, default=600)
    p.add_argument("--scene", default="custom",
                   choices=("custom", "demo"))
    p.add_argument("--spec", default=None)
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("package")
    p.add_argument("--in", dest="input", required=True)
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_package)

    p = sub.add_parser("unpack")
    p.add_argument("--in", dest="input", required=True)
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_unpack)

    p = sub.add_parser("verify")
    p.add_argument("--in", dest="input", required=True)
    p.add_argument("--expect-encrypted", action="store_true", default=None)
    p.add_argument("--require-new-alarm", action="store_true", default=False,
                   help="require exactly one HWAlarmTableControlNew user control")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("render")
    p.add_argument("--in", dest="input", required=True)
    p.add_argument("--out-dir", required=True)
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("audit")
    p.add_argument("--in", dest="input", required=True)
    p.add_argument("--width", type=int, default=1024)
    p.add_argument("--height", type=int, default=600)
    p.set_defaults(func=cmd_audit)

    p = sub.add_parser("make")
    common(p)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--name", default="Project")
    p.add_argument("--width", type=int, default=1024)
    p.add_argument("--height", type=int, default=600)
    p.add_argument("--scene", default="custom",
                   choices=("custom", "demo"))
    p.add_argument("--spec", default=None)
    p.add_argument("--require-new-alarm", action="store_true", default=False,
                   help="require exactly one new alarm table in the project")
    p.set_defaults(func=cmd_make)

    p = sub.add_parser("demo")
    common(p)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--name", default="Demo")
    p.add_argument("--width", type=int, default=1024)
    p.add_argument("--height", type=int, default=600)
    p.add_argument("--require-new-alarm", action="store_true", default=False,
                   help="require exactly one new alarm table in the project")
    p.set_defaults(func=cmd_demo)

    args = ap.parse_args(argv)
    if not getattr(args, "func", None):
        ap.print_help()
        return 2
    try:
        return args.func(args)
    except GenError as e:
        print("ERROR: %s" % e, file=sys.stderr)
        return 1


# Late import: hw_controls imports hwgen for shared helpers, so it can
# only be bound once this module is fully defined.  When this file runs as
# a script the module is "__main__"; alias it so hw_controls does not load
# a second, half-initialised copy of this file.
if __name__ == "__main__":
    sys.modules.setdefault("hwgen", sys.modules[__name__])

from hw_controls import Page, ProjectBuilder, strip_bindings  # noqa: E402,F401


if __name__ == "__main__":
    sys.exit(main())
