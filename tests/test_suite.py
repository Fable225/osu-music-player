"""Comprehensive end-to-end tests + visual screenshot verification for osu! Music Player."""
from __future__ import annotations

import hashlib
import http.server
import json
import math
import os
import re
import shutil
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import time

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFilter

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from osu_player import i18n
from osu_player.audio_engine import AudioEngine
from osu_player.bpm_tracker import BpmTracker, format_bpm
from osu_player.detector import (
    AppConfig,
    get_config_path,
    is_valid_stable_dir,
    load_config,
    save_config,
)
from osu_player.lazer_loader import load_lazer_library
import osu_player.library as library_mod
from osu_player.library import enrich_difficulty, scan_library
from osu_player.library_cache import clear_library_cache, get_library_cache_path
from osu_player.models import TimingPoint
from osu_player.nc_streamer import NightcoreStreamPlayer
from osu_player.osu_db_parser import parse_collection_db, parse_osu_db, scan_songs_folder
from osu_player.osu_parser import parse_osu_backgrounds, parse_osu_file
from osu_player.ui.about_dialog import AboutDialog
from osu_player.ui.main_window import OsuMusicPlayerWindow
from osu_player.ui.settings_dialog import SettingsDialog
from osu_player.ui.update_dialog import UpdateDialog
from osu_player.updater import (
    GITHUB_LATEST_RELEASE_URL,
    UpdateCheckResult,
    check_for_updates,
    is_newer_version,
    sanitize_release_url,
)


def _write_uleb128(val: int) -> bytes:
    out = bytearray()
    while True:
        b = val & 0x7F
        val >>= 7
        if val != 0:
            b |= 0x80
        out.append(b)
        if val == 0:
            break
    return bytes(out)


def _write_osu_str(s: str) -> bytes:
    if not s:
        return b"\x00"
    raw = s.encode("utf-8")
    return b"\x0b" + _write_uleb128(len(raw)) + raw


