# CLAUDE.md

このファイルは Claude Code（claude.ai/code）がこのリポジトリで作業するときの指針。

## プロジェクト概要

**Chaptr** — 長時間の動画／音声に章（チャプター）を立て、章ごとに切り出す、あるいは
チャプター付きの 1 本に書き出すデスクトップアプリ。PySide6 + ffmpeg。

人が担うのは「どこで曲が始まるか」を決めることだけで、それ以外（波形とスペクトログラムの
描画、無音や非コヒーレンスからの区間候補の提示、字幕からの表題の下書き、書き出し）は
機械側に寄せてある。この配分がこのアプリの設計の芯で、UI を足すときの判断基準にもなる。

- **入力**: 動画／音声。複数ファイルを 1 本の仮想タイムラインとして連結して扱える
- **出力**:
  - `<name>.txt` — 章の時刻と表題だけの軽いテキスト（`Ctrl+S`）
  - `<name>.vce.json` — プロジェクト。ソース・除外区間・**画の補正**を含む（`Ctrl+Alt+S`）
  - 章付き MP4 / 章ごとの MP4・MP3（書き出し本体は別リポジトリ。「関連リポジトリ」参照）

## コマンド

```bash
# 実行。GUI は python (3.12) 側。python3 には PySide6 が無い
python -m chaptr.ui

# テスト。repo 直下で素の pytest を打つと worklog/ 配下に残した過去の検証
# スクリプトを拾って収集エラーになる。必ず tests/ を指定する
pytest tests/

# バイナリ（ローカル確認用。サンドボックス内では失敗するので外す）
pyinstaller chaptr.spec
```

PySide6 を使うテストはサンドボックス内で `Fatal Python error: Aborted` になる。
`dangerouslyDisableSandbox` が必要。既存テストも同様なので、変更のせいではない。

## 構成

```
chaptr/
├── __init__.py              __version__ ← 版の唯一の定義
├── pipeline/                Qt 非依存。単体で import してテストできる
│   ├── geometry.py          傾き・台形補正の数式（射影変換）
│   ├── segment_detector.py  演奏／コメント／休憩の自動判別
│   └── srt_parser.py        字幕 → 表題の下書き
├── utils/compat.py
└── ui/
    ├── app.py               QApplication・メニュー・ショートカット・版の表示
    ├── main_workspace.py    画面本体（最大のファイル）
    ├── managers/            chapter / playback / source / subtitle
    ├── controllers/         テーブルと再生の UI 側
    ├── widgets/             waveform.py（上下 2 段）, drag_drop_table, ...
    ├── workers/             media_analysis / segment_detection（QThread）
    ├── dialogs/             geometry_dialog / source_selection
    └── theme/               base16 配色と ColorRole（直書きの色を置かない）
```

リポジトリ直下のそのほか:

- `docs/images/` — README が貼っている実スクリーンショット（Qt オフスクリーンで撮影）
- `docs/pad/concept.spd` / `concept.png` — 構想の PAD 図（`spd` スキルの書式）
- `worklog/` — テーマ別の作業ログ。`worklog/INDEX.md` から辿る。
  配下の `*_artifacts/` には過去の検証スクリプトが残っており、素の `pytest` が拾う
- `tests/manual_test_checklist.md` — 自動化していない確認項目

### 波形は 2 段

| | ウィジェット | 尺度 | 表示 |
|---|---|---|---|
| 上段 | `_waveform_widget` | 全長を 1 画面（約 9 s/px） | 波形・viridis |
| 下段 | `_region_widget` | 43 ms/px（幅 5 秒〜10 分） | スペクトログラム・inferno |

- 下段の表示区間は**再生位置に追従する**。2026-10-07 にホバー追従をやめた
  （`tests/test_region_follows_playhead_only.py` が固定している）
- 下段の `_duration_ms` は**全長**なので、`_x_to_position` が返すのは全体に対する
  正規化位置（区間内の相対位置ではない）
- 章の挿入は下段だけに置く。上段は 1 px が数秒に相当し、狙って打つより誤って打つほうが
  起きやすい

## 設計上の約束（崩すと静かに壊れる）

1. **`pipeline/` は Qt を import しない。** 数式とアルゴリズムを GUI 無しで検証できる状態を
   保つための境界。`grep -rn "PySide6\|PyQt" chaptr/pipeline/` が空であること
2. **版の定義は `chaptr/__init__.py` の `__version__` 1 箇所だけ。** `chaptr.spec` は
   正規表現でここを読み、`ui/app.py` は `VERSION = __version__`。直書きを足すと必ず
   どちらかが取り残される（`info_plist` が 4 版ぶん置き去りになった前例がある）
3. **チャプター挿入は `MainWorkspace._insert_chapter_at_timeline` を通る。** 追加ボタンも
   ダブルクリックもここ。`source_index` 省略時は絶対時刻から逆引きするので、複数ソースで
   選択中でないファイルの位置を指しても正しいローカル時刻が入る
4. **画の補正を運べるのは `.vce.json` だけ。** `.txt` には章しか入らない。書き出しツールの
   使用例が `.txt` を勧めて見えても、補正を効かせるなら `.vce.json` を渡す
5. **ショートカットを足すときは `QAction` 側との衝突を確認する。** 下記「踏んだ穴」参照
6. **出力先未指定は `"output_dir": null` として書かれる。** 受け側は
   `.get(k, 既定)` ではなく `.get(k) or 既定` でなければ `Path(None)` になる

