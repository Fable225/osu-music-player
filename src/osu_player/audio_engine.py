"""QtMultimedia FFmpeg audio engine with strict single-backend mutual exclusion (zero audio overlap), live BPM, and instant streaming Nightcore."""
from __future__ import annotations

import os
import time
from typing import List, Optional

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtMultimedia import QAudio, QAudioOutput, QMediaPlayer

from .bpm_tracker import BpmSnapshot, BpmTracker
from .models import TimingPoint
from .nc_streamer import NC_FACTOR, NightcoreStreamPlayer


class AudioEngine(QObject):
    """Handles playback for MP3, OGG, WAV, FLAC, M4A, extensionless osu!lazer files, and instant streaming Nightcore."""

    positionChanged = Signal(int)         # beatmap-timeline ms
    durationChanged = Signal(int)         # beatmap-timeline ms
    playbackStateChanged = Signal(bool)   # is_playing
    trackFinished = Signal()
    errorOccurred = Signal(str)
    bpmUpdated = Signal(object)           # BpmSnapshot
    nightcoreBusyChanged = Signal(bool)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._player = QMediaPlayer(self)
        self._audio_output = QAudioOutput(self)
        self._player.setAudioOutput(self._audio_output)

        self._nc_stream = NightcoreStreamPlayer(self)

        self._tracker = BpmTracker()
        self._volume_percent: int = 75
        self._muted: bool = False
        self._playback_rate: float = 1.0
        self._nightcore_enabled: bool = False
        self._using_nc_stream: bool = False
        self._session_gen: int = 0  # Monotonic guard against stale async QMediaPlayer callbacks

        self._current_path: str = ""
        self._duration_ms: int = 0
        self._fallback_duration_ms: int = 0

        self._last_pos_ms: float = 0.0
        self._last_pos_ts: float = time.perf_counter()
        self._is_playing: bool = False
        self._pending_autoplay: bool = False
        self._pending_seek_beatmap_ms: int = 0
        self._player_source_path: str = ""

        self._apply_volume()

        # Standard QMediaPlayer signals
        self._player.positionChanged.connect(self._on_player_pos)
        self._player.durationChanged.connect(self._on_player_dur)
        self._player.playbackStateChanged.connect(self._on_player_state)
        self._player.mediaStatusChanged.connect(self._on_media_status)
        self._player.errorOccurred.connect(self._on_error)

        # Streaming Nightcore signals
        self._nc_stream.positionChanged.connect(self._on_nc_pos)
        self._nc_stream.durationChanged.connect(self._on_nc_dur)
        self._nc_stream.playbackStateChanged.connect(self._on_nc_state)
        self._nc_stream.trackFinished.connect(self._on_nc_finished)

        # High-frequency timer (~60Hz) for live BPM & beat pulse
        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(16)
        self._tick_timer.timeout.connect(self._on_tick)
        self._tick_timer.start()

    @property
    def tracker(self) -> BpmTracker:
        return self._tracker

    @property
    def is_playing(self) -> bool:
        return self._is_playing

    @property
    def is_nightcore(self) -> bool:
        return self._nightcore_enabled

    @property
    def is_nightcore_busy(self) -> bool:
        return False

    @property
    def is_streaming_nightcore(self) -> bool:
        return self._using_nc_stream

    @property
    def duration_ms(self) -> int:
        return self._duration_ms if self._duration_ms > 0 else self._fallback_duration_ms

    @property
    def position_ms(self) -> int:
        return int(self._interpolated_position_ms())

    @property
    def volume(self) -> int:
        return self._volume_percent

    @property
    def muted(self) -> bool:
        return self._muted

    @property
    def playback_rate(self) -> float:
        return NC_FACTOR if self._nightcore_enabled else self._playback_rate

    def _linear_volume(self) -> float:
        return float(
            QAudio.convertVolume(
                self._volume_percent / 100.0,
                QAudio.VolumeScale.LogarithmicVolumeScale,
                QAudio.VolumeScale.LinearVolumeScale,
            )
        )

    def _hard_silence_qplayer(self) -> None:
        """Immediately mute, stop, and detach source from QMediaPlayer so no async audio can ever leak."""
        self._pending_autoplay = False
        self._pending_seek_beatmap_ms = 0
        self._audio_output.setMuted(True)
        self._audio_output.setVolume(0.0)
        self._player.stop()
        self._player.setSource(QUrl())
        self._player_source_path = ""

    def _hard_silence_nc_stream(self) -> None:
        """Immediately mute, flush hardware buffer, and close NightcoreStreamPlayer."""
        self._nc_stream.set_volume_linear(0.0, True)
        self._nc_stream.close()

    def _apply_volume(self) -> None:
        """Strictly route audio volume ONLY to the currently active backend; keep the inactive backend hard-muted."""
        linear = self._linear_volume()
        if self._using_nc_stream:
            self._audio_output.setMuted(True)
            self._audio_output.setVolume(0.0)
            self._nc_stream.set_volume_linear(linear, self._muted)
        else:
            self._nc_stream.set_volume_linear(0.0, True)
            self._audio_output.setVolume(linear)
            self._audio_output.setMuted(self._muted)

    def cleanup(self) -> None:
        self._session_gen += 1
        self._hard_silence_nc_stream()
        self._hard_silence_qplayer()
        self._is_playing = False

    def load_track(
        self,
        audio_path: str,
        timing_points: List[TimingPoint],
        fallback_bpm: float = 0.0,
        fallback_duration_ms: int = 0,
        autoplay: bool = True,
    ) -> None:
        self._session_gen += 1
        was_playing = self._is_playing
        self._tracker.set_timing_points(timing_points, fallback_bpm=fallback_bpm)
        self._fallback_duration_ms = max(0, fallback_duration_ms)
        self._duration_ms = 0
        self._last_pos_ms = 0.0
        self._last_pos_ts = time.perf_counter()
        self._current_path = audio_path
        self._is_playing = False

        # Hard-silence BOTH backends before starting the new track
        self._hard_silence_nc_stream()
        self._hard_silence_qplayer()
        self._using_nc_stream = False

        if not audio_path or not os.path.isfile(audio_path):
            if was_playing:
                self.playbackStateChanged.emit(False)
            self.errorOccurred.emit(audio_path or "")
            self.bpmUpdated.emit(self._tracker.sample(0.0, self.playback_rate))
            return

        if self._nightcore_enabled:
            self._start_nc_or_fallback(audio_path, start_bm_ms=0, autoplay=autoplay)
        else:
            self._load_direct_source(audio_path, rate=self._playback_rate, seek_bm_ms=0, autoplay=autoplay)
            if not autoplay and was_playing:
                self.playbackStateChanged.emit(False)

        self.bpmUpdated.emit(self._tracker.sample(0.0, self.playback_rate))

    def _start_nc_or_fallback(self, path: str, start_bm_ms: int, autoplay: bool) -> None:
        self._session_gen += 1
        self._hard_silence_qplayer()
        self._hard_silence_nc_stream()

        if self._nc_stream.is_available:
            self._using_nc_stream = True
            self._apply_volume()
            if self._nc_stream.open_and_start(
                path, start_beatmap_ms=start_bm_ms, autoplay=autoplay, pitch_factor=NC_FACTOR
            ):
                self._apply_volume()
                self._last_pos_ms = float(self._nc_stream.position_ms)
                self._last_pos_ts = time.perf_counter()
                if self._nc_stream.duration_ms > 0:
                    self._duration_ms = self._nc_stream.duration_ms
                return

        # Graceful fallback if FFmpeg streaming unavailable
        self._using_nc_stream = False
        self._load_direct_source(path, rate=NC_FACTOR, seek_bm_ms=start_bm_ms, autoplay=autoplay)

    def _load_direct_source(self, path: str, rate: float, seek_bm_ms: int, autoplay: bool) -> None:
        self._session_gen += 1
        self._hard_silence_nc_stream()
        self._hard_silence_qplayer()
        self._using_nc_stream = False
        self._apply_volume()

        self._pending_autoplay = autoplay
        self._pending_seek_beatmap_ms = max(0, seek_bm_ms)
        self._last_pos_ms = float(self._pending_seek_beatmap_ms)
        self._last_pos_ts = time.perf_counter()
        self._player_source_path = path
        self._player.setSource(QUrl.fromLocalFile(path))
        self._player.setPlaybackRate(rate)
        # Only play immediately if starting from 0; if seeking mid-track, let LoadedMedia seek first
        # so the track intro doesn't briefly blip before jumping!
        if autoplay and self._pending_seek_beatmap_ms == 0:
            self._player.play()

    def set_speed_mode(self, mode: str) -> None:
        """Set playback speed/mod: 'ht' (0.75x), 'normal' (1.0x), '1.25x', 'dt' (1.5x), or 'nc' (1.5x + pitch↑)."""
        cur_bm_pos = int(self._interpolated_position_ms())
        was_playing = self._is_playing or self._pending_autoplay

        rate_map = {"ht": 0.75, "normal": 1.0, "1.25x": 1.25, "dt": 1.5, "nc": NC_FACTOR}
        new_rate = rate_map.get(mode, 1.0)
        want_nc = mode == "nc"

        if want_nc == self._nightcore_enabled and abs(new_rate - self._playback_rate) < 0.005:
            return

        self._playback_rate = new_rate
        was_nc = self._nightcore_enabled
        self._nightcore_enabled = want_nc

        if not self._current_path or not os.path.isfile(self._current_path):
            self.bpmUpdated.emit(self._tracker.sample(float(cur_bm_pos), self.playback_rate))
            return

        if want_nc and not was_nc:
            # Switch QMediaPlayer -> NightcoreStreamPlayer with strict mutual exclusion
            self._start_nc_or_fallback(self._current_path, start_bm_ms=cur_bm_pos, autoplay=was_playing)
        elif not want_nc and was_nc:
            # Switch NightcoreStreamPlayer -> QMediaPlayer with strict mutual exclusion
            self._load_direct_source(
                self._current_path,
                rate=self._playback_rate,
                seek_bm_ms=cur_bm_pos,
                autoplay=was_playing,
            )
        elif not want_nc:
            # Staying on QMediaPlayer (ht / normal / 1.25x / dt): update rate in-place without reloading!
            self._hard_silence_nc_stream()
            self._using_nc_stream = False
            self._apply_volume()
            self._last_pos_ms = float(cur_bm_pos)
            self._last_pos_ts = time.perf_counter()
            if self._player_source_path != self._current_path:
                self._load_direct_source(
                    self._current_path,
                    rate=self._playback_rate,
                    seek_bm_ms=cur_bm_pos,
                    autoplay=was_playing,
                )
            else:
                self._player.setPlaybackRate(self._playback_rate)

        self.bpmUpdated.emit(self._tracker.sample(float(cur_bm_pos), self.playback_rate))

    def set_playback_rate(self, rate: float) -> None:
        if abs(rate - 0.75) < 0.02:
            self.set_speed_mode("ht")
        elif abs(rate - 1.25) < 0.02:
            self.set_speed_mode("1.25x")
        elif abs(rate - 1.5) < 0.02:
            self.set_speed_mode("dt")
        else:
            self.set_speed_mode("normal")

    def update_timing_points(self, timing_points: List[TimingPoint], fallback_bpm: float = 0.0) -> None:
        self._tracker.set_timing_points(timing_points, fallback_bpm=fallback_bpm)
        self.bpmUpdated.emit(self._tracker.sample(self._interpolated_position_ms(), self.playback_rate))

    def play(self) -> None:
        if not self._current_path or not os.path.isfile(self._current_path):
            return
        if self._nightcore_enabled:
            if self._using_nc_stream and self._nc_stream._sink is not None:
                self._hard_silence_qplayer()
                self._apply_volume()
                self._nc_stream.play()
                return
            self._start_nc_or_fallback(
                self._current_path,
                start_bm_ms=int(self._last_pos_ms),
                autoplay=True,
            )
            return
        self._hard_silence_nc_stream()
        self._using_nc_stream = False
        if self._player_source_path != self._current_path:
            self._load_direct_source(
                self._current_path,
                rate=self._playback_rate,
                seek_bm_ms=int(self._last_pos_ms),
                autoplay=True,
            )
            return
        self._apply_volume()
        self._player.setPlaybackRate(self._playback_rate)
        if self._pending_seek_beatmap_ms > 0 and self._player.mediaStatus() in (
            QMediaPlayer.MediaStatus.LoadingMedia,
            QMediaPlayer.MediaStatus.NoMedia,
        ):
            self._pending_autoplay = True
            return
        self._player.play()

    def pause(self) -> None:
        self._pending_autoplay = False
        if self._using_nc_stream:
            self._nc_stream.pause()
            return
        self._player.pause()

    def toggle_play_pause(self) -> None:
        if self._is_playing:
            self.pause()
        else:
            self.play()

    def stop(self) -> None:
        was_playing = self._is_playing
        self._session_gen += 1
        self._hard_silence_nc_stream()
        self._hard_silence_qplayer()
        self._is_playing = False
        self._last_pos_ms = 0.0
        self._last_pos_ts = time.perf_counter()
        if was_playing:
            self.playbackStateChanged.emit(False)
        self.positionChanged.emit(0)
        self.bpmUpdated.emit(self._tracker.sample(0.0, self.playback_rate))

    def seek(self, beatmap_position_ms: int) -> None:
        dur = self.duration_ms
        clamped = max(0, min(beatmap_position_ms, dur if dur > 0 else beatmap_position_ms))
        if self._using_nc_stream:
            self._nc_stream.seek(clamped)
            pos = self._nc_stream.position_ms
            self._last_pos_ms = float(pos)
            self._last_pos_ts = time.perf_counter()
            self.positionChanged.emit(pos)
            self.bpmUpdated.emit(self._tracker.sample(float(pos), self.playback_rate))
            return

        status = self._player.mediaStatus()
        if status in (QMediaPlayer.MediaStatus.LoadingMedia, QMediaPlayer.MediaStatus.NoMedia):
            self._pending_seek_beatmap_ms = clamped
        else:
            self._pending_seek_beatmap_ms = 0
            self._player.setPosition(clamped)
        self._last_pos_ms = float(clamped)
        self._last_pos_ts = time.perf_counter()
        self.positionChanged.emit(clamped)
        self.bpmUpdated.emit(self._tracker.sample(float(clamped), self.playback_rate))

    def set_volume(self, percent: int) -> None:
        self._volume_percent = max(0, min(100, int(percent)))
        self._apply_volume()

    def set_muted(self, muted: bool) -> None:
        self._muted = bool(muted)
        self._apply_volume()

    def _interpolated_position_ms(self) -> float:
        if self._using_nc_stream:
            return float(self._nc_stream.position_ms)
        if self._pending_seek_beatmap_ms > 0:
            return float(self._pending_seek_beatmap_ms)
        if not self._is_playing:
            return self._last_pos_ms
        elapsed_ms = (time.perf_counter() - self._last_pos_ts) * 1000.0 * self.playback_rate
        interp = self._last_pos_ms + min(max(0.0, elapsed_ms), 220.0)
        dur = self.duration_ms
        if dur > 0:
            return min(interp, float(dur))
        return interp

    # --- QMediaPlayer handlers (guarded against overlap!) ---
    def _on_player_pos(self, pos: int) -> None:
        if self._using_nc_stream or not self._player_source_path:
            return
        if self._pending_seek_beatmap_ms > 0:
            return
        self._last_pos_ms = float(pos)
        self._last_pos_ts = time.perf_counter()
        self.positionChanged.emit(pos)

    def _on_player_dur(self, dur: int) -> None:
        if self._using_nc_stream or not self._player_source_path:
            return
        if dur > 0:
            self._duration_ms = dur
            self.durationChanged.emit(dur)

    def _on_player_state(self, state: QMediaPlayer.PlaybackState) -> None:
        if self._using_nc_stream:
            # Safety net: if QMediaPlayer somehow emitted Playing while NC is active, silence it immediately!
            if state == QMediaPlayer.PlaybackState.PlayingState:
                self._hard_silence_qplayer()
            return
        if not self._player_source_path:
            return
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        self._is_playing = playing
        if self._pending_seek_beatmap_ms == 0:
            self._last_pos_ms = float(self._player.position())
            self._last_pos_ts = time.perf_counter()
        self.playbackStateChanged.emit(playing)

    def _on_media_status(self, status: QMediaPlayer.MediaStatus) -> None:
        if self._using_nc_stream:
            if status in (QMediaPlayer.MediaStatus.LoadedMedia, QMediaPlayer.MediaStatus.BufferedMedia):
                self._hard_silence_qplayer()
            return
        if not self._player_source_path:
            return
        if status == QMediaPlayer.MediaStatus.LoadedMedia:
            self._player.setPlaybackRate(self._playback_rate)
            if self._pending_seek_beatmap_ms > 0:
                target = self._pending_seek_beatmap_ms
                self._pending_seek_beatmap_ms = 0
                self._player.setPosition(target)
                self._last_pos_ms = float(target)
                self._last_pos_ts = time.perf_counter()
                self.positionChanged.emit(target)
            if self._pending_autoplay and not self._is_playing:
                self._pending_autoplay = False
                self._player.play()
        elif status == QMediaPlayer.MediaStatus.EndOfMedia:
            self._is_playing = False
            self.trackFinished.emit()

    def _on_error(self, error: QMediaPlayer.Error, err_str: str) -> None:
        if self._using_nc_stream or not self._player_source_path:
            return
        if error != QMediaPlayer.Error.NoError:
            self.errorOccurred.emit(err_str)

    # --- NightcoreStreamPlayer handlers ---
    def _on_nc_pos(self, pos: int) -> None:
        if not self._using_nc_stream:
            return
        self._last_pos_ms = float(pos)
        self._last_pos_ts = time.perf_counter()
        self.positionChanged.emit(pos)

    def _on_nc_dur(self, dur: int) -> None:
        if not self._using_nc_stream:
            return
        if dur > 0:
            self._duration_ms = dur
            self.durationChanged.emit(dur)

    def _on_nc_state(self, playing: bool) -> None:
        if not self._using_nc_stream:
            if playing:
                self._hard_silence_nc_stream()
            return
        self._is_playing = playing
        self.playbackStateChanged.emit(playing)

    def _on_nc_finished(self) -> None:
        if not self._using_nc_stream:
            return
        self._is_playing = False
        self.trackFinished.emit()

    def _on_tick(self) -> None:
        pos = self._interpolated_position_ms()
        snap = self._tracker.sample(pos, self.playback_rate)
        self.bpmUpdated.emit(snap)
