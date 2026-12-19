"""Binary parsers for osu!stable osu!.db & collection.db, plus direct Songs/ folder scanner."""
from __future__ import annotations

import math
import os
import struct
from typing import Callable, Dict, List, Optional, Set, Tuple

from .models import DifficultyTrack, LibraryCollection, SongItem, TimingPoint
from .osu_parser import parse_osu_file, resolve_stable_asset

_RULESET_NAMES = {0: "osu", 1: "taiko", 2: "fruits", 3: "mania"}


class _BinaryReader:
    """Fast little-endian binary reader for osu! .db files."""

    __slots__ = ("data", "pos", "length")

    def __init__(self, data: bytes) -> None:
        self.data = data
        self.pos = 0
        self.length = len(data)

    def read_byte(self) -> int:
        val = self.data[self.pos]
        self.pos += 1
        return val

    def read_bool(self) -> bool:
        val = self.data[self.pos] != 0
        self.pos += 1
        return val

    def read_int16(self) -> int:
        val = struct.unpack_from("<h", self.data, self.pos)[0]
        self.pos += 2
        return val

    def read_uint16(self) -> int:
        val = struct.unpack_from("<H", self.data, self.pos)[0]
        self.pos += 2
        return val

    def read_int32(self) -> int:
        val = struct.unpack_from("<i", self.data, self.pos)[0]
        self.pos += 4
        return val

    def read_int64(self) -> int:
        val = struct.unpack_from("<q", self.data, self.pos)[0]
        self.pos += 8
        return val

    def read_single(self) -> float:
        val = struct.unpack_from("<f", self.data, self.pos)[0]
        self.pos += 4
        return val

    def read_double(self) -> float:
        val = struct.unpack_from("<d", self.data, self.pos)[0]
        self.pos += 8
        return val

    def skip(self, n: int) -> None:
        self.pos += n

    def read_uleb128(self) -> int:
        result = 0
        shift = 0
        data = self.data
        pos = self.pos
        while True:
            b = data[pos]
            pos += 1
            result |= (b & 0x7F) << shift
            if (b & 0x80) == 0:
                break
            shift += 7
        self.pos = pos
        return result

    def read_osu_string(self) -> str:
        flag = self.data[self.pos]
        self.pos += 1
        if flag == 0x00:
            return ""
        if flag != 0x0B:
            raise ValueError(f"Unexpected osu! string flag 0x{flag:02x} at offset {self.pos - 1}")
        byte_len = self.read_uleb128()
        end = self.pos + byte_len
        if end > self.length:
            raise ValueError(f"Truncated osu! string (need {byte_len} bytes at {self.pos}, len={self.length})")
        raw = self.data[self.pos:end]
        self.pos = end
        return raw.decode("utf-8", errors="replace")


def _skip_star_rating_dict(r: _BinaryReader, osu_version: int) -> float:
    """Read a star rating mod->stars dict and return the nomod (mods == 0) star rating."""
    count = r.read_int32()
    nomod_sr = 0.0
    for _ in range(count):
        key_type = r.read_byte()  # expected 0x08 (Int32)
        if key_type != 0x08:
            raise ValueError(f"Unexpected star rating key type 0x{key_type:02x}")
        mods = r.read_int32()
        val_type = r.read_byte()
        if val_type == 0x0C:
            stars = r.read_single()
        elif val_type == 0x0D:
            stars = r.read_double()
        else:
            # Fallback by version if unexpected marker
            stars = r.read_single() if osu_version >= 20250107 else r.read_double()
        if mods == 0:
            s_val = float(stars)
            nomod_sr = s_val if math.isfinite(s_val) else 0.0
    return nomod_sr


