"""Neutral per-state artwork for Haiwell multi-state controls.

Every state of a multi-state control needs its own picture. The designer
resolves state -> picture through:

    ProjectSymbolGroupLibrary.GroupConfig[state] -> SymbolId
    ProjectSymbolLibrary.SymbolId              -> PicMd5
    ProjectSymbol.SymbolStateMd5Config[state]  -> PicMd5

This module deliberately contains no product-specific scenes or themes.
It only draws generic lamps, switches and segmented state plates with
Pillow, so a generated project does not need a browser or the vendor
designer to build its state gallery.
"""
from __future__ import annotations

import io
import os

from PIL import Image, ImageDraw, ImageFilter

_WIN = os.environ.get("WINDIR", "C:\\Windows")

_FONTS = [
    (os.path.join(_WIN, "Fonts", "msyhbd.ttc"), True),
    (os.path.join(_WIN, "Fonts", "msyh.ttc"), False),
    (os.path.join(_WIN, "Fonts", "simhei.ttf"), False),
]


def font(size, bold=False):
    from PIL import ImageFont
    size = max(6, int(round(size)))
    order = _FONTS if bold else list(reversed(_FONTS))
    for path, _bold in order:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    for name in ("arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def rgb(value, default=(136, 136, 136)):
    if isinstance(value, (tuple, list)) and len(value) >= 3:
        return tuple(int(v) for v in value[:3])
    h = str(value or "").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    except Exception:
        return default


def mix(a, b, k):
    k = max(0.0, min(1.0, float(k)))
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


def rgba(c, a=255):
    return (int(c[0]), int(c[1]), int(c[2]), int(a))


LIGHT = False


def set_theme(value):
    """按画布底色亮度切换浅色/深色素材。"""
    global LIGHT
    v = (value or "").lstrip("#")
    try:
        r, g, b = int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16)
    except Exception:
        LIGHT = False
        return
    LIGHT = (0.299 * r + 0.587 * g + 0.114 * b) > 160


def png(img):
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _canvas(w, h, scale=2):
    w = max(2, int(round(w)))
    h = max(2, int(round(h)))
    return (Image.new("RGBA", (w * scale, h * scale), (0, 0, 0, 0)),
            scale, w * scale, h * scale)


def _finish(img, w, h):
    return png(img.resize((max(1, int(w)), max(1, int(h))), Image.LANCZOS))


def gradient(size, top, bottom):
    w, h = max(1, int(size[0])), max(1, int(size[1]))
    img = Image.new("RGBA", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        k = y / float(max(1, h - 1))
        d.line([(0, y), (w, y)], fill=rgba(mix(top, bottom, k)))
    return img


def _ring(img, d, cx, cy, rad, col, width):
    d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad],
              outline=rgba(col) if len(col) == 3 else col, width=max(1, width))


