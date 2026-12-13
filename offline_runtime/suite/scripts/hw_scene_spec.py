"""Build a project from a declarative JSON spec.

Spec sketch
-----------
{
  "name": "Demo", "width": 1024, "height": 600, "canvas": "#14181D",
  "pages": [
    {"name": "运行总览", "elements": [
      {"kind": "panel", "x": 20, "y": 20, "w": 300, "h": 200,
       "fill": "#1D242C", "radius": 10},
      {"kind": "text", "x": 32, "y": 28, "w": 200, "h": 22,
       "text": "标题", "color": "#E9EFF6", "size": 15, "bold": true},
      {"kind": "number", "x": 32, "y": 60, "w": 140, "h": 48,
       "text": "0.52", "variable": "$AI_Vel", "size": 28},
      {"kind": "lamp", "x": 300, "y": 30, "d": 16, "variable": "$DI_Run"},
      {"kind": "switch", "x": 300, "y": 60, "w": 72, "h": 40,
       "variable": "$DO_Fan"},
      {"kind": "input", "x": 300, "y": 110, "w": 140, "h": 34,
       "text": "0.50", "variable": "$P_Set"},
      {"kind": "bg", "png": "art/bg_room.png", "scrim": 0.3},
      {"kind": "pix", "x": 20, "y": 240, "w": 400, "h": 260,
       "png": "art/hood.png", "fit": "contain"},
      {"kind": "button", "x": 20, "y": 520, "w": 108, "h": 56,
       "text": "报警", "target": "报警记录",
       "state_images": ["art/nav-released.png", "art/nav-pressed.png"]}
    ]}
  ],
  "nav": {"x": 32, "y": 520, "w": 108, "h": 56, "gap": 8,
          "fill": "#243040", "labels": ["总览", "报警"]}
}
"""
from __future__ import annotations

import io
import json
import os

from PIL import Image

import hwgen
import hw_stateart
from hw_cursor9 import add_cursor9, add_instrument

KINDS = {"panel", "text", "number", "input", "lamp", "switch", "mutisw",
         "wordlamp", "button", "alarm", "date", "clock", "pix",
         "bg", "barchart", "piechart", "trend", "cursor9", "instrument",
         "flowpipe"}

CHART_KINDS = ("barchart", "piechart", "trend")

# 高级控件（图表）未绑定变量时，仿真中显示的是控件自带的演示数据。
# 每条图表下方必须带这句提示，避免把演示曲线当成真实工况。
CHART_HINT = "未绑定变量时仿真需删除"

ALIASES = {"shape": "panel", "alarmtable": "alarm", "mutiswitch": "mutisw",
           "bar": "barchart", "pie": "piechart", "curve": "trend",
           "trendchart": "trend", "background": "bg", "backdrop": "bg",
           # 图片面板（R1）加载会黑块：统一改走位灯壳承载
           "image": "pix",
           "waterflow": "flowpipe", "flow": "flowpipe", "polyline_water": "flowpipe"}


def _kind(el):
    return ALIASES.get(el.get("kind"), el.get("kind"))


def _num(el, key, default=None, required=True):
    if key not in el:
        if required:
            raise hwgen.GenError("element %r is missing %r" % (el.get("kind"), key))
        return default
    try:
        return float(el[key])
    except (TypeError, ValueError):
        raise hwgen.GenError("%r must be a number" % key)


def _rect(el):
    return (_num(el, "x"), _num(el, "y"), _num(el, "w"), _num(el, "h"))


def _check(el, idx):
    kind = _kind(el)
    if kind not in KINDS:
        raise hwgen.GenError(
            "element %d: unknown kind %r (allowed: %s)"
            % (idx, el.get("kind"), ", ".join(sorted(KINDS))))
    if kind == "button" and not el.get("target"):
        raise hwgen.GenError(
            "element %d: button requires target=<declared page name>" % idx)
    if kind in ("button", "lamp", "switch") and "state_images" in el:
        images = el["state_images"]
        if (not isinstance(images, list) or len(images) != 2 or not any(images)
                or not all(p is None or isinstance(p, str) and p for p in images)):
            raise hwgen.GenError("element %d: state_images needs S0 and S1 PNG paths" % idx)
    if kind == "bg":
        if not el.get("png"):
            raise hwgen.GenError("element %d: bg requires png=<path>" % idx)
        for key in ("x", "y", "w", "h"):
            if key in el:
                _num(el, key)
        return
    if kind == "flowpipe":
        pts = el.get("points")
        if not isinstance(pts, list) or len(pts) < 2:
            raise hwgen.GenError("element %d: flowpipe requires points=[[x,y], ...] (>=2)" % idx)
        return
    if kind == "lamp":
        if el.get("state_images"):
            _rect(el)
        else:
            _num(el, "x")
            _num(el, "y")
            if "d" not in el and "w" not in el:
                raise hwgen.GenError("element %d: lamp needs d or w" % idx)
            _num(el, "d") if "d" in el else _num(el, "w")
    else:
        _rect(el)
    if kind in ("wordlamp", "mutisw") and not isinstance(el.get("states"), list):
        raise hwgen.GenError("element %d: %s needs a states array"
                             % (idx, kind))


