"""Every text color can be read on every theme (Linux Mint 2026-12-22: Settings' help text was near-white on white).

The themes are the window, list, text, "mid" and tooltip colors the three systems give Qt, light and dark."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QLabel,
    QListWidget,
    QTableWidget,
    QToolTip,
    QTreeWidget,
    QWidget,
)

from fstk.ui import colours, theme

from .test_ui import services  # noqa: F401

R = QPalette.ColorRole
#: window, base, text, mid, placeholder, tooltip background, tooltip text
THEMES = {
    "windows light": ("#f3f3f3", "#ffffff", "#000000", "#a0a0a0", "#808080", "#ffffff", "#000000"),
    "windows dark": ("#202020", "#2d2d2d", "#ffffff", "#0f0f0f", "#a0a0a0", "#2b2b2b", "#ffffff"),
    "mac light": ("#ececec", "#ffffff", "#262626", "#a9a9a9", "#8c8c8c", "#f6f6f6", "#262626"),
    "mac dark": ("#323232", "#1e1e1e", "#dddddd", "#242424", "#9a9a9a", "#3a3a3a", "#dddddd"),
    "mint light": ("#fafafa", "#ffffff", "#303030", "#f7f7f7", "#8a8a8a", "#303030", "#ffffff"),
    "mint dark": ("#2e2e33", "#222226", "#dadada", "#2b2b30", "#9a9a9a", "#202023", "#ffffff"),
}


@pytest.fixture(params=list(THEMES))
def themed(request, qtbot):
    app = QApplication.instance()
    before, style, tip = app.palette(), app.styleSheet(), QToolTip.palette()
    window, base, text, mid, hint, tip_back, tip_text = THEMES[request.param]
    pal = QPalette(QColor(window))
    for role, c in ((R.Window, window), (R.Base, base), (R.AlternateBase, base), (R.Text, text), (R.WindowText, text),
                    (R.ButtonText, text), (R.Button, window), (R.Mid, mid), (R.PlaceholderText, hint),
                    (R.ToolTipBase, tip_back), (R.ToolTipText, tip_text)):
        pal.setColor(role, QColor(c))
    app.setProperty("fstk_theme", None)
    app.setStyleSheet("")
    app.setPalette(pal)
    QToolTip.setPalette(pal)
    theme.apply(app)
    yield request.param
    app.setProperty("fstk_theme", None)
    app.setStyleSheet(style)
    app.setPalette(before)
    QToolTip.setPalette(tip)


def unreadable(root: QWidget) -> list[str]:
    """Labels and list items of ``root`` whose text does not stand out from what is behind it."""
    pal = QApplication.instance().palette()
    backs = [pal.color(R.Window), pal.color(R.Base)]
    bad = []

    def check(c: QColor, what: str, least: float = colours.MIN_CONTRAST) -> None:
        worst = min(colours.contrast(c, b) for b in backs)
        if worst < least - 0.05:
            bad.append(f"{type(root).__name__}: {c.name()} ({worst:.1f}) {what[:60]!r}")

    for lab in root.findChildren(QLabel):
        if lab.parent() is not None and lab.parent().objectName() == "banner":
            continue                                       # white on its own colored background
        lab.ensurePolished()
        if lab.text() and lab.isEnabled():
            check(lab.palette().color(lab.foregroundRole()), lab.text())
        if "background:" not in lab.text():
            for c in re.findall(r"(?<![-\w])color:\s*(#[0-9a-fA-F]{6}|[a-z]+)", lab.text()):
                check(QColor(c), lab.text())
    for view in root.findChildren(QTreeWidget):
        def walk(item, view=view):
            for col in range(view.columnCount()):
                brush = item.foreground(col)
                if item.text(col) and brush.style().value:
                    check(brush.color(), item.text(col))
            for i in range(item.childCount()):
                walk(item.child(i))
        walk(view.invisibleRootItem())
    for view in root.findChildren(QTableWidget):
        for r in range(view.rowCount()):
            for col in range(view.columnCount()):
                item = view.item(r, col)
                if item is not None and item.text() and item.foreground().style().value:
                    check(item.foreground().color(), item.text())
    for view in root.findChildren(QListWidget):
        for r in range(view.count()):
            if view.item(r).foreground().style().value:
                check(view.item(r).foreground().color(), view.item(r).text())
    return bad


def test_every_window_can_be_read_on_every_theme(themed, services, qtbot):  # noqa: F811
    from fstk.ui.app import MainWindow
    from fstk.ui.guide import WelcomePanel
    from fstk.ui.picker import EpisodePicker
    from fstk.ui.remove import RemoveDialog
    from fstk.ui.settings import SettingsDialog

    windows: list[QWidget] = []
    picker = EpisodePicker(services, actor="op")
    picker.search.setText("DS9 S01E20")
    windows.append(picker)
    main = MainWindow(services, actor="op")
    ep = str(services.episodes()[0])
    main.select_episode(ep)
    windows.append(RemoveDialog(services, ep))
    windows += [main, SettingsDialog(services), WelcomePanel()]
    bad = []
    for w in windows:
        qtbot.addWidget(w)
        bad += unreadable(w)
        if isinstance(w, QDialog):
            w.close()
    assert not bad, f"{themed}:\n" + "\n".join(sorted(set(bad)))


def test_the_fixed_colors_and_the_tooltips_stand_out(themed):
    pal = QApplication.instance().palette()
    fixed = {c for pair in colours.TONES.values() for c in pair}
    for f in Path(colours.__file__).parent.glob("*.py"):
        fixed |= set(re.findall(r"#[0-9a-fA-F]{6}", f.read_text(encoding="utf-8")))
    for c in fixed:
        got = colours.readable(c)
        assert min(colours.contrast(got, pal.color(r)) for r in (R.Window, R.Base)) >= 4.5, (themed, c, got.name())
        assert colours.contrast(colours.readable(c, tooltip=True), QToolTip.palette().color(R.ToolTipBase)) >= 4.5
    assert colours.contrast(QColor("white"), QColor(theme.SLATE_DEEP)) >= 4.5      # the highlighted menu item


def test_text_never_takes_a_fixed_or_a_theme_role_color_directly():
    """A new label must use ``readable`` or ``quiet_css``. White is allowed: it is used on the app's own backgrounds."""
    bad = []
    for f in sorted(Path(colours.__file__).parent.glob("*.py")):
        if f.name in ("colours.py", "theme.py"):
            continue
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"(?<![-\w])color:\s*(gray|grey|palette\(|#[0-9a-fA-F]{3,6})", line) or \
                    re.search(r"setForeground\((?:\d+, |\w+, )?(?:QBrush\()?QColor\((?!\"white\")", line):
                bad.append(f"{f.name}:{n}: {line.strip()[:110]}")
    assert not bad, "\n".join(bad)
