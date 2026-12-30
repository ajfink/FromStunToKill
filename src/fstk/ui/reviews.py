"""Review windows: EFM capture choice (with A/B audition) and delivery QC review.

Both windows only *show* evidence and *record* human decisions through ``Services``; they never
write the manifest directly. The EFM window turns a choice into an ``efm-select`` plan (the stage
re-verifies every decode before recording it); the delivery window records an approval only for a
QC report that the engine is holding for review, and only when that report has no failing or
unverified gate.

Media playback (QtMultimedia) is created lazily on first use so the windows open on machines or
test runs without an audio/video backend.
"""
from __future__ import annotations

import contextlib
import html
from pathlib import Path
from typing import ClassVar

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QFont, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from fstk.core.errors import FstkError
from fstk.media import manual_fix as mf
from fstk.media.manual_fix import MAX_INTERPOLATE
from fstk.quality.look import MOST_BETWEEN, grab, likeliest, plainly
from fstk.tools.orc_efm import PARETO_METRICS
from fstk.ui.colours import quiet_css, readable
from fstk.ui.flagged import FLAG, Flip, Look, PickDvd, Row, as_made, cells_for, flip_cells, image, read
from fstk.ui.redrawn import RedrawnFrames
from fstk.ui.visual import DetailsToggle, TimelineBar, headline_html, local_time

STATUS_COLOURS = {"PASS": "#2e7d32", "WARN": "#ef6c00", "FAIL": "#c62828", "ERROR": "#6a1b9a", "SKIP": "#616161"}
VIEW_MORE = 8                # frames read at a time when the large view goes on beyond those it has
BY_EYE = "chosen by eye in the final review"            # the reason recorded when a person gives none
EFM_COLUMNS = (("capture", "Capture"), ("assessment", "Assessment"), ("post_c2_data_loss_pct", "Post-C2 %"),
               ("c2_uncorrectable_pct", "C2 unc %"), ("c1_uncorrectable_pct", "C1 unc %"),
               ("missing_sections", "Missing"), ("concealed_samples", "Concealed"), ("muted_samples", "Muted"),
               ("disc_duration", "Disc duration"), ("q_timecodes", "Q timecodes"))


def _fmt_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    return f"{int(seconds // 3600)}:{int(seconds // 60 % 60):02d}:{seconds % 60:06.3f}"


def release_all_media() -> int:
    """Every player in the app lets go of its file (before files are deleted). Returns how many were holding one."""
    from PySide6.QtWidgets import QApplication

    n = 0
    for w in QApplication.allWidgets():
        if isinstance(w, MediaPane) and w.source:
            w.release()
            n += 1
    return n


class MediaPane(QWidget):
    """Lazy QMediaPlayer with a position slider; optional video surface; keeps position on source swap."""

    def __init__(self, *, video: bool = False, parent=None):
        super().__init__(parent)
        self._video = video
        self.player = None
        self.audio_out = None
        self.surface = None
        self._duration_ms = 0
        self.status = QLabel("not loaded")
        self.play_button = QPushButton("Play")
        self.pause_button = QPushButton("Pause")
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 0)
        self.position = QLabel(_fmt_time(0))
        self.play_button.clicked.connect(self.play)
        self.pause_button.clicked.connect(self.pause)
        self.slider.sliderMoved.connect(self.seek_ms)
        self.play_button.setToolTip("Play from the current position.")
        self.pause_button.setToolTip("Pause playback, keeping the position.")
        self.slider.setToolTip("Drag to move through the clip.")
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(0, 0, 0, 0)
        self.video_holder = QVBoxLayout()
        self.layout_.addLayout(self.video_holder, 1)
        row = QHBoxLayout()
        for w in (self.play_button, self.pause_button, self.slider, self.position):
            row.addWidget(w, 1 if w is self.slider else 0)
        self.layout_.addLayout(row)
        self.layout_.addWidget(self.status)
        self.source: str | None = None

    def ensure_player(self) -> bool:
        if self.player is not None:
            return True
        try:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        except ImportError as exc:  # pragma: no cover - depends on the PySide6 build
            self.status.setText(f"playback unavailable: {exc}")
            return False
        self.player = QMediaPlayer(self)
        self.audio_out = QAudioOutput(self)
        self.player.setAudioOutput(self.audio_out)
        if self._video:
            try:
                from PySide6.QtMultimediaWidgets import QVideoWidget

                self.surface = QVideoWidget(self)
                self.surface.setMinimumHeight(240)
                self.video_holder.addWidget(self.surface)
                self.player.setVideoOutput(self.surface)
            except ImportError as exc:  # pragma: no cover
                self.status.setText(f"video unavailable: {exc}")
        self.player.durationChanged.connect(self._on_duration)
        self.player.positionChanged.connect(self._on_position)
        self.player.errorOccurred.connect(lambda *_: self.status.setText(f"playback error: {self.player.errorString()}"))
        return True

    def load(self, path: str, *, keep_position: bool = True) -> None:
        if not Path(path).is_file():
            self.status.setText(f"missing: {path}")
            return
        if not self.ensure_player():
            return
        pos = self.player.position() if keep_position and self.source else 0
        playing = self.is_playing()
        self.source = path
        self.player.setSource(QUrl.fromLocalFile(path))
        self.player.setPosition(pos)
        self.status.setText(Path(path).name)
        if playing:
            self.player.play()

    def release(self) -> None:
        """Stop and let go of the file: Windows cannot delete a file a player still has open (Legion 2026-12-01: an
        approved delivery review kept its last A/V clip open, so Remove left it behind)."""
        if self.player is not None:
            self.player.stop()
            self.player.setSource(QUrl())
        self.source = None
        self.status.setText("not loaded")

    def is_playing(self) -> bool:
        if self.player is None:
            return False
        from PySide6.QtMultimedia import QMediaPlayer

        return self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    def play(self) -> None:
        if self.player is not None and self.source:
            self.player.play()

    def pause(self) -> None:
        if self.player is not None:
            self.player.pause()

    def seek_ms(self, ms: int) -> None:
        if self.player is not None:
            self.player.setPosition(int(ms))

    def seek_s(self, seconds: float) -> None:
        self.seek_ms(int(seconds * 1000))

    def _on_duration(self, ms: int) -> None:
        self._duration_ms = ms
        self.slider.setRange(0, int(ms))

    def _on_position(self, ms: int) -> None:
        if not self.slider.isSliderDown():
            self.slider.setValue(int(ms))
        self.position.setText(_fmt_time(ms / 1000))


# ------------------------------------------------------------------------------ EFM capture review
class EfmCaptureReview(QDialog):
    """Compare every verified EFM decode, audition them A/B at the same position, choose one with a note."""

    plan_ready = Signal(str)

    def __init__(self, services, episode: str, parent=None):
        super().__init__(parent)
        self.services, self.episode = services, episode
        self.setWindowTitle(f"EFM capture review — {episode}")
        self.resize(1100, 720)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.headline = QLabel("")
        self.headline.setWordWrap(True)
        self.headline.setTextFormat(Qt.TextFormat.RichText)
        self.strips_box = QWidget()
        self.strips_layout = QVBoxLayout(self.strips_box)
        self.strips_layout.setContentsMargins(0, 0, 0, 0)
        self.strips_scroll = QScrollArea()
        self.strips_scroll.setWidget(self.strips_box)
        self.strips_scroll.setWidgetResizable(True)
        self.strips: dict[str, tuple] = {}
        self._overviews: dict[str, dict] = {}
        self._waiting = 0
        self.table = QTableWidget(0, len(EFM_COLUMNS) + 1)
        self.table.setHorizontalHeaderLabels([h for _, h in EFM_COLUMNS] + ["Pad frames"])
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.itemSelectionChanged.connect(self.on_select)
        self.media = MediaPane(video=False)
        self.jump = QDoubleSpinBox()
        self.jump.setRange(0, 4 * 3600)
        self.jump.setDecimals(1)
        self.jump.setSuffix(" s")
        go = QPushButton("Go to")
        go.clicked.connect(lambda: self.media.seek_s(self.jump.value()))
        jump_row = QHBoxLayout()
        jump_row.addWidget(QLabel("Audition the selected capture; switching rows keeps the playback position."))
        jump_row.addStretch(1)
        jump_row.addWidget(self.jump)
        jump_row.addWidget(go)
        self.note = QPlainTextEdit()
        self.note.setPlaceholderText("Why this capture? (required for a manual choice, e.g. "
                                     "'L1 has audible dropouts at 12:40; P1 clean there')")
        self.note.setMaximumHeight(70)
        self.choose_button = QPushButton("Choose selected capture")
        self.auto_button = QPushButton("Accept automatic choice")
        self.choose_button.clicked.connect(self.choose)
        self.auto_button.clicked.connect(self.accept_auto)
        from fstk.ui.tips import apply_tips

        apply_tips(self, {
            "table": "One row per EFM decode with its quality measures. Select a row to audition that capture.",
            "headline": "Which capture the app would use, and why, in plain words.",
            "strips_scroll": "One strip per capture: its sound over the whole disc side. Red marks are places where "
                             "the sound suddenly drops out. Click anywhere on a strip to listen to that capture there.",
            "jump": "A position in the audio, in seconds, to jump to.",
            "note": "Why you chose this capture. Required for a manual choice; stored with the decision.",
            "choose_button": "Use the selected capture for this episode. Needs a note explaining why.",
            "auto_button": "Accept the capture fstk picked by its quality measures.",
        })
        go.setToolTip("Jump the playback to the position on the left.")
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setToolTip("Close this window.")
        buttons.rejected.connect(self.reject)
        bottom = QHBoxLayout()
        bottom.addWidget(self.auto_button)
        bottom.addWidget(self.choose_button)
        bottom.addStretch(1)
        bottom.addWidget(buttons)
        self.details = QWidget()
        dl = QVBoxLayout(self.details)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.addWidget(self.table)
        dl.addWidget(self.summary)
        self.details_toggle = DetailsToggle(self.details, "the decoder's measurements")
        lay = QVBoxLayout(self)
        lay.addWidget(self.headline)
        lay.addWidget(QLabel("<b>Listen and compare.</b> Click a strip to hear that capture at that moment; "
                             "red marks are sudden drop-outs."))
        lay.addWidget(self.strips_scroll, 3)
        lay.addLayout(jump_row)
        lay.addWidget(self.media)
        lay.addWidget(self.details_toggle)
        lay.addWidget(self.details, 2)
        lay.addWidget(self.note)
        lay.addLayout(bottom)
        self.data: dict = {}
        import queue

        self._results: queue.Queue = queue.Queue()
        self._poll = QTimer(self)
        self._poll.setInterval(200)
        self._poll.timeout.connect(self._collect)
        self.populate()

    def done(self, result: int) -> None:
        self.media.release()                             # closed windows must not keep a clip open
        super().done(result)

    def populate(self) -> None:
        try:
            self.data = self.services.efm_comparison(self.episode)
        except FstkError as exc:
            self.data = {"rows": [], "problems": [str(exc)], "auto": None, "best": {}, "pads": {}, "wavs": {},
                         "pad_problem": "", "current": None, "labels": []}
        d = self.data
        rows = d["rows"]
        self.table.setRowCount(len(rows))
        bold = QFont()
        bold.setBold(True)
        for i, row in enumerate(rows):
            for j, (key, _) in enumerate(EFM_COLUMNS):
                v = row.get(key)
                item = QTableWidgetItem("—" if v is None else str(v))
                if key in PARETO_METRICS and v is not None and v == d["best"].get(key):
                    item.setFont(bold)
                    item.setForeground(readable("#2e7d32"))
                if key == "capture" and v == d.get("auto"):
                    item.setText(f"{v}  ★ automatic")
                if key == "capture" and v == d.get("current"):
                    item.setText(item.text() + "  (current)")
                item.setData(Qt.ItemDataRole.UserRole, row["capture"])
                self.table.setItem(i, j, item)
            pad = d["pads"].get(row["capture"])
            self.table.setItem(i, len(EFM_COLUMNS), QTableWidgetItem("—" if pad is None else str(pad)))
        lines = []
        if d["problems"]:
            lines.append("Not ready: " + "; ".join(d["problems"]))
        if d["pad_problem"]:
            lines.append("Pad frames unavailable until the stack reference is measured: " + d["pad_problem"])
        if d.get("auto"):
            lines.append(f"Automatic choice: {d['auto']} — {d['auto_note']}")
        elif rows and not d["problems"]:
            lines.append("A report is missing a measure, so nothing can be chosen automatically: re-decode it. "
                         "Green bold = best value in that column.")
        if d.get("current"):
            lines.append(f"Currently recorded: {d['current']}")
        self.summary.setText("\n".join(lines) or "No verified EFM decodes yet.")
        ready = bool(rows) and not d["problems"] and not d["pad_problem"]
        self.auto_button.setEnabled(ready and bool(d.get("auto")))
        self.choose_button.setEnabled(ready)
        if d["problems"] or d["pad_problem"]:
            self.headline.setText(headline_html("NOT READY", "; ".join([*d["problems"], d["pad_problem"]][:2])
                                                or "Not ready.", "bad"))
        elif d.get("auto"):
            self.headline.setText(headline_html("AUTOMATIC CHOICE", f"{d['auto']} — the capture with the least "
                                                "audible damage. Listen to the red places on the others if you "
                                                "want to be sure, then accept or choose another.", "good"))
        elif rows:
            self.headline.setText(headline_html("YOUR CHOICE", "No capture is clearly best: listen and choose one.",
                                                "warn"))
        else:
            self.headline.setText(headline_html("", "No decoded captures yet: press Download and prepare first.", "neutral"))
        self._build_strips(rows)
        if rows:
            self.table.selectRow(0)

    def _build_strips(self, rows: list[dict]) -> None:
        import threading

        from PySide6.QtWidgets import QRadioButton

        from fstk.ui.visual import WaveStrip

        while self.strips_layout.count():
            item = self.strips_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.strips = {}
        from PySide6.QtWidgets import QButtonGroup

        self.capture_group = QButtonGroup(self)
        self.capture_group.setExclusive(True)
        todo = []
        for i, row in enumerate(rows):
            label = row["capture"]
            line = QWidget()
            hl = QHBoxLayout(line)
            hl.setContentsMargins(0, 0, 0, 0)
            name = label + ("  ★" if label == self.data.get("auto") else "") + \
                ("  (in use)" if label == self.data.get("current") else "")
            radio = QRadioButton(name)
            radio.setMinimumWidth(130)
            radio.setToolTip("Choose this capture (★ = the automatic choice).")
            radio.toggled.connect(lambda on, i=i: on and self.table.selectRow(i))
            self.capture_group.addButton(radio, i)
            strip = WaveStrip()
            strip.setToolTip("This capture's sound over the whole side. Click to listen here.")
            strip.clicked.connect(lambda t, label=label, i=i: self._listen(i, label, t))
            words = QLabel(f"{row.get('assessment') or ''}")
            words.setMinimumWidth(190)
            words.setWordWrap(True)
            words.setToolTip("What the drop-out check found in this capture.")
            hl.addWidget(radio)
            hl.addWidget(strip, 1)
            hl.addWidget(words)
            self.strips_layout.addWidget(line)
            self.strips[label] = (radio, strip, words)
            wav = self.data.get("wavs", {}).get(label)
            if label in self._overviews:
                self._show_overview(label, self._overviews[label], "")
            elif wav and Path(wav).is_file():
                todo.append((label, wav))
            else:
                strip.set_overview(None, "no decoded audio")
        self.strips_layout.addStretch(1)
        if todo:
            def work(jobs=tuple(todo)):
                for label, wav in jobs:
                    try:
                        self._results.put((label, self.services.efm_overview(self.episode, label, wav), ""))
                    except Exception as exc:  # unreadable WAV: say so on its strip, keep the others
                        self._results.put((label, None, f"cannot read the audio: {exc}"))

            self._waiting = len(todo)
            threading.Thread(target=work, name="efm-overview", daemon=True).start()
            self._poll.start()

    def _collect(self) -> None:
        """Show each capture's strip as soon as its audio has been read (the reading runs in the background)."""
        import queue

        while True:
            try:
                label, doc, message = self._results.get_nowait()
            except queue.Empty:
                break
            self._waiting -= 1
            if doc is not None:
                self._overviews[label] = doc
            self._show_overview(label, doc, message)
        if self._waiting <= 0:
            self._poll.stop()

    def _show_overview(self, label: str, doc: dict | None, message: str) -> None:
        from fstk.media.audio_overview import describe
        from fstk.ui.visual import tone_colour

        if label not in self.strips:
            return
        _radio, strip, words = self.strips[label]
        strip.set_overview(doc, message)
        if doc is not None:
            text, tone = describe(doc)
            words.setText(f"<span style='color:{readable(tone_colour(tone)).name()};font-weight:600'>{text}</span>")

    def _listen(self, row: int, label: str, seconds: float) -> None:
        """Choose the capture and play it from just before the clicked moment."""
        self.table.selectRow(row)
        wav = self.data.get("wavs", {}).get(label)
        if not wav:
            return
        self.media.load(wav, keep_position=False)
        self.media.seek_s(max(0.0, seconds - 1.0))
        self.media.play()
        with contextlib.suppress(RuntimeError, TypeError):
            self.media.play_button.clicked.disconnect()
        self.media.play_button.clicked.connect(self.media.play)
        for other, (_r, strip, _w) in self.strips.items():
            strip.set_cursor(seconds if other == label else None)

    def selected_capture(self) -> str | None:
        items = self.table.selectedItems()
        return items[0].data(Qt.ItemDataRole.UserRole) if items else None

    def on_select(self) -> None:
        label = self.selected_capture()
        if label in self.strips and not self.strips[label][0].isChecked():
            self.strips[label][0].setChecked(True)
        if label and label in self.data.get("wavs", {}) and self.media.player is not None:
            self.media.load(self.data["wavs"][label], keep_position=True)
        elif label and label in self.data.get("wavs", {}):
            self.media.status.setText(f"{label}: {Path(self.data['wavs'][label]).name} (press Play)")
            self.media.play_button.clicked.disconnect()
            self.media.play_button.clicked.connect(self._first_play)

    def _first_play(self) -> None:
        label = self.selected_capture()
        if label:
            self.media.load(self.data["wavs"][label], keep_position=False)
            self.media.play()
        self.media.play_button.clicked.disconnect()
        self.media.play_button.clicked.connect(self.media.play)

    def _emit_plan(self, capture: str | None, note: str) -> None:
        try:
            path = self.services.write_efm_select_plan(self.episode, capture=capture, note=note)
        except FstkError as exc:
            QMessageBox.warning(self, "Choice not recorded", str(exc))
            return
        self.plan_ready.emit(str(path))
        self.accept()

    def choose(self) -> None:
        label = self.selected_capture()
        if label:
            self._emit_plan(label, self.note.toPlainText())

    def accept_auto(self) -> None:
        self._emit_plan(None, "")


