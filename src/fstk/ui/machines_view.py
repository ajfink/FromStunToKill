"""The machines in the shared workspace: what each is doing, until when, and (in the hand-off window) how long an
episode's remaining work would take there. Reading the shared folder happens off the window thread."""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, Qt, Signal, Slot
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from fstk.ui.colours import readable
from fstk.ui.step_help import step_label
from fstk.workspace.machines import MachineStatus, local_time, short_name

TONES = {"idle": "#2e7d32", "running": "#1565c0", "receiving": "#00838f", "sending": "#00838f",
         "not heard from": "#9e9e9e"}
COLUMNS = ["Machine", "State", "Doing", "Until about", "Waiting in its queue", "Needs a person", "Version",
           "Free space", "Last heard", "Connection"]


def awaiting_text(ms: MachineStatus) -> str:
    """"S02E07 A/V check; S02E09 DVD alignment" (reviews waiting on that machine)."""
    return "; ".join(f"{a['episode'].split(':')[-1]} {a.get('title') or a.get('review')}" for a in ms.awaiting)


def space_tip(ms: MachineStatus) -> str:
    lines = [f"{' and '.join({'work': 'Working folder', 'captures': 'Captures'}[h] for h in s['holds'] if h in ('work', 'captures'))}"
             f": {s['free_gib']:,.0f} of {s['total_gib']:,.0f} GiB free, {max(0.0, s['left_gib']):,.0f} GiB to spare once "
             "the work running and waiting there is done" for s in ms.space]
    if lines:
        lines.append("Sends and takes episodes automatically" if ms.auto_share else "Automatic sending is off there")
    return "\n".join(lines)


def connection_text(ms: MachineStatus) -> tuple[str, str]:
    """(text, tooltip): how this app hears from that machine (ADR 0045)."""
    if ms.mine:
        return "", ""
    if ms.direct:
        return "direct", "Its app tells this one directly what changes there. Hand-offs show up at once."
    return "shared folder", ("Read from the shared folder" + (f": {ms.direct_why}" if ms.direct_why else "") + ". Hand-offs "
                             "still arrive, but it can take minutes when the shared folder is slow.\nFor a direct "
                             "connection both apps must be open and up to date, and that computer's firewall must allow "
                             "FromStunToKill on Private networks.")


def version_text(ms: MachineStatus, mine) -> tuple[str, str]:
    """(text, tone) of a machine's build against this one's: "CP101 (older)"."""
    from fstk.build import Build, compare

    b = Build.from_dict(ms.build) if ms.build else None
    if b is None:
        return "older than CP102", "warn"                # apps before CP102 did not publish their build
    if ms.mine:
        return b.label(), ""
    how = compare(mine, b)
    word = {"same": "", "older": " (older)", "newer": " (newer)", "different": " (different)", "unknown": ""}[how]
    return b.label() + word, ("warn" if how in ("older", "newer", "different") else "")


def version_problems(statuses: list[MachineStatus], mine=None) -> list[str]:
    """Machines heard from recently that run a different build from this one: ["LenovoFlex runs CP99 (older)"]."""
    from fstk.build import RUNNING

    mine = mine or RUNNING
    out = []
    for ms in statuses:
        if ms.mine or ms.stale:
            continue
        text, tone = version_text(ms, mine)
        if tone:
            out.append(f"{short_name(ms.machine)} runs {text}")
    return out


def load_async(loader: Callable[[], list], receiver: Callable[[object], None], parent: QObject) -> None:
    """Run ``loader`` on a worker thread and hand its result to ``receiver`` on the window thread."""
    from fstk.ui.background import later

    later(parent, loader, receiver, lambda _exc: receiver([]))


def doing(ms: MachineStatus) -> str:
    return "; ".join(f"{j.episode} {j.kind}" + (f" ({step_label(j.step) or j.step})" if j.step else "") for j in ms.running)


def until(ms: MachineStatus) -> str:
    if ms.stale or not ms.running:
        return ""
    free = ms.free_at
    return local_time(free) if free else "can't tell yet"


