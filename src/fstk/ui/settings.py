"""Settings window: groups on the left, the selected group's options on the right.

Two scopes, switched at the top: **Defaults** (this machine, every episode) and **This episode**. Only the
Video and Audio groups exist per episode; there, "Use the defaults" ticked means the episode follows the
machine defaults, unticked means it keeps its own copy (recorded in the manifest with who and when). The
other groups are machine-wide and read-only in episode scope.
"""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QStyle,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from fstk.config.output import (
    AUDIO_CODECS,
    DEFAULTS,
    VIDEO_ENCODERS,
    OutputSettings,
    default_group,
    describe_audio,
    describe_video,
    validate_group,
)
from fstk.core.errors import FstkError
from fstk.ui.colours import quiet_css, readable

DROPOUT_TIP = ("Orc's Dropout Correction fills the specks and streaks where the disc's signal dropped out (ld-decode marks "
               "them) from the nearest clean lines of the same field.\n\n"
               "It always runs on an episode made from one capture and on discs that are not Star Trek, where nothing "
               "else fills them. A stack fills them from the other captures; this setting also runs it after the stack, "
               "for the few pixels no capture had clean. On unless you untick it.\n\n"
               "It applies to episodes whose captures have not been combined yet. A stacked episode that is already "
               "combined keeps its picture as it is.")

DVD_COPY_TIP = ("The finished-file run waits for the copy and then reads only that, so a DVD on a network share or a slow drive "
                "is read once. Needs room for the DVD file (usually 1 to 8 GB) on the working drive. Your own file is "
                "never changed or deleted.\n\nAn episode whose DVD was chosen before is copied when its finished file "
                "is started. One that already began keeps reading the DVD where it is. If a copy fails, the run reads "
                "the DVD where it is.\n\nThe copy goes along when the episode is handed to another machine.")
DIRECT_LINK_TIP = (
    "Hand-offs, cancels and what each computer is doing go straight from app to app and arrive at once. The shared "
    "folder still gets everything a moment later, and is read for a computer that cannot be reached: its app is closed or "
    "older, or its firewall does not allow FromStunToKill on Private networks.\n\n"
    "Off: only the shared folder is used, on this computer. Takes effect the next time the app starts.")
AUTO_SHARE_TIP = (
    "When Download and prepare is done, the episode goes on to its finished file without a click: on a faster computer "
    "that is free, or else in the queue here. The combined picture, the sound and the DVD are sent, and the "
    "captures only with the setting below. The work joins the queue there and starts when the files have arrived.\n\n"
    "If no DVD choice is recorded, the app asks for it first. An episode that already has finished work is not made again "
    "by itself.\n\nThe other computer must have this on too, have nothing of its own to work on (downloads do not count), have the "
    "room for the whole episode, and be done sooner with the copying counted in. If it does not answer, the episode "
    "carries on here.\n\nNot sent: an episode with a review still open, one whose captures you chose to keep, and "
    "one side of a film on several sides.\n\nThe two parts of a two-part episode go together or not at all: both are "
    "prepared here first, and the other computer needs room for both.")
AUTO_SHARE_CAPTURES_TIP = (
    "When an episode is downloaded, lined up and its sound is chosen, a faster computer may combine the captures too. About "
    "400 GB are copied, so it only happens when the episode is done at least 15 minutes sooner than by "
    "combining it here and sending the rest then. The other computer needs this on too, and room for all the captures.\n\nNot for two-part "
    "episodes: their captures are always combined here.")
DELETE_CAPTURES_TIP = ("Without asking, once an episode's captures are combined and its digital sound is chosen. Only captures "
                       "downloaded from the Archive: they can be downloaded again. Files you brought yourself are never "
                       "deleted.\n\nYou are still asked when a capture's sound could not be decoded. Episodes combined "
                       "before you ticked this are not touched. \"Restart from here\" on a step that reads the captures "
                       "downloads them again.")
SKIP_REVIEWS_TIP = ("For runs that finish overnight. A step that would ask you (the DVD match, film cadence, sound timing) goes on "
                    "with what it measured. Where you would choose, the app takes what loses nothing: the "
                    "whole program when its start is not found, both sounds as separate tracks, the suggested picture "
                    "and episode starts.\n\nThe run still stops for errors, failed checks of the finished file, a DVD "
                    "5.1 that does not line up with the LaserDisc, blocked steps and anything only you can know (NTSC or PAL "
                    "for raw captures).\n\nThe sync check of the "
                    "finished file waits under Reviews; from there you can correct the timing or restart a step. A run "
                    "already waiting for a review goes on when you start it again.")
DEVELOPER_TIP = ("For people contributing to FromStunToKill, not for making videos. Shows: the Save icon beside "
                 "the DVD probe step (writes a DVD opening pack for the app's packaged packs), Run › Run a plan "
                 "file…, commit hashes beside version numbers, and editable tool paths in Settings › Tools. Also keeps a "
                 "record of every finished episode in the app folder's “episodes” folder: its choices, trims, timing and "
                 "fixes as text, without media, names of people or computers. Off by default.")
PAGES = ("General", "Folders", "Video", "Audio", "Output", "Processing", "Tools", "Logging")
PER_EPISODE = ("Video", "Audio")
CHROMA_TEXT = {"422": "Full, as captured (4:2:2)", "420": "Standard (4:2:0, plays on more devices)"}
TUNE_TEXT = {"grain": "Grain", "film": "Film", "none": "None", "visual": "Visual quality", "psnr": "PSNR"}
PRIORITY_TEXT = {"normal": "Normal", "below_normal": "Below normal (recommended)", "idle": "Low (only when idle)"}


