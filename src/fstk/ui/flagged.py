"""The "Flagged frames" tab of the final review: each flagged frame between the frames around it, with the marked spot
enlarged and, once a fix is chosen, how the frame would look with it. Owner's rule (2026-12-28): a person who is asked
to judge a picture sees it, among good ones, without starting anything first.

``Look`` reads the frames from the finished file on a thread of its own; ``Row`` shows pictures side by side;
``Flip`` is the large view in which the arrow keys flip through them.
"""
from __future__ import annotations

import logging
import threading
from collections import OrderedDict
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QKeyEvent, QPainter, QPen
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from fstk.quality import look

LOG = logging.getLogger("fstk.ui.flagged")
FLAG = QColor("#e53935")
FIXED = QColor("#43a047")
KEEP = 40                    # looks kept in memory: seven frames are about 8 MB


class Look(QObject):
    """Reads what a person asks to see, newest wish first. ``ready`` brings (key, answer) back on the window's thread;
    the answer has ``pictures`` {frame: array}, ``fixed`` {frame: array}, ``made``, ``problem`` and ``refused`` (the problem
    stays however often it is tried)."""

    ready = Signal(object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._known: OrderedDict = OrderedDict()
        self._wish: list = []
        self._now: object = None                         # what is being read
        self._go = threading.Condition()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def get(self, key):
        return self._known.get(key)

    def ask(self, key, work, *, soon: bool = True, keep: bool = False) -> None:
        """``work()`` gives the answer. ``soon`` False: only when nothing else is wanted (the next frame in the list).
        ``keep``: later wishes do not take its place (what a person chose is made, also when he goes on to the next frame)."""
        with self._go:
            if self._stop.is_set() or key in self._known or key == self._now:
                return
            self._wish = [w for w in self._wish if w[0] != key and (not soon or not w[2] or w[3])]
            self._wish.insert(0 if soon else len(self._wish), (key, work, soon, keep))
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="look-at-frames", daemon=True)
                self._thread.start()
            self._go.notify()

    @property
    def cancel(self) -> threading.Event:
        return self._stop

    def close(self) -> None:
        with self._go:
            self._stop.set()
            self._go.notify()

    def _run(self) -> None:
        while True:
            with self._go:
                while not self._wish and not self._stop.is_set():
                    self._go.wait()
                if self._stop.is_set():
                    return
                key, work, _soon, _keep = self._wish.pop(0)
                self._now = key
            try:
                answer = work()
            except Exception as exc:                     # shown in the window, never raised in a thread
                LOG.info("not shown: %s: %s", key, exc)
                answer = {"pictures": {}, "fixed": {}, "made": "", "problem": str(exc)}
            if self._stop.is_set():
                return
            with self._go:
                self._now = None
                if not answer.get("problem") or answer.get("refused"):
                    self._known[key] = answer
                    while len(self._known) > KEEP:
                        self._known.popitem(last=False)
            try:
                self.ready.emit(key, answer)
            except RuntimeError:                         # the window has closed
                return


def read(ffmpeg, video: str, first: int, last: int, frames: int, fps: float, fix: dict | None, crop: tuple[int, int],
         have: dict | None = None, cancel=None, made: dict | None = None, dvd=None) -> dict:
    """What ``Look`` runs: the frames around a range, and the range with ``fix``. ``have``: pictures already read. ``made``:
    what ``as_made`` needs, for frames that were made again already."""
    pictures = dict(have or {})
    if not pictures:
        for a, n in look.runs(look.shown(first, last, frames)):
            pictures.update({a + i: img for i, img in enumerate(look.grab(ffmpeg, Path(video), a, n, fps, cancel=cancel))})
    out = {"pictures": pictures, "fixed": {}, "made": "", "problem": ""}
    if made and not have:
        out = as_made(out, made["captured"], made["edges"])
    if fix:
        out["fixed"], out["made"] = {}, ""
        try:
            out["fixed"], out["made"] = look.with_fix(pictures, fix, crop, dvd)
        except Exception as exc:                         # the frames themselves are still worth seeing
            out["problem"], out["refused"] = str(exc), isinstance(exc, look.NotPossible)
    return out


