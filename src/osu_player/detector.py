"""Auto-detector for host osu!stable & osu!lazer installations and user config storage."""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import json
import os
import re
from dataclasses import asdict, dataclass
from typing import List, Optional, Tuple

try:
    import winreg
except ImportError:  # pragma: no cover
    winreg = None


@dataclass
class AppConfig:
    stable_path: str = ""
    lazer_path: str = ""
    enable_stable: bool = True
    enable_lazer: bool = True
    volume: int = 75
    shuffle: bool = False
    repeat_mode: str = "all"  # "all", "one", "off"
    playback_rate: float = 1.0
    speed_mode: str = "normal"  # "ht", "normal", "1.25x", "dt", "nc"
    language: str = "zh_TW"     # "zh_TW", "en", "ja"
    show_romanized_sub: bool = False
    bg_blur_strength: int = 0   # 0 = crisp full-bleed song background covering entire window
    bg_dim_percent: int = 28    # 0..75 darkness scrim for contrast
    mini_always_on_top: bool = True
    last_song_uid: str = ""
    sort_mode: str = "title"  # "title", "artist", "bpm", "recent"
    auto_check_updates: bool = True
    skipped_update_version: str = ""


def get_config_path() -> str:
    override = os.environ.get("OSU_PLAYER_CONFIG_DIR", "").strip()
    if override:
        cfg_dir = override
    else:
        appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
        cfg_dir = os.path.join(appdata, "OsuMusicPlayer")
    return os.path.join(cfg_dir, "config.json")


def _coerce_bool(val, default: bool) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    return default


def _coerce_int(val, default: int, lo: int, hi: int) -> int:
    if isinstance(val, bool) or val is None:
        return default
    try:
        return max(lo, min(hi, int(val)))
    except (TypeError, ValueError):
        return default


def _coerce_float(val, default: float, lo: float, hi: float) -> float:
    if isinstance(val, bool) or val is None:
        return default
    try:
        f = float(val)
        if f != f:  # NaN
            return default
        return max(lo, min(hi, f))
    except (TypeError, ValueError):
        return default


def _coerce_str(val, default: str) -> str:
    return val if isinstance(val, str) else default


def load_config() -> AppConfig:
    path = get_config_path()
    if not os.path.isfile(path):
        return AppConfig()
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return AppConfig()
        cfg = AppConfig()
        cfg.stable_path = _coerce_str(data.get("stable_path"), cfg.stable_path)
        cfg.lazer_path = _coerce_str(data.get("lazer_path"), cfg.lazer_path)
        cfg.enable_stable = _coerce_bool(data.get("enable_stable"), cfg.enable_stable)
        cfg.enable_lazer = _coerce_bool(data.get("enable_lazer"), cfg.enable_lazer)
        cfg.volume = _coerce_int(data.get("volume"), cfg.volume, 0, 100)
        cfg.shuffle = _coerce_bool(data.get("shuffle"), cfg.shuffle)
        rm = _coerce_str(data.get("repeat_mode"), cfg.repeat_mode)
        cfg.repeat_mode = rm if rm in ("all", "one", "off") else "all"
        cfg.playback_rate = _coerce_float(data.get("playback_rate"), cfg.playback_rate, 0.5, 2.0)
        sm = _coerce_str(data.get("speed_mode"), cfg.speed_mode)
        cfg.speed_mode = sm if sm in ("ht", "normal", "1.25x", "dt", "nc") else "normal"
        cfg.language = _coerce_str(data.get("language"), cfg.language) or "zh_TW"
        cfg.show_romanized_sub = _coerce_bool(data.get("show_romanized_sub"), cfg.show_romanized_sub)
        cfg.bg_blur_strength = _coerce_int(data.get("bg_blur_strength"), cfg.bg_blur_strength, 0, 40)
        cfg.bg_dim_percent = _coerce_int(data.get("bg_dim_percent"), cfg.bg_dim_percent, 0, 75)
        cfg.mini_always_on_top = _coerce_bool(data.get("mini_always_on_top"), cfg.mini_always_on_top)
        cfg.last_song_uid = _coerce_str(data.get("last_song_uid"), cfg.last_song_uid)
        sort_m = _coerce_str(data.get("sort_mode"), cfg.sort_mode)
        cfg.sort_mode = sort_m if sort_m in ("title", "artist", "bpm", "recent") else "title"
        cfg.auto_check_updates = _coerce_bool(data.get("auto_check_updates"), cfg.auto_check_updates)
        cfg.skipped_update_version = _coerce_str(data.get("skipped_update_version"), cfg.skipped_update_version)
        return cfg
    except Exception:
        return AppConfig()