def _is_dark(color):
    """Rough luminance test used to pick a readable hint colour."""
    try:
        c = str(color).lstrip("#")
        r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    except (ValueError, IndexError):
        return True
    return (0.299 * r + 0.587 * g + 0.114 * b) < 128


def _hex_rgb(value, default=(0, 0, 0)):
    h = str(value or "").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    except (ValueError, IndexError):
        return default


def _fit_image(img, w, h, mode):
    """把外部素材摆进控件矩形。cover 裁切、contain 留透明边、stretch 拉伸。"""
    w, h = max(1, int(round(w))), max(1, int(round(h)))
    iw, ih = img.size
    if (iw, ih) == (w, h):
        return img
    if mode == "stretch":
        return img.resize((w, h), Image.LANCZOS)
    scale = (max(w / float(iw), h / float(ih)) if mode == "cover"
             else min(w / float(iw), h / float(ih)))
    nw, nh = max(1, int(round(iw * scale))), max(1, int(round(ih * scale)))
    resized = img.resize((nw, nh), Image.LANCZOS)
    if mode == "cover":
        left, top = (nw - w) // 2, (nh - h) // 2
        return resized.crop((left, top, left + w, top + h))
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    canvas.alpha_composite(resized, ((w - nw) // 2, (h - nh) // 2))
    return canvas


def _prepare_art(path, w, h, el, default_fit="auto", canvas="#FFFFFF"):
    """读取外部生成的图片并按控件尺寸处理，返回 PNG 字节。

    支持字段：
      fit     "cover"（铺满裁切，背景默认）/ "contain"（等比留白，设备默认）
              / "stretch"（直接拉伸）/ "auto"（比例差 >3% 时按默认策略处理）
      scrim   0~1，在图上叠一层半透明色，保证压在上面的文字可读（背景用）
      scrim_color  叠色，默认按底图明暗自动选
      opacity 0~1，整体透明度（设备贴图淡出用）
    """
    with open(path, "rb") as fh:
        raw = fh.read()
    need = bool(el.get("fit") or el.get("scrim") or el.get("opacity"))
    with Image.open(io.BytesIO(raw)) as probe:
        iw, ih = probe.size
    if not need and (iw, ih) == (int(round(w)), int(round(h))):
        return raw                      # 尺寸已精确匹配：原样使用，不重采样
    with Image.open(io.BytesIO(raw)) as probe:
        img = probe.convert("RGBA")
    mode = el.get("fit") or default_fit
    if mode == "auto":
        same = abs(iw - w) <= 1 and abs(ih - h) <= 1
        if same:
            mode = "stretch"
        else:
            ratio_src = iw / float(ih or 1)
            ratio_dst = w / float(h or 1)
            mode = default_fit if abs(ratio_src / ratio_dst - 1) > 0.03 \
                else "stretch"
    img = _fit_image(img, w, h, mode)
    scrim = el.get("scrim")
    if scrim:
        k = max(0.0, min(1.0, float(scrim)))
        color = el.get("scrim_color")
        if not color:
            # 浅色画布压一层深色，深色画布压一层浅色——都为了文字可读
            color = "#0B1219" if not _is_dark(canvas) else "#FFFFFF"
        r, g, b = _hex_rgb(color)
        layer = Image.new("RGBA", img.size, (r, g, b, int(255 * k)))
        img = Image.alpha_composite(img, layer)
    opacity = el.get("opacity")
    if opacity is not None:
        k = max(0.0, min(1.0, float(opacity)))
        alpha = img.getchannel("A").point(lambda v: int(v * k))
        img.putalpha(alpha)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def build(builder, spec_path):
    with open(spec_path, "r", encoding="utf-8-sig") as f:
        try:
            spec = json.load(f)
        except ValueError as e:
            raise hwgen.GenError("spec is not valid JSON: %s" % e)

    pages = spec.get("pages") or []
    if not pages:
        raise hwgen.GenError("spec has no pages")
    if len(pages) > 64:
        raise hwgen.GenError("too many pages (%d)" % len(pages))

    base = os.path.dirname(os.path.abspath(spec_path))

    def resolve(p):
        if not p:
            return p
        if os.path.isabs(p):
            return p
        for cand in (os.path.join(base, p), os.path.join(hwgen.HERE, p)):
            if os.path.isfile(cand):
                return cand
        raise hwgen.GenError("image not found: %s" % p)

    canvas = spec.get("canvas") or None
    dark = _is_dark(canvas or "#0b0c0e")
    page_theme = spec.get("theme") or None
    made = []
    for page_spec in pages:
        name = page_spec.get("name")
        if not name:
            raise hwgen.GenError("every page needs a name")
        made.append(builder.new_page(name, canvas,
                                     width=page_spec.get("width"),
                                     height=page_spec.get("height")))

    by_name = {}
    for page, page_spec in zip(made, pages):
        by_name[page_spec["name"]] = page

    for page, page_spec in zip(made, pages):
        els = list(page_spec.get("elements") or [])
        # 背景图必须最先落库，才能压在面板/管线下面；导航仍然最后画，
        # 所以「导航栏纯色」不会被背景图破坏（R21）。
        order = ([i for i, e in enumerate(els) if _kind(e) == "bg"] +
                 [i for i, e in enumerate(els) if _kind(e) != "bg"])
        for i in order:
            el = els[i]
            _check(el, i)
            kind = _kind(el)
            if kind == "panel":
                x, y, w, h = _rect(el)
                builder.clone(page, "shape", x, y, w, h,
                              fill=el.get("fill") or "#1D242C",
                              radius=_num(el, "radius", 10, False))
            elif kind == "text":
                x, y, w, h = _rect(el)
                builder.clone(page, "text", x, y, w, h,
                              text=el.get("text", ""),
                              color=el.get("color"),
                              size=_num(el, "size", None, False),
                              align=el.get("align"),
                              bold=el.get("bold"))
            elif kind in ("number", "input"):
                x, y, w, h = _rect(el)
                # Never forward a business reading: an unbound numeric
                # control must keep the official all-8 placeholder mask.
                builder.clone(page, kind, x, y, w, h,
                              color=el.get("color"),
                              size=_num(el, "size", None, False),
                              align=el.get("align"),
                              transparent_face=el.get("transparent_face", False),
                              state_index=int(el.get("state", 0)))
            elif kind in ("lamp","switch"):
                images = el.get("state_images")
                art = None
                if images:
                    x, y, w, h = _rect(el)
                    lamp_color = el.get("color") or "#3EC38A"
                    ratio = 2 if el.get("pixel_ratio") == 2 else 1
                    fallback = hw_stateart.pill_switch if kind == "switch" else hw_stateart.lamp
                    images = [_prepare_art(resolve(filename), w*ratio, h*ratio, {}, default_fit="stretch") if filename else
                              fallback(w, h, index == 1, lamp_color) for index, filename in enumerate(images)]
                    art = lambda i, _w, _h, images=images: images[i]
                elif kind == "switch":
                    x, y, w, h = _rect(el)
                else:
                    x, y = _num(el, "x"), _num(el, "y")
                    w = h = _num(el, "d", None, False) or _num(el, "w")
                builder.clone(page, kind, x, y, w, h, color=el.get("color"), art=art,
                              states=el.get("states"), bit_action=el.get("bit_action"), state_index=int(el.get("state", 0)))
            elif kind == "cursor9":
                add_cursor9(builder, page, el)
            elif kind == "instrument":
                add_instrument(builder, page, el)
            elif kind == "flowpipe":
                builder.add_flow_pipe(
                    page,
                    el["points"],
                    color=el.get("color") or "#38BDF8",
                    width=_num(el, "width", 4, False),
                    dasharray=el.get("dasharray") or "10 10",
                    enable=bool(el.get("enable", False)),
                    express=el.get("express") or el.get("variable") or "",
                    direction=el.get("direction") or "forward",
                )
            elif kind in ("mutisw", "wordlamp"):
                x, y, w, h = _rect(el)
                images = el.get("state_images")
                art = None
                if images:
                    fallback = hw_stateart.statechip if kind == "mutisw" else hw_stateart.wordlamp_bg
                    colors = el["state_colors"]
                    pictures = [_prepare_art(resolve(file), w*2, h*2, {}, default_fit="stretch") if file else
                                (fallback(w*2, h*2, i, len(images), colors[i]) if kind=="mutisw" else
                                 fallback(w*2, h*2, colors[i], i, len(images))) for i,file in enumerate(images)]
                    art = lambda i, _w, _h, pictures=pictures: pictures[i]
                builder.clone(page, kind, x, y, w, h, art=art, states=el.get("states") or ["停止", "运行"],
                              color=el.get("color"),
                              state_colors=el.get("state_colors"),
                              state_index=int(el.get("state", 0)),
                              show_type=el.get("show_type"))
            elif kind == "alarm":
                x, y, w, h = _rect(el)
                builder.clone(page, "alarmtable", x, y, w, h,
                              theme=el.get("theme"), alarm_mode=el.get("mode"))
            elif kind in CHART_KINDS:
                # 海为高级控件：柱状图 / 饼图 / 趋势图。真实控件，非图片。
                x, y, w, h = _rect(el)
                builder.clone(page, kind, x, y, w, h,
                              theme=el.get("theme") or page_theme)
                if el.get("hint", True):
                    # 未绑定变量时图表显示的是控件自带演示数据，仿真前应删除。
                    hw = min(max(120.0, w), 340.0)
                    hy = y + h + 3
                    if hy + 16 > page.height:
                        hy = max(0.0, y - 19)
                    builder.clone(
                        page, "text", x, hy, hw, 16,
                        text=el.get("hint_text") or CHART_HINT,
                        size=el.get("hint_size") or 10,
                        color=el.get("hint_color")
                        or ("#8aa2ad" if dark else "#4b6472"))
            elif kind == "date":
                x, y, w, h = _rect(el)
                builder.clone(page, "date", x, y, w, h,
                              color=el.get("color"),
                              size=_num(el, "size", None, False))
            elif kind == "clock":
                x, y, w, h = _rect(el)
                builder.clone(page, "clock", x, y, w, h,
                              color=el.get("color"),
                              system_clock_format=el.get("clock_format"),
                              size=_num(el, "size", None, False))
            elif kind in ("pix", "bg"):
                # 位图素材（外部生成器 / 3D 渲染 / 用户切图）统一走位灯壳，
                # 不引入图片面板控件（R1）。bg 默认铺满并裁切，pix 等比留白。
                if kind == "bg":
                    x = _num(el, "x", 0.0, False)
                    y = _num(el, "y", 0.0, False)
                    w = _num(el, "w", page.width, False)
                    h = _num(el, "h", page.height, False)
                    fit = el.get("fit") or "cover"
                else:
                    x, y, w, h = _rect(el)
                    fit = el.get("fit") or "auto"
                data = _prepare_art(resolve(el.get("png")), w, h, el,
                                    default_fit=fit, canvas=canvas or "#FFFFFF")
                builder.clone(page, "lamp", x, y, w, h, states=["", ""],
                              art=lambda i, pw, ph, d=data: d)
            elif kind == "button":
                x, y, w, h = _rect(el)
                target = el.get("target")
                page_target = None
                page_target = by_name.get(target)
                if page_target is None:
                    raise hwgen.GenError(
                        "button target %r is not a declared page" % target)
                images = el.get("state_images")
                art = None
                if images:
                    ratio = 2 if el.get("pixel_ratio") == 2 else 1
                    images = [_prepare_art(resolve(filename), w*ratio, h*ratio, {}, default_fit="stretch") if filename else None
                              for filename in images]
                    art = lambda i, _w, _h, images=images: images[i]
                color = el.get("color")
                builder.clone(page, "nav",
                              x, y, w, h, text=el.get("text", ""),
                              color=color, bold=el.get("bold"),
                              size=_num(el, "size", None, False),
                              fill=el.get("fill") or "#243040",
                              target_page=page_target,
                              art=art, state_colors=[color, color] if art and color else None,
                              icon=el.get("icon"),
                              icon_color=el.get("icon_color"),
                              icon_pos=el.get("icon_pos") or "left",
                              icon_size=_num(el, "icon_size", 20, False))

    nav = spec.get("nav")
    if nav:
        labels = nav.get("labels") or [p.get("name", "") for p in pages]
        if len(labels) != len(made):
            raise hwgen.GenError("nav.labels must have %d entries" % len(made))
        nx, ny = _num(nav, "x", 32, False), _num(nav, "y", 520, False)
        nw, nh = _num(nav, "w", 108, False), _num(nav, "h", 56, False)
        gap = _num(nav, "gap", 8, False)
        for page in made:
            for i, target in enumerate(made):
                builder.clone(page, "nav", nx + i * (nw + gap), ny, nw, nh,
                              text=labels[i], target_page=target,
                              fill=nav.get("fill") or "#243040",
                              color=nav.get("color") or "#E9EFF6")
    return made