def parse_collection_db(collection_db_path: str) -> List[LibraryCollection]:
    """Parse osu!stable collection.db into LibraryCollection list."""
    if not collection_db_path or not os.path.isfile(collection_db_path):
        return []
    with open(collection_db_path, "rb") as f:
        data = f.read()
    if len(data) < 8:
        return []
    r = _BinaryReader(data)
    _version = r.read_int32()
    num_collections = r.read_int32()
    collections: List[LibraryCollection] = []
    for _ in range(max(0, num_collections)):
        if r.pos >= r.length:
            break
        name = r.read_osu_string()
        count = r.read_int32()
        hashes: Set[str] = set()
        for _ in range(max(0, count)):
            h = r.read_osu_string()
            if h:
                hashes.add(h.lower())
        if name:
            collections.append(LibraryCollection(name=name, source="stable", md5_hashes=hashes))
    return collections


def parse_osu_db(
    db_path: str,
    songs_dir: str,
    progress_cb: Optional[Callable[[int, int, str], None]] = None,
) -> List[SongItem]:
    """Parse osu!stable osu!.db rapidly and group beatmaps into SongItems."""
    with open(db_path, "rb") as f:
        data = f.read()
    r = _BinaryReader(data)

    osu_version = r.read_int32()
    _folder_count = r.read_int32()
    _account_unlocked = r.read_bool()
    _date_unlocked = r.read_int64()
    _player_name = r.read_osu_string()
    num_beatmaps = r.read_int32()

    # Group beatmaps by (folder_lower, audio_lower) so multi-audio sets remain separate songs
    # while multi-difficulty sets share a single clean SongItem with difficulty switching.
    groups: Dict[Tuple[str, str], SongItem] = {}

    report_step = max(200, num_beatmaps // 40) if num_beatmaps > 0 else 200

    for i in range(num_beatmaps):
        if progress_cb and (i % report_step == 0):
            progress_cb(i, num_beatmaps, f"正在讀取 osu!.db ({i}/{num_beatmaps})...")

        if osu_version < 20191106:
            _entry_size = r.read_int32()

        artist = r.read_osu_string()
        artist_unicode = r.read_osu_string()
        title = r.read_osu_string()
        title_unicode = r.read_osu_string()
        creator = r.read_osu_string()
        difficulty = r.read_osu_string()
        audio_filename = r.read_osu_string()
        md5_hash = r.read_osu_string().lower()
        osu_filename = r.read_osu_string()

        _ranked_status = r.read_byte()
        r.skip(6)  # hitcircles, sliders, spinners (3 x int16)
        last_modified_ticks = r.read_int64()

        if osu_version < 20140609:
            r.skip(4)  # AR, CS, HP, OD as bytes
        else:
            r.skip(16)  # AR, CS, HP, OD as float32

        _slider_velocity = r.read_double()

        star_ratings = [0.0, 0.0, 0.0, 0.0]
        if osu_version >= 20140609:
            for mode_idx in range(4):
                star_ratings[mode_idx] = _skip_star_rating_dict(r, osu_version)

        _drain_time = r.read_int32()
        total_time_ms = r.read_int32()
        preview_time_ms = r.read_int32()

        tp_count = r.read_int32()
        uninherited_tps: List[TimingPoint] = []
        for _ in range(max(0, tp_count)):
            bpm_ms = r.read_double()
            offset_ms = r.read_double()
            not_inherited = r.read_bool()
            if (
                not_inherited
                and math.isfinite(bpm_ms)
                and math.isfinite(offset_ms)
                and 6.0 <= bpm_ms <= 600000.0
            ):
                uninherited_tps.append(TimingPoint(offset_ms=offset_ms, beat_length=bpm_ms, meter=4))

        beatmap_id = r.read_int32()
        beatmap_set_id = r.read_int32()
        _thread_id = r.read_int32()
        r.skip(4)  # 4 grade bytes
        _local_offset = r.read_int16()
        _stack_leniency = r.read_single()
        gameplay_mode = r.read_byte()
        source_work = r.read_osu_string()
        tags = r.read_osu_string()
        _online_offset = r.read_int16()
        _title_font = r.read_osu_string()
        _unplayed = r.read_bool()
        _last_played = r.read_int64()
        _is_osz2 = r.read_bool()
        folder_name = r.read_osu_string()
        _last_checked = r.read_int64()
        r.skip(5)  # ignore_sound, ignore_skin, disable_storyboard, disable_video, visual_override
        if osu_version < 20140609:
            r.skip(2)
        _last_mod_time = r.read_int32()
        _mania_scroll = r.read_byte()

        if not folder_name or not audio_filename:
            continue

        raw_folder = os.path.join(songs_dir, folder_name)
        folder_path = raw_folder if os.path.isdir(raw_folder) else os.path.join(songs_dir, folder_name.strip())
        audio_path = os.path.join(folder_path, audio_filename)
        osu_path = os.path.join(folder_path, osu_filename) if osu_filename else ""

        # Sort timing points by offset
        if len(uninherited_tps) > 1:
            uninherited_tps.sort(key=lambda t: t.offset_ms)

        sr = star_ratings[gameplay_mode] if 0 <= gameplay_mode < 4 else 0.0
        diff_track = DifficultyTrack(
            difficulty_name=difficulty or "Normal",
            osu_path=osu_path,
            audio_path=audio_path,
            creator=creator,
            md5_hash=md5_hash,
            beatmap_id=beatmap_id,
            length_ms=max(0, total_time_ms),
            preview_time_ms=max(0, preview_time_ms),
            star_rating=sr,
            ruleset=_RULESET_NAMES.get(gameplay_mode, "osu"),
            initial_bpm=uninherited_tps[0].bpm if uninherited_tps else 0.0,
            timing_points=uninherited_tps,
            osu_parsed=False,
        )

        # Convert .NET ticks (100ns since 0001-01-01) to Unix seconds roughly for sorting
        unix_ts = max(0.0, (last_modified_ticks - 621355968000000000) / 10_000_000.0) if last_modified_ticks > 0 else 0.0

        group_key = (folder_name.strip().lower(), audio_filename.strip().lower())
        existing = groups.get(group_key)
        if existing is None:
            uid = f"stable:{group_key[0]}::{group_key[1]}"
            song = SongItem(
                uid=uid,
                source="stable",
                title=title,
                title_unicode=title_unicode,
                artist=artist,
                artist_unicode=artist_unicode,
                creator=creator,
                source_work=source_work,
                tags=tags,
                beatmap_set_id=beatmap_set_id,
                audio_path=audio_path,
                preview_time_ms=max(0, preview_time_ms),
                length_ms=max(0, total_time_ms),
                date_added=unix_ts,
                difficulties=[diff_track],
            )
            groups[group_key] = song
        else:
            existing.difficulties.append(diff_track)
            if not existing.title_unicode and title_unicode:
                existing.title_unicode = title_unicode
            if not existing.artist_unicode and artist_unicode:
                existing.artist_unicode = artist_unicode
            if not existing.source_work and source_work:
                existing.source_work = source_work
            if total_time_ms > existing.length_ms:
                existing.length_ms = total_time_ms
            if unix_ts > existing.date_added:
                existing.date_added = unix_ts

    songs: List[SongItem] = []
    for song in groups.values():
        # Sort difficulties by star rating (highest/most representative diff or ascending)
        song.difficulties.sort(key=lambda d: (d.star_rating, d.difficulty_name.lower()))
        # Default to highest-star or last difficulty (usually has full timing & best BG)
        song.selected_diff_index = len(song.difficulties) - 1
        song.update_bpm_stats()
        song.build_search_blob()
        songs.append(song)

    return songs


def scan_songs_folder(
    songs_dir: str,
    progress_cb: Optional[Callable[[int, int, str], None]] = None,
) -> List[SongItem]:
    """Direct Songs/ directory scanner when osu!.db is unavailable or user selects a Songs folder."""
    if not songs_dir or not os.path.isdir(songs_dir):
        return []

    folders: List[os.DirEntry] = []
    try:
        for entry in os.scandir(songs_dir):
            if entry.is_dir():
                folders.append(entry)
    except OSError:
        return []

    total = len(folders)
    songs: List[SongItem] = []

    for idx, folder_entry in enumerate(folders):
        if progress_cb and (idx % 25 == 0 or idx == total - 1):
            progress_cb(idx + 1, total, f"正在掃描 Songs 資料夾 ({idx + 1}/{total})...")

        folder_path = folder_entry.path
        try:
            osu_files = [
                e.path for e in os.scandir(folder_path)
                if e.is_file() and e.name.lower().endswith(".osu")
            ]
        except OSError:
            continue
        if not osu_files:
            continue

        by_audio: Dict[str, SongItem] = {}
        for osu_path in osu_files:
            try:
                parsed = parse_osu_file(osu_path, parse_hitobjects_end=True)
            except Exception:
                continue
            if not parsed.audio_filename:
                continue
            audio_path = resolve_stable_asset(folder_path, parsed.audio_filename)
            if not audio_path:
                continue
            resolved_bgs: List[str] = []
            for bg_fn in parsed.background_filenames:
                rp = resolve_stable_asset(folder_path, bg_fn)
                if rp and rp not in resolved_bgs:
                    resolved_bgs.append(rp)
            if not resolved_bgs and parsed.background_filename:
                rp = resolve_stable_asset(folder_path, parsed.background_filename)
                if rp:
                    resolved_bgs.append(rp)
            bg_path = resolved_bgs[0] if resolved_bgs else ""

            diff = DifficultyTrack(
                difficulty_name=parsed.version or "Normal",
                osu_path=osu_path,
                audio_path=audio_path,
                background_path=bg_path,
                background_paths=resolved_bgs,
                creator=parsed.creator,
                beatmap_id=parsed.beatmap_id,
                length_ms=max(0, parsed.last_object_time_ms),
                preview_time_ms=max(0, parsed.preview_time),
                ruleset=_RULESET_NAMES.get(parsed.mode, "osu"),
                initial_bpm=parsed.timing_points[0].bpm if parsed.timing_points else 0.0,
                timing_points=parsed.timing_points,
                osu_parsed=True,
            )

            akey = parsed.audio_filename.strip().lower()
            existing = by_audio.get(akey)
            if existing is None:
                try:
                    mtime = folder_entry.stat().st_mtime
                except OSError:
                    mtime = 0.0
                uid = f"stable:{folder_entry.name.lower()}::{akey}"
                song = SongItem(
                    uid=uid,
                    source="stable",
                    title=parsed.title,
                    title_unicode=parsed.title_unicode,
                    artist=parsed.artist,
                    artist_unicode=parsed.artist_unicode,
                    creator=parsed.creator,
                    source_work=parsed.source,
                    tags=parsed.tags,
                    beatmap_set_id=parsed.beatmap_set_id,
                    audio_path=audio_path,
                    background_path=bg_path,
                    preview_time_ms=max(0, parsed.preview_time),
                    length_ms=max(0, parsed.last_object_time_ms),
                    date_added=mtime,
                    difficulties=[diff],
                )
                by_audio[akey] = song
            else:
                existing.difficulties.append(diff)
                if not existing.background_path and bg_path:
                    existing.background_path = bg_path
                if not existing.title_unicode and parsed.title_unicode:
                    existing.title_unicode = parsed.title_unicode
                if not existing.artist_unicode and parsed.artist_unicode:
                    existing.artist_unicode = parsed.artist_unicode
                if parsed.last_object_time_ms > existing.length_ms:
                    existing.length_ms = parsed.last_object_time_ms

        for song in by_audio.values():
            song.difficulties.sort(key=lambda d: d.difficulty_name.lower())
            song.selected_diff_index = 0
            song.update_bpm_stats()
            song.build_search_blob()
            songs.append(song)

    return songs
