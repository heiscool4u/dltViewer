#!/usr/bin/env python3
"""dltViewer – Vehicle DCU DLT log analysis tool.

Usage
-----
    python main.py [file.dlt]
"""
import sys
import os

# Ensure the project root is on sys.path so "src.*" imports work
sys.path.insert(0, os.path.dirname(__file__))

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon

from src.ui.main_window import MainWindow


def main() -> None:
    # High-DPI support (Qt6 handles this automatically, but be explicit)
    app = QApplication(sys.argv)
    app.setApplicationName("dltViewer")
    app.setOrganizationName("dltViewer")
    app.setApplicationVersion("1.0.0")

    # Mac: accept native menu bar
    app.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeMenuBar, False)

    window = MainWindow()
    window.setAcceptDrops(True)
    window.show()

    # If a file was passed on the command line, open it directly
    if len(sys.argv) > 1:
        path = sys.argv[1]
        if os.path.isfile(path):
            window._load_file(path)
        else:
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.warning(window, "File not found", f"Cannot open: {path}")

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
