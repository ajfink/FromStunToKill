"""Episode › Disc setup › Pressing…: which pressing of the disc the episode uses, by language (ADR 0027).

One choice per language found among the captures (English, Japanese, …) and a table of the captures, where a language
the file name leaves out or gets wrong can be corrected.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHeaderView,
    QLabel,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from fstk.workspace import pressing

INTRO = ("The same episode was pressed on LaserDisc for more than one country. Those are different discs: they are cut "
         "to different lengths and cannot be combined, so the episode uses the captures of one of them. The picture, "
         "the LaserDisc sound and any subtitles on the disc itself come from the one you pick.")
LABELS = ("The finished file labels its LaserDisc sound as English either way: this app cannot tell which language is "
          "spoken on the disc.")


class PressingDialog(QDialog):
    def __init__(self, episode: str, view: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{episode} — pressing")
        self.resize(620, 520)
        self.view: dict = {}
        self.picked: str | None = None
        self.edits: dict[str, str] = {}
        layout = QVBoxLayout(self)
        intro = QLabel(INTRO)
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.choices = QVBoxLayout()
        self.group = QButtonGroup(self)
        layout.addLayout(self.choices)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Capture", "Made for", "On this computer"])
        self.table.setToolTip("The language is read from each capture's file name (JP: Japanese). A name that does not "
                              "say is taken as English. Correct it here if you know better.")
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.table, 1)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.set_view(view)

    def load(self, services, episode: str) -> None:
        """Read what is known in the background, then the Archive's own list when it was never read."""
        from fstk.ui.machines_view import load_async

        self._services, self._episode = services, episode
        load_async(lambda: services.pressing_view(episode), self._known, self)

    def _known(self, view: object) -> None:
        from fstk.ui.machines_view import load_async

        if not isinstance(view, dict):                   # the reading failed
            self.note.setText("The episode's captures could not be read.")
            self.note.setVisible(True)
            return
        ask = view["archive"] and not view["read"]
        self.set_view(view, reading=ask)
        if ask:
            services, episode = self._services, self._episode

            def read_archive():
                services.read_item_captures(episode)
                return services.pressing_view(episode)

            load_async(read_archive, self._from_archive, self)

    def _from_archive(self, view: object) -> None:
        self.set_view(view if isinstance(view, dict) else self.view)
        if not isinstance(view, dict):
            self.note.setText((self.note.text() + "\n\n" if self.note.text() else "")
                              + "The Internet Archive's list could not be read now; there may be more captures.")
            self.note.setVisible(True)

    def set_view(self, view: dict, *, reading: bool = False) -> None:
        """Show ``view`` (``Services.pressing_view``); called again when the Archive's own list has been read. What
        the person changed meanwhile stays."""
        self.view = view
        rows = view["captures"]
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            name = QTableWidgetItem(row["stem"])
            name.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.table.setItem(r, 0, name)
            box = QComboBox()
            for code, text in pressing.LANGUAGES.items():
                box.addItem(text + (" (name does not say)" if code == pressing.ENGLISH and not row["named"] else ""),
                            code)
            box.setCurrentIndex(box.findData(self.edits.get(row["stem"], row["language"])))
            box.currentIndexChanged.connect(lambda _i, b=box, s=row["stem"]: self._mark(s, str(b.currentData())))
            self.table.setCellWidget(r, 1, box)
            here = QTableWidgetItem("yes" if row["here"] else "no")
            here.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.table.setItem(r, 2, here)
        self.reading = reading
        self._show_choices()

    def _mark(self, stem: str, code: str) -> None:
        self.edits[stem] = code
        self._show_choices()

    def languages(self) -> dict[str, list[dict]]:
        found: dict[str, list[dict]] = {}
        for row in self.view["captures"]:
            found.setdefault(self.edits.get(row["stem"], row["language"]), []).append(row)
        return dict(sorted(found.items(), key=lambda kv: (kv[0] != pressing.ENGLISH, -len(kv[1]), kv[0])))

    def _show_choices(self) -> None:
        for b in self.group.buttons():
            self.group.removeButton(b)
            self.choices.removeWidget(b)
            b.deleteLater()
        found = self.languages()
        now = self.picked if self.picked in found else self.view["language"]
        if now not in found:
            now = next(iter(found), "")
        for code, rows in found.items():
            here = sum(1 for r in rows if r["here"])
            button = QRadioButton(f"{pressing.name_of(code)} — {len(rows)} "
                                  f"{'capture' if len(rows) == 1 else 'captures'}, {here} on this computer")
            button.setObjectName(f"pressing_{code}")
            button.setChecked(code == now)
            button.toggled.connect(lambda on, c=code: on and self._pick(c))
            self.group.addButton(button)
            self.choices.addWidget(button)
        self._say()

    def _pick(self, code: str) -> None:
        self.picked = code
        self._say()

    def chosen(self) -> str:
        found = self.languages()
        code = self.picked if self.picked in found else self.view["language"]
        return code if code in found else next(iter(found), pressing.ENGLISH)

    def marks(self) -> dict[str, str]:
        """Every correction: those made before and those made here (the service drops the ones a name already says)."""
        return {**(self.view.get("marks") or {}), **self.edits}

    def redo(self) -> bool:
        """The captures already listed for the episode are not the ones this choice uses."""
        return bool(self.view["used"]) and (self.view["redo"] or self.chosen() != self.view["language"]
                                            or bool(self.edits))

    def _say(self) -> None:
        lines = []
        if getattr(self, "reading", False):
            lines.append("Reading the full list of captures from the Internet Archive …")
        if not self.view["captures"]:
            lines.append("No captures are known yet.")
        name = pressing.name_of(self.chosen())
        self.ok.setText(f"Use the {name} pressing")
        self.ok.setEnabled(bool(self.view["captures"]))
        if self.redo():
            missing = self.view["archive"] and not all(r["here"] for r in self.languages().get(self.chosen(), []))
            lines.append("The episode is then prepared again from these captures"
                         + (", downloading the ones it needs" if missing else "")
                         + ". Captures already on this computer are kept.")
        if self.chosen() != pressing.ENGLISH:
            lines.append(LABELS)
        self.note.setText("\n\n".join(lines))
        self.note.setVisible(bool(lines))
