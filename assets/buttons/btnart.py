# -*- coding: utf-8 -*-
"""按钮图形渲染（SVG -> PNG，Chrome headless）

只出图，不碰剪贴板。被 scripts/btn.py 与 scripts/web.py 调用。

硬约束（见 SKILL.md 第 5 节）：
  * 必须 Chrome headless 渲染，Pillow 画圆角不抗锯齿
  * 渐变只能纵向（斜向渐变会让 PNG 压不动，9KB -> 41KB）
  * 不许调色板量化（深色渐变会出横向阶梯）
  * 透明区 RGB 取邻近色（描边色），否则缩放插入渗黑边
  * 开放路径必须显式 fill="none"
  * 单张 3~5KB 为宜，5 个控件整体 ≤ 95KB

视觉规范见 references/06-按钮视觉规范.md。三种观感：
  machined（默认）  机加工按键：深色渐变 + 内倒角高光 + 底部落影
  glass             玻璃按键：亮顶高光带（老观感的精修版）
  flat              纯平按键：单色 + 1px 边，密集按钮条用
"""
import functools
import math
import os
import subprocess
import tempfile

from PIL import Image, ImageFont

CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]

# 基色：每个都是「白字压得住」的深色。改这里就换了整套按钮的色系。
PALETTE = {
    "green": "#1A7D46",
    "red": "#B3322B",
    "blue": "#1D5E9A",
    "amber": "#A0680E",
    "gray": "#4E5A66",
    "purple": "#5A3D8C",
}

LOOKS = ("machined", "glass", "flat")
DEFAULT_LOOK = "machined"
INK = "#FFFFFF"

# 关键字 -> (主题, 图标)；先命中先用
RULES = [
    (("启动", "开始", "运行", "正转", "合闸", "开机"), "green", "play"),
    (("停止", "停止运行", "急停", "停机", "断电", "关"), "red", "square"),
    (("复位", "重置", "清除", "返回", "初始化"), "blue", "refresh"),
    (("暂停", "保持", "等待"), "amber", "pause"),
]

_FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyhbd.ttc",      # 微软雅黑 Bold
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
]


# ---------------------------------------------------------------- 颜色

def _rgb(color):
    c = color.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(v)))) for v in rgb)


def _mix(a, b, f):
    """a 向 b 混 f（0=全 a，1=全 b）"""
    ra, rb = _rgb(a), _rgb(b)
    return _hex([ra[i] + (rb[i] - ra[i]) * f for i in range(3)])


def _darken(color, f):
    return _mix(color, "#000000", f)


def _lighten(color, f):
    return _mix(color, "#FFFFFF", f)


def _shade(color, f):
    """兼容老接口：按比例压暗"""
    r, g, b = _rgb(color)
    return _hex((r * f, g * f, b * f))


