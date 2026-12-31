"""Choose the DVD for one episode: a file found by its episode number, one you browse to, or "no DVD"."""
from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from fstk.ui.colours import readable
from fstk.ui.services import Services

VIDEO_FILTER = "Video (*.mkv *.mp4 *.m4v *.mov *.ts *.m2ts *.vob *.iso);;All files (*)"
#: a search gives up after this long and keeps what it found (a share with years of backups never ends)
SEARCH_TIME_LIMIT_S = 60.0
#: searches still running after their window closed or a new search began: kept until they finish (they stop at
#: the next folder); their threads never hold up quitting the app
_RUNNING: set = set()


class _Search(QObject):
    """The folder search, off the window's thread (Minty 2026-12-21: searching a Time Capsule share on the window's
    thread froze it for a minute and the system offered to force-quit the app)."""

    # each carries the search's number, so a window takes only its current search's news; connected to the
    # window's own methods, Qt queues them onto the window's thread and drops them once the window is gone
    progress = Signal(int, int, int)            # search, folders looked in, files found
    finished_with = Signal(int, object, str)    # search, SearchResult or None (folder unreachable), the folder
    _numbers = 0

    def __init__(self, services: Services, episode: str, folder: str, any_video: bool):
        super().__init__()
        self.services, self.episode, self.folder, self.any_video = services, episode, folder, any_video
        self.canceled = False
        _Search._numbers += 1
        self.number = _Search._numbers

    def start(self) -> None:
        _RUNNING.add(self)
        threading.Thread(target=self._run, name="dvd-search", daemon=True).start()

    def _run(self) -> None:
        try:
            try:
                reachable = Path(self.folder).is_dir()
            except OSError:
                reachable = False
            if not reachable:
                self.finished_with.emit(self.number, None, self.folder)
                return
            hits = self.services.dvd_search(self.episode, self.folder, any_video=self.any_video,
                                            time_limit_s=SEARCH_TIME_LIMIT_S, cancel=lambda: self.canceled,
                                            on_progress=lambda n, k: self.progress.emit(self.number, n, k))
            self.finished_with.emit(self.number, hits, self.folder)
        finally:
            _RUNNING.discard(self)


class _Aside(QObject):
    """One piece of work that asks the DVD's drive, off the window's thread (Legion 2026-12-30: with the DVD on another
    computer's drive and its copy under way, the window stood still 10 s at a time for five minutes)."""

    over = Signal(object, object)               # this, the exception or None

    def __init__(self, work, then):
        super().__init__()
        self.work, self.then = work, then

    def start(self, on_over) -> None:
        self.over.connect(on_over, Qt.ConnectionType.QueuedConnection)
        _RUNNING.add(self)
        threading.Thread(target=self._run, name="dvd-choice", daemon=True).start()

    def _run(self) -> None:
        exc = None
        try:
            self.work()
        except Exception as e:                              # shown by the window
            exc = e
        try:
            self.over.emit(self, exc)
        finally:
            _RUNNING.discard(self)


