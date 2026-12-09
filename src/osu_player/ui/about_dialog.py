"""Tabbed About Dialog (About / Credits / License) in minimalist Blue & Black two-tone style."""
from __future__ import annotations

import os
import sys
from typing import Callable, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..i18n import normalize_lang, tr
from ..updater import UpdateCheckResult
from .update_dialog import UpdateCheckRunner, UpdateDialog

APP_DISPLAY_NAME = "osu! Music Player"
APP_AUTHOR = "Fable225"
APP_AUTHOR_URL = "https://github.com/Fable225"
APP_ORG = "Alignment Lab"

_LICENSE_TEXT = """MIT License

Copyright (c) 2026 Fable225 @ Alignment Lab

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

--------------------------------------------------------------
Third-Party Components
--------------------------------------------------------------
- PySide6 / Qt 6 — Licensed under LGPL-3.0
- FFmpeg (libavcodec, libavformat, libavutil, libswresample) — LGPL-2.1+
- Realm (.NET) — Licensed under Apache-2.0
- Pillow (PIL) — Licensed under MIT-CMU
- osu! is a trademark of ppy Pty Ltd. This project is an independent local music player and is not affiliated with ppy Pty Ltd.
"""


def _resolve_asset(filename: str) -> str:
    candidates = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            candidates.append(os.path.join(meipass, "assets", filename))
        exe_dir = os.path.dirname(sys.executable)
        candidates.append(os.path.join(exe_dir, "assets", filename))
        candidates.append(os.path.join(exe_dir, "_internal", "assets", filename))
    pkg_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    candidates.append(os.path.join(pkg_root, "assets", filename))
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return ""