def as_made(answer: dict, captured: dict[int, str], edges: tuple[int, int, int, int]) -> dict:
    """Frames that were made again are in the picture already: they count as the fixed ones, and beside them goes the frame
    as it was captured (``captured``: files of the whole picture; ``edges``: what is cut off left, top, right, bottom)."""
    from PIL import Image

    pictures, fixed = dict(answer["pictures"]), dict(answer["fixed"])
    for n, path in captured.items():
        if n not in pictures:
            continue
        try:
            with Image.open(path) as im:
                old = np.asarray(im.convert("RGB"))
        except OSError:
            continue
        left, top, right, bottom = edges
        old = old[top:old.shape[0] - bottom, left:old.shape[1] - right]
        if old.shape == pictures[n].shape:
            pictures[n], fixed[n] = old, pictures[n]
    return {**answer, "pictures": pictures, "fixed": fixed}


def image(a: np.ndarray) -> QImage:
    a = np.ascontiguousarray(a)
    h, w = a.shape[:2]
    return QImage(a.data, w, h, w * 3, QImage.Format.Format_RGB888).copy()


class Row(QWidget):
    """Pictures side by side, as large as fits, each with a line under it. ``cells``: dicts with ``image``, ``label``,
    ``color`` (a frame around it), ``marks`` (rectangles in the picture's pixels) and ``frame``."""

    clicked = Signal(int)
    boxed = Signal(int, object)  # a box was drawn in this picture: (x, y, w, h) in its pixels

    def __init__(self, height: int, parent=None, *, boxes: bool = False):
        super().__init__(parent)
        self._boxes, self._drag = boxes, None            # (picture, start, end) while a box is drawn
        self._cells: list[dict] = []
        self._aspect, self._text = 1.0, ""
        self._hint = height
        self.setMinimumHeight(height // 2)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def sizeHint(self) -> QSize:
        return QSize(700, self._hint)

    def show_cells(self, cells: list[dict], aspect: float, text: str = "") -> None:
        self._cells, self._aspect, self._text = cells, aspect or 1.0, text
        self.setCursor(Qt.CursorShape.PointingHandCursor if cells else Qt.CursorShape.ArrowCursor)
        self.update()

    def _places(self) -> list[QRectF]:
        n = len(self._cells)
        if not n:
            return []
        line, gap = self.fontMetrics().height() + 6, 6
        room_w, room_h = (self.width() - gap * (n - 1)) / n, self.height() - line
        out = []
        img = self._cells[0]["image"]
        w, h = max(1.0, img.width() * self._aspect), max(1, img.height())
        k = max(0.01, min(room_w / w, room_h / h))
        left = (self.width() - (w * k * n + gap * (n - 1))) / 2
        for i in range(n):
            out.append(QRectF(left + i * (w * k + gap), 0, w * k, h * k))
        return out

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if not self._cells:
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self._text)
            return
        for cell, at in zip(self._cells, self._places(), strict=True):
            img: QImage = cell["image"]
            p.drawImage(at, img)
            sx, sy = at.width() / img.width(), at.height() / img.height()
            for x, y, w, h in cell.get("marks", []):
                p.setPen(QPen(FLAG, 1.5))
                p.drawRect(QRectF(at.x() + x * sx - 4, at.y() + y * sy - 4, w * sx + 8, h * sy + 8).intersected(at))
            if cell.get("color"):
                p.setPen(QPen(cell["color"], 3))
                p.drawRect(at.adjusted(1.5, 1.5, -1.5, -1.5))
            p.setPen(self.palette().windowText().color())
            font = p.font()
            font.setBold(bool(cell.get("color")))
            p.setFont(font)
            p.drawText(QRectF(at.x() - 3, at.bottom() + 2, at.width() + 6, self.fontMetrics().height() + 4),
                       Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                       self.fontMetrics().elidedText(cell["label"], Qt.TextElideMode.ElideRight, int(at.width())))

        if self._drag:
            p.setPen(QPen(FLAG, 1.5, Qt.PenStyle.DashLine))
            p.drawRect(QRectF(*self._drag[1:]).normalized().intersected(self._places()[self._drag[0]]))

    def mousePressEvent(self, event) -> None:
        for i, at in enumerate(self._places()):
            if at.contains(event.position()):
                if self._boxes:
                    self._drag = (i, event.position(), event.position())
                self.clicked.emit(i)
                return

    def mouseMoveEvent(self, event) -> None:
        if self._drag:
            self._drag = (*self._drag[:2], event.position())
            self.update()

    def mouseReleaseEvent(self, _event) -> None:
        if not self._drag:
            return
        (i, a, b), self._drag = self._drag, None
        self.update()
        places = self._places()
        if i >= len(places):
            return
        at, img = places[i], self._cells[i]["image"]
        box = QRectF(a, b).normalized().intersected(at)
        kx, ky = img.width() / at.width(), img.height() / at.height()
        x, y, w, h = ((box.x() - at.x()) * kx, (box.y() - at.y()) * ky, box.width() * kx, box.height() * ky)
        if w >= 3 and h >= 2:                            # less is a click
            self.boxed.emit(i, (int(x), int(y), max(1, round(w)), max(1, round(h))))


