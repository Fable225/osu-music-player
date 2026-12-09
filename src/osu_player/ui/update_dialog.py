"""Minimalist flat Blue & Black Update Available Dialog and background check worker."""
from __future__ import annotations

import os
import sys
import threading
from typing import Callable, Optional

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..i18n import normalize_lang, tr
from ..updater import UpdateCheckResult, check_for_updates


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


class UpdateCheckRunner(QObject):
    """Runs GitHub Releases check on a daemon thread and delivers result safely to the Qt UI thread."""

    finished = Signal(object)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._busy = False
        self._cancelled = False
        self._gen = 0

    @property
    def is_running(self) -> bool:
        return self._busy

    def cancel(self) -> None:
        self._cancelled = True
        self._gen += 1
        self._busy = False

    def start(
        self,
        current_version: str = __version__,
        check_fn: Optional[Callable[[], UpdateCheckResult]] = None,
    ) -> bool:
        if self._busy:
            return False
        self._cancelled = False
        self._busy = True
        self._gen += 1
        my_gen = self._gen

        def _worker() -> None:
            try:
                if check_fn is not None:
                    res = check_fn()
                else:
                    res = check_for_updates(current_version=current_version)
            except Exception as exc:
                res = UpdateCheckResult(
                    status="error",
                    current_version=current_version,
                    error_message=str(exc),
                )
            if self._cancelled or my_gen != self._gen:
                return
            self._busy = False
            try:
                self.finished.emit(res)
            except RuntimeError:
                pass

        t = threading.Thread(target=_worker, name="OsuMusicPlayer-UpdateCheck", daemon=True)
        t.start()
        return True


