"""The patient the operator is working with, shared by all three tools."""

from dataclasses import dataclass

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QWidget)

TIME_POINTS = ["Screening", "A0", "A1", "A2"]
SIDES = ["Left", "Right"]


@dataclass(frozen=True)
class Patient:
    """Empty strings mean "not entered yet"."""

    patient_id: str = ""
    # Printed on the forms. Kept apart from patient_id, which names the MARS
    # and PLUTO data folders: the two are not always the same number.
    hospital_number: str = ""
    time_point: str = ""
    affected_side: str = ""


class PatientBar(QWidget):
    """Strip across the top of the window for entering the patient once."""

    changed = Signal(object)        # Patient
    new_patient_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("patientBar")

        self.id_input = QLineEdit()
        self.id_input.setPlaceholderText("e.g. HOMER-001")
        self.hospital_input = QLineEdit()
        self.hospital_input.setPlaceholderText("Printed on forms")
        self.time_point_combo = QComboBox()
        self.time_point_combo.addItems(["", *TIME_POINTS])
        self.side_combo = QComboBox()
        self.side_combo.addItems(["", *SIDES])
        self.new_patient_btn = QPushButton("New patient")
        self.lock_hint = QLabel("Session in progress")
        self.lock_hint.setObjectName("lockHint")
        self.lock_hint.setToolTip(
            "These details belong to the session that is open. "
            "Press New patient to finish it and start over.")
        self.lock_hint.hide()

        row = QHBoxLayout(self)
        row.setContentsMargins(16, 10, 16, 10)
        row.setSpacing(8)
        for label, field, stretch in (
            ("Patient ID", self.id_input, 2),
            ("Hospital number", self.hospital_input, 2),
            ("Time point", self.time_point_combo, 0),
            ("Affected side", self.side_combo, 0),
        ):
            row.addWidget(QLabel(label))
            row.addWidget(field, stretch)
            row.addSpacing(8)
        row.addWidget(self.lock_hint)
        row.addStretch(1)
        row.addWidget(self.new_patient_btn)

        self.id_input.textEdited.connect(self._on_text_edited)
        self.hospital_input.textEdited.connect(self._on_text_edited)
        self.time_point_combo.currentIndexChanged.connect(self._emit_changed)
        self.side_combo.currentIndexChanged.connect(self._emit_changed)
        self.new_patient_btn.clicked.connect(self.new_patient_clicked)

    def patient(self) -> Patient:
        return Patient(
            patient_id=self.id_input.text().strip(),
            hospital_number=self.hospital_input.text().strip(),
            time_point=self.time_point_combo.currentText(),
            affected_side=self.side_combo.currentText(),
        )

    def set_patient(self, patient: Patient) -> None:
        """Show a patient without announcing it as an edit."""
        blockers = [QSignalBlocker(w)
                    for w in (self.time_point_combo, self.side_combo)]
        for field, text in ((self.id_input, patient.patient_id),
                            (self.hospital_input, patient.hospital_number)):
            if field.text().strip() != text:
                field.setText(text)
        self.time_point_combo.setCurrentText(patient.time_point)
        self.side_combo.setCurrentText(patient.affected_side)
        del blockers

    def set_locked(self, locked: bool) -> None:
        """Freeze the fields a running session was started with.

        The hospital number only affects printed forms, so it stays editable.
        """
        for field in (self.id_input, self.time_point_combo, self.side_combo):
            field.setEnabled(not locked)
        self.lock_hint.setVisible(locked)

    def _on_text_edited(self, _text: str) -> None:
        # Both identifiers are upper case in MARS and in the PDF manager.
        field = self.sender()
        cursor = field.cursorPosition()
        field.setText(field.text().upper())
        field.setCursorPosition(cursor)
        self._emit_changed()

    def _emit_changed(self) -> None:
        self.changed.emit(self.patient())
