"""Run › Check the sound of finished files…: looks for a 5.1 that is silent where the LaserDisc is not
(``fstk.quality.soundcheck``; ADR 0039). It only reads; one file at a time, on its own thread."""
from __future__ import annotations

import contextlib
import logging
import threading
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QObject, Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from fstk.quality import soundcheck

LOG = logging.getLogger("fstk.ui.soundcheck")
INTRO = ("Files finished before version CP311 could have a 5.1 track that goes silent partway, if the DVD could not be read "
         "to its end. This check compares each finished file's 5.1 with its LaserDisc sound. It changes nothing. A file "
         "takes a few minutes; you can go on working, and close this window to stop.")


class _Bridge(QObject):
    listed = Signal(object)
    result = Signal(int, object)
    ended = Signal()


class SoundCheckDialog(QDialog):
    """``find()`` lists the finished files, ``check(path, cancel)`` gives a ``SoundCheck``. The app keeps one and shows it
    again (``refresh``): deleted on closing, it could go while its thread was still reporting to it."""

    def __init__(self, find, check, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Check the sound of finished files")
        self.resize(820, 480)
        self.find, self.check = find, check
        self.files: list[Path] = []
        self.results: dict[int, soundcheck.SoundCheck] = {}
        self.cancel = threading.Event()
        self.thread_: threading.Thread | None = None
        self.bridge = _Bridge(self)
        self.bridge.listed.connect(self._listed, Qt.ConnectionType.QueuedConnection)
        self.bridge.result.connect(self._result, Qt.ConnectionType.QueuedConnection)
        self.bridge.ended.connect(self._ended, Qt.ConnectionType.QueuedConnection)
        lay = QVBoxLayout(self)
        intro = QLabel(INTRO)
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Finished file", "Result"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setToolTip("One row per finished file found on this computer and in the folders you add")
        lay.addWidget(self.table, 1)
        self.status = QLabel("Looking for finished files…")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setToolTip("How many of the files are checked")
        lay.addWidget(self.bar)
        row = QHBoxLayout()
        self.add_button = QPushButton("Add a folder…")
        self.add_button.setToolTip("Also check finished files in a folder you choose, and up to four folders below it")
        self.add_button.clicked.connect(self.add_folder)
        self.start_button = QPushButton("Check")
        self.start_button.setToolTip("Check the listed files that have no result yet")
        self.start_button.clicked.connect(self.start)
        self.start_button.setDefault(True)
        self.add_button.setAutoDefault(False)
        self.stop_button = QPushButton("Stop")
        self.stop_button.setToolTip("Stop after giving up the file being checked; results so far stay listed")
        self.stop_button.clicked.connect(self.cancel.set)
        close = QPushButton("Close")
        close.setToolTip("Close this window; a check that is running stops")
        close.clicked.connect(self.close)
        row.addWidget(self.add_button)
        row.addStretch(1)
        for b in (self.start_button, self.stop_button, close):
            row.addWidget(b)
        lay.addLayout(row)
        self._idle(False)
        self.stop_button.setEnabled(False)
        QCoreApplication.instance().aboutToQuit.connect(self._quit)
        self.refresh()

    def refresh(self) -> None:
        """Look for finished files made since; what is already checked stays."""
        if self.thread_ is None or not self.thread_.is_alive():
            self._idle(False)
            self._list(self.find)

    # ---- the list
    def _list(self, find) -> None:
        def work() -> None:
            try:
                found = find()
            except Exception as exc:
                LOG.warning("finished files could not be listed: %s", exc)
                found = []
            self._emit(self.bridge.listed, found)

        threading.Thread(target=work, name="soundcheck-list", daemon=True).start()

    @staticmethod
    def _emit(signal, *args) -> None:
        with contextlib.suppress(RuntimeError):         # the window closed meanwhile
            signal.emit(*args)

    def _listed(self, found) -> None:
        for p in found:
            if p in self.files:
                continue
            self.files.append(p)
            r = self.table.rowCount()
            self.table.insertRow(r)
            item = QTableWidgetItem(p.name)
            item.setToolTip(str(p))
            self.table.setItem(r, 0, item)
            self.table.setItem(r, 1, QTableWidgetItem("Not checked yet"))
        self._idle(True)
        self.summary()

    def add_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Folder with finished files")
        if folder:
            self._idle(False)
            self.status.setText("Looking for finished files…")
            self._list(lambda: soundcheck.finished_files([Path(folder)]))

    # ---- the check
    def start(self) -> None:
        todo = [(i, p) for i, p in enumerate(self.files) if i not in self.results]
        if not todo or (self.thread_ and self.thread_.is_alive()):
            return
        LOG.info("action sound-check files=%d", len(todo))
        self.cancel.clear()
        self._idle(False)
        self.stop_button.setEnabled(True)
        self.table.item(todo[0][0], 1).setText("Checking…")

        def work() -> None:
            for i, p in todo:
                if self.cancel.is_set():
                    break
                try:
                    res = self.check(p, self.cancel)
                except Exception as exc:
                    if self.cancel.is_set():
                        break
                    res = soundcheck.SoundCheck(p, soundcheck.FAILED, str(exc)[:200])
                self._emit(self.bridge.result, i, res)
            self._emit(self.bridge.ended)

        self.thread_ = threading.Thread(target=work, name="soundcheck", daemon=True)
        self.thread_.start()

    def _result(self, i: int, res) -> None:
        self.results[i] = res
        LOG.info("sound check %s: %s", res.path.name, res.text())
        self.table.item(i, 1).setText(res.text())
        self.table.item(i, 1).setToolTip(res.text())
        following = next((k for k in range(i + 1, len(self.files)) if k not in self.results), None)
        if following is not None and not self.cancel.is_set():
            self.table.item(following, 1).setText("Checking…")
            self.table.scrollToItem(self.table.item(following, 0))
        self.summary()

    def _ended(self) -> None:
        for i in range(len(self.files)):
            if i not in self.results:
                self.table.item(i, 1).setText("Not checked yet")
        self.stop_button.setEnabled(False)
        self._idle(True)
        self.summary()

    def summary(self) -> None:
        n, done = len(self.files), len(self.results)
        self.bar.setRange(0, max(1, n))
        self.bar.setValue(done)
        if not n:
            self.status.setText("No finished files were found on this computer. Add the folder they are in.")
            return
        bad = [r for r in self.results.values() if r.status == soundcheck.SILENT]
        failed = sum(r.status == soundcheck.FAILED for r in self.results.values())
        text = f"{done} of {n} files checked."
        if bad:
            text += (f" {len(bad)} with silence in the 5.1: open the episode and choose Restart from here on "
                     "\"Move DVD 5.1 and subtitles\" to make a new finished file.")
        elif done:
            text += " No silence found in a 5.1."
        if failed:
            text += f" {failed} could not be checked."
        self.status.setText(text)

    def _idle(self, idle: bool) -> None:
        self.add_button.setEnabled(idle)
        self.start_button.setEnabled(idle and len(self.results) < len(self.files))

    def closeEvent(self, event) -> None:
        self.cancel.set()
        super().closeEvent(event)

    def done(self, code: int) -> None:
        self.cancel.set()
        super().done(code)

    def _quit(self) -> None:
        """The app ends: the tool that reads a file ends with it."""
        self.cancel.set()
        if self.thread_ is not None:
            self.thread_.join(timeout=5)
