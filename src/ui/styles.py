"""Dark theme colour palette and Qt stylesheet for dltViewer."""
from __future__ import annotations

from PyQt6.QtGui import QColor

# ──────────────────────────────────────────────────────────────────────────────
# Colour constants (usable from Python code)
# ──────────────────────────────────────────────────────────────────────────────

C_BG          = "#1E1E2E"    # main background (catppuccin mocha base)
C_SURFACE     = "#313244"    # panel / table background
C_SURFACE2    = "#45475A"    # alternating row / border
C_TEXT        = "#CDD6F4"    # primary text
C_SUBTEXT     = "#BAC2DE"    # secondary text
C_BLUE        = "#89B4FA"    # info / links
C_GREEN       = "#A6E3A1"    # success
C_YELLOW      = "#F9E2AF"    # warning
C_ORANGE      = "#FAB387"    # peach / warning accent
C_RED         = "#F38BA8"    # error
C_MAROON      = "#EBA0AC"    # fatal (slightly lighter red)
C_TEAL        = "#94E2D5"    # debug / verbose
C_ACCENT      = "#CBA6F7"    # selection / highlight
C_SEARCH_HL   = "#F9E2AF"    # search highlight background
C_FATAL_BG    = "#3D1A28"    # row background for FATAL
C_ERROR_BG    = "#2E1E2C"    # row background for ERROR
C_WARN_BG     = "#2E2A1E"    # row background for WARN


def row_bg_color(level_str: str) -> QColor | None:
    """Return QColor for a log-level row tint, or None for default."""
    if level_str in ("FATL",):
        return QColor(C_FATAL_BG)
    if level_str in ("ERRO",):
        return QColor(C_ERROR_BG)
    if level_str in ("WARN",):
        return QColor(C_WARN_BG)
    return None


def row_fg_color(level_str: str) -> QColor:
    """Return QColor for log-level text colour."""
    return {
        "FATL": QColor(C_MAROON),
        "ERRO": QColor(C_RED),
        "WARN": QColor(C_YELLOW),
        "INFO": QColor(C_TEXT),
        "DEBG": QColor(C_TEAL),
        "VERB": QColor(C_SUBTEXT),
        "DFLT": QColor(C_SUBTEXT),
        "TRCE": QColor(C_BLUE),
        "NWTC": QColor(C_BLUE),
        "CTRL": QColor(C_BLUE),
    }.get(level_str, QColor(C_TEXT))


# ──────────────────────────────────────────────────────────────────────────────
# Qt stylesheet
# ──────────────────────────────────────────────────────────────────────────────

