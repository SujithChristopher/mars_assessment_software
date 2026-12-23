"""Adapters that let each existing app run as a page of the unified window.

Every tool wraps the app's own main window unchanged and answers the same few
questions for the shell: is a robot connected, is a session open, and how to
fill in the patient. A tool builds its window the first time it is opened, so
starting the app does not touch the other two.
"""

import json
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QMessageBox,
                               QPushButton, QStackedWidget, QVBoxLayout,
                               QWidget)
from serial.tools import list_ports

from homer.patient import Patient

REPO_ROOT = Path(__file__).resolve().parent.parent


class Tool(QWidget):
    """One page of the unified window."""

    name = ""
    subtitle = ""

    # A session was started from inside the tool, for this patient.
    session_started = Signal(object)        # Patient
    # has_session() or is_connected() may have a new answer.
    state_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.window_widget = None
        self._patient = Patient()
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)

    def open(self) -> None:
        """Called each time the operator switches to this tool."""
        raise NotImplementedError

    def is_connected(self) -> bool:
        """True while this tool holds a robot's serial port."""
        return False

    def has_session(self) -> bool:
        """True while a patient's session is open in this tool."""
        return False

    def disconnect_robot(self) -> None:
        """Release the robot. Only called while is_connected()."""

    def set_patient(self, patient: Patient) -> None:
        """Fill in the tool's own form. Never touches a session that is open."""
        self._patient = patient
        if self.window_widget is not None and not self.has_session():
            self._fill_form(patient)

    def close_window(self) -> None:
        """Shut the wrapped window down and drop it. open() builds a new one."""
        if self.window_widget is None:
            return
        # The apps stop their threads and serial ports in closeEvent.
        self.window_widget.close()
        self.window_widget.setParent(None)
        self.window_widget.deleteLater()
        self.window_widget = None
        self.state_changed.emit()

    def _fill_form(self, patient: Patient) -> None:
        raise NotImplementedError


class MarsTool(Tool):
    name = "MARS"
    subtitle = "Arm assessment"

    def __init__(self, parent=None):
        super().__init__(parent)
        # The launcher only names the patient in its title bar, which an
        # embedded window does not have.
        self.title_label = QLabel()
        self.title_label.setObjectName("toolTitle")
        header = QWidget()
        header.setObjectName("toolHeader")
        row = QHBoxLayout(header)
        row.setContentsMargins(16, 8, 16, 8)
        row.addWidget(self.title_label)
        self._layout.addWidget(header)

    def open(self) -> None:
        if self.window_widget is not None:
            return
        from mars_assessment import MarsAssessmentLauncher

        window = MarsAssessmentLauncher()
        window.setWindowFlags(Qt.WindowType.Widget)
        window.windowTitleChanged.connect(self.title_label.setText)
        window.entry_widget.entry_complete.connect(self._on_entry_complete)
        window.stack.currentChanged.connect(lambda _: self.state_changed.emit())
        self.title_label.setText(window.windowTitle())
        self._layout.addWidget(window, 1)
        self.window_widget = window
        self._fill_form(self._patient)

    def is_connected(self) -> bool:
        return self.window_widget is not None and self.window_widget.mars is not None

    def has_session(self) -> bool:
        window = self.window_widget
        return (window is not None
                and window.stack.currentWidget() is not window.entry_widget)

    def disconnect_robot(self) -> None:
        self.window_widget.disconnect_device()

    def _fill_form(self, patient: Patient) -> None:
        entry = self.window_widget.entry_widget
        if patient.time_point:
            screening = patient.time_point == "Screening"
            button = entry.screening_radio if screening else entry.assessment_radio
            button.setChecked(True)
            # Clicking the radio button shows these, along with a pop-up that
            # is only wanted for a real click.
            entry._phase_label.setVisible(not screening)
            entry.phase_combo.setVisible(not screening)
            if not screening:
                entry.phase_combo.setCurrentText(patient.time_point)
        entry.id_input.setText(patient.patient_id)
        entry.update_lock_status()
        if patient.affected_side:
            self.window_widget.limb_combo.setCurrentText(
                patient.affected_side.upper())

    def _on_entry_complete(self, patient_id: str, time_point: str,
                           is_demo: bool) -> None:
        if not is_demo:
            self.session_started.emit(replace(
                self._patient, patient_id=patient_id, time_point=time_point))


