"""The Overview tab: every episode on every machine against the stage groups (Download … Delivered).

Rows of this machine come from its own job states; other machines' rows from what they publish in the shared
folder. Reading happens off the window thread. Double-click one of this machine's rows to open that episode.
"""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QHeaderView,
    QLabel,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from fstk.ui.colours import readable
from fstk.ui.step_help import STAGE_OF_GROUP
from fstk.workspace.machines import short_name
from fstk.workspace.overview import DONE, FAILED, GROUP_NAMES, NEEDS, PARTLY, RUNNING

#: the stage columns carry the person-facing stage names (UI plan #18); the data stays keyed by group
COLUMNS = ["Episode", "Title", "Computer", *(STAGE_OF_GROUP[g] for g in GROUP_NAMES), "Waiting for you"]
FIRST_GROUP = 3
MARK = {DONE: "✓", RUNNING: "▶ running", NEEDS: "● needs you", FAILED: "✗ stopped", PARTLY: "◐ partly"}
SORT_KEY = Qt.ItemDataRole.UserRole + 1


def natural_key(text: str) -> tuple:
    """Numbers compared as numbers, letters case-blind: "DS9:S03E10" after "DS9:S03E9", "VOY" after "DS9"."""
    import re

    return tuple((0, int(part), "") if part.isdigit() else (1, 0, part.casefold())
                 for part in re.split(r"(\d+)", text or "") if part)


class _Row(QTreeWidgetItem):
    """A row that sorts the Episode column by show, then season, then episode (natural order), and every column
    by that order when two rows tie (the same episode on two computers: by computer)."""

    def __lt__(self, other: QTreeWidgetItem) -> bool:
        tree = self.treeWidget()
        col = tree.sortColumn() if tree is not None else 0
        mine, theirs = self.data(0, SORT_KEY), other.data(0, SORT_KEY)
        if col == 0 or mine is None or theirs is None:
            return (mine or ()) < (theirs or ())
        a, b = natural_key(self.text(col)), natural_key(other.text(col))
        return (a, mine) < (b, theirs)


TONE = {DONE: "#2e7d32", RUNNING: "#1565c0", NEEDS: "#6a1b9a", FAILED: "#c62828", PARTLY: "#ef6c00"}


class OverviewView(QWidget):
    open_episode = Signal(str)

    def __init__(self, loader: Callable[[], list], parent=None):
        super().__init__(parent)
        self.loader = loader
        self.rows: list = []
        lay = QVBoxLayout(self)
        head = QLabel("<b>All episodes</b> — every episode on every computer, by stage. Double-click one of this "
                      "computer's episodes to open it.")
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(COLUMNS)
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setSortingEnabled(True)
        # default order (owner 2026-12-17): show alphabetically, then season, then episode; a click on a heading
        # sorts by that column instead and is kept across refreshes
        self.tree.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.tree.header().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tree.header().setSectionResizeMode(len(COLUMNS) - 1, QHeaderView.ResizeMode.Stretch)
        self.tree.setToolTip("✓ done · ▶ running · ● needs you · ✗ stopped (failed, blocked or interrupted) · "
                             "◐ partly done. Rows of other machines come from what they publish in the shared folder "
                             "(about once a minute and after each run). Double-click one of this machine's rows to "
                             "open the episode.")
        self.tree.itemDoubleClicked.connect(self._open)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.setToolTip("Read every machine's episodes again.")
        self.refresh_button.clicked.connect(self.refresh)
        lay.addWidget(head)
        lay.addWidget(self.tree, 1)
        lay.addWidget(self.note)
        lay.addWidget(self.refresh_button, 0, Qt.AlignmentFlag.AlignLeft)

    def refresh(self) -> None:
        from fstk.ui.machines_view import load_async

        load_async(self.loader, self.show_rows, self)

    @Slot(object)
    def show_rows(self, rows) -> None:
        self.rows = list(rows or [])
        self.tree.setSortingEnabled(False)
        self.tree.clear()
        for r in self.rows:
            machine = short_name(r.machine) + (" (this one)" if r.mine else "") + (f" · {r.state}" if r.state else "")
            values = [r.episode, r.title, machine, *(MARK.get(r.cells.get(g, ""), "") for g in GROUP_NAMES),
                      "; ".join(r.waiting)]
            item = _Row(values)
            item.setData(0, Qt.ItemDataRole.UserRole, r.episode if r.mine else "")
            item.setData(0, SORT_KEY, (natural_key(r.episode), natural_key(machine)))
            for i, g in enumerate(GROUP_NAMES):
                tone = TONE.get(r.cells.get(g, ""))
                if tone:
                    item.setForeground(FIRST_GROUP + i, readable(tone))
            if r.waiting:
                item.setForeground(len(COLUMNS) - 1, readable(TONE[NEEDS]))
            self.tree.addTopLevelItem(item)
        self.tree.setSortingEnabled(True)
        mine = sum(1 for r in self.rows if r.mine)
        delivered = sum(1 for r in self.rows if r.cells.get("Delivered") == DONE)
        waiting = sum(1 for r in self.rows if r.waiting)
        self.note.setText(f"{len(self.rows)} rows ({mine} on this machine) · {delivered} delivered · "
                          f"{waiting} waiting for a person" if self.rows else "No episodes yet.")

    def _open(self, item, _col) -> None:
        ep = item.data(0, Qt.ItemDataRole.UserRole)
        if ep:
            self.open_episode.emit(ep)
