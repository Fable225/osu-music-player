"""Main frameless full-bleed window for osu! Music Player with trilingual UI, Nightcore (NC), and minimalist mini-player mode."""
from __future__ import annotations

import os
import random
import subprocess
import sys
from typing import List, Optional, Tuple

from PySide6.QtCore import QEvent, QModelIndex, QObject, QPoint, QRect, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QMouseEvent, QPixmap, QResizeEvent, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QMainWindow,
    QPushButton,
    QSlider,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..audio_engine import AudioEngine
from ..bpm_tracker import BpmSnapshot
from ..detector import AppConfig, load_config, save_config
from ..i18n import SUPPORTED_LANGUAGES, normalize_lang, tr
from ..library import enrich_difficulty, scan_library
from ..models import LibraryCollection, LibraryScanResult, SongItem
from ..updater import UpdateCheckResult
from .about_dialog import AboutDialog
from .settings_dialog import SettingsDialog
from .update_dialog import UpdateCheckRunner, UpdateDialog
from .widgets import (
    BpmSeekBarWidget,
    FullBleedBackgroundWidget,
    LiveBpmHudWidget,
    MiniBpmPillWidget,
    SongItemDelegate,
    SongListModel,
    VectorIconButton,
    format_time_ms,
)

_RESIZE_MARGIN = 7
_MINI_SIZE = (440, 126)
_AUTO_MINI_W = 650
_AUTO_MINI_H = 350


class _LibraryScanWorker(QObject):
    progress = Signal(int, int, str)
    cachedLoaded = Signal(object)
    finished = Signal(object)

    def __init__(self, cfg: AppConfig, force_full: bool = False) -> None:
        super().__init__()
        self._cfg = cfg
        self._force_full = force_full

    def run(self) -> None:
        res = scan_library(
            self._cfg,
            progress_cb=lambda cur, tot, msg: self.progress.emit(cur, tot, msg),
            use_cache=True,
            force_full=self._force_full,
            cached_cb=lambda cached_res: self.cachedLoaded.emit(cached_res),
        )
        self.finished.emit(res)


