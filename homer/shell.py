"""The unified window: tools on the left, the patient across the top."""

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QHBoxLayout, QLabel, QMainWindow,
                               QMessageBox, QPushButton, QStackedWidget,
                               QVBoxLayout, QWidget)

from homer.patient import Patient, PatientBar
from homer.tools import MarsTool, PdfTool, PlutoTool, Tool


class HomerWindow(QMainWindow):
    """One robot at a time: leaving a tool disconnects its robot.

    The robots cut motor power when heartbeats from this process stop. A robot
    left connected behind another page would depend on whatever that page is
    doing, with nobody watching it, so it is not allowed.
    """

    def __init__(self):
        super().__init__()
        self.setWindowTitle("HOMER Assessment")
        self.resize(1280, 860)

        self.patient_bar = PatientBar()
        self.pdf = PdfTool()
        self.mars = MarsTool()
        self.pluto = PlutoTool()
        self.tools: list[Tool] = [self.pdf, self.mars, self.pluto]
        self.current_tool: Tool | None = None

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_welcome())
        self.nav_buttons: dict[Tool, QPushButton] = {}
        sidebar = self._build_sidebar()
        for tool in self.tools:
            self.stack.addWidget(tool)
            tool.session_started.connect(self._on_session_started)
            tool.state_changed.connect(self._update_lock)

        central = QWidget()
        self.setCentralWidget(central)
        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(sidebar)
        content = QVBoxLayout()
        content.setSpacing(0)
        content.addWidget(self.patient_bar)
        content.addWidget(self.stack, 1)
        outer.addLayout(content, 1)
        # A plain QWidget ignores stylesheet backgrounds without this.
        for widget in (sidebar, self.patient_bar):
            widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self.patient_bar.changed.connect(self._on_patient_changed)
        self.patient_bar.new_patient_clicked.connect(self.start_new_patient)
        self.pdf.hospital_number_edited.connect(self._on_hospital_number_edited)

    def _build_welcome(self) -> QWidget:
        title = QLabel("Enter the patient above, then choose a tool")
        title.setObjectName("lblTitle")
        hint = QLabel("The details are filled in for you in each tool.")
        hint.setObjectName("lblSubtitle")
        page = QWidget()
        column = QVBoxLayout(page)
        column.addStretch(1)
        for label in (title, hint):
            column.addWidget(label, 0, Qt.AlignmentFlag.AlignHCenter)
        column.addStretch(2)
        return page

    def _build_sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(210)
        column = QVBoxLayout(sidebar)
        column.setContentsMargins(12, 18, 12, 18)
        column.setSpacing(6)
        brand = QLabel("HOMER")
        brand.setObjectName("brand")
        column.addWidget(brand)
        column.addSpacing(14)
        self._nav_group = QButtonGroup(self)
        for tool in self.tools:
            button = QPushButton(f"{tool.name}\n{tool.subtitle}")
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.clicked.connect(lambda _=False, t=tool: self.show_tool(t))
            self._nav_group.addButton(button)
            self.nav_buttons[tool] = button
            column.addWidget(button)
        column.addStretch(1)
        return sidebar

    def show_tool(self, tool: Tool) -> None:
        if tool is self.current_tool:
            return
        if self._release_current_robot(f"Switching to {tool.name}"):
            tool.open()
            self.current_tool = tool
            self.stack.setCurrentWidget(tool)
        if self.current_tool is not None:
            self.nav_buttons[self.current_tool].setChecked(True)
        else:
            self._clear_navigation()

    def start_new_patient(self) -> None:
        """Close every open session and clear the patient."""
        connected = self._connected_tool()
        if connected or any(tool.has_session() for tool in self.tools):
            text = ("Close the current session and start a new patient?\n\n"
                    "Finished assessments are saved.")
            if connected:
                text += "\n\n" + self._disconnect_warning(connected)
            if not self._confirm("New patient", text):
                return
        for tool in self.tools:
            tool.close_window()
        self.patient_bar.set_patient(Patient())
        self._on_patient_changed(Patient())
        self._update_lock()
        if self.current_tool is not None:
            self.current_tool.open()

    def closeEvent(self, event):
        if not self._release_current_robot("Closing the app"):
            event.ignore()
            return
        for tool in self.tools:
            tool.close_window()
        super().closeEvent(event)

    def _connected_tool(self) -> Tool | None:
        return next((t for t in self.tools if t.is_connected()), None)

    def _release_current_robot(self, action: str) -> bool:
        """Disconnect the robot in use, if any. False if the operator says no."""
        tool = self._connected_tool()
        if tool is None:
            return True
        if not self._confirm(
                f"Disconnect {tool.name}?",
                f"{action} disconnects {tool.name}.\n\n"
                + self._disconnect_warning(tool)):
            return False
        tool.disconnect_robot()
        return True

    @staticmethod
    def _disconnect_warning(tool: Tool) -> str:
        return (f"Make sure the patient is not relying on {tool.name} for "
                "support. Any trial that is running now is lost.")

    def _confirm(self, title: str, text: str) -> bool:
        answer = QMessageBox.question(self, title, text)
        return answer == QMessageBox.StandardButton.Yes

    def _clear_navigation(self) -> None:
        # An exclusive group refuses to have nothing checked.
        self._nav_group.setExclusive(False)
        for button in self.nav_buttons.values():
            button.setChecked(False)
        self._nav_group.setExclusive(True)

    def _on_patient_changed(self, patient: Patient) -> None:
        for tool in self.tools:
            tool.set_patient(patient)

    def _on_session_started(self, patient: Patient) -> None:
        """Follow what was typed in the tool, so the bar never names one
        patient while another is being assessed."""
        current = self.patient_bar.patient()
        patient = replace(patient, hospital_number=current.hospital_number)
        # A hospital number entered for someone else must not be printed.
        if current.patient_id and current.patient_id != patient.patient_id:
            patient = replace(patient, hospital_number="")
        self.patient_bar.set_patient(patient)
        self._on_patient_changed(patient)
        self._update_lock()

    def _on_hospital_number_edited(self, number: str) -> None:
        patient = replace(self.patient_bar.patient(), hospital_number=number)
        self.patient_bar.set_patient(patient)

    def _update_lock(self) -> None:
        self.patient_bar.set_locked(any(t.has_session() for t in self.tools))
