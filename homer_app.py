"""Unified HOMER app: MARS, PLUTO and the PDF manager in one window.

Run: uv run python homer_app.py
"""

import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from homer.shell import HomerWindow
from homer.theme import apply_theme
from mars_assessment import _resource_path


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("HOMER Assessment")
    app.setWindowIcon(QIcon(_resource_path("mars_icon.png")))
    apply_theme(app)
    window = HomerWindow()
    window.showMaximized()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
