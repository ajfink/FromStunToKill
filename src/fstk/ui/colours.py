"""Status colors that follow the system palette (light, dark and high-contrast themes).

One place for the colors the app uses to say how a step or a review stands. On a dark window background the light
variant is used so the text stays readable; under a high-contrast theme the palette's own text color wins.
"""
from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QToolTip

MIN_CONTRAST = 4.5                             # WCAG AA for normal text

#: tone → (on a light background, on a dark background)
TONES: dict[str, tuple[str, str]] = {
    "good": ("#2e7d32", "#81c784"),
    "bad": ("#c62828", "#ef9a9a"),
    "warn": ("#e65100", "#ffb74d"),
    "info": ("#513037", "#a2afdb"),             # DS9 plum / periwinkle (fstk.ui.theme)
    "busy": ("#5a6385", "#a2afdb"),             # DS9 slate, darkened for text on white
    "quiet": ("#54585b", "#bdbdbd"),            # DS9 gray
}
#: step status → tone
STATUS_TONE: dict[str, str] = {
    "passed": "good", "failed": "bad", "blocked": "warn", "awaiting-review": "info", "running": "busy",
    "stale": "warn", "interrupted": "warn", "cancelled": "quiet", "not-started": "quiet", "pending": "quiet",
}


def dark_theme() -> bool:
    app = QApplication.instance()
    if app is None:
        return False
    return app.palette().color(QPalette.ColorRole.Window).lightness() < 128


def tone(name: str) -> QColor:
    light, dark = TONES.get(name, TONES["quiet"])
    return readable(dark if dark_theme() else light)


def status_colour(status: str) -> QColor:
    return tone(STATUS_TONE.get(status, "quiet"))


def _luminance(c: QColor) -> float:
    def part(v: float) -> float:
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    return 0.2126 * part(c.redF()) + 0.7152 * part(c.greenF()) + 0.0722 * part(c.blueF())


def contrast(a: QColor, b: QColor) -> float:
    """WCAG contrast ratio, 1 (the same) to 21 (black on white)."""
    x, y = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def readable(colour: str | QColor, *, tooltip: bool = False) -> QColor:
    """``colour`` as text on this computer's theme: the same hue, made darker or lighter until it stands out by
    ``MIN_CONTRAST`` from the window and list backgrounds (or a tooltip's, which some themes draw dark in a light
    theme). Every fixed text color goes through here. Never use a palette role such as ``palette(mid)`` for text:
    themes give those any value (Linux Mint 2026-12-22: near-white on white)."""
    c = QColor(colour)
    app = QApplication.instance()
    if app is None:
        return c
    if tooltip:
        backs = [QToolTip.palette().color(QPalette.ColorRole.ToolTipBase)]
    else:
        backs = [app.palette().color(r) for r in (QPalette.ColorRole.Window, QPalette.ColorRole.Base)]
    lighter = sum(_luminance(b) for b in backs) / len(backs) < 0.18
    h, s, light, _a = c.getHslF()
    while min(contrast(c, b) for b in backs) < MIN_CONTRAST and 0.0 < light < 1.0:
        light = min(1.0, light + 0.02) if lighter else max(0.0, light - 0.02)
        c = QColor.fromHslF(max(h, 0.0), s, light)
    return c


def quiet_css() -> str:
    """CSS color for secondary text (hints, explanations), readable in both themes."""
    return tone("quiet").name()
