"""Localized Connection, Language & Appearance Settings Dialog for osu!stable and osu!lazer."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ..detector import (
    AppConfig,
    detect_osu_lazer,
    detect_osu_stable,
    is_valid_lazer_dir,
    is_valid_stable_dir,
)
from ..i18n import SUPPORTED_LANGUAGES, normalize_lang, tr


class SettingsDialog(QDialog):
    """Configure local osu!stable and osu!lazer paths, UI language, and full-bleed background options."""

    def __init__(self, cfg: AppConfig, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._cfg = cfg
        self._lang = normalize_lang(cfg.language)
        self._paths_changed = False
        self._lang_changed = False

        self.setMinimumWidth(610)
        self.setModal(True)

        self.setStyleSheet("""
            QDialog {
                background-color: #090c12;
                color: #f2f5fa;
                font-family: "Microsoft JhengHei UI", "Yu Gothic UI", "Segoe UI", sans-serif;
            }
            QLabel { color: #e4eaf5; }
            QLabel#sectionTitle {
                color: #4da3ff;
                font-size: 13px;
                font-weight: 700;
            }
            QLabel#hintLabel {
                color: #8894a8;
                font-size: 11px;
            }
            QFrame#card {
                background-color: #101520;
                border: 1px solid #1e293d;
                border-radius: 10px;
            }
            QLineEdit, QComboBox {
                background-color: #080a0f;
                border: 1px solid #24324a;
                border-radius: 7px;
                padding: 7px 10px;
                color: #f2f5fa;
                font-size: 12px;
            }
            QLineEdit:focus, QComboBox:focus { border-color: #2f8cff; }
            QComboBox QAbstractItemView {
                background-color: #0d111a;
                color: #f2f5fa;
                border: 1px solid #24324a;
                selection-background-color: #2f8cff;
            }
            QPushButton {
                background-color: #161e2e;
                border: 1px solid #293852;
                border-radius: 7px;
                padding: 7px 14px;
                color: #e8eef8;
                font-weight: 600;
            }
            QPushButton:hover { background-color: #1f2b42; border-color: #2f8cff; color: #ffffff; }
            QPushButton#primaryBtn {
                background-color: #2f8cff;
                border: 1px solid #4da3ff;
                color: #ffffff;
                padding: 8px 22px;
            }
            QPushButton#primaryBtn:hover {
                background-color: #4da3ff;
            }
            QCheckBox { color: #e4eaf5; spacing: 8px; font-size: 12px; }
            QSlider::groove:horizontal {
                height: 4px;
                background: #1f2b40;
                border-radius: 2px;
            }
            QSlider::sub-page:horizontal {
                background: #2f8cff;
                border-radius: 2px;
            }
            QSlider::handle:horizontal {
                background: #ffffff;
                border: 2px solid #2f8cff;
                width: 12px;
                height: 12px;
                margin: -4.5px 0;
                border-radius: 6px;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(13)

        # Header + Auto-detect button
        top_row = QHBoxLayout()
        self.lbl_header = QLabel()
        self.lbl_header.setStyleSheet("font-size: 17px; font-weight: 700; color: #ffffff;")
        top_row.addWidget(self.lbl_header)
        top_row.addStretch()

        self.auto_btn = QPushButton()
        self.auto_btn.clicked.connect(self._auto_detect)
        top_row.addWidget(self.auto_btn)
        layout.addLayout(top_row)

        # osu!stable card
        stable_card = QFrame()
        stable_card.setObjectName("card")
        s_lay = QVBoxLayout(stable_card)
        s_lay.setContentsMargins(14, 12, 14, 12)
        s_lay.setSpacing(8)

        s_head = QHBoxLayout()
        self.chk_stable = QCheckBox()
        self.chk_stable.setChecked(cfg.enable_stable)
        s_head.addWidget(self.chk_stable)
        s_head.addStretch()
        self.lbl_stable_status = QLabel()
        s_head.addWidget(self.lbl_stable_status)
        s_lay.addLayout(s_head)

        s_path_row = QHBoxLayout()
        self.edit_stable = QLineEdit(cfg.stable_path)
        self.edit_stable.textChanged.connect(self._refresh_status)
        s_path_row.addWidget(self.edit_stable)
        self.btn_s_browse = QPushButton()
        self.btn_s_browse.clicked.connect(self._browse_stable)
        s_path_row.addWidget(self.btn_s_browse)
        s_lay.addLayout(s_path_row)

        self.lbl_s_hint = QLabel()
        self.lbl_s_hint.setObjectName("hintLabel")
        s_lay.addWidget(self.lbl_s_hint)
        layout.addWidget(stable_card)

        # osu!lazer card
        lazer_card = QFrame()
        lazer_card.setObjectName("card")
        l_lay = QVBoxLayout(lazer_card)
        l_lay.setContentsMargins(14, 12, 14, 12)
        l_lay.setSpacing(8)

        l_head = QHBoxLayout()
        self.chk_lazer = QCheckBox()
        self.chk_lazer.setChecked(cfg.enable_lazer)
        l_head.addWidget(self.chk_lazer)
        l_head.addStretch()
        self.lbl_lazer_status = QLabel()
        l_head.addWidget(self.lbl_lazer_status)
        l_lay.addLayout(l_head)

        l_path_row = QHBoxLayout()
        self.edit_lazer = QLineEdit(cfg.lazer_path)
        self.edit_lazer.textChanged.connect(self._refresh_status)
        l_path_row.addWidget(self.edit_lazer)
        self.btn_l_browse = QPushButton()
        self.btn_l_browse.clicked.connect(self._browse_lazer)
        l_path_row.addWidget(self.btn_l_browse)
        l_lay.addLayout(l_path_row)

        self.lbl_l_hint = QLabel()
        self.lbl_l_hint.setObjectName("hintLabel")
        l_lay.addWidget(self.lbl_l_hint)
        layout.addWidget(lazer_card)

        # Appearance & Language card
        disp_card = QFrame()
        disp_card.setObjectName("card")
        d_lay = QVBoxLayout(disp_card)
        d_lay.setContentsMargins(14, 12, 14, 12)
        d_lay.setSpacing(10)

        self.lbl_disp_title = QLabel()
        self.lbl_disp_title.setObjectName("sectionTitle")
        d_lay.addWidget(self.lbl_disp_title)

        # Language selector row
        lang_row = QHBoxLayout()
        self.lbl_lang = QLabel()
        lang_row.addWidget(self.lbl_lang)
        self.combo_lang = QComboBox()
        for code, _short in SUPPORTED_LANGUAGES:
            full_label = {"zh_TW": "繁體中文", "en": "English", "ja": "日本語"}.get(code, code)
            self.combo_lang.addItem(full_label, code)
        idx_l = self.combo_lang.findData(self._lang)
        if idx_l >= 0:
            self.combo_lang.setCurrentIndex(idx_l)
        self.combo_lang.currentIndexChanged.connect(self._on_lang_preview_changed)
        lang_row.addWidget(self.combo_lang)
        lang_row.addStretch()
        d_lay.addLayout(lang_row)

        self.chk_romanized = QCheckBox()
        self.chk_romanized.setChecked(cfg.show_romanized_sub)
        d_lay.addWidget(self.chk_romanized)

        blur_row = QHBoxLayout()
        self.lbl_blur = QLabel()
        blur_row.addWidget(self.lbl_blur)
        self.slider_blur = QSlider(Qt.Orientation.Horizontal)
        self.slider_blur.setRange(0, 36)
        self.slider_blur.setValue(cfg.bg_blur_strength)
        blur_row.addWidget(self.slider_blur, 1)
        self.lbl_blur_val = QLabel(str(cfg.bg_blur_strength))
        self.lbl_blur_val.setFixedWidth(30)
        self.slider_blur.valueChanged.connect(lambda v: self.lbl_blur_val.setText(str(v)))
        blur_row.addWidget(self.lbl_blur_val)
        d_lay.addLayout(blur_row)

        dim_row = QHBoxLayout()
        self.lbl_dim = QLabel()
        dim_row.addWidget(self.lbl_dim)
        self.slider_dim = QSlider(Qt.Orientation.Horizontal)
        self.slider_dim.setRange(0, 70)
        self.slider_dim.setValue(cfg.bg_dim_percent)
        dim_row.addWidget(self.slider_dim, 1)
        self.lbl_dim_val = QLabel(f"{cfg.bg_dim_percent}%")
        self.lbl_dim_val.setFixedWidth(36)
        self.slider_dim.valueChanged.connect(lambda v: self.lbl_dim_val.setText(f"{v}%"))
        dim_row.addWidget(self.lbl_dim_val)
        d_lay.addLayout(dim_row)

        self.chk_auto_update = QCheckBox()
        self.chk_auto_update.setChecked(cfg.auto_check_updates)
        d_lay.addWidget(self.chk_auto_update)

        layout.addWidget(disp_card)

        # Footer buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.btn_cancel = QPushButton()
        self.btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(self.btn_cancel)

        self.btn_save = QPushButton()
        self.btn_save.setObjectName("primaryBtn")
        self.btn_save.clicked.connect(self._on_save)
        btn_row.addWidget(self.btn_save)
        layout.addLayout(btn_row)

        self._apply_translations()

    @property
    def paths_changed(self) -> bool:
        return self._paths_changed

    @property
    def lang_changed(self) -> bool:
        return self._lang_changed

    def _on_lang_preview_changed(self) -> None:
        self._lang = normalize_lang(self.combo_lang.currentData() or "zh_TW")
        self._apply_translations()

    def _apply_translations(self) -> None:
        L = self._lang
        self.setWindowTitle(tr(L, "settings_title"))
        self.lbl_header.setText(tr(L, "settings_header"))
        self.auto_btn.setText(tr(L, "settings_auto_detect"))
        self.chk_stable.setText(tr(L, "settings_enable_stable"))
        self.edit_stable.setPlaceholderText(tr(L, "settings_stable_ph"))
        self.btn_s_browse.setText(tr(L, "settings_browse"))
        self.lbl_s_hint.setText(tr(L, "settings_stable_hint"))
        self.chk_lazer.setText(tr(L, "settings_enable_lazer"))
        self.edit_lazer.setPlaceholderText(tr(L, "settings_lazer_ph"))
        self.btn_l_browse.setText(tr(L, "settings_browse"))
        self.lbl_l_hint.setText(tr(L, "settings_lazer_hint"))
        self.lbl_disp_title.setText(tr(L, "settings_display_section"))
        self.lbl_lang.setText(tr(L, "settings_lang_label"))
        self.chk_romanized.setText(tr(L, "settings_romanized"))
        self.lbl_blur.setText(tr(L, "settings_blur_label"))
        self.lbl_dim.setText(tr(L, "settings_dim_label"))
        self.chk_auto_update.setText(tr(L, "settings_auto_update"))
        self.btn_cancel.setText(tr(L, "settings_cancel"))
        self.btn_save.setText(tr(L, "settings_save"))
        self._refresh_status()

    def _refresh_status(self) -> None:
        L = self._lang
        sp = self.edit_stable.text().strip()
        if not sp:
            self.lbl_stable_status.setText(tr(L, "settings_status_auto"))
            self.lbl_stable_status.setStyleSheet("color: #8894a8; font-size: 11px;")
        elif is_valid_stable_dir(sp):
            self.lbl_stable_status.setText(tr(L, "settings_status_ok"))
            self.lbl_stable_status.setStyleSheet("color: #4da3ff; font-size: 11px; font-weight: 700;")
        else:
            self.lbl_stable_status.setText(tr(L, "settings_status_bad_stable"))
            self.lbl_stable_status.setStyleSheet("color: #e06c75; font-size: 11px; font-weight: 700;")

        lp = self.edit_lazer.text().strip()
        if not lp:
            self.lbl_lazer_status.setText(tr(L, "settings_status_auto"))
            self.lbl_lazer_status.setStyleSheet("color: #8894a8; font-size: 11px;")
        elif is_valid_lazer_dir(lp):
            self.lbl_lazer_status.setText(tr(L, "settings_status_ok"))
            self.lbl_lazer_status.setStyleSheet("color: #4da3ff; font-size: 11px; font-weight: 700;")
        else:
            self.lbl_lazer_status.setText(tr(L, "settings_status_bad_lazer"))
            self.lbl_lazer_status.setStyleSheet("color: #e06c75; font-size: 11px; font-weight: 700;")

    def _auto_detect(self) -> None:
        s = detect_osu_stable()
        if s:
            self.edit_stable.setText(s)
        l = detect_osu_lazer()
        if l:
            self.edit_lazer.setText(l)
        self._refresh_status()

    def _browse_stable(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr(self._lang, "browse_stable_title"), self.edit_stable.text())
        if d:
            self.edit_stable.setText(d)

    def _browse_lazer(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr(self._lang, "browse_lazer_title"), self.edit_lazer.text())
        if d:
            self.edit_lazer.setText(d)

    def _on_save(self) -> None:
        new_stable = self.edit_stable.text().strip()
        new_lazer = self.edit_lazer.text().strip()
        new_en_s = self.chk_stable.isChecked()
        new_en_l = self.chk_lazer.isChecked()
        new_lang = normalize_lang(self.combo_lang.currentData() or "zh_TW")

        self._paths_changed = (
            new_stable != self._cfg.stable_path
            or new_lazer != self._cfg.lazer_path
            or new_en_s != self._cfg.enable_stable
            or new_en_l != self._cfg.enable_lazer
        )
        self._lang_changed = new_lang != self._cfg.language

        self._cfg.stable_path = new_stable
        self._cfg.lazer_path = new_lazer
        self._cfg.enable_stable = new_en_s
        self._cfg.enable_lazer = new_en_l
        self._cfg.language = new_lang
        self._cfg.show_romanized_sub = self.chk_romanized.isChecked()
        self._cfg.bg_blur_strength = self.slider_blur.value()
        self._cfg.bg_dim_percent = self.slider_dim.value()
        self._cfg.auto_check_updates = self.chk_auto_update.isChecked()
        self.accept()