class PlutoTool(Tool):
    """PLUTO's window needs the robot to exist, so a connect page comes first."""

    name = "PLUTO"
    subtitle = "Hand assessment"

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pfadef = None

        self.title_label = QLabel()
        self.title_label.setObjectName("toolTitle")
        self.end_btn = QPushButton("End session and disconnect")
        self.end_btn.clicked.connect(self._on_end_clicked)
        self._header = QWidget()
        self._header.setObjectName("toolHeader")
        row = QHBoxLayout(self._header)
        row.setContentsMargins(16, 8, 16, 8)
        row.addWidget(self.title_label)
        row.addStretch(1)
        row.addWidget(self.end_btn)
        self._header.hide()
        self._layout.addWidget(self._header)

        self._pages = QStackedWidget()
        self._connect_page = self._build_connect_page()
        self._pages.addWidget(self._connect_page)
        self._layout.addWidget(self._pages, 1)

    def _build_connect_page(self) -> QWidget:
        title = QLabel("Connect to PLUTO")
        title.setObjectName("lblTitle")
        hint = QLabel("Switch PLUTO on, choose its port, then press Connect.")
        hint.setObjectName("lblSubtitle")
        self.port_combo = QComboBox()
        self.port_combo.setMinimumWidth(320)
        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.clicked.connect(self.refresh_ports)
        self.connect_btn = QPushButton("Connect")
        self.connect_btn.setObjectName("btnPrimary")
        self.connect_btn.setMinimumHeight(36)
        self.connect_btn.clicked.connect(self.connect_robot)

        page = QWidget()
        column = QVBoxLayout()
        column.setSpacing(12)
        column.addWidget(title)
        column.addWidget(hint)
        ports = QHBoxLayout()
        ports.addWidget(self.port_combo, 1)
        ports.addWidget(self.refresh_btn)
        column.addLayout(ports)
        column.addWidget(self.connect_btn)
        centred = QHBoxLayout()
        centred.addStretch(1)
        centred.addLayout(column)
        centred.addStretch(1)
        outer = QVBoxLayout(page)
        outer.addStretch(1)
        outer.addLayout(centred)
        outer.addStretch(2)
        return page

    def open(self) -> None:
        if self._pfadef is None:
            from homer_pluto import plutofullassessdef
            from homer_pluto.newgui import errors

            # From here on, an unexpected error in any tool is written to
            # PLUTO's log folder and shown, instead of vanishing.
            errors.install_error_handling()
            self._pfadef = plutofullassessdef
        if self.window_widget is None:
            self.refresh_ports()

    def refresh_ports(self) -> None:
        """List the ports present now, keeping the saved one selected."""
        saved = self._pfadef.load_config()["com_port"]
        self.port_combo.clear()
        for port in list_ports.comports():
            self.port_combo.addItem(f"{port.device}  ({port.description})",
                                    port.device)
        if self.port_combo.findData(saved) < 0:
            self.port_combo.addItem(f"{saved}  (last used, not detected)", saved)
        self.port_combo.setCurrentIndex(self.port_combo.findData(saved))

    def connect_robot(self) -> None:
        from homer_pluto.newgui import errors

        from homer.pluto_window import EmbeddedPlutoWindow

        port = self.port_combo.currentData()
        try:
            window = EmbeddedPlutoWindow(port, on_setup=self._on_setup)
        except Exception as exc:
            errors.log_exception(f"Connecting to PLUTO on {port}", exc)
            QMessageBox.critical(
                self, "Cannot connect to PLUTO",
                f"Could not open {port}.\n\n{exc}\n\nCheck that PLUTO is "
                "switched on, that this is its port, and that no other program "
                "is using it.")
            return
        self._save_port(port)
        window.setWindowFlags(Qt.WindowType.Widget)
        window.windowTitleChanged.connect(self.title_label.setText)
        window.stack.currentChanged.connect(lambda _: self.state_changed.emit())
        self.title_label.setText(f"{window.windowTitle()} | {port}")
        self._pages.addWidget(window)
        self._pages.setCurrentWidget(window)
        self._header.show()
        self.window_widget = window
        self._fill_form(self._patient)
        self.state_changed.emit()

    def is_connected(self) -> bool:
        return self.window_widget is not None

    def has_session(self) -> bool:
        return self.window_widget is not None and self.window_widget.seq is not None

    def disconnect_robot(self) -> None:
        self.close_window()

    def close_window(self) -> None:
        super().close_window()
        self._header.hide()
        self._pages.setCurrentWidget(self._connect_page)

    def _save_port(self, port: str) -> None:
        config = self._pfadef.load_config()
        if config["com_port"] != port:
            config["com_port"] = port
            with open(self._pfadef.CONFIG_FILE, "w") as f:
                json.dump(config, f, indent=2)

    def _on_end_clicked(self) -> None:
        if self.has_session():
            answer = QMessageBox.question(
                self, "End PLUTO session",
                "End this PLUTO session and disconnect?\n\nAccepted tasks are "
                "saved. A task that is running now will have to be repeated.")
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.close_window()

    def _on_setup(self, setup: dict) -> None:
        screening = setup["mode"] == "screening"
        self.session_started.emit(replace(
            self._patient,
            patient_id=setup["subjid"].upper(),
            time_point="Screening" if screening else setup["timepoint"],
            affected_side=setup["afflimb"].capitalize()))
        self.state_changed.emit()

    def _fill_form(self, patient: Patient) -> None:
        page = self.window_widget.pageSetup
        if patient.time_point:
            # The mode comes first: each mode has its own list of subjects.
            screening = patient.time_point == "Screening"
            (page.rbScreening if screening else page.rbAssessment).setChecked(True)
            page.cbTP.setCurrentText("" if screening else patient.time_point)
        page.txtSubjID.setEditText(patient.patient_id)
        page._on_subjid_changed()
        # Disabled means the side is on record for this subject; that wins.
        if page.cbAff.isEnabled():
            page.cbAff.setCurrentText(patient.affected_side)


