"""
QT script defining the functionality of the PLUTO full assessment main window.

Author: Sivakumar Balasubramanian
Date: 16 May 2025
Email: siva82kb@gmail.com
"""

import itertools
import random
import sys
import re
import pathlib
import json
import numpy as np
import pandas as pd
import json

from enum import Enum

from homer_pluto.qtpluto import QtPluto
from homer_pluto import plutodefs as pdef
from homer_pluto import plutofullassessdef as pfadef
from datetime import datetime as dt

from PySide6 import (
    QtWidgets,
)
from PySide6.QtCore import (
    QTimer,
)
from PySide6.QtWidgets import QMessageBox, QInputDialog
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import QAbstractTableModel, Qt


from homer_pluto import plutofullassessdef as passdef

from homer_pluto.plutodataviewwindow import PlutoDataViewWindow
from homer_pluto.plutocalibwindow import PlutoCalibrationWindow
from homer_pluto.plutotestwindow import PlutoTestControlWindow
from homer_pluto.plutoapromwindow import PlutoAPRomAssessWindow
from homer_pluto.plutoromwindow import PlutoRomAssessWindow
from homer_pluto.plutopropassesswindow import PlutoPropAssessWindow

from homer_pluto.uipy.ui_plutofullassessment import Ui_PlutoFullAssessor

from homer_pluto.misc import CSVBufferWriter


class PlutoAssessmentData(object):
    def __init__(self):
        self.init_values()
        # Ensure both data roots exist.
        pathlib.Path(passdef.DATA_DIR).mkdir(exist_ok=True, parents=True)
        pathlib.Path(passdef.SCREENING_DIR).mkdir(exist_ok=True, parents=True)

    @property
    def mode(self):
        return self._mode

    @property
    def subjid(self):
        return self._subjid

    @property
    def domlimb(self):
        return self._domlimb

    @property
    def afflimb(self):
        return self._afflimb

    @property
    def limb(self):
        return self._limb

    @property
    def timepoint(self):
        return self._timepoint

    @property
    def session(self):
        return self._session

    @property
    def basedir(self):
        return self._basedir

    @property
    def sessdir(self):
        return self._sessdir

    @property
    def protocol(self):
        return self._protocol

    @property
    def detailedsummary(self):
        return self._detailsumry

    @property
    def is_screening(self):
        return self._mode == "screening"

    def init_values(self):
        self._mode = None
        self._subjid = None
        self._domlimb = None
        self._afflimb = None
        self._limb = None
        self._timepoint = None
        self._session = None
        self._basedir = None
        self._sessdir = None
        self._protocol: PlutoAssessmentProtocolData = None
        self._detailsumry: PlutoAssessmentDetailsData = None

    def setup_session(self, setup: dict):
        """Store all setup fields from the Session Setup window in one call.
        Does not perform I/O — the worker calls create_session_folder()."""
        self.init_values()
        self._mode = setup["mode"]
        self._subjid = setup["subjid"]
        self._afflimb = setup["afflimb"]
        # Both modes assess the affected limb, so the setup window sets "limb"
        # to the affected side. Kept as its own field because it is what names
        # the data folder and every raw/summary file; falling back to afflimb
        # lets a caller omit it entirely.
        self._limb = setup.get("limb") or setup["afflimb"]
        self._domlimb = setup.get("domlimb", "") or ""
        self._timepoint = setup.get("timepoint", "") or ""

    def create_session_folder(self):
        """Create the session folder tree and write subject_info.json.
        Branches on mode for path layout and session naming."""
        _now = dt.now().strftime("%Y%m%d_%H%M%S")
        if self.is_screening:
            self._session = f"{self.limb[0].lower()}_screen_{_now}"
            self._basedir = pathlib.Path(
                passdef.SCREENING_DIR, self.subjid, self.limb
            )
            _info = {
                "subjid": self.subjid,
                "afflimb": self.afflimb,
                "limb": self.limb,
            }
        else:
            self._session = f"{self.limb[0].lower()}_{self.timepoint}_{_now}"
            self._basedir = pathlib.Path(
                passdef.DATA_DIR, self.subjid, self.limb, self.timepoint
            )
            _info = {
                "subjid": self.subjid,
                "domlimb": self.domlimb,
                "afflimb": self.afflimb,
                "limb": self.limb,
                "timepoint": self.timepoint,
            }
        self._sessdir = pathlib.Path(self.basedir, self.session)
        self.sessdir.mkdir(exist_ok=True, parents=True)
        _fname = pathlib.Path(self._basedir, "subject_info.json").as_posix()
        with open(_fname, "w") as fh:
            json.dump(_info, fh, indent=4)

    def get_session_info(self):
        _str = [
            f"{'' if self.session is None else self.session:<12}",
            f"{'' if self.subjid is None else self.subjid:<8}",
            f"{(self.mode or ''):<10}",
            f"{(self.limb or ''):<6}",
        ]
        return ":".join(_str)

    def start_protocol(self):
        self._protocol = PlutoAssessmentProtocolData(
            self.subjid, self.mode, self.domlimb, self.afflimb,
            self.limb, self.timepoint, self._basedir, self._sessdir,
        )
        self._detailsumry = PlutoAssessmentDetailsData(
            self.subjid, self.mode, self.domlimb, self.afflimb,
            self.limb, self.timepoint, self._basedir,
        )