class DvdDialog(QDialog):
    def __init__(self, services: Services, episode: str, actor: str, parent=None):
        super().__init__(parent)
        self.services, self.episode, self.actor = services, episode, actor
        self.changed = False
        self.recording = False                              # a choice is being recorded; the window closes after it
        self._close_with: int | None = None
        self._search: _Search | None = None
        self.setWindowTitle(f"DVD for {episode}")
        self.resize(760, 460)
        outer = QVBoxLayout(self)
        # what is recorded, first: the file, whether it can be reached, and whether its opening pack is saved
        card = QFrame()
        card.setObjectName("dvdCard")
        card.setStyleSheet("#dvdCard { border: 1px solid #a2afdb; border-radius: 4px; background: palette(base); }")
        cl = QVBoxLayout(card)
        self.state = QLabel("")
        self.state.setWordWrap(True)
        self.state.setStyleSheet("font-weight: 600;")
        self.facts = QLabel("")
        self.facts.setWordWrap(True)
        self.facts.setTextFormat(Qt.TextFormat.RichText)
        cl.addWidget(self.state)
        cl.addWidget(self.facts)
        about = QLabel("The DVD is the independent reference for this episode's alignment, audio and subtitles. "
                       "It is never used as a picture source unless you choose it frame by frame.")
        about.setWordWrap(True)
        cl.addWidget(about)
        self.change_button = QPushButton("Change DVD…")
        self.change_button.setCheckable(True)
        self.change_button.toggled.connect(self._show_chooser)
        crow = QHBoxLayout()
        crow.addStretch(1)
        crow.addWidget(self.change_button)
        cl.addLayout(crow)
        card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        outer.addWidget(card)
        self.chooser = QFrame()
        lay = QVBoxLayout(self.chooser)
        lay.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.chooser, 1)
        self.spacer = QWidget()                          # takes the room while the search is closed
        outer.addWidget(self.spacer, 1)

        row = QHBoxLayout()
        self.folder = QLineEdit(str((services.profile.sources or {}).get("dvd_root") or ""))
        self.folder.setPlaceholderText("Folder to search (a DVD rips folder, local, mapped drive or share)")
        self.folder.returnPressed.connect(self.search)
        self.folder.textChanged.connect(lambda *_: self._update_remember())
        self.browse_folder = QPushButton("Folder…")
        self.browse_folder.clicked.connect(self._browse_folder)
        self.search_button = QPushButton("Search")
        self.search_button.clicked.connect(lambda: self._stop_search() if self._search else self.search())
        self.remember = QPushButton("Remember folder")
        self.remember.clicked.connect(self.remember_folder)
        for w in (self.folder, self.browse_folder, self.search_button, self.remember):
            row.addWidget(w)
        lay.addLayout(row)
        self.every = QCheckBox("List every video file, not only those named with the episode number")
        self.every.toggled.connect(self.search)
        lay.addWidget(self.every)
        self.status = QLabel("")
        lay.addWidget(self.status)
        self.found = QListWidget()
        self.found.itemDoubleClicked.connect(lambda *_: self.use_selected())
        lay.addWidget(self.found, 1)

        buttons = QHBoxLayout()
        self.use_button = QPushButton("Use selected file")
        self.use_button.clicked.connect(self.use_selected)
        self.file_button = QPushButton("Choose a file…")
        self.file_button.clicked.connect(self.choose_file)
        self.none_button = QPushButton("This episode has no DVD")
        self.none_button.clicked.connect(self.no_dvd)
        self.close_button = QPushButton("Close")
        self.close_button.clicked.connect(self.accept)
        for w in (self.use_button, self.file_button, self.none_button):
            buttons.addWidget(w)
        buttons.addStretch(1)
        lay.addLayout(buttons)
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        bottom.addWidget(self.close_button)
        outer.addLayout(bottom)

        self.folder.setToolTip("Where to look for this episode's DVD file. Starts as the DVD folder in Settings → Folders.")
        self.browse_folder.setToolTip("Pick the folder to search.")
        self.search_button.setToolTip("Look under this folder for video files named with the episode number.")
        self.remember.setToolTip("Save this folder as the DVD folder in Settings → Folders, so every episode starts here.")
        self.every.setToolTip("Show every video file under the folder, for a rip whose name does not carry S01E20-style numbering.")
        self.found.setToolTip("Matching files. Double-click one to use it for this episode.")
        self.use_button.setToolTip("Record the selected file as this episode's DVD.")
        self.file_button.setToolTip("Pick the DVD file yourself, from anywhere this computer can reach.")
        self.none_button.setToolTip("Record that no DVD exists for this episode: it takes the LaserDisc-only route.")
        self.close_button.setToolTip("Close this window.")
        self.change_button.setToolTip("Search for another file, pick one, or record that this episode has no DVD.")
        from fstk.ui.tips import apply_common

        apply_common(self)
        self._copy_seen: tuple | None = None
        self._aside(lambda: self.services.start_due_dvd_copy(self.episode, actor=self.actor), lambda _exc: None)
        self._show_state()
        self._update_remember()
        recorded = self.services.dvd_status(self.episode)
        # a DVD already recorded: lead with it; the search opens on "Change DVD…"
        self.change_button.setChecked(recorded["state"] != "set")
        self._show_chooser(recorded["state"] != "set")
        self._copy_timer = QTimer(self)                        # the copy's percentage while this window is open
        self._copy_timer.timeout.connect(self._refresh_copy)
        self._copy_timer.start(1000)
        if self.folder.text().strip():
            self.search()
        elif recorded["state"] == "set":
            self._show_recorded(recorded["path"])          # no DVD folder set: show where the recorded file lives
        else:
            self.status.setText("No DVD folder is set. Type or choose a folder and press Remember folder, or pick a file.")

    def _show_chooser(self, on: bool) -> None:
        self.chooser.setVisible(on)
        self.spacer.setVisible(not on)
        self.resize(self.width(), 460 if on else 230)
        self.change_button.setText("Hide the search" if on else "Change DVD…")

    def _facts(self, st: dict) -> str:
        if st["state"] != "set":
            return ""
        size = self.services.dvd_size(st["path"])
        if size is None:
            reach = "looking for the file…"
        elif size >= 0:
            reach = f"{size / 2**30:.2f} GiB, reachable"
        else:
            reach = (f"<span style='color:{readable('#c62828').name()}'>not reachable from this computer "
                     "now</span>")
        pack = ""
        try:
            if not self.services.app_prefs().get("developer_mode"):
                raise LookupError("opening packs are a contributor's tool")   # Settings › General › Developer mode
            target = self.services.opening_pack_target(self.episode)
            pack = ("opening pack saved" if self.services.seen.get(("pack", str(target)), target.is_file, False) else
                    "no opening pack yet (save one from the DVD probe step once it has run)")
        except Exception:  # the pack location is a convenience; the DVD record stands without it
            pack = ""
        return reach + (f" · {pack}" if pack else "") + self._copy_words()

    def _copy_words(self) -> str:
        """Where the local copy stands and where it is (Settings › Folders; the place: owner 2026-12-24)."""
        from html import escape

        copy = self.services.dvd_local_copy(self.episode)
        where = escape(copy["path"])
        words = {
            "": "",
            "here": f"<b>Local copy:</b> {where}<br>Copied from {escape(copy['original'])} and checked. Every step reads "
                    "the copy.",
            "copying": f"<b>Local copy:</b> {escape(copy['line'])}, to {where}",
            "due": f"<b>Local copy:</b> not made yet. It goes to {where} before the finished-file run starts.",
            "failed": f"<b>Local copy:</b> none. {escape(copy['line'])}. The run reads the DVD where it is.",
            "own": "<b>Local copy:</b> not needed, the file is in this episode's own folder.",
            "late": "<b>Local copy:</b> none. A run of this episode has already read the DVD where it is, and keeps to it.",
        }[copy["state"]]
        return f"<br>{words}" if words else ""

    def _refresh_copy(self) -> None:
        job = self.services.dvd_copies.get(self.episode)
        st = self.services.dvd_status(self.episode)
        now = ((job.state, job.done) if job is not None else None, self.services.dvd_local_copy(self.episode)["state"],
               self.services.dvd_size(st["path"]) if st["state"] == "set" else None)
        if now != self._copy_seen:
            self._copy_seen = now
            self._show_state()

    def _show_state(self) -> None:
        st = self.services.dvd_status(self.episode)
        self.facts.setText(self._facts(st))
        self.facts.setVisible(st["state"] == "set")
        self.state.setText({"set": f"Recorded DVD: {st['path']}",
                            "unfiled": "This episode is marked as having a DVD, but no file is recorded. Choose the file below.",
                            "none": "Recorded: this episode has no DVD (LaserDisc-only route).",
                            "unset": "No DVD is recorded for this episode yet. Choose one below, or say it has none."}[st["state"]])

    def _browse_folder(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Folder with DVD rips", self.folder.text())
        if d:
            self.folder.setText(d)
            self.search()

    def search(self, *_args) -> None:
        """Search the folder in the background; the window stays usable and a new search replaces the old one."""
        self.found.clear()
        self._stop_search()
        text = self.folder.text().strip().strip('"')
        if not text:
            self.status.setText("Type or choose a folder to search.")
            return
        worker = _Search(self.services, self.episode, text, self.every.isChecked())
        worker.progress.connect(self._searching, Qt.ConnectionType.QueuedConnection)
        worker.finished_with.connect(self._searched, Qt.ConnectionType.QueuedConnection)
        self._search = worker
        self.status.setText(f"Searching {text} …")
        self.search_button.setText("Stop")
        worker.start()

    def _stop_search(self) -> None:
        if self._search is not None:
            self._search.canceled = True
            self._search = None
        self.search_button.setText("Search")

    def _searching(self, number: int, folders: int, files: int) -> None:
        if self._search is not None and number == self._search.number:
            self.status.setText(f"Searching {self._search.folder} … {folders:,} folders looked in, {files} file(s) "
                                "found")

    def _searched(self, number: int, hits, folder: str) -> None:
        if self._search is None or number != self._search.number:     # an older search, replaced or stopped
            return
        self._search = None
        self.search_button.setText("Search")
        if hits is None:
            self.status.setText("That folder cannot be reached from this computer (is the drive or share connected?).")
            return
        for h in hits:
            self.found.addItem(str(h))
        if hits:
            self.found.setCurrentRow(0)
        stopped = getattr(hits, "stopped", "")
        partly = (f" The search {stopped} ({hits.folders:,} folders looked in); point it at a narrower folder to "
                  "look further." if stopped else "")
        if hits:
            self.status.setText(f"{len(hits)} file(s) found; choose one.{partly}")
        else:
            self.status.setText("Nothing found for this episode number here." + partly + " Tick 'List every video "
                                "file', search another folder, or choose the file yourself.")

    def done(self, result: int) -> None:                   # Close, Esc, the window's X: stop a running search
        self._stop_search()
        if self.recording:
            self._close_with = result
            self.status.setText("Recording the choice; this window closes when that is done …")
            return
        self._copy_timer.stop()                            # (it went on for as long as the app was open)
        super().done(result)

    def _aside(self, work, then) -> None:
        """``work`` off the window's thread, then ``then(exception or None)`` on it."""
        _Aside(work, then).start(self._aside_over)

    def _aside_over(self, aside, exc) -> None:
        aside.then(exc)

    def _record(self, file: str | None) -> None:
        if self.recording:
            return
        self._stop_search()
        self._busy(True)
        self.status.setText(f"Recording {Path(file).name} …" if file else "Recording that there is no DVD …")
        self._aside(lambda: self.services.set_dvd(self.episode, file, self.actor), lambda exc: self._recorded(file, exc))

    def _busy(self, on: bool) -> None:
        self.recording = on
        for w in (self.use_button, self.file_button, self.none_button, self.search_button, self.found):
            w.setEnabled(not on)

    def _recorded(self, file: str | None, exc: Exception | None) -> None:
        self._busy(False)
        if exc is not None:                              # shown, never swallowed: the manifest was not changed
            self._close_with = None                      # the window stays: another file can be chosen
            self.status.setText("Not recorded.")
            QMessageBox.warning(self, "DVD not recorded", str(exc))
            return
        self.changed = True
        self._show_state()
        if file:
            self._show_recorded(str(file))
        else:
            self.status.setText("Recorded: no DVD for this episode.")
        if self._close_with is not None:
            self.done(self._close_with)

    def _show_recorded(self, file: str) -> None:
        """Make the choice visible: the file's folder in the search box, the file listed and selected."""
        if not self.folder.text().strip():
            self.folder.setText(str(Path(file).parent))
        self._stop_search()                              # no new search of the folder for this: list the file
        self.found.clear()
        match = self.found.findItems(file, Qt.MatchFlag.MatchExactly)
        if not match:
            self.found.addItem(file)
            match = self.found.findItems(file, Qt.MatchFlag.MatchExactly)
        self.found.setCurrentItem(match[0])
        self.status.setText(f"Recorded for {self.episode}: {Path(file).name}")
        self._update_remember()

    def _update_remember(self) -> None:
        text = self.folder.text().strip().strip('"')
        self.remember.setEnabled(bool(text) and text != str((self.services.profile.sources or {}).get("dvd_root") or ""))

    def remember_folder(self) -> None:
        text = self.folder.text().strip().strip('"')
        try:
            self.services.set_dvd_root(text)
        except Exception as exc:
            QMessageBox.warning(self, "Folder not saved", str(exc))
            return
        self.status.setText(f"{text} is now the DVD folder for every episode.")
        self._update_remember()

    def use_selected(self) -> None:
        item = self.found.currentItem()
        if item is not None:
            self._record(item.text())

    def choose_file(self) -> None:
        start = self.folder.text().strip() or str(Path.home())
        f, _ = QFileDialog.getOpenFileName(self, "DVD file", start, VIDEO_FILTER)
        if f:
            self._record(f)

    def no_dvd(self) -> None:
        self._record(None)
