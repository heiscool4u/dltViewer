"""Virtual Qt table model for DLT messages.

Uses a *filtered view* (list of indices into the master list) so that filtering
never copies message objects – it only updates the index list.
"""
from __future__ import annotations

from typing import Any, List, Optional

from PyQt6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    Qt,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QFont

from src.core.dlt_message import DltMessage
from src.ui.styles import C_BG, C_SURFACE, row_bg_color, row_fg_color

# Column definitions
COLUMNS = ["#", "Timestamp", "Rel.Time", "ECU", "App", "Ctx", "Type", "Payload"]
COL_IDX    = 0
COL_TS     = 1
COL_RELTS  = 2
COL_ECU    = 3
COL_APP    = 4
COL_CTX    = 5
COL_TYPE   = 6
COL_PAYLOAD = 7

_MONO_FONT = QFont("SF Mono, Menlo, Consolas, monospace")
_MONO_FONT.setPointSize(11)


class DltTableModel(QAbstractTableModel):
    """Model backed by a flat list; exposes a *filtered* view.

    Attributes
    ----------
    messages     – master list (never mutated after :meth:`set_messages`)
    view_indices – indices into *messages* that pass the current filter
    """

    stats_changed = pyqtSignal(int, int)  # (visible_count, total_count)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._messages: List[DltMessage] = []
        self._view: List[int] = []          # indices into _messages

    # ──────────────────────────────────────────────────────────────────
    # Data management
    # ──────────────────────────────────────────────────────────────────

    def set_messages(self, messages: List[DltMessage]) -> None:
        self.beginResetModel()
        self._messages = messages
        self._view = list(range(len(messages)))
        self.endResetModel()
        self.stats_changed.emit(len(self._view), len(self._messages))

    def apply_filter(self, view_indices: List[int]) -> None:
        self.beginResetModel()
        self._view = view_indices
        self.endResetModel()
        self.stats_changed.emit(len(self._view), len(self._messages))

    def message_at_row(self, row: int) -> Optional[DltMessage]:
        if 0 <= row < len(self._view):
            return self._messages[self._view[row]]
        return None

    def message_by_index(self, idx: int) -> Optional[DltMessage]:
        if 0 <= idx < len(self._messages):
            return self._messages[idx]
        return None

    def row_for_index(self, msg_index: int) -> int:
        """Return table row for a message's global index, or -1."""
        for row, vi in enumerate(self._view):
            if vi == msg_index:
                return row
        return -1

    @property
    def visible_count(self) -> int:
        return len(self._view)

    @property
    def total_count(self) -> int:
        return len(self._messages)

    # ──────────────────────────────────────────────────────────────────
    # QAbstractTableModel interface
    # ──────────────────────────────────────────────────────────────────

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(self._view) if not parent.isValid() else 0

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(COLUMNS) if not parent.isValid() else 0

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if orientation == Qt.Orientation.Horizontal:
            if role == Qt.ItemDataRole.DisplayRole:
                return COLUMNS[section]
            if role == Qt.ItemDataRole.TextAlignmentRole:
                return Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        row = index.row()
        col = index.column()
        msg = self.message_at_row(row)
        if msg is None:
            return None

        if role == Qt.ItemDataRole.DisplayRole:
            return self._cell_text(msg, col)

        if role == Qt.ItemDataRole.ForegroundRole:
            return row_fg_color(msg.level_str)

        if role == Qt.ItemDataRole.BackgroundRole:
            color = row_bg_color(msg.level_str)
            return color  # None → default

        if role == Qt.ItemDataRole.FontRole:
            return _MONO_FONT

        if role == Qt.ItemDataRole.TextAlignmentRole:
            if col == COL_IDX:
                return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            return Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter

        if role == Qt.ItemDataRole.UserRole:
            return msg  # full message object

        return None

    # ──────────────────────────────────────────────────────────────────

    @staticmethod
    def _cell_text(msg: DltMessage, col: int) -> str:
        if col == COL_IDX:
            return str(msg.index)
        if col == COL_TS:
            return _fmt_ts(msg.timestamp)
        if col == COL_RELTS:
            return f"{msg.rel_timestamp:.4f}"
        if col == COL_ECU:
            return msg.ecu_id
        if col == COL_APP:
            return msg.app_id
        if col == COL_CTX:
            return msg.ctx_id
        if col == COL_TYPE:
            return msg.level_str
        if col == COL_PAYLOAD:
            return msg.payload
        return ""


def _fmt_ts(ts: float) -> str:
    """Format absolute timestamp as HH:MM:SS.mmm."""
    if ts <= 0:
        return "00:00:00.000"
    import time
    lt = time.localtime(ts)
    ms = int((ts - int(ts)) * 1000)
    return f"{lt.tm_hour:02d}:{lt.tm_min:02d}:{lt.tm_sec:02d}.{ms:03d}"