def _build_synthetic_osu_db(version: int, entries: list[dict]) -> bytes:
    buf = bytearray()
    buf += struct.pack("<i", version)
    buf += struct.pack("<i", len(entries))  # folder_count
    buf += b"\x01"  # account_unlocked
    buf += struct.pack("<q", 0)  # unlock date
    buf += _write_osu_str("TestPlayer")
    buf += struct.pack("<i", len(entries))

    for e in entries:
        entry_buf = bytearray()
        entry_buf += _write_osu_str(e["artist"])
        entry_buf += _write_osu_str(e["artist_unicode"])
        entry_buf += _write_osu_str(e["title"])
        entry_buf += _write_osu_str(e["title_unicode"])
        entry_buf += _write_osu_str(e["creator"])
        entry_buf += _write_osu_str(e["difficulty"])
        entry_buf += _write_osu_str(e["audio"])
        entry_buf += _write_osu_str(e["md5"])
        entry_buf += _write_osu_str(e["osu_file"])
        entry_buf += struct.pack("<B", 4)  # ranked
        entry_buf += struct.pack("<hhh", 100, 50, 2)
        entry_buf += struct.pack("<q", 638500000000000000)  # ticks
        entry_buf += struct.pack("<ffff", 9.0, 4.0, 6.0, 8.5)
        entry_buf += struct.pack("<d", 1.8)
        # 4 star rating dicts
        for m in range(4):
            if m == 0:
                entry_buf += struct.pack("<i", 1)
                if version >= 20250107:
                    entry_buf += b"\x08" + struct.pack("<i", 0) + b"\x0c" + struct.pack("<f", e["sr"])
                else:
                    entry_buf += b"\x08" + struct.pack("<i", 0) + b"\x0d" + struct.pack("<d", e["sr"])
            else:
                entry_buf += struct.pack("<i", 0)
        entry_buf += struct.pack("<iii", e["length"] // 1000, e["length"], e["preview"])
        # Timing points
        tps = e["tps"]
        entry_buf += struct.pack("<i", len(tps))
        for beat_len, offset, uninh in tps:
            entry_buf += struct.pack("<dd?", beat_len, offset, uninh)
        entry_buf += struct.pack("<iii", e["bm_id"], e["set_id"], 0)
        entry_buf += b"\x09\x09\x09\x09"  # grades
        entry_buf += struct.pack("<h", 0)
        entry_buf += struct.pack("<f", 0.7)
        entry_buf += struct.pack("<B", 0)  # mode std
        entry_buf += _write_osu_str(e.get("source", ""))
        entry_buf += _write_osu_str(e.get("tags", ""))
        entry_buf += struct.pack("<h", 0)
        entry_buf += _write_osu_str("")  # title font
        entry_buf += b"\x00"  # unplayed
        entry_buf += struct.pack("<q", 0)
        entry_buf += b"\x00"  # is_osz2
        entry_buf += _write_osu_str(e["folder"])
        entry_buf += struct.pack("<q", 0)
        entry_buf += b"\x00\x00\x00\x00\x00"  # 5 bools
        entry_buf += struct.pack("<i", 0)
        entry_buf += struct.pack("<B", 0)

        if version < 20191106:
            buf += struct.pack("<i", len(entry_buf))
        buf += entry_buf
    return bytes(buf)


def _build_synthetic_collection_db(cols: list[tuple[str, list[str]]]) -> bytes:
    buf = bytearray()
    buf += struct.pack("<ii", 20250107, len(cols))
    for name, hashes in cols:
        buf += _write_osu_str(name)
        buf += struct.pack("<i", len(hashes))
        for h in hashes:
            buf += _write_osu_str(h)
    return bytes(buf)


def _make_artwork(path: str, colors: tuple[tuple[int, int, int], tuple[int, int, int]], accent: tuple[int, int, int]) -> None:
    w, h = 1280, 720
    img = Image.new("RGB", (w, h))
    draw = ImageDraw.Draw(img)
    c1, c2 = colors
    for y in range(h):
        t = y / (h - 1)
        r = int(c1[0] * (1 - t) + c2[0] * t)
        g = int(c1[1] * (1 - t) + c2[1] * t)
        b = int(c1[2] * (1 - t) + c2[2] * t)
        draw.line([(0, y), (w, y)], fill=(r, g, b))
    # Stylized glowing moon/horizon + osu! geometric rings
    draw.ellipse((780, 90, 1140, 450), fill=accent)
    draw.ellipse((720, 30, 1200, 510), outline=(255, 255, 255), width=6)
    draw.polygon([(0, 560), (340, 380), (680, 520), (960, 410), (1280, 530), (1280, 720), (0, 720)], fill=(18, 14, 32))
    draw.ellipse((150, 140, 350, 340), outline=accent, width=10)
    draw.ellipse((190, 180, 310, 300), outline=(255, 255, 255), width=5)
    img.save(path, format="JPEG", quality=92)


def _make_audio(path: str, fmt: str, freq: int = 440, duration_s: int = 4) -> None:
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    codec = "libmp3lame" if fmt == "mp3" else "libvorbis"
    tmp_with_ext = path + f".{fmt}"
    subprocess.run(
        [ff, "-y", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={duration_s}", "-c:a", codec, tmp_with_ext],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    os.replace(tmp_with_ext, path)


def test_osu_parser_and_bpm_tracker(tmp_dir: str) -> None:
    osu_content = """osu file format v14

[General]
AudioFilename: song.mp3
PreviewTime: 1500
Mode: 0

[Metadata]
Title: Senbonzakura
TitleUnicode: 千本桜
Artist: KurousaP feat. Hatsune Miku
ArtistUnicode: 黒うさP feat. 初音ミク
Creator: Sotarks
Version: Extra
Source: VOCALOID
Tags: vocaloid miku sakura japanese
BeatmapID: 123456
BeatmapSetID: 654321

[Events]
//Background and Video events
0,0,"sakura, night bg.jpg",0,0
0,0,"sakura_alt.png",0,0
//Break Periods

[TimingPoints]
500,400,4,1,0,100,1,0
1000,-50,4,1,0,100,0,0
2000,300,3,1,0,100,1,0
3500,250,4,1,0,100,1,0
"""
    p = os.path.join(tmp_dir, "test.osu")
    with open(p, "w", encoding="utf-8-sig") as f:
        f.write(osu_content)

    parsed = parse_osu_file(p)
    assert parsed.title_unicode == "千本桜", parsed.title_unicode
    assert parsed.artist_unicode == "黒うさP feat. 初音ミク", parsed.artist_unicode
    assert parsed.background_filename == "sakura, night bg.jpg", parsed.background_filename
    assert parsed.background_filenames == ["sakura, night bg.jpg", "sakura_alt.png"], parsed.background_filenames
    assert parse_osu_backgrounds(p) == ["sakura, night bg.jpg", "sakura_alt.png"]
    assert len(parsed.timing_points) == 3, f"Expected 3 uninherited TPs, got {len(parsed.timing_points)}"
    assert abs(parsed.timing_points[0].bpm - 150.0) < 0.01
    assert abs(parsed.timing_points[1].bpm - 200.0) < 0.01
    assert parsed.timing_points[1].meter == 3
    assert abs(parsed.timing_points[2].bpm - 240.0) < 0.01

    tracker = BpmTracker()
    tracker.set_timing_points(parsed.timing_points)
    # Before first TP -> uses first TP (150 BPM)
    s0 = tracker.sample(100.0, 1.0)
    assert s0.has_bpm and abs(s0.effective_bpm - 150.0) < 0.01
    # At 2100ms -> 200 BPM, 3/4 meter, segment 2/3
    s1 = tracker.sample(2100.0, 1.0)
    assert abs(s1.effective_bpm - 200.0) < 0.01 and s1.meter == 3 and s1.segment_index == 2 and s1.segment_count == 3
    # At 3600ms with DT 1.5x -> 240 * 1.5 = 360 BPM
    s2 = tracker.sample(3600.0, 1.5)
    assert abs(s2.effective_bpm - 360.0) < 0.01 and s2.is_variable
    assert format_bpm(s2.effective_bpm) == "360"
    print("[PASS] .osu parser & BpmTracker tests")


def test_stable_db_both_versions_and_collections(tmp_dir: str) -> str:
    stable_root = os.path.join(tmp_dir, "osu_stable")
    songs_dir = os.path.join(stable_root, "Songs")
    folder1 = os.path.join(songs_dir, "1001 Camellia - Ghost")
    folder2 = os.path.join(songs_dir, "1002 Jay Chou - Qilixiang")
    os.makedirs(folder1, exist_ok=True)
    os.makedirs(folder2, exist_ok=True)

    _make_artwork(os.path.join(folder1, "ghost_bg.jpg"), ((28, 12, 58), (110, 22, 85)), (255, 102, 171))
    _make_artwork(os.path.join(folder1, "ghost_alt_bg.jpg"), ((8, 22, 52), (24, 96, 175)), (77, 163, 255))
    shutil.copyfile(os.path.join(folder1, "ghost_bg.jpg"), os.path.join(folder1, "ghost_bg_dup.jpg"))
    _make_artwork(os.path.join(folder2, "summer_bg.jpg"), ((14, 48, 82), (42, 118, 145)), (255, 200, 90))
    _make_audio(os.path.join(folder1, "audio.mp3"), "mp3", freq=440, duration_s=4)
    _make_audio(os.path.join(folder2, "audio.ogg"), "ogg", freq=523, duration_s=4)

    osu1 = os.path.join(folder1, "Camellia - Ghost [Another].osu")
    with open(osu1, "w", encoding="utf-8") as f:
        f.write("""osu file format v14
[General]
AudioFilename: audio.mp3
PreviewTime: 1200
[Metadata]
Title: GHOST
TitleUnicode: ゴースト (幽霊)
Artist: Camellia
ArtistUnicode: かめりあ
Creator: Nathan
Version: Another
Source: Beat Saber OST
Tags: speedcore camellia
[Events]
0,0,"ghost_bg.jpg",0,0
[TimingPoints]
0,352.941176,4,1,0,100,1,0
1500,272.727272,4,1,0,100,1,0
2800,300,3,1,0,100,1,0
""")

    osu1_alt = os.path.join(folder1, "Camellia - Ghost [Collab Hard].osu")
    with open(osu1_alt, "w", encoding="utf-8") as f:
        f.write("""osu file format v14
[General]
AudioFilename: audio.mp3
PreviewTime: 1200
[Metadata]
Title: GHOST
TitleUnicode: ゴースト (幽霊)
Artist: Camellia
ArtistUnicode: かめりあ
Creator: Nathan
Version: Collab Hard
Source: Beat Saber OST
Tags: speedcore camellia
[Events]
0,0,"ghost_alt_bg.jpg",0,0
[TimingPoints]
0,352.941176,4,1,0,100,1,0
""")

    osu1_dup = os.path.join(folder1, "Camellia - Ghost [Normal].osu")
    with open(osu1_dup, "w", encoding="utf-8") as f:
        f.write("""osu file format v14
[General]
AudioFilename: audio.mp3
PreviewTime: 1200
[Metadata]
Title: GHOST
TitleUnicode: ゴースト (幽霊)
Artist: Camellia
ArtistUnicode: かめりあ
Creator: Nathan
Version: Normal
Source: Beat Saber OST
Tags: speedcore camellia
[Events]
0,0,"ghost_bg_dup.jpg",0,0
[TimingPoints]
0,352.941176,4,1,0,100,1,0
""")

    osu2 = os.path.join(folder2, "Jay Chou - Qilixiang [Hard].osu")
    with open(osu2, "w", encoding="utf-8") as f:
        f.write("""osu file format v14
[General]
AudioFilename: audio.ogg
PreviewTime: 1000
[Metadata]
Title: Qilixiang
TitleUnicode: 七里香
Artist: Jay Chou
ArtistUnicode: 周杰倫
Creator: TaiwanMapper
Version: Hard
Source: 七里香專輯
Tags: mandopop chinese
[Events]
0,0,"summer_bg.jpg",0,0
[TimingPoints]
0,428.571428,4,1,0,100,1,0
""")

    entries = [
        {
            "artist": "Camellia",
            "artist_unicode": "かめりあ",
            "title": "GHOST",
            "title_unicode": "ゴースト (幽霊)",
            "creator": "Nathan",
            "difficulty": "Another",
            "audio": "audio.mp3",
            "md5": "11111111111111111111111111111111",
            "osu_file": "Camellia - Ghost [Another].osu",
            "sr": 6.45,
            "length": 4000,
            "preview": 1200,
            "tps": [(352.941176, 0.0, True), (272.727272, 1500.0, True), (300.0, 2800.0, True)],
            "bm_id": 2001,
            "set_id": 1001,
            "source": "Beat Saber OST",
            "tags": "speedcore camellia",
            "folder": "1001 Camellia - Ghost",
        },
        {
            "artist": "Camellia",
            "artist_unicode": "かめりあ",
            "title": "GHOST",
            "title_unicode": "ゴースト (幽霊)",
            "creator": "Nathan",
            "difficulty": "Collab Hard",
            "audio": "audio.mp3",
            "md5": "11111111111111111111111111111112",
            "osu_file": "Camellia - Ghost [Collab Hard].osu",
            "sr": 4.80,
            "length": 4000,
            "preview": 1200,
            "tps": [(352.941176, 0.0, True)],
            "bm_id": 2003,
            "set_id": 1001,
            "source": "Beat Saber OST",
            "tags": "speedcore camellia",
            "folder": "1001 Camellia - Ghost",
        },
        {
            "artist": "Camellia",
            "artist_unicode": "かめりあ",
            "title": "GHOST",
            "title_unicode": "ゴースト (幽霊)",
            "creator": "Nathan",
            "difficulty": "Normal",
            "audio": "audio.mp3",
            "md5": "11111111111111111111111111111113",
            "osu_file": "Camellia - Ghost [Normal].osu",
            "sr": 3.10,
            "length": 4000,
            "preview": 1200,
            "tps": [(352.941176, 0.0, True)],
            "bm_id": 2004,
            "set_id": 1001,
            "source": "Beat Saber OST",
            "tags": "speedcore camellia",
            "folder": "1001 Camellia - Ghost",
        },
        {
            "artist": "Jay Chou",
            "artist_unicode": "周杰倫",
            "title": "Qilixiang",
            "title_unicode": "七里香",
            "creator": "TaiwanMapper",
            "difficulty": "Hard",
            "audio": "audio.ogg",
            "md5": "22222222222222222222222222222222",
            "osu_file": "Jay Chou - Qilixiang [Hard].osu",
            "sr": 4.20,
            "length": 4000,
            "preview": 1000,
            "tps": [(428.571428, 0.0, True)],
            "bm_id": 2002,
            "set_id": 1002,
            "source": "七里香專輯",
            "tags": "mandopop chinese",
            "folder": "1002 Jay Chou - Qilixiang",
        },
    ]

    # Verify BOTH pre-20250107 (double) AND 20250107 (float) osu!.db parsing!
    for ver in (20240123, 20250107):
        db_path = os.path.join(stable_root, "osu!.db")
        with open(db_path, "wb") as f:
            f.write(_build_synthetic_osu_db(ver, entries))
        songs = parse_osu_db(db_path, songs_dir)
        assert len(songs) == 2, f"ver {ver}: expected 2 songs, got {len(songs)}"
        titles = {s.display_title for s in songs}
        assert "ゴースト (幽霊)" in titles and "七里香" in titles, titles

    # Write collection.db
    col_path = os.path.join(stable_root, "collection.db")
    with open(col_path, "wb") as f:
        f.write(_build_synthetic_collection_db([("我的最愛", ["11111111111111111111111111111111"])]))
    cols = parse_collection_db(col_path)
    assert len(cols) == 1 and cols[0].name == "我的最愛"

    # Also verify direct Songs/ folder scanner
    scanned = scan_songs_folder(songs_dir)
    assert len(scanned) == 2

    print("[PASS] osu!.db (pre/post 20250107), collection.db & Songs scanner tests")
    return stable_root


def test_lazer_end_to_end(tmp_dir: str) -> str:
    lazer_dir = os.path.join(tmp_dir, "osu_lazer")
    files_dir = os.path.join(lazer_dir, "files")
    os.makedirs(files_dir, exist_ok=True)

    # Reuse test_lazer_client.realm built earlier or build fresh if missing
    realm_dst = os.path.join(lazer_dir, "client.realm")
    prev_realm = os.path.join(tempfile.gettempdir(), "test_lazer_client.realm")
    assert os.path.isfile(prev_realm), f"Missing {prev_realm}"
    shutil.copyfile(prev_realm, realm_dst)

    # Place real extensionless hashed files matching hashes inside test_lazer_client.realm
    h_audio = "aa11223344556677889900aabbccddeeff0011223344556677889900aabbccdd"
    h_bg = "bb11223344556677889900aabbccddeeff0011223344556677889900aabbccdd"
    h_osu = "cc11223344556677889900aabbccddeeff0011223344556677889900aabbccdd"

    def place(h: str) -> str:
        d = os.path.join(files_dir, h[0], h[:2])
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, h)

    _make_audio(place(h_audio), "ogg", freq=659, duration_s=4)
    _make_artwork(place(h_bg), ((18, 20, 62), (75, 24, 98)), (56, 217, 245))
    with open(place(h_osu), "w", encoding="utf-8") as f:
        f.write("""osu file format v14
[General]
AudioFilename: audio.ogg
PreviewTime: 1000
[Metadata]
Title: Yoru ni Kakeru
TitleUnicode: 夜に駆ける
Artist: YOASOBI
ArtistUnicode: YOASOBI
Creator: Monstrata
Version: Expert
Source: タナトスの誘惑
[Events]
0,0,"bg.jpg",0,0
[TimingPoints]
0,461.538461,4,1,0,100,1,0
1800,375.0,4,1,0,100,1,0
""")

    songs, cols, warns = load_lazer_library(lazer_dir)
    assert not warns, f"Unexpected lazer warnings: {warns}"
    assert len(songs) == 1, f"Expected 1 lazer song, got {len(songs)}"
    assert songs[0].display_title == "夜に駆ける", songs[0].display_title
    assert len(cols) == 1 and cols[0].name == "最愛 J-POP"

    enrich_difficulty(songs[0])
    assert len(songs[0].active_timing_points) == 2
    assert abs(songs[0].active_timing_points[0].bpm - 130.0) < 0.05
    assert abs(songs[0].active_timing_points[1].bpm - 160.0) < 0.05
    assert os.path.isfile(songs[0].active_background_path)
    print("[PASS] osu!lazer Realm + extensionless hashed files end-to-end test")
    return lazer_dir


def test_library_cache_and_incremental_refresh(stable_root: str, lazer_dir: str) -> None:
    clear_library_cache()
    cfg = AppConfig(
        stable_path=stable_root,
        lazer_path=lazer_dir,
        enable_stable=True,
        enable_lazer=True,
    )

    calls = {"stable": 0, "lazer": 0}
    orig_parse_db = library_mod.parse_osu_db
    orig_load_lazer = library_mod.load_lazer_library

    def spy_parse_db(*args, **kwargs):
        calls["stable"] += 1
        return orig_parse_db(*args, **kwargs)

    def spy_load_lazer(*args, **kwargs):
        calls["lazer"] += 1
        return orig_load_lazer(*args, **kwargs)

    library_mod.parse_osu_db = spy_parse_db
    library_mod.load_lazer_library = spy_load_lazer
    try:
        # 1. Cold scan populates cache
        r1 = scan_library(cfg, use_cache=True)
        assert r1.stable_count == 2 and r1.lazer_count == 1
        assert calls == {"stable": 1, "lazer": 1}, calls
        assert os.path.isfile(get_library_cache_path())

        # 2. Warm cached launch: ZERO database reads!
        early_hits = []
        r2 = scan_library(cfg, use_cache=True, cached_cb=lambda r: early_hits.append(r))
        assert r2.stable_count == 2 and r2.lazer_count == 1
        assert calls == {"stable": 1, "lazer": 1}, f"Expected zero rescans on cache hit, got {calls}"
        assert len(early_hits) == 0, "Exact cache hit should not fire redundant early callback"

        # 3. Touch osu!.db mtime -> ONLY stable rescans; lazer stays untouched from cache!
        db_path = os.path.join(stable_root, "osu!.db")
        st = os.stat(db_path)
        os.utime(db_path, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
        r3 = scan_library(cfg, use_cache=True, cached_cb=lambda r: early_hits.append(r))
        assert r3.stable_count == 2 and r3.lazer_count == 1
        assert len(early_hits) == 1, "Stale cache should emit cached library immediately while refreshing"
        assert calls == {"stable": 2, "lazer": 1}, f"Only stable should rescan! Got {calls}"

        # 4. Manual force_full rescan refreshes both
        r4 = scan_library(cfg, use_cache=True, force_full=True)
        assert r4.stable_count == 2 and r4.lazer_count == 1
        assert calls == {"stable": 3, "lazer": 2}, calls

        # 5. Corrupted cache file recovers gracefully
        with open(get_library_cache_path(), "wb") as f:
            f.write(b"NOT_A_VALID_PICKLE")
        r5 = scan_library(cfg, use_cache=True)
        assert r5.stable_count == 2 and r5.lazer_count == 1
        assert calls == {"stable": 4, "lazer": 3}, calls
    finally:
        library_mod.parse_osu_db = orig_parse_db
        library_mod.load_lazer_library = orig_load_lazer

    print("[PASS] Smart library cache, incremental per-source refresh & corruption recovery tests")


def test_updater_logic_and_http_mock() -> None:
    # 1. SemVer comparison edge cases
    assert is_newer_version("v1.2.0", "1.1.0")
    assert is_newer_version("1.10.0", "1.2.9")
    assert is_newer_version("2.0", "1.9.9")
    assert is_newer_version("1.2.0", "1.2.0-beta.2")
    assert is_newer_version("1.2.0-beta.10", "1.2.0-beta.2")
    assert not is_newer_version("1.2.0", "1.2.0")
    assert not is_newer_version("v1.2", "1.2.0")
    assert not is_newer_version("1.1.9", "1.2.0")
    assert not is_newer_version("1.2.0-rc.1", "1.2.0")
    assert not is_newer_version("invalid", "1.2.0")

    # 2. Release URL sanitization
    assert sanitize_release_url("https://github.com/Fable225/osu-music-player/releases/tag/v1.3.0").endswith("v1.3.0")
    assert sanitize_release_url("http://evil.example/payload.exe") == GITHUB_LATEST_RELEASE_URL
    assert sanitize_release_url("javascript:alert(1)") == GITHUB_LATEST_RELEASE_URL

    # 3. Local HTTP mock server testing 200 update, 200 up-to-date, 403 -> 302 redirect fallback, 404, and 500
    state = {"mode": "update"}

    class MockGitHubHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            return

        def do_HEAD(self):  # noqa: N802
            if self.path == "/releases/latest":
                self.send_response(302)
                self.send_header(
                    "Location",
                    "https://github.com/Fable225/osu-music-player/releases/tag/v1.4.2",
                )
                self.end_headers()
                return
            self.send_response(404)
            self.end_headers()

        def do_GET(self):  # noqa: N802
            mode = state["mode"]
            if mode == "update":
                payload = {
                    "tag_name": "v1.3.0",
                    "name": "osu! Music Player v1.3.0",
                    "body": "### What's New\n- Automatic GitHub update checker\n- Faster library startup",
                    "html_url": "https://github.com/Fable225/osu-music-player/releases/tag/v1.3.0",
                    "published_at": "2026-12-10T08:00:00Z",
                    "draft": False,
                    "prerelease": False,
                }
                raw = json.dumps(payload).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            elif mode == "rate_limit":
                self.send_response(403)
                self.end_headers()
            elif mode == "not_found":
                self.send_response(404)
                self.end_headers()
            else:
                self.send_response(500)
                self.end_headers()

    class ReusableTCPServer(socketserver.TCPServer):
        allow_reuse_address = True

    with ReusableTCPServer(("127.0.0.1", 0), MockGitHubHandler) as httpd:
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            api_url = f"http://127.0.0.1:{port}/api/latest"
            latest_url = f"http://127.0.0.1:{port}/releases/latest"

            # Newer version available
            state["mode"] = "update"
            r_new = check_for_updates(current_version="1.2.0", api_url=api_url, latest_page_url=latest_url)
            assert r_new.status == "update_available" and r_new.has_update, r_new
            assert r_new.latest_version == "1.3.0"
            assert r_new.published_at == "2026-12-10"
            assert "Automatic GitHub update checker" in r_new.release_notes

            # Already up to date
            r_same = check_for_updates(current_version="1.3.0", api_url=api_url, latest_page_url=latest_url)
            assert r_same.status == "up_to_date" and not r_same.has_update, r_same

            # API 403 rate limit -> automatic 302 redirect fallback!
            state["mode"] = "rate_limit"
            r_fb = check_for_updates(current_version="1.2.0", api_url=api_url, latest_page_url=latest_url)
            assert r_fb.status == "update_available" and r_fb.latest_version == "1.4.2", r_fb
            assert r_fb.release_url.endswith("/releases/tag/v1.4.2")

            # 404 (no releases yet) -> graceful up_to_date
            state["mode"] = "not_found"
            r_404 = check_for_updates(current_version="1.2.0", api_url=api_url, latest_page_url=latest_url)
            assert r_404.status == "up_to_date", r_404

            # 500 error -> graceful error without exception
            state["mode"] = "error"
            r_err = check_for_updates(current_version="1.2.0", api_url=api_url, latest_page_url="")
            assert r_err.status == "error" and "500" in r_err.error_message, r_err
        finally:
            httpd.shutdown()

    print("[PASS] GitHub update checker SemVer, sanitization, mock API & rate-limit fallback tests")


def test_regression_fixes(tmp_dir: str) -> None:
    # 1. i18n key & placeholder parity across all supported languages
    base_keys = set(i18n._STRINGS["zh_TW"].keys())
    ph_re = re.compile(r"\{([a-zA-Z0-9_]+)(?::[^}]*)?\}")
    for lang, table in i18n._STRINGS.items():
        assert set(table.keys()) == base_keys, f"i18n key mismatch for {lang}"
        for k in base_keys:
            assert set(ph_re.findall(table[k])) == set(ph_re.findall(i18n._STRINGS["zh_TW"][k])), (lang, k)

    # 2. Detector must reject Velopack & Squirrel osu!lazer install dirs as osu!stable
    velopack_dir = os.path.join(tmp_dir, "osulazer_velopack")
    os.makedirs(os.path.join(velopack_dir, "current"), exist_ok=True)
    open(os.path.join(velopack_dir, "osu!.exe"), "wb").close()
    open(os.path.join(velopack_dir, "current", "osu.Game.dll"), "wb").close()
    open(os.path.join(velopack_dir, "velopack.log"), "wb").close()
    assert not is_valid_stable_dir(velopack_dir), "Velopack osulazer dir must NOT match osu!stable!"

    squirrel_dir = os.path.join(tmp_dir, "osulazer_squirrel")
    os.makedirs(os.path.join(squirrel_dir, "app-2026.1.0"), exist_ok=True)
    open(os.path.join(squirrel_dir, "osu!.exe"), "wb").close()
    open(os.path.join(squirrel_dir, "app-2026.1.0", "osu.Game.dll"), "wb").close()
    assert not is_valid_stable_dir(squirrel_dir), "Squirrel osulazer dir must NOT match osu!stable!"

    # 3. Malformed .osu & non-finite / meme 114514 BPM sanitization
    weird_osu = os.path.join(tmp_dir, "weird_bpm.osu")
    with open(weird_osu, "w", encoding="utf-8") as f:
        f.write(
            "osu file format v14\n[General]\nAudioFilename: a.mp3\nPreviewTime: inf\n"
            "[Events]\n0,0,\"bg.jpg\",0,0\n0,0,\"BG.JPG\",0,0\n 0,0,\"indented_fake.jpg\",0,0\n"
            "[TimingPoints]\nNaN,500,4,1,0,100,1,0\n0,0.52395,4,1,0,100,1,0\n1000,400,4,1,0,100,1,0\n"
            "[HitObjects]\n100,100,inf,1,0,0:0:0:0:\n"
        )
    parsed = parse_osu_file(weird_osu, parse_hitobjects_end=True)
    assert parsed.background_filenames == ["bg.jpg"], parsed.background_filenames
    assert parse_osu_backgrounds(weird_osu) == ["bg.jpg"]
    assert len(parsed.timing_points) == 1 and abs(parsed.timing_points[0].bpm - 150.0) < 0.01

    tr = BpmTracker()
    tr.set_timing_points(
        [
            TimingPoint(offset_ms=float("nan"), beat_length=500.0, meter=4),
            TimingPoint(offset_ms=0.0, beat_length=1e-9, meter=4),
            TimingPoint(offset_ms=0.0, beat_length=float("inf"), meter=4),
        ],
        fallback_bpm=float("nan"),
    )
    snap = tr.sample(500.0, 1.0)
    assert not snap.has_bpm and format_bpm(float("nan")) == "---" and format_bpm(float("inf")) == "---"

    # 4. Malformed config.json type coercion & atomic save_config
    cfg_path = get_config_path()
    os.makedirs(os.path.dirname(cfg_path), exist_ok=True)
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump({"volume": "bad", "bg_blur_strength": None, "bg_dim_percent": 999, "language": 42, "speed_mode": None}, f)
    loaded = load_config()
    assert loaded.volume == 75 and loaded.bg_blur_strength == 0 and loaded.bg_dim_percent == 75
    assert loaded.language == "zh_TW" and loaded.speed_mode == "normal"
    save_config(loaded)
    assert os.path.isfile(cfg_path) and not os.path.exists(cfg_path + ".tmp")

    # 5. Low-sample-rate (8kHz mono) NightcoreStreamPlayer upsampling + AudioEngine lifecycle
    app = QApplication.instance() or QApplication([])
    low_wav = os.path.join(tmp_dir, "low_8k_mono.wav")
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run(
        [ff, "-y", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=8000:duration=2.0", "-ac", "1", "-ar", "8000", low_wav],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    nc = NightcoreStreamPlayer()
    assert nc.open_and_start(low_wav, start_beatmap_ms=0, autoplay=False)
    nc._decode_until_buffered(target_bytes=1024 * 1024)
    assert len(nc._pcm_queue) >= int(44100 * 4 * (2.0 / 1.5) * 0.85), f"Truncated 8kHz NC decode: {len(nc._pcm_queue)}"
    nc.close()

    std_mp3 = os.path.join(tmp_dir, "life.mp3")
    _make_audio(std_mp3, "mp3", freq=440, duration_s=3)
    eng = AudioEngine()
    eng.set_volume(0)
    eng.set_muted(True)
    states: list[bool] = []
    eng.playbackStateChanged.connect(lambda p: states.append(p))

    # stop() -> play() recovers in both Normal and NC modes
    eng.load_track(std_mp3, [TimingPoint(0.0, 500.0, 4)], fallback_duration_ms=3000, autoplay=True)
    for _ in range(15):
        app.processEvents()
        time.sleep(0.02)
    eng.stop()
    app.processEvents()
    eng.play()
    for _ in range(15):
        app.processEvents()
        time.sleep(0.02)
    assert eng.is_playing, "play() after stop() failed in normal mode"

    eng.set_speed_mode("nc")
    app.processEvents()
    eng.stop()
    app.processEvents()
    eng.play()
    for _ in range(10):
        app.processEvents()
        time.sleep(0.02)
    assert eng.is_playing, "play() after stop() failed in NC mode"

    # Loading missing file while playing emits playbackStateChanged(False)
    states.clear()
    eng.load_track(os.path.join(tmp_dir, "missing.mp3"), [], autoplay=True)
    app.processEvents()
    assert not eng.is_playing and False in states, f"Missing file left stale playing state: {states}"

    # Immediate seek right after load_track(autoplay=False) -> play() preserves seek target
    eng.set_speed_mode("normal")
    eng.load_track(std_mp3, [TimingPoint(0.0, 500.0, 4)], fallback_duration_ms=3000, autoplay=False)
    eng.seek(1800)
    eng.play()
    for _ in range(25):
        app.processEvents()
        time.sleep(0.02)
    assert eng.position_ms >= 1400, f"Immediate seek lost during loading: {eng.position_ms}ms"
    eng.cleanup()

    print("[PASS] Regression tests (Velopack detector, BPM/config fuzzing, low-SR NC, AudioEngine lifecycle)")


def test_gui_and_capture_screenshots(stable_root: str, lazer_dir: str, out_dir: str) -> None:
    app = QApplication.instance() or QApplication([])
    cfg = AppConfig(
        stable_path=stable_root,
        lazer_path=lazer_dir,
        enable_stable=True,
        enable_lazer=True,
        show_romanized_sub=False,
        language="zh_TW",
        bg_blur_strength=0,
        bg_dim_percent=28,
    )
    scan_res = scan_library(cfg)
    assert scan_res.stable_count == 2 and scan_res.lazer_count == 1
    assert len(scan_res.songs) == 3

    win = OsuMusicPlayerWindow(cfg=cfg, auto_scan=False)
    win.show()
    win.load_scan_result(scan_res)

    ghost = next(s for s in scan_res.songs if "ゴースト" in s.display_title)
    qilixiang = next(s for s in scan_res.songs if "七里香" in s.display_title)

    # Verify difficulty dropdown has been completely removed
    assert not hasattr(win, "combo_diff"), "Difficulty selector combo_diff should be deleted!"

    win.play_song(ghost, autoplay=True)

    # Verify multi-BG discovery (3 diffs with 2 unique BGs + 1 byte-identical dup -> 2 unique BGs)
    assert len(ghost.background_paths) == 2, f"Expected 2 unique BGs, got {ghost.background_paths}"
    assert win.btn_switch_bg.isVisible(), "Switch BG button should be visible for 2+ BG beatmap!"
    assert win.btn_switch_bg.text() == "切換背景 1/2", win.btn_switch_bg.text()
    first_bg = win._bg_root._current_path
    assert first_bg.endswith("ghost_bg.jpg"), first_bg

    os.makedirs(out_dir, exist_ok=True)
    shot_zh_full = os.path.join(out_dir, "v2_zh_fullbleed.png")
    shot_en_bg2 = os.path.join(out_dir, "v2_en_bg2.png")
    shot_ja_nc = os.path.join(out_dir, "v2_ja_nightcore.png")
    shot_en_mini = os.path.join(out_dir, "v2_en_mini.png")
    shot_en_settings = os.path.join(out_dir, "v2_en_settings.png")
    shot_about_main = os.path.join(out_dir, "v2_about_main.png")
    shot_about_credits = os.path.join(out_dir, "v2_about_credits.png")
    shot_about_license = os.path.join(out_dir, "v2_about_license.png")
    shot_update_dlg = os.path.join(out_dir, "v2_update_dialog.png")
    shot_header_update = os.path.join(out_dir, "v2_header_update_pill.png")

    def step1() -> None:
        # Seek to 1600ms (220 BPM segment) and capture full-bleed zh_TW view with Switch BG 1/2
        win._audio.seek(1600)
        QTimer.singleShot(350, step2)

    def step2() -> None:
        snap = win._audio.tracker.sample(1600.0, win._audio.playback_rate)
        assert abs(snap.effective_bpm - 220.0) < 0.5, f"Expected ~220 BPM, got {snap.effective_bpm}"
        win.grab().save(shot_zh_full)

        # Click Switch BG -> switches to 2nd BG, verify English label & wrap-around!
        win.btn_switch_bg.click()
        assert win.btn_switch_bg.text() == "切換背景 2/2", win.btn_switch_bg.text()
        assert win._bg_root._current_path.endswith("ghost_alt_bg.jpg"), win._bg_root._current_path
        win.set_language("en")
        assert win.btn_switch_bg.text() == "Switch BG 2/2", win.btn_switch_bg.text()
        QTimer.singleShot(400, step2b)

    def step2b() -> None:
        win.grab().save(shot_en_bg2)
        # Verify wrap-around forward and backward
        win.btn_switch_bg.click()
        assert win.btn_switch_bg.text() == "Switch BG 1/2"
        assert win._bg_root._current_path.endswith("ghost_bg.jpg")
        win._switch_background(-1)
        assert win.btn_switch_bg.text() == "Switch BG 2/2"
        assert win._bg_root._current_path.endswith("ghost_alt_bg.jpg")

        # Verify single-BG song hides the Switch BG button completely
        win.play_song(qilixiang, autoplay=False)
        assert len(qilixiang.background_paths) == 1, qilixiang.background_paths
        assert not win.btn_switch_bg.isVisible(), "Switch BG button should be hidden for single-BG song!"
        assert not win.btn_mini_bg.isVisible(), "Mini Switch BG button should be hidden for single-BG song!"

        # Switch to Japanese UI + osu!lazer track + TRUE Nightcore (NC 1.5x) + Hide library for unobstructed BG
        win.set_language("ja")
        assert win.lbl_brand.text() == "osu! ミュージックプレイヤー"
        yoru = next(s for s in scan_res.songs if s.source == "lazer")
        win.play_song(yoru, autoplay=True)
        win._set_speed_mode("nc")
        win._toggle_library_drawer()
        QTimer.singleShot(900, step3)

    def step3() -> None:
        # Verify real-time streaming Nightcore is active instantaneously!
        assert win._audio.is_nightcore, "Nightcore mode should be enabled"
        assert win._audio.is_streaming_nightcore, "Expected instant streaming Nightcore to be active!"
        assert abs(win._audio.playback_rate - 1.5) < 0.01
        assert win._audio._audio_output.isMuted(), "QMediaPlayer must stay hard-muted while Nightcore streams!"
        win.grab().save(shot_ja_nc)

        # Rapid speed-switching stress test: verify ZERO dual-backend overlap across 16 fast switches!
        for mode in ("dt", "nc", "ht", "nc", "1.25x", "normal", "nc", "dt", "nc", "ht", "1.25x", "nc", "normal", "dt", "nc"):
            win._set_speed_mode(mode)
            app.processEvents()
            if win._audio.is_streaming_nightcore:
                assert win._audio._audio_output.isMuted(), f"Overlap hazard on {mode}: QAudioOutput not muted!"
                assert win._audio._player.source().isEmpty(), f"Overlap hazard on {mode}: QMediaPlayer source not cleared!"
            else:
                assert not win._audio._nc_stream.is_playing, f"Overlap hazard on {mode}: NC stream still playing!"
                assert win._audio._nc_stream._sink is None, f"Overlap hazard on {mode}: NC sink not closed!"

        # Switch to English UI + multi-BG track in mini mode to verify mini Switch BG icon
        win.set_language("en")
        assert win.lbl_brand.text() == "osu! Music Player"
        win.play_song(ghost, autoplay=True)
        win.set_mini_mode(True)
        assert win._mini_mode and win._mode_stack.currentIndex() == 1
        assert win.btn_mini_bg.isVisible(), "Mini Switch BG icon should appear on multi-BG beatmap!"
        QTimer.singleShot(400, step4)

    def step4() -> None:
        win.grab().save(shot_en_mini)
        # Expand back and test automatic shrink via resize
        win.set_mini_mode(False)
        assert not win._mini_mode and win._mode_stack.currentIndex() == 0
        win.resize(500, 220)
        QTimer.singleShot(150, step5)

    def step5() -> None:
        assert win._mini_mode, "Shrinking window below threshold should auto-switch to minimalist player!"
        win.set_mini_mode(False)
        # Also verify wide-short (1100x280) expand never traps window below min height
        win.resize(1100, 280)
        app.processEvents()
        assert win._mini_mode
        win.set_mini_mode(False)
        app.processEvents()
        assert not win._mini_mode and win.height() >= 350, f"Wide-short trap: {win.width()}x{win.height()}"
        # Verify seekbar playback_rate syncs in DT 1.5x mode
        win._set_speed_mode("dt")
        assert abs(win.seek_bar._playback_rate - 1.5) < 0.01
        dlg = SettingsDialog(cfg, win)
        dlg.show()
        QTimer.singleShot(250, lambda: step6(dlg))

    def step6(dlg: SettingsDialog) -> None:
        assert "Appearance" in dlg.windowTitle()
        assert dlg.chk_auto_update.isChecked()
        dlg.grab().save(shot_en_settings)
        dlg.close()

        # Verify Update badge in header + UpdateDialog (in Traditional Chinese)
        win.set_language("zh_TW")
        mock_update = UpdateCheckResult(
            status="update_available",
            current_version="1.2.0",
            latest_version="1.3.0",
            tag_name="v1.3.0",
            release_name="osu! Music Player v1.3.0",
            release_notes=(
                "### 新功能\n"
                "- **自動檢查 GitHub 更新**：啟動時靜默檢查，有新版本於頂部顯示提示\n"
                "- **手動檢查按鈕**：「關於」視窗可隨時點擊檢查更新\n"
                "- **智慧曲庫快取**：15,000+ 首曲庫冷啟後只需 `~0.5s` 秒開"
            ),
            release_url="https://github.com/Fable225/osu-music-player/releases/tag/v1.3.0",
            published_at="2026-12-10",
        )
        win._apply_update_found(mock_update, prompt_user=False)
        assert win.btn_update_badge.isVisible(), "Header update pill should become visible!"
        assert win.btn_update_badge.text() == "↑ v1.3.0", win.btn_update_badge.text()
        app.processEvents()
        win.grab().save(shot_header_update)

        up_dlg = UpdateDialog(mock_update, "zh_TW", win, open_browser=False)
        up_dlg.show()
        QTimer.singleShot(200, lambda: step6b(up_dlg, mock_update))

    def step6b(up_dlg: UpdateDialog, mock_update: UpdateCheckResult) -> None:
        up_dlg.grab().save(shot_update_dlg)
        # Test Skip This Version flow
        up_dlg.btn_skip.click()
        assert up_dlg.action == "skip"
        win._on_update_skipped(mock_update.latest_version)
        assert not win.btn_update_badge.isVisible(), "Skipped version should hide update pill!"
        # Skipped version should remain silent on subsequent auto-check
        win._on_auto_update_finished(mock_update)
        assert not win.btn_update_badge.isVisible()

        # Verify About dialog (About / Credits / License tabs + Fable225 + Alignment Lab logo + manual update check)
        about = AboutDialog(
            "en",
            win,
            check_fn=lambda: UpdateCheckResult(status="up_to_date", current_version="1.2.0", latest_version="1.2.0"),
            open_update_dialog=False,
        )
        assert about.tabs.count() == 3
        assert "Fable225" in about.lbl_author_link.text()
        assert 'href="https://github.com/Fable225"' in about.lbl_author_link.text()
        assert ">https://github.com/Fable225<" not in about.lbl_author_link.text()
        assert "Alignment Lab" in about.lbl_org_text.text()
        assert about.lbl_org_logo.pixmap() is not None and not about.lbl_org_logo.pixmap().isNull()
        about.show()
        about.btn_check_update.click()
        QTimer.singleShot(300, lambda: step7(about))

    def step7(about: AboutDialog) -> None:
        assert "up to date" in about.lbl_update_status.text().lower(), about.lbl_update_status.text()
        about.grab().save(shot_about_main)
        about.tabs.setCurrentIndex(1)
        app.processEvents()
        about.grab().save(shot_about_credits)
        about.tabs.setCurrentIndex(2)
        app.processEvents()
        about.grab().save(shot_about_license)
        about.close()
        win._audio.cleanup()
        win.close()
        app.quit()

    QTimer.singleShot(500, step1)
    app.exec()

    for p in (
        shot_zh_full,
        shot_en_bg2,
        shot_ja_nc,
        shot_en_mini,
        shot_en_settings,
        shot_about_main,
        shot_about_credits,
        shot_about_license,
        shot_update_dlg,
        shot_header_update,
    ):
        assert os.path.isfile(p) and os.path.getsize(p) > 3000, f"Screenshot missing: {p}"
    print("[PASS] Full-bleed UI, zh/en/ja i18n, real Nightcore WAV, & minimalist mini-player tests!")


if __name__ == "__main__":
    tmp = tempfile.mkdtemp(prefix="osu_player_test_")
    os.environ["OSU_PLAYER_CONFIG_DIR"] = os.path.join(tmp, "cfg")
    try:
        test_osu_parser_and_bpm_tracker(tmp)
        s_root = test_stable_db_both_versions_and_collections(tmp)
        l_dir = test_lazer_end_to_end(tmp)
        test_library_cache_and_incremental_refresh(s_root, l_dir)
        test_updater_logic_and_http_mock()
        test_regression_fixes(tmp)
        shot_dir = os.path.join(PROJECT_ROOT, "tests", "screenshots")
        test_gui_and_capture_screenshots(s_root, l_dir, shot_dir)
        print("ALL TESTS PASSED!")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
