"""Background file loader using QThread so the UI stays responsive."""
from __future__ import annotations

from PyQt6.QtCore import QThread, pyqtSignal

from .dlt_parser import DltParser
from .dlt_message import DltMessage
from typing import List


class DltLoaderThread(QThread):
    """Parses a DLT file in a worker thread.

    Signals
    -------
    progress(pct, count)   – emitted every 1 000 messages
    finished(messages)     – emitted when parsing is complete
    error(message)         – emitted on exception
    """

    progress: pyqtSignal = pyqtSignal(float, int)
    finished: pyqtSignal = pyqtSignal(list)
    error: pyqtSignal    = pyqtSignal(str)

    def __init__(self, filepath: str, parent=None) -> None:
        super().__init__(parent)
        self._filepath = filepath

    # ------------------------------------------------------------------
    def run(self) -> None:
        try:
            parser = DltParser()
            messages: List[DltMessage] = parser.parse_file(
                self._filepath,
                progress_cb=lambda pct, cnt: self.progress.emit(pct, cnt),
            )
            self.finished.emit(messages)
        except Exception as exc:  # noqa: BLE001
            self.error.emit(str(exc))
