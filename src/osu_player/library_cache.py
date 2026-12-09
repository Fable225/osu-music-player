"""Fast binary library cache with per-source (osu!stable & osu!lazer) change fingerprinting."""
from __future__ import annotations

import os
import pickle
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

from .detector import (
    AppConfig,
    detect_osu_lazer,
    detect_osu_stable,
    get_config_path,
    is_valid_lazer_dir,
    is_valid_stable_dir,
    resolve_stable_songs_dir,
)
from .models import LibraryScanResult

CACHE_SCHEMA_VERSION = 1


@dataclass
class LibraryCacheEntry:
    schema_version: int
    stable_fp: Tuple[Any, ...]
    lazer_fp: Tuple[Any, ...]
    result: LibraryScanResult


def get_library_cache_path() -> str:
    cfg_dir = os.path.dirname(get_config_path())
    return os.path.join(cfg_dir, f"library_cache_v{CACHE_SCHEMA_VERSION}.pkl")


def _file_stat_sig(path: str) -> Optional[Tuple[int, int]]:
    if not path:
        return None
    try:
        st = os.stat(path)
        return (int(st.st_size), int(st.st_mtime_ns))
    except OSError:
        return None


def _dir_entries_sig(folder: str) -> Optional[Tuple[int, int]]:
    """Lightweight directory fingerprint when osu!.db is absent (direct Songs/ folder mode)."""
    if not folder or not os.path.isdir(folder):
        return None
    try:
        st = os.stat(folder)
        count = 0
        for entry in os.scandir(folder):
            if entry.is_dir():
                count += 1
        return (int(st.st_mtime_ns), count)
    except OSError:
        return None


def resolve_effective_paths(cfg: AppConfig) -> Tuple[str, str, str, str]:
    """Resolve effective (stable_path, stable_db_path, stable_songs_dir, lazer_path) without scanning."""
    stable_path = (cfg.stable_path or "").strip()
    if cfg.enable_stable:
        if not stable_path or not is_valid_stable_dir(stable_path):
            detected = detect_osu_stable()
            if detected:
                stable_path = detected
    else:
        stable_path = ""

    db_path = ""
    songs_dir = ""
    if cfg.enable_stable and stable_path and is_valid_stable_dir(stable_path):
        db_path, songs_dir = resolve_stable_songs_dir(stable_path)
    else:
        stable_path = ""

    lazer_path = (cfg.lazer_path or "").strip()
    if cfg.enable_lazer:
        if not lazer_path or not is_valid_lazer_dir(lazer_path):
            detected = detect_osu_lazer()
            if detected:
                lazer_path = detected
    else:
        lazer_path = ""

    if not (cfg.enable_lazer and lazer_path and is_valid_lazer_dir(lazer_path)):
        lazer_path = ""

    return stable_path, db_path, songs_dir, lazer_path


def compute_source_fingerprints(
    cfg: AppConfig,
) -> Tuple[Tuple[Any, ...], Tuple[Any, ...], Tuple[str, str, str, str]]:
    """Compute fast (<1ms) stat fingerprints for osu!stable and osu!lazer independently."""
    stable_path, db_path, songs_dir, lazer_path = resolve_effective_paths(cfg)

    if cfg.enable_stable and stable_path:
        norm_s = os.path.normcase(os.path.abspath(stable_path))
        norm_songs = os.path.normcase(os.path.abspath(songs_dir)) if songs_dir else ""
        if db_path and os.path.isfile(db_path):
            col_db = os.path.join(os.path.dirname(db_path), "collection.db")
            stable_fp: Tuple[Any, ...] = (
                "stable_db",
                norm_s,
                norm_songs,
                _file_stat_sig(db_path),
                _file_stat_sig(col_db),
            )
        else:
            col_db = os.path.join(stable_path, "collection.db")
            stable_fp = (
                "stable_dir",
                norm_s,
                norm_songs,
                _dir_entries_sig(songs_dir),
                _file_stat_sig(col_db),
            )
    else:
        stable_fp = ("stable_off",)

    if cfg.enable_lazer and lazer_path:
        norm_l = os.path.normcase(os.path.abspath(lazer_path))
        realm_path = os.path.join(lazer_path, "client.realm")
        lazer_fp: Tuple[Any, ...] = (
            "lazer_realm",
            norm_l,
            _file_stat_sig(realm_path),
        )
    else:
        lazer_fp = ("lazer_off",)

    return stable_fp, lazer_fp, (stable_path, db_path, songs_dir, lazer_path)


def load_library_cache() -> Optional[LibraryCacheEntry]:
    """Load cached LibraryScanResult rapidly (~0.15-0.3s for 15k+ tracks). Returns None if missing/corrupt."""
    path = get_library_cache_path()
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "rb") as f:
            obj = pickle.load(f)
        if not isinstance(obj, LibraryCacheEntry):
            return None
        if obj.schema_version != CACHE_SCHEMA_VERSION:
            return None
        if not isinstance(obj.result, LibraryScanResult):
            return None
        return obj
    except Exception:
        return None


def save_library_cache(
    stable_fp: Tuple[Any, ...],
    lazer_fp: Tuple[Any, ...],
    result: LibraryScanResult,
) -> bool:
    """Atomically save LibraryScanResult + source fingerprints to disk."""
    path = get_library_cache_path()
    tmp_path = path + ".tmp"
    entry = LibraryCacheEntry(
        schema_version=CACHE_SCHEMA_VERSION,
        stable_fp=stable_fp,
        lazer_fp=lazer_fp,
        result=result,
    )
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp_path, "wb") as f:
            pickle.dump(entry, f, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp_path, path)
        return True
    except OSError:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        return False


def clear_library_cache() -> None:
    path = get_library_cache_path()
    try:
        if os.path.isfile(path):
            os.remove(path)
    except OSError:
        pass
