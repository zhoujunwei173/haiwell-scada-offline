# -*- coding: utf-8 -*-
"""Reusable 3D Digital-Twin HMI Renderer for haiwell-scada-offline.

Provides resolution-adaptive (1024x600 / 1280x800 / 1920x1080) helpers:
  1. cutout_studio_image()     - Studio floor & cast-shadow flood-fill alpha cutout
                                 with white-tank guard and soft grounding contact shadow.
  2. render_tech_shell()       - Pure zero-text Light-Tech or Deep-Dark-Tech HMI shell
                                 (no white zone boxes, continuous engineering grid floor).
  3. render_3d_pipe_part()     - 2x anti-aliased glossy 3D orthogonal pipe segment PNG
                                 with specular ridge, flanges, drop shadow, and valves.
  4. build_pipes_and_flows()   - Generates independent pipe PNG parts AND 0px-error
                                 60fps flow_paths.json from one single routing table.
  5. load_library_part()       - Loads archived 3D master cutouts from
                                 assets/design/style-3d-twin/parts-library/ and fits to rect.
  6. build_valve_wordlamp()    - Reuses archived 256x256 3-state 3D flanged electric valve
                                 masters (assets/design/style-3d-twin/valves/) to emit
                                 centerline-aligned native WordLamp (ShowType="bit_cmb", StCt=3).
"""
from __future__ import annotations

from collections import deque
import json
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

SKILL_ROOT = Path(__file__).resolve().parent.parent
PARTS_LIBRARY_DIR = SKILL_ROOT / "assets" / "design" / "style-3d-twin" / "parts-library"
VALVES_LIBRARY_DIR = SKILL_ROOT / "assets" / "design" / "style-3d-twin" / "valves"
VALVE_BORE_RATIO = 176.0 / 256.0  # 0.6875: pipe centerline y (valve_h) or x (valve_v)
_VALVE_IMG_CACHE: dict[tuple[str, int], Image.Image] = {}

# Standard media pipe color presets: (base_rgb, flow_color, flow_glow)
PIPE_MEDIA_PRESETS = {
    "dosing":   ((44, 178, 96),  "#34D399", "#059669"),
    "sewage":   ((124, 77, 212), "#C084FC", "#7E22CE"),
    "water":    ((36, 156, 218), "#38E0FF", "#0284C7"),
    "sludge":   ((156, 76, 152), "#E879F9", "#A21CAF"),
    "air":      ((232, 178, 44), "#FFE866", "#D97706"),
    "gas":      ((235, 134, 48), "#FFC252", "#EA580C"),
    "chemical": ((22, 163, 74),  "#4ADE80", "#15803D"),
}

# Rich metallic tones calibrated for Haiwell HWChannel1-style seamless pipes (#Color -> #FFFFFF -> #Color)
SEAMLESS_MEDIA_PRESETS = {
    "dosing":   (30, 142, 82),
    "sewage":   (109, 63, 214),
    "water":    (27, 126, 194),
    "sludge":   (147, 51, 143),
    "air":      (198, 125, 20),
    "gas":      (204, 106, 28),
    "chemical": (22, 138, 72),
    "steel":    (102, 102, 102),
}

# Crisp industrial P&ID colors for flat plain pipes
PLAIN_MEDIA_PRESETS = {
    "dosing":   (22, 163, 74),
    "sewage":   (124, 58, 237),
    "water":    (2, 132, 199),
    "sludge":   (162, 28, 175),
    "air":      (217, 119, 6),
    "gas":      (234, 88, 12),
    "chemical": (21, 128, 61),
}

PIPE_STYLES = ("seamless", "plain", "3d_flanged")


def _color_dist(c1: tuple[int, int, int], c2: tuple[int, int, int]) -> float:
    return math.sqrt((c1[0] - c2[0]) ** 2 + (c1[1] - c2[1]) ** 2 + (c1[2] - c2[2]) ** 2)