class MachinesView(QWidget):
    """A small table of every machine; ``refresh()`` reads the shared folder in the background. Below it, a hint
    when a machine is idle while an episode waits here (``show_offer``): a suggestion with one click to the hand-off
    window, never an automatic move."""

    offer_accepted = Signal(str)          # the episode to hand off
    offer_dismissed = Signal(str, str)    # (episode, device): not suggested again this session

    def __init__(self, loader: Callable[[], list], *, problem: Callable[[], str] = lambda: "", parent=None):
        super().__init__(parent)
        self.loader, self.problem = loader, problem
        self.statuses: list[MachineStatus] = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.head = head = QLabel("<b>Computers</b> — what each computer in the shared folder is doing")
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.clicked.connect(self.refresh)
        self.refresh_button.setToolTip("Read the machines' latest status from the shared folder again.")
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(COLUMNS)
        self.tree.setRootIsDecorated(False)
        self.tree.setToolTip("Each computer running fstk reports here about once a minute: idle, or which episode and "
                             "step it is running and when it expects to be done. Not heard from for 5 minutes: "
                             "asleep, closed, or the shared folder is unreachable.")
        self.tree.header().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tree.header().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.offer_text = QLabel()
        self.offer_text.setWordWrap(True)
        self.offer_text.setStyleSheet(f"font-weight: 600; color: {readable('#00838f').name()};")
        self.offer_go = QPushButton("Hand off…")
        self.offer_no = QPushButton("Not now")
        self.offer_go.setToolTip("Open the hand-off window for the waiting episode; nothing moves until you choose.")
        self.offer_no.setToolTip("Do not suggest this episode for this machine again until the app is restarted.")
        self.offer_go.clicked.connect(lambda: self.offer and self.offer_accepted.emit(self.offer.episode))
        self.offer_no.clicked.connect(self._dismiss_offer)
        self.offer_row = QWidget()
        orow = QHBoxLayout(self.offer_row)
        orow.setContentsMargins(0, 0, 0, 0)
        orow.addWidget(self.offer_text, 1)
        orow.addWidget(self.offer_go)
        orow.addWidget(self.offer_no)
        self.offer_row.setVisible(False)
        self.offer = None
        lay.addWidget(head)
        lay.addWidget(self.tree)
        lay.addWidget(self.offer_row)
        lay.addWidget(self.note)
        lay.addWidget(self.refresh_button, 0, Qt.AlignmentFlag.AlignLeft)

    def set_single(self, single: bool) -> None:
        """One computer, no shared folder: no empty table, one line on how to add more (UI plan #22)."""
        self.single = single
        for w in (self.head, self.tree, self.refresh_button):
            w.setVisible(not single)
        if single:
            self.note.setText("Using several computers? Settings › Folders › Shared folder lets them share one "
                              "queue and hand episodes to each other.")

    def refresh(self) -> None:
        if getattr(self, "single", False):              # nothing to read: no shared folder
            return
        load_async(self.loader, self.show_statuses, self)

    def show_offer(self, offer) -> None:
        """Show (an ``IdleOffer``) or clear (None) the hint to hand a waiting episode to an idle machine."""
        self.offer = offer
        self.offer_row.setVisible(offer is not None)
        if offer is not None:
            self.offer_text.setText(offer.text() + " Hand it off to start it there now?")
            self.offer_go.setToolTip(f"Opens the hand-off window for {offer.episode} with each machine's time "
                                     "estimate in front of you; nothing moves until you choose.")

    def _dismiss_offer(self) -> None:
        offer, self.offer = self.offer, None
        self.offer_row.setVisible(False)
        if offer is not None:
            self.offer_dismissed.emit(offer.episode, offer.device)

    @Slot(object)
    def show_statuses(self, statuses) -> None:
        self.statuses = list(statuses or [])
        self.tree.clear()
        from fstk.build import RUNNING

        for ms in self.statuses:
            version, vtone = version_text(ms, RUNNING)
            row = QTreeWidgetItem([short_name(ms.machine) + (" (this one)" if ms.mine else ""), ms.state, doing(ms),
                                   until(ms), str(len(ms.queued) or ""), awaiting_text(ms), version,
                                   ms.space_text(), local_time(_when(ms)), connection_text(ms)[0]])
            row.setToolTip(COLUMNS.index("Connection"), connection_text(ms)[1])
            if (tip := space_tip(ms)):
                row.setToolTip(COLUMNS.index("Free space"), tip)
            row.setForeground(1, readable(TONES.get(ms.state, "#616161")))
            if ms.awaiting:
                row.setForeground(5, readable("#1565c0"))
            if vtone:
                row.setForeground(6, readable("#e65100"))
                row.setToolTip(6, "This machine runs a different version of the app. Restart it there (when its "
                                  "queue is idle) so every machine runs the same code.")
            self.tree.addTopLevelItem(row)
        if not self.statuses:
            self.note.setText(self.problem() or "No machine has reported yet: each running app reports once a minute.")
        else:
            idle = [short_name(m.machine) for m in self.statuses if m.state == "idle" and not m.mine]
            notes = (["Free now: " + ", ".join(idle) + ". Hand an episode to one with Episode › Hand off…"]
                     if idle else [])
            versions = version_problems(self.statuses)
            if versions:
                notes.append("Different versions: " + "; ".join(versions) + ".")
            self.note.setText(" ".join(notes))


