"""Look of the unified app.

The base stylesheet and palette are the ones PLUTO's own GUI uses, so its
screens look as they always have and MARS and the PDF manager match them.
"""

from PySide6 import QtGui, QtWidgets

BASE_STYLESHEET = """
QWidget {
    background-color: #f4f6f8;
    color: #202124;
    font-family: "Segoe UI", "Bahnschrift Light";
    font-size: 10pt;
}
QGroupBox {
    border: 1px solid #d0d4d9;
    border-radius: 8px;
    margin-top: 10px;
    padding: 8px 6px 6px 6px;
    background-color: #ffffff;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 4px;
    color: #5f6368;
    font-weight: 600;
}
QPushButton {
    background-color: #ffffff;
    border: 1px solid #c4c9cf;
    border-radius: 6px;
    padding: 5px 12px;
}
QPushButton:hover {
    background-color: #eef2f7;
    border-color: #9aa4b2;
}
QPushButton:pressed {
    background-color: #e2e8f0;
}
QPushButton:disabled {
    color: #9aa0a6;
    background-color: #f1f3f4;
    border-color: #e3e6ea;
}
/* Primary / accent action button. Set objectName("btnPrimary"). */
QPushButton#btnPrimary {
    background-color: #2563eb;
    color: #ffffff;
    border: 1px solid #1d4ed8;
    font-weight: 600;
    padding: 6px 16px;
}
QPushButton#btnPrimary:hover {
    background-color: #1d4ed8;
    border-color: #1e40af;
}
QPushButton#btnPrimary:pressed {
    background-color: #1e40af;
}
QPushButton#btnPrimary:disabled {
    background-color: #b9c5e6;
    color: #eef2ff;
    border-color: #b9c5e6;
}
/* Leave the QComboBox frame, drop-down arrow and popup to the Fusion style so
   they always render. Styling the combobox border/::drop-down in QSS suppresses
   the native arrow and the popup list (the "invisible picker" bug). We only tidy
   the editable inner line edit and give the popup nicer selection colours. */
QComboBox {
    min-height: 22px;
    padding: 2px 6px;
}
QComboBox QLineEdit {
    border: none;
    background: transparent;
    padding: 0 2px;
}
QComboBox QAbstractItemView {
    background-color: #ffffff;
    border: 1px solid #c4c9cf;
    selection-background-color: #2563eb;
    selection-color: #ffffff;
    outline: 0;
    padding: 2px;
}
QLineEdit {
    background-color: #ffffff;
    border: 1px solid #c4c9cf;
    border-radius: 6px;
    padding: 4px 8px;
    selection-background-color: #2563eb;
    selection-color: #ffffff;
}
QLineEdit:focus {
    border-color: #2563eb;
}
QLineEdit:disabled {
    background-color: #f1f3f4;
    color: #9aa0a6;
}
QRadioButton {
    spacing: 8px;
    padding: 2px 12px 2px 2px;
    background: transparent;
}
QRadioButton::indicator {
    width: 16px;
    height: 16px;
}
QRadioButton::indicator:unchecked {
    border: 1px solid #c4c9cf;
    border-radius: 9px;
    background: #ffffff;
}
/* The checked indicator keeps the same 18px outer box as the unchecked one
   (8px content + 2x5px border), so border-radius: 9px still draws a circle.
   Leaving it at 16px content makes a 26px box that renders as a blue square. */
QRadioButton::indicator:checked {
    width: 8px;
    height: 8px;
    border: 5px solid #2563eb;
    border-radius: 9px;
    background: #ffffff;
}
QLabel {
    background: transparent;
}
/* Window header / subtitle helpers (set objectName). */
QLabel#lblTitle {
    font-size: 15pt;
    font-weight: 600;
    color: #1f2937;
}
QLabel#lblSubtitle {
    color: #6b7280;
}
QLabel#lblHint {
    color: #2563eb;
}
QFrame#hsep {
    background-color: #e5e7eb;
    max-height: 1px;
    min-height: 1px;
    border: none;
}
QTableView {
    border: 1px solid #d0d4d9;
    border-radius: 6px;
    background-color: #ffffff;
    gridline-color: #e8eaed;
    alternate-background-color: #f7f9fb;
    selection-background-color: #dbe6fe;
    selection-color: #1f2937;
}
QHeaderView::section {
    background-color: #eceff1;
    border: none;
    border-right: 1px solid #e0e3e7;
    border-bottom: 1px solid #d0d4d9;
    padding: 4px 6px;
    color: #3c4043;
    font-weight: 600;
}
QStatusBar {
    background-color: #eceff1;
    color: #3c4043;
    border-top: 1px solid #d8dce0;
}
QToolTip {
    background-color: #1f2937;
    color: #ffffff;
    border: none;
    padding: 4px 6px;
    border-radius: 4px;
}
"""

SHELL_STYLESHEET = """
QWidget#sidebar {
    background-color: #1f2937;
}
QWidget#sidebar QLabel {
    color: #cbd5e1;
}
QLabel#brand {
    color: #ffffff;
    font-size: 16pt;
    font-weight: 700;
}
QPushButton#navButton {
    background-color: transparent;
    color: #e5e7eb;
    border: none;
    border-radius: 8px;
    padding: 10px 14px;
    font-size: 11pt;
    text-align: left;
}
QPushButton#navButton:hover {
    background-color: #374151;
}
QPushButton#navButton:checked {
    background-color: #2563eb;
    color: #ffffff;
    font-weight: 600;
}
QWidget#patientBar, QWidget#toolHeader {
    background-color: #ffffff;
    border-bottom: 1px solid #d8dce0;
}
QLabel#toolTitle {
    font-weight: 600;
}
QWidget#patientBar QComboBox:disabled {
    color: #9aa0a6;
}
QLabel#lockHint {
    color: #b45309;
}
"""


def _build_palette() -> QtGui.QPalette:
    """Light clinical palette. Drives the Fusion style so every native control
    (combobox arrows, popups, scrollbars, spin boxes) renders consistently
    without per-widget stylesheet hacks."""
    c = QtGui.QColor
    pal = QtGui.QPalette()
    pal.setColor(QtGui.QPalette.Window, c("#f4f6f8"))
    pal.setColor(QtGui.QPalette.WindowText, c("#202124"))
    pal.setColor(QtGui.QPalette.Base, c("#ffffff"))
    pal.setColor(QtGui.QPalette.AlternateBase, c("#f7f9fb"))
    pal.setColor(QtGui.QPalette.Text, c("#202124"))
    pal.setColor(QtGui.QPalette.Button, c("#ffffff"))
    pal.setColor(QtGui.QPalette.ButtonText, c("#202124"))
    pal.setColor(QtGui.QPalette.Highlight, c("#2563eb"))
    pal.setColor(QtGui.QPalette.HighlightedText, c("#ffffff"))
    pal.setColor(QtGui.QPalette.ToolTipBase, c("#1f2937"))
    pal.setColor(QtGui.QPalette.ToolTipText, c("#ffffff"))
    pal.setColor(QtGui.QPalette.PlaceholderText, c("#9aa0a6"))
    for _role in (QtGui.QPalette.Text, QtGui.QPalette.ButtonText,
                  QtGui.QPalette.WindowText):
        pal.setColor(QtGui.QPalette.Disabled, _role, c("#9aa0a6"))
    return pal


def apply_theme(app: QtWidgets.QApplication) -> None:
    """Style the whole application."""
    app.setStyle("Fusion")
    app.setPalette(_build_palette())
    app.setStyleSheet(BASE_STYLESHEET + SHELL_STYLESHEET)
