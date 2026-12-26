"""Episode picker: browse the DS9 / VOY / TNG catalog with this machine's local state.

Series → Season → Episode tree (title, captures, raw EFM, size, local state). Search accepts
natural requests ("DS9 season 2 episode 18", "voyager S01E01") or title words. Entries that are
not selectable (Emissary two-part, TNG combined item) are shown with the reason and cannot be
started. Creating a workspace never downloads; the intake plan does that, behind the space gate.
With a shared workspace (ADR 0002) an "Other devices" column shows where else each episode is held,
and an episode another machine handed to this one can be adopted here.
"""
from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from fstk.catalog.index import PAIR_NOTE
from fstk.core.errors import FstkError
from fstk.media import convert470m
from fstk.ui.background import Latest, ask
from fstk.ui.colours import readable
from fstk.workspace import pressing

STATE_COLOURS = {"workspace": "#1565c0", "removed": "#6d4c41", "downloaded": "#2e7d32", "partial": "#ef6c00",
                 "remote": "#616161", "lookup-only": "#9e9e9e"}
#: what the "On this computer" column says for each local state (UI plan #8); the state itself is in the tooltip
STATE_WORDS = {"workspace": "In your list", "removed": "Removed", "downloaded": "Downloaded",
               "partial": "Partly downloaded", "remote": "Not downloaded", "lookup-only": "Lookup only",
               "looking": "Looking…"}
HERE = ("workspace", "removed", "downloaded", "partial")
#: another computer's state, in words (shared workspace)
PRESENCE_WORDS = {"active": "working on it", "handed-off": "handing it over", "released": "handed over",
                  "removed": "removed"}
HEADER_TIPS = ("Series, season and episode number.",
               "The title, from the capture file names.",
               "Separate captures of the same disc in the Archive. More captures combine into a cleaner picture.",
               "How many of the captures include the disc's digital sound. The best one is used.",
               "Download size of the captures to be used, in GiB.",
               "Whether this episode is already in your list or downloaded on this computer.",
               "Other computers in your shared folder that have this episode, and what they are doing with it.")


def state_words(entry, status) -> str:
    """The "On this computer" words for one catalog row."""
    if status.state == "lookup-only" and getattr(entry, "pair_only", False):
        return "Two-part"
    return STATE_WORDS.get(status.state, status.state)


def plain_warning(text: str) -> str:
    """A catalog warning in plain words (UI plan #21); unknown ones are shown as they are."""
    import re

    m = re.match(r"raw EFM count \((\d+)\) differs from TBC count \((\d+)\)", text)
    if m:
        efm, tbc = int(m.group(1)), int(m.group(2))
        if efm < tbc:
            return (f"Only {efm} of the {tbc} captures include the digital sound; the best of those {efm} is "
                    "used.")
        return f"{efm} digital-sound files for {tbc} captures; the matching ones are used."
    return text


SERIES_NAMES = {"DS9": "Deep Space Nine", "VOY": "Voyager", "TNG": "The Next Generation"}
ROLE_ENTRY = Qt.ItemDataRole.UserRole


BEGIN_TEXT = "Add and start download"


def _day(iso: str) -> str:
    """'2026-11-18' → '18 Nov 2026'."""
    months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    try:
        y, m, d = (int(x) for x in iso.split("-"))
        return f"{d} {months[m - 1]} {y}"
    except (ValueError, IndexError):
        return iso


LOG = logging.getLogger("fstk.ui")


def _key(entry) -> tuple:
    return (entry.series, entry.code, entry.identifier)