def cutout_studio_image(
    src_path: str | Path,
    target_w: int | None = None,
    target_h: int | None = None,
    bg_tol: float = 24.0,
    shadow_tol: float = 95.0,
    pad_frac: float = 0.02,
    preserve_white_tank: bool = False,
    add_shadow: bool = True,
) -> Image.Image:
    """Remove uniform light-gray studio background & cast shadow blobs into a clean RGBA PNG."""
    img = Image.open(src_path).convert("RGB")
    max_dim = 760
    if max(img.size) > max_dim:
        scale = max_dim / max(img.size)
        img = img.resize((int(img.width * scale), int(img.height * scale)), Image.LANCZOS)

    w, h = img.size
    px = img.load()

    corners = []
    for cx in (2, 8, w - 9, w - 3):
        for cy in (2, 8, h - 9, h - 3):
            corners.append(px[cx, cy])
    bg = (
        sum(c[0] for c in corners) // len(corners),
        sum(c[1] for c in corners) // len(corners),
        sum(c[2] for c in corners) // len(corners),
    )

    visited = bytearray(w * h)
    is_bg = bytearray(w * h)
    q: deque[tuple[int, int]] = deque()

    def seed(x: int, y: int) -> None:
        idx = y * w + x
        if not visited[idx]:
            visited[idx] = 1
            q.append((x, y))

    for x in range(w):
        seed(x, 0)
        seed(x, h - 1)
    for y in range(h):
        seed(0, y)
        seed(w - 1, y)

    while q:
        x, y = q.popleft()
        idx = y * w + x
        r, g, b = px[x, y]
        dist = _color_dist((r, g, b), bg)
        sat = max(r, g, b) - min(r, g, b)
        in_tank_core = preserve_white_tank and (0.25 * w <= x <= 0.54 * w) and (0.28 * h <= y <= 0.72 * h)
        if in_tank_core:
            is_floor = (dist <= 12.0) and (b >= r + 3)
        else:
            is_floor = (
                (dist <= bg_tol)
                or (dist <= shadow_tol and sat <= 34 and min(r, g, b) >= 145 and b >= r + 3)
                or (dist <= 52.0 and sat <= 18 and min(r, g, b) >= 180 and b >= r - 1)
            )
        if is_floor:
            is_bg[idx] = 1
            if x > 0 and not visited[idx - 1]:
                visited[idx - 1] = 1
                q.append((x - 1, y))
            if x + 1 < w and not visited[idx + 1]:
                visited[idx + 1] = 1
                q.append((x + 1, y))
            if y > 0 and not visited[idx - w]:
                visited[idx - w] = 1
                q.append((x, y - 1))
            if y + 1 < h and not visited[idx + w]:
                visited[idx + w] = 1
                q.append((x, y + 1))

    alpha = Image.new("L", (w, h), 255)
    apx = alpha.load()
    for y in range(h):
        row = y * w
        for x in range(w):
            if is_bg[row + x]:
                apx[x, y] = 0

    alpha = alpha.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.6))
    rgba = img.convert("RGBA")
    rgba.putalpha(alpha)

    bbox = alpha.point(lambda v: 255 if v > 20 else 0).getbbox()
    if bbox:
        rgba = rgba.crop(bbox)

    if target_w is None or target_h is None:
        return rgba

    return fit_part_to_box(rgba, target_w, target_h, pad_frac=pad_frac, add_shadow=add_shadow)


def fit_part_to_box(
    rgba: Image.Image,
    target_w: int,
    target_h: int,
    pad_frac: float = 0.02,
    add_shadow: bool = True,
) -> Image.Image:
    """Fit a transparent RGBA 3D master cutout into exact (target_w, target_h) with soft contact shadow."""
    rgba = rgba.convert("RGBA")
    canvas = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    pad_x = max(2, int(target_w * pad_frac))
    pad_y = max(2, int(target_h * pad_frac))
    avail_w = max(1, target_w - 2 * pad_x)
    avail_h = max(1, target_h - 2 * pad_y - (4 if add_shadow else 0))

    scale = min(avail_w / max(1, rgba.width), avail_h / max(1, rgba.height))
    nw = max(1, int(round(rgba.width * scale)))
    nh = max(1, int(round(rgba.height * scale)))
    resized = rgba.resize((nw, nh), Image.LANCZOS)

    ox = (target_w - nw) // 2
    oy = (target_h - nh) // 2

    if add_shadow:
        sh_alpha = resized.getchannel("A").point(lambda v: int(v * 0.22))
        shadow = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
        sh_layer = Image.new("RGBA", (nw, nh), (24, 42, 66, 255))
        sh_layer.putalpha(sh_alpha)
        shadow.alpha_composite(sh_layer, (max(0, ox - 2), min(target_h - nh, oy + 4)))
        shadow = shadow.filter(ImageFilter.GaussianBlur(3.0))
        canvas.alpha_composite(shadow)

    canvas.alpha_composite(resized, (ox, oy))
    return canvas


def list_library_parts() -> dict:
    """Return metadata dict of all archived 3D master cutouts in parts-library/."""
    index = json.loads((PARTS_LIBRARY_DIR / "parts-index.json").read_text(encoding="utf-8"))
    return index.get("parts", {})


def load_library_part(
    part_key: str,
    target_w: int,
    target_h: int,
    pad_frac: float = 0.02,
    add_shadow: bool | None = None,
) -> Image.Image:
    """Load an archived 3D master part by key from parts-library/ and fit to exact rect size.

    Automatically avoids double-shadowing scene-extracted cutouts that already carry
    the 10px exponential contact shadow (`has_contact_shadow: true`).
    """
    index = json.loads((PARTS_LIBRARY_DIR / "parts-index.json").read_text(encoding="utf-8"))
    entry = index["parts"].get(part_key)
    if not entry:
        raise KeyError(f"Unknown 3D parts-library key: {part_key}. Available: {sorted(index['parts'])}")
    master = Image.open(PARTS_LIBRARY_DIR / entry["file"]).convert("RGBA")
    use_shadow = (not bool(entry.get("has_contact_shadow"))) if add_shadow is None else bool(add_shadow)
    return fit_part_to_box(master, target_w, target_h, pad_frac=pad_frac, add_shadow=use_shadow)


