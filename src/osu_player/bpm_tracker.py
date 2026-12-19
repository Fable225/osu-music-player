"""Real-time BPM and beat-phase tracker based on osu! [TimingPoints]."""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
import math
from typing import List, Optional, Tuple

from .models import TimingPoint


@dataclass(slots=True)
class BpmSnapshot:
    has_bpm: bool = False
    base_bpm: float = 0.0
    effective_bpm: float = 0.0
    min_bpm: float = 0.0
    max_bpm: float = 0.0
    meter: int = 4
    beat_phase: float = 0.0      # 0.0 at exact beat hit -> 1.0 just before next beat
    beat_in_measure: int = 0     # 0 .. meter-1 (0 = downbeat)
    segment_index: int = 0       # 1-based active BPM section
    segment_count: int = 0
    is_variable: bool = False
    position_ms: float = 0.0


class BpmTracker:
    """Tracks real-time BPM, tempo sections, and beat phase from osu! uninherited timing points."""

    def __init__(self) -> None:
        self._tps: List[TimingPoint] = []
        self._offsets: List[float] = []
        self._fallback_bpm: float = 0.0
        self._min_bpm: float = 0.0
        self._max_bpm: float = 0.0
        self._distinct_segments: List[Tuple[float, float]] = []  # (offset_ms, bpm) where BPM actually changes

    def set_timing_points(self, timing_points: List[TimingPoint], fallback_bpm: float = 0.0) -> None:
        self._tps = [
            tp
            for tp in timing_points
            if math.isfinite(tp.offset_ms)
            and math.isfinite(tp.beat_length)
            and 6.0 <= tp.beat_length <= 600000.0
        ]
        self._tps.sort(key=lambda t: t.offset_ms)
        self._offsets = [tp.offset_ms for tp in self._tps]
        self._fallback_bpm = (
            fallback_bpm if (math.isfinite(fallback_bpm) and 0.1 <= fallback_bpm <= 10000.0) else 0.0
        )

        self._distinct_segments = []
        if self._tps:
            bpms = [tp.bpm for tp in self._tps]
            self._min_bpm = min(bpms)
            self._max_bpm = max(bpms)
            for tp in self._tps:
                if not self._distinct_segments or abs(self._distinct_segments[-1][1] - tp.bpm) >= 0.05:
                    self._distinct_segments.append((tp.offset_ms, tp.bpm))
        elif self._fallback_bpm > 0:
            self._min_bpm = self._max_bpm = self._fallback_bpm
            self._distinct_segments = [(0.0, self._fallback_bpm)]
        else:
            self._min_bpm = self._max_bpm = 0.0

    @property
    def change_markers(self) -> List[Tuple[float, float]]:
        """List of (offset_ms, bpm) points where BPM changes, useful for seekbar visualization."""
        return self._distinct_segments

    def sample(self, position_ms: float, playback_rate: float = 1.0) -> BpmSnapshot:
        if not math.isfinite(position_ms):
            position_ms = 0.0
        rate = playback_rate if (math.isfinite(playback_rate) and playback_rate > 0) else 1.0

        if not self._tps:
            if self._fallback_bpm > 0:
                beat_len = 60000.0 / self._fallback_bpm
                beats = position_ms / beat_len
                phase = beats - math.floor(beats)
                beat_in_bar = int(math.floor(beats)) % 4
                return BpmSnapshot(
                    has_bpm=True,
                    base_bpm=self._fallback_bpm,
                    effective_bpm=self._fallback_bpm * rate,
                    min_bpm=self._fallback_bpm * rate,
                    max_bpm=self._fallback_bpm * rate,
                    meter=4,
                    beat_phase=phase,
                    beat_in_measure=beat_in_bar,
                    segment_index=1,
                    segment_count=1,
                    is_variable=False,
                    position_ms=position_ms,
                )
            return BpmSnapshot(has_bpm=False, position_ms=position_ms)

        idx = bisect_right(self._offsets, position_ms) - 1
        if idx < 0:
            idx = 0
        tp = self._tps[idx]
        base_bpm = tp.bpm
        eff_bpm = base_bpm * rate

        beats_since = (position_ms - tp.offset_ms) / tp.beat_length
        beat_floor = math.floor(beats_since)
        phase = beats_since - beat_floor
        meter = tp.meter if 1 <= tp.meter <= 16 else 4
        beat_in_bar = int(beat_floor) % meter

        # Compute distinct BPM segment index for display
        seg_count = max(1, len(self._distinct_segments))
        seg_idx = 1
        for i, (off, _) in enumerate(self._distinct_segments):
            if position_ms >= off - 1e-3:
                seg_idx = i + 1
            else:
                break

        return BpmSnapshot(
            has_bpm=True,
            base_bpm=base_bpm,
            effective_bpm=eff_bpm,
            min_bpm=self._min_bpm * rate,
            max_bpm=self._max_bpm * rate,
            meter=meter,
            beat_phase=phase,
            beat_in_measure=beat_in_bar,
            segment_index=seg_idx,
            segment_count=seg_count,
            is_variable=(self._max_bpm - self._min_bpm) >= 0.5,
            position_ms=position_ms,
        )


def format_bpm(bpm: float) -> str:
    """Format BPM cleanly: integer when close to whole number, else 1 decimal place."""
    if not math.isfinite(bpm) or bpm <= 0:
        return "---"
    rounded = round(bpm)
    if abs(bpm - rounded) < 0.05:
        return f"{rounded:d}"
    return f"{bpm:.1f}"
