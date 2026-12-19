"""Unified osu!stable + osu!lazer music library loader and lazy .osu enricher."""
from __future__ import annotations

import hashlib
import os
import threading
from typing import Callable, Dict, List, Optional

from .detector import (
    AppConfig,
    detect_osu_lazer,
    detect_osu_stable,
    is_valid_lazer_dir,
    is_valid_stable_dir,
    resolve_stable_songs_dir,
)
from .lazer_loader import load_lazer_library
from .library_cache import (
    LibraryCacheEntry,
    compute_source_fingerprints,
    load_library_cache,
    save_library_cache,
)
from .models import DifficultyTrack, LibraryCollection, LibraryScanResult, SongItem
from .osu_db_parser import parse_collection_db, parse_osu_db, scan_songs_folder
from .osu_parser import (
    find_fallback_background_in_folder,
    parse_osu_backgrounds,
    parse_osu_file,
    resolve_lazer_asset,
    resolve_stable_asset,
)


_LIBRARY_DATA_LOCK = threading.RLock()


def _resolve_diff_bg_filenames(song: SongItem, diff: DifficultyTrack, filenames: List[str]) -> List[str]:
    resolved: List[str] = []
    folder = os.path.dirname(diff.osu_path) if diff.osu_path else ""
    for fn in filenames:
        if not fn:
            continue
        bg = ""
        if song.source == "stable" and folder:
            bg = resolve_stable_asset(folder, fn)
        elif song.source == "lazer" and diff.lazer_files_map:
            bg = resolve_lazer_asset(diff.lazer_files_map, fn)
        if bg and os.path.isfile(bg) and bg not in resolved:
            resolved.append(bg)
    return resolved


def _file_digest(path: str) -> bytes:
    h = hashlib.blake2b(digest_size=16)
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.digest()


def _dedupe_image_paths(paths: List[str]) -> List[str]:
    """Deduplicate by normalized path, then drop exact byte-identical image copies."""
    by_path: List[str] = []
    seen_norm: set[str] = set()
    for p in paths:
        if not p or not os.path.isfile(p):
            continue
        try:
            if os.path.getsize(p) <= 0:
                continue
        except OSError:
            continue
        norm = os.path.normcase(os.path.abspath(p))
        if norm not in seen_norm:
            seen_norm.add(norm)
            by_path.append(p)

    if len(by_path) <= 1:
        return by_path

    # Only hash files that share the exact same byte size (zero extra I/O when sizes differ)
    size_map: Dict[int, List[str]] = {}
    for p in by_path:
        try:
            sz = os.path.getsize(p)
        except OSError:
            continue
        size_map.setdefault(sz, []).append(p)

    unique: List[str] = []
    seen_digests_by_size: Dict[int, set[bytes]] = {}
    for p in by_path:
        try:
            sz = os.path.getsize(p)
        except OSError:
            continue
        if len(size_map.get(sz, ())) <= 1:
            unique.append(p)
            continue
        try:
            digest = _file_digest(p)
        except OSError:
            unique.append(p)
            continue
        seen_for_sz = seen_digests_by_size.setdefault(sz, set())
        if digest not in seen_for_sz:
            seen_for_sz.add(digest)
            unique.append(p)
    return unique


def discover_song_backgrounds(song: SongItem) -> List[str]:
    """Collect all unique background images declared across all difficulties of a beatmapset."""
    if song.backgrounds_scanned:
        return song.background_paths
    song.backgrounds_scanned = True

    active = song.active_diff
    ordered_diffs: List[DifficultyTrack] = []
    if active is not None:
        ordered_diffs.append(active)
    for d in reversed(song.difficulties):
        if d is not active:
            ordered_diffs.append(d)

    candidates: List[str] = []
    for d in ordered_diffs:
        if d.background_path:
            candidates.append(d.background_path)
        for p in d.background_paths:
            if p:
                candidates.append(p)

        if not d.osu_parsed and d.osu_path and os.path.isfile(d.osu_path):
            bg_names = parse_osu_backgrounds(d.osu_path)
            if bg_names:
                resolved = _resolve_diff_bg_filenames(song, d, bg_names)
                if resolved:
                    for rp in resolved:
                        if rp not in d.background_paths:
                            d.background_paths.append(rp)
                    if not d.background_path:
                        d.background_path = resolved[0]
                    candidates.extend(resolved)

    if song.background_path:
        candidates.append(song.background_path)

    unique = _dedupe_image_paths(candidates)

    if not unique and song.source == "stable":
        ref_path = (active.osu_path or active.audio_path) if active is not None else song.audio_path
        folder = os.path.dirname(ref_path) if ref_path else ""
        if folder:
            fb = find_fallback_background_in_folder(folder)
            if fb:
                unique = [fb]

    song.background_paths = unique
    if unique:
        song.background_path = unique[0]
        if not (0 <= song.selected_bg_index < len(unique)):
            song.selected_bg_index = 0
    else:
        song.selected_bg_index = 0
    return song.background_paths


