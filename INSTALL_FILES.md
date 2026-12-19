# Chaptr が配置・書き込むファイル

**対象**: Chaptr 2.5.0 / **更新日**: 2026-11-12

Chaptr を導入したとき、どこに何が置かれ、実行中にどこへ書き込まれるかの一覧です。
アンインストールや設定の持ち運び、環境を汚さずに試したい場合の参照用。

> このファイルは 2026-10 の改名（`rehearsal-workflow` → `chaptr`）より前の内容で長く
> 取り残されていました。当時あった `bin/rehearsal-download` などは本リポジトリに存在せず、
> `scripts/install.sh` も同時に退役しています。導入手順は [README](README.md#installation) が正。

---

## 1. 導入方法ごとの配置先

### A. pip（`pip install chaptr`）

| 配置先 | 内容 |
|---|---|
| `<site-packages>/chaptr/` | Python パッケージ本体 |
| `<site-packages>/chaptr-2.5.0.dist-info/` | メタデータ |
| `<bin>/chaptr` | コンソールスクリプト（`chaptr.ui.app:main`） |

依存（PySide6 / PyYAML / numpy / opencv-python / static-ffmpeg）も同じ環境に入ります。
`static-ffmpeg` は**初回の必要時に ffmpeg / ffprobe を自分のパッケージ配下へダウンロード**するため、
site-packages の容量は後から増えます。

`pip uninstall chaptr` で A は消えます。**設定（3 節）は残る**ので、消したいときは手で削除します。

### B. ソースから（`pip install -e .`）

リポジトリをそのまま参照します。配置されるのは `<bin>/chaptr` とリンク情報のみ。

### C. スタンドアロンバイナリ（Releases）

| プラットフォーム | 形式 | 展開後 |
|---|---|---|
| macOS (Apple Silicon / Intel) | `.dmg` | `Chaptr.app` を `/Applications` などへ |
| Windows | 単一 `.exe` | 置いた場所で完結（インストール不要） |

Python も ffmpeg も**内包**するので、システムへの追加インストールはありません。
消すときは `.app` / `.exe` を捨てるだけです（設定は残る）。

---

## 2. リポジトリ内の構成（開発時）

```
chaptr/
├── run_chaptr.py            # 開発用エントリポイント
├── chaptr.spec              # PyInstaller 設定（__version__ を読む）
├── pyproject.toml           # 版の定義はここではなく chaptr/__init__.py
│
├── chaptr/
│   ├── __init__.py          # __version__ ← 版の唯一の定義
│   ├── pipeline/            # Qt 非依存のロジック（geometry, segment_detector 等）
│   ├── utils/
│   └── ui/                  # PySide6 の層
│       ├── app.py           # メインウィンドウ・メニュー
│       ├── main_workspace.py
│       ├── audio_cache.py   # 全長 PCM のメモリ常駐層
│       ├── controllers/ dialogs/ managers/ widgets/ workers/
│       ├── theme/
│       │   └── builtin/     # 同梱カラースキーム（6 本）
│       ├── fonts/           # NotoSansJP-Bold.otf（焼き込みとプレビューを一致させるため同梱）
│       └── icons/           # play.png / pause.png
│
├── assets/                  # icon.svg / icon.icns / icon.ico
├── docs/images/ docs/pad/   # README 用スクリーンショットと PAD 図
├── tests/                   # pytest（直下からでなく `pytest tests/` で回す）
└── worklog/                 # 作業ログ（配布物には含まれない）
```

`chaptr.spec` の `datas` は `('chaptr', 'chaptr')` でパッケージを丸ごと同梱するため、
`fonts/` `icons/` `theme/builtin/` はバイナリにも入ります。

---

## 3. 実行中にユーザー領域へ書き込むもの

Chaptr が書き込むのは次の 2 箇所だけです。シェルの設定（`~/.zshrc` など）や
`~/.claude` には**一切触りません**。

### A. テーマ・配色（JSON）

| パス | 内容 |
|---|---|
| `~/.config/vce/settings.json` | 選択中のカラースキーム、スペクトログラムのカラーマップ・彩度・明度 |
| `~/.config/vce/schemes/*.yaml` | 利用者が置いた独自カラースキーム（同梱分を上書きできる） |

ディレクトリ名が `vce` なのは改名前からの互換です（設定を引き継ぐため変えていません）。

### B. ウィンドウ・操作状態（QSettings）

`QSettings("mashi727", "Chaptr")`。実体の場所は OS 依存です。

| OS | 実体 |
|---|---|
| macOS | `~/Library/Preferences/com.mashi727.Chaptr.plist` |
| Windows | `HKEY_CURRENT_USER\Software\mashi727\Chaptr` |
| Linux | `~/.config/mashi727/Chaptr.conf` |

| キー | 内容 |
|---|---|
| `waveform/region_span_ms` | 下段の拡大区間の幅（次回起動時に復元） |
| `segment/sensitivity` | 区間自動判別の感度プリセット |
| `export/split_chapters` | 書き出し設定の記憶 |

> GUI の確認スクリプトやテストを書くときは、**起動前に QSettings の保存先を差し替える**こと。
> 差し替えないと「前回のフォルダ」などの実設定を一時フォルダの値で上書きします。

---

## 4. 作業ディレクトリに作られるもの

Chaptr が素材のあるフォルダへ書くのは、利用者が明示的に保存したときだけです。

| ファイル | いつ | 内容 |
|---|---|---|
| `<ソース名>.txt` | File → Save Chapters | 章立てテキスト（`# source:` 付き） |
| `<名前>.vce.json` | File → Save Project... | 章立て＋**画の補正**＋ソース構成＋出力先 |

画の補正・複数ソース構成・出力先は `.txt` に入りません。`.vce.json` に保存しないと
アプリを閉じた時点で消えます。

書き出し（`vce-encode` / `vce-split`）は
[media-scribe-workflow](https://github.com/mashi727/media-scribe-workflow) 側の CLI が行い、
どちらの形式も読めます。

---

## 5. 完全に消す

```bash
# A. pip で入れた場合
pip uninstall chaptr

# B. 設定（残るので手で消す）
rm -rf ~/.config/vce

# macOS の QSettings
defaults delete com.mashi727.Chaptr 2>/dev/null || true
rm -f ~/Library/Preferences/com.mashi727.Chaptr.plist

# Windows の QSettings（PowerShell）
# Remove-Item -Recurse "HKCU:\Software\mashi727\Chaptr"

# Linux の QSettings
rm -f ~/.config/mashi727/Chaptr.conf
```

作業ディレクトリの `.txt` / `.vce.json` は利用者の成果物なので、ここでは消しません。