APP_STYLESHEET = f"""
/* ── Global ── */
QWidget {{
    background-color: {C_BG};
    color: {C_TEXT};
    font-family: "SF Mono", "Menlo", "Monaco", "Consolas", monospace;
    font-size: 12px;
}}

/* ── Main window ── */
QMainWindow {{
    background-color: {C_BG};
}}

/* ── Menu bar ── */
QMenuBar {{
    background-color: {C_SURFACE};
    color: {C_TEXT};
    border-bottom: 1px solid {C_SURFACE2};
}}
QMenuBar::item:selected {{
    background-color: {C_ACCENT};
    color: {C_BG};
}}
QMenu {{
    background-color: {C_SURFACE};
    border: 1px solid {C_SURFACE2};
}}
QMenu::item:selected {{
    background-color: {C_ACCENT};
    color: {C_BG};
}}

/* ── Toolbar ── */
QToolBar {{
    background-color: {C_SURFACE};
    border-bottom: 1px solid {C_SURFACE2};
    spacing: 6px;
    padding: 4px 8px;
}}
QToolButton {{
    color: {C_TEXT};
    background: transparent;
    border: none;
    padding: 4px 8px;
    border-radius: 4px;
}}
QToolButton:hover {{
    background-color: {C_SURFACE2};
}}
QToolButton:pressed {{
    background-color: {C_ACCENT};
    color: {C_BG};
}}

/* ── Search bar ── */
QLineEdit#searchBar {{
    background-color: {C_SURFACE};
    color: {C_TEXT};
    border: 1px solid {C_SURFACE2};
    border-radius: 6px;
    padding: 5px 10px;
    min-width: 280px;
    font-size: 13px;
}}
QLineEdit#searchBar:focus {{
    border-color: {C_ACCENT};
}}

/* ── Table ── */
QTableView {{
    background-color: {C_SURFACE};
    alternate-background-color: {C_BG};
    gridline-color: {C_SURFACE2};
    border: none;
    selection-background-color: {C_ACCENT};
    selection-color: {C_BG};
}}
QTableView QTableCornerButton::section {{
    background-color: {C_SURFACE};
    border: 1px solid {C_SURFACE2};
}}
QHeaderView::section {{
    background-color: {C_SURFACE2};
    color: {C_TEXT};
    border: none;
    border-right: 1px solid {C_BG};
    padding: 4px 8px;
    font-weight: bold;
}}
QHeaderView::section:first {{
    border-top-left-radius: 0px;
}}

/* ── Scrollbars ── */
QScrollBar:vertical {{
    background: {C_BG};
    width: 10px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background: {C_SURFACE2};
    border-radius: 4px;
    min-height: 20px;
}}
QScrollBar::handle:vertical:hover {{
    background: {C_ACCENT};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollBar:horizontal {{
    background: {C_BG};
    height: 10px;
}}
QScrollBar::handle:horizontal {{
    background: {C_SURFACE2};
    border-radius: 4px;
    min-width: 20px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {C_ACCENT};
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
}}

/* ── Status bar ── */
QStatusBar {{
    background-color: {C_SURFACE};
    color: {C_SUBTEXT};
    border-top: 1px solid {C_SURFACE2};
    font-size: 11px;
    padding: 2px 8px;
}}

/* ── Tab widget ── */
QTabWidget::pane {{
    border: none;
    background-color: {C_BG};
}}
QTabBar::tab {{
    background-color: {C_SURFACE};
    color: {C_SUBTEXT};
    padding: 6px 16px;
    border: none;
    border-right: 1px solid {C_BG};
}}
QTabBar::tab:selected {{
    background-color: {C_BG};
    color: {C_TEXT};
    border-bottom: 2px solid {C_ACCENT};
}}
QTabBar::tab:hover:!selected {{
    color: {C_TEXT};
}}

/* ── Progress bar ── */
QProgressBar {{
    background-color: {C_SURFACE};
    border: 1px solid {C_SURFACE2};
    border-radius: 4px;
    text-align: center;
    color: {C_TEXT};
    height: 14px;
}}
QProgressBar::chunk {{
    background-color: {C_ACCENT};
    border-radius: 3px;
}}

/* ── Labels ── */
QLabel {{
    color: {C_TEXT};
}}
QLabel#sectionTitle {{
    font-size: 13px;
    font-weight: bold;
    color: {C_ACCENT};
    margin-top: 4px;
}}

/* ── Combo box ── */
QComboBox {{
    background-color: {C_SURFACE};
    color: {C_TEXT};
    border: 1px solid {C_SURFACE2};
    border-radius: 4px;
    padding: 3px 8px;
}}
QComboBox QAbstractItemView {{
    background-color: {C_SURFACE};
    selection-background-color: {C_ACCENT};
    selection-color: {C_BG};
    border: 1px solid {C_SURFACE2};
}}
QComboBox::drop-down {{
    border: none;
}}
QComboBox::down-arrow {{
    image: none;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 6px solid {C_TEXT};
    margin-right: 8px;
}}

/* ── Check box ── */
QCheckBox {{
    spacing: 6px;
    color: {C_TEXT};
}}
QCheckBox::indicator {{
    width: 14px;
    height: 14px;
    border: 1px solid {C_SURFACE2};
    border-radius: 3px;
    background: {C_SURFACE};
}}
QCheckBox::indicator:checked {{
    background: {C_ACCENT};
    border-color: {C_ACCENT};
}}

/* ── Splitter ── */
QSplitter::handle {{
    background-color: {C_SURFACE2};
}}
QSplitter::handle:horizontal {{
    width: 3px;
}}
QSplitter::handle:vertical {{
    height: 3px;
}}

/* ── Dock / panel frames ── */
QFrame#filterPanel {{
    background-color: {C_SURFACE};
    border-right: 1px solid {C_SURFACE2};
}}
QFrame#analysisPanel {{
    background-color: {C_BG};
}}

/* ── Tree view (used in analysis) ── */
QTreeWidget {{
    background-color: {C_SURFACE};
    alternate-background-color: {C_BG};
    border: none;
    color: {C_TEXT};
}}
QTreeWidget::item:selected {{
    background-color: {C_ACCENT};
    color: {C_BG};
}}
QTreeWidget QHeaderView::section {{
    background-color: {C_SURFACE2};
    color: {C_TEXT};
    border: none;
    padding: 4px 8px;
    font-weight: bold;
}}
"""