class PdfTool(Tool):
    name = "Forms"
    subtitle = "Assessment PDFs"

    hospital_number_edited = Signal(str)

    def open(self) -> None:
        if self.window_widget is not None:
            return
        from homer_pdf.ui.main_window import MainWindow

        window = MainWindow()
        window.setWindowFlags(Qt.WindowType.Widget)
        # The standalone window has a fixed size.
        window.setMinimumSize(550, 0)
        window.setMaximumSize(900, 16777215)
        window.pdf_list.setMinimumHeight(320)
        # Its own stylesheet copies the system theme; the app's applies instead.
        window.setStyleSheet("")
        window.hospital_input.textEdited.connect(
            lambda text: self.hospital_number_edited.emit(text.strip().upper()))
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(window, 4)
        row.addStretch(1)
        self._layout.addLayout(row)
        self.window_widget = window
        self._fill_form(self._patient)

    def close_window(self) -> None:
        super().close_window()
        while (item := self._layout.takeAt(0)) is not None:
            item.layout().deleteLater()

    def _fill_form(self, patient: Patient) -> None:
        window = self.window_widget
        if window.hospital_input.text().strip() != patient.hospital_number:
            window.hospital_input.setText(patient.hospital_number)
        button = {
            "Screening": window.radio_screening,
            "A0": window.radio_a0,
            "A1": window.radio_a1,
            "A2": window.radio_a2,
        }.get(patient.time_point)
        if button is not None:
            button.setChecked(True)