class PlutoAssessmentProtocolData(object):
    """Class to handle the full assessment protocol."""

    def __init__(self, subjid, mode, domlimb, afflimb, slimb, timepoint, basedir, sessdir):
        self._subjid = subjid
        self._mode = mode
        self._domlimb = domlimb
        self._afflimb = afflimb
        self._limb = slimb
        self._timepoint = timepoint
        self._basedir = basedir
        self._sessdir = sessdir

        # Create the protocol summary file.
        self.create_assessment_summary_file()

        # Read the summary file.
        self._df = pd.read_csv(
            self.filename, header=0, index_col=None, dtype=pfadef.SUMMARY_COLUMN_FORMAT
        )
        # Change session, rawfile, and summaryfile columns to strings
        for col in ["session", "rawfile", "summaryfile"]:
            if col in self._df.columns:
                self._df[col] = self._df[col].astype("string")

        # Set index to the row that is incomplete.
        nan_rows = self._df[self._df["session"].isna()]
        if not nan_rows.empty:
            self._index = nan_rows.index[0]
        else:
            self._index = None

        # Initialize current mechanism and task to None.
        self._mech = None
        self._calibrated = False
        self._task = None
        self._tasktime = None

    @property
    def mech(self):
        return self._mech

    @property
    def task(self):
        return self._task

    @property
    def tasktime(self):
        return self._tasktime

    @property
    def calibrated(self):
        return self._calibrated

    @property
    def df(self):
        return self._df

    @property
    def index(self):
        return self._index

    @property
    def filename(self):
        if self._mode == "screening":
            _name = f"{self._subjid}_{self._limb}_screening_protocol.csv"
        else:
            _name = f"{self._subjid}_{self._limb}_{self._timepoint}_protocol.csv"
        return pathlib.Path(self._basedir, _name).as_posix()

    @property
    def mech_completed(self) -> list[str]:
        """List of mechanisms for which assessment has been completed."""
        if self._df is None:
            return None
        if self._index is None:
            return list(self._df["mechanism"].unique())
        # Get the list of mechanisms that have been assessed.
        _mechleft = self._df[self._df["session"].isna()]["mechanism"].unique().tolist()
        return list(set(pfadef.MECHANISMS) - set(_mechleft))

    @property
    def mech_not_completed(self) -> list[str]:
        """List of mechanisms for which assessment has been completed."""
        if self._df is None:
            return None
        if self._index is None:
            return []
        # Get the list of mechanisms that have been assessed.
        return self._df[self._df["session"].isna()]["mechanism"].unique().tolist()

    @property
    def mech_enabled(self) -> list[str]:
        """Get the list of mechanisms that are to be enabled."""
        from homer_pluto import debugconfig
        if debugconfig.DEBUG:
            return list(pfadef.MECHANISMS)
        if self._df is None:
            return []
        if self._index is None:
            return list(self._df["mechanism"].unique())
        # Get the list of mechanisms that have been assessed.
        return list(self._df[self._df.index <= self._index]["mechanism"].unique())

    @property
    def all_tasks_for_mechanism(self) -> list[str]:
        """Get the list of all tasks for the current mechanism."""
        if self._df is None or self._mech is None:
            return []
        # Get the list of mechanisms that have been assessed.
        _mechdf = self._df[self._df["mechanism"] == self._mech]
        return _mechdf["task"].unique().tolist()

    @property
    def task_completed(self) -> list[str]:
        """List of tasks that have been completed."""
        if self._df is None or self._mech is None:
            return []
        # Get the list of mechanisms that have been assessed.
        _mechdf = self._df[self._df["mechanism"] == self._mech]
        _mechdf_nanrows = _mechdf[_mechdf["session"].isna()]
        _mechleft = _mechdf_nanrows["task"].unique().tolist()
        _mechall = _mechdf["task"].unique().tolist()
        return list(set(_mechall) - set(_mechleft))

    @property
    def task_not_completed(self) -> list[str]:
        """List of tasks that have not been completed."""
        if self._df is None or self._index is None or self._mech is None:
            return []
        # Get the list of mechanisms that have been assessed.
        _mechdf = self._df[self._df["mechanism"] == self._mech]
        _mechdf_nanrows = _mechdf[_mechdf["session"].isna()]
        return _mechdf_nanrows["task"].unique().tolist()

    @property
    def task_enabled(self) -> str:
        """Get the next task for the currently selected mechanism."""
        if self._df is None or self._mech is None:
            return None
        
        # Find the first incomplete task for the current mechanism
        _mechdf = self._df[self._df["mechanism"] == self._mech]
        _nan_rows = _mechdf[_mechdf["session"].isna()]
        if not _nan_rows.empty:
            return _nan_rows.iloc[0]["task"]
        
        # If all tasks for this mechanism are complete, return None or handle as needed
        # Returning None means no "new" task is suggested for this mechanism.
        return None

    @property
    def is_mechanism_completed(self, mechname):
        return mechname in self.mech_enabled[:-1]

    @property
    def current_mech_completed(self):
        return self.mech in self.mech_completed

    @property
    def index(self):
        return self._index

    @property
    def rawfilename(self):
        return pathlib.Path(
            self._sessdir,
            f"{self._subjid}_{self._limb}_{self._mech}_{self._task}_raw-{self._tasktime}.csv",
        ).as_posix()

    @property
    def summaryfilename(self):
        return pathlib.Path(
            self._sessdir,
            f"{self._subjid}_{self._limb}_{self._mech}_{self._task}_summary-{self._tasktime}.csv",
        ).as_posix()

    #
    # Supporting functions
    #
    def get_no_of_trials(self, mech, task):
        """Get the number of trials for the given mechanism and task."""
        if self._df is None:
            return 0
        _mechdf = self._df[(self._df["mechanism"] == mech) & (self._df["task"] == task)]
        if _mechdf.empty:
            return 0
        return _mechdf["ntrial"].iloc[0] if "ntrial" in _mechdf.columns else 0

    def create_assessment_protocol(self):
        # Create the protocol summary file.
        self.create_assessment_summary_file()

        # Read the summary file.
        self._df = pd.read_csv(self.filename, header=0, index_col=None)
        # Change session, rawfile, and summaryfile columns to strings
        for col in ["session", "rawfile", "summaryfile"]:
            if col in self._df.columns:
                self._df[col] = self._df[col].astype("string")

        # Set index to the row that is incomplete.
        nan_rows = self._df[self._df["session"].isna()]
        if not nan_rows.empty:
            self._index = nan_rows.index[0]
        else:
            self._index = None

    def set_mechanism(self, mechname, enforce_order=True):
        """Select the mechanism to record against.

        enforce_order gates the choice on the protocol CSV's row order. That
        gate exists for the old GUI, where the operator picks mechanisms by
        hand and must not jump ahead. The guided GUI owns its own sequencing
        (newgui.sequencer) and deliberately walks a different order from the
        row order — assessment starts at the wrist, the rows start at FPS — so
        it passes False. The mechanism still has to exist in the protocol.
        """
        if mechname not in set(self._df["mechanism"]):
            raise ValueError(
                f"Mechanism [{mechname}] is not in this protocol"
            )
        # Sanity check. Allow selecting any mechanism that is already enabled.
        if enforce_order and mechname not in self.mech_enabled:
            # If it's not in mech_enabled, check if it's the very next one in the protocol.
            if (
                self._index is not None
                and mechname != self._df.iloc[self._index]["mechanism"]
            ):
                raise ValueError(
                    f"Mechanism [{mechname}] does not match the protocol mechanism [{self._df.iloc[self._index]['mechanism']}]"
                )
        self._mech = mechname
        self._calibrated = False
        self._task = None
        self._tasktime = None

    def skip_mechanism(self, mechname, session, comment):
        _mechinx = self._df["mechanism"] == mechname
        self._df.loc[_mechinx, "session"] = session
        self._df.loc[_mechinx, "rawfile"] = pd.NA
        self._df.loc[_mechinx, "summaryfile"] = pd.NA
        self._df.loc[_mechinx, "status"] = pfadef.AssessStatus.SKIPPED.value
        self._df.loc[_mechinx, "mechcomment"] = comment.replace(",", " ")
        self._df.loc[_mechinx, "taskcomment"] = pd.NA
        # Update the summary file.
        self._df.to_csv(self.filename, sep=",", index=None)
        # Reset mechanism selection.
        self._mech = None
        self._calibrated = False
        self._task = None
        self._tasktime = None
        # Update current index.
        # Update current index to first row where 'session' is still NaN
        self._update_index()

    def set_task(self, taskname):
        # Sanity check. Allow selecting any task that is valid for the current mechanism.
        if taskname not in self.all_tasks_for_mechanism:
             raise ValueError(f"Task [{taskname}] is not valid for mechanism [{self._mech}]")
             
        # If the mechanism is NOT yet completed, we might want to enforce sequential order within it.
        # But for now, let's be lenient to allow re-assessment.
        self._task = taskname
        self._tasktime = dt.now().strftime("%Y%m%d_%H%M%S")
        # Update current index.
        self._update_index()

    def skip_task(self, taskname, session, comment):
        # First skip the givem task.
        _mechinx = self._df["mechanism"] == self._mech
        _mechtaskinx = _mechinx & (self._df["task"] == taskname)
        self._df.loc[_mechtaskinx, "session"] = session
        self._df.loc[_mechtaskinx, "rawfile"] = pd.NA
        self._df.loc[_mechtaskinx, "summaryfile"] = pd.NA
        self._df.loc[_mechtaskinx, "status"] = pfadef.AssessStatus.SKIPPED.value
        self._df.loc[_mechtaskinx, "mechcomment"] = pd.NA
        self._df.loc[_mechtaskinx, "taskcomment"] = comment.replace(",", " ")
        # Now skip all the other INCOMPLETE tasks that depend on this task.
        _mechtasks = self._df[_mechinx]["task"].unique().tolist()
        _othertasks = [_t for _t in _mechtasks if _t != taskname]
        for _ot in _othertasks:
            if taskname in pfadef.TASK_DEPENDENCIES[_ot]["depends_on"]:
                _othertaskinx = _mechinx & (self._df["task"] == _ot)
                self._df.loc[_othertaskinx, "session"] = session
                self._df.loc[_othertaskinx, "rawfile"] = pd.NA
                self._df.loc[_othertaskinx, "summaryfile"] = pd.NA
                self._df.loc[_othertaskinx, "status"] = (
                    pfadef.AssessStatus.EXCLUDED.value
                )
                self._df.loc[_othertaskinx, "mechcomment"] = pd.NA
                self._df.loc[_othertaskinx, "taskcomment"] = (
                    f"{taskname} skipped. [{comment.replace(',', ' ')}]"
                )
        # Update the summary file.
        self._df.to_csv(self.filename, sep=",", index=None)
        # Reset task selection.
        self._task = None
        self._tasktime = None
        # Update current index.
        # Update current index to first row where 'session' is still NaN
        self._update_index()

    def set_mechanism_calibrated(self, mechname):
        if self._mech is None and self._mech != mechname:
            raise ValueError("Mechanism not set or the mechanism name is wrong.")
        self._calibrated = True

    def get_mech_status(self, mechname) -> pfadef.AssessStatus:
        _mechinx = self._df["mechanism"] == mechname
        # If any NA sessions, then its not completed.
        if self._df.loc[_mechinx, "session"].isna().any():
            return pfadef.AssessStatus.INCOMPLETE
        # Check if the number of rows with Completed status is equal to the number of trials.
        _skipinx = self._df.loc[_mechinx, "status"] == pfadef.AssessStatus.SKIPPED.value
        if _skipinx.sum() == _mechinx.sum():
            return pfadef.AssessStatus.SKIPPED
        _compinx = (
            self._df.loc[_mechinx, "status"] == pfadef.AssessStatus.COMPLETE.value
        )
        if _compinx.sum() == _mechinx.sum():
            return pfadef.AssessStatus.COMPLETE
        else:
            return pfadef.AssessStatus.PARTIALCOMPLETE

    def get_task_status(self, taskname) -> pfadef.AssessStatus:
        _mechtaskinx = (self._df["mechanism"] == self._mech) & (
            self._df["task"] == taskname
        )
        if _mechtaskinx.sum() == 0:
            return None
        # If any NA sessions, then its not completed.
        if self._df.loc[_mechtaskinx, "session"].isna().iloc[0]:
            return pfadef.AssessStatus.INCOMPLETE
        if (
            self._df.loc[_mechtaskinx, "status"].iloc[0]
            == pfadef.AssessStatus.SKIPPED.value
        ):
            return pfadef.AssessStatus.SKIPPED
        elif (
            self._df.loc[_mechtaskinx, "status"].iloc[0]
            == pfadef.AssessStatus.COMPLETE.value
        ):
            return pfadef.AssessStatus.COMPLETE
        elif (
            self._df.loc[_mechtaskinx, "status"].iloc[0]
            == pfadef.AssessStatus.EXCLUDED.value
        ):
            return pfadef.AssessStatus.EXCLUDED
        return None

    def update(self, session, rawfile, summaryfile, taskcomment, status):
        """Set the mechanism task data in the summary file."""
        if self._df is None:
            raise ValueError("Summary data not initialized or index not set.")
        # The row is found by mechanism/task, not by self._index — a re-run of an
        # already-recorded task has to overwrite its row. (This used to return
        # early once every row had a session, silently discarding the write.)
        _updateindex = (self._df["mechanism"] == self._mech) & (
            self._df["task"] == self._task
        )
        if not _updateindex.any():
            raise ValueError(
                f"No protocol row for mechanism [{self._mech}] task [{self._task}]"
            )
        self._df.loc[_updateindex, "session"] = session
        self._df.loc[_updateindex, "rawfile"] = rawfile
        self._df.loc[_updateindex, "summaryfile"] = summaryfile
        self._df.loc[_updateindex, "taskcomment"] = taskcomment
        self._df.loc[_updateindex, "status"] = status

        # Write the updated summary data to the file.
        self._df.to_csv(self.filename, sep=",", index=None)

        # Update current index.
        # Update current index to first row where 'session' is still NaN
        self._update_index()

    def add_task(self, taskname, mechname):
        """Add a new task to the protocol summary file."""
        if self._df is None:
            raise ValueError("Summary data not initialized or index not set.")
        # Add the new task to the summary data.
        # _n = pfadef.protocol[taskname]["N"]
        _n = pfadef.get_task_constants(taskname).NO_OF_TRIALS
        _newrow = pd.DataFrame.from_dict(
            {
                "session": [pd.NA] * _n,
                "mechanism": [mechname] * _n,
                "task": [taskname] * _n,
                "trial": list(range(1, 1 + _n)),
                "rawfile": [pd.NA] * _n,
                "summaryfile": [pd.NA] * _n,
            }
        )
        self._df = pd.concat([self._df, _newrow], ignore_index=True)

        # Write the updated summary data to the file.
        self._df.to_csv(self.filename, sep=",", index=None)

        # Update current index.
        # Update current index to first row where 'session' is still NaN
        self._update_index()

    def _update_index(self):
        nan_rows = self._df[self._df["session"].isna()]
        if not nan_rows.empty:
            self._index = nan_rows.index[0]
        else:
            self._index = None

    #
    # Data logging functions
    #
    def create_assessment_summary_file(self):
        if pathlib.Path(self.filename).exists():
            return
        _dframe = pd.DataFrame(columns=pfadef.FA_SUMMARY_HEADER)
        if self._mode == "screening":
            # Screening protocol comes from SCREENING_MECH_TASKS (AROM only).
            # limb == afflimb in screening, so the affected gate always passes;
            # gated=False keeps it explicit.
            for _m, _taskgroups in pfadef.SCREENING_MECH_TASKS.items():
                for _group in _taskgroups:
                    for _t in _group:
                        _dframe = self._add_rows(_dframe, _m, _t, gated=False)
        else:
            for _m in pfadef.MECHANISMS:
                for _t in pfadef.MECH_TASKS[_m][0]:
                    _dframe = self._add_rows(_dframe, _m, _t)
                for _tasks in pfadef.MECH_TASKS[_m][1:]:
                    random.shuffle(_tasks)
                    for _t in _tasks:
                        _dframe = self._add_rows(_dframe, _m, _t)
        _dframe.to_csv(self.filename, sep=",", index=None)

    def _add_rows(self, dframe, mechname, taskname, gated=True):
        if gated and not pfadef.is_task_included(
            taskname=taskname, limb=self._limb, afflimb=self._afflimb
        ):
            return dframe
        # Screening is a quick single-trial sweep (AROM only); assessment runs
        # the full per-task trial count.
        _n = 1 if self._mode == "screening" else pfadef.get_task_constants(taskname).NO_OF_TRIALS
        return pd.concat(
            [
                dframe,
                pd.DataFrame.from_dict(
                    {
                        "session": pd.Series([pd.NA], dtype="string"),
                        "mechanism": pd.Series([mechname], dtype="string"),
                        "task": pd.Series([taskname], dtype="string"),
                        "ntrial": pd.Series([_n], dtype="Int64"),
                        "rawfile": pd.Series([pd.NA], dtype="string"),
                        "summaryfile": pd.Series([pd.NA], dtype="string"),
                        "mechcomment": pd.Series([pd.NA], dtype="string"),
                        "taskcomment": pd.Series([pd.NA], dtype="string"),
                        "status": pd.Series([pd.NA], dtype="string"),
                    }
                ),
            ],
            ignore_index=True,
        )