class EpisodePicker(QDialog):
    def __init__(self, services, *, actor: str, parent=None):
        super().__init__(parent)
        self.presence: dict[str, list] | None = None      # None: the shared folder has not answered yet
        self._states: dict[tuple, object] = {}            # catalog entry → LocalStatus, once the drive has answered
        self._label = Latest(self)
        self.handed = None    # peer Presence that handed the selected episode to this device
        self.services, self.actor = services, actor
        self.chosen = None  # EpisodeId of the created/opened workspace
        self.setWindowTitle("Add an episode")
        self.resize(1100, 680)
        index = services.catalog()
        summary = index.summary()

        self.search = QLineEdit()
        self.search.setPlaceholderText('Search: "DS9 season 2 episode 18", "voyager S01E01", or title words')
        self.search.textChanged.connect(self.populate)
        self.series = QComboBox()
        self.series.addItems(["All series", "DS9", "VOY", "TNG"])
        self.series.currentIndexChanged.connect(self.populate)
        self.only_local = QCheckBox("Only episodes on this computer")
        self.only_local.toggled.connect(self.populate)
        self.extended = QCheckBox("Two-part episode (joined into one file)")
        self.extended.toggled.connect(self.set_extended)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Episode", "Title", "Captures", "Digital sound", "Size (GiB)", "On this computer",
                                   "On other computers"])
        for col, tip in enumerate(HEADER_TIPS):
            self.tree.headerItem().setToolTip(col, tip)
        header = self.tree.header()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tree.currentItemChanged.connect(self.show_entry)
        self.tree.itemSelectionChanged.connect(self.selection_changed)
        self.tree.itemDoubleClicked.connect(lambda *_: self.accept_selection())
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)

        self.create_btn = QPushButton("Add without downloading")
        self.open_btn = QPushButton("Go to episode")
        self.local_btn = QPushButton("Use my own captures…")
        self.adopt_btn = QPushButton("Take over from another computer")
        self.adopt_btn.clicked.connect(self.adopt_selection)
        self.adopt_btn.setEnabled(False)
        close = QPushButton("Close")
        self.create_btn.clicked.connect(self.accept_selection)
        self.open_btn.clicked.connect(self.accept_selection)
        self.local_btn.clicked.connect(self.from_local)
        close.clicked.connect(self.reject)

        default_dl = str(self.services.profile.effective_downloads_root())
        self.dl_base = ""                                     # this episode's own choice ("" = the app's folder)
        self.dl_label = QLabel()
        self.dl_label.setWordWrap(True)
        self.dl_choose = QPushButton("Change folder…")
        self.dl_choose.clicked.connect(self.choose_download_folder)
        self.dl_default = QPushButton("Use the default folder")
        self.dl_default.clicked.connect(lambda: self.set_download_base(""))
        self.dl_default_path = default_dl
        self.begin = False                                    # True: the caller starts intake once this closes
        self.begin_list: list = []                            # the episodes whose intake to start (list order)
        self.bring_after = False                              # adopted with media to bring over
        self.adopted_report = None                            # set when an episode was taken over here
        self.begin_btn = QPushButton(BEGIN_TEXT)
        self.begin_btn.setDefault(True)                       # the main way in (UI plan #7)
        self.begin_btn.setEnabled(False)
        self.begin_btn.clicked.connect(self.begin_download)
        dlrow = QHBoxLayout()
        dlrow.addWidget(self.dl_label, 1)
        dlrow.addWidget(self.dl_choose)
        dlrow.addWidget(self.dl_default)
        from fstk.workspace import copies as copies_mod

        self.copies = QComboBox()
        self.copies.setObjectName("copies")
        for n in range(1, copies_mod.MAX_COPIES + 1):
            self.copies.addItem(f"{n} {'capture' if n == 1 else 'captures'}", n)
        self.copies_default = copies_mod.profile_default(services.app_prefs()) if hasattr(services, "app_prefs") \
            else copies_mod.DEFAULT_COPIES
        self.copies.setCurrentIndex(self.copies.findData(self.copies_default))
        self._has_count = False                               # the selected episode has a number of its own
        self.copies_touched = False                           # True once the person picks a number here
        self.copies.activated.connect(self._copies_picked)
        dlrow.addWidget(self.copies)
        self.no_dvd = QCheckBox("No DVD (LaserDisc only)")
        self.no_dvd.setObjectName("no_dvd")
        dlrow.addWidget(self.no_dvd)
        dlrow.addWidget(self.begin_btn)
        #: Deep Space Nine and Voyager (ADR 0026); None until the person clicks: a new episode then gets the default
        #: (on) and one already in the list keeps its own setting
        self.convert_choice: bool | None = None
        self.convert = QCheckBox(convert470m.LABEL)
        self.convert.setObjectName("convert_470m")
        self.convert.clicked.connect(self._convert_clicked)
        self.set_download_base("")
        from fstk.ui.tips import apply_tips

        apply_tips(self, {
            "search": "Type a series, season, episode or title words. Searches the archive catalog snapshot.",
            "series": "Limit the list to one series.",
            "only_local": "Show only episodes that already have a workspace, a download or a partial download "
                          "on this computer.",
            "tree": "The Internet Archive's LaserDisc captures. Double-click an episode to add it to your list (or go "
                    "to it, if it is already there).",
            "detail": "What is known about the selected episode: captures, size, download time, where it is.",
            "create_btn": "Adds the episode to your list without downloading anything, so you can choose its DVD or "
                          "its own settings first. Start it later with Download and prepare, or the queue.",
            "open_btn": "The selected episode is already in your list: go to it.",
            "extended": "One story told in two episodes next to each other (Emissary, S01E01 + S01E02), delivered as "
                        "one file. Tick this, then "
                        "select both parts (Ctrl-click). They become a linked pair: one DVD choice for both, run one "
                        "after the other, and Part II is lined up on the DVD where Part I ends.",
            "dl_choose": "Pick the folder this episode's captures are downloaded into (a folder named like the "
                         "others is made inside it). Only this episode: the app's downloads folder in Settings "
                         "does not change. The downloads are large; pick a drive with room.",
            "dl_default": "Download this episode into the app's default downloads folder (Settings → Folders).",
            "begin_btn": "Adds the selected episode to your list and starts its download now (Download and prepare, "
                         "after the free-space check). Select several to add them all; they run one after another.",
            "copies": copies_mod.tooltip("A new episode starts at the number in Settings › General."),
            "no_dvd": "Record that the episodes you begin have no DVD: they take the LaserDisc-only route (no DVD "
                      "alignment, no DVD 5.1 or subtitles). An episode that already has a DVD recorded keeps it.",
            "convert": convert470m.TOOLTIP,
            "local_btn": "Use captures you already have in a folder or on a network share, instead of downloading.",
            "adopt_btn": "Take over an episode another computer handed off (shared workspace).",
        })
        close.setToolTip("Close without choosing.")
        top = QHBoxLayout()
        top.addWidget(self.search, 1)
        top.addWidget(self.local_btn)                     # the other way in, not a footer action (UI plan #7)
        top.addWidget(self.series)
        top.addWidget(self.only_local)
        top.addWidget(self.extended)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.tree)
        split.addWidget(self.detail)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        from fstk.ui.panes import style

        style(split)
        buttons = QHBoxLayout()
        snap = QLabel(f"Archive list from {_day(str(summary['generated_at_utc'])[:10])} · "
                      f"{summary['selectable']} episodes available")
        snap.setToolTip("The app's copy of the Internet Archive's list. Settings › General says how often it is "
                        "checked again.")
        buttons.addWidget(snap)
        buttons.addStretch(1)
        shared = bool(getattr(getattr(services, "profile", None), "shared_root", None))
        self.adopt_btn.setVisible(shared)              # only with several computers (UI plan #7)
        self.tree.setColumnHidden(6, not shared)
        for b in (self.adopt_btn, self.open_btn, self.create_btn, close):
            buttons.addWidget(b)
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(split, 1)
        self.machines_line = QLabel("")
        self.machines_line.setWordWrap(True)
        self.machines_line.setToolTip("What each computer in the shared workspace is doing (each reports once a "
                                      "minute). To move an episode to a free one: Episode › Hand off….")
        layout.addWidget(self.machines_line)
        layout.addLayout(dlrow)
        colorrow = QHBoxLayout()                              # its own line: it changes the picture, not the download
        colorrow.addWidget(self.convert)
        colorrow.addStretch(1)
        layout.addLayout(colorrow)
        layout.addLayout(buttons)
        everything = index.search("")
        # what the drives and the shared folder say comes in when they have said it: a disk that is written to answered
        # after 21 s and the shared folder after 27 (Flex and Legion 2026-12-25), and the window stood still for it
        ask(self, lambda: {_key(e): services.local_status(e) for e in everything}, self._states_came)
        ask(self, services.all_presence, self._presence_came, lambda _exc: self._presence_came({}))
        self.populate()
        if getattr(services, "profile", None) is not None and services.profile.shared_root:
            from fstk.ui.machines_view import load_async, summary_line

            load_async(services.machines, lambda rows: self.machines_line.setText(summary_line(rows)), self)

    # ---------------------------------------------------------------- tree
    def populate(self) -> None:
        index = self.services.catalog()
        entries = index.search(self.search.text())
        series = self.series.currentText()
        if series != "All series":
            entries = [e for e in entries if e.series == series]
        self.tree.clear()
        groups: dict[tuple[str, int], QTreeWidgetItem] = {}
        tops: dict[str, QTreeWidgetItem] = {}
        cov = index.coverage()
        shown = 0
        for e in entries:
            status = self._states.get(_key(e)) or self.services.local_status(e, folders=False)
            if self.only_local.isChecked() and status.state not in HERE:
                continue
            if e.series not in tops:
                top = QTreeWidgetItem([e.series, SERIES_NAMES[e.series]])
                top.setToolTip(1, cov[e.series].note)
                self.tree.addTopLevelItem(top)
                tops[e.series] = top
            key = (e.series, e.season)
            if key not in groups:
                g = QTreeWidgetItem([f"Season {e.season}"])
                tops[e.series].addChild(g)
                groups[key] = g
            gib = f"{(e.selected_bytes or 0) / 1024 ** 3:.0f}" if e.selected_bytes else ""
            item = QTreeWidgetItem([e.code, e.title_hint, str(len(e.capture_labels) or ""),
                                    "" if e.raw_efm_count is None else str(e.raw_efm_count), gib])
            self._show_state(item, e, status)
            self._show_others(item, e)
            if not e.selectable:
                for col in range(7):
                    item.setForeground(col, readable("#9e9e9e"))
            groups[key].addChild(item)
            shown += 1
        for g in groups.values():
            self._count(g)
        expand = bool(self.search.text().strip()) or self.only_local.isChecked() or shown < 40
        for top in tops.values():
            top.setExpanded(True)
            for i in range(top.childCount()):
                top.child(i).setExpanded(expand)
        self.show_entry(self.tree.currentItem())

    def _show_state(self, item, e, status) -> None:
        item.setText(5, state_words(e, status))
        item.setToolTip(5, ("Added as a pair: tick “Two-part episode” above and select both parts. "
                            if e.pair_only else "") + (f"{status.state}: {status.detail}" if status.detail
                                                       else status.state))
        item.setData(0, ROLE_ENTRY, (e, status))
        item.setForeground(5, readable(STATE_COLOURS.get(status.state, "#616161") if e.selectable else "#9e9e9e"))

    def _show_others(self, item, e) -> None:
        if self.presence is None:
            item.setText(6, "Looking…")
            item.setToolTip(6, "The shared folder has not answered yet.")
            return
        others = [p for p in self.presence.get(e.episode_id.canonical, []) if not p.mine]
        item.setText(6, ", ".join(f"{p.device.rsplit('-', 1)[0]} ({PRESENCE_WORDS.get(p.state, p.state)})" for p in others))
        item.setToolTip(6, "\n".join(p.describe() for p in others))

    @staticmethod
    def _count(season) -> None:
        """A season row says what is inside before it is opened."""
        kids = [season.child(i).data(0, ROLE_ENTRY) for i in range(season.childCount())]
        here = sum(1 for k in kids if k and k[1].state in HERE)
        season.setText(1, f"{len(kids)} episodes" + (f" · {here} on this computer" if here else ""))

    def _rows(self):
        """(season row, episode row) of everything in the list."""
        for t in range(self.tree.topLevelItemCount()):
            for s in range(self.tree.topLevelItem(t).childCount()):
                season = self.tree.topLevelItem(t).child(s)
                for i in range(season.childCount()):
                    yield season, season.child(i)

    def _states_came(self, states: dict) -> None:
        self._states = states
        if self.only_local.isChecked():                   # which rows it has depends on the answer
            self.populate()
            return
        seasons = {}
        for season, item in self._rows():
            e, _old = item.data(0, ROLE_ENTRY)
            if (status := states.get(_key(e))) is not None:
                self._show_state(item, e, status)
            seasons[id(season)] = season
        for season in seasons.values():
            self._count(season)
        self.show_entry(self.tree.currentItem())

    def _presence_came(self, presence: dict) -> None:
        self.presence = presence
        for _season, item in self._rows():
            self._show_others(item, item.data(0, ROLE_ENTRY)[0])
        self.show_entry(self.tree.currentItem())

    def selected(self):
        item = self.tree.currentItem()
        return item.data(0, ROLE_ENTRY) if item is not None else None

    # ---------------------------------------------------------------- special extended episode (linked pair)
    def set_extended(self, on: bool) -> None:
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.create_btn.setText("Add the two parts" if on else "Add without downloading")
        self.selection_changed()

    def pair_selection(self) -> list:
        """The selected episodes (entry, status), in list order."""
        return [d for d in (i.data(0, ROLE_ENTRY) for i in self.tree.selectedItems()) if d]

    def pair_problem(self) -> str:
        """Why the selection is not a linked pair ('' when it is one)."""
        from fstk.workspace.episodes import adjacent_pair

        chosen = self.pair_selection()
        if len(chosen) != 2:
            return f"Select two episodes next to each other ({len(chosen)} selected)."
        try:
            adjacent_pair(chosen[0][0], chosen[1][0])
        except FstkError as exc:
            return str(exc)
        return ""

    def startable_selection(self) -> list:
        """The selected episodes that "Begin download" can start (selectable, or already a workspace), in list order."""
        return [d for d in self.pair_selection() if d[0].selectable or d[1].state == "workspace"]

    # ------------------------------------------------------------ color (ADR 0026)
    def _convert_clicked(self, on: bool) -> None:
        self.convert_choice = bool(on)

    def update_convert(self) -> None:
        """Shown for Deep Space Nine and Voyager (and with nothing selected, for "Use my own captures…")."""
        if self.extended.isChecked():
            chosen = self.pair_selection()
        else:
            chosen = self.startable_selection()
            if len(chosen) <= 1:
                data = self.selected()
                chosen = [data] if data else []
        offered = [(e, st) for e, st in chosen if convert470m.offered(e.episode_id)]
        self.convert.setVisible(bool(offered) or not chosen)
        on = self.convert_choice is not False
        if self.convert_choice is None and len(offered) == 1 and offered[0][1].state == "workspace":
            try:
                on = self.services.convert_470m(offered[0][0].episode_id)
            except (FstkError, OSError, ValueError):
                on = False
        self.convert.setChecked(on)

    def apply_convert(self, ep) -> None:
        if self.convert_choice is not None and convert470m.offered(ep):
            self.services.set_convert_470m(ep, self.convert_choice, actor=self.actor)

    def selection_changed(self) -> None:
        self.update_convert()
        if not self.extended.isChecked():
            n = len(self.startable_selection())
            self.begin_btn.setEnabled(n > 0)
            self.begin_btn.setText(f"{BEGIN_TEXT} ({n})" if n > 1 else BEGIN_TEXT)
            self.update_download_label()
            return
        problem = self.pair_problem()
        self.create_btn.setEnabled(not problem)
        self.begin_btn.setEnabled(not problem)
        self.open_btn.setEnabled(False)
        self.adopt_btn.setEnabled(False)
        chosen = sorted(self.pair_selection(), key=lambda d: (d[0].season, d[0].episode))
        lines = ["Two-part episode (joined into one file)", ""]
        for n, (e, st) in enumerate(chosen, start=1):
            lines.append(f"Part {n}: {e.series}:{e.code}  {e.title_hint}  "
                         f"({(e.selected_bytes or 0) / 1024 ** 3:.1f} GiB, {st.state})")
        if chosen:
            total = sum((e.selected_bytes or 0) for e, _ in chosen) / 1024 ** 3
            lines += ["", f"Both parts download {total:.1f} GiB."]
        lines += ["", problem or ("Ready: each part becomes its own episode in your list, linked. The DVD you choose for one part "
                                   "is used for both; the queue runs Part II after Part I; Part II is lined up on "
                                   "the DVD where Part I ends.")]
        self.detail.setPlainText("\n".join(lines))
        self.update_download_label()

    def show_entry(self, item, *_):
        if self.extended.isChecked():
            self.selection_changed()
            return
        data = item.data(0, ROLE_ENTRY) if item is not None else None
        self.update_convert()
        self.create_btn.setEnabled(bool(data and data[0].selectable and data[1].state != "workspace"))
        self.open_btn.setEnabled(bool(data and data[1].state == "workspace"))
        n = len(self.startable_selection())
        self.begin_btn.setEnabled(n > 0 or bool(data and (data[0].selectable or data[1].state == "workspace")))
        self.adopt_btn.setEnabled(False)
        if not data:
            self.detail.setPlainText("Select an episode.")
            return
        e, st = data
        copies_line = self.show_copies(e, st)
        rows = (self.presence or {}).get(e.episode_id.canonical, [])
        others = [p for p in rows if not p.mine]
        self.handed = self.services.handed_to_me(e.episode_id, rows) if others and st.state != "workspace" else None
        self.adopt_btn.setEnabled(self.handed is not None)
        lines = [f"{e.series}:{e.code}  {e.title_hint}", ""]
        dvd = self._dvd_line(e, st)
        if e.pair_only:
            import re

            story = re.sub(r",?\s*Part\s+[IVX\d]+$", "", e.title.strip(), flags=re.IGNORECASE) or e.title
            lines += [PAIR_NOTE.format(title=story), ""]
        # what the person decides on first (UI plan #21); the Archive's own details under More details
        n_caps = len(e.capture_labels)
        sound = ("" if e.raw_efm_count is None else
                 f" · {e.raw_efm_count} with digital sound")
        lines += [f"Captures: {n_caps or '—'}" + (f" ({', '.join(e.capture_labels)})" if n_caps else "") + sound,
                  f"Download: {(e.selected_bytes or 0) / 1024 ** 3:.1f} GiB"
                  + (f" for all {n_caps} captures" if n_caps > 1 else "") + self.download_time(e),
                  f"Captures to use: {copies_line}"]
        pressings = pressing.groups(f["name"] for f in e.selected_files if f["name"].casefold().endswith(".tbc"))
        if len(pressings) > 1:                            # discs for several countries in one item (ADR 0027)
            use = pressing.name_of(next(iter(pressings)))
            lines.append("Pressings: " + ", ".join(f"{pressing.name_of(c)} ({len(v)})" for c, v in pressings.items())
                         + f". Only one can be used: {use}, unless you pick another in Episode › Disc setup › Pressing…")
        if dvd:
            lines.append(dvd)
        lines.append(f"On this computer: {state_words(e, st)}")
        if st.downloads_dir:
            lines.append(f"  Capture folder: {st.downloads_dir}")
        if e.warnings:
            lines += ["", "Good to know:"] + [f"  • {plain_warning(w)}" for w in e.warnings]
        if not e.selectable and not e.pair_only:
            lines += ["", f"Cannot be added on its own: {e.reason}"]
        if others:
            lines += ["", "On other computers:"] + [f"  • {p.describe()}" for p in others]
            if self.handed is not None:
                lines.append(f"  → handed to this computer by {self.handed.device}: use “Take over from another "
                             "computer”")
        elif getattr(self.services, "shared_problem", "") and \
                getattr(getattr(self.services, "profile", None), "shared_root", None):
            lines += ["", f"Shared folder: {self.services.shared_problem}"]
        lines += ["", "More details",
                  f"  Archive item: {e.identifier}", f"  Address: {e.url}", f"  Kind: {e.kind}",
                  f"  Local state: {st.state} — {st.detail}",
                  "  Titles come from the capture file names; check them against the captures or the DVD.",
                  "  Before any download the app checks the Archive's current file list, the files' MD5s and the "
                  "free space."]
        self.detail.setPlainText("\n".join(lines))
        self.update_download_label()

    def _dvd_line(self, e, st) -> str:
        """The DVD recorded for an episode already in the list ("" for others: searching the DVD folder on every
        click would be slow on a network share)."""
        if st.state != "workspace":
            return ""
        try:
            d = self.services.dvd_status(e.episode_id)
        except Exception:                                    # a hint, never a reason not to show the entry
            return ""
        if d.get("state") == "set" and d.get("path"):
            return f"DVD: {Path(str(d['path'])).name}"
        if d.get("state") == "none":
            return "DVD: none (LaserDisc only)"
        return "DVD: not chosen yet (Episode › Disc setup › Choose DVD…)"

    # ---------------------------------------------------------------- actions
    def accept_selection(self) -> None:
        if self.extended.isChecked():
            self.create_pair()
            return
        data = self.selected()
        if not data:
            return
        e, st = data
        try:
            if st.state == "workspace":
                if self.begin and self.dl_base:              # "Change folder…" for an episode already in the list
                    self.services.set_downloads_base(e.episode_id, self.dl_base, actor=self.actor)
                self.apply_convert(e.episode_id)
                self.chosen = e.episode_id
            elif e.selectable:
                existing = "error"
                ep = self.services.existing_for_catalog(e)
                if ep is not None:
                    existing = self.ask_existing(ep)
                    if not existing:
                        return
                self.chosen = self.services.create_from_catalog(e, actor=self.actor, existing=existing,
                                                                downloads_base=self.dl_base)
                self.apply_convert(self.chosen)
            else:
                return
        except FstkError as exc:
            QMessageBox.warning(self, "Cannot start this episode", str(exc))
            return
        self.accept()

    def begin_download(self) -> None:
        """Create (or open) the workspace of each selected episode, and ask the caller to start their intakes
        (``begin_list``, in list order). One episode: as before; several: each gets its own workspace and intake."""
        many = [] if self.extended.isChecked() else self.startable_selection()
        if len(many) > 1:
            self.begin_several(many)
            return
        self.begin = True
        self.accept_selection()
        if self.chosen is None:                               # canceled or refused: nothing to begin
            self.begin = False
        else:
            self.begin_list = [self.chosen]

    def begin_several(self, chosen: list) -> None:
        started, problems = [], []
        for e, st in chosen:
            try:
                if st.state == "workspace":
                    if self.dl_base:
                        self.services.set_downloads_base(e.episode_id, self.dl_base, actor=self.actor)
                    self.apply_convert(e.episode_id)
                    started.append(e.episode_id)
                    continue
                existing = "error"
                ep = self.services.existing_for_catalog(e)
                if ep is not None:
                    existing = self.ask_existing(ep)
                    if not existing:
                        continue
                started.append(self.services.create_from_catalog(e, actor=self.actor, existing=existing,
                                                                  downloads_base=self.dl_base))
                self.apply_convert(started[-1])
            except FstkError as exc:
                problems.append(f"{e.series}:{e.code}: {exc}")
        if problems:
            QMessageBox.warning(self, "Some episodes were not started", "\n".join(problems))
        if not started:
            return
        self.begin, self.begin_list, self.chosen = True, started, started[0]
        self.accept()

    # ------------------------------------------------------------ copies (ADR 0021)
    def download_time(self, e) -> str:
        """' · about 2 h 20 min at this machine's usual 50 MB/s', or ' · no estimate yet' (never downloaded here)."""
        from fstk.core.rate import ARCHIVE, at_usual

        if not e.selected_bytes:
            return ""
        try:
            rate = self.services.timings().usual_rate(ARCHIVE)
        except Exception:                                  # an estimate, never a reason not to show the entry
            return ""
        return f" · {at_usual(e.selected_bytes, rate)}"

    def show_copies(self, e, st) -> str:
        """Set the copies box for the selected episode: a new one starts at the app's default; one already
        downloaded starts at its count, and only higher numbers can be picked. Returns the detail line."""
        n_item = len(e.capture_labels) or None
        status = None
        self._has_count = False
        if st.state == "workspace":
            try:
                status = self.services.copies_status(e.episode_id)
            except (FstkError, OSError, ValueError, AttributeError):
                status = None
        self._has_count = bool(status and (status["count"] is not None or status["in_use"]))
        floor = status["minimum"] if status and status["started"] else 1
        current = (status["current"] if status and status["current"] else
                   (status["count"] if status and status["count"] else self.copies_default))
        model = self.copies.model()
        for i in range(self.copies.count()):
            item = model.item(i)
            if item is not None:
                item.setEnabled(self.copies.itemData(i) >= floor)
        if not self.copies_touched or self.copies.currentData() < floor:
            self.copies.setCurrentIndex(self.copies.findData(max(floor, int(current))))
        shown = int(self.copies.currentData())
        of = f" of {n_item}" if n_item else ""
        if status and status["started"]:
            used = status["in_use"] or len(status["on_disk"])
            return (f"{used}{of} in use; raise the number and Begin download to add the next best"
                    if used < (n_item or 99) else f"{used}{of}: every capture is in use")
        if n_item and shown >= n_item:
            return f"all {n_item} (the item has {n_item})"
        return f"best {shown}{of}, ranked from their sidecars when the download starts"

    # ------------------------------------------------------------ download folder
    def choose_download_folder(self) -> None:
        start = self.dl_base or self.dl_default_path
        folder = QFileDialog.getExistingDirectory(self, "Download this episode's captures into", start)
        if folder:
            self.set_download_base(folder)

    def set_download_base(self, folder: str) -> None:
        self.dl_base = folder
        self.dl_default.setEnabled(bool(folder))
        self.update_download_label()

    def _copies_picked(self, *_) -> None:
        self.copies_touched = True
        self.update_download_label()

    def _need_text(self, e, n: int, base: str, kept: bool, choices: set[int]) -> tuple[str, int | None]:
        """", 6 captures are already there; nothing to download": what this download still fetches, for the folder and
        the number of captures shown. The box follows captures found in the folder (Minty 2026-12-21: it said the
        episode needed 918.6 GiB with 6 captures chosen and all 6 in the folder): the second value is the number to show
        there, or None. Asks the drive, so not on the window's thread. ``kept``: somebody picked the number."""
        whole = f", this episode needs {(e.selected_bytes or 0) / 1024 ** 3:.1f} GiB"
        try:
            show = None
            got = self.services.download_need(e, base, n)
            if got is None:
                return whole, None
            here = len(got["here"])
            if here in choices and (here > n or (got["finished"] and here != n and not kept)):
                n = show = here
                got = self.services.download_need(e, base, here)
        except (FstkError, OSError, ValueError, TypeError, AttributeError):
            return whole, None
        gib = got["bytes"] / 1024 ** 3
        if not here:
            return f", {n} {'capture needs' if n == 1 else 'captures need'} {gib:.1f} GiB", show
        there = f", {here} {'capture is' if here == 1 else 'captures are'} already there"
        return there + (f"; {gib:.1f} GiB to download" if gib >= 0.05 else "; nothing to download"), show

    def update_download_label(self) -> None:
        """Which folder, how much is free there and what the selection still needs. The drives are asked beside the
        window; a selection made meanwhile is asked about next."""
        import shutil

        base = self.dl_base
        where, own = base or self.dl_default_path, ""
        data = None if self.extended.isChecked() or len(self.startable_selection()) > 1 else self.selected()
        if data and data[1].state == "workspace" and not base:
            own = self.services.download_parent(data[0].episode_id)     # in the list already: the folder it uses
            where = own or where
        if not where:
            self.dl_label.setText("Download folder: not set. Choose one, or set the app's folder in Settings → Folders.")
            return
        entry, need = None, ""
        if self.extended.isChecked():
            pair = self.pair_selection()
            need = (f", the two parts need {sum((e.selected_bytes or 0) for e, _ in pair) / 1024 ** 3:.1f} GiB"
                    if pair else "")
        else:
            many = self.startable_selection()
            data = self.selected()
            if len(many) > 1:
                need = (f", the {len(many)} selected episodes need "
                        f"{sum((e.selected_bytes or 0) for e, _ in many) / 1024 ** 3:.1f} GiB")
            else:
                entry = data[0] if data else None
        n, kept = int(self.copies.currentData()), self.copies_touched or self._has_count
        choices = {self.copies.itemData(i) for i in range(self.copies.count())}

        def look() -> tuple[str, str, int | None]:
            probe = Path(where)
            while not probe.exists() and probe.parent != probe:
                probe = probe.parent
            try:
                free = f"{shutil.disk_usage(probe).free / 1024 ** 3:,.0f} GiB free there"
            except OSError:
                free = "free space unknown"
            return (free, *(self._need_text(entry, n, base, kept, choices) if entry is not None else (need, None)))

        def show(found: tuple[str, str, int | None]) -> None:
            if found[2] is not None and not self.copies_touched:
                self.copies.setCurrentIndex(self.copies.findData(found[2]))
            self.dl_label.setText(f"Download to: {where} ({kind}; {found[0]}{found[1]})")

        kind = ("this episode only" if base else "this episode's folder"
                if own and own != self.dl_default_path else "the app's folder")
        self._label.ask(look, show, lambda exc: LOG.warning("add an episode: %s could not be looked at: %r", where, exc))
        if self._label.busy:
            self.dl_label.setText(f"Download to: {where} ({kind}; asking the drive…)")

    def create_pair(self) -> None:
        if self.pair_problem():
            return
        chosen = self.pair_selection()
        existing: dict[str, str] = {}
        try:
            for e, _st in chosen:
                ep = self.services.existing_for_catalog(e)
                if ep is not None:
                    choice = self.ask_existing(ep)
                    if not choice:
                        return
                    existing[str(ep)] = choice
            first, _second = self.services.create_pair(chosen[0][0], chosen[1][0], actor=self.actor,
                                                       existing=existing, downloads_base=self.dl_base)
            self.apply_convert(first)                          # the other part follows: they are one file
        except FstkError as exc:
            QMessageBox.warning(self, "Cannot create the linked pair", str(exc))
            return
        self.chosen = first
        self.accept()

    def adopt_selection(self) -> None:
        data = self.selected()
        if not data or self.handed is None:
            return
        e, _ = data
        try:
            report = self.services.adopt(e.episode_id, source=self.handed.device, actor=self.actor)
        except FstkError as exc:
            QMessageBox.warning(self, "Cannot adopt", str(exc))
            return
        from fstk.workspace.shared import still_missing

        missing = still_missing(report["media"])
        if report["unmapped_tokens"]:
            QMessageBox.information(self, "Adopted — paths to check", "Paths this machine profile cannot place: "
                                    + ", ".join(report["unmapped_tokens"]))
        # the media the sender had and this machine lacks are brought over by the window (Episode › Bring the
        # media over), from the shared folder or a shared disk, each file checked
        self.bring_after = bool(missing)
        self.adopted_report = report                          # the window queues its remaining work
        self.chosen = e.episode_id
        self.accept()

    def from_local(self) -> None:
        from fstk.ui.localfolder import LocalFolderDialog

        start = str(self.services.profile.effective_downloads_root())
        dlg = LocalFolderDialog(start, self)
        if dlg.exec() and dlg.chosen:
            self.create_local(dlg.chosen)

    def ask_existing(self, ep) -> str:
        """The episode already has a project here: keep it or replace it ('' = cancel)."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(f"{ep} already has a project")
        box.setText(f"{ep} already has a project on this computer. What should happen to it?")
        box.setInformativeText(
            "Keep it: the project's work, approvals and settings stay, and it now reads its captures from what you "
            "chose (the folder or Archive item).\n\nReplace it: the old project record (manifest, jobs, approvals, logs) is deleted and a new "
            "one starts empty. Media files are not touched; use Remove episode… to delete those.")
        keep = box.addButton("Keep the project", QMessageBox.ButtonRole.AcceptRole)
        replace = box.addButton("Replace it", QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(keep)
        box.setEscapeButton(cancel)
        box.exec()
        clicked = box.clickedButton()
        return "inherit" if clicked is keep else "replace" if clicked is replace else ""

    def ask_name(self, folder: str, why: str = ""):
        """The folder's names do not say what is on it: the person names it (ADR 0015). None = cancelled."""
        from fstk.ui.namedialog import NameDialog

        dlg = NameDialog(folder, why=why, series=self.services.named_series(), parent=self)
        return dlg.name if dlg.exec() else None

    def create_local(self, folder: str) -> None:
        existing = "error"
        try:
            name = self.services.folder_identity(folder)
            if name is None:
                name = self.ask_name(folder)
                if name is None:
                    return
            ep = self.services.existing_for_local(folder, name)
            if ep is not None:
                existing = self.ask_existing(ep)
                if not existing:
                    return
        except (FstkError, ValueError) as exc:
            QMessageBox.warning(self, "Cannot use this folder", str(exc))
            return
        try:
            self.chosen = self.services.create_from_local(folder, actor=self.actor, existing=existing, name=name)
            self.apply_convert(self.chosen)
        except (FstkError, ValueError) as exc:
            QMessageBox.warning(self, "Cannot use this folder", str(exc))
            return
        self.accept()