# ------------------------------------------------------------------------------ delivery review
VERDICT_CHOICES = (("", "— not checked —"), ("ok", "In sync"), ("early", "Audio too early"),
                   ("late", "Audio too late"))


#: what the measurement of film and video calls a scene, in plain words
MEASURED = {"30p": "video, 30 pictures a second", "60i": "video, 60 pictures a second",
            "video over film": "a video effect laid over film"}
#: how the finished file has a scene now
SCENE_NOW = {"real": "", "redrawn": " · <b>interpolated</b> in the finished file",
             "interpolated": " · interpolated the older way (MVTools) in the finished file"}


def _runs(frames: dict[int, dict]) -> list[tuple[int, int, dict]]:
    """Frames next to each other that are mended the same way, as (first, last, how). Spots copied from the same side belong
    together when they lie at one place: the whole run then takes them from the first good frame."""
    out: list[tuple[int, int, dict]] = []
    for k in sorted(frames):
        f = frames[k]
        if out and out[-1][1] == k - 1 and (out[-1][2]["action"], out[-1][2]["src"]) == (f["action"], f["src"]) and \
                out[-1][2].get("dvd_frame") is None and f.get("dvd_frame") is None:              # a picked frame stands alone
            a, _b, old = out[-1]
            if old["rect"] == f["rect"]:
                out[-1] = (a, k, old)
                continue
            if f["action"] == "ld-patch" and mf.meet(old["rect"], f["rect"]):
                (x0, y0, w0, h0), (x1, y1, w1, h1) = old["rect"], f["rect"]
                x, y = min(x0, x1), min(y0, y1)
                out[-1] = (a, k, {**old, "rect": (x, y, max(x0 + w0, x1 + w1) - x, max(y0 + h0, y1 + h1) - y)})
                continue
        out.append((k, k, dict(f)))
    return out