def save_config(cfg: AppConfig) -> None:
    path = get_config_path()
    tmp_path = path + ".tmp"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(asdict(cfg), f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, path)
    except OSError:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass


def _find_running_osu_process_dirs() -> List[str]:
    """Inspect running processes for osu!.exe using Win32 Toolhelp32 + QueryFullProcessImageNameW."""
    dirs: List[str] = []
    if os.name != "nt":
        return dirs
    try:
        TH32CS_SNAPPROCESS = 0x00000002
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", wintypes.LONG),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if snap == wintypes.HANDLE(-1).value:
            return dirs
        try:
            pe = PROCESSENTRY32W()
            pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            ok = kernel32.Process32FirstW(snap, ctypes.byref(pe))
            while ok:
                exe_name = (pe.szExeFile or "").lower()
                if exe_name == "osu!.exe":
                    hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pe.th32ProcessID)
                    if hproc:
                        try:
                            buf = ctypes.create_unicode_buffer(1024)
                            sz = wintypes.DWORD(len(buf))
                            if kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(sz)):
                                d = os.path.dirname(buf.value)
                                if d and d not in dirs:
                                    dirs.append(d)
                        finally:
                            kernel32.CloseHandle(hproc)
                ok = kernel32.Process32NextW(snap, ctypes.byref(pe))
        finally:
            kernel32.CloseHandle(snap)
    except Exception:
        pass
    return dirs


def _extract_exe_dir_from_command(cmd: str) -> str:
    if not cmd:
        return ""
    s = cmd.strip()
    m = re.match(r'^"([^"]+?\.exe)"', s, re.IGNORECASE)
    if m:
        return os.path.dirname(m.group(1))
    m = re.match(r'^([^\s]+?\.exe)', s, re.IGNORECASE)
    if m:
        return os.path.dirname(m.group(1))
    return ""


def _read_registry_osu_dirs() -> List[str]:
    dirs: List[str] = []
    if winreg is None:
        return dirs

    reg_queries = [
        (winreg.HKEY_CLASSES_ROOT, r"osu!\shell\open\command", ""),
        (winreg.HKEY_CLASSES_ROOT, r"osu\shell\open\command", ""),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Classes\osu!\shell\open\command", ""),
        (winreg.HKEY_CURRENT_USER, r"Software\Classes\osu!\shell\open\command", ""),
        (winreg.HKEY_CURRENT_USER, r"Software\osu!", ""),
    ]
    for root_key, subkey, val_name in reg_queries:
        try:
            with winreg.OpenKey(root_key, subkey) as k:
                val, _ = winreg.QueryValueEx(k, val_name)
                if isinstance(val, str):
                    d = _extract_exe_dir_from_command(val) if ".exe" in val.lower() else val.strip().strip('"')
                    if d and os.path.isdir(d) and d not in dirs:
                        dirs.append(d)
        except OSError:
            continue

    # Check Uninstall entries for osu!
    for uninstall_root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for path in (
            r"Software\Microsoft\Windows\CurrentVersion\Uninstall",
            r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
        ):
            try:
                with winreg.OpenKey(uninstall_root, path) as base:
                    i = 0
                    while True:
                        try:
                            sub_name = winreg.EnumKey(base, i)
                            i += 1
                        except OSError:
                            break
                        if "osu" not in sub_name.lower():
                            continue
                        try:
                            with winreg.OpenKey(base, sub_name) as sk:
                                for vname in ("InstallLocation", "DisplayIcon"):
                                    try:
                                        v, _ = winreg.QueryValueEx(sk, vname)
                                        if isinstance(v, str) and v:
                                            d = os.path.dirname(v.strip('"')) if v.lower().endswith(".exe") else v.strip('"')
                                            if d and os.path.isdir(d) and d not in dirs:
                                                dirs.append(d)
                                    except OSError:
                                        pass
                        except OSError:
                            continue
            except OSError:
                continue

    return dirs


