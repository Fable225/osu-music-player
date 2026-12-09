"""Application bootstrap, crash handler, icon loader, and optional frozen bundle self-verification."""
from __future__ import annotations

import ctypes
import json
import os
import ssl
import sys
import traceback

from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from PySide6.QtMultimedia import QMediaFormat
from PySide6.QtWidgets import QApplication

from .detector import get_config_path
from .lazer_loader import get_lazer_reader_exe
from .nc_streamer import NightcoreStreamPlayer
from .ui.main_window import OsuMusicPlayerWindow


def get_asset_path(rel_path: str) -> str:
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            p = os.path.join(meipass, "assets", rel_path)
            if os.path.isfile(p):
                return p
    pkg_dir = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(os.path.dirname(pkg_dir))
    return os.path.join(root, "assets", rel_path)


def _close_pyi_splash() -> None:
    try:
        import pyi_splash  # type: ignore

        pyi_splash.close()
    except Exception:
        pass


def _report_fatal_error(exc_text: str) -> None:
    _close_pyi_splash()
    log_path = ""
    try:
        cfg_dir = os.path.dirname(get_config_path())
        os.makedirs(cfg_dir, exist_ok=True)
        log_path = os.path.join(cfg_dir, "crash.log")
        with open(log_path, "w", encoding="utf-8") as f:
            f.write(exc_text)
    except OSError:
        pass
    if os.name == "nt":
        try:
            msg = f"OsuMusicPlayer 啟動或執行發生錯誤：\n\n{exc_text[:900]}"
            if log_path:
                msg += f"\n\n完整記錄已保存至：\n{log_path}"
            ctypes.windll.user32.MessageBoxW(0, msg, "osu! Music Player Error", 0x10)
        except Exception:
            pass


def _install_excepthook() -> None:
    def _hook(exc_type, exc_value, exc_tb) -> None:
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        _report_fatal_error(text)

    sys.excepthook = _hook


def _run_bundle_verify(report_path: str) -> int:
    app = QApplication(sys.argv)
    mf = QMediaFormat()
    formats = [f.name for f in mf.supportedFileFormats(QMediaFormat.ConversionMode.Decode)]
    reader_exe = get_lazer_reader_exe()
    win = OsuMusicPlayerWindow(auto_scan=False)
    win.show()

    try:
        ssl_ok = ssl.create_default_context() is not None
    except Exception:
        ssl_ok = False

    report = {
        "frozen": bool(getattr(sys, "frozen", False)),
        "lazer_reader_found": bool(reader_exe and os.path.isfile(reader_exe)),
        "lazer_reader_path": reader_exe,
        "icon_found": os.path.isfile(get_asset_path("app_icon.ico")),
        "app_icon_png_found": os.path.isfile(get_asset_path("app_icon.png")),
        "alignment_lab_logo_found": os.path.isfile(get_asset_path("alignment_lab_logo.png")),
        "chevron_found": os.path.isfile(get_asset_path("chevron_down.png")),
        "nc_stream_available": NightcoreStreamPlayer().is_available,
        "ssl_available": ssl_ok,
        "formats": formats,
        "has_mp3": "MP3" in formats,
        "has_ogg": "Ogg" in formats,
        "window_visible": win.isVisible(),
    }

    def finish() -> None:
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        win.close()
        app.quit()

    QTimer.singleShot(300, finish)
    app.exec()
    ok = (
        report["lazer_reader_found"]
        and report["nc_stream_available"]
        and report["ssl_available"]
        and report["has_mp3"]
        and report["has_ogg"]
        and report["icon_found"]
        and report["app_icon_png_found"]
        and report["alignment_lab_logo_found"]
    )
    return 0 if ok else 1


def run_app() -> int:
    if "--verify-bundle" in sys.argv:
        idx = sys.argv.index("--verify-bundle")
        report_path = sys.argv[idx + 1] if idx + 1 < len(sys.argv) else "verify_report.json"
        return _run_bundle_verify(report_path)

    _install_excepthook()
    try:
        app = QApplication(sys.argv)
        app.setApplicationName("OsuMusicPlayer")
        app.setApplicationDisplayName("osu! 音樂播放器")

        icon_path = get_asset_path("app_icon.ico")
        if os.path.isfile(icon_path):
            app.setWindowIcon(QIcon(icon_path))

        win = OsuMusicPlayerWindow()
        win.show()
        win.raise_()
        win.activateWindow()
        _close_pyi_splash()
        return app.exec()
    except Exception:
        _report_fatal_error(traceback.format_exc())
        return 1
