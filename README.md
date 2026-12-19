<div align="center">

# Chaptr

**波形を見ながら、動画にチャプターを。**

長尺のメディア（演奏会・レッスン・講義など）を、2段の波形とメルスペクトログラムを頼りに
素早く区切るデスクトップアプリ。章立てはテキスト（`<ソース名>.txt`）、画の補正や複数ソース構成を
含む場合はプロジェクト（`<名前>.vce.json`）に保存し、書き出しは
[media-scribe-workflow](https://github.com/mashi727/media-scribe-workflow) の CLI に任せます。PySide6 + ffmpeg ベース。

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Release](https://img.shields.io/github/v/release/mashi727/chaptr)](https://github.com/mashi727/chaptr/releases/latest)
![GUI](https://img.shields.io/badge/GUI-PySide6-41cd52?logo=qt&logoColor=white)
![Media](https://img.shields.io/badge/media-ffmpeg-007808?logo=ffmpeg&logoColor=white)
![Platform](https://img.shields.io/badge/platform-macOS%20%7C%20Windows-lightgrey)

<img src="docs/images/editing.png" alt="Chaptr の編集画面：演奏会の録画を、チャプター表・2段の波形・メルスペクトログラムで区切っている" width="860">

<sub>約 25 分の演奏会録画を区切っているところ。休憩と終演後の拍手は <code>--</code> で除外（赤い斜線）。<br>素材は撮影用に合成した架空の演奏会です。</sub>

</div>

## 考え方

何が課題で、それをどう解いているかを PAD（問題分析図）で示します。各段の詳細は下の各節を参照してください。

<img src="docs/pad/concept.png" alt="考え方の PAD。長い録画を章で引けるようにするため、素材を読み込み、波形とメルスペクトログラムで音の変化を描き、人が境目を詰めてチャプターを打ち、章立てを保存・コピーする" width="100%">

<sub>図の元は [`docs/pad/concept.spd`](docs/pad/concept.spd)。[padkit](https://github.com/mashi727/padkit) で検査・描画しています。</sub>

## なぜ Chaptr か

長い録画から「どこで曲が変わるか」「どこが休憩か」を目で探すのは骨が折れます。
Chaptr は**音の変化を波形とスペクトログラムで可視化**し、聴き通さなくても当たりを付けてから
追い込めるようにしました。

Chaptr が受け持つのは、**人が判断しなければならない境界を決めるところまで**です。
以前は書き出し（エンコード）も GUI に持っていましたが、判断と関係のない処理なので外し、
CLI（`vce-encode` / `vce-split`）に戻しました。GUI は小さく保ち、書き出しは何度でも同じ結果で
やり直せるようにしています。

## ✨ 特長

| | 機能 | 内容 |
|---|---|---|
| 🤖 | **区間の自動判別** | 演奏・コメント・休憩の切れ目を音から推定して候補を出す。候補へスキップ → 送り戻しで微調整 → 確定でチャプター化 |
| 🎚 | **2段波形＋メルスペクトログラム** | 上段＝全体、下段＝再生位置に追従する拡大（区間幅 5秒〜10分、43 ms/px）。曲の切れ目を"見て"探せる |
| ⏱ | **ダブルクリックで章を立てる** | 下段をダブルクリックするとその位置に章が入り、そのままタイトル入力へ。再生をそこまで運ぶ往復が要らない |
| ✂️ | **除外チャプター** | チャプター名を `--` で始めると除外区間の印になる（波形上に赤いハッチング表示）。書き出し時に `vce-encode` がカット |
| 📐 | **画の補正（傾き・台形）** | 水平が出ていない画、客席後方から撮って台形に写った舞台を出力の段で直す。四隅で指定し、縦横比を出力へ合わせるロックつき |
| 💾 | **章立ての保存** | `<ソース名>.txt`（`# source:` 付きの章立てテキスト）に保存／読み込み。media-scribe-workflow の `vce-encode` / `vce-split` がそのまま読む |
| 🗂 | **プロジェクト保存** | 画の補正・複数ソース構成・出力先は `.txt` に入らないので `<名前>.vce.json` へ（File → Save Project...） |
| 📋 | **YouTube チャプター連携** | 現在のチャプターを YouTube 形式でコピー／貼り付けで一括取り込み |
| 💬 | **SRT 字幕の表示** | 同名 SRT の自動ロード／任意 SRT の読み込み |
| 🖱 | **ドラッグ＆ドロップ** | 動画・音声ファイル／フォルダをそのまま追加 |
| 🎨 | **テーマ＆配色** | base16 系のカラースキームと、スペクトログラムのカラーマップ切替 |

## 📸 画面ツアー

### メイン画面

左に**ソース**と**チャプター表**、右に**プレビュー＋2段波形**とトランスポート。下部に処理ログ。
一画面で「見る → 区切る → 保存する」が完結します。

<div align="center">
<img src="docs/images/editing.png" alt="チャプター編集（波形）ビュー" width="860">
</div>

- **上段**は全体の波形。白い括弧が下段に拡大している範囲で、`--` で始まる除外チャプター（休憩・終演後の拍手）は赤い斜線で示されます。
- **下段**はその範囲のメルスペクトログラム。曲の終わり → 拍手 → 休憩の静けさ、と音の性格の変わり目が色で見分けられます。
  クリックで精密なシーク、**ダブルクリックでその位置に章を挿入**。ホイールで拡大幅を変えられます。

### 環境設定

<div align="center">
<img src="docs/images/preferences.png" alt="環境設定（テーマ＆スペクトログラム）" width="430">
</div>

テーマ配色のプレビューと、スペクトログラムのカラーマップ・彩度・明度。

## こんな用途に

- 演奏会・発表会の記録を、曲ごとにチャプター分け（休憩は `--` で除外の印）
- レッスン・講義の録画に目次を付け、YouTube の概要欄へ貼る
- 章立てを media-scribe-workflow へ渡し、チャプター付き動画や章ごとの分割動画を作る

## Installation

### pip

```bash
pip install chaptr
```

インストール後:

```bash
chaptr               # GUI を起動
chaptr ./work        # 作業ディレクトリを指定して起動
```

### ソースから

```bash
git clone https://github.com/mashi727/chaptr.git
cd chaptr
pip install -e .
chaptr
```

### バイナリ（スタンドアロン）

macOS / Windows のスタンドアロンバイナリは [Releases](https://github.com/mashi727/chaptr/releases/latest) で配布しています（タグ push 時に GitHub Actions が自動ビルド）。ffmpeg / ffprobe を内包し、**Windows は単一 `Chaptr.exe`**（インストール不要・ダブルクリックで起動）。

| プラットフォーム | パッケージ形式 |
|---|---|
| macOS (Apple Silicon) | `.dmg` |
| macOS (Intel) | `.dmg` |
| Windows | 単一 `.exe` |

## Usage

### 起動

```bash
chaptr                            # 現在のディレクトリで起動
chaptr ~/recordings/2026-05-17/   # 作業ディレクトリ指定
```

フォルダをアプリにドロップした場合、そのフォルダを作業ディレクトリとして起動します。

### 基本操作

1. **ソース追加**: 動画ファイル / 音声ファイルをドラッグ&ドロップ（または File → Open Folder）
2. **チャプター編集**: 下段の拡大表示をクリックで位置決め、**ダブルクリックでその位置に章を挿入**。テーブルから追加/削除/編集
3. **保存**: File → Save Chapters で `<ソース名>.txt`。画の補正や複数ソースを使ったら File → Save Project... で `<名前>.vce.json`
4. **書き出し**（Chaptr の外）: media-scribe-workflow の CLI で動画にする

   ```bash
   vce-encode video.txt     # チャプター付き単一動画（除外区間はカット）
   vce-split  video.txt     # チャプターごとの分割動画
   ```

### 区間の自動判別（Detect）

長尺のリハーサル録画で「どこが演奏で、どこが指揮者のコメントで、どこが休憩か」を音から推定します。

1. **Detect**: 音声から **演奏 / コメント / 休憩** の切れ目を検出し、波形上に破線＋三角の**候補**として表示（種別ごとに色が違います）
2. **◀候補 / 候補▶**: 候補へスキップ。再生して切れ目が合っているか確かめる
3. **送り戻しで微調整**: `-1f` 〜 `+10s` のボタンで位置を詰める
4. **確定**: **いまの再生位置**を、最寄り候補の種別名でチャプターにする（確定後は自動で次の候補へ）

検出結果をチャプター表へ一括で流し込まないのは、境界の 1 秒を決めるのが人の仕事だからです。
候補はあくまで当たりで、確定した位置が答えになります。確定済みの候補は薄く残るので、
どこまで拾ったかが波形上で分かります。

休憩は `--休憩` として確定されるため、そのまま[除外チャプター](#除外チャプター)として書き出し時にカットされます。

- 同名 SRT を読み込んでいると（単一ソース時）、発話の裏付けと「休憩します」の合図を検出に併用します
- 判別は音声キャッシュの構築完了後に押せます。1 時間 45 分の素材で約 4 秒
- 素材を入れ替えると候補は破棄されます（時刻の基準が変わるため）

### 除外チャプター

チャプター名を `--` で始めると、その区間は除外区間になります。波形上に赤いハッチングで表示され、`vce-encode` で書き出すときにカットされます。

```
00:00:00  ブラームス第1番 第1楽章
00:12:34  --休憩
00:18:00  ブラームス第1番 第2楽章
```

### 画の補正（傾き・台形）

据え置きで撮ると水平が出ない、客席後方からだと舞台が台形に写る。これを**出力の段で**直します。
Edit → **画の補正...** で開きます。

| モード | 指定の仕方 |
|---|---|
| **傾き補正** | 水平にしたいものに沿って線を引く（角度で微調整も可） |
| **台形補正** | 四隅をつまんで、長方形に写したい範囲に合わせる |

傾き補正は「回した矩形の四隅を出力の四隅へ送る」射影変換の特殊な場合なので、内部では台形補正と
同じ 1 枚のフィルタに寄せています。左右に「元の画」と「補正後」が並び、適用前に結果が見えます。

**縦横比を出力に合わせる**（台形補正時のチェックボックス）: 出力の寸法は入力と同じなので、
指定した四隅の比が出力の比と違うと被写体が伸びます。ダイアログは `比 1.857（出力 1.778）—
縦に 4.4% 伸びます` のように伸び量を表示し、チェックを入れると四隅を内側へ詰めて歪みを消します。

> **補正は `.txt` には入りません。** 適用後に File → **Save Project...**（Cmd+Opt+S / Ctrl+Alt+S）で
> `.vce.json` に保存してください。保存し忘れるとアプリを閉じた時点で消えます。

書き出しでは `vce-encode` / `vce-split` が `.vce.json` の補正値を読み、ffmpeg の `perspective`
フィルタとして適用します。章名の焼き込みは補正の**後**に乗るので、字は歪みません。

```bash
vce-encode project.vce.json --overlay-title                        # 既定は左下
vce-split  project.vce.json --overlay-title --overlay-position top-right
```

### YouTube チャプター連携

- 📋 ボタン: 現在のチャプターを YouTube 形式でクリップボードへコピー
- Cmd+V / Ctrl+V: YouTube チャプター形式のテキストをペーストしてチャプターを一括取り込み

### キーボードショートカット

| ショートカット | 動作 |
|---|---|
| Space | 再生 / 一時停止 |
| ←  → | 5 秒前 / 5 秒後 |
| ↑  ↓ | 前 / 次のチャプターへジャンプ |
| Cmd+O | フォルダを開く |
| Cmd+L / Cmd+S | 章立ての読み込み / 保存（`.txt`） |
| Cmd+Opt+S / Ctrl+Alt+S | プロジェクトの保存（`.vce.json`、画の補正を含む） |
| Cmd+V | YouTube 形式のチャプターを貼り付け |
| Cmd+Shift+L | SRT 字幕読み込み |

### マウス操作（波形・スペクトログラム）

| 操作 | 動作 |
|---|---|
| 上段をクリック | その位置へシーク（下段が追従） |
| 下段をクリック | その位置へシーク（拡大表示なので精密） |
| **下段をダブルクリック** | **その位置に新規チャプターを挿入** |
| 下段でホイール | 拡大区間の幅を変更（5 秒〜10 分） |
| なぞる | 時刻を表示（区間は動きません） |

### Tips

- **重い原盤は軽いプロキシで開く**: 高ビットレートの HEVC 1080p などはプレビューがもたつく。
  480p 程度のプロキシを作って開くと快適:

  ```bash
  ffmpeg -i in.mp4 -vf scale=-2:480 -c:v hevc_videotoolbox -b:v 1.2M -tag:v hvc1 \
    -c:a copy -movflags +faststart out_480p.mp4
  ```

- **バックグラウンド起動**（`code` のように端末から切り離す）は zsh 関数で:

  ```zsh
  chaptr() { command chaptr "$@" </dev/null &>/dev/null &! }
  ```

  波形生成の ffmpeg が端末 stdin を握って止まらないよう `-nostdin` 済み。`</dev/null` 併用が安全。

## Development

```bash
git clone https://github.com/mashi727/chaptr.git
cd chaptr
pip install -e ".[dev]"
pytest tests/                # テスト実行（直下からだと worklog の使い捨てスクリプトを拾う）
python run_chaptr.py         # 開発モードで起動
```

### ビルド（バイナリ生成）

```bash
pip install pyinstaller
pyinstaller chaptr.spec      # dist/ にバイナリ生成
```

## 関連プロジェクト

Chaptr は単機能のチャプター編集に特化していますが、より大きな「メディア → 字幕 → レポート PDF」
ワークフローの一部として設計されています。関連リポジトリ:

- [media-scribe-workflow](https://github.com/mashi727/media-scribe-workflow) — Chaptr の派生元。章立ての `.txt` を読んで書き出す `vce-encode` / `vce-split` と、LaTeX レポート生成パイプラインを含む
- [score-viewer](https://github.com/mashi727/score-viewer) — サポートツール。横に譜面を開き、曲名をコピーしてチャプター名に貼る／返し練習の開始小節を確かめる

## License

MIT — see [LICENSE](LICENSE).

## Contributing

Issue / PR 歓迎します。バグ報告時は OS / Python / PySide6 のバージョンを記載してください。