def remove_concrete_floor_protected(
    src_rgb: Image.Image,
    floor_rgb: tuple[int, int, int] = (224, 229, 235),
    shields: list[tuple] | None = None,
    origin: tuple[int, int] = (0, 0),
) -> Image.Image:
    """Protected-Mask + outer flood-fill concrete floor removal with 10px exponential contact shadow.

    Learned from wwtp-a15g-3d-pro/tools/extract_parts.py:
      1. Geometric protection shields ('rect'/'ellipse') guard bright stainless-steel towers
         and white biogas spheres against flood-fill bleed;
      2. Flood-fills concrete floor & cool blue-gray long cast shadows cleanly;
      3. Converts the nearest 10px around entity feet into soft RGBA(24,34,48,a) contact shadow
         so dragged parts retain realistic 3D grounding with zero dirty gray blocks.
    """
    src_rgb = src_rgb.convert("RGB")
    w, h = src_rgb.size
    px = src_rgb.load()
    ox, oy = origin
    fr, fg, fb = floor_rgb
    flum = 0.299 * fr + 0.587 * fg + 0.114 * fb

    mask_im = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask_im)
    for kind, coords in (shields or []):
        x0, y0, x1, y1 = coords
        box = [x0 - ox, y0 - oy, x1 - ox, y1 - oy]
        if kind == "rect":
            md.rectangle(box, fill=255)
        elif kind == "ellipse":
            md.ellipse(box, fill=255)
    mpx = mask_im.load()
    prot = [[mpx[x, y] > 0 for x in range(w)] for y in range(h)]

    lum_map = [[0.299 * px[x, y][0] + 0.587 * px[x, y][1] + 0.114 * px[x, y][2] for x in range(w)] for y in range(h)]

    def is_floor_or_shadow(x: int, y: int) -> bool:
        if prot[y][x]:
            return False
        r, g, b = px[x, y]
        lum = lum_map[y][x]
        sat = max(r, g, b) - min(r, g, b)
        if abs(r - fr) + abs(g - fg) + abs(b - fb) <= 24 and sat <= 20:
            return True
        if (b >= r - 2) and (b >= g - 2) and sat <= 66 and (65 <= lum <= flum - 3):
            if not (b - r > 44 and lum < 135):
                return True
        return False

    ext = [[False] * w for _ in range(h)]
    q: deque[tuple[int, int]] = deque()
    for x in range(w):
        for y in (0, h - 1):
            if is_floor_or_shadow(x, y):
                ext[y][x] = True
                q.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            if not ext[y][x] and is_floor_or_shadow(x, y):
                ext[y][x] = True
                q.append((x, y))
    for sy in (int(h * 0.04), int(h * 0.49), int(h * 0.95)):
        for sx in range(8, max(9, w - 8), 12):
            if 0 <= sy < h and not ext[sy][sx] and is_floor_or_shadow(sx, sy):
                ext[sy][sx] = True
                q.append((sx, sy))
    for sy in range(16, max(17, h - 16), 18):
        for sx in range(16, max(17, w - 16), 18):
            if not ext[sy][sx] and not prot[sy][sx]:
                r, g, b = px[sx, sy]
                if abs(r - fr) + abs(g - fg) + abs(b - fb) <= 14:
                    ext[sy][sx] = True
                    q.append((sx, sy))

    while q:
        cx, cy = q.popleft()
        for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
            if 0 <= nx < w and 0 <= ny < h and not ext[ny][nx] and is_floor_or_shadow(nx, ny):
                ext[ny][nx] = True
                q.append((nx, ny))

    dist_fg = [[99] * w for _ in range(h)]
    dq: deque[tuple[int, int]] = deque()
    for y in range(h):
        for x in range(w):
            if not ext[y][x]:
                dist_fg[y][x] = 0
                dq.append((x, y))
    while dq:
        cx, cy = dq.popleft()
        nd = dist_fg[cy][cx] + 1
        if nd > 11:
            continue
        for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
            if 0 <= nx < w and 0 <= ny < h and dist_fg[ny][nx] > nd:
                dist_fg[ny][nx] = nd
                dq.append((nx, ny))

    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    opx = out.load()
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if not ext[y][x]:
                opx[x, y] = (r, g, b, 255)
            else:
                d_fg = dist_fg[y][x]
                darkness = flum - lum_map[y][x]
                if d_fg <= 10 and darkness > 12:
                    falloff = max(0.0, 1.0 - (d_fg / 11.0)) ** 1.4
                    sh_a = int(min(125, max(0, (darkness - 10) * 1.7 * falloff)))
                    if sh_a >= 8:
                        opx[x, y] = (24, 34, 48, sh_a)
    return out


def _draw_vertical_gradient(img: Image.Image, box: tuple[int, int, int, int], c_top: tuple[int, int, int], c_bot: tuple[int, int, int]) -> None:
    x0, y0, x1, y1 = box
    draw = ImageDraw.Draw(img)
    span = max(1, y1 - y0 - 1)
    for y in range(y0, y1):
        t = (y - y0) / span
        c = tuple(int(c_top[i] + (c_bot[i] - c_top[i]) * t) for i in range(3)) + (255,)
        draw.line([(x0, y), (x1 - 1, y)], fill=c)


