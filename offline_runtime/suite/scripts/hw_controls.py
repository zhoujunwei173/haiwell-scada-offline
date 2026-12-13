"""Control composition for the Haiwell project generator.

Every control is cloned from an official project and then rewritten:
  * WinId is the 1-based id of the page that owns the control;
  * no control keeps a variable binding - navigation jumps by window id,
    so even it is stored unbound;
  * text is written into all four places the designer reads it from:
    the SVG textBlock, the SVG Txt attribute, ProjectSymbol state text
    and ProjectSymbolText rows;
  * a multi-state control publishes a real group library entry so the
    designer can show one distinct picture per state.
"""
from __future__ import annotations

from html import escape
import json
import os
import re
import sqlite3

import hw_stateart
import hwgen as H

FLAT_STATE_KINDS = ("lamp", "switch", "mutisw", "wordlamp")
TEXT_KINDS = ("text", "number", "input", "txtshow")
OPAQUE_KINDS = ("alarmtable", "barchart", "piechart")


def _style(size, bold):
    return (("%.6f" % float(size)) if size else "14.000006",
            ("%.6f" % (float(size) * 1.3334)) if size else "18.662008",
            "Bold" if bold else "Regular")


def numeric_placeholder(int_num=3, decimals=0, suffix=""):
    """Placeholder digits Haiwell itself paints in an unbound number field.

    Official NumShowIput instances do not get their value from Txt; the
    designer builds an all-8s mask from IntNum / DcmPls.  The template
    also carries that same mask in its text block, so a control with an
    empty text block renders as a blank box.  Keep the official mask
    without turning it into a real reading or a variable binding.
    """
    whole = "8" * max(1, int(int_num or 1))
    if int(decimals or 0) > 0:
        whole += "." + ("8" * int(decimals))
    return whole + (suffix or "")


def numeric_mask_from_fragment(frag):
    """Read the IntNum / DcmPls mask of a cloned NumShowIput fragment."""
    head = frag[:frag.find(">") + 1]
    try:
        int_num = int(H.attr(head, "IntNum") or 3)
    except Exception:
        int_num = 3
    try:
        decimals = int(H.attr(head, "DcmPls") or 0)
    except Exception:
        decimals = 0
    return numeric_placeholder(int_num, decimals)


def project_max_serial(path):
    """Highest control serial already used by a Haiwell project.

    The designer numbers a newly dropped control after the highest serial
    present in the project it was opened from.  Starting again at zero
    (or at a fixed 10000 offset) either collides with a system control or
    makes the project look machine generated.
    """
    if not path or not os.path.isfile(path):
        return 0
    highest = 0
    try:
        conn = sqlite3.connect(path)
        try:
            for table in ("ProjectSymbol", "ProjectSymbolText"):
                try:
                    rows = conn.execute('SELECT Hwkey FROM "%s"' % table)
                except sqlite3.Error:
                    continue
                for (hwkey,) in rows:
                    m = re.search(r"_(\d+)_(\d+)$", str(hwkey or ""))
                    if m:
                        highest = max(highest, int(m.group(2)))
            try:
                rows = conn.execute("SELECT Document FROM windowDocument")
            except sqlite3.Error:
                rows = []
            for (doc,) in rows:
                if not doc:
                    continue
                for head, _frag in H.all_g_fragments(doc):
                    m = re.search(r"_(\d+)_(\d+)$",
                                  H.attr(head, "hwkey") or "")
                    if m:
                        highest = max(highest, int(m.group(2)))
        finally:
            conn.close()
    except sqlite3.Error:
        return 0
    return highest


def flat_state_cfg(labels, colors, size, bold):
    """ContentConfig shape used by ProjectSymbolText of lamp-like controls."""
    s, sh, fs = _style(size, bold)
    out = {}
    for i, label in enumerate(labels):
        col = colors[i] if colors and i < len(colors) else (
            colors[0] if colors else "#E9EFF6")
        out[str(i)] = {"c": col, "t": label or "", "f": "微软雅黑",
                       "fe": "Microsoft YaHei", "s": s, "sh": sh,
                       "fs": fs, "u": "0", "st": "0"}
    return json.dumps(out, ensure_ascii=False, indent=2)


def single_text_cfg(text, color, size, bold, english=False):
    """ContentConfig of a plain text control (TxtBlock / NumShowIput ...).

    Official projects store one flat object per language here - *not* a
    per-state map.  Shape verified against water_plain / kiln_plain.
    """
    s, sh, fs = _style(size, bold)
    if english:
        sh = "%.6f" % (float(size or 14) * 1.23) if size else "19.680000"
    return json.dumps({
        "t": text or "",
        "f": "Arial" if english else "微软雅黑",
        "fe": "Arial" if english else "Microsoft YaHei",
        "s": s, "sh": float(sh), "fs": fs, "u": 0, "st": 0,
    }, ensure_ascii=False, indent=2)


class Page:
    def __init__(self, name, index, width, height, canvas, english_name=None):
        self.name = name
        self.index = index          # window table ID, used as WinId
        self.english_name = english_name or H._slug(name)
        self.width = width
        self.height = height
        self.canvas = canvas
        self.fragments = []
        self.symbols = []
        self.texts = []
        self.pictures = []

def nested_state_cfg(labels, colors, size, bold, keys=None):
    """SymbolStateTextConfig shape: one nested block per state."""
    s, sh, fs = _style(size, bold)
    n = max(len(labels), len(keys or []), 1)
    out = {}
    for i in range(n):
        col = colors[i] if colors and i < len(colors) else (
            colors[0] if colors else "#E9EFF6")
        label = labels[i] if i < len(labels) else (
            labels[0] if labels else "")
        zh = {"t": label or "", "f": "微软雅黑",
              "fe": "Microsoft YaHei", "s": s, "sh": sh, "fs": fs,
              "u": 0, "st": 0}
        en = {"t": label or "", "f": "Arial", "fe": "Arial", "s": s,
              "sh": sh, "fs": fs, "u": 0, "st": 0}
        out[str(i)] = {"c": col, "ism": 1,
                       "single": dict(zh), "zh_0": dict(zh),
                       "en_0": dict(en)}
    return json.dumps(out, ensure_ascii=False, indent=2)



