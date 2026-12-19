"""Custom painted PySide6 widgets in minimalist flat Blue & Black two-tone design (zero gradients)."""
from __future__ import annotations

import math
import os
from typing import List, Optional, Tuple

from PIL import Image, ImageFilter
from PySide6.QtCore import (
    QAbstractListModel,
    QModelIndex,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QToolTip,
    QWidget,
)

from ..bpm_tracker import BpmSnapshot, format_bpm
from ..i18n import tr
from ..models import SongItem

# Minimalist Blue & Black two-tone palette (strictly flat, zero gradients)
ACCENT_BLUE = QColor("#2f8cff")
ACCENT_BLUE_HOVER = QColor("#4da3ff")
ACCENT_BLUE_PRESS = QColor("#1f74e0")
ACCENT_BLUE_LIGHT = QColor("#7cc0ff")
BG_BLACK = QColor("#080a0f")
TEXT_PRIMARY = QColor("#f2f5fa")
TEXT_SECONDARY = QColor("#9ca7ba")
TEXT_MUTED = QColor("#677388")


def format_time_ms(ms: int) -> str:
    if ms < 0:
        ms = 0
    total_sec = ms // 1000
    mins = total_sec // 60
    secs = total_sec % 60
    return f"{mins:02d}:{secs:02d}"


def load_qpixmap_any_format(path: str) -> QPixmap:
    """Load an image into QPixmap even when file has no extension (osu!lazer SHA-256 files)."""
    if not path or not os.path.isfile(path):
        return QPixmap()
    pm = QPixmap()
    try:
        with open(path, "rb") as f:
            raw = f.read()
        if pm.loadFromData(raw):
            return pm
    except OSError:
        return QPixmap()
    try:
        with Image.open(path) as img:
            rgba = img.convert("RGBA")
            w, h = rgba.size
            data = rgba.tobytes("raw", "RGBA")
            qimg = QImage(data, w, h, w * 4, QImage.Format.Format_RGBA8888)
            return QPixmap.fromImage(qimg.copy())
    except Exception:
        return QPixmap()


def make_backdrop_pixmap(path: str, blur_strength: int = 0) -> QPixmap:
    """Load crisp full-resolution song background (blur=0) or softly blurred backdrop (blur>0)."""
    if not path or not os.path.isfile(path):
        return QPixmap()
    if blur_strength <= 0:
        return load_qpixmap_any_format(path)
    try:
        with Image.open(path) as img:
            rgb = img.convert("RGB")
            rgb.thumbnail((960, 540), Image.Resampling.BILINEAR)
            r = max(1, min(32, int(blur_strength * 0.6)))
            blurred = rgb.filter(ImageFilter.GaussianBlur(radius=r))
            w, h = blurred.size
            data = blurred.tobytes("raw", "RGB")
            qimg = QImage(data, w, h, w * 3, QImage.Format.Format_RGB888)
            return QPixmap.fromImage(qimg.copy())
    except Exception:
        return load_qpixmap_any_format(path)