class Flip(QDialog):
    """One picture at a time, large. The arrow keys flip through them in place, which shows a bad frame at once. Any frame can
    be mended here in every way there is, flagged or not (owner, 2026-12-30: "ALL frames should be editable"), and the frames
    go on in both directions. ``chosen``: the way chosen for a frame, or "". ``about``: what there is to say about a frame.
    ``spot``: the marked part of a frame, in the picture's pixels, or None. ``no_dvd``: why the DVD cannot be used, or ""."""

    decide = Signal(int, str)    # a button was pressed for this frame: "interpolate", "dvd", "before" or "after"
    boxed = Signal(int, object)  # a box was drawn on this frame
    pick = Signal(int)           # the DVD's frame is to be picked by eye
    more = Signal(int)           # this frame is wanted and not among the pictures yet

    def __init__(self, cells: list[dict], at: int, aspect: float, parent=None, *, frames: int = 0, chosen=lambda _n: "",
                 about=lambda _n: "", spot=lambda _n: None, no_dvd: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Flip through the frames")
        self.cells, self.at, self.frames, self._chosen, self._about = cells, at, frames, chosen, about
        self._no_dvd, self._spot = no_dvd, spot
        self._wanted: int | None = None
        self._wanted_fixed = False
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.picture = Row(560, boxes=frames > 0)
        self.picture.setToolTip("The frame at the largest size that fits. Use the arrow keys to flip through the frames." + (
            " Drag a box around damage to copy just that spot from the frame before or after." if frames > 0 else ""))
        self.picture.boxed.connect(lambda _i, box: self.boxed.emit(self.frame, box))
        self._aspect = aspect
        self.back, self.forward = QPushButton("◀  Frame before"), QPushButton("Frame after  ▶")
        self.back.setToolTip("Show the frame before this one (left arrow key).")
        self.forward.setToolTip("Show the frame after this one (right arrow key).")
        self.back.clicked.connect(lambda: self.step(-1))
        self.forward.clicked.connect(lambda: self.step(1))
        self.redraw_button = QPushButton("Redraw this frame")
        self.redraw_button.setToolTip("Draw this whole frame anew from the good frames on either side (RIFE), whether it was flagged "
                                      "or not. Up to three frames in a row. The result appears here after the frame.")
        self.dvd_button = QPushButton("Use the DVD frame")
        self.dvd_button.setToolTip(no_dvd or "Take this whole frame from the DVD, laid on the LaserDisc's picture and matched in color. "
                                   "The way for a frame at a cut, which cannot be redrawn. The result appears here after the frame.")
        self.before_button, self.after_button = QPushButton("Copy the spot from the frame before"), QPushButton("Copy it from the frame after")
        for b, side in ((self.before_button, "before"), (self.after_button, "after")):
            b.setToolTip(f"Copy only the marked spot from the frame {side} this one. Drag a box around the damage with the mouse to "
                         "mark another spot. Good for still pictures; a spot that moves is better redrawn.")
        self.ways = ((self.redraw_button, "interpolate", "Redraw this frame", "Do not redraw it"),
                     (self.dvd_button, "dvd", "Use the DVD frame", "Do not use the DVD frame"),
                     (self.before_button, "before", "Copy the spot from the frame before", "Do not copy from the frame before"),
                     (self.after_button, "after", "Copy it from the frame after", "Do not copy from the frame after"))
        for b, way, _text, _undo in self.ways:
            b.clicked.connect(lambda _c=False, way=way: self.cells and self.decide.emit(self.frame, way))
            b.setVisible(frames > 0)
        self.pick_button = QPushButton("Pick on the DVD…")
        self.pick_button.setToolTip(no_dvd or "Go through the DVD's pictures around this moment and pick the right one yourself: when it is "
                                    "not found, or the wrong one was.")
        self.pick_button.clicked.connect(lambda: self.cells and self.pick.emit(self.frame))
        self.note = QLabel("")
        self.note.setWordWrap(True)
        close = QPushButton("Close")
        close.setToolTip("Close this view.")
        close.clicked.connect(self.accept)
        for b in (self.back, self.forward, self.pick_button, *(w[0] for w in self.ways), close):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)          # the arrow keys belong to the pictures
        bar = QHBoxLayout()
        bar.addWidget(self.back)
        bar.addWidget(self.forward)
        bar.addWidget(QLabel("Arrow keys: flip through the frames" + (" · Drag a box around damage to copy a spot" if frames > 0 else "")))
        bar.addStretch(1)
        bar.addWidget(close)
        lay = QVBoxLayout(self)
        lay.addWidget(self.picture, 1)
        lay.addWidget(self.note)
        if frames > 0:
            choices = QHBoxLayout()
            for b, way, *_rest in self.ways:
                choices.addWidget(b)
                if way == "dvd":
                    choices.addWidget(self.pick_button)
            choices.addStretch(1)
            lay.addLayout(choices)
        lay.addLayout(bar)
        self.resize(900, 750)
        self.step(0)

    @property
    def frame(self) -> int:
        return self.cells[self.at]["frame"]

    def show_cells(self, cells: list[dict], frame: int | None = None, *, fixed: bool = False) -> None:
        """Other pictures (more frames, or a fix that was made): stays at the frame shown, or goes to ``frame``."""
        if self._wanted is not None and any(c["frame"] == self._wanted for c in cells):
            frame, fixed, self._wanted, self._wanted_fixed = self._wanted, self._wanted_fixed, None, False
        elif frame is None and self.cells:
            frame, fixed = self.frame, self.cells[self.at].get("fixed", False)
        self.cells = cells
        here = [i for i, c in enumerate(cells) if c["frame"] == frame]
        self.at = next((i for i in here if cells[i].get("fixed", False) == fixed), here[0] if here else 0)
        self.step(0)

    def step(self, by: int) -> None:
        if not self.cells:
            self.picture.show_cells([], self._aspect, "Reading the frames…")
            for b in (self.back, self.forward, self.pick_button, *(w[0] for w in self.ways)):
                b.setEnabled(False)
            return
        to = self.at + by
        if self.frames and not 0 <= to < len(self.cells):
            beyond = self.cells[0]["frame"] - 1 if to < 0 else self.cells[-1]["frame"] + 1
            if 0 <= beyond < self.frames:
                self._wanted, self._wanted_fixed = beyond, False
                self.more.emit(beyond)
                return
        self.at = min(max(to, 0), len(self.cells) - 1)
        spot = None if self.cells[self.at].get("fixed") else self._spot(self.frame)
        self.picture.show_cells([{**self.cells[self.at], "marks": [spot] if spot else []}], self._aspect)
        self.back.setEnabled(self.at > 0 or (self.frames > 0 and self.cells[0]["frame"] > 0))
        self.forward.setEnabled(self.at < len(self.cells) - 1 or self.cells[-1]["frame"] < self.frames - 1)
        way = self._chosen(self.frame)
        for b, key, text, undo in self.ways:
            b.setEnabled(key != "dvd" or not self._no_dvd)
            b.setText(undo if way == key else text)
        self.pick_button.setEnabled(not self._no_dvd)
        if by:
            self.note.setText(self._about(self.frame))   # what was said about another frame would be read as being about this one

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            self.step(-1 if event.key() == Qt.Key.Key_Left else 1)
        else:
            super().keyPressEvent(event)