def fit_alarm_columns(content, width):
    """Scale the new alarm table's column widths to its control box.

    The official template ships six visible columns whose InputCharas
    values add up to roughly 1.5x a normal page.  The runtime lays the
    header out from those values and does not clip it to the symbol, so
    the right-hand columns spill past the table card.  Keep every column
    that the template enables, but scale the character counts down until
    the total fits the requested pixel width.
    """
    if not content:
        return content
    try:
        data = json.loads(content)
    except Exception:
        return content
    cols = data.get("NewHWAlarmContent")
    if not isinstance(cols, list):
        return content
    enabled = [c for c in cols if str(c.get("Checked", "")).lower() == "true"]
    if not enabled:
        return content

    def chars(c):
        try:
            return max(1, int(c.get("InputCharas") or 1))
        except Exception:
            return 1

    total = sum(chars(c) for c in enabled)
    # Measured from the runtime: one InputCharas unit is about 17.7px.
    max_total = max(len(enabled) * 3, int((float(width) - 12.0) / 17.7))
    if total > max_total:
        for c in enabled:
            old = chars(c)
            c["InputCharas"] = str(max(3, int(round(old * max_total / total))))
        enabled.sort(key=chars, reverse=True)
        idx = 0
        while sum(chars(c) for c in enabled) > max_total:
            c = enabled[idx % len(enabled)]
            c["InputCharas"] = str(max(3, chars(c) - 1))
            idx += 1
    return json.dumps(data, ensure_ascii=False, indent=2)


def _set_root_box(frag, x, y, w, h):
    """Write the symbol box used by the compiler's runtime exporter.

    The designer paints the outer transform and the inner SVG; it does
    not use these cache attributes for placement.  The compiler, on the
    other hand, needs them to emit left/top/width/height in page JS.  They
    therefore have to stay in the project, while textBlock coordinates
    remain local (see _place_text).
    """
    m = re.search(r"<g\b[^>]*>", frag)
    if not m:
        return frag
    tag = m.group(0)
    box = (("positionLeft", H.fmt(x)), ("positionTop", H.fmt(y)),
           ("positionWidth", H.fmt(w)), ("positionHeight", H.fmt(h)))
    for name, value in box:
        pat = r"\s+" + re.escape(name) + r'="[^"]*"'
        if re.search(pat, tag):
            tag = re.sub(pat, ' %s="%s"' % (name, value), tag, count=1)
        else:
            tag = tag[:-1].rstrip() + ' %s="%s">' % (name, value)
    return frag[:m.start()] + tag + frag[m.end():]

def _resize_inner(frag, w, h):
    """Give a cloned control its real pixel size.

    Official fragments keep a 100x100 (or 163x42) local box and scale it
    with matrix().  Scaling text that way stretches the glyphs whenever a
    control is not square, so every control is placed with an identity
    transform and its inner picture / text box sized in pixels.
    """
    def rep(m):
        tag = m.group(0)
        self_close = tag.rstrip().endswith("/>")
        t = re.sub(r'\swidth="[^"]*"', "", tag)
        t = re.sub(r'\sheight="[^"]*"', "", t).rstrip()
        if self_close:
            t = t[:-2].rstrip()
            return '%s width="%s" height="%s" />' % (t, H.fmt(w), H.fmt(h))
        return '%s width="%s" height="%s">' % (t[:-1].rstrip(), H.fmt(w),
                                               H.fmt(h))

    frag = re.sub(r'<image\b[^>]*localid="si"[^>]*>', rep, frag, count=1)
    frag = re.sub(r'<textBlock\b[^>]*localid="[^"]*"[^>]*>',
                  rep, frag, count=1)
    return frag


def _resize_inner_100(frag, w, h):
    """Keep a template's 100x100 local canvas before scaling it."""
    def rep(m):
        tag = m.group(0)
        self_close = tag.rstrip().endswith("/>")
        t = re.sub(r'\swidth="[^"]*"', "", tag)
        t = re.sub(r'\sheight="[^"]*"', "", t).rstrip()
        if self_close:
            t = t[:-2].rstrip()
            return '%s width="100" height="100" />' % t
        return '%s width="100" height="100">' % t[:-1].rstrip()
    frag = re.sub(r'<image\b[^>]*localid="si"[^>]*>', rep, frag, count=1)
    frag = re.sub(r'<textBlock\b[^>]*localid="[^"]*"[^>]*>', rep, frag, count=1)
    return frag


def _scale_inner_100(frag, w, h):
    """Draw text in the 100x100 local canvas the matrix scales to pixels."""
    def rep(m):
        tag = m.group(0)
        t = re.sub(r'\s+(?:x|y|width|height)="[^"]*"', "", tag)
        return '%s x="0" y="0" width="100" height="100">' % t[:-1].rstrip()
    return re.sub(r'<textBlock\b[^>]*localid="[^"]*"[^>]*>', rep, frag, count=1)


def _place_text(frag, x, y, w, h):
    """Place text in the control's *local* SVG coordinate system.

    Haiwell source documents use the outer transform for page placement
    and keep the inner textBlock at local coordinates (0,0 for a box
    that fills the control).  The compiler converts that combination
    into the absolute position used by the runtime.  Writing page
    coordinates here made the designer apply the translation twice.
    """
    def rep(m):
        tag = m.group(0)
        t = re.sub(r'\s+(?:x|y|width|height)="[^"]*"', "", tag)
        return '%s x="%s" y="%s" width="%s" height="%s">' % (
            t[:-1].rstrip(), H.fmt(x), H.fmt(y), H.fmt(w), H.fmt(h))
    return re.sub(r'<textBlock\b[^>]*localid="[^"]*"[^>]*>', rep, frag, count=1)


def strip_bindings(frag):
    """Clear every variable binding left by the cloned official control.

    Official unbound controls keep Prop="" but omit Prop-id entirely, so
    that is exactly what we produce (never -id="0").  Nested collections
    (trend curves) carry CurveVar / CurveVar-id too, so the scrub also
    covers any *Var attribute whose value is not a boolean flag.
    """
    def scrub(m):
        """Blank a variable-valued *Var attribute, keep boolean flags."""
        name, val = m.group(2), m.group(3).strip()
        if name in ("DifVar", "ThldIsVar"):
            return m.group(0)
        if val in ("", "true", "false", "0", "1"):
            return m.group(0)
        return '%s%s=""' % (m.group(1), name)

    for prop in H.VAR_PROPS:
        frag = H.set_attr(frag, prop, "")
        frag = re.sub(r"\s+" + re.escape(prop) + r'-id="[^"]*"', "", frag)
    frag = re.sub(r'([\s])([A-Za-z0-9_\-]+Var)="([^"]*)"', scrub, frag)
    frag = re.sub(r'\s+[A-Za-z0-9_\-]+Var-id="[^"]*"', "", frag)
    # any remaining attribute carrying a raw $variable reference
    frag = re.sub(r'\s+[A-Za-z0-9_\-]+="\$[^"]*"', "", frag)
    return frag