def render_tech_shell(
    width: int = 1280,
    height: int = 800,
    theme: str = "light",
    is_overview: bool = True,
    kpi_count: int = 6,
) -> Image.Image:
    """Render a pure zero-text, zero-white-box Light-Tech or Deep-Dark-Tech HMI shell.

    Proportionally adapts to A7 (1024x600), A10 (1280x800), and A15 (1920x1080).
    """
    sx, sy = width / 1280.0, height / 800.0
    rx = lambda v: int(round(v * sx))
    ry = lambda v: int(round(v * sy))

    light = (theme != "dark")
    img = Image.new("RGBA", (width, height), (235, 242, 249, 255) if light else (10, 20, 40, 255))
    if light:
        _draw_vertical_gradient(img, (0, 0, width, height), (237, 244, 251), (226, 236, 246))
    else:
        _draw_vertical_gradient(img, (0, 0, width, height), (8, 18, 38), (15, 34, 68))
    d = ImageDraw.Draw(img)

    nav_w, hdr_h = rx(124), ry(56)
    # 1. Left navigation rail
    if light:
        _draw_vertical_gradient(img, (0, hdr_h, nav_w, height), (26, 56, 94), (18, 41, 72))
    else:
        _draw_vertical_gradient(img, (0, hdr_h, nav_w, height), (10, 26, 54), (7, 18, 38))
    d.line([(nav_w, hdr_h), (nav_w, height)], fill=(56, 189, 248, 130), width=1)

    # 2. Top header bar
    if light:
        _draw_vertical_gradient(img, (0, 0, width, hdr_h), (247, 251, 255), (229, 239, 249))
        d.line([(0, hdr_h - 1), (width, hdr_h - 1)], fill=(182, 206, 230, 255), width=2)
        _draw_vertical_gradient(img, (0, 0, nav_w, hdr_h - 1), (22, 49, 84), (17, 39, 68))
    else:
        _draw_vertical_gradient(img, (0, 0, width, hdr_h), (12, 30, 62), (8, 20, 44))
        d.line([(0, hdr_h - 1), (width, hdr_h - 1)], fill=(47, 167, 245, 190), width=2)

    # Brand badge diamond (no text)
    d.rounded_rectangle([rx(42), ry(12), rx(74), ry(44)], radius=max(4, rx(7)), outline=(100, 198, 255, 220), width=2)
    d.polygon([(rx(58), ry(19)), (rx(66), ry(28)), (rx(58), ry(37)), (rx(50), ry(28))],
              outline=(125, 220, 255, 255), fill=(33, 107, 177, 180))

    # Central trapezoid title cradle
    trap = [(rx(310), 0), (rx(970), 0), (rx(938), ry(52)), (rx(342), ry(52))]
    d.polygon(trap, fill=(24, 66, 122, 255) if light else (16, 48, 96, 255), outline=(56, 165, 240, 255))
    d.line([(rx(342), ry(52)), (rx(938), ry(52))], fill=(56, 189, 248, 255), width=2)
    for i in range(6):
        lx = rx(224 + i * 15)
        d.polygon([(lx, ry(46)), (lx + rx(8), ry(46)), (lx + rx(15), ry(36)), (lx + rx(7), ry(36))],
                  fill=(45, 134, 212, 160 + i * 14))
        rx_ = rx(966 + i * 15)
        d.polygon([(rx_, ry(46)), (rx_ + rx(8), ry(46)), (rx_ + rx(1), ry(36)), (rx_ - rx(7), ry(36))],
                  fill=(45, 134, 212, 240 - i * 14))

    # Top-right clock capsule
    clk_fill = (255, 255, 255, 235) if light else (14, 36, 72, 235)
    clk_rim = (182, 206, 230, 255) if light else (47, 145, 220, 220)
    d.rounded_rectangle([rx(1084), ry(10), rx(1268), ry(44)], radius=max(4, rx(6)), fill=clk_fill, outline=clk_rim, width=1)

    if is_overview:
        # 3. Top KPI capsule housings
        gap = rx(8)
        x_start, x_end = rx(136), rx(1268)
        kw = (x_end - x_start - gap * (kpi_count - 1)) // max(1, kpi_count)
        for idx in range(kpi_count):
            kx = x_start + idx * (kw + gap)
            card_bg = (255, 255, 255, 250) if light else (14, 34, 68, 240)
            card_bd = (190, 212, 234, 255) if light else (47, 135, 215, 210)
            val_bg = (238, 245, 253, 255) if light else (10, 24, 52, 245)
            val_bd = (206, 222, 238, 255) if light else (38, 108, 180, 200)
            d.rounded_rectangle([kx, ry(64), kx + kw, ry(122)], radius=max(5, rx(8)), fill=card_bg, outline=card_bd, width=1)
            d.rounded_rectangle([kx + rx(4), ry(72), kx + rx(8), ry(114)], radius=2,
                                fill=(33, 107, 177, 255) if light else (56, 189, 248, 255))
            d.rounded_rectangle([kx + int(kw * 0.52), ry(72), kx + kw - rx(6), ry(114)], radius=max(4, rx(6)),
                                fill=val_bg, outline=val_bd, width=1)

        # 4. Seamless central 3D viewport floor (zero white zone boxes)
        vx0, vy0, vx1, vy1 = rx(136), ry(132), rx(1268), ry(720)
        _draw_vertical_gradient(img, (vx0, vy0, vx1, vy1), (242, 246, 250), (229, 235, 242))
        step = max(20, rx(28))
        grid_color = (206, 218, 232, 120)
        for gx in range(vx0 + step, vx1, step):
            d.line([(gx, vy0 + 1), (gx, vy1 - 1)], fill=grid_color, width=1)
        for gy in range(vy0 + step, vy1, step):
            d.line([(vx0 + 1, gy), (vx1 - 1, gy)], fill=grid_color, width=1)

        if not light:
            # Glowing cyan outer halo around dark-tech 3D viewport (learned from wwtp-a15g-3d-pro)
            glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow)
            gd.rounded_rectangle([vx0, vy0, vx1, vy1], radius=max(4, rx(5)),
                                 outline=(47, 167, 245, 210), width=max(3, rx(3)))
            glow = glow.filter(ImageFilter.GaussianBlur(radius=max(2, rx(2.4))))
            img.alpha_composite(glow)
            d = ImageDraw.Draw(img)
        d.rectangle([vx0, vy0, vx1, vy1], outline=(168, 196, 224, 255) if light else (62, 186, 255, 255), width=2)
        L = max(14, rx(22))
        bc = (33, 126, 212, 255) if light else (138, 228, 255, 255)
        for (cx, cy, dx, dy) in [(vx0, vy0, 1, 1), (vx1, vy0, -1, 1), (vx0, vy1, 1, -1), (vx1, vy1, -1, -1)]:
            d.line([(cx, cy), (cx + dx * L, cy)], fill=bc, width=3)
            d.line([(cx, cy), (cx, cy + dy * L)], fill=bc, width=3)

        # 5. Bottom status card housing
        st_bg = (255, 255, 255, 250) if light else (14, 34, 68, 240)
        st_bd = (190, 212, 234, 255) if light else (47, 135, 215, 210)
        d.rounded_rectangle([rx(136), ry(732), rx(580), ry(788)], radius=max(5, rx(8)), fill=st_bg, outline=st_bd, width=1)
        d.ellipse([rx(150), ry(745), rx(180), ry(775)], fill=(35, 127, 75, 255))
        d.line([(rx(158), ry(760)), (rx(163), ry(766)), (rx(173), ry(754))], fill=(255, 255, 255, 255), width=3)
    else:
        bar_bg = (255, 255, 255, 245) if light else (14, 34, 68, 240)
        bar_bd = (194, 214, 234, 255) if light else (47, 135, 215, 210)
        d.rounded_rectangle([rx(136), ry(66), rx(1268), ry(120)], radius=max(5, rx(8)), fill=bar_bg, outline=bar_bd, width=1)
        d.rounded_rectangle([rx(148), ry(76), rx(154), ry(110)], radius=2,
                            fill=(33, 107, 177, 255) if light else (56, 189, 248, 255))
        d.rounded_rectangle([rx(136), ry(732), rx(580), ry(788)], radius=max(5, rx(8)), fill=bar_bg, outline=bar_bd, width=1)
        d.ellipse([rx(150), ry(745), rx(180), ry(775)], fill=(33, 107, 177, 255))

    return img