class PickDvd(QDialog):
    """A person picks the DVD's frame himself: the frame to replace on the left, the DVD's pictures on the right, one after
    the other from the same moment on (owner, 2026-12-30: "The user should be able to pick a DVD frame manually if one can't
    automatically be found")."""

    picked = Signal(int)         # the DVD's grid frame
    more = Signal(int)           # pictures around this grid frame are wanted

    AROUND = 3                   # small pictures on either side of the one shown

    def __init__(self, frame: int, picture: QImage, aspect: float, fps: float, why: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Pick the DVD frame for frame {frame}")
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.frame, self._picture, self._aspect, self._fps = frame, picture, aspect, fps
        self.pictures: dict[int, QImage] = {}
        self.place = self.at = -1                        # the DVD's frame at the same moment, and the one shown
        self._wanted: int | None = None
        intro = QLabel((f"{why} " if why else "") + "Go through the DVD's pictures until the right one shows the same moment as the "
                       "left one, then press “Use this DVD frame”. It is laid on the LaserDisc's picture and matched in color.")
        intro.setWordWrap(True)
        self.pair, self.strip = Row(420), Row(90)
        self.pair.setToolTip("Left: the frame to replace. Right: the DVD's picture. The arrow keys go through the DVD.")
        self.strip.setToolTip("The DVD's pictures before and after the one shown. Click one to go to it.")
        self.strip.clicked.connect(self._strip_clicked)
        self.said = QLabel("Looking up the same moment on the DVD… The first time takes longer, up to a minute.")
        self.said.setWordWrap(True)
        steps = (("◀◀  1 second", -30, "One second back on the DVD (Page Up)."), ("◀  Picture before", -1, "The DVD's picture before (left arrow key)."),
                 ("Picture after  ▶", 1, "The DVD's picture after (right arrow key)."), ("1 second  ▶▶", 30, "One second on, on the DVD (Page Down)."))
        bar = QHBoxLayout()
        self.moves: list[QPushButton] = []
        for text, by, tip in steps:
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(lambda _c=False, by=by: self.move_by(by))
            bar.addWidget(b)
            self.moves.append(b)
        self.home = QPushButton("Same moment")
        self.home.setToolTip("Back to the DVD's picture at the same moment as the frame.")
        self.home.clicked.connect(lambda: self.go(self.place))
        self.use = QPushButton("Use this DVD frame")
        self.use.setStyleSheet("font-weight: 600;")
        self.use.setToolTip("Replace the frame by the DVD's picture shown on the right.")
        self.use.clicked.connect(self._use)
        close = QPushButton("Cancel")
        close.setToolTip("Close without picking one. The frame stays as it is.")
        close.clicked.connect(self.reject)
        for b in (*self.moves, self.home, self.use, close):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)          # the arrow keys belong to the pictures
        bar.addWidget(self.home)
        bar.addStretch(1)
        bar.addWidget(self.use)
        bar.addWidget(close)
        lay = QVBoxLayout(self)
        lay.addWidget(intro)
        lay.addWidget(self.pair, 5)
        lay.addWidget(self.strip, 1)
        lay.addWidget(self.said)
        lay.addLayout(bar)
        self.resize(1200, 760)
        self._draw()

    def add(self, pictures: dict[int, QImage], place: int, start: int | None = None) -> None:
        """More of the DVD's pictures. The first ones open at ``start`` (the likeliest), else at the same moment."""
        first = not self.pictures
        self.pictures |= pictures
        self.place = place
        if first:
            self.go(place if start is None else start)
        elif self._wanted is not None:
            wanted, self._wanted = self._wanted, None
            self.go(wanted)
        else:
            self._draw()

    def failed(self, why: str) -> None:
        self._wanted = None
        self.said.setText(f"The DVD's pictures cannot be shown: {why}.")

    def go(self, to: int) -> None:
        """To the DVD's picture nearest to this grid frame; asks for more when it is not among them yet."""
        if not self.pictures:
            return
        to = max(0, to)
        if not min(self.pictures) <= to <= max(self.pictures) and self._wanted is None:
            self._wanted = to
            self.said.setText("Reading more of the DVD…")
            self.more.emit(to)
            return
        self.at = min(self.pictures, key=lambda k: (abs(k - to), k))
        self._draw()

    def move_by(self, by: int) -> None:
        """One picture on (repeated ones are left out), or a second."""
        if not self.pictures or self._wanted is not None:
            return
        if abs(by) > 1:
            self.go(self.at + by)
            return
        side = [k for k in self.pictures if (k > self.at if by > 0 else k < self.at)]
        self.go((min(side) if by > 0 else max(side)) if side else self.at + by)

    def _around(self) -> list[int]:
        known = sorted(self.pictures)
        i = known.index(self.at)
        return known[max(0, i - self.AROUND):i + self.AROUND + 1]

    def _draw(self) -> None:
        left = {"image": self._picture, "frame": self.frame, "color": FLAG, "label": f"LaserDisc, frame {self.frame}"}
        ready = self.at in self.pictures
        for b in (*self.moves, self.home, self.use):
            b.setEnabled(ready)
        if not ready:
            self.pair.show_cells([left], self._aspect)
            return
        self.pair.show_cells([left, {"image": self.pictures[self.at], "frame": self.at, "color": FIXED, "label": "DVD"}], self._aspect)
        self.strip.show_cells([{"image": self.pictures[k], "frame": k, "color": FIXED if k == self.at else None,
                                "label": self._from_place(k)} for k in self._around()],
                              self._aspect * self._picture.width() / self.pictures[self.at].width() * self.pictures[self.at].height() / self._picture.height())
        s = self.at * 1001 / 30000
        self.said.setText(f"DVD at {int(s // 3600)}:{int(s // 60) % 60:02d}:{s % 60:05.2f}: {self._from_place(self.at)}.")

    def _from_place(self, k: int) -> str:
        n = k - self.place
        return "same moment" if not n else f"{abs(n) * 1001 / 30000:.2f} s {'later' if n > 0 else 'earlier'}"

    def _strip_clicked(self, i: int) -> None:
        self.go(self._around()[i])

    def _use(self) -> None:
        self.picked.emit(self.at)
        self.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        by = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1, Qt.Key.Key_PageUp: -30, Qt.Key.Key_PageDown: 30}.get(event.key())
        if by is not None:
            self.move_by(by)
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.use.isEnabled():
            self._use()
        else:
            super().keyPressEvent(event)