class ProjectBuilder:
    """Compose pages out of official controls and their record sets."""

    def __init__(self, ref, width=1024, height=600, cache=H.CACHE,
                 base_path=None):
        self.ref = ref
        self.width = width
        self.height = height
        self.cache = cache
        self.pages = []
        self.first_page_id = 101
        # Haiwell numbers controls the way its designer does:
        #   id      -> <SymType>_<serial within this page>
        #   hwkey   -> <SymType>_<global serial>_<global serial>
        # The global serial is shared by every page and continues from the
        # highest serial already present in the base project.  A fixed
        # 10000 offset looked machine-generated and is not what the
        # designer writes when a user drags a control onto a page.
        # ``base_path`` is the project copied by build_plain.  Its
        # system windows already own serials 1..N; continue after them
        # instead of restarting (which would duplicate a system hwkey).
        if base_path is None:
            base_path = ref.paths[0] if getattr(ref, "paths", None) else None
        self.global_serial = project_max_serial(base_path)
        self.page_serial = {}
        self.group_rows = []
        self.library_rows = []
        self._group_ids = set()
        self._library_ids = set()
        self.art_trace = []

    # -- pages ---------------------------------------------------
    def new_page(self, name, canvas=None, english_name=None, *, width=None,
                 height=None):
        # The official reference keeps 19 built-in system windows on IDs
        # 2..20.  User pages use a separate id range so replacing the
        # scene never overwrites those windows, their documents, their
        # symbols or their state galleries.
        color = canvas or self.ref.canvas_color()
        try:
            hw_stateart.set_theme(color)
        except Exception:
            pass
        p = Page(name, self.first_page_id + len(self.pages),
                 self.width if width is None else width,
                 self.height if height is None else height,
                 color, english_name)
        self.pages.append(p)
        return p

    def _next_ids(self, symtype, page_index=None):
        self.global_serial += 1
        key = page_index if page_index is not None else 0
        n = self.page_serial.get(key, 0) + 1
        self.page_serial[key] = n
        return self.global_serial, n

    def add_flow_pipe(self, page, points, color="#38BDF8", width=4,
                      dasharray="10 10", enable=False, express="",
                      direction="forward"):
        """Add a native Haiwell Polyline_Water (水流动画) SVG primitive.

        Exact schema verified against Haiwell 3.50.1.19 factory output:
          <polyline points=" x1 y1 ..." stroke="..." fill="none"
            text-color="#000000" text-anchor="center" vertical-align="middle"
            id="polyline_N" hwkey="polyline_N_<serial>" titleType="Polyline_Water"
            stroke-width="4" stroke-dasharray="10 10" hw-waterAmimation="true"
            animate-flow-Enable="true|false" [animate-flow-StartExpress="..."]
            animate-flow-Direction="forward|back"
            transform="matrix(1, 0, 0, 1, 0, 0)" ></polyline>
        """
        if not points or len(points) < 2:
            raise H.GenError("flowpipe requires at least 2 [x, y] points")
        g_serial, _ = self._next_ids("polyline", page.index)
        idx_map = getattr(self, "_polyline_serial", None)
        if idx_map is None:
            idx_map = {}
            self._polyline_serial = idx_map
        pn = idx_map.get(page.index, 0) + 1
        idx_map[page.index] = pn
        el_id = "polyline_%d" % pn
        hwkey = "polyline_%d_%d" % (pn, g_serial)
        pts_str = " " + " ".join(
            "%d %d" % (int(round(float(pt[0]))), int(round(float(pt[1]))))
            for pt in points
        )
        stroke = str(color or "#38BDF8")
        sw = max(1, int(round(float(width or 4))))
        dash = str(dasharray or "10 10")
        dir_val = "back" if str(direction or "").lower() in ("back", "reverse", "backward") else "forward"
        expr = str(express or "").strip()
        en = "true" if (enable or expr) else "false"
        attrs = [
            'points="%s"' % escape(pts_str, quote=True),
            'stroke="%s"' % escape(stroke, quote=True),
            'fill="none"',
            'text-color="#000000"',
            'text-anchor="center"',
            'vertical-align="middle"',
            'id="%s"' % escape(el_id, quote=True),
            'hwkey="%s"' % escape(hwkey, quote=True),
            'titleType="Polyline_Water"',
            'stroke-width="%d"' % sw,
            'stroke-dasharray="%s"' % escape(dash, quote=True),
            'hw-waterAmimation="true"',
            'animate-flow-Enable="%s"' % en,
        ]
        if expr:
            attrs.append('animate-flow-StartExpress="%s"' % escape(expr, quote=True))
        attrs.append('animate-flow-Direction="%s"' % dir_val)
        attrs.append('transform="matrix(1, 0, 0, 1, 0, 0)"')
        frag = "<polyline " + " ".join(attrs) + " ></polyline>"
        page.fragments.append(frag)
        return hwkey

    def _add_art(self, page, data, tag):
        md5 = H.md5b(data)
        H.ensure_cache(md5, data)
        page.pictures.append((md5, data))
        self.art_trace.append((tag, md5))
        return md5

    def _register_states(self, hwkey, art_md5s):
        """Publish a private group library entry: state -> symbol -> picture."""
        gid = H.md5b(("grp|" + hwkey).encode("utf-8"))
        if gid in self._group_ids:
            return gid
        self._group_ids.add(gid)
        cfg = {}
        for i, md5 in enumerate(art_md5s):
            sid = H.md5b(("sym|%s|%d" % (hwkey, i)).encode("utf-8"))
            cfg[str(i)] = sid
            if sid in self._library_ids:
                continue
            self._library_ids.add(sid)
            self.library_rows.append({
                "HwSys": None, "Name": None, "Memo": None,
                "ClassifyId": "0", "SymbolId": sid,
                "SymbolType": "image", "PicMd5": md5,
                "SymbolXml": None, "HwSymbolContent": None,
                "DefaultDisplaySetting": None,
            })
        self.group_rows.append({
            "HwSys": None, "Name": None, "Memo": None,
            "ClassifyId": "0", "SymbolGroupId": gid,
            "GroupConfig": json.dumps(cfg, ensure_ascii=False, indent=2),
            # Official image-state groups use an empty object, not an
            # empty string.  The designer treats "" as a malformed
            # display setting and refuses to populate the state gallery.
            "DefaultDisplaySetting": "{}",
            "StateCount": str(len(art_md5s)),
            "SymbolType": "image",
        })
        return gid

    # -- cloning -------------------------------------------------
    def clone(self, page, kind, x, y, w, h, text=None, color=None,
              size=None, align=None, bold=None, fill=None, png=None,
              target_page=None, radius=14, states=None,
              state_colors=None, art=None, variable=None,
              text_rect=None, state_index=0, theme=None,
              icon=None, icon_color=None, icon_pos="left", icon_size=20,
              alarm_mode=None, bit_action=None, transparent_face=False, system_clock_format=None,
              show_type=None):
        # "variable" is accepted only so legacy scenes keep calling us;
        # it is intentionally ignored - this project binds nothing.
        t = self.ref.tpl(kind)
        frag = t["fragment"]
        # Official templates carry commented example textBlocks.  Geometry
        # helpers use regexes, so an example node would otherwise consume
        # the first match and leave the real node at local (0,0).
        frag = re.sub(r"<!--.*?-->", "", frag, flags=re.S)
        head = t["head"]
        # Identity must follow the actual SVG control type.  Input-style
        # numeric controls are still stored as sym-type="NumShowIput";
        # naming them "NumInput_*" leaves the fragment and hwkey disagreeing
        # and makes the designer fail when the control is copied.
        symtype = H.attr(head, "sym-type") or H.SYMTYPE[kind]
        old_id = H.attr(head, "id")
        old_hwkey = t["symbol"]["Hwkey"]

        serial, page_no = self._next_ids(symtype, page.index)
        # The designer's own numbering: local id uses the per-page count,
        # hwkey uses the project-wide serial twice.
        new_id = "%s_%d" % (symtype, page_no)
        # Official files always keep the first hwkey component equal to
        # the control's local id suffix: <Type>_<idSerial>_<globalSerial>.
        # Using the global serial twice makes the designer fail when it
        # clones/copies the control ("调用的目标发生了异常").
        new_hwkey = "%s_%d_%d" % (symtype, page_no, serial)
        win_id = page.index

        if kind == "image":
            return self._clone_image(page, t, frag, new_id, new_hwkey,
                                     win_id, x, y, w, h, png)

        # ---- geometry ------------------------------------------
        if kind == "text":
            # TxtBlock is compiled to a page-level absolute span.  Keep
            # the transform at the origin and store page coordinates in
            # textBlock x/y; otherwise the compiler emits left/top=0 and
            # the designer applies the translation a second time.
            frag = H.set_attr(frag, "transform", "matrix(1,0,0,1,0,0)")
            frag = H.set_attr(frag, "MultiLangWidth", "%.5f" % w)
            frag = H.set_attr(frag, "MultiLangHeight", "%.5f" % h)
            frag = H._set_textbox(frag, w, h)
            frag = _place_text(frag, x, y, w, h)
        elif kind in ("alarmtable", "barchart", "piechart", "trend"):
            bw, bh = H.BASE[kind]
            frag = re.sub(r'transform="matrix\([^"]*\)"',
                          'transform="matrix(%s,0,0,%s,%s,%s)"'
                          % (H.fmt(w / bw), H.fmt(h / bh),
                             H.fmt(x), H.fmt(y)), frag, count=1)
        else:
            # Haiwell's own symbols use a scaled matrix around a local
            # template canvas (usually 100x100) and keep the SVG content
            # in that local space.  The compiler derives the runtime box
            # from this pair.  Using a local canvas also keeps the
            # designer from applying page coordinates twice.
            bw, bh = H.BASE[kind]
            frag = re.sub(r'transform="[^"]*"',
                          'transform="matrix(%s,0,0,%s,%s,%s)"'
                          % (H.fmt(w / bw), H.fmt(h / bh),
                             H.fmt(x), H.fmt(y)), frag, count=1)
            frag = _resize_inner(frag, bw, bh)
            frag = _place_text(frag, 0, 0, bw, bh)

        frag = _set_root_box(frag, x, y, w, h)

        # ---- identity -----------------------------------------
        frag = frag.replace('id="%s"' % old_id, 'id="%s"' % new_id, 1)
        frag = frag.replace('hwkey="%s"' % old_hwkey,
                            'hwkey="%s"' % new_hwkey)
        frag = frag.replace('<hwsymbol id="%s"' % old_hwkey,
                            '<hwsymbol id="%s"' % new_hwkey)
        frag = re.sub(r'\s+symCache="[^"]*"', "", frag)
        frag = frag.replace(' xmlns="http://www.w3.org/2000/svg"', "")

        # ---- no variable may survive the clone -----------------
        frag = strip_bindings(frag)
        frag = re.sub(r'\s+symbol-visible-Enable="[^"]*"', "", frag)
        frag = re.sub(r'\s+symbol-visible-Express="[^"]*"', "", frag)
        frag = re.sub(r'\s+symbol-visible-ExpressRun="[^"]*"', "", frag)

        # ---- navigation: jump to a named window, still unbound --
        if kind == "nav":
            if target_page is None:
                raise H.GenError("nav requires target_page")
            # Use jump-to-specified-picture, never a popup sub-picture.
            frag = H.set_attr(frag, "Fun", "show_spef_pic")
            frag = H.set_attr(frag, "Pic", H.esc(target_page.name))
            if re.search(r'\bPic-id="', frag):
                frag = H.set_attr(frag, "Pic-id", str(target_page.index))
            else:
                frag = frag.replace(
                    'Pic="%s"' % H.esc(target_page.name),
                    'Pic="%s" Pic-id="%d"'
                    % (H.esc(target_page.name), target_page.index), 1)
            frag = H.set_attr(frag, "SubPic", "")
            frag = re.sub(r'\s+SubPic-id="[^"]*"', "", frag)

        # ---- per-state pictures --------------------------------
        n_states = 0
        art_md5s = []
        labels = list(states or [])
        if kind in FLAT_STATE_KINDS:
            least = 1 if kind == "wordlamp" else 2
            if len(labels) < least:
                labels = (labels + [""] * least)[:least]
            n_states = max(least, len(labels))
            labels = (labels + [""] * n_states)[:n_states]
            cols = state_colors or []
            for i in range(n_states):
                col = cols[i] if i < len(cols) else (
                    (color or "#3EC38A") if kind != "mutisw" else (color or "#F0A63C"))
                if art is not None:
                    data = art(i, w, h)
                elif kind == "lamp":
                    data = hw_stateart.lamp(w, h, i != 0, col)
                elif kind == "switch":
                    data = hw_stateart.pill_switch(w, h, i != 0, col)
                elif kind == "wordlamp":
                    data = hw_stateart.wordlamp_bg(w, h, col, i, n_states)
                else:
                    # 多状态控件用「状态胶囊」：文字是居中画在整个控件上
                    # 的，不能再用分段选块底图，否则一定和文字打架。
                    data = hw_stateart.statechip(w, h, i, n_states, col)
                art_md5s.append(self._add_art(page, data,
                                              "%s_%s" % (kind, new_hwkey)))
            cur = max(0, min(int(state_index or 0), len(art_md5s) - 1))
            frag = H._replace_image_md5(frag, art_md5s[cur])
            frag = H.set_attr(frag, "StCt", str(n_states))
            # 0 = OFF / not enabled, 1 = ON / enabled.
            frag = H.set_attr(frag, "RvrsSt", "false")
            if kind == "mutisw":
                frag = H.set_attr(frag, "DifVar", "false")
                frag = H.set_attr(frag, "SpcfSt", str(cur))
            elif kind == "switch":
                frag = H.set_attr(frag, "DifVar", "false")
                if bit_action is not None:
                    if bit_action not in ("sw", "prs"):
                        raise H.GenError("unknown BitSw action")
                    frag = H.set_attr(frag, "ActnType", bit_action)
            elif kind == "wordlamp":
                frag = H.set_attr(frag, "SpcfSt", str(cur))
                if show_type:
                    frag = H.set_attr(frag, "ShowType", str(show_type))
        elif fill and kind == "shape":
            frag = H.set_attr(frag, "HWBackColor", fill)
            data = H.card_png(w, h, fill, radius=radius)
            art_md5s = [self._add_art(page, data, new_hwkey)]
            frag = H._replace_image_md5(frag, art_md5s[0])
            n_states = 1
        elif png and kind == "shape":
            md5, data = H.copy_png(png)
            page.pictures.append((md5, data))
            art_md5s = [md5]
            frag = H._replace_image_md5(frag, md5)
            n_states = 1
        elif kind in ("nav", "func"):
            # official navigation buttons declare two states: released and
            # pressed, so the group library must carry both pictures
            base_fill = fill or "#243040"
            # The glyph travels inside the key face picture: a separate
            # image control is forbidden in this project and a Shape laid
            # over the key would swallow the click.
            faces = [art(i, w, h) if art is not None else None for i in range(2)]
            for i, face in enumerate(faces):
                if face is not None:
                    continue
                faces[i] = H.button_png(
                    w, h, H.mix_hex(base_fill, "#FFFFFF", 0.16) if i else base_fill, radius=8 if i else None,
                    icon=icon, icon_color=icon_color, icon_pos=icon_pos,
                    icon_size=icon_size)
            art_md5s = [self._add_art(page, face, tag)
                        for face, tag in zip(faces, (new_hwkey, new_hwkey + "_p"))]
            frag = H._replace_image_md5(frag, art_md5s[0])
            frag = H.set_attr(frag, "StCt", "2")
            n_states = 2
        elif kind in ("number","input") and transparent_face:
            data = hw_stateart.png(hw_stateart.Image.new("RGBA",(1,1),(0,0,0,0)))
            art_md5s = [self._add_art(page, data, new_hwkey)]
            frag = H._replace_image_md5(frag, art_md5s[0])
            n_states = 1
        elif kind in OPAQUE_KINDS:
            n_states = 1

        # ---- text, in every place the designer reads it --------
        cur = max(0, min(int(state_index or 0), len(labels) - 1))
        top_label = labels[cur] if labels else (text or "")
        value_kind = kind in ("number", "input")
        if value_kind:
            # An unbound NumShowIput has no value at all.  Its visible
            # content is the official all-8s mask derived from IntNum /
            # DcmPls (3/0 -> 888, 2/1 -> 88.8); the scene's demo reading
            # must never be written into Txt/textBlock.  Official numeric
            # controls declare two text states even though the fragment
            # only paints one, so keep both states in sync.
            top_label = numeric_mask_from_fragment(frag)
            labels = [top_label, top_label]
        if kind == "text":
            frag = H.set_attr(frag, "Txt", H.esc(text or ""))
            frag = H._set_text(frag, text or "")
        elif kind in FLAT_STATE_KINDS:
            frag = H._set_text(frag, top_label)
            if 'hw-innerText=' in frag:
                frag = H.set_attr(frag, "hw-innerText", H.esc(top_label))
        elif value_kind:
            # Official NumShowIput instances carry their placeholder in
            # the textBlock only; Txt is left absent, not written.
            frag = H._set_text(frag, top_label)
        elif text is not None:
            frag = H.set_attr(frag, "Txt", H.esc(text))
            frag = H._set_text(frag, text)

        if kind == "number":
            frag = H.set_attr(frag, "IsIput", "false")
        elif kind == "input":
            frag = H.set_attr(frag, "IsIput", "true")
        if value_kind:
            # IntNum / DcmPls describe the field format, not a reading.
            # Leave the verified official values untouched.
            pass
        if kind == "clock":
            frag = H.set_attr(frag, "DateEnable", "false")
            frag = H.set_attr(frag, "WeekEnable", "false")
            frag = H.set_attr(frag, "TimeEnable", "true")
            frag = H.set_attr(frag, "TimeType", "1")
            frag = H.set_attr(frag, "TimeSign", ":")
            frag = H.set_attr(frag, "DataType", "7")
            frag = H.set_attr(frag, "DataSign", "/")
            if not labels:
                labels = ["11:43:37"]
            if system_clock_format:
                from clock_format import clock_format
                attributes, preview = clock_format(system_clock_format)
                for attribute, value in attributes.items():
                    frag = H.set_attr(frag, attribute, value)
                frag = H.set_attr(frag,"TxtColor",color or "#253C4F")
                labels = [preview]
            frag = H._set_text(frag, labels[0])
        if kind in CHART_KINDS:
            frag = restyle_chart(frag, theme)
            frag = strip_chart_bindings(frag)
        elif kind == "alarmtable":
            frag = restyle_alarm(frag, theme)

        if color:
            if kind in TEXT_KINDS:
                frag = H.set_attr(frag, "TxtColor", color)
            frag = re.sub(r'(<textBlock\b[^>]*?\btext-color=")[^"]*(")',
                          lambda m: m.group(1) + color + m.group(2), frag)
        if size:
            frag = H._set_font(frag, size)
        if bold is not None:
            frag = re.sub(r'(<textBlock\b[^>]*?\bfont-weight=")[^"]*(")',
                          lambda m: m.group(1)
                          + ("bold" if bold else "normal") + m.group(2), frag)
        if align and kind in TEXT_KINDS:
            frag = H.set_attr(frag, "TxtAlign", align)
            frag = re.sub(r'(<textBlock\b[^>]*?\btext-anchor=")[^"]*(")',
                          lambda m: m.group(1) + align + m.group(2), frag,
                          count=1)

        sym = self._symbol_row(
            t, new_hwkey, new_id, win_id, kind, labels, art_md5s,
            top_label, color, size, bold, state_colors)
        if kind == "alarmtable" and alarm_mode is not None:
            frag, sym["CollectionContent"] = select_alarm_mode(
                frag, sym["CollectionContent"], alarm_mode)
        page.fragments.append(frag)
        page.symbols.append(sym)
        page.texts.extend(self._text_rows(
            t, new_hwkey, win_id, kind, labels, top_label, color, size,
            bold, state_colors, n_states))
        return new_hwkey

    def _clone_image(self, page, t, frag, new_id, new_hwkey, win_id,
                     x, y, w, h, png):
        if not png:
            raise H.GenError("image control requires png=<path>")
        md5, data = H.copy_png(png)
        page.pictures.append((md5, data))
        from PIL import Image
        with Image.open(png) as im:
            iw, ih = im.size
        old_id = H.attr(t["head"], "id")
        old_hwkey = t["symbol"]["Hwkey"]
        frag = re.sub(r"<!--.*?-->", "", frag, flags=re.S)
        frag = frag.replace('id="%s"' % old_id, 'id="%s"' % new_id, 1)
        frag = frag.replace('hwkey="%s"' % old_hwkey,
                            'hwkey="%s"' % new_hwkey)
        frag = frag.replace('<hwsymbol id="%s"' % old_hwkey,
                            '<hwsymbol id="%s"' % new_hwkey)
        frag = re.sub(r'\s+symCache="[^"]*"', "", frag)
        frag = frag.replace(' xmlns="http://www.w3.org/2000/svg"', "")
        bw, bh = H.BASE["image"]
        frag = re.sub(r'transform="matrix\([^"]*\)"',
                      'transform="matrix(%s,0,0,%s,%s,%s)"'
                      % (H.fmt(w / bw), H.fmt(h / bh),
                         H.fmt(x), H.fmt(y)), frag, count=1)
        frag = _set_root_box(frag, x, y, w, h)
        href = os.path.join(self.cache, md5).replace("\\", "/")
        frag = H.set_attr(frag, "HWPicture", href)
        frag = H.set_attr(frag, "HWPictureWidth", str(iw))
        frag = H.set_attr(frag, "HWPictureHeight", str(ih))
        frag = H.set_attr(frag, "IsSamePicSize", "false")
        frag = re.sub(r'(<image localid="HWBoard4Change"[^>]*?)md5file="[^"]*"',
                      r'\1md5file="%s"' % md5, frag)
        frag = re.sub(r'(<image localid="HWBoard4Change"[^>]*?)href="[^"]*"',
                      r'\1href="%s"' % href, frag)
        if 'md5file=' not in frag:
            frag = frag.replace(
                '<image localid="HWBoard4Change"',
                '<image localid="HWBoard4Change" md5file="%s"' % md5, 1)
        page.fragments.append(frag)
        sym = dict(t["symbol"])
        sym["Hwkey"] = new_hwkey
        sym["SymbolName"] = new_id
        sym["WinId"] = str(win_id)
        sym["SymbolVariableUsing"] = None
        page.symbols.append(sym)
        return new_hwkey

    def _ensure_template_group(self, t):
        """Copy the template's own group library verbatim.

        Controls that are not repainted (numeric display, text input,
        charts, image panel) still point at the official group in
        SymbolGroupId.  That group and every symbol it references must
        exist in the output project or the designer cannot resolve the
        control at all.
        """
        gid = t["symbol"].get("SymbolGroupId")
        if not gid:
            return None
        g = self.ref.group(gid)
        if not g:
            return None
        if gid not in self._group_ids:
            self._group_ids.add(gid)
            self.group_rows.append(dict(g))
        try:
            wanted = list(json.loads(g.get("GroupConfig") or "").values())
        except Exception:
            wanted = []
        for sid in wanted:
            if not sid or sid == "NoDisplay" or sid in self._library_ids:
                continue
            item = self.ref.state_symbol(sid)
            if not item:
                continue
            self._library_ids.add(sid)
            self.library_rows.append(dict(item))
        return gid

    def _symbol_row(self, t, hwkey, sym_name, win_id, kind, labels,
                    art_md5s, top_label, color, size, bold, state_colors):
        row = dict(t["symbol"])
        row["Hwkey"] = hwkey
        row["SymbolName"] = sym_name
        row["WinId"] = str(win_id)
        row["SymbolVariableUsing"] = None
        if kind == "alarmtable":
            # The new alarm table is a column-configured control: its
            # PropertyValue / CollectionContent / SymbolStateTextConfig
            # describe the columns and MUST travel with the clone.
            return row
        row["PropertyValue"] = None
        row["CollectionContent"] = None

        n = len(art_md5s)
        if kind in FLAT_STATE_KINDS and n:
            # Text ink must also change with the state.  A state gallery
            # with two pictures but one shared ink colour reads as a
            # single-state control in the designer and in dark themes.
            cols = list(state_colors or [])
            if len(cols) < n:
                if kind == "lamp":
                    cols += [color or "#3EC38A"] * (n - len(cols))
                else:
                    cols += [color or "#3EC38A"] * (n - len(cols))
            if n == 2 and str(cols[0]).upper() == str(cols[1]).upper():
                cols[1] = "#0A1710" if str(cols[0]).upper() in ("#FFFFFF", "#F5F7FA") else "#A2B1C1"
            row["StateCount"] = str(n)
            row["IsSingle"] = "0"
            row["SymbolGroupId"] = self._register_states(hwkey, art_md5s)
            row["SymbolGroupDisplayConfig"] = "{}"
            row["SymbolStateMd5Config"] = json.dumps(
                {str(i): m for i, m in enumerate(art_md5s)},
                ensure_ascii=False, indent=2)
            row["SymbolStateTextConfig"] = nested_state_cfg(
                labels, cols, size or 14, bold)
            # Official BitLamp/BitSw carry StateValueConfig=null; only
            # MutiSw (and WordLamp) use the deviation descriptor.
            if kind == "mutisw":
                row["StateValueConfig"] = json.dumps(
                    {"count": n, "type": "deviation", "deviation": 0.0,
                     "multiple": 1.0}, ensure_ascii=False, indent=2)
            else:
                row["StateValueConfig"] = None
            row["DefaultGroupId"] = row.get("DefaultGroupId") or "sw302"
            return row

        if kind in ("nav", "func") and n:
            row["SymbolGroupId"] = self._register_states(hwkey, art_md5s)
            row["StateCount"] = str(n)
            row["IsSingle"] = "0"
            row["SymbolStateMd5Config"] = json.dumps(
                {str(i): m for i, m in enumerate(art_md5s)},
                ensure_ascii=False, indent=2)
            # 0 = released / disabled, 1 = pressed / enabled.  The two
            # states must not share ink, otherwise the button looks
            # single-state in the designer's state gallery.
            nav_cols = state_colors or ([color or "#E9EFF6"] * n)
            if n == 2 and not state_colors:
                nav_cols[0] = "#A2B1C1"
            row["SymbolStateTextConfig"] = nested_state_cfg(
                [top_label] * n, nav_cols, size, bold)
        elif n and kind == "shape":
            row["SymbolStateMd5Config"] = json.dumps(
                {"0": art_md5s[0]}, ensure_ascii=False, indent=2)

        self._ensure_template_group(t)

        # Numeric display/input is special: the official row keeps
        # StateCount=2 and two text states even though the page fragment
        # has StCt=1.  Rewriting it to one state makes the designer refuse
        # to copy the control.  Keep the official two-state metadata.
        if kind in ("number", "input"):
            row["StateCount"] = str(max(2, int(row.get("StateCount") or 2)))
            row["IsSingle"] = "0"
            state_labels = (list(labels) + [top_label, top_label])[:2]
            row["SymbolStateTextConfig"] = nested_state_cfg(
                state_labels, [color] if color else None, size, bold)
            if art_md5s:
                row["SymbolGroupId"] = self._register_states(hwkey, art_md5s)
                row["SymbolStateMd5Config"] = json.dumps({"0":art_md5s[0]})
            # SymbolStateMd5Config intentionally stays as the official
            # single-entry gallery; Haiwell does not require it to match
            # StateCount for NumShowIput.
            return row

        # The document is the source of truth for how many states a
        # control draws.  Officials rows can disagree with their own
        # fragment (a NumShowIput cloned from a 2-state instance keeps
        # StateCount=2 while its fragment and group library only have 1),
        # which makes the designer show a broken state gallery.  Align
        # the record set to the fragment before writing it out.
        stct = int(H.attr(t["head"], "StCt") or 1)
        if kind in ("text", "number", "input", "txtshow", "date", "clock",
                    "shape", "image", "trend", "barchart", "piechart"):
            row["StateCount"] = str(stct)
            md5_cfg = H._json_load(row.get("SymbolStateMd5Config"), {}) or {}
            if md5_cfg:
                row["SymbolStateMd5Config"] = json.dumps(
                    {str(i): md5_cfg[str(i)]
                     for i in range(stct) if str(i) in md5_cfg},
                    ensure_ascii=False, indent=2)
            if kind == "text":
                row["SymbolStateTextConfig"] = nested_state_cfg(
                    [top_label], [color] if color else None, size, bold)
            else:
                labels_full = [top_label] * max(1, stct)
                row["SymbolStateTextConfig"] = nested_state_cfg(
                    labels_full, [color] if color else None, size, bold)
        return row

    def _text_rows(self, t, hwkey, win_id, kind, labels, top_label,
                   color, size, bold, state_colors, state_count=None):
        def row(lang, local, cfg, name=None):
            return {
                "HwSys": 0, "Name": name, "Memo": None,
                "ClassifyId": "0", "Hwkey": hwkey, "Language": lang,
                "ContentConfig": cfg, "WinId": str(win_id),
                "TextLocalId": local, "IsPublicWindow": "0",
            }

        if kind == "alarmtable":
            out = []
            for src in t["texts"]:
                rowd = dict(src)
                rowd["Hwkey"] = hwkey
                rowd["WinId"] = str(win_id)
                out.append(rowd)
            return out

        if kind in FLAT_STATE_KINDS:
            cols = state_colors or ([color] * len(labels) if color else [])
            return [
                row("zh_0", "st", flat_state_cfg(
                    labels, cols, size or 14, bold)),
                row("en_0", "st", flat_state_cfg(
                    labels, cols, (size or 14) * 0.86, bold)),
            ]

        # TxtBlock / NumShowIput / TxtShowIput store one flat font object
        # per language.  Controls with TextLocalId="st" (Shape, WinOpBtn,
        # BitLamp, BitSw, MutiSw) instead store a flat per-state map.  The
        # runtime reads langJson[key][state].fs directly, so every state
        # must carry its own complete font object.
        default_name = {
            "text": "Txt", "number": "Font", "input": "Font",
            "txtshow": "Font", "date": "Font", "clock": "Font",
        }.get(kind)
        default_local = "at" if kind == "text" else None
        out = []
        seen = set()
        for src in t["texts"]:
            lang = src.get("Language") or "zh_0"
            if lang in seen:
                continue
            seen.add(lang)
            # Preserve the official record type.  NumShowIput uses
            # Name="Font" with TextLocalId=NULL; TxtBlock uses
            # Name="Txt" with TextLocalId="at".  Forcing every control
            # to "at" is what made copied numeric controls unreadable.
            text_name = src.get("Name") or default_name
            text_local = src.get("TextLocalId")
            if text_local is None and src.get("Name") is None:
                text_local = default_local
            if text_local == "st":
                # ProjectSymbolText stores a FLAT per-state map here:
                #   {"0": {"t": "...", "fs": "Regular", ...}, ...}
                # The runtime's returnProjectLang handler reads
                # langJson[key][cst].fs directly whenever key[0] exists.
                # A nested single/zh_0/en_0 object has no fs at that level
                # and throws "Cannot read properties of undefined
                # (reading 'indexOf')" in setFontStyle, which aborts the
                # language refresh and leaves navigation stuck on one page.
                # SymbolStateTextConfig on ProjectSymbol stays nested; only
                # this table is flat.  Expand labels to the pixel state
                # count so a 2-state navigation button has both entries.
                n = max(1, int(state_count or len(labels) or 1))
                labels_full = (list(labels) + [top_label] * n)[:n]
                cols = state_colors or ([color] * n if color else [])
                if kind in ("nav", "func") and n == 2 and not state_colors:
                    cols = ["#A2B1C1", color or "#E9EFF6"]
                cfg = flat_state_cfg(labels_full, cols, size or 14, bold)
            else:
                cfg = single_text_cfg(top_label, color, size, bold,
                                      english=lang.startswith("en"))
            out.append(row(lang, text_local, cfg, text_name))
        if not out:
            if default_local == "st":
                n = max(1, int(state_count or len(labels) or 1))
                labels_full = (list(labels) + [top_label] * n)[:n]
                cfg = flat_state_cfg(
                    labels_full,
                    [color] if color else None, size or 14, bold)
            else:
                cfg = single_text_cfg(top_label, color, size, bold)
            out.append(row("zh_0", default_local, cfg, default_name))
        return out


