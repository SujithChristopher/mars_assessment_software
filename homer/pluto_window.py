"""PLUTO's guided window, adjusted to live inside another window.

Kept apart from homer.tools because importing it loads pandas and pyqtgraph,
which would slow the start of the app for someone who only prints forms.
"""

from homer_pluto import plutofullassessdef as pfadef
from homer_pluto import s3sync
from homer_pluto.newgui.shell import PlutoGuidedAssessor

from homer.tools import REPO_ROOT


def s3_config() -> dict:
    """PLUTO's own .env if there is one, otherwise the .env MARS uses."""
    paths = [*s3sync._env_search_paths(), REPO_ROOT / ".env"]
    return s3sync.load_s3_config(next((p for p in paths if p.exists()), paths[-1]))


class EmbeddedPlutoWindow(PlutoGuidedAssessor):
    """Calls on_setup(setupdict) when the operator starts a session."""

    def __init__(self, port: str, on_setup):
        self._on_setup = on_setup
        super().__init__(port)

    def showMaximized(self):
        """The base class maximises itself on construction, which would flash
        up a second window before this one is placed in its page."""

    def _init_s3sync(self):
        self._last_sync_kick = 0.0
        self._s3sync = s3sync.S3SyncWorker(
            root=pfadef.homer_data_root(), config=s3_config())
        self._s3sync.status.connect(self._on_s3_status)
        self._s3sync.start()

    def _on_setup_start(self, setup: dict):
        super()._on_setup_start(setup)
        self._on_setup(setup)

    def _on_setup_error(self, message: str):
        # No session was created, so the patient can still be changed.
        self.seq = None
        super()._on_setup_error(message)

    def _show_done(self):
        super()._show_done()
        self._set_footer_hint("Session saved.")

    def closeEvent(self, event):
        # Standalone, the program exits here. Embedded it carries on, so a
        # session folder still being created has to finish first.
        if self._setup_worker is not None:
            self._setup_worker.wait()
        super().closeEvent(event)