def enrich_difficulty(song: SongItem, diff: Optional[DifficultyTrack] = None) -> None:
    """Lazily parse the difficulty's .osu file for exact [TimingPoints] (with meter) & all [Events] BGs."""
    with _LIBRARY_DATA_LOCK:
        _enrich_difficulty_locked(song, diff=diff)


def _enrich_difficulty_locked(song: SongItem, diff: Optional[DifficultyTrack] = None) -> None:
    target = diff or song.active_diff
    if target is not None and not target.osu_parsed:
        target.osu_parsed = True

        if target.osu_path and os.path.isfile(target.osu_path):
            try:
                parsed = parse_osu_file(target.osu_path, parse_hitobjects_end=(target.length_ms <= 0))
                if parsed.timing_points:
                    target.timing_points = parsed.timing_points
                    target.initial_bpm = parsed.timing_points[0].bpm
                if parsed.title_unicode and not song.title_unicode:
                    song.title_unicode = parsed.title_unicode
                if parsed.artist_unicode and not song.artist_unicode:
                    song.artist_unicode = parsed.artist_unicode
                if parsed.source and not song.source_work:
                    song.source_work = parsed.source
                if parsed.preview_time > 0 and target.preview_time_ms <= 0:
                    target.preview_time_ms = parsed.preview_time
                if parsed.last_object_time_ms > 0 and target.length_ms <= 0:
                    target.length_ms = parsed.last_object_time_ms
                    if target.length_ms > song.length_ms:
                        song.length_ms = target.length_ms

                # Resolve all background images declared in [Events]
                bg_names = list(parsed.background_filenames)
                if parsed.background_filename and parsed.background_filename not in bg_names:
                    bg_names.insert(0, parsed.background_filename)
                resolved_bgs = _resolve_diff_bg_filenames(song, target, bg_names)
                if resolved_bgs:
                    target.background_paths = resolved_bgs
                    target.background_path = resolved_bgs[0]
            except Exception:
                pass

        # Fallback background discovery for stable folders
        if not target.background_path and song.source == "stable":
            folder = os.path.dirname(target.osu_path or target.audio_path)
            if folder:
                fb = find_fallback_background_in_folder(folder)
                if fb:
                    target.background_path = fb
                    if fb not in target.background_paths:
                        target.background_paths.append(fb)

        # Also ensure audio path exists via case-insensitive fallback for stable
        if song.source == "stable" and target.audio_path and not os.path.isfile(target.audio_path):
            folder = os.path.dirname(target.audio_path)
            fixed = resolve_stable_asset(folder, os.path.basename(target.audio_path))
            if fixed:
                target.audio_path = fixed
                song.audio_path = fixed

        if target.background_path and not song.background_path:
            song.background_path = target.background_path

        song.update_bpm_stats()

    # Discover all unique backgrounds across every difficulty of this beatmapset
    if diff is None:
        discover_song_backgrounds(song)


def _map_collections_onto_songs(
    all_songs: List[SongItem],
    all_collections: List[LibraryCollection],
) -> None:
    for s in all_songs:
        s.collections.clear()
    if not all_collections or not all_songs:
        return
    md5_to_songs: Dict[str, List[SongItem]] = {}
    for s in all_songs:
        for d in s.difficulties:
            if d.md5_hash:
                md5_to_songs.setdefault(d.md5_hash, []).append(s)
    for col in all_collections:
        col_key = col.key
        for h in col.md5_hashes:
            for s in md5_to_songs.get(h, ()):
                if s.source == col.source:
                    s.collections.add(col_key)