def select_alarm_mode(fragment, content, mode):
    """Apply an authored alarm key to the template's active multiple-mode table."""
    if mode not in ("realtime", "history"):
        raise H.GenError("报警表需要选择历史报警或实时报警。")
    key = "NewHWAlarmTypeMultiple"
    collection = json.loads(content)
    items = collection[key]
    group = re.search(r"<NewHWAlarmTypeMultiple>(.*?)</NewHWAlarmTypeMultiple>",
                      fragment, re.S)
    if (H.attr(fragment, "HwAlarmTableStyle") != "multiple" or not group
            or H.attr(fragment, "HWAlarmTypeMultiple") is None
            or H.attr(fragment, key + "Items") is None
            or not any(item["AlarmKey"] == mode for item in items)):
        raise H.GenError("海为报警表模板缺少已标定的报警模式。")
    for item in items:
        item["Checked"] = "true" if item["AlarmKey"] == mode else "false"
    selected = {item["AlarmKey"]: item["Checked"] for item in items}
    children = re.sub(r"<item\b[^>]*>", lambda match: H.set_attr(
        match[0], "Checked", selected[H.attr(match[0], "AlarmKey")]), group[1])
    fragment = fragment[:group.start(1)] + children + fragment[group.end(1):]
    fragment = H.set_attr(fragment, "HWAlarmTypeMultiple", mode)
    fragment = H.set_attr(fragment, key + "Items",
                         escape(json.dumps(items, ensure_ascii=False), quote=True))
    return fragment, json.dumps(collection, ensure_ascii=False, indent=2)


