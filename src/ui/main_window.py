"""Main application window."""
from __future__ import annotations

import os
from typing import List, Optional

from PyQt6.QtCore import (
    QSortFilterProxyModel,
    Qt,
    QTimer,
    pyqtSlot,
)
from PyQt6.QtGui import QAction, QColor, QFont, QKeySequence
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStatusBar,
    QTableView,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from src.core.dlt_loader import DltLoaderThread
from src.core.dlt_message import DltMessage, LogLevel
from src.ui.analysis_panel import AnalysisPanel
from src.ui.log_table_model import DltTableModel
from src.ui.search_filter import FilterCriteria, apply_filter
from src.ui.styles import (
    APP_STYLESHEET,
    C_ACCENT,
    C_BG,
    C_RED,
    C_SUBTEXT,
    C_TEXT,
    C_YELLOW,
)

# Column width hints (pixels)
_COL_WIDTHS = [60, 100, 90, 55, 55, 55, 50, 9999]


class MainWindow(QMainWindow):
    """dltViewer – main window."""

    def __init__(self) -> None:
        super().__init__()
        self._messages: List[DltMessage] = []
        self._loader: Optional[DltLoaderThread] = None
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(300)   # 300 ms debounce
        self._search_timer.timeout.connect(self._do_filter)
        self._current_file: str = ""

        self.setWindowTitle("dltViewer")
        self.resize(1400, 900)
        self.setStyleSheet(APP_STYLESHEET)

        self._build_menu()
        self._build_toolbar()
        self._build_central()
        self._build_status_bar()

    # ──────────────────────────────────────────────────────────────────
    # UI construction
    # ──────────────────────────────────────────────────────────────────

    def _build_menu(self) -> None:
        mb = self.menuBar()

        file_menu = mb.addMenu("File")
        act_open = QAction("Open DLT file…", self)
        act_open.setShortcut(QKeySequence.StandardKey.Open)
        act_open.triggered.connect(self._open_file_dialog)
        file_menu.addAction(act_open)

        act_close = QAction("Close file", self)
        act_close.triggered.connect(self._close_file)
        file_menu.addAction(act_close)
        file_menu.addSeparator()

        act_quit = QAction("Quit", self)
        act_quit.setShortcut(QKeySequence.StandardKey.Quit)
        act_quit.triggered.connect(QApplication.quit)
        file_menu.addAction(act_quit)

        view_menu = mb.addMenu("View")
        act_toggle_filter = QAction("Toggle filter panel", self)
        act_toggle_filter.setShortcut("Ctrl+Shift+F")
        act_toggle_filter.triggered.connect(self._toggle_filter_panel)
        view_menu.addAction(act_toggle_filter)

        act_toggle_analysis = QAction("Toggle analysis panel", self)
        act_toggle_analysis.setShortcut("Ctrl+Shift+A")
        act_toggle_analysis.triggered.connect(self._toggle_analysis_panel)
        view_menu.addAction(act_toggle_analysis)

        help_menu = mb.addMenu("Help")
        act_about = QAction("About", self)
        act_about.triggered.connect(self._show_about)
        help_menu.addAction(act_about)

    def _build_toolbar(self) -> None:
        tb = QToolBar("Main", self)
        tb.setMovable(False)
        self.addToolBar(tb)

        btn_open = QAction("Open", self)
        btn_open.setToolTip("Open DLT file (Ctrl+O)")
        btn_open.triggered.connect(self._open_file_dialog)
        tb.addAction(btn_open)

        tb.addSeparator()

        # Search bar
        self._search_bar = QLineEdit()
        self._search_bar.setObjectName("searchBar")
        self._search_bar.setPlaceholderText("Search  (Ctrl+F)…")
        self._search_bar.setClearButtonEnabled(True)
        self._search_bar.textChanged.connect(self._on_search_changed)
        tb.addWidget(self._search_bar)

        self._chk_regex = QCheckBox("Regex")
        self._chk_regex.setToolTip("Use regular expressions")
        self._chk_regex.stateChanged.connect(self._on_search_changed)
        tb.addWidget(self._chk_regex)

        self._chk_case = QCheckBox("Case")
        self._chk_case.setToolTip("Case-sensitive search")
        self._chk_case.stateChanged.connect(self._on_search_changed)
        tb.addWidget(self._chk_case)

        tb.addSeparator()

        btn_clear = QAction("Clear search", self)
        btn_clear.triggered.connect(self._clear_search)
        tb.addAction(btn_clear)

        # Quick-filter buttons
        tb.addSeparator()
        self._btn_show_errors = QAction("Errors only", self)
        self._btn_show_errors.setCheckable(True)
        self._btn_show_errors.toggled.connect(self._toggle_errors_only)
        tb.addAction(self._btn_show_errors)

        self._btn_show_warnings = QAction("+ Warnings", self)
        self._btn_show_warnings.setCheckable(True)
        self._btn_show_warnings.toggled.connect(self._toggle_with_warnings)
        tb.addAction(self._btn_show_warnings)

        # Keyboard shortcut for search
        from PyQt6.QtGui import QShortcut
        sc = QShortcut(QKeySequence("Ctrl+F"), self)
        sc.activated.connect(self._search_bar.setFocus)

    def _build_central(self) -> None:
        # Central splitter: left filter panel | right (table + analysis)
        central = QWidget()
        self.setCentralWidget(central)
        main_hbox = QHBoxLayout(central)
        main_hbox.setContentsMargins(0, 0, 0, 0)
        main_hbox.setSpacing(0)

        # ── Left: filter panel ───────────────────────────────────────
        self._filter_panel = self._build_filter_panel()
        main_hbox.addWidget(self._filter_panel)

        # ── Right: vertical splitter (table / analysis) ──────────────
        right_splitter = QSplitter(Qt.Orientation.Vertical)

        # ---- Table view ----
        self._model = DltTableModel(self)
        self._model.stats_changed.connect(self._on_stats_changed)

        self._table = QTableView()
        self._table.setModel(self._model)
        self._table.setAlternatingRowColors(True)
        self._table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QTableView.SelectionMode.ExtendedSelection)
        self._table.setShowGrid(True)
        self._table.verticalHeader().setVisible(False)
        self._table.verticalHeader().setDefaultSectionSize(20)
        self._table.horizontalHeader().setStretchLastSection(True)
        self._table.horizontalHeader().setSectionsMovable(True)
        self._table.setWordWrap(False)

        for col, w in enumerate(_COL_WIDTHS[:-1]):
            self._table.setColumnWidth(col, w)

        self._table.doubleClicked.connect(self._on_row_double_clicked)
        right_splitter.addWidget(self._table)

        # ---- Analysis panel ----
        self._analysis = AnalysisPanel()
        self._analysis.navigate_to.connect(self._navigate_to_message)
        right_splitter.addWidget(self._analysis)

        right_splitter.setStretchFactor(0, 3)
        right_splitter.setStretchFactor(1, 1)
        right_splitter.setSizes([600, 200])

        main_hbox.addWidget(right_splitter, 1)

        # ── Progress bar (overlaid, hidden by default) ────────────────
        self._progress = QProgressBar(self._table)
        self._progress.setMaximumHeight(16)
        self._progress.hide()

    def _build_filter_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("filterPanel")
        panel.setFixedWidth(200)

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        layout.addWidget(_bold_label("LOG LEVELS"))

        self._level_checks = {}
        levels = [
            ("FATL", "Fatal",   C_RED),
            ("ERRO", "Error",   "#F38BA8"),
            ("WARN", "Warning", "#F9E2AF"),
            ("INFO", "Info",    C_TEXT),
            ("DEBG", "Debug",   "#94E2D5"),
            ("VERB", "Verbose", C_SUBTEXT),
            ("TRCE", "Trace",   "#89B4FA"),
            ("NWTC", "NW Trace","#89B4FA"),
            ("CTRL", "Control", "#89B4FA"),
        ]
        for key, label, color in levels:
            cb = QCheckBox(label)
            cb.setStyleSheet(f"QCheckBox {{ color: {color}; }}")
            cb.stateChanged.connect(self._on_filter_changed)
            self._level_checks[key] = cb
            layout.addWidget(cb)

        layout.addWidget(_separator())
        layout.addWidget(_bold_label("APP ID"))
        self._combo_app = QComboBox()
        self._combo_app.addItem("(all)")
        self._combo_app.currentTextChanged.connect(self._on_filter_changed)
        layout.addWidget(self._combo_app)

        layout.addWidget(_bold_label("CONTEXT ID"))
        self._combo_ctx = QComboBox()
        self._combo_ctx.addItem("(all)")
        self._combo_ctx.currentTextChanged.connect(self._on_filter_changed)
        layout.addWidget(self._combo_ctx)

        layout.addWidget(_bold_label("ECU ID"))
        self._combo_ecu = QComboBox()
        self._combo_ecu.addItem("(all)")
        self._combo_ecu.currentTextChanged.connect(self._on_filter_changed)
        layout.addWidget(self._combo_ecu)

        layout.addWidget(_separator())
        from PyQt6.QtWidgets import QPushButton
        btn_reset = QPushButton("Reset filters")
        btn_reset.setStyleSheet(f"""
            QPushButton {{
                background: #45475A; color: {C_TEXT};
                border-radius: 4px; padding: 4px;
            }}
            QPushButton:hover {{ background: {C_ACCENT}; color: #1E1E2E; }}
        """)
        btn_reset.clicked.connect(self._reset_filters)
        layout.addWidget(btn_reset)

        layout.addStretch()
        return panel

    def _build_status_bar(self) -> None:
        sb = self.statusBar()
        self._lbl_file     = QLabel("No file loaded")
        self._lbl_visible  = QLabel("")
        self._lbl_total    = QLabel("")
        self._lbl_errors   = QLabel("")
        sb.addWidget(self._lbl_file)
        sb.addPermanentWidget(self._lbl_errors)
        sb.addPermanentWidget(self._lbl_visible)
        sb.addPermanentWidget(self._lbl_total)

    # ──────────────────────────────────────────────────────────────────
    # File loading
    # ──────────────────────────────────────────────────────────────────

    def _open_file_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Open DLT file", "",
            "DLT files (*.dlt *.DLT);;All files (*)"
        )
        if path:
            self._load_file(path)

    def _load_file(self, path: str) -> None:
        if self._loader and self._loader.isRunning():
            self._loader.quit()
            self._loader.wait()

        self._close_file()
        self._current_file = path
        self.setWindowTitle(f"dltViewer – {os.path.basename(path)}")
        self._lbl_file.setText(os.path.basename(path))

        self._progress.setGeometry(0, 0, self._table.width(), 16)
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        self._progress.show()

        self._loader = DltLoaderThread(path, self)
        self._loader.progress.connect(self._on_load_progress)
        self._loader.finished.connect(self._on_load_finished)
        self._loader.error.connect(self._on_load_error)
        self._loader.start()

    def _close_file(self) -> None:
        self._messages = []
        self._model.set_messages([])
        self._analysis.clear()
        self._combo_app.blockSignals(True)
        self._combo_ctx.blockSignals(True)
        self._combo_ecu.blockSignals(True)
        for cb in [self._combo_app, self._combo_ctx, self._combo_ecu]:
            cb.clear()
            cb.addItem("(all)")
        self._combo_app.blockSignals(False)
        self._combo_ctx.blockSignals(False)
        self._combo_ecu.blockSignals(False)
        self._current_file = ""

    # ──────────────────────────────────────────────────────────────────
    # Loader slots
    # ──────────────────────────────────────────────────────────────────

    @pyqtSlot(float, int)
    def _on_load_progress(self, pct: float, count: int) -> None:
        self._progress.setValue(int(pct))
        self._lbl_file.setText(
            f"{os.path.basename(self._current_file)}  –  loading… {count:,} msgs"
        )

    @pyqtSlot(list)
    def _on_load_finished(self, messages: List[DltMessage]) -> None:
        self._progress.hide()
        self._messages = messages

        # Populate filter combo boxes
        app_ids = sorted({m.app_id for m in messages if m.app_id})
        ctx_ids = sorted({m.ctx_id for m in messages if m.ctx_id})
        ecu_ids = sorted({m.ecu_id for m in messages if m.ecu_id})

        for combo, ids in [
            (self._combo_app, app_ids),
            (self._combo_ctx, ctx_ids),
            (self._combo_ecu, ecu_ids),
        ]:
            combo.blockSignals(True)
            combo.clear()
            combo.addItem("(all)")
            combo.addItems(ids)
            combo.blockSignals(False)

        self._model.set_messages(messages)
        self._analysis.populate(messages)

        errors  = sum(1 for m in messages if m.is_error or m.is_fatal)
        warnings = sum(1 for m in messages if m.is_warning)
        self._lbl_file.setText(os.path.basename(self._current_file))
        self._lbl_errors.setText(
            f"  Errors: {errors:,}  Warnings: {warnings:,}  "
        )
        self._lbl_errors.setStyleSheet(
            f"color: {C_RED};" if errors else f"color: {C_SUBTEXT};"
        )

    @pyqtSlot(str)
    def _on_load_error(self, msg: str) -> None:
        self._progress.hide()
        QMessageBox.critical(self, "Load error", f"Failed to parse DLT file:\n{msg}")

    # ──────────────────────────────────────────────────────────────────
    # Search & filter
    # ──────────────────────────────────────────────────────────────────

    def _on_search_changed(self, *_) -> None:
        self._search_timer.start()

    def _on_filter_changed(self, *_) -> None:
        self._search_timer.start()

    def _do_filter(self) -> None:
        if not self._messages:
            return
        c = self._build_criteria()
        view = apply_filter(self._messages, c)
        self._model.apply_filter(view)

    def _build_criteria(self) -> FilterCriteria:
        c = FilterCriteria()
        c.query          = self._search_bar.text().strip()
        c.regex          = self._chk_regex.isChecked()
        c.case_sensitive = self._chk_case.isChecked()

        checked_levels = {k for k, cb in self._level_checks.items() if cb.isChecked()}
        c.levels = checked_levels

        app = self._combo_app.currentText()
        ctx = self._combo_ctx.currentText()
        ecu = self._combo_ecu.currentText()
        c.app_id = "" if app == "(all)" else app
        c.ctx_id = "" if ctx == "(all)" else ctx
        c.ecu_id = "" if ecu == "(all)" else ecu

        return c

    def _clear_search(self) -> None:
        self._search_bar.clear()

    def _reset_filters(self) -> None:
        for cb in self._level_checks.values():
            cb.blockSignals(True)
            cb.setChecked(False)
            cb.blockSignals(False)
        self._combo_app.setCurrentIndex(0)
        self._combo_ctx.setCurrentIndex(0)
        self._combo_ecu.setCurrentIndex(0)
        self._search_bar.clear()
        self._btn_show_errors.setChecked(False)
        self._btn_show_warnings.setChecked(False)
        self._do_filter()

    def _toggle_errors_only(self, checked: bool) -> None:
        if checked:
            self._btn_show_warnings.blockSignals(True)
            self._btn_show_warnings.setChecked(False)
            self._btn_show_warnings.blockSignals(False)
            for k, cb in self._level_checks.items():
                cb.blockSignals(True)
                cb.setChecked(k in ("ERRO", "FATL"))
                cb.blockSignals(False)
        else:
            for cb in self._level_checks.values():
                cb.blockSignals(True)
                cb.setChecked(False)
                cb.blockSignals(False)
        self._do_filter()

    def _toggle_with_warnings(self, checked: bool) -> None:
        if checked:
            self._btn_show_errors.blockSignals(True)
            self._btn_show_errors.setChecked(False)
            self._btn_show_errors.blockSignals(False)
            for k, cb in self._level_checks.items():
                cb.blockSignals(True)
                cb.setChecked(k in ("ERRO", "FATL", "WARN"))
                cb.blockSignals(False)
        else:
            for cb in self._level_checks.values():
                cb.blockSignals(True)
                cb.setChecked(False)
                cb.blockSignals(False)
        self._do_filter()

    # ──────────────────────────────────────────────────────────────────
    # Navigation
    # ──────────────────────────────────────────────────────────────────

    @pyqtSlot(int)
    def _navigate_to_message(self, msg_index: int) -> None:
        row = self._model.row_for_index(msg_index)
        if row >= 0:
            idx = self._model.index(row, 0)
            self._table.scrollTo(idx, QTableView.ScrollHint.PositionAtCenter)
            self._table.selectRow(row)

    def _on_row_double_clicked(self, index) -> None:
        msg = self._model.message_at_row(index.row())
        if msg:
            self._show_message_detail(msg)

    def _show_message_detail(self, msg: DltMessage) -> None:
        """Show full message payload in a popup."""
        from PyQt6.QtWidgets import QDialog, QTextEdit, QDialogButtonBox
        import time

        dlg = QDialog(self)
        dlg.setWindowTitle(f"Message #{msg.index}")
        dlg.resize(700, 400)
        dlg.setStyleSheet(self.styleSheet())

        layout = QVBoxLayout(dlg)

        info = (
            f"Index:      {msg.index}\n"
            f"Timestamp:  {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(msg.timestamp))}"
            f".{int((msg.timestamp % 1) * 1000):03d}\n"
            f"Rel. time:  {msg.rel_timestamp:.4f} s\n"
            f"ECU:        {msg.ecu_id}\n"
            f"App ID:     {msg.app_id}\n"
            f"Context:    {msg.ctx_id}\n"
            f"Type:       {msg.level_str}  (verbose={msg.is_verbose})\n"
        )
        lbl = QLabel(info)
        lbl.setFont(QFont("SF Mono, Menlo, Consolas, monospace", 11))
        layout.addWidget(lbl)

        txt = QTextEdit()
        txt.setReadOnly(True)
        txt.setPlainText(msg.payload)
        txt.setFont(QFont("SF Mono, Menlo, Consolas, monospace", 11))
        layout.addWidget(txt, 1)

        # Raw hex
        hex_txt = QTextEdit()
        hex_txt.setReadOnly(True)
        hex_txt.setMaximumHeight(80)
        hex_txt.setPlainText(_hexdump(msg.raw_payload))
        hex_txt.setFont(QFont("SF Mono, Menlo, Consolas, monospace", 10))
        layout.addWidget(hex_txt)

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(dlg.reject)
        layout.addWidget(bb)

        dlg.exec()

    # ──────────────────────────────────────────────────────────────────
    # Stats / status bar
    # ──────────────────────────────────────────────────────────────────

    @pyqtSlot(int, int)
    def _on_stats_changed(self, visible: int, total: int) -> None:
        self._lbl_visible.setText(f"  Showing: {visible:,}")
        self._lbl_total.setText(f" / {total:,} messages  ")

    # ──────────────────────────────────────────────────────────────────
    # Toggle panels
    # ──────────────────────────────────────────────────────────────────

    def _toggle_filter_panel(self) -> None:
        self._filter_panel.setVisible(not self._filter_panel.isVisible())

    def _toggle_analysis_panel(self) -> None:
        self._analysis.setVisible(not self._analysis.isVisible())

    # ──────────────────────────────────────────────────────────────────
    # Drag & drop
    # ──────────────────────────────────────────────────────────────────

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        urls = event.mimeData().urls()
        if urls:
            path = urls[0].toLocalFile()
            if path.lower().endswith(".dlt"):
                self._load_file(path)

    # ──────────────────────────────────────────────────────────────────
    # About
    # ──────────────────────────────────────────────────────────────────

    def _show_about(self) -> None:
        QMessageBox.about(
            self, "About dltViewer",
            "<b>dltViewer</b> v1.0<br><br>"
            "Vehicle DCU DLT log analysis tool.<br>"
            "Supports AUTOSAR DLT binary format.<br><br>"
            "Features:<br>"
            "• DLT binary parsing (verbose + non-verbose)<br>"
            "• Real-time search with regex support<br>"
            "• Error/Warning/Level colour coding<br>"
            "• Error pattern detection<br>"
            "• Timeline histogram<br>"
            "• FATAL crash context viewer<br>"
        )


# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────

def _bold_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet("font-size: 10px; font-weight: bold; color: #6C7086; margin-top: 4px;")
    return lbl


def _separator() -> QFrame:
    line = QFrame()
    line.setFrameShape(QFrame.Shape.HLine)
    line.setStyleSheet("background: #45475A; max-height: 1px;")
    return line


def _hexdump(data: bytes, width: int = 16) -> str:
    if not data:
        return "(empty)"
    lines = []
    for i in range(0, min(len(data), 256), width):
        chunk = data[i : i + width]
        hex_part = " ".join(f"{b:02X}" for b in chunk)
        asc_part = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        lines.append(f"{i:04X}  {hex_part:<{width*3}}  {asc_part}")
    if len(data) > 256:
        lines.append(f"… ({len(data)} bytes total)")
    return "\n".join(lines)
