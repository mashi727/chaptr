"""
app.py - アプリケーションメインウィンドウ

Chaptr v2.0 エントリーポイント。
クロスプラットフォーム対応（macOS / Windows）
"""

import os
import sys
import platform
from pathlib import Path
from typing import Optional

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QMenuBar, QMenu, QStatusBar, QLabel, QProgressBar, QMessageBox,
    QFileDialog
)
from PySide6.QtCore import Qt, QTimer, QThread
from PySide6.QtGui import QAction, QFont, QFontDatabase

from .. import __version__
from .main_workspace import MainWorkspace
from .styles import app_stylesheet, Colors, Scale
from .log_panel import LogLevel
from .preferences_dialog import PreferencesDialog
from .updater import (
    UpdateChecker, UpdateDownloader,
    open_in_file_manager, mount_and_open_dmg
)


# === クロスプラットフォーム設定 ===

# UI 全体の拡大率（QT_SCALE_FACTOR）。フォント・ウィジェット・スタイルシートの
# px 指定までまとめて効くので、個別に寸法を書き換えるより破綻しない。
# 以下のウィンドウ寸法は拡大前の論理値で、画面上の実寸はこの倍数になる。
UI_SCALE = 1.2

# デフォルトウィンドウサイズ（論理値。画面上の実寸は UI_SCALE 倍）
#
# 動画コンテナは 16:9 の固定サイズ（VIDEO_HEIGHT 由来）、チャプター表は幅 460px 固定。
# 余った幅・高さはすべて波形へ回るため、画面に収まる範囲で大きいほど良い。
# 幅は区間表示の時間分解能に、高さは周波数分解能に直接効く。
WINDOW_WIDTH = 1400
WINDOW_HEIGHT = 880

# 最小ウィンドウサイズ（レイアウトの minimumSizeHint 1293x755 に合わせる）
MIN_WINDOW_WIDTH = 1300
MIN_WINDOW_HEIGHT = 760

# アスペクト比（互換のため残す。リサイズ時の固定には使わない）
ASPECT_RATIO = WINDOW_WIDTH / WINDOW_HEIGHT

# プラットフォーム別フォント設定
def get_system_fonts() -> dict:
    """プラットフォーム別のフォント名を取得"""
    system = platform.system()

    if system == "Darwin":  # macOS
        # SF Pro/SF Monoは別途インストールが必要なため、標準フォントを優先
        return {
            "ui": "Helvetica Neue",
            "ui_fallback": "Helvetica",
            "mono": "Menlo",
            "mono_fallback": "Monaco",
        }
    elif system == "Windows":
        return {
            "ui": "Segoe UI",
            "ui_fallback": "Arial",
            "mono": "Consolas",
            "mono_fallback": "Courier New",
        }
    else:  # Linux
        return {
            "ui": "DejaVu Sans",
            "ui_fallback": "Liberation Sans",
            "mono": "DejaVu Sans Mono",
            "mono_fallback": "Liberation Mono",
        }


def _sized(font: QFont, size: int) -> QFont:
    """フォントのサイズをピクセルで与える

    サイズは**ピクセル**で指定する。ポイント指定だと Qt の論理 DPI
    （macOS 72 / Windows 96）の差がそのまま出て、同じ 16 が macOS では約 16px、
    Windows では約 21px になる。アプリのスタイルシートは全面的に px 指定なので、
    ポイントのままだとウィジェットのフォントだけが Windows で 3 割大きくなり、
    固定幅のボタンからラベルがはみ出す（`Mel Spectrogram` が欠ける等）。
    """
    font.setPixelSize(size)
    return font


def get_monospace_font(size: int = 11) -> QFont:
    """クロスプラットフォーム対応の等幅フォントを取得（size はピクセル）"""
    fonts = get_system_fonts()

    # 優先フォントを試行
    for font_name in [fonts["mono"], fonts["mono_fallback"]]:
        if QFontDatabase.hasFamily(font_name) and QFontDatabase.isFixedPitch(font_name):
            return _sized(QFont(font_name), size)

    # フォールバック: システムの等幅フォント
    return _sized(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont), size)


def get_ui_font(size: int = 13) -> QFont:
    """クロスプラットフォーム対応のUIフォントを取得（size はピクセル）"""
    fonts = get_system_fonts()

    for font_name in [fonts["ui"], fonts["ui_fallback"]]:
        font = QFont(font_name)
        if font.exactMatch() or QFontDatabase.hasFamily(font_name):
            return _sized(font, size)

    # フォールバック: システムフォント
    return _sized(QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont), size)


