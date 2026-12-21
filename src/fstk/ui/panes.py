"""Panes the person can resize: splitters with a handle wide enough to find, a grip that shows on hover, panes that
cannot be dragged away to nothing by accident, and positions remembered between sessions (owner 2026-11-30: "hover
over the edge of the pane and get the adjustment slider")."""
from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import QSplitter, QWidget

HANDLE_PX = 7
#: the handle's look: invisible at rest, a soft band with a centered grip line while the pointer is on it
HANDLE_STYLE = """
QSplitter::handle { background: transparent; }
QSplitter::handle:hover { background: rgba(110, 125, 190, 0.28); }
QSplitter::handle:pressed { background: rgba(110, 125, 190, 0.45); }
"""


def style(s: QSplitter) -> QSplitter:
    """Give an existing splitter (its panes already added) the findable handle and the resize cursor."""
    s.setHandleWidth(HANDLE_PX)
    s.setChildrenCollapsible(False)
    s.setOpaqueResize(True)
    horizontal = s.orientation() == Qt.Orientation.Horizontal
    for i in range(1, s.count()):
        h = s.handle(i)
        h.setCursor(Qt.CursorShape.SplitHCursor if horizontal else Qt.CursorShape.SplitVCursor)
        h.setToolTip("Drag to resize")
    s.setStyleSheet(HANDLE_STYLE)
    return s


def proportions(values) -> list[float] | None:
    """Remembered pane sizes as shares of the whole. Older saves are pixels (ints summing to hundreds), newer ones
    shares (floats summing to 1); either way the shares come back (owner 2026-12-21: pixel sizes from a big screen
    squeezed the review picture on the 820-pixel-tall Flex)."""
    if not isinstance(values, list) or not values or not all(
            isinstance(v, int | float) and not isinstance(v, bool) and v >= 0 for v in values):
        return None
    total = float(sum(values))
    if total <= 0:
        return None
    return [v / total for v in values]


class _ApplyShares(QObject):
    """Sets a splitter's panes to remembered shares once it has its real size (before that there is nothing to
    share out), then removes itself."""

    def __init__(self, s: QSplitter, shares: list[float]):
        super().__init__(s)
        self.s, self.shares = s, shares
        s.installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:
        if obj is self.s and event.type() == QEvent.Type.Resize:
            length = self.s.width() if self.s.orientation() == Qt.Orientation.Horizontal else self.s.height()
            if length > 50:
                self.s.removeEventFilter(self)
                self.s.setSizes([max(1, round(length * f)) for f in self.shares])
        return False


def splitter(orientation: Qt.Orientation, widgets: Sequence[QWidget], *, name: str = "",
             sizes: Sequence[int] = (), stretch: Sequence[int] = (), min_px: int = 60,
             load: Callable[[], dict] | None = None, save: Callable[[dict], None] | None = None) -> QSplitter:
    """A splitter over ``widgets``. ``name`` + ``load``/``save`` remember the positions as shares of the whole
    (``{name: [0.2, 0.8]}``), so they fit any screen; ``sizes`` are the first-time pixels."""
    s = QSplitter(orientation)
    s.setObjectName(f"pane_{name}" if name else "pane")
    for w in widgets:
        s.addWidget(w)
        if orientation == Qt.Orientation.Horizontal:
            w.setMinimumWidth(max(w.minimumWidth(), min_px))
        else:
            w.setMinimumHeight(max(w.minimumHeight(), min_px))
    for i, f in enumerate(stretch):
        s.setStretchFactor(i, f)
    style(s)
    remembered = (load() or {}).get(name) if (name and load) else None
    shares = proportions(remembered) if isinstance(remembered, list) and len(remembered) == s.count() else None
    if sizes:
        s.setSizes(list(sizes))
    if shares is None and sizes:
        shares = proportions(list(sizes))
    if shares is not None:
        s._fstk_shares = _ApplyShares(s, shares)          # kept alive with the splitter
    if name and save is not None:
        def shares_now() -> list[float]:
            got = [max(0, int(v)) for v in s.sizes()]
            total = sum(got) or 1
            return [round(v / total, 4) for v in got]

        timer = QTimer(s)                       # save once the drag settles, not on every pixel
        timer.setSingleShot(True)
        timer.setInterval(600)
        timer.timeout.connect(lambda: save({name: shares_now()}))
        s.splitterMoved.connect(lambda *_: timer.start())
    return s
