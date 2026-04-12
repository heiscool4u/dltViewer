#!/bin/bash
# Build a standalone dltViewer.app for macOS using PyInstaller.
# Run this script on a Mac after installing requirements.
#
# Prerequisites:
#   pip install pyinstaller PyQt6
#
# Output:
#   dist/dltViewer.app

set -e

echo "Building dltViewer.app..."

pyinstaller \
    --name "dltViewer" \
    --windowed \
    --onefile \
    --icon "" \
    --add-data "src:src" \
    --hidden-import "PyQt6.QtCore" \
    --hidden-import "PyQt6.QtGui" \
    --hidden-import "PyQt6.QtWidgets" \
    main.py

echo ""
echo "Done! App is at: dist/dltViewer"
echo "To run:  open dist/dltViewer  (or double-click in Finder)"