class _DraggableBar(QFrame):
    """Glass header bar that supports native OS drag-to-move and double-click maximize."""

    doubleClicked = Signal()

    def __init__(self, window_ref: QMainWindow, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._win = window_ref
        self._drag_offset: Optional[QPoint] = None

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            wh = self._win.windowHandle()
            if wh is not None and wh.startSystemMove():
                event.accept()
                return
            self._drag_offset = event.globalPosition().toPoint() - self._win.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self._win.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.doubleClicked.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


def _apply_text_shadow(widget: QWidget, blur: float = 16.0, alpha: int = 210) -> None:
    eff = QGraphicsDropShadowEffect(widget)
    eff.setBlurRadius(blur)
    eff.setOffset(0.0, 2.0)
    eff.setColor(QColor(0, 0, 0, alpha))
    widget.setGraphicsEffect(eff)


class OsuMusicPlayerWindow(QMainWindow):
    """Beautified full-bleed osu! Music Player with trilingual UI, Nightcore, and minimalist mini-player."""

    def __init__(
        self,
        cfg: Optional[AppConfig] = None,
        auto_scan: bool = True,
        check_updates: Optional[bool] = None,
    ) -> None:
        super().__init__()
        self._cfg = cfg if cfg is not None else load_config()
        self._cfg.language = normalize_lang(self._cfg.language)

        self._all_songs: List[SongItem] = []
        self._filtered_songs: List[SongItem] = []
        self._collections: List[LibraryCollection] = []
        self._current_song: Optional[SongItem] = None
        self._last_scan_res: Optional[LibraryScanResult] = None
        self._history_uids: List[str] = []

        self._library_hidden: bool = False
        self._mini_mode: bool = False
        self._switching_mode: bool = False
        self._normal_geometry: Optional[QRect] = None
        self._source_filter: str = "all"
        self._scan_thread: Optional[QThread] = None
        self._scan_worker: Optional[_LibraryScanWorker] = None
        self._update_result: Optional[UpdateCheckResult] = None
        self._update_runner = UpdateCheckRunner(self)
        self._update_runner.finished.connect(self._on_auto_update_finished)
        self._save_cfg_timer = QTimer(self)
        self._save_cfg_timer.setSingleShot(True)
        self._save_cfg_timer.setInterval(180)
        self._save_cfg_timer.timeout.connect(lambda: save_config(self._cfg))
        self._fallback_drag_offset: Optional[QPoint] = None

        # Frameless native window so crisp song background covers 100% of the entire .exe!
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowSystemMenuHint
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowMaximizeButtonHint
        )
        self.setMouseTracking(True)
        self.resize(1200, 740)
        self.setMinimumSize(360, 114)

        self._audio = AudioEngine(self)
        self._audio.set_volume(self._cfg.volume)
        self._audio.set_speed_mode(self._cfg.speed_mode or "normal")

        self._build_ui()
        self._apply_styles()
        self._wire_signals()
        self._setup_shortcuts()

        self._bg_root.set_blur_strength(self._cfg.bg_blur_strength)
        self._bg_root.set_dim_percent(self._cfg.bg_dim_percent)
        self._sync_transport_controls()
        self._apply_language()

        if auto_scan:
            self.start_library_scan()

        should_check_updates = auto_scan if check_updates is None else bool(check_updates)
        if should_check_updates and self._cfg.auto_check_updates:
            QTimer.singleShot(1800, self.start_update_check)

    # --- UI Construction ---
    def _build_ui(self) -> None:
        self._bg_root = FullBleedBackgroundWidget(self)
        self._bg_root.setMouseTracking(True)
        self.setCentralWidget(self._bg_root)

        self._mode_stack = QStackedLayout(self._bg_root)
        self._mode_stack.setContentsMargins(0, 0, 0, 0)

        # Page 0: Full Beautified Full-Bleed Player
        self._full_page = QWidget(self._bg_root)
        self._full_page.setMouseTracking(True)
        self._build_full_page(self._full_page)
        self._mode_stack.addWidget(self._full_page)

        # Page 1: Minimalist Floating Mini-Player
        self._mini_page = _DraggableBar(self, self._bg_root)
        self._mini_page.setObjectName("miniRoot")
        self._mini_page.setMouseTracking(True)
        self._mini_page.doubleClicked.connect(lambda: self.set_mini_mode(False))
        self._build_mini_page(self._mini_page)
        self._mode_stack.addWidget(self._mini_page)

        self._mode_stack.setCurrentIndex(0)

    def _build_full_page(self, container: QWidget) -> None:
        root_layout = QVBoxLayout(container)
        root_layout.setContentsMargins(14, 10, 14, 14)
        root_layout.setSpacing(12)

        # --- Top Floating Frosted Glass Title & Control Bar ---
        self.header_bar = _DraggableBar(self, container)
        self.header_bar.setObjectName("headerBar")
        self.header_bar.setFixedHeight(48)
        self.header_bar.doubleClicked.connect(self._toggle_maximize)
        h_lay = QHBoxLayout(self.header_bar)
        h_lay.setContentsMargins(14, 6, 10, 6)
        h_lay.setSpacing(8)

        # Brand logo (blue hitcircle wearing headphones) + title
        self.lbl_brand_icon = QLabel()
        self.lbl_brand_icon.setFixedSize(26, 26)
        self.lbl_brand_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_ico_path = self._resolve_asset_path("app_icon.png")
        if brand_ico_path:
            pm = QPixmap(brand_ico_path)
            if not pm.isNull():
                scaled = pm.scaled(52, 52, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                scaled.setDevicePixelRatio(2.0)
                self.lbl_brand_icon.setPixmap(scaled)
            else:
                self.lbl_brand_icon.setText("●")
                self.lbl_brand_icon.setStyleSheet("color: #2f8cff; font-size: 14px;")
        else:
            self.lbl_brand_icon.setText("●")
            self.lbl_brand_icon.setStyleSheet("color: #2f8cff; font-size: 14px;")
        h_lay.addWidget(self.lbl_brand_icon)

        self.lbl_brand = QLabel()
        self.lbl_brand.setObjectName("brandTitle")
        h_lay.addWidget(self.lbl_brand)

        self.lbl_conn_status = QPushButton()
        self.lbl_conn_status.setObjectName("statusPill")
        self.lbl_conn_status.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lbl_conn_status.clicked.connect(self.open_settings)
        h_lay.addWidget(self.lbl_conn_status)

        h_lay.addStretch(1)

        # Language switcher segmented pill: 繁中 | EN | 日本語
        lang_frame = QFrame()
        lang_frame.setObjectName("langGroup")
        lf_lay = QHBoxLayout(lang_frame)
        lf_lay.setContentsMargins(3, 3, 3, 3)
        lf_lay.setSpacing(2)
        self._lang_buttons: List[Tuple[QPushButton, str]] = []
        for code, short_name in SUPPORTED_LANGUAGES:
            lb = QPushButton(short_name)
            lb.setObjectName("langPill")
            lb.setCheckable(True)
            lb.setCursor(Qt.CursorShape.PointingHandCursor)
            lb.clicked.connect(lambda _c=False, c=code: self.set_language(c))
            lf_lay.addWidget(lb)
            self._lang_buttons.append((lb, code))
        h_lay.addWidget(lang_frame)

        self.btn_toggle_lib = QPushButton()
        self.btn_toggle_lib.setObjectName("topBtn")
        self.btn_toggle_lib.setCheckable(True)
        self.btn_toggle_lib.clicked.connect(self._toggle_library_drawer)
        h_lay.addWidget(self.btn_toggle_lib)

        self.btn_rescan = QPushButton()
        self.btn_rescan.setObjectName("topBtn")
        self.btn_rescan.clicked.connect(lambda: self.start_library_scan(force_full=True))
        h_lay.addWidget(self.btn_rescan)

        self.btn_update_badge = QPushButton()
        self.btn_update_badge.setObjectName("updatePill")
        self.btn_update_badge.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_update_badge.setVisible(False)
        self.btn_update_badge.clicked.connect(lambda: self.open_update_dialog())
        h_lay.addWidget(self.btn_update_badge)

        self.btn_about = QPushButton()
        self.btn_about.setObjectName("topBtn")
        self.btn_about.clicked.connect(self.open_about)
        h_lay.addWidget(self.btn_about)

        self.btn_settings = QPushButton()
        self.btn_settings.setObjectName("topBtnAccent")
        self.btn_settings.clicked.connect(self.open_settings)
        h_lay.addWidget(self.btn_settings)

        # Window chrome vector buttons (Mini Mode | Minimize | Maximize | Close)
        sep = QFrame()
        sep.setFixedSize(1, 20)
        sep.setStyleSheet("background-color: rgba(255, 255, 255, 38);")
        h_lay.addWidget(sep)

        self.btn_win_mini = VectorIconButton("mini", size=28, circular=False, parent=self.header_bar)
        self.btn_win_mini.clicked.connect(lambda: self.set_mini_mode(True))
        h_lay.addWidget(self.btn_win_mini)

        self.btn_win_min = VectorIconButton("win_min", size=28, circular=False, parent=self.header_bar)
        self.btn_win_min.clicked.connect(self.showMinimized)
        h_lay.addWidget(self.btn_win_min)

        self.btn_win_max = VectorIconButton("win_max", size=28, circular=False, parent=self.header_bar)
        self.btn_win_max.clicked.connect(self._toggle_maximize)
        h_lay.addWidget(self.btn_win_max)

        self.btn_win_close = VectorIconButton("win_close", size=28, is_danger=True, circular=False, parent=self.header_bar)
        self.btn_win_close.clicked.connect(self.close)
        h_lay.addWidget(self.btn_win_close)

        root_layout.addWidget(self.header_bar)

        # --- Middle Workspace: Translucent Left Library Drawer + Open Full-Bleed Artwork Stage ---
        body = QHBoxLayout()
        body.setSpacing(14)

        # Left Frosted Glass Library Panel
        self.left_panel = QFrame()
        self.left_panel.setObjectName("glassPanel")
        self.left_panel.setMinimumWidth(330)
        self.left_panel.setMaximumWidth(420)
        l_lay = QVBoxLayout(self.left_panel)
        l_lay.setContentsMargins(12, 12, 12, 12)
        l_lay.setSpacing(8)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("searchBox")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._apply_filter_and_sort)
        l_lay.addWidget(self.search_input)

        src_row = QHBoxLayout()
        src_row.setSpacing(6)
        self.btn_src_all = QPushButton()
        self.btn_src_stable = QPushButton("osu!stable")
        self.btn_src_lazer = QPushButton("osu!lazer")
        for b, key in (
            (self.btn_src_all, "all"),
            (self.btn_src_stable, "stable"),
            (self.btn_src_lazer, "lazer"),
        ):
            b.setObjectName("filterPill")
            b.setCheckable(True)
            b.clicked.connect(lambda _c=False, k=key: self._set_source_filter(k))
            src_row.addWidget(b)
        self.btn_src_all.setChecked(True)
        l_lay.addLayout(src_row)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)
        self.combo_collection = QComboBox()
        self.combo_collection.setObjectName("compactCombo")
        self.combo_collection.currentIndexChanged.connect(self._apply_filter_and_sort)
        filter_row.addWidget(self.combo_collection, 3)

        self.combo_sort = QComboBox()
        self.combo_sort.setObjectName("compactCombo")
        self.combo_sort.currentIndexChanged.connect(self._on_sort_changed)
        filter_row.addWidget(self.combo_sort, 2)
        l_lay.addLayout(filter_row)

        self.lbl_song_count = QLabel()
        self.lbl_song_count.setObjectName("countLabel")
        l_lay.addWidget(self.lbl_song_count)

        self.song_model = SongListModel(self)
        self.song_list = QListView()
        self.song_list.setObjectName("songListView")
        self.song_list.setModel(self.song_model)
        self.song_list.setItemDelegate(SongItemDelegate(self.song_list))
        self.song_list.setUniformItemSizes(True)
        self.song_list.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.song_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.song_list.setMouseTracking(True)
        self.song_list.clicked.connect(self._on_list_clicked)
        self.song_list.activated.connect(self._on_list_clicked)
        l_lay.addWidget(self.song_list, 1)

        body.addWidget(self.left_panel, 4)

        # Right Open Full-Bleed Stage (unobstructed song artwork fills the entire top area!)
        right_stage = QWidget()
        right_stage.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        r_lay = QVBoxLayout(right_stage)
        r_lay.setContentsMargins(6, 4, 4, 0)
        r_lay.setSpacing(12)

        # Open transparent upper stage letting the full-window crisp song artwork shine completely!
        r_lay.addStretch(1)

        # Floating frosted-glass Now-Playing Original-Unicode Metadata Card
        meta_box = QFrame()
        meta_box.setObjectName("metaCard")
        m_lay = QVBoxLayout(meta_box)
        m_lay.setContentsMargins(18, 14, 18, 14)
        m_lay.setSpacing(6)

        title_row = QHBoxLayout()
        title_row.setSpacing(10)
        self.lbl_title = QLabel()
        self.lbl_title.setObjectName("songTitleHero")
        self.lbl_title.setWordWrap(True)
        self.lbl_title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        _apply_text_shadow(self.lbl_title, blur=18.0, alpha=215)
        title_row.addWidget(self.lbl_title, 1)

        self.lbl_source_badge = QLabel("")
        self.lbl_source_badge.setObjectName("sourceTag")
        self.lbl_source_badge.setVisible(False)
        title_row.addWidget(self.lbl_source_badge, 0, Qt.AlignmentFlag.AlignTop)
        m_lay.addLayout(title_row)

        self.lbl_artist = QLabel()
        self.lbl_artist.setObjectName("songArtistHero")
        self.lbl_artist.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        _apply_text_shadow(self.lbl_artist, blur=12.0, alpha=200)
        m_lay.addWidget(self.lbl_artist)

        self.lbl_romanized = QLabel("")
        self.lbl_romanized.setObjectName("romanizedSub")
        self.lbl_romanized.setVisible(False)
        m_lay.addWidget(self.lbl_romanized)

        detail_row = QHBoxLayout()
        detail_row.setSpacing(8)
        self.lbl_meta_details = QLabel("")
        self.lbl_meta_details.setObjectName("metaDetails")
        detail_row.addWidget(self.lbl_meta_details, 1)

        self.btn_switch_bg = QPushButton()
        self.btn_switch_bg.setObjectName("bgSwitchBtn")
        self.btn_switch_bg.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_switch_bg.setVisible(False)
        self.btn_switch_bg.clicked.connect(lambda: self._switch_background(1))
        self.btn_switch_bg.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.btn_switch_bg.customContextMenuRequested.connect(lambda _pos: self._switch_background(-1))
        detail_row.addWidget(self.btn_switch_bg)

        self.btn_preview = QPushButton()
        self.btn_preview.setObjectName("miniBtn")
        self.btn_preview.setVisible(False)
        self.btn_preview.clicked.connect(self._jump_to_preview)
        detail_row.addWidget(self.btn_preview)

        self.btn_open_folder = QPushButton()
        self.btn_open_folder.setObjectName("miniBtn")
        self.btn_open_folder.setVisible(False)
        self.btn_open_folder.clicked.connect(self._open_song_folder)
        detail_row.addWidget(self.btn_open_folder)
        m_lay.addLayout(detail_row)

        r_lay.addWidget(meta_box)

        # Floating frosted-glass Live BPM HUD
        self.bpm_hud = LiveBpmHudWidget(right_stage)
        r_lay.addWidget(self.bpm_hud)

        body.addWidget(right_stage, 6)
        root_layout.addLayout(body, 1)

        # --- Bottom Frosted Glass Transport Dock ---
        transport = QFrame()
        transport.setObjectName("transportBar")
        t_lay = QVBoxLayout(transport)
        t_lay.setContentsMargins(16, 10, 16, 10)
        t_lay.setSpacing(6)

        seek_row = QHBoxLayout()
        seek_row.setSpacing(10)
        self.lbl_time_cur = QLabel("00:00")
        self.lbl_time_cur.setObjectName("timeLabel")
        self.lbl_time_cur.setFixedWidth(44)
        seek_row.addWidget(self.lbl_time_cur)

        self.seek_bar = BpmSeekBarWidget(compact=False, parent=transport)
        seek_row.addWidget(self.seek_bar, 1)

        self.lbl_time_tot = QLabel("00:00")
        self.lbl_time_tot.setObjectName("timeLabel")
        self.lbl_time_tot.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_time_tot.setFixedWidth(44)
        seek_row.addWidget(self.lbl_time_tot)
        t_lay.addLayout(seek_row)

        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(7)

        self.lbl_speed = QLabel()
        self.lbl_speed.setObjectName("speedLabel")
        ctrl_row.addWidget(self.lbl_speed)

        self._speed_buttons: List[Tuple[QPushButton, str]] = []
        for label, mode_key in (
            ("HT 0.75x", "ht"),
            ("1.0x", "normal"),
            ("1.25x", "1.25x"),
            ("DT 1.5x", "dt"),
            ("NC 1.5x", "nc"),
        ):
            sb = QPushButton(label)
            sb.setObjectName("ncPill" if mode_key == "nc" else "speedPill")
            sb.setCheckable(True)
            sb.setCursor(Qt.CursorShape.PointingHandCursor)
            sb.clicked.connect(lambda _c=False, m=mode_key: self._set_speed_mode(m))
            ctrl_row.addWidget(sb)
            self._speed_buttons.append((sb, mode_key))

        ctrl_row.addStretch(1)

        self.btn_shuffle = QPushButton()
        self.btn_shuffle.setObjectName("ctrlBtn")
        self.btn_shuffle.setCheckable(True)
        self.btn_shuffle.clicked.connect(self._toggle_shuffle)
        ctrl_row.addWidget(self.btn_shuffle)

        self.btn_prev = VectorIconButton("prev", size=36, parent=transport)
        self.btn_prev.clicked.connect(self.play_previous)
        ctrl_row.addWidget(self.btn_prev)

        self.btn_play = VectorIconButton("play", size=46, is_hero=True, parent=transport)
        self.btn_play.clicked.connect(self._on_play_pause_clicked)
        ctrl_row.addWidget(self.btn_play)

        self.btn_next = VectorIconButton("next", size=36, parent=transport)
        self.btn_next.clicked.connect(self.play_next)
        ctrl_row.addWidget(self.btn_next)

        self.btn_repeat = QPushButton()
        self.btn_repeat.setObjectName("ctrlBtn")
        self.btn_repeat.clicked.connect(self._cycle_repeat)
        ctrl_row.addWidget(self.btn_repeat)

        ctrl_row.addStretch(1)

        self.btn_mute = VectorIconButton("vol_high", size=34, parent=transport)
        self.btn_mute.clicked.connect(self._toggle_mute)
        ctrl_row.addWidget(self.btn_mute)

        self.slider_vol = QSlider(Qt.Orientation.Horizontal)
        self.slider_vol.setObjectName("volSlider")
        self.slider_vol.setRange(0, 100)
        self.slider_vol.setValue(self._cfg.volume)
        self.slider_vol.setFixedWidth(98)
        self.slider_vol.valueChanged.connect(self._on_volume_changed)
        ctrl_row.addWidget(self.slider_vol)

        self.lbl_vol = QLabel(f"{self._cfg.volume}%")
        self.lbl_vol.setObjectName("volLabel")
        self.lbl_vol.setFixedWidth(34)
        ctrl_row.addWidget(self.lbl_vol)

        t_lay.addLayout(ctrl_row)
        root_layout.addWidget(transport)

    def _build_mini_page(self, container: QWidget) -> None:
        """Ultra-clean minimalist compact player overlaid directly on full-bleed song background."""
        lay = QVBoxLayout(container)
        lay.setContentsMargins(12, 8, 10, 6)
        lay.setSpacing(6)

        # Top mini bar: Live BPM pill + compact window controls
        top = QHBoxLayout()
        top.setSpacing(6)

        self.mini_bpm_pill = MiniBpmPillWidget(container)
        top.addWidget(self.mini_bpm_pill)

        self.mini_lbl_time = QLabel("00:00 / 00:00")
        self.mini_lbl_time.setStyleSheet("color: rgba(235, 232, 248, 220); font-size: 10.5px; font-weight: 600;")
        _apply_text_shadow(self.mini_lbl_time, blur=8.0, alpha=200)
        top.addWidget(self.mini_lbl_time)

        top.addStretch(1)

        self.btn_mini_bg = VectorIconButton("switch_bg", size=24, circular=False, parent=container)
        self.btn_mini_bg.setVisible(False)
        self.btn_mini_bg.clicked.connect(lambda: self._switch_background(1))
        self.btn_mini_bg.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.btn_mini_bg.customContextMenuRequested.connect(lambda _pos: self._switch_background(-1))
        top.addWidget(self.btn_mini_bg)

        self.btn_mini_pin = VectorIconButton("pin", size=24, circular=False, parent=container)
        self.btn_mini_pin.set_active(self._cfg.mini_always_on_top)
        self.btn_mini_pin.clicked.connect(self._toggle_mini_pin)
        top.addWidget(self.btn_mini_pin)

        self.btn_mini_expand = VectorIconButton("expand", size=24, circular=False, parent=container)
        self.btn_mini_expand.clicked.connect(lambda: self.set_mini_mode(False))
        top.addWidget(self.btn_mini_expand)

        self.btn_mini_min = VectorIconButton("win_min", size=24, circular=False, parent=container)
        self.btn_mini_min.clicked.connect(self.showMinimized)
        top.addWidget(self.btn_mini_min)

        self.btn_mini_close = VectorIconButton("win_close", size=24, is_danger=True, circular=False, parent=container)
        self.btn_mini_close.clicked.connect(self.close)
        top.addWidget(self.btn_mini_close)
        lay.addLayout(top)

        # Center mini row: Original Unicode Title + Artist + Vector Prev / Play / Next
        mid = QHBoxLayout()
        mid.setSpacing(10)

        info_col = QVBoxLayout()
        info_col.setContentsMargins(2, 0, 0, 0)
        info_col.setSpacing(1)
        self.mini_lbl_title = QLabel()
        self.mini_lbl_title.setStyleSheet("color: #ffffff; font-size: 14px; font-weight: 800;")
        _apply_text_shadow(self.mini_lbl_title, blur=12.0, alpha=225)
        info_col.addWidget(self.mini_lbl_title)

        self.mini_lbl_artist = QLabel()
        self.mini_lbl_artist.setStyleSheet("color: #e2dcf5; font-size: 11px; font-weight: 600;")
        _apply_text_shadow(self.mini_lbl_artist, blur=10.0, alpha=215)
        info_col.addWidget(self.mini_lbl_artist)
        mid.addLayout(info_col, 1)

        self.mini_btn_prev = VectorIconButton("prev", size=30, parent=container)
        self.mini_btn_prev.clicked.connect(self.play_previous)
        mid.addWidget(self.mini_btn_prev)

        self.mini_btn_play = VectorIconButton("play", size=38, is_hero=True, parent=container)
        self.mini_btn_play.clicked.connect(self._on_play_pause_clicked)
        mid.addWidget(self.mini_btn_play)

        self.mini_btn_next = VectorIconButton("next", size=30, parent=container)
        self.mini_btn_next.clicked.connect(self.play_next)
        mid.addWidget(self.mini_btn_next)
        lay.addLayout(mid)

        # Bottom compact progress seekbar
        self.mini_seek_bar = BpmSeekBarWidget(compact=True, parent=container)
        lay.addWidget(self.mini_seek_bar)

    def _apply_styles(self) -> None:
        chevron = self._resolve_chevron_path()
        arrow_css = f'image: url("{chevron}"); width: 11px; height: 11px;' if chevron else "width: 0px; height: 0px;"
        self.setStyleSheet("""
            * {
                font-family: "Microsoft JhengHei UI", "Yu Gothic UI", "Segoe UI", sans-serif;
            }
            QFrame#headerBar {
                background-color: rgba(8, 10, 15, 168);
                border: 1px solid rgba(255, 255, 255, 26);
                border-radius: 10px;
            }
            QFrame#glassPanel {
                background-color: rgba(8, 10, 15, 168);
                border: 1px solid rgba(255, 255, 255, 24);
                border-radius: 12px;
            }
            QFrame#metaCard {
                background-color: rgba(8, 10, 15, 172);
                border: 1px solid rgba(255, 255, 255, 26);
                border-radius: 12px;
            }
            QFrame#transportBar {
                background-color: rgba(8, 10, 15, 182);
                border: 1px solid rgba(255, 255, 255, 26);
                border-radius: 12px;
            }
            QFrame#langGroup {
                background-color: rgba(6, 8, 12, 180);
                border: 1px solid rgba(255, 255, 255, 24);
                border-radius: 8px;
            }
            QPushButton#langPill {
                background-color: transparent;
                border: none;
                border-radius: 6px;
                padding: 3px 8px;
                color: #9ca7ba;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton#langPill:hover {
                color: #f2f5fa;
                background-color: rgba(47, 140, 255, 28);
            }
            QPushButton#langPill:checked {
                background-color: #2f8cff;
                color: #ffffff;
            }
            QLabel#brandTitle {
                color: #f2f5fa;
                font-size: 15px;
                font-weight: 700;
                letter-spacing: 0.4px;
            }
            QPushButton#statusPill {
                background-color: rgba(255, 255, 255, 12);
                border: 1px solid rgba(255, 255, 255, 26);
                border-radius: 8px;
                padding: 4px 10px;
                color: #c8d2e3;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton#statusPill:hover {
                background-color: rgba(47, 140, 255, 36);
                border-color: #2f8cff;
                color: #ffffff;
            }
            QPushButton#topBtn {
                background-color: rgba(255, 255, 255, 12);
                border: 1px solid rgba(255, 255, 255, 24);
                border-radius: 8px;
                padding: 5px 11px;
                color: #dde4f0;
                font-size: 11.5px;
                font-weight: 600;
            }
            QPushButton#topBtn:hover {
                background-color: rgba(47, 140, 255, 34);
                border-color: rgba(47, 140, 255, 145);
                color: #ffffff;
            }
            QPushButton#topBtn:checked {
                background-color: rgba(47, 140, 255, 62);
                border-color: #2f8cff;
                color: #ffffff;
            }
            QPushButton#topBtnAccent {
                background-color: #2f8cff;
                border: 1px solid #4da3ff;
                border-radius: 8px;
                padding: 5px 13px;
                color: #ffffff;
                font-size: 11.5px;
                font-weight: 700;
            }
            QPushButton#topBtnAccent:hover {
                background-color: #4da3ff;
            }
            QPushButton#updatePill {
                background-color: rgba(47, 140, 255, 36);
                border: 1px solid #2f8cff;
                border-radius: 8px;
                padding: 5px 10px;
                color: #8cc4ff;
                font-size: 11.5px;
                font-weight: 700;
            }
            QPushButton#updatePill:hover {
                background-color: #2f8cff;
                border-color: #4da3ff;
                color: #ffffff;
            }
            QLineEdit#searchBox {
                background-color: rgba(6, 8, 12, 190);
                border: 1px solid rgba(255, 255, 255, 26);
                border-radius: 8px;
                padding: 7px 11px;
                color: #f2f5fa;
                font-size: 12px;
            }
            QLineEdit#searchBox:focus {
                border-color: #2f8cff;
                background-color: rgba(6, 8, 12, 225);
            }
            QPushButton#filterPill {
                background-color: rgba(255, 255, 255, 10);
                border: 1px solid rgba(255, 255, 255, 22);
                border-radius: 7px;
                padding: 5px 8px;
                color: #a8b3c7;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton#filterPill:hover {
                background-color: rgba(47, 140, 255, 26);
                color: #ffffff;
            }
            QPushButton#filterPill:checked {
                background-color: rgba(47, 140, 255, 58);
                border-color: #2f8cff;
                color: #ffffff;
            }
            QComboBox#compactCombo {
                background-color: rgba(6, 8, 12, 190);
                border: 1px solid rgba(255, 255, 255, 24);
                border-radius: 7px;
                padding: 5px 10px;
                color: #e4eaf5;
                font-size: 11px;
            }
            QComboBox::drop-down {
                subcontrol-origin: padding;
                subcontrol-position: top right;
                width: 24px;
                border: none;
            }
            QComboBox::down-arrow {
                __ARROW_CSS__
            }
            QComboBox QAbstractItemView {
                background-color: #0d111a;
                color: #f2f5fa;
                border: 1px solid #233047;
                selection-background-color: #2f8cff;
            }
            QLabel#countLabel {
                color: #8c98ad;
                font-size: 11px;
                padding-left: 3px;
            }
            QListView#songListView {
                background-color: transparent;
                border: none;
                outline: none;
            }
            QScrollBar:vertical {
                background: transparent;
                width: 6px;
                margin: 2px;
            }
            QScrollBar::handle:vertical {
                background: rgba(255, 255, 255, 42);
                border-radius: 3px;
                min-height: 28px;
            }
            QScrollBar::handle:vertical:hover {
                background: #2f8cff;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
            QLabel#songTitleHero {
                color: #ffffff;
                font-size: 23px;
                font-weight: 800;
            }
            QLabel#songArtistHero {
                color: #d6dfee;
                font-size: 14.5px;
                font-weight: 600;
            }
            QLabel#romanizedSub {
                color: #8d99ae;
                font-size: 11.5px;
            }
            QLabel#metaDetails {
                color: #9aa6ba;
                font-size: 11.5px;
            }
            QLabel#sourceTag {
                border-radius: 6px;
                padding: 3px 9px;
                font-size: 11px;
                font-weight: 700;
            }
            QPushButton#miniBtn {
                background-color: rgba(255, 255, 255, 14);
                border: 1px solid rgba(255, 255, 255, 26);
                border-radius: 7px;
                padding: 4px 10px;
                color: #e4eaf5;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton#miniBtn:hover {
                background-color: rgba(47, 140, 255, 48);
                border-color: #2f8cff;
                color: #ffffff;
            }
            QPushButton#bgSwitchBtn {
                background-color: rgba(47, 140, 255, 28);
                border: 1px solid rgba(47, 140, 255, 135);
                border-radius: 7px;
                padding: 4px 10px;
                color: #8cc4ff;
                font-size: 11px;
                font-weight: 700;
            }
            QPushButton#bgSwitchBtn:hover {
                background-color: #2f8cff;
                border-color: #4da3ff;
                color: #ffffff;
            }
            QLabel#timeLabel, QLabel#volLabel, QLabel#speedLabel {
                color: #c8d2e3;
                font-size: 11.5px;
                font-weight: 600;
            }
            QPushButton#speedPill {
                background-color: rgba(255, 255, 255, 10);
                border: 1px solid rgba(255, 255, 255, 22);
                border-radius: 7px;
                padding: 4px 8px;
                color: #b4bfd4;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton#speedPill:hover {
                background-color: rgba(47, 140, 255, 30);
                border-color: rgba(47, 140, 255, 120);
                color: #ffffff;
            }
            QPushButton#speedPill:checked {
                background-color: #2f8cff;
                border-color: #4da3ff;
                color: #ffffff;
            }
            QPushButton#ncPill {
                background-color: rgba(47, 140, 255, 22);
                border: 1px solid rgba(47, 140, 255, 110);
                border-radius: 7px;
                padding: 4px 9px;
                color: #8cc4ff;
                font-size: 11px;
                font-weight: 700;
            }
            QPushButton#ncPill:hover {
                background-color: rgba(47, 140, 255, 58);
                color: #ffffff;
            }
            QPushButton#ncPill:checked {
                background-color: #2f8cff;
                border-color: #7cc0ff;
                color: #ffffff;
            }
            QPushButton#ctrlBtn {
                background-color: rgba(255, 255, 255, 10);
                border: 1px solid rgba(255, 255, 255, 22);
                border-radius: 7px;
                padding: 5px 10px;
                color: #c8d2e3;
                font-size: 11.5px;
                font-weight: 600;
            }
            QPushButton#ctrlBtn:hover {
                background-color: rgba(47, 140, 255, 28);
                border-color: rgba(47, 140, 255, 120);
                color: #ffffff;
            }
            QPushButton#ctrlBtn:checked {
                background-color: rgba(47, 140, 255, 58);
                border-color: #2f8cff;
                color: #ffffff;
            }
            QSlider#volSlider::groove:horizontal {
                height: 4px;
                background: rgba(255, 255, 255, 38);
                border-radius: 2px;
            }
            QSlider#volSlider::sub-page:horizontal {
                background: #2f8cff;
                border-radius: 2px;
            }
            QSlider#volSlider::handle:horizontal {
                background: #ffffff;
                border: 2px solid #2f8cff;
                width: 11px;
                height: 11px;
                margin: -4.5px 0;
                border-radius: 5.5px;
            }
        """.replace("__ARROW_CSS__", arrow_css))

    @staticmethod
    def _resolve_asset_path(filename: str) -> str:
        cands = []
        if getattr(sys, "frozen", False):
            meipass = getattr(sys, "_MEIPASS", "")
            if meipass:
                cands.append(os.path.join(meipass, "assets", filename))
            exe_dir = os.path.dirname(sys.executable)
            cands.append(os.path.join(exe_dir, "assets", filename))
            cands.append(os.path.join(exe_dir, "_internal", "assets", filename))
        pkg_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        cands.append(os.path.join(pkg_root, "assets", filename))
        for p in cands:
            if os.path.isfile(p):
                return p
        return ""

    @classmethod
    def _resolve_chevron_path(cls) -> str:
        p = cls._resolve_asset_path("chevron_down.png")
        return p.replace("\\", "/") if p else ""

    # --- Frameless Window Edge Resize Support ---
    def _hit_test_edges(self, pos: QPoint) -> Qt.Edge:
        if self.isMaximized():
            return Qt.Edge(0)
        m = _RESIZE_MARGIN
        w, h = self.width(), self.height()
        edges = Qt.Edge(0)
        if pos.x() <= m:
            edges |= Qt.Edge.LeftEdge
        elif pos.x() >= w - m:
            edges |= Qt.Edge.RightEdge
        if pos.y() <= m:
            edges |= Qt.Edge.TopEdge
        elif pos.y() >= h - m:
            edges |= Qt.Edge.BottomEdge
        return edges

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if not (event.buttons() & Qt.MouseButton.LeftButton):
            edges = self._hit_test_edges(event.position().toPoint())
            if edges in (Qt.Edge.LeftEdge | Qt.Edge.TopEdge, Qt.Edge.RightEdge | Qt.Edge.BottomEdge):
                self.setCursor(Qt.CursorShape.SizeFDiagCursor)
            elif edges in (Qt.Edge.RightEdge | Qt.Edge.TopEdge, Qt.Edge.LeftEdge | Qt.Edge.BottomEdge):
                self.setCursor(Qt.CursorShape.SizeBDiagCursor)
            elif edges in (Qt.Edge.LeftEdge, Qt.Edge.RightEdge):
                self.setCursor(Qt.CursorShape.SizeHorCursor)
            elif edges in (Qt.Edge.TopEdge, Qt.Edge.BottomEdge):
                self.setCursor(Qt.CursorShape.SizeVerCursor)
            else:
                self.unsetCursor()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            edges = self._hit_test_edges(event.position().toPoint())
            if edges != Qt.Edge(0):
                wh = self.windowHandle()
                if wh is not None and wh.startSystemResize(edges):
                    event.accept()
                    return
        super().mousePressEvent(event)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self._switching_mode:
            return
        w, h = event.size().width(), event.size().height()
        # Automatically morph into minimalist player when user shrinks the window small!
        if not self._mini_mode and (w < _AUTO_MINI_W or h < _AUTO_MINI_H):
            self._enter_mini_visuals(resize_window=False)
        elif self._mini_mode and w >= _AUTO_MINI_W + 40 and h >= _AUTO_MINI_H + 40:
            self._exit_mini_visuals(restore_geometry=False)

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self.btn_win_max.set_icon_kind("win_restore" if self.isMaximized() else "win_max")

    def _toggle_maximize(self) -> None:
        if self._mini_mode:
            self.set_mini_mode(False)
            return
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    # --- Mini-Player Mode ---
    def _enter_mini_visuals(self, resize_window: bool) -> None:
        self._switching_mode = True
        try:
            if not self._mini_mode and not self.isMaximized():
                self._normal_geometry = self.geometry()
            self._mini_mode = True
            self._bg_root.set_mini_mode(True)
            self._mode_stack.setCurrentIndex(1)
            self._apply_mini_topmost_flag(self._cfg.mini_always_on_top)
            if resize_window:
                if self.isMaximized():
                    self.showNormal()
                self.resize(*_MINI_SIZE)
        finally:
            self._switching_mode = False

    def _exit_mini_visuals(self, restore_geometry: bool) -> None:
        self._switching_mode = True
        try:
            self._mini_mode = False
            self._bg_root.set_mini_mode(False)
            self._mode_stack.setCurrentIndex(0)
            self._apply_mini_topmost_flag(False)
            if restore_geometry:
                if (
                    self._normal_geometry is not None
                    and self._normal_geometry.width() >= _AUTO_MINI_W
                    and self._normal_geometry.height() >= _AUTO_MINI_H
                ):
                    self.setGeometry(self._normal_geometry)
                else:
                    self.resize(1200, 740)
        finally:
            self._switching_mode = False

    def set_mini_mode(self, enabled: bool) -> None:
        if enabled == self._mini_mode:
            return
        if enabled:
            self._enter_mini_visuals(resize_window=True)
        else:
            self._exit_mini_visuals(restore_geometry=True)

    def _apply_mini_topmost_flag(self, on_top: bool) -> None:
        cur_flags = self.windowFlags()
        has_top = bool(cur_flags & Qt.WindowType.WindowStaysOnTopHint)
        if has_top == on_top:
            return
        was_visible = self.isVisible()
        if on_top:
            self.setWindowFlags(cur_flags | Qt.WindowType.WindowStaysOnTopHint)
        else:
            self.setWindowFlags(cur_flags & ~Qt.WindowType.WindowStaysOnTopHint)
        if was_visible:
            self.show()
            if on_top:
                self.raise_()

    def _toggle_mini_pin(self) -> None:
        self._cfg.mini_always_on_top = not self._cfg.mini_always_on_top
        self.btn_mini_pin.set_active(self._cfg.mini_always_on_top)
        if self._mini_mode:
            self._apply_mini_topmost_flag(self._cfg.mini_always_on_top)
        save_config(self._cfg)

    def _toggle_library_drawer(self) -> None:
        self._library_hidden = not self._library_hidden
        self.left_panel.setVisible(not self._library_hidden)
        self.btn_toggle_lib.setChecked(self._library_hidden)
        L = self._cfg.language
        self.btn_toggle_lib.setText(tr(L, "btn_library_show") if self._library_hidden else tr(L, "btn_library_hide"))

    # --- Language Switching (zh_TW / en / ja) ---
    def set_language(self, lang_code: str) -> None:
        code = normalize_lang(lang_code)
        self._cfg.language = code
        save_config(self._cfg)
        self._apply_language()

    def _apply_language(self) -> None:
        L = normalize_lang(self._cfg.language)
        for btn, code in self._lang_buttons:
            btn.setChecked(code == L)

        self.lbl_brand.setText(tr(L, "app_title"))
        self.btn_toggle_lib.setText(tr(L, "btn_library_show") if self._library_hidden else tr(L, "btn_library_hide"))
        self.btn_rescan.setText(tr(L, "btn_rescan"))
        self.btn_about.setText(tr(L, "btn_about"))
        self.btn_settings.setText(tr(L, "btn_settings"))
        self.search_input.setPlaceholderText(tr(L, "search_placeholder"))
        self.btn_src_all.setText(tr(L, "filter_all"))
        self.btn_preview.setText(tr(L, "btn_preview"))
        self.btn_open_folder.setText(tr(L, "btn_open_folder"))
        self.lbl_speed.setText(tr(L, "speed_label"))
        self.btn_shuffle.setText(tr(L, "btn_shuffle"))
        self._update_repeat_button_label()

        # Tooltips
        self.btn_prev.setToolTip(tr(L, "tooltip_prev"))
        self.btn_play.setToolTip(tr(L, "tooltip_play"))
        self.btn_next.setToolTip(tr(L, "tooltip_next"))
        self.btn_mute.setToolTip(tr(L, "tooltip_mute"))
        self.btn_win_mini.setToolTip(tr(L, "tooltip_mini"))
        self.btn_win_min.setToolTip(tr(L, "tooltip_minimize"))
        self.btn_win_max.setToolTip(tr(L, "tooltip_maximize"))
        self.btn_win_close.setToolTip(tr(L, "tooltip_close"))
        self.btn_mini_pin.setToolTip(tr(L, "tooltip_pin"))
        self.btn_mini_expand.setToolTip(tr(L, "tooltip_expand"))
        self.btn_mini_min.setToolTip(tr(L, "tooltip_minimize"))
        self.btn_mini_close.setToolTip(tr(L, "tooltip_close"))
        self.mini_btn_prev.setToolTip(tr(L, "tooltip_prev"))
        self.mini_btn_play.setToolTip(tr(L, "tooltip_play"))
        self.mini_btn_next.setToolTip(tr(L, "tooltip_next"))
        for sb, mk in self._speed_buttons:
            if mk == "nc":
                sb.setToolTip(tr(L, "tooltip_nc"))

        # Sort combo items (preserve current selection)
        cur_sort = self._cfg.sort_mode or "title"
        self.combo_sort.blockSignals(True)
        self.combo_sort.clear()
        self.combo_sort.addItem(tr(L, "sort_title"), "title")
        self.combo_sort.addItem(tr(L, "sort_artist"), "artist")
        self.combo_sort.addItem(tr(L, "sort_bpm"), "bpm")
        self.combo_sort.addItem(tr(L, "sort_recent"), "recent")
        idx_s = self.combo_sort.findData(cur_sort)
        self.combo_sort.setCurrentIndex(idx_s if idx_s >= 0 else 0)
        self.combo_sort.blockSignals(False)

        # Collection first item text
        self._rebuild_collection_combo(preserve_key=self.combo_collection.currentData() or "")

        # Update status pill, counts, HUD, and now-playing metadata
        self.bpm_hud.set_language(L)
        self._refresh_connection_pill()
        self._refresh_update_badge()
        self._update_count_label()
        if self._current_song is not None:
            self._refresh_now_playing_ui()
        else:
            self.setWindowTitle(tr(L, "window_title_idle"))
            if not self._all_songs and self._last_scan_res is not None:
                self.lbl_title.setText(tr(L, "no_library_title"))
                self.lbl_artist.setText(tr(L, "no_library_artist"))
                self.mini_lbl_title.setText(tr(L, "no_library_title"))
                self.mini_lbl_artist.setText(tr(L, "app_title"))
            else:
                self.lbl_title.setText(tr(L, "no_song_title"))
                self.lbl_artist.setText(tr(L, "no_song_artist"))
                self.mini_lbl_title.setText(tr(L, "no_song_title"))
                self.mini_lbl_artist.setText(tr(L, "app_title"))

    def _rebuild_collection_combo(self, preserve_key: str = "") -> None:
        L = self._cfg.language
        self.combo_collection.blockSignals(True)
        self.combo_collection.clear()
        self.combo_collection.addItem(tr(L, "collection_all"), "")
        for col in self._collections:
            tag = "lazer" if col.source == "lazer" else "stable"
            self.combo_collection.addItem(f"[{tag}] {col.name}", col.key)
        idx = self.combo_collection.findData(preserve_key)
        self.combo_collection.setCurrentIndex(idx if idx >= 0 else 0)
        self.combo_collection.blockSignals(False)

    def _refresh_connection_pill(self) -> None:
        L = self._cfg.language
        res = self._last_scan_res
        if res is None:
            self.lbl_conn_status.setText(tr(L, "detecting_osu"))
            self.lbl_conn_status.setToolTip(tr(L, "status_tooltip"))
            return
        parts = []
        if res.stable_path:
            parts.append("● " + tr(L, "status_stable", n=res.stable_count))
        if res.lazer_path:
            parts.append("● " + tr(L, "status_lazer", n=res.lazer_count))
        if parts:
            self.lbl_conn_status.setText("   ".join(parts))
        else:
            self.lbl_conn_status.setText(tr(L, "not_connected"))
        self.lbl_conn_status.setToolTip("\n".join(res.warnings) if res.warnings else tr(L, "status_tooltip"))

    def _update_count_label(self) -> None:
        L = self._cfg.language
        total = len(self._all_songs)
        shown = len(self._filtered_songs)
        if total == 0:
            self.lbl_song_count.setText(tr(L, "count_none"))
        elif total == shown:
            self.lbl_song_count.setText(tr(L, "count_total", total=total))
        else:
            self.lbl_song_count.setText(tr(L, "count_filtered", shown=shown, total=total))

    # --- Signals & Shortcuts ---
    def _wire_signals(self) -> None:
        self.seek_bar.seekRequested.connect(self._audio.seek)
        self.mini_seek_bar.seekRequested.connect(self._audio.seek)
        self._audio.positionChanged.connect(self._on_audio_position)
        self._audio.durationChanged.connect(self._on_audio_duration)
        self._audio.playbackStateChanged.connect(self._on_playback_state)
        self._audio.trackFinished.connect(self._on_track_finished)
        self._audio.errorOccurred.connect(self._on_audio_error)
        self._audio.bpmUpdated.connect(self._on_bpm_updated)
        self._audio.nightcoreBusyChanged.connect(self._on_nc_busy_changed)

    def _setup_shortcuts(self) -> None:
        QShortcut(QKeySequence(Qt.Key.Key_Space), self).activated.connect(self._shortcut_play_pause)
        QShortcut(QKeySequence("Ctrl+F"), self).activated.connect(self._focus_search)
        QShortcut(QKeySequence("Ctrl+Right"), self).activated.connect(self.play_next)
        QShortcut(QKeySequence("Ctrl+Left"), self).activated.connect(self.play_previous)
        QShortcut(QKeySequence(Qt.Key.Key_Right), self).activated.connect(lambda: self._seek_relative(5000))
        QShortcut(QKeySequence(Qt.Key.Key_Left), self).activated.connect(lambda: self._seek_relative(-5000))
        QShortcut(QKeySequence("Ctrl+M"), self).activated.connect(lambda: self.set_mini_mode(not self._mini_mode))
        QShortcut(QKeySequence(Qt.Key.Key_F11), self).activated.connect(self._toggle_library_drawer)
        QShortcut(QKeySequence(Qt.Key.Key_B), self).activated.connect(self._shortcut_switch_bg)

    def _shortcut_play_pause(self) -> None:
        if self.search_input.hasFocus():
            return
        self._on_play_pause_clicked()

    def _shortcut_switch_bg(self) -> None:
        if self.search_input.hasFocus():
            return
        self._switch_background(1)

    def _focus_search(self) -> None:
        if self._mini_mode:
            self.set_mini_mode(False)
        if self._library_hidden:
            self._toggle_library_drawer()
        self.search_input.setFocus()
        self.search_input.selectAll()

    def _seek_relative(self, delta_ms: int) -> None:
        if self.search_input.hasFocus() or self._current_song is None:
            return
        self._audio.seek(self._audio.position_ms + delta_ms)

    def _sync_transport_controls(self) -> None:
        self.btn_shuffle.setChecked(self._cfg.shuffle)
        self._update_repeat_button_label()
        mode = self._cfg.speed_mode or "normal"
        for sb, mk in self._speed_buttons:
            sb.setChecked(mk == mode)
        is_nc = mode == "nc"
        rate = self._audio.playback_rate
        self.seek_bar.set_nc_mode(is_nc)
        self.seek_bar.set_playback_rate(rate)
        self.mini_seek_bar.set_nc_mode(is_nc)
        self.mini_seek_bar.set_playback_rate(rate)
        self.btn_play.set_nc_mode(is_nc)
        self.mini_btn_play.set_nc_mode(is_nc)

    # --- Library Scanning ---
    def start_library_scan(self, force_full: bool = False) -> None:
        if self._scan_thread is not None and self._scan_thread.isRunning():
            return
        L = self._cfg.language
        self.btn_rescan.setEnabled(False)
        self.lbl_conn_status.setText(tr(L, "scanning_library"))
        if not self._all_songs:
            self.lbl_song_count.setText(tr(L, "scanning_wait"))

        thread = QThread(self)
        worker = _LibraryScanWorker(self._cfg, force_full=force_full)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._on_scan_progress)
        worker.cachedLoaded.connect(self._on_cached_loaded)
        worker.finished.connect(self._on_scan_finished)
        worker.finished.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._clear_scan_thread)

        self._scan_thread = thread
        self._scan_worker = worker
        thread.start()

    def _clear_scan_thread(self) -> None:
        self._scan_thread = None
        self._scan_worker = None

    def _on_scan_progress(self, cur: int, total: int, message: str) -> None:
        self.lbl_conn_status.setText(message)

    def _on_cached_loaded(self, res: LibraryScanResult) -> None:
        self.load_scan_result(res)
        self.lbl_conn_status.setText(tr(self._cfg.language, "updating_library_bg"))

    def load_scan_result(self, res: LibraryScanResult) -> None:
        self._last_scan_res = res
        self._all_songs = res.songs
        self._collections = res.collections

        # Preserve active song reference & selected background smoothly across background refreshes
        if self._current_song is not None:
            cur_uid = self._current_song.uid
            for s in self._all_songs:
                if s.uid == cur_uid:
                    if self._current_song.backgrounds_scanned and not s.backgrounds_scanned:
                        s.background_paths = list(self._current_song.background_paths)
                        s.selected_bg_index = self._current_song.selected_bg_index
                        s.backgrounds_scanned = True
                    self._current_song = s
                    break

        if res.stable_path and not self._cfg.stable_path:
            self._cfg.stable_path = res.stable_path
        if res.lazer_path and not self._cfg.lazer_path:
            self._cfg.lazer_path = res.lazer_path
        save_config(self._cfg)

        self._refresh_connection_pill()
        self._rebuild_collection_combo(preserve_key=self.combo_collection.currentData() or "")
        self._apply_filter_and_sort()

        L = self._cfg.language
        if not self._all_songs:
            self.lbl_title.setText(tr(L, "no_library_title"))
            self.lbl_artist.setText(tr(L, "no_library_artist"))
            self.mini_lbl_title.setText(tr(L, "no_library_title"))
            self.mini_lbl_artist.setText(tr(L, "app_title"))
        elif self._current_song is None:
            target_song = None
            if self._cfg.last_song_uid:
                for s in self._all_songs:
                    if s.uid == self._cfg.last_song_uid:
                        target_song = s
                        break
            if target_song is None:
                target_song = self._filtered_songs[0] if self._filtered_songs else self._all_songs[0]
            self.play_song(target_song, autoplay=False)

    def _on_scan_finished(self, res: LibraryScanResult) -> None:
        self.btn_rescan.setEnabled(True)
        self.load_scan_result(res)

    # --- Filtering & Sorting ---
    def _set_source_filter(self, key: str) -> None:
        self._source_filter = key
        self.btn_src_all.setChecked(key == "all")
        self.btn_src_stable.setChecked(key == "stable")
        self.btn_src_lazer.setChecked(key == "lazer")
        self._apply_filter_and_sort()

    def _on_sort_changed(self) -> None:
        self._cfg.sort_mode = self.combo_sort.currentData() or "title"
        save_config(self._cfg)
        self._apply_filter_and_sort()

    def _apply_filter_and_sort(self) -> None:
        query = self.search_input.text().strip().lower()
        terms = [t for t in query.split() if t]
        col_key = self.combo_collection.currentData() or ""

        filtered: List[SongItem] = []
        for s in self._all_songs:
            if self._source_filter != "all" and s.source != self._source_filter:
                continue
            if col_key and col_key not in s.collections:
                continue
            if terms:
                blob = s.search_blob
                if not all(term in blob for term in terms):
                    continue
            filtered.append(s)

        mode = self._cfg.sort_mode
        if mode == "artist":
            filtered.sort(key=lambda s: (s.display_artist.lower(), s.display_title.lower()))
        elif mode == "bpm":
            filtered.sort(key=lambda s: (-s.bpm_main, s.display_title.lower()))
        elif mode == "recent":
            filtered.sort(key=lambda s: (-s.date_added, s.display_title.lower()))
        else:
            filtered.sort(key=lambda s: (s.display_title.lower(), s.display_artist.lower()))

        self._filtered_songs = filtered
        self.song_model.set_songs(filtered)
        if self._current_song is not None:
            self.song_model.set_active_uid(self._current_song.uid)
        self._update_count_label()

    # --- Playback & Original-Unicode Metadata ---
    def _on_list_clicked(self, index: QModelIndex) -> None:
        song = self.song_model.song_at(index.row())
        if song is not None:
            self.play_song(song, autoplay=True)

    def play_song(self, song: SongItem, autoplay: bool = True, push_history: bool = True) -> None:
        if push_history and self._current_song is not None and self._current_song.uid != song.uid:
            self._history_uids.append(self._current_song.uid)
            if len(self._history_uids) > 200:
                self._history_uids.pop(0)

        self._current_song = song
        self._cfg.last_song_uid = song.uid
        save_config(self._cfg)

        enrich_difficulty(song)

        self.song_model.set_active_uid(song.uid)
        row = self.song_model.find_row_by_uid(song.uid)
        if row >= 0:
            idx = self.song_model.index(row, 0)
            self.song_list.setCurrentIndex(idx)
            self.song_list.scrollTo(idx)

        self._refresh_now_playing_ui()

        diff = song.active_diff
        fallback_bpm = diff.initial_bpm if diff else song.bpm_main
        self._audio.load_track(
            audio_path=song.active_audio_path,
            timing_points=song.active_timing_points,
            fallback_bpm=fallback_bpm,
            fallback_duration_ms=song.length_ms,
            autoplay=autoplay,
        )

        markers = self._audio.tracker.change_markers
        self.seek_bar.set_bpm_markers(markers)
        self.mini_seek_bar.set_bpm_markers(markers)
        self.seek_bar.set_duration(song.length_ms)
        self.mini_seek_bar.set_duration(song.length_ms)
        self.seek_bar.set_position(0)
        self.mini_seek_bar.set_position(0)
        self.lbl_time_cur.setText("00:00")
        tot_s = format_time_ms(song.length_ms)
        self.lbl_time_tot.setText(tot_s)
        self.mini_lbl_time.setText(f"00:00 / {tot_s}")

    def _refresh_now_playing_ui(self) -> None:
        song = self._current_song
        if song is None:
            return
        L = self._cfg.language

        # Always show original language title & artist (TitleUnicode / ArtistUnicode)!
        self.lbl_title.setText(song.display_title)
        self.lbl_title.setToolTip(song.display_title)
        self.lbl_artist.setText(song.display_artist)
        self.mini_lbl_title.setText(song.display_title)
        self.mini_lbl_artist.setText(song.display_artist)
        self.mini_bpm_pill.set_source(song.source)
        self.setWindowTitle(f"{song.display_artist} - {song.display_title} | {tr(L, 'app_title')}")

        if self._cfg.show_romanized_sub:
            rom_parts = []
            if song.romanized_artist and song.romanized_artist != song.display_artist:
                rom_parts.append(song.romanized_artist)
            if song.romanized_title and song.romanized_title != song.display_title:
                rom_parts.append(song.romanized_title)
            if rom_parts:
                self.lbl_romanized.setText(" - ".join(rom_parts))
                self.lbl_romanized.setVisible(True)
            else:
                self.lbl_romanized.setVisible(False)
        else:
            self.lbl_romanized.setVisible(False)

        self.lbl_source_badge.setVisible(True)
        if song.source == "lazer":
            self.lbl_source_badge.setText("osu!lazer")
            self.lbl_source_badge.setStyleSheet(
                "background-color: rgba(47, 140, 255, 42); color: #7cc0ff; "
                "border: 1px solid #2f8cff; border-radius: 6px; padding: 3px 9px;"
            )
        else:
            self.lbl_source_badge.setText("osu!stable")
            self.lbl_source_badge.setStyleSheet(
                "background-color: rgba(255, 255, 255, 14); color: #c8d2e3; "
                "border: 1px solid rgba(255, 255, 255, 42); border-radius: 6px; padding: 3px 9px;"
            )

        detail_parts = []
        if song.creator:
            detail_parts.append(tr(L, "meta_mapper", val=song.creator))
        if song.source_work:
            detail_parts.append(tr(L, "meta_source", val=song.source_work))
        if song.beatmap_set_id > 0:
            detail_parts.append(f"Set #{song.beatmap_set_id}")
        self.lbl_meta_details.setText("   ·   ".join(detail_parts))

        self._refresh_bg_switch_ui()

        self.btn_preview.setVisible(song.preview_time_ms > 0)
        self.btn_open_folder.setVisible(bool(song.active_audio_path and os.path.isfile(song.active_audio_path)))

        # Full-bleed crisp background covering the entire .exe window!
        self._bg_root.set_background_path(song.active_background_path)

    def _refresh_bg_switch_ui(self) -> None:
        song = self._current_song
        if song is None or len(song.background_paths) < 2:
            self.btn_switch_bg.setVisible(False)
            self.btn_mini_bg.setVisible(False)
            return
        L = self._cfg.language
        total = len(song.background_paths)
        cur = max(0, min(song.selected_bg_index, total - 1)) + 1
        self.btn_switch_bg.setText(tr(L, "btn_switch_bg", cur=cur, total=total))
        tip = tr(L, "tooltip_switch_bg", cur=cur, total=total)
        self.btn_switch_bg.setToolTip(tip)
        self.btn_switch_bg.setVisible(True)
        self.btn_mini_bg.setToolTip(tip)
        self.btn_mini_bg.setVisible(True)

    def _switch_background(self, step: int = 1) -> None:
        song = self._current_song
        if song is None or len(song.background_paths) < 2:
            return
        new_bg = song.cycle_background(step)
        self._bg_root.set_background_path(new_bg)
        self._refresh_bg_switch_ui()

    def _jump_to_preview(self) -> None:
        if self._current_song and self._current_song.preview_time_ms > 0:
            target = self._current_song.preview_time_ms
            dur = self._audio.duration_ms
            if dur > 2000 and target >= dur - 500:
                target = max(0, dur - 1000)
            self._audio.seek(target)
            if not self._audio.is_playing:
                self._audio.play()

    def _open_song_folder(self) -> None:
        if self._current_song and self._current_song.active_audio_path:
            target = os.path.normpath(self._current_song.active_audio_path)
            if os.path.isfile(target):
                # Pass single command line so explorer /select,"..." works even when path contains commas
                subprocess.Popen(f'explorer.exe /select,"{target}"')

    # --- Transport Actions ---
    def _on_play_pause_clicked(self) -> None:
        if self._current_song is None:
            if self._filtered_songs:
                self.play_song(self._filtered_songs[0], autoplay=True)
            return
        self._audio.toggle_play_pause()

    def play_next(self) -> None:
        pool = self._filtered_songs if self._filtered_songs else self._all_songs
        if not pool:
            return
        if self._cfg.shuffle and len(pool) > 1:
            candidates = [s for s in pool if self._current_song is None or s.uid != self._current_song.uid]
            self.play_song(random.choice(candidates), autoplay=True)
            return
        cur_idx = -1
        if self._current_song is not None:
            for i, s in enumerate(pool):
                if s.uid == self._current_song.uid:
                    cur_idx = i
                    break
        self.play_song(pool[(cur_idx + 1) % len(pool)], autoplay=True)

    def play_previous(self) -> None:
        if self._current_song is not None and self._audio.position_ms > 3000:
            self._audio.seek(0)
            return
        if self._history_uids:
            prev_uid = self._history_uids.pop()
            for s in self._all_songs:
                if s.uid == prev_uid:
                    self.play_song(s, autoplay=True, push_history=False)
                    return
        pool = self._filtered_songs if self._filtered_songs else self._all_songs
        if not pool:
            return
        cur_idx = 0
        if self._current_song is not None:
            for i, s in enumerate(pool):
                if s.uid == self._current_song.uid:
                    cur_idx = i
                    break
        self.play_song(pool[(cur_idx - 1) % len(pool)], autoplay=True, push_history=False)

    def _on_track_finished(self) -> None:
        if self._cfg.repeat_mode == "one" and self._current_song is not None:
            self._audio.seek(0)
            self._audio.play()
        elif self._cfg.repeat_mode == "all":
            self.play_next()
        else:
            pool = self._filtered_songs if self._filtered_songs else self._all_songs
            if self._cfg.shuffle:
                self.play_next()
            elif self._current_song is not None and pool:
                for i, s in enumerate(pool):
                    if s.uid == self._current_song.uid and i + 1 < len(pool):
                        self.play_song(pool[i + 1], autoplay=True)
                        return

    def _toggle_shuffle(self) -> None:
        self._cfg.shuffle = self.btn_shuffle.isChecked()
        save_config(self._cfg)

    def _cycle_repeat(self) -> None:
        order = ["all", "one", "off"]
        idx = order.index(self._cfg.repeat_mode) if self._cfg.repeat_mode in order else 0
        self._cfg.repeat_mode = order[(idx + 1) % len(order)]
        self._update_repeat_button_label()
        save_config(self._cfg)

    def _update_repeat_button_label(self) -> None:
        L = self._cfg.language
        key = {"all": "repeat_all", "one": "repeat_one", "off": "repeat_off"}.get(self._cfg.repeat_mode, "repeat_all")
        self.btn_repeat.setText(tr(L, key))

    def _set_speed_mode(self, mode: str) -> None:
        self._cfg.speed_mode = mode
        rate_map = {"ht": 0.75, "normal": 1.0, "1.25x": 1.25, "dt": 1.5, "nc": 1.5}
        self._cfg.playback_rate = rate_map.get(mode, 1.0)
        self._audio.set_speed_mode(mode)
        self._sync_transport_controls()
        save_config(self._cfg)

    def _on_volume_changed(self, value: int) -> None:
        self._cfg.volume = value
        self._audio.set_volume(value)
        if value > 0 and self._audio.muted:
            self._audio.set_muted(False)
        self.lbl_vol.setText(f"{value}%")
        self._update_mute_icon()
        self._save_cfg_timer.start()

    def _toggle_mute(self) -> None:
        self._audio.set_muted(not self._audio.muted)
        self._update_mute_icon()

    def _update_mute_icon(self) -> None:
        if self._audio.muted or self._cfg.volume == 0:
            self.btn_mute.set_icon_kind("vol_mute")
        elif self._cfg.volume < 45:
            self.btn_mute.set_icon_kind("vol_low")
        else:
            self.btn_mute.set_icon_kind("vol_high")

    # --- Audio Callbacks ---
    def _on_audio_position(self, pos_ms: int) -> None:
        self.seek_bar.set_position(pos_ms)
        self.mini_seek_bar.set_position(pos_ms)
        cur_s = format_time_ms(pos_ms)
        tot_s = format_time_ms(self._audio.duration_ms)
        self.lbl_time_cur.setText(cur_s)
        self.mini_lbl_time.setText(f"{cur_s} / {tot_s}")

    def _on_audio_duration(self, dur_ms: int) -> None:
        self.seek_bar.set_duration(dur_ms)
        self.mini_seek_bar.set_duration(dur_ms)
        tot_s = format_time_ms(dur_ms)
        self.lbl_time_tot.setText(tot_s)
        self.mini_lbl_time.setText(f"{format_time_ms(self._audio.position_ms)} / {tot_s}")
        if self._current_song is not None and dur_ms > 0:
            self._current_song.length_ms = dur_ms

    def _on_playback_state(self, is_playing: bool) -> None:
        kind = "pause" if is_playing else "play"
        self.btn_play.set_icon_kind(kind)
        self.mini_btn_play.set_icon_kind(kind)

    def _on_nc_busy_changed(self, _busy: bool) -> None:
        # Refresh HUD immediately to show preparing indicator if needed
        snap = self._audio.tracker.sample(float(self._audio.position_ms), self._audio.playback_rate)
        self._on_bpm_updated(snap)

    def _on_bpm_updated(self, snapshot: BpmSnapshot) -> None:
        is_nc = self._audio.is_nightcore
        self.bpm_hud.update_state(
            snapshot,
            self._audio.is_playing,
            self._audio.playback_rate,
            is_nc=is_nc,
            nc_busy=self._audio.is_nightcore_busy,
        )
        self.mini_bpm_pill.update_state(snapshot, self._audio.is_playing, is_nc=is_nc)
        pulse, is_downbeat = self.bpm_hud.pulse_strength()
        self._bg_root.set_beat_pulse(pulse, is_downbeat, is_nc=is_nc)

    def _on_audio_error(self, err_detail: str) -> None:
        L = self._cfg.language
        if err_detail and not os.path.isfile(err_detail) and os.sep in err_detail:
            msg = tr(L, "err_audio_missing", path=err_detail)
        else:
            msg = tr(L, "err_audio_play", err=err_detail)
        self.lbl_meta_details.setText(f"⚠ {msg}")

    # --- Update Checker ---
    def start_update_check(self, check_fn=None) -> None:
        self._update_runner.start(current_version=__version__, check_fn=check_fn)

    def _on_auto_update_finished(self, res: UpdateCheckResult) -> None:
        if not res.has_update:
            return
        if self._cfg.skipped_update_version and res.latest_version == self._cfg.skipped_update_version:
            return
        self._apply_update_found(res, prompt_user=True)

    def _apply_update_found(self, res: UpdateCheckResult, prompt_user: bool = False) -> None:
        if not res.has_update:
            return
        self._update_result = res
        self._refresh_update_badge()
        if prompt_user and self.isVisible() and not self.isMinimized() and not self._mini_mode:
            self.open_update_dialog()

    def _refresh_update_badge(self) -> None:
        res = self._update_result
        if res is None or not res.has_update:
            self.btn_update_badge.setVisible(False)
            return
        if self._cfg.skipped_update_version and res.latest_version == self._cfg.skipped_update_version:
            self.btn_update_badge.setVisible(False)
            return
        L = self._cfg.language
        self.btn_update_badge.setText(tr(L, "btn_update_pill", ver=res.latest_version))
        self.btn_update_badge.setToolTip(tr(L, "tooltip_update_pill", ver=res.latest_version))
        self.btn_update_badge.setVisible(True)

    def _on_update_skipped(self, version: str) -> None:
        if version:
            self._cfg.skipped_update_version = version
            save_config(self._cfg)
            self._refresh_update_badge()

    def open_update_dialog(self, open_browser: bool = True) -> None:
        if self._update_result is None or not self._update_result.has_update:
            return
        dlg = UpdateDialog(self._update_result, self._cfg.language, self, open_browser=open_browser)
        dlg.exec()
        if dlg.action == "skip":
            self._on_update_skipped(self._update_result.latest_version)

    # --- Settings & About ---
    def open_about(self) -> None:
        dlg = AboutDialog(self._cfg.language, self)
        dlg.updateFound.connect(lambda res: self._apply_update_found(res, prompt_user=False))
        dlg.updateSkipped.connect(self._on_update_skipped)
        dlg.exec()

    def open_settings(self) -> None:
        dlg = SettingsDialog(self._cfg, self)
        if dlg.exec():
            save_config(self._cfg)
            self._bg_root.set_blur_strength(self._cfg.bg_blur_strength)
            self._bg_root.set_dim_percent(self._cfg.bg_dim_percent)
            if dlg.lang_changed:
                self._apply_language()
            self._refresh_now_playing_ui()
            if dlg.paths_changed:
                self.start_library_scan(force_full=True)

    def closeEvent(self, event) -> None:  # noqa: N802
        save_config(self._cfg)
        self._audio.cleanup()
        self._update_runner.cancel()
        if self._scan_thread is not None and self._scan_thread.isRunning():
            self._scan_thread.quit()
            self._scan_thread.wait(1500)
        super().closeEvent(event)