class Chaptr(QMainWindow):
    """
    Chaptr v2.0

    単一画面 + ダイアログパターンのメインウィンドウ。
    """

    # 版の真の定義は chaptr/__init__.py の __version__ 1 箇所。ここに直書き
    # すると必ずどちらかが取り残される（spec の info_plist が 2.1.27 のまま
    # 4 版ぶん置き去りになった前例がある）。
    VERSION = __version__

    def __init__(self, work_dir: Optional[Path] = None):
        super().__init__()
        self._work_dir = work_dir or Path.cwd()

        # アップデート関連
        self._update_thread: Optional[QThread] = None
        self._update_checker: Optional[UpdateChecker] = None
        self._download_thread: Optional[QThread] = None
        self._downloader: Optional[UpdateDownloader] = None
        self._pending_update_url: Optional[str] = None
        self._pending_update_version: Optional[str] = None

        self._setup_window()
        self._setup_menu()
        self._setup_ui()
        self._setup_statusbar()

        # 起動後3秒でアップデートチェック（無効化）
        # QTimer.singleShot(3000, self._check_for_updates)

    def _fit_to_available_screen(self):
        """画面の利用可能領域に収まるようウィンドウと最小サイズを抑える

        `QT_SCALE_FACTOR` は OS の表示倍率に**上乗せ**される。Windows の
        既定である 125% や 150% では実効 1.5〜1.8 倍になり、論理値のまま
        最小サイズを固定すると 1920x1080 の画面を超えて、ウィンドウを
        縮めることすらできなくなる（125% で最小 1950x1140 相当）。

        `availableGeometry()` は倍率適用後の論理サイズを返すので、
        論理値どうしで比較して頭打ちにすればどの倍率でも収まる。
        """
        screen = QApplication.primaryScreen()
        if screen is None:
            self.resize(WINDOW_WIDTH, WINDOW_HEIGHT)
            self.setMinimumSize(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)
            return

        available = screen.availableGeometry()
        max_width = max(320, int(available.width() * 0.98))
        max_height = max(240, int(available.height() * 0.98))

        # 最小サイズが画面を超えると縮小不能になるため先に抑える
        self.setMinimumSize(
            min(MIN_WINDOW_WIDTH, max_width),
            min(MIN_WINDOW_HEIGHT, max_height),
        )
        self.resize(
            min(WINDOW_WIDTH, max_width),
            min(WINDOW_HEIGHT, max_height),
        )

    def _setup_window(self):
        """ウィンドウ設定"""
        self.setWindowTitle(f"Chaptr - {self.VERSION}")

        # リサイズ可能（アスペクト比の固定はしない）
        self._aspect_ratio = ASPECT_RATIO
        self._resizing = False  # リサイズ中フラグ（再帰防止）
        self._fit_to_available_screen()

        # アプリケーション全体のUIフォント設定
        app = QApplication.instance()
        if app:
            app.setFont(get_ui_font(16))
        self._apply_selection_palette()
        self._apply_tooltip_palette()

        # 配色はすべて ColorRole（base16・3配色）から。以前はここに #242424 などを
        # 直書きしていたため、テーマ機構があるのに切り替えてもほとんど変わらなかった。
        # 寸法と面の切り方は styles.Scale / app_stylesheet に一本化（2026-10-07）。
        self.setStyleSheet(app_stylesheet())

    def _setup_menu(self):
        """メニューバー設定"""
        menubar = self.menuBar()

        # macOSでもウィンドウ内にメニューバーを表示（Windows/macOS統一UI）
        menubar.setNativeMenuBar(False)

        # File メニュー
        file_menu = menubar.addMenu("File")

        open_action = QAction("Open Folder...", self)
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self._open_folder)
        file_menu.addAction(open_action)

        load_chapters_action = QAction("Load Chapters...", self)
        load_chapters_action.setShortcut("Ctrl+L")
        load_chapters_action.triggered.connect(self._load_chapters)
        file_menu.addAction(load_chapters_action)

        save_chapters_action = QAction("Save Chapters...", self)
        save_chapters_action.setShortcut("Ctrl+S")
        save_chapters_action.triggered.connect(self._save_chapters)
        file_menu.addAction(save_chapters_action)

        # .txt はチャプターしか持てない。画の補正・ソース構成・出力先は
        # .vce.json にしか入らないので、保存の入口を分けて置く。
        save_project_action = QAction("Save Project...", self)
        # Ctrl+Shift+S はスクリーンショット保存（MainWorkspace.keyPressEvent）が
        # 使っている。QAction のショートカットはキーイベントより先に発火するので、
        # 重ねると黙って奪ってしまう。
        save_project_action.setShortcut("Ctrl+Alt+S")
        save_project_action.triggered.connect(self._save_project)
        file_menu.addAction(save_project_action)

        file_menu.addSeparator()

        load_subtitles_action = QAction("Load Subtitles...", self)
        load_subtitles_action.setShortcut("Ctrl+Shift+L")
        load_subtitles_action.triggered.connect(self._load_subtitles)
        file_menu.addAction(load_subtitles_action)

        clear_subtitles_action = QAction("Clear Subtitles", self)
        clear_subtitles_action.triggered.connect(self._clear_subtitles)
        file_menu.addAction(clear_subtitles_action)

        file_menu.addSeparator()

        preferences_action = QAction("Preferences...", self)
        preferences_action.setShortcut("Ctrl+,")
        preferences_action.triggered.connect(self._show_preferences)
        file_menu.addAction(preferences_action)

        file_menu.addSeparator()

        quit_action = QAction("Quit", self)
        quit_action.setShortcut("Ctrl+Q")
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        # Edit メニュー
        edit_menu = menubar.addMenu("Edit")

        copy_time_action = QAction("Copy Playback Time", self)
        copy_time_action.setShortcut("Ctrl+C")
        copy_time_action.triggered.connect(self._copy_playback_time)
        edit_menu.addAction(copy_time_action)

        paste_action = QAction("Paste Chapters", self)
        paste_action.setShortcut("Ctrl+V")
        paste_action.triggered.connect(self._paste_chapters)
        edit_menu.addAction(paste_action)

        edit_menu.addSeparator()

        geometry_action = QAction("画の補正...", self)
        geometry_action.setToolTip("傾き・台形を直す（ソースごと）")
        geometry_action.triggered.connect(self._open_geometry_dialog)
        edit_menu.addAction(geometry_action)

        # View メニュー
        view_menu = menubar.addMenu("View")

        chapter_overlay_action = QAction("Show Chapter Overlay", self)
        chapter_overlay_action.setCheckable(True)
        chapter_overlay_action.setChecked(True)  # デフォルトON
        chapter_overlay_action.triggered.connect(self._toggle_chapter_overlay)
        view_menu.addAction(chapter_overlay_action)

        self._show_subtitles_action = QAction("Show Subtitles", self)
        self._show_subtitles_action.setCheckable(True)
        self._show_subtitles_action.setChecked(True)  # デフォルトON
        self._show_subtitles_action.triggered.connect(self._toggle_subtitles)
        view_menu.addAction(self._show_subtitles_action)

        view_menu.addSeparator()

        log_debug = QAction("Show Debug Logs", self)
        log_debug.setCheckable(True)
        log_debug.triggered.connect(lambda checked: self._set_log_level(LogLevel.DEBUG if checked else LogLevel.INFO))
        view_menu.addAction(log_debug)

        # Help メニュー
        help_menu = menubar.addMenu("Help")

        shortcuts_action = QAction("Keyboard Shortcuts", self)
        shortcuts_action.triggered.connect(self._show_shortcuts)
        help_menu.addAction(shortcuts_action)

        help_menu.addSeparator()

        about_action = QAction("About", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    def _setup_ui(self):
        """メインUI設定"""
        self._workspace = MainWorkspace(work_dir=self._work_dir)
        self.setCentralWidget(self._workspace)

        # シグナル接続
        self._workspace.work_dir_changed.connect(self._on_work_dir_changed)
        self._workspace.output_dir_changed.connect(self._on_output_dir_changed)

        # ログパネルにアクセス
        log = self._workspace.get_log_panel()
        log.info(f"Chaptr {self.VERSION} started", source="App")
        log.info(f"Working directory: {self._work_dir}", source="App")

    def _setup_statusbar(self):
        """ステータスバー設定"""
        self._statusbar = self.statusBar()

        # Working Directory表示（左側）
        self._workdir_label = QLabel(f"Working Directory: {self._work_dir}")
        self._refresh_status_styles()
        self._workdir_label.setToolTip("作業ディレクトリ（クリックで変更）")
        self._workdir_label.setCursor(Qt.CursorShape.PointingHandCursor)
        self._workdir_label.mousePressEvent = lambda e: self._browse_work_dir()
        self._statusbar.addWidget(self._workdir_label)

        # セパレーター
        self._status_separator = separator = QLabel(" | ")
        self._statusbar.addWidget(separator)

        # Output Directory表示（Working Directoryの右）
        self._output_dir_label = QLabel("Output: (same as source)")
        self._output_dir_label.setToolTip("出力先ディレクトリ（クリックで変更）")
        self._output_dir_label.setCursor(Qt.CursorShape.PointingHandCursor)
        self._output_dir_label.mousePressEvent = lambda e: self._workspace._browse_output()
        self._statusbar.addWidget(self._output_dir_label)

        # 右側: プログレスバー + 状態表示を統合
        right_widget = QWidget()
        right_layout = QHBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)

        # プログレスバー（通常は非表示）
        self._progress_bar = QProgressBar()
        self._progress_bar.setFixedWidth(150)
        self._progress_bar.setFixedHeight(16)
        self._progress_bar.setVisible(False)
        self._progress_bar.setTextVisible(False)
        self._set_progress_style_processing()  # デフォルトは処理中スタイル
        right_layout.addWidget(self._progress_bar)


        self._statusbar.addPermanentWidget(right_widget)

    # === メニューアクション ===

    def _open_folder(self):
        """フォルダを開く（Select Sourceと同じ挙動）"""
        self._workspace._open_source_dialog()

    def _open_geometry_dialog(self):
        """画の補正（傾き・台形）"""
        if hasattr(self._workspace, "open_geometry_dialog"):
            self._workspace.open_geometry_dialog()

    def _copy_playback_time(self):
        """Cmd/Ctrl-C。再生位置の時刻をコピーする

        メニュー項目の名前どおりの動作だが、テキストを選択しているときだけは
        通常のコピーへ譲る。ショートカットはウィジェットのキー処理より先に
        走るため、譲らないと時刻・タイトルの編集中に文字列をコピーできなくなる。
        """
        self._workspace.handle_copy_shortcut()

    def _paste_chapters(self):
        """チャプターをペースト"""
        self._workspace.paste_chapters()

    def _load_chapters(self):
        """チャプターファイルを読み込む"""
        self._workspace._load_chapters()

    def _save_chapters(self):
        """章立てを .txt に保存（チャプター行の Save ボタンと同じ）"""
        self._workspace._save_chapters()

    def _save_project(self):
        """プロジェクトを .vce.json に保存

        画の補正（`SourceFile.transform`）はここを通らないと残らない。
        """
        self._workspace.save_project()

    def _toggle_chapter_overlay(self, checked: bool):
        """チャプターオーバーレイ表示切り替え"""
        self._workspace.set_chapter_overlay_enabled(checked)

    def _load_subtitles(self):
        """SRTファイルを選択して字幕を読み込む"""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Load Subtitles",
            str(self._work_dir),
            "SRT Files (*.srt);;All Files (*)"
        )
        if file_path:
            self._workspace.load_subtitles(Path(file_path))

    def _clear_subtitles(self):
        """字幕をクリア"""
        self._workspace.clear_subtitles()

    def _toggle_subtitles(self, checked: bool):
        """字幕パネルの表示/非表示を切り替え"""
        self._workspace.set_subtitle_panel_visible(checked)

    def _set_log_level(self, level: LogLevel):
        """ログレベル設定"""
        log = self._workspace.get_log_panel()
        log._level_combo.setCurrentIndex(level)
        log.info(f"Log level set to {log.LEVEL_NAMES[level]}", source="App")

    def _show_shortcuts(self):
        """キーボードショートカット表示"""
        shortcuts = """
<h3>キーボードショートカット</h3>

<table>
<tr><td><b>Space</b></td><td>再生 / 一時停止</td></tr>
<tr><td><b>←/→</b></td><td>5秒戻る / 5秒進む</td></tr>
<tr><td><b>Shift+←/→</b></td><td>1秒戻る / 1秒進む</td></tr>
<tr><td><b>↑/↓</b></td><td>前/次のチャプターへジャンプ</td></tr>
</table>

<h4>チャプター編集</h4>
<table>
<tr><td><b>Enter</b></td><td>セルを編集モードに</td></tr>
<tr><td><b>↑ (編集中)</b></td><td>カーソルを行頭へ</td></tr>
<tr><td><b>↓ (編集中)</b></td><td>カーソルを行末へ</td></tr>
<tr><td><b>Cmd+L / Ctrl+L</b></td><td>チャプターファイルを読み込み</td></tr>
<tr><td><b>Cmd+S / Ctrl+S</b></td><td>チャプターを .txt に保存</td></tr>
<tr><td><b>Cmd+Opt+S / Ctrl+Alt+S</b></td><td>プロジェクトを .vce.json に保存（画の補正を含む）</td></tr>
<tr><td><b>Cmd+V / Ctrl+V</b></td><td>チャプターをペースト</td></tr>
</table>

<h4>マウス操作（波形・スペクトログラム）</h4>
<table>
<tr><td><b>上段をクリック</b></td><td>その位置へシーク（下段が追従）</td></tr>
<tr><td><b>下段をクリック</b></td><td>その位置へシーク（拡大表示なので精密）</td></tr>
<tr><td><b>下段をダブルクリック</b></td><td>その位置に新規チャプターを挿入</td></tr>
<tr><td><b>下段でホイール</b></td><td>拡大区間の幅を変更</td></tr>
</table>

<h4>ドラッグ＆ドロップ</h4>
<table>
<tr><td><b>動画ファイル</b></td><td>読み込み（複数の場合は最初のみ）</td></tr>
<tr><td><b>音声ファイル</b></td><td>読み込み（複数はチャプター自動生成）</td></tr>
<tr><td><b>フォルダ</b></td><td>作業ディレクトリとして設定</td></tr>
</table>
"""
        msg = QMessageBox(self)
        msg.setWindowTitle("Keyboard Shortcuts")
        msg.setTextFormat(Qt.TextFormat.RichText)
        msg.setText(shortcuts)
        msg.setIcon(QMessageBox.Icon.Information)
        msg.exec()

    def _show_about(self):
        """About表示"""
        about_text = f"""
<h2>Chaptr</h2>
<p><b>Version {self.VERSION}</b></p>
<p>動画チャプター編集・書出ツール</p>

<h4>機能</h4>
<ul>
<li>動画プレビュー + 波形表示</li>
<li>チャプター編集（追加/削除/編集）</li>
<li>除外チャプター（カット区間）</li>
<li>YouTubeチャプター コピー＆ペースト</li>
<li>ffmpegによる動画書き出し</li>
<li>GPUハードウェアエンコード対応</li>
</ul>

<p>© 2024 mashi727</p>
<p><a href="https://github.com/mashi727/rehearsal-workflow">GitHub</a></p>
"""
        msg = QMessageBox(self)
        msg.setWindowTitle("About Chaptr")
        msg.setTextFormat(Qt.TextFormat.RichText)
        msg.setText(about_text)
        msg.setIcon(QMessageBox.Icon.Information)
        msg.exec()

    def _show_preferences(self):
        """設定ダイアログ表示"""
        dialog = PreferencesDialog(self)

        # シグナル接続
        dialog.theme_changed.connect(self._on_theme_changed)
        dialog.spectrogram_changed.connect(self._on_spectrogram_changed)

        dialog.exec()

    def _waveform_widgets(self):
        """上段・下段の波形系ウィジェットを列挙する（存在するものだけ）"""
        for name in ('_waveform_widget', '_region_widget'):
            widget = getattr(self._workspace, name, None)
            if widget is not None:
                yield widget

    def _apply_selection_palette(self):
        """選択範囲の地と字をテーマから与える

        スタイルシートで `selection-background-color` を指定しても、
        `selection-color` を省くと文字色は QPalette 側（＝OS の既定）から来る。
        さらに macOS では、フォーカスを失った選択が Inactive グループの灰色で
        描かれるため、濃い灰の上に濃い灰の字という組み合わせが起きる。
        チャプター表のセルを編集したときに字が読めなかったのはこれ。
        Active / Inactive の両グループを配色から与える（2026-10-08）。
        """
        from PySide6.QtGui import QPalette, QColor

        app = QApplication.instance()
        if app is None:
            return
        highlight = QColor(Colors.get_primary())
        on_highlight = QColor(Colors.get_on_primary())
        palette = app.palette()
        for group in (QPalette.ColorGroup.Active,
                      QPalette.ColorGroup.Inactive,
                      QPalette.ColorGroup.Normal):
            palette.setColor(group, QPalette.ColorRole.Highlight, highlight)
            palette.setColor(group, QPalette.ColorRole.HighlightedText, on_highlight)
        app.setPalette(palette)

    def _apply_tooltip_palette(self):
        """ツールチップの地と字をテーマから与える

        ツールチップはスタイルシートの `QToolTip` 規則とアプリのパレットという
        2系統で色が決まり、macOS ではどちらが効くかが場所によって変わる。
        以前はパレットだけ `#f0f0f0`/`#000000` に固定していたため、暗色テーマでは
        濃い地に黒字が載って読めなかった。両系統が同じ色を指すようにする。
        （2026-10-07）
        """
        from PySide6.QtWidgets import QToolTip
        from PySide6.QtGui import QPalette, QColor

        tip_bg = QColor(Colors.get_background_alt())
        tip_fg = QColor(Colors.get_text_bright())

        app = QApplication.instance()
        if app:
            palette = app.palette()
            palette.setColor(QPalette.ColorRole.ToolTipBase, tip_bg)
            palette.setColor(QPalette.ColorRole.ToolTipText, tip_fg)
            app.setPalette(palette)

        tip_palette = QToolTip.palette()
        tip_palette.setColor(QPalette.ColorRole.ToolTipBase, tip_bg)
        tip_palette.setColor(QPalette.ColorRole.ToolTipText, tip_fg)
        QToolTip.setPalette(tip_palette)

    def _refresh_status_styles(self):
        """ステータスバーのラベルの色を当て直す（配色切替で呼ばれる）"""
        dim = f"color: {Colors.get_text_dim()}; font-size: {Scale.FONT_SM}px;"
        accent = f"color: {Colors.get_primary()}; font-size: {Scale.FONT_SM}px;"
        for name, css in (("_workdir_label", accent),
                          ("_status_separator", dim),
                          ("_output_dir_label", accent)):
            w = getattr(self, name, None)
            if w is not None:
                w.setStyleSheet(css)

    def _on_theme_changed(self):
        """テーマ変更時の処理

        スタイルシートは生成時に色を文字列へ焼き込むため、配色を変えただけでは
        古い色が残る。全体スタイルとワークスペース側を貼り直す（2026-10-07）。
        以前は UI が色を直書きしていたので貼り直す対象が無く、環境設定の
        Color Scheme を変えてもほとんど見た目が変わらなかった。
        """
        self.setStyleSheet(app_stylesheet())
        self._apply_selection_palette()
        self._apply_tooltip_palette()
        if hasattr(self._workspace, "reapply_theme"):
            self._workspace.reapply_theme()
        self._refresh_status_styles()

        # 波形ウィジェットを再描画（下段の区間表示も含む）
        for widget in self._waveform_widgets():
            widget.update()
        if getattr(self._workspace, '_region_bridge', None) is not None:
            self._workspace._region_bridge.update()

        # チャプターテーブルを再描画
        if hasattr(self._workspace, '_refresh_chapter_colors'):
            self._workspace._refresh_chapter_colors()

    def _on_spectrogram_changed(self):
        """スペクトログラム設定変更時の処理"""
        # スペクトログラムキャッシュをクリアして再描画。
        # 下段はカラーマップ名こそ独自だが、彩度・明度はテーマ設定を使う
        for widget in self._waveform_widgets():
            widget._spectrogram_image = None
            widget.update()

    def _reset_progress(self):
        """プログレスバーを初期状態に戻す"""
        self._progress_bar.setVisible(False)
        self._progress_bar.setValue(0)
        self._set_progress_style_processing()

    def _set_progress_style_processing(self):
        """プログレスバーを処理中スタイル（赤）に設定"""
        # 既定は app_stylesheet の QProgressBar。ここは chunk の色だけ上書きする
        self._progress_bar.setStyleSheet(
            f"QProgressBar::chunk {{ background: {Colors.get_danger()}; "
            f"border-radius: {Scale.RADIUS}px; }}")

    def _set_progress_style_complete(self):
        """プログレスバーを完了スタイル（緑）に設定"""
        # 既定は app_stylesheet の QProgressBar。ここは chunk の色だけ上書きする
        self._progress_bar.setStyleSheet(
            f"QProgressBar::chunk {{ background: {Colors.get_primary()}; "
            f"border-radius: {Scale.RADIUS}px; }}")

    def _on_work_dir_changed(self, new_dir):
        """作業ディレクトリ変更時"""
        self._work_dir = new_dir
        self._workdir_label.setText(f"Working Directory: {new_dir}")

    def _browse_work_dir(self):
        """作業ディレクトリ選択ダイアログを開く"""
        from chaptr.ui.dialogs import SourceSelectionDialog, QDialog

        dialog = SourceSelectionDialog(
            parent=self,
            work_dir=self._work_dir,
            mode="directory"
        )

        if dialog.exec() == QDialog.DialogCode.Accepted:
            selected_dir = dialog.get_selected_directory()
            if selected_dir and selected_dir != self._work_dir:
                self._work_dir = selected_dir
                self._workspace._state.work_dir = selected_dir
                self._workspace.work_dir_changed.emit(selected_dir)
                self._workdir_label.setText(f"Working Directory: {selected_dir}")

    def _on_output_dir_changed(self, output_dir):
        """出力ディレクトリ変更時"""
        # パスを短縮表示（長い場合は省略）
        dir_str = str(output_dir)
        if len(dir_str) > 40:
            dir_str = "..." + dir_str[-37:]

        # work_dirと同じ場合は "(same as source)" と表示
        if output_dir == self._work_dir:
            self._output_dir_label.setText(f"Output: (same as source)")
        else:
            self._output_dir_label.setText(f"Output: {dir_str}")

    # === アップデート機能 ===

    def _check_for_updates(self):
        """バックグラウンドでアップデートをチェック"""
        self._update_thread = QThread()
        self._update_checker = UpdateChecker(self.VERSION)
        self._update_checker.moveToThread(self._update_thread)

        self._update_thread.started.connect(self._update_checker.run)
        self._update_checker.update_available.connect(self._on_update_available)
        self._update_checker.check_finished.connect(self._cleanup_update_check)
        self._update_checker.error.connect(self._on_update_check_error)

        self._update_thread.start()

    def _cleanup_update_check(self):
        """アップデートチェックスレッドをクリーンアップ"""
        if self._update_thread:
            self._update_thread.quit()
            self._update_thread.wait(1000)
            self._update_thread = None
            self._update_checker = None

    def _on_update_check_error(self, error: str):
        """アップデートチェックエラー（静かに無視）"""
        self._cleanup_update_check()
        # ログにのみ記録
        log = self._workspace.get_log_panel()
        log.debug(f"Update check failed: {error}", source="Updater")

    def _on_update_available(self, version: str, url: str, notes: str):
        """新バージョンが利用可能"""
        self._cleanup_update_check()

        self._pending_update_version = version
        self._pending_update_url = url

        # ログに記録
        log = self._workspace.get_log_panel()
        log.info(f"New version v{version} available", source="Updater")

        # 確認ダイアログを表示
        self._confirm_update()

    def _confirm_update(self):
        """アップデート確認ダイアログ"""
        if not self._pending_update_url:
            return

        reply = QMessageBox.question(
            self,
            "Update Available",
            f"Version {self._pending_update_version} is available.\n\n"
            "Download and install the update?\n\n"
            "(The app will open the download location in Finder/Explorer)",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes
        )

        if reply == QMessageBox.StandardButton.Yes:
            self._start_download()

    def _start_download(self):
        """アップデートのダウンロードを開始"""
        if not self._pending_update_url:
            return

        # ファイル名を抽出
        filename = self._pending_update_url.split("/")[-1]

        self._download_thread = QThread()
        self._downloader = UpdateDownloader(self._pending_update_url, filename)
        self._downloader.moveToThread(self._download_thread)

        self._download_thread.started.connect(self._downloader.run)
        self._downloader.progress.connect(self._on_download_progress)
        self._downloader.finished.connect(self._on_download_finished)
        self._downloader.error.connect(self._on_download_error)

        # UI更新
        self._progress_bar.setVisible(True)
        self._progress_bar.setValue(0)
        self._set_progress_style_processing()

        log = self._workspace.get_log_panel()
        log.info("Downloading update...", source="Updater")

        self._download_thread.start()

    def _on_download_progress(self, percent: int):
        """ダウンロード進捗"""
        self._progress_bar.setValue(percent)

    def _on_download_finished(self, file_path: str):
        """ダウンロード完了"""
        self._cleanup_download()

        self._progress_bar.setValue(100)
        self._set_progress_style_complete()

        log = self._workspace.get_log_panel()
        log.info(f"Update downloaded: {file_path}", source="Updater")

        # macOSでDMGの場合はマウントして開く
        if file_path.endswith(".dmg"):
            if mount_and_open_dmg(file_path):
                log.info("DMG mounted - drag app to Applications folder", source="Updater")
                QMessageBox.information(
                    self,
                    "Update Ready",
                    "The update has been downloaded and mounted.\n\n"
                    "Please drag the new app to your Applications folder\n"
                    "to complete the update."
                )
            else:
                open_in_file_manager(file_path)
        else:
            # ZIPの場合はExplorerで開く
            open_in_file_manager(file_path)
            QMessageBox.information(
                self,
                "Update Ready",
                f"The update has been downloaded to:\n{file_path}\n\n"
                "Please extract and run the new version."
            )

        # プログレスバーをリセット
        QTimer.singleShot(3000, self._reset_progress)

    def _on_download_error(self, error: str):
        """ダウンロードエラー"""
        self._cleanup_download()

        self._progress_bar.setVisible(False)

        log = self._workspace.get_log_panel()
        log.error(f"Download failed: {error}", source="Updater")

        QMessageBox.warning(
            self,
            "Download Failed",
            f"Failed to download update:\n{error}"
        )

    def _cleanup_download(self):
        """ダウンロードスレッドをクリーンアップ"""
        if self._download_thread:
            self._download_thread.quit()
            self._download_thread.wait(1000)
            self._download_thread = None
            self._downloader = None

    def resizeEvent(self, event):
        """リサイズ

        以前はウィンドウのアスペクト比を固定していた。動画表示領域を 16:9 に
        保つためだったが、動画コンテナ自体を 16:9 の固定サイズにしたため
        ウィンドウ比に依存しなくなった。自由にリサイズできる方が、
        区間表示の時間分解能（幅）と周波数分解能（高さ）を用途に応じて
        取れるので都合がよい。
        """
        super().resizeEvent(event)

    def closeEvent(self, event):
        """アプリケーション終了時のクリーンアップ

        **音声の切り離しを最初に行う。** 以前はアップデート確認とダウンロードの
        スレッドを先に畳んでおり（それぞれ wait(1000)）、その間ずっと音声
        デバイスを掴んだままだった。MainWorkspace 内部で直したのと同じ構図が、
        ここに1段上として残っていた。
        """
        # MainWorkspace のクリーンアップ（音声の切り離しを含む）を最優先で
        if self._workspace:
            self._workspace.cleanup()

        # アップデートチェックスレッドをクリーンアップ
        self._cleanup_update_check()

        # ダウンロードスレッドをクリーンアップ
        self._cleanup_download()

        super().closeEvent(event)