def lamp(w, h, on, color="#3EC38A"):
    """仪表灯：金属灯座 + 玻璃球面。

    从外到内五层——投影、金属外圈（上亮下暗）、暗槽、玻璃面（径向
    渐变，中心亮边缘收）、左上镜面高光；亮态另加一圈收紧的光晕。
    小尺寸下也不会糊成一坨色块。
    """
    img, s, W, H = _canvas(w, h, 4)
    cx, cy = W / 2.0, H / 2.0
    R = min(W, H) * 0.46
    accent = rgb(color)
    d = ImageDraw.Draw(img)

    if on:
        halo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        hd = ImageDraw.Draw(halo)
        for i in range(10, 0, -1):
            k = i / 10.0
            rr = R * (0.98 + 0.42 * k)
            hd.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                       fill=rgba(accent, int(52 * (1 - k) ** 2.2)))
        img = Image.alpha_composite(img, halo.filter(ImageFilter.GaussianBlur(s * 1.1)))
        d = ImageDraw.Draw(img)

    # 灯座：外圈金属（上亮下暗的渐变由两段弧模拟）+ 内圈暗槽
    seat_hi = (236, 243, 247) if LIGHT else (86, 110, 126)
    seat_lo = (150, 170, 184) if LIGHT else (32, 46, 58)
    outer = R
    d.ellipse([cx - outer, cy - outer, cx + outer, cy + outer], fill=rgba(seat_lo))
    d.arc([cx - outer, cy - outer, cx + outer, cy + outer],
          start=185, end=355, fill=rgba(seat_hi), width=max(1, int(s * 1.6)))
    groove = R * 0.86
    d.ellipse([cx - groove, cy - groove, cx + groove, cy + groove],
              fill=rgba(mix(seat_lo, (0, 0, 0), 0.18)))

    # 玻璃面：径向渐变（外缘暗 -> 中心亮）
    face_r = R * 0.74
    if on:
        edge_c = mix(accent, (0, 0, 0), 0.30)
        core_c = mix(accent, (255, 255, 255), 0.30)
    else:
        edge_c = (36, 50, 62) if not LIGHT else (188, 203, 214)
        core_c = (74, 94, 108) if not LIGHT else (226, 235, 241)
    steps = 9
    for i in range(steps, 0, -1):
        k = i / float(steps)
        rr = face_r * k
        c = mix(core_c, edge_c, k ** 0.85)
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=rgba(c))

    # 玻璃高光：左上椭圆 + 下缘反光
    hw, hh = face_r * 0.42, face_r * 0.30
    d.ellipse([cx - face_r * 0.42 - hw / 2, cy - face_r * 0.44 - hh / 2,
               cx - face_r * 0.42 + hw / 2, cy - face_r * 0.44 + hh / 2],
              fill=(255, 255, 255, 168 if on else 110))
    d.arc([cx - face_r * 0.60, cy - face_r * 0.60,
           cx + face_r * 0.60, cy + face_r * 0.60],
          start=30, end=150, fill=(255, 255, 255, 60 if on else 40),
          width=max(1, s))
    return _finish(img, W // s, H // s)


def pill_switch(w, h, on, color="#3EC38A"):
    """拨动开关：平面轨道 + 1px 边 + 白色拨柄（带细环与下缘阴影）。"""
    img, s, W, H = _canvas(w, h, 3)
    accent = rgb(color)
    track = (rgba(accent) if on else ((219, 229, 238) if LIGHT else (40, 50, 62)))
    edge = (mix(accent, (0, 0, 0), 0.28) if on
            else ((183, 200, 216) if LIGHT else (74, 90, 106)))
    r = H // 2
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, W - 1, H - 1], r, fill=track,
                        outline=rgba(edge), width=max(1, s))
    pad = max(2, int(H * 0.12))
    kr = r - pad
    cx = (W - r - pad) if on else (r + pad)
    cy = H // 2
    # 拨柄投影
    d.ellipse([cx - kr, cy - kr + max(1, s), cx + kr, cy + kr + max(1, s)],
              fill=(60, 88, 112, 46))
    d.ellipse([cx - kr, cy - kr, cx + kr, cy + kr], fill=(255, 255, 255, 255))
    d.ellipse([cx - kr, cy - kr, cx + kr, cy + kr],
              outline=rgba(mix(accent, (0, 0, 0), 0.20) if on else (170, 188, 204), 235),
              width=max(1, s))
    return _finish(img, W // s, H // s)


def statechip(w, h, index, count, color="#F0A63C"):
    """状态胶囊：一态一枚圆角胶囊，左侧状态灯 + 右侧切换箭头。

    海为的多状态控件把「当前状态文字」居中画在整个控件上，并没有按
    分段排版。所以任何分段/选块底图都会和文字打架。这里改用「当前
    模式」读法：胶囊底色 = 该态颜色的淡淡一层，左边一颗同色状态灯，
    右边一个浅箭头表示可点切换，中间留白给居中文字。
    各态差异 = 底色浓度 + 状态灯颜色，审计可辨。
    """
    img, s, W, H = _canvas(w, h, 3)
    a = rgb(color)
    idx = max(0, int(index))
    n = max(1, int(count))
    # 同一颜色相邻态也要有差别，含色量随序号微增
    k = (0.12 + 0.035 * idx) if LIGHT else (0.18 + 0.05 * idx)
    k = min(k, 0.34)
    base = (255, 255, 255) if LIGHT else (20, 28, 38)
    face = mix(base, a, k)
    edge = mix(base, a, 0.42 + 0.05 * idx)
    r = max(3, H // 2 - 1)

    # 投影：让胶囊从底色上浮起一点
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle(
        [s, s * 2, W - 1 - s, H - 1], r, fill=(26, 42, 60, 46))
    img = Image.alpha_composite(img, sh.filter(ImageFilter.GaussianBlur(s)))
    d = ImageDraw.Draw(img)

    d.rounded_rectangle([0, 0, W - 1, H - 1], r, fill=rgba(face),
                        outline=rgba(edge), width=max(1, s))
    # 顶部受光
    d.line([(r, max(1, s)), (W - r, max(1, s))],
           fill=(255, 255, 255, 70 if LIGHT else 26), width=max(1, s // 2))

    # 左侧状态灯：实心圆 + 高光
    rad = max(3 * s // 2, int(H * 0.14))
    cx, cy = max(rad + 2 * s, int(W * 0.07)), H // 2
    d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=rgba(a))
    d.ellipse([cx - rad, cy - rad - max(1, s // 2),
               cx - rad + max(2, rad), cy - rad + max(2, rad)],
              fill=(255, 255, 255, 120))

    # 右侧切换箭头
    ax = W - max(6 * s, int(W * 0.045))
    ay = H // 2
    arm = max(2 * s, int(H * 0.11))
    d.line([(ax - arm, ay - arm), (ax, ay + arm // 2)], fill=rgba(a, 165),
           width=max(1, s), joint="curve")
    d.line([(ax, ay + arm // 2), (ax + arm, ay - arm)], fill=rgba(a, 165),
           width=max(1, s), joint="curve")
    return _finish(img, W // s, H // s)


def segments(w, h, index, count, color="#F0A63C", track="#182028",
             border="#33404E"):
    """兼容旧调用：分段底图已被状态胶囊取代。"""
    return statechip(w, h, index, count, color)


def wordlamp_bg(w, h, accent="#E9EFF6", index=0, count=1):
    """状态标签：逐态底色浓度递增 + 左侧色条，多态一眼可辨。

    审计要求同一控件的各状态图必须互不相同，因此多态时按 index 改变
    面层含色量与色条强度（0 态最淡=未激活，末态最浓=激活）；单态时
    直接用标准浓度，避免看起来发灰。
    """
    img, s, W, H = _canvas(w, h, 2)
    d = ImageDraw.Draw(img)
    a = rgb(accent)
    base = (247, 249, 252) if LIGHT else (20, 27, 34)
    if count and count > 1:
        t = index / float(count - 1)
        face_k = 0.07 + 0.15 * t
        bar_k = 0.40 + 0.60 * t
    else:
        face_k, bar_k = 0.20, 1.0
    face = mix(base, a, face_k)
    bar = mix(base, a, bar_k)
    edge = mix(base, bar, 0.75)
    r = max(2, int(min(W, H) * 0.16))
    d.rounded_rectangle([0, 0, W - 1, H - 1], r, fill=rgba(face),
                        outline=rgba(edge), width=max(1, s))
    # 左侧状态色条（5px）
    bw = max(4, int(5 * s))
    d.rounded_rectangle([max(1, s), max(1, s), bw, H - 1 - max(1, s)],
                        max(1, bw // 2), fill=rgba(bar))
    # 顶部一条极细同色高光，增加层次
    d.line([(bw + 3 * s, 2 * s), (W - 4 * s, 2 * s)],
           fill=rgba(mix(face, (255, 255, 255), 0.75)), width=max(1, s))
    return _finish(img, W // s, H // s)
