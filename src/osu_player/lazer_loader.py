"""Loader for osu!lazer library via bundled C# Realm reader helper."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from typing import Callable, Dict, List, Optional, Set, Tuple

from .models import DifficultyTrack, LibraryCollection, SongItem
from .osu_parser import resolve_lazer_asset


def get_lazer_reader_exe() -> str:
    """Locate lazer_realm_reader.exe in both PyInstaller bundle and development layout."""
    candidates: List[str] = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            candidates.append(os.path.join(meipass, "lazer_reader", "lazer_realm_reader.exe"))
        exe_dir = os.path.dirname(sys.executable)
        candidates.append(os.path.join(exe_dir, "lazer_reader", "lazer_realm_reader.exe"))
        candidates.append(os.path.join(exe_dir, "_internal", "lazer_reader", "lazer_realm_reader.exe"))

    pkg_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(os.path.dirname(pkg_dir))
    candidates.append(os.path.join(project_root, "lazer_reader", "lib", "lazer_realm_reader.exe"))

    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return ""


def _hash_to_file_path(files_dir: str, sha256_hash: str) -> str:
    h = (sha256_hash or "").strip().lower()
    if len(h) < 3:
        return ""
    return os.path.join(files_dir, h[0], h[:2], h)


def load_lazer_library(
    lazer_dir: str,
    progress_cb: Optional[Callable[[int, int, str], None]] = None,
) -> Tuple[List[SongItem], List[LibraryCollection], List[str]]:
    """Read osu!lazer client.realm + files/ and return SongItems, Collections, and warnings."""
    warnings: List[str] = []
    if not lazer_dir or not os.path.isdir(lazer_dir):
        return [], [], warnings

    realm_path = os.path.join(lazer_dir, "client.realm")
    files_dir = os.path.join(lazer_dir, "files")
    if not os.path.isfile(realm_path):
        warnings.append(f"osu!lazer 資料夾找不到 client.realm：{lazer_dir}")
        return [], [], warnings

    reader_exe = get_lazer_reader_exe()
    if not reader_exe:
        warnings.append("找不到 osu!lazer 資料庫讀取元件 (lazer_realm_reader.exe)")
        return [], [], warnings

    if progress_cb:
        progress_cb(0, 100, "正在安全讀取 osu!lazer 資料庫 (client.realm)...")

    tmp_fd, tmp_json = tempfile.mkstemp(prefix="osu_lazer_dump_", suffix=".json")
    os.close(tmp_fd)
    try:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(
            [reader_exe, realm_path, "--out", tmp_json],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creationflags,
            timeout=120,
        )
        if proc.returncode != 0:
            err_msg = (proc.stderr or proc.stdout or "").strip()
            warnings.append(f"讀取 osu!lazer 資料庫失敗：{err_msg[:260]}")
            return [], [], warnings

        with open(tmp_json, "r", encoding="utf-8") as f:
            payload = json.load(f)
    except Exception as exc:
        warnings.append(f"解析 osu!lazer 資料庫發生錯誤：{exc}")
        return [], [], warnings
    finally:
        try:
            if os.path.exists(tmp_json):
                os.remove(tmp_json)
        except OSError:
            pass

    raw_sets = payload.get("beatmap_sets") or []
    raw_cols = payload.get("collections") or []
    total_sets = len(raw_sets)

    songs: List[SongItem] = []
    report_step = max(50, total_sets // 25) if total_sets > 0 else 50

    for idx, bset in enumerate(raw_sets):
        if progress_cb and (idx % report_step == 0 or idx == total_sets - 1):
            progress_cb(idx + 1, max(1, total_sets), f"正在載入 osu!lazer 曲目 ({idx + 1}/{total_sets})...")

        raw_files: Dict[str, str] = bset.get("files") or {}
        files_map: Dict[str, str] = {}
        bg_files_map: Dict[str, str] = {}
        hash_to_disk: Dict[str, str] = {}
        for logical_fn, fhash in raw_files.items():
            disk_path = _hash_to_file_path(files_dir, fhash)
            if disk_path:
                norm_fn = logical_fn.replace("\\", "/").strip().lstrip("/").lower()
                files_map[norm_fn] = disk_path
                hash_to_disk[fhash.lower()] = disk_path
                if norm_fn.endswith((".jpg", ".jpeg", ".png", ".bmp", ".webp", ".gif", ".tif", ".tiff")):
                    bg_files_map[norm_fn] = disk_path

        beatmaps = bset.get("beatmaps") or []
        if not beatmaps:
            continue

        set_id_str = str(bset.get("id") or idx)
        online_set_id = int(bset.get("online_id") or 0)
        date_added = float(bset.get("date_added") or 0.0)

        # Group by audio file within set
        by_audio: Dict[str, SongItem] = {}
        for bm in beatmaps:
            audio_name = (bm.get("audio_file") or "").strip()
            audio_path = resolve_lazer_asset(files_map, audio_name)
            if not audio_path:
                # Fallback: pick first audio-like file in set
                for fn_key, dpath in files_map.items():
                    if fn_key.endswith((".mp3", ".ogg", ".wav", ".flac", ".m4a")):
                        audio_path = dpath
                        audio_name = fn_key
                        break
            if not audio_path or not os.path.isfile(audio_path):
                continue

            bg_name = (bm.get("background_file") or "").strip()
            bg_path = resolve_lazer_asset(files_map, bg_name) if bg_name else ""
            if bg_path and not os.path.isfile(bg_path):
                bg_path = ""

            # Locate the .osu file via Beatmap.Hash (SHA-256) or matching .osu file in Files
            bm_hash = (bm.get("hash") or "").strip().lower()
            osu_path = hash_to_disk.get(bm_hash, "")
            if not osu_path and bm_hash:
                cand = _hash_to_file_path(files_dir, bm_hash)
                if os.path.isfile(cand):
                    osu_path = cand
            if not osu_path:
                # Try matching .osu in files_map
                for fn_key, dpath in files_map.items():
                    if fn_key.endswith(".osu") and os.path.isfile(dpath):
                        osu_path = dpath
                        break

            diff = DifficultyTrack(
                difficulty_name=(bm.get("difficulty_name") or "Normal").strip(),
                osu_path=osu_path,
                audio_path=audio_path,
                background_path=bg_path,
                creator=(bm.get("creator") or "").strip(),
                md5_hash=(bm.get("md5_hash") or "").strip().lower(),
                beatmap_id=int(bm.get("online_id") or 0),
                length_ms=max(0, int(round(float(bm.get("length") or 0.0)))),
                preview_time_ms=max(0, int(bm.get("preview_time") or 0)),
                star_rating=float(bm.get("star_rating") or 0.0),
                ruleset=(bm.get("ruleset") or "osu").strip() or "osu",
                initial_bpm=float(bm.get("bpm") or 0.0),
                osu_parsed=False,
                lazer_files_map=bg_files_map if bg_files_map else None,
            )

            akey = audio_path.lower()
            existing = by_audio.get(akey)
            if existing is None:
                uid = f"lazer:{set_id_str}::{os.path.basename(audio_path)}"
                song = SongItem(
                    uid=uid,
                    source="lazer",
                    title=(bm.get("title") or "").strip(),
                    title_unicode=(bm.get("title_unicode") or "").strip(),
                    artist=(bm.get("artist") or "").strip(),
                    artist_unicode=(bm.get("artist_unicode") or "").strip(),
                    creator=(bm.get("creator") or "").strip(),
                    source_work=(bm.get("source") or "").strip(),
                    tags=(bm.get("tags") or "").strip(),
                    beatmap_set_id=online_set_id,
                    audio_path=audio_path,
                    background_path=bg_path,
                    preview_time_ms=diff.preview_time_ms,
                    length_ms=diff.length_ms,
                    date_added=date_added,
                    difficulties=[diff],
                )
                by_audio[akey] = song
            else:
                existing.difficulties.append(diff)
                if not existing.background_path and bg_path:
                    existing.background_path = bg_path
                if not existing.title_unicode and bm.get("title_unicode"):
                    existing.title_unicode = bm["title_unicode"].strip()
                if not existing.artist_unicode and bm.get("artist_unicode"):
                    existing.artist_unicode = bm["artist_unicode"].strip()
                if diff.length_ms > existing.length_ms:
                    existing.length_ms = diff.length_ms

        for song in by_audio.values():
            song.difficulties.sort(key=lambda d: (d.star_rating, d.difficulty_name.lower()))
            song.selected_diff_index = len(song.difficulties) - 1
            song.update_bpm_stats()
            song.build_search_blob()
            songs.append(song)

    collections: List[LibraryCollection] = []
    for col in raw_cols:
        name = (col.get("name") or "").strip()
        hashes: Set[str] = {h.strip().lower() for h in (col.get("hashes") or []) if h}
        if name:
            collections.append(LibraryCollection(name=name, source="lazer", md5_hashes=hashes))

    return songs, collections, warnings