def _load_scaled_pixmap(path: str, max_w: int, max_h: int, dpr: float = 2.0) -> QPixmap:
    if not path or not os.path.isfile(path):
        return QPixmap()
    pm = QPixmap(path)
    if pm.isNull():
        return QPixmap()
    scaled = pm.scaled(
        int(round(max_w * dpr)),
        int(round(max_h * dpr)),
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    scaled.setDevicePixelRatio(dpr)
    return scaled


class AboutDialog(QDialog):
    """OpenTabletDriver-inspired tabbed About dialog in flat Blue & Black minimalist style."""

    updateFound = Signal(object)
    updateSkipped = Signal(str)

    def __init__(
        self,
        lang: str = "zh_TW",
        parent: Optional[QWidget] = None,
        check_fn: Optional[Callable[[], UpdateCheckResult]] = None,
        open_update_dialog: bool = True,
    ) -> None:
        super().__init__(parent)
        self._lang = normalize_lang(lang)
        self._check_fn = check_fn
        self._open_update_dialog = open_update_dialog
        self._update_runner = UpdateCheckRunner(self)
        self._update_runner.finished.connect(self._on_update_check_finished)

        self.setWindowTitle(tr(self._lang, "about_window_title"))
        self.setModal(True)
        self.setFixedSize(556, 484)

        ico_path = _resolve_asset("app_icon.ico")
        if ico_path:
            self.setWindowIcon(QIcon(ico_path))

        self.setStyleSheet("""
            QDialog {
                background-color: #090c12;
                color: #f2f5fa;
                font-family: "Microsoft JhengHei UI", "Yu Gothic UI", "Segoe UI", sans-serif;
            }
            QTabWidget::pane {
                border: 1px solid #1e293d;
                border-radius: 0px 8px 8px 8px;
                background-color: #0d111a;
                top: -1px;
            }
            QTabBar::tab {
                background-color: #090c12;
                color: #8c98ad;
                border: 1px solid #1e293d;
                border-bottom: none;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                padding: 7px 16px;
                margin-right: 3px;
                font-size: 12px;
                font-weight: 600;
            }
            QTabBar::tab:hover {
                color: #f2f5fa;
                background-color: #121826;
            }
            QTabBar::tab:selected {
                background-color: #0d111a;
                color: #ffffff;
                border-color: #2f8cff;
                border-bottom: 2px solid #0d111a;
            }
            QLabel#aboutAppName {
                color: #ffffff;
                font-size: 22px;
                font-weight: 800;
                letter-spacing: 0.3px;
            }
            QLabel#aboutVersion {
                color: #4da3ff;
                font-size: 13px;
                font-weight: 700;
            }
            QLabel#aboutTagline {
                color: #c8d2e3;
                font-size: 12.5px;
            }
            QLabel#aboutLink {
                color: #c8d2e3;
                font-size: 12.5px;
            }
            QLabel#aboutOrg {
                color: #9ca7ba;
                font-size: 12px;
                font-weight: 600;
            }
            QFrame#orgLogoBadge {
                background-color: #f4f6fa;
                border: 1px solid #24324a;
                border-radius: 10px;
            }
            QFrame#creditCard {
                background-color: #101520;
                border: 1px solid #1e293d;
                border-radius: 10px;
            }
            QLabel#sectionTitle {
                color: #4da3ff;
                font-size: 12.5px;
                font-weight: 700;
            }
            QLabel#creditPrimary {
                color: #ffffff;
                font-size: 14px;
                font-weight: 700;
            }
            QLabel#creditSub {
                color: #9ca7ba;
                font-size: 11.5px;
            }
            QLabel#creditItem {
                color: #dce4f2;
                font-size: 11.5px;
            }
            QPlainTextEdit#licenseBox {
                background-color: #080a0f;
                border: 1px solid #1e293d;
                border-radius: 8px;
                padding: 10px;
                color: #c8d2e3;
                font-family: "Consolas", "Courier New", monospace;
                font-size: 11px;
            }
            QScrollBar:vertical {
                background: transparent;
                width: 6px;
                margin: 2px;
            }
            QScrollBar::handle:vertical {
                background: rgba(255, 255, 255, 42);
                border-radius: 3px;
                min-height: 24px;
            }
            QScrollBar::handle:vertical:hover {
                background: #2f8cff;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
            QPushButton#checkUpdateBtn {
                background-color: #101929;
                border: 1px solid #29456b;
                border-radius: 7px;
                padding: 6px 14px;
                color: #8cc4ff;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton#checkUpdateBtn:hover {
                background-color: #2f8cff;
                border-color: #4da3ff;
                color: #ffffff;
            }
            QPushButton#checkUpdateBtn:disabled {
                background-color: #121722;
                border-color: #1e293d;
                color: #6b7891;
            }
            QLabel#updateStatus {
                color: #9ca7ba;
                font-size: 11.5px;
                font-weight: 600;
            }
            QPushButton#closeBtn {
                background-color: #161e2e;
                border: 1px solid #293852;
                border-radius: 7px;
                padding: 6px 20px;
                color: #e8eef8;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton#closeBtn:hover {
                background-color: #2f8cff;
                border-color: #4da3ff;
                color: #ffffff;
            }
        """)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        self.tabs = QTabWidget(self)
        self.tabs.addTab(self._build_about_tab(), tr(self._lang, "about_tab_about"))
        self.tabs.addTab(self._build_credits_tab(), tr(self._lang, "about_tab_credits"))
        self.tabs.addTab(self._build_license_tab(), tr(self._lang, "about_tab_license"))
        root.addWidget(self.tabs, 1)

        footer = QHBoxLayout()
        footer.setSpacing(10)

        self.btn_check_update = QPushButton(tr(self._lang, "about_btn_check_update"))
        self.btn_check_update.setObjectName("checkUpdateBtn")
        self.btn_check_update.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_check_update.clicked.connect(self.start_update_check)
        footer.addWidget(self.btn_check_update)

        self.lbl_update_status = QLabel("")
        self.lbl_update_status.setObjectName("updateStatus")
        footer.addWidget(self.lbl_update_status, 1)

        self.btn_close = QPushButton(tr(self._lang, "about_close"))
        self.btn_close.setObjectName("closeBtn")
        self.btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_close.clicked.connect(self.accept)
        footer.addWidget(self.btn_close)
        root.addLayout(footer)

    def start_update_check(self) -> None:
        if self._update_runner.is_running:
            return
        L = self._lang
        self.btn_check_update.setEnabled(False)
        self.lbl_update_status.setStyleSheet("color: #9ca7ba; font-size: 11.5px; font-weight: 600;")
        self.lbl_update_status.setText(tr(L, "about_update_checking"))
        self._update_runner.start(current_version=__version__, check_fn=self._check_fn)

    def _on_update_check_finished(self, res: UpdateCheckResult) -> None:
        L = self._lang
        self.btn_check_update.setEnabled(True)
        if res.status == "update_available":
            self.lbl_update_status.setStyleSheet("color: #4da3ff; font-size: 11.5px; font-weight: 700;")
            self.lbl_update_status.setText(tr(L, "about_update_found", ver=res.latest_version))
            self.updateFound.emit(res)
            if self._open_update_dialog and self.isVisible():
                dlg = UpdateDialog(res, self._lang, self)
                dlg.exec()
                if dlg.action == "skip":
                    self.updateSkipped.emit(res.latest_version)
        elif res.status == "up_to_date":
            self.lbl_update_status.setStyleSheet("color: #4da3ff; font-size: 11.5px; font-weight: 600;")
            self.lbl_update_status.setText(tr(L, "about_update_latest", ver=res.current_version))
        else:
            self.lbl_update_status.setStyleSheet("color: #e06c75; font-size: 11.5px; font-weight: 600;")
            self.lbl_update_status.setText(tr(L, "about_update_error"))

    def done(self, result: int) -> None:
        self._update_runner.cancel()
        super().done(result)

    def _build_about_tab(self) -> QWidget:
        L = self._lang
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(24, 20, 24, 18)
        lay.setSpacing(7)

        lay.addStretch(1)

        # Centered App Icon
        self.lbl_app_icon = QLabel()
        self.lbl_app_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        app_pm = _load_scaled_pixmap(_resolve_asset("app_icon.png"), 108, 108)
        if not app_pm.isNull():
            self.lbl_app_icon.setPixmap(app_pm)
        lay.addWidget(self.lbl_app_icon)

        lay.addSpacing(4)

        # Centered App Title + Version + Tagline (matching OpenTabletDriver About rhythm)
        self.lbl_app_name = QLabel(APP_DISPLAY_NAME)
        self.lbl_app_name.setObjectName("aboutAppName")
        self.lbl_app_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.lbl_app_name)

        self.lbl_version = QLabel(f"v{__version__}")
        self.lbl_version.setObjectName("aboutVersion")
        self.lbl_version.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.lbl_version)

        self.lbl_tagline = QLabel(tr(L, "about_tagline"))
        self.lbl_tagline.setObjectName("aboutTagline")
        self.lbl_tagline.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_tagline.setWordWrap(True)
        lay.addWidget(self.lbl_tagline)

        lay.addSpacing(4)

        # Clickable author link (Fable225 -> GitHub, no redundant raw URL text)
        author_prefix = tr(L, "about_author_label")
        self.lbl_author_link = QLabel(
            f'{author_prefix}: <a href="{APP_AUTHOR_URL}" '
            f'style="color:#4da3ff; text-decoration:underline; font-weight:700;">{APP_AUTHOR}</a>'
        )
        self.lbl_author_link.setObjectName("aboutLink")
        self.lbl_author_link.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_author_link.setTextFormat(Qt.TextFormat.RichText)
        self.lbl_author_link.setOpenExternalLinks(True)
        self.lbl_author_link.setToolTip(APP_AUTHOR_URL)
        self.lbl_author_link.setCursor(Qt.CursorShape.PointingHandCursor)
        lay.addWidget(self.lbl_author_link)

        self.lbl_org_text = QLabel(tr(L, "about_org_line"))
        self.lbl_org_text.setObjectName("aboutOrg")
        self.lbl_org_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.lbl_org_text)

        lay.addSpacing(8)

        # Alignment Lab official logo displayed cleanly inside a crisp flat light badge
        logo_pm = _load_scaled_pixmap(_resolve_asset("alignment_lab_logo.png"), 216, 54)
        if not logo_pm.isNull():
            badge_row = QHBoxLayout()
            badge_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge = QFrame()
            badge.setObjectName("orgLogoBadge")
            b_lay = QHBoxLayout(badge)
            b_lay.setContentsMargins(16, 8, 16, 8)
            self.lbl_org_logo = QLabel()
            self.lbl_org_logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.lbl_org_logo.setPixmap(logo_pm)
            b_lay.addWidget(self.lbl_org_logo)
            badge_row.addWidget(badge)
            lay.addLayout(badge_row)
        else:
            self.lbl_org_logo = QLabel(APP_ORG)
            self.lbl_org_logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(self.lbl_org_logo)

        lay.addStretch(1)
        return page

    def _build_credits_tab(self) -> QWidget:
        L = self._lang
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(12)

        # Author & Organization card
        dev_card = QFrame()
        dev_card.setObjectName("creditCard")
        d_lay = QVBoxLayout(dev_card)
        d_lay.setContentsMargins(14, 12, 14, 12)
        d_lay.setSpacing(5)

        lbl_dev_sec = QLabel(tr(L, "about_credits_dev_title"))
        lbl_dev_sec.setObjectName("sectionTitle")
        d_lay.addWidget(lbl_dev_sec)

        dev_row = QHBoxLayout()
        dev_row.setSpacing(10)
        dev_info = QVBoxLayout()
        dev_info.setSpacing(3)

        lbl_dev_name = QLabel(
            f'<a href="{APP_AUTHOR_URL}" style="color:#4da3ff; text-decoration:underline; font-weight:700;">'
            f'{APP_AUTHOR}</a>'
        )
        lbl_dev_name.setObjectName("creditPrimary")
        lbl_dev_name.setTextFormat(Qt.TextFormat.RichText)
        lbl_dev_name.setOpenExternalLinks(True)
        lbl_dev_name.setToolTip(APP_AUTHOR_URL)
        lbl_dev_name.setCursor(Qt.CursorShape.PointingHandCursor)
        dev_info.addWidget(lbl_dev_name)

        lbl_dev_role = QLabel(tr(L, "about_credits_dev_role"))
        lbl_dev_role.setObjectName("creditSub")
        dev_info.addWidget(lbl_dev_role)
        dev_row.addLayout(dev_info, 1)

        small_logo = _load_scaled_pixmap(_resolve_asset("alignment_lab_logo.png"), 124, 32)
        if not small_logo.isNull():
            sm_badge = QFrame()
            sm_badge.setObjectName("orgLogoBadge")
            sm_lay = QHBoxLayout(sm_badge)
            sm_lay.setContentsMargins(10, 5, 10, 5)
            sm_lbl = QLabel()
            sm_lbl.setPixmap(small_logo)
            sm_lay.addWidget(sm_lbl)
            dev_row.addWidget(sm_badge, 0, Qt.AlignmentFlag.AlignVCenter)

        d_lay.addLayout(dev_row)
        lay.addWidget(dev_card)

        # Open-source technologies card
        tech_card = QFrame()
        tech_card.setObjectName("creditCard")
        t_lay = QVBoxLayout(tech_card)
        t_lay.setContentsMargins(14, 12, 14, 12)
        t_lay.setSpacing(6)

        lbl_tech_sec = QLabel(tr(L, "about_credits_tech_title"))
        lbl_tech_sec.setObjectName("sectionTitle")
        t_lay.addWidget(lbl_tech_sec)

        for key in (
            "about_credits_qt",
            "about_credits_ffmpeg",
            "about_credits_realm",
            "about_credits_pillow",
            "about_credits_osu",
        ):
            item = QLabel("•  " + tr(L, key))
            item.setObjectName("creditItem")
            item.setWordWrap(True)
            t_lay.addWidget(item)

        lay.addWidget(tech_card)
        lay.addStretch(1)
        return page

    def _build_license_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 14, 14, 14)

        self.license_edit = QPlainTextEdit()
        self.license_edit.setObjectName("licenseBox")
        self.license_edit.setReadOnly(True)
        self.license_edit.setPlainText(_LICENSE_TEXT.strip())
        lay.addWidget(self.license_edit, 1)
        return page