def _is_lazer_install_dir(path: str) -> bool:
    """Return True if `path` is an osu!lazer binary/launcher/data directory (Velopack, Squirrel, or data dir)."""
    if not path or not os.path.isdir(path):
        return False
    if os.path.isfile(os.path.join(path, "osu.Game.dll")):
        return True
    # Velopack installer layout (%LOCALAPPDATA%\osulazer with stub osu!.exe + current\osu.Game.dll)
    if os.path.isfile(os.path.join(path, "current", "osu.Game.dll")):
        return True
    if os.path.isfile(os.path.join(path, "velopack.log")):
        return True
    # osu!lazer user data folder (client.realm + files)
    if os.path.isfile(os.path.join(path, "client.realm")) and os.path.isdir(os.path.join(path, "files")):
        return True
    # Legacy Squirrel installer layout (app-202x.xxx.x\osu.Game.dll)
    try:
        for entry in os.scandir(path):
            if entry.is_dir() and entry.name.lower().startswith("app-"):
                if os.path.isfile(os.path.join(entry.path, "osu.Game.dll")):
                    return True
    except OSError:
        pass
    return False


def _has_stable_library_content(path: str) -> bool:
    """True if `path` actually has osu!.db, a Songs directory, custom BeatmapDirectory, or beatmap subfolders."""
    if not path or not os.path.isdir(path) or _is_lazer_install_dir(path):
        return False
    if os.path.isfile(os.path.join(path, "osu!.db")):
        return True
    if os.path.isdir(os.path.join(path, "Songs")):
        return True
    custom_songs = _read_stable_cfg_beatmap_dir(path)
    if custom_songs and os.path.isdir(custom_songs):
        return True
    # Check if user directly selected a Songs folder (contains subfolders with .osu files)
    try:
        checked = 0
        for entry in os.scandir(path):
            if entry.is_dir():
                checked += 1
                try:
                    for sub in os.scandir(entry.path):
                        if sub.is_file() and sub.name.lower().endswith(".osu"):
                            return True
                except OSError:
                    pass
                if checked >= 12:
                    break
    except OSError:
        pass
    return False


def is_valid_stable_dir(path: str) -> bool:
    """True if path is an osu!stable root folder OR a direct Songs/ folder containing beatmaps."""
    if not path or not os.path.isdir(path):
        return False
    if _is_lazer_install_dir(path):
        return False
    if _has_stable_library_content(path):
        return True
    if os.path.isfile(os.path.join(path, "osu!.exe")):
        return True
    return False


def resolve_stable_songs_dir(stable_path: str) -> Tuple[str, str]:
    """Given a stable osu! root or Songs folder, return (osu_db_path_or_empty, songs_dir)."""
    if not stable_path or not os.path.isdir(stable_path):
        return "", ""

    db_path = os.path.join(stable_path, "osu!.db")
    has_db = os.path.isfile(db_path)

    # Check osu!.<username>.cfg for custom BeatmapDirectory
    custom_songs = _read_stable_cfg_beatmap_dir(stable_path)
    if custom_songs and os.path.isdir(custom_songs):
        return (db_path if has_db else ""), custom_songs

    default_songs = os.path.join(stable_path, "Songs")
    if os.path.isdir(default_songs):
        return (db_path if has_db else ""), default_songs

    # If user directly picked the Songs folder itself:
    parent_db = os.path.join(os.path.dirname(stable_path), "osu!.db")
    if os.path.basename(stable_path).lower() == "songs" and os.path.isfile(parent_db):
        return parent_db, stable_path
    return (db_path if has_db else ""), stable_path