def restyle_alarm(frag, theme=None):
    """Recolour the official alarm table to the page theme.

    The new alarm table paints itself from two places:
      * an SVG preview inside the fragment (designer thumbnail), and
      * ``HwTableStyle``, the JSON the runtime actually paints from.
    Both are rewritten here.  Only paint attributes change - columns,
    collections and every functional property stay as the designer wrote
    them.
    """
    import html as _html

    th = theme or {}
    light = th.get("light")
    if light is None:
        light = th.get("name") in ("daylight", "ice")

    def pick(key, fallback):
        return th.get(key) or fallback

    bg = pick("alarm_bg", th.get("panel") or ("#FFFFFF" if light else "#131A21"))
    fg = pick("alarm_fg", th.get("text") or ("#10263C" if light else "#E9EFF6"))
    head = pick("alarm_head", th.get("soft") or th.get("panel2")
                or ("#EFF6FE" if light else "#232C36"))
    title = pick("alarm_title", th.get("panel")
                 or ("#F1F6FB" if light else "#243040"))
    title_fg = pick("alarm_title_fg", th.get("accent_d") or th.get("accent") or fg)
    grid = pick("alarm_grid", th.get("line") or ("#C9D8E6" if light else "#33404E"))
    frame = pick("alarm_frame", th.get("line") or ("#B9CBDC" if light else "#0B0F14"))
    fault = pick("alarm_fault", th.get("fault") or "#FF6B6B")
    warn = pick("alarm_warn", th.get("warn") or "#FFB454")
    ok = pick("alarm_ok", th.get("ok") or "#00CC00")
    title_border = pick("alarm_title_border", grid)

    # Template colours -> theme colours.  Covers the shipped dark skin and
    # a plain white skin so the pass is safe on either reference project.
    cmap = {
        "#0B0F14": frame, "#131A21": bg, "#243040": title,
        "#232C36": head, "#33404E": grid, "#c9c9c9": title_border,
        "#E9EFF6": fg, "#FF6B6B": fault, "#FFB454": warn,
        "#FF0000": fault, "#FF9900": warn, "#00CC00": ok,
        "#ffffff": bg, "#FFFFFF": bg, "#000000": fg, "#101010": fg,
    }

    def fix_paint(m):
        attr, col = m.group(1), m.group(2)
        new = cmap.get(col)
        if new is None:
            new = cmap.get(col.upper())
        if new is None:
            new = cmap.get(col.lower())
        if new is None:
            return m.group(0)
        return '%s="%s"' % (attr, new)

    out = re.sub(r'\b(fill|stroke|stop-color)="([^"]+)"', fix_paint, frag)
    out = re.sub(r'\b(HwAlarmingColor|HwRecoverColor|HwAlarmConfirmColor)="[^"]*"',
                 lambda m: '%s="%s"' % (
                     m.group(1), fault if "Alarming" in m.group(1)
                     else (ok if "Recover" in m.group(1) else warn)), out)

    def fix_style(m):
        try:
            data = json.loads(_html.unescape(m.group(1)))
        except Exception:
            return m.group(0)
        if not isinstance(data, dict):
            return m.group(0)
        data.update({
            "FillColor": bg, "FillColorHexStr": bg,
            "TxtColor": fg, "TxtColorHexStr": fg,
            "HeaderColor": head, "HeaderColorHexStr": head,
            "HeaderTxtColor": fg, "HeaderTxtColorHexStr": fg,
            "BorderColor": frame, "BorderColorHexStr": frame,
            "LineColor": grid, "LineColorHexStr": grid,
            "RowSelColor": head, "RowSelColorHexStr": head,
            "TitleTxtColor": title_fg, "TitleTxtColorHexStr": title_fg,
            "TitleBackColor": title, "TitleBackColorHexStr": title,
            "TitleBorderColor": grid, "TitleBorderColorHexStr": grid,
        })
        return 'HwTableStyle="%s"' % _html.escape(
            json.dumps(data, ensure_ascii=False), quote=True)

    out = re.sub(r'HwTableStyle="([^"]*)"', fix_style, out)
    return out