def main():
    """エントリーポイント"""
    # UI 全体の拡大率。QApplication 作成前に設定する必要がある。
    # 環境変数が既にあればそちらを尊重する（外から上書きできるように）
    if UI_SCALE != 1.0:
        os.environ.setdefault("QT_SCALE_FACTOR", str(UI_SCALE))

    # High DPI対応（QApplication作成前に設定）
    # PySide6では自動的にHigh DPI対応されるが、明示的に設定
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)

    # プラットフォーム情報をログ
    system = platform.system()
    print(f"Platform: {system}")
    print(f"Window size: {WINDOW_WIDTH}x{WINDOW_HEIGHT}")

    # 作業ディレクトリ（コマンドライン引数から）
    work_dir = None
    if len(sys.argv) > 1:
        work_dir = Path(sys.argv[1])
        if not work_dir.is_dir():
            work_dir = None

    window = Chaptr(work_dir)
    window.show()

    # 終了経路は closeEvent だけではない。macOS の Cmd+Q やドックからの終了は
    # ウィンドウの close を経ずにアプリが落ちることがあり、その場合に後片付けが
    # 丸ごと走らず、音声デバイスを掴んだままプロセスが消えて終了音が鳴っていた。
    # aboutToQuit はどの経路でも必ず発火する。cleanup は二重呼び出しに耐える。
    def _teardown():
        if window._workspace:
            window._workspace.cleanup()

    app.aboutToQuit.connect(_teardown)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