def _scan_stable_only(
    stable_path: str,
    db_path: str,
    stable_songs_dir: str,
    progress_cb: Optional[Callable[[int, int, str], None]] = None,
) -> tuple[List[SongItem], List[LibraryCollection], List[str]]:
    warnings: List[str] = []
    stable_songs: List[SongItem] = []
    stable_cols: List[LibraryCollection] = []
    if not stable_path or not is_valid_stable_dir(stable_path):
        return stable_songs, stable_cols, warnings

    if db_path and os.path.isfile(db_path):
        try:
            stable_songs = parse_osu_db(db_path, stable_songs_dir, progress_cb=progress_cb)
        except Exception as exc:
            warnings.append(f"osu!.db 讀取失敗，改用資料夾直接掃描：{exc}")
            stable_songs = scan_songs_folder(stable_songs_dir, progress_cb=progress_cb)
    else:
        stable_songs = scan_songs_folder(stable_songs_dir, progress_cb=progress_cb)

    col_db_path = os.path.join(os.path.dirname(db_path) if db_path else stable_path, "collection.db")
    if os.path.isfile(col_db_path):
        try:
            stable_cols.extend(parse_collection_db(col_db_path))
        except Exception as exc:
            warnings.append(f"讀取 collection.db 失敗：{exc}")

    return stable_songs, stable_cols, warnings


def scan_library(
    cfg: AppConfig,
    progress_cb: Optional[Callable[[int, int, str], None]] = None,
    use_cache: bool = False,
    force_full: bool = False,
    cached_cb: Optional[Callable[[LibraryScanResult], None]] = None,
) -> LibraryScanResult:
    """Scan osu!stable & osu!lazer libraries with optional instant local cache & per-source incremental refresh."""
    stable_fp, lazer_fp, (stable_path, db_path, stable_songs_dir, lazer_path) = compute_source_fingerprints(cfg)

    cached_entry: Optional[LibraryCacheEntry] = None
    if use_cache and not force_full:
        cached_entry = load_library_cache()
        if cached_entry is not None:
            stable_unchanged = cached_entry.stable_fp == stable_fp
            lazer_unchanged = cached_entry.lazer_fp == lazer_fp
            if stable_unchanged and lazer_unchanged:
                return cached_entry.result

            # Emit cached library immediately so UI is usable in <0.3s while changed source updates
            if cached_cb is not None:
                cached_cb(cached_entry.result)

            # Incremental update: only rescan whichever source actually changed (never mutating cached items!)
            warnings: List[str] = []
            if stable_unchanged:
                stable_songs = [s for s in cached_entry.result.songs if s.source == "stable"]
                stable_cols = [c for c in cached_entry.result.collections if c.source == "stable"]
            else:
                stable_songs, stable_cols, s_warns = _scan_stable_only(
                    stable_path, db_path, stable_songs_dir, progress_cb=progress_cb
                )
                _map_collections_onto_songs(stable_songs, stable_cols)
                warnings.extend(s_warns)

            if lazer_unchanged:
                lazer_songs = [s for s in cached_entry.result.songs if s.source == "lazer"]
                lazer_cols = [c for c in cached_entry.result.collections if c.source == "lazer"]
            else:
                if lazer_path:
                    lazer_songs, lazer_cols, l_warns = load_lazer_library(lazer_path, progress_cb=progress_cb)
                    _map_collections_onto_songs(lazer_songs, lazer_cols)
                    warnings.extend(l_warns)
                else:
                    lazer_songs, lazer_cols = [], []

            all_songs = stable_songs + lazer_songs
            all_collections = stable_cols + lazer_cols

            res = LibraryScanResult(
                songs=all_songs,
                collections=all_collections,
                stable_path=stable_path,
                stable_songs_dir=stable_songs_dir,
                lazer_path=lazer_path,
                stable_count=len(stable_songs),
                lazer_count=len(lazer_songs),
                warnings=warnings,
            )
            with _LIBRARY_DATA_LOCK:
                save_library_cache(stable_fp, lazer_fp, res)
            return res

    # Full fresh scan
    warnings = []
    stable_songs, stable_cols, s_warns = _scan_stable_only(
        stable_path, db_path, stable_songs_dir, progress_cb=progress_cb
    )
    warnings.extend(s_warns)

    lazer_songs: List[SongItem] = []
    lazer_cols: List[LibraryCollection] = []
    if lazer_path:
        lazer_songs, lazer_cols, l_warns = load_lazer_library(lazer_path, progress_cb=progress_cb)
        warnings.extend(l_warns)

    all_songs = stable_songs + lazer_songs
    all_collections = stable_cols + lazer_cols
    _map_collections_onto_songs(all_songs, all_collections)

    res = LibraryScanResult(
        songs=all_songs,
        collections=all_collections,
        stable_path=stable_path,
        stable_songs_dir=stable_songs_dir,
        lazer_path=lazer_path,
        stable_count=len(stable_songs),
        lazer_count=len(lazer_songs),
        warnings=warnings,
    )
    if use_cache:
        with _LIBRARY_DATA_LOCK:
            save_library_cache(stable_fp, lazer_fp, res)
    return res