def _read_stable_cfg_beatmap_dir(stable_root: str) -> str:
    """Read BeatmapDirectory from osu!.<WindowsUser>.cfg if customized."""
    try:
        cfg_files = [
            e.path for e in os.scandir(stable_root)
            if e.is_file() and e.name.lower().startswith("osu!.") and e.name.lower().endswith(".cfg")
        ]
    except OSError:
        return ""

    # Prefer current Windows user's cfg first
    cur_user = (os.environ.get("USERNAME") or "").lower()
    cfg_files.sort(key=lambda p: (0 if cur_user and f"osu!.{cur_user}.cfg" == os.path.basename(p).lower() else 1, p))

    for cfg_path in cfg_files:
        try:
            with open(cfg_path, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    s = line.strip()
                    if s.lower().startswith("beatmapdirectory"):
                        _, sep, val = s.partition("=")
                        if sep:
                            raw_dir = val.strip()
                            if raw_dir:
                                if os.path.isabs(raw_dir):
                                    return raw_dir
                                return os.path.normpath(os.path.join(stable_root, raw_dir))
        except OSError:
            continue
    return ""


def is_valid_lazer_dir(path: str) -> bool:
    if not path or not os.path.isdir(path):
        return False
    return os.path.isfile(os.path.join(path, "client.realm")) and os.path.isdir(os.path.join(path, "files"))


def _read_lazer_storage_ini(default_lazer_dir: str) -> str:
    """osu!lazer stores custom data folder in %AppData%\\osu\\storage.ini (FullPath = ...)."""
    ini_path = os.path.join(default_lazer_dir, "storage.ini")
    if not os.path.isfile(ini_path):
        return ""
    try:
        with open(ini_path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                s = line.strip()
                if s.lower().startswith("fullpath"):
                    _, sep, val = s.partition("=")
                    if sep:
                        p = val.strip().strip('"')
                        if p:
                            return p
    except OSError:
        pass
    return ""


def detect_osu_stable() -> str:
    """Auto-detect local osu!stable installation directory."""
    candidates: List[str] = []
    candidates.extend(_find_running_osu_process_dirs())
    candidates.extend(_read_registry_osu_dirs())

    local_app = os.environ.get("LOCALAPPDATA") or ""
    prog_x86 = os.environ.get("PROGRAMFILES(X86)") or r"C:\Program Files (x86)"
    user_home = os.path.expanduser("~")

    common = [
        os.path.join(local_app, "osu!") if local_app else "",
        r"C:\osu!",
        r"D:\osu!",
        r"E:\osu!",
        r"F:\osu!",
        r"C:\Games\osu!",
        r"D:\Games\osu!",
        r"E:\Games\osu!",
        os.path.join(prog_x86, "osu!"),
        os.path.join(user_home, "osu!"),
    ]
    candidates.extend(common)

    seen = set()
    fallback_dir = ""
    for path in candidates:
        if not path:
            continue
        norm = os.path.normpath(path)
        key = norm.lower()
        if key in seen:
            continue
        seen.add(key)
        # Skip osu!lazer binary/launcher directories (Velopack / Squirrel / direct)
        if _is_lazer_install_dir(norm):
            continue
        # Prefer directories that actually contain osu!.db / Songs / beatmaps over bare osu!.exe stubs
        if _has_stable_library_content(norm):
            return norm
        if not fallback_dir and is_valid_stable_dir(norm):
            fallback_dir = norm
    return fallback_dir


def detect_osu_lazer() -> str:
    """Auto-detect local osu!lazer data directory (containing client.realm & files/)."""
    appdata = os.environ.get("APPDATA") or ""
    local_app = os.environ.get("LOCALAPPDATA") or ""
    candidates: List[str] = []

    if appdata:
        default_dir = os.path.join(appdata, "osu")
        custom_from_ini = _read_lazer_storage_ini(default_dir)
        if custom_from_ini:
            candidates.append(custom_from_ini)
        candidates.append(default_dir)

    if local_app:
        candidates.append(os.path.join(local_app, "osu"))

    candidates.extend([
        r"D:\osu-lazer",
        r"D:\Games\osu-lazer",
        r"E:\osu-lazer",
        r"C:\osu-lazer",
    ])

    seen = set()
    for path in candidates:
        if not path:
            continue
        norm = os.path.normpath(path)
        key = norm.lower()
        if key in seen:
            continue
        seen.add(key)
        if is_valid_lazer_dir(norm):
            return norm
    return ""