class DeliveryReview(QDialog):
    """The delivery A/V check (owner decision 2026-11-21: the only human review).

    The QC report offers several 15 s chunks spread over the episode. The reviewer plays each and
    marks it *in sync*, *audio too early* or *audio too late*. **Approve** needs every chunk in
    sync and no failed gate. **Rerun with sound corrections** records the marks, and the app solves the
    timing correction, rebuilds the audio and remux, reruns QC, and offers new chunks.

    ``frames``: the same window before the encode (ADR 0054), for that review: only the frames, read from the script the
    encode will read. There is no finished file yet, so nothing to play and no sync to judge.
    """

    decided = Signal(str)
    plan_ready = Signal(str)
    preview_ready = Signal(str)                          # short work that leaves this window open

    def __init__(self, services, episode: str, *, actor: str, parent=None, frames=None):
        super().__init__(parent)
        self.services, self.episode, self.actor = services, episode, actor
        self.frames = frames
        self.setWindowTitle(f"Look at the frames — {episode}" if frames else f"Sync check and approval — {episode}")
        self.resize(1240, 800)
        self.reports = QComboBox()
        self.reports.currentIndexChanged.connect(self.load_report)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.headline = QLabel("")
        self.headline.setWordWrap(True)
        self.headline.setTextFormat(Qt.TextFormat.RichText)
        self.timeline = TimelineBar()
        self.timeline.tick_clicked.connect(self._timeline_tick)
        self.timeline.clicked.connect(self.play_at)
        self.chunk_row = QHBoxLayout()
        self.chunk_buttons: list[QPushButton] = []
        self.current = -1
        self._marks: dict[int, str] = {}
        self.now_label = QLabel("Pick a chunk to watch.")
        self.now_label.setWordWrap(True)
        self.mark_ok = QPushButton("✓  In sync")
        self.mark_early = QPushButton("Sound comes too early")
        self.mark_late = QPushButton("Sound comes too late")
        for b, v, colour in ((self.mark_ok, "ok", "#2e7d32"), (self.mark_early, "early", "#ef6c00"),
                             (self.mark_late, "late", "#ef6c00")):
            b.setMinimumHeight(40)
            b.setStyleSheet(f"QPushButton {{ font-weight: 600; border: 2px solid {colour}; border-radius: 6px; "
                            "padding: 4px 12px; }")
            b.clicked.connect(lambda _c=False, v=v: self.mark(v))
        self.gates = QTableWidget(0, 3)
        self.gates.setHorizontalHeaderLabels(["Gate", "Status", "Detail"])
        self.gates.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.gates.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.gates.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.gates.verticalHeader().setVisible(False)
        self.gates.setWordWrap(True)
        self.intervals = QListWidget()
        self.intervals.itemDoubleClicked.connect(self.play_interval)
        self.media = MediaPane(video=True)
        self.warnings = QPlainTextEdit()
        self.warnings.setReadOnly(True)
        self.warnings.setMaximumHeight(90)
        self.approve_button = QPushButton("Approve delivery")
        self.rerun_button = QPushButton("Rerun with sound corrections")
        self.reject_button = QPushButton("Reject…")
        from fstk.ui.tips import apply_tips

        apply_tips(self, {
            "reports": "The QC reports for this episode, newest first.",
            "headline": "Where this delivery stands, in plain words.",
            "timeline": "The whole episode. Markers are the chunks to watch (gray: not judged yet, green: in sync, "
                        "orange: out of step); red stretches are places the checks want you to look at. Click to "
                        "play there.",
            "now_label": "The chunk you are judging.",
            "mark_ok": "Picture and sound are in step for this chunk. The next chunk starts by itself.",
            "mark_early": "You hear the sound before you see it (for example the voice before the lips move).",
            "mark_late": "You see it before you hear it (the lips move, then the voice comes).",
            "gates": "Every automatic check with its result. The A/V check below needs your eyes.",
            "intervals": "Places the checks flagged for a look (for example black frames inside a repaired frame "
                         "range). Double-click to play.",
            "warnings": "Anything that stops you approving yet.",
            "approve_button": "Accept this delivery. Needs every chunk marked in sync; your name is recorded.",
            "rerun_button": "Re-run the audio with a correction measured from the chunks you marked early or late "
                            "(audio only; the video is not re-encoded).",
            "reject_button": "Record that this delivery is not usable, with your reason. Nothing runs by itself: fix "
                             "what was wrong, then run the step again (Restart from here) or press Make the "
                             "finished file.",
        })
        self.approve_button.clicked.connect(lambda: self.decide("APPROVED"))
        self.rerun_button.clicked.connect(self.rerun)
        self.reject_button.clicked.connect(lambda: self.decide("REJECTED"))
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.button(QDialogButtonBox.StandardButton.Close).setToolTip("Close this window.")
        close.rejected.connect(self.reject)

        self.details = QWidget()
        dl = QVBoxLayout(self.details)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.addWidget(self.gates, 2)
        dl.addWidget(QLabel("Places the checks flagged (double-click to play):"))
        dl.addWidget(self.intervals, 1)
        dl.addWidget(self.warnings)
        self.details_toggle = DetailsToggle(self.details, "the automatic checks")
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(self.headline)
        self.sync_title = QLabel("<b>1. Check sync</b> (required): watch each chunk, then say whether picture and sound "
                                 "are in step.")
        ll.addWidget(self.sync_title)
        self.sync_count = QLabel("")                     # "4 of 6 chunks marked in sync" (UI plan #15)
        self.sync_count.setObjectName("sync_count")
        ll.addWidget(self.sync_count)
        ll.addWidget(self.timeline)
        ll.addLayout(self.chunk_row)
        ll.addWidget(self.now_label)
        marks = QHBoxLayout()
        for b in (self.mark_ok, self.mark_early, self.mark_late):
            marks.addWidget(b)
        ll.addLayout(marks)
        ll.addStretch(1)
        ll.addWidget(self.details_toggle)
        ll.addWidget(self.details, 3)
        split = QSplitter(Qt.Orientation.Horizontal)
        self.quality_text = QPlainTextEdit()
        self.quality_text.setReadOnly(True)
        self.quality_text.setToolTip("The episode quality report: the verdict and each measurement.")
        self.quality_toggle = DetailsToggle(self.quality_text, "the quality measurements")
        self.look = Look(self)
        self.look.ready.connect(self._looked)
        self.tabs = QTabWidget()
        self.look_button = QPushButton("Look at this frame…")
        self.look_button.setToolTip("Pause and show the frame the player stands at, large. From there you can go through the frames "
                                    "one by one and have any of them redrawn.")
        self.look_button.clicked.connect(self.look_at_shown_frame)
        self.media.layout_.addWidget(self.look_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.tabs.addTab(self.media, "1. Playback")
        self.tabs.addTab(self._fix_tab(), "2. Flagged frames (optional)")
        self.tabs.addTab(self._stretch_tab(), "3. Video-shot scenes (optional)")
        self.redrawn = RedrawnFrames(self.services.redrawn_frames(episode))
        self.redrawn.play.connect(self.play_moment)
        self.redrawn.large.connect(lambda n, new: self.open_flip(n, fixed=new))
        self.tabs.addTab(self.redrawn, self.redrawn.title())
        self._fill_quality()
        self._fill_fixes()
        self._fill_stretches()
        self.tabs.currentChanged.connect(self._tab_shown)
        split.addWidget(left)
        split.addWidget(self.tabs)
        split.setStretchFactor(0, 2)                     # the pictures get the room
        split.setStretchFactor(1, 3)
        split.setSizes([480, 760])
        from fstk.ui.panes import style

        style(split)
        top = QHBoxLayout()
        top.addWidget(QLabel("QC report:"))
        top.addWidget(self.reports, 1)
        bottom = QHBoxLayout()
        self.decide_title = QLabel("<b>4. Decide:</b>")
        bottom.addWidget(self.decide_title)
        bottom.addWidget(self.approve_button)
        bottom.addWidget(self.rerun_button)
        bottom.addWidget(self.reject_button)
        bottom.addStretch(1)
        bottom.addWidget(close)
        self.endings = QLabel("<b>Approve delivery</b>: every chunk in sync; the episode is finished. · "
                              "<b>Rerun with sound corrections</b>: the sound is shifted by what you marked early or late "
                              "and the file is made again (the picture is not encoded again). · <b>Reject</b>: "
                              "record that it is not usable and why; nothing runs by itself.")
        self.endings.setWordWrap(True)
        self.endings.setStyleSheet(f"color: {quiet_css()};")
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(self.summary)
        lay.addWidget(split, 1)
        lay.addLayout(bottom)
        lay.addWidget(self.endings)
        self.result: dict = {}
        self.pending = None
        self.blockers: list[str] = []
        if frames is not None:
            self._before_the_encode(left, top, bottom)
            return
        for i, p in enumerate(self.services.qc_reports(episode)):
            self.reports.addItem(self._report_name(p, i == 0), str(p))
            self.reports.setItemData(i, p.name, Qt.ItemDataRole.ToolTipRole)
        if not self.reports.count():
            self.summary.setText("No QC report yet: run the qc-report stage first.")
            for b in (self.approve_button, self.rerun_button, self.reject_button):
                b.setEnabled(False)

    def _report_name(self, path: Path, newest: bool) -> str:
        """A finished file and when it was checked, for the list of them."""
        try:
            doc = self.services.qc_result(path)
            file, at = Path(str(doc.get("deliverable_path") or "").replace("\\", "/")).name, str(doc.get("created_utc") or "")
        except (FstkError, OSError, ValueError, AttributeError):
            return path.name
        return f"{file or path.name}{f', checked {local_time(at)}' if at else ''}{' (newest)' if newest else ' (earlier)'}"

    def done(self, result: int) -> None:
        self.media.release()                             # closed windows must not keep a clip open
        self.look.close()
        self._preview_timer.stop()
        self._scene_timer.stop()
        super().done(result)

    # ---------------------------------------------------------------- the look before the encode
    def _before_the_encode(self, left: QWidget, top: QHBoxLayout, bottom: QHBoxLayout) -> None:
        """The window with only the frames in it, and two answers: keep it all, or make the chosen frames again."""
        self.pending = self.frames
        self.result = {"deliverable_path": next((p for p in self.frames.evidence if p.endswith(".vpy")), "")}
        left.hide()
        for box in (top, bottom):
            for i in range(box.count()):
                w = box.itemAt(i).widget()
                if w is not None and not isinstance(w, QDialogButtonBox):
                    w.hide()
        self.tabs.setTabVisible(0, False)
        self.tabs.setTabText(self.tabs.indexOf(self.fix_page), "Frames")
        self.tabs.setTabText(self.tabs.indexOf(self.stretch_page), "Video-shot scenes")
        self.tabs.setTabVisible(self.tabs.indexOf(self.stretch_page), bool(self.stretch_rows) and not self._scenes_need_trim)
        for w in (self.play_button, self.redrawn.play_button, self.apply_fixes_button, self.stretch_button,
                  self.quality_toggle, self.preview_button, self.show_preview_button, self.scene_preview_button):
            w.hide()                                     # a preview is a job of its own; the run that waits or works here goes first
        self.keep_frames_button = QPushButton("Approve: keep the picture as it is")
        self.keep_frames_button.setToolTip("The flagged frames stay as they are and the frames made again are kept. The run goes on "
                                           "with this picture.")
        self.keep_frames_button.clicked.connect(self.approve_frames)
        self.change_frames_button = QPushButton("Make the chosen frames again")
        self.change_frames_button.setToolTip("Only the frames you chose are made again, which takes minutes. Then this window opens "
                                             "again on them, so you can see how they came out.")
        self.change_frames_button.clicked.connect(self.change_frames)
        bottom.insertWidget(0, self.keep_frames_button)
        bottom.insertWidget(1, self.change_frames_button)
        going = ("The run works on meanwhile. If you have frames made again, the encode starts again with them."
                 if self.frames.going_on else "The run waits for you here.")
        self.endings.setText("<b>Approve</b>: the picture is good as it is; you need not look at every frame. · <b>Make the chosen "
                             f"frames again</b>: the look opens again on the new frames. · {going}")
        self.tabs.setCurrentWidget(self.fix_page)
        self._tab_shown(0)
        self._update_frame_buttons()

    def _wanted(self) -> tuple[list[dict], list[tuple[int, int]] | None]:
        """The fixes, and the scenes when they were changed."""
        scenes = self.stretch_choices() if self.stretch_button.isEnabled() and not self._scenes_need_trim else None
        return self.fix_rows(), scenes

    def _update_frame_buttons(self) -> None:
        if self.frames is None or not hasattr(self, "change_frames_button"):
            return
        from fstk.quality.framereview import fix_key

        try:
            fixes, scenes = self._wanted()
        except FstkError:
            self.change_frames_button.setEnabled(False)
            return
        old, new = [fix_key(f) for f in self.fix_ctx["fixes"]], [fix_key(f) for f in fixes]
        n = sum(k not in old for k in new) + sum(k not in new for k in old) + (scenes is not None)
        self.change_frames_button.setEnabled(n > 0)
        self.change_frames_button.setText(f"Make the chosen frames again ({n})" if n else "Make the chosen frames again")
        self.keep_frames_button.setEnabled(n == 0)
        self.keep_frames_button.setText("Approve: keep the picture as it is")

    def _good_ones(self) -> tuple[list[int], list[dict]]:
        """(flagged frames left as they are, frames made again that are kept), as far as they were looked at."""
        left = [mo["frame"] for mo in self.fix_ctx["moments"] if not mo.get("made") and mo["frame"] in self._seen]
        kept = [mo["made"] for mo in self.fix_ctx["moments"] if mo.get("made") and self._choice_for(mo["frame"]) == "keep"]
        return left, kept

    def approve_frames(self) -> str | None:
        n = len(self.fix_ctx["moments"])
        looked = sum(bool(self._choice_for(mo["frame"])) for mo in self.fix_ctx["moments"])
        try:
            path = self.services.approve_frames(self.episode, self.frames, actor=self.actor,
                                                note=f"The picture is good as it is; {looked} of {n} places looked at one by one.")
        except FstkError as exc:
            QMessageBox.warning(self, "Decision not recorded", str(exc))
            return None
        return self._frames_answered(path)

    def change_frames(self) -> str | None:
        try:
            fixes, scenes = self._wanted()
            seen, kept = self._good_ones()
            path = self.services.change_frames(self.episode, self.frames, fixes=fixes, scenes=scenes, seen=seen, kept=kept,
                                               actor=self.actor)
        except FstkError as exc:
            QMessageBox.warning(self, "Not started", str(exc))
            return None
        return self._frames_answered(path)

    def _frames_answered(self, path) -> str:
        self.services.forget_fix_draft(self.episode)
        self._drafting = False
        self.decided.emit(str(path))
        if self.isVisible():
            self.accept()
        return str(path)

    def _fill_quality(self) -> None:
        text, _png = self.services.episode_quality(self.episode)
        self.quality_text.setPlainText(text or "No episode quality report yet: run the episode-report stage.")

    # ---------------------------------------------------------------- operator frame fixes
    FIX_ACTIONS = (("interpolate", "Redraw from the LD frames on either side (1–3 frames)"),
                   ("ld-patch", "Region patch from the clean LD frame next to it"),
                   ("dvd", "Use the DVD (whole frame, or region if a rectangle is given)"),
                   ("leave", "Leave as captured"))

    DVD_TIP: ClassVar = ("The whole frame is taken from the DVD, laid on the LaserDisc's picture and matched in color. The way for a "
                         "frame at a cut, which cannot be redrawn.")
    NO_DVD: ClassVar = "This episode has no DVD that is lined up with it, so no frame can be taken from one."

    def _fix_tab(self) -> QWidget:
        from PySide6.QtWidgets import QButtonGroup

        w = self.fix_page = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        self._filling, self._looked_once, self._drafting = False, False, True
        self.place: dict | None = None                   # what is shown: first, last, rects, reason
        self._seen: set[int] = set()
        self._answer: dict = {}
        self._pressed: list[int] = []                    # frames chosen in this window, the latest last
        self._cannot: dict[tuple[int, str], str] = {}    # (frame, way) that turned out to be impossible → why
        self._view_fixes: set = set()
        self._boxes: dict[int, tuple[int, int, int, int]] = {}       # drawn on a frame here, in the full picture
        self.fix_intro = QLabel("")
        self.fix_intro.setWordWrap(True)
        lay.addWidget(self.fix_intro)
        self.moments = QListWidget()
        self.moments.setToolTip("The flagged places of this episode. Select one to see its frames below.")
        self.moments.setMaximumHeight(112)
        self.moments.currentItemChanged.connect(lambda item, _old: self._moment_chosen(item))
        self.moments.itemClicked.connect(self._moment_chosen)
        self.moments.itemDoubleClicked.connect(lambda _i: self.play_place())
        lay.addWidget(self.moments)
        self.why = QLabel("")
        self.why.setWordWrap(True)
        lay.addWidget(self.why)
        self.around = Row(170)
        self.around.setToolTip("The flagged frame (red) between the frames around it. The small red box is the spot the check "
                               "marked. Click a frame to see it large, flip through the frames and have any of them redrawn.")
        self.around.clicked.connect(self._flip)
        lay.addWidget(self.around, 3)
        self.near = Row(200)
        self.near.setToolTip("The marked spot enlarged: the frame before, the flagged frame, the frame after and, once you "
                             "choose a fix, the same frame with it.")
        self.near.clicked.connect(self._flip_near)
        lay.addWidget(self.near, 4)
        self.fix_note = QLabel("")
        self.fix_note.setWordWrap(True)
        lay.addWidget(self.fix_note)
        choose = QHBoxLayout()
        self.choices = QButtonGroup(w)
        self.choice_buttons: dict[str, QPushButton] = {}
        for key, label, tip in (
                ("keep", "Keep the new frame", "The frame that was made again is good. It stays in the episode."),
                ("leave", "Leave it as it is", "The frame looks fine, or no fix makes it better. This is the usual choice."),
                ("interpolate", "Redraw the frame", "The whole frame is drawn anew from the frames on either side (RIFE). For a "
                                                    "frame that is clearly broken: it softens the grain of a good one."),
                ("before", "Copy the spot from the frame before", "Only the marked spot is replaced, with real picture from "
                                                                  "the frame before. Best for a small spot in a still place."),
                ("after", "Copy it from the frame after", "Only the marked spot is replaced, with real picture from the frame "
                                                          "after."),
                ("dvd", "Use the DVD frame", self.DVD_TIP)):
            b = QPushButton(label)
            b.setCheckable(True)
            b.setToolTip(tip)
            b.clicked.connect(lambda _c=False, key=key: self.choose_fix(key))
            self.choices.addButton(b)
            self.choice_buttons[key] = b
            choose.addWidget(b)
        choose.addStretch(1)
        lay.addLayout(choose)
        go = QHBoxLayout()
        self.prev_place, self.next_place = QPushButton("◀  Previous"), QPushButton("Next  ▶")
        self.play_button = QPushButton("▶  Play this moment")
        self.prev_place.setToolTip("The flagged place before this one.")
        self.next_place.setToolTip("The next flagged place.")
        self.play_button.setToolTip("Play the finished episode from two seconds before this place.")
        self.prev_place.clicked.connect(lambda: self._step_place(-1))
        self.next_place.clicked.connect(lambda: self._step_place(1))
        self.play_button.clicked.connect(self.play_place)
        self.fix_count = QLabel("")
        self.apply_fixes_button = QPushButton("Make the episode again with these fixes…")
        self.apply_fixes_button.clicked.connect(self.apply_fixes)
        self.apply_fixes_button.setToolTip("Apply every chosen fix and make a new encode from the lossless master. That takes "
                                           "as long as the first encode. Earlier files are kept.")
        for b in (self.prev_place, self.next_place, self.play_button):
            go.addWidget(b)
        go.addStretch(1)
        go.addWidget(self.fix_count)
        go.addWidget(self.apply_fixes_button)
        lay.addLayout(go)

        self.fix_more = QWidget()
        more = QVBoxLayout(self.fix_more)
        more.setContentsMargins(0, 0, 0, 0)
        help_ = QLabel("Every chosen fix. Add a range for a bad frame that is not in the list; frames are counted in the "
                       "finished episode, and a rectangle is x,y,width,height in the full picture, even numbers.")
        help_.setWordWrap(True)
        more.addWidget(help_)
        self.fix_table = QTableWidget(0, 6)
        self.fix_table.setHorizontalHeaderLabels(["First", "Last", "Action", "Rectangle", "From (±1, or DVD frame)", "What is wrong"])
        self.fix_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.fix_table.verticalHeader().setVisible(False)
        self.fix_table.setMinimumHeight(110)
        self.fix_table.setToolTip("Frame ranges to fix. Pick how each is fixed: redraw it from the LD frames on either side, "
                                  "patch a region from a clean LD frame, use the DVD, or leave as captured. Select a row to "
                                  "see its frames above.")
        self.fix_table.itemChanged.connect(lambda _i: self._table_changed())
        self.fix_table.currentCellChanged.connect(lambda r, _c, old, _oc: self._row_chosen(r) if r != old else None)
        more.addWidget(self.fix_table, 2)
        row = QHBoxLayout()
        add = QPushButton("Add range")
        add.clicked.connect(self._add_range)
        rem = QPushButton("Remove selected")
        rem.clicked.connect(self._remove_row)
        self.preview_button = QPushButton("Exact preview")
        self.preview_button.clicked.connect(self.preview_fix)
        show = self.show_preview_button = QPushButton("Show latest preview")
        show.clicked.connect(self.show_fix_preview)
        add.setToolTip("Add a row for a range of frames to fix, starting with the frame shown above.")
        rem.setToolTip("Remove the selected row.")
        self.preview_button.setToolTip("Make the selected fix from the lossless picture, as the episode would have it, with "
                                       "short clips before and after. Needed for the DVD; the pictures above are enough for "
                                       "the others. Nothing is re-encoded.")
        show.setToolTip("Show the most recent exact preview again.")
        for b in (add, rem, self.preview_button, show):
            row.addWidget(b)
        row.addStretch(1)
        more.addLayout(row)
        self.fix_preview_text = QLabel("")
        self.fix_preview_text.setWordWrap(True)
        more.addWidget(self.fix_preview_text)
        self.fix_strips = QLabel("")
        strips = QScrollArea()
        strips.setWidget(self.fix_strips)
        strips.setWidgetResizable(True)
        strips.setMinimumHeight(120)
        more.addWidget(strips, 2)
        clips = QHBoxLayout()
        self.play_captured = QPushButton("Play as captured")
        self.play_fixed = QPushButton("Play with the fix")
        self.play_captured.setToolTip("Play the preview clip of the frames as captured.")
        self.play_fixed.setToolTip("Play the preview clip with the fix applied.")
        self.play_captured.clicked.connect(lambda: self._play_fix_clip("captured"))
        self.play_fixed.clicked.connect(lambda: self._play_fix_clip("fixed"))
        self.play_captured.setEnabled(False)
        self.play_fixed.setEnabled(False)
        clips.addWidget(self.play_captured)
        clips.addWidget(self.play_fixed)
        clips.addStretch(1)
        more.addLayout(clips)
        self.more_toggle = DetailsToggle(self.fix_more, "more: all fixes, other frames, exact preview")
        self.more_toggle.setToolTip("The list of every chosen fix, fixes for frames that were not flagged, and an exact preview.")
        foot = QHBoxLayout()
        foot.addWidget(self.more_toggle)
        foot.addWidget(self.quality_toggle)
        foot.addStretch(1)
        lay.addLayout(foot)
        lay.addWidget(self.fix_more, 5)
        lay.addWidget(self.quality_text, 4)
        self.more_toggle.toggled.connect(lambda _on: self._room())
        self.quality_toggle.toggled.connect(lambda _on: self._room())
        self.fix_clip_paths: dict = {}
        self._preview_before: str | None = None
        self._preview_timer = QTimer(self)
        self._preview_timer.setInterval(1500)
        self._preview_timer.timeout.connect(self._look_for_preview)
        return w

    def _room(self) -> None:
        """The lists under the pictures need their place: the enlarged row steps aside while one is open."""
        self.near.setVisible(not (self.more_toggle.isChecked() or self.quality_toggle.isChecked()))

    def _fill_fixes(self) -> None:
        self.fix_ctx = ctx = self.services.fix_context(self.episode, self.frames)
        draft = self.services.fix_draft(self.episode, ctx["report"]) if ctx["report"] else None
        self._filling = True
        self.moments.clear()
        for mo in ctx["moments"]:
            item = QListWidgetItem("")
            item.setData(Qt.ItemDataRole.UserRole, mo)
            item.setToolTip(mo["reason"])
            self.moments.addItem(item)
        self.fix_table.setRowCount(0)
        for f in (draft or ctx)["fixes"]:
            self.add_fix(f["first"], f["last"], f.get("action", "interpolate"), f.get("rect"), f.get("src"),
                         f.get("note", ""), f.get("dvd_frame"))
        new = {mo["frame"] for mo in ctx["moments"] if mo.get("made") or mo.get("refused")}      # looked at before they were made again, not since
        self._seen = {int(n) for n in (draft or {}).get("seen", [])} | {int(n) for n in ctx["seen"] if n not in new}
        n, out, made = len(ctx["moments"]), ctx.get("left_out") or 0, ctx.get("made") or 0
        if made:
            text = (f"<b>{made} place{'s' if made > 1 else ''} made again as you asked.</b> Each is shown as captured and new, and "
                    "among the frames around it. Keep the new frame, go back to the captured one, or try another way.")
            if n > made:
                text += f" After {'them' if made > 1 else 'it'} come the frames that were flagged."
        elif n:
            text = ("<b>Look at each flagged frame and choose.</b> Leave it if it looks fine: movement or sparkle can still look "
                    "like a defect to the check.")
            if n > 5:
                text += f" There are {n}, the plainest first, so you can stop when they look fine: the rest stays as it is."
        else:
            text = "Nothing to look at: no frame of this episode was flagged."
        text += " You noticed another frame? " + ("Click any picture and go there with the arrow keys" if self.frames else
                 "Click any picture, or press “Look at this frame” in Playback") + ": every frame you can see there can be redrawn."
        if out:
            text += (f" {out} place{'s' if out > 1 else ''} that an older version listed {'are' if out > 1 else 'is'} left out: the "
                     "check had only seen movement, or something in the rows that are cut off.")
        self.fix_intro.setText(text)
        self._filling = False
        self._mark_moments()
        self._update_fix_buttons()
        for b in (self.prev_place, self.next_place, self.play_button, *self.choice_buttons.values()):
            b.setEnabled(bool(n))
        if n:
            at = next((i for i, mo in enumerate(ctx["moments"]) if self._choice_for(mo["frame"]) == ""), 0)
            self.moments.setCurrentRow(at)
        else:
            self.around.show_cells([], 1.0, "No flagged frames.")

    # -- what is chosen for a frame
    def _row_for(self, frame: int) -> int | None:
        for r in range(self.fix_table.rowCount()):
            try:
                if int(self.fix_table.item(r, 0).text()) <= frame <= int(self.fix_table.item(r, 1).text()):
                    return r
            except (AttributeError, ValueError):
                continue
        return None

    def _choice_for(self, frame: int) -> str:
        """The choice button a frame stands at: "" while nothing is chosen."""
        r = self._row_for(frame)
        if (made := self._made_at(frame)) is not None and self._stands(made):
            return "keep" if frame in self._seen else ""
        if r is None:
            return "leave" if frame in self._seen or made is not None else ""
        action = self.fix_table.cellWidget(r, 2).currentData()
        if action == "ld-patch":
            it = self.fix_table.item(r, 4)
            return "before" if it is not None and it.text().strip() == "-1" else "after"
        return action

    def _made_at(self, frame: int) -> dict | None:
        """The place that was made again and waits for a look, when the frame lies in it."""
        return next((mo for mo in self.fix_ctx["moments"] if mo.get("made") and mo["frame"] <= frame <= mo["last"]), None)

    def _stands(self, place: dict) -> bool:
        """Its fix is still the one it was made with."""
        from fstk.quality.framereview import fix_key

        try:
            return fix_key(place["made"]) in [fix_key(f) for f in self.fix_rows()]
        except FstkError:
            return False

    CHOSEN: ClassVar = {"": "", "keep": "keep the new frame", "leave": "leave as it is", "interpolate": "redraw", "before": "copy the spot from the frame before",
              "after": "copy the spot from the frame after", "dvd": "use the DVD frame"}

    def _mark_moments(self) -> None:
        for i in range(self.moments.count()):
            item = self.moments.item(i)
            mo = item.data(Qt.ItemDataRole.UserRole)
            choice = self._choice_for(mo["frame"])
            text = f"{'✓' if choice else '•'}  {_fmt_time(mo['time_s'])}   frame {mo['frame']}"
            if mo.get("made"):
                text += (f"–{mo['last']}" if mo["last"] > mo["frame"] else "") + "   made again"
            words = "back to the captured frame" if choice == "leave" and mo.get("made") else self.CHOSEN.get(choice, choice)
            item.setText(text + (f"   {words}" if choice else "   not looked at yet"))

    def _spot(self) -> tuple[int, int, int, int] | None:
        """The rectangle a copied spot would cover, in the full picture."""
        from fstk.quality.look import spot

        pics = self._answer.get("pictures") or {}
        if not self.place or not pics:
            return None
        if not self.place["rects"] or self.place["first"] in self._boxes:
            return self._spot_for(self.place["first"])
        h, w = next(iter(pics.values())).shape[:2]
        left, top = self.fix_ctx["crop"]
        return spot(self.place["rects"], w + left, h + top)

    def _spot_for(self, n: int) -> tuple[int, int, int, int] | None:
        """The same for any frame: the box drawn on it, its marked spots, or those of the nearest frame that has some, up to
        three away: damage often stays at one place for a few frames, and only one of them was flagged (S01E01, 10649)."""
        from fstk.quality.look import spot

        pics = (getattr(self, "_view", None) or {}).get("pictures") or self._answer.get("pictures") or {}
        if not pics:
            return None
        marks = {mo["frame"]: [tuple(r) for r in mo.get("rects") or []] for mo in self.fix_ctx["moments"]}
        marks |= {k: [box] for k, box in self._boxes.items()}
        h, w = next(iter(pics.values())).shape[:2]
        left, top = self.fix_ctx["crop"]
        for k in sorted(range(n - 3, n + 4), key=lambda k: (abs(k - n), k)):
            if marks.get(k):
                return spot(marks[k], w + left, h + top)
        return None

    def _spot_seen(self, n: int) -> tuple[int, int, int, int] | None:
        """``_spot_for`` in the pixels of the picture that is shown."""
        rect = self._spot_for(n)
        left, top = self.fix_ctx["crop"]
        return (rect[0] - left, rect[1] - top, *rect[2:]) if rect else None

    def _box_drawn(self, n: int, box: tuple[int, int, int, int]) -> None:
        """A person marked the damage in this frame."""
        left, top = self.fix_ctx["crop"]
        before = self._boxes.get(n)
        self._boxes[n] = (box[0] + left, box[1] + top, *box[2:])
        dlg = self._flip_window
        if self._spot_for(n) is None:
            self._boxes.pop(n)
            if before:
                self._boxes[n] = before
            dlg.note.setText("That box covers too much of the picture to copy it from another frame. Redraw the frame, or use the DVD frame.")
            return
        if (way := self._way(n)) in ("before", "after"):
            self._toggle_way(n, way, "")                 # the same way, with the new spot
            self.decide_frame(n, way)
            return
        dlg.show_cells(self._view_cells(), n)
        dlg.note.setText("The spot is marked. Now choose where to copy it from: the frame before or the frame after.")

    def choose_fix(self, key: str) -> None:
        """One press decides for the frame that is shown; choosing again changes it."""
        if not self.place:
            return
        frame = self.place["first"]
        r = self._row_for(frame)
        note = str(self.place["reason"] or BY_EYE)[:160]
        made = self._made_at(frame)
        if key == "keep":
            if made is not None:
                self._keep_made(made)
            return
        if made is not None:
            self._make_otherwise(made, key, note)
            return
        if key != "leave" and self.place["last"] == frame:
            why = "" if self._choice_for(frame) == key else self.decide_frame(frame, key, note)
            self._show_choice()                          # the button stays as the frame's choice is
            if why:
                self.fix_note.setText(why)
            return
        self._filling = True
        try:
            if r is not None:
                f = (self.fix_table.item(r, 0), self.fix_table.item(r, 1))
                self.place["first"], self.place["last"] = int(f[0].text()), int(f[1].text())
                self.fix_table.removeRow(r)
            first, last = self.place["first"], self.place["last"]
            if key == "leave":
                self._seen.add(frame)
            elif key in ("before", "after"):
                rect = self._spot()
                if rect is not None:
                    self.add_fix(first, last, "ld-patch", rect, -1 if key == "before" else 1, note)
            else:
                self.add_fix(first, last, key, None, None, note)
        finally:
            self._filling = False
        self._update_fix_buttons()
        self._show_place()

    def _drop_made(self, made: dict) -> None:
        filling, self._filling = self._filling, True
        while (r := self._row_for(made["frame"])) is not None:
            self.fix_table.removeRow(r)
        self._filling = filling

    def _make_otherwise(self, made: dict, key: str, note: str) -> None:
        """Another answer for frames that were made again: as captured, or by another way, all of them as before."""
        first, last = self.place["first"], self.place["last"] = made["frame"], made["last"]
        rect = self._spot()
        self._drop_made(made)
        self._seen.discard(first)
        if key == "leave":
            self._seen.add(first)
        elif key not in ("before", "after"):
            self.add_fix(first, last, key, None, None, note)
        elif rect is not None:
            self.add_fix(first, last, "ld-patch", rect, -1 if key == "before" else 1, note)
        self._update_fix_buttons()
        self._show_place()

    def _keep_made(self, made: dict) -> None:
        """The frame that was made again is good: its fix stands as it was made."""
        f = made["made"]
        if not self._stands(made):
            self._drop_made(made)
            self.add_fix(f["first"], f["last"], f.get("action", "interpolate"), f.get("rect"), f.get("src"), f.get("note", ""), f.get("dvd_frame"))
        self.place["first"], self.place["last"] = made["frame"], made["last"]
        self._seen.add(made["frame"])
        self._update_fix_buttons()
        self._show_place()

    def _keep_choices(self) -> None:
        if not self._drafting or not self.fix_ctx.get("report"):
            return
        try:
            rows = self.fix_rows()
        except FstkError:
            return                                       # a half-typed number
        self.services.keep_fix_draft(self.episode, self.fix_ctx["report"], rows, sorted(self._seen))

    # -- what is shown
    def _moment_chosen(self, item: QListWidgetItem | None) -> None:
        if item is None or self._filling:
            return
        mo = item.data(Qt.ItemDataRole.UserRole)
        r = self._row_for(mo["frame"])
        first, last = mo["frame"], mo.get("last", mo["frame"])
        if r is not None and not mo.get("made"):
            first, last = int(self.fix_table.item(r, 0).text()), int(self.fix_table.item(r, 1).text())
        self.place = {"first": first, "last": last, "rects": mo.get("rects") or [], "reason": mo["reason"],
                      "time_s": float(mo["time_s"])}
        self.why.setText(self._how_made(mo) if mo.get("made") else plainly(mo["reason"]))
        i = self.moments.row(item)
        self.prev_place.setEnabled(i > 0)
        self.next_place.setEnabled(i < self.moments.count() - 1)
        self._show_place()

    @staticmethod
    def _how_made(mo: dict) -> str:
        from fstk.ui.redrawn import how

        many = mo["last"] > mo["frame"]
        text = (f"{'These frames were' if many else 'This frame was'} made again as you asked. "
                f"{how({'action': mo['made'].get('action'), 'method': mo.get('method')})}. Compare it with the captured one: is it "
                "better, and does it fit between the frames around it?")
        return text + (" It has less grain than the frames around it." if mo.get("smoother") else "")

    def _row_chosen(self, r: int) -> None:
        if self._filling or r < 0:
            return
        try:
            f = self.fix_rows()[r]
        except (FstkError, IndexError):
            return
        if self.place and self.place["first"] == f["first"] and self.place["last"] == f["last"]:
            return
        rects = [tuple(f["rect"])] if f.get("rect") else []
        self.place = {"first": f["first"], "last": f["last"], "rects": rects, "reason": f["note"],
                      "time_s": f["first"] / self.fix_ctx["fps"]}
        self.why.setText(f"Frames {f['first']} to {f['last']}, from the list below."
                         if f["last"] > f["first"] else f"Frame {f['first']}, from the list below.")
        self._show_place()

    def _table_changed(self) -> None:
        if not self._filling:
            self._update_fix_buttons()
            r = self.fix_table.currentRow()
            if r >= 0:
                self._row_chosen(r)

    def _add_range(self) -> None:
        at = self.place["first"] if self.place else 1
        self.fix_table.setCurrentCell(self.add_fix(at, at), 0)

    def _remove_row(self) -> None:
        self.fix_table.removeRow(self.fix_table.currentRow())
        self._update_fix_buttons()
        self._show_place()

    def _step_place(self, by: int) -> None:
        self.moments.setCurrentRow(min(max(self.moments.currentRow() + by, 0), self.moments.count() - 1))

    def play_place(self) -> None:
        if self.place:
            self.play_moment(max(0.0, self.place["time_s"] - 2.0))

    def _place_fix(self) -> dict | None:
        """The chosen fix for the frames that are shown, if its picture can be made here (a long range from the DVD needs a job).
        None for frames made again that way already: they are there to be seen."""
        if self.place and (made := self._made_at(self.place["first"])) is not None and self._stands(made):
            return None
        r = self._row_for(self.place["first"]) if self.place else None
        if r is None:
            return None
        try:
            f = self.fix_rows()[r]
        except (FstkError, IndexError):
            return None
        return f if f["action"] == "interpolate" or self._from_dvd(f) or (f["action"] == "ld-patch" and f.get("rect") and f.get("src")) else None

    def _from_dvd(self, f: dict) -> bool:
        return f["action"] == "dvd" and bool(self.fix_ctx.get("dvd")) and f["last"] - f["first"] < MOST_BETWEEN

    def _making(self, fix: dict) -> str:
        return ("Looking for it on the DVD… The first time takes longer, up to a minute." if fix["action"] == "dvd" else
                "Making a picture of the fix…")

    def _look_key(self, first: int, last: int, fix: dict | None) -> tuple:
        return ("place", self.result.get("deliverable_path", ""), first, last,
                (fix["action"], tuple(fix.get("rect") or ()), fix.get("src"), fix.get("dvd_frame")) if fix else None)

    def _ask(self, first: int, last: int, fix: dict | None, *, soon: bool = True) -> tuple:
        key = self._look_key(first, last, fix)
        have = (self.look.get(self._look_key(first, last, None)) or {}).get("pictures")
        video, ctx, made = self.result.get("deliverable_path", ""), self.fix_ctx, self._captured(first, last)
        self.look.ask(key, lambda: read(self._reader(), video, first, last, int(ctx["frames"] or 0) or 10**9,
                                        ctx["fps"], fix, ctx["crop"], have, cancel=self.look.cancel, made=made,
                                        dvd=self.services.dvd_finder(self.episode) if fix and fix["action"] == "dvd" else None),
                      soon=soon, keep=fix is not None)
        return key

    def _reader(self):
        """What reads the frames that are shown: the finished file, or before the encode the script."""
        if getattr(self, "_frame_reader", None) is None:
            self._frame_reader = self.services.frame_reader(self.result.get("deliverable_path", ""), self.episode)
        return self._frame_reader

    def _captured(self, first: int, last: int) -> dict | None:
        """For replaced frames in this range: the files of them as captured, and what of those is cut off."""
        files = {p["frame"]: p["captured"] for r in self.redrawn.rows for p in r["pictures"]
                 if p["captured"] and p["redrawn"] and first <= p["frame"] <= last}
        return {"captured": files, "edges": self.fix_ctx["edges"]} if files else None

    def _replaced(self) -> dict[int, bool]:
        """The replaced frames, and whether that still stands (a fix that was taken back does not)."""
        from fstk.quality.framereview import fix_key

        try:
            now = [fix_key(f) for f in self.fix_rows()]
        except FstkError:
            now = []
        return {n: r["automatic"] or r["key"] in now for r in self.redrawn.rows for n in range(r["first"], r["last"] + 1)}

    def _show_place(self) -> None:
        self._show_choice()
        if not self.place or not self._looked_once:
            return
        first, last = self.place["first"], self.place["last"]
        plain = self.look.get(self._look_key(first, last, None))
        fix = self._place_fix()
        self._draw(plain or {"pictures": {}, "fixed": {}}, waiting="Reading the frames…" if self.frames else
                   "Reading the frames from the finished file…")
        known = self.look.get(self._look_key(first, last, fix))
        if known and known.get("refused"):
            self._refused(first, last, fix, known)
        elif known:
            self._draw(known)
        else:
            if plain is None and fix is not None:
                self._ask(first, last, None)             # the frames first, the fix after them
            elif fix is not None:
                self.fix_note.setText(self._making(fix))
                self._ask(first, last, fix)
            else:
                self._ask(first, last, None)
        i = self.moments.currentRow() + 1                # the next one is read ahead
        if 0 < i < self.moments.count():
            n = self.moments.item(i).data(Qt.ItemDataRole.UserRole)["frame"]
            mo = self.moments.item(i).data(Qt.ItemDataRole.UserRole)
            self._ask(n, mo.get("last", n) if mo.get("made") else n, None, soon=False)

    def _looked(self, key: tuple, answer: dict) -> None:
        if key[0] == "dvd":
            if getattr(self, "_pick_window", None) is not None and key[2] == self._pick_window.frame:
                self._dvd_read(answer)
            return
        if key[0] == "view":
            self._view_ready(answer)
            return
        if answer.get("refused"):
            first, last, (action, rect, src, pick) = key[2:]
            self._refused(first, last, {"action": action, "rect": rect, "src": src, "dvd_frame": pick}, answer)
            return
        if key in self._view_fixes:
            self._view_fixes.discard(key)
            self._view_fixed(answer)
        if key[0] == "stretch":
            if key[2] == self.result.get("deliverable_path", "") and key[1] < len(self.stretch_strips):
                self.stretch_strips[key[1]].show_cells(
                    [{"image": image(a), "label": _fmt_time(n / self.fix_ctx["fps"])[:-4], "frame": n}
                     for n, a in sorted(answer["pictures"].items())], self.fix_ctx["aspect"], answer["problem"])
            return
        if not self.place:
            return
        first, last, fix = self.place["first"], self.place["last"], self._place_fix()
        if key == self._look_key(first, last, fix):
            self._draw(answer)
        elif key == self._look_key(first, last, None):
            self._draw(answer)
            if fix is not None and answer["pictures"]:
                self.fix_note.setText(self._making(fix))
                self._ask(first, last, fix)

    def _draw(self, answer: dict, waiting: str = "") -> None:
        self._answer = answer
        problem, aspect = answer.get("problem", ""), self.fix_ctx["aspect"]
        if not answer["pictures"]:
            self.around.show_cells([], aspect, problem or waiting)
            self.near.show_cells([], aspect)
            self.fix_note.setText("")
            self._show_choice()
            return
        left, top = self.fix_ctx["crop"]
        rects = [(x - left, y - top, w, h) for x, y, w, h in self.place["rects"]]
        made = self._made_at(self.place["first"])
        stands = made is not None and self._stands(made)
        if made is not None and not stands and not answer.get("made"):
            answer = {**answer, "fixed": {}}             # back to the captured frame, or another way not drawn yet
        above, below = cells_for(answer, self.place["first"], self.place["last"], rects, again=stands)
        self.around.show_cells(above, aspect)
        self.near.show_cells(below, aspect)
        if problem:
            self.fix_note.setText(f"No picture of the fix: {problem}.")
        elif answer.get("made"):
            self.fix_note.setText(f"Right: {answer['made']}. " + ("Tried here; the real one is made when you press the button below."
                                  if self.frames else "Tried on the finished file; the real one is made from the lossless picture."))
        elif stands:
            self.fix_note.setText("Red: as captured. Green: the new frame, as it is in the picture now. Click one to flip between them.")
        elif self._choice_for(self.place["first"]) == "dvd" and self._place_fix() is None:
            self.fix_note.setText("The DVD's frames are looked up when the frames are made again; then you see them here." if self.frames
                                  else "So many frames from the DVD are not shown here: press Exact preview under “More”.")
        else:
            self.fix_note.setText(self._about(self.place["first"]))
        self._show_choice()

    def _show_choice(self) -> None:
        choice = self._choice_for(self.place["first"]) if self.place else ""
        self.choices.setExclusive(False)
        for key, b in self.choice_buttons.items():
            b.setChecked(key == choice)
        self.choices.setExclusive(bool(choice))
        made = self._made_at(self.place["first"]) if self.place else None
        action = (made or {}).get("made", {}).get("action")
        if action == "ld-patch":
            action = "before" if made["made"].get("src") == -1 else "after"
        for key, b in self.choice_buttons.items():       # the way it was made already is "Keep the new frame"
            b.setVisible(made is not None if key == "keep" else key != action)
        self.choice_buttons["leave"].setText("Go back to the captured frame" if made else "Leave it as it is")
        dvd = bool(self.fix_ctx.get("dvd"))
        self.choice_buttons["dvd"].setEnabled(dvd and self.place is not None)
        self.choice_buttons["dvd"].setToolTip(self.DVD_TIP if dvd else self.NO_DVD)
        spot = self._spot() is not None
        self.choice_buttons["before"].setEnabled(spot)
        self.choice_buttons["after"].setEnabled(spot)

    def _flip(self, i: int) -> None:
        shown = [n for n in sorted(self._answer.get("pictures") or {})]
        if i < len(shown):
            self.open_flip(shown[i])

    def _flip_near(self, i: int) -> None:
        cells = self.near._cells
        if self.place and i < len(cells):
            self.open_flip(cells[i]["frame"], fixed=bool(cells[i].get("fixed")) or cells[i]["label"].endswith("with the fix"))

    # -- the large view: any frame of the episode, flagged or not, can be looked at and redrawn
    def open_flip(self, frame: int, *, fixed: bool = False) -> Flip | None:
        if not self.result.get("deliverable_path"):
            return None
        answer = self._answer if frame in (self._answer.get("pictures") or {}) else {}
        self._view = {"pictures": dict(answer.get("pictures") or {}), "fixed": dict(answer.get("fixed") or {})}
        frames = int(self.fix_ctx.get("frames") or 0)
        dlg = self._flip_window = Flip([], 0, self.fix_ctx["aspect"], self, frames=frames, chosen=self._way,
                                       about=self._about, spot=self._spot_seen, no_dvd="" if self.fix_ctx.get("dvd") else self.NO_DVD)
        dlg.more.connect(self._view_more)
        dlg.decide.connect(lambda n, way: self.decide_frame(n, way))
        dlg.boxed.connect(self._box_drawn)
        dlg.pick.connect(self.pick_on_dvd)
        dlg.finished.connect(lambda _r: setattr(self, "_flip_window", None))
        if self._view["pictures"]:
            dlg.show_cells(self._view_cells(), frame, fixed=fixed)
        else:
            dlg._wanted, dlg._wanted_fixed = frame, fixed
            self._view_more(frame)
        dlg.open()
        return dlg

    WHOLE: ClassVar = ("interpolate", "dvd")             # the ways that give a whole new frame

    def _way(self, n: int) -> str:
        """How this frame is to be mended ("interpolate", "dvd", "before", "after"), or \"\"."""
        r = self._row_for(n)
        way = self.fix_table.cellWidget(r, 2).currentData() if r is not None else ""
        if way == "ld-patch":
            it = self.fix_table.item(r, 4)
            return "before" if it is not None and it.text().strip() == "-1" else "after"
        return "" if way == "leave" else way

    def _about(self, n: int) -> str:
        """Why the frame cannot be made in a way that was tried, unless another one is chosen."""
        return "" if self._way(n) else " ".join(self._why_not(n, way, self._cannot[n, way]) for way in self.WHOLE if (n, way) in self._cannot)

    def _why_not(self, n: int, way: str, problem: str) -> str:
        if way == "dvd":
            return f"Frame {n} cannot be taken from the DVD: {problem}."
        return f"Frame {n} cannot be redrawn: {problem}. " + (
            "" if (n, "dvd") in self._cannot else "Press “Use the DVD frame” to take it from there." if self.fix_ctx.get("dvd")
            else "Copy the marked spot from the frame before or after it, or leave it as it is.")

    def _refused(self, first: int, last: int, fix: dict, answer: dict) -> None:
        """It turned out that a frame cannot be made as chosen. The choice is taken back: it stayed until CP346, and every frame
        near it was then refused with it (S01E18, owner 2026-12-29). In a run, the frame chosen last is the one too many."""
        way = fix["action"]
        r = next((r for r, f in enumerate(self._rows()) if (f["first"], f["last"], f["action"], tuple(f.get("rect") or ()))
                  == (first, last, way, tuple(fix.get("rect") or ()))), None)
        if r is None:
            return                                       # taken back by the person in the meantime
        mine = [n for n in self._pressed if first <= n <= last]
        n = mine[-1] if mine else last
        self._cannot[n, way] = answer["problem"]
        filling, self._filling = self._filling, True
        try:
            if first == last or not mine or fix.get("rect"):
                self.fix_table.removeRow(r)
                self._pressed = [k for k in self._pressed if not first <= k <= last]
                if (made := self._made_at(first)) is not None:       # it stays as it was made before
                    f = made["made"]
                    self.add_fix(f["first"], f["last"], f["action"], f.get("rect"), f.get("src"), f.get("note", ""), f.get("dvd_frame"))
                if self.place and first <= self.place["first"] <= last:
                    self.place["last"] = self.place["first"]
                self._after_choice(n)
            else:
                self._toggle_way(n, way, "")
                self._after_choice(n)
        finally:
            self._filling = filling
        self._update_fix_buttons()
        self._show_place()
        dlg = getattr(self, "_flip_window", None)
        if dlg is not None:
            dlg.note.setText(self._about(n))
        elif self.place and first <= self.place["first"] <= last:
            self.fix_note.setText(self._about(n))
        if way == "dvd" and fix.get("dvd_frame") is None and self.isVisible():
            self.pick_on_dvd(n, f"The DVD's frame was not found by itself: {answer['problem']}.")

    # -- the DVD's frame picked by eye
    def pick_on_dvd(self, n: int, why: str = "") -> PickDvd | None:
        """Opens the window to pick the DVD's frame for frame ``n``."""
        dlg = getattr(self, "_flip_window", None)
        pics = {**(self._answer.get("pictures") or {}), **((getattr(self, "_view", None) or {}).get("pictures") or {} if dlg is not None else {})}
        if not self.fix_ctx.get("dvd") or n not in pics or getattr(self, "_pick_window", None) is not None:
            return None
        win = self._pick_window = PickDvd(n, image(pics[n]), self.fix_ctx["aspect"], self.fix_ctx["fps"], why, dlg or self)
        around = {k: pics[k] for k in range(n - 2, n + 3) if k in pics}
        win.more.connect(lambda centre: self._dvd_wanted(n, centre, around))
        win.picked.connect(lambda grid: self._dvd_picked(n, grid))
        win.finished.connect(lambda _r: setattr(self, "_pick_window", None))
        self._dvd_wanted(n, None, around)
        win.open()
        return win

    def _dvd_wanted(self, n: int, centre: int | None, around: dict) -> None:
        key = ("dvd", self.episode, n, centre)

        def work() -> dict:
            got = self.services.dvd_pictures(self.episode, n, centre, cancel=self.look.cancel)
            start = likeliest(got["pictures"], around[n], self.fix_ctx["crop"]) if centre is None else None
            return {"pictures": got["pictures"], "place": got["place"], "start": start, "fixed": {}, "made": "", "problem": ""}

        known = self.look.get(key)
        if known:
            self._dvd_read(known)
        else:
            self.look.ask(key, work, keep=True)

    def _dvd_read(self, answer: dict) -> None:
        win = getattr(self, "_pick_window", None)
        if win is None:
            return
        if answer["problem"]:
            win.failed(answer["problem"])
            return
        win.add({k: image(a) for k, a in answer["pictures"].items()}, answer["place"], answer["start"])

    def _dvd_picked(self, n: int, grid: int) -> None:
        why = self.decide_frame(n, "dvd", pick=grid)
        if why and getattr(self, "_flip_window", None) is None:
            self.fix_note.setText(why)

    def _rows(self) -> list[dict]:
        try:
            return self.fix_rows()
        except FstkError:
            return []

    def _view_cells(self) -> list[dict]:
        moments = {self.moments.item(i).data(Qt.ItemDataRole.UserRole)["frame"] for i in range(self.moments.count())}
        old = self._replaced()
        cells = flip_cells({**self._view, "fixed": {n: a for n, a in self._view["fixed"].items() if old.get(n, True) or
                                                    self._way(n)}}, 1, 0)
        for c in cells:
            if old.get(c["frame"]) and c["frame"] in self._view["fixed"]:
                c["label"] = f"Frame {c['frame']}, {'new' if c.get('fixed') else 'as captured'}"
            elif c["frame"] in moments and not c.get("fixed"):
                c.update(color=FLAG, label=f"Frame {c['frame']}, flagged")
        return cells

    def _view_more(self, n: int) -> None:
        """Frames the large view has not got yet: ``n`` and the ones after it on the side it lies."""
        have, total = self._view["pictures"], int(self.fix_ctx.get("frames") or 0) or 10**9
        before = bool(have) and n < min(have)
        first = max(0, n - VIEW_MORE + 1) if before else max(0, n if have else n - 2)
        count = (n - first + 1) if before else min(VIEW_MORE, total - first)
        video, fps, made = self.result.get("deliverable_path", ""), self.fix_ctx["fps"], self._captured(first, first + count - 1)

        def work() -> dict:
            got = {"pictures": {first + i: a for i, a in enumerate(grab(self._reader(), Path(video), first, count, fps,
                                                                        cancel=self.look.cancel))},
                   "fixed": {}, "made": "", "problem": ""}
            return as_made(got, made["captured"], made["edges"]) if made else got

        self.look.ask(("view", video, first, count), work)
        answer = self.look.get(("view", video, first, count))
        if answer:                                       # read before: it is not sent again
            self._view_ready(answer)

    def _view_ready(self, answer: dict) -> None:
        dlg = getattr(self, "_flip_window", None)
        if dlg is None:
            return
        if answer["problem"]:
            dlg.note.setText(f"Not shown: {answer['problem']}")
            return
        self._view["pictures"].update(answer["pictures"])
        self._view["fixed"].update(answer["fixed"])
        dlg.show_cells(self._view_cells())

    def decide_frame(self, n: int, way: str = "interpolate", note: str = BY_EYE, *, pick: int | None = None) -> str:
        """Choose how this frame is mended (redrawn, taken from the DVD, or a spot copied from the frame before or after), or
        take that choice back. Frames next to each other that are mended the same way are made as one, from the frames around
        all of them. ``pick``: the DVD's frame that was picked by eye. Returns why not, or \"\"."""
        why = self.NO_DVD if way == "dvd" and not self.fix_ctx.get("dvd") else self._toggle_way(n, way, note, pick)
        dlg = getattr(self, "_flip_window", None)
        if why:
            if dlg is not None:
                dlg.note.setText(why)
            return why
        self._pressed = [k for k in self._pressed if k != n] + ([n] if self._way(n) else [])
        self._cannot.pop((n, way), None)
        self._update_fix_buttons()
        self._after_choice(n)
        self._show_place()
        return self._about(n)

    def _after_choice(self, n: int) -> None:
        """Shows what the choices for and around frame ``n`` have become."""
        if self.place:
            r = self._row_for(self.place["first"])
            if r is not None:
                self.place["first"], self.place["last"] = (int(self.fix_table.item(r, c).text()) for c in (0, 1))
            elif self.place["last"] > self.place["first"]:
                self.place["last"] = self.place["first"]
        dlg = getattr(self, "_flip_window", None)
        if dlg is None:
            return
        rows = [f for f in self._rows() if f["action"] in ("interpolate", "ld-patch") or self._from_dvd(f)]
        held = {k: self._look_key(f["first"], f["last"], f) for f in rows for k in range(f["first"], f["last"] + 1)}
        old = self._view.get("of", {})                   # a run that grew or shrank is drawn from other frames
        self._view["fixed"] = {k: v for k, v in self._view["fixed"].items() if k in held and old.get(k, held[k]) == held[k]}
        self._view["of"] = held
        dlg.show_cells(self._view_cells(), n)
        dlg.note.setText("" if n not in held else self._making({"action": self._way(n)}) if n not in self._view["fixed"] else
                         dlg.note.text())
        if n not in held:
            dlg.note.setText("It stays as it is.")
        for f in rows:
            if f["first"] - 3 <= n <= f["last"] + 3 and any(k not in self._view["fixed"] for k in range(f["first"], f["last"] + 1)):
                key = self._look_key(f["first"], f["last"], f)
                known = self.look.get(key)
                if known and known.get("refused"):
                    self._refused(f["first"], f["last"], f, known)
                    return
                if known:
                    self._view_fixed(known, n)
                else:
                    self._view_fixes.add(key)
                    self._ask(f["first"], f["last"], f)

    def _view_fixed(self, answer: dict, n: int | None = None) -> None:
        dlg = getattr(self, "_flip_window", None)
        if dlg is None:
            return
        if answer.get("problem"):
            dlg.note.setText(f"No picture of it: {answer['problem']}.")
            return
        self._view["fixed"].update(answer["fixed"])
        at = dlg.frame if n is None and dlg.cells else n
        dlg.show_cells(self._view_cells(), at, fixed=at in answer["fixed"])
        if at in answer["fixed"]:
            dlg.note.setText("Chosen. This is how it will look; the arrow keys go back to the frame as it is. When you have chosen "
                             "everything, close this view and press " + ("“Make the chosen frames again”." if self.frames else
                             "“Make the episode again with these fixes…” in “Flagged frames”."))

    def _toggle_way(self, n: int, way: str, note: str, pick: int | None = None) -> str:
        total = int(self.fix_ctx.get("frames") or 0)
        if n < 1 or (total and n > total - 2):
            return "The first and the last frame of the episode cannot be made anew: there is no frame on one side."
        try:
            rows = self.fix_rows()
        except FstkError as exc:
            return f"The list of fixes has a mistake: {exc}"
        new = {k: {"action": f["action"], "src": f.get("src"), "rect": tuple(f["rect"]) if f.get("rect") else None, "note": f["note"],
                   "dvd_frame": f.get("dvd_frame")}
               for f in rows if f["action"] != "leave" for k in range(f["first"], f["last"] + 1)}
        if self._way(n) == way and pick is None:
            new.pop(n, None)
        elif way in ("before", "after"):
            rect = self._spot() if self.place and self.place["first"] == n and n not in self._boxes else self._spot_for(n)
            if rect is None:
                return "Drag a box around the damage with the mouse, then press the button again: only that spot is copied."
            new[n] = {"action": "ld-patch", "src": -1 if way == "before" else 1, "rect": rect, "note": note}
        else:
            new[n] = {"action": way, "src": None, "rect": None, "note": note, "dvd_frame": pick}
        runs = _runs(new)
        fixes = [mf.Fix(a, b, f["action"], f["rect"], f["src"], f["note"], f.get("dvd_frame")) for a, b, f in runs]
        for f in fixes:
            if f.action == "interpolate" and f.length > MAX_INTERPOLATE and f.first - 1 <= n <= f.last + 1:
                return (f"At most {MAX_INTERPOLATE} frames in a row can be redrawn: with more, nothing shows how the picture "
                        "moved between." + (" Use the DVD frame for them." if self.fix_ctx.get("dvd") else ""))
        for f, spoiled in mf.clashes(fixes):
            if not (f.first <= n <= f.last or spoiled == n):
                continue
            who = f"Frame {f.first}" if f.length == 1 else f"Frames {f.first} to {f.last}"
            if f.action == "interpolate":
                return (f"{who} would be redrawn from frame {spoiled} as it was captured, but that one is damaged too. Redraw both, "
                        "copy the spot from the good side, or use the DVD frame.")
            return (f"{who} would copy the spot from frame {spoiled}, which is damaged at the same place. Copy it from the frame "
                    f"{'after' if f.src == -1 else 'before'} instead, or choose the same side for both: then both take it from the first good frame.")
        filling, self._filling = self._filling, True
        try:
            self.fix_table.setRowCount(0)
            for f in fixes:
                self.add_fix(f.first, f.last, f.action, f.rect, f.src, f.note, f.dvd_frame)
        finally:
            self._filling = filling
        return ""

    def shown_frame(self) -> int | None:
        """The frame of the episode that the player stands at; None for a clip that is no part of it."""
        if self.media.player is None or not self.media.source:
            return None
        start = None
        if self.media.source == self.result.get("deliverable_path"):
            start = 0.0
        for c in self._chunks():
            if start is None and c.get("proxy") == self.media.source:
                start = float(c["start_s"])
        if start is None:
            return None
        return int((start + self.media.player.position() / 1000) * self.fix_ctx["fps"] + 0.05)

    def look_at_shown_frame(self) -> None:
        n = self.shown_frame()
        if n is None:
            QMessageBox.information(self, "No frame", "Play the episode or one of its chunks first, and pause where you want to "
                                    "look.")
            return
        self.media.pause()
        self.open_flip(n)

    def _add_fix_from_moment(self, item: QListWidgetItem) -> None:
        """Redraw this flagged frame."""
        self.moments.setCurrentItem(item)
        self._moment_chosen(item)
        self.choose_fix("interpolate")

    def add_fix(self, first: int, last: int, action: str = "interpolate", rect=None, src=None, note: str = "",
                dvd_frame: int | None = None) -> int:
        filling, self._filling = self._filling, True
        r = self.fix_table.rowCount()
        self.fix_table.insertRow(r)
        self.fix_table.setItem(r, 0, QTableWidgetItem(str(first)))
        self.fix_table.setItem(r, 1, QTableWidgetItem(str(last)))
        box = QComboBox()
        box.setToolTip("How to fix these frames: redraw them from the good frames on either side, patch a region from a clean "
                       "LD frame, use the DVD (only if one is recorded), or leave them as captured.")
        for key, label in self.FIX_ACTIONS:
            if key == "dvd" and not self.fix_ctx.get("dvd"):
                continue
            box.addItem(label, key)
        idx = box.findData(action)
        box.setCurrentIndex(max(idx, 0))
        box.currentIndexChanged.connect(lambda _i: (self._update_fix_buttons(), self._show_place()))
        self.fix_table.setCellWidget(r, 2, box)
        self.fix_table.setItem(r, 3, QTableWidgetItem(",".join(map(str, rect)) if rect else ""))
        self.fix_table.setItem(r, 4, QTableWidgetItem(str(src) if src is not None else str(dvd_frame) if dvd_frame is not None else ""))
        self.fix_table.setItem(r, 5, QTableWidgetItem(note))
        self._filling = filling
        self._update_fix_buttons()
        return r

    def fix_rows(self) -> list[dict]:
        out = []
        for r in range(self.fix_table.rowCount()):
            def txt(c, r=r):
                it = self.fix_table.item(r, c)
                return it.text().strip() if it else ""
            try:
                f = {"first": int(txt(0)), "last": int(txt(1)), "action": self.fix_table.cellWidget(r, 2).currentData(),
                     "note": txt(5) or BY_EYE}
                if txt(3):
                    f["rect"] = [int(v) for v in txt(3).split(",")]
                if txt(4):
                    f["dvd_frame" if f["action"] == "dvd" else "src"] = int(txt(4))
            except ValueError as exc:
                raise FstkError(f"row {r + 1}: frames, rectangle and source must be whole numbers") from exc
            out.append(f)
        return out

    def _update_fix_buttons(self) -> None:
        n = self.fix_table.rowCount()
        self.preview_button.setEnabled(n > 0)
        self.apply_fixes_button.setEnabled(n > 0 or bool(self.fix_ctx.get("fixes")))
        self.apply_fixes_button.setText("Make the episode again with these fixes…" if n or not self.fix_ctx.get("fixes")
                                        else "Make the episode again without the earlier fixes…")
        self.fix_count.setText("Nothing to fix so far." if not n else f"{n} fix{'es' if n > 1 else ''} chosen.")
        if not self._filling:
            self._mark_moments()
            self._show_choice()
            self._keep_choices()
            self._update_frame_buttons()

    def preview_fix(self) -> str | None:
        row = max(self.fix_table.currentRow(), 0)
        try:
            fix = self.fix_rows()[row]
            path = self.services.write_fix_preview_plan(self.episode, fix)
        except (FstkError, IndexError) as exc:
            QMessageBox.warning(self, "Preview not started", str(exc))
            return None
        self._preview_before = (self.services.latest_fix_preview(self.episode) or {}).get("created_utc")
        self.fix_preview_text.setText("Making the exact preview. It appears here by itself; this window stays open. "
                                      "If the episode is busy, it waits its turn (Progress and Queue tabs).")
        self._preview_timer.start()
        self.preview_ready.emit(str(path))
        return str(path)

    def _look_for_preview(self) -> None:
        rep = self.services.latest_fix_preview(self.episode)
        if rep and rep.get("created_utc") != self._preview_before:
            self._preview_timer.stop()
            self.show_fix_preview()

    def show_fix_preview(self) -> None:
        rep = self.services.latest_fix_preview(self.episode)
        if not rep:
            self.fix_preview_text.setText("No preview yet.")
            return
        f, det = rep["fix"], rep.get("detail", {})
        bits = [f"{f['action']} {f['first']}..{f['last']}"]
        if "grain_ratio_vs_neighbour" in det:
            bits.append(f"grain {det['grain_ratio_vs_neighbour']:.2f} of the neighbor's"
                        + (" — smoother than the real frames" if det.get("grain_flag") else ""))
        if "post_ncc" in det:
            bits.append(f"DVD match {det['post_ncc']:.3f} after registration and color match")
        self.fix_preview_text.setText("Top: as captured. Bottom: with the fix" + (" (DVD frames conformed to the LD)"
                                      if f["action"] == "dvd" else "") + ". " + "; ".join(bits))
        strips = rep.get("strips", {})
        from PySide6.QtGui import QPainter

        tops = [QPixmap(strips[k]) for k in ("captured", "fixed") if strips.get(k)]
        if tops:
            wdt, hgt = max(p.width() for p in tops), sum(p.height() for p in tops)
            canvas = QPixmap(wdt, hgt)
            canvas.fill(QColor("black"))
            painter = QPainter(canvas)
            y = 0
            for p in tops:
                painter.drawPixmap(0, y, p)
                y += p.height()
            painter.end()
            self.fix_strips.setPixmap(canvas)
        self.fix_clip_paths = rep.get("clips", {})
        self.play_captured.setEnabled("captured" in self.fix_clip_paths)
        self.play_fixed.setEnabled("fixed" in self.fix_clip_paths)

    def _play_fix_clip(self, name: str) -> None:
        clip = self.fix_clip_paths.get(name)
        if clip:
            self.tabs.setTabVisible(0, True)             # hidden before the encode, where only such clips can be played
            self.tabs.setCurrentIndex(0)                     # Playback
            self.media.load(clip, keep_position=False)
            self.media.play()

    def apply_fixes(self) -> str | None:
        try:
            seen, kept = self._good_ones()
            path = self.services.write_fixes_plan(self.episode, fixes=self.fix_rows(), actor=self.actor, seen=seen, kept=kept)
            if self.pending is not None:
                self.services.decide(self.episode, self.pending, decision="REJECTED", actor=self.actor,
                                     note=f"re-encode with {self.fix_table.rowCount()} operator frame fix(es)")
        except FstkError as exc:
            QMessageBox.warning(self, "Re-encode not started", str(exc))
            return None
        self.services.forget_fix_draft(self.episode)
        self._drafting = False
        self.plan_ready.emit(str(path))
        return str(path)

    # ---------------------------------------------------------------- video-origin stretches
    def _stretch_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        self.stretch_page = w
        self._stretches_asked = False
        intro = QLabel("These scenes were shot or finished on video, not film: mostly visual effects (space shots, phasers, "
                       "transporter beams) and some titles. Video has more pictures a second than the finished file, and no "
                       "hidden film pictures to recover. <b>Real pictures only</b> (the default) leaves some out, so movement "
                       "can be slightly uneven. <b>Interpolated</b> has even movement: one picture in four is the captured one "
                       "and RIFE draws the three between. Where a drawn picture would be a smear (a computer screen that "
                       "changes at once), the real one is used. "
                       "Press Preview to see both side by side (left: as it is, right: interpolated), choose for "
                       "each scene, then press the button below.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.stretch_box = QWidget()
        self.stretch_layout = QVBoxLayout(self.stretch_box)
        self.stretch_layout.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidget(self.stretch_box)
        scroll.setWidgetResizable(True)
        scroll.setToolTip("One card per video-shot scene: where it is, a preview to watch, and how to deliver it.")
        lay.addWidget(scroll, 1)
        foot = QHBoxLayout()
        self.stretch_state = QLabel("")
        self.stretch_state.setWordWrap(True)
        self.stretch_button = QPushButton("Make the episode again with these choices…")
        self.stretch_button.setToolTip("Make the finished file with the choice made for each scene. Only the changed scenes are "
                                       "made again when they are a small part of the episode. Earlier files are kept.")
        self.stretch_button.clicked.connect(lambda: self.apply_stretches())
        self.scene_preview_button = QPushButton("Make the previews")
        self.scene_preview_button.setToolTip("This episode was finished before these previews were made. Draws each scene and makes "
                                             "its side-by-side clip; about half a second for each drawn picture. The finished file "
                                             "does not change.")
        self.scene_preview_button.clicked.connect(lambda: self.preview_scenes())
        self._scene_timer = QTimer(self)
        self._scene_timer.setInterval(2000)
        self._scene_timer.timeout.connect(self._look_for_scene_previews)
        foot.addWidget(self.stretch_state, 1)
        foot.addWidget(self.scene_preview_button)
        foot.addWidget(self.stretch_button)
        lay.addLayout(foot)
        self.stretch_cards: list[QComboBox] = []
        self.stretch_strips: list[Row] = []
        return w

    def _tab_shown(self, _i: int) -> None:
        """The pictures are read when their tab is opened: the finished file may be on a slow network drive."""
        page = self.tabs.currentWidget()
        if page is self.fix_page and not self._looked_once:
            self._looked_once = True
            self._show_place()
        elif page is self.stretch_page and not self._stretches_asked:
            self._stretches_asked = True
            for i, r in enumerate(self.stretch_rows):
                fps, video = self.fix_ctx["fps"], self.result.get("deliverable_path", "")
                first, n = round(r["start_s"] * fps), max(1, round(r["seconds"] * fps))
                at = sorted({first + round((n - 1) * k / 4) for k in range(5)})
                self.look.ask(("stretch", i, video), lambda at=at, video=video, fps=fps: {
                    "pictures": {f: grab(self._reader(), Path(video), f, 1, fps, cancel=self.look.cancel)[0]
                                 for f in at}, "fixed": {}, "made": "", "problem": ""}, soon=False)

    def _fill_stretches(self) -> None:
        from PySide6.QtWidgets import QFrame

        got = self.services.video_scenes(self.episode)
        self.stretch_rows, self._previews_made, self._scenes_need_trim = got["scenes"], got["previews_made"], bool(got.get("trim"))
        missing = any(r["can"] and not r["preview"] for r in self.stretch_rows)
        self.scene_preview_button.setVisible(missing)
        self.scene_preview_button.setEnabled(missing)
        while self.stretch_layout.count():
            item = self.stretch_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.stretch_cards, self.stretch_strips = [], []
        if got["problem"]:
            note = QLabel("The exact measurement of film and video could not be made for this episode "
                          f"({got['problem']}). The list below is from the older, coarser one.")
            note.setWordWrap(True)
            note.setToolTip("The older measurement can miss scenes, and its start and end are not exact to the picture.")
            self.stretch_layout.addWidget(note)
        for i, r in enumerate(self.stretch_rows):
            card = QFrame()
            card.setFrameShape(QFrame.Shape.StyledPanel)
            outer = QVBoxLayout(card)
            row = QHBoxLayout()
            outer.addLayout(row)
            text = QLabel(f"<b>{_fmt_time(r['start_s'])[:-4]}</b> · {r['seconds']:.1f} s · {MEASURED.get(r['kind'], r['kind'])}"
                          + SCENE_NOW[r["now"]]
                          + ("<br>The exact measurement calls this one film: it may be better left as it is." if r["doubted"] else "")
                          + (f"<br>It could not be interpolated: {html.escape(r['why'])}" if r["why"] else ""))
            text.setWordWrap(True)
            text.setToolTip("Where the scene starts, how long it lasts, what it was made on, and how the finished file has it.")
            watch = QPushButton("▶  Watch")
            watch.setToolTip("Play the finished file from one second before this scene.")
            watch.clicked.connect(lambda _c=False, r=r: self._watch(r["start_s"]))
            row.addWidget(text, 1)
            row.addWidget(watch)
            box = None
            if r["can"]:
                play = QPushButton("▶  Preview")
                play.setEnabled(bool(r["preview"]))
                play.setToolTip("Watch this scene twice, side by side: as it is on the left, interpolated on the right."
                                + ("" if r["preview_whole"] else " The scene is long; the clip shows its first 10 seconds.")
                                if r["preview"] else "No preview clip yet: press “Make the previews” below.")
                play.clicked.connect(lambda _c=False, i=i: self.play_stretch(i))
                box = QComboBox()
                box.setToolTip("Real pictures only (default): every picture is a captured one; movement can be slightly uneven. "
                               "Interpolated: even movement; three of every four pictures are drawn by RIFE.")
                box.addItem("Real pictures only (default)", False)
                box.addItem("Interpolated (even movement)", True)
                box.setCurrentIndex(int(r["redraw"]))
                box.currentIndexChanged.connect(lambda _i: self._update_stretch_button())
                row.addWidget(play)
                row.addWidget(box)
            else:
                left = QLabel("left as it is")
                left.setToolTip("Interpolating it would also change the film pictures under the effect, which are right as they are.")
                row.addWidget(left)
            strip = Row(110)
            strip.setToolTip("Pictures from the start to the end of this scene, as in the finished file. Click one to see it large, go "
                             "through the frames around it and have any of them redrawn.")
            strip.clicked.connect(lambda i, s=strip: i < len(s._cells) and self.open_flip(s._cells[i]["frame"]))
            strip.setMinimumHeight(100)
            strip.show_cells([], 1.0, "Reading the pictures…")
            outer.addWidget(strip)
            self.stretch_strips.append(strip)
            self.stretch_layout.addWidget(card)
            self.stretch_cards.append(box)
        self.tabs.setTabText(self.tabs.indexOf(self.stretch_page), f"3. Video-shot scenes ({len(self.stretch_rows) or 'none'})")
        if not self.stretch_rows:
            none = QLabel("No video-shot scenes were found in this episode. There is nothing to choose here.")
            none.setToolTip("The app treats every scene of this episode as film.")
            self.stretch_layout.addWidget(none)
        self.stretch_layout.addStretch(1)
        self._update_stretch_button()

    def _watch(self, start_s: float) -> None:
        video = self.result.get("deliverable_path", "")
        if video:
            self.tabs.setCurrentIndex(0)                     # Playback
            self.media.load(video, keep_position=False)
            self.media.seek_s(max(0.0, start_s - 1))
            self.media.play()

    def stretch_choices(self) -> list[tuple[int, int]]:
        """The scenes chosen to be interpolated."""
        return [(r["first"], r["last"]) for r, box in zip(self.stretch_rows, self.stretch_cards, strict=True)
                if box is not None and box.currentData()]

    def _update_stretch_button(self) -> None:
        chosen, able = set(self.stretch_choices()), [r for r in self.stretch_rows if r["can"]]
        # one interpolated the older way (MVTools) is made anew whatever the choice is
        changed = any(r["now"] == "interpolated" or ((r["first"], r["last"]) in chosen) != (r["now"] == "redrawn") for r in able)
        self.stretch_button.setEnabled(changed)
        self._update_frame_buttons()
        self.stretch_state.setText("" if not able else
                                   "Your choices differ from the finished file. Nothing changes until you press the button."
                                   if changed else "The finished file was made with these choices.")

    def preview_scenes(self) -> str | None:
        try:
            path = self.services.write_scene_preview_plan(self.episode)
        except FstkError as exc:
            QMessageBox.warning(self, "Previews not started", str(exc))
            return None
        self.scene_preview_button.setEnabled(False)
        self.stretch_state.setText("Making the previews. They appear here by themselves; this window stays open. If the "
                                   "episode is busy, they wait their turn (Progress and Queue tabs).")
        self._scene_timer.start()
        self.preview_ready.emit(str(path))
        return str(path)

    def _look_for_scene_previews(self) -> None:
        if self.services.video_scenes(self.episode)["previews_made"] == self._previews_made:
            return
        self._scene_timer.stop()
        keep = {(r["first"], r["last"]): box.currentIndex() for r, box in zip(self.stretch_rows, self.stretch_cards, strict=True)
                if box is not None}
        self._stretches_asked = False
        self._fill_stretches()
        for r, box in zip(self.stretch_rows, self.stretch_cards, strict=True):
            if box is not None and (r["first"], r["last"]) in keep:
                box.setCurrentIndex(keep[(r["first"], r["last"])])
        self._tab_shown(0)

    def play_stretch(self, row: int) -> None:
        clip = self.stretch_rows[row].get("preview")
        if not clip:
            QMessageBox.information(self, "No preview", "No preview clip was made for this scene.")
            return
        self.tabs.setTabVisible(0, True)
        self.tabs.setCurrentIndex(0)                     # Playback
        self.media.load(clip, keep_position=False)
        self.media.play()

    def apply_stretches(self, note: str | None = None) -> str | None:
        chosen = self.stretch_choices()
        able = sum(r["can"] for r in self.stretch_rows)
        if note is None:
            note = f"chosen in the final review: {len(chosen)} of {able} interpolated"
            if QMessageBox.question(
                    self, "Make the episode again?",
                    f"{len(chosen)} of {able} video-shot scenes will be interpolated, the others show real pictures only."
                    "\n\nWhen the changed scenes are a small part of the episode, only they are made again; otherwise the "
                    "whole picture is, which takes as long as the first time. Earlier files are kept."
                    ) != QMessageBox.StandardButton.Yes:
                return None
        try:
            path = self.services.write_scene_plan(self.episode, redraw=chosen, actor=self.actor)
            if self.pending is not None:
                self.services.decide(self.episode, self.pending, decision="REJECTED", actor=self.actor,
                                     note=f"made again with the chosen video-shot scenes: {note.strip()}")
        except FstkError as exc:
            QMessageBox.warning(self, "Not started", str(exc))
            return None
        self.plan_ready.emit(str(path))
        return str(path)

    # ---------------------------------------------------------------- A/V chunks
    def _chunks(self) -> list[dict]:
        return (self.result.get("av_check") or {}).get("chunks", [])

    def _fill_chunks(self) -> None:
        for btn in self.chunk_buttons:
            self.chunk_row.removeWidget(btn)
            btn.deleteLater()
        self.chunk_buttons, self._marks, self.current = [], {}, -1
        for i, c in enumerate(self._chunks()):
            btn = QPushButton(f"{i + 1}\n{_fmt_time(c['start_s'])[:-4]}")
            btn.setCheckable(True)
            btn.setMinimumHeight(44)
            btn.setToolTip(f"Chunk {i + 1}: {_fmt_time(c['start_s'])} – {_fmt_time(c['end_s'])}. Click to play it.")
            btn.clicked.connect(lambda _c=False, i=i: self.select_chunk(i, play=True))
            self.chunk_row.addWidget(btn)
            self.chunk_buttons.append(btn)
        pre = (self.result.get("av_check") or {}).get("prescreen") or {}
        if pre.get("confident"):
            # advice only: the reviewer still plays each chunk and can change any mark
            for i in range(len(self.chunk_buttons)):
                self.set_verdict(i, "ok")
            self.summary.setText(self.summary.text() + f"\nA/V pre-screen: {pre['reason']} — chunks pre-marked 'in sync'; "
                                                        "play each to confirm.")
        if self.chunk_buttons:
            self.select_chunk(next((i for i in range(len(self.chunk_buttons)) if i not in self._marks), 0), play=False)
        self._paint_chunks()

    def _paint_chunks(self) -> None:
        colours = {"ok": "#2e7d32", "early": "#ef6c00", "late": "#ef6c00"}
        for i, btn in enumerate(self.chunk_buttons):
            v = self._marks.get(i)
            colour = colours.get(v, "#616161")
            btn.setStyleSheet(f"QPushButton {{ background: {colour}; color: white; border-radius: 6px; "
                              f"border: {'3px solid white' if i == self.current else '1px solid #333'}; "
                              "padding: 2px 10px; }")
            btn.setChecked(i == self.current)
        chunks = self._chunks()
        ticks = [{"time_s": (c["start_s"] + c["end_s"]) / 2, "key": ("c", i), "label": f"chunk {i + 1}",
                  "tone": {"ok": "good", "early": "warn", "late": "warn"}.get(self._marks.get(i), "neutral")}
                 for i, c in enumerate(chunks)]
        ivs = self.result.get("review_intervals", [])
        marks = [{"start_s": iv["start_s"], "end_s": max(iv["end_s"], iv["start_s"] + 1), "tone": "bad",
                  "label": f"{iv.get('gate', '')}: {iv.get('reason', '')}"} for iv in ivs]
        ends = [c["end_s"] for c in chunks] + [iv["end_s"] for iv in ivs]
        duration = float(self.result.get("duration_s") or (max(ends) if ends else 0.0))
        self.timeline.set_data(duration, marks, ticks)
        self.timeline.select_tick(("c", self.current) if self.current >= 0 else None)
        has = 0 <= self.current < len(chunks)
        for b in (self.mark_ok, self.mark_early, self.mark_late):
            b.setEnabled(has and self.pending is not None)
        if has:
            c = chunks[self.current]
            v = self._marks.get(self.current)
            said = dict(VERDICT_CHOICES).get(v or "", "").lower() if v else "not judged yet"
            self.now_label.setText(f"Chunk {self.current + 1} of {len(chunks)} · {_fmt_time(c['start_s'])} – "
                                   f"{_fmt_time(c['end_s'])} · {said}")

    def select_chunk(self, row: int, *, play: bool = True) -> None:
        if not 0 <= row < len(self.chunk_buttons):
            return
        self.current = row
        self._paint_chunks()
        if play:
            self.play_chunk(row)

    def mark(self, verdict: str) -> None:
        """Mark the current chunk and move on to the next one not judged yet (and play it)."""
        if self.current < 0:
            return
        self.set_verdict(self.current, verdict)
        nxt = next((i for i in range(len(self.chunk_buttons)) if i not in self._marks), None)
        if nxt is not None:
            self.select_chunk(nxt, play=True)

    def _timeline_tick(self, key) -> None:
        if isinstance(key, tuple) and key[0] == "c":
            self.select_chunk(int(key[1]), play=True)

    def play_at(self, seconds: float) -> None:
        if any(isinstance(t.get("key"), tuple) and abs(float(t["time_s"]) - seconds) < 1e-6
               for t in self.timeline.ticks):
            return                                  # a chunk marker: the chunk's own clip is playing
        if not self.result.get("deliverable_path"):
            return
        self.play_moment(seconds)

    def play_moment(self, seconds: float) -> None:
        """Play the finished file from here."""
        if not self.result.get("deliverable_path"):
            return
        self.tabs.setCurrentIndex(0)                     # Playback
        if self.media.source != self.result.get("deliverable_path"):
            self.media.load(self.result.get("deliverable_path", ""), keep_position=False)
        self.media.seek_s(float(seconds))
        self.media.play()

    def set_verdict(self, row: int, verdict: str) -> None:
        if verdict:
            self._marks[row] = verdict
        else:
            self._marks.pop(row, None)
        self._paint_chunks()
        self._update_buttons()

    def verdicts(self) -> list[dict]:
        out = []
        for i, c in enumerate(self._chunks()):
            value = self._marks.get(i)
            if value:
                out.append({"t_s": c["t_s"], "verdict": value, "start_s": c["start_s"], "end_s": c["end_s"]})
        return out

    def play_chunk(self, row: int) -> None:
        chunks = self._chunks()
        if not 0 <= row < len(chunks):
            return
        self.tabs.setCurrentIndex(0)                     # Playback
        proxy = chunks[row].get("proxy")
        if proxy and Path(proxy).is_file():
            # H.264/AAC excerpt of exactly this chunk (plays where HEVC Main 10 does not); starts at 0
            self.media.load(proxy, keep_position=False)
            self.media.seek_s(0.0)
        else:
            if self.media.source != self.result.get("deliverable_path"):
                self.media.load(self.result.get("deliverable_path", ""), keep_position=False)
            self.media.seek_s(float(chunks[row]["start_s"]))
        self.media.play()

    def _update_buttons(self) -> None:
        n = len(self._chunks())
        marks = [v["verdict"] for v in self.verdicts()]
        pending = self.pending is not None
        ok = sum(1 for v in marks if v == "ok")
        self.sync_count.setText(f"{ok} of {n} chunks marked in sync" + (
            f" · {len(marks) - ok} marked out of step" if len(marks) > ok else ""))
        can = pending and not self.blockers and n > 0 and len(marks) == n and all(v == "ok" for v in marks)
        self.approve_button.setEnabled(can)
        self.approve_button.setToolTip(
            "Accept this delivery; your name is recorded." if can else
            "Not yet: " + ("; ".join(self.blockers) if self.blockers else
                           f"mark every chunk in sync first ({ok} of {n} done)."))
        self.rerun_button.setEnabled(pending and any(v in ("early", "late") for v in marks))
        self.reject_button.setEnabled(pending)
        # buttons that would do nothing are not there (owner, 2026-12-30: "the "in sync" button now doesn't click/do anything")
        for w in (self.sync_title, self.sync_count, self.mark_ok, self.mark_early, self.mark_late, self.decide_title,
                  self.approve_button, self.rerun_button, self.reject_button, self.endings):
            w.setVisible(pending)

    def _why_nothing_to_decide(self, report: str) -> tuple[str, str]:
        """(word, sentence) for a finished file that is only here to be watched."""
        why = self.services.outdated(self.episode, (report,))
        if why == "making":
            return "EARLIER FILE", "A new version is being made, so there is nothing to decide about this one. Its check opens when it is done."
        if why == "newer":
            return "EARLIER FILE", "A newer file is there, so there is nothing to decide about this one. Pick the newest in the list above."
        return "DECIDED", "You have decided about this file. You can still watch it."

    def rerun(self) -> str | None:
        marks = self.verdicts()
        summary = ", ".join(f"{_fmt_time(v['start_s'])} {dict(VERDICT_CHOICES)[v['verdict']].lower()}" for v in marks)
        try:
            path = self.services.write_av_rerun_plan(self.episode, qc_report=self.reports.currentData(),
                                                     verdicts=[{"t_s": v["t_s"], "verdict": v["verdict"]}
                                                               for v in marks])
            self.services.decide(self.episode, self.pending, decision="REJECTED", actor=self.actor,
                                 note=f"A/V check — rerun with corrections: {summary}")
        except FstkError as exc:
            QMessageBox.warning(self, "Rerun not started", str(exc))
            return None
        self.plan_ready.emit(str(path))
        self.load_report(self.reports.currentIndex())
        return str(path)

    def load_report(self, index: int) -> None:
        path = self.reports.itemData(index)
        if not path:
            return
        self.result = r = self.services.qc_result(path)
        self.redrawn.fill(self.services.redrawn_frames(self.episode, before=str(r.get("created_utc") or "")))
        self.tabs.setTabText(self.tabs.indexOf(self.redrawn), self.redrawn.title())
        gates = r.get("results", [])
        self.gates.setRowCount(len(gates))
        for i, g in enumerate(gates):
            status = QTableWidgetItem(g["status"])
            status.setForeground(QColor("white"))
            status.setBackground(QColor(STATUS_COLOURS.get(g["status"], "#616161")))
            self.gates.setItem(i, 0, QTableWidgetItem(g["gate"]))
            self.gates.setItem(i, 1, status)
            self.gates.setItem(i, 2, QTableWidgetItem(g.get("detail", "")))
        self.gates.resizeRowsToContents()
        self.intervals.clear()
        for iv in r.get("review_intervals", []):
            item = QListWidgetItem(f"{_fmt_time(iv['start_s'])} – {_fmt_time(iv['end_s'])}  {iv['gate']}: {iv['reason']}")
            item.setData(Qt.ItemDataRole.UserRole, iv)
            self.intervals.addItem(item)
        s = r.get("summary", {})
        self.pending = self.services.delivery_review_for(self.episode, path)
        blockers = [*s.get("failed_gates", []), *s.get("unverified_gates", [])]
        lines = [f"{r.get('episode')} {r.get('title', '')} — {Path(r.get('deliverable_path', '')).name}",
                 f"{s.get('pass', 0)} pass · {s.get('warn', 0)} warn · {s.get('skip', 0)} skip · "
                 f"{s.get('fail', 0)} fail/unverified"]
        if blockers:
            lines.append("Delivery cannot be approved on this report: " + ", ".join(blockers))
        corr = ((r.get("av_check") or {}).get("applied_correction") or {}).get("ld", {}).get("current")
        if corr:
            lines.append(f"LD audio timing correction in this file: {corr['offset_ms']:+.0f} ms, "
                         f"{corr['drift_ppm']:+.0f} ppm drift")
        if self.pending is not None:
            lines.append("Approve needs every chunk marked in sync; mark any chunk 'audio too early' or "
                         "'audio too late' and press Rerun to let the app re-correct.")
        self.summary.setText("\n".join(lines))
        if blockers:
            self.headline.setText(headline_html("CANNOT BE APPROVED", "An automatic check failed or could not be "
                                                "verified: " + ", ".join(blockers) + ". Reject it or fix and rerun.",
                                                "bad"))
        elif self.pending is None:
            self.headline.setText(headline_html(*self._why_nothing_to_decide(path), "neutral"))
        else:
            self.headline.setText(headline_html("WATCH AND LISTEN", f"Every automatic check passed. Watch the "
                                                f"{len(self._chunks())} chunks and mark each one.", "info"))
        self.warnings.setPlainText("Standing warnings:\n" + "\n".join(f"• {w}" for w in r.get("standing_warnings", [])))
        self.blockers = blockers
        self._fill_chunks()
        self._update_buttons()
        self.media.status.setText(f"{Path(r.get('deliverable_path', '')).name} (pick a chunk above, or click the timeline to play from there)")
        self.media.play_button.clicked.disconnect()
        self.media.play_button.clicked.connect(self._first_play)

    def _first_play(self) -> None:
        self.media.load(self.result.get("deliverable_path", ""), keep_position=False)
        self.media.play()
        self.media.play_button.clicked.disconnect()
        self.media.play_button.clicked.connect(self.media.play)

    def play_interval(self, item: QListWidgetItem) -> None:
        iv = item.data(Qt.ItemDataRole.UserRole)
        if self.media.source != self.result.get("deliverable_path"):
            self.media.load(self.result.get("deliverable_path", ""), keep_position=False)
        self.media.seek_s(float(iv["start_s"]))
        self.media.play()

    def decide(self, decision: str, note: str | None = None) -> str | None:
        if self.pending is None:
            return None
        if note is None and decision == "APPROVED":
            note = "A/V check: every chunk in sync — " + ", ".join(
                _fmt_time(v["start_s"]) for v in self.verdicts())
        if note is None:
            from PySide6.QtWidgets import QInputDialog

            note, ok = QInputDialog.getMultiLineText(self, f"{decision.title()} delivery",
                                                     "What did you watch/listen to, and what did you conclude?")
            if not ok:
                return None
        try:
            path = self.services.decide(self.episode, self.pending, decision=decision, note=note, actor=self.actor)
        except FstkError as exc:
            QMessageBox.warning(self, "Decision not recorded", str(exc))
            return None
        self.decided.emit(str(path))
        self.load_report(self.reports.currentIndex())
        if decision == "APPROVED" and self.isVisible():
            self.accept()                       # the main window shows the work carrying on
        return str(path)
