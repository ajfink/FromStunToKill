"""The stage strip under the episode title (UI plan #12): the eight stages from captures to finished file, each
marked done, running, waiting for you, stopped or not started, so a person can place any step in the whole job.

It reads the same stage groups as the Overview (``workspace.overview.GROUPS``) and names them with
``step_help.STAGES``; the tooltips come from ``guide.STAGE_LINES``.
"""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QWidget

from fstk.ui.colours import quiet_css, readable
from fstk.ui.guide import STAGE_LINES
from fstk.ui.step_help import STAGES
from fstk.workspace.overview import DONE, FAILED, NEEDS, PARTLY, RUNNING, current_group, done_before

#: a mark before the name, and what it says in the tooltip
MARKS = {DONE: ("✓", "done"), RUNNING: ("▶", "running"), NEEDS: ("●", "waiting for you"),
         FAILED: ("✗", "stopped: see the Progress tab"), PARTLY: ("◐", "partly done"), "": ("", "not started")}
#: stages where the app can stop for a person's review (the walkthrough's flags)
MAY_STOP = {"Line up": "can stop for your review when a check is unsure",
            "Sound": "can stop for your review when the moved 5.1 does not match well enough",
            "Check": "always stops for your sync check"}
COLORS = {DONE: "#2e7d32", RUNNING: "#1565c0", NEEDS: "#6a1b9a", FAILED: "#c62828", PARTLY: "#ef6c00"}


class StageStrip(QWidget):
    """Eight buttons in a row; clicking one asks to show that stage's steps (``stage_clicked``)."""

    stage_clicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("stageStrip")
        self.cells: dict[str, str] = {}
        self.buttons: dict[str, QToolButton] = {}
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        for i, (name, _group) in enumerate(STAGES):
            if i:
                arrow = QLabel("›")
                arrow.setStyleSheet(f"color: {quiet_css()};")
                lay.addWidget(arrow)
            b = QToolButton()
            b.setAutoRaise(True)
            b.setObjectName(f"stage-{name.lower().replace(' ', '-')}")
            b.clicked.connect(lambda _=False, n=name: self.stage_clicked.emit(n))
            self.buttons[name] = b
            lay.addWidget(b)
        lay.addStretch(1)
        self.set_cells({})

    def state_of(self, name: str) -> str:
        """The stage's state ("" = not started); "Done" is done once Check is."""
        group = dict(STAGES)[name]
        return self.cells.get(group, "")

    def current(self) -> str:
        """The stage the episode is in ("" when all are done, or none has started)."""
        group = current_group(self.cells)
        return next((name for name, g in STAGES if g == group), "")

    def set_cells(self, cells: dict[str, str]) -> None:
        """``cells``: {overview group: state}, as ``Services.stage_cells`` gives them."""
        self.cells = dict(cells or {})
        now, behind = self.current(), done_before(self.cells)
        for name, b in self.buttons.items():
            st = self.state_of(name)
            mark, words = MARKS.get(st, ("", st))
            if dict(STAGES)[name] in behind:             # nothing to do here, and not where the episode is
                st = DONE
                mark, words = MARKS[DONE][0], "done before the episode's work started on this computer"
            b.setText(f"{mark} {name}".strip() + (" ⚑" if name in MAY_STOP else ""))
            weight = "600" if name == now else "400"
            color = (readable(COLORS[st]).name() if st in COLORS
                     else self.palette().color(self.foregroundRole()).name() if name == now else quiet_css())
            b.setStyleSheet(f"QToolButton {{ color: {color}; font-weight: {weight}; padding: 2px 6px; }}")
            tip = f"<b>{name}</b> — {words}<br>{STAGE_LINES[name]}"
            if name in MAY_STOP:
                tip += f"<br><i>⚑ {MAY_STOP[name]}</i>"
            b.setToolTip(f"<qt>{tip}<br><br>Click to see its steps on the Progress tab.</qt>")
            b.setAccessibleName(f"{name}: {words}")
