"""What a first-time user needs to find their way (UI plan batch C, walkthrough 2026-12-17).

The welcome panel shown while the episode list is empty, and the Help menu's How it works, Glossary and Keyboard
shortcuts. The texts live here, in one place, so the window, the tooltips and the docs say the same thing.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from fstk.ui.colours import quiet_css
from fstk.ui.step_help import STAGES

#: one line per stage: what happens there, and whether it can stop for you
STAGE_LINES: dict[str, str] = {
    "Download": "The captures come from the Internet Archive, or from your own folder.",
    "Combine": "The captures are lined up and combined, picture by picture, into one cleaner picture.",
    "Line up": "The original film frames are found and the LaserDisc is matched to the DVD, if you have one. "
               "Can stop for you when a check is unsure.",
    "Sound": "The disc's digital sound is decoded and synced; the DVD 5.1 and subtitles are moved to the "
             "LaserDisc timing. Can stop for you when the 5.1 does not match well enough.",
    "Picture": "Video-shot scenes are handled, your frame fixes applied and the picture finished.",
    "Encode": "The picture is encoded once, at the quality you set.",
    "Check": "The file is built and checked from end to end. Always stops for your sync check: you watch short "
             "chunks and say whether sound and picture match.",
    "Done": "The finished file and an episode report, in your output folder.",
}

#: (term as the app used to say it, the plain word now used, what it means)
GLOSSARY: list[tuple[str, str, str]] = [
    ("Intake", "Download and prepare", "Downloads the captures, lines them up, decodes their digital sound and "
                                       "combines them. After that the captures are not needed any more."),
    ("Delivery", "Make the finished file", "Everything from the combined picture to the checked file."),
    ("Workspace", "Your list", "The app's records for one episode; adding an episode creates them."),
    ("Capture", "Capture", "One recording of the disc, played on one player. Several captures of the same disc "
                           "are combined."),
    ("Stack, stack master", "Combined picture", "The captures combined picture by picture into one cleaner master "
                                                "file."),
    ("EFM", "Digital sound", "The LaserDisc's digital stereo track, decoded from each capture."),
    ("TBC", "Capture picture file", "A capture's picture data (.tbc), with its metadata (.tbc.json)."),
    ("Sidecar", "Capture summary", "A small file per capture with its quality figures, used to pick the best ones."),
    ("Cadence, IVTC", "Film frames", "How the 24 film frames a second were spread over 60 video fields; the app "
                                     "recovers the originals."),
    ("Video-origin stretch", "Video-shot scene", "Effects and titles finished on video, with no film frames to "
                                                 "recover."),
    ("Probe", "Check", "Reads the DVD file's streams and length before it is used."),
    ("Alignment", "Match to DVD", "Which DVD frame shows the same picture as each LaserDisc frame."),
    ("Retime", "Move to the LaserDisc timing", "The DVD 5.1 and subtitles shifted to match the LaserDisc picture."),
    ("Remux", "Build the file", "Puts picture, sound and subtitles into one MKV without encoding again."),
    ("QC", "Check the file", "Decodes the whole file and checks frames, streams, black frames and sync."),
    ("A/V check", "Sync check", "You watch short chunks and say whether sound and picture match."),
    ("Chroma, 4:2:2", "Color detail", "How much color resolution the file keeps."),
    ("Dropout", "Dropout", "A spot where the disc's signal dropped out (white specks or streaks); other captures "
                           "fill it."),
    ("Opening pack", "DVD opening", "A saved copy of the DVD's first seconds, so episodes without the DVD can find "
                                    "their start."),
    ("Hand off, adopt", "Send to / take over from another computer", "Moves an episode's work between your "
                                                                     "computers."),
    ("Linked pair", "Two-part episode", "Two episodes (Parts I and II) delivered as one file."),
    ("Side", "Disc side", "One side of the disc; a film on several sides is joined into one file."),
    ("Operator", "You", "The name recorded with your review decisions."),
    ("Program start", "Program start", "Where the episode itself begins, after warnings and logos."),
]


def _esc(s: str) -> str:
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def stages_html() -> str:
    rows = "".join(f"<tr><td style='padding:2px 12px 2px 0'><b>{i}. {_esc(name)}</b></td>"
                   f"<td style='padding:2px 0'>{_esc(STAGE_LINES[name])}</td></tr>"
                   for i, (name, _group) in enumerate(STAGES, start=1))
    return f"<table>{rows}</table>"


def how_it_works_html() -> str:
    return ("<qt><h3>How it works</h3>"
            "<p>Each episode goes through eight stages, from the captures to one finished video file. The app runs "
            "them by itself and stops only when it needs you.</p>"
            + stages_html() +
            "<p><b>Two parts.</b> <i>Download and prepare</i> does the first part (download, list and line up the "
            "captures, decode the digital sound, combine the captures). <i>Make the finished file</i> does the rest. The Run button "
            "always offers the next one.</p>"
            "<p><b>When it needs you.</b> The episode list shows <i>needs you</i>, the banner says what to do, and "
            "the Reviews tab has the pictures or sound to judge, with a short list of what to look for.</p>"
            "<p><b>Several episodes.</b> Episodes run one heavy step at a time, in the order of the Queue tab. New "
            "captures are lined up and their sound decoded beside it, and "
            "downloads run beside them, one episode at a time on each hard disk, and side by side on an SSD. Pause holds only the episode shown.</p></qt>")


def glossary_html() -> str:
    rows = "".join(f"<tr><td style='padding:3px 10px 3px 0'><b>{_esc(plain)}</b></td>"
                   f"<td style='padding:3px 10px 3px 0;color:{quiet_css()}'>{_esc(term)}</td>"
                   f"<td style='padding:3px 0'>{_esc(text)}</td></tr>"
                   for term, plain, text in GLOSSARY)
    return ("<qt><h3>Glossary</h3><p>The words the app uses, the technical word you may meet in logs and reports, "
            "and what they mean.</p><table><tr><th align='left'>Word</th><th align='left'>Also called</th>"
            f"<th align='left'>Meaning</th></tr>{rows}</table></qt>")


def shortcuts_html(actions) -> str:
    """The keyboard shortcuts of the given QActions, as a table."""
    rows = [(a.shortcut().toString(), a.text().replace("&", "")) for a in actions
            if a is not None and not a.shortcut().isEmpty()]
    body = "".join(f"<tr><td style='padding:2px 16px 2px 0'><b>{_esc(k)}</b></td><td>{_esc(t)}</td></tr>"
                   for k, t in sorted(rows))
    return f"<qt><h3>Keyboard shortcuts</h3><table>{body}</table></qt>"


class GuideDialog(QDialog):
    """A page of help text (How it works, Glossary, Keyboard shortcuts)."""

    def __init__(self, title: str, html: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(720, 560)
        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(True)
        self.browser.setHtml(html)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(self.browser, 1)
        lay.addWidget(buttons)


class WelcomePanel(QWidget):
    """Shown instead of the episode tabs while the list is empty (a first start): three ways to begin, and the
    stages an episode goes through."""

    find_episode = Signal()
    add_folder = Signal()
    check_setup = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("welcome")
        head = QLabel("<h2>Turn LaserDisc captures into one finished video file</h2>")
        intro = QLabel("Start with an episode: download its captures from the Internet Archive, or use captures you "
                       "already have. The app does the rest and asks you when it needs a decision.")
        intro.setWordWrap(True)
        self.find_btn = QPushButton("Find an episode in the Archive…")
        self.find_btn.setToolTip("Browse the Internet Archive's LaserDisc captures and add an episode.")
        self.folder_btn = QPushButton("Add my own captures…")
        self.folder_btn.setToolTip("Use captures you already have in a folder or on a network share.")
        self.setup_btn = QPushButton("Check setup")
        self.setup_btn.setToolTip("Settings › Tools: which tools the app found, and their versions.")
        self.find_btn.clicked.connect(self.find_episode)
        self.folder_btn.clicked.connect(self.add_folder)
        self.setup_btn.clicked.connect(self.check_setup)
        row = QHBoxLayout()
        for b in (self.find_btn, self.folder_btn, self.setup_btn):
            row.addWidget(b)
        row.addStretch(1)
        stages_head = QLabel("<b>What happens to an episode</b>")
        self.stages = QLabel(stages_html())
        self.stages.setWordWrap(True)
        self.stages.setTextFormat(Qt.TextFormat.RichText)
        more = QLabel("Help › How it works says more; Help › Glossary explains the words.")
        more.setStyleSheet(f"color: {quiet_css()};")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 16, 24, 16)
        lay.addWidget(head)
        lay.addWidget(intro)
        lay.addSpacing(8)
        lay.addLayout(row)
        lay.addSpacing(16)
        lay.addWidget(stages_head)
        lay.addWidget(self.stages)
        lay.addWidget(more)
        lay.addStretch(1)


#: the tools a run cannot do without (profile.KNOWN_TOOLS marks them required)
REQUIRED_TOOLS = ("ffmpeg", "ffprobe", "orc", "vspipe")
TOOL_NAMES = {"ffmpeg": "FFmpeg", "ffprobe": "FFprobe", "orc": "Decode-Orc", "vspipe": "VapourSynth (vspipe)"}


def missing_tools(profile) -> list[str]:
    """Names of the required tools this profile cannot find (cheap: no tool is started)."""
    out = []
    for name in REQUIRED_TOOLS:
        try:
            path = profile.tool(name)
            if not path:
                out.append(TOOL_NAMES[name])
        except Exception:                      # ConfigError or a missing PATH entry: either way, not usable
            out.append(TOOL_NAMES[name])
    return out
