"""The "Redrawn frames" tab of the final review: every frame a fix replaced, as captured beside as redrawn.

Shows only. Choosing a fix, and undoing one, stays in the Flagged frames tab.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

LEAD_S = 2.0                 # playing a moment starts this long before it
HOW = {"interpolate": "Redrawn from the frames on either side", "ld-patch": "Region copied from the frame next to it",
       "dvd": "Taken from the DVD"}


def clock(seconds: float) -> str:
    seconds = max(0.0, seconds)
    return f"{int(seconds // 3600)}:{int(seconds // 60 % 60):02d}:{seconds % 60:04.1f}"


def how(row: dict) -> str:
    text = HOW.get(row["action"], row["action"])
    method = str(row.get("method") or "").split(",")[0]
    return f"{text} ({method})" if method else text


class Picture(QLabel):
    """One frame, scaled to the room there is, in the shape it is shown in. A click asks to see it large."""

    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.setMinimumSize(200, 150)
        self._pix, self._aspect = QPixmap(), 1.0

    def show_file(self, path: str | None, aspect: float, instead: str) -> None:
        self._pix, self._aspect = QPixmap(path) if path else QPixmap(), aspect
        if self._pix.isNull():
            self.setPixmap(QPixmap())
            self.setText(instead)
        else:
            self._fit()

    def _fit(self) -> None:
        w, h = max(1.0, self._pix.width() * self._aspect), max(1, self._pix.height())
        k = min(self.width() / w, self.height() / h)
        self.setPixmap(self._pix.scaled(max(1, round(w * k)), max(1, round(h * k)),
                                        Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and not self._pix.isNull():
            self.clicked.emit()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if not self._pix.isNull():
            self._fit()


class RedrawnFrames(QWidget):
    """The list, the two pictures of the chosen frame, and a button that plays the moment in the finished file."""

    play = Signal(float)
    large = Signal(int, bool)            # (frame, the new one rather than the captured one)

    def __init__(self, data: dict, parent=None):
        super().__init__(parent)
        self.rows: list[dict] = []
        self.aspect, self.at = 1.0, 0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.intro = QLabel("")
        self.intro.setWordWrap(True)
        lay.addWidget(self.intro)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Time", "Frames", "Chosen by", "How", "What was wrong"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.setToolTip("The replaced frames, in the order they appear. Select a row to see its pictures; double-click "
                              "to play that moment.")
        self.table.itemSelectionChanged.connect(self._row_changed)
        self.table.itemDoubleClicked.connect(lambda _i: self._play())
        lay.addWidget(self.table, 2)
        pair = QHBoxLayout()
        self.captured, self.redrawn = Picture(), Picture()
        self.captured.setToolTip("The frame as it was captured, before the fix. Click it to see it large.")
        self.redrawn.setToolTip("The frame that is in the finished episode. Click it to see it large.")
        self.captured.clicked.connect(lambda: self._large(False))
        self.redrawn.clicked.connect(lambda: self._large(True))
        for pic in (self.captured, self.redrawn):
            pic.setCursor(Qt.CursorShape.PointingHandCursor)
        self.captured_title, self.redrawn_title = QLabel("<b>As captured</b>"), QLabel("<b>Redrawn</b>")
        for title, pic in ((self.captured_title, self.captured), (self.redrawn_title, self.redrawn)):
            col = QVBoxLayout()
            title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            col.addWidget(title)
            col.addWidget(pic, 1)
            pair.addLayout(col, 1)
        lay.addLayout(pair, 4)
        bar = QHBoxLayout()
        self.back, self.forward = QPushButton("◀  Frame before"), QPushButton("Frame after  ▶")
        self.back.setToolTip("Show the frame before this one.")
        self.forward.setToolTip("Show the frame after this one.")
        self.where = QLabel("")
        self.large_button = QPushButton("See it large")
        self.large_button.setToolTip("The frame as large as the screen allows. The arrow keys flip between captured and new, and go on "
                                     "to the frames around it.")
        self.large_button.clicked.connect(lambda: self._large(True))
        self.play_button = QPushButton("▶  Play this moment")
        self.play_button.setToolTip("Play the finished episode from two seconds before this place.")
        self.back.clicked.connect(lambda: self.step(-1))
        self.forward.clicked.connect(lambda: self.step(1))
        self.play_button.clicked.connect(self._play)
        for w in (self.back, self.forward, self.where):
            bar.addWidget(w)
        bar.addStretch(1)
        bar.addWidget(self.large_button)
        bar.addWidget(self.play_button)
        lay.addLayout(bar)
        self._shown = (self.table, self.captured, self.redrawn, self.captured_title, self.redrawn_title, self.back,
                       self.forward, self.where, self.large_button, self.play_button)
        self._rest = QWidget()                           # takes the room when there is nothing to show
        lay.addWidget(self._rest, 1)
        self.fill(data)

    def fill(self, data: dict) -> None:
        """Another list: the frames that were replaced in the file that is shown now."""
        self.rows, self.aspect, self.at = data.get("rows", []), float(data.get("aspect") or 1.0), 0
        text = ("Every frame that was replaced in this episode, by you or by the app. The pictures are from before the picture is "
                "finished (crop, color, cleanup). To change one, add its frame in the Flagged frames tab: your choice there wins."
                if self.rows else "No frame of this episode was redrawn or replaced.")
        if data.get("newer"):
            text += (" <b>A newer version is being made, or was not finished: this is the file from before it</b>, so the frames you chose "
                     "last are not in it and not in this list. Open this window again when the run is done.")
        self.intro.setText(text)
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            n = r["last"] - r["first"] + 1
            frames = str(r["first"]) if n == 1 else f"{r['first']}–{r['last']} ({n})"
            note = r["note"] + (f" · grain {r['grain']:.2f} of the frame next to it: smoother than the real frames"
                                if r["smoother"] and r["grain"] is not None else "")
            for c, text in enumerate((clock(r["start_s"]), frames, "The app" if r["automatic"] else "You", how(r), note)):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                self.table.setItem(i, c, item)
        self.table.clearSelection()
        self.table.setCurrentCell(-1, -1)
        self.table.blockSignals(False)
        for w in self._shown:
            w.setVisible(bool(self.rows))
        self._rest.setVisible(not self.rows)
        if self.rows:
            self.table.selectRow(0)

    def title(self) -> str:
        n = sum(r["last"] - r["first"] + 1 for r in self.rows)
        return f"Redrawn frames ({n})" if n else "Redrawn frames (none)"

    def row(self) -> dict | None:
        i = self.table.currentRow()
        return self.rows[i] if 0 <= i < len(self.rows) else None

    def _row_changed(self) -> None:
        r = self.row()
        if r is None:
            return
        # the first replaced frame, not the real frame before it
        self.at = next((i for i, p in enumerate(r["pictures"]) if p["redrawn"]), 0)
        self._show()

    def step(self, by: int) -> None:
        r = self.row()
        if r and r["pictures"]:
            self.at = min(max(self.at + by, 0), len(r["pictures"]) - 1)
            self._show()

    def _show(self) -> None:
        r = self.row()
        pics = r["pictures"] if r else []
        self.back.setEnabled(bool(pics) and self.at > 0)
        self.forward.setEnabled(bool(pics) and self.at < len(pics) - 1)
        if not pics:
            none = "No pictures were kept for this one.\nThey are, from the next time the picture is made."
            self.captured.show_file(None, 1.0, none)
            self.redrawn.show_file(None, 1.0, none)
            self.where.setText("")
            return
        p = pics[self.at]
        real = not (r["first"] <= p["frame"] <= r["last"])
        self.captured.show_file(p["captured"], self.aspect, "This picture is missing.")
        self.redrawn.show_file(p["captured"] if real else p["redrawn"], self.aspect, "This picture is missing.")
        self.redrawn_title.setText("<b>Real frame, not changed</b>" if real else "<b>Redrawn</b>"
                                   if r["action"] == "interpolate" else "<b>With the fix</b>")
        self.where.setText(f"Frame {p['frame']}")

    def _large(self, new: bool) -> None:
        r = self.row()
        if r:
            self.large.emit(r["pictures"][self.at]["frame"] if r["pictures"] else r["first"], new)

    def _play(self) -> None:
        r = self.row()
        if r:
            self.play.emit(max(0.0, r["start_s"] - LEAD_S))
