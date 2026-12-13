# -*- coding: utf-8 -*-
"""出设计对照图：三种观感 × 六种配色 × 常态/置位，外加一张真实尺寸面板。

    python scripts/design_sheet.py            # 全部
    python scripts/design_sheet.py --look machined

产物：out/design-sheet.png（改配色后重跑这张图就能一眼看出效果）
"""
import argparse
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import btnart  # noqa: E402

W, H = 190, 52
FONT = r"C:\Windows\Fonts\msyh.ttc"
THEME_ORDER = ["green", "red", "blue", "amber", "gray", "purple"]
LABEL = {"green": ("启动", "play"), "red": ("停止", "square"), "blue": ("复位", "refresh"),
         "amber": ("暂停", "pause"), "gray": ("进料", None), "purple": ("调试", None)}


def _font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        return ImageFont.load_default()


def _render(text, theme, icon, w, h, pressed=False, look="machined"):
    from io import BytesIO
    png = btnart.render(text, theme, icon, w, h, 1, pressed=pressed, look=look)
    return Image.open(BytesIO(png)).convert("RGBA"), len(png)


def sheet(looks, scale=2, bg=(24, 32, 42)):
    f = _font(15)
    f2 = _font(19)
    cw, ch = W * scale, H * scale
    pad, gapx, gapy = 16, 14, 26
    cols = len(THEME_ORDER)
    width = pad * 2 + cols * (cw + gapx)
    rows = len(looks) * 2
    height = 62 + rows * (ch + gapy + 18) + 8
    im = Image.new("RGB", (width, height), bg)
    d = ImageDraw.Draw(im)

    d.text((pad, 14), "海为按钮 · %d 种观感 × 6 色 × 常态/置位" % len(looks), font=f2,
           fill=(232, 238, 246))
    d.text((pad, 40), "1024×600 / 按钮 %d×%d / 白字对比度均 ≥ 4.6:1" % (W, H), font=f,
           fill=(140, 154, 172))

    y = 62
    for look in looks:
        for pressed in (False, True):
            for j, theme in enumerate(THEME_ORDER):
                text, icon = LABEL[theme]
                img, n = _render(text, theme, icon, W, H, pressed, look)
                x = pad + j * (cw + gapx)
                im.paste(img.resize((cw, ch), Image.LANCZOS), (x, y), img.resize((cw, ch), Image.LANCZOS))
                d.text((x, y + ch + 1), "%s · %s · %dB" % (look, "置位" if pressed else "常态", n),
                       font=_font(11), fill=(122, 136, 154))
            y += ch + gapy + 18
        y += 4
    return im


def panel(look="machined", path=None):
    """真实尺寸：1024×600 面板里的一排按钮。"""
    pim = Image.new("RGB", (1024, 600), (20, 28, 38))
    d = ImageDraw.Draw(pim)
    d.rectangle((0, 0, 1024, 54), fill=(26, 36, 48))
    d.line((0, 54, 1024, 54), fill=(40, 54, 70))
    d.text((18, 16), "1# 布袋除尘器  ·  运行监控", font=_font(18), fill=(226, 234, 242))
    d.rounded_rectangle((16, 70, 700, 520), 12, fill=(26, 36, 48), outline=(40, 54, 70))
    d.rounded_rectangle((716, 70, 1008, 520), 12, fill=(26, 36, 48), outline=(40, 54, 70))
    row = [("启动", "green", "play"), ("停止", "red", "square"), ("复位", "blue", "refresh"),
           ("暂停", "amber", "pause"), ("报警", "red", None)]
    for i, (text, theme, icon) in enumerate(row):
        img, _ = _render(text, theme, icon, W, H, False, look)
        pim.paste(img, (6 + i * 191, 545), img)
    if path:
        pim.save(path)
    return pim


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--look", action="append", choices=btnart.LOOKS,
                    help="只出指定观感，可重复")
    ap.add_argument("--scale", type=int, default=2)
    a = ap.parse_args()
    looks = a.look or list(btnart.LOOKS)
    out = os.path.join(ROOT, "out")
    os.makedirs(out, exist_ok=True)

    p = os.path.join(out, "design-sheet.png")
    sheet(looks, a.scale).save(p)
    print("观感对照：", p)

    for look in looks:
        q = os.path.join(out, "panel-%s.png" % look)
        panel(look, q)
        print("真尺寸面板：", q)


if __name__ == "__main__":
    main()
