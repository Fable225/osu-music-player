"""Generate a minimalist flat Blue & Black splash banner (zero gradients)."""
from __future__ import annotations

import os
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS_DIR = os.path.join(ROOT, "assets")


def generate_splash() -> str:
    w, h = 440, 146
    img = Image.new("RGB", (w, h), (9, 12, 18))
    draw = ImageDraw.Draw(img)

    # Pure flat matte black fill + crisp 1px blue border
    draw.rectangle((0, 0, w - 1, h - 1), fill=(9, 12, 18), outline=(47, 140, 255), width=2)

    icon_png = os.path.join(ASSETS_DIR, "app_icon.png")
    if os.path.isfile(icon_png):
        ic = Image.open(icon_png).convert("RGBA").resize((78, 78), Image.Resampling.LANCZOS)
        img.paste(ic, (30, (h - 78) // 2), ic)

    try:
        f_title = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 23)
        f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 13)
    except OSError:
        f_title = ImageFont.load_default()
        f_sub = ImageFont.load_default()

    draw.text((130, 40), "osu! Music Player", fill=(242, 245, 250), font=f_title)
    draw.text((132, 75), "Starting...  (stable & lazer)", fill=(156, 167, 186), font=f_sub)
    draw.rectangle((132, 104, 396, 107), fill=(47, 140, 255))

    out = os.path.join(ASSETS_DIR, "splash.png")
    img.save(out, format="PNG")
    return out


if __name__ == "__main__":
    print("Generated splash:", generate_splash())