def render_3d_pipe_part(
    points: list[tuple[int, int]],
    base_rgb: tuple[int, int, int],
    canvas_w: int = 1280,
    canvas_h: int = 800,
    pipe_w: int = 8,
    valves: list[tuple[int, int]] | None = None,
) -> tuple[list[int], Image.Image]:
    """Render one orthogonal 3D-shaded glossy pipe segment as an independent transparent PNG."""
    pad = max(14, pipe_w + 8)
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    l, t = max(0, min(xs) - pad), max(0, min(ys) - pad)
    r, b = min(canvas_w, max(xs) + pad), min(canvas_h, max(ys) + pad)
    pw, ph = max(2, r - l), max(2, b - t)

    s = 2
    hi = Image.new("RGBA", (pw * s, ph * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(hi)
    pts = [((p[0] - l) * s, (p[1] - t) * s) for p in points]

    def _draw_poly(offset_x: int, offset_y: int, width_px: int, color: tuple[int, int, int, int]) -> None:
        shifted = [(x + offset_x, y + offset_y) for x, y in pts]
        d.line(shifted, fill=color, width=width_px, joint="curve")
        rad = width_px / 2.0
        for (px_, py_) in shifted:
            d.ellipse([px_ - rad, py_ - rad, px_ + rad, py_ + rad], fill=color)

    sh = Image.new("RGBA", (pw * s, ph * s), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sh_pts = [(x + 2 * s, y + 4 * s) for x, y in pts]
    sd.line(sh_pts, fill=(18, 34, 56, 72), width=(pipe_w + 3) * s, joint="curve")
    for (px_, py_) in sh_pts:
        rad = ((pipe_w + 3) * s) / 2.0
        sd.ellipse([px_ - rad, py_ - rad, px_ + rad, py_ + rad], fill=(18, 34, 56, 72))
    sh = sh.filter(ImageFilter.GaussianBlur(3.0))
    hi.alpha_composite(sh)

    rim = tuple(max(0, int(c * 0.52)) for c in base_rgb) + (255,)
    _draw_poly(0, 0, (pipe_w + 2) * s, rim)

    body = base_rgb + (255,)
    _draw_poly(0, 0, pipe_w * s, body)

    hi_col = tuple(min(255, int(c + (255 - c) * 0.58)) for c in base_rgb) + (235,)
    _draw_poly(-1 * s, -1 * s, max(2, int(pipe_w * 0.36)) * s, hi_col)

    for (px_, py_) in pts:
        fr = (pipe_w * 0.62) * s
        d.ellipse([px_ - fr, py_ - fr, px_ + fr, py_ + fr], fill=(225, 234, 244, 240), outline=(92, 114, 138, 255), width=2)
        ir = (pipe_w * 0.36) * s
        d.ellipse([px_ - ir, py_ - ir, px_ + ir, py_ + ir], fill=body)

    for (vx, vy) in (valves or []):
        cx, cy = (vx - l) * s, (vy - t) * s
        vr = 6 * s
        d.ellipse([cx - vr, cy - vr, cx + vr, cy + vr], fill=(220, 53, 69, 255), outline=(255, 255, 255, 255), width=2)
        d.line([(cx - 3 * s, cy), (cx + 3 * s, cy)], fill=(255, 255, 255, 255), width=2)

    out = hi.resize((pw, ph), Image.LANCZOS)
    return [l, t, r, b], out


def _hwchannel_grad_color(base_rgb: tuple[int, int, int], u: float) -> tuple[int, int, int, int]:
    """Haiwell HWChannel1 symmetric 3-stop gradient: u=0 -> #FFFFFF, u=1 -> base_rgb."""
    u = max(0.0, min(1.0, u))
    return (
        int(round(255.0 + (base_rgb[0] - 255.0) * u)),
        int(round(255.0 + (base_rgb[1] - 255.0) * u)),
        int(round(255.0 + (base_rgb[2] - 255.0) * u)),
        255,
    )


def render_seamless_pipe_part(
    points: list[tuple[int, int]],
    base_rgb: tuple[int, int, int],
    canvas_w: int = 1280,
    canvas_h: int = 800,
    pipe_w: int = 8,
) -> tuple[list[int], Image.Image]:
    """Render one orthogonal Haiwell HWChannel1-style seamless pipe (45-deg miter bends, zero flange/shadow)."""
    pad = max(12, pipe_w + 6)
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    l, t = max(0, min(xs) - pad), max(0, min(ys) - pad)
    r, b = min(canvas_w, max(xs) + pad), min(canvas_h, max(ys) + pad)
    pw, ph = max(2, r - l), max(2, b - t)

    s = 2
    W2, H2 = pw * s, ph * s
    rad = (pipe_w * s) / 2.0
    pts = [((p[0] - l) * s, (p[1] - t) * s) for p in points]

    segs = []
    for i in range(len(pts) - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        if x1 == x2 and y1 == y2:
            continue
        horiz = abs(y2 - y1) <= abs(x2 - x1)
        segs.append((x1, y1, x2, y2, horiz))

    img = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    px = img.load()
    n_segs = len(segs)

    for idx, (x1, y1, x2, y2, horiz) in enumerate(segs):
        trim_start = rad if idx > 0 else 0.0
        trim_end = rad if idx < n_segs - 1 else 0.0
        if horiz:
            sign = 1.0 if x2 >= x1 else -1.0
            if (x2 - x1) * sign < trim_start + trim_end:
                continue
            sx0, sx1 = x1 + sign * trim_start, x2 - sign * trim_end
            xa, xb = max(0, int(round(min(sx0, sx1)))), min(W2 - 1, int(round(max(sx0, sx1))))
            ya, yb = max(0, int(round(y1 - rad))), min(H2 - 1, int(round(y1 + rad)))
            for y in range(ya, yb + 1):
                u = abs(y - y1) / rad
                if u <= 1.0:
                    col = _hwchannel_grad_color(base_rgb, u)
                    for x in range(xa, xb + 1):
                        px[x, y] = col
        else:
            sign = 1.0 if y2 >= y1 else -1.0
            if (y2 - y1) * sign < trim_start + trim_end:
                continue
            sy0, sy1 = y1 + sign * trim_start, y2 - sign * trim_end
            ya, yb = max(0, int(round(min(sy0, sy1)))), min(H2 - 1, int(round(max(sy0, sy1))))
            xa, xb = max(0, int(round(x1 - rad))), min(W2 - 1, int(round(x1 + rad)))
            for x in range(xa, xb + 1):
                u = abs(x - x1) / rad
                if u <= 1.0:
                    col = _hwchannel_grad_color(base_rgb, u)
                    for y in range(ya, yb + 1):
                        px[x, y] = col

    for idx in range(n_segs - 1):
        x1, y1, cx, cy, h1 = segs[idx]
        _, _, x3, y3, h2 = segs[idx + 1]
        xa, xb = max(0, int(round(cx - rad))), min(W2 - 1, int(round(cx + rad)))
        ya, yb = max(0, int(round(cy - rad))), min(H2 - 1, int(round(cy + rad)))
        if h1 == h2:
            for y in range(ya, yb + 1):
                for x in range(xa, xb + 1):
                    u = (abs(y - cy) if h1 else abs(x - cx)) / rad
                    if u <= 1.0:
                        px[x, y] = _hwchannel_grad_color(base_rgb, u)
            continue
        if h1:
            leg_h = 1.0 if x1 > cx else -1.0
            leg_v = 1.0 if y3 > cy else -1.0
        else:
            leg_v = 1.0 if y1 > cy else -1.0
            leg_h = 1.0 if x3 > cx else -1.0
        for y in range(ya, yb + 1):
            for x in range(xa, xb + 1):
                a = (x - cx) * leg_h
                b_ = (y - cy) * leg_v
                u = (abs(b_) if a >= b_ else abs(a)) / rad
                if u <= 1.0:
                    px[x, y] = _hwchannel_grad_color(base_rgb, u)

    return [l, t, r, b], img.resize((pw, ph), Image.LANCZOS)


def render_plain_pipe_part(
    points: list[tuple[int, int]],
    base_rgb: tuple[int, int, int],
    canvas_w: int = 1280,
    canvas_h: int = 800,
    pipe_w: int = 4,
) -> tuple[list[int], Image.Image]:
    """Render a crisp flat industrial ordinary P&ID pipe with subtle dark rim and directional arrow."""
    pad = max(12, pipe_w + 8)
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    l, t = max(0, min(xs) - pad), max(0, min(ys) - pad)
    r, b = min(canvas_w, max(xs) + pad), min(canvas_h, max(ys) + pad)
    pw, ph = max(2, r - l), max(2, b - t)

    s = 2
    hi = Image.new("RGBA", (pw * s, ph * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(hi)
    pts = [((p[0] - l) * s, (p[1] - t) * s) for p in points]

    rim = tuple(max(0, int(c * 0.72)) for c in base_rgb) + (255,)
    body = base_rgb + (255,)

    def _draw_chain(width_px: int, col: tuple[int, int, int, int]) -> None:
        d.line(pts, fill=col, width=width_px, joint="curve")
        rad = width_px / 2.0
        for (px_, py_) in pts:
            d.ellipse([px_ - rad, py_ - rad, px_ + rad, py_ + rad], fill=col)

    _draw_chain((pipe_w + 2) * s, rim)
    _draw_chain(pipe_w * s, body)

    best_seg, best_len = None, 0.0
    for i in range(len(pts) - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        seg_len = math.hypot(x2 - x1, y2 - y1)
        if seg_len > best_len:
            best_len = seg_len
            best_seg = (x1, y1, x2, y2)
    if best_seg and best_len >= 44 * s:
        x1, y1, x2, y2 = best_seg
        mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0
        ux, uy = (x2 - x1) / best_len, (y2 - y1) / best_len
        nx, ny = -uy, ux
        alen, awid = 6.5 * s, 4.2 * s
        tip = (mx + ux * alen * 0.6, my + uy * alen * 0.6)
        bl = (mx - ux * alen * 0.55 + nx * awid, my - uy * alen * 0.55 + ny * awid)
        br = (mx - ux * alen * 0.55 - nx * awid, my - uy * alen * 0.55 - ny * awid)
        d.polygon([tip, bl, br], fill=body, outline=(255, 255, 255, 230))

    return [l, t, r, b], hi.resize((pw, ph), Image.LANCZOS)


def build_pipes_and_flows(
    pipe_specs: list[dict],
    parts_out_dir: str | Path,
    canvas_w: int = 1280,
    canvas_h: int = 800,
    pipe_style: str = "seamless",
) -> tuple[list[dict], list[dict]]:
    """Build all independent pipe PNGs + 0px-error flow_paths entries from one routing table.

    pipe_style options:
      - "seamless"   : Haiwell HWChannel1-style symmetric white-core cylindrical gradient + 45-deg miter bends
      - "plain"      : Crisp flat industrial solid P&ID pipe + directional arrow
      - "3d_flanged" : Glossy 3D cylinder pipe + corner flange rings + drop shadow + valves

    Each item in pipe_specs:
      {"id": "pipe_1", "points": [(x,y), ...], "media": "water"|"dosing"|"sewage"|"sludge"|"air"|"gas",
       "width": 7, "valves": [(vx,vy)], "speed": 1.2}
    Returns (shape_components, flow_paths_list).
    """
    style = str(pipe_style or "seamless").lower()
    if style in ("3d", "flanged", "3d-flanged"):
        style = "3d_flanged"
    elif style in ("flat", "normal", "ordinary"):
        style = "plain"
    elif style in ("hwchannel", "hwchannel1", "seamless_pipe"):
        style = "seamless"
    if style not in PIPE_STYLES:
        raise ValueError(f"Unsupported pipe_style: {pipe_style!r} (expected one of {PIPE_STYLES})")

    parts_dir = Path(parts_out_dir)
    parts_dir.mkdir(parents=True, exist_ok=True)
    components = []
    flows = []
    for item in pipe_specs:
        pid = item["id"]
        pts = [(int(p[0]), int(p[1])) for p in item["points"]]
        media = item.get("media", "water")
        default_rgb, default_fc, default_fg = PIPE_MEDIA_PRESETS.get(media, PIPE_MEDIA_PRESETS["water"])
        valves = [tuple(v) for v in (item.get("valves") or [])]

        if style == "seamless":
            rgb = tuple(item.get("rgb") or SEAMLESS_MEDIA_PRESETS.get(media, SEAMLESS_MEDIA_PRESETS["water"]))
            pw = int(item.get("width", 8))
            rect, pimg = render_seamless_pipe_part(pts, rgb, canvas_w=canvas_w, canvas_h=canvas_h, pipe_w=pw)
        elif style == "plain":
            rgb = tuple(item.get("rgb") or PLAIN_MEDIA_PRESETS.get(media, PLAIN_MEDIA_PRESETS["water"]))
            pw = int(item.get("width", 4))
            rect, pimg = render_plain_pipe_part(pts, rgb, canvas_w=canvas_w, canvas_h=canvas_h, pipe_w=pw)
        else:
            rgb = tuple(item.get("rgb") or default_rgb)
            pw = int(item.get("width", 7))
            # Never bake static valves into pipe PNGs: valves must be independent 3-state WordLamp controls.
            rect, pimg = render_3d_pipe_part(pts, rgb, canvas_w=canvas_w, canvas_h=canvas_h, pipe_w=pw, valves=None)

        out_png = parts_dir / f"{pid}.png"
        pimg.save(out_png)
        components.append({
            "id": pid,
            "type": "Shape",
            "template": "seq000186:Shape_1",
            "rect": rect,
            "picture": f"assets/parts/{pid}.png",
            "is_part": True,
        })
        flow_entry = {
            "id": pid,
            "points": [[x, y] for (x, y) in pts],
            "color": item.get("flow_color") or default_fc,
            "glow": item.get("flow_glow") or default_fg,
            "width": max(2.6, pw * 0.45),
            "speed": float(item.get("speed", 1.2)),
            "direction": str(item.get("direction") or "forward"),
        }
        if style == "plain":
            flow_entry.setdefault("stroke_width", 3)
            flow_entry.setdefault("dasharray", "8 8")
        if item.get("stroke"):
            flow_entry["stroke"] = item["stroke"]
        if item.get("stroke_width"):
            flow_entry["stroke_width"] = item["stroke_width"]
        if item.get("dasharray"):
            flow_entry["dasharray"] = item["dasharray"]
        expr = str(item.get("express") or item.get("variable") or "").strip()
        if expr:
            flow_entry["express"] = expr
            flow_entry["enable"] = True
        elif "enable" in item:
            flow_entry["enable"] = bool(item["enable"])
        flows.append(flow_entry)
    return components, flows


# ---------------------------------------------------------------------------
# 6. Reusable 3-State 3D Flanged Electric Valve Library (WordLamp bit_cmb)
# ---------------------------------------------------------------------------
VALVE_STATE_FILES = {
    0: "idle_gray",    # 0 = Neither open nor closed (Slate Gray + 45 deg bar)
    1: "open_green",   # 1 = Open in position (Emerald Green + parallel pass bar)
    2: "closed_red",   # 2 = Closed in position (Alert Red + perpendicular block bar)
}


def _normalize_valve_shape(orient: str) -> str:
    o = str(orient or "h").strip().lower()
    if o in ("h", "horiz", "horizontal", "valve_h"):
        return "valve_h"
    if o in ("v", "vert", "vertical", "valve_v"):
        return "valve_v"
    raise ValueError(f"Unsupported valve orientation: {orient!r} (expected 'h'/'v'/'valve_h'/'valve_v')")


def list_valve_masters() -> dict:
    """Return archived 3-state 3D valve metadata from parts-index.json."""
    idx_path = PARTS_LIBRARY_DIR / "parts-index.json"
    if not idx_path.is_file():
        return {}
    return json.loads(idx_path.read_text(encoding="utf-8")).get("valves") or {}


def load_valve_master(orient: str = "h", state: int = 0, size: int | None = None) -> Image.Image:
    """Load an archived 256x256 3-state 3D flanged electric valve RGBA master (cached, zero redraw)."""
    shape = _normalize_valve_shape(orient)
    st = int(state) if int(state) in VALVE_STATE_FILES else 0
    key = (shape, st)
    if key not in _VALVE_IMG_CACHE:
        fname = f"{shape}_{VALVE_STATE_FILES[st]}.png"
        src = VALVES_LIBRARY_DIR / fname
        if not src.is_file():
            raise FileNotFoundError(f"Valve master not found in skill library: {src}")
        _VALVE_IMG_CACHE[key] = Image.open(src).convert("RGBA")
    im = _VALVE_IMG_CACHE[key]
    if size is not None:
        s = max(8, int(round(size)))
        return im.resize((s, s), Image.LANCZOS)
    return im.copy()


def valve_rect_on_pipe(orient: str, pipe_x: int, pipe_y: int, size: int = 32) -> list[int]:
    """Compute exact [l, t, r, b] so the valve flange bore sits dead-center on the pipe centerline.

    In 256x256 valve masters:
      - valve_h: pipe bore center is at x=0.50*w, y=0.6875*h (top + 22 for size=32)
      - valve_v: pipe bore center is at x=0.6875*w, y=0.50*h (left + 22 for size=32)
    """
    shape = _normalize_valve_shape(orient)
    s = max(16, int(round(size)))
    if shape == "valve_h":
        l = int(round(pipe_x - s * 0.5))
        t = int(round(pipe_y - s * VALVE_BORE_RATIO))
    else:
        l = int(round(pipe_x - s * VALVE_BORE_RATIO))
        t = int(round(pipe_y - s * 0.5))
    return [l, t, l + s, t + s]


def build_valve_wordlamp(
    vid: str,
    orient: str = "h",
    pipe_x: int | None = None,
    pipe_y: int | None = None,
    size: int = 32,
    design_state: int = 0,
    show_type: str = "bit_cmb",
    rect: list[int] | None = None,
) -> dict:
    """Build a standard 3-state Haiwell native WordLamp valve component for haiwell-project/1.0.

    Dual-channel contract (identical in offline .hwdev and CMD svgdata):
      - Control type : WordLamp (template seq000284:WordLamp_1), StCt=3
      - ShowType     : "bit_cmb" (default: state = RdBoolVar2 * 2 + RdBoolVar1)
                       or "num" (single integer word 0/1/2)
      - State 0      : Idle / Neither open nor closed -> Slate Gray + 45 deg white bar
      - State 1      : Open in position (RdBoolVar1=1) -> Emerald Green + parallel pass bar
      - State 2      : Closed in position (RdBoolVar2=1) -> Alert Red + perpendicular block bar
    """
    shape = _normalize_valve_shape(orient)
    if rect is None:
        if pipe_x is None or pipe_y is None:
            raise ValueError("build_valve_wordlamp requires either rect=[l,t,r,b] or (pipe_x, pipe_y)")
        rect = valve_rect_on_pipe(shape, pipe_x, pipe_y, size=size)
    else:
        rect = [int(v) for v in rect]
    ds = int(design_state) % 3
    st_mode = str(show_type or "bit_cmb")
    if st_mode not in ("bit_cmb", "num"):
        raise ValueError(f"Unsupported WordLamp show_type: {show_type!r} (expected 'bit_cmb' or 'num')")
    return {
        "id": str(vid),
        "type": "WordLamp",
        "template": "seq000284:WordLamp_1",
        "show_type": st_mode,
        "states": ["", "", ""],
        "rect": rect,
        "image_face": {
            "shape": shape,
            "design_state": ds,
            "states": [
                {"fill": "#64748B", "border": "#334155"},
                {"fill": "#22C55E", "border": "#15803D"},
                {"fill": "#EF4444", "border": "#991B1B"},
            ],
        },
    }
