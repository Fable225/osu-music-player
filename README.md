<div align="center">

<img src="assets/app_icon.png" alt="osu! Music Player Logo" width="112" />

# osu! Music Player

**A minimalist Windows desktop music player connecting directly to your local `osu!stable` and `osu!lazer` libraries.**

[![Release](https://img.shields.io/badge/Release-v1.2.0-2f8cff?style=flat-square)](https://github.com/Fable225/osu-music-player/releases/latest)
[![Platform](https://img.shields.io/badge/Platform-Windows%20x64-0d111a?style=flat-square)](https://github.com/Fable225/osu-music-player/releases/latest)
[![osu! Support](https://img.shields.io/badge/osu!-stable%20%26%20lazer-2f8cff?style=flat-square)](#-features)
[![License](https://img.shields.io/badge/License-MIT-0d111a?style=flat-square)](LICENSE)

**English** · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md)

<br />

<img src="docs/images/player_main.jpg" alt="osu! Music Player Main Interface" width="880" />

</div>

---

## 🎬 Showcase Video

*1080p 60fps live operation demo featuring **ドレッドノート — paraoka feat. haru\*nya** (with live `DT 1.5x` & true raised-pitch `NC 1.5x` Nightcore audio).*

https://github.com/user-attachments/assets/4338b357-c31d-4fc5-8bfe-3a0dec2df5d4

---

## ✨ Features

- **Unified `osu!stable` & `osu!lazer` Library Support**
  - **`osu!stable`**: Automatically detects your local installation (or custom `BeatmapDirectory` in `osu!.<user>.cfg`), reads `osu!.db` (including the `20250107+` float32 star-rating format) and `collection.db`, or scans a `Songs` folder directly.
  - **`osu!lazer`**: Automatically detects `%AppData%\osu` and `storage.ini`, safely reading `client.realm`, hashed extensionless files in `files/`, and collections via a read-only snapshot — works even while `osu!lazer` is running without locking files.
  - **Instant Smart Library Cache (`v1.1.0`)**: Caches your library locally with per-source change detection (`osu!.db` / `collection.db` / `client.realm`). Subsequent launches load 15,000+ songs in **~0.5 seconds** (in both Fast Folder and Single-File editions), and only rescan whichever source changed in the background without interrupting playback.
- **Original Unicode Metadata**
  - Always displays authentic original-language song titles and artists (`TitleUnicode` & `ArtistUnicode`), with an optional romanized subtitle toggle in Settings.
- **Full-Bleed Artwork & Multi-Background Switcher**
  - Frameless minimalist Blue & Black UI overlaid cleanly on crisp full-window beatmap artwork (adjustable blur & dimming in Settings, plus one-click collapsible library drawer).
  - Automatically discovers all unique backgrounds across every difficulty in a beatmapset (with duplicate image deduplication). When a beatmap has 2 or more backgrounds, a **`Switch BG`** button appears automatically (left-click next, right-click previous, or press `B`).
- **Live Dynamic BPM HUD & Beat-Synced Pulse**
  - Real-time BPM readout, beat-phase ring (`1–2–3–4`), measure dots, and seekbar BPM change tick markers for variable-BPM beatmaps — dynamically scaled for every playback speed.
- **Multi-Speed & Instant Streaming Nightcore (`NC 1.5x`)**
  - Supports **`HT 0.75x`**, **`1.0x`**, **`1.25x`**, **`DT 1.5x`** (pitch-preserved), and **`NC 1.5x`** (true 1.5× speed + raised pitch).
  - Powered by a real-time FFmpeg streaming resampler (`nc_streamer.py`) with **zero temporary files**, sub-50ms start/seek, and strict single-backend mutual exclusion (zero audio overlap on rapid speed switching).
- **Minimalist Floating Mini-Player Mode**
  - Switch via the top-right Mini icon, `Ctrl+M`, or simply resize the window smaller to auto-morph into a compact floating player with an **Always-on-Top Pin** toggle, live BPM pill, and playback controls.
- **Instant Trilingual Interface**
  - Switch between **English**, **繁體中文**, and **日本語** on the fly without restarting.
- **Built-in GitHub Update Checker (`v1.2.0`)**
  - Silently checks GitHub Releases in the background on startup (toggleable in Settings) and displays a header update badge + Markdown release-notes prompt with **Update on GitHub**, **Skip This Version**, and **Later** options. Also supports manual checks anytime from the **About** dialog.

---

## 📸 Screenshots

| Instant Streaming Nightcore (`NC 1.5x`) | Multi-Background & Variable BPM |
| :---: | :---: |
| <img src="docs/images/player_nightcore.jpg" alt="Nightcore Mode" width="440" /> | <img src="docs/images/player_multibg.jpg" alt="Multi-Background Switcher" width="440" /> |

<div align="center">
  <br />
  <strong>Always-on-Top Floating Mini-Player over Desktop Apps</strong><br /><br />
  <img src="docs/images/player_mini_pinned.jpg" alt="Minimalist Mini-Player Pinned Always on Top" width="760" />
</div>

---

## ⬇️ Download

Download the latest Windows x64 build from [**GitHub Releases**](https://github.com/Fable225/osu-music-player/releases/latest) — **no Python installation required**:

| Edition | File | Best For |
| --- | --- | --- |
| **Fast Portable Folder Edition (Recommended)** | `OsuMusicPlayer-v1.2.0-win64-FastPortable.zip` | **Instant launch** (< 1s startup + cached library). Unzip anywhere and run `OsuMusicPlayer.exe`. |
| **Single-File Edition** | `OsuMusicPlayer-v1.2.0-win64-SingleFile.exe` | One self-contained `.exe` with startup splash screen (uses the same instant library cache once unpacked). |

> **Note**: Both editions include all required Qt, FFmpeg, and osu!lazer Realm reader components out of the box.

---

## ⌨️ Keyboard Shortcuts

| Shortcut | Action |
| --- | --- |
| `Space` | Play / Pause |
| `←` / `→` | Seek backward / forward 5 seconds |
| `Ctrl+←` / `Ctrl+→` | Previous / Next track |
| `Ctrl+F` | Focus search bar |
| `Ctrl+M` | Toggle Minimalist Mini-Player / Expand |
| `F11` | Hide / Show library drawer |
| `B` | Switch beatmap background (when 2+ BGs exist) |

---

## 🛠️ Building from Source

**Requirements**: Windows 10/11 x64, Python 3.11+ (tested on Python 3.14), .NET Framework 4.8 (`csc.exe`, pre-installed on Windows).

```powershell
# 1. Install Python dependencies
pip install -r requirements.txt

# 2. Fetch Realm .NET dependencies & build osu!lazer reader helper
python lazer_reader\fetch_realm.py
C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe `
  /platform:x64 /optimize+ /target:exe `
  /out:lazer_reader\lib\lazer_realm_reader.exe `
  /r:lazer_reader\lib\Realm.dll `
  /r:lazer_reader\lib\MongoDB.Bson.dll `
  /r:lazer_reader\lib\Remotion.Linq.dll `
  /r:lazer_reader\lib\System.Buffers.dll `
  /r:lazer_reader\lib\System.Memory.dll `
  /r:lazer_reader\lib\System.Numerics.Vectors.dll `
  /r:lazer_reader\lib\System.Runtime.CompilerServices.Unsafe.dll `
  /r:netstandard.dll `
  lazer_reader\LazerRealmReader.cs

# 3. Run directly from source
python src\main.py

# 4. (Optional) Build standalone Windows executables
python -m PyInstaller --clean --noconfirm OsuMusicPlayer_onedir.spec
python -m PyInstaller --clean --noconfirm OsuMusicPlayer.spec
```

---

## 👤 Author & License

Created by [**Fable225**](https://github.com/Fable225) **@ Alignment Lab**

Licensed under the [MIT License](LICENSE).  
*osu! is a trademark of ppy Pty Ltd. This project is an independent local music player and is not affiliated with ppy Pty Ltd.*
