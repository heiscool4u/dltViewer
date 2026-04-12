"""Analysis panel – tabbed widget shown at the bottom of the main window.

Tabs:
  1. Summary    – top-level statistics (level counts, top apps, errors per app)
  2. Patterns   – recurring error patterns
  3. Timeline   – error/warning histogram (custom QPainter)
  4. Crashes    – FATAL message contexts
"""
from __future__ import annotations

import math
from typing import List

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen, QFont, QBrush
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.analyzer.error_detector import (
    CrashSequence,
    ErrorPattern,
    TimelineBucket,
    build_timeline,
    detect_patterns,
    find_crash_sequences,
)
from src.analyzer.statistics import DltStatistics, compute
from src.core.dlt_message import DltMessage
from src.ui.styles import (
    C_ACCENT,
    C_BG,
    C_BLUE,
    C_GREEN,
    C_MAROON,
    C_ORANGE,
    C_RED,
    C_SUBTEXT,
    C_SURFACE,
    C_SURFACE2,
    C_TEXT,
    C_TEAL,
    C_YELLOW,
)


# ──────────────────────────────────────────────────────────────────────────────
# Timeline widget (custom paint)
# ──────────────────────────────────────────────────────────────────────────────

class TimelineWidget(QWidget):
    """Draws a stacked bar chart of errors/warnings over time."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._buckets: List[TimelineBucket] = []
        self.setMinimumHeight(120)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def set_buckets(self, buckets: List[TimelineBucket]) -> None:
        self._buckets = buckets
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        margin_l, margin_r, margin_t, margin_b = 8, 8, 12, 24

        painter.fillRect(0, 0, w, h, QColor(C_SURFACE))

        buckets = self._buckets
        if not buckets:
            painter.setPen(QColor(C_SUBTEXT))
            painter.drawText(0, 0, w, h, Qt.AlignmentFlag.AlignCenter, "No data")
            return

        max_total = max((b.total for b in buckets), default=1) or 1
        n = len(buckets)
        plot_w = w - margin_l - margin_r
        plot_h = h - margin_t - margin_b
        bar_w = max(1, plot_w / n - 1)

        for i, b in enumerate(buckets):
            x = margin_l + i * (plot_w / n)
            # Draw stacked bars: fatals on top, then errors, then warnings
            used_h = 0.0
            for count, color in [
                (b.warnings, QColor(C_YELLOW)),
                (b.errors,   QColor(C_RED)),
                (b.fatals,   QColor(C_MAROON)),
            ]:
                if count == 0:
                    continue
                bh = plot_h * count / max_total
                y = margin_t + plot_h - used_h - bh
                painter.fillRect(int(x), int(y), max(1, int(bar_w)), int(bh) + 1, color)
                used_h += bh

        # X axis line
        painter.setPen(QPen(QColor(C_SURFACE2), 1))
        painter.drawLine(margin_l, h - margin_b, w - margin_r, h - margin_b)

        # Time labels (first and last)
        painter.setPen(QColor(C_SUBTEXT))
        small_font = QFont()
        small_font.setPointSize(9)
        painter.setFont(small_font)
        if buckets[0].t_start > 0:
            import time
            def _fmt(ts: float) -> str:
                lt = time.localtime(ts)
                return f"{lt.tm_hour:02d}:{lt.tm_min:02d}:{lt.tm_sec:02d}"
            painter.drawText(margin_l, h - margin_b + 4, w // 2, margin_b,
                             Qt.AlignmentFlag.AlignLeft, _fmt(buckets[0].t_start))
            painter.drawText(w // 2, h - margin_b + 4, w // 2 - margin_r, margin_b,
                             Qt.AlignmentFlag.AlignRight, _fmt(buckets[-1].t_end))


# ──────────────────────────────────────────────────────────────────────────────
# Analysis panel
# ──────────────────────────────────────────────────────────────────────────────

class AnalysisPanel(QTabWidget):
    """Tabbed panel populated after a DLT file is loaded."""

    # Emitted when user double-clicks a message link; carries global msg index
    navigate_to = pyqtSignal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(160)

        self._tab_summary  = self._make_scroll_tab("Summary")
        self._tab_patterns = self._make_scroll_tab("Patterns")
        self._tab_timeline = self._build_timeline_tab()
        self._tab_crashes  = self._make_scroll_tab("Crashes")

    # ──────────────────────────────────────────────────────────────────
    # Public
    # ──────────────────────────────────────────────────────────────────

    def populate(self, messages: List[DltMessage]) -> None:
        stats    = compute(messages)
        patterns = detect_patterns(messages)
        buckets  = build_timeline(messages, num_buckets=80)
        crashes  = find_crash_sequences(messages)

        self._fill_summary(stats)
        self._fill_patterns(patterns)
        self._fill_timeline(buckets)
        self._fill_crashes(crashes)

    def clear(self) -> None:
        for tab in (self._tab_summary, self._tab_patterns, self._tab_crashes):
            # clear content widget's layout
            layout = tab.layout()
            if layout:
                while layout.count():
                    item = layout.takeAt(0)
                    if item.widget():
                        item.widget().deleteLater()
        self._timeline_widget.set_buckets([])

    # ──────────────────────────────────────────────────────────────────
    # Tab builders
    # ──────────────────────────────────────────────────────────────────

    def _make_scroll_tab(self, title: str) -> QWidget:
        """A scrollable content widget in a tab."""
        container = QScrollArea()
        container.setWidgetResizable(True)
        container.setFrameShape(container.Shape.NoFrame)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(6)

        container.setWidget(content)
        self.addTab(container, title)
        # Return content widget (where we add labels / trees)
        return content

    def _build_timeline_tab(self) -> QWidget:
        widget = QWidget()
        vbox = QVBoxLayout(widget)
        vbox.setContentsMargins(8, 8, 8, 8)
        vbox.setSpacing(4)

        lbl = QLabel("Error / Warning distribution over time")
        lbl.setObjectName("sectionTitle")
        vbox.addWidget(lbl)

        self._timeline_widget = TimelineWidget()
        vbox.addWidget(self._timeline_widget, 1)

        legend = QHBoxLayout()
        for color, label in [(C_YELLOW, "Warning"), (C_RED, "Error"), (C_MAROON, "Fatal")]:
            dot = QLabel("■")
            dot.setStyleSheet(f"color: {color}; font-size: 14px;")
            txt = QLabel(label)
            legend.addWidget(dot)
            legend.addWidget(txt)
        legend.addStretch()
        vbox.addLayout(legend)

        self.addTab(widget, "Timeline")
        return widget

    # ──────────────────────────────────────────────────────────────────
    # Fill methods
    # ──────────────────────────────────────────────────────────────────

    def _fill_summary(self, stats: DltStatistics) -> None:
        layout = self._tab_summary.layout()
        _clear_layout(layout)

        total_secs = stats.duration
        if total_secs >= 60:
            dur_str = f"{int(total_secs // 60)}m {int(total_secs % 60)}s"
        else:
            dur_str = f"{total_secs:.1f}s"

        # Overview row
        row = _hbox([
            _stat_badge("Total", str(stats.total), C_BLUE),
            _stat_badge("Errors", str(sum(stats.by_level.get(k, 0) for k in ("ERRO", "FATL"))), C_RED),
            _stat_badge("Warnings", str(stats.by_level.get("WARN", 0)), C_YELLOW),
            _stat_badge("Duration", dur_str, C_TEAL),
        ])
        layout.addLayout(row)

        # Level breakdown tree
        layout.addWidget(_section_label("Log Level Breakdown"))
        tree = _make_tree(["Level", "Count", "% of total"])
        for level, count in sorted(stats.by_level.items(), key=lambda x: -x[1]):
            pct = 100.0 * count / stats.total if stats.total else 0
            item = QTreeWidgetItem([level, str(count), f"{pct:.1f}%"])
            _color_level_item(item, level)
            tree.addTopLevelItem(item)
        layout.addWidget(tree)

        # Top apps with errors
        if stats.errors_by_app:
            layout.addWidget(_section_label("Errors by Application"))
            tree2 = _make_tree(["App ID", "Errors", "Warnings"])
            for app, err_cnt in list(stats.errors_by_app.items())[:20]:
                warn_cnt = stats.warnings_by_app.get(app, 0)
                item = QTreeWidgetItem([app, str(err_cnt), str(warn_cnt)])
                item.setForeground(1, QColor(C_RED))
                item.setForeground(2, QColor(C_YELLOW))
                tree2.addTopLevelItem(item)
            layout.addWidget(tree2)

        # Top app/ctx pairs
        if stats.by_app_ctx:
            layout.addWidget(_section_label("Top App / Context Pairs"))
            tree3 = _make_tree(["App ID", "Ctx ID", "Messages"])
            for (app, ctx), cnt in list(stats.by_app_ctx.items())[:20]:
                tree3.addTopLevelItem(QTreeWidgetItem([app, ctx, str(cnt)]))
            layout.addWidget(tree3)

        layout.addStretch()

    def _fill_patterns(self, patterns: List[ErrorPattern]) -> None:
        layout = self._tab_patterns.layout()
        _clear_layout(layout)

        if not patterns:
            layout.addWidget(QLabel("No recurring error patterns detected."))
            layout.addStretch()
            return

        layout.addWidget(_section_label(f"{len(patterns)} recurring error pattern(s) detected"))
        tree = _make_tree(["Signature", "Count", "Level", "App IDs", "First seen"])
        tree.setColumnWidth(0, 380)
        for p in patterns:
            apps = ", ".join(p.app_ids[:3]) + ("…" if len(p.app_ids) > 3 else "")
            import time
            first = time.strftime("%H:%M:%S", time.localtime(p.first_ts)) if p.first_ts else ""
            item = QTreeWidgetItem([p.signature[:100], str(p.count), p.level, apps, first])
            color = {"FATAL": C_MAROON, "ERROR": C_RED, "WARN": C_YELLOW}.get(p.level, C_TEXT)
            item.setForeground(2, QColor(color))
            # Store sample indices for navigation
            item.setData(0, Qt.ItemDataRole.UserRole, p.sample_indices)
            tree.addTopLevelItem(item)

        def _on_double_click(item, _col):
            indices = item.data(0, Qt.ItemDataRole.UserRole)
            if indices:
                self.navigate_to.emit(indices[0])

        tree.itemDoubleClicked.connect(_on_double_click)
        layout.addWidget(tree)
        layout.addWidget(QLabel("Double-click a pattern to jump to first occurrence."))
        layout.addStretch()

    def _fill_timeline(self, buckets: List[TimelineBucket]) -> None:
        self._timeline_widget.set_buckets(buckets)

    def _fill_crashes(self, crashes: List[CrashSequence]) -> None:
        layout = self._tab_crashes.layout()
        _clear_layout(layout)

        if not crashes:
            layout.addWidget(QLabel("No FATAL messages found."))
            layout.addStretch()
            return

        layout.addWidget(_section_label(f"{len(crashes)} FATAL event(s) detected"))

        for cs in crashes[:50]:
            import time
            ts_str = time.strftime("%H:%M:%S", time.localtime(cs.fatal_ts)) if cs.fatal_ts else ""
            hdr = QLabel(f"[{ts_str}]  {cs.app_id}  {cs.fatal_msg[:120]}")
            hdr.setStyleSheet(f"color: {C_MAROON}; font-weight: bold;")
            hdr.setWordWrap(True)
            layout.addWidget(hdr)

            ctx_label = QLabel(f"  Context: msgs {cs.preceding[:3]}…  +  {cs.following[:3]}…")
            ctx_label.setStyleSheet(f"color: {C_SUBTEXT}; margin-left: 16px;")
            layout.addWidget(ctx_label)

        layout.addStretch()


# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────

def _clear_layout(layout) -> None:
    if layout is None:
        return
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().deleteLater()
        elif item.layout():
            _clear_layout(item.layout())


def _section_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("sectionTitle")
    return lbl


def _stat_badge(title: str, value: str, color: str) -> QWidget:
    w = QWidget()
    w.setStyleSheet(f"background: {C_SURFACE}; border-radius: 6px;")
    v = QVBoxLayout(w)
    v.setContentsMargins(12, 6, 12, 6)
    v.setSpacing(2)
    val_lbl = QLabel(value)
    val_lbl.setStyleSheet(f"color: {color}; font-size: 20px; font-weight: bold;")
    val_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    ttl_lbl = QLabel(title)
    ttl_lbl.setStyleSheet(f"color: {C_SUBTEXT}; font-size: 11px;")
    ttl_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    v.addWidget(val_lbl)
    v.addWidget(ttl_lbl)
    return w


def _hbox(widgets) -> QHBoxLayout:
    layout = QHBoxLayout()
    layout.setSpacing(8)
    for w in widgets:
        if isinstance(w, QWidget):
            layout.addWidget(w)
        else:
            layout.addLayout(w)
    layout.addStretch()
    return layout


def _make_tree(headers: List[str]) -> QTreeWidget:
    tree = QTreeWidget()
    tree.setHeaderLabels(headers)
    tree.setRootIsDecorated(False)
    tree.setAlternatingRowColors(True)
    tree.setSortingEnabled(True)
    tree.setMaximumHeight(200)
    return tree


def _color_level_item(item: QTreeWidgetItem, level: str) -> None:
    color = {
        "FATL": C_MAROON, "ERRO": C_RED, "WARN": C_YELLOW,
        "INFO": C_TEXT,   "DEBG": C_TEAL, "VERB": C_SUBTEXT,
    }.get(level, C_TEXT)
    item.setForeground(0, QColor(color))
    item.setForeground(1, QColor(color))