## リリース手順

1. 版を上げる（`chaptr/__init__.py` と `pyproject.toml` の 2 箇所）
2. `CHANGELOG.md` に節を足す
3. **ローカルで `pyinstaller chaptr.spec` を通し、起動まで確認する。**
   タグを先に打つと、ビルドできないコミットを指すタグが残る。push 前なら付け直せるが、
   push 後は force push の害が上回る
4. commit → push
5. `git tag vX.Y.Z && git push origin vX.Y.Z`
   → `.github/workflows/release.yml` が macOS Intel (macos-15) / Apple Silicon
   (macos-latest, いずれも PyInstaller → DMG) / Windows (nuitka `--onefile` → exe) を
   作り、Release へ上げる
6. 完了判定は `gh run view --json status,conclusion` を自分で回す。
   `gh run watch` は API の一時エラー（HTTP 502）で終了コード 0 のまま戻る

- タグ名にハイフンを含めるとプレリリース扱い（`v2.5.1-rc1` など）
- Release の作成はタグ push のときだけ。`workflow_dispatch` は動作確認用で、成果物は
  Artifacts から取る

## この repo で踏んだ穴

- **UI から呼べない関数。** `save_project` は `.vce.json` を書く唯一の経路なのに呼び出し元が
  0 件で、画の補正を適用してもアプリを閉じた時点で消えていた。テストは関数を直接呼んで
  いたため「正しいが到達できない」ことを誰も見ていなかった。
  → **新しい機能を足したら、UI からの経路を 1 件テストする**
  （`tests/test_save_project_reachable.py`）
- **`QAction` のショートカットは `keyPressEvent` より先に発火して黙って奪う。**
  `Ctrl+Shift+S` はスクリーンショット保存が使っていたため、Save Project は `Ctrl+Alt+S`。
  衝突を禁じるテストを置いてある
- **ダブルクリックは 1 打目の座標を使う。** Qt は press → release → doubleclick → release の
  順に送る。1 打目のシークで下段の区間が動くので、2 打目の座標から読むと少しずれた位置に
  章が入る（`WaveformWidget._press_position`）。端を狙ったときほどずれが大きく、
  「少し違う位置に入る」だけなので気づきにくい
- **ビルドは通るが起動しない。** numpy の収集漏れ、stdlib を `excludes` に入れると
  ランタイムフックが落ちる。原因は偽陽性だらけの `warn-*.txt` ではなく
  `build/*/Analysis-00.toc` を見る（v2.4.0 で 2 件）
- **寸法をスクリーンショットから推定しない。** 倍率やスケーリングで容易にずれ、逆方向へ
  振る。オフスクリーンで実際のウィジェット寸法を測り、候補は数値の表で出す
- **一括置換は期待件数を宣言してから。** テストの `app.processEvents()` を「4 箇所」の
  つもりで置換して 6 箇所に当たり、同じコミットで足したヘルパー自身を壊した。
  `assert s.count(old) == n` で止める

## 関連リポジトリ

| ツール | 役割 |
|---|---|
| media-scribe-workflow | `vce-encode`（章付き 1 本）/ `vce-split`（章ごと）/ `bin/_vce_geometry.py`（幾何の実装） |
| [movie-viewer](https://github.com/mashi727/movie-viewer) | チャプター作成・再生（前身） |
| luatex-docker-remote | リモート LaTeX コンパイル |

幾何の数式は chaptr（`chaptr/pipeline/geometry.py`）と media-scribe-workflow
（`bin/_vce_geometry.py`）の **2 箇所**にある。リポジトリが別で共有できないため、固定値と
実装の読み合わせで突き合わせている。片方だけ直すと「まとめた版と曲ごとの版で絵が違う」
という、最も気づきにくい壊れ方をする。

## 進行中の構想

GitHub の milestone **`remote-proxy`**（issue #2〜#7）。原盤を持ち歩かずに章を立てるため、
サーバー側で派生物（音・包絡・サムネイル）を作り、HTTPS 越しに iOS クライアント（Swift）から
触る構成。段階は Stage 0（派生物の生成と検証）→ Stage 1（配信と同期）→ Stage 2（クライアント）。

- **#3「派生物だけで章立てできるか」を先に通す。** ここが崩れたら以降は全部無駄になる
- 幾何の数式はサーバー側に留め、クライアントは四隅の座標だけ送る
- 着手するとクライアントが 2 本（Qt と Swift）になる。`save_project` と同じ失敗モードなので、
  どちらを唯一の UI とするかを先に決める

## 将来の検討事項 (Action Items)

### mpv統合によるインターレース対応

**背景**: インターレース映像（1080i等）の再生時、QMediaPlayer/AVFoundationの自動
デインターレースが不十分で、動きのあるシーンでコーミングが発生する。

**提案**: QMediaPlayerからmpv/libmpvへの移行

**メリット**:
- リアルタイムハードウェアデインターレース（yadif/bwdif）
- 処理オーバーヘッドなし
- クロスプラットフォーム対応（macOS VideoToolbox, Windows DXVA2/D3D11VA, Linux VAAPI）

**実装方針**:
- python-mpvを使用
- PlaybackManagerのインターフェースは維持し、内部実装をmpvに置換
- mpv-2.dll（Windows）/ libmpv.dylib（macOS）の同梱が必要（+約50MB）

**優先度**: 中（インターレース映像の使用頻度による）

**参考検証**: 1080i（top field first）の実素材で確認済み。