class VectorIconButton(QWidget):
    """Minimalist flat vector icon button (zero gradients)."""

    clicked = Signal()

    def __init__(
        self,
        icon_kind: str,
        size: int = 34,
        is_hero: bool = False,
        is_danger: bool = False,
        circular: bool = True,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._kind = icon_kind
        self._is_hero = is_hero
        self._is_danger = is_danger
        self._circular = circular
        self._active = False
        self._nc_mode = False
        self._hovered = False
        self._pressed = False
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_icon_kind(self, icon_kind: str) -> None:
        if self._kind != icon_kind:
            self._kind = icon_kind
            self.update()

    def set_active(self, active: bool) -> None:
        if self._active != active:
            self._active = active
            self.update()

    def set_nc_mode(self, nc: bool) -> None:
        if self._nc_mode != nc:
            self._nc_mode = nc
            self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        was_pressed = self._pressed
        self._pressed = False
        self.update()
        if was_pressed and event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        cx, cy = w * 0.5, h * 0.5
        r = min(w, h) * 0.5 - 1.5

        if self._is_hero:
            fill = ACCENT_BLUE_PRESS if self._pressed else (ACCENT_BLUE_HOVER if self._hovered else ACCENT_BLUE)
            p.setBrush(fill)
            p.setPen(QPen(ACCENT_BLUE_LIGHT if self._nc_mode else QColor(255, 255, 255, 45), 1.2))
            p.drawEllipse(QPointF(cx, cy), r, r)
        else:
            if self._is_danger and self._hovered:
                fill = QColor(200, 48, 60, 220)
                border = QColor(235, 90, 102, 220)
            elif self._active:
                fill = QColor(47, 140, 255, 65)
                border = ACCENT_BLUE
            elif self._hovered:
                fill = QColor(47, 140, 255, 38)
                border = QColor(47, 140, 255, 165)
            else:
                fill = QColor(8, 10, 15, 145)
                border = QColor(255, 255, 255, 30)
            p.setBrush(fill)
            p.setPen(QPen(border, 1.0))
            if self._circular:
                p.drawEllipse(QPointF(cx, cy), r, r)
            else:
                p.drawRoundedRect(QRectF(1.5, 1.5, w - 3.0, h - 3.0), 6.0, 6.0)

        p.setBrush(QColor("#ffffff"))
        p.setPen(Qt.PenStyle.NoPen)

        if self._kind == "play":
            s = r * 0.44
            tri = QPainterPath()
            tri.moveTo(cx - s * 0.60, cy - s)
            tri.lineTo(cx + s * 1.12, cy)
            tri.lineTo(cx - s * 0.60, cy + s)
            tri.closeSubpath()
            p.drawPath(tri)
        elif self._kind == "pause":
            bw = r * 0.25
            bh = r * 0.84
            gap = r * 0.16
            p.drawRoundedRect(QRectF(cx - gap - bw, cy - bh * 0.5, bw, bh), 1.4, 1.4)
            p.drawRoundedRect(QRectF(cx + gap, cy - bh * 0.5, bw, bh), 1.4, 1.4)
        elif self._kind == "prev":
            s = r * 0.37
            p.drawRoundedRect(QRectF(cx - s * 1.30, cy - s, s * 0.34, s * 2.0), 1.0, 1.0)
            tri = QPainterPath()
            tri.moveTo(cx - s * 0.78, cy)
            tri.lineTo(cx + s * 0.92, cy - s)
            tri.lineTo(cx + s * 0.92, cy + s)
            tri.closeSubpath()
            p.drawPath(tri)
        elif self._kind == "next":
            s = r * 0.37
            p.drawRoundedRect(QRectF(cx + s * 0.96, cy - s, s * 0.34, s * 2.0), 1.0, 1.0)
            tri = QPainterPath()
            tri.moveTo(cx + s * 0.78, cy)
            tri.lineTo(cx - s * 0.92, cy - s)
            tri.lineTo(cx - s * 0.92, cy + s)
            tri.closeSubpath()
            p.drawPath(tri)
        elif self._kind in ("vol_high", "vol_low", "vol_mute"):
            s = r * 0.36
            body = QPainterPath()
            body.moveTo(cx - s * 1.3, cy - s * 0.45)
            body.lineTo(cx - s * 0.55, cy - s * 0.45)
            body.lineTo(cx + s * 0.25, cy - s * 1.15)
            body.lineTo(cx + s * 0.25, cy + s * 1.15)
            body.lineTo(cx - s * 0.55, cy + s * 0.45)
            body.lineTo(cx - s * 1.3, cy + s * 0.45)
            body.closeSubpath()
            p.drawPath(body)
            p.setBrush(Qt.BrushStyle.NoBrush)
            if self._kind == "vol_mute":
                p.setPen(QPen(ACCENT_BLUE_LIGHT, 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(QPointF(cx + s * 0.65, cy - s * 0.55), QPointF(cx + s * 1.45, cy + s * 0.55))
                p.drawLine(QPointF(cx + s * 1.45, cy - s * 0.55), QPointF(cx + s * 0.65, cy + s * 0.55))
            else:
                p.setPen(QPen(QColor("#ffffff"), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                arc1 = QRectF(cx + s * 0.1, cy - s * 0.65, s * 0.95, s * 1.3)
                p.drawArc(arc1, -55 * 16, 110 * 16)
                if self._kind == "vol_high":
                    arc2 = QRectF(cx + s * 0.2, cy - s * 1.05, s * 1.4, s * 2.1)
                    p.drawArc(arc2, -55 * 16, 110 * 16)
        elif self._kind == "win_min":
            p.setPen(QPen(QColor("#ffffff"), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(cx - 5.2, cy + 1.0), QPointF(cx + 5.2, cy + 1.0))
        elif self._kind == "win_max":
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor("#ffffff"), 1.4))
            p.drawRoundedRect(QRectF(cx - 5.0, cy - 5.0, 10.0, 10.0), 1.5, 1.5)
        elif self._kind == "win_restore":
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor("#ffffff"), 1.35))
            p.drawRoundedRect(QRectF(cx - 5.3, cy - 3.0, 8.0, 8.0), 1.3, 1.3)
            p.drawLine(QPointF(cx - 2.3, cy - 5.3), QPointF(cx + 5.3, cy - 5.3))
            p.drawLine(QPointF(cx + 5.3, cy - 5.3), QPointF(cx + 5.3, cy + 2.3))
        elif self._kind == "win_close":
            p.setPen(QPen(QColor("#ffffff"), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(cx - 4.6, cy - 4.6), QPointF(cx + 4.6, cy + 4.6))
            p.drawLine(QPointF(cx + 4.6, cy - 4.6), QPointF(cx - 4.6, cy + 4.6))
        elif self._kind == "mini":
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor("#ffffff"), 1.35))
            p.drawRoundedRect(QRectF(cx - 6.0, cy - 4.8, 12.0, 9.6), 1.8, 1.8)
            p.setBrush(ACCENT_BLUE)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(cx - 0.5, cy - 0.4, 5.0, 3.8), 1.0, 1.0)
        elif self._kind == "expand":
            p.setPen(QPen(QColor("#ffffff"), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(cx - 4.4, cy + 4.4), QPointF(cx + 4.4, cy - 4.4))
            p.drawLine(QPointF(cx + 0.5, cy - 4.4), QPointF(cx + 4.4, cy - 4.4))
            p.drawLine(QPointF(cx + 4.4, cy - 0.5), QPointF(cx + 4.4, cy - 4.4))
            p.drawLine(QPointF(cx - 4.4, cy + 0.5), QPointF(cx - 4.4, cy + 4.4))
            p.drawLine(QPointF(cx - 0.5, cy + 4.4), QPointF(cx - 4.4, cy + 4.4))
        elif self._kind == "pin":
            col = ACCENT_BLUE_LIGHT if self._active else QColor("#ffffff")
            p.setPen(QPen(col, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(col if self._active else Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(cx, cy - 2.6), 3.0, 3.0)
            p.drawLine(QPointF(cx, cy + 0.4), QPointF(cx, cy + 6.0))
        elif self._kind == "switch_bg":
            # Minimalist flat picture frame icon with cobalt-blue sun dot
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor("#ffffff"), 1.3))
            p.drawRoundedRect(QRectF(cx - 5.6, cy - 4.4, 11.2, 8.8), 1.6, 1.6)
            mtn = QPainterPath()
            mtn.moveTo(cx - 4.2, cy + 3.2)
            mtn.lineTo(cx - 1.2, cy - 0.6)
            mtn.lineTo(cx + 1.0, cy + 1.8)
            mtn.lineTo(cx + 2.6, cy + 0.2)
            mtn.lineTo(cx + 4.4, cy + 3.2)
            mtn.closeSubpath()
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#ffffff"))
            p.drawPath(mtn)
            p.setBrush(ACCENT_BLUE_LIGHT)
            p.drawEllipse(QPointF(cx + 2.6, cy - 2.0), 1.35, 1.35)


class FullBleedBackgroundWidget(QWidget):
    """Edge-to-edge full-window song background with flat minimalist black veil & crisp blue beat hairline."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._old_pixmap = QPixmap()
        self._new_pixmap = QPixmap()
        self._fade = 1.0
        self._blur_strength = 0
        self._dim_percent = 28
        self._current_path = ""
        self._pulse = 0.0
        self._is_downbeat = False
        self._is_nc = False
        self._is_mini = False

        self._fade_timer = QTimer(self)
        self._fade_timer.setInterval(16)
        self._fade_timer.timeout.connect(self._step_fade)

    def set_blur_strength(self, strength: int) -> None:
        val = max(0, min(40, int(strength)))
        if val != self._blur_strength:
            self._blur_strength = val
            if self._current_path:
                self.set_background_path(self._current_path, force=True)

    def set_dim_percent(self, dim: int) -> None:
        self._dim_percent = max(0, min(75, int(dim)))
        self.update()

    def set_mini_mode(self, is_mini: bool) -> None:
        self._is_mini = is_mini
        self.update()

    def set_beat_pulse(self, pulse: float, is_downbeat: bool, is_nc: bool = False) -> None:
        self._pulse = max(0.0, min(1.0, pulse))
        self._is_downbeat = is_downbeat
        self._is_nc = is_nc
        self.update()

    def set_background_path(self, path: str, force: bool = False) -> None:
        if not force and path == self._current_path:
            return
        self._current_path = path
        self._old_pixmap = self._new_pixmap
        self._new_pixmap = make_backdrop_pixmap(path, self._blur_strength) if path else QPixmap()
        self._fade = 0.0
        self._fade_timer.start()
        self.update()

    def _step_fade(self) -> None:
        self._fade = min(1.0, self._fade + 0.08)
        if self._fade >= 1.0:
            self._fade_timer.stop()
            self._old_pixmap = QPixmap()
        self.update()

    @staticmethod
    def _draw_cover(painter: QPainter, rect: QRect, pm: QPixmap, opacity: float) -> None:
        if pm.isNull() or opacity <= 0.0:
            return
        painter.save()
        painter.setOpacity(opacity)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        rw, rh = rect.width(), rect.height()
        pw, ph = pm.width(), pm.height()
        if pw > 0 and ph > 0:
            scale = max(rw / pw, rh / ph)
            tw = int(round(pw * scale))
            th = int(round(ph * scale))
            x = (rw - tw) // 2
            y = (rh - th) // 2
            painter.drawPixmap(QRect(x, y, tw, th), pm)
        painter.restore()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = self.rect()

        # Pure flat matte obsidian-black base (no gradients!)
        painter.fillRect(r, BG_BLACK)

        has_art = not self._new_pixmap.isNull() or not self._old_pixmap.isNull()
        if has_art:
            if not self._old_pixmap.isNull() and self._fade < 1.0:
                self._draw_cover(painter, r, self._old_pixmap, 1.0 - self._fade)
            if not self._new_pixmap.isNull():
                self._draw_cover(painter, r, self._new_pixmap, self._fade)
        else:
            # Minimalist thin blue geometric ring when no background artwork exists
            cx, cy = r.width() * 0.62, r.height() * 0.44
            ring_r = min(r.width(), r.height()) * 0.20
            painter.setPen(QPen(QColor(47, 140, 255, 85), 2.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), ring_r, ring_r)

        # Clean flat uniform black contrast veil (no multi-stop gradient!)
        dim_a = int(self._dim_percent * 2.55)
        veil_alpha = min(195, dim_a + (82 if self._is_mini else 24))
        painter.fillRect(r, QColor(6, 8, 12, veil_alpha))

        # Minimalist crisp 2px solid blue beat indicator line along top edge
        if self._pulse > 0.05:
            line_col = QColor(ACCENT_BLUE_LIGHT if self._is_downbeat else ACCENT_BLUE)
            line_col.setAlpha(int(220 * self._pulse))
            painter.fillRect(QRect(0, 0, r.width(), 2), line_col)

        # Clean 1px solid frame border
        frame_col = QColor(47, 140, 255, 130) if self._is_nc else QColor(255, 255, 255, 32)
        painter.setPen(QPen(frame_col, 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(QRectF(0.5, 0.5, r.width() - 1.0, r.height() - 1.0))


class LiveBpmHudWidget(QWidget):
    """Minimalist flat Blue & Black live BPM HUD with crisp beat ring and measure dots (zero gradients)."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._snapshot = BpmSnapshot()
        self._is_playing = False
        self._playback_rate = 1.0
        self._is_nc = False
        self._nc_busy = False
        self._lang = "zh_TW"
        self.setMinimumHeight(82)
        self.setMaximumHeight(88)

    def set_language(self, lang: str) -> None:
        self._lang = lang
        self.update()

    def update_state(
        self,
        snapshot: BpmSnapshot,
        is_playing: bool,
        playback_rate: float,
        is_nc: bool = False,
        nc_busy: bool = False,
    ) -> None:
        self._snapshot = snapshot
        self._is_playing = is_playing
        self._playback_rate = playback_rate
        self._is_nc = is_nc
        self._nc_busy = nc_busy
        self.update()

    def pulse_strength(self) -> Tuple[float, bool]:
        if not self._is_playing or not self._snapshot.has_bpm:
            return 0.0, False
        p = math.exp(-self._snapshot.beat_phase * 5.2)
        return p, (self._snapshot.beat_in_measure == 0)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(1, 1, self.width() - 2, self.height() - 2)
        radius = 12.0

        # Flat matte translucent black card (zero gradients!)
        painter.setBrush(QColor(8, 10, 15, 178))
        border_c = ACCENT_BLUE if self._is_nc else QColor(255, 255, 255, 28)
        painter.setPen(QPen(border_c, 1.0))
        painter.drawRoundedRect(rect, radius, radius)

        snap = self._snapshot
        pulse, is_downbeat = self.pulse_strength()

        # Left crisp hollow minimalist beat ring
        cx = rect.left() + 42.0
        cy = rect.center().y()
        ring_r = 17.0 + pulse * (4.5 if is_downbeat else 2.5)
        ring_col = ACCENT_BLUE_LIGHT if is_downbeat else ACCENT_BLUE

        painter.setPen(QPen(ring_col if snap.has_bpm else TEXT_MUTED, 2.2))
        fill_c = QColor(ACCENT_BLUE)
        fill_c.setAlpha(int(24 + 95 * pulse) if snap.has_bpm else 14)
        painter.setBrush(fill_c)
        painter.drawEllipse(QPointF(cx, cy), ring_r, ring_r)

        painter.setPen(TEXT_PRIMARY)
        beat_font = QFont("Segoe UI", 11, QFont.Weight.Bold)
        painter.setFont(beat_font)
        beat_label = str(snap.beat_in_measure + 1) if (snap.has_bpm and self._is_playing) else "♪"
        painter.drawText(QRectF(cx - 18, cy - 18, 36, 36), Qt.AlignmentFlag.AlignCenter, beat_label)

        # Current BPM hero readout
        text_x = rect.left() + 78.0
        bpm_str = format_bpm(snap.effective_bpm) if snap.has_bpm else "---"
        bpm_font = QFont("Segoe UI", 25, QFont.Weight.Bold)
        painter.setFont(bpm_font)
        fm_bpm = QFontMetrics(bpm_font)
        bpm_w = fm_bpm.horizontalAdvance(bpm_str)

        painter.setPen(TEXT_PRIMARY if snap.has_bpm else TEXT_MUTED)
        painter.drawText(
            QRectF(text_x, rect.top() + 6, bpm_w + 10, 38),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            bpm_str,
        )

        # Flat blue BPM unit
        unit_font = QFont("Segoe UI", 10, QFont.Weight.Bold)
        painter.setFont(unit_font)
        painter.setPen(ACCENT_BLUE_HOVER if snap.has_bpm else TEXT_MUTED)
        painter.drawText(
            QRectF(text_x + bpm_w + 8, rect.top() + 15, 48, 24),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            "BPM",
        )

        # Flat solid blue NC pill when Nightcore is active
        if self._is_nc:
            nc_rect = QRectF(text_x + bpm_w + 50, rect.top() + 17, 46, 19)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(ACCENT_BLUE)
            painter.drawRoundedRect(nc_rect, 5.0, 5.0)
            nf = QFont("Segoe UI", 8, QFont.Weight.Bold)
            painter.setFont(nf)
            painter.setPen(QColor("#ffffff"))
            painter.drawText(nc_rect, Qt.AlignmentFlag.AlignCenter, "NC ↑")

        # Localized subtitle info
        sub_parts: List[str] = []
        if self._nc_busy:
            sub_parts.append(tr(self._lang, "bpm_nc_preparing"))
        elif snap.has_bpm:
            if snap.is_variable:
                sub_parts.append(
                    tr(self._lang, "bpm_variable", min=format_bpm(snap.min_bpm), max=format_bpm(snap.max_bpm))
                )
                sub_parts.append(tr(self._lang, "bpm_segment", idx=snap.segment_index, cnt=snap.segment_count))
            else:
                sub_parts.append(tr(self._lang, "bpm_steady", meter=snap.meter))
            if self._is_nc:
                sub_parts.append(tr(self._lang, "bpm_nc_note", base=format_bpm(snap.base_bpm)))
            elif abs(self._playback_rate - 1.0) >= 0.01:
                sub_parts.append(
                    tr(self._lang, "bpm_speed_note", base=format_bpm(snap.base_bpm), rate=self._playback_rate)
                )
        else:
            sub_parts.append(tr(self._lang, "bpm_no_data"))

        sub_font = QFont("Microsoft JhengHei UI", 9)
        painter.setFont(sub_font)
        painter.setPen(TEXT_SECONDARY)
        sub_max_w = max(40.0, rect.width() - text_x - 16)
        sub_elided = QFontMetrics(sub_font).elidedText(
            "  ·  ".join(sub_parts), Qt.TextElideMode.ElideRight, int(sub_max_w)
        )
        painter.drawText(
            QRectF(text_x, rect.top() + 46, sub_max_w, 26),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            sub_elided,
        )

        # Minimalist measure dots on right (skip if overlapping BPM readout on narrow windows)
        if snap.has_bpm and rect.width() > 300:
            dots = min(max(1, snap.meter), 8)
            dot_spacing = 14.0
            start_x = rect.right() - 20.0 - (dots - 1) * dot_spacing
            bpm_right_edge = text_x + bpm_w + (104.0 if self._is_nc else 58.0)
            if start_x > bpm_right_edge + 10.0:
                dot_y = rect.top() + 27.0
                active_dot = snap.beat_in_measure % dots
                for i in range(dots):
                    dx = start_x + i * dot_spacing
                    is_active = self._is_playing and (i == active_dot)
                    if is_active:
                        c = ACCENT_BLUE_LIGHT if i == 0 else ACCENT_BLUE
                        r_dot = 4.4 + pulse * 1.4
                        painter.setBrush(c)
                    else:
                        painter.setBrush(QColor(255, 255, 255, 58 if i == 0 else 28))
                        r_dot = 3.5 if i == 0 else 3.0
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.drawEllipse(QPointF(dx, dot_y), r_dot, r_dot)


class MiniBpmPillWidget(QWidget):
    """Minimalist flat Blue & Black live BPM pill for compact mini-player mode."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._snapshot = BpmSnapshot()
        self._is_playing = False
        self._is_nc = False
        self._source = ""
        self.setFixedHeight(24)
        self.setMinimumWidth(112)

    def set_source(self, source: str) -> None:
        self._source = source
        self.update()

    def update_state(self, snapshot: BpmSnapshot, is_playing: bool, is_nc: bool = False) -> None:
        self._snapshot = snapshot
        self._is_playing = is_playing
        self._is_nc = is_nc
        bpm_txt = format_bpm(snapshot.effective_bpm) if snapshot.has_bpm else "---"
        suffix = " BPM · NC" if is_nc else " BPM"
        needed = max(112, QFontMetrics(QFont("Segoe UI", 9, QFont.Weight.Bold)).horizontalAdvance(f"{bpm_txt}{suffix}") + 36)
        if abs(self.minimumWidth() - needed) >= 4:
            self.setMinimumWidth(needed)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)

        p.setBrush(QColor(8, 10, 15, 190))
        p.setPen(QPen(ACCENT_BLUE if self._is_nc else QColor(255, 255, 255, 40), 1.0))
        p.drawRoundedRect(r, 6.0, 6.0)

        pulse = 0.0
        if self._is_playing and self._snapshot.has_bpm:
            pulse = math.exp(-self._snapshot.beat_phase * 5.2)

        dot_c = ACCENT_BLUE_LIGHT if self._snapshot.beat_in_measure == 0 else ACCENT_BLUE
        dot_r = 3.5 + pulse * 1.8
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(dot_c if self._snapshot.has_bpm else TEXT_MUTED)
        p.drawEllipse(QPointF(13.0, r.center().y()), dot_r, dot_r)

        bpm_txt = format_bpm(self._snapshot.effective_bpm) if self._snapshot.has_bpm else "---"
        suffix = " BPM · NC" if self._is_nc else " BPM"
        f = QFont("Segoe UI", 8.8, QFont.Weight.Bold)
        p.setFont(f)
        p.setPen(TEXT_PRIMARY)
        p.drawText(
            QRectF(23.0, 0.0, r.width() - 29.0, r.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            f"{bpm_txt}{suffix}",
        )


class BpmSeekBarWidget(QWidget):
    """Minimalist flat solid-blue seekbar with crisp BPM change tick markers (zero gradients)."""

    seekRequested = Signal(int)

    def __init__(self, compact: bool = False, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._compact = compact
        self._duration_ms = 0
        self._position_ms = 0
        self._markers: List[Tuple[float, float]] = []
        self._dragging = False
        self._hover_x = -1.0
        self._nc_mode = False
        self._playback_rate = 1.0
        self.setFixedHeight(16 if compact else 24)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_nc_mode(self, nc: bool) -> None:
        if self._nc_mode != nc:
            self._nc_mode = nc
            self.update()

    def set_playback_rate(self, rate: float) -> None:
        r = rate if (math.isfinite(rate) and rate > 0) else 1.0
        if abs(self._playback_rate - r) >= 0.005:
            self._playback_rate = r
            self.update()

    def set_duration(self, duration_ms: int) -> None:
        self._duration_ms = max(0, int(duration_ms))
        self.update()

    def set_position(self, position_ms: int) -> None:
        if not self._dragging:
            self._position_ms = max(0, int(position_ms))
            self.update()

    def set_bpm_markers(self, markers: List[Tuple[float, float]]) -> None:
        self._markers = list(markers)
        self.update()

    def _x_to_ms(self, x: float) -> int:
        pad = 4.0 if self._compact else 8.0
        usable = max(1.0, self.width() - pad * 2)
        ratio = max(0.0, min(1.0, (x - pad) / usable))
        return int(round(ratio * self._duration_ms))

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._duration_ms > 0:
            self._dragging = True
            self._position_ms = self._x_to_ms(event.position().x())
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        x = event.position().x()
        self._hover_x = x
        if self._duration_ms > 0:
            hover_ms = self._x_to_ms(x)
            if self._dragging:
                self._position_ms = hover_ms
            bpm_hint = ""
            if self._markers:
                cur_bpm = self._markers[0][1]
                for off, b in self._markers:
                    if hover_ms >= off:
                        cur_bpm = b
                    else:
                        break
                rate = 1.5 if self._nc_mode else self._playback_rate
                cur_bpm *= rate
                bpm_hint = f" · {format_bpm(cur_bpm)} BPM"
            QToolTip.showText(event.globalPosition().toPoint(), f"{format_time_ms(hover_ms)}{bpm_hint}", self)
        self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._dragging and event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            ms = self._x_to_ms(event.position().x())
            self._position_ms = ms
            self.seekRequested.emit(ms)
            self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover_x = -1.0
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        pad = 4.0 if self._compact else 8.0
        base_h = 3.0 if self._compact else 4.0
        hover_h = 4.6 if self._compact else 5.6
        bar_h = hover_h if (self._hover_x >= 0 or self._dragging) else base_h
        cy = self.height() * 0.5
        track = QRectF(pad, cy - bar_h * 0.5, max(1.0, self.width() - pad * 2), bar_h)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 42))
        painter.drawRoundedRect(track, bar_h * 0.5, bar_h * 0.5)

        if self._duration_ms <= 0:
            return

        if len(self._markers) > 1 and not self._compact:
            painter.setPen(QPen(ACCENT_BLUE_LIGHT, 1.5))
            for off_ms, _ in self._markers[1:]:
                if 0 < off_ms < self._duration_ms:
                    mx = pad + (off_ms / self._duration_ms) * track.width()
                    painter.drawLine(QPointF(mx, cy - 5.5), QPointF(mx, cy + 5.5))

        ratio = max(0.0, min(1.0, self._position_ms / self._duration_ms))
        fill_w = ratio * track.width()
        if fill_w > 0.5:
            fill_rect = QRectF(track.left(), track.top(), fill_w, track.height())
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(ACCENT_BLUE_HOVER if self._nc_mode else ACCENT_BLUE)
            painter.drawRoundedRect(fill_rect, bar_h * 0.5, bar_h * 0.5)

        if not self._compact or self._hover_x >= 0 or self._dragging:
            knob_x = track.left() + fill_w
            knob_r = (4.8 if self._compact else 6.4) if (self._hover_x >= 0 or self._dragging) else 4.8
            painter.setBrush(QColor("#ffffff"))
            painter.setPen(QPen(ACCENT_BLUE, 1.8))
            painter.drawEllipse(QPointF(knob_x, cy), knob_r, knob_r)


class SongListModel(QAbstractListModel):
    """Fast virtualized list model handling 20,000+ osu! songs effortlessly."""

    SONG_ROLE = Qt.ItemDataRole.UserRole + 1
    IS_PLAYING_ROLE = Qt.ItemDataRole.UserRole + 2

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._songs: List[SongItem] = []
        self._active_uid: str = ""

    def set_songs(self, songs: List[SongItem]) -> None:
        self.beginResetModel()
        self._songs = list(songs)
        self.endResetModel()

    def set_active_uid(self, uid: str) -> None:
        old_uid = self._active_uid
        self._active_uid = uid
        for idx, s in enumerate(self._songs):
            if s.uid == old_uid or s.uid == uid:
                mi = self.index(idx, 0)
                self.dataChanged.emit(mi, mi, [self.IS_PLAYING_ROLE])

    def song_at(self, row: int) -> Optional[SongItem]:
        if 0 <= row < len(self._songs):
            return self._songs[row]
        return None

    def find_row_by_uid(self, uid: str) -> int:
        for i, s in enumerate(self._songs):
            if s.uid == uid:
                return i
        return -1

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        if parent.isValid():
            return 0
        return len(self._songs)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):  # noqa: N802
        if not index.isValid():
            return None
        row = index.row()
        if row < 0 or row >= len(self._songs):
            return None
        song = self._songs[row]
        if role == self.SONG_ROLE:
            return song
        if role == self.IS_PLAYING_ROLE:
            return song.uid == self._active_uid
        if role == Qt.ItemDataRole.DisplayRole:
            return song.display_title
        return None


class SongItemDelegate(QStyledItemDelegate):
    """Minimalist flat Blue & Black song row displaying original Unicode title, artist, BPM, source tag, and duration."""

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:  # noqa: N802
        return QSize(option.rect.width(), 62)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:  # noqa: N802
        song: Optional[SongItem] = index.data(SongListModel.SONG_ROLE)
        if song is None:
            return
        is_active = bool(index.data(SongListModel.IS_PLAYING_ROLE))
        is_selected = bool(option.state & QStyle.StateFlag.State_Selected)
        is_hover = bool(option.state & QStyle.StateFlag.State_MouseOver)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        r = QRectF(option.rect).adjusted(4, 3, -4, -3)

        if is_active:
            bg = QColor(47, 140, 255, 42)
            border = ACCENT_BLUE
        elif is_selected:
            bg = QColor(255, 255, 255, 24)
            border = QColor(255, 255, 255, 52)
        elif is_hover:
            bg = QColor(47, 140, 255, 20)
            border = QColor(47, 140, 255, 72)
        else:
            bg = QColor(8, 10, 15, 115)
            border = QColor(255, 255, 255, 14)

        painter.setBrush(bg)
        painter.setPen(QPen(border, 1.0))
        painter.drawRoundedRect(r, 8.0, 8.0)

        if is_active:
            bar = QRectF(r.left() + 1.5, r.top() + 8, 3.0, r.height() - 16)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(ACCENT_BLUE)
            painter.drawRoundedRect(bar, 1.5, 1.5)

        right_col_w = 104.0
        left_x = r.left() + 13.0
        text_w = max(60.0, r.width() - right_col_w - 20.0)

        title_font = QFont("Microsoft JhengHei UI", 10, QFont.Weight.DemiBold)
        painter.setFont(title_font)
        fm_title = QFontMetrics(title_font)
        title_elided = fm_title.elidedText(song.display_title, Qt.TextElideMode.ElideRight, int(text_w))
        painter.setPen(ACCENT_BLUE_LIGHT if is_active else TEXT_PRIMARY)
        painter.drawText(
            QRectF(left_x, r.top() + 7, text_w, 22),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            title_elided,
        )

        artist_line = song.display_artist
        if song.creator:
            artist_line = f"{artist_line}  ·  {song.creator}"
        sub_font = QFont("Microsoft JhengHei UI", 8.5)
        painter.setFont(sub_font)
        fm_sub = QFontMetrics(sub_font)
        artist_elided = fm_sub.elidedText(artist_line, Qt.TextElideMode.ElideRight, int(text_w))
        painter.setPen(TEXT_SECONDARY)
        painter.drawText(
            QRectF(left_x, r.top() + 31, text_w, 19),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            artist_elided,
        )

        # Minimalist monochrome blue/slate source tag
        badge_text = "lazer" if song.source == "lazer" else "stable"
        badge_col = ACCENT_BLUE_HOVER if song.source == "lazer" else TEXT_SECONDARY
        badge_rect = QRectF(r.right() - 49, r.top() + 8, 42, 17)
        bg_b = QColor(47, 140, 255, 32) if song.source == "lazer" else QColor(255, 255, 255, 14)
        border_b = QColor(47, 140, 255, 140) if song.source == "lazer" else QColor(255, 255, 255, 38)
        painter.setPen(QPen(border_b, 0.9))
        painter.setBrush(bg_b)
        painter.drawRoundedRect(badge_rect, 4.5, 4.5)
        bf = QFont("Segoe UI", 7.5, QFont.Weight.DemiBold)
        painter.setFont(bf)
        painter.setPen(badge_col)
        painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, badge_text)

        bpm_txt = song.bpm_summary_text()
        dur_txt = format_time_ms(song.length_ms) if song.length_ms > 0 else "--:--"
        meta_right = f"{bpm_txt} BPM" if bpm_txt != "—" else dur_txt
        rf = QFont("Segoe UI", 8.5, QFont.Weight.Medium)
        painter.setFont(rf)
        painter.setPen(TEXT_SECONDARY)
        painter.drawText(
            QRectF(r.right() - right_col_w - 6, r.top() + 31, right_col_w, 19),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
            meta_right,
        )

        if bpm_txt != "—" and song.length_ms > 0:
            df = QFont("Segoe UI", 8)
            painter.setFont(df)
            painter.setPen(TEXT_MUTED)
            painter.drawText(
                QRectF(r.right() - right_col_w - 6, r.top() + 8, right_col_w - 52, 17),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                dur_txt,
            )

        painter.restore()
