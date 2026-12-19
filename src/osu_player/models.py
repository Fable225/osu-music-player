"""Data models for osu! stable & osu! lazer music library."""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple


@dataclass(slots=True)
class TimingPoint:
    """An uninherited (red-line) osu! timing point defining BPM and meter."""
    offset_ms: float
    beat_length: float  # milliseconds per beat (> 0)
    meter: int = 4      # beats per measure (e.g. 4 for 4/4, 3 for 3/4)

    @property
    def bpm(self) -> float:
        if not math.isfinite(self.beat_length) or self.beat_length <= 0:
            return 0.0
        return 60000.0 / self.beat_length


@dataclass
class DifficultyTrack:
    """A single difficulty (.osu) inside a beatmap set."""
    difficulty_name: str
    osu_path: str
    audio_path: str
    background_path: str = ""
    background_paths: List[str] = field(default_factory=list)
    creator: str = ""
    md5_hash: str = ""
    beatmap_id: int = 0
    length_ms: int = 0
    preview_time_ms: int = 0
    star_rating: float = 0.0
    ruleset: str = "osu"
    initial_bpm: float = 0.0
    timing_points: List[TimingPoint] = field(default_factory=list)
    osu_parsed: bool = False
    # For osu!lazer lazy asset resolution if needed
    lazer_files_map: Optional[Dict[str, str]] = None


@dataclass
class SongItem:
    """A playable song entry in the music player (grouped per beatmap set & audio file)."""
    uid: str
    source: str  # "stable" or "lazer"
    title: str
    title_unicode: str
    artist: str
    artist_unicode: str
    creator: str
    source_work: str = ""
    tags: str = ""
    beatmap_set_id: int = 0
    audio_path: str = ""
    background_path: str = ""
    background_paths: List[str] = field(default_factory=list)
    selected_bg_index: int = 0
    backgrounds_scanned: bool = False
    preview_time_ms: int = 0
    length_ms: int = 0
    date_added: float = 0.0
    difficulties: List[DifficultyTrack] = field(default_factory=list)
    selected_diff_index: int = 0
    collections: Set[str] = field(default_factory=set)
    # Cached BPM stats for display in list
    bpm_min: float = 0.0
    bpm_max: float = 0.0
    bpm_main: float = 0.0
    _search_blob: str = field(default="", repr=False)

    @property
    def display_title(self) -> str:
        """Original language title (TitleUnicode preferred)."""
        u = (self.title_unicode or "").strip()
        if u:
            return u
        t = (self.title or "").strip()
        if t:
            return t
        if self.audio_path:
            return os.path.splitext(os.path.basename(self.audio_path))[0]
        return "Untitled"

    @property
    def display_artist(self) -> str:
        """Original language artist (ArtistUnicode preferred)."""
        u = (self.artist_unicode or "").strip()
        if u:
            return u
        a = (self.artist or "").strip()
        return a if a else "Unknown Artist"

    @property
    def romanized_title(self) -> str:
        return (self.title or "").strip()

    @property
    def romanized_artist(self) -> str:
        return (self.artist or "").strip()

    @property
    def active_diff(self) -> Optional[DifficultyTrack]:
        if not self.difficulties:
            return None
        idx = max(0, min(self.selected_diff_index, len(self.difficulties) - 1))
        return self.difficulties[idx]

    @property
    def active_audio_path(self) -> str:
        d = self.active_diff
        if d and d.audio_path:
            return d.audio_path
        return self.audio_path

    @property
    def active_background_path(self) -> str:
        if self.background_paths:
            idx = max(0, min(self.selected_bg_index, len(self.background_paths) - 1))
            return self.background_paths[idx]
        d = self.active_diff
        if d and d.background_path:
            return d.background_path
        return self.background_path

    def cycle_background(self, step: int = 1) -> str:
        if len(self.background_paths) <= 1:
            return self.active_background_path
        self.selected_bg_index = (self.selected_bg_index + step) % len(self.background_paths)
        return self.active_background_path

    @property
    def active_timing_points(self) -> List[TimingPoint]:
        d = self.active_diff
        if d and d.timing_points:
            return d.timing_points
        return []

    def build_search_blob(self) -> str:
        diff_names = " ".join(d.difficulty_name for d in self.difficulties)
        parts = [
            self.title_unicode,
            self.title,
            self.artist_unicode,
            self.artist,
            self.creator,
            self.source_work,
            self.tags,
            diff_names,
            str(self.beatmap_set_id) if self.beatmap_set_id > 0 else "",
        ]
        self._search_blob = " ".join(p for p in parts if p).lower()
        return self._search_blob

    @property
    def search_blob(self) -> str:
        if not self._search_blob:
            return self.build_search_blob()
        return self._search_blob

    def update_bpm_stats(self) -> None:
        tps = self.active_timing_points
        if not tps:
            d = self.active_diff
            if d and d.initial_bpm > 0:
                self.bpm_min = self.bpm_max = self.bpm_main = d.initial_bpm
            return
        bpms = [tp.bpm for tp in tps if 1.0 <= tp.bpm <= 10000.0]
        if not bpms:
            return
        self.bpm_min = min(bpms)
        self.bpm_max = max(bpms)
        # Compute dominant BPM weighted by segment duration
        if len(tps) == 1:
            self.bpm_main = tps[0].bpm
            return
        total_end = max(float(self.length_ms), tps[-1].offset_ms + 1000.0)
        durations: Dict[int, float] = {}
        bpm_for_bucket: Dict[int, float] = {}
        for i, tp in enumerate(tps):
            if not (1.0 <= tp.bpm <= 10000.0):
                continue
            next_t = tps[i + 1].offset_ms if i + 1 < len(tps) else total_end
            dur = max(0.0, next_t - tp.offset_ms)
            bucket = int(round(tp.bpm * 10))
            durations[bucket] = durations.get(bucket, 0.0) + dur
            bpm_for_bucket[bucket] = tp.bpm
        if durations:
            best_bucket = max(durations.items(), key=lambda kv: kv[1])[0]
            self.bpm_main = bpm_for_bucket[best_bucket]
        else:
            self.bpm_main = bpms[0]

    def bpm_summary_text(self) -> str:
        if not (math.isfinite(self.bpm_max) and math.isfinite(self.bpm_min) and math.isfinite(self.bpm_main)):
            return "—"
        if self.bpm_max <= 0:
            return "—"
        if abs(self.bpm_max - self.bpm_min) < 0.5:
            return f"{round(self.bpm_main):d}"
        return f"{round(self.bpm_min):d}–{round(self.bpm_max):d}"


@dataclass
class LibraryCollection:
    """User beatmap collection from osu!stable (collection.db) or osu!lazer (BeatmapCollection)."""
    name: str
    source: str  # "stable" or "lazer"
    md5_hashes: Set[str] = field(default_factory=set)

    @property
    def key(self) -> str:
        return f"{self.source}:{self.name}"


@dataclass
class LibraryScanResult:
    songs: List[SongItem]
    collections: List[LibraryCollection]
    stable_path: str = ""
    stable_songs_dir: str = ""
    lazer_path: str = ""
    stable_count: int = 0
    lazer_count: int = 0
    warnings: List[str] = field(default_factory=list)