def _when(ms: MachineStatus):
    from fstk.workspace.machines import _parse

    return _parse(ms.updated_utc)


def summary_line(statuses: list[MachineStatus]) -> str:
    """For the picker: "Machines: Lenovo-Legion-5 — idle · LenovoFlex — running … until about 14:30"."""
    if not statuses:
        return ""
    parts = []
    for ms in statuses:
        text = ms.describe(step_text=lambda step: step_label(step) or step)
        if ms.awaiting and not ms.stale:
            text += f"; waiting for a person: {awaiting_text(ms)}"
        parts.append(text)
    return "Machines: " + " · ".join(parts)


class HandoffDialog(QDialog):
    """Pick the machine to hand an episode to, seeing what each is doing and how long the work would take there."""

    def __init__(self, episode: str, kind: str, rows: list, parent=None, *, media_gib: float | None = None,
                 rates: dict[str, float] | None = None, both: tuple[list[str], list, float] | None = None):
        """``both``: (the two parts, rows, GiB) when the episode is one part of a two-part story and both are here.
        A size of None is not known yet: ``set_sizes`` brings it."""
        from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout

        super().__init__(parent)
        self.setWindowTitle(f"Hand off {episode}")
        self.resize(1150, 420 if both else 360)
        self.chosen = ""
        self._rates = rates or {}
        self._one, self._both = ([episode], rows, media_gib), both
        lay = QVBoxLayout(self)
        self.question = QLabel()
        self.question.setWordWrap(True)
        lay.addWidget(self.question)
        self._kind = kind
        self.both_parts = QCheckBox("Send both parts of this two-part episode")
        self.both_parts.setObjectName("both_parts")
        self.both_parts.setToolTip("Both parts go to the same machine, which finishes them one after the other and joins "
                                   "them into one file. This machine deletes its copies once the other has every file of "
                                   "both.")
        self.both_parts.setChecked(both is not None)
        self.both_parts.setVisible(both is not None)
        self.only_one = QLabel("The two parts can only be joined into one file on a machine that has both.")
        self.only_one.setVisible(False)
        self.both_parts.toggled.connect(self._show_parts)
        lay.addWidget(self.both_parts)
        lay.addWidget(self.only_one)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Machine", "Now", "Free", f"The rest of the {kind} would take",
                                   "Moving the media would take", "Free space"])
        self.tree.setRootIsDecorated(False)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tree.header().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tree.header().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.tree.itemSelectionChanged.connect(self._selected)
        lay.addWidget(self.tree, 1)
        self.note = QLineEdit()
        self.note.setPlaceholderText("Note for the other machine (what's done, what's next)")
        lay.addWidget(self.note)
        self.send_media = QCheckBox()
        size = both[2] if both else media_gib
        self.send_media.setChecked(size is None or bool(size))
        self._chose_media = False
        self.send_media.clicked.connect(lambda: setattr(self, "_chose_media", True))
        self.media_way = QComboBox()
        self.media_way.addItem("directly over the network", "direct")
        self.media_way.addItem("through the shared folder", "share")
        self.media_way.setToolTip(
            "Directly: the other machine downloads the files from this app over your network, straight into its own "
            "folders (captures into its LaserDisc download folder, the rest into its working folder). Nothing goes "
            "through the shared folder; keep FromStunToKill open here until it has them. Each machine's firewall asks "
            "once to allow the app (choose Private networks).\n"
            "Through the shared folder: copied into the shared folder in the background, then brought over and "
            "removed there; needs that much free room in the shared folder.\n"
            "Either way, files on a disk both machines reach are read there, and every file is checked.")
        self.send_media.toggled.connect(self.media_way.setEnabled)
        self.media_way.setEnabled(self.send_media.isChecked())
        row = QHBoxLayout()
        row.addWidget(self.send_media)
        row.addWidget(self.media_way)
        row.addStretch(1)
        lay.addLayout(row)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.go = self.buttons.addButton("Hand off", QDialogButtonBox.ButtonRole.AcceptRole)
        self.go.setEnabled(False)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        lay.addWidget(self.buttons)
        self._show_parts()

    def set_sizes(self, one: float, both: float) -> None:
        """How much would be sent, once the drive has said it."""
        self._one = (*self._one[:2], one)
        if self._both is not None:
            self._both = (*self._both[:2], both)
        if not self._chose_media:                         # nothing here to send: not ticked, as when it is known at once
            self.send_media.setChecked(bool(both if self._both is not None else one))
        self._show_parts()

    def _show_parts(self, *_checked) -> None:
        """Fill the table and the size for both parts, or for the one."""
        from fstk.workspace.machines import media_move_text

        together = self._both is not None and self.both_parts.isChecked()
        episodes, rows, gib = self._both if together else self._one
        self.only_one.setVisible(self._both is not None and not together)
        self.question.setText(f"Who should run the rest of <b>{' and '.join(episodes)}</b> ({self._kind})? The times come "
                              "from each machine's own past runs; a step a machine has never run is named, not guessed.")
        size = " (size: asking the drive…)" if gib is None else f" ({gib:,.1f} GiB)" if gib else ""
        whose = "their" if together else "this episode's"
        self.send_media.setText(f"Send {whose} media{size}, so the other "
                                f"machine does not download or render {'them' if together else 'it'} again:")
        chosen = self.chosen
        self.tree.clear()
        for ms, est in rows:
            free = "now" if ms.state == "idle" else until(ms) or ms.state
            move = "" if ms.mine else "…" if gib is None else media_move_text(gib * 2**30, self._rates, ms.rates)
            item = QTreeWidgetItem([short_name(ms.machine) + (" (this one)" if ms.mine else ""),
                                    ms.state + (f": {doing(ms)}" if ms.running else ""), free, est.text(), move, ms.space_text()])
            item.setData(0, Qt.ItemDataRole.UserRole, "" if ms.mine else ms.device)
            item.setForeground(1, readable(TONES.get(ms.state, "#616161")))
            if ms.mine:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsSelectable)
            self.tree.addTopLevelItem(item)
            if chosen and ms.device == chosen:
                self.tree.setCurrentItem(item)

    def _selected(self) -> None:
        items = self.tree.selectedItems()
        self.chosen = items[0].data(0, Qt.ItemDataRole.UserRole) if items else ""
        self.go.setEnabled(bool(self.chosen))
        if self.chosen:
            self.go.setText(f"Hand off to {items[0].text(0)}")