class UpdateDialog(QDialog):
    """Prompt dialog shown when a newer GitHub release is available."""

    def __init__(
        self,
        result: UpdateCheckResult,
        lang: str = "zh_TW",
        parent: Optional[QWidget] = None,
        open_browser: bool = True,
    ) -> None:
        super().__init__(parent)
        self._result = result
        self._lang = normalize_lang(lang)
        self._open_browser = open_browser
        self._action: str = "later"

        L = self._lang
        self.setWindowTitle(tr(L, "update_window_title"))
        self.setModal(True)
        self.setMinimumSize(520, 410)
        self.resize(540, 430)

        ico_path = _resolve_asset("app_icon.ico")
        if ico_path:
            self.setWindowIcon(QIcon(ico_path))

        self.setStyleSheet("""
            QDialog {
                background-color: #090c12;
                color: #f2f5fa;
                font-family: "Microsoft JhengHei UI", "Yu Gothic UI", "Segoe UI", sans-serif;
            }
            QFrame#headerCard {
                background-color: #101520;
                border: 1px solid #1e293d;
                border-radius: 10px;
            }
            QFrame#notesCard {
                background-color: #101520;
                border: 1px solid #1e293d;
                border-radius: 10px;
            }
            QLabel#updateHeading {
                color: #ffffff;
                font-size: 16.5px;
                font-weight: 800;
            }
            QLabel#verOld {
                background-color: #161e2e;
                border: 1px solid #26344d;
                border-radius: 6px;
                padding: 2px 8px;
                color: #9ca7ba;
                font-size: 12px;
                font-weight: 700;
            }
            QLabel#verArrow {
                color: #6b7891;
                font-size: 13px;
                font-weight: 700;
            }
            QLabel#verNew {
                background-color: #2f8cff;
                border: 1px solid #4da3ff;
                border-radius: 6px;
                padding: 2px 9px;
                color: #ffffff;
                font-size: 12px;
                font-weight: 800;
            }
            QLabel#dateLabel {
                color: #8894a8;
                font-size: 11px;
            }
            QLabel#sectionTitle {
                color: #4da3ff;
                font-size: 12px;
                font-weight: 700;
            }
            QTextBrowser#notesBox {
                background-color: #080a0f;
                border: 1px solid #1e293d;
                border-radius: 8px;
                padding: 8px 10px;
                color: #dce4f2;
                font-size: 12px;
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
            QPushButton#skipBtn {
                background-color: transparent;
                border: 1px solid #24324a;
                border-radius: 7px;
                padding: 7px 14px;
                color: #8c98ad;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton#skipBtn:hover {
                background-color: #141c2b;
                border-color: #394e70;
                color: #dce4f2;
            }
            QPushButton#secondaryBtn {
                background-color: #161e2e;
                border: 1px solid #293852;
                border-radius: 7px;
                padding: 7px 16px;
                color: #e8eef8;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton#secondaryBtn:hover {
                background-color: #1f2b42;
                border-color: #2f8cff;
                color: #ffffff;
            }
            QPushButton#primaryBtn {
                background-color: #2f8cff;
                border: 1px solid #4da3ff;
                border-radius: 7px;
                padding: 7px 18px;
                color: #ffffff;
                font-size: 12px;
                font-weight: 700;
            }
            QPushButton#primaryBtn:hover {
                background-color: #4da3ff;
            }
        """)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 14)
        root.setSpacing(12)

        # Top summary card
        header_card = QFrame()
        header_card.setObjectName("headerCard")
        h_lay = QHBoxLayout(header_card)
        h_lay.setContentsMargins(14, 14, 14, 14)
        h_lay.setSpacing(14)

        self.lbl_icon = QLabel()
        self.lbl_icon.setFixedSize(48, 48)
        self.lbl_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_png = _resolve_asset("app_icon.png")
        if icon_png:
            pm = QPixmap(icon_png)
            if not pm.isNull():
                scaled = pm.scaled(96, 96, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                scaled.setDevicePixelRatio(2.0)
                self.lbl_icon.setPixmap(scaled)
        h_lay.addWidget(self.lbl_icon, 0, Qt.AlignmentFlag.AlignVCenter)

        info_col = QVBoxLayout()
        info_col.setSpacing(6)

        self.lbl_heading = QLabel(tr(L, "update_heading"))
        self.lbl_heading.setObjectName("updateHeading")
        info_col.addWidget(self.lbl_heading)

        ver_row = QHBoxLayout()
        ver_row.setSpacing(8)
        self.lbl_ver_old = QLabel(f"v{result.current_version}")
        self.lbl_ver_old.setObjectName("verOld")
        ver_row.addWidget(self.lbl_ver_old)

        lbl_arrow = QLabel("→")
        lbl_arrow.setObjectName("verArrow")
        ver_row.addWidget(lbl_arrow)

        self.lbl_ver_new = QLabel(f"v{result.latest_version}")
        self.lbl_ver_new.setObjectName("verNew")
        ver_row.addWidget(self.lbl_ver_new)

        if result.published_at:
            self.lbl_date = QLabel(tr(L, "update_published_on", date=result.published_at))
            self.lbl_date.setObjectName("dateLabel")
            ver_row.addSpacing(6)
            ver_row.addWidget(self.lbl_date)
        else:
            self.lbl_date = None

        ver_row.addStretch(1)
        info_col.addLayout(ver_row)
        h_lay.addLayout(info_col, 1)
        root.addWidget(header_card)

        # Release notes card
        notes_card = QFrame()
        notes_card.setObjectName("notesCard")
        n_lay = QVBoxLayout(notes_card)
        n_lay.setContentsMargins(14, 12, 14, 12)
        n_lay.setSpacing(8)

        self.lbl_notes_title = QLabel(tr(L, "update_notes_label"))
        self.lbl_notes_title.setObjectName("sectionTitle")
        n_lay.addWidget(self.lbl_notes_title)

        self.notes_edit = QTextBrowser()
        self.notes_edit.setObjectName("notesBox")
        self.notes_edit.setReadOnly(True)
        self.notes_edit.setOpenExternalLinks(True)
        self.notes_edit.document().setDefaultStyleSheet(
            "a { color: #4da3ff; text-decoration: underline; } "
            "h1, h2, h3 { color: #ffffff; } "
            "code { color: #8cc4ff; font-family: Consolas, monospace; }"
        )
        notes_text = result.release_notes.strip() if result.release_notes else tr(L, "update_notes_empty")
        self.notes_edit.setMarkdown(notes_text)
        n_lay.addWidget(self.notes_edit, 1)
        root.addWidget(notes_card, 1)

        # Footer buttons: Skip | [stretch] | Later | Update on GitHub
        footer = QHBoxLayout()
        footer.setSpacing(8)

        self.btn_skip = QPushButton(tr(L, "update_btn_skip"))
        self.btn_skip.setObjectName("skipBtn")
        self.btn_skip.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_skip.clicked.connect(self._on_skip)
        footer.addWidget(self.btn_skip)

        footer.addStretch(1)

        self.btn_later = QPushButton(tr(L, "update_btn_later"))
        self.btn_later.setObjectName("secondaryBtn")
        self.btn_later.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_later.clicked.connect(self._on_later)
        footer.addWidget(self.btn_later)

        self.btn_download = QPushButton(tr(L, "update_btn_download"))
        self.btn_download.setObjectName("primaryBtn")
        self.btn_download.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_download.setDefault(True)
        self.btn_download.clicked.connect(self._on_download)
        footer.addWidget(self.btn_download)

        root.addLayout(footer)

    @property
    def action(self) -> str:
        return self._action

    def _on_download(self) -> None:
        self._action = "download"
        if self._open_browser and self._result.release_url:
            QDesktopServices.openUrl(QUrl(self._result.release_url))
        self.accept()

    def _on_skip(self) -> None:
        self._action = "skip"
        self.accept()

    def _on_later(self) -> None:
        self._action = "later"
        self.reject()
