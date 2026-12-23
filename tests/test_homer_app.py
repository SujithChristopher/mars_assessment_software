"""Tests of the unified app, run against simulated robots.

Run: uv run python -m unittest tests.test_homer_app
"""

import os
import struct
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

# Everything the three apps save goes under the home folder.
_home = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.update(HOME=_home.name, USERPROFILE=_home.name,
                  LOCALAPPDATA=_home.name)
for _name in ("AWS_S3_BUCKET", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
    os.environ[_name] = ""      # never upload from a test

if sys.platform != "win32":
    # The apps are Windows programs: winsound exists only there, and "L" is
    # four bytes there but eight on 64-bit Linux and macOS.
    sys.modules.setdefault("winsound", ModuleType("winsound"))
    _unpack = struct.unpack
    struct.unpack = lambda fmt, data: _unpack("<I" if fmt == "L" else fmt, data)

import serial
from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication, QMessageBox

from fake_robots import FakeSerial

QStandardPaths.setTestModeEnabled(True)
YES = QMessageBox.StandardButton.Yes
NO = QMessageBox.StandardButton.No


class HomerAppTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        from homer.theme import apply_theme
        apply_theme(cls.app)

    def setUp(self):
        for target, name, value in (
            (serial, "Serial", FakeSerial),
            (QMessageBox, "critical", lambda *a, **k: self.dialogs.append(a[1:])),
            (QMessageBox, "warning", lambda *a, **k: self.dialogs.append(a[1:])),
            (QMessageBox, "question", self._answer_question),
        ):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        # Anything PLUTO would show the operator as an error fails the test.
        from homer_pluto.newgui import errors
        patcher = patch.object(errors, "show_error",
                               lambda *a, **k: self.dialogs.append(a))
        patcher.start()
        self.addCleanup(patcher.stop)

        self.dialogs, self.questions, self.answer = [], [], YES
        from homer.shell import HomerWindow
        self.window = HomerWindow()
        self.window.show()
        self.addCleanup(self._close_window)

    def _close_window(self):
        self.answer = YES
        self.window.close()
        self.assertEqual(FakeSerial.open_ports, {})

    def _answer_question(self, _parent, title, text, *_):
        self.questions.append((title, text))
        return self.answer

    def pump(self, condition=lambda: False, seconds=5.0):
        """Run the event loop until condition holds. False if it never does."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()
            if condition():
                return True
            time.sleep(0.005)
        return False

    def enter_patient(self, patient_id="HOMER-001", hospital="12345",
                      time_point="A0", side="Left"):
        bar = self.window.patient_bar
        for field, text in ((bar.id_input, patient_id),
                            (bar.hospital_input, hospital)):
            field.setText(text)
            field.textEdited.emit(text)
        bar.time_point_combo.setCurrentText(time_point)
        bar.side_combo.setCurrentText(side)

    def connect_mars(self):
        self.window.show_tool(self.window.mars)
        launcher = self.window.mars.window_widget
        launcher.entry_widget.on_enter_clicked()
        launcher.saved_port = "MARS1"
        launcher.connect_device()
        self.assertTrue(self.window.mars.is_connected(), self.dialogs)
        return launcher

    def connect_pluto(self, port="PLUTO1"):
        tool = self.window.pluto
        self.window.show_tool(tool)
        tool.port_combo.addItem(port, port)
        tool.port_combo.setCurrentIndex(tool.port_combo.findData(port))
        tool.connect_robot()
        return tool.window_widget

    # ---- filling in the patient ------------------------------------------

    def test_patient_is_filled_in_every_tool(self):
        self.enter_patient("homer-001")

        self.window.show_tool(self.window.pdf)
        pdf = self.window.pdf.window_widget
        self.assertEqual(pdf.hospital_input.text(), "12345")
        self.assertEqual(pdf.get_selected_timepoint(), "A0")
        self.assertTrue(pdf.print_btn.isEnabled())

        self.window.show_tool(self.window.mars)
        mars = self.window.mars.window_widget
        self.assertEqual(mars.entry_widget.id_input.text(), "HOMER-001")
        self.assertEqual(mars.entry_widget._current_time_point(), "A0")
        self.assertEqual(mars.limb_combo.currentText(), "LEFT")

        page = self.connect_pluto().pageSetup
        self.assertEqual(page.txtSubjID.currentText(), "HOMER-001")
        self.assertEqual(page.mode, "assessment")
        self.assertEqual(page.cbTP.currentText(), "A0")
        self.assertEqual(page.cbAff.currentText(), "Left")

    def test_screening_is_filled_in(self):
        self.enter_patient(time_point="Screening")
        self.window.show_tool(self.window.pdf)
        self.assertEqual(
            self.window.pdf.window_widget.get_selected_timepoint(), "SCR")
        self.window.show_tool(self.window.mars)
        entry = self.window.mars.window_widget.entry_widget
        self.assertEqual(entry._current_time_point(), "Screening")
        self.assertEqual(self.connect_pluto().pageSetup.mode, "screening")

    def test_edits_reach_tools_that_are_already_open(self):
        self.enter_patient()
        self.window.show_tool(self.window.pdf)
        self.enter_patient(hospital="777", time_point="A2")
        pdf = self.window.pdf.window_widget
        self.assertEqual(pdf.hospital_input.text(), "777")
        self.assertEqual(pdf.get_selected_timepoint(), "A2")

    def test_bar_follows_the_patient_typed_in_a_tool(self):
        """The bar must never name one patient while another is assessed."""
        self.enter_patient()
        self.window.show_tool(self.window.mars)
        entry = self.window.mars.window_widget.entry_widget
        entry.id_input.setText("HOMER-002")
        entry.on_enter_clicked()
        patient = self.window.patient_bar.patient()
        self.assertEqual(patient.patient_id, "HOMER-002")
        # 12345 belonged to HOMER-001.
        self.assertEqual(patient.hospital_number, "")
        self.assertFalse(self.window.patient_bar.id_input.isEnabled())

    def test_new_patient_clears_every_tool(self):
        self.enter_patient()
        self.window.show_tool(self.window.pdf)
        self.connect_mars()
        self.window.start_new_patient()
        self.assertEqual(len(self.questions), 1)
        self.assertFalse(self.window.mars.is_connected())
        self.assertTrue(self.window.patient_bar.id_input.isEnabled())
        self.window.show_tool(self.window.pdf)
        pdf = self.window.pdf.window_widget
        self.assertEqual(pdf.hospital_input.text(), "")
        self.assertEqual(pdf.get_selected_timepoint(), "")

    def test_new_patient_can_be_declined(self):
        self.enter_patient()
        self.connect_mars()
        self.answer = NO
        self.window.start_new_patient()
        self.assertTrue(self.window.mars.is_connected())
        self.assertEqual(self.window.patient_bar.patient().patient_id, "HOMER-001")

    # ---- robots ------------------------------------------------------------

    def test_both_robots_stream_through_their_own_protocol_code(self):
        self.enter_patient()
        mars = self.connect_mars()
        self.assertTrue(self.pump(lambda: mars.mars.is_data_available()))
        self.assertIn("0.0", mars.angle_display_label.text())
        pluto = self.connect_pluto()
        self.assertTrue(self.pump(lambda: pluto.pluto.framerate() > 50))
        self.assertIsNot(type(mars), type(pluto))
        self.assertEqual(list(FakeSerial.open_ports), ["PLUTO1"])

    def test_leaving_a_connected_robot_asks_first(self):
        self.enter_patient()
        self.connect_mars()
        self.answer = NO
        self.window.show_tool(self.window.pdf)
        self.assertIs(self.window.current_tool, self.window.mars)
        self.assertTrue(self.window.nav_buttons[self.window.mars].isChecked())
        self.assertTrue(self.window.mars.is_connected())

        self.answer = YES
        self.window.show_tool(self.window.pdf)
        self.assertIs(self.window.current_tool, self.window.pdf)
        self.assertEqual(FakeSerial.open_ports, {})
        # The MARS session itself is kept, so the patient stays fixed.
        self.assertTrue(self.window.mars.has_session())
        self.assertFalse(self.window.patient_bar.id_input.isEnabled())

    def test_closing_the_app_can_be_declined(self):
        self.enter_patient()
        self.connect_mars()
        self.answer = NO
        self.assertFalse(self.window.close())
        self.assertTrue(self.window.mars.is_connected())

    def test_pluto_session_starts_and_ends(self):
        self.enter_patient(patient_id="HOMER-010", side="Right")
        window = self.connect_pluto()
        window.pageSetup.cbDom.setCurrentText("Right")
        window.pageSetup.pbStart.click()
        self.assertTrue(
            self.pump(lambda: window.stack.currentWidget() is window.pageReady),
            self.dialogs)
        self.assertFalse(self.window.patient_bar.id_input.isEnabled())
        self.assertIn("homer-010", self.window.pluto.title_label.text())

        # The robot's button starts the first step.
        port = FakeSerial.open_ports["PLUTO1"]
        port.button = 0
        self.pump(seconds=0.2)
        port.button = 1
        self.assertTrue(self.pump(lambda: window._taskpage is not None),
                        self.dialogs)
        self.assertEqual(self.dialogs, [])

        self.window.pluto.end_btn.click()
        self.assertEqual(FakeSerial.open_ports, {})
        self.assertTrue(self.window.patient_bar.id_input.isEnabled())
        # A second session in the same run of the app.
        self.assertIsNotNone(self.connect_pluto())

    def test_pluto_port_that_does_not_open(self):
        self.assertIsNone(self.connect_pluto("COM99"))
        self.assertIn("COM99", self.dialogs[0][1])
        self.assertFalse(self.window.pluto.is_connected())

    def test_pluto_port_is_remembered(self):
        self.connect_pluto("PLUTO7")
        from homer_pluto import plutofullassessdef
        self.assertEqual(plutofullassessdef.load_config()["com_port"], "PLUTO7")


class VendoredCopyTest(unittest.TestCase):
    def test_copies_do_not_import_top_level_modules(self):
        """MARS's qtjedi must never be picked up by PLUTO's code."""
        from homer_pluto import qtpluto
        self.assertEqual(qtpluto.JediComm.__module__, "homer_pluto.qtjedi")

    def test_forms_are_stamped_and_merged(self):
        from pypdf import PdfReader

        from homer_pdf.pdf.processor import PDFProcessor
        from homer_pdf.utils.paths import get_files_dir
        processor = PDFProcessor(get_files_dir())
        pages = [processor.add_hospital_number(name, "12345", "CMCV", "A0")
                 for name in ("11 EN MRS.pdf", "17 EN NPRS.pdf")]
        for page in PdfReader(processor.merge_pdfs(pages)).pages:
            self.assertIn("A0-CMCV-12345", page.extract_text())

    def test_debug_is_off(self):
        from homer_pluto import debugconfig
        self.assertFalse(debugconfig.DEBUG)


if __name__ == "__main__":
    unittest.main()
