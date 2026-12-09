<div align="center">

<img src="assets/app_icon.png" alt="osu! 音樂播放器 Logo" width="112" />

# osu! 音樂播放器 (osu! Music Player)

**直接連接本機 `osu!stable` 與 `osu!lazer` 曲庫的極簡藍黑風格 Windows 桌面音樂播放器。**

[![Release](https://img.shields.io/badge/Release-v1.2.0-2f8cff?style=flat-square)](https://github.com/Fable225/osu-music-player/releases/latest)
[![Platform](https://img.shields.io/badge/Platform-Windows%20x64-0d111a?style=flat-square)](https://github.com/Fable225/osu-music-player/releases/latest)
[![osu! Support](https://img.shields.io/badge/osu!-stable%20%26%20lazer-2f8cff?style=flat-square)](#-主要功能)
[![License](https://img.shields.io/badge/License-MIT-0d111a?style=flat-square)](LICENSE)

[English](README.md) · **繁體中文** · [日本語](README.ja.md)

<br />

<img src="docs/images/player_main.jpg" alt="osu! 音樂播放器主介面" width="880" />

</div>

---

## 🎬 實機操作示範影片

*1080p 60fps 英文實機示範，配樂使用 **ドレッドノート — paraoka feat. haru\*nya**（含即時 `DT 1.5x` 與真實升調 `NC 1.5x` Nightcore 音軌切換）。*

https://github.com/user-attachments/assets/4338b357-c31d-4fc5-8bfe-3a0dec2df5d4

---

## ✨ 主要功能

- **同時連接本機 `osu!stable` 與 `osu!lazer` 曲庫**
  - **`osu!stable`**：自動偵測安裝路徑與 `osu!.<user>.cfg` 內的自訂 `BeatmapDirectory`，高速解析 `osu!.db`（完整支援 `20250107+` 新版 float32 星數格式）與 `collection.db` 收藏歌單，亦支援直接掃描 `Songs` 資料夾。
  - **`osu!lazer`**：自動偵測 `%AppData%\osu` 與 `storage.ini`，透過唯讀暫存快照安全讀取 `client.realm`、`files/` 無副檔名雜湊音檔／圖片與收藏歌單，即使 `osu!lazer` 正在執行中也不會鎖檔。
  - **智慧曲庫快取與分源增量更新（`v1.1.0`）**：首次掃描後自動建立本機快取並追蹤 `osu!.db`、`collection.db`、`client.realm` 的檔案異動；之後開啟（**極速資料夾版與單檔版皆支援**）可在 **約 0.5 秒內**秒載入 15,000+ 首歌曲，僅當資料庫變動時才在背景增量更新變動端，絕不中斷播放。
- **歌曲資料始終維持原文顯示**
  - 優先呈現原曲名與原歌手名（`TitleUnicode` 與 `ArtistUnicode`），並可在設定中選擇是否額外顯示羅馬拼音副標。
- **全視窗歌曲背景與多背景切換**
  - 無邊框極簡藍黑介面，以清晰原圖背景覆蓋整個視窗（設定內可自由調整柔化強度與暗化對比度，並可一鍵隱藏左側曲庫純粹欣賞背景）。
  - 自動掃描整個譜面集（beatmapset）所有難度宣告的背景圖片並自動去重；當譜面擁有 2 張以上不同背景時，會自動顯示 **「切換背景」** 按鈕（左鍵下一張、右鍵上一張，或按 `B` 鍵快速切換）。
- **即時動態 BPM 顯示與節拍連動**
  - 即時顯示當前播放段落的準確 BPM、節拍脈動環（`1–2–3–4`）、小節圓點與進度條變速標記，並隨倍速與 Nightcore 模式即時同步換算。
- **多段倍速與即時串流 Nightcore（`NC 1.5x`）**
  - 支援 **`HT 0.75x`**、**`1.0x`**、**`1.25x`**、**`DT 1.5x`**（保調加速）與 **`NC 1.5x`**（真實 1.5 倍速＋同步升調）。
  - 採用 FFmpeg 即時串流重採樣引擎（`nc_streamer.py`），**無須產生大型暫存檔、毫秒級載入與拖曳進度**，並具嚴格單一後端互斥保護，快速切換倍速絕不重疊播放。
- **極簡懸浮迷你播放器（Mini Mode）**
  - 點擊右上角極簡模式圖示、按下 `Ctrl+M`，或直接把視窗拖曳縮小時，會自動切換成極簡懸浮播放器，支援 **視窗置頂（Pin）**、即時 BPM 膠囊與曲目切換控制。
- **三語介面即時切換**
  - 頂部工具列內建 **繁體中文 / English / 日本語** 一鍵切換，無需重新啟動。
- **內建 GitHub 版本更新檢測（`v1.2.0`）**
  - 啟動時自動於背景靜默檢查 GitHub 最新 Release（可於設定內開關），有新版本時於頂部顯示 `↑ vX.Y.Z` 提示並彈出含 Markdown 更新日誌的極簡視窗，支援「前往 GitHub 更新」、「跳過此版本」與「稍後再說」，亦可隨時於「關於」頁面手動檢查。

---

## 📸 介面預覽

| 即時串流 Nightcore（`NC 1.5x`） | 多背景自動偵測與變速 BPM 標記 |
| :---: | :---: |
| <img src="docs/images/player_nightcore.jpg" alt="Nightcore 模式" width="440" /> | <img src="docs/images/player_multibg.jpg" alt="多背景切換" width="440" /> |

<div align="center">
  <br />
  <strong>極簡懸浮迷你播放器（Pin 置頂於其他桌面視窗上方）</strong><br /><br />
  <img src="docs/images/player_mini_pinned.jpg" alt="極簡迷你播放器置頂效果" width="760" />
</div>

---

## ⬇️ 下載安裝

前往 [**GitHub Releases**](https://github.com/Fable225/osu-music-player/releases/latest) 下載 Windows x64 版本（**免安裝 Python，下載即用**）：

| 版本 | 檔案名稱 | 特色說明 |
| --- | --- | --- |
| **極速資料夾版（推薦）** | `OsuMusicPlayer-v1.2.0-win64-FastPortable.zip` | **全程秒開（< 1 秒＋快取秒載曲庫）**。解壓縮後雙擊資料夾內的 `OsuMusicPlayer.exe` 即可使用。 |
| **單檔版** | `OsuMusicPlayer-v1.2.0-win64-SingleFile.exe` | 單一獨立 `.exe` 方便攜帶（內建啟動畫面；開啟視窗後同樣享有 0.5 秒快取載入曲庫）。 |

> **說明**：兩個版本皆已內嵌完整的 Qt、FFmpeg 與 `osu!lazer` Realm 讀取元件，無需額外安裝環境。

---

## ⌨️ 快捷鍵一覽

| 快捷鍵 | 功能 |
| --- | --- |
| `Space` | 播放 / 暫停 |
| `←` / `→` | 快退 / 快轉 5 秒 |
| `Ctrl+←` / `Ctrl+→` | 上一首 / 下一首 |
| `Ctrl+F` | 聚焦搜尋列 |
| `Ctrl+M` | 切換極簡迷你播放器 / 展開完整模式 |
| `F11` | 隱藏 / 顯示左側曲庫 |
| `B` | 切換譜面背景圖片（限 2 張以上背景） |

---

## 🛠️ 從原始碼建置

**環境需求**：Windows 10/11 x64、Python 3.11+（已於 Python 3.14 驗證）、.NET Framework 4.8（Windows 內建 `csc.exe`）。

```powershell
# 1. 安裝 Python 相依套件
pip install -r requirements.txt

# 2. 下載 Realm .NET 相依套件並編譯 osu!lazer 資料庫讀取器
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

# 3. 直接執行原始碼
python src\main.py

# 4. （選用）重新打包成 Windows 獨立執行檔
python -m PyInstaller --clean --noconfirm OsuMusicPlayer_onedir.spec
python -m PyInstaller --clean --noconfirm OsuMusicPlayer.spec
```

---

## 👤 作者與授權

作者：[**Fable225**](https://github.com/Fable225) **@ Alignment Lab**

本專案採用 [MIT 授權條款](LICENSE) 釋出。  
*osu! 為 ppy Pty Ltd 之商標；本專案為獨立開發之本機音樂播放器，與 ppy Pty Ltd 無隸屬關係。*