CHART_KINDS = ("barchart", "piechart", "trend")

# 图表片段默认是浅色演示图；按主题改写，避免深色页面上出现白底图表。
CHART_FALLBACK = {
    "#FFFFFF": ("panel", "#1B2330"),
    "#E8EEF6": ("soft", "#232C36"),
    "#D6DEE9": ("line", "#33404E"),
    "#9AA7B8": ("line", "#3A4A5E"),
    "#1E6FD9": ("accent", "#4C9BE8"),
    "#16A34A": ("ok", "#16A34A"),
    "#F59E0B": ("warn", "#F59E0B"),
    "#000000": ("text", "#000000"),
}


def restyle_chart(frag, theme=None):
    """Recolour a chart fragment for the page theme.

    Without a theme the historical dark HMI palette is used, so projects
    written before themes existed keep rendering the same way.
    """
    t = theme or {}
    table = {}
    for src, (key, fallback) in CHART_FALLBACK.items():
        table[src] = t.get(key) or fallback
    out = re.sub(
        r'\b(fill|stroke|text-color)="(#[0-9A-Fa-f]{6})"',
        lambda m: '%s="%s"' % (m.group(1),
                             table.get(m.group(2).upper(), m.group(2))),
        frag)
    return out


def darken_chart(frag):
    """Backwards-compatible alias of :func:`restyle_chart`."""
    return restyle_chart(frag)


def strip_chart_bindings(frag):
    """Remove every curve binding a chart template ships with.

    The trend template was authored against a demo project and carries
    real references (``CH1.PV`` ...).  This project binds nothing, and a
    dangling reference makes the designer fail to compile, so the curve
    list is emptied while the control's own appearance is preserved.
    """
    out = re.sub(r'\s(Curve\w*Var)(-id)?="[^"]*"', "", frag)
    out = re.sub(r'\s(HideCurveCtlVar|CtlEnableVar|QueryControlVar|'
                 r'CursorControlVar|SpanVar|ControlVar|QueryVar)="[^"]*"',
                 lambda m: ' %s=""' % m.group(1), frag)
    out = re.sub(r'\s(collentConfig)="[^"]*"',
                 lambda m: ' collentConfig="{\\&quot;HwFlexGrid\\&quot;:[]}"',
                 out)
    out = re.sub(r'\s(collectionTextConfig)="[^"]*"',
                 lambda m: ' collectionTextConfig="{}"', out)
    out = re.sub(r"<item\b[^>]*/>", "", out)
    return out