def close_up(rects: list[tuple[int, int, int, int]], width: int, height: int) -> tuple[int, int, int, int]:
    """The part of the picture to enlarge: the marked spots with room around them, in the picture's own shape; all of it
    when nothing is marked."""
    if not rects:
        return 0, 0, width, height
    x0, y0 = min(r[0] for r in rects), min(r[1] for r in rects)
    x1, y1 = max(r[0] + r[2] for r in rects), max(r[1] + r[3] for r in rects)
    k = min(1.0, max((x1 - x0 + 40) / width, (y1 - y0 + 40) / height, 0.2))
    w, h = round(width * k), round(height * k)
    x = min(max(0, (x0 + x1 - w) // 2), width - w)
    y = min(max(0, (y0 + y1 - h) // 2), height - h)
    return x, y, w, h


def cells_for(answer: dict, first: int, last: int, rects: list[tuple[int, int, int, int]], *, again: bool = False
              ) -> tuple[list[dict], list[dict]]:
    """The two rows for one range: the frames around it, and the marked spot enlarged (before, flagged, after, fixed).
    ``again``: the frames were made again already; the first row then has them as they are in the episode now."""
    pics, fixed = answer["pictures"], answer["fixed"]
    top = []
    if again and fixed:
        for n in sorted(pics):
            new = n in fixed
            top.append({"image": image(fixed.get(n, pics[n])), "frame": n, "color": FIXED if new else None, "marks": [],
                        "label": f"{n}  new" if new else str(n)})
        old_new = [(n, a, word, color) for n in sorted(fixed)[:2]
                   for a, word, color in ((pics[n], "as captured", FLAG), (fixed[n], "new", FIXED))]
        below = []
        for n, a, word, color in old_new:
            x, y, w, h = close_up(rects, a.shape[1], a.shape[0])
            below.append({"image": image(a[y:y + h, x:x + w]), "frame": n, "color": color, "label": f"{n}  {word}",
                          "fixed": word == "new"})
        return top, below
    for n in sorted(pics):
        bad = first <= n <= last
        top.append({"image": image(pics[n]), "frame": n, "color": FLAG if bad else None, "marks": rects if bad else [],
                    "label": f"{n}  flagged" if bad else str(n)})
    near = [(n, pics[n], label, None) for n, label in ((first - 1, "before"), (first, "flagged"), (last + 1, "after"))
            if n in pics]
    if first in fixed:
        near.append((first, fixed[first], "with the fix", FIXED))
    below = []
    for n, a, label, color in near:
        x, y, w, h = close_up(rects, a.shape[1], a.shape[0])
        below.append({"image": image(a[y:y + h, x:x + w]), "frame": n, "color": FLAG if label == "flagged" else color,
                      "label": f"{n}  {label}"})
    return top, below


def flip_cells(answer: dict, first: int, last: int) -> list[dict]:
    """Whole frames for the large view, in order; a fixed frame follows the frame it replaces."""
    out = []
    for n in sorted(answer["pictures"]):
        bad = first <= n <= last
        out.append({"image": image(answer["pictures"][n]), "frame": n, "color": FLAG if bad else None,
                    "label": f"Frame {n}, flagged" if bad else f"Frame {n}"})
        if n in answer["fixed"]:
            out.append({"image": image(answer["fixed"][n]), "frame": n, "color": FIXED, "fixed": True,
                        "label": f"Frame {n}, with the fix"})
    return out