class PlutoAssessmentDetailsData(object):
    """Class to store the details of the assessment data."""

    def __init__(self, subjid, mode, domlimb, afflimb, slimb, timepoint, basedir):
        self._subjid = subjid
        self._mode = mode
        self._domlimb = domlimb
        self._afflimb = afflimb
        self._limb = slimb
        self._timepoint = timepoint
        self._basedir = basedir

        # Read the summary file.
        # Create the assessment details dictionary.
        self._create_assessment_details_dict()

        # Create the protocol summary file.
        self.create_assessment_detail_file()

        # Initialize the mechanism and task.
        self._mech = None
        self._task = None

    @classmethod
    def from_file(cls, filename):
        """Read-only view of an existing details JSON, for showing the stats of
        a session that is already finished.

        Nothing is written: __init__ creates the file when it is missing, which
        would plant an empty details JSON next to a completed session just for
        looking at it, so the instance is built directly from the file instead.
        Only the get_* readers are usable on the result — it has no basedir, so
        write_to_disk() has nowhere to go."""
        _obj = cls.__new__(cls)
        with open(filename, "r") as fh:
            _obj._val = json.load(fh)
        _obj._mech = None
        _obj._task = None
        return _obj

    @property
    def mech(self):
        return self._mech

    @mech.setter
    def mech(self, value):
        self._mech = value
        for k in self._val.keys():
            if self._mech not in self._val[k]:
                self._val[k][self._mech] = []

    @property
    def task(self):
        return self._task

    @property
    def val(self):
        return self._val

    @property
    def filename(self):
        if self._mode == "screening":
            _name = f"{self._subjid}_{self._limb}_screening_details.json"
        else:
            _name = f"{self._subjid}_{self._limb}_{self._timepoint}_details.json"
        return pathlib.Path(self._basedir, _name).as_posix()

    def __getitem__(self, key):
        return self._val[key]

    #
    # Supporting functions
    #
    def set_mechanism(self, value):
        self._mech = value
        # Check if mechanism exists in the data.
        if self._mech not in self._val:
            # If not, create a new entry for the mechanism.
            self._val[self._mech] = {"status": "Incomplete", "tasks": {}}
        self.write_to_disk()

    def skip_mechanism(self, value):
        self._mech = value
        if self._mech not in self._val:
            # If not, create a new entry for the mechanism.
            self._val[self._mech] = {"status": "Skipped", "tasks": {}}
        self.write_to_disk()

    def set_task(self, value):
        self._task = value
        self.write_to_disk()

    def skip_task(self, taskname, session, comment):
        self._val[self._mech]["tasks"][taskname].append(
            {"session": session, "taskcomment": comment, "status": "Skipped"}
        )
        # Now skip all the other INCOMPLETE tasks that depend on this task.
        _othertasks = [
            _t for _t in self._val[self._mech]["tasks"].keys() if _t != taskname
        ]
        for _ot in _othertasks:
            if taskname in pfadef.TASK_DEPENDENCIES[_ot]["depends_on"]:
                self._val[self._mech]["tasks"][_ot].append(
                    {
                        "session": session,
                        "taskcomment": f"{taskname} skipped. [{comment.replace(',', ' ')}]",
                        "status": "Excluded",
                    }
                )
        # Check of the current mechanism is complete.
        self._update_mechanism_status()
        self.write_to_disk()
        self._task = None

    def get_arom(self):
        """Get the AROM data for the current mechanism."""
        if self._mech is None:
            raise ValueError("Mechanism not set. Cannot get AROM data.")
        try:
            return self._val[self._mech]["tasks"]["AROM"][-1]["rom"]
        except KeyError:
            return pdef.get_range_for_mechanism(self._mech)

    def get_arom_if_completed(self):
        """Return the AROM ROM (best cycle) only if AROM was actually
        completed for the current mechanism. Returns None if AROM was skipped,
        terminated, rejected, or never recorded — so callers (e.g. PROM) can
        omit AROM-derived boundaries when the subject did not qualify."""
        if self._mech is None:
            raise ValueError("Mechanism not set. Cannot get AROM data.")
        try:
            _entry = self._val[self._mech]["tasks"]["AROM"][-1]
        except (KeyError, IndexError):
            return None
        if _entry.get("status") != pfadef.AssessStatus.COMPLETE.value:
            return None
        _rom = _entry.get("rom")
        # Valid ROM is a [min, max] pair (skipped trials leave nan/None).
        if isinstance(_rom, (list, tuple)) and len(_rom) == 2:
            return _rom
        return None

    def get_arom_for_mech(self, mech):
        """Return the recorded AROM [min, max] for any mechanism if its AROM was
        completed, else None. Unlike get_arom_if_completed this does not depend
        on the currently-selected mechanism — used for the screening eligibility
        readout across all mechanisms."""
        try:
            _entry = self._val[mech]["tasks"]["AROM"][-1]
        except (KeyError, IndexError):
            return None
        if _entry.get("status") != pfadef.AssessStatus.COMPLETE.value:
            return None
        _rom = _entry.get("rom")
        if isinstance(_rom, (list, tuple)) and len(_rom) == 2:
            return _rom
        return None

    # Outcomes an AROM attempt can end in, as recorded in the details JSON. A
    # task the subject could not finish inside AROM.TRIAL_TIME_LIMIT is logged
    # Skipped by the terminate path, and Terminated by the old GUI's dialog —
    # both mean "attempted and failed", which is not the same as never tried.
    AROM_FAILED_STATUSES = (
        pfadef.AssessStatus.SKIPPED.value,
        pfadef.AssessStatus.TERMINATED.value,
    )

    def get_arom_summary(self):
        """Per-mechanism AROM outcome for the end-of-session readout.

        Maps each mechanism to {value, unit, outcome}, where outcome is:
          "complete"      — AROM recorded; value is the range in unit
          "failed"        — attempted but not finished in the time limit
          "not attempted" — no AROM entry at all (never reached, or not in this
                            session's protocol)
        value is None unless the outcome is "complete"."""
        _out = {}
        for _m in pfadef.MECHANISMS:
            _rom = self.get_arom_for_mech(_m)
            if _rom is not None:
                _outcome, _val = "complete", abs(_rom[1] - _rom[0])
            else:
                try:
                    _status = self._val[_m]["tasks"]["AROM"][-1].get("status")
                except (KeyError, IndexError):
                    _status = None
                _outcome = (
                    "failed" if _status in self.AROM_FAILED_STATUSES
                    else "not attempted"
                )
                _val = None
            _out[_m] = {
                "value": _val,
                "unit": pfadef.MECH_UNITS[_m],
                "outcome": _outcome,
            }
        return _out

    def get_screening_eligibility(self):
        """Compute screening eligibility from recorded AROM. A subject is
        eligible if ANY mechanism's AROM range meets its threshold (joints in
        deg, HOC in cm). Returns (eligible, stats) where stats is
        get_arom_summary() with each mechanism's threshold and pass flag added.
        Only a completed AROM can pass — a failed or unattempted one cannot."""
        _stats = self.get_arom_summary()
        _eligible = False
        for _m, _s in _stats.items():
            _thresh = pfadef.SCREENING_AROM_THRESHOLDS[_m]
            _passed = _s["outcome"] == "complete" and _s["value"] >= _thresh
            if _passed:
                _eligible = True
            _s["threshold"] = _thresh
            _s["pass"] = _passed
        return _eligible, _stats

    def get_prom(self):
        """Get the PROM data for the current mechanism."""
        if self._mech is None:
            raise ValueError("Mechanism not set. Cannot get PROM data.")
        try:
            return self._val[self._mech]["tasks"]["PROM"][-1]["rom"]
        except KeyError:
            return pdef.get_range_for_mechanism(self._mech)

    def update(
        self,
        session: str,
        tasktime: str,
        rawfile: str,
        summaryfile: str,
        taskcomment: str = "",
        status: str = "",
        romval: list = None,
    ):
        """Update the ROM summary data."""
        if self._mech is None or self._task is None:
            raise ValueError("Mechanism or task not set. Cannot update ROM data.")
        # Update value
        self._val[self._mech]["tasks"][self._task].append(
            {
                "session": session,
                "tasktime": tasktime,
                "rawfile": rawfile,
                "summaryfile": summaryfile,
                "taskcomment": taskcomment.replace(",", " "),
                "status": status,
            }
        )
        if romval is not None:
            _temp = [_v for _v in romval if len(_v) == 2]
            self._val[self._mech]["tasks"][self._task][-1]["romval"] = romval
            self._val[self._mech]["tasks"][self._task][-1]["rom"] = (
                np.mean(np.array(_temp), axis=0).tolist()
                if len(_temp) != 0
                else float("nan")
            )
        # Check of the current mechanism is complete.
        self._update_mechanism_status()
        # Write to disk
        self.write_to_disk()

    def _update_mechanism_status(self):
        # True -> every task finished cleanly, False -> at least one still open,
        # None -> something was skipped or excluded, so the mechanism is only
        # partially complete.
        _completed = True
        for task in self._val[self._mech]["tasks"]:
            if len(self._val[self._mech]["tasks"][task]) == 0:
                _completed = False
                break
            if (
                self._val[self._mech]["tasks"][task][-1]["status"] == "Rejected"
                or self._val[self._mech]["tasks"][task][-1]["status"] == "Terminated"
            ):
                _completed = False
                break
            if (
                self._val[self._mech]["tasks"][task][-1]["status"] == "Skipped"
                or self._val[self._mech]["tasks"][task][-1]["status"] == "Excluded"
            ):
                _completed = None
                break
        if _completed is True:
            self._val[self._mech]["status"] = "Complete"
        elif _completed is False:
            self._val[self._mech]["status"] = "Incomplete"
        else:
            self._val[self._mech]["status"] = "Partially Complete"

    def _create_assessment_details_dict(self):
        self._val = {
            "subj": self._subjid,
            "mode": self._mode,
            "domlimb": self._domlimb,
            "afflimb": self._afflimb,
            "limb": self._limb,
        }
        if self._mode == "screening":
            for mech in pfadef.MECHANISMS:
                self._val[mech] = {"status": "Incomplete", "tasks": {"AROM": []}}
            return
        for mech in pfadef.MECHANISMS:
            self._val[mech] = {"status": "Incomplete", "tasks": {}}
            for task in pfadef.MECH_TASKS[mech][0]:
                if pfadef.is_task_included(
                    taskname=task, limb=self._limb, afflimb=self._afflimb
                ):
                    self._val[mech]["tasks"][task] = []
            for task_group in pfadef.MECH_TASKS[mech][1:]:
                for task in task_group:
                    if pfadef.is_task_included(
                        taskname=task, limb=self._limb, afflimb=self._afflimb
                    ):
                        self._val[mech]["tasks"][task] = []

    #
    # Data logging functions
    #
    def create_assessment_detail_file(self):
        if pathlib.Path(self.filename).exists():
            with open(self.filename, "r") as fh:
                self._val = json.load(fh)
        else:
            self.write_to_disk()

    def write_to_disk(self):
        """Write the ROM data to disk."""
        with open(self.filename, "w") as f:
            json.dump(self._val, f, indent=4)


class DataFrameModel(QAbstractTableModel):
    def __init__(self, df, parent=None):
        super().__init__(parent)
        self._df = df

    def rowCount(self, parent=None):
        return len(self._df.index)

    def columnCount(self, parent=None):
        return len(self._df.columns)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None

        if role == Qt.DisplayRole:
            value = self._df.iloc[index.row(), index.column()]
            return str(value)
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole:
            if orientation == Qt.Horizontal:
                return str(self._df.columns[section])
            else:
                return str(self._df.index[section])

        elif role == Qt.FontRole:
            font = QtGui.QFont()
            font.setBold(True)
            return font

        return None
