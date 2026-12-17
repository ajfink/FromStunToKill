"""Use more copies… (ADR 0021): raise an episode's copy count after its download.

Each choice shows what that episode's own copies predict (from their sidecars) and how much more it downloads. The
number can only go up: the copies already here are kept, the next best are added, and the stack and everything after
it are made again.
"""
from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QVBoxLayout

from fstk.workspace import copies


def choices(status: dict) -> list[tuple[int, str]]:
    """(count, text) for every count above the episode's current one, up to the copies its item has."""
    current = int(status.get("current") or status.get("minimum") or 1)
    top = int(status.get("in_item") or copies.MAX_COPIES)
    by_n = {row["n"]: row for row in status.get("curve") or []}
    now = by_n.get(current, {}).get("noise")
    out = []
    for n in range(current + 1, min(top, copies.MAX_COPIES) + 1):
        row = by_n.get(n)
        bits = [f"{n} captures"]
        if row and row.get("noise") is not None:
            bits.append(f"noise {row['noise']:.2f}" + (f" (now {now:.2f})" if now is not None else ""))
            added = [lab for lab in row["labels"] if lab not in (status.get("chosen") or [])]
            if added:
                bits.append("adds " + ", ".join(added))
        bits.append(f"about +{(n - current) * copies.GB_PER_COPY} GB")
        if n == top and status.get("in_item"):
            bits.append("all")
        out.append((n, " · ".join(bits)))
    return out


class CopiesDialog(QDialog):
    def __init__(self, episode: str, status: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{episode} — use more captures")
        self.status = status
        layout = QVBoxLayout(self)
        current = int(status.get("current") or status.get("minimum") or 1)
        item = status.get("in_item")
        intro = QLabel(f"{episode} uses {current} {'capture' if current == 1 else 'captures'}"
                       + (f" of the {item} its Archive item has." if item else ".")
                       + " Raising the number downloads the next best captures (ranked from their sidecars), then the "
                         "stack and every step after it run again. The captures already here are kept; the number "
                         "cannot be lowered.")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        form = QFormLayout()
        self.count = QComboBox()
        self.count.setObjectName("copies_count")
        for n, text in choices(status):
            self.count.addItem(text, n)
        self.count.setToolTip(copies.tooltip())
        form.addRow("Use:", self.count)
        layout.addLayout(form)
        if not status.get("curve"):
            note = QLabel("No prediction yet: the captures' sidecars have not all been read. They are downloaded first "
                          "when you continue, and the best captures are then chosen from them.")
            note.setWordWrap(True)
            layout.addWidget(note)
        if not self.count.count():
            layout.addWidget(QLabel("Every capture of this episode is already in use."))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setText("Download and restack")
        ok.setToolTip("Record the new number and start this episode's intake: the extra captures are downloaded, then "
                      "the stack is made again from all of them. Run the delivery afterwards for a new result.")
        ok.setEnabled(self.count.count() > 0)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def chosen(self) -> int | None:
        return int(self.count.currentData()) if self.count.count() else None
