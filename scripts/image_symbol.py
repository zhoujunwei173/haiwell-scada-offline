# -*- coding: utf-8 -*-
"""Turn a captured svg-type Haiwell symbol into a self-contained image symbol.

Why this exists (2026-11-12 field report: "运行后是图源丢了"):

A captured template is a *reference* symbol. Its ``SymbolGroupLibrary`` says
``SymbolType="svg"`` and its ``ListSymbolLibrary`` carries ``SymbolXml`` /
``HwSymbolContent`` pointing at a built-in library symbol
(``hwsymbolId="HWButton14"``). Pasting it renders the svg primitives, so the
design view looks right, but at runtime the panel asks the symbol library for
``HWButton14`` - and when that definition is not there the control has no
graphic at all. What the operator sees is an empty hole where a button was.

The correct shape is the one a real Haiwell project uses once a symbol is
placed and edited: ``SymbolType="image"``, a ``<image md5file=... href=...>``
as the only graphic, and ``ListPictureMd5[*].SourcePicture`` holding the PNG
itself. The md5 of those PNG bytes is simultaneously the ``PicMd5``, the
``<image md5file>`` and ``SymbolStateMd5Config["0"]`` - verified against a
clipboard export made by the real software:

    md5(SourcePicture bytes) == PicMd5 == SymbolStateMd5Config["0"]

Everything is derived from that one number, so the payload cannot drift.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import uuid
from pathlib import Path

MD5_LEN = 32


def _windows_documents_dir() -> Path:
    """Resolve the real Windows 'Documents' folder (handles OneDrive / D: redirection)."""
    import os
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
            # CSIDL_PERSONAL (0x0005) = My Documents; SHGFP_TYPE_CURRENT = 0
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
                return Path(buf.value)
        except Exception:
            pass
    return Path.home() / "Documents"


def cache_dir() -> Path:
    """The ImageCache the HMI runtime reads ``<image href>`` from.

    Honours ``HAIWELL_IMAGE_CACHE`` if set; otherwise resolves the real OS
    Documents directory (including OneDrive / drive redirection on Windows).
    """
    import os
    override = os.environ.get("HAIWELL_IMAGE_CACHE")
    if override:
        return Path(override)
    return _windows_documents_dir() / "Haiwell Scada" / "Caches" / "ImageCache"


def _compact(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def _config(obj) -> str:
    """Haiwell writes nested config blobs as indented JSON with CRLF."""
    return json.dumps(obj, ensure_ascii=False, indent=2).replace("\n", "\r\n")


def _attr(text: str) -> str:
    """Escape a JSON blob the way Haiwell stores it inside an attribute."""
    return (text.replace("&", "&amp;").replace('"', "&quot;")
            .replace("<", "&lt;").replace(">", "&gt;"))


def _num(seed: str, span: int = 900) -> int:
    """Stable pseudo-id derived from the payload hash (one per symbol)."""
    return 100 + int(seed[:6], 16) % span


def _split(fragment: str):
    """Return (head, symdata_attrs, symdata_text, tail_after_the_element)."""
    i = fragment.find("<symdata")
    if i < 0:
        raise ValueError("fragment has no symdata")
    gt = fragment.find(">", i)
    end = fragment.find("</symdata>", gt)
    if gt < 0 or end < 0:
        raise ValueError("unterminated symdata")
    return (fragment[:i], fragment[i:gt], fragment[gt + 1:end],
            fragment[end + len("</symdata>"):])


def write_cache(png: bytes, directory: Path | None = None) -> Path:
    """Store the PNG under its own md5; never touch an existing file."""
    directory = directory or cache_dir()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / hashlib.md5(png).hexdigest()
    if path.exists():
        if hashlib.md5(path.read_bytes()).hexdigest() == path.name:
            return path
        # Same name but different bytes: the runtime would load the old image.
        # Refuse rather than silently overwrite a file we did not create.
        raise ValueError("cache file exists with different bytes: " + path.name)
    path.write_bytes(png)
    return path


def convert(fragment: str, png: bytes | None = None, *,
            states: list | None = None,
            text: str | None = None,
            text_color: str | None = None, font_size: float | None = None,
            line_height: float | None = None, size: tuple | None = None,
            cache: Path | None = None, store: bool = True,
            fit_text: bool = True, design_state: int = 0, layered: bool = False,
            family: str | None = None, family_en: str | None = None,
            text_box: tuple | None = None):
    """Return (fragment, info) with the symbol rewritten as an image symbol.

    ``size`` is the symbol-space box (the numbers the ``<image>`` is drawn at);
    ``png`` is rendered by the caller at whatever pixel density it likes - the
    runtime stretches it to ``size`` exactly like the reference export did
    (190x60 png shown in a 317x100 box).

    ``states`` (list of PNG bytes, index = state number) turns a multi-state
    control - a bit lamp, a bit switch - into a multi-picture image symbol. The
    native svg form of such a control keeps one ``<g sign="svg" state-count="0">``
    in the drawing layer and *two* entries in ``GroupConfig`` /
    ``SymbolStateMd5Config``; the second state is resolved at runtime from the
    library. We mirror that structure exactly, only the library entries are our
    own pictures instead of built-in symbols.

    ``layered`` selects the drawing-layer form, and it must only be
    set for the bit lamp. A lamp needs one ``<g sign="img">`` per state (that is
    the only shape a correct hand-built clipboard sample ever showed); every
    other control keeps the captured ``<g sign="svg">`` wrapper with its
    original graphic replaced by one ``<image>``. The bit switch still retains
    both original state entries in its metadata and embedded picture list.
    Applying the lamp form everywhere
    is what broke the 2026-11-12 panel: "你只能改指示灯，现在界面运行后都乱了".
    """
    pics = list(states) if states else ([png] if png is not None else [])
    if not pics:
        raise ValueError("no picture for the image symbol")
    digests = [hashlib.md5(p).hexdigest() for p in pics]
    for dg in digests:
        if len(dg) != MD5_LEN:
            raise ValueError("bad digest")
    digest = digests[0]
    head, sattrs, stext, tail = _split(fragment)
    data = json.loads(stext)
    symbol = data["Symbol"]
    group = data.get("SymbolGroupLibrary") or {}

    # Ids are derived, never random: composing the same control twice has to
    # produce the same payload (the build asserts decode(encode(x)) == x, and a
    # fresh uuid every call made that test flap). They still differ per control
    # because the hwkey is part of the seed.
    seed = "%s|%s" % (symbol.get("Hwkey") or symbol.get("SymbolName") or "",
                      "|".join(digests))
    group_id = hashlib.md5((seed + "|group").encode("utf-8")).hexdigest()
    symbol_ids = [hashlib.md5(("%s|symbol|%d" % (seed, i)).encode("utf-8")).hexdigest()
                  for i in range(len(digests))]
    symbol_id = symbol_ids[0]

    symbol["SymbolGroupId"] = group_id
    # Same-ID rule: captured two-state samples keep Symbol.SymbolGroupId,
    # Symbol.DefaultGroupId and SymbolGroupLibrary.SymbolGroupId identical
    # (btn207 / lamp013 / sw006 ...). We inherited "btn207" in DefaultGroupId
    # from the FunBtn template while pointing the other two at our own hash;
    # that mismatch is the one structural difference left from the reference.
    symbol["DefaultGroupId"] = group_id
    # Haiwell's Design view lists one "选择图形" entry per state from
    # SymbolGroupDisplayConfig. Leaving it null made a two-picture symbol show
    # only the state-0 picture (2026-11-18 field report: "打开只有0的图形，
    # 没有1的图形"), even though md5/GroupConfig/StateCount already had both
    # states. The captured FunBtn sample (seq000084/122) declares both states
    # here with a *different* HWBackColor per state (#DB9019 / #EACF02) plus
    # HWRoatX/Y. The follow-up report showed that two identical #FFFFFF rows
    # still collapsed to one figure, so give each state a distinct colour.
    # These colours never paint our picture (the <image> layer does); they are
    # the per-state identity the editor reads to enumerate figures.
    if len(digests) >= 2:
        state_bg = ["#E3EAF1", "#237F4B", "#DB9019", "#EACF02", "#77C34F"]
        display = {}
        for i in range(len(digests)):
            display[str(i)] = {"HWBackColor": state_bg[i % len(state_bg)],
                               "HWRoatX": "0", "HWRoatY": "0"}
        symbol["SymbolGroupDisplayConfig"] = _config(display)
    else:
        symbol["SymbolGroupDisplayConfig"] = None
    symbol["SymbolStateMd5Config"] = _config(
        {str(i): dg for i, dg in enumerate(digests)})
    symbol["StateCount"] = max(2, len(digests))
    symbol["ID"] = _num(digest, 800) + 20

    group["SymbolGroupId"] = group_id
    group["GroupConfig"] = _config(
        {str(i): sid for i, sid in enumerate(symbol_ids)})
    group["DefaultDisplaySetting"] = "{}"
    group["StateCount"] = len(symbol_ids)
    group["SymbolType"] = "image"
    group["ID"] = _num(digest, 800)
    data["SymbolGroupLibrary"] = group

    # No SymbolXml / HwSymbolContent on purpose: those two fields are what made
    # the runtime go looking for a library symbol that was not there.
    data["ListSymbolLibrary"] = [{
        "SymbolId": sid,
        "SymbolType": "image",
        "PicMd5": dg,
        "SymbolXml": None,
        "HwSymbolContent": None,
        "DefaultDisplaySetting": None,
        "ID": _num(dg, 800) + 40,
        "Name": None,
        "Memo": None,
        "ClassifyId": 0,
    } for sid, dg in zip(symbol_ids, digests)]

    pic_paths = [(cache or (cache_dir() / dg)) for dg in digests]
    # The lamp follows the hand-built sample that runs correctly: PicPath is
    # empty and the picture travels in SourcePicture (the cache file is still
    # written, because href points at it). Everything else keeps the populated
    # PicPath it has shipped with since the image route was introduced - that
    # form is proven on buttons and value boxes, and changing it together with
    # the drawing layer is what made the whole panel misbehave.
    data["ListPictureMd5"] = [{
        "ID": _num(dg, 800) + 60,
        "HwSys": 0,
        "PicMd5": dg,
        "Picture": None,
        "PicPath": "" if layered else str(path),
        "PicFileName": ".png" if layered else "",
        "SourcePicture": base64.b64encode(p).decode("ascii"),
        "Name": None,
        "Memo": None,
        "ClassifyId": 0,
    } for p, dg, path in zip(pics, digests, pic_paths)]

    # Text travels in ListSymbolText on an image symbol (an svg symbol keeps it
    # in SymbolStateTextConfig only). Fill both so the label survives whichever
    # path the runtime reads.
    if text is not None:
        _apply_text_config(symbol, text, text_color, font_size, line_height)
        data["ListSymbolText"] = _text_rows(symbol["Hwkey"], text, text_color,
                                           font_size, line_height,
                                           n_states=len(digests))
    elif layered:
        # A lamp/valve carries no caption, but multi-state WordLamp/BitLamp still
        # needs SymbolStateTextConfig and ListSymbolText rows matching every state.
        _apply_text_config(symbol, "", text_color, font_size or 10, line_height)
        data["ListSymbolText"] = _text_rows(symbol["Hwkey"], "", text_color,
                                            font_size or 10, line_height,
                                            n_states=len(digests))

    new_text = _compact(data)
    symcache = _attr(_compact({
        "ProjectSymbol": symbol,
        "DicSymText": {"HwDisplayText": data.get("ListSymbolText") or []},
    }))

    # Rebuild the opening <g> tag: swap symCache, drop nothing else.
    # The replacement goes through a lambda because the blob is full of \r\n and
    # \" - re.sub would read those as backreferences and turn them into real
    # control characters, which XML attributes cannot carry.
    gtag_end = head.find(">")
    gtag = head[:gtag_end]
    import re
    gtag = re.sub(r'symCache="[^"]*"',
                  lambda m: 'symCache="%s"' % symcache, gtag, count=1)
    head = gtag + head[gtag_end:]

    width, height = size if size else _box_of(head)
    state = max(0, min(int(design_state), len(pics) - 1))
    if layered:
        head = _replace_graphic(head, _graphic_layers(digests, pic_paths,
                                                      (width, height), state))
    else:
        # Same primitive swap every non-lamp control has used: the captured
        # ``<g sign="svg">`` wrapper and its state/text blocks stay exactly as
        # they were, only the face primitive becomes the picture.
        image_tag = ('<image localid="si" x="0" y="0" width="%s" height="%s" '
                     'md5file="%s" href="%s" />'
                     % (_short(width), _short(height), digest,
                        str(pic_paths[0])))
        head = _replace_face(head, image_tag)

    # The textBlock box is the symbol's *declared* size: the editor multiplies
    # the root matrix by it and draws the selection frame from it. Leaving the
    # captured 100x100 there while the picture is 33x33 is exactly the "矩形框太大"
    # the operator reported - the lamp ran fine but sat in a frame three times
    # its size. So a lamp's box is tightened even though it has no caption; a
    # captioned control keeps the old rule (fit only when text is rewritten).
    if fit_text and (layered or text is not None):
        head = _fit_text_block(head, width, height, font_size, line_height,
                               text_color, family, family_en, text_box=text_box)

    out = head + sattrs + ">" + new_text + "</symdata>" + tail
    if store and not cache:
        for p in pics:
            write_cache(p)
    return out, {"pic_md5": digest, "pic_md5s": digests,
                 "group_id": group_id, "symbol_ids": symbol_ids,
                 "symbol_id": symbol_id,
                 "pic_path": str(pic_paths[0]),
                 "pic_paths": [str(p) for p in pic_paths],
                 "states": len(pics), "design_state": state,
                 "size": [width, height]}


def _short(value):
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value)


def _box_of(head: str):
    """The symbol-space box the picture has to cover.

    A button declares its face as a ``<rect>``; a lamp declares nothing but its
    ``<textBlock>`` box (100x100 while it draws a 205px sphere). Both are the
    numbers the editor multiplies by the root matrix, so both are read here.
    """
    import re
    m = re.search(r"<rect\b[^>]*?/>", head)
    if m:
        w = re.search(r'\swidth="([-\d.]+)"', m.group(0))
        h = re.search(r'\sheight="([-\d.]+)"', m.group(0))
        if w and h and float(w.group(1)) > 0 and float(h.group(1)) > 0:
            return (float(w.group(1)), float(h.group(1)))
    t = re.search(r"<textBlock\b[^>]*>", head)
    if t:
        w = re.search(r'\swidth="([-\d.]+)"', t.group(0))
        h = re.search(r'\sheight="([-\d.]+)"', t.group(0))
        if w and h and float(w.group(1)) > 0 and float(h.group(1)) > 0:
            return (float(w.group(1)), float(h.group(1)))
    return (100, 100)


def _graphic_layers(digests, pic_paths, size, design_state):
    """One ``<g sign="img">`` per state, the way a native image symbol holds them.

    The 2026-11-12 clipboard sample (a lamp the operator built by hand and that
    runs correctly) keeps *both* pictures in the drawing layer:

        <g sign="state">
          <g sign="img" state-count="0">        <image …/> </g>
          <g sign="img" state-count="1" visibility="hidden"> <image …/> </g>
          <g sign="text"> … </g>
        </g>

    The runtime flips ``visibility`` to change state; it does not repaint one
    ``<image>`` from ``SymbolStateMd5Config``. Emitting a single
    ``<g sign="svg">`` (what this module did before) pasted fine and then showed
    nothing sane at runtime - the layer type was unknown to it.
    """
    width, height = size
    out = []
    for i, (dg, path) in enumerate(zip(digests, pic_paths)):
        hidden = "" if i == design_state else ' visibility="hidden"'
        out.append(
            '<g sign="img" state-count="%d"%s>'
            '<image localid="si" x="0" y="0" width="%s" height="%s" '
            'md5file="%s" href="%s" /></g>'
            % (i, hidden, _short(width), _short(height), dg, str(path)))
    return "".join(out)


def _replace_face(head: str, image_tag: str) -> str:
    """Swap the face primitive inside the ``sign="svg"`` block for the picture.

    Used by every control except the bit lamp. The captured symbols keep their
    graphic inside ``<g sign="svg"><g>`` - one rect for a button or a value box
    (48 primitives across the captures, all ``stroke="none"``). Replacing that
    primitive in place keeps every wrapper and the state/text blocks intact;
    the ``<g>`` around it is what tells the renderer this is the picture layer.

    This is deliberately *not* the whole-layer replacement a lamp needs. A
    button's layer form was never reported as wrong, and swapping it out on
    2026-11-12 ("你只能改指示灯，现在界面运行后都乱了") broke the panel: the fix
    proven on the lamp must stay scoped to the lamp.
    """
    import re
    anchor = head.find('sign="svg"')
    if anchor < 0:
        return head
    seg = head[anchor:]
    m = re.search(r"<rect\b[^>]*/>|<path\b[^>]*/>|<circle\b[^>]*/>", seg)
    if not m:
        return head
    return head[:anchor] + seg[:m.start()] + image_tag + seg[m.end():]


def _replace_graphic(head: str, layers: str) -> str:
    """Swap the captured ``<g sign="svg">`` drawing layer for ``layers``.

    Everything that layer used to draw (one rect for a button, three concentric
    circles for a lamp) goes away with it: those primitives were placeholders
    that stated a colour and would paint over the picture.

    Matching is done by depth counting, not by a non-greedy regex: the layer
    contains nested ``<g>`` elements and a lazy ``.*?</g>`` stops at the first
    inner close, which truncated the lamp's transform group.
    """
    import re
    m = re.search(r'<g\b[^>]*\bsign="svg"[^>]*>', head)
    if not m:
        return head
    open_end = m.end()
    depth = 1
    pos = open_end
    tag_re = re.compile(r"<(/?)g\b[^>]*?(/?)>")
    close_start = None
    while depth:
        nxt = tag_re.search(head, pos)
        if not nxt:
            return head
        if nxt.group(1):
            depth -= 1
        elif not nxt.group(2):
            depth += 1
        pos = nxt.end()
        if depth == 0:
            # ``pos`` is now *past* the closing </g>: the whole layer - opening
            # tag included - is replaced, so keeping the close would leave an
            # unbalanced </g> and the payload would stop parsing
            # ("mismatched tag", caught by check_skill's compose+encode case).
            break
    if depth:                               # pragma: no cover - defensive
        return head
    return head[:m.start()] + layers + head[pos:]


def _apply_text_config(symbol, text, color, size, line_height):
    try:
        cfg = json.loads(symbol.get("SymbolStateTextConfig") or "{}")
    except ValueError:
        cfg = {}
    rows = cfg if isinstance(cfg, dict) else {}
    # Mirror the number of *pictures* declared in SymbolStateMd5Config, not
    # StateCount (which is forced to >=2 even for a one-picture button). A
    # two-picture symbol needs a text row per state or Designer can list only
    # one figure (same field report as SymbolGroupDisplayConfig). A one-picture
    # button must stay at one row - a text state with no matching picture is a
    # shape no captured sample ever showed.
    try:
        md5cfg = json.loads(symbol.get("SymbolStateMd5Config") or "{}")
        n_states = max(1, len(md5cfg))
    except (TypeError, ValueError):
        n_states = 1
    for state in [str(i) for i in range(n_states)]:
        row = rows.get(state)
        if not isinstance(row, dict):
            if state != "0" and isinstance(rows.get("0"), dict):
                import copy
                row = copy.deepcopy(rows["0"])   # clone state-0's font/colour
            else:
                row = {"c": color or "#FFFFFF", "ism": 1}
            rows[state] = row
        if color:
            row["c"] = color
        block = row.get("single")
        if not isinstance(block, dict):
            block = {}
            row["single"] = block
        block["t"] = text
        if size:
            block["s"] = float(size)
        if line_height:
            block["sh"] = float(line_height)
        for lang in ("zh_0", "en_0"):
            ref = row.get(lang)
            if isinstance(ref, dict):
                ref["t"] = text
                if size:
                    ref["s"] = float(size)
                if line_height:
                    ref["sh"] = float(line_height)
    symbol["SymbolStateTextConfig"] = _config(rows)


def _text_rows(hwkey, text, color, size, line_height, n_states: int = 1):
    base = {"c": color or "#FFFFFF", "t": text, "f": "微软雅黑",
            "s": _short(float(size or 12)), "sh": _short(float(line_height or (size or 12) * 1.333)),
            "fs": "Regular", "u": "0", "st": "0"}
    zh = dict(base, fe="Microsoft YaHei")
    count = max(1, int(n_states or 1))
    zh_cfg = {str(i): dict(zh) for i in range(count)}
    en_cfg = {str(i): dict(base) for i in range(count)}
    return [
        {"ID": 0, "Hwkey": hwkey, "Name": None, "Language": "zh_0",
         "ContentConfig": _config(zh_cfg), "WinId": 22,
         "TextLocalId": "st", "IsPublicWindow": None, "Memo": None, "ClassifyId": 0},
        {"ID": 0, "Hwkey": hwkey, "Name": None, "Language": "en_0",
         "ContentConfig": _config(en_cfg), "WinId": 22,
         "TextLocalId": "st", "IsPublicWindow": None, "Memo": None, "ClassifyId": 0},
    ]


def _fit_text_block(head: str, width, height, size, line_height, color,
                    family=None, family_en=None, text_box=None):
    """Rewrite the textBlock box to the symbol box so text centres in the picture.

    ``text_box`` (optional, symbol-space fractions ``[x, y, w, h]``) places the
    caption in a sub-region - e.g. the lower half of a nav button whose icon
    lives in the upper half. Default ``None`` keeps the full-box centring every
    existing control relies on. ``vertical-align`` is written with the spelling
    the native application itself produces (``milldle``).
    """
    import re
    m = re.search(r"<textBlock\b[^>]*>", head)
    if not m:
        return head
    tag = m.group(0)
    if text_box and len(text_box) == 4:
        fx, fy, fw, fh = [float(v) for v in text_box]
        box = (width * fx, height * fy, width * fw, height * fh)
    else:
        box = (0, 0, width, height)
    bx, by, bw, bh = box
    tag = re.sub(r'\sx="[^"]*"', ' x="%s"' % _short(bx), tag, count=1)
    tag = re.sub(r'\sy="[^"]*"', ' y="%s"' % _short(by), tag, count=1)
    tag = re.sub(r'\swidth="[^"]*"', ' width="%s"' % _short(bw), tag, count=1)
    tag = re.sub(r'\sheight="[^"]*"', ' height="%s"' % _short(bh), tag, count=1)
    if size:
        tag = re.sub(r'\sfont-size="[^"]*"', ' font-size="%s"' % _short(size), tag, count=1)
    if line_height:
        tag = re.sub(r'\ssh="[^"]*"', ' sh="%s"' % _short(line_height), tag, count=1)
    if color:
        tag = re.sub(r'\stext-color="[^"]*"', ' text-color="%s"' % color, tag, count=1)
    if family:
        tag = re.sub(r'\sfont-family="[^"]*"', ' font-family="%s"' % family, tag, count=1)
    if family_en:
        tag = re.sub(r'\sfonten="[^"]*"', ' fonten="%s"' % family_en, tag, count=1)
    if "vertical-align=" not in tag:
        # Append the attribute *without* changing the tag's form: a value box
        # ships <textBlock ...>-88888</textBlock> (the numeric placeholder lives
        # in the element body). Forcing "/>" here turned that into a self-closing
        # tag, the body survived as loose text and the payload stopped parsing.
        closing = "/>" if tag.rstrip().endswith("/>") else ">"
        cut = tag.rfind(closing)
        tag = tag[:cut].rstrip() + ' vertical-align="milldle" ' + closing
    return head[:m.start()] + tag + head[m.end():]


# ---------------------------------------------------------------------------
# face rendering
# ---------------------------------------------------------------------------
def render_face(size, fill, *, radius=6, border=None, shade=0.0,
                density=3, border_width=1, shape="face", knob=None,
                arc=0.0, glow=0.55, scale=0.70,
                icon=None, icon_color=None, bar=None):
    """Render a control graphic as PNG bytes (RGBA, transparent outside).

    This is the whole point of the image route: a picture may carry a gradient,
    a highlight or a 1px border - things the captured svg symbols never express
    (all 48 primitives ship ``stroke="none"``, ``stroke-width`` appears zero
    times). The runtime only ever blits this image, so what is drawn here is
    exactly what the panel shows.

    ``shape`` selects the geometry, all drawn into the same box:

    ``face``    rounded rectangle - buttons, value readouts, text fields.
    ``lamp``    a flat disc inside a thin rim with a soft halo outside it.
                ``scale`` shrinks the disc so the halo has room (0.70 of the
                slot's short side), ``glow`` sets the halo strength.
    ``switch``  a pill track with a sliding knob - ``arc`` is the knob travel,
                0 = left (off) and 1 = right (on).

    ``segment`` a two-cell control ("手动 | 自动"): one cell is highlighted in
                ``fill`` and the other sits muted in ``knob``. ``arc`` picks
                which cell is active (0 = left, 1 = right). The captions are
                painted into the PNG because a native control owns a single
                text layer and cannot label the two halves independently, and
                that text layer is deliberately empty so it cannot double-print.
    """
    if shape == "lamp":
        return render_lamp(size, fill, border=border, density=density,
                           border_width=border_width, glow=glow, scale=scale)
    if shape == "switch":
        return render_switch(size, fill, border=border, density=density,
                             border_width=border_width, knob=knob, arc=arc)
    if shape == "segment":
        return render_segment(size, fill, border=border, density=density,
                              border_width=border_width, knob=knob, arc=arc,
                              radius=radius)
    if shape == "nav":
        return render_nav(size, fill, density=density,
                          icon=icon, icon_color=icon_color,
                          bar=bar, radius=radius)
    return _render_rounded(size, fill, radius=radius, border=border,
                           shade=shade, density=density,
                           border_width=border_width)


def _render_rounded(size, fill, *, radius, border, shade, density, border_width):
    from PIL import Image, ImageDraw

    w, h = int(round(size[0])), int(round(size[1]))
    if w <= 0 or h <= 0:
        raise ValueError("face size must be positive")
    s = max(2, int(density))
    box = (0, 0, w * s - 1, h * s - 1)
    img = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = max(0, int(round(radius * s)))
    base = _rgb(fill)
    d.rounded_rectangle(box, radius=r, fill=base + (255,))
    if shade:
        # Gentle top-down shade: a flat block reads as a placeholder, the
        # captured library buttons all carry a light-to-dark ramp.
        top = _mix(base, (255, 255, 255), max(0.0, shade))
        bot = _mix(base, (0, 0, 0), max(0.0, shade))
        grad = Image.new("RGBA", (1, h * s))
        gd = ImageDraw.Draw(grad)
        for y in range(h * s):
            t = y / max(1, h * s - 1)
            c = _mix(top, bot, t)
            gd.point((0, y), fill=c + (255,))
        mask = Image.new("L", (w * s, h * s), 0)
        ImageDraw.Draw(mask).rounded_rectangle(box, radius=r, fill=255)
        img.paste(grad.resize((w * s, h * s)), (0, 0), mask)
    if border:
        d.rounded_rectangle(box, radius=r, outline=_rgb(border) + (255,),
                            width=max(1, int(round(border_width * s))))
    img = img.resize((w, h), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _diag(size):
    w, h = int(round(size[0])), int(round(size[1]))
    if w <= 0 or h <= 0:
        raise ValueError("symbol size must be positive")
    return w, h, max(w, h)


def render_lamp(size, fill, *, border=None, density=3, border_width=1,
                glow=0.55, scale=0.70):
    """A status lamp: flat disc + soft outer glow, no shading.

    The first version modelled a glass dome (off-centre radial ramp + specular
    dot), which is what ``HWLight8`` draws natively. On a dark panel that read as
    a heavy 3D bead and it filled the whole slot, so a row of them looked like
    buttons. The flat look is deliberately simpler and closer to how a status
    light is drawn in a modern HMI: one solid colour inside a thin rim, and the
    light itself expressed as a halo *outside* the disc.

    ``scale`` is the disc diameter as a fraction of the slot's short side - the
    remaining margin is what the halo lives in, so the lamp never has to draw
    outside its own box. ``glow`` is the halo strength; the "off" state passes a
    low value (or 0) and gets a plain dark disc with no light around it.
    """
    from PIL import Image, ImageDraw, ImageFilter

    w, h, _ = _diag(size)
    s = max(2, int(density))
    W, H = w * s, h * s
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cx, cy = W / 2.0, H / 2.0
    body = _rgb(fill)
    rim = _rgb(border) if border else _mix(body, (255, 255, 255), 0.40)
    outer = min(W, H) / 2.0
    k = max(0.30, min(1.0, float(scale)))
    R = outer * k
    ring = max(1, int(round(border_width * s)))

    g = max(0.0, min(1.0, float(glow)))
    if g > 0.01:
        # The halo has to die out *inside* the picture. Blurring a disc that fills
        # the box smeared it into the border, where the crop cut it off and left a
        # visible square - exactly the hard edge a flat glow must not have. So the
        # halo is a radial falloff painted ring by ring from the rim of the disc
        # outwards, reaching zero just short of the box edge.
        halo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        hd = ImageDraw.Draw(halo)
        r_out = outer * 0.94
        steps = max(12, int(round(r_out - R)))
        for i in range(steps, -1, -1):
            tt = i / float(steps)                  # 0 at the disc, 1 at the edge
            rr = R + (r_out - R) * tt
            alpha = int(round(205 * g * (1.0 - tt) ** 1.9))
            if alpha <= 0:
                continue
            hd.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                       fill=body + (alpha,))
        img = Image.alpha_composite(img, halo)

    d = ImageDraw.Draw(img)
    # Flat fill: no gradient, no highlight - the halo is the only "light".
    d.ellipse([cx - R, cy - R, cx + R, cy + R], fill=body + (255,))
    if ring:
        d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=rim + (255,),
                  width=ring)

    img = img.resize((w, h), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def render_nav(size, fill, *, density=3, icon=None, icon_color=None,
               bar=None, radius=8):
    """One left-nav item: rounded background + selection bar + line icon.

    The icon lives in the upper portion of the panel so the caption (placed by
    ``text_box`` into the lower portion) and the graphic belong to ONE native
    ``WinOpBtn``: clicking anywhere on the item - icon or text - triggers the
    same page jump, and the caption stays editable as a normal textBlock.

    ``icon`` is 0..4 (grid / hand / sliders / chip / wrench). ``bar`` is the
    colour of the thin selection strip on the left edge (None = no strip).
    """
    from PIL import Image, ImageDraw
    w, h, _ = _diag(size)
    s = max(2, int(density))
    W, H = w * s, h * s
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    base = _rgb(fill)
    d.rounded_rectangle([0, 0, W - 1, H - 1], radius=max(0, int(radius * s)),
                        fill=base + (255,))
    if bar:
        d.rounded_rectangle([8 * s, 18 * s, 12 * s, 68 * s], radius=2 * s,
                            fill=_rgb(bar) + (255,))
    if icon is not None:
        _nav_glyph(d, int(icon), W / 2.0, 24 * s,
                   _rgb(icon_color or "#FFFFFF") + (255,), s)
    img = img.resize((w, h), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _nav_glyph(d, idx, cx, cy, color, s):
    """Five linear 20x20 nav icons, drawn in density-scaled symbol space."""
    c = color
    lw = max(1, round(2 * s))
    if idx == 0:  # grid 2x2
        for gx, gy in ((cx - 9 * s, cy - 9 * s), (cx + 1 * s, cy - 9 * s),
                       (cx - 9 * s, cy + 1 * s), (cx + 1 * s, cy + 1 * s)):
            d.rectangle([gx, gy, gx + 8 * s, gy + 8 * s], outline=c, width=lw)
    elif idx == 1:  # hand pointer
        d.rounded_rectangle([cx - 7 * s, cy - 2 * s, cx + 3 * s, cy + 9 * s],
                            radius=2 * s, outline=c, width=lw)
        for dx, dy in ((-4, -10), (0, -8), (4, -6)):
            d.line([(cx + dx * s, cy - 2 * s), (cx + dx * s, cy + dy * s)],
                   fill=c, width=lw)
    elif idx == 2:  # sliders
        for sy, sx in ((cy - 6 * s, cx - 3 * s), (cy + 1 * s, cx + 4 * s),
                       (cy + 8 * s, cx - 6 * s)):
            d.line([(cx - 9 * s, sy), (cx + 9 * s, sy)], fill=c, width=lw)
            d.ellipse([sx - 3 * s, sy - 3 * s, sx + 3 * s, sy + 3 * s],
                      outline=c, width=lw)
    elif idx == 3:  # chip
        d.rounded_rectangle([cx - 7 * s, cy - 7 * s, cx + 7 * s, cy + 7 * s],
                            radius=2 * s, outline=c, width=lw)
        for p in (-4, 0, 4):
            d.line([(cx + p * s, cy - 11 * s), (cx + p * s, cy - 7 * s)], fill=c, width=lw)
            d.line([(cx + p * s, cy + 7 * s), (cx + p * s, cy + 11 * s)], fill=c, width=lw)
            d.line([(cx - 11 * s, cy + p * s), (cx - 7 * s, cy + p * s)], fill=c, width=lw)
            d.line([(cx + 7 * s, cy + p * s), (cx + 11 * s, cy + p * s)], fill=c, width=lw)
    else:  # wrench
        d.ellipse([cx - 9 * s, cy - 9 * s, cx + 1 * s, cy + 1 * s],
                  outline=c, width=3 * s)
        d.line([(cx - 2 * s, cy - 2 * s), (cx + 9 * s, cy + 9 * s)],
               fill=c, width=lw + 2 * s)


def render_switch(size, fill, *, border=None, density=3, border_width=1,
                  knob=None, arc=0.0):
    """A bit switch: pill track plus a knob that sits left (off) or right (on).

    ``arc`` is the knob travel in 0..1 units of the free space, so an off state
    passes 0 and an on state passes 1. Drawn as a picture for the same reason as
    the lamp: ``HWNewSwitch2`` is a library reference and vanishes when the
    panel cannot resolve it.
    """
    from PIL import Image, ImageDraw

    w, h, _ = _diag(size)
    s = max(2, int(density))
    W, H = w * s, h * s
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    track = _rgb(fill)
    ring = max(1, int(round(border_width * s)))
    # A switch is wider than it is tall (the native HWNewSwitch2 draws 180x120).
    # Filling a square slot edge to edge turned it into a light square with a huge
    # knob, so the track keeps a 1.5:1 shape and is centred in whatever box it is
    # given, exactly like the native symbol leaves margins around itself.
    tw = min(float(W), float(H) * 1.5)
    th = tw / 1.5
    tx, ty = (W - tw) / 2.0, (H - th) / 2.0
    box = [tx, ty, tx + tw - 1, ty + th - 1]
    r = th / 2.0
    d.rounded_rectangle(box, radius=r, fill=track + (255,))
    if border:
        d.rounded_rectangle(box, radius=r, outline=_rgb(border) + (255,),
                            width=ring)
    pad = max(ring + 1, int(round(th * 0.18)))
    kd = th - 2 * pad
    if kd <= 0:
        kd = th - 1
    travel = max(0.0, min(1.0, float(arc)))
    x0 = tx + pad + travel * (tw - 2 * pad - kd)
    kc = _rgb(knob) if knob else _mix(track, (255, 255, 255), 0.86)
    kbox = [x0, ty + pad, x0 + kd, ty + pad + kd]
    # One soft shadow under the knob so it separates from the track. It is drawn
    # on its own layer, blurred, composited, and only then is the knob painted -
    # painting first and shading after would tint the knob itself.
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    sd.rounded_rectangle([kbox[0], kbox[1] + kd * 0.10, kbox[2], kbox[3]],
                         radius=kd * 0.28, fill=(0, 0, 0, 70))
    from PIL import ImageFilter
    shade = shade.filter(ImageFilter.GaussianBlur(radius=max(1.0, kd * 0.06)))
    img = Image.alpha_composite(img, shade)
    ImageDraw.Draw(img).rounded_rectangle(kbox, radius=kd * 0.28,
                                         fill=kc + (255,))
    img = img.resize((w, h), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def render_segment(size, fill, *, border=None, density=3, border_width=1,
                   arc=0.0, radius=6, knob=None, muted="#E3EAF1",
                   muted_text="#8C9AA8", active_text="#FFFFFF",
                   left_label="手动", right_label="自动"):
    """A two-cell segmented switch baked as one picture.

    The native control has exactly one caption channel; two independently
    labelled cells cannot be expressed there, so both labels and the active
    highlight go into the PNG. The two states are two pictures, selected by
    ``SymbolStateMd5Config`` exactly like the knob and lamp - no extra control,
    no second text layer, no library reference.
    """
    from PIL import Image, ImageDraw, ImageFont
    from functools import lru_cache

    w, h, _ = _diag(size)
    s = max(2, int(density))
    W, H = w * s, h * s
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = max(0, int(round(radius * s)))
    line = max(1, int(round(border_width * s)))

    @lru_cache(maxsize=8)
    def face(px, bold):
        for path in ((r"C:\Windows\Fonts\msyhbd.ttc" if bold
                      else r"C:\Windows\Fonts\msyh.ttc"),
                     r"C:\Windows\Fonts\simhei.ttf"):
            try:
                return ImageFont.truetype(path, px)
            except OSError:
                continue
        return ImageFont.load_default()

    # Each cell of a 52px slot is only ~26px wide - two CJK glyphs side by
    # side (~40px) get clipped. Stack them vertically: one column ~19px wide,
    # two rows ~38px tall, both inside the cell. The caption is still read as
    # 手动 / 自动, just top-to-bottom, which is natural for a segmented control.
    # Canvas is drawn at density s (W = w*s), so the font must be scaled by s
    # too - building it at logical px makes the caption tiny after downsample.
    fs = max(11, int(round(h * 0.38)))
    font = face(fs * s, True)
    cells = [
        (0, W // 2, left_label, arc < 0.5),
        (W // 2, W, right_label, arc >= 0.5),
    ]
    outer = [0, 0, W - 1, H - 1]
    # A rounded clip keeps the two rectangles from squareing off the corners.
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle(outer, radius=r, fill=255)
    for x0, x1, label, active in cells:
        bg = _rgb(fill if active else (knob or muted))
        fg = _rgb(active_text if active else muted_text)
        d.rectangle([x0, 0, x1, H], fill=bg + (255,))
        # If the label cannot fit on one line inside the cell, stack the
        # glyphs vertically so none is clipped.
        avail = (x1 - x0) - 2 * line
        rows = [label] if d.textlength(label, font=font) <= avail else list(label)
        line_h = fs * s
        top = (H - line_h * len(rows)) / 2
        for ri, row in enumerate(rows):
            box = d.textbbox((0, 0), row, font=font)
            tw = box[2] - box[0]
            d.text(((x0 + x1 - tw) / 2 - box[0], top + ri * line_h - box[1]),
                   row, font=font, fill=fg + (255,))
    d.line([W // 2, 0, W // 2, H], fill=_rgb("#FFFFFF") + (150,), width=line)
    img.putalpha(mask)
    if border:
        d.rounded_rectangle(outer, radius=r, outline=_rgb(border) + (255,),
                            width=line)
    img = img.resize((w, h), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _rgb(h):
    h = str(h).lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))
