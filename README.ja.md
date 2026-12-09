<div align="center">

<img src="assets/app_icon.png" alt="osu! ミュージックプレイヤー ロゴ" width="112" />

# osu! ミュージックプレイヤー (osu! Music Player)

**ローカルの `osu!stable`・`osu!lazer` ライブラリに直接接続する、ブルー＆ブラック基調のミニマルな Windows デスクトップ音楽プレイヤー。**

[![Release](https://img.shields.io/badge/Release-v1.2.0-2f8cff?style=flat-square)](https://github.com/Fable225/osu-music-player/releases/latest)
[![Platform](https://img.shields.io/badge/Platform-Windows%20x64-0d111a?style=flat-square)](https://github.com/Fable225/osu-music-player/releases/latest)
[![osu! Support](https://img.shields.io/badge/osu!-stable%20%26%20lazer-2f8cff?style=flat-square)](#-主な機能)
[![License](https://img.shields.io/badge/License-MIT-0d111a?style=flat-square)](LICENSE)

[English](README.md) · [繁體中文](README.zh-TW.md) · **日本語**

<br />

<img src="docs/images/player_main.jpg" alt="osu! ミュージックプレイヤー メイン画面" width="880" />

</div>

---

## 🎬 実機デモ動画

*1080p 60fps 英語版ライブデモ動画（使用楽曲：**ドレッドノート — paraoka feat. haru\*nya**、`DT 1.5x`・本物のピッチ上昇 `NC 1.5x` Nightcore 実再生を含む）。*

https://github.com/user-attachments/assets/4338b357-c31d-4fc5-8bfe-3a0dec2df5d4

---

## ✨ 主な機能

- **`osu!stable` と `osu!lazer` の統合ライブラリ読み込み**
  - **`osu!stable`**：インストール先および `osu!.<user>.cfg` のカスタム `BeatmapDirectory` を自動検出し、`osu!.db`（`20250107+` の新 float32 スターレート形式に対応）と `collection.db` を高速読み込み。`Songs` フォルダ直接指定にも対応。
  - **`osu!lazer`**：`%AppData%\osu` や `storage.ini` を自動検出し、読み取り専用スナップショットで `client.realm`・`files/` 内のハッシュ化ファイル・コレクションを安全に読み込み（`osu!lazer` 起動中でもロックせず利用可能）。
  - **高速ライブラリキャッシュ＆差分更新（`v1.1.0`）**：スキャン結果をローカルキャッシュし、`osu!.db`・`collection.db`・`client.realm` の変更を個別に監視。次回起動時は（高速フォルダ版・単一ファイル版ともに）15,000 曲以上を **約 0.5 秒**で即時読み込み、変更があった側だけを再生を止めずにバックグラウンド更新します。
- **原曲名・アーティストの原文表示**
  - UI 言語にかかわらず、曲名とアーティストは常に原文（`TitleUnicode` / `ArtistUnicode`）で表示。設定からローマ字サブタイトルの追加表示も切り替えられます。
- **全画面背景アートワーク＆複数背景の切替**
  - ウィンドウ全面に鮮明な譜面背景を表示するフレームレスのブルー＆ブラック UI（ぼかし強度・暗さの調整や、曲リストのワンクリック非表示に対応）。
  - ビートマップセット内の全難易度からユニークな背景画像を自動検出（重複画像を自動除外）。2 枚以上の背景がある譜面では **`背景切替`** ボタンが自動表示されます（左クリックで次へ・右クリックで前へ・`B` キーでも切替可能）。
- **リアルタイム動的 BPM HUD**
  - 再生位置に同期した現在の BPM、ビートリング（`1–2–3–4`）、拍子ドット、変拍子／ソフラン譜面のシークバー BPM 変化マーカーをリアルタイム表示。再生速度や Nightcore にも自動連動します。
- **再生速度切替＆リアルタイム Nightcore（`NC 1.5x`）**
  - **`HT 0.75x`**、**`1.0x`**、**`1.25x`**、**`DT 1.5x`**（ピッチ維持）、**`NC 1.5x`**（1.5倍速＋ピッチ上昇の本格 Nightcore）に対応。
  - FFmpeg リアルタイムストリーミングエンジン（`nc_streamer.py`）により**一時ファイル不要・数十ミリ秒で即座に再生＆シーク**。厳密な単一バックエンド排他制御により、素早く速度を切り替えても音声が重複しません。
- **極簡フローティング・ミニプレイヤー**
  - 右上のミニアイコン、`Ctrl+M`、またはウィンドウを小さくリサイズするだけでコンパクトなミニプレイヤーへ自動変形。**常に最前面に表示（Pin）**・リアルタイム BPM ピル・再生操作を備えています。
- **3 言語 UI 即時切替**
  - **日本語 / English / 繁體中文** を再起動なしで瞬時に切り替え可能。
- **GitHub 自動アップデート確認（`v1.2.0`）**
  - 起動時にバックグラウンドで GitHub Releases の最新版を自動チェック（設定から ON/OFF 可能）。新バージョンがある場合はヘッダーの `↑ vX.Y.Z` バッジと Markdown 更新履歴付きダイアログでお知らせし、「GitHub で更新」「このバージョンをスキップ」「あとで」を選択できます。「情報（About）」画面からの手動確認にも対応。

---

## 📸 スクリーンショット

| リアルタイム Nightcore（`NC 1.5x`） | 複数背景切替＆変動 BPM マーカー |
| :---: | :---: |
| <img src="docs/images/player_nightcore.jpg" alt="Nightcore モード" width="440" /> | <img src="docs/images/player_multibg.jpg" alt="複数背景切替" width="440" /> |

<div align="center">
  <br />
  <strong>他のアプリの上に最前面固定（Pin）できるミニプレイヤー</strong><br /><br />
  <img src="docs/images/player_mini_pinned.jpg" alt="最前面固定ミニプレイヤー" width="760" />
</div>

---

## ⬇️ ダウンロード

[**GitHub Releases**](https://github.com/Fable225/osu-music-player/releases/latest) から Windows x64 版をダウンロードできます（**Python のインストールは不要**）：

| エディション | ファイル名 | 特徴 |
| --- | --- | --- |
| **高速フォルダ版（推奨）** | `OsuMusicPlayer-v1.2.0-win64-FastPortable.zip` | **即座に起動（1 秒未満＋キャッシュ高速読込）**。任意のフォルダに展開して `OsuMusicPlayer.exe` を実行してください。 |
| **単一ファイル版** | `OsuMusicPlayer-v1.2.0-win64-SingleFile.exe` | 持ち運びやすい単一 `.exe`（展開後のライブラリ読込は同じく約 0.5 秒キャッシュ対応）。 |

> **補足**：どちらのバージョンにも Qt・FFmpeg・`osu!lazer` Realm リーダーが同梱されています。

---

## ⌨️ ショートカットキー

| キー | 機能 |
| --- | --- |
| `Space` | 再生 / 一時停止 |
| `←` / `→` | 5 秒戻る / 5 秒進む |
| `Ctrl+←` / `Ctrl+→` | 前の曲 / 次の曲 |
| `Ctrl+F` | 検索バーにフォーカス |
| `Ctrl+M` | ミニプレイヤー / 通常表示の切替 |
| `F11` | 左側ライブラリリストの表示 / 非表示 |
| `B` | 譜面背景を切替（背景が 2 枚以上ある場合） |

---

## 🛠️ ソースからビルドする

**必要環境**：Windows 10/11 x64、Python 3.11+（Python 3.14 で動作確認済み）、.NET Framework 4.8（Windows 標準の `csc.exe`）。

```powershell
# 1. Python 依存パッケージをインストール
pip install -r requirements.txt

# 2. Realm .NET ライブラリを取得し osu!lazer リーダーをコンパイル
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

# 3. ソースから直接起動
python src\main.py

# 4. （任意）Windows 実行ファイルをビルド
python -m PyInstaller --clean --noconfirm OsuMusicPlayer_onedir.spec
python -m PyInstaller --clean --noconfirm OsuMusicPlayer.spec
```

---

## 👤 作者・ライセンス

制作：[**Fable225**](https://github.com/Fable225) **@ Alignment Lab**

[MIT License](LICENSE) の下で公開されています。  
*osu! は ppy Pty Ltd の商標です。本プロジェクトは非公式の独立したローカル音楽プレイヤーであり、ppy Pty Ltd とは関係ありません。*