def _lin(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def _lum(color):
    r, g, b = _rgb(color)
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast(fg, bg):
    a, b = _lum(fg), _lum(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def _readable(base, ink=INK, target=4.6):
    """把基色压到「ink 文字对比度 >= target」为止；深色面板上的字必须立得住。"""
    for _ in range(25):
        if contrast(base, ink) >= target:
            return base
        base = _darken(base, 0.05)
    return base


# 派生：老版本 THEMES 的 (top, bottom, edge) 三元组，保留给外部脚本读
THEMES = {}
for _n, _b in sorted(PALETTE.items()):
    _b = _readable(_b)
    PALETTE[_n] = _b
    THEMES[_n] = (_lighten(_b, 0.34), _darken(_b, 0.28), _lighten(_b, 0.52))


# ---------------------------------------------------------------- 选型

def pick(text, theme=None, icon="auto"):
    """按文字猜主题和图标；显式给了就用给的"""
    t, ic = "blue", None
    for keys, th, i in RULES:
        if any(k in text for k in keys):
            t, ic = th, i
            break
    if theme:
        t = theme if theme in PALETTE else "blue"
    if icon != "auto":
        ic = icon or None
    return t, ic


# ---------------------------------------------------------------- 字体度量

@functools.lru_cache(maxsize=None)
def _font(size):
    for p in _FONT_CANDIDATES:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, int(round(size)))
            except OSError:
                pass
    return ImageFont.load_default()


@functools.lru_cache(maxsize=4096)
def measure(text, fs):
    """文字实际推进宽度（px）。浏览器 bold 略宽于雅黑 Bold，留 2% 余量。"""
    try:
        w = _font(fs).getlength(text)
    except Exception:                                   # noqa: BLE001
        w = len(text) * fs
    return w * 1.02


def _tracking(n):
    """字距：两个字可松开，字数多了收紧，避免整行拉散。"""
    if n <= 2:
        return 1.6
    if n == 3:
        return 1.0
    return 0.4


def _fit(text, w, h, icon_box, gap, pad):
    """字号自适应：先按字数给基准，再压到不溢出，最后不超过按钮高度。"""
    n = max(1, len(text))
    fs = {1: 24, 2: 23, 3: 20, 4: 18}.get(n, 16)
    fs = min(fs, h * 0.48)
    ls = _tracking(n)
    avail = w - 2 * pad - (icon_box + gap if icon_box else 0)
    while fs > 9.5:
        if measure(text, fs) + ls * (n - 1) <= avail:
            break
        fs -= 0.5
    return fs, ls


# ---------------------------------------------------------------- 图标

def icon_svg(kind, cx, cy, box, color):
    """统一 20 格画布，视觉重量对齐；坐标全部算成字面量，避免浮点抖动。"""
    if not kind:
        return ""
    b = box
    if kind == "play":
        # 三角形右移 0.06b 做光学居中（视觉重心偏左）
        x0, x1 = cx - 0.40 * b, cx + 0.46 * b
        y0, y1 = cy - 0.47 * b, cy + 0.47 * b
        return (f'<path d="M{x0:.2f} {y0:.2f} L{x1:.2f} {cy:.2f} L{x0:.2f} {y1:.2f} Z" '
                f'fill="{color}" stroke="{color}" stroke-width="{0.10 * b:.2f}" '
                f'stroke-linejoin="round"/>')
    if kind == "square":
        s = 0.44 * b
        return (f'<rect x="{cx - s:.2f}" y="{cy - s:.2f}" width="{2 * s:.2f}" '
                f'height="{2 * s:.2f}" rx="{0.17 * b:.2f}" fill="{color}"/>')
    if kind == "pause":
        bw, gap2, bh = 0.26 * b, 0.14 * b, 0.46 * b
        lx = cx - gap2 / 2 - bw
        rx2 = cx + gap2 / 2
        return (f'<rect x="{lx:.2f}" y="{cy - bh:.2f}" width="{bw:.2f}" height="{2 * bh:.2f}" '
                f'rx="{0.09 * b:.2f}" fill="{color}"/>'
                f'<rect x="{rx2:.2f}" y="{cy - bh:.2f}" width="{bw:.2f}" height="{2 * bh:.2f}" '
                f'rx="{0.09 * b:.2f}" fill="{color}"/>')
    if kind == "refresh":
        r = 0.35 * b
        sw = 0.16 * b
        # 缺口留在右上（-90° 起，顺时针 270° 到 180°），箭头在正上方指向右
        a0, a1 = math.radians(-90), math.radians(180)
        x0, y0 = cx + r * math.cos(a0), cy + r * math.sin(a0)
        x1, y1 = cx + r * math.cos(a1), cy + r * math.sin(a1)
        # 切线方向（顺时针），箭头沿切线指出去
        tx, ty = -math.sin(a0), math.cos(a0)
        nx, ny = -ty, tx
        hw, hl = 0.21 * b, 0.33 * b
        p1 = (x0 + tx * hl, y0 + ty * hl)
        p2 = (x0 + nx * hw, y0 + ny * hw)
        p3 = (x0 - nx * hw, y0 - ny * hw)
        return (f'<path d="M{x0:.2f} {y0:.2f} A{r:.2f} {r:.2f} 0 1 1 {x1:.2f} {y1:.2f}" '
                f'fill="none" stroke="{color}" stroke-width="{sw:.2f}" '
                f'stroke-linecap="round"/>'
                f'<path d="M{p1[0]:.2f} {p1[1]:.2f} L{p2[0]:.2f} {p2[1]:.2f} '
                f'L{p3[0]:.2f} {p3[1]:.2f} Z" fill="{color}"/>')
    return ""


ICON_W = {"play": 20, "square": 20, "refresh": 20, "pause": 20, None: 0}


# ---------------------------------------------------------------- 具体画法

def _radius(h):
    return max(4.0, min(9.0, h * 0.135))


def _content(text, icon, w, h, icon_box, gap, pad):
    """算出字号、图标中心、文字起点——三种观感共用。"""
    fs, ls = _fit(text, w, h, icon_box, gap, pad)
    tw = measure(text, fs) + ls * (max(1, len(text)) - 1)
    iw = icon_box if icon else 0
    total = iw + (gap if icon else 0) + tw
    left = (w - total) / 2.0
    i_cx = left + iw / 2.0
    t_x = left + iw + (gap if icon else 0)
    return fs, ls, tw, i_cx, t_x


def _text_block(text, fs, ls, x, cy, fill, shadow=None):
    out = ""
    if shadow:
        out += (f'<text x="{x:.2f}" y="{cy + fs * 0.35 + 1.0:.2f}" font-size="{fs:g}" '
                f'font-weight="700" letter-spacing="{ls:g}" fill="{shadow}" '
                f'stroke="{shadow}" stroke-width="0.6" text-anchor="start" '
                f'paint-order="stroke">{text}</text>')
    out += (f'<text x="{x:.2f}" y="{cy + fs * 0.35:.2f}" font-size="{fs:g}" '
            f'font-weight="700" letter-spacing="{ls:g}" fill="{fill}" '
            f'text-anchor="start">{text}</text>')
    return out


def _svg_machined(text, base, icon, w, h, pressed):
    r = _radius(h)
    bx, by = 1.0, 1.0
    bw, bh = w - 2.0, h - 2.0          # 1px 边距：可见面积与老版一致，不缩短按钮
    cy = by + bh / 2.0

    if pressed:
        # 内凹：整体压深 + 顶部一条内阴影带，是「按下去」最直观的线索
        stops = [(0.0, _darken(base, 0.36)), (0.38, _darken(base, 0.24)),
                 (0.78, _darken(base, 0.15)), (1.0, _darken(base, 0.08))]
        rim = [(0.0, "#000000", 0.46), (0.40, "#000000", 0.16),
               (0.78, "#FFFFFF", 0.04), (1.0, "#FFFFFF", 0.10)]
        border = _darken(base, 0.60)
        shadow = (f'<rect x="{bx + 1:.1f}" y="{by + 1:.1f}" width="{bw - 2:.1f}" height="{min(7, bh * 0.22):.2f}" '
                  f'rx="{r:g}" fill="url(#ts)"/>')
        defs_extra = ('<linearGradient id="ts" x1="0" y1="0" x2="0" y2="1">'
                      '<stop offset="0" stop-color="#000000" stop-opacity="0.45"/>'
                      '<stop offset="1" stop-color="#000000" stop-opacity="0"/></linearGradient>')
    else:
        stops = [(0.0, _lighten(base, 0.13)), (0.30, _lighten(base, 0.03)),
                 (0.62, _darken(base, 0.07)), (1.0, _darken(base, 0.26))]
        rim = [(0.0, "#FFFFFF", 0.44), (0.42, "#FFFFFF", 0.12),
               (0.60, "#000000", 0.02), (1.0, "#000000", 0.30)]
        border = _darken(base, 0.45)
        shadow = ''
        defs_extra = ""

    g_stops = "".join(f'<stop offset="{o:g}" stop-color="{c}"/>' for o, c in stops)
    r_stops = "".join(f'<stop offset="{o:g}" stop-color="{c}" stop-opacity="{a:g}"/>'
                      for o, c, a in rim)

    icon_box = max(12, min(22, round(h * 0.40)))
    gap = max(6, round(h * 0.17))
    fs, ls, tw, i_cx, t_x = _content(text, icon, w, h, icon_box, gap, 12)
    dy = 1.0 if pressed else 0.0

    head = f'''<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="f" x1="0" y1="0" x2="0" y2="1">{g_stops}</linearGradient>
    <linearGradient id="r" x1="0" y1="0" x2="0" y2="1">{r_stops}</linearGradient>{defs_extra}
  </defs>
{shadow}
  <rect x="{bx:g}" y="{by:g}" width="{bw:g}" height="{bh:.2f}" rx="{r:g}"
        fill="url(#f)" stroke="{border}" stroke-width="1"/>
  <rect x="{bx + 1.1:.2f}" y="{by + 1.1:.2f}" width="{bw - 2.2:.2f}" height="{bh - 2.2:.2f}"
        rx="{max(3, r - 1.2):g}" fill="none" stroke="url(#r)" stroke-width="1.5"/>
'''
    body = ""
    if icon:
        body += icon_svg(icon, i_cx, cy + dy, icon_box, INK)
    body += _text_block(text, fs, ls, t_x, cy + dy, INK)
    return head + body + "</svg>"


def _svg_glass(text, base, icon, w, h, pressed):
    """老观感的精修：亮顶渐变 + 高光带，但文字对比度够、边框更细。"""
    r = _radius(h)
    bx, by = 1.0, 1.0
    bw, bh = w - 2.0, h - 2.0
    cy = by + bh / 2.0

    top = _lighten(base, 0.42) if not pressed else _darken(base, 0.34)
    bot = _darken(base, 0.42) if not pressed else _darken(base, 0.10)
    border = _lighten(base, 0.55) if not pressed else _darken(base, 0.40)
    if pressed:
        gloss = [(0.0, "#000000", 0.26), (0.55, "#000000", 0.05), (1.0, "#FFFFFF", 0.08)]
    else:
        gloss = [(0.0, "#FFFFFF", 0.24), (0.46, "#FFFFFF", 0.03), (1.0, "#000000", 0.10)]

    g_stops = (f'<stop offset="0" stop-color="{top}"/><stop offset="0.5" stop-color="{base}"/>'
               f'<stop offset="1" stop-color="{bot}"/>')
    s_stops = "".join(f'<stop offset="{o:g}" stop-color="{c}" stop-opacity="{a:g}"/>'
                      for o, c, a in gloss)

    icon_box = max(12, min(22, round(h * 0.40)))
    gap = max(6, round(h * 0.17))
    fs, ls, tw, i_cx, t_x = _content(text, icon, w, h, icon_box, gap, 12)
    dy = 1.0 if pressed else 0.0

    head = f'''<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="f" x1="0" y1="0" x2="0" y2="1">{g_stops}</linearGradient>
    <linearGradient id="s" x1="0" y1="0" x2="0" y2="1">{s_stops}</linearGradient>
  </defs>
  <rect x="{bx:g}" y="{by:g}" width="{bw:g}" height="{bh:.2f}" rx="{r:g}"
        fill="url(#f)" stroke="{border}" stroke-width="1.4"/>
  <rect x="{bx + 1.2:.2f}" y="{by + 1.2:.2f}" width="{bw - 2.4:.2f}" height="{bh - 2.4:.2f}"
        rx="{max(3, r - 1):g}" fill="url(#s)"/>
'''
    body = ""
    if icon:
        body += (f'<g opacity="0.32">{icon_svg(icon, i_cx + 0.7, cy + 1.3 + dy, icon_box, "#0b1a12")}</g>')
        body += icon_svg(icon, i_cx, cy + dy, icon_box, INK)
    body += _text_block(text, fs, ls, t_x, cy + dy, INK, shadow="#0b1a12")
    return head + body + "</svg>"


def _svg_flat(text, base, icon, w, h, pressed):
    r = _radius(h)
    bx, by = 1.0, 1.0
    bw, bh = w - 2.0, h - 2.0
    cy = by + bh / 2.0
    fill = _darken(base, 0.22) if pressed else base
    border = _darken(base, 0.58) if pressed else _darken(base, 0.34)
    dy = 1.0 if pressed else 0.0

    icon_box = max(12, min(22, round(h * 0.40)))
    gap = max(6, round(h * 0.17))
    fs, ls, tw, i_cx, t_x = _content(text, icon, w, h, icon_box, gap, 12)

    head = f'''<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg">
  <rect x="{bx:g}" y="{by:g}" width="{bw:g}" height="{bh:.2f}" rx="{r:g}"
        fill="{fill}" stroke="{border}" stroke-width="1"/>
'''
    if pressed:
        # 纯平也要能看出按下去：顶部一条 2px 内阴影，不用渐变也不破坏「平」
        head += (f'<rect x="{bx + 1:.1f}" y="{by + 1:.1f}" width="{bw - 2:.1f}" '
                 f'height="2.4" rx="{max(3, r - 1):g}" fill="#000000" opacity="0.32"/>')
    body = ""
    if icon:
        body += icon_svg(icon, i_cx, cy + dy, icon_box, INK)
    body += _text_block(text, fs, ls, t_x, cy + dy, INK)
    return head + body + "</svg>"


def svg(text, theme="blue", icon=None, w=190, h=52, pressed=False, look=DEFAULT_LOOK):
    base = _readable(PALETTE.get(theme, PALETTE["blue"]))
    if look == "glass":
        return _svg_glass(text, base, icon, w, h, pressed)
    if look == "flat":
        return _svg_flat(text, base, icon, w, h, pressed)
    return _svg_machined(text, base, icon, w, h, pressed)


# ---------------------------------------------------------------- 渲染

def _chrome():
    for p in CHROME_CANDIDATES:
        if os.path.exists(p):
            return p
    raise RuntimeError("找不到 Chrome / Edge，无法渲染（Pillow 画圆角不抗锯齿，不能替代）")


def _bleed_color(theme, look):
    base = _readable(PALETTE.get(theme, PALETTE["blue"]))
    if look == "glass":
        return _lighten(base, 0.55)
    if look == "flat":
        return _darken(base, 0.34)
    return _darken(base, 0.45)


def render(text, theme="blue", icon=None, w=190, h=52, scale=1, pressed=False,
           look=DEFAULT_LOOK):
    """返回 PNG 字节。签名向后兼容：老调用不传 look 就用默认观感。"""
    html = ('<!DOCTYPE html><html><head><meta charset="utf-8">'
            '<style>html,body{margin:0;padding:0;background:transparent;'
            'font-family:"Microsoft YaHei","Segoe UI",sans-serif;'
            '-webkit-font-smoothing:antialiased}</style></head><body>'
            + svg(text, theme, icon, w, h, pressed, look) + "</body></html>")
    tmp = tempfile.mkdtemp(prefix="hmibtn_")
    hp = os.path.join(tmp, "a.html")
    pp = os.path.join(tmp, "a.png")
    with open(hp, "w", encoding="utf-8") as f:
        f.write(html)
    subprocess.run([_chrome(), "--headless=new", "--disable-gpu", "--hide-scrollbars",
                    "--default-background-color=00000000",
                    f"--force-device-scale-factor={scale}",
                    f"--window-size={w},{h}",
                    f"--screenshot={pp}",
                    "file:///" + hp.replace("\\", "/")],
                   check=True, capture_output=True)
    im = Image.open(pp).convert("RGBA")
    r, g, b = _rgb(_bleed_color(theme, look))
    px = im.load()
    for y in range(im.height):
        for x in range(im.width):
            if px[x, y][3] == 0:
                px[x, y] = (r, g, b, 0)      # 透明区取邻近的描边色，防渗黑边
    out = os.path.join(tmp, "b.png")
    im.save(out, optimize=True)
    with open(out, "rb") as f:
        return f.read()


if __name__ == "__main__":
    import sys
    look = DEFAULT_LOOK
    args = []
    for a in sys.argv[1:]:
        if a.startswith("--look="):
            look = a.split("=", 1)[1]
        else:
            args.append(a)
    for t in args or ["启动", "停止", "复位"]:
        th, ic = pick(t)
        png = render(t, th, ic, look=look)
        print(t, th, ic, len(png), "B")
