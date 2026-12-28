"""The About window: the build, then the projects FromStunToKill is built on (owner 2026-12-16: "add an
'Acknowledgements' section to the About window ... cite the individual projects we've leveraged ... and link their
respective GitHub or corresponding sites").

The list is plain data (``ACKNOWLEDGEMENTS``) so a test can check every entry has a name, a link and a reason, and so
adding a dependency means adding one line here. Keep it to what the app runs, installs or reads; build and test
tools are not listed.
"""
from __future__ import annotations

from html import escape

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser, QVBoxLayout, QWidget

#: (group, [(name, link, what it does here)])
ACKNOWLEDGEMENTS: list[tuple[str, list[tuple[str, str, str]]]] = [
    ("LaserDisc decoding", [
        ("Decode-Orc", "https://github.com/decode-orc/decode-orc",
         "stacks the captures, decodes the picture, the EFM digital audio and the VBI"),
        ("ld-decode", "https://github.com/happycube/ld-decode",
         "the LaserDisc RF decoder and its tools, for discs captured as raw RF"),
        ("vhs-decode", "https://github.com/oyvindln/vhs-decode",
         "the packaged ld-decode tools (Windows bundle, Linux AppImage)"),
    ]),
    ("Captures and reference", [
        ("Internet Archive: Section 31", "https://archive.org/details/@section_31",
         "the LaserDisc captures the episodes are made from"),
        ("DS9: Redefined", "https://github.com/ds9redefined/ds9redefined",
         "the restoration project whose methods this app was compared against"),
    ]),
    ("Video processing", [
        ("VapourSynth", "https://github.com/vapoursynth/vapoursynth", "the frame-processing engine"),
        ("BestSource", "https://github.com/vapoursynth/bestsource", "frame-exact reading of the masters"),
        ("TIVTC for VapourSynth", "https://github.com/dubhatervapoursynth/vapoursynth-tivtc",
         "field matching and decimation (TFM, TDecimate)"),
        ("MVTools for VapourSynth", "https://github.com/dubhatervapoursynth/vapoursynth-mvtools",
         "motion compensation: the chroma cleanup and QTGMC's repairs"),
        ("mvutensils", "https://github.com/myrsloik/mvutensils", "motion search for QTGMC"),
        ("vs-jetpack", "https://github.com/Jaded-Encoding-Thaumaturgy/vs-jetpack",
         "QTempGaussMC (QTGMC), used to repair combed frames"),
        ("RIFE (Practical-RIFE)", "https://github.com/hzwer/Practical-RIFE",
         "the trained model that redraws missing or damaged frames"),
        ("ncnn", "https://github.com/Tencent/ncnn", "runs RIFE's model"),
        ("rife-ncnn-vulkan", "https://github.com/TNTwise/rife-ncnn-vulkan", "RIFE's model in ncnn's format"),
        ("znedi3", "https://github.com/sekrit-twc/znedi3", "NNEDI3 interpolation for QTGMC"),
        ("VapourSynth-EEDI3", "https://github.com/HomeOfVapourSynthEvolution/VapourSynth-EEDI3",
         "EEDI3 interpolation for QTGMC"),
        ("zsmooth", "https://github.com/adworacz/zsmooth", "median and repair filters inside QTGMC"),
        ("vapoursynth-resize2", "https://github.com/Jaded-Encoding-Thaumaturgy/vapoursynth-resize2", "resizing"),
        ("akarin", "https://github.com/Jaded-Encoding-Thaumaturgy/akarin-vapoursynth-plugin", "pixel expressions"),
        ("vszip", "https://github.com/dnjulek/vapoursynth-zip", "plane statistics and helper filters"),
    ]),
    ("Encoding, audio and files", [
        ("FFmpeg", "https://ffmpeg.org", "decoding, encoding, muxing and checks"),
        ("x265", "https://www.videolan.org/developers/x265.html", "the HEVC encoder"),
        ("SoX Resampler (libsoxr)", "https://sourceforge.net/projects/soxr/",
         "exact-ratio correction of the LaserDisc audio clock"),
        ("python-soxr", "https://github.com/dofuuz/python-soxr", "libsoxr for Python"),
        ("SoX", "https://sourceforge.net/projects/sox/", "Dolby Digital RF decoding"),
        ("7-Zip", "https://www.7-zip.org", "unpacks the .7z EFM archives"),
        ("curl", "https://curl.se", "downloads"),
    ]),
    ("Application", [
        ("Python", "https://www.python.org", "the language the app is written in"),
        ("python-build-standalone", "https://github.com/astral-sh/python-build-standalone",
         "the private Python the launchers can install"),
        ("Qt for Python (PySide6)", "https://doc.qt.io/qtforpython/", "the windows"),
        ("NumPy", "https://github.com/numpy/numpy", "the measurements"),
        ("OpenCV", "https://github.com/opencv/opencv-python", "image registration and analysis"),
        ("Pillow", "https://github.com/python-pillow/Pillow", "contact sheets and stills"),
        ("psutil", "https://github.com/giampaolo/psutil", "pausing and measuring the tools"),
        ("certifi", "https://github.com/certifi/python-certifi", "trusted certificates for downloads"),
    ]),
]


LICENSE_HTML = (
    '<p>FromStunToKill is free software under the <a href="https://www.gnu.org/licenses/old-licenses/gpl-2.0.html">GNU '
    "General Public License</a>, version 2 or any later version. It comes with no warranty. You may share and change it "
    'under those terms; the source code is on <a href="https://github.com/ajfink/FromStunToKill">GitHub</a>.</p>')


def acknowledgements_html() -> str:
    """The Acknowledgements section: one list per group, each name linked to its project."""
    out = ["<h3>Acknowledgements</h3>",
           ("<p>FromStunToKill is built on the hard work of these projects and the people behind them. A special "
            "shoutout to the DS9 Redefined, Domesday project, and Decode-Orc teams. Thank you all.</p>")]
    for group, entries in ACKNOWLEDGEMENTS:
        out.append(f"<p><b>{escape(group)}</b></p><ul>")
        out += [f'<li><a href="{escape(url, quote=True)}">{escape(name)}</a>: {escape(what)}</li>'
                for name, url, what in entries]
        out.append("</ul>")
    return "".join(out)


class AboutDialog(QDialog):
    """The build information (as before), then the Acknowledgements; links open in the browser."""

    def __init__(self, info_html: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("About FromStunToKill")
        self.resize(620, 560)
        layout = QVBoxLayout(self)
        self.text = QTextBrowser(self)
        self.text.setOpenExternalLinks(True)
        self.text.setHtml(f"<p>{info_html}</p>{LICENSE_HTML}<hr>{acknowledgements_html()}")
        layout.addWidget(self.text)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok, self)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)
