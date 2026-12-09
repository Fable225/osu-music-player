"""Generate modern flat minimalist osu! Blue Hit Circle (1) wearing headphones icon (zero shadows, zero gradients)."""
from __future__ import annotations

import os
import sys

from PIL import Image, ImageDraw
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS_DIR = os.path.join(ROOT, "assets")


def _draw_flat_one(painter: QPainter, cx: float, cy: float, height: float) -> None:
    """Clean modern flat geometric numeral '1' (no shadows, crisp osu! default-1 silhouette)."""
    h = height
    top_y = cy - h * 0.50
    bot_y = cy + h * 0.50
    stem_w = h * 0.175
    sx = cx + h * 0.022
    x_l = sx - stem_w * 0.50
    x_r = sx + stem_w * 0.50

    flag_tip_x = x_l - h * 0.135
    flag_tip_y = top_y + h * 0.155
    flag_under_y = top_y + h * 0.255

    foot_w = h * 0.100
    foot_h = h * 0.125

    path = QPainterPath()
    path.moveTo(x_r, top_y)
    path.lineTo(x_l + stem_w * 0.15, top_y)
    path.lineTo(flag_tip_x, flag_tip_y)
    path.lineTo(flag_tip_x + h * 0.048, flag_under_y)
    path.lineTo(x_l, flag_under_y - h * 0.036)
    path.lineTo(x_l, bot_y - foot_h)
    path.lineTo(x_l - foot_w, bot_y - foot_h)
    path.lineTo(x_l - foot_w, bot_y)
    path.lineTo(x_r + foot_w, bot_y)
    path.lineTo(x_r + foot_w, bot_y - foot_h)
    path.lineTo(x_r, bot_y - foot_h)
    path.closeSubpath()

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#ffffff"))
    painter.drawPath(path)


def _render_logo_qimage(size: int = 1024) -> QImage:
    """Pure flat minimalist vector logo: solid cobalt-blue hit circle (1) + crisp white ring + minimal headphones."""
    qimg = QImage(size, size, QImage.Format.Format_RGBA8888)
    qimg.fill(Qt.GlobalColor.transparent)

    p = QPainter(qimg)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    S = float(size)
    cx = S * 0.50
    cy = S * 0.555
    R = S * 0.295  # Hitcircle outer white ring radius

    BLUE = QColor("#2f8cff")        # Signature cobalt blue (hitcircle fill)
    BLUE_BAND = QColor("#1f6feb")   # Clean flat deeper cobalt for headband & earcups (pops on both dark & white!)
    WHITE = QColor("#ffffff")       # Pure flat white (ring & numeral 1)

    # 1. Minimalist flat headband arc curving cleanly over the hit circle
    band_r = R * 1.335
    band_cy = cy + R * 0.01
    band_rect = QRectF(cx - band_r, band_cy - band_r, band_r * 2.0, band_r * 2.0)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(BLUE_BAND, S * 0.068, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawArc(band_rect, 4 * 16, 172 * 16)

    # 2. Minimalist flat pill earcups hugging left & right sides (pure simple geometry, zero clutter)
    cup_w = S * 0.118
    cup_h = S * 0.275
    cup_r = cup_w * 0.46
    for side in (-1.0, 1.0):
        cup_cx = cx + side * band_r
        cup_cy = cy + R * 0.06
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(BLUE_BAND)
        p.drawRoundedRect(
            QRectF(cup_cx - cup_w * 0.5, cup_cy - cup_h * 0.5, cup_w, cup_h),
            cup_r,
            cup_r,
        )

    # 3. Classic flat osu! Hit Circle: pure white outer ring + solid cobalt blue disc (zero gradients, zero shadows)
    ring_w = S * 0.044
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(WHITE)
    p.drawEllipse(QPointF(cx, cy), R + ring_w * 0.5, R + ring_w * 0.5)

    p.setBrush(BLUE)
    p.drawEllipse(QPointF(cx, cy), R - ring_w * 0.5, R - ring_w * 0.5)

    # 4. Crisp flat white numeral "1" centered inside
    _draw_flat_one(p, cx, cy, height=R * 1.05)

    p.end()
    return qimg


def generate_icon() -> str:
    os.makedirs(ASSETS_DIR, exist_ok=True)
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    _ = app

    qimg = _render_logo_qimage(1024)
    raw = qimg.constBits()
    img = Image.frombytes("RGBA", (qimg.width(), qimg.height()), bytes(raw))

    ico_path = os.path.join(ASSETS_DIR, "app_icon.ico")
    png_path = os.path.join(ASSETS_DIR, "app_icon.png")
    img.resize((512, 512), Image.Resampling.LANCZOS).save(png_path)
    img.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )

    # Keep crisp chevron for combo boxes
    ch = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    cd = ImageDraw.Draw(ch)
    cd.line([(7, 11), (16, 21), (25, 11)], fill=(172, 186, 210, 235), width=4, joint="curve")
    ch.resize((12, 12), Image.Resampling.LANCZOS).save(os.path.join(ASSETS_DIR, "chevron_down.png"))
    return ico_path


if __name__ == "__main__":
    print("Generated flat minimalist blue hitcircle + headphones icon:", generate_icon())
