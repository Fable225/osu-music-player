"""Parser for .osu beatmap files (v3..v14+): Unicode metadata, background image, and timing points."""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .models import TimingPoint

_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".gif"}
_NON_BG_MEDIA_EXTS = {".avi", ".mp4", ".flv", ".wmv", ".mkv", ".webm", ".mov", ".mp3", ".ogg", ".wav", ".flac"}


@dataclass
class ParsedOsuFile:
    audio_filename: str = ""
    preview_time: int = 0
    mode: int = 0
    title: str = ""
    title_unicode: str = ""
    artist: str = ""
    artist_unicode: str = ""
    creator: str = ""
    version: str = ""
    source: str = ""
    tags: str = ""
    beatmap_id: int = 0
    beatmap_set_id: int = 0
    background_filename: str = ""
    background_filenames: List[str] = field(default_factory=list)
    timing_points: List[TimingPoint] = field(default_factory=list)
    last_object_time_ms: int = 0


def _read_text_with_fallback(path: str) -> str:
    with open(path, "rb") as f:
        raw = f.read()
    # Try UTF-8 (with optional BOM) first; osu! .osu files are UTF-8
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    for enc in ("cp932", "gb18030", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _clean_quoted_filename(val: str) -> str:
    s = val.strip()
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        s = s[1:-1]
    return s.strip()


def _parse_event_background(raw_line: str) -> Optional[str]:
    """Parse an [Events] line and return background filename if it's a background event."""
    # Background events in osu!:
    # 0,0,"bg.jpg",0,0
    # 0,0,bg.jpg
    # Background,0,"bg.jpg",0,0
    # Note: indented storyboard sub-commands start with leading space or '_' and are NOT backgrounds!
    if not raw_line or raw_line[0] in (" ", "\t", "_"):
        return None
    s = raw_line.strip()
    if not s or s.startswith("//"):
        return None
    parts = _split_csv_quoted(s)
    if len(parts) < 3:
        return None
    ev_type = parts[0].strip().lower()
    if ev_type not in ("0", "background"):
        return None
    candidate = _clean_quoted_filename(parts[2])
    if not candidate:
        return None
    ext = os.path.splitext(candidate)[1].lower()
    if ext in _NON_BG_MEDIA_EXTS:
        return None
    return candidate


def _split_csv_quoted(line: str) -> List[str]:
    parts: List[str] = []
    cur: List[str] = []
    in_quotes = False
    for ch in line:
        if ch == '"':
            in_quotes = not in_quotes
            cur.append(ch)
        elif ch == "," and not in_quotes:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    return parts


def parse_osu_file(path: str, parse_hitobjects_end: bool = False) -> ParsedOsuFile:
    """Parse a .osu beatmap file cleanly."""
    result = ParsedOsuFile()
    text = _read_text_with_fallback(path)

    section = ""
    raw_tps: List[TimingPoint] = []
    seen_bgs_lower: set[str] = set()
    last_hit_line = ""

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("//"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip().lower()
            continue

        if section == "general":
            k, sep, v = line.partition(":")
            if not sep:
                continue
            k = k.strip().lower()
            v = v.strip()
            if k == "audiofilename":
                result.audio_filename = v
            elif k == "previewtime":
                try:
                    pv = float(v)
                    if math.isfinite(pv):
                        result.preview_time = int(pv)
                except (ValueError, OverflowError):
                    pass
            elif k == "mode":
                try:
                    result.mode = int(v)
                except ValueError:
                    pass

        elif section == "metadata":
            k, sep, v = line.partition(":")
            if not sep:
                continue
            k = k.strip().lower()
            v = v.strip()
            if k == "title":
                result.title = v
            elif k == "titleunicode":
                result.title_unicode = v
            elif k == "artist":
                result.artist = v
            elif k == "artistunicode":
                result.artist_unicode = v
            elif k == "creator":
                result.creator = v
            elif k == "version":
                result.version = v
            elif k == "source":
                result.source = v
            elif k == "tags":
                result.tags = v
            elif k == "beatmapid":
                try:
                    result.beatmap_id = int(v)
                except ValueError:
                    pass
            elif k == "beatmapsetid":
                try:
                    result.beatmap_set_id = int(v)
                except ValueError:
                    pass

        elif section == "events":
            bg = _parse_event_background(raw_line)
            if bg:
                key = bg.replace("\\", "/").lower()
                if not result.background_filename:
                    result.background_filename = bg
                if key not in seen_bgs_lower:
                    seen_bgs_lower.add(key)
                    result.background_filenames.append(bg)

        elif section == "timingpoints":
            parts = line.split(",")
            if len(parts) < 2:
                continue
            try:
                offset_ms = float(parts[0].strip())
                beat_length = float(parts[1].strip())
            except ValueError:
                continue
            if not (math.isfinite(offset_ms) and math.isfinite(beat_length)):
                continue

            # Determine uninherited flag:
            # In v6+, index 6 is uninherited (1 = red timing point, 0 = green SV point).
            # In older formats (<7 fields), positive beatLength means uninherited.
            if len(parts) >= 7 and parts[6].strip() != "":
                try:
                    uval = float(parts[6].strip())
                    uninherited = math.isfinite(uval) and int(uval) != 0
                except (ValueError, OverflowError):
                    uninherited = beat_length > 0
            else:
                uninherited = beat_length > 0

            if not uninherited or beat_length <= 0:
                continue
            # Sanity clamp (0.1..10,000 BPM: ignores meme/corrupted SV gimmick red lines like 114514 BPM)
            if beat_length < 6.0 or beat_length > 600000.0:
                continue

            meter = 4
            if len(parts) >= 3 and parts[2].strip() != "":
                try:
                    mv = float(parts[2].strip())
                    if math.isfinite(mv):
                        m = int(mv)
                        if 1 <= m <= 16:
                            meter = m
                except (ValueError, OverflowError):
                    pass

            raw_tps.append(TimingPoint(offset_ms=offset_ms, beat_length=beat_length, meter=meter))

        elif section == "hitobjects":
            if not parse_hitobjects_end:
                break
            last_hit_line = line

    # Normalize timing points: sort by offset_ms; if multiple red lines share exact same offset,
    # osu! applies the last one defined at that timestamp.
    if raw_tps:
        indexed = list(enumerate(raw_tps))
        indexed.sort(key=lambda item: (item[1].offset_ms, item[0]))
        deduped: List[TimingPoint] = []
        for _, tp in indexed:
            if deduped and abs(deduped[-1].offset_ms - tp.offset_ms) < 1e-6:
                deduped[-1] = tp
            else:
                deduped.append(tp)
        result.timing_points = deduped

    if parse_hitobjects_end and last_hit_line:
        parts = last_hit_line.split(",")
        if len(parts) >= 3:
            try:
                tv = float(parts[2].strip())
                if math.isfinite(tv) and tv >= 0:
                    result.last_object_time_ms = int(tv)
            except (ValueError, OverflowError):
                pass

    return result


def parse_osu_backgrounds(path: str) -> List[str]:
    """Fast parser extracting only [Events] background filenames from a .osu file."""
    bgs: List[str] = []
    seen_lower: set[str] = set()
    try:
        text = _read_text_with_fallback(path)
    except OSError:
        return bgs

    in_events = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("//"):
            continue
        if line.startswith("[") and line.endswith("]"):
            sec = line[1:-1].strip().lower()
            if in_events and sec != "events":
                break
            in_events = sec == "events"
            continue
        if in_events:
            bg = _parse_event_background(raw_line)
            if bg:
                key = bg.replace("\\", "/").lower()
                if key not in seen_lower:
                    seen_lower.add(key)
                    bgs.append(bg)
    return bgs


def resolve_stable_asset(folder: str, rel_filename: str) -> str:
    """Resolve an audio or background path inside a stable beatmap folder (case-insensitive fallback)."""
    if not rel_filename or not folder:
        return ""
    norm = rel_filename.replace("/", os.sep).replace("\\", os.sep).lstrip(os.sep)
    direct = os.path.join(folder, norm)
    if os.path.isfile(direct):
        return direct
    # Case-insensitive fallback inside the directory
    target_dir = os.path.dirname(direct) or folder
    target_base = os.path.basename(direct).lower()
    if os.path.isdir(target_dir):
        try:
            for entry in os.scandir(target_dir):
                if entry.is_file() and entry.name.lower() == target_base:
                    return entry.path
        except OSError:
            pass
    return ""


def resolve_lazer_asset(files_map: Dict[str, str], logical_filename: str) -> str:
    """Resolve a logical filename in osu!lazer BeatmapSet.Files to its hashed disk path."""
    if not logical_filename or not files_map:
        return ""
    norm = logical_filename.replace("\\", "/").strip().lstrip("/").lower()
    if norm in files_map:
        return files_map[norm]
    # Basename fallback if path prefix slightly differs
    base = os.path.basename(norm)
    for k, v in files_map.items():
        if os.path.basename(k) == base:
            return v
    return ""


def find_fallback_background_in_folder(folder: str) -> str:
    """If a beatmap didn't declare an [Events] BG, find the largest image file in its folder."""
    if not folder or not os.path.isdir(folder):
        return ""
    best_path = ""
    best_size = -1
    try:
        for entry in os.scandir(folder):
            if not entry.is_file():
                continue
            ext = os.path.splitext(entry.name)[1].lower()
            if ext in _IMAGE_EXTS:
                # Skip tiny storyboard sprites when possible
                sz = entry.stat().st_size
                if sz > best_size:
                    best_size = sz
                    best_path = entry.path
    except OSError:
        pass
    return best_path