def _note(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setWordWrap(True)
    lab.setStyleSheet(f"color: {quiet_css()};")
    return lab


class VideoPage(QWidget):
    def set_advanced(self, on: bool) -> None:
        """Encoder tune and extra options show only with developer tools on (UI plan #20); the Result line states
        the tune either way."""
        for w in (self.tune, self.extra):
            self.form.setRowVisible(w, on)

    def __init__(self, available: set[str]):
        super().__init__()
        self.available = available
        lay = QVBoxLayout(self)
        self.use_defaults = QCheckBox("Use the defaults for this episode")
        lay.addWidget(self.use_defaults)
        self.body = QWidget()
        lay.addWidget(self.body)
        form = QFormLayout(self.body)
        self.form = form
        self.encoder = QComboBox()
        for enc in VIDEO_ENCODERS.values():
            ok = not available or enc.codec in available
            self.encoder.addItem(enc.label + ("" if ok else "  (not in this FFmpeg)"), enc.id)
            if not ok:
                self.encoder.model().item(self.encoder.count() - 1).setEnabled(False)
        form.addRow("Video encoder:", self.encoder)
        self.encoder_note = _note("")
        form.addRow("", self.encoder_note)
        self.chroma = QComboBox()
        form.addRow("Color detail:", self.chroma)

        quality = QGroupBox("Quality")
        q = QVBoxLayout(quality)
        row = QHBoxLayout()
        self.mode_quality = QRadioButton("Constant quality:")
        self.quality_value = QLabel()
        row.addWidget(self.mode_quality)
        row.addWidget(self.quality_value)
        row.addStretch(1)
        q.addLayout(row)
        self.quality = QSlider(Qt.Orientation.Horizontal)
        self.quality.setTickPosition(QSlider.TickPosition.TicksBelow)
        q.addWidget(self.quality)
        ends = QHBoxLayout()
        ends.addWidget(QLabel("| Smaller file, lower quality"))
        ends.addStretch(1)
        ends.addWidget(QLabel("Higher quality, larger file |"))
        q.addLayout(ends)
        row = QHBoxLayout()
        self.mode_bitrate = QRadioButton("Average bitrate (kb/s):")
        self.bitrate = QSpinBox()
        self.bitrate.setRange(500, 100_000)
        self.bitrate.setSingleStep(250)
        row.addWidget(self.mode_bitrate)
        row.addWidget(self.bitrate)
        row.addWidget(_note("two passes; constant quality is recommended — a fixed bitrate wastes bits on grain"))
        q.addLayout(row)
        self.modes = QButtonGroup(self)
        self.modes.addButton(self.mode_quality)
        self.modes.addButton(self.mode_bitrate)
        form.addRow(quality)

        prow = QHBoxLayout()
        prow.addWidget(QLabel("faster"))
        self.preset = QSlider(Qt.Orientation.Horizontal)
        self.preset.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.preset_value = QLabel()
        self.preset_value.setMinimumWidth(90)
        prow.addWidget(self.preset, 1)
        prow.addWidget(QLabel("smaller file, same quality"))
        prow.addWidget(self.preset_value)
        form.addRow("Encoder preset:", prow)
        self.tune = QComboBox()
        form.addRow("Encoder tune:", self.tune)
        self.extra = QLineEdit()
        self.extra.setPlaceholderText("advanced: key=value:key=value (color, range, tune and profile are fixed)")
        form.addRow("Extra options:", self.extra)
        form.addRow("Color range:", QLabel("Limited (LaserDisc video; fixed)"))
        self.set_advanced(False)
        self.summary = _note("")
        form.addRow("Result:", self.summary)

        from fstk.ui.tips import apply_common, apply_tips

        apply_tips(self, {
            "use_defaults": "Tick to give this episode the machine defaults. Untick to give it its own video "
                            "settings (kept with the episode and shown by a flag on the main window).",
            "encoder": "The video codec for the final encode. x265 (HEVC) is the default and the only one that "
                       "keeps film grain well at sensible sizes; the others are for players that need them.",
            "chroma": "How color detail is stored. 4:2:2 keeps the LaserDisc's full color resolution; 4:2:0 is more "
                      "compatible and smaller.",
            "mode_quality": "Constant quality: the encoder spends as many bits as each frame needs. Best for grain "
                            "and the recommended mode.",
            "quality": "Lower number = higher quality and a larger file (CRF/CQ scale of the chosen encoder).",
            "mode_bitrate": "Average bitrate: the file size is fixed in advance (two passes). Wastes bits on easy "
                            "scenes and starves grain; use only for a size target.",
            "bitrate": "Target average video bitrate in kb/s (500–100,000). Only used in average-bitrate mode.",
            "preset": "Speed against compression efficiency. Slower presets make a smaller file at the same "
                      "quality; quality-first is the project's default, and CPU time is not a concern.",
            "tune": "Encoder tuning. For x265 this is always grain (permanent: it protects the film grain).",
            "extra": "Advanced encoder options as key=value pairs separated by colons. Color, range, tune and "
                     "profile are fixed and refused here.",
        })
        self.quality_value.setToolTip("The value of the quality slider.")
        self.preset_value.setToolTip("The name of the selected preset.")
        apply_common(self)
        self.encoder.currentIndexChanged.connect(self._encoder_changed)
        self.use_defaults.toggled.connect(lambda on: self.body.setEnabled(not on))
        for w in (self.quality, self.preset):
            w.valueChanged.connect(self._refresh)
        for w in (self.mode_quality, self.mode_bitrate):
            w.toggled.connect(self._refresh)
        for w in (self.chroma, self.tune):
            w.currentIndexChanged.connect(self._refresh)
        self.bitrate.valueChanged.connect(self._refresh)
        self.extra.textChanged.connect(self._refresh)
        self._loading = False

    # -- helpers
    def _enc(self):
        return VIDEO_ENCODERS[self.encoder.currentData()]

    def _encoder_changed(self) -> None:
        if self._loading:
            return
        self._fill_for(default_group("video", self.encoder.currentData()))

    def _fill_for(self, v: dict[str, Any]) -> None:
        self._loading = True
        try:
            enc = VIDEO_ENCODERS[v["encoder"]]
            self.encoder.setCurrentIndex(self.encoder.findData(enc.id))
            self.encoder_note.setText(enc.note)
            self.chroma.clear()
            for c in enc.chromas:
                self.chroma.addItem(CHROMA_TEXT[c], c)
            self.chroma.setCurrentIndex(max(0, self.chroma.findData(v["chroma"])))
            has_q = enc.quality is not None
            for w in (self.mode_quality, self.quality, self.quality_value):
                w.setEnabled(has_q)
            self.mode_bitrate.setEnabled(enc.bitrate_mode)
            self.bitrate.setEnabled(enc.bitrate_mode)
            if has_q:
                lo, hi, _ = enc.quality
                self.quality.setRange(0, int(hi - lo))
                self.quality.setValue(int(hi - float(v["quality"])))     # right = better (lower CRF)
            self.bitrate.setValue(int(v.get("bitrate_kbps") or 6000))
            (self.mode_bitrate if v["mode"] == "bitrate" and enc.bitrate_mode else self.mode_quality).setChecked(True)
            self.preset.setEnabled(bool(enc.presets))
            if enc.presets:
                self.preset.setRange(0, len(enc.presets) - 1)
                pos = enc.presets.index(str(v["preset"])) if str(v["preset"]) in enc.presets else 0
                if enc.codec == "libsvtav1":                 # SVT: 0 is slowest; show slow → fast like x26x
                    pos = len(enc.presets) - 1 - pos
                self.preset.setValue(pos)
            self.tune.clear()
            for t in enc.tunes:
                self.tune.addItem(TUNE_TEXT.get(t, t), t)
            self.tune.setCurrentIndex(max(0, self.tune.findData(v["tune"])))
            self.tune.setEnabled(len(enc.tunes) > 1 and not enc.tune_locked)
            self.tune.setToolTip("x265 always uses tune grain (owner decision)" if enc.tune_locked else "")
            self.extra.setText(str(v.get("extra") or ""))
            self.extra.setEnabled(enc.codec in ("libx265", "libx264", "libsvtav1"))
        finally:
            self._loading = False
        self._refresh()

    def values(self) -> dict[str, Any]:
        enc = self._enc()
        preset = ""
        if enc.presets:
            pos = self.preset.value()
            if enc.codec == "libsvtav1":
                pos = len(enc.presets) - 1 - pos
            preset = enc.presets[pos]
        quality = (enc.quality[1] - self.quality.value()) if enc.quality else 0
        return {"encoder": enc.id, "mode": "bitrate" if self.mode_bitrate.isChecked() and enc.bitrate_mode
                else "quality", "quality": quality, "bitrate_kbps": self.bitrate.value(), "preset": preset,
                "tune": self.tune.currentData() or "", "chroma": self.chroma.currentData() or enc.chromas[0],
                "extra": self.extra.text().strip()}

    def _refresh(self) -> None:
        if self._loading:
            return
        enc, v = self._enc(), self.values()
        self.quality_value.setText(f"{enc.quality_label} {v['quality']}" if enc.quality else "lossless")
        self.preset_value.setText(f"{v['preset']}" + (" (slower = better)" if enc.codec == "libsvtav1" else "")
                                  if enc.presets else "—")
        problems = validate_group("video", v)
        self.summary.setText("; ".join(problems) if problems
                             else describe_video(OutputSettings(v, dict(DEFAULTS["audio"]))))

    def load(self, v: dict[str, Any], *, use_defaults: bool | None) -> None:
        self.use_defaults.setVisible(use_defaults is not None)
        self.use_defaults.setChecked(bool(use_defaults))
        self.body.setEnabled(not use_defaults)
        self._fill_for({**DEFAULTS["video"], **v})


class AudioPage(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        self.use_defaults = QCheckBox("Use the defaults for this episode")
        lay.addWidget(self.use_defaults)
        self.body = QWidget()
        lay.addWidget(self.body)
        b = QVBoxLayout(self.body)
        b.addWidget(_note("Delivered in this order: LD stereo (default track) · DVD 5.1 (only when the episode has "
                          "a DVD) · stereo compatibility copy · 5.1 compatibility copy (with the DVD 5.1 only). "
                          "Sample rate and bit depth stay as restored; no gain or dynamic-range compression is "
                          "applied."))
        self.rows: dict[str, tuple[QComboBox, QComboBox]] = {}
        self.include_51 = QCheckBox("Include the DVD 5.1 track when the episode has a DVD")
        self.compat = QCheckBox("Add a stereo compatibility track (for players without FLAC)")
        self.compat51 = QCheckBox("Add a 5.1 compatibility track (for players and receivers without FLAC)")
        for key, title, channels, lossy_only, toggle in (
                ("stereo", "LD stereo (from the LaserDisc digital audio)", 2, False, None),
                ("fiveone", "DVD 5.1 (retimed to the LaserDisc picture)", 6, False, self.include_51),
                ("compat", "Compatibility stereo", 2, True, self.compat),
                ("compat51", "Compatibility 5.1 (made from the DVD 5.1)", 6, True, self.compat51)):
            box = QGroupBox(title)
            form = QFormLayout(box)
            if toggle is not None:
                form.addRow(toggle)
            codec, rate = QComboBox(), QComboBox()
            for c in AUDIO_CODECS.values():
                if lossy_only and c.lossless:
                    continue
                codec.addItem(c.label, c.id)
            codec.currentIndexChanged.connect(lambda _i, k=key, ch=channels: self._codec_changed(k, ch))
            form.addRow("Codec:", codec)
            form.addRow("Bitrate (kb/s):", rate)
            if toggle is not None:
                toggle.toggled.connect(lambda on, c=codec, r=rate, k=key, ch=channels: (
                    c.setEnabled(on), self._codec_changed(k, ch)))
            self.rows[key] = (codec, rate)
            b.addWidget(box)
        self.summary = _note("")
        b.addWidget(self.summary)
        b.addStretch(1)
        from fstk.ui.tips import apply_tips

        apply_tips(self, {
            "use_defaults": "Tick to give this episode the machine defaults. Untick to give it its own audio "
                            "settings.",
            "include_51": "Add the DVD's 5.1 mix, retimed to the LaserDisc picture, as a second track. Only used "
                          "when the episode has a DVD.",
            "compat": "Add a lossy stereo copy of the LD sound, for players and devices that cannot play FLAC.",
            "compat51": "Add a lossy copy of the DVD 5.1 last, for players and receivers that cannot play FLAC 5.1 "
                        "(AC-3 640 kb/s plays almost everywhere). Needs the DVD 5.1 track; only on episodes with a "
                        "DVD.",
        })
        names = {"stereo": "LD stereo", "fiveone": "DVD 5.1", "compat": "compatibility",
                 "compat51": "5.1 compatibility"}
        for key, (codec, rate) in self.rows.items():
            codec.setToolTip(f"The codec for the {names[key]} track. FLAC is lossless; AAC, Opus and AC-3 are lossy.")
            rate.setToolTip(f"The bitrate for the {names[key]} track in kb/s. A lossless codec has no bitrate.")
        self.use_defaults.toggled.connect(lambda on: self.body.setEnabled(not on))
        for _codec, rate in self.rows.values():
            rate.currentIndexChanged.connect(self._refresh)
        self.include_51.toggled.connect(self._refresh)
        self.compat.toggled.connect(self._refresh)
        self.compat51.toggled.connect(self._refresh)
        self.include_51.toggled.connect(self._fiveone_toggled)
        self._loading = False

    def _fiveone_toggled(self, on: bool) -> None:
        """The 5.1 compatibility track is made from the DVD 5.1: without it there is nothing to make it from."""
        self.compat51.setEnabled(on)
        self.rows["compat51"][0].setEnabled(on and self.compat51.isChecked())
        self._codec_changed("compat51", 6, int(self.rows["compat51"][1].currentData() or 0))

    def _codec_changed(self, key: str, channels: int, bitrate: int | None = None) -> None:
        codec, rate = self.rows[key]
        c = AUDIO_CODECS[codec.currentData()]
        rate.blockSignals(True)
        rate.clear()
        for kbps in (c.bitrates or {}).get(channels, ()):
            rate.addItem(str(kbps), kbps)
        if not c.lossless:
            want = bitrate if bitrate in c.bitrates[channels] else c.default_bitrate[channels]
            rate.setCurrentIndex(rate.findData(want))
        enabled = codec.isEnabled() and not c.lossless
        rate.setEnabled(enabled)
        rate.blockSignals(False)
        self._refresh()

    def values(self) -> dict[str, Any]:
        out: dict[str, Any] = {"include_51": self.include_51.isChecked(), "compat": self.compat.isChecked(),
                               "compat51": self.compat51.isChecked() and self.include_51.isChecked()}
        for key, (codec, rate) in self.rows.items():
            out[f"{key}_codec"] = codec.currentData()
            out[f"{key}_bitrate"] = int(rate.currentData() or 0)
        return out

    def _refresh(self) -> None:
        if self._loading:
            return
        v = self.values()
        problems = validate_group("audio", v)
        self.summary.setText("Result: " + ("; ".join(problems) if problems
                                           else describe_audio(OutputSettings(dict(DEFAULTS["video"]), v))))

    def load(self, v: dict[str, Any], *, use_defaults: bool | None) -> None:
        v = {**DEFAULTS["audio"], **v}
        self.use_defaults.setVisible(use_defaults is not None)
        self.use_defaults.setChecked(bool(use_defaults))
        self.body.setEnabled(not use_defaults)
        self._loading = True
        self.include_51.setChecked(v["include_51"])
        self.compat.setChecked(v["compat"])
        self.compat51.setChecked(bool(v["compat51"]))
        for key, (codec, _rate) in self.rows.items():
            codec.setCurrentIndex(max(0, codec.findData(v[f"{key}_codec"])))
        self.rows["fiveone"][0].setEnabled(v["include_51"])
        self.rows["compat"][0].setEnabled(v["compat"])
        self.compat51.setEnabled(bool(v["include_51"]))
        self.rows["compat51"][0].setEnabled(bool(v["compat51"]) and bool(v["include_51"]))
        self._loading = False
        for key, channels in (("stereo", 2), ("fiveone", 6), ("compat", 2), ("compat51", 6)):
            self._codec_changed(key, channels, int(v[f"{key}_bitrate"] or 0))


class SettingsDialog(QDialog):
    def __init__(self, services, episode: str | None = None, parent=None, *, actor: str = "operator"):
        super().__init__(parent)
        self.services, self.episode, self.actor = services, episode, actor
        self.reencode_plan = None
        self.setWindowTitle("Settings")
        self.resize(940, 640)
        outer = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("Settings for:"))
        self.scope = QComboBox()
        self.scope.addItem("Defaults (this computer, every episode)", None)
        if episode:
            self.scope.addItem(f"This episode only — {episode}", episode)
        top.addWidget(self.scope, 1)
        outer.addLayout(top)
        self.scope_note = _note("")
        outer.addWidget(self.scope_note)

        middle = QHBoxLayout()
        self.groups = QListWidget()
        self.groups.setObjectName("settingsNav")
        self.groups.setSpacing(2)
        self.groups.setStyleSheet("#settingsNav::item { padding: 6px 8px; }")
        icons = {"General": QStyle.StandardPixmap.SP_ComputerIcon, "Folders": QStyle.StandardPixmap.SP_DirIcon,
                 "Video": QStyle.StandardPixmap.SP_MediaPlay, "Audio": QStyle.StandardPixmap.SP_MediaVolume,
                 "Output": QStyle.StandardPixmap.SP_DriveHDIcon, "Processing": QStyle.StandardPixmap.SP_BrowserReload,
                 "Tools": QStyle.StandardPixmap.SP_FileDialogDetailedView,
                 "Logging": QStyle.StandardPixmap.SP_FileDialogContentsView}
        for name in PAGES:
            self.groups.addItem(QListWidgetItem(self.style().standardIcon(icons[name]), name))
        self.groups.setFixedWidth(170)
        self.stack = QStackedWidget()
        middle.addWidget(self.groups)
        middle.addWidget(self.stack, 1)
        outer.addLayout(middle, 1)

        self.pages: dict[str, QWidget] = {}
        self.video = VideoPage(services.available_encoders())
        self.audio = AudioPage()
        builders = {"General": self._general, "Folders": self._folders, "Video": lambda: self.video,
                    "Audio": lambda: self.audio, "Output": self._output, "Processing": self._processing,
                    "Tools": self._tools, "Logging": self._logging}
        for name in PAGES:
            page = builders[name]()
            self.pages[name] = page
            self.stack.addWidget(page)
        self._wire_developer()                        # General and Tools are both built now
        self.groups.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.groups.setCurrentRow(PAGES.index("General"))           # owner 2026-12-12: General opens first

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        from fstk.ui.tips import apply_common, apply_tips

        apply_tips(self, {
            "scope": "Whose settings you are editing: the defaults for every episode on this computer, or just this "
                     "episode.",
            "groups": "Setting groups. Video and Audio can be set per episode; the others apply to the whole "
                      "computer.",
            "operator": "Your name, recorded with every review and decision. Blank uses user@computer.",
            "notifications": "Show a desktop notification when a step needs you, a step fails, or a run ends.",
            "catalog_days": "How old the Archive catalog may get before fstk offers to refresh it.",
            "restart_idle": "A sync put a newer version in the app's folder: restart into it as soon as nothing runs "
                            "here (the queue carries on after the restart). Off: the banner offers it instead.",
            "lossless": "Video quality renders the finished picture once to a lossless FFV1 file, and the encode reads "
                        "that file instead of running the picture chain a second time. Roughly halves the video "
                        "time; needs about 30 GB more per episode while it is in use. Each episode keeps the choice "
                        "it had when its intake started: changing this affects episodes whose intake starts later.",
            "use_suggested": "Move the working folder to the drive suggested above. Only the setting changes; "
                             "nothing is copied or deleted.",
            "reserve": "Free space that must stay on a drive after a step's planned writes. A step that would "
                       "leave less waits (blocked by disk space) instead of starting.",
            "priority": "How much CPU the tools get against everything else you run. Takes effect for tools "
                        "started from now on.",
            "tool_table": "The external programs fstk uses. A blank path means the copy found on PATH.",
            "log_level": "How much detail the application log records. Detailed is bigger but helps bug reports.",
        })
        self.advice_label.setToolTip("Where your folders sit against the room those drives have.")
        self.volume_table.setToolTip("Every drive on this computer, with its free space.")
        apply_common(self)
        self.scope.currentIndexChanged.connect(self._scope_changed)
        self._scope_changed()

    # ------------------------------------------------------------------ machine-wide pages
    def _general(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        prefs = self.services.app_prefs()
        self.operator = QLineEdit(str(prefs["operator"]))
        self.operator.setPlaceholderText("recorded with your review decisions; blank = user@computer")
        form.addRow("Your name:", self.operator)
        self.notifications = QCheckBox("Desktop notification when a step needs you, fails, or a run ends")
        self.notifications.setChecked(bool(prefs["notifications"]))
        form.addRow("Notifications:", self.notifications)
        self.keep_awake = QCheckBox("Keep this computer awake while work runs (only when plugged in)")
        self.keep_awake.setObjectName("keep_awake")
        self.keep_awake.setChecked(bool(prefs["keep_awake"]))
        self.keep_awake.setToolTip("Holds off sleep while an episode is being worked on or files are being transferred. "
                                   "The screen can still turn off. On battery, paused or idle, the computer sleeps as "
                                   "usual. Closing a laptop's lid can still put it to sleep.")
        form.addRow("Sleep:", self.keep_awake)
        self.catalog_days = QSpinBox()
        self.catalog_days.setRange(1, 365)
        self.catalog_days.setSuffix(" days")
        self.catalog_days.setValue(int(prefs["catalog_refresh_days"]))
        form.addRow("Re-check the Archive catalog after:", self.catalog_days)
        self.restart_idle = QCheckBox("When a newer version arrives, restart by itself once the work here is done")
        self.restart_idle.setChecked(bool(prefs["restart_when_idle"]))
        form.addRow("Updates:", self.restart_idle)
        self.lossless = QCheckBox("Render the finished picture once to a lossless file that the encode reads")
        self.lossless.setChecked(bool(prefs["lossless_intermediate"]))
        self.lossless.setText("Save the finished picture once before encoding (about halves the video time; about "
                              "30 GB more per episode)")
        from fstk.workspace import copies

        self.copies = QComboBox()
        self.copies.setObjectName("copies")
        for n in range(1, copies.MAX_COPIES + 1):
            self.copies.addItem(f"{n} (no stacking)" if n == 1 else str(n), n)
        self.copies.setCurrentIndex(self.copies.findData(copies.profile_default(prefs)))
        self.copies.setToolTip(copies.tooltip())

        self.dropouts_all = QCheckBox("Correct dropouts on stacked episodes too")
        self.dropouts_all.setObjectName("dropout_correction")
        self.dropouts_all.setChecked(self.services.dropouts_every_episode())
        self.dropouts_all.setToolTip(DROPOUT_TIP)

        from fstk.install import localcopy

        self.local_copy = QCheckBox("Run the app from a copy on this computer (only when the app folder is on a network share)")
        self.local_copy.setObjectName("local_copy")
        self.local_copy.setChecked(self.services.local_copy_enabled())
        self.local_copy.setToolTip(localcopy.TOOLTIP)
        form.addRow("App code:", self.local_copy)
        self.developer = QCheckBox("Show developer tools (tool paths, plan files, encoder tune and options)")
        self.developer.setObjectName("developer_mode")
        self.developer.setChecked(bool(prefs["developer_mode"]))
        self.developer.setToolTip(DEVELOPER_TIP)
        form.addRow("Advanced:", self.developer)
        return w

    def _wire_developer(self) -> None:
        self.developer.toggled.connect(self._tools_editable)
        self.developer.toggled.connect(self.video.set_advanced)
        self.developer.toggled.connect(self._developer_logging)
        self._tools_editable(self.developer.isChecked())
        self.video.set_advanced(self.developer.isChecked())

    def _developer_logging(self, on: bool) -> None:
        """Developer mode turns on Detailed (DEBUG) logging; turning it off goes back to Normal (owner 2026-12-21)."""
        if on:
            self.log_level.setCurrentIndex(self.log_level.findData("DEBUG"))
        elif self.log_level.currentData() == "DEBUG":
            self.log_level.setCurrentIndex(self.log_level.findData("INFO"))

    def _folders(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        p = self.services.profile
        self.folders_text = _note("")
        self._show_folders()
        lay.addWidget(self.folders_text)
        change = QPushButton("Change folders…")
        change.setToolTip("Choose the data folder, the working folder and (optionally) a separate folder for "
                          "finished files.")
        change.clicked.connect(self._change_folders)
        lay.addWidget(change, 0, Qt.AlignmentFlag.AlignLeft)
        self.advice_label = _note("")
        self.advice_label.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(self.advice_label)
        self.use_suggested = QPushButton("Use the suggested working folder")
        self.use_suggested.clicked.connect(self._use_suggested)
        lay.addWidget(self.use_suggested, 0, Qt.AlignmentFlag.AlignLeft)
        self.volume_table = QLabel()
        self.volume_table.setTextFormat(Qt.TextFormat.RichText)
        self.volume_table.setWordWrap(True)
        lay.addWidget(self.volume_table)
        self._suggested = ""
        self._show_advice()
        form = QFormLayout()
        self.reserve = QDoubleSpinBox()
        self.reserve.setRange(1, 10_000)
        self.reserve.setSuffix(" GiB")
        self.reserve.setValue(float(p.limits.min_free_gb))
        form.addRow("Keep this much space free:", self.reserve)
        lay.addLayout(form)
        lay.addWidget(_note("A step that would leave less than this free on its disk waits (blocked by disk space) "
                            "instead of starting."))
        prefs = self.services.app_prefs()
        files = QGroupBox("Episode files")
        box = QVBoxLayout(files)
        self.dvd_copy = QCheckBox("Copy the DVD file into the working folder as soon as it is chosen")
        self.dvd_copy.setObjectName("dvd_copy")
        self.dvd_copy.setChecked(bool(prefs["dvd_copy"]))
        self.dvd_copy.setToolTip(DVD_COPY_TIP)
        box.addWidget(self.dvd_copy)
        self.delete_captures = QCheckBox("Delete the captures automatically once they are no longer needed")
        self.delete_captures.setObjectName("delete_captures")
        self.delete_captures.setChecked(bool(prefs["delete_captures"]))
        self.delete_captures.setToolTip(DELETE_CAPTURES_TIP)
        box.addWidget(self.delete_captures)
        lay.addWidget(files)
        several = QGroupBox("Several computers")
        box = QVBoxLayout(several)
        self.direct_link = QCheckBox("Talk to the apps on the other computers directly")
        self.direct_link.setObjectName("direct_link")
        self.direct_link.setChecked(bool(prefs["direct_link"]))
        self.direct_link.setToolTip(DIRECT_LINK_TIP)
        box.addWidget(self.direct_link)
        self.auto_share = QCheckBox("Send episodes to a faster computer, and take them from slower ones, automatically")
        self.auto_share.setObjectName("auto_share")
        self.auto_share.setChecked(bool(prefs["auto_share"]))
        self.auto_share.setToolTip(AUTO_SHARE_TIP)
        box.addWidget(self.auto_share)
        self.auto_share_captures = QCheckBox("Also before the captures are combined, sending the captures too")
        self.auto_share_captures.setObjectName("auto_share_captures")
        self.auto_share_captures.setChecked(bool(prefs["auto_share_captures"]))
        self.auto_share_captures.setToolTip(AUTO_SHARE_CAPTURES_TIP)
        self.auto_share_captures.setEnabled(self.auto_share.isChecked())
        self.auto_share.toggled.connect(self.auto_share_captures.setEnabled)
        row = QHBoxLayout()
        row.addSpacing(24)
        row.addWidget(self.auto_share_captures)
        row.addStretch(1)
        box.addLayout(row)
        box.addWidget(_note("Turn it on on every computer that should take part. The computer that sends an episode "
                            "deletes its own copy, captures included, once the other has every file, checked."))
        several.setVisible(bool(p.shared_root))
        lay.addWidget(several)
        lay.addStretch(1)
        return w

    def _show_folders(self) -> None:
        p = self.services.profile
        self.folders_text.setText(f"Data (state, reports, logs): {p.data_root}\nWorking folder (media): "
                                  f"{p.media_root}\nFinished files: {p.roots.get('out') or 'inside the working folder'}")

    def _show_advice(self) -> None:
        """Where the folders sit against the room those drives have (before work starts, not after it fails)."""
        from fstk.workspace.volumes import advise, desktop_mount_advice, list_volumes

        volumes = list_volumes()
        advice = advise(self.services.profile, volumes) + desktop_mount_advice(self.services.profile)
        colour = {"block": "#c62828", "warn": "#ef6c00", "info": "#1565c0", "ok": "#2e7d32"}
        self.advice_label.setText("<br>".join(f"<span style='color:{readable(colour[a.level]).name()}'>●</span> {a.text}" for a in advice))
        work = next((a for a in advice if a.what == "Working folder"), None)
        self._suggested = work.suggestion if work and work.level in ("block", "warn") else ""
        self.use_suggested.setVisible(bool(self._suggested))
        if self._suggested:
            self.use_suggested.setText(f"Use {self._suggested} for working files")
        self.volume_table.setText("<b>Drives on this computer</b><br>" + "<br>".join(
            ("&nbsp;&nbsp;" + v.label() + ("" if v.suggestible else " — not suggested for heavy work")) for v in volumes))

    def _use_suggested(self) -> None:
        from fstk.config.profile import change_folders

        try:
            change_folders(self.services.profile, media_root=self._suggested)
        except FstkError as exc:
            QMessageBox.warning(self, "Folders", str(exc))
            return
        self._show_folders()
        self._show_advice()

    def _change_folders(self) -> None:
        from fstk.ui.folders import FoldersDialog

        dlg = FoldersDialog(self.services.profile, self)
        if dlg.exec():
            self._show_folders()
            self._show_advice()

    def _output(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("Container: Matroska (.mkv)"))
        lay.addWidget(_note("Every codec offered under Video and Audio, the subtitles and the track titles fit "
                            "in Matroska. Finished files are named “<series> - <SxxEyy> - <title> - LD.mkv” "
                            "(Deep Space 9 - S02E08 - Necessary Evil - LD.mkv); a re-encode or an A/V correction "
                            "makes … - LD-r2.mkv, -r3 … and never overwrites an earlier file."))
        lay.addWidget(_note("Changing Video or Audio settings after an episode is finished re-runs only "
                            "encode → remux → QC from the lossless master; nothing earlier is redone."))
        lay.addStretch(1)
        return w

    def _processing(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        self.priority = QComboBox()
        for k, text in PRIORITY_TEXT.items():
            self.priority.addItem(text, k)
        self.priority.setCurrentIndex(self.priority.findData(self.services.app_prefs()["priority"]))
        form.addRow("Tool priority:", self.priority)
        form.addRow("", _note("Below normal keeps the computer responsive while Orc, VapourSynth and the encoder "
                              "use every core. Takes effect for tools started from now on."))
        form.addRow("Heavy jobs at once:", QLabel("1 (one stack/encode at a time; downloads run alongside)"))
        self.download_turns = QComboBox()
        self.download_turns.setObjectName("download_turns")
        for key, text in (("drive", "One episode at a time on each hard disk (recommended)"),
                          ("one", "One episode at a time"), ("all", "All episodes at once")):
            self.download_turns.addItem(text, key)
        self.download_turns.setCurrentIndex(self.download_turns.findData(self.services.app_prefs()["download_turns"]))
        self.download_turns.setToolTip("A hard disk that several episodes are written to at once slows all of them, and "
                                       "everything else that uses it. Episodes that go to an SSD, or to different drives, "
                                       "download side by side.\n\nA network drive, and a USB drive that does not say what "
                                       "it is, counts as a hard disk.\n\nThe others wait in the queue; Start anyway on the Queue tab starts "
                                       "one beside the one that is downloading.\n\nWithin an episode the app tries three "
                                       "and four files at once and keeps that only while it is faster.")
        form.addRow("Downloads:", self.download_turns)
        # moved here from General (UI plan #20): they decide how an episode is processed
        form.addRow("Captures to download and stack:", self.copies)
        form.addRow("Dropout correction:", self.dropouts_all)
        form.addRow("Finished picture:", self.lossless)
        self.skip_reviews = QCheckBox("Skip human reviews, so runs finish on their own")
        self.skip_reviews.setObjectName("skip_reviews")
        self.skip_reviews.setChecked(bool(self.services.app_prefs()["skip_reviews"]))
        self.skip_reviews.setToolTip(SKIP_REVIEWS_TIP)
        self.skip_reviews.clicked.connect(self._confirm_skip_reviews)
        self.carry_on = QCheckBox("Carry on while a review waits")
        self.carry_on.setObjectName("carry_on")
        self.carry_on.setChecked(bool(self.services.app_prefs()["carry_on"]))
        self.carry_on.setToolTip("When a step asks you to look at something, the run works on with the result it measured. "
                                 "Approve it whenever you like. If you reject it, that step and everything made from it "
                                 "are done again.\n\nThe finished file still waits for your check, and it can be "
                                 "approved only when the earlier reviews are decided. Where you have to choose something "
                                 "(where the program starts, NTSC or PAL), the run still waits.")
        form.addRow("Reviews:", self.carry_on)
        form.addRow("", self.skip_reviews)
        form.addRow("", _note("With reviews skipped, a wrong match or bad timing is not caught until the end, and a whole "
                              "run can be wasted. Errors, failures and blocked steps still stop a run. The final check "
                              "stays available after the episode is finished."))
        return w

    def _confirm_skip_reviews(self, on: bool) -> None:
        if not on:
            return
        box = QMessageBox(QMessageBox.Icon.Warning, "Skip human reviews?",
                          "Nothing will wait for you: when a step is unsure, the run goes on with its best result.\n\n"
                          "If that result is wrong, everything after it is wrong too, and the whole run, often many "
                          "hours, can be wasted. Turn this on once you trust the app with your discs.", parent=self)
        box.setInformativeText("Errors, failures and blocked steps still stop a run. You can check each finished episode "
                               "afterwards, and restart from any step.")
        go = box.addButton("Skip reviews", QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(box.addButton(QMessageBox.StandardButton.Cancel))
        box.exec()
        if box.clickedButton() is not go:
            self.skip_reviews.setChecked(False)

    def _tools(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(_note("Leave a path blank to use the copy found on PATH."))
        self.tools_locked = _note("The paths can be changed with Show developer tools (General). The app finds its tools by "
                                  "itself; Check tools shows which copies it uses.")
        lay.addWidget(self.tools_locked)
        self.tool_table = QTableWidget(0, 3)
        self.tool_table.setHorizontalHeaderLabels(["Tool", "Path", ""])
        self.tool_table.horizontalHeader().setStretchLastSection(False)
        self.tool_table.setColumnWidth(0, 110)
        self.tool_table.setColumnWidth(1, 480)
        names = sorted({"ffmpeg", "ffprobe", "vspipe", "orc", "sevenzip", *self.services.profile.tools})
        for name in names:
            r = self.tool_table.rowCount()
            self.tool_table.insertRow(r)
            item = QTableWidgetItem(name)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.tool_table.setItem(r, 0, item)
            self.tool_table.setItem(r, 1, QTableWidgetItem(self.services.profile.tools.get(name, "")))
            browse = QPushButton("Browse…")
            browse.clicked.connect(lambda _c=False, row=r: self._browse_tool(row))
            self.tool_table.setCellWidget(r, 2, browse)
        lay.addWidget(self.tool_table, 1)
        check = QPushButton("Check tools")
        check.setToolTip("Run each tool to confirm it is found and report its version.")
        check.clicked.connect(self._check_tools)
        lay.addWidget(check, 0, Qt.AlignmentFlag.AlignLeft)
        self.tool_result = _note("")
        lay.addWidget(self.tool_result)
        return w

    def _tools_editable(self, on: bool) -> None:
        """Settings › Tools: tool paths are a contributor's setting (owner 2026-12-12); read-only otherwise."""
        from PySide6.QtWidgets import QAbstractItemView

        self.tool_table.setEditTriggers(QAbstractItemView.EditTrigger.AllEditTriggers if on
                                        else QAbstractItemView.EditTrigger.NoEditTriggers)
        for r in range(self.tool_table.rowCount()):
            self.tool_table.cellWidget(r, 2).setEnabled(on)
        self.tools_locked.setVisible(not on)

    def _browse_tool(self, row: int) -> None:
        path, _ = QFileDialog.getOpenFileName(self, f"Locate {self.tool_table.item(row, 0).text()}")
        if path:
            self.tool_table.item(row, 1).setText(path)

    def _tool_paths(self) -> dict[str, str]:
        return {self.tool_table.item(r, 0).text(): self.tool_table.item(r, 1).text().strip()
                for r in range(self.tool_table.rowCount())}

    def _check_tools(self) -> None:
        try:
            self.services.save_tools(self._tool_paths())
            rows = self.services.tool_status()
        except Exception as exc:  # show anything; this is a diagnostic
            self.tool_result.setText(f"could not check: {exc}")
            return
        self.tool_result.setText("\n".join(f"{r.get('name')}: {r.get('status')} — {r.get('detail')}" for r in rows))

    def _logging(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        self.log_level = QComboBox()
        for lvl, text in (("INFO", "Normal (INFO)"), ("DEBUG", "Detailed (DEBUG)"), ("WARNING", "Problems only")):
            self.log_level.addItem(text, lvl)
        self.log_level.setCurrentIndex(self.log_level.findData(self.services.app_prefs()["log_level"]))
        form.addRow("Log detail:", self.log_level)
        form.addRow("", _note("The application log and crash log are always written. The FSTK_LOG_LEVEL "
                              "environment variable, when set, wins over this."))
        parent = self.parent()
        for text, slot in (("Open logs folder", "open_logs"), ("Save debug bundle…", "save_bundle")):
            if parent is not None and hasattr(parent, slot):
                b = QPushButton(text)
                b.setToolTip({"open_logs": "Open the folder with the application log and crash log.",
                              "save_bundle": "Zip the logs, settings and job state (no media) to attach to a "
                                             "bug report."}[slot])
                b.clicked.connect(getattr(parent, slot))
                form.addRow("", b)
        return w

    # ------------------------------------------------------------------ scope
    def _scope_changed(self) -> None:
        ep = self.scope.currentData()
        # the scope in the title too, so a change meant for one episode is not missed (UI plan #20)
        self.setWindowTitle(f"Settings: {ep} only" if ep else "Settings: defaults for every episode")
        if ep:
            own = self.services.project_output(ep)
            defaults = self.services.output_defaults()
            self.video.load(own.get("video") or defaults["video"], use_defaults="video" not in own)
            self.audio.load(own.get("audio") or defaults["audio"], use_defaults="audio" not in own)
            from fstk.config.output import override_lines

            info = self.services.output_override_info(ep)
            self.scope_note.setText(
                "Video and Audio can differ for this episode. Untick “Use the defaults” to give it its own settings. "
                "The other groups apply to the whole computer."
                + ("\n\n⚑ " + "\n".join(override_lines(info)) if info else ""))
        else:
            d = self.services.output_defaults()
            self.video.load(d["video"], use_defaults=None)
            self.audio.load(d["audio"], use_defaults=None)
            self.scope_note.setText("Defaults apply to every episode that does not have its own settings.")
        for name, page in self.pages.items():
            if name not in PER_EPISODE:
                page.setEnabled(ep is None)
        for i, name in enumerate(PAGES):
            item = self.groups.item(i)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEnabled if (ep is None or name in PER_EPISODE)
                          else item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
        if ep and PAGES[self.groups.currentRow()] not in PER_EPISODE:
            self.groups.setCurrentRow(PAGES.index("Video"))

    # ------------------------------------------------------------------ save
    def save(self) -> None:
        ep = self.scope.currentData()
        try:
            video, audio = self.video.values(), self.audio.values()
            for group, values in (("video", video), ("audio", audio)):
                problems = validate_group(group, values)
                if problems:
                    raise FstkError(f"{group.title()}: " + "; ".join(problems))
            if ep:
                changed = False
                before = self.services.project_output(ep)
                for group, values, page in (("video", video, self.video), ("audio", audio, self.audio)):
                    new = None if page.use_defaults.isChecked() else values
                    old = before.get(group)
                    if new != (None if old is None else {**DEFAULTS[group], **old}):
                        self.services.save_project_output(ep, group, new, actor=self.actor)
                        changed = True
                if changed and self.services.has_encode(ep):
                    self._offer_reencode(ep)
            else:
                self.services.save_output_defaults("video", video)
                self.services.save_output_defaults("audio", audio)
                self.services.save_app_prefs({"operator": self.operator.text().strip(),
                                              "notifications": self.notifications.isChecked(),
                                              "catalog_refresh_days": self.catalog_days.value(),
                                              "keep_awake": self.keep_awake.isChecked(),
                                              "restart_when_idle": self.restart_idle.isChecked(),
                                              "lossless_intermediate": self.lossless.isChecked(),
                                              "copies_default": int(self.copies.currentData()),
                                              "dropout_correction": "all" if self.dropouts_all.isChecked() else "single",
                                              "developer_mode": self.developer.isChecked(),
                                              "skip_reviews": self.skip_reviews.isChecked(),
                                              "carry_on": self.carry_on.isChecked(),
                                              "download_turns": self.download_turns.currentData(),
                                              "direct_link": self.direct_link.isChecked(),
                                              "auto_share": self.auto_share.isChecked(),
                                              "auto_share_captures": self.auto_share_captures.isChecked(),
                                              "dvd_copy": self.dvd_copy.isChecked(),
                                              "delete_captures": self.delete_captures.isChecked(),
                                              "log_level": self.log_level.currentData(),
                                              "priority": self.priority.currentData()})
                if abs(self.reserve.value() - self.services.profile.limits.min_free_gb) > 1e-9:
                    self.services.save_limits(min_free_gb=self.reserve.value())
                self.services.save_tools(self._tool_paths())
                if self.local_copy.isChecked() != self.services.local_copy_enabled():
                    self.services.set_local_copy(self.local_copy.isChecked())
                    QMessageBox.information(self, "App code", "This takes effect the next time the app starts "
                                            + ("(it is copied to this computer first)." if self.local_copy.isChecked()
                                               else "(straight from the app folder)."))
        except (FstkError, ValueError, OSError) as exc:
            QMessageBox.warning(self, "Settings not saved", str(exc))
            return
        self.accept()

    def _offer_reencode(self, ep: str) -> None:
        ask = QMessageBox.question(
            self, "Re-encode this episode?",
            f"{ep} has already been encoded. Make a fresh encode from the lossless master with these settings now?"
            "\n\nOnly encode → remux → QC run again; the earlier files are kept.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if ask == QMessageBox.StandardButton.Yes:
            self.reencode_plan = str(self.services.write_reencode_plan(ep))
