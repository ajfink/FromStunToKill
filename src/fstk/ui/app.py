"""FromStunToKill desktop app (PySide6). First shell over ``fstk.ui.services``.

Layout (UI clean-up 2026-11-25, see the project's UI-ASSESSMENT)
  menus  – File (settings, notifications), Episode (find, DVD, reviews, hand off, remove), Run, Help (log, bundle)
  left   – episodes, each with its title and where it stands (needs you, a step failed, running, delivered)
  center – the title with the one Run button (offers intake or delivery, whichever is next) and the notifications
           bell; a banner saying what needs doing next, with buttons that do it; tabs: Progress (headline, overall
           bar with Pause/Cancel, run picker, steps), Reviews (everything waiting for a person), Queue, Details
           (the manifest, grouped and searchable)
  bottom – the latest log line; the full log opens on demand or when something goes wrong

Plans run on a worker ``QThread`` and stream engine events back through a signal; the GUI
thread never blocks on media work. Review decisions require a non-empty note and are bound
to exactly the evidence files listed for the step.

Review windows (``fstk.ui.reviews``): EFM capture choice with A/B audition, and the delivery QC review.
"""
from __future__ import annotations

import contextlib
import getpass
import html
import logging
import os
import socket
import sys
import threading
import time
from pathlib import Path
from typing import ClassVar

from PySide6.QtCore import QObject, QProcess, Qt, QThread, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSystemTrayIcon,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from fstk.core.errors import FstkError
from fstk.core.identity import EpisodeId
from fstk.media import convert470m
from fstk.ui.auto_share import AutoShare
from fstk.ui.background import Lane
from fstk.ui.colours import quiet_css, tone
from fstk.ui.details import DetailsPanel
from fstk.ui.handoff_cancel import HandoffCancel
from fstk.ui.progress_panel import ProgressPanel
from fstk.ui.services import Services
from fstk.ui.step_help import plain, step_name
from fstk.workflow.progress import STATUS_WORDS, ProgressTracker, worst_first

LOG = logging.getLogger("fstk.ui")


def code_stamp(root: Path | None = None) -> tuple[int, int]:
    """(file count, newest change) of the app's Python files, to notice an update made while it runs. ``root``: the
    ``src/fstk`` folder to look at (default this app's own; a local copy watches its source's)."""
    root = root or Path(__file__).resolve().parent.parent
    newest, count = 0, 0
    try:
        for f in root.rglob("*.py"):
            count += 1
            newest = max(newest, f.stat().st_mtime_ns)
    except OSError:
        pass
    return count, newest


def preflight_new_copy(timeout: float = 180.0) -> str:
    """Start the app's code in the folder as a new copy would, without opening a window: "" when it imports, else
    why not. A restart onto a sync still being written started a copy that died before it could log anything,
    and the app was simply gone (Mac 2026-12-02/03: three times, each while an update was being copied in)."""
    import subprocess

    from fstk.install.localcopy import watched_root
    from fstk.tools.process import hidden

    src = watched_root() / "src"                       # a local copy: the source's code is what a restart copies in
    code = "import sys; sys.path.insert(0, sys.argv[1]); import fstk.ui.app"
    try:
        r = subprocess.run([sys.executable, "-c", code, str(src)], stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, errors="replace", timeout=timeout, env={**os.environ, "QT_QPA_PLATFORM":
                                                                            "offscreen"}, **hidden())
    except subprocess.TimeoutExpired:
        return f"loading it took longer than {timeout:.0f} s"
    except OSError as exc:
        return f"could not start Python: {exc}"
    if r.returncode == 0:
        return ""
    lines = [ln for ln in (r.stderr or "").strip().splitlines() if ln.strip()]
    return (lines[-1] if lines else f"exit code {r.returncode}")[:300]


def launch_new_copy() -> int:
    """macOS/Linux: start this app again in a session of its own; what it prints before its own log is set up goes
    to fstk-restart.log in the log folder (debug bundles carry it). Returns its pid."""
    import subprocess
    from datetime import datetime

    from fstk.core.applog import log_dir
    from fstk.tools.process import hidden

    path = log_dir() / "fstk-restart.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    args = restart_command()
    with open(path, "a", encoding="utf-8") as fh:
        when = datetime.now().astimezone().isoformat(timespec="seconds")
        fh.write(f"\n--- restart {when} from pid {os.getpid()}: {args}\n")
        fh.flush()
        child = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=fh,
                                 stderr=subprocess.STDOUT, start_new_session=True, close_fds=True, **hidden())
    return child.pid


#: the Reviews tab is about the episode on screen; others are named above this
NOTHING_HERE = "Nothing in this episode is waiting for you."


def transfer_route(how: str, result: dict) -> str:
    """The route a finished hand-off copy took (``fstk.core.rate.ROUTES``), or "" (read off a disk both reach)."""
    from fstk.core.rate import DIRECT, FROM_SHARE, TO_SHARE

    if how == "send":
        return TO_SHARE
    ways = " ".join(str(r.get("how") or "") for r in result.get("media") or [])
    return DIRECT if "over the network" in ways else FROM_SHARE if "through the shared folder" in ways else ""


def media_clock() -> float:
    """The clock a hand-off's transfer rate is measured with (replaced in tests)."""
    import time

    return time.monotonic()


def restart_command() -> list[str]:
    """How a restart starts the app again: the same way this copy started, except that it goes through the launcher
    when the app runs from a local copy (the launcher refreshes it from the app folder first) or the local-copy
    setting is on (CP208, Mac 2026-12-12: the setting was on from 11:21, but every restart started the app from the
    share again, so the share dropping out still broke it; the launcher makes the copy and starts that)."""
    from fstk.install.localcopy import enabled, launcher, readable, source_root

    # the app folder's own launcher when it can be read, so a fix to the launcher applies at the next restart (Mac
    # 2026-12-13: the copy's own launcher could not refresh the copy, and it was the one that kept being used)
    source = source_root()
    with contextlib.suppress(OSError):
        if source is not None and readable(source) and (source / "tools" / "fstk_launch.py").is_file():
            return [sys.executable, str(source / "tools" / "fstk_launch.py")]
    try:
        through_launcher = (source is not None or enabled()) and launcher().is_file()
    except OSError:                                          # the app folder cannot be read just now
        through_launcher = False
    if through_launcher:
        return [sys.executable, str(launcher())]
    return [sys.executable, *sys.argv]


def _report_ui_error(exc_type, exc, tb) -> None:
    """An error in a button or window: tell the person instead of nothing happening (it is also logged)."""
    if _report_ui_error.busy or QApplication.instance() is None:
        return
    _report_ui_error.busy = True
    try:
        updated = code_stamp() != _report_ui_error.stamp
        hint = ("\n\nThe app's files were updated while it was open, so old and new parts are mixed. Quit and start "
                "it again." if updated else "\n\nThe details are in the log (Open logs); Save debug bundle… collects "
                "them for a bug report.")
        QMessageBox.critical(None, "Something went wrong", f"{exc_type.__name__}: {exc}{hint}")
    finally:
        _report_ui_error.busy = False


_report_ui_error.busy = False
_report_ui_error.stamp = (0, 0)


class PlanWorker(QObject):
    event = Signal(dict)
    finished = Signal(dict)
    failed = Signal(str)

    def __init__(self, services: Services, plan_path: str, actor: str):
        super().__init__()
        self.services, self.plan_path, self.actor = services, plan_path, actor
        self.engine = None

    @Slot()
    def run(self) -> None:
        try:
            _engine, state = self.services.run_plan(self.plan_path, actor=self.actor, events=self.event.emit,
                                                   on_engine=lambda e: setattr(self, "engine", e))
            self.finished.emit(state)
        except FstkError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # surface anything unexpected instead of dying silently
            self.failed.emit(f"internal error: {exc!r}")


class CatalogRefreshWorker(QObject):
    """Owner decision: re-check the Archive catalog when the snapshot is more than 30 days old.

    A plain daemon thread, not a QThread: a request to a slow Archive cannot be cut short, a QThread still in one
    when the app ends makes Qt abort ("QThread: Destroyed while thread is still running", O29), and waiting for it
    would hold up closing."""

    done = Signal(str)
    failed = Signal(str)

    def __init__(self, services: Services):
        super().__init__()
        self.services = services
        self.cancel = threading.Event()
        import fstk.build as _build

        _build.SHOW_COMMIT = bool(services.app_prefs().get("developer_mode"))

    def start(self) -> None:
        threading.Thread(target=self.run, name="catalog-refresh", daemon=True).start()

    def run(self) -> None:
        try:
            path = self.services.refresh_catalog(self.cancel) if self.services.catalog_status()["stale"] else ""
        except Exception as exc:  # offline etc.: the existing snapshot stays in use
            if not self.cancel.is_set():
                self.failed.emit(str(exc))
            return
        if not self.cancel.is_set():
            self.done.emit(path)


class CallWorker(QObject):
    """Runs one service call off the GUI thread (the opening pack's DVD decode takes about a minute)."""

    done = Signal(object)
    failed = Signal(str)

    def __init__(self, call):
        super().__init__()
        self.call = call

    @Slot()
    def run(self) -> None:
        try:
            self.done.emit(self.call())
        except FstkError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # surface anything unexpected instead of dying silently
            self.failed.emit(f"internal error: {exc!r}")


class BundleWorker(QObject):
    """Build a diagnostic archive without blocking the GUI thread."""

    done = Signal(dict)
    failed = Signal(str)

    def __init__(self, profile, path: str, episodes: list[str] | None):
        super().__init__()
        self.profile, self.path, self.episodes = profile, path, episodes

    @Slot()
    def run(self) -> None:
        try:
            from fstk.diagnostics import build_bundle

            self.done.emit(build_bundle(self.profile, self.path, episodes=self.episodes))
        except Exception as exc:
            LOG.exception("debug bundle failed")
            self.failed.emit(str(exc))


class Banner(QFrame):
    """The one place that says what needs doing next, with buttons that do it (and what just happened)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.label = QLabel("")
        self.label.setWordWrap(True)
        self.label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.buttons = QHBoxLayout()
        self.buttons.setSpacing(6)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 6, 6, 6)
        lay.addWidget(self.label, 1)
        lay.addLayout(self.buttons)
        self.close_button = QToolButton()
        self.close_button.setText("✕")
        self.close_button.setAutoRaise(True)
        self.close_button.setToolTip("Hide this message")
        self.close_button.clicked.connect(self._hide_by_hand)
        lay.addWidget(self.close_button)
        self.kind = ""                                  # "needs" (what to do next) or "event" (what just happened)
        self.closed_app_notice = False                  # the person closed an app notice: it is not put back
        self.closed_text = ""                           # the message the person closed last
        self.setObjectName("banner")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setVisible(False)

    def text(self) -> str:
        return self.label.text()

    def _hide_by_hand(self) -> None:
        if self.kind == "app":
            self.closed_app_notice = True
        self.closed_text = self.label.text()
        self.setVisible(False)

    def show_message(self, text: str, tone: str, actions=(), kind: str = "event") -> None:
        from fstk.ui.visual import tone_colour

        actions = list(actions)
        shown = [self.buttons.itemAt(i).widget() for i in range(self.buttons.count())]
        same = [w.text() for w in shown if w is not None] == [label for label, _slot in actions]
        while not same and self.buttons.count():
            w = self.buttons.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self.slots = [slot for _label, slot in actions]
        self.label.setText(text)
        self.kind = kind
        self.setStyleSheet(f"#banner {{ background: {tone_colour(tone)}; border-radius: 4px; }} "
                           "#banner QLabel { color: white; font-weight: 600; background: transparent; } "
                           "#banner QToolButton { color: white; }")
        # the figures of a copy change every two seconds: its buttons stay, or a click between press and release is lost
        for n, (label, _slot) in enumerate([] if same else actions):
            b = QPushButton(label)
            # clicked(bool) would hand ``checked`` (False) to the slot, replacing a lambda's bound default:
            # "Restart from here" restarted step False (2026-12-02). Call each action with no arguments.
            b.clicked.connect(lambda _checked=False, n=n: self.slots[n]())
            self.buttons.addWidget(b)
        self.setVisible(bool(text))


#: the parts behind the buttons most often clicked first
LOAD_FIRST = ("fstk.ui.settings", "fstk.ui.picker", "fstk.ui.machines_view", "fstk.ui.dvd", "fstk.ui.remove")
SPACE_LOOK_MS = 60_000      # how often work stopped for disk space is compared with the drive
ANSWER_S = 15.0             # a computer that is reached directly has a hand-off long before this
DOORBELL_MS = 2000          # how often the doorbells addressed to this machine are looked at
RECEIPT_RETRY_S = 300       # a hand-off's "received" note not given yet is tried again this often (2026-12-12)


def _in_brief(issue: str, room: int = 420) -> str:
    """Why a step stopped, for the banner. What to do about it often comes last, and it was cut off after 160 characters
    ("… cannot be joined without re-encoding. Run the", owner 2026-12-30): whole when it can be, else whole sentences."""
    text = plain(issue).split("; see ")[0]
    if len(text) <= room:
        return text
    at = text.rfind(". ", room // 2, room)
    return (text[:at + 1] if at > 0 else text[:text.rfind(" ", 0, room)]) + " …"


def _takes_the_other_size(episode: str, issue: str) -> bool:
    """The join stopped because the parts' pictures differ in size, and this part is the one to finish again. (A join that
    stopped before CP351 said "were cropped differently" and named the other part.)"""
    from fstk.stages.pairjoin import SIZES_DIFFER

    return (SIZES_DIFFER in issue and f"again on {episode}:" in issue) or "two parts were cropped differently" in issue


def _is_film(episode: str) -> bool:
    """A film or other one-off program (``FILM:…``, ADR 0015), not a series episode."""
    return str(episode).upper().startswith("FILM:")


class MainWindow(QMainWindow):
    link_news = Signal(str, object)                          # (computer, files): its app says these changed there
    files_answered = Signal()                                # a slow drive answered with something new (``ui.seen``)
    overtaken_left = Signal(str)                   # an old waiting run of this episode has left the queue

    def __init__(self, services: Services, *, actor: str | None = None):
        super().__init__()
        from fstk.ui import theme

        theme.apply()
        self.services = services
        self.actor = actor or str((services.profile.ui or {}).get("operator") or "").strip() \
            or f"{getpass.getuser()}@{socket.gethostname()}"
        self.thread: QThread | None = None
        self.worker: PlanWorker | None = None
        self.setWindowTitle(self.idle_title())
        self.resize(*self.default_size())
        self.catalog_worker: CatalogRefreshWorker | None = None
        self._closed = False
        self.bundle_thread: QThread | None = None
        self.bundle_worker: BundleWorker | None = None
        self._picked_job: str | None = None             # a run chosen in the run picker (None: the latest)
        QTimer.singleShot(1500, self.check_catalog_age)

        # ---- episode list (left): title and where each episode stands
        self.episodes = QListWidget()
        self.episodes.setObjectName("episodeList")
        self.episodes.currentItemChanged.connect(lambda cur, _prev: self.show_episode(self._canonical(cur)))
        self.episodes.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.episodes.customContextMenuRequested.connect(self._episode_menu)
        self.episodes.setSpacing(1)

        # ---- header: title, the one Run button, notifications
        self.title = QLabel("No episode selected")
        self.title.setObjectName("episodeTitle")
        self.title.setWordWrap(True)
        self.override_flag = QPushButton()
        self.override_flag.setFlat(True)
        self.override_flag.setStyleSheet(f"text-align: left; color: {tone('warn').name()}; font-weight: 600;")
        self.override_flag.setCursor(Qt.CursorShape.PointingHandCursor)
        self.override_flag.clicked.connect(self.open_settings)
        self.override_flag.setVisible(False)
        self._build_actions()
        self.run_menu = QMenu(self)
        self.run_menu.setSeparatorsCollapsible(True)
        for a in (self.intake_button, self.deliver_button, self.no_dvd_run_action):
            self.run_menu.addAction(a)
        self.run_menu.addSeparator()
        self.run_menu.addAction(self.run_button)
        self.main_run = QToolButton()
        self.main_run.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.main_run.setMenu(self.run_menu)
        self.main_run.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.main_run.setObjectName("primary")
        self.main_run.setDefaultAction(self.deliver_button)
        self.notify_bell = QToolButton()
        self.notify_bell.setDefaultAction(self.notify_button)
        self.notify_bell.setAutoRaise(True)
        self.notify_button.toggled.connect(self._bell)
        self._bell(self.notify_button.isChecked())

        # ---- the Reviews tab: one front door for everything waiting for a person
        from fstk.ui.visual import DetailsToggle, SectionToggle, SpotViewer, TimelineBar

        self.reviews = QListWidget()                   # only shown when more than one review waits (CP273)
        self.reviews.currentRowChanged.connect(self.show_review)
        self.review_headline = QLabel("")
        self.review_headline.setWordWrap(True)
        self.review_headline.setTextFormat(Qt.TextFormat.RichText)
        self.review_how = QLabel("")
        self.review_how.setWordWrap(True)
        self.review_how.setTextFormat(Qt.TextFormat.RichText)
        # open the first time each kind of review is shown, folded after that (remembered; owner 2026-12-21)
        self.review_how_toggle = SectionToggle(self.review_how, "What to look for")
        self.review_how_toggle.setToolTip("The steps for this kind of review. Open the first time; folded after.")
        self.review_timeline = TimelineBar()
        self.review_timeline.tick_clicked.connect(lambda key: self.review_spots.show_spot(int(key)))
        self.review_spots = SpotViewer(pane_options={
            "load": lambda: self.services.app_prefs().get("pane_sizes") or {},
            "save": self._remember_panes,
        })
        self.review_spots.spot_changed.connect(self.review_timeline.select_tick)
        self.review_detail = QPlainTextEdit()
        self.review_detail.setReadOnly(True)
        self.review_details_toggle = DetailsToggle(self.review_detail, "the numbers")
        self.review_image = QLabel("")
        self.review_image.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.review_scroll = QScrollArea()
        self.review_scroll.setWidget(self.review_image)
        self.review_scroll.setWidgetResizable(False)
        self.review_scroll.setVisible(False)
        self.open_evidence = QPushButton("Open files")
        self.open_evidence.clicked.connect(self.open_selected_evidence)
        self.approve = QPushButton("Approve…")
        self.reject = QPushButton("Reject…")
        self.approve.setStyleSheet("font-weight: 600;")
        self.approve.clicked.connect(lambda: self.decide("APPROVED"))
        self.reject.clicked.connect(lambda: self.decide("REJECTED"))
        self.review_empty = QLabel(NOTHING_HERE)
        self.review_empty.setStyleSheet("font-size: 14px;")
        self.review_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # what was decided before, by whom and why (UI plan #16; replaces the "Also: …" links, which looked like
        # tasks). The two review windows stay in Episode › Reviews.
        self.review_history = QListWidget()
        self.review_history.setObjectName("review_history")
        self.review_history.setToolTip("Every decision recorded for this episode, newest first. Double-click one to "
                                       "read its note in full or open its window again.")
        self.review_history.itemDoubleClicked.connect(self._open_decision)
        self.review_other = QWidget()
        ho = QVBoxLayout(self.review_other)
        ho.setContentsMargins(0, 0, 0, 0)
        # one line until opened: an empty list took 130 px from the picture on the Flex (owner 2026-12-21)
        self.review_history_toggle = SectionToggle(self.review_history, "Earlier decisions")
        self.review_history_toggle.setToolTip("Every decision recorded for this episode, newest first.")
        self.review_history.setMaximumHeight(8 * self.fontMetrics().height() + 12)
        ho.addWidget(self.review_history_toggle)
        ho.addWidget(self.review_history)
        review_buttons = QHBoxLayout()
        review_buttons.addWidget(self.review_details_toggle)
        review_buttons.addStretch(1)
        for b in (self.open_evidence, self.reject, self.approve):
            review_buttons.addWidget(b)
        self.review_controls = QWidget()
        rc = QVBoxLayout(self.review_controls)
        rc.setContentsMargins(0, 0, 0, 0)
        from fstk.ui.panes import splitter

        middle = QWidget()                                # what the review shows
        ml = QVBoxLayout(middle)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.addWidget(self.review_headline)
        ml.addWidget(self.review_how_toggle)              # what to look for, before the pictures (UI plan #9)
        ml.addWidget(self.review_how)
        ml.addWidget(self.review_timeline)
        ml.addWidget(self.review_spots, 5)
        ml.addWidget(self.review_scroll, 5)
        self.review_split = splitter(
            Qt.Orientation.Vertical, [self.reviews, middle, self.review_detail], name="reviews",
            sizes=[80, 500, 130], stretch=[0, 5, 1], min_px=50,
            load=lambda: self.services.app_prefs().get("pane_sizes") or {},
            save=lambda sizes: self._remember_panes(sizes))
        middle.setMinimumHeight(0)                        # its layout's own minimum: nothing in it is cut off
        rc.addWidget(self.review_split, 1)
        rc.addLayout(review_buttons)
        review_page = QWidget()
        rl = QVBoxLayout(review_page)
        # the page shows one episode; what waits in the others is named above it (deep analysis 3, U3)
        self.review_elsewhere = QLabel("")
        self.review_elsewhere.setObjectName("review_elsewhere")
        self.review_elsewhere.setWordWrap(True)
        self.review_elsewhere.setTextFormat(Qt.TextFormat.RichText)
        self.review_elsewhere.setToolTip("Reviews of the other episodes on this computer. Click one to go to it.")
        self.review_elsewhere.linkActivated.connect(self._open_review_elsewhere)
        self.review_elsewhere.setVisible(False)
        self._elsewhere: list[dict] = []
        self._elsewhere_busy = False
        rl.addWidget(self.review_elsewhere)
        rl.addWidget(self.review_empty, 1)
        rl.addWidget(self.review_controls, 1)            # the review takes every pixel the folded history leaves
        rl.addWidget(self.review_other, 0)
        self.review_page = review_page

        self.banner = Banner()
        self._queued_plans: list[str] = []
        self._running_plan: str | None = None
        self.progress_panel = ProgressPanel()
        self.progress_panel.update_pause = self.update_pause
        self.progress_panel.final_file_source = lambda: self.services.final_file(self.episode) if self.episode else None
        self.progress_panel.earlier_source = getattr(self.services, "earlier_steps", None)
        self.progress_panel.reveal_file.connect(lambda p: self.reveal_file(Path(p)))
        self.progress_panel.space_refresh.connect(self.recheck_space)
        self.progress_panel.pack_save.connect(self.save_opening_pack)
        self.progress_panel.more_copies.connect(self.use_more_copies)
        self.apply_developer_mode(bool(self.services.app_prefs().get("developer_mode")))
        self.progress_panel.delete_captures.connect(self.ask_release_captures)
        self.progress_panel.restart_from.connect(self.restart_step)
        self.progress_panel.open_step_log.connect(self.open_step_log)
        self.progress_panel.open_step_report.connect(self.open_step_report)
        self.progress_panel.pause_clicked.connect(self.toggle_pause)
        self.progress_panel.cancel_clicked.connect(self.cancel_run)
        self.progress_panel.run_chosen.connect(self.choose_run)
        self.pause_button = self.progress_panel.pause_button
        self.cancel_button = self.progress_panel.cancel_button
        self.pack_thread: QThread | None = None
        self.progress_panel.set_column_widths(self.services.app_prefs().get("progress_columns"))
        self.progress_panel.columns_resized.connect(self._remember_progress_columns)
        self.tracker: ProgressTracker | None = None
        self.details = DetailsPanel()
        self.values = self.details
        self.tabs = QTabWidget()
        self.tabs.addTab(self.progress_panel, "Progress")
        self.tabs.addTab(review_page, "Reviews")
        from fstk.ui.queue_panel import QueuePanel

        self.queue_runner = services.queue_runner(actor=self.actor)
        self.auto_share = AutoShare(self)
        self.handoff_cancel = HandoffCancel(self)
        self.queue_runner.leave_after, self.queue_runner.share_gate = self.auto_share.decide, self.auto_share.gate
        self.queue_panel = QueuePanel(self.queue_runner, current_episode=lambda: self.episode,
                                      episodes=lambda: [str(e) for e in self.services.episodes()],
                                      notify=self.notify, sleep=self.services.sleep_computer,
                                      forecast=self.services.space_forecast,
                                      recheck_space=lambda: self.services.recheck_queue_space(self.queue_runner))
        self.queue_panel.download_estimate = self.services.download_estimate
        self.queue_panel.bridge.changed.connect(self._queue_changed)
        self.queue_panel.bridge.finished.connect(self._queue_finished)
        self.queue_panel.bridge.idle.connect(self._queue_idle)
        self.queue_panel.bridge.event.connect(self._queue_event)
        from fstk.ui.machines_view import MachinesView

        self.machines_view = MachinesView(self.services.machines, problem=lambda: self.services.shared_problem)
        self.machines_view.set_single(not getattr(getattr(services, "profile", None), "shared_root", None))
        self.machines_view.offer_accepted.connect(self._offer_accepted)
        self.machines_view.offer_dismissed.connect(self._offer_dismissed_for)
        self.queue_panel.attach_below(self.machines_view, splitter_args={
            "name": "queue", "sizes": [320, 220], "stretch": [3, 2],
            "load": lambda: self.services.app_prefs().get("pane_sizes") or {}, "save": self._remember_panes})
        self.tabs.addTab(self.queue_panel, "Queue")
        self.tabs.currentChanged.connect(
            lambda i: self.tabs.widget(i) is self.queue_panel and self.machines_view.refresh())
        self.tabs.addTab(self.details, "Files and values")
        from fstk.ui.overview import OverviewView

        self.overview = OverviewView(self.services.overview_rows)
        self.overview.open_episode.connect(self._open_from_overview)
        self.tabs.addTab(self.overview, "All episodes")
        self.tabs.currentChanged.connect(
            lambda i: self.tabs.widget(i) is self.overview and self.overview.refresh())
        self._files_known = QTimer(self)                      # a slow drive answered: the episode is shown again, once
        self._files_known.setSingleShot(True)
        self._files_known.setInterval(300)
        self._files_known.timeout.connect(lambda: self.show_episode(self.episode) if self.episode else None)
        self.files_answered.connect(self._files_known.start, Qt.ConnectionType.QueuedConnection)
        self.services.seen.on_change = self.files_answered.emit
        self.overtaken_left.connect(self._overtaken_left, Qt.ConnectionType.QueuedConnection)
        self.queue_runner.on_overtaken = self.overtaken_left.emit
        QTimer.singleShot(2000, self._drop_overtaken)          # those an earlier version left waiting
        QTimer.singleShot(0, self.sweep_stale_locks)         # before the queue resumes (3 s)
        self.queue_watch = QTimer(self)                        # a queue no window runs is picked up (see orphaned)
        self.queue_watch.setInterval(5000)
        self.queue_watch.timeout.connect(self._adopt_queue)
        QTimer.singleShot(3000, self._adopt_queue)
        self._space_looking = False
        self.space_watch = QTimer(self)                        # work stopped for disk space goes on when there is room
        self.space_watch.setInterval(SPACE_LOOK_MS)
        self.space_watch.timeout.connect(self.look_for_space)
        self.space_watch.start()
        QTimer.singleShot(2000, self._offer_direct_media)
        QTimer.singleShot(1500, self._check_volumes)
        QTimer.singleShot(2500, self._check_required_tools)

        # ---- the log: a one-line strip with the latest message; the full log opens on demand or on a problem
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(5000)
        self._log_lines: list[tuple[str, str]] = []
        self.log_last = QLabel("")
        self.log_last.setStyleSheet(f"color: {quiet_css()};")
        self.log_last.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.log_toggle = QToolButton()
        self.log_toggle.setCheckable(True)
        self.log_toggle.setAutoRaise(True)
        self.log_toggle.toggled.connect(self.set_log_open)
        self.log_problems = QCheckBox("Only problems")
        self.log_problems.setToolTip("Show only warnings and errors in the log")
        self.log_problems.toggled.connect(self._refill_log)
        strip = QHBoxLayout()
        strip.setContentsMargins(4, 0, 4, 0)
        strip.addWidget(self.log_toggle)
        strip.addWidget(self.log_last, 1)
        strip.addWidget(self.log_problems)
        self.log_strip = QWidget()
        self.log_strip.setLayout(strip)

        self._set_tips()
        if QApplication.windowIcon().isNull():
            # nothing set one: a tray icon without an image is never shown on Windows, and nor are its messages
            # (two machines 2026-12-01: "QSystemTrayIcon::setVisible: No Icon set" each time the app notified)
            QApplication.setWindowIcon(app_icon())
        if self.windowIcon().isNull():
            self.setWindowIcon(QApplication.windowIcon())
        self.tray = QSystemTrayIcon(QApplication.windowIcon(), self)
        self.tray.setToolTip("FromStunToKill")
        self.watch = QTimer(self)                         # follows a run that another window/process is doing
        self.watch.setInterval(3000)
        self.watch.timeout.connect(lambda: self.episode and self.thread is None and self.show_episode(self.episode))
        self._dvd_timer = QTimer(self)                    # DVD files on their way into working folders
        self._dvd_timer.setInterval(1000)
        self._dvd_timer.timeout.connect(self._follow_dvd_copies)
        self._dvd_timer.start()
        self.tick = QTimer(self)
        self.tick.setInterval(1000)
        self.tick.timeout.connect(self._tick)
        self._taskbar = None
        from fstk.install.localcopy import watched_root

        self._code_at_start = code_stamp(watched_root() / "src" / "fstk")
        self.code_watch = QTimer(self)                    # the app's own files replaced while it runs (a sync)
        self.code_watch.setInterval(120_000)
        self.code_watch.timeout.connect(self._look_for_new_code)
        self._code_looking = False
        self.code_watch.start()
        from fstk.workspace.machines import EVERY_S

        self.machine_beat = QTimer(self)                   # tells the other machines what this one is doing
        self.machine_beat.setInterval(EVERY_S * 1000)
        self.machine_beat.timeout.connect(self.publish_machine_status)
        self.machine_beat.timeout.connect(
            lambda: self.tabs.currentWidget() is self.queue_panel and self.machines_view.refresh())
        self.machine_beat.timeout.connect(self.check_peers)
        self.machine_beat.timeout.connect(self._retry_receipts)
        self.machine_beat.timeout.connect(
            lambda: self.tabs.currentWidget() is self.overview and self.overview.refresh())
        self._peer_seen: set | None = None                # reviews waiting on other machines, already announced
        self._peer_versions: set = set()
        self._offer_dismissed: set = set()                # (episode, device) pairs said "Not now" to
        self._offer_announced: set = set()                # already in the log and the tray
        self.machine_beat.start()
        self.looks, self.rung = Lane(self), Lane(self)     # what is read from the shared folder, one at a time
        # the doorbell: another machine that hands an episode here (or answers one sent from here) rings, and the
        # shared folder is read at once instead of at the next 60 s beat (owner 2026-12-09: 20 s and more)
        self._bells: dict | None = None
        self._looking_ahead: set[str] = set()      # episodes whose "what would be replaced" is being answered
        self._bell_busy = False
        self.doorbell = QTimer(self)
        self.doorbell.setInterval(DOORBELL_MS)
        self.doorbell.timeout.connect(self.listen_for_doorbell)
        self.doorbell.start()
        # an episode another machine is fetching from here: the same figures as on that machine (owner 2026-12-24)
        self._sending: dict[str, dict] = {}
        self._sending_said = ""                    # this window's own words about it in the banner
        self._sending_closed: set[str] = set()     # … closed by hand: not put back for that episode
        self.send_watch = QTimer(self)
        self.send_watch.setInterval(DOORBELL_MS)
        self.send_watch.timeout.connect(self.show_sending)
        self.send_watch.start()
        self.machine_first = QTimer(self)                  # the first report soon after start (dies with the window)
        self.machine_first.setSingleShot(True)
        self.machine_first.setInterval(2000)
        self.machine_first.timeout.connect(self.publish_machine_status)
        self.machine_first.start()
        from fstk.tools.keepawake import Keeper

        self.keep_awake = Keeper()
        self.awake_watch = QTimer(self)                    # no sleep while work runs (CP276)
        self.awake_watch.setInterval(10_000)
        self.awake_watch.timeout.connect(self.check_awake)
        self.awake_watch.start()

        centre = QWidget()
        cl = QVBoxLayout(centre)
        head = QHBoxLayout()
        head.addWidget(self.title, 1)
        head.addWidget(self.main_run)
        head.addWidget(self.notify_bell)
        cl.addLayout(head)
        from fstk.ui.stagestrip import StageStrip

        self.stage_strip = StageStrip()                   # where this episode is in the whole job (UI plan #12)
        self.stage_strip.stage_clicked.connect(self.show_stage)
        self.stage_strip.setVisible(False)
        cl.addWidget(self.stage_strip)
        cl.addWidget(self.override_flag)
        cl.addWidget(self.banner)
        cl.addWidget(self.tabs, 1)
        from fstk.ui.guide import WelcomePanel

        self.welcome = WelcomePanel()                     # instead of the tabs while the list is empty (#1)
        self.welcome.find_episode.connect(self.open_picker)
        self.welcome.add_folder.connect(self.add_from_folder)
        self.welcome.check_setup.connect(lambda: self.open_settings(page="Tools"))
        self.welcome.setVisible(False)
        cl.addWidget(self.welcome, 1)

        from fstk.ui.panes import splitter

        panes = {"load": lambda: self.services.app_prefs().get("pane_sizes") or {}, "save": self._remember_panes}
        top = splitter(Qt.Orientation.Horizontal, [self.episodes, centre], name="episodes", sizes=[230, 1050],
                       stretch=[0, 4], min_px=140, **panes)
        self.split = splitter(Qt.Orientation.Vertical, [top, self.log], name="log", stretch=[4, 1], min_px=60, **panes)
        self.main_split = top
        self._sound_check = None              # Run › Check the sound of finished files…, once opened
        outer = QWidget()
        ol = QVBoxLayout(outer)
        ol.setContentsMargins(0, 0, 0, 0)
        ol.setSpacing(0)
        ol.addWidget(self.split, 1)
        ol.addWidget(self.log_strip)
        self.setCentralWidget(outer)
        self.set_log_open(bool(self.services.app_prefs().get("log_open", False)), remember=False)
        self.refresh()

    # ---------------------------------------------------------------- menus and actions
    def _act(self, text: str, slot, tip: str = "", shortcut: str | None = None) -> QAction:
        a = QAction(text, self)
        a.triggered.connect(lambda _=False: slot())
        if tip:
            a.setToolTip(tip)
            a.setStatusTip(tip)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        return a

    def _build_actions(self) -> None:
        """Every command, once, as an action: the menus, the Run button and right-click menus share them."""
        A = self._act
        self.pick_button = A("Find or add episode…", self.open_picker,
                             "Find an episode in the archive catalog, or add one from a folder you already have, then "
                             "create or open its workspace.", "Ctrl+O")
        self.add_folder_action = A("Add captures from a folder…", self.add_from_folder,
                                   "Your own LaserDisc captures (any disc: a film, a series, a concert): choose the "
                                   "folder with the .tbc files. If their names do not say what is on the disc, you "
                                   "name it.", "Ctrl+Shift+O")
        self.dvd_button = A("Choose DVD…", self.open_dvd,
                            "Choose this episode's DVD (a file found by its episode number, or one you browse to), "
                            "or record that it has none. Needed before the delivery plan.")
        self.start_action = A("Program start…", self.open_programme_start,
                              "Where this disc's program starts: one thumbnail per second of the first two minutes, "
                              "or Include everything (discs that are not Star Trek and have no DVD).")
        self.end_action = A("Side end…", self.open_programme_end,
                            "A film on several sides: where this side ends before the next one, from one thumbnail "
                            "per second of its last two minutes, or cut only black at the side change.")
        self.splits_action = A("Episodes on this side…", self.open_splits,
                               "Several episodes on one side: where each starts (suggested at the black between "
                               "them), so the side is delivered as one file and then one file per episode.")
        self.rf_system_action = A("Video system…", self.choose_rf_system,
                                  "Raw RF captures: tell ld-decode whether the disc is NTSC or PAL.")
        self.rf_ac3_action = A("Dolby Digital (AC-3) on this disc", self.toggle_rf_ac3,
                               "NTSC raw RF with a Dolby Digital track: decode it too and deliver it as the 5.1 track "
                               "(needs SoX and ld-decode's AC-3 tools).")
        self.rf_ac3_action.setCheckable(True)
        self.rf_delete_action = A("Delete the RF captures…", self.delete_rf_captures,
                                  "The raw RF captures are decoded: delete them to free the space (asks first).")
        self.letterbox_action = A("Crop the letterbox bars", self.toggle_letterbox,
                                  "A widescreen film in black bars: cut the bars and signal the film's ratio (1.85:1, "
                                  "2.35:1, …). Off: the whole frame is kept, as on the disc.")
        self.letterbox_action.setCheckable(True)
        self.convert_action = A(convert470m.LABEL, self.toggle_convert_470m, convert470m.TOOLTIP)
        self.convert_action.setObjectName("convert-470m")
        self.convert_action.setCheckable(True)
        self.pressing_action = A("Pressing…", self.choose_pressing,
                                 "Which pressing of the disc to use: English, or one made for another country "
                                 "(Japanese, …). Different pressings cannot be combined.")
        self.pressing_action.setObjectName("pressing")
        self.sound_action = A("Sound…", self.choose_sound,
                              "This disc has digital and analogue sound: deliver one of them, or both as separate "
                              "tracks.")
        self.picture_action = A("Picture…", self.choose_picture,
                                "How this disc's picture is delivered: film (23.976p / 25p), every field a frame "
                                "(59.94p / 50p) or interlaced (29.97i / 25i). Discs that are not Star Trek, no DVD.")
        self.efm_button = A("Choose the digital sound…", self.open_efm_review,
                            "Review the decoded EFM audio of this episode's captures and choose which one to use.")
        self.delivery_button = A("Sync check and approval…", self.open_delivery_review,
                                 "Review a finished delivery: the A/V check and the evidence, then approve or send it "
                                 "back for corrections.")
        self.handoff_button = A("Hand off to another machine…", self.ask_handoff,
                                "Freeze this episode here and hand it to another machine (shared workspace)")
        self.cancel_handoff_action = A("Cancel the hand-off…", lambda: self.handoff_cancel.ask(),
                                       "Stop a hand-off, on either computer, until the other one has every file: it deletes "
                                       "what it received, and the episode carries on where it came from")
        self.bring_media_action = A("Bring the media over", self.bring_media,
                                    "For an episode handed over from another machine: copy its media (captures, "
                                    "master, audio…) here from the shared folder or a shared disk, checking each file")
        self.release_action = A("Delete the captures…", self.ask_release_captures,
                                "Once the stack master is rendered and the EFM audio chosen, nothing reads the "
                                "downloaded captures again: delete them to make room (they can be downloaded again "
                                "from the Archive)")
        self.join_action = A("Join the two parts", self.join_parts,
                             "Part II of a two-part story: put the approved Part I and Part II end to end in one "
                             "file (stream copy, a chapter per part). Nothing else is redone.")
        self.leftovers_action = A("Remove leftover files…", self.open_leftovers,
                                  "After the final output is approved: delete files of failed or replaced attempts "
                                  "that cannot be used again (it lists them first). Done for you on approval; use this "
                                  "when that was skipped.")
        self.clear_action = A("Clear working files…", self.open_clear_working,
                              "Once the finished file is approved: delete the files it was made with (combined master, "
                              "encoded picture, sound, scripts) and keep the finished file, the captures, the DVD and "
                              "the project. It shows the size and asks first.")
        self.remove_button = A("Remove episode…", self.open_remove,
                               "Remove the selected episode (and, if you choose, its files)")
        self.intake_button = A("Download and prepare", self.run_intake,
                               "The first part of an episode (also called intake): download the captures if needed, "
                               "list them, line them up, decode their digital sound and combine them. After that the "
                               "episode can be finished here or on a faster computer. Heavy steps run one at a "
                               "time; while another episode is running, this one is added to the queue so its "
                               "download can start beside it.")
        self.deliver_button = A("Make the finished file", self.run_delivery,
                                "The second part (also called delivery): line up with the DVD, "
                                "sound, picture, encode and check, then your sync check. Uses the DVD if one is "
                                "chosen, otherwise the LaserDisc only. Asks first when finished work would be "
                                "replaced.", "Ctrl+R")
        self.no_dvd_run_action = A("Run without a DVD (LaserDisc only)", self.run_without_dvd,
                                   "Record that this episode has no DVD (the LaserDisc-only route: no DVD alignment, "
                                   "no DVD 5.1 or subtitles) and run its next job: intake until it is done, then "
                                   "delivery. Episode › Choose DVD… changes it back.")
        self.run_button = A("Run a plan file… (advanced)", self.choose_and_run,
                            "Run a saved plan file for this episode (advanced; Download and prepare and Make the finished file write "
                            "and run the usual plans for you).")
        self.sound_check_action = A("Check the sound of finished files…", self.open_sound_check,
                                    "Look for a 5.1 that is silent where the LaserDisc has sound (possible in files "
                                    "finished before CP311). Reads the finished files and changes nothing.")
        self.settings_button = A("Settings…", self.open_settings,
                                 "Video and audio quality (defaults and per episode), folders, tools, logging",
                                 "Ctrl+,")
        self.notify_button = A("Desktop notifications", lambda: None,
                               "Desktop notification when a step needs you, a step fails, or the run ends")
        self.notify_button.setCheckable(True)
        self.notify_button.setChecked(bool((self.services.profile.ui or {}).get("notifications", True)))
        self.logs_button = A("Open logs", self.open_logs, "Open the folder with the application log and crash log")
        self.bundle_button = A("Save debug bundle…", self.save_bundle,
                               "Zip the logs, settings, job state and tool logs (no media) to send for a bug report")
        self.about_action = A("About FromStunToKill", self.show_about,
                              "Which version of the app this window runs, and which version is in its folder now")
        self.show_log_action = A("Show the log", lambda: None, "Show or hide the full log at the bottom", "Ctrl+L")
        self.show_log_action.setCheckable(True)
        self.show_log_action.toggled.connect(lambda on: self.set_log_open(on))
        self.pause_action = A("Pause this episode", self.toggle_pause, "Hold the episode shown where it is, or let it go on. "
                              "Other episodes and downloads carry on")
        self.cancel_action = A("Cancel the run", self.cancel_run, "Stop the run; finished steps are kept")
        quit_action = A("Quit", self.close, "", "Ctrl+Q")

        bar = self.menuBar()
        m = bar.addMenu("&File")
        m.addAction(self.settings_button)
        m.addAction(self.notify_button)
        m.addSeparator()
        m.addAction(quit_action)
        self.episode_menu = bar.addMenu("&Episode")
        self._fill_episode_menu(self.episode_menu)
        m = bar.addMenu("&Run")
        for a in (self.intake_button, self.deliver_button, self.no_dvd_run_action, None, self.pause_action,
                  self.cancel_action, None, self.sound_check_action, self.run_button):
            m.addSeparator() if a is None else m.addAction(a)
        self.how_action = A("How it works", lambda: self.show_guide("how"),
                            "The eight stages an episode goes through, and when the app stops for you", "F1")
        self.glossary_action = A("Glossary", lambda: self.show_guide("glossary"),
                                 "The words the app uses, and the technical words in logs and reports")
        self.shortcuts_action = A("Keyboard shortcuts", lambda: self.show_guide("shortcuts"), "")
        self.readme_action = A("Open the README", self.open_readme,
                               "The project's README: what the app does, installing, documentation")
        m = bar.addMenu("&Help")
        for a in (self.how_action, self.glossary_action, self.shortcuts_action, self.readme_action, None,
                  self.show_log_action, self.logs_button, self.bundle_button, None, self.about_action):
            m.addSeparator() if a is None else m.addAction(a)

    def update_stage_strip(self, episode: str | None) -> None:
        """Fill the stage strip from the episode's jobs (the Overview's rule); hidden without an episode."""
        if not episode:
            self.stage_strip.setVisible(False)
            return
        cells: dict = {}
        with contextlib.suppress(FstkError, OSError, ValueError, KeyError):
            cells = self.services.stage_cells(episode)
        self.stage_strip.set_cells(cells)
        self.stage_strip.setVisible(True)

    def show_stage(self, name: str) -> None:
        """A click on a stage: the Progress tab, scrolled to that stage's steps."""
        self.tabs.setCurrentWidget(self.progress_panel)
        with contextlib.suppress(AttributeError):
            self.progress_panel.scroll_to_stage(name)

    def show_guide(self, which: str) -> None:
        """Help › How it works / Glossary / Keyboard shortcuts (UI plan #10)."""
        from fstk.ui.guide import GuideDialog, glossary_html, how_it_works_html, shortcuts_html

        if which == "glossary":
            GuideDialog("Glossary", glossary_html(), self).exec()
        elif which == "shortcuts":
            GuideDialog("Keyboard shortcuts", shortcuts_html(self.findChildren(QAction)), self).exec()
        else:
            GuideDialog("How it works", how_it_works_html(), self).exec()

    def open_readme(self) -> None:
        """The README in the app's folder, or the project page when the folder has none."""
        import fstk

        readme = Path(fstk.__file__).resolve().parents[2] / "README.md"
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(readme)) if readme.is_file()
                                 else QUrl("https://github.com/ajfink/FromStunToKill#readme"))

    def _check_required_tools(self) -> None:
        """At start: say which required tool is missing, before a run fails on it (UI plan #25)."""
        from fstk.ui.guide import missing_tools

        try:
            missing = missing_tools(self.services.profile)
        except Exception:                                # a hint at start, never a reason not to start
            return
        if missing:
            self.set_banner(f"{', '.join(missing)} {'is' if len(missing) == 1 else 'are'} not set up on this "
                            "computer, so episodes cannot run yet.", "warn",
                            [("Check setup", lambda: self.open_settings(page="Tools"))], kind="app")

    def _bell(self, on: bool) -> None:
        self.notify_button.setText("🔔" if on else "🔕")
        self.notify_button.setIconText("🔔" if on else "🔕")
        self.notify_button.setToolTip(("Desktop notifications are on" if on else "Desktop notifications are off")
                                      + ": a notice when a step needs you, a step fails, or the run ends. Click to "
                                        "turn them " + ("off." if on else "on."))

    def set_run_enabled(self, enabled: bool) -> None:
        for a in (self.intake_button, self.deliver_button, self.no_dvd_run_action, self.run_button):
            a.setEnabled(enabled)
        self.main_run.setEnabled(enabled)
        self.cancel_action.setEnabled(self.thread is not None)

    def _update_run_button(self, episode: str | None) -> None:
        """The Run button offers the next sensible job: intake until it is done, then delivery."""
        intake_next = False
        if episode:
            with contextlib.suppress(FstkError, OSError, ValueError):
                intake_next = not self.services.intake_done(episode)
        self.main_run.setDefaultAction(self.intake_button if intake_next else self.deliver_button)

    def _allow_intake_beside_run(self, episode: str, frozen: bool) -> None:
        """Another episode's intake may start while this window runs one: the queue runs it beside the current
        run, so its download can go on while the heavy steps wait their turn. The running episode's own second
        run stays refused (the job lock would refuse it too)."""
        run_ep = self.run_episode
        if frozen or self.thread is None or run_ep is None or episode == run_ep:
            return
        self.intake_button.setEnabled(True)
        if self.main_run.defaultAction() is self.intake_button:
            self.main_run.setEnabled(True)

    # ---------------------------------------------------------------- log pane
    def set_log_open(self, on: bool, remember: bool = True) -> None:
        self.log.setVisible(on)
        for w in (self.log_toggle, self.show_log_action):
            w.blockSignals(True)
            w.setChecked(on)
            w.blockSignals(False)
        self.log_toggle.setText("▾ Hide log" if on else "▴ Show log")
        self.log_problems.setVisible(on)
        if on:
            sizes = self.split.sizes()
            if len(sizes) == 2 and sizes[1] < 80:
                total = sum(sizes) or 800
                self.split.setSizes([int(total * 0.75), int(total * 0.25)])
        if remember:
            with contextlib.suppress(Exception):
                self.services.save_app_prefs({"log_open": bool(on)})

    def _refill_log(self) -> None:
        only = self.log_problems.isChecked()
        self.log.clear()
        for text, level in self._log_lines[-5000:]:
            if not only or level != "info":
                self._put_log(text, level)

    def _put_log(self, text: str, level: str) -> None:
        if level == "info":
            self.log.appendPlainText(text)
        else:
            colour = tone("bad" if level == "error" else "warn").name()
            self.log.appendHtml(f'<span style="color:{colour}">{html.escape(text)}</span>')

    # ---------------------------------------------------------------- data
    @staticmethod
    def _canonical(item) -> str:
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else ""

    def refresh(self) -> None:
        current = self.episode
        self.episodes.blockSignals(True)
        self.episodes.clear()
        for ep in self.services.episodes():
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, ep.canonical)
            self._label_episode(item, ep.canonical)
            self.episodes.addItem(item)
        self.episodes.blockSignals(False)
        target = self._find_episode(current) if current else None
        if target is None and self.episodes.count():
            target = self.episodes.item(0)
        if target is not None:
            same = bool(current) and self._canonical(target) == current
            self.episodes.blockSignals(same)                 # the same one again: shown once, below, not twice
            self.episodes.setCurrentItem(target)
            self.episodes.blockSignals(False)
            if same:
                self.show_episode(current)
        else:
            self.show_no_episode()

    #: Episode-menu items that only make sense for a disc of a certain kind: hidden while no episode is selected
    #: (show_episode shows the ones that apply)
    def _disc_specific_actions(self) -> tuple:
        return (self.start_action, self.end_action, self.splits_action, self.rf_system_action, self.rf_ac3_action,
                self.rf_delete_action, self.letterbox_action, self.convert_action, self.pressing_action, self.sound_action,
                self.picture_action,
                self.join_action)

    def _episode_only_actions(self) -> list:
        """Every Episode-menu item except the two that add an episode."""
        out = []
        for a in self.episode_menu.actions():
            if a.menu():
                out += a.menu().actions()
            elif not a.isSeparator() and a not in (self.pick_button, self.add_folder_action):
                out.append(a)
        return out

    def show_no_episode(self) -> None:
        """No episode selected (a first start, or the last one removed): nothing that needs an episode can be
        clicked, and the Run button says why (UI plan #2)."""
        self.title.setText("No episode selected")
        self.details.set_rows([])
        self.stage_strip.setVisible(False)
        if not self.episodes.count():                    # a first start: where to begin, not empty tabs (#1)
            self.tabs.setVisible(False)
            self.welcome.setVisible(True)
        if self.thread is None:
            self.set_run_enabled(False)
            self.main_run.setToolTip("Choose or add an episode first (Episode › Find or add episode…)")
        for a in self._episode_only_actions():
            a.setEnabled(False)
        for a in self._disc_specific_actions():
            a.setVisible(False)
        for m in self.episode_menu.actions():
            if m.menu():
                m.setEnabled(False)

    def _label_episode(self, item, canonical: str) -> None:
        try:
            title = self.services.title(canonical)
        except (FstkError, OSError, ValueError):
            title = ""
        status, tn = "", "quiet"
        with contextlib.suppress(FstkError, OSError, ValueError, KeyError):
            status, tn = self.services.episode_status(canonical)
        if canonical == self.run_episode and self.tracker is not None:
            stage = ""
            with contextlib.suppress(FstkError, OSError, ValueError, KeyError):
                stage = self.services.current_stage(canonical)
            status, tn = f"{stage + ' · ' if stage else ''}running {self.tracker.snapshot().overall:.0%}", "busy"
        if self._held_for_update(canonical) == "held":
            status, tn = "paused for the app update", "info"
        if (what := self._pausable(canonical)) is not None and what.paused:
            status, tn = (f"{status.split(' · ', 1)[0]} · " if " · " in status else "") + "paused", "info"
        moving = (getattr(self, "_media_progress", None) or {}).get(canonical)
        if moving is not None:                              # a hand-off's files on their way: what this episode does now
            share = f" {moving['done'] / moving['total']:.0%}" if moving.get("total") else ""
            status, tn = ("files arriving" if moving["how"] == "bring" else "files being sent") + share, "busy"
        elif (going := (getattr(self, "_sending", None) or {}).get(canonical)) is not None:
            status, tn = self._sending_words(going), "busy"
        code = canonical.split(":", 1)[-1]
        head = (title or code) if _is_film(canonical) else f"{code}  {title}"
        item.setText(f"{head}\n    {status}" if status else head)
        item.setToolTip(f"{canonical} — {title}" + (f"\n{status}" if status else ""))
        if tn in ("bad", "warn", "info", "busy"):
            item.setForeground(tone(tn))
        item.setData(Qt.ItemDataRole.UserRole + 1, tn)

    def _queue_item(self, item_id: str):
        """The queue item with this id, read after merging what another window saved; None if it is gone."""
        try:
            store = self.services.queue_store()
            store.sync()
            return store.get(item_id)
        except (FstkError, OSError, ValueError):
            return None

    def _label_episode_of(self, episode: str) -> None:
        item = self._find_episode(episode)
        if item is not None:
            self._label_episode(item, episode)

    def _showing_queue_tracker(self, item) -> bool:
        """True when the Progress tab is showing this queue item's live tracker (the queue's own)."""
        tracker = self.queue_runner.trackers.get(item.id)
        return tracker is not None and self.progress_panel.tracker is tracker

    def _queue_changed(self, item_id: str) -> None:
        """The queue moved (a step started, a percentage): keep the episode list and Progress tab in step."""
        from fstk.workflow.queue import RUNNING

        item = self._queue_item(item_id)
        if item is None:
            return
        widget = self._find_episode(item.episode)
        if item.status == RUNNING:
            self.tick.start()                           # 1 s refresh of the labels and the panel
            if widget is None or widget.data(Qt.ItemDataRole.UserRole + 1) != "busy":
                self._label_episode_of(item.episode)    # it just started: say so at once
        else:
            self._label_episode_of(item.episode)        # settled or stopped: rare, update now
        if item.episode != self.episode or self.thread is not None:
            return
        if item.status == RUNNING and not self._showing_queue_tracker(item):
            self._show_saved_progress(item.episode)     # this item just started: follow its live tracker
        elif item.status != RUNNING and self._showing_queue_tracker(item):
            self._show_saved_progress(item.episode)     # it settled: show its saved result instead
        else:
            self.update_progress()

    def _queue_finished(self, episode: str, kind: str, status: str, detail: str) -> None:
        self._label_episode_of(episode)
        if self.thread is None and not self._queue_running():
            self.tick.stop()
        if episode == self.episode and self.thread is None:
            self.show_episode(episode)                  # its final state, and Restart is offered again
        self._announce_queue_end(episode)
        self._save_finished_log(episode, status)
        self.auto_share.tick()                         # it may have ended here to go to another computer
        if kind == "intake" and status == "done":
            self.auto_share.prepared(episode)
            self.offer_release_captures(episode)         # not while that run went on: it could still read them

    def _save_finished_log(self, episode: str, status: str) -> None:
        """Developer mode: keep a debug bundle and the record (ADR 0053) of each completed episode, off the window's thread."""
        from fstk.ui.machines_view import load_async
        from fstk.workflow.queue import DONE

        job = self.services.current_job(episode) if status == DONE else None
        if not job or not self.services.app_prefs().get("developer_mode"):
            return
        load_async(lambda: self.services.save_finished_log(episode, job),
                   lambda out: [self.append_log(f"debug log saved: {p}") for p in out or []], self)
        load_async(lambda: self.services.save_episode_record(episode, job),
                   lambda out: self.append_log(f"episode record saved: {out}") if out else None, self)

    def _announce_queue_end(self, episode: str) -> None:
        """A queue run of the episode on screen ended: the same banner a run in the window gave (waiting for you,
        stopped at a step, or finished with the final file)."""
        if episode != self.episode:
            return
        job = self.services.current_job(episode)
        if not job:
            return
        try:
            state = self.services.job_state(episode, job)
        except (OSError, ValueError, FstkError):
            return
        steps = state.get("steps") or {}
        waiting = [s for s, st in steps.items() if st.get("status") == "awaiting-review"]
        failed = [s for s in worst_first(list(steps), lambda k: steps[k].get("status"))
                  if steps[s].get("status") in ("failed", "blocked")]
        if waiting:
            self.set_banner(f"Waiting for you: {', '.join(self._name_of(w) for w in waiting)} — look at it and "
                            "decide.", "warn", [("Review now", self.open_first_review)], kind="needs")
            self.tabs.setCurrentWidget(self.review_page)
        elif failed:
            issue = _in_brief("; ".join(steps[failed[0]].get("issues") or []))
            space = self._space_message(episode, self._name_of(failed[0]), "; ".join(steps[failed[0]].get("issues") or []))
            redo = self._step_to_redo(failed[0], "; ".join(steps[failed[0]].get("issues") or []))
            self.set_banner(space or (redo and self._redo_words(self._name_of(failed[0]), redo)) or
                            f"Stopped: {self._name_of(failed[0])} {STATUS_WORDS[steps[failed[0]]['status']]}"
                            + (f": {issue}" if issue else "."), "warn" if space else "bad",
                            [(f"Restart from “{self._name_of(redo)}”", lambda: self.restart_step(redo))] if redo else [],
                            kind="needs")
        elif steps and all(st.get("status") == "passed" for st in steps.values()):
            final = self.services.final_file(episode) if any(
                st.get("stage") == "remux" for st in steps.values()) else None
            unchecked = self.services.unchecked_delivery(episode)
            if final is not None and final.is_file() and unchecked is not None:
                self.append_log(f"final output: {final}")
                self.set_banner(self._unchecked_words(episode, unchecked), "info",
                                [("Check it now", self.open_first_review),
                                 ("Show in folder", lambda p=final: self.reveal_file(p))], kind="needs")
            elif final is not None and final.is_file():
                self.append_log(f"final output: {final}")
                self.set_banner(f"Finished: all {len(steps)} steps are done. Final output: {final.name}", "good",
                                [("Show in folder", lambda p=final: self.reveal_file(p))])
            else:
                self.set_banner(f"Finished: all {len(steps)} steps are done.", "good")

    def _queue_idle(self) -> None:
        for i in range(self.episodes.count()):
            item = self.episodes.item(i)
            self._label_episode(item, self._canonical(item))
        if self.thread is None:
            self.tick.stop()

    def _queue_running(self) -> bool:
        try:
            store = self.services.queue_store()
            store.sync()
            return any(i.status == "running" for i in store.items)
        except (FstkError, OSError, ValueError):
            return False

    def _refresh_queue_labels(self) -> None:
        """A running queue item's percentage changes continuously: keep its episode label current (once a second)."""
        try:
            store = self.services.queue_store()
            store.sync()
            episodes = [i.episode for i in store.items if i.status == "running"]
        except (FstkError, OSError, ValueError):
            return
        for episode in episodes:
            self._label_episode_of(episode)

    @property
    def run_episode(self) -> str | None:
        """The episode of the run going on in this window (None when nothing runs). Only it is "running": the
        selected episode may be another one (2026-11-25: the run showed under every episode clicked)."""
        if self.thread is not None and self._running_plan and self.tracker is not None:
            return self.tracker.plan.get("episode")
        return None

    def _find_episode(self, canonical: str):
        for i in range(self.episodes.count()):
            if self._canonical(self.episodes.item(i)) == canonical:
                return self.episodes.item(i)
        return None

    def _episode_menu(self, pos) -> None:
        item = self.episodes.itemAt(pos)
        if item is not None:
            self.episodes.setCurrentItem(item)
        menu = QMenu(self)
        self._fill_episode_menu(menu)
        menu.exec(self.episodes.viewport().mapToGlobal(pos))

    def _update_cancel_handoff(self) -> None:
        """Asked again as the menu opens: an episode can be handed over or arrive while it is shown."""
        episode = self.episode
        on = False
        if episode:
            with contextlib.suppress(FstkError, OSError, ValueError):
                on = self.auto_share.going(episode) is not None or self.services.handoff_open(episode)
        self.cancel_handoff_action.setEnabled(on)

    def _fill_episode_menu(self, m: QMenu) -> None:
        """The Episode menu (menu bar and right-click on the list), grouped so a first-time user can find things
        (UI plan #17): adding episodes at the top, then setup, reviews, freeing space and other computers."""
        m.aboutToShow.connect(self._update_cancel_handoff)
        m.aboutToShow.connect(lambda: self._show_pause(self.episode))
        m.addAction(self.pick_button)
        m.addAction(self.add_folder_action)
        m.addSeparator()
        groups = [
            ("Disc setup", (self.dvd_button, self.pressing_action, self.start_action, self.end_action, self.splits_action,
                            self.rf_system_action, self.rf_ac3_action, self.letterbox_action, self.convert_action,
                            self.sound_action, self.picture_action)),
            ("Reviews", (self.efm_button, self.delivery_button)),
            ("Free up space", (self.release_action, self.rf_delete_action, self.leftovers_action,
                               self.clear_action)),
            ("Other computers", (self.handoff_button, self.cancel_handoff_action, self.bring_media_action)),
        ]
        for name, actions in groups:
            sub = m.addMenu(name)
            sub.setObjectName(f"menu-{name.lower().replace(' ', '-')}")
            sub.setToolTipsVisible(True)
            for a in actions:
                sub.addAction(a)
        m.addAction(self.join_action)
        m.addAction(self.pause_action)
        m.addSeparator()
        m.addAction(self.remove_button)
        m.setToolTipsVisible(True)

    @property
    def episode(self) -> str | None:
        item = self.episodes.currentItem()
        return self._canonical(item) or None if item else None

    @Slot(str)
    def show_episode(self, episode: str) -> None:
        if not episode:
            return
        if self.banner.kind == "event" and getattr(self, "_banner_about", None) not in (None, "", episode) and \
                episode.split(":")[-1] not in self.banner.text():
            # "Your frames are being made again" stood over another episode (owner, 2026-12-30)
            self.banner.setVisible(False)
        about, text = getattr(self, "_convert_note", ("", ""))
        if about and about != episode:
            # its button works on the episode shown: never leave it up over another one (owner 2026-12-22)
            self._convert_note = ("", "")
            if self.banner.text() == text:
                self.banner.setVisible(False)
        film = _is_film(episode)
        # a film shows its title, not a code (UI plan #24); the code is in the tooltip
        title = (self.services.title(episode) or episode) if film else f"{episode} — {self.services.title(episode)}"
        self.remove_button.setText("Remove this title…" if film else "Remove episode…")
        frozen = self.services.frozen_reason(episode)
        others = [p for p in self.services.presence_soon(episode) if not p.mine]
        # an episode handed over to this machine names where it came from; one shared and active elsewhere says so
        came_from = [p for p in others if p.state in ("released", "handed-off")]
        active = [p for p in others if p not in came_from and p.state != "removed"]
        if frozen:
            title += "   [handed off — read only on this machine]"
        else:
            if came_from:
                title += "   [Originally on " + ", ".join(_machine_of(p) for p in came_from) + "]"
            if active:
                title += "   [also on: " + ", ".join(f"{_machine_of(p)} ({p.state})" for p in active) + "]"
        self.welcome.setVisible(False)
        self.tabs.setVisible(True)
        self.update_stage_strip(episode)
        for a in self._episode_only_actions():          # show_no_episode disabled them; the code below narrows
            a.setEnabled(True)
        for m in self.episode_menu.actions():
            if m.menu():
                m.setEnabled(True)
        self.main_run.setToolTip("")
        self.title.setText(title)
        self.title.setToolTip(frozen or "\n".join(p.describe() for p in others) or episode)
        self.show_override_flag(episode)
        self.set_run_enabled(not frozen and self.thread is None)
        self.handoff_button.setEnabled(True)            # handed off: send again, hand off again or take it back
        self._update_cancel_handoff()
        self._update_run_button(episode)
        self._allow_intake_beside_run(episode, frozen)
        try:
            places = self.services.location_rows(episode)
        except (FstkError, OSError, ValueError) as exc:        # never lose the recorded fields over a path
            LOG.warning("locations for %s: %s", episode, exc)
            places = []
        self.details.set_rows(places + self.services.manifest_rows(episode))
        self._update_pack_target(episode)
        self._show_saved_progress(episode)
        self.refresh_reviews(episode)
        current = self._find_episode(episode)
        if current is not None:
            self._label_episode(current, episode)
        self._needs_you(episode)
        self.release_action.setEnabled(not frozen)
        self._update_delete_button(episode, frozen=bool(frozen))
        join_label = self.services.join_label(episode)
        self.join_action.setVisible(bool(join_label))
        self.join_action.setEnabled(not frozen)
        if join_label:
            self.join_action.setText(join_label)
        chooses = False
        with contextlib.suppress(FstkError, OSError, ValueError):
            chooses = self.services.programme_start_needed(episode)
        self.start_action.setVisible(chooses)
        self.start_action.setEnabled(chooses and not frozen)
        ends = False
        with contextlib.suppress(FstkError, OSError, ValueError):
            ends = self.services.programme_end_needed(episode)
        self.end_action.setVisible(ends)
        self.end_action.setEnabled(ends and not frozen)
        splits = False
        with contextlib.suppress(FstkError, OSError, ValueError):
            splits = self.services.splits_needed(episode)
        self.splits_action.setVisible(splits)
        self.splits_action.setEnabled(splits and not frozen)
        letterbox_offered, letterbox_on = False, False
        with contextlib.suppress(FstkError, OSError, ValueError):
            letterbox_offered = self.services.letterbox_offered(episode)      # not Star Trek, no DVD
            letterbox_on = self.services.letterbox_crop(episode)
        rf = {"rf": False}
        with contextlib.suppress(FstkError, OSError, ValueError):
            rf = self.services.rf_view(episode)
        self.rf_system_action.setVisible(bool(rf.get("rf")) and not rf.get("decoded"))
        self.rf_system_action.setEnabled(not frozen)
        self.rf_ac3_action.setVisible(bool(rf.get("rf")) and (rf.get("system") or rf.get("named")) != "PAL"
                                      and bool(rf.get("files")))
        self.rf_ac3_action.setEnabled(not frozen)
        self.rf_ac3_action.setChecked(bool(rf.get("ac3")))
        self.rf_delete_action.setVisible(bool(rf.get("rf")) and bool(rf.get("decoded")) and bool(rf.get("files")))
        self.rf_delete_action.setEnabled(not frozen)
        self.letterbox_action.setVisible(letterbox_offered)
        self.letterbox_action.setEnabled(letterbox_offered and not frozen)
        self.letterbox_action.setChecked(letterbox_on)
        convert_offered, convert_on = False, False
        with contextlib.suppress(FstkError, OSError, ValueError):
            convert_offered = self.services.convert_470m_offered(episode)     # Deep Space Nine, Voyager
            convert_on = convert_offered and self.services.convert_470m(episode)
        self.convert_action.setVisible(convert_offered)
        self.convert_action.setEnabled(convert_offered and not frozen)
        self.convert_action.setChecked(convert_on)
        self.pressing_action.setEnabled(not frozen)
        both = False
        with contextlib.suppress(FstkError, OSError, ValueError):
            view = self.services.sound_choice_view(episode)
            both = view["offered"] and len(view["available"]) > 1
        self.sound_action.setVisible(both)
        self.sound_action.setEnabled(both and not frozen)
        picture = False
        with contextlib.suppress(FstkError, OSError, ValueError):
            picture = self.services.picture_choice_view(episode)["offered"]
        self.picture_action.setVisible(picture)
        self.picture_action.setEnabled(picture and not frozen)

    def refresh_reviews(self, episode: str | None = None) -> None:
        """Rebuild the Reviews list from the saved runs (also when a queue run reaches or passes a review: on the
        Mac, 2026-12-02, the list still offered DVD alignment while Retimed 5.1 waited, and Approve recorded a
        second DVD alignment approval). The selection follows the same review where it is still waiting."""
        episode = episode or self.episode
        if not episode:
            return
        from fstk.ui.visual import local_time

        keep = self._selected_review() if getattr(self, "_pending", None) else None
        self._fill_decision_history(episode)
        self._pending = self.services.pending_reviews(episode)
        self.reviews.blockSignals(True)
        self.reviews.clear()
        for p in self._pending:
            item = QListWidgetItem(f"{self.REVIEW_NAMES.get(p.review, p.review)} — {'open to check' if p.after else 'look when you can' if p.going_on else 'waiting for you'}"
                                   + (f"  ·  made {local_time(p.made)}" if p.made else ""))
            item.setToolTip(f"{p.review} · job {p.job} · step {p.step}")
            self.reviews.addItem(item)
        row = next((i for i, p in enumerate(self._pending) if keep is not None and (p.job, p.step) ==
                    (keep.job, keep.step)), 0 if self._pending else -1)
        self.reviews.setCurrentRow(row)
        self.reviews.blockSignals(False)
        n = len(self._pending)
        # one review: its name is in the headline, so no list (and no list tooltip over the headline)
        self.reviews.setVisible(n > 1)
        rows = max(1, min(n, 3))
        self.reviews.setMaximumHeight(rows * max(self.reviews.sizeHintForRow(0), self.fontMetrics().height() + 6)
                                      + 2 * self.reviews.frameWidth() + 2)
        idx = self.tabs.indexOf(self.review_page)
        self.tabs.setTabText(idx, f"Reviews ({n})" if n else "Reviews")
        self.tabs.tabBar().setTabTextColor(idx, tone("warn") if n else self.palette().color(self.foregroundRole()))
        self.show_review(self.reviews.currentRow())
        self._look_elsewhere()

    def _look_elsewhere(self) -> None:
        """What waits for a person in the other episodes here: every episode's runs are read, so in the background."""
        from fstk.ui.machines_view import load_async

        self._show_elsewhere()                       # at once with what is known: another episode may be on screen now
        if self._elsewhere_busy:
            return
        self._elsewhere_busy = True
        load_async(self.services.awaiting_here, self._elsewhere_loaded, self)

    @Slot(object)
    def _elsewhere_loaded(self, rows) -> None:
        self._elsewhere_busy = False
        self._elsewhere = list(rows or [])
        self._show_elsewhere()

    def _show_elsewhere(self) -> None:
        rows = [r for r in self._elsewhere if r["episode"] != self.episode]
        links = [f"<a href='{r['episode']}'>{r['episode'].split(':')[-1]} — "
                 f"{self.REVIEW_NAMES.get(r['review'], r['title'])}</a>" for r in rows[:8]]
        more = f" and {len(rows) - 8} more" if len(rows) > 8 else ""
        self.review_elsewhere.setText(f"Also waiting for you: {' · '.join(links)}{more}")
        self.review_elsewhere.setVisible(bool(rows))

    def _open_review_elsewhere(self, episode: str) -> None:
        self.select_episode(episode)
        if self.episode == episode:
            self.tabs.setCurrentWidget(self.review_page)

    from fstk.ui.step_help import REVIEW_NAMES as _REVIEW_NAMES

    REVIEW_NAMES: ClassVar[dict[str, str]] = _REVIEW_NAMES

    @Slot(int)
    def show_review(self, row: int) -> None:
        from fstk.ui.visual import (
            headline_html,
            how_to_look_html,
            load_review_view,
            short_headline,
            without_verdict,
        )

        self.review_headline.setToolTip("")
        self.review_how_toggle.setVisible(False)
        self.review_how.setVisible(False)
        has = 0 <= row < len(getattr(self, "_pending", []))
        for b in (self.open_evidence, self.approve, self.reject):
            b.setEnabled(has)
            b.setVisible(True)
        self.approve.setText("Approve…")
        anything = bool(getattr(self, "_pending", []))
        self.review_controls.setVisible(anything)       # nothing waiting: one sentence, not empty controls
        self.review_empty.setVisible(not anything)
        if not has:
            coming = ""
            with contextlib.suppress(FstkError, OSError, ValueError, KeyError):
                coming = self.services.being_made(self.episode) if self.episode else ""
            self.review_empty.setText(coming or NOTHING_HERE)
            self.review_headline.setText(headline_html("", NOTHING_HERE, "neutral"))
            self.review_detail.setPlainText("No step is waiting for review.")
            self.review_how.setText("")
            self.review_timeline.setVisible(False)
            self.review_spots.set_spots(None, [])
            self._show_picture(None)
            return
        p = self._pending[row]
        name = self.REVIEW_NAMES.get(p.review, p.review)
        view, report = load_review_view(p.evidence)
        if p.review == "ld-clock" and report is not None and not view.get("sheet"):
            # a CP265 report has no chart yet: draw it from the clock the report recorded
            with contextlib.suppress(Exception):
                from fstk.stages.dvdaudio import refresh_review_view

                view = refresh_review_view(report)
        summary = self._review_summary(p.evidence)
        if p.review == "programme-start":
            # This review asks for a choice, not a binary approval. The existing thumbnail chooser records the
            # selected start and supersedes this waiting delivery through run_from_window.
            self.review_headline.setText(headline_html("CHOOSE", "Where does the program start?", "info"))
            self.review_detail.setPlainText(
                (f"{summary}\n\n" if summary else "")
                + "Pick one of the thumbnails from the first two minutes, or choose Include everything. "
                "The delivery will continue with that start.\n\n"
                + f"Review: {name} ({p.review})\nStage: {p.stage}\nJob/step: {p.job}/{p.step}")
            self.review_how.setText(how_to_look_html("Select Choose start… to open the pictures and record "
                                                     "your choice."))
            self.review_how.setVisible(True)
            self.review_timeline.setVisible(False)
            self.review_spots.set_spots(None, [])
            self.open_evidence.setVisible(False)
            self.approve.setText("Choose start…")
            self.reject.setVisible(False)
            self._show_picture(None)
            return
        self.review_detail.setPlainText(
            (f"{summary}\n\n" if summary else "")
            + (("Why it was held: " + "; ".join(view["reasons"]) + "\n\n") if view.get("reasons") else "")
            + f"Review: {name} ({p.review})\nStage: {p.stage}\nJob/step: {p.job}/{p.step}\n\nEvidence:\n"
            + "\n".join(f"  {e}" for e in p.evidence) + f"\n\n{p.detail}")
        if p.review == "delivery":
            self.review_headline.setText(headline_html(
                "WATCH AND LISTEN", "The delivery is ready for the A/V check: play each chunk in the A/V check "
                "window and mark whether picture and sound are in step.", "info"))
            self.approve.setText("Open A/V check…")
            self.reject.setEnabled(False)
            self.review_how.setText("")
            self.review_timeline.setVisible(False)
            self.review_spots.set_spots(None, [])
            self._show_picture(None)
            return
        if p.review == self.services.FRAMES:
            self.review_headline.setText(headline_html("LOOK", summary or "Look at the frames.", "info"))
            self.review_detail.setPlainText(
                "Each frame is shown among the frames around it. Keep it, or have it made again; what was made again is shown to "
                "you before the episode is finished.\n\n" + self.review_detail.toPlainText())
            self.approve.setText("Look at the frames…")
            self.reject.setEnabled(False)
            self.review_how.setText("")
            self.review_timeline.setVisible(False)
            self.review_spots.set_spots(None, [])
            self._show_picture(None)
            return
        if view:
            full = f"{name}: {without_verdict(view.get('headline', ''), view.get('verdict', ''))}"
            spots = [s for s in view.get("spots", []) if s.get("views")]
            short = short_headline(full) + (f" · {len(spots)} spot{'s' if len(spots) != 1 else ''} to look at"
                                            if spots else "")
            self.review_headline.setText(headline_html(view.get("verdict", ""), short, view.get("tone", "neutral")))
            self.review_headline.setToolTip(full if short_headline(full) != full else "")
            if short_headline(full) != full:                    # the whole headline stays one click away
                self.review_detail.setPlainText(f"{full}\n\n{self.review_detail.toPlainText()}")
            spots = view.get("spots", [])
            sheet = report.parent / view["sheet"] if report is not None and view.get("sheet") else None
            self.review_timeline.set_data(view.get("duration_s", 0.0), view.get("timeline", []),
                                          [{"time_s": s["time_s"], "tone": s.get("tone"), "key": i,
                                            "label": f"{s.get('label', '')} — {s.get('verdict', '')}"}
                                           for i, s in enumerate(spots)])
            self.review_timeline.setVisible(True)
            self.review_spots.set_spots(sheet if sheet and sheet.is_file() else None, spots)
            self._set_how_to(p.review, view.get("how_to_look", ""))
            self._show_picture(None if self.review_spots.spots else
                               (str(sheet) if sheet and sheet.is_file() else None))
            return
        # an older report without a picture description: its plain summary and its picture sheet, if any
        self.review_headline.setText(headline_html("LOOK", f"{name}: " + (summary.splitlines()[0] if summary else
                                                   "look at the picture and decide."), "info"))
        self.review_timeline.setVisible(False)
        self.review_spots.set_spots(None, [])
        self.review_how.setText("")
        self._show_picture(next((e for e in p.evidence if e.lower().endswith(".png")), None))

    def _set_how_to(self, review: str, text: str) -> None:
        """The steps under a "What to look for" toggle: open the first time this kind of review is shown on this
        machine, folded after that (owner 2026-12-21)."""
        from fstk.ui.visual import how_to_look_html

        html = how_to_look_html(text, heading=False)
        self.review_how.setText(html)
        self.review_how_toggle.setVisible(bool(html))
        if not html:
            self.review_how.setVisible(False)
            return
        seen = list(self.services.app_prefs().get("how_to_seen") or [])
        self.review_how_toggle.setChecked(review not in seen)
        if review not in seen:
            with contextlib.suppress(Exception):
                self.services.save_app_prefs({"how_to_seen": [*seen, review]})

    @staticmethod
    def _review_summary(evidence) -> str:
        """The plain-language summary a stage wrote into its report (``review_summary``), if any."""
        import json

        for e in evidence:
            if e.lower().endswith(".json"):
                try:
                    text = json.loads(Path(e).read_text(encoding="utf-8")).get("review_summary")
                except (OSError, ValueError, AttributeError):
                    continue
                if isinstance(text, str) and text.strip():
                    return text.strip()
        return ""

    def _show_picture(self, path: str | None) -> None:
        """Show a picture sheet that has no spot description (older reports), scrollable at full size."""
        from PySide6.QtGui import QPixmap

        pix = QPixmap(path) if path else QPixmap()
        if pix.isNull():
            self.review_image.clear()
            self.review_scroll.setVisible(False)
            return
        self.review_image.setPixmap(pix)
        self.review_image.resize(pix.size())
        self.review_scroll.setVisible(True)

    def _selected_review(self):
        row = self.reviews.currentRow()
        return self._pending[row] if 0 <= row < len(self._pending) else None

    def open_selected_evidence(self) -> None:
        p = self._selected_review()
        for e in p.evidence if p else ():
            QDesktopServices.openUrl(QUrl.fromLocalFile(e))

    def decide(self, decision: str) -> None:
        p = self._selected_review()
        if not p or not self.episode:
            return
        still = [(q.job, q.step) for q in self.services.pending_reviews(self.episode)]
        if (p.job, p.step) not in still:
            # the list was out of date: this review is decided or no longer waiting. Never record it again
            self.refresh_reviews(self.episode)
            QMessageBox.information(self, "Review list updated",
                                    f"{self.REVIEW_NAMES.get(p.review, p.review)} is no longer waiting (it was "
                                    "decided already, or its run moved on). The list now shows what is waiting.")
            return
        if p.review == "programme-start":
            # A start is a choice, not an APPROVED/REJECTED evidence decision.
            self.open_programme_start()
            return
        if p.review == "delivery":   # delivery decisions go through the QC review window
            self.open_delivery_review()
            return
        if p.review == self.services.FRAMES:
            self.open_frames_review()
            return
        name = self.REVIEW_NAMES.get(p.review, p.review)
        title, label, text = self.decision_prompt(p, decision)
        note, ok = QInputDialog.getMultiLineText(self, title, label, text)
        if not ok:
            return
        if not note.strip():
            QMessageBox.warning(self, "Decision not recorded", "The note cannot be empty: it is kept with the "
                                "decision so you, or someone else, can see later why it was made.")
            return
        try:
            path = self.services.decide(self.episode, p, decision=decision, note=note, actor=self.actor)
        except FstkError as exc:
            QMessageBox.warning(self, "Decision not recorded", str(exc))
            return
        self.append_log(f"{decision} recorded: {path}")
        self._log_cleanup(getattr(self.services, "last_cleanup", None))
        self.show_episode(self.episode)
        if decision == "APPROVED" and p.going_on and self._queue_runs_episode(self.episode):
            self.set_banner(f"{name} approved. The run is already past it.", "good")
        elif decision == "REJECTED" and p.going_on and self._queue_runs_episode(self.episode):
            self.set_banner(f"{name} rejected: what was made from it stops and is done again, then it waits for you.",
                            "warn")
        elif decision == "APPROVED":
            self.continue_job(p.job, what=f"{name} approved", step=p.step)
        elif self.ask_redo(name):
            self.continue_job(p.job, what=f"{name} rejected — redoing it")
        else:
            self.set_banner(f"{name} rejected. It is redone the next time this job runs (Make the finished file).", "warn",
                            [("Redo now", lambda: self.continue_job(p.job, what=f"{name} rejected — redoing it"))])

    #: the note an Approve starts with (editable): what a person checked when the automatic checks were unsure
    APPROVE_NOTES: ClassVar[dict[str, str]] = {
        "dvd-alignment": "Checked the flagged spots with Blink: LaserDisc and DVD show the same moments.",
        "cadence-review": "Checked the flagged places: they are real video-shot or edited moments, not a broken "
                          "capture.",
        "retime-audio": "Listened at the flagged places: the 5.1 track lines up with the LaserDisc picture.",
        "ld-clock": "The timing is good to well under one picture frame; the later checks will catch anything real.",
    }

    def _fill_decision_history(self, episode: str) -> None:
        from datetime import datetime

        self.review_history.clear()
        rows: list[dict] = []
        with contextlib.suppress(FstkError, OSError, ValueError, AttributeError):
            rows = self.services.decision_history(episode)
        for d in rows:
            when = d["utc"][:16].replace("T", " ")
            with contextlib.suppress(ValueError):
                when = datetime.fromisoformat(d["utc"].replace("Z", "+00:00")).astimezone().strftime("%d %b %H:%M")
            word = {"APPROVED": "approved", "REJECTED": "rejected"}.get(d["decision"], d["decision"].lower())
            name = self.REVIEW_NAMES.get(d["review"], d["review"])
            note = d["note"].splitlines()[0] if d["note"] else ""
            item = QListWidgetItem(f"{when}  {name}: {word} by {d['actor'] or 'unknown'}"
                                   + (f" — {note[:90]}{'…' if len(note) > 90 else ''}" if note else "")
                                   + (" (imported earlier decision)" if d.get("origin") == "v38" else ""))
            item.setData(Qt.ItemDataRole.UserRole, d)
            item.setToolTip(d["note"] or "(no note)")
            self.review_history.addItem(item)
        if not rows:
            self.review_history.addItem("No decisions recorded yet.")
        self.review_history_toggle.set_label(f"Earlier decisions ({len(rows)})")

    def _open_decision(self, item) -> None:
        """Double-click an earlier decision: the delivery's or digital sound's window again, else its note."""
        d = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(d, dict):
            return
        if d["review"] == "delivery":
            self.open_delivery_review()
            return
        if d["review"].startswith("efm"):
            self.open_efm_review()
            return
        QMessageBox.information(self, self.REVIEW_NAMES.get(d["review"], d["review"]),
                                f"{d['decision'].title()} by {d['actor']} at {d['utc']}\n\n{d['note']}")

    def decision_prompt(self, p, decision: str) -> tuple[str, str, str]:
        """Title, question and starting text of the Approve / Reject note (UI plan #5): the review's name, not its
        id; what happens next; a suggested note on Approve that the person can change."""
        name = self.REVIEW_NAMES.get(p.review, p.review)
        if decision == "APPROVED":
            nxt = self._next_steps(p.job, skip=p.step)
            if p.going_on:
                return (f"Approve {name}", "Your note is kept with the decision. The run has already gone on with this "
                        "result.", self.APPROVE_NOTES.get(p.review, ""))
            return (f"Approve {name}",
                    f"Your note is kept with the decision. After this, the run continues with {nxt}.",
                    self.APPROVE_NOTES.get(p.review, ""))
        return (f"Reject {name}",
                "What was wrong? Your note is kept with the decision. You are then asked whether to measure this "
                "step again now.", "")

    def ask_redo(self, name: str) -> bool:
        """After a rejection: redo the step now? (A method so tests can answer.)"""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle("Redo it?")
        box.setText(f"{name} rejected. Redo this step now?")
        box.setInformativeText("It is measured again from the same files, and you get a new review. If the files "
                               "themselves are wrong (wrong DVD, bad render), fix that first and choose Later.")
        now = box.addButton("Redo now", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Later", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return box.clickedButton() is now

    def continue_job(self, job: str, *, what: str = "Approved", step: str = "") -> bool:
        """Carry on a job that was waiting for a review that has just been approved.

        The run that stopped at the review has ended, so the saved plan is run again: finished steps are kept,
        the approved step is committed and the rest follows. If that job is the one running now it picks the
        approval up by itself; if another run is going, this one is queued and starts when that ends. Returns
        True when the job is running, queued or already picking it up."""
        if not self.episode:
            return False
        path = self.services.job_plan_path(self.episode, job)
        if path is None:
            self.append_log(f"approved, but the plan for job {job} is not saved; use Run plan… to continue")
            self.set_banner(f"{what}, but its plan was not found: press Make the finished file to carry on.", "warn")
            return False
        from fstk.workflow.engine import retired_steps, retired_steps_message

        retired = retired_steps(self.services.job_plan(self.episode, job) or {})
        if retired:
            self.append_log(f"cannot continue job {job}: {retired_steps_message(job, retired)}")
            self.set_banner(f"{what}, but this job was made by an older version of FromStunToKill and cannot run. "
                            "Start a new run: its finished steps are carried over.", "warn",
                            [("Make the finished file", lambda: self.main_run.defaultAction().trigger())])
            return False
        if self.thread is not None and self._running_plan and Path(self._running_plan).parent.name == job:
            self.set_banner(f"{what} — the running job picks it up and carries on.", "good")
            return True
        nxt = self._next_steps(job, skip=step)
        self.append_log(f"continuing job {job} after the approval")
        started = self.start_plan(str(path))
        if started:
            self.set_banner(f"{what} — continuing: {nxt}. Follow it on the Progress tab.", "good")
        else:
            self.set_banner(f"{what} — queued: it continues ({nxt}) as soon as the current run ends.", "info")
        return True

    def _next_steps(self, job: str, skip: str = "") -> str:
        """The steps still to do in a saved job, for the banner and the approval note: person-facing names, in the
        plan's order, without the step just approved (Legion 2026-12-16: "continuing: audio-quality,
        dvd-alignment, encode and 9 more" listed ids alphabetically, the approved step among them)."""
        from fstk.ui.step_help import step_name

        try:
            steps = self.services.job_state(self.episode, job)["steps"]
        except (OSError, ValueError, KeyError, FstkError):
            return "the remaining steps"
        order: list[str] = []
        with contextlib.suppress(OSError, ValueError, KeyError, FstkError, TypeError):
            order = [st["id"] for st in self.services.job_plan(self.episode, job)["steps"]]
        ids = [sid for sid in order if sid in steps] + [sid for sid in steps if sid not in order]
        todo = [sid for sid in ids if steps[sid].get("status") != "passed" and sid != skip]
        if not todo:
            return "the remaining steps"
        names = [step_name(steps[sid].get("stage") or sid, sid) for sid in todo]
        if len(names) <= 3:
            return ", ".join(names[:-1]) + (" and " if len(names) > 1 else "") + names[-1]
        return ", ".join(names[:2]) + f" and {len(names) - 2} more steps"

    def apply_developer_mode(self, on: bool) -> None:
        """Settings › General › Developer mode (owner 2026-12-12): tools for people contributing to the project.
        On: the DVD opening-pack Save icon, "Run a plan file…", commit hashes beside checkpoints, and editable tool
        paths in Settings › Tools."""
        import fstk.build as build

        build.SHOW_COMMIT = on
        self.progress_panel.developer = on
        self.run_button.setVisible(on)

    #: the window's size when it opens (owner 2026-12-21: wider than 1280, so the "What it is doing" text fits)
    DEFAULT_SIZE: ClassVar[tuple[int, int]] = (1480, 820)

    def default_size(self) -> tuple[int, int]:
        """``DEFAULT_SIZE``, made smaller where the screen is (it always fits with a margin)."""
        from PySide6.QtGui import QGuiApplication

        w, h = self.DEFAULT_SIZE
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            w, h = min(w, avail.width() - 40), min(h, avail.height() - 40)
        return max(w, 900), max(h, 600)

    def idle_title(self) -> str:
        from fstk.build import RUNNING

        return f"FromStunToKill {RUNNING.label()} — {self.services.profile.machine}"

    def show_about(self) -> None:
        from fstk.build import ROOT, RUNNING, read_build
        from fstk.install.localcopy import source_root

        now = read_build()
        text = f"<b>FromStunToKill</b><br>This window runs <b>{RUNNING.label()}</b>.<br>"
        if self.services.app_prefs().get("developer_mode"):
            text += f"Commit: {RUNNING.commit or 'unknown'}<br>"
        text += f"App folder: {ROOT}"
        if source_root() is not None:
            text += f"<br>Runs from a copy on this computer, made from {source_root()}"
            with contextlib.suppress(OSError):
                now = read_build(source_root())
        if now.key != RUNNING.key:
            text += f"<br><br>The folder now holds <b>{now.label()}</b>: restart the app to use it."
        from fstk.ui.about import AboutDialog

        AboutDialog(text, self).exec()

    def busy_here(self, *, ignore_downloads: bool = False) -> bool:
        """Something runs in this app: a window run, or a queue item. ``ignore_downloads``: for a restart, which
        may stop work that is only downloading (it resumes from what is on disk; owner 2026-12-02: downloads never
        factor into a restart)."""
        queue_busy = getattr(self, "queue_runner", None) is not None and \
            self.queue_runner.busy(ignore_downloads=ignore_downloads)
        window_busy = self.thread is not None and not (ignore_downloads and self._window_run_downloading_only())
        return window_busy or queue_busy

    def _all_paused(self) -> bool:
        """Everything that runs here was paused by the person."""
        engine = getattr(self.worker, "engine", None) if self.worker is not None else None
        runner = self.queue_runner
        if self.thread is None and not runner.active:
            return False
        return (self.thread is None or bool(engine is not None and engine.paused)) \
            and all(runner.is_paused(i) for i in list(runner.active))

    def _window_run_downloading_only(self) -> bool:
        """This window's own run has only downloads running (nothing else started yet, or nothing else left)."""
        from fstk.stages.base import get_stage

        engine = getattr(self.worker, "engine", None) if self.worker is not None else None
        steps = (getattr(engine, "state", None) or {}).get("steps") or {}
        running = [sid for sid, st in steps.items() if st.get("status") == "running"]
        try:
            plan = {s["id"]: s["stage"] for s in engine.plan["steps"]} if engine is not None else {}
            return bool(running) and all(get_stage(plan[sid]).resource == "network" for sid in running)
        except Exception:      # unknown: treat as real work
            return False

    def _follow_dvd_copies(self) -> None:
        """Say how each DVD copy goes: its percentage in the banner it started with, then how it ended."""
        for episode, job in list(self.services.dvd_copies.items()):
            text = job.line()[:1].upper() + job.line()[1:] + "."
            shown = getattr(self, "_dvd_banner", "")
            if job.active:
                if episode == self.episode and (not self.banner.isVisible() or self.banner.text() in (shown, "")):
                    self._dvd_banner = text
                    self.set_banner(text, "info")
                continue
            if job.told:
                continue
            job.told = True
            self._dvd_banner = ""
            short = episode.split(":")[-1]
            if shown and self.banner.text() == shown:
                self.banner.setVisible(False)
            if job.state == "done":
                self.append_log(f"{short}: the DVD is in the working folder: {job.path}")
                if episode == self.episode:
                    self.set_banner(f"{short}: the DVD is in the working folder and is used from there.", "good")
            elif job.state == "failed":
                self.append_log(f"{short}: the DVD was not copied: {job.error}", "warn")
                if episode == self.episode:
                    self.set_banner(f"{short}: the DVD was not copied into the working folder: {job.error}. The run reads it "
                                    "where it is.", "warn", [("Try again", lambda *_, e=episode: self.copy_dvd(e))])

    def copy_dvd(self, episode: str) -> None:
        with contextlib.suppress(FstkError, OSError):
            self.services.start_dvd_copy(episode, actor=self.actor)

    @staticmethod
    def _sending_words(row: dict) -> str:
        """The episode list's words for files on their way to another computer."""
        if row["what"] == "sent":
            return f"files sent, {row['to']} checks them"
        share = f" {row['done'] / row['total']:.0%}" if row["total"] else ""
        return f"files being sent{share}"

    def show_sending(self) -> None:
        """Every couple of seconds: what other computers fetch from this one, in the episode list, the banner and the
        shared status, as the receiving computer shows it."""
        before = self._sending
        now = self._sending = {r["episode"]: r for r in self.services.sending_episodes()}
        if not now and not before:
            return
        for episode in {**before, **now}:
            self._label_episode_of(episode)
        if set(before) != set(now):
            self.publish_machine_status()                    # the other machines see it start and end right away
        ours = bool(self._sending_said) and self.banner.text() == self._sending_said
        if ours and self.banner.isHidden() and self.banner.closed_text == self._sending_said:
            self._sending_closed |= set(before)              # closed by hand
        self._sending_closed &= set(now)
        row = next((r for ep, r in now.items() if ep not in self._sending_closed), None)
        if row is None:
            if ours and not now:
                self.banner.setVisible(False)
            return
        if not self.banner.isHidden() and not ours:
            return                                           # something else is being said there
        if row["what"] == "sent":
            text = f"{row['episode']}'s media are all on {row['to']}, which checks them."
        else:
            text = f"Sending {row['episode']}'s media to {row['to']}: {row['line']} ({row['name']})."
        self._sending_said = f"{text} Keep FromStunToKill open here until it has them."
        self.set_banner(self._sending_said, "info", self.cancel_handoff_buttons(row["episode"]) if row["what"] != "sent" else [])

    def cancel_handoff_buttons(self, episode: str) -> list:
        """The banner's button on a hand-off that is under way."""
        def ask() -> None:
            self.select_episode(episode)
            if self.episode == episode:
                self.handoff_cancel.ask()

        return [("Cancel the hand-off…", ask)]

    def transfers_here(self) -> list[str]:
        """Files being copied by this app right now, one line each: a hand-off's media being brought over or sent
        into the shared folder, and files another machine is fetching from this one (a direct hand-off)."""
        lines = []
        for episode, p in list((getattr(self, "_media_progress", None) or {}).items()):
            way = "bringing over" if p.get("how") == "bring" else "sending"
            total = int(p.get("total") or 0)
            size = f" ({int(p.get('done') or 0) / 2**30:,.1f} of {total / 2**30:,.1f} GiB)" if total else ""
            if total and p.get("rate") is not None:
                from fstk.core.rate import line

                size = f" ({line(p['rate'])})"
            lines.append(f"{way} {episode}'s media{size}")
        lines += [job.line() for job in list(self.services.dvd_copies.values()) if job.active]
        with contextlib.suppress(Exception):
            whole = {r["episode"]: r for r in self.services.sending_episodes()}
            files = self.services.media_server_sending()
            for ep in dict.fromkeys(s["episode"] for s in files if s.get("episode") in whole):
                lines.append(f"sending {ep}'s media to {whole[ep]['to']} ({whole[ep]['line']})")
            for s in files:
                if s.get("episode") in whole:
                    continue
                total = int(s.get("total") or 0)
                size = f" ({int(s.get('done') or 0) / 2**30:,.1f} of {total / 2**30:,.1f} GiB)" if total else ""
                if total and s.get("line"):
                    size = f" ({s['line']})"
                verb = "checking" if s.get("what") == "checking" else "sending"
                lines.append(f"{verb} {s.get('name')} for another machine ({s.get('peer')}){size}")
        return lines

    def check_awake(self) -> bool:
        """Hold off sleep while something runs or moves here, on mains power, unless paused or switched off
        (Settings > General). Returns whether it is held."""
        from fstk.tools.keepawake import plugged_in

        try:
            working = (self.busy_here() and not self._all_paused()) or bool(self.transfers_here())
            wanted = working and bool(self.services.app_prefs().get("keep_awake")) and plugged_in()
        except Exception:
            LOG.exception("keep-awake check")
            wanted = False
        return self.keep_awake.update(wanted)

    def _closing(self) -> None:
        """The window is going: stop what runs beside it."""
        self._closed = True
        self.services.seen.on_change = None
        self._files_known.stop()
        self.awake_watch.stop()
        self.send_watch.stop()
        if getattr(self, "hang_watch", None) is not None:
            self.hang_watch.stop()
        self.keep_awake.release()
        if self.catalog_worker is not None:
            self.catalog_worker.cancel.set()

    def busy_or_moving(self) -> bool:
        """Work runs here, or files are being transferred: "Restart when idle" waits for both. A download from the
        Archive does not count: the restart stops it and it resumes after the relaunch."""
        return self.busy_here(ignore_downloads=True) or bool(self.transfers_here())

    def _look_for_new_code(self) -> None:
        """Every two minutes, off the window's thread: the app's folder is often a network share, and one slow answer
        out of its 190 files stopped the whole window (Minty 2026-12-23). One look at a time: while the share does not
        answer, no further looks pile up."""
        from fstk.ui.machines_view import load_async

        if self._code_looking:
            return
        self._code_looking = True
        load_async(self._code_facts, self._code_seen, self)

    def _code_seen(self, facts: object) -> None:
        self._code_looking = False
        if not self._closed and isinstance(facts, tuple):
            self.check_code_updated(facts)

    @staticmethod
    def _code_facts() -> tuple | None:
        """(build, stamp) of the app's folder now; None when it is out of reach."""
        from fstk.build import read_build
        from fstk.install.localcopy import readable, source_root, watched_root

        root = watched_root()
        if source_root() is not None and not readable(root):
            return None                                   # the share is out of reach: nothing to compare with
        return read_build(root), code_stamp(root / "src" / "fstk")

    def check_code_updated(self, facts: tuple | None = None) -> bool:
        """The app's files changed since it started (a sync): offer a restart now (nothing running) or once the queue
        is idle (the queue carries on after a restart). ``facts``: what ``_code_facts`` read (None: read it here)."""
        from fstk.build import RUNNING

        facts = facts or self._code_facts()
        if facts is None:
            return False
        now, stamp = facts
        if stamp == self._code_at_start and now.key == RUNNING.key:
            return False
        # a sync may still be writing: act only once two checks in a row (two minutes apart) see the same files
        seen, self._update_seen = getattr(self, "_update_seen", None), (stamp, now.key)
        if seen != (stamp, now.key):
            LOG.info("the app's files are changing (%s); waiting for them to settle", now.text())
            return False
        failed = self._local_copy_failed(now)
        if failed:
            return False
        self.code_watch.stop()
        newer = f"A newer version ({now.label()})" if now.key != RUNNING.key else "A newer version"
        self._new_version = now.label()
        LOG.info("the app's folder now holds %s (this window runs %s)", now.text(), RUNNING.text())
        self.append_log(f"the app's folder now holds {now.label()} (this window runs {RUNNING.label()}); restart to "
                        "use it")
        busy = self.busy_or_moving()
        text = (f"{newer} of FromStunToKill is in the app's folder; this window runs {RUNNING.label()}. "
                + ("Restart when the step running now is done: finished steps are kept and the queue carries on "
                   "from the next one." if busy else "Restart to use it."))
        actions = [("Restart when idle", self.restart_when_idle)] if busy else [("Restart now", self.restart_app)]
        self.set_banner(text, "warn", actions, kind="app")
        if self.services.app_prefs().get("restart_when_idle"):
            self.restart_when_idle()
        return True

    def _local_copy_failed(self, now) -> str | None:
        """The launcher could not refresh the local copy to ``now``: a restart would start the old copy again and the
        app would restart every few minutes (Mac 2026-12-13, 80 minutes). Say so once and do not restart for it."""
        from fstk.build import RUNNING, Build
        from fstk.install.localcopy import refresh_error, source_root

        if source_root() is None:
            return None
        err = refresh_error()
        failed_build = Build.from_dict(err.get("build")) if err else None
        if failed_build is None or failed_build.key != now.key:
            return None
        why = str(err.get("error") or "unknown reason")
        if getattr(self, "_copy_failed_said", None) != now.key:
            self._copy_failed_said = now.key
            LOG.warning("not restarting for %s: the copy on this machine could not be updated (%s)", now.text(), why)
            self.set_banner(f"{now.label()} is in the app's folder, but the copy of the app on this machine could not "
                            f"be updated ({why}). This window keeps running {RUNNING.label()}. Turn the local copy "
                            "off and on in Settings › General, or start the app through its launcher, to try again.",
                            "warn", kind="app")
        return why

    def restart_when_idle(self) -> None:
        """Restart at the end of the step running now (owner 2026-12-01: not at the end of the whole intake or
        delivery): no further step starts, the running item waits in the queue again, and once nothing runs or
        copies the app restarts; the queue (saved as running) carries on from the next step after the relaunch."""
        if not self.busy_or_moving():
            self.restart_app()
            return
        if getattr(self, "_idle_watch", None) is None:
            self._idle_watch = QTimer(self)
            self._idle_watch.setInterval(10_000)
            self._idle_watch.timeout.connect(self._restart_if_idle)
        self._idle_watch.start()
        if getattr(self, "queue_runner", None) is not None:
            with contextlib.suppress(Exception):
                self.queue_runner.wind_down()           # the step running now finishes; nothing after it starts
        if self.worker is not None and getattr(self.worker, "engine", None) is not None:
            self.worker.engine.wind_down.set()
        self.append_log("will restart when the step running now and any file transfers have finished; the queue "
                        "carries on from the next step after the restart")
        self.set_banner("Will restart with the new version when the step running now has finished (and any file "
                        "transfers; an item you Start anyway in the Queue tab runs to its end first). Downloads do "
                        "not hold it up: they carry on after the restart. The queue then carries on from the next "
                        "step by itself.", "info",
                        [("Don't restart", self.cancel_restart_when_idle)], kind="app")

    def _held_for_update(self, episode: str | None) -> str:
        """How the app's waiting restart affects the episode's run: "held", "last-step" or ""."""
        runner = getattr(self, "queue_runner", None)
        if not episode or runner is None or not runner.hold_new:
            return ""
        holds = [runner.restart_hold(i) for i in list(runner.store.items) if i.episode == episode]
        return next((h for h in ("last-step", "held") if h in holds), "")

    def update_pause(self) -> tuple[str, str] | None:
        """What the Progress tab says while the app's own update holds the episode on screen: (headline, a line under
        it). Owner 2026-12-24, on S02E06 reading "Stopped at Encode video: the run was interrupted; run again to
        continue": "that's the update pause - make that clearer"."""
        how = self._held_for_update(self.episode)
        if not how:
            return None
        new = getattr(self, "_new_version", "") or "the new version"
        if how == "last-step":
            return "", f"after this step the app updates to {new} and carries on by itself"
        runner, waits = self.queue_runner, []
        for i in list(runner.store.items):
            if runner.restart_hold(i) == "last-step":
                waits.append(f"{i.episode.split(':')[-1]}'s running step")
        moving = [e.split(":")[-1] for e in (getattr(self, "_media_progress", None) or {})]
        waits += [f"{e}'s files to finish copying" for e in moving]
        if not moving and self.transfers_here():
            waits.append("a file transfer to finish")
        name = ""
        if self.tracker is not None:
            step = next((s for s in self.tracker.steps.values() if not s.done), None)
            name = self.progress_panel.step_label(step) if step is not None else ""
        why = f"The app updates to {new} " + (f"when nothing is in the way: it waits for {' and '.join(waits)}." if waits
                                              else "in a moment.")
        return (f"Paused for an app update; continues by itself{f' with {name}' if name else ''}",
                f"{why} You don't have to do anything. To go on before that: Queue tab › Start anyway")

    def cancel_restart_when_idle(self) -> None:
        if getattr(self, "_idle_watch", None) is not None:
            self._idle_watch.stop()
        if getattr(self, "queue_runner", None) is not None:
            with contextlib.suppress(Exception):
                self.queue_runner.resume_new()          # the running items carry on with their next steps
        if self.worker is not None and getattr(self.worker, "engine", None) is not None:
            self.worker.engine.wind_down.clear()
        self._app_notice = None
        self.set_banner("Not restarting. Restart the app yourself to use the new version.", "info")

    def _restart_if_idle(self) -> None:
        if not self.busy_or_moving():               # a file transfer would be cut off (owner 2026-12-01)
            self._idle_watch.stop()
            self.restart_app()
        elif self._held_for_update(self.episode):
            self.update_progress()                  # what it still waits for
            self._label_episode_of(self.episode)

    def restart_app(self) -> None:
        """Start a fresh copy of the app and close this one (only when nothing is running here)."""
        if self.busy_here(ignore_downloads=True):
            QMessageBox.information(self, "Work is running", "Restart the app after the running work ends, or use "
                                    "“Restart when idle”.")
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            why = preflight_new_copy()
        finally:
            QApplication.restoreOverrideCursor()
        if why:
            LOG.warning("restart: the new copy would not start: %s", why)
            self.append_log(f"not restarting: the version in the app's folder does not start yet ({why}); it is "
                            "checked again in a few minutes", "warn")
            self.set_banner(f"Not restarting yet: the version in the app's folder does not start ({why}). If it is "
                            "still being copied in, this clears by itself; the app checks again in a few minutes.",
                            "warn", kind="app")
            self._update_seen = None                     # watch again; a later, complete copy is offered anew
            self.code_watch.start()
            return
        LOG.info("action restart-app")
        self._restarting = True                          # closeEvent starts the new copy once this one has let go
        if not self.close():
            self._restarting = False

    def _start_new_copy(self) -> None:
        """Restart, second half: this window has stopped its work and released the queue; start the fresh copy.
        On macOS and Linux the new copy runs in a session of its own, and what it prints before its log is set up
        goes to fstk-restart.log in the log folder (debug bundles carry it), so a copy that dies at once leaves a trace."""
        if os.name != "nt":
            try:
                pid = launch_new_copy()
                LOG.info("restart: started the new copy, pid %s", pid)
            except OSError as exc:
                LOG.warning("restart: could not start a new copy of the app: %s", exc)
                QMessageBox.warning(self, "Could not restart", "Start FromStunToKill again yourself.")
            return
        args = restart_command()
        if not QProcess.startDetached(args[0], args[1:]):
            LOG.warning("restart: could not start a new copy of the app")
            QMessageBox.warning(self, "Could not restart", "Start FromStunToKill again yourself.")

    def set_banner(self, text: str, tone: str = "info", actions=(), kind: str = "event") -> None:
        """Say what just happened (``kind="event"``) or what needs doing next (``"needs"``), with buttons.
        ``kind="app"``: a notice about the app itself (a newer version, a restart waiting). It is kept: an
        episode's own message may take the slot for a while, and once that clears the notice comes back (owner
        2026-12-12: saving Settings cleared "Will restart…")."""
        if kind == "app":
            self._app_notice = (text, tone, list(actions))
            self.banner.closed_app_notice = False
        self._banner_about = self.episode                 # an event is about the episode on screen when it happened
        self.banner.show_message(text, tone, actions, kind)

    def clear_app_notice(self) -> None:
        self._app_notice = None
        if self.banner.kind == "app":
            self.banner.setVisible(False)

    def _needs_you(self, episode: str) -> None:
        """The banner's standing message for this episode: a review waiting, or a step that stopped the run.
        A message about something that just happened is left alone; a standing one that no longer applies goes."""
        msg, tn, actions = "", "info", []
        open_checks = [p for p in getattr(self, "_pending", []) if p.after]       # a finished episode's: holds nothing up
        pending = [p for p in getattr(self, "_pending", []) if not p.after]
        snap = self.tracker.snapshot() if self.tracker is not None else None
        if pending:
            p = pending[0]
            name = self.REVIEW_NAMES.get(p.review, p.review)
            more = f" (and {len(pending) - 1} more)" if len(pending) > 1 else ""
            msg, tn = f"{name} is waiting for your review{more}.", "info"
            if p.going_on:
                msg = (f"{name}: look at it when you can{more}. The run works on with this result; if you reject it, "
                       "what was made from it is done again.")
            actions = [("Review now", self.open_first_review)]
        elif self.thread is None and not self._queue_runs_episode(episode) and \
                (stuck := self.services.approved_not_continued(episode)):
            from fstk.ui.step_help import step_name

            job, _sid, stage = stuck[0]
            msg, tn = (f"{step_name(stage)} was approved (or no longer needs a review), but its run has not carried "
                       "on yet (the decision is on record).", "warn")
            actions = [("Continue", lambda j=job: self.continue_job(j, what="Approved"))]
        elif snap is not None and (problems := self._banner_problems(snap, episode)) and self.thread is None:
            worst = problems[0]
            label = self.progress_panel.step_label(worst)
            issue = _in_brief((worst.detail or "").splitlines()[0]) if worst.detail else ""
            word = {"failed": "failed", "blocked": "is blocked", "interrupted": "was interrupted",
                    "stale": "is out of date"}[worst.status]
            msg = f"{label} {word}" + (f": {issue}" if issue else ".")
            tn = "bad" if worst.status == "failed" else "warn"
            row = list(self.tracker.steps).index(worst.id)
            actions = [("Show details", lambda r=row: self.progress_panel.show_message(r))]
            if worst.status == "blocked" and (space := self._space_message(episode, label, worst.detail or "")):
                msg = space
                actions.insert(0, ("Check again now", self.recheck_space))
            if worst.id == "programme-start" and worst.status == "blocked":
                # waiting for the person's choice, not broken (owner 2026-12-10)
                msg, tn = ("Choose where the program starts: one picture per second of the first two minutes, or "
                           "include everything.", "info")
                actions = [("Choose the start…", self.open_programme_start),
                           ("Include everything", lambda e=episode: self.include_everything(e))]
                with contextlib.suppress(FstkError, OSError, ValueError):
                    if self.services.programme_start_view(episode).get("later_side"):
                        msg = ("Choose where this side starts after the previous one: one picture per second of its "
                               "first two minutes, or cut only black at the side change.")
                        actions.insert(1, ("Cut black at the side change",
                                           lambda e=episode: self.side_change_start(e)))
            elif worst.id == "video-trim" and worst.status == "blocked" and "Program start" in (worst.detail or ""):
                # an older delivery job with no programme-start step: run the step rather than send the person to
                # an empty window (DS9 S04E15, 2026-12-10)
                msg, tn = ("The program start was not found on its own: choose it from one picture per second of "
                           "the first two minutes, or include everything.", "info")
                actions = [("Choose the start…", self.open_programme_start),
                           ("Include everything", lambda e=episode: self.include_everything(e))]
            elif worst.id == "rf-decode" and worst.status == "blocked" and "NTSC or PAL" in (worst.detail or ""):
                msg, tn = "Raw RF captures: is this disc NTSC or PAL? ld-decode has to be told.", "info"
                actions = [(s_, lambda e=episode, s_=s_: self.set_rf_system(e, s_)) for s_ in ("NTSC", "PAL")]
            elif worst.id == "episode-splits" and worst.status == "blocked":
                msg, tn = ("Choose where each episode on this side starts: keep the suggested points (the black "
                           "between episodes), or pick them from the pictures.", "info")
                actions = [("Use the suggested points", lambda e=episode: self.keep_suggested_splits(e)),
                           ("Choose…", self.open_splits)]
            elif worst.id == "programme-end" and worst.status == "blocked":
                msg, tn = ("Choose where this side ends before the next one: one picture per second of its last two "
                           "minutes, or cut only black at the side change.", "info")
                actions = [("Choose the end…", self.open_programme_end),
                           ("Cut black at the side change", lambda e=episode: self.side_change_end(e))]
            elif worst.id == "sound" and worst.status == "blocked" and "choose the sound" in (worst.detail or ""):
                msg, tn = ("This disc has digital and analogue sound: deliver one, or both as separate tracks.",
                           "info")
                actions = [("Digital", lambda e=episode: self.set_sound(e, "digital")),
                           ("Analogue", lambda e=episode: self.set_sound(e, "analogue")),
                           ("Both as separate tracks", lambda e=episode: self.set_sound(e, "all"))]
            elif (worst.id == "picture" and worst.status == "blocked"
                  and "choose how the picture is delivered" in (worst.detail or "")):
                msg, tn, actions = self._picture_banner(episode)
            elif fix := self._step_to_redo(worst.id, worst.detail or ""):
                msg = self._redo_words(label, fix)
                actions.append((f"Restart from “{self._name_of(fix)}”", lambda sid=fix: self.restart_step(sid)))
            elif self.progress_panel.can_restart(worst.id, worst.status):
                actions.append(("Restart from here", lambda sid=worst.id: self.restart_step(sid)))
            else:                                       # the steps before it need doing again first
                actions.append(("Run again", lambda: self.main_run.defaultAction().trigger()))
        if not msg and episode == self.episode:
            # nothing else needs the person: the unanswered "delete the captures?" prompt stands (CP158, Legion
            # S02E22: put up when the stack passed, lost 17 s later to a restart-when-idle, then never shown again
            # because a review or the "interrupted" banner always held the slot)
            frozen = True
            with contextlib.suppress(FstkError, OSError, ValueError):
                frozen = bool(self.services.frozen_reason(episode))
            prompt = None if frozen else self._capture_prompt(episode)
            if prompt is None and not frozen:
                prompt = self._rf_prompt(episode)
            if prompt is not None:
                msg, tn, actions = prompt
            elif open_checks:
                msg = self._unchecked_words(episode, open_checks[0])
                actions = [("Check it now", self.open_first_review)]
        notice = getattr(self, "_app_notice", None)
        if msg:
            if self.banner.kind != "event" or self.banner.isHidden():
                self.set_banner(msg, tn, actions, kind="needs")
        elif notice is not None and not self.banner.closed_app_notice:
            if self.banner.kind == "needs" or self.banner.isHidden():
                self.banner.show_message(*notice, "app")
        elif self.banner.kind == "needs":
            self.banner.setVisible(False)

    def _unchecked_words(self, episode: str, p) -> str:
        """An episode finished with "Skip human reviews" on: what is still open to look at."""
        from fstk.ui.step_help import step_name

        skipped = [step_name(s) for s in self.services.skipped_reviews(episode, p.job)]
        also = f" Also not reviewed on the way: {', '.join(skipped)}." if skipped else ""
        return ("Finished without your check (reviews are skipped). Look at the picture and the sync when you are ready; "
                f"you can still correct the timing or restart a step.{also}")

    def _queue_runs_episode(self, episode: str) -> bool:
        item = self.services.queue_item(episode)
        return item is not None and item.status == "running"

    def _banner_problems(self, snap, episode: str | None = None) -> list:
        """The steps the banner may name: not a step blocked only because a step before it has not run yet (the table
        still shows it as blocked; the banner names the step that holds it up, or nothing while that one runs).

        Nor a step left "interrupted" while the episode's queue item is waiting or running: the queue carries on
        from it by itself (CP157, Legion 2026-12-07: after a restart-when-idle the window showed the episode just
        before the queue resumed, and "Film cadence was interrupted." stayed up while cadence ran). The same for one that is
        out of date: the run does it again in its turn (S01E02, 2026-12-30)."""
        after = {s["id"]: s.get("after") or [] for s in (self.tracker.plan.get("steps") or [])}
        status = {s.id: s.status for s in snap.steps}
        carries_on = bool(episode) and self._queue_carries_on(episode)
        return [s for s in snap.failed
                if not (s.status == "blocked" and any(status.get(d) != "passed" for d in after.get(s.id, [])))
                and not (s.status in ("interrupted", "stale") and carries_on)]

    def _step_to_redo(self, step_id: str, issue: str) -> str | None:
        """The earlier step to do again when the check of the finished file failed on what that step made. Running the
        check again reads the same sound and fails again (S02E13 on the Mac, S01E08 on the Legion: the banner's "Restart
        from here" did only that). None: the failed step itself is the one to run again."""
        if self.tracker is None:
            return None
        steps = self.tracker.plan.get("steps") or []
        if step_id == "pair-join" and _takes_the_other_size(str(self.tracker.plan.get("episode")), issue):
            made_by = "video-quality"
        elif "retime output gaps" in issue and any(          # the gate's name in stages/qc.py
                s["id"] == step_id and s.get("stage") == "qc-report" for s in steps):
            made_by = "dvd-retime"
        else:
            return None
        redo = next((s["id"] for s in steps if s.get("stage") == made_by), None)
        if redo is None or redo not in self.tracker.steps:
            return None                                    # made by an earlier run: this one cannot do it again
        return redo if self.progress_panel.can_restart(redo, self.tracker.steps[redo].status) else None

    def _redo_words(self, label: str, redo: str) -> str:
        if redo == "video-quality":
            return (f"{label}: the two parts have different picture sizes, so they cannot be joined yet. Run “{self._name_of(redo)}” "
                    "again here: this part then takes the other part's size, which stays as it is. About an hour, then approve "
                    "this part's file again and the join follows.")
        return (f"{label} failed: the DVD 5.1 does not line up with the LaserDisc sound everywhere. Checking again does not "
                f"help; “{self._name_of(redo)}” has to run again. The picture is kept.")

    def _queue_carries_on(self, episode: str) -> bool:
        """The episode's queue item is running or waiting its turn (it will carry on without the person)."""
        from fstk.workflow.queue import HELD, QUEUED, RUNNING

        try:
            item = self.services.queue_item(episode)
        except (FstkError, OSError, ValueError):
            return False
        return item is not None and item.status in (QUEUED, RUNNING, HELD)

    def open_first_review(self) -> None:
        """"Review now": the Reviews tab on the first waiting review (the A/V check opens its own window)."""
        pending = getattr(self, "_pending", [])
        if not pending:
            return
        if pending[0].review == "delivery":
            self.open_delivery_review()
            return
        if pending[0].review == self.services.FRAMES:
            self.open_frames_review()
            return
        self.tabs.setCurrentWidget(self.review_page)
        self.reviews.setCurrentRow(0)

    def _log_cleanup(self, doc: dict | None) -> None:
        """After the final output is approved: what was cleared away (files of attempts that cannot be reused)."""
        if not doc:
            return
        if doc.get("error"):
            self.append_log(f"leftover files were not removed: {doc['error']}")
            return
        if not doc["removed"]:
            self.append_log("final output approved: no leftover files to remove")
            return
        self.append_log(f"final output approved: removed {len(doc['removed'])} leftover file(s), "
                        f"{doc['bytes'] / 2**30:.1f} GiB (list: {doc.get('report')})")
        for x in doc["removed"]:
            self.append_log(f"  removed {x['path']} — {x['why']}")

    def on_delivery_decided(self, path: str) -> None:
        import json

        self.append_log(f"delivery decision recorded: {path}")
        self._log_cleanup(getattr(self.services, "last_cleanup", None))
        if self.episode:
            self.show_episode(self.episode)
        try:
            doc = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            doc = {}
        self.raise_()
        self.activateWindow()
        job = (doc.get("extra") or {}).get("job")
        if doc.get("decision") == "APPROVED" and job and self._job_is_done(job):
            self.set_banner("Checked and approved. The episode was already finished; nothing runs again.", "good")
        elif doc.get("decision") == "APPROVED":
            self.continue_after_delivery_decision(job)
        else:
            self.set_banner("Delivery rejected; your reason is recorded. Nothing runs by itself: fix what was "
                            "wrong, then use Restart from here on the step to redo, or press Make the finished "
                            "file.", "info")

    def _job_is_done(self, job: str) -> bool:
        with contextlib.suppress(OSError, ValueError, FstkError):
            steps = self.services.job_state(self.episode, job).get("steps") or {}
            return bool(steps) and all(st.get("status") == "passed" for st in steps.values())
        return False

    def continue_after_delivery_decision(self, job: str | None = None) -> None:
        """The QC window recorded an approval: continue the job whose delivery review it answered — the job the
        approval names. (It used to look the job up among the waiting reviews; since CP134 an approved review is no
        longer listed as waiting, so S02E11 stayed at QC after its delivery was approved, 2026-12-02.)"""
        if not self.episode:
            return
        if job:
            self.continue_job(job, what="Delivery approved")
            return
        for pending in self.services.pending_reviews(self.episode):       # an approval without its job (older)
            if pending.review == "delivery":
                self.continue_job(pending.job, what="Delivery approved")
                return
        self.set_banner("Delivery approved, but the run it answers was not found: press Make the finished file to carry on.",
                        "warn", [("Make the finished file", lambda: self.main_run.defaultAction().trigger())])

    # ---------------------------------------------------------------- review windows
    def open_dvd(self) -> None:
        from fstk.ui.dvd import DvdDialog

        if not self.episode:
            QMessageBox.information(self, "DVD", "Select an episode first.")
            return
        LOG.info("action open-dvd episode=%s", self.episode)
        dlg = DvdDialog(self.services, self.episode, self.actor, self)
        dlg.exec()
        if dlg.changed:
            self.append_log(f"DVD for {self.episode}: " + str(self.services.dvd_status(self.episode)))
            self.show_episode(self.episode)
            if self.services.dvd_status(self.episode)["state"] != "unset":
                self.auto_share.dvd_chosen(self.episode)

    def open_efm_review(self):
        from fstk.ui.reviews import EfmCaptureReview

        if not self.episode:
            return None
        dlg = EfmCaptureReview(self.services, self.episode, parent=self)
        dlg.plan_ready.connect(lambda path: self.run_from_window(path, "EFM capture chosen", dlg))
        dlg.open()
        return dlg

    def open_programme_start(self):
        """Episode › Program start…: the 120 thumbnails (``ui/programme_start_view.py``)."""
        from fstk.ui.programme_start_view import ProgrammeStartDialog

        if not self.episode:
            return None
        if self._nothing_to_choose(self.services.programme_start_view, self.services.write_programme_start_plan,
                                   "Finding where the program starts", "programme-start"):
            return None
        dlg = ProgrammeStartDialog(self.services, self.episode, parent=self)
        dlg.plan_ready.connect(lambda path: self.run_from_window(path, "Program start chosen", dlg))
        dlg.open()
        return dlg

    def _nothing_to_choose(self, view, write_plan, label: str, step: str) -> bool:
        """No thumbnails yet (the delivery never reached the step, e.g. an older job resumed): nobody should review an
        empty window, so the step is run instead. It makes the thumbnails and waits for the choice (the banner then
        opens them), or passes on its own when there is nothing to choose (owner 2026-12-10). True when it ran."""
        episode = self.episode
        try:
            if view(episode)["thumbs"]:
                return False
            path = write_plan(episode, None)
        except FstkError as exc:
            QMessageBox.warning(self, "Cannot plan delivery", str(exc))
            return True
        if not hasattr(self, "_open_when_ready"):
            self._open_when_ready: set[tuple[str, str]] = set()
        self._open_when_ready.add((str(episode), step))
        self.run_from_window(str(path), label)
        return True

    def open_programme_end(self):
        """Episode › Side end…: the side's last-two-minutes thumbnails (ADR 0017)."""
        from fstk.ui.programme_start_view import ProgrammeEndDialog

        if not self.episode:
            return None
        if self._nothing_to_choose(self.services.programme_end_view, self.services.write_programme_end_plan,
                                   "Making the pictures of the side's end", "programme-end"):
            return None
        dlg = ProgrammeEndDialog(self.services, self.episode, parent=self)
        dlg.plan_ready.connect(lambda path: self.run_from_window(path, "Side end chosen", dlg))
        dlg.open()
        return dlg

    def _rf_prompt(self, episode: str):
        """Every raw RF capture is decoded and the files are still there: offer to delete them, until the person
        deletes or keeps them (owner 2026-12-10: "Offer to delete them")."""
        view = {}
        with contextlib.suppress(FstkError, OSError, ValueError):
            view = self.services.rf_view(episode)
        if not (view.get("rf") and view.get("decoded") and view.get("files")) or view.get("kept"):
            return None
        return (f"The raw RF captures are decoded ({view['bytes'] / 2**30:,.1f} GiB in {view['folder']}). "
                "Delete them to free the space?", "info",
                [("Delete the RF captures…", self.delete_rf_captures),
                 ("Keep them", lambda e=episode: self._keep_rf(e))])

    def _keep_rf(self, episode: str) -> None:
        with contextlib.suppress(FstkError, OSError):
            self.services.keep_rf_captures(episode, actor=self.actor)
        self.banner.setVisible(False)

    def choose_rf_system(self) -> None:
        """Episode › Video system…: NTSC or PAL for ld-decode (ADR 0019)."""
        episode = self.episode
        if not episode:
            return
        view = self.services.rf_view(episode)
        box = QMessageBox(self)
        box.setWindowTitle(f"{episode} — video system")
        box.setText("Is this disc NTSC or PAL?")
        box.setInformativeText("ld-decode has to be told. NTSC: North America and Japan (29.97 frames a second). "
                               "PAL: most of Europe and Australia (25)."
                               + (f"\n\nThe file names say {view['named']}." if view.get("named") else ""))
        picks = {box.addButton(s_, QMessageBox.ButtonRole.AcceptRole): s_ for s_ in ("NTSC", "PAL")}
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        system = picks.get(box.clickedButton())
        if system:
            self.set_rf_system(episode, system)

    def set_rf_system(self, episode: str, system: str) -> None:
        try:
            self.services.set_rf_system(episode, system, actor=self.actor)
        except FstkError as exc:
            QMessageBox.warning(self, "Video system", str(exc))
            return
        self.show_episode(episode)
        self._run_episode_work("intake", self.services.write_intake_plan, "Cannot plan intake")

    def toggle_rf_ac3(self) -> None:
        episode = self.episode
        if not episode:
            return
        on = self.rf_ac3_action.isChecked()
        try:
            self.services.set_rf_ac3(episode, on, actor=self.actor)
        except FstkError as exc:
            QMessageBox.warning(self, "Dolby Digital (AC-3)", str(exc))
            self.rf_ac3_action.setChecked(False)
            return
        tools, tone = self.services.ac3_readiness() if on else ("", "info")
        self.set_banner(f"Dolby Digital (AC-3) {'on' if on else 'off'}: "
                        + ("the next intake decodes the RF with it." if on else "no 5.1 track from the disc.")
                        + (f" {tools}" if tools else ""), tone)

    def delete_rf_captures(self) -> None:
        """Episode › Delete the RF captures…: only when every one is decoded, after the person says yes (owner:
        "Offer to delete them"; never automatic)."""
        episode = self.episode
        if not episode:
            return
        view = self.services.rf_view(episode)
        names = "\n".join(f"  {n} ({b / 2**30:,.1f} GiB)" for n, b in view.get("files") or [])
        if QMessageBox.question(
                self, "Delete the RF captures?",
                f"Every raw RF capture of {episode} is decoded. Delete these from {view.get('folder')}?\n\n{names}\n\n"
                f"This frees {view.get('bytes', 0) / 2**30:,.1f} GiB and cannot be undone: decoding again would need "
                "the RF files.", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        try:
            gone, freed = self.services.delete_rf_captures(episode, actor=self.actor)
        except (FstkError, OSError) as exc:
            QMessageBox.warning(self, "RF captures kept", str(exc))
            return
        self.set_banner(f"{len(gone)} RF capture(s) deleted, {freed / 2**30:,.1f} GiB freed.", "info")
        self.show_episode(episode)

    def toggle_letterbox(self, checked: bool | None = None) -> None:
        """Episode › Crop the letterbox bars: recorded; the next Run to delivery measures the picture again."""
        episode = self.episode
        if not episode:
            return
        on = self.letterbox_action.isChecked() if checked is None else bool(checked)
        try:
            self.services.set_letterbox_crop(episode, on, actor=self.actor)
        except (FstkError, OSError) as exc:
            QMessageBox.warning(self, "Letterbox", str(exc))
            return
        self.set_banner(f"{episode.split(':')[-1]}: letterbox bars {'cut' if on else 'kept'} from the next delivery "
                        "(Make the finished file measures the picture again).", "info")

    def toggle_convert_470m(self, checked: bool | None = None) -> None:
        """Episode › BT.470M → BT.709 Colorspace (ADR 0026): recorded; the next finished file is made with it."""
        episode = self.episode
        if not episode:
            return
        on = self.convert_action.isChecked() if checked is None else bool(checked)
        try:
            self.services.set_convert_470m(episode, on, actor=self.actor)
        except (FstkError, OSError) as exc:
            QMessageBox.warning(self, "Colorspace", str(exc))
            return
        self.say_convert_470m(episode)

    def say_convert_470m(self, episode: str) -> None:
        """After the color choice changed: what the person has to do for the finished file to have it. Ticking the
        setting changes no file by itself (owner 2026-12-22)."""
        name = episode.split(":")[-1]
        try:
            on, needs = self.services.convert_470m(episode), self.services.convert_470m_needs(episode)
        except (FstkError, OSError, ValueError):
            return
        now = f"{name}: BT.470M → BT.709 conversion turned {'on' if on else 'off'}"
        encode = step_name("encode-final")
        button = [("Make the finished file", self.run_delivery)]
        if needs == "remake":
            self.set_banner(f"{now}, but the finished file has not changed yet. Click “Make the finished file” to "
                            f"apply it. The work restarts at the “{encode}” step; “{step_name('remux')}” and "
                            f"“{step_name('qc-report')}” follow. Earlier steps are kept.", "warn", button)
        elif needs == "make":
            self.set_banner(f"{now}. It is applied at the “{encode}” step, which has not run yet. Click “Make the "
                            "finished file” when you are ready.", "info", button)
        elif needs == "running":
            self.set_banner(f"{now}. It is applied at the “{encode}” step. This episode is running or waiting in the "
                            "queue: if that step has already started, click “Make the finished file” again when the "
                            f"run ends, and the work restarts at “{encode}”.", "warn")
        elif needs == "prepare":
            self.set_banner(f"{now}. Nothing to redo: it is applied at the “{encode}” step, after you click “Make "
                            "the finished file”.", "info")
        else:
            self.set_banner(f"{now}. The encoded picture was already made this way, so there is nothing to redo.",
                            "info")
        self._convert_note = (episode, self.banner.text())

    def open_splits(self):
        """Episode › Episodes on this side…: where each episode starts (ADR 0018)."""
        from fstk.ui.splits_view import SplitsDialog

        if not self.episode:
            return None
        dlg = SplitsDialog(self.services, self.episode, parent=self)
        dlg.plan_ready.connect(lambda path: self.run_from_window(path, "Episode starts chosen", dlg))
        dlg.open()
        return dlg

    def keep_suggested_splits(self, episode: str | None = None) -> None:
        episode = episode or self.episode
        if not episode:
            return
        try:
            path = self.services.write_splits_plan(episode, accept=True)
        except FstkError as exc:
            QMessageBox.warning(self, "Episode starts not recorded", str(exc))
            return
        self.run_from_window(str(path), "Keeping the suggested episode starts")

    def side_change_end(self, episode: str | None = None) -> None:
        episode = episode or self.episode
        if not episode:
            return
        try:
            path = self.services.write_programme_end_plan(episode, "auto")
        except FstkError as exc:
            QMessageBox.warning(self, "Side end not recorded", str(exc))
            return
        self.run_from_window(str(path), "Cutting only black at the side change")

    def side_change_start(self, episode: str | None = None) -> None:
        episode = episode or self.episode
        if not episode:
            return
        try:
            path = self.services.write_programme_start_plan(episode, "auto")
        except FstkError as exc:
            QMessageBox.warning(self, "Program start not recorded", str(exc))
            return
        self.run_from_window(str(path), "Starting at the side's first picture")

    def include_everything(self, episode: str | None = None) -> None:
        """The banner's "Include everything": keep the disc from its first frame, no review."""
        episode = episode or self.episode
        if not episode:
            return
        try:
            path = self.services.write_programme_start_plan(episode, "all")
        except FstkError as exc:
            QMessageBox.warning(self, "Program start not recorded", str(exc))
            return
        self.run_from_window(str(path), "Including everything from the first frame")

    def choose_pressing(self):
        """Episode › Disc setup › Pressing…: the captures of one pressing, by language (ADR 0027)."""
        from fstk.ui.pressingdialog import PressingDialog

        episode = self.episode
        if not episode:
            return None
        empty = {"captures": [], "language": "en", "chosen": None, "marks": {}, "counts": {}, "archive": False,
                 "read": True, "redo": False, "used": False}
        dlg = PressingDialog(episode, empty, self)
        dlg.load(self.services, episode)
        dlg.accepted.connect(lambda: self.use_pressing(episode, dlg.chosen(), dlg.marks(), redo=dlg.redo()))
        dlg.open()
        return dlg

    def use_pressing(self, episode: str, language: str, marks: dict[str, str], *, redo: bool) -> None:
        from fstk.workspace.pressing import name_of

        LOG.info("action pressing episode=%s language=%s marks=%d redo=%s", episode, language, len(marks), redo)
        try:
            self.services.set_pressing(episode, language, marks, actor=self.actor)
            path = self.services.restart_for_pressing(episode, actor=self.actor) if redo else None
        except (FstkError, OSError, ValueError) as exc:
            QMessageBox.warning(self, "Pressing", str(exc))
            return
        code = episode.split(":")[-1]
        if path is None:
            self.set_banner(f"{code} uses the {name_of(language)} pressing.", "info")
            self.show_episode(episode)
            return
        self.append_log(f"{episode}: {name_of(language)} pressing; preparing it again from those captures")
        self.start_plan(str(path))

    def choose_sound(self) -> None:
        """Episode › Sound…: digital, analogue, or both as separate tracks."""
        episode = self.episode
        if not episode:
            return
        box = QMessageBox(self)
        box.setWindowTitle(f"{episode} — sound")
        box.setText("This disc has digital and analogue sound. Which should the delivered file carry?")
        box.setInformativeText("Both: the digital sound is the main (default) track, the analogue sound a second one.")
        picks = {box.addButton("Digital", QMessageBox.ButtonRole.AcceptRole): "digital",
                 box.addButton("Analogue", QMessageBox.ButtonRole.AcceptRole): "analogue",
                 box.addButton("Both as separate tracks", QMessageBox.ButtonRole.AcceptRole): "all"}
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        choice = picks.get(box.clickedButton())
        if choice:
            self.set_sound(episode, choice)

    def _picture_choices(self, episode: str) -> tuple[dict, list[tuple[str, str]]]:
        """The picture view and its choices as (button text, choice), the recommended one first."""
        view = self.services.picture_choice_view(episode)
        lab = view["labels"]
        words = {"film": f"Film ({lab['film']})", "video": f"Every field a frame ({lab['video']})",
                 "interlaced": f"Interlaced ({lab['interlaced']})"}
        order = [view["recommended"]] + [p for p in ("film", "video", "interlaced") if p != view["recommended"]]
        return view, [(words[p] + (" — recommended" if p == view["recommended"] else ""), p) for p in order]

    def _picture_banner(self, episode: str):
        try:
            view, choices = self._picture_choices(episode)
        except (FstkError, OSError, ValueError):
            return "Choose how the picture is delivered.", "info", [("Picture…", self.choose_picture)]
        msg = f"How should the picture be delivered? {view['why'][:1].upper() + view['why'][1:]}."
        return msg, "info", [(text, lambda e=episode, p=p: self.set_picture(e, p)) for text, p in choices]

    def choose_picture(self) -> None:
        """Episode › Picture…: film, every field a frame, or interlaced (ADR 0016)."""
        episode = self.episode
        if not episode:
            return
        try:
            view, choices = self._picture_choices(episode)
        except (FstkError, OSError, ValueError) as exc:
            QMessageBox.warning(self, "Picture", str(exc))
            return
        box = QMessageBox(self)
        box.setWindowTitle(f"{episode} — picture")
        box.setText("How should the picture be delivered?")
        info = ("Film: a film transferred to the disc (3:2 pulldown removed, or PAL fields matched). Every field a "
                "frame: programs shot on video (concerts, TV), smooth motion. Interlaced: the fields as on the disc, "
                "for players that deinterlace.")
        if view.get("why"):
            info = f"Measured: {view['why']}.\n\n{info}"
        if view.get("chosen"):
            info += f"\n\nNow: {view['chosen']}."
        box.setInformativeText(info)
        picks = {box.addButton(text, QMessageBox.ButtonRole.AcceptRole): p for text, p in choices}
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        choice = picks.get(box.clickedButton())
        if choice:
            self.set_picture(episode, choice)

    def set_picture(self, episode: str, choice: str) -> None:
        try:
            path = self.services.write_picture_plan(episode, choice)
        except FstkError as exc:
            QMessageBox.warning(self, "Picture choice not recorded", str(exc))
            return
        what = {"film": "Film", "video": "Every field a frame", "interlaced": "Interlaced"}
        self.run_from_window(str(path), f"Picture: {what[choice]}")

    def set_sound(self, episode: str, choice: str) -> None:
        try:
            path = self.services.write_sound_plan(episode, choice)
        except FstkError as exc:
            QMessageBox.warning(self, "Sound choice not recorded", str(exc))
            return
        what = {"digital": "Digital sound", "analogue": "Analogue sound", "all": "Both sounds as separate tracks"}
        self.run_from_window(str(path), f"{what[choice]} chosen")

    def open_delivery_review(self):
        from fstk.ui.reviews import DeliveryReview

        if not self.episode:
            return None
        dlg = DeliveryReview(self.services, self.episode, actor=self.actor, parent=self)
        dlg.plan_ready.connect(lambda path: self.run_from_window(path, "Your choices are being applied", dlg))
        dlg.preview_ready.connect(self.run_preview)
        dlg.decided.connect(self.on_delivery_decided)
        dlg.open()
        return dlg

    def open_frames_review(self):
        """The look at the flagged frames, and at those made again, before the encode (ADR 0054)."""
        from fstk.ui.reviews import DeliveryReview

        pending = self.services.frames_review(self.episode) if self.episode else None
        if pending is None:
            return None
        LOG.info("action look-at-frames episode=%s", self.episode)
        dlg = DeliveryReview(self.services, self.episode, actor=self.actor, parent=self, frames=pending)
        dlg.preview_ready.connect(self.run_preview)
        dlg.decided.connect(lambda path, p=pending: self.on_frames_decided(path, p))
        dlg.open()
        return dlg

    def on_frames_decided(self, path: str, p) -> None:
        import json

        self.append_log(f"decision on the frames recorded: {path}")
        self.show_episode(self.episode)
        self.raise_()
        self.activateWindow()
        good = json.loads(Path(path).read_text(encoding="utf-8")).get("decision") == "APPROVED"
        if self._queue_runs_job(p.job):                  # the run sees it by itself
            self.set_banner("The frames are approved; the run goes on with this picture." if good else
                            "Your frames are being made again. When they are done, you can look at them here.", "good")
        elif good and self._job_is_done(p.job):
            self.set_banner("The frames are approved. Nothing runs again.", "good")
        else:
            self.continue_job(p.job, what="Frames approved" if good else "Your frames are made again", step=p.step if good else "")

    def _queue_runs_job(self, job: str) -> bool:
        from fstk.workflow.queue import RUNNING

        try:
            item = self.services.queue_item(self.episode)
        except (FstkError, OSError, ValueError):
            item = None
        return (item is not None and item.status == RUNNING and str(item.job or "") == job) or \
            (self.thread is not None and bool(self._running_plan) and Path(self._running_plan).parent.name == job)

    def run_from_window(self, path: str, what: str, dlg=None) -> None:
        """A review window decided something that needs work: close it, start (or queue) the work, show it."""
        if dlg is not None and dlg.isVisible():
            dlg.accept()
        self.raise_()
        self.activateWindow()
        if self._supersede(path, what):
            return
        if self.start_plan(path):
            self.set_banner(f"{what} — the work has started. Follow it on the Progress tab.", "good")
        else:
            self.set_banner(f"{what} — queued: it starts as soon as the current run ends.", "info")

    def run_preview(self, path: str) -> None:
        """Short work a review window asked for: that window stays open and shows the result itself."""
        if not self._supersede(path, "The preview"):
            self.start_plan(path)

    def _supersede(self, path: str, what: str) -> bool:
        """The episode already has work running or waiting with another plan: the queue would keep that and drop this
        one, so the person's choice would do nothing (Legion 2026-12-10, Program start… while the delivery ran).
        Waiting: it takes this plan. Running: with the person's yes it is stopped and this plan starts when it has
        stopped. True when handled here."""
        from fstk.core.fsio import read_json
        from fstk.workflow.queue import HELD, QUEUED, RUNNING

        try:
            plan = read_json(path)
            item = self.services.queue_item(plan["episode"])
        except (FstkError, OSError, ValueError, KeyError):
            return False
        store = self.queue_runner.store
        mine = [i for i in store.items if i.episode == item.episode and i.status in (RUNNING, QUEUED, HELD)] \
            if item is not None else []
        if not mine or all(str(i.plan) == str(path) for i in mine):
            return False
        running = next((i for i in mine if i.status == RUNNING), None)
        if running is None:
            # waiting (perhaps more than one, Legion 2026-12-10): this plan takes their place
            try:
                store.supersede(str(item.episode), path, plan["job"])
            except FstkError:
                return False
            self.queue_panel.refresh()
            self.set_banner(f"{what} — {item.episode}'s waiting {item.kind} will run with it.", "info")
            return True
        item = running
        if QMessageBox.question(
                self, "Stop the running work?",
                f"{item.episode}'s {item.kind} is running ({item.step or 'working'}). {what} needs it to run again "
                "with your choice.\n\nStop it now and start again with your choice? Finished steps are kept.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes) != QMessageBox.StandardButton.Yes:
            self.set_banner(f"{what} — not started: {item.episode}'s {item.kind} is still running. Choose again "
                            "when it has stopped.", "warn")
            return True
        self.queue_runner.cancel(item.id)
        self.set_banner(f"{what} — stopping {item.episode}'s {item.kind}; your choice starts as soon as it has "
                        "stopped.", "info")
        self._after_stop(item.id, path, what, tries=0)
        return True

    def _after_stop(self, item_id: str, path: str, what: str, tries: int) -> None:
        from fstk.workflow.queue import RUNNING

        try:
            running = self.queue_runner.store.get(item_id).status == RUNNING
        except FstkError:
            running = False
        if running and tries < 1200:                       # up to ten minutes for the step to stop
            QTimer.singleShot(500, lambda: self._after_stop(item_id, path, what, tries + 1))
            return
        if running:
            self.set_banner(f"{what} — the running work did not stop; stop it on the Queue tab, then choose again.",
                            "warn")
            return
        from fstk.core.fsio import read_json

        try:
            # the stopped job and any other waiting or stopped delivery of the episode give way to this plan (its
            # finished steps are carried over); otherwise the queue would run one of them instead
            plan = read_json(path)
            self.queue_runner.store.supersede(str(plan["episode"]), path, plan["job"])
        except (FstkError, OSError, ValueError, KeyError) as exc:
            self.set_banner(f"{what} — could not start: {exc}", "warn")
            return
        if self.start_plan(path):
            self.set_banner(f"{what} — the work has started. Follow it on the Progress tab.", "good")
        else:
            self.set_banner(f"{what} — queued: it starts as soon as the current run ends.", "info")

    def handoff_to(self, device: str, note: str, send_media: bool = False, via: str = "share",
                   parts: list[str] | None = None) -> dict | None:
        """``parts``: both parts of a two-part story, handed off as one."""
        if not self.episode:
            return None
        episodes = list(parts or [self.episode])
        which = " and ".join(episodes)
        try:
            from fstk.ui.background import waiting

            how = {"to": device, "actor": self.actor, "note": note, "send_media": send_media, "via": via}
            only = self.episode
            h = waiting(self, f"Handing {which} to {device.rsplit('-', 1)[0]}. The files that go along are checked first; on a "
                              "drive that is busy that can take a minute.",
                        lambda: self.services.handoff_both(parts, **how)[0] if parts else self.services.handoff(only, **how))
        except (FstkError, OSError) as exc:
            QMessageBox.warning(self, "Handoff not made", str(exc))
            return None
        self.append_log(f"handed {which} to {device} (snapshot {h['snapshot']}); this machine will not "
                        f"run {'them' if parts else 'it'} any more")
        self._wait_for_answer(episodes, device)
        self.show_episode(self.episode)
        if send_media and via == "direct":
            serving = h.get("serving") or {}
            self.append_log(f"offering {which}'s media to {device} on port {serving.get('port')} "
                            f"({', '.join(serving.get('hosts') or [])})")
            self.set_banner(f"{which} {'are' if parts else 'is'} handed off to {device}. The media wait here: on {device}, "
                            "Episode › Bring the media over downloads them directly. Keep FromStunToKill open here until "
                            "then; if the firewall asks, allow it on Private networks.", "info",
                            self.cancel_handoff_buttons(episodes[0]))
            self._sending_said = self.banner.text()      # how far it is takes this place once they are fetched
        elif send_media:
            for ep in episodes:
                self.move_media("send", ep)
        return h

    def _offer_direct_media(self) -> None:
        """At start: a direct hand-off made earlier is offered again while this app is open (ADR 0014)."""
        try:
            standing = self.services.standing_direct_handoffs()
            if standing:
                addr = self.services.start_media_server()
                self.append_log(f"offering the media of {', '.join(str(e) for e in standing)} on port {addr['port']}")
        except (FstkError, OSError) as exc:
            LOG.warning("media server not started: %s", exc)
            self.append_log(f"the media of handed-off episodes are not offered: {exc}", "warn")

    def move_media(self, how: str, episode: str, *, quiet: bool = False) -> None:
        """Send ("send": copy into the shared folder) or bring ("bring": copy out, verify) an episode's media in
        the background, with progress in the banner and the log. ``quiet``: an automatic retry of a bring; it only
        speaks up when something came over or everything is here."""
        import threading

        from PySide6.QtCore import QObject
        from PySide6.QtCore import Signal as _Signal

        class Bridge(QObject):
            step = _Signal(str)
            done = _Signal(object)

        if getattr(self, "_media_jobs", None) is None:
            self._media_jobs = {}
        if episode in self._media_jobs:
            if not quiet:
                QMessageBox.information(self, "Already copying", f"{episode}'s media are already being copied.")
            return
        if getattr(self, "_bring_tries", None) is None:
            self._bring_tries = {}
        import time as _time

        self._bring_tries[episode] = _time.monotonic()
        bridge = Bridge(self)
        cancel = threading.Event()
        verb = "Sending" if how == "send" else "Bringing over"
        state = {"last": 0.0}
        if getattr(self, "_media_progress", None) is None:
            self._media_progress = {}
        from fstk.core.rate import CHECK, DIRECT, MOVE, RateEstimator

        rate = RateEstimator(clock=lambda: media_clock())     # speed and time left (owner 2026-12-14)
        moved = self._media_progress[episode] = {"how": how, "done": 0, "total": 0, "rate": rate}

        def progress(done: int, total: int, name: str) -> None:
            from fstk.core.rate import line

            now = media_clock()
            checking = name.endswith("(checking every byte)")
            rate.update(done, total, CHECK if checking else MOVE)
            moved.update(done=done, total=total, now=now)
            if now - state["last"] >= 2 or done >= total:
                state["last"] = now
                said = line(rate) if not checking else f"{done / 2**30:,.1f} of {total / 2**30:,.1f} GiB"
                bridge.step.emit(f"{verb} {episode}'s media: {said} ({name})")

        def work() -> None:
            try:
                fn = self.services.stage_media if how == "send" else self.services.bring_media
                result = fn(episode, progress=progress, cancel=cancel)
            except Exception as exc:          # reported, never silent
                result = exc
            bridge.done.emit(result)

        def finished(result) -> None:
            self._media_jobs.pop(episode, None)
            p = self._media_progress.pop(episode, None) or {}
            if not isinstance(result, Exception) and not cancel.is_set():
                with contextlib.suppress(Exception):           # this machine's usual speed for the route
                    way = transfer_route(how, result)
                    if way:
                        timings = self.services.timings()
                        timings.record_rate(way, rate.moved, rate.moving_s)
                        if way == DIRECT and result.get("from"):       # and between these two (ADR 0036)
                            timings.record_rate(f"{DIRECT}@{result['from']}", rate.moved, rate.moving_s)
            LOG.info("%s %s: ended after %.1f of %.1f GiB: %s", how, episode, int(p.get("done") or 0) / 2**30,
                     int(p.get("total") or 0) / 2**30,
                     result if isinstance(result, Exception) else "cancelled" if cancel.is_set() else "finished")
            bridge.deleteLater()
            self.publish_machine_status()            # the other machines see it end now, not a minute later
            if isinstance(result, Exception):
                if quiet:                                # an automatic retry: tried again in a few minutes
                    LOG.info("bring %s: %s", episode, result)
                    return
                self.append_log(f"{verb.lower()} {episode}'s media stopped: {result}")
                self.set_banner(f"{verb} {episode}'s media stopped: {result}", "warn",
                                [("Try again", lambda: self.move_media(how, episode))])
                return
            if how == "send":
                text = (f"{episode}'s media are in the shared folder ({len(result.get('files') or {})} file(s), "
                        f"{(result.get('bytes') or 0) / 2**30:,.1f} GiB); the other machine brings them over.")
            else:
                rows = result.get("media") or []
                from fstk.workspace.shared import still_missing

                left = still_missing(rows)
                text = (f"{episode}'s media are here and checked." if not left else
                        f"{episode}: {len(left)} media file(s) still missing — "
                        + "; ".join(f"{r['artifact']}: {r.get('how') or r.get('status')}" for r in left[:4]))
                counts = getattr(self, "_missing_counts", None)
                if counts is None:
                    counts = self._missing_counts = {}
                before = counts.get(episode)
                counts[episode] = len(left)
                stalls = getattr(self, "_bring_stalls", None)
                if stalls is None:
                    stalls = self._bring_stalls = {}
                stalls[episode] = stalls.get(episode, 0) + 1 if (left and before == len(left)) else 0
                if quiet and left and before == len(left):       # an automatic retry that brought nothing new
                    LOG.info("bring %s: still %d missing; next try in %d min", episode, len(left),
                             self.bring_retry_after(episode) // 60)
                    if self.episode == episode:
                        self.show_episode(episode)
                    return
            if how == "bring" and "still missing" not in text:
                # every file is here and checked: the sender is told now, not when a step of the work passes here,
                # which can be hours later behind other work in the queue (owner 2026-12-12)
                self.confirm_handoff(episode, "media brought over")
            self.append_log(text)
            self.set_banner(text, "info" if how == "send" or "still missing" not in text else "warn",
                            [] if how == "send" or "still missing" not in text
                            else [("Try again", lambda: self.move_media("bring", episode))])
            waiting = getattr(self, "_queue_after_bring", None) or set()
            if how == "bring" and episode in waiting:
                if "still missing" in text:
                    self.append_log(f"{episode}: its remaining work is queued once the missing media are here "
                                    "(this machine tries again every few minutes)")
                else:
                    waiting.discard(episode)
                    with contextlib.suppress(FstkError, OSError):     # a download it planned meanwhile now fits
                        if self.services.requeue_after_space(episode):
                            self.append_log(f"{episode}: its queue item stopped for disk space waits again")
                    self._queue_next_run(episode)
            if self.episode == episode:
                self.show_episode(episode)

        buttons = [("Stop", cancel.set), *self.cancel_handoff_buttons(episode)]
        bridge.step.connect(lambda text: self.set_banner(text, "info", buttons))
        bridge.step.connect(lambda _text: self._label_episode_of(episode))
        bridge.done.connect(finished)
        self._media_jobs[episode] = cancel
        LOG.info("%s %s: started%s", how, episode, " (automatic retry)" if quiet else "")
        threading.Thread(target=work, name=f"media-{how}", daemon=True).start()
        if not quiet:                                 # a retry shows up once something comes over
            self.set_banner(f"{verb} {episode}'s media…", "info", buttons)
        self.publish_machine_status()                # shown as receiving / sending on every machine right away

    def bring_media(self) -> None:
        """Episode › Bring the media over: for an episode adopted from another machine."""
        if not self.episode:
            return
        if not self.services.was_adopted(self.episode):
            QMessageBox.information(self, "Not adopted", "This episode was not handed over from another machine: "
                                    "there is no media to bring.")
            return
        self.move_media("bring", self.episode)

    def ask_handoff(self) -> None:
        """Hand the episode to another machine, choosing with what each is doing and how long the rest of the work
        would take there (from its own timings) in front of you."""
        from fstk.ui.machines_view import HandoffDialog
        from fstk.workspace.machines import MachineStatus, estimate

        if not self.episode:
            return
        if self.services.frozen_reason(self.episode) and not self._handoff_again():
            return
        from fstk.ui.background import ask, waiting

        episode, busy = self.episode, "Asking the shared folder what the other computers are doing…"
        peers = waiting(self, busy, self.services.peers)
        if not peers:
            QMessageBox.information(self, "No other machine", self.services.shared_problem or
                                    "No other device has joined the shared workspace yet.")
            return
        svc = self.services

        def look() -> tuple:
            parts = svc.together(episode)
            return (parts, *svc.handoff_estimates(episode), svc.remaining_stages(episode)[1],
                    [s for p in parts for s in svc.remaining_stages(p)[1]])

        try:
            parts, kind, rows, stages, both_stages = waiting(self, busy, look)
            statuses = [ms for ms, _est in rows]
        except (FstkError, OSError) as exc:
            QMessageBox.warning(self, "Hand off", str(exc))
            return
        for device in peers:                              # a machine that has not reported yet is still a choice
            if device not in {ms.device for ms in statuses}:
                statuses.append(MachineStatus(device=device, machine=device.rsplit("-", 1)[0], stale=True))
                rows.append((statuses[-1], estimate(stages, {})))
        both = (parts, [(ms, estimate(both_stages, ms.medians)) for ms in statuses], None) if parts else None
        rates = {}
        with contextlib.suppress(Exception):
            rates = self.services.usual_rates()
        dlg = HandoffDialog(self.episode, kind, rows, parent=self, rates=rates, both=both)

        def sizes() -> tuple[float, float]:                    # the window is open meanwhile: a busy drive is slow
            each = {}
            for ep in dict.fromkeys((episode, *parts)):
                with contextlib.suppress(FstkError, OSError):
                    each[ep] = svc.media_gib(ep)
            return each.get(episode, 0.0), sum(each.get(p, 0.0) for p in parts)

        ask(dlg, sizes, lambda found: dlg.set_sizes(*found))
        if dlg.exec() and dlg.chosen:
            how = (dlg.chosen, dlg.note.text(), dlg.send_media.isChecked(), dlg.media_way.currentData())
            if dlg.both_parts.isChecked():
                self.handoff_to(*how, parts=parts)
            else:
                self.handoff_to(*how)

    def _handoff_choice(self, episode: str, record: dict) -> str | None:
        """Ask what to do with a standing hand-off: "send", "again", "back" or None (cancel)."""
        to = record.get("to") or "the other machine"
        box = QMessageBox(QMessageBox.Icon.Question, "Handed off",
                          f"{episode} is handed off to {to}, which has not taken it over yet.", parent=self)
        box.setInformativeText(
            ("Send the media again: copy them into the shared folder once more (after making room there).\n"
             if record.get("transfer") else "")
            + "Hand off again: take it back and choose the machine and the media again.\n"
            "Take it back: it runs on this machine again.")
        buttons = {}
        if record.get("transfer"):
            buttons[box.addButton("Send the media again", QMessageBox.ButtonRole.AcceptRole)] = "send"
        buttons[box.addButton("Hand off again…", QMessageBox.ButtonRole.AcceptRole)] = "again"
        buttons[box.addButton("Take it back", QMessageBox.ButtonRole.DestructiveRole)] = "back"
        box.setDefaultButton(box.addButton(QMessageBox.StandardButton.Cancel))
        box.exec()
        return buttons.get(box.clickedButton())

    def _handoff_again(self) -> bool:
        """Hand off… on an episode this machine handed off (Flex 2026-12-01: the send stopped for lack of space in
        the shared folder and the action stayed grayed out). True: go on to the hand-off window."""
        episode = self.episode
        try:
            record = self.services.handoff_record(episode)
        except (FstkError, OSError) as exc:
            QMessageBox.warning(self, "Hand off", str(exc))
            return False
        if record is None:
            QMessageBox.information(self, "Hand off", self.services.frozen_reason(episode) or "")
            return False
        if record.get("taken_by"):
            QMessageBox.information(self, "Hand off", f"{episode} was taken over by "
                                    f"{', '.join(record['taken_by'])}; it carries on there. Episode › Other "
                                    "computers › Cancel the hand-off… brings it back here.\n\nThis machine keeps offering its media: "
                                    "that machine fetches them itself, so nothing needs sending from here. If its "
                                    "media did not all arrive, use Try again on that machine's banner (or Episode › "
                                    "Bring the media over).")
            return False
        choice = self._handoff_choice(episode, record)
        LOG.info("action handoff-again episode=%s choice=%s", episode, choice)
        if choice == "send":
            self.move_media("send", episode)
            return False
        if choice in ("again", "back"):
            if episode in (getattr(self, "_media_jobs", None) or {}):
                QMessageBox.information(self, "Hand off", "Its media are still being copied: stop that first.")
                return False
            try:
                back = " and ".join(self.services.reclaim(episode, actor=self.actor))
            except (FstkError, OSError) as exc:
                QMessageBox.warning(self, "Hand off", str(exc))
                return False
            self.append_log(f"took back the hand-off of {back}; copies in the shared folder were removed")
            self.show_episode(episode)
            if choice == "back":
                self.set_banner(f"{back}: back on this machine.", "good")
            return choice == "again"
        return False

    # ---------------------------------------------------------------- episodes
    def add_from_folder(self) -> None:
        """Episode › Add captures from a folder…: the picker's folder route without the catalog (ADR 0015)."""
        from fstk.ui.picker import EpisodePicker

        dlg = EpisodePicker(self.services, actor=self.actor, parent=self)
        dlg.from_local()
        if dlg.chosen is not None:
            self.select_episode(dlg.chosen.canonical)
        dlg.deleteLater()

    def open_picker(self) -> None:
        from fstk.ui.picker import EpisodePicker

        dlg = EpisodePicker(self.services, actor=self.actor, parent=self)
        if dlg.exec() and dlg.chosen is not None:
            self.select_episode(dlg.chosen.canonical)
            if self.episode != dlg.chosen.canonical:
                # never go on with the episode that happened to be shown (Legion 2026-12-14: S04E03 could not be
                # selected and "Begin download" started S04E04's intake)
                LOG.warning("picker chose %s but the list could not show it (showing %s)", dlg.chosen.canonical,
                            self.episode)
                QMessageBox.warning(self, "Episode not shown",
                                    f"{dlg.chosen.canonical} could not be shown in the episode list, so nothing was "
                                    "started. Add it again from Choose episode…; if this repeats, send a debug "
                                    "bundle.")
                return
            if dlg.convert_choice is not None and not dlg.begin and self.services.convert_470m_offered(self.episode):
                self.say_convert_470m(self.episode)
            if getattr(dlg, "adopted_report", None) is not None:     # taken over: queue its remaining work
                self._after_takeover(dlg.chosen.canonical, dlg.adopted_report)
            elif getattr(dlg, "bring_after", False):
                self.move_media("bring", dlg.chosen.canonical)
            if dlg.begin and getattr(dlg, "no_dvd", None) is not None and dlg.no_dvd.isChecked():
                # the picker's "No DVD (LaserDisc only)" box: recorded for each episode it starts (owner 2026-12-10)
                for ep in dlg.begin_list or [dlg.chosen]:
                    with contextlib.suppress(FstkError, OSError, ValueError):
                        if self.services.dvd_status(ep)["state"] == "unset":
                            self.services.set_dvd(ep, None, self.actor)
                            self.append_log(f"{ep}: recorded no DVD (LaserDisc-only route)")
                        elif self.services.dvd_status(ep)["state"] in ("set", "unfiled"):
                            self.append_log(f"{ep}: a DVD is already recorded; kept (Episode › Choose DVD… changes "
                                            "it)", "warn")
            if dlg.begin and getattr(dlg, "copies", None) is not None:
                self.apply_copies([str(e) for e in (dlg.begin_list or [dlg.chosen])], int(dlg.copies.currentData()),
                                  touched=bool(getattr(dlg, "copies_touched", False)))
            if dlg.begin and len(dlg.begin_list) > 1:
                self.start_intakes([e.canonical for e in dlg.begin_list])
            elif dlg.begin:
                self.run_intake()

    def apply_copies(self, episodes: list[str], n: int, *, touched: bool) -> None:
        """The picker's copies box, for each episode it begins (ADR 0021): an episode not yet downloaded takes the
        number; one already downloaded takes it only when the person raised it here (a count never goes down)."""
        for ep in episodes:
            try:
                st = self.services.copies_status(ep)
                if st["started"]:
                    # captures found in the folder and no number yet: any number the person picks that keeps them
                    # (unpicked, the intake records the captures there); else only a raised one
                    free = st["count"] is None and not st["in_use"]
                    if not touched or n < st["minimum"] or not (free or n > (st["current"] or 0)):
                        continue
                if self.services.set_copies(ep, n, actor=self.actor):
                    self.append_log(f"{ep}: {n} {'capture' if n == 1 else 'captures'} to download and stack"
                                    + (" (raised: the next best are added, then the stack is made again)"
                                       if st["started"] else ""))
            except FstkError as exc:
                self.append_log(f"{ep}: captures not changed: {exc}", "warn")

    def use_more_copies(self) -> None:
        """Right-click › Use more captures… on the download or inventory step: raise the count, then run intake."""
        from fstk.ui.copiesdialog import CopiesDialog

        episode = self.episode
        if not episode:
            return
        try:
            status = self.services.copies_status(episode)
        except FstkError as exc:
            QMessageBox.warning(self, "Captures", str(exc))
            return
        dlg = CopiesDialog(episode, status, self)
        if not dlg.exec() or dlg.chosen() is None:
            return
        n = int(dlg.chosen())
        LOG.info("action more-copies episode=%s n=%d", episode, n)
        self.apply_copies([episode], n, touched=True)
        self._update_pack_target(episode)
        from fstk.workflow.queue import RUNNING

        running = next((i for i in self.queue_runner.store.items
                        if i.episode == EpisodeId.parse(episode).canonical and i.status == RUNNING), None)
        if running is None:
            self.run_intake()
            return
        # the download is running (or another job of the episode): it is stopped and the intake starts again with
        # the new number; files already downloaded and finished steps are kept (owner 2026-12-11)
        what = f"{n} captures"
        try:
            path = str(self.services.write_intake_plan(episode))
        except FstkError as exc:
            QMessageBox.warning(self, "Cannot plan intake", str(exc))
            return
        self.queue_runner.cancel(running.id)
        self.set_banner(f"{what} — stopping {running.episode}'s {running.kind}; the intake starts again with the new "
                        "number as soon as it has stopped (nothing downloaded is lost).", "info")
        self._after_stop(running.id, path, what, tries=0)

    def select_episode(self, canonical: str) -> None:
        self.refresh()
        item = self._find_episode(EpisodeId.parse(canonical).canonical if ":" in canonical or canonical else canonical)
        if item is not None:
            self.episodes.setCurrentItem(item)

    def open_sound_check(self) -> None:
        """Run › Check the sound of finished files… (its own window; the app goes on beside it)."""
        from fstk.ui.soundcheck_view import SoundCheckDialog

        LOG.info("action sound-check-open")
        if self._sound_check is None:
            self._sound_check = SoundCheckDialog(self.services.finished_files, self.services.check_sound, self)
        else:
            self._sound_check.refresh()
        self._sound_check.show()
        self._sound_check.raise_()

    def open_leftovers(self) -> None:
        """Episode › Remove leftover files…: the approval-time cleanup, again (it was refused or skipped)."""
        episode = self.episode
        LOG.info("action leftovers-open episode=%s", episode)
        if not episode:
            return
        if not self.services.final_output_approved(episode):
            QMessageBox.information(self, "Not yet", "Leftover files are removed only once the final output is "
                                    "approved (Delivery A/V check), so nothing that might still be needed goes.")
            return
        try:
            items = self.services.leftovers(episode)
        except (FstkError, OSError) as exc:
            QMessageBox.warning(self, "Cannot list leftover files", str(exc))
            return
        if not items:
            QMessageBox.information(self, "Nothing to remove", "There are no leftover files for this episode.")
            return
        total = sum(x.bytes for x in items) / 2**30
        box = QMessageBox(QMessageBox.Icon.Question, "Remove leftover files",
                          f"Remove {len(items)} leftover file(s), {total:.1f} GiB? They are files of failed or "
                          "replaced attempts that cannot be used again. This cannot be undone.", parent=self)
        box.setDetailedText("\n".join(f"{x.path} — {x.why} ({x.bytes / 2**20:.0f} MiB)" for x in items))
        remove = box.addButton("Remove", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        if box.clickedButton() is not remove:
            return
        self._log_cleanup(self.services.clean_leftovers(episode, actor=self.actor))

    def open_clear_working(self) -> None:
        """Episode › Free up space › Clear working files…: everything but the finished file (owner, 2026-12-23)."""
        episode = self.episode
        LOG.info("action clear-working-open episode=%s", episode)
        if not episode:
            return
        try:
            plan = self.services.working_files(episode)
        except (FstkError, OSError) as exc:
            QMessageBox.warning(self, "Cannot list the working files", str(exc))
            return
        if plan.why_not:
            QMessageBox.information(self, "Not now", f"The working files stay: {plan.why_not}.")
            return
        if not plan.files:
            QMessageBox.information(self, "Nothing to clear", "This episode has no working files left.")
            return
        box = QMessageBox(QMessageBox.Icon.Question, "Clear working files",
                          f"Delete {plan.bytes / 2**30:.1f} GiB of working files ({len(plan.files)} files)?\n\n"
                          f"Kept: the finished file, {plan.final.name} ({plan.kept_bytes / 2**30:.1f} GiB), the "
                          "captures, the DVD and the project.\n\nThis cannot be undone. Changing anything about the "
                          "finished file later means combining the captures again first.", parent=self)
        box.setDetailedText("\n".join([f"Finished file: {plan.final}", "", "Deleted from:"]
                                      + [f"{k} ({v / 2**30:.1f} GiB)" for k, v in plan.by_folder.items()]))
        clear = box.addButton("Clear working files", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        if box.clickedButton() is not clear:
            return
        try:
            doc = self.services.clear_working_files(episode, actor=self.actor)
        except (FstkError, OSError) as exc:
            QMessageBox.warning(self, "Working files not all cleared", str(exc))
            self.refresh()
            return
        self.append_log(f"working files cleared: {len(doc['removed'])} file(s), {doc['bytes'] / 2**30:.1f} GiB "
                        f"(list: {doc['report']}). Kept {doc['kept']}")
        self.refresh()

    # ---------------------------------------------------------------- captures after the stack
    def _update_delete_button(self, episode: str | None = None, *, frozen: bool = False,
                              passed: tuple[str, str] | None = None) -> None:
        """The Delete button on the stack-render row: usable only while the shown episode's captures can be
        deleted (the stack master made, the EFM audio chosen, nothing reading them, captures here)."""
        episode = episode or self.episode
        if not episode or episode != self.episode:
            return
        if frozen:
            self.progress_panel.set_captures_deletable(False, "this episode is being worked on elsewhere")
            return
        try:
            plan = self.services.capture_release(episode, passed, showing=True)
        except (FstkError, OSError, ValueError) as exc:
            self.progress_panel.set_captures_deletable(False, str(exc))
            return
        self.progress_panel.set_captures_deletable(plan.ready, plan.why_not or "there are none on this machine")

    def _capture_prompt(self, episode: str, passed: tuple[str, str] | None = None):
        """(text, tone, actions) of the "Delete / Don't delete yet" prompt when it applies now, else None."""
        try:
            plan = self.services.capture_release_offer(episode, passed, showing=True)
        except (FstkError, OSError) as exc:
            LOG.info("capture release not offered episode=%s: %s", episode, exc)
            return None
        if plan is None:
            return None
        short = episode.split(":")[-1]
        note = f" Note: {'; '.join(plan.notes)}." if plan.notes else ""
        return (f"{short} is stacked: its captures ({plan.gib:,.1f} GiB, {len(plan.files)} files) are no longer needed "
                "and can be downloaded again from the Archive. Delete them to make room?" + note, "info",
                [("Delete", lambda *_, e=episode: self.release_captures(e)),
                 ("Don't delete yet", lambda *_, e=episode: self.keep_captures(e))])

    def offer_release_captures(self, episode: str, passed: tuple[str, str] | None = None) -> bool:
        """The one-click prompt once the stack is done: "Delete" / "Don't delete yet", put up at once when the step
        passes (once per sitting). Until the person answers it is also the episode's standing message whenever
        nothing else needs them (``_needs_you``), so a restart or a review banner does not lose it (CP158).
        Episode › Delete the captures… does it later. True when the prompt is shown."""
        offered = getattr(self, "_release_offered", None)
        if offered is None:
            offered = self._release_offered = set()
        if episode in offered:
            return False
        with contextlib.suppress(FstkError, OSError, ValueError):
            if self.services.captures_auto_release(episode, passed):
                offered.add(episode)
                LOG.info("captures deleted by themselves (Settings > Folders) episode=%s", episode)
                self.release_captures(episode, passed, by_itself=True)
                return False
        prompt = self._capture_prompt(episode, passed)
        if prompt is None:
            return False
        offered.add(episode)
        LOG.info("capture release offered episode=%s", episode)
        self.set_banner(*prompt, kind="needs")
        return True

    def join_parts(self) -> None:
        """Episode › Join the two parts / Join the sides: a one-step run (``pair-join``/``side-join``) through the
        queue."""
        episode = self.episode
        LOG.info("action join-parts episode=%s", episode)
        if not episode:
            return
        try:
            path = self.services.write_join_plan(episode)
        except (FstkError, OSError) as exc:
            QMessageBox.information(self, self.join_action.text(), str(exc))
            return
        self.start_plan(str(path))

    def release_captures(self, episode: str, passed: tuple[str, str] | None = None, *, by_itself: bool = False) -> None:
        LOG.info("action release-captures episode=%s", episode)
        short = episode.split(":")[-1]
        try:
            done = self.services.release_captures(episode, actor=self.actor, passed=passed)
        except (FstkError, OSError) as exc:
            self.set_banner(f"{short}: the captures were not deleted: {exc}", "warn")
            return
        text = (f"{short}: deleted {len(done.files)} capture file(s), {done.bytes / 2**30:,.1f} GiB freed"
                + (" (Settings › Folders: automatically)." if by_itself else "."))
        if done.left:
            text += (f" {len(done.left)} could not be deleted (open in another program?): "
                     + "; ".join(f"{p.name}: {why}" for p, why in done.left[:3]))
        self.append_log(text, "warn" if done.left else "info")
        self.set_banner(text, "warn" if done.left else "good",
                        [("Try again", lambda *_, e=episode: self.release_captures(e))] if done.left else [])
        if self.episode == episode:
            self.show_episode(episode)

    def keep_captures(self, episode: str) -> None:
        LOG.info("action keep-captures episode=%s", episode)
        with contextlib.suppress(FstkError, OSError):
            self.services.defer_capture_release(episode, actor=self.actor)
        self.set_banner(f"{episode.split(':')[-1]}: the captures are kept. Episode › Delete the captures… deletes "
                        "them when you want the room.", "info")

    def ask_release_captures(self) -> None:
        """Episode › Delete the captures…: the same deletion, asked for from the menu (confirmed first)."""
        episode = self.episode
        if not episode:
            return
        try:
            plan = self.services.capture_release(episode)
        except (FstkError, OSError) as exc:
            QMessageBox.warning(self, "Delete the captures", str(exc))
            return
        if not plan.ready:
            QMessageBox.information(self, "Delete the captures",
                                    f"The captures of {episode} are not deleted: {plan.why_not or 'nothing to delete'}.")
            return
        box = QMessageBox(QMessageBox.Icon.Question, "Delete the captures",
                          f"Delete the {len(plan.files)} capture file(s) of {episode}, {plan.gib:,.1f} GiB, from "
                          f"{plan.folder}? The stack master and the EFM audio are made, so nothing still to do reads "
                          "them; they can be downloaded again from the Archive. Deleting cannot be undone."
                          + (f"\n\nNote: {'; '.join(plan.notes)}." if plan.notes else ""), parent=self)
        box.setDetailedText("\n".join(str(p) for p in plan.files))
        delete = box.addButton("Delete", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        if box.clickedButton() is delete:
            self.release_captures(episode)

    def open_remove(self) -> None:
        episode = self.episode
        LOG.info("action remove-open episode=%s", episode)
        if not episode:
            return
        if self.thread is not None and self.run_episode in (None, episode):
            QMessageBox.information(self, "Run in progress", "Wait for the running plan to finish, or cancel it, "
                                    "before removing this episode.")
            return                                       # another episode's run does not stop this removal
        from fstk.ui.remove import RemoveDialog

        try:
            dlg = RemoveDialog(self.services, episode, self)
        except FstkError as exc:
            QMessageBox.warning(self, "Cannot remove", str(exc))
            return
        if dlg.exec():
            self.append_log(f"removed {episode}: " + ("; ".join(dlg.removed) or "project record only"))
            if self.thread is None:                      # a run elsewhere keeps its progress on screen
                self.tracker = None
                self.progress_panel.set_tracker(None)
                self.progress_panel.set_runs([], None)
            self.refresh()
            if not self.episodes.count():
                self.show_no_episode()

    def open_logs(self) -> None:
        from fstk.core.applog import log_dir

        d = log_dir()
        d.mkdir(parents=True, exist_ok=True)
        LOG.info("action open-logs")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))

    def save_bundle(self) -> None:
        from fstk.config.profile import default_app_home
        from fstk.diagnostics import bundle_name

        if self.bundle_thread is not None:
            self.append_log("a debug bundle is already being saved")
            return
        default = default_app_home() / "bundles" / bundle_name(self.services.profile)
        path, _ = QFileDialog.getSaveFileName(self, "Save debug bundle", str(default), "Zip (*.zip)")
        if not path:
            return
        LOG.info("action save-bundle path=%s episode=%s", path, self.episode)
        self.append_log(f"saving debug bundle to {path} …")
        self.bundle_button.setEnabled(False)
        self.bundle_button.setText("Saving debug bundle…")
        self.bundle_thread = QThread(self)
        self.bundle_worker = BundleWorker(self.services.profile, path, [self.episode] if self.episode else None)
        self.bundle_worker.moveToThread(self.bundle_thread)
        self.bundle_thread.started.connect(self.bundle_worker.run)
        self.bundle_worker.done.connect(self._bundle_done)
        self.bundle_worker.failed.connect(self._bundle_failed)
        self.bundle_worker.done.connect(self.bundle_thread.quit)
        self.bundle_worker.failed.connect(self.bundle_thread.quit)
        self.bundle_thread.finished.connect(self._bundle_thread_finished)
        self.bundle_thread.start()

    @Slot(dict)
    def _bundle_done(self, res: dict) -> None:
        self.append_log(f"debug bundle saved: {res['path']} ({res['files']} files, {res['bytes'] / 1e6:.1f} MB)")
        QMessageBox.information(self, "Debug bundle saved",
                                f"{res['path']}\n\n{res['files']} files, {res['bytes'] / 1e6:.1f} MB. "
                                "It contains logs, settings and job state, no media.")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(res["path"]).parent)))

    @Slot(str)
    def _bundle_failed(self, why: str) -> None:
        LOG.error("debug bundle failed: %s", why)
        self.append_log(f"debug bundle failed: {why}")
        QMessageBox.warning(self, "Could not save the bundle", why)

    @Slot()
    def _bundle_thread_finished(self) -> None:
        thread = self.bundle_thread
        if thread is not None:
            # ``finished`` comes just before the thread ends. Wait for that before letting go of the worker: with a
            # ``deleteLater`` on the worker as well, the thread and this window could both delete it (crash, 2026-12-21)
            thread.wait()
        self.bundle_thread = None
        self.bundle_worker = None
        if thread is not None:
            thread.deleteLater()
        self.bundle_button.setEnabled(True)
        self.bundle_button.setText("Save debug bundle…")

    def open_settings(self, page: str | None = None) -> None:
        from fstk.ui.settings import PAGES, SettingsDialog

        LOG.info("action open-settings episode=%s", self.episode)
        dlg = SettingsDialog(self.services, self.episode or None, self, actor=self.actor)
        if page in PAGES:
            dlg.groups.setCurrentRow(PAGES.index(page))
        if not dlg.exec():
            return
        prefs = self.services.app_prefs()
        self.notify_button.setChecked(bool(prefs["notifications"]))
        self._bell(self.notify_button.isChecked())
        if prefs["operator"]:
            self.actor = str(prefs["operator"])
        self.apply_developer_mode(bool(prefs.get("developer_mode")))
        self.refresh()
        if dlg.reencode_plan:
            self.start_plan(dlg.reencode_plan)

    def run_intake(self) -> None:
        LOG.info("action run-intake episode=%s", self.episode)
        gib = self.services.redownload_gib(self.episode) if self.episode else 0.0
        if gib and QMessageBox.question(
                self, "Download the captures again?",
                f"The captures of {self.episode} were deleted after the stack. Intake reads them, so it downloads "
                f"them again first ({gib:,.1f} GiB). The finished file does not need them. Download and prepare anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self._run_episode_work("intake", self.services.write_intake_plan, "Cannot plan intake")

    def start_intakes(self, episodes: list[str]) -> None:
        """Begin download for several episodes: each episode's intake takes its place in the queue, in order."""
        added, skipped = [], []
        for ep in episodes:
            blocker = self.services.run_blocker(ep)
            if blocker:
                skipped.append(f"{ep}: {blocker}")
                continue
            try:
                self.services.enqueue_plan(self.services.write_intake_plan(ep))
                added.append(ep)
            except FstkError as exc:
                skipped.append(f"{ep}: {exc}")
        LOG.info("action begin-downloads added=%s skipped=%d", ",".join(added), len(skipped))
        if added:
            with contextlib.suppress(FstkError):
                self.queue_runner.start()
            self.queue_panel.refresh()
            self.set_banner(f"{len(added)} intake(s) queued: " + ", ".join(e.split(":")[-1] for e in added)
                            + ". They run in this order; see the Queue tab.", "info")
        if skipped:
            QMessageBox.information(self, "Not added", "\n".join(skipped))

    def run_delivery(self) -> None:
        LOG.info("action run-delivery episode=%s", self.episode)
        self.auto_share.asked_here(self.episode or "")
        if self.episode and not self._dvd_decided(self.episode):
            return
        self._run_episode_work("delivery", self.services.write_delivery_plan, "Cannot plan delivery")

    def _dvd_decided(self, episode: str) -> bool:
        """Run to delivery with no DVD choice recorded: ask for one here instead of refusing (owner 2026-12-10).
        True when a choice is recorded (now or before) and the run may go on."""
        try:
            state = self.services.dvd_status(episode)["state"]
        except (FstkError, OSError, ValueError):
            return True                              # the plan reports what is wrong
        if state != "unset":
            return True
        box = QMessageBox(self)
        box.setWindowTitle(f"{episode} — DVD")
        box.setText("No DVD is recorded for this episode. The delivery needs to know whether there is one.")
        box.setInformativeText("Without a DVD the LaserDisc-only route is used: no DVD alignment, and no DVD 5.1 "
                               "or subtitles.")
        choose = box.addButton("Choose DVD…", QMessageBox.ButtonRole.AcceptRole)
        without = box.addButton("Without a DVD (LaserDisc only)", QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        if box.clickedButton() is without:
            return self.record_no_dvd(episode)
        if box.clickedButton() is choose:
            self.open_dvd()
            with contextlib.suppress(FstkError, OSError, ValueError):
                return self.services.dvd_status(episode)["state"] != "unset"
        return False

    def record_no_dvd(self, episode: str) -> bool:
        try:
            self.services.set_dvd(episode, None, self.actor)
        except FstkError as exc:
            QMessageBox.warning(self, "No DVD not recorded", str(exc))
            return False
        LOG.info("action no-dvd episode=%s", episode)
        self.append_log(f"{episode}: recorded no DVD (LaserDisc-only route)")
        self.show_episode(episode)
        return True

    def run_without_dvd(self) -> None:
        """Run › Run without a DVD (LaserDisc only): record no DVD, then run the next job (intake, else delivery)."""
        episode = self.episode
        if not episode:
            QMessageBox.information(self, "Select an episode", "Pick an episode in the list on the left first.")
            return
        with contextlib.suppress(FstkError, OSError, ValueError):
            st = self.services.dvd_status(episode)
            if st["state"] in ("set", "unfiled") and QMessageBox.question(
                    self, "Run without the DVD?",
                    f"{episode} has a DVD recorded{': ' + Path(st['path']).name if st.get('path') else ''}. Run it "
                    "without the DVD (LaserDisc only) instead? Steps that used the DVD are redone the LaserDisc-only "
                    "way.", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
        if not self.record_no_dvd(episode):
            return
        intake_next = False
        with contextlib.suppress(FstkError, OSError, ValueError):
            intake_next = not self.services.intake_done(episode)
        if intake_next:
            self.run_intake()
        else:
            self._run_episode_work("delivery", self.services.write_delivery_plan, "Cannot plan delivery")

    def _run_episode_work(self, kind: str, write_plan, cannot: str) -> None:
        """Run intake / Run to delivery: the work takes its place in the queue (ADR 0009). An episode already in the
        queue is not added twice: the message says where it is, and its progress is shown."""
        if not self.episode:
            QMessageBox.information(self, "Select an episode", "Pick an episode in the list on the left first.")
            return
        if any(i.episode == self.episode for i in self.queue_runner.orphaned()):
            # it is waiting in a queue no window runs (left by an app that closed): run the queue, do not just say so
            LOG.info("action %s: %s was waiting in a queue nobody ran; starting the queue", kind, self.episode)
            if self._resume_queue():
                self.tabs.setCurrentWidget(self.progress_panel)
                self.tick.start()
                self.set_banner(f"{self.episode} was already waiting in the queue; the queue is running again and "
                                "it carries on where it stopped.", "good")
                return
        blocker = self.services.run_blocker(self.episode)
        if blocker:
            self.show_episode(self.episode)
            self.tabs.setCurrentWidget(self.progress_panel)
            QMessageBox.information(self, "Already in the queue" if "in the queue" in blocker else "Already running",
                                    blocker)
            return
        episode = self.episode
        if episode in self._looking_ahead:
            return                                      # pressed twice: the first press is still being answered
        had = set(self._plan_files(episode))
        try:
            path = Path(write_plan(episode))
        except FstkError as exc:
            QMessageBox.warning(self, cannot, str(exc))
            return
        if kind != "delivery" or not self.services.may_overwrite(episode):
            self.start_plan(str(path))
            return
        from fstk.ui.machines_view import load_async

        def look() -> dict:
            try:
                return {"replaces": self.services.would_overwrite(path)}
            except Exception as exc:
                LOG.warning("what a run of %s would replace could not be told: %s", episode, exc, exc_info=True)
                return {"replaces": {"steps": [], "maybe": [], "finished": None, "unknown": True}}

        def answer(found: object) -> None:
            self._looking_ahead.discard(episode)
            replaces = found.get("replaces") if isinstance(found, dict) else None
            if replaces and not self.confirm_overwrite(episode, replaces):
                LOG.info("action run-delivery episode=%s: not started, it would replace %s", episode, replaces)
                if (path.name.endswith(".plan.json") and path not in had
                        and not (path.parent / path.name.removesuffix(".plan.json")).exists()):
                    with contextlib.suppress(OSError):
                        path.unlink()                   # written for this press only
                self.set_banner(f"{episode.split(':')[-1]}: not started. Nothing was changed.", "info")
                return
            blocker = self.services.run_blocker(episode)     # the look took a moment
            if blocker:
                QMessageBox.information(self, "Already in the queue", blocker)
                return
            self.start_plan(str(path))

        self._looking_ahead.add(episode)
        self.set_banner(f"{episode.split(':')[-1]}: looking at what is already made…", "info")
        load_async(look, answer, self)

    def _plan_files(self, episode: str) -> list[Path]:
        with contextlib.suppress(FstkError, OSError, ValueError):
            return list((self.services.workspace(episode).state_dir / "plans").glob("*.plan.json"))
        return []

    def confirm_overwrite(self, episode: str, replaces: dict) -> bool:
        """Finished work would be made again: say what, and start only on a clear yes (owner 2026-12-24)."""
        name = episode.split(":")[-1]
        finished = replaces.get("finished")
        parts = []
        if replaces.get("unknown"):
            parts.append("This episode was worked on before, and the app could not tell what a new run would replace.")
        if finished is not None:
            parts.append(f"A new finished file is made. The one you have, {Path(finished).name}, stays until you "
                         "approve the new one; then it is deleted.")
        if replaces.get("steps"):
            parts.append("These finished steps are done again, and what they made is replaced:\n"
                         + "\n".join(f"  • {step_name(s)}" for s in replaces["steps"]))
        if replaces.get("maybe"):
            parts.append("These come after them, and are redone too unless the steps above give the same result:\n"
                         + "\n".join(f"  • {step_name(s)}" for s in replaces["maybe"]))
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(f"Replace finished work of {name}?")
        box.setText(f"{name} already has finished work that this run would replace.")
        box.setInformativeText("\n\n".join(parts))
        go = box.addButton("Replace and run", QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.exec()
        return box.clickedButton() is go

    # ---------------------------------------------------------------- run
    def choose_and_run(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Workflow plan", str(Path.home()), "Plan (*.json)")
        if path:
            self.start_plan(path)

    def start_plan(self, path: str) -> bool:
        """Every run goes through the queue (ADR 0009): the plan takes its place there and starts at once when the
        queue has room, otherwise when its turn comes. The episode's Progress tab follows it either way. True if it
        starts now."""
        from fstk.workflow.queue import RUNNING

        try:
            item, new = self.services.enqueue_plan(path)
        except FstkError as exc:
            QMessageBox.warning(self, "Cannot start", str(exc))
            return False
        runner = self.queue_runner
        try:
            # always: the saved "running" flag survives a restart, but this window's dispatcher may not be going yet
            # (Mac/Flex 2026-11-30: Run said "started" and nothing ran)
            runner.start()
        except FstkError as exc:                        # another window runs this queue: it picks the item up
            self.append_log(f"{item.episode}: queued; the window running the queue starts it ({exc})")
        store = runner.store
        busy = [i for i in store.items if i.status == RUNNING and i.id != item.id]
        waits_for = store.holder(item)
        room = item.kind == "intake" or runner.slots_used() < runner.max_active     # downloads: space only
        now = item.status == RUNNING or (waits_for is None and room and not any(
            i.episode == item.episode or (item.group and i.group == item.group) for i in busy))
        if not new:
            self.append_log(self.services.describe_queue_item(item))
        elif waits_for is not None:
            self.append_log(f"{item.episode}: queued behind its {waits_for.kind} ({waits_for.status}) on the Queue tab")
            self.set_banner(f"{item.episode} is queued behind its {waits_for.kind} ({waits_for.status}); it starts "
                            "when that one is done. See the Queue tab.", "info")
        elif now:
            self.append_log(f"{item.episode}: {path} started (through the queue)")
        else:
            doing = ", ".join(f"{i.episode} {i.kind}" for i in busy) or "earlier items"
            self.append_log(f"{item.episode}: queued; it starts when {doing} leaves room (Queue tab)")
            self.set_banner(f"{item.episode} is queued: it starts when {doing} leaves room. Its place is on the Queue "
                            "tab.", "info")
        self.queue_panel.refresh()
        if item.episode != self.episode:
            self.select_episode(item.episode)
        elif self.episode:
            self.show_episode(self.episode)
        self.tabs.setCurrentWidget(self.progress_panel)
        self.tick.start()
        return now

    def check_catalog_age(self) -> None:
        if self.catalog_worker is not None or self._closed:
            return
        self.catalog_worker = CatalogRefreshWorker(self.services)
        self.catalog_worker.done.connect(self._catalog_done, Qt.ConnectionType.QueuedConnection)
        self.catalog_worker.failed.connect(self._catalog_failed, Qt.ConnectionType.QueuedConnection)
        self.catalog_worker.start()

    def _catalog_end(self) -> None:
        self.catalog_worker = None

    @Slot(str)
    def _catalog_done(self, path: str) -> None:
        if path:
            self.append_log(f"Archive catalog refreshed: {path}")
        self._catalog_end()

    @Slot(str)
    def _catalog_failed(self, message: str) -> None:
        self.append_log(f"Archive catalog check skipped (keeping current snapshot): {message}")
        self._catalog_end()

    def _set_tips(self) -> None:
        from fstk.ui.tips import apply_common, apply_tips

        apply_tips(self, {
            "episodes": "Episodes on this computer, with where each stands. Select one to see it; right-click for "
                        "its actions (DVD, reviews, hand off, remove).",
            "override_flag": "This episode has its own output settings. Click to open them.",
            "reviews": "Checks waiting for a person. Select one to read what was measured.",
            "review_scroll": "The review's picture sheet (a stage's evidence image), shown at full size; scroll to see every row.",
            "review_detail": "The measurements behind the review, for reference.",
            "review_headline": "What the automatic checks concluded, in plain words.",
            "review_how": "What to look for before you decide.",
            "review_timeline": "The whole program: colored stretches are what the checks flagged, markers are the "
                               "places shown below. Click a marker to see it.",
            "review_spots": "The pictures at each checked place.",
            "open_evidence": "Open the evidence files for the selected review in other apps (images, reports).",
            "approve": "Record that you checked the evidence and it is right. Your name and a note are stored with "
                       "the decision, and the next step may start.",
            "reject": "Record that the evidence is wrong. The step stays blocked until it is fixed or redone.",
            "log": "What fstk is doing, oldest first; warnings and errors in colour. The full log is in the logs "
                   "folder (Help › Open logs).",
            "log_toggle": "Show or hide the full log (Ctrl+L). It opens by itself when a step fails.",
            "log_last": "The latest thing the app did.",
            "main_run": "Run the next job for this episode: intake until it is done, then delivery. The arrow offers "
                        "the other one and running a plan file. Finished steps are always kept.",
            "notify_bell": "Desktop notifications on or off: a notice when a step needs you, a step fails, or the "
                           "run ends.",
        })
        self.tabs.setTabToolTip(0, "The run: each step, how far it is, how long it took, and the time left.")
        self.tabs.setTabToolTip(1, "Everything waiting for a person to look or listen, and the review windows.")
        self.tabs.setTabToolTip(2, "Run several episodes one after another, unattended.")
        self.tabs.setTabToolTip(3, "Every value recorded for this episode (the manifest), grouped and searchable.")
        apply_common(self)

    def show_override_flag(self, episode: str) -> None:
        """Flag an episode whose output settings are its own (not the defaults), with what differs and since when."""
        try:
            info = self.services.output_override_info(episode)
        except FstkError:
            info = None
        if not info:
            self.override_flag.setVisible(False)
            return
        from fstk.config.output import override_lines

        lines = override_lines(info)
        n = sum(len(v) for v in info["groups"].values())
        self.override_flag.setText("⚑ Own output settings"
                                   + (f" ({n} differ from the defaults)" if n else " (same as the defaults)")
                                   + ("  — defaults changed since" if info["defaults_changed_since"] else ""))
        self.override_flag.setToolTip("\n".join(lines) + "\n\nClick to open Settings for this episode.")
        self.override_flag.setVisible(True)

    def _check_volumes(self) -> None:
        """Say so up front when a folder sits on a drive that cannot hold the work (first run on a small system drive)."""
        from fstk.workspace.volumes import advise, desktop_mount_advice

        try:
            advice = [a for a in advise(self.services.profile) if a.level in ("warn", "block")]
            advice += desktop_mount_advice(self.services.profile)
        except Exception:
            LOG.exception("drive check failed")
            return
        for a in advice:
            self.append_log(f"drive check: {a.text}")
        blocking = [a for a in advice if a.level == "block"]
        seen = list(self.services.profile.ui.get("volume_advice_seen") or [])
        fresh = [a for a in blocking if f"{a.what}|{a.path}" not in seen]
        if not fresh:
            return
        self.show_volume_advice(fresh)
        self.services.profile.ui["volume_advice_seen"] = seen + [f"{a.what}|{a.path}" for a in fresh]
        with contextlib.suppress(Exception):
            self.services.profile.save()

    def show_volume_advice(self, advice) -> None:
        """One dialog per problem folder, once: the work cannot start there. (A method so tests can replace it.)"""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Not enough room for the work")
        box.setText("\n\n".join(a.text for a in advice))
        box.setInformativeText("Open Settings → Folders to pick a drive with more room. This message is shown once "
                               "per folder; the same advice stays in Settings → Folders.")
        box.exec()

    def sweep_stale_locks(self) -> list[str]:
        """Remove locks left by a closed or crashed app (nothing holds them), saying which in the log."""
        try:
            removed = self.services.sweep_stale_locks()
        except Exception:
            LOG.exception("stale lock sweep")
            return []
        for lock in removed:
            LOG.warning("removed a stale lock: %s", lock)
            self.append_log(f"removed a lock left by a closed app: {lock}")
        return removed

    def _resume_queue(self) -> bool:
        """The queue was running when the app last closed: carry on with what is waiting. True when it runs here."""
        try:
            self.queue_runner.start()
        except FstkError as exc:                       # another window already runs it
            LOG.info("queue not resumed: %s", exc)
            self.append_log(f"queue not resumed: {exc}")
            return False
        self.append_log("queue resumed: it was running when the app closed")
        self.queue_panel.refresh()
        if self.episode:
            self.show_episode(self.episode)
        return True

    def _drop_overtaken(self) -> None:
        threading.Thread(target=self.queue_runner.drop_overtaken, name="queue-overtaken", daemon=True).start()

    def _overtaken_left(self, episode: str) -> None:
        self._label_episode_of(episode)
        if episode == self.episode and self.thread is None:
            self._show_saved_progress(episode)             # the newer run speaks for the episode now
            self.update_stage_strip(episode)

    def _adopt_queue(self) -> None:
        """At start, and every 5 s while another window holds the queue: once nobody runs it and it was left
        running with work waiting, this window carries it on. A queue the person stopped stays stopped."""
        runner = self.queue_runner
        if runner.other_runner() is not None:          # another window (or the one closing) has it: look again
            self.queue_watch.start()
            return
        self.queue_watch.stop()
        try:
            waiting = runner.orphaned()
        except Exception:
            LOG.exception("queue: checking for work no window runs")
            return
        if waiting and runner.running:
            self._resume_queue()
        elif runner.running:                            # shown as running: work added later must start too
            with contextlib.suppress(FstkError):
                runner.start()

    def look_for_space(self) -> None:
        """Every minute: queue items stopped for disk space go on by themselves once they fit (owner 2026-12-25). The
        drives are asked on another thread."""
        from fstk.ui.machines_view import load_async

        runner = self.queue_runner
        if self._space_looking or not runner.running or not any(
                i.status == "blocked" and "SPACE FAIL" in (i.detail or "") for i in list(runner.store.items)):
            return
        self._space_looking = True

        def look() -> list[dict]:
            try:
                return self.services.space_is_back(runner)
            except Exception:
                LOG.exception("space: looking for room for stopped work")
                return []

        load_async(look, self._space_found, self)

    def _space_found(self, results: list[dict]) -> None:
        self._space_looking = False
        back = [r for r in results if r["ok"]]
        if not back:
            return
        for r in back:
            self.append_log(f"{r['episode']}: {r['kind']} — there is enough disk space now; it goes on by itself")
        if self.queue_runner.running and self.queue_runner.other_runner() is None:
            with contextlib.suppress(FstkError):         # it starts in its turn, as after the Refresh button
                self.queue_runner.start()
        self.queue_panel.refresh()
        if self.episode in {r["episode"] for r in back} and self.thread is None:
            self.show_episode(self.episode)

    def _space_message(self, episode: str, label: str, detail: str) -> str:
        """What the banner says about a step stopped for disk space ("" when that is not why it stopped)."""
        from fstk.workspace.space import in_words

        words = in_words(detail)
        if not words:
            return ""
        runner = self.queue_runner
        by_itself = runner.running and any(
            i.episode == episode and i.status == "blocked" and "SPACE FAIL" in (i.detail or "")
            for i in list(runner.store.items))
        return f"{label} waits for disk space: {words}." + (" It goes on by itself once there is room." if by_itself else "")

    def machine_jobs(self) -> tuple[list, list]:
        """(running, waiting) work of this machine for its shared status: the window's own run and the queue's."""
        from datetime import UTC, datetime, timedelta

        from fstk.workflow.queue import HELD, QUEUED, RUNNING
        from fstk.workspace.machines import Job

        def eta(tracker) -> tuple[str, str]:
            try:
                snap = tracker.snapshot()
            except Exception:
                return "", ""
            when = ((datetime.now(UTC) + timedelta(seconds=snap.overall_eta)).isoformat()
                    if snap.overall_eta is not None else "")
            return when, (snap.current[0].id if snap.current else "")

        running, queued = [], []
        if self.thread is not None and self.run_episode and self.tracker is not None:
            when, step = eta(self.tracker)
            kind = str(self.tracker.plan.get("job", "run")).split("-", 1)[0]
            running.append(Job(self.run_episode, kind, step, when, "window"))
        runner = getattr(self, "queue_runner", None)
        if runner is not None:
            for it in list(runner.store.items):
                if it.status == RUNNING and (it.waiting_turn or it.paused) and it.episode != self.run_episode:
                    queued.append(Job(it.episode, it.kind, "", "", "queue"))     # waiting its turn, or paused: not running
                elif it.status == RUNNING and it.episode != self.run_episode:
                    tracker = runner.trackers.get(it.id)
                    when, step = eta(tracker) if tracker is not None else ("", "")
                    running.append(Job(it.episode, it.kind, step, when, "queue"))
                elif it.status in (QUEUED, HELD):
                    queued.append(Job(it.episode, it.kind, "", "", "queue"))
        moving, after = self._media_transfer_jobs()
        return moving + running, queued + after

    def _media_transfer_jobs(self) -> tuple[list, list]:
        """A hand-off's media being copied, for the machine status: (transfers, runs that join the queue once
        their media are here). Shown as "receiving" / "sending" on every machine (owner 2026-12-01)."""
        from datetime import UTC, datetime, timedelta

        from fstk.workspace.machines import RECEIVING, SENDING, Job

        moving, after = [], []
        waiting = getattr(self, "_queue_after_bring", None) or set()
        for episode, p in list((getattr(self, "_media_progress", None) or {}).items()):
            from fstk.core.rate import line

            done, total = int(p.get("done") or 0), int(p.get("total") or 0)
            rate = p.get("rate")
            step = (line(rate, left=False) if rate is not None else
                    f"{done / 2**30:,.1f} of {total / 2**30:,.1f} GiB") if total else "starting"
            if p.get("how") == "bring" and episode in waiting:
                step += "; then joins the queue"
            eta = ""
            left = rate.shown_remaining() if rate is not None else None      # the same figure as the banner
            if left is not None and total > done:
                eta = (datetime.now(UTC) + timedelta(seconds=left)).isoformat()
            moving.append(Job(episode, RECEIVING if p.get("how") == "bring" else SENDING, step, eta, "window"))
        for episode, r in (getattr(self, "_sending", None) or {}).items():
            eta = ((datetime.now(UTC) + timedelta(seconds=r["left_s"])).isoformat() if r["left_s"] is not None else "")
            moving.append(Job(episode, SENDING, f"{r['line'].split(' · about')[0]} to {r['to']}", eta, "window"))
        for episode in sorted(waiting):
            kind = "remaining work"
            with contextlib.suppress(Exception):
                kind = "delivery" if self.services.intake_done(episode) else "intake"
            after.append(Job(episode, kind, "after its media arrive", "", "handoff"))
        return moving, after

    def _open_from_overview(self, canonical: str) -> None:
        self.select_episode(canonical)
        self.tabs.setCurrentWidget(self.progress_panel)

    # ---------------------------------------------------------------- the other computers' apps, directly (ADR 0045)
    def start_link(self) -> None:
        self.link_news.connect(self._link_changed, Qt.ConnectionType.QueuedConnection)

        def news(device: str, rels: list[str]) -> None:           # on one of the link's threads
            with contextlib.suppress(RuntimeError):               # the window has closed
                self.link_news.emit(device, rels)

        try:
            self.services.start_link(news)
        except (FstkError, OSError) as exc:
            LOG.warning("no direct connection to the other computers: %s", exc)
            self.append_log(f"the other computers are only reached through the shared folder: {exc}", "warn")

    @Slot(str, object)
    def _link_changed(self, device: str, rels) -> None:
        """Another computer's app said what changed there ([]: it is not reached directly any more)."""
        if rels and any(r.startswith("episodes/") for r in rels):
            self.rung.ask(f"from {device}", lambda: self.services.incoming_from(device), self._incoming_loaded, again=True)
            self.check_peers()
        else:
            self.looks.ask("machines", self.services.machines, self._peers_loaded, again=True)
        if self.tabs.currentWidget() is self.queue_panel:
            self.machines_view.refresh()

    def _wait_for_answer(self, episodes: list[str], device: str) -> None:
        """After a hand-off: say when the other computer's app has it, or that it does not answer. Before, nobody could
        tell and the hand-off was made a second time (Flex 2026-12-26)."""
        import time

        if self.services.link() is None:
            return
        name, begun, said = device.rsplit("-", 1)[0], time.monotonic(), []
        which = " and ".join(episodes)

        def look() -> None:
            if not all(self.services.handoff_record_stands(e, device) for e in episodes):
                return timer.stop()                      # taken back, or finished
            if all(self.services.handoff_heard(e, device) for e in episodes):
                self.append_log(f"{name} has the hand-off of {which} and asks there whether to take it over")
                return timer.stop()
            waited = time.monotonic() - begun
            if waited > ANSWER_S and not said:
                said.append(True)
                why = self.services.reached(device)[1]
                self.append_log(f"no answer from {name} yet about {which}" + (f" ({why})" if why else "") + ". The hand-off lies "
                                f"in the shared folder, and {name} finds it there once its app is open. There is no need to "
                                "hand it off again.", "warn")
            if waited > 1800:
                timer.stop()
            return None

        timer = QTimer(self)
        timer.setInterval(1000)
        timer.timeout.connect(look)
        timer.start()

    def listen_for_doorbell(self) -> None:
        """Every couple of seconds: has another machine rung this one? Read in the background (a share can be slow);
        one look at a time."""
        if self._bell_busy or not self.profile_has_shared():
            return
        from fstk.ui.machines_view import load_async

        self._bell_busy = True
        load_async(self.services.doorbells, self._bells_heard, self)

    def _bells_heard(self, bells) -> None:
        self._bell_busy = False
        bells = bells if isinstance(bells, dict) else {}
        before, self._bells = self._bells, bells
        if before is None:
            return                                        # the first look only learns where things stand
        rang = [peer for peer, when in bells.items() if when and when != before.get(peer)]
        if rang:
            LOG.info("doorbell from %s: reading the shared folder now", ", ".join(sorted(rang)))
            # what they rang about first: three small files, not every episode of every computer
            self.rung.ask("rung " + " ".join(sorted(rang)), lambda: self.services.rung_for(rang), self._incoming_loaded,
                          again=True)
            self.check_peers()

    def profile_has_shared(self) -> bool:
        return bool(getattr(self.services.profile, "shared_root", None))

    def check_peers(self) -> None:
        """Read the other machines' status in the background: announce reviews waiting there, and machines that run
        a different version of the app."""
        from fstk.ui.machines_view import load_async

        self.looks.ask("incoming", self.services.incoming_handoffs, self._incoming_loaded)
        self.handoff_cancel.check()
        self.looks.ask("declined", self.services.declined_handoffs, self._declines_loaded)
        self.looks.ask("completed", self.services.completed_handoffs, self._completed_loaded)
        self.looks.ask("machines", self.services.machines, self._peers_loaded)
        self.auto_share.tick()
        if not getattr(self, "_after_bring_seeded", False):        # kept across a restart: read from the records
            self._after_bring_seeded = True
            load_async(self.services.awaiting_media, self._awaiting_media_loaded, self)
            load_async(self.services.tidy_shared_statuses, self._tidied_loaded, self)
        else:
            self._retry_brings()

    def _tidied_loaded(self, episodes) -> None:
        if episodes:
            self.append_log("the other machines no longer see " + ", ".join(episodes)
                            + " as active here: they were removed from this machine")

    def _awaiting_media_loaded(self, episodes) -> None:
        if episodes:
            waiting = getattr(self, "_queue_after_bring", None)
            if waiting is None:
                waiting = self._queue_after_bring = set()
            waiting.update(episodes)
            self.append_log("waiting for the media of " + ", ".join(sorted(episodes))
                            + " to come over; their work joins the queue then")
        self._retry_brings()

    BRING_RETRY_S: ClassVar[int] = 120

    BRING_RETRY_MAX_S = 30 * 60

    def bring_retry_after(self, episode: str) -> float:
        """Seconds between automatic tries: doubles with each try that brought nothing new, up to half an hour
        (Legion 2026-12-03: one file that could never come was tried every two minutes for seven hours)."""
        stalls = (getattr(self, "_bring_stalls", None) or {}).get(episode, 0)
        return min(self.BRING_RETRY_S * 2 ** min(stalls, 10), self.BRING_RETRY_MAX_S)

    def _retry_brings(self) -> None:
        """A taken-over episode whose media were not all there yet (the sender still copying, or not reachable):
        bring them again every few minutes until they are all here; then its work joins the queue."""
        import time

        tries = getattr(self, "_bring_tries", None) or {}
        jobs = getattr(self, "_media_jobs", None) or {}
        for episode in sorted(getattr(self, "_queue_after_bring", None) or set()):
            if episode in jobs or time.monotonic() - tries.get(episode, -1e9) < self.bring_retry_after(episode):
                continue
            LOG.info("bring %s: trying again", episode)
            self.move_media("bring", episode, quiet=True)

    # ---------------------------------------------------------------- hand-offs addressed to this machine
    def _handoff_key(self, item: dict) -> tuple:
        return (item["episode"], item["from"], (item.get("handoff") or {}).get("utc"))

    @Slot(object)
    def _incoming_loaded(self, items) -> None:
        """A hand-off another machine made to this one: ask once whether to take it over (owner 2026-12-01)."""
        asked = getattr(self, "_handoffs_asked", None)
        if asked is None:
            asked = self._handoffs_asked = set()
        for item in items or []:
            # sent by the other app itself: answered without asking, also while a question about another hand-off is
            # still open on screen (it may be nobody's turn at this computer for hours)
            if self._handoff_key(item) not in asked and self.auto_share.incoming(item, items):
                asked.add(self._handoff_key(item))
        if getattr(self, "_handoff_asking", False):
            return
        for item in items or []:
            key = self._handoff_key(item)
            if key in asked or (item.get("handoff") or {}).get("auto") is not None:
                continue
            both = self._handed_with(item, items)
            if not both:                                 # its other part is on its way: asked about once, for both
                continue
            asked.update(self._handoff_key(i) for i in both)
            self._handoff_asking = True
            try:
                self.ask_incoming_handoff(both[0], *both[1:])
            finally:
                self._handoff_asking = False
            return                                       # one question at a time; the next check asks the next

    def _handed_with(self, item: dict, items: list[dict]) -> list[dict]:
        """The hand-off, with the other part of a two-part story sent together with it, Part I first ([] = the other
        part has not shown up yet). One whose other part was taken over here already is asked about by itself."""
        together = (item.get("handoff") or {}).get("together") or {}
        if not together:
            return [item]
        by_name = {i["episode"]: i for i in items
                   if ((i.get("handoff") or {}).get("together") or {}).get("id") == together.get("id")}
        both = [by_name[p] for p in together.get("parts") or [] if p in by_name]
        if len(both) == len(together.get("parts") or []):
            return both
        with contextlib.suppress(FstkError, OSError, ValueError):
            if any(self.services.adopted_together(p).get("id") == together.get("id") for p in together["parts"]):
                return [item]
        return []

    def _handoff_choice_incoming(self, item: dict, other: dict | None = None) -> str | None:
        """"accept", "decline" or None (not now). ``other``: the second part of a two-part story, sent with it."""
        h = item.get("handoff") or {}
        sender = str(item["from"]).rsplit("-", 1)[0]
        rows = [r for i in (item, other or {}) for r in (i.get("handoff") or {}).get("media") or []
                if r.get("present") and r.get("needed", True)]
        gib = sum(int(r.get("bytes") or 0) for r in rows) / 2**30
        if (h.get("direct") or {}).get("token"):
            media = f"Its media ({gib:,.1f} GiB) come directly from {sender} over the network."
        elif h.get("transfer"):
            media = f"Its media ({gib:,.1f} GiB) come through the shared folder."
        else:
            media = ("Its media are not sent: this machine downloads or renders what it needs."
                     if not rows else f"{sender} did not send its media ({gib:,.1f} GiB): this machine downloads or "
                                      "renders what it needs, unless it reaches them on a shared disk.")
        title = f"{item['episode']}" + (f" — {item['title']}" if item.get("title") else "")
        if other:
            title = f"both parts of a two-part episode, {item['episode']} and {other['episode']},"
        box = QMessageBox(QMessageBox.Icon.Question, "Hand-off to this machine",
                          f"{sender} handed {title} to this machine.", parent=self)
        info = [media]
        if h.get("note"):
            info.insert(0, f"Note from {sender}: {h['note']}")
        blocked = item.get("blocked") or (other or {}).get("blocked")
        if blocked:
            info.append(f"It cannot be taken over yet: {blocked}.")
        box.setInformativeText("\n\n".join(info))
        accept = None if blocked else box.addButton("Accept", QMessageBox.ButtonRole.AcceptRole)
        later = box.addButton("Not now", QMessageBox.ButtonRole.RejectRole)
        decline = box.addButton("Decline", QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(accept or later)
        box.exec()
        clicked = box.clickedButton()
        return "accept" if accept is not None and clicked is accept else "decline" if clicked is decline else None

    def ask_incoming_handoff(self, item: dict, other: dict | None = None) -> None:
        choice = self._handoff_choice_incoming(item, other) if other else self._handoff_choice_incoming(item)
        both = [i for i in (item, other) if i]
        episode, source = " and ".join(i["episode"] for i in both), item["from"]
        LOG.info("action incoming-handoff episode=%s from=%s choice=%s", episode, source, choice)
        if choice == "accept":
            reports = {}
            try:
                if other:                                # both can be taken over, before the first one is
                    for i in both:
                        self.services.check_adoptable(i["episode"], source=source, handoff=i["handoff"])
                for i in both:
                    reports[i["episode"]] = self.services.adopt(i["episode"], source=source, actor=self.actor)
            except (FstkError, OSError) as exc:
                for i in both:                           # what did not come over is asked about again
                    if i["episode"] not in reports:
                        self._handoffs_asked.discard(self._handoff_key(i))
                QMessageBox.warning(self, "Not taken over", str(exc))
                if not reports:
                    return
            self.append_log(f"took over {' and '.join(reports)} from {source}")
            self.refresh()
            self.select_episode(item["episode"])
            for ep, report in reports.items():
                self._after_takeover(ep, report)
        elif choice == "decline":
            try:
                for i in both:
                    self.services.decline_handoff(i["episode"], source=source, handoff=i.get("handoff") or {},
                                                  actor=self.actor)
            except (FstkError, OSError) as exc:
                QMessageBox.warning(self, "Decline", str(exc))
                return
            self.append_log(f"declined the hand-off of {episode} from {source}; {source} is told")
            self.set_banner(f"Declined {episode} from {source}. {source} is told and can take it back.", "info")
        else:
            self.append_log(f"{episode} handed over from {source} is waiting: take it over from Find or add "
                            "episode… (Take over) when you are ready")

    def _after_takeover(self, episode: str, report: dict) -> None:
        """A hand-off was taken over here (owner 2026-12-01): its remaining work joins this machine's queue and
        starts by the queue's order and one-heavy-job rule. With media still to bring, it is queued once they are
        all here, so it never starts without them."""
        from fstk.workspace.shared import still_missing

        if still_missing(report.get("media") or []):
            waiting = getattr(self, "_queue_after_bring", None)
            if waiting is None:
                waiting = self._queue_after_bring = set()
            waiting.add(episode)
            self.move_media("bring", episode)
        else:
            self._queue_next_run(episode)

    def _queue_next_run(self, episode: str) -> str | None:
        """Queue the episode's next run (intake until it is done, then delivery), as Run would, without asking.
        Returns the kind queued, or None (said why in the log and banner)."""
        try:
            kind = "delivery" if self.services.intake_done(episode) else "intake"
            blocker = self.services.run_blocker(episode)
            if blocker:
                self.append_log(f"{episode}: not queued again — {blocker}")
                if "in the queue" in blocker:            # added by hand meanwhile: make sure the queue runs it
                    with contextlib.suppress(Exception):
                        self.queue_runner.regate(episode)  # it waited for these media: they are here now
                    with contextlib.suppress(FstkError):
                        self.queue_runner.start()
                    self.queue_panel.refresh()
                return None
            if kind == "delivery" and self.services.dvd_unset(episode):
                self._queue_until_dvd(episode)
                return kind
            writer = self.services.write_delivery_plan if kind == "delivery" else self.services.write_intake_plan
            self.services.enqueue_plan(writer(episode))
        except (FstkError, OSError) as exc:
            self.append_log(f"{episode}: its remaining work could not be queued: {exc}", "warn")
            self.set_banner(f"{episode} is here, but its remaining work could not be queued: {exc}", "warn")
            return None
        with contextlib.suppress(FstkError):
            self.queue_runner.start()
        self.queue_panel.refresh()
        LOG.info("takeover %s: %s queued", episode, kind)
        self.append_log(f"{episode}: its {kind} joined the queue")
        self.set_banner(f"{episode} is taken over: its {kind} joined this machine's queue and runs in its turn "
                        "(see the Queue tab).", "good")
        return kind

    def _queue_until_dvd(self, episode: str) -> None:
        """Its finished file takes its place in the queue and waits there for the DVD choice, also across a restart. It was
        only said before, and choosing the DVD then started nothing (Legion 2026-12-26, S01E03)."""
        self.queue_runner.store.add(episode, "delivery")
        with contextlib.suppress(FstkError):
            self.queue_runner.start()
        self.queue_panel.refresh()
        text = f"{episode} is here. Choose its DVD, or say that there is none: then it goes on by itself."
        self.append_log(text, "warn")
        self.notify("Choose the DVD", text)
        self.set_banner(text, "warn", [("Choose DVD…", lambda: self._choose_dvd_of(episode))], kind="needs")

    def _choose_dvd_of(self, episode: str) -> None:
        self.select_episode(episode)
        self.open_dvd()

    @Slot(object)
    def _declines_loaded(self, items) -> None:
        """This machine's hand-off was declined on the other machine: say so once, offer to take it back."""
        told = getattr(self, "_declines_told", None)
        if told is None:
            told = self._declines_told = set()
        new = [d for d in items or [] if (d["episode"], d["to"], d.get("utc")) not in told]
        mine = {d["episode"] for d in new if self.auto_share.is_mine(d["episode"])}     # (two parts come back as one)
        for d in new:
            told.add((d["episode"], d["to"], d.get("utc")))
            to = str(d["to"]).rsplit("-", 1)[0]
            if d.get("gave_back"):
                self.handoff_cancel.gave_back(d)
                continue
            if d["episode"] in mine:
                self.auto_share.take_back(d["episode"], f"{to} did not take it" + (f": {d['why']}" if d.get("why") else ""))
                continue
            text = f"{to} declined the hand-off of {d['episode']}" + (f": {d['why']}" if d.get("why") else "") + "."
            self.append_log(text, "warn")
            self.notify("Hand-off declined", text)
            self.set_banner(text + " It is still handed off here.", "warn",
                            [("Take it back", lambda *_, e=d["episode"]: self._take_back(e))])

    # ---------------------------------------------------------------- a finished hand-off (owner 2026-12-01)
    def confirm_handoff(self, episode: str, step: str) -> None:
        """Receiver: a step of a taken-over episode passed here. Once its media are all here and checked, the
        sender is told (once), and it frees its copy."""
        from fstk.ui.machines_view import load_async

        told = getattr(self, "_receipts", None)
        if told is None:
            told = self._receipts = set()
        if episode in told:
            return
        try:
            if not self.services.was_adopted(episode):
                return
        except (FstkError, OSError, ValueError):
            return
        told.add(episode)

        def work():
            try:
                return self.services.confirm_handoff_received(episode, step=step, actor=self.actor)
            except Exception as exc:              # reported, never silent
                return None, str(exc)

        def done(result) -> None:
            doc, why = result if isinstance(result, tuple) else (None, "")
            pending = self._receipt_pending()
            if doc:
                pending.pop(episode, None)
                source = str(doc.get("from") or "").rsplit("-", 1)[0]
                how = " and ".join(doc.get("via") or []) or "the shared folder"
                what = "" if step == "media brought over" else f", {step} passed here"
                self.append_log(f"{episode}: told {source} the hand-off is complete (media here and checked{what}; "
                                f"sent {how}); {source} removes its copy")
            elif why:
                told.discard(episode)            # tried again every few minutes, and at the next step
                first = episode not in pending
                pending[episode] = (step, time.monotonic())
                if first:
                    self.append_log(f"{episode}: the sending machine keeps its copy for now: {why}. Tried again "
                                    f"every {RECEIPT_RETRY_S // 60} minutes.", "warn")
                else:
                    LOG.info("%s: receipt not sent yet: %s", episode, why)

        load_async(work, done, self)

    def _receipt_pending(self) -> dict:
        pending = getattr(self, "_receipts_waiting", None)
        if pending is None:
            pending = self._receipts_waiting = {}
        return pending

    def _retry_receipts(self) -> None:
        """Receiver: a "received" note that could not be given (the sender was out of reach, or the shared folder
        was gone) is tried again every few minutes, not only when the next step passes (Mac 2026-12-12)."""
        now = time.monotonic()
        for episode, (step, when) in list(self._receipt_pending().items()):
            if now - when >= RECEIPT_RETRY_S:
                self._receipt_pending()[episode] = (step, now)
                self.confirm_handoff(episode, step)

    def _completed_loaded(self, items) -> None:
        """Sender: the target confirmed a hand-off: remove the episode here and free its files, then say so."""
        from fstk.ui.machines_view import load_async

        busy = getattr(self, "_finishing", None)
        if busy is None:
            busy = self._finishing = set()
        for it in items or []:
            episode = it["episode"]
            if episode in busy:
                continue
            busy.add(episode)                      # once per session; a failed removal is retried from its banner

            def work(e=episode):
                try:
                    return self.services.finish_handoff(e, actor=self.actor)
                except Exception as exc:          # reported, never silent
                    return exc

            load_async(work, lambda result, e=episode: self._handoff_finished(e, result), self)

    def _handoff_finished(self, episode: str, result) -> None:
        if isinstance(result, Exception):
            text = f"{episode} is running on the other machine, but its copy here could not be removed: {result}"
            self.append_log(text, "warn")
            self.set_banner(text, "warn", [("Try again", lambda *_, e=episode: self._retry_finish(e))])
            return
        from fstk.workspace.machines import short_name

        to = short_name(str(result.get("to") or ""))
        text = (f"{episode} is complete on {to}: its media arrived there checked and its work is running. Removed "
                f"here, {result.get('bytes', 0) / 2**30:,.1f} GiB freed.")
        if result.get("kept"):
            text += " Kept: " + "; ".join(result["kept"])
        self.append_log(text)
        self.notify("Hand-off complete", f"{episode} runs on {to}; removed here")
        if self.episode == episode and self.thread is None:
            self.tracker = None
            self.progress_panel.set_tracker(None)
            self.progress_panel.set_runs([], None)
        self.refresh()
        if not self.episodes.count():
            self.show_no_episode()
        self.set_banner(text, "good")
        self.publish_machine_status()
        self._recheck_space_after_freeing(episode)

    def _recheck_space_after_freeing(self, episode: str) -> None:
        """Space was freed (a finished hand-off removed its copy here): items that stopped because the disk was full
        are measured again and wait in the queue again when they now fit (Legion 2026-12-12: S01E03's delivery stayed
        blocked all night behind S03E09's 410 GB)."""
        runner = getattr(self, "queue_runner", None)
        if runner is None:
            return
        from fstk.ui.background import ask

        ask(self, lambda: self.services.recheck_queue_space(runner), lambda found: self._space_after_freeing(episode, found),
            lambda exc: LOG.warning("space re-check after %s was removed: %s", episode, exc))

    def _space_after_freeing(self, episode: str, results: list[dict]) -> None:
        runner = self.queue_runner
        back = [r for r in results if r["ok"]]
        for r in back:
            self.append_log(f"{r['episode']}: {r['kind']} — enough space now that {episode} was removed here; "
                            "waiting in the queue again")
        if back and runner.running and runner.other_runner() is None:
            with contextlib.suppress(FstkError):         # what fits again starts in its turn (as the Queue tab does)
                runner.start()
        if back:
            self.refresh()

    def _retry_finish(self, episode: str) -> None:
        (getattr(self, "_finishing", None) or set()).discard(episode)
        self.check_peers()

    def _take_back(self, episode: str) -> None:
        try:
            back = self.services.reclaim(episode, actor=self.actor)
        except (FstkError, OSError) as exc:
            QMessageBox.warning(self, "Take it back", str(exc))
            return
        self.append_log(f"took back the hand-off of {' and '.join(back)}")
        self.set_banner(f"{' and '.join(back)} {'run' if len(back) > 1 else 'runs'} on this machine again.", "good")
        if self.episode == episode:
            self.show_episode(episode)

    @Slot(object)
    def _peers_loaded(self, statuses) -> None:
        from fstk.ui.machines_view import version_problems
        from fstk.workspace.machines import short_name

        statuses = list(statuses or [])
        waiting = {(ms.device, a["episode"], a["review"]): (short_name(ms.machine), a)
                   for ms in statuses if not ms.mine and not ms.stale for a in ms.awaiting}
        first = self._peer_seen is None
        for key in sorted(set(waiting) - (self._peer_seen or set())):
            machine, a = waiting[key]
            text = f"{machine}: {a['episode'].split(':')[-1]} {a.get('title') or a['review']} is waiting"
            self.append_log(f"on another machine — {text}")
            if not first:
                self.notify("Needs your review on another machine", text)
        self._peer_seen = set(waiting)
        self._check_idle_offers(statuses)
        for line in version_problems(statuses):
            if line not in self._peer_versions:
                self._peer_versions.add(line)
                self.append_log(f"different version of the app: {line}")

    def _check_idle_offers(self, statuses) -> None:
        """An idle machine while an episode waits here: suggest the hand-off (never done automatically)."""
        from fstk.ui.machines_view import load_async
        from fstk.workspace.machines import idle_offers

        offers = [o for o in idle_offers(statuses) if o.key not in self._offer_dismissed]
        if not offers:
            self.machines_view.show_offer(None)
            return

        def check() -> list:                              # reads the shared folder: off the window thread
            return [o for o in offers if not self.services.frozen_reason(o.episode)]

        load_async(check, self._offers_checked, self)

    @Slot(object)
    def _offers_checked(self, offers) -> None:
        offers = [o for o in list(offers or []) if o.key not in self._offer_dismissed]
        offer = offers[0] if offers else None
        self.machines_view.show_offer(offer)
        if offer is not None and offer.key not in self._offer_announced:
            self._offer_announced.add(offer.key)
            self.append_log(f"suggestion — {offer.text()} Queue tab › Machines › Hand off…")
            self.notify("A machine is free", offer.text())

    def _offer_accepted(self, episode: str) -> None:
        self.select_episode(episode)
        if self.episode == episode:
            self.ask_handoff()

    def _offer_dismissed_for(self, episode: str, device: str) -> None:
        self._offer_dismissed.add((episode, device))
        self.append_log(f"suggestion dismissed — {episode} stays in this machine's queue")

    def publish_machine_status(self) -> None:
        """Write this machine's status to the shared folder, off the window thread (the share may be slow)."""
        import threading

        if getattr(self, "_publishing", False):
            return
        try:
            running, queued = self.machine_jobs()
        except Exception:
            LOG.exception("machine status: could not collect this machine's work")
            return
        self._publishing = True

        def work() -> None:
            try:
                self.services.publish_machine_status(running, queued)
            except Exception:
                LOG.exception("machine status: could not publish")
            finally:
                self._publishing = False

        threading.Thread(target=work, name="machine-status", daemon=True).start()

    def closeEvent(self, event) -> None:
        """Closing mid-run stops it cleanly: tools are ended, unfinished files removed, state saved. File
        transfers in progress are named first, with the choice not to close (owner 2026-12-01)."""
        if self.bundle_thread is not None and self.bundle_thread.isRunning():
            self.append_log("keep the app open until the debug bundle has finished saving")
            event.ignore()
            return
        moving = self.transfers_here()
        if moving:
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Warning)
            box.setWindowTitle("Files are being transferred")
            box.setText("Files are being transferred:\n\n" + "\n".join(f"• {m}" for m in moving[:6])
                        + ("\n…" if len(moving) > 6 else "")
                        + "\n\nClosing the app stops these transfers. What was copied is kept and the copy picks "
                        "up from there next time, but the other machine waits until this app is open again. A DVD "
                        "being copied into a working folder starts over.")
            keep = box.addButton("Keep the app open", QMessageBox.RejectRole)
            close = box.addButton("Close anyway", QMessageBox.AcceptRole)
            box.setDefaultButton(keep)
            box.exec()
            if box.clickedButton() is not close:
                LOG.info("action close: kept open for %d transfer(s)", len(moving))
                event.ignore()
                return
            LOG.info("action close: closing with %d transfer(s) in progress", len(moving))
            for cancel in list((getattr(self, "_media_jobs", None) or {}).values()):
                cancel.set()
        if getattr(self, "pack_thread", None) is not None:   # an opening pack being made: stop its DVD read
            self.pack_cancel.set()
            self.pack_thread.quit()
            self.pack_thread.wait(10000)
        # a restart stops downloads without asking (they resume from what is on disk); closing otherwise asks
        restarting = bool(getattr(self, "_restarting", False))
        queue_busy = getattr(self, "queue_runner", None) is not None and self.queue_runner.busy(
            ignore_downloads=restarting)
        if restarting and not queue_busy and self.thread is not None and self._window_run_downloading_only():
            engine = self.worker.engine                  # only downloading: stopped, it resumes after the restart
            engine.cancel.set()
            engine.resume()
            self.thread.quit()
            self.thread.wait(30_000)
            self.thread = None
        if (self.thread is None or self.worker is None) and not queue_busy:
            if getattr(self, "queue_runner", None) is not None:
                self.queue_runner.shutdown(5)
            with contextlib.suppress(Exception):
                self.services.stop_media_server()        # its address leaves the shared folder with it
            self._closing()
            event.accept()
            if getattr(self, "_restarting", False):
                self._start_new_copy()
            return
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle("A run is in progress")
        box.setText(("The queue is working" if queue_busy and self.thread is None else "A plan is still running")
                    + ".\n\nStop it and close? Finished steps and captures are saved and "
                    "picked up again next time; only the piece being worked on right now starts over.")
        stop = box.addButton("Stop and close", QMessageBox.AcceptRole)
        box.addButton("Keep running", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is not stop:
            event.ignore()
            return
        LOG.info("action close-while-running: stopping")
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            stopped = True
            if queue_busy:              # queued items go back to queued and resume next time the app opens
                stopped = self.queue_runner.shutdown(120)
            if self.thread is not None and self.worker is not None:
                self.cancel_run()
                self.thread.quit()
                stopped = self.thread.wait(120_000) and stopped
        finally:
            QApplication.restoreOverrideCursor()
        if not stopped:
            LOG.warning("run did not stop within 120 s; closing anyway (saved state is kept)")
        with contextlib.suppress(Exception):
            self.services.stop_media_server()
        self._closing()
        event.accept()
        if getattr(self, "_restarting", False):
            self._start_new_copy()

    def _shown_engine(self):
        """The engine of the run the Progress tab shows: this window's own, or the queue's for this episode."""
        if self.worker and self.worker.engine:
            return self.worker.engine
        item = self._live_queue_item(self.episode)
        if item is None:
            return None
        entry = self.queue_runner.active.get(item.id)
        return entry[1] if entry else None

    def _live_queue_item(self, episode: str | None):
        """The queue item running this episode in this window's queue, else None."""
        from fstk.workflow.queue import RUNNING

        if not episode:
            return None
        item = next((i for i in self.queue_runner.store.items if i.episode == episode and i.status == RUNNING), None)
        return item if item is not None and item.id in self.queue_runner.active else None

    def cancel_run(self) -> None:
        engine = self._shown_engine()
        if engine is not None:
            engine.cancel.set()
            engine.resume()                              # a paused run must wake up to cancel
        self.append_log("cancel requested")

    def _pausable(self, episode: str | None):
        """What Pause and Resume work on for this episode: the engine of this window's own run, or its queue item
        (running here, else the one waiting). None: nothing of it runs or waits here."""
        from fstk.workflow.queue import HELD, QUEUED

        if not episode:
            return None
        if self.thread is not None and self.run_episode in (None, episode):
            return getattr(self.worker, "engine", None)
        if self.queue_runner.other_runner() is not None:
            return None
        return self._live_queue_item(episode) or next(
            (i for i in self.queue_runner.store.items if i.episode == episode and i.status in (QUEUED, HELD)), None)

    def toggle_pause(self) -> None:
        """Pause or resume the episode shown, and only that one (ADR 0044)."""
        what = self._pausable(self.episode)
        LOG.info("action pause-toggle episode=%s", self.episode)
        if what is None:
            return
        pause = not what.paused
        if hasattr(what, "episode") and hasattr(what, "id"):
            self.queue_runner.set_paused(what.id, pause)
        else:
            what.pause() if pause else what.resume()
        self._show_pause(self.episode)
        self.update_progress()
        self._label_episode_of(self.episode)
        self.queue_panel.refresh()

    def _show_pause(self, episode: str | None) -> None:
        """The Pause / Resume button and menu line, for the episode shown."""
        what = self._pausable(episode)
        paused = bool(what is not None and what.paused)
        live = what is not None and (not hasattr(what, "status") or what.status == "running")
        self.pause_action.setText("Resume this episode" if paused else "Pause this episode")
        self.pause_action.setEnabled(what is not None)
        if live or paused:                                     # one that waits shows Resume once it is paused
            self.progress_panel.set_running(live, paused=paused, waits=paused and not live)

    def _remember_panes(self, sizes: dict) -> None:
        """Keep where the person put a pane's edge (one splitter's sizes at a time)."""
        try:
            current = dict(self.services.app_prefs().get("pane_sizes") or {})
            current.update(sizes)
            self.services.save_app_prefs({"pane_sizes": current})
        except Exception:
            LOG.exception("could not remember the pane sizes")

    def _remember_progress_columns(self, widths: dict) -> None:
        """Keep the Progress table's column widths the person chose for the next session."""
        try:
            self.services.save_app_prefs({"progress_columns": widths})
        except Exception as exc:  # a preference that cannot be saved must not disturb a run
            LOG.warning("could not remember the progress column widths: %s", exc)

    # ------------------------------------------------------------------ restart from a step
    def restart_step(self, step_id: str) -> None:
        """"Restart from here" on a Progress row: confirm, mark the step and the steps after it, run the job."""
        if self.thread is not None:
            QMessageBox.information(self, "A job is running", "Wait for the current run to end, or cancel it, "
                                                              "before restarting a step.")
            return
        episode, plan = self.episode, (self.tracker.plan if self.tracker else None)
        if not episode or not plan:
            return
        job = plan["job"]
        from fstk.workflow.engine import _descendants

        if step_id not in {s["id"] for s in plan["steps"]}:       # the sound choice, made by an earlier run
            import copy

            from fstk.workflow.engine import with_sound_choice

            plan = copy.deepcopy(plan)
            with_sound_choice(plan, {"steps": {}})
        later = [s["id"] for s in plan["steps"] if s["id"] in _descendants(plan, step_id)]
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Restart from here")
        box.setText("Are you sure?  This will overwrite previous work.")
        box.setInformativeText(
            f"{step_id} runs again in {job} and its previous result is replaced."
            + (f"\n\nAfter it: {', '.join(later)} — each is kept only if {step_id} gives exactly the same "
               "result back; otherwise it runs again too." if later else ""))
        go = box.addButton("Continue", QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole))
        box.exec()
        if box.clickedButton() is not go:
            LOG.info("action restart-from canceled episode=%s job=%s step=%s", episode, job, step_id)
            return
        LOG.info("action restart-from episode=%s job=%s step=%s", episode, job, step_id)
        try:
            path, affected = self.services.restart_from(episode, job, step_id, self.actor)
        except FstkError as exc:
            QMessageBox.warning(self, "Cannot restart", str(exc))
            return
        self.append_log(f"restart from {step_id} in {job}: {', '.join(affected)} marked to run again")
        self.start_plan(str(path))

    # ------------------------------------------------------------------ DVD opening pack
    def _update_pack_target(self, episode: str) -> None:
        """The Save icon beside dvd-probe: shown only when the episode has a DVD; its tip names the target file."""
        target = None
        with contextlib.suppress(FstkError, OSError, ValueError):
            if self.services.dvd_status(episode).get("state") == "set":
                target = self.services.opening_pack_target(episode)
        saved = bool(target) and self.services.seen.get(("file", str(target)), target.is_file, False)
        self.progress_panel.set_pack_target(str(target) if target else None, saved)
        self.progress_panel.set_more_copies(self._more_copies_possible(episode))

    def _more_copies_possible(self, episode: str) -> bool:
        """The item has more copies than the episode uses or is set to use (ADR 0021): Use more copies… is offered,
        also while the download runs (owner 2026-12-11)."""
        try:
            st = self.services.copies_status(episode, showing=True)
        except (FstkError, OSError, ValueError):
            return False
        now = st["current"] or st["count"]
        return bool(st["in_item"] and now and now < st["in_item"])

    def save_opening_pack(self, force: bool = False) -> None:
        """Save icon on dvd-probe: write this DVD's opening pack (ADR 0006) where the tooltip says."""
        if not self.episode or self.pack_thread is not None:
            return
        episode = self.episode
        target = self.services.opening_pack_target(episode)
        if target.is_file() and not force and QMessageBox.question(
                self, "Replace the opening pack?",
                f"An opening pack for {episode} is already saved:\n{target}\n\nReplace it with one made from this "
                f"episode's DVD?") != QMessageBox.StandardButton.Yes:
            return
        LOG.info("action save-opening-pack episode=%s force=%s", episode, force)
        self.append_log(f"saving the DVD opening pack for {episode} → {target} …")
        self.pack_thread = QThread(self)
        import threading

        self.pack_cancel = threading.Event()
        cancel = self.pack_cancel
        self.pack_worker = CallWorker(lambda: self.services.save_opening_pack(episode, force=force, cancel=cancel))
        self.pack_worker.moveToThread(self.pack_thread)
        self.pack_thread.started.connect(self.pack_worker.run)
        self.pack_episode = episode
        # A bound method of this window, not a lambda: a lambda has no thread of its own, so Qt ran it on the pack
        # thread, which then waited on itself and showed a dialog from the wrong thread (Mac abort, 2026-11-29).
        self.pack_worker.done.connect(self._pack_done_slot)
        self.pack_worker.failed.connect(self._pack_failed)
        self.pack_thread.start()

    def _pack_end(self) -> None:
        if self.pack_thread:
            self.pack_thread.quit()
            self.pack_thread.wait()
        self.pack_thread = None

    @Slot(object)
    def _pack_done_slot(self, res) -> None:
        self._pack_done(getattr(self, "pack_episode", "") or self.episode, res)

    def _pack_done(self, episode: str, res: dict) -> None:
        self._pack_end()
        pack = res["pack"]
        if not res["written"]:
            self.append_log(f"opening pack for {episode} not saved: {res['why']}")
            if QMessageBox.question(
                    self, "Opening pack not distinctive",
                    f"Not saved: {res['why']}.\n\nWithout the DVD, such a pack could start the episode in the "
                    f"wrong place. Save it anyway?") == QMessageBox.StandardButton.Yes:
                self.save_opening_pack(force=True)
            return
        how = "decoded from the DVD" if res["decoded"] else "from DVD alignment's thumbnails"
        msg = (f"Saved the DVD opening pack for {episode} ({how}): {pack.seconds:g} s of opening from DVD frame "
               f"{pack.opening_dvd_frame}, next best match elsewhere {res['runner_up_ncc']}.\n{res['path']}")
        self.append_log(msg)
        self._update_pack_target(episode)
        QMessageBox.information(self, "Opening pack saved", msg)

    def _pack_failed(self, why: str) -> None:
        self._pack_end()
        self.append_log(f"opening pack not saved: {why}")
        QMessageBox.warning(self, "Opening pack not saved", why)

    def recheck_space(self) -> None:
        """Refresh icon: re-measure disk space for every step blocked by it; clear the ones that now fit."""
        if self.tracker is None or not self.episode:
            return
        job = self.tracker.plan["job"]
        # the run may be this window's own or the queue's: either way its engine holds the job lock, so it does the
        # re-check (Flex 2026-12-07: the queue's run was missed and the window was told "running in another
        # FromStunToKill window or process" naming its own pid) (CP155)
        engine = self._shown_engine()
        if engine is not None and getattr(engine, "job", job) != job:
            engine = None
        from fstk.ui.background import waiting

        episode, said = self.episode, []
        try:
            results = waiting(self, "Measuring the free space…",
                              lambda: self.services.recheck_space(episode, job, events=said.append, engine=engine))
            for ev in said:
                self.on_event(ev)
        except FstkError as exc:
            QMessageBox.warning(self, "Cannot re-check space", str(exc))
            return
        if not results:
            self.append_log("space re-check: no step is blocked by disk space")
        for sid, check in results.items():
            self.append_log(f"space re-check {sid}: " + ("enough space now, step is pending again" if check.ok
                                                          else check.describe()))
        if engine is None and results and all(c.ok for c in results.values()):
            try:
                requeued = self.services.requeue_after_space(self.episode, job)
            except (FstkError, OSError) as exc:
                requeued = False
                self.append_log(f"space re-check: its queue item could not be put back: {exc}", "warn")
            if requeued:
                self.append_log(f"{self.episode}: its queue item waits in the queue again")
                with contextlib.suppress(FstkError):
                    self.queue_runner.start()
                self.queue_panel.refresh()
        self.update_progress()
        if self.thread is None:
            self.show_episode(self.episode)

    # ---------------------------------------------------------------- progress
    def _begin_progress(self, plan_path: str) -> None:
        from fstk.workflow.engine import load_plan

        try:
            plan = load_plan(plan_path)
        except FstkError:
            self.tracker = None
            return
        self.watch.stop()
        self.progress_panel.allow_restart = False
        self.tracker = self.services.progress_tracker(plan)
        with contextlib.suppress(OSError, ValueError, KeyError):   # first run of this job: nothing to resume
            self.tracker.load_state(self.services.job_state(plan["episode"], plan["job"]))
        self.progress_panel.set_tracker(self.tracker)
        self.tabs.setCurrentWidget(self.progress_panel)
        self.tick.start()
        self.update_progress()

    def _show_saved_progress(self, episode: str) -> None:
        self._saved_progress(episode)
        self._show_pause(episode)

    def _saved_progress(self, episode: str) -> None:
        """Between runs: a job's saved state (the latest, or the one picked in the run picker), so progress survives
        closing the app and earlier runs can be looked at.

        While a run goes on in this window: its own episode shows the live run; any other episode shows its own
        saved progress, read only, and the live run is left alone. A job the queue is running here shows the
        queue's own live tracker, so the tab and the queue row never disagree."""
        from fstk.workflow.queue import RUNNING

        if self.thread is not None:
            run_ep = self.run_episode
            if run_ep is None or episode == run_ep:
                if self.tracker is not None and self.progress_panel.tracker is not self.tracker:
                    self.progress_panel.set_tracker(self.tracker)
                    self.progress_panel.set_running(True, paused=self.tracker.snapshot().paused)
                return
            self.progress_panel.set_running(False)
            self.progress_panel.allow_restart = False
            runs = self.services.runs(episode)
            self.progress_panel.set_runs(runs, runs[0][0] if runs else None)
            note = f"a run of {run_ep} is going on in this window; select it to follow it"
            plan = self.services.job_plan(episode, runs[0][0]) if runs else None
            if not plan:
                self.progress_panel.set_tracker(None)
                self.progress_panel.detail.setText(note)
                self.progress_panel.detail.setVisible(True)
                return
            view = self.services.progress_tracker(plan)
            with contextlib.suppress(OSError, ValueError, KeyError):
                view.load_state(self.services.job_state(episode, runs[0][0]))
            view.note = note                               # kept by every refresh of the panel
            self.progress_panel.set_tracker(view)
            return
        live_item = self._live_queue_item(episode)
        live_tracker = self.queue_runner.trackers.get(live_item.id) if live_item is not None else None
        if live_tracker is not None and (self._picked_job is None or self._picked_job == live_item.job):
            # the queue runs this episode in this window: its own tracker is the live truth, from the first moment
            runs = self.services.runs(episode)
            if runs:
                self.progress_panel.set_runs([(j, label + (" · running in the queue" if j == live_item.job else ""))
                                              for j, label in runs], live_item.job)
            self.watch.stop()
            self.progress_panel.allow_restart = False
            self.tracker = live_tracker
            self.progress_panel.set_tracker(live_tracker)
            self.progress_panel.set_running(True, paused=live_item.paused)
            self.progress_panel.detail.setText(f"running in the queue ({live_item.kind})")
            return
        runs = self.services.runs(episode)
        if not runs:
            self.progress_panel.set_runs([], None)
            waiting = self.services.queue_item(episode)
            plan = None
            if waiting is not None and waiting.plan and Path(waiting.plan).is_file():
                with contextlib.suppress(FstkError, OSError, ValueError):
                    from fstk.workflow.engine import load_plan

                    plan = load_plan(waiting.plan)
            if plan is None:
                self.progress_panel.set_tracker(None)
                return
            view = self.services.progress_tracker(plan)   # its steps, before it starts
            view.note = ("" if self._held_for_update(self.episode) else "waiting in the queue"
                         if waiting.status != "running" else "starting in the queue")
            self.tracker = view
            self.progress_panel.set_tracker(view)
            return
        jobs = [j for j, _label in runs]
        if self._picked_job not in jobs:
            self._picked_job = None
        current = self.services.current_job(episode)
        current = current if current in jobs else jobs[0]
        job = self._picked_job or current
        queued_item = self.services.queue_item(episode)
        if queued_item is not None and queued_item.job:
            mark = {"running": " · running in the queue", "queued": " · paused for the app update"
                    if self._held_for_update(self.episode) == "held" else " · next in the queue",
                    "held": " · waiting in the queue"}.get(queued_item.status, " · in the queue")
            runs = [(j, label + (mark if j == queued_item.job else "")) for j, label in runs]
        self.progress_panel.set_runs(runs, job)
        try:
            state = self.services.job_state(episode, job)
        except (OSError, ValueError, FstkError):
            state = {}                       # being replaced as it was read; the next tick shows it (CP150)
        queued = self.services.queue_item(episode)
        in_queue = queued is not None and queued.status == RUNNING and queued.job == job
        live_queue = self.queue_runner.trackers.get(queued.id) if in_queue else None
        if live_queue is not None:
            # the queue runs it in this process: its own tracker is the live truth (steps, %, messages)
            self.watch.stop()
            self.progress_panel.set_running(True, paused=queued.paused)   # Pause/Cancel drive the queue's run
            self.progress_panel.allow_restart = False
            self.tracker = live_queue
            self.progress_panel.set_tracker(live_queue)
            self.progress_panel.detail.setText(f"running in the queue ({queued.kind})")
            return
        runner = self.services.job_runner(episode, job)
        if runner == os.getpid() and not in_queue:
            runner = None
        live = bool(runner) or in_queue
        self.progress_panel.set_running(False)          # Pause/Cancel only drive a run of this window
        if live:
            self.watch.start()                          # follow the other window's progress from the saved state
            if runner and runner != os.getpid():
                self.progress_panel.detail.setText(f"running in another window (pid {runner})")
            elif in_queue:
                self.progress_panel.detail.setText(f"running in the queue ({queued.kind})")
            else:
                self.progress_panel.detail.setText("running")
        else:
            self.watch.stop()
        self.progress_panel.allow_restart = not live and job == current
        plan = self.services.job_plan(episode, job)
        if plan:
            view = self.services.progress_tracker(plan)
            view.load_state(state, live=live)
            if in_queue:
                view.note = f"running in the queue ({queued.kind})"
            elif queued is not None and queued.status in ("queued", "held"):
                view.note = "" if self._held_for_update(episode) else "paused" if queued.paused else "waiting in the queue"       # its saved result is shown, but it is not running yet
            self.tracker = view
            self.progress_panel.set_tracker(view)
        else:
            self.progress_panel.set_tracker(None)

    def choose_run(self, job: str) -> None:
        """The run picker: show an earlier run's steps (restarts are offered only on the latest run)."""
        if self.thread is not None or not self.episode:
            return
        runs = [j for j, _ in self.services.runs(self.episode)]
        self._picked_job = None if (not runs or job == self.services.current_job(self.episode)) else job
        self.show_episode(self.episode)

    def _step_state(self, step_id: str) -> tuple[str, dict]:
        job = self.tracker.plan["job"] if self.tracker else ""
        try:
            return job, self.services.job_state(self.episode, job)["steps"].get(step_id, {})
        except (OSError, ValueError, FstkError):
            return job, {}

    def open_step_report(self, step_id: str) -> None:
        job, st = self._step_state(step_id)
        report = st.get("report")
        if report and Path(report).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(report))
        else:
            QMessageBox.information(self, "No report", f"{step_id} has no report file in {job}.")

    def open_step_log(self, step_id: str) -> None:
        job, _st = self._step_state(step_id)
        folder = self.services.workspace(self.episode).log_dir(job) / step_id
        if folder.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
        else:
            QMessageBox.information(self, "No tool logs", f"{step_id} wrote no tool logs in {job}.")

    def _tick(self) -> None:
        """Once a second: the queue's percentages on the episode list, then the Progress panel and the title."""
        self._refresh_queue_labels()
        self.update_progress()

    def update_progress(self) -> None:
        shown = self.progress_panel.refresh()
        queue_live = self.thread is None and self._live_queue_item(self.episode) is not None
        live = self.thread is not None or queue_live
        snap = self.tracker.snapshot() if live and self.tracker is not None else shown
        if snap is None:
            return
        run_ep = self.run_episode or self.episode or ""
        name = (f"{run_ep.split(':')[-1]} — {snap.overall:.0%} — "
                f"{snap.headline(self.progress_panel.step_label)}") if live else ""
        self.setWindowTitle(f"{name} · FromStunToKill" if name else self.idle_title())
        self._taskbar_update(snap, live)

    def _taskbar_update(self, snap, live: bool | None = None) -> None:
        from fstk.ui import taskbar

        if self._taskbar is None:
            self._taskbar = taskbar.TaskbarProgress(int(self.winId()))
        if not (self.thread is not None if live is None else live):
            self._taskbar.set(taskbar.NOPROGRESS)
        elif snap.paused:
            self._taskbar.set(taskbar.PAUSED, snap.overall)
        elif snap.state == "failed":
            self._taskbar.set(taskbar.ERROR, snap.overall)
        else:
            self._taskbar.set(taskbar.NORMAL, snap.overall)

    def notify(self, title: str, text: str) -> None:
        if not self.notify_button.isChecked() or not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray.show()
        self.tray.showMessage(title, text, QSystemTrayIcon.MessageIcon.Information, 15000)

    @Slot(dict)
    @Slot(str, object)
    def _queue_event(self, item_id: str, event: dict) -> None:
        """A step event of a queue run (now every run): logged, notified and shown like a run of the window was.
        The queue's own tracker already has it."""
        kind = event.get("kind", "")
        item = next((i for i in self.queue_runner.store.items if i.id == item_id), None)
        ep = item.episode if item is not None else ""
        if kind == "progress":
            return                                       # the Progress tab shows these; the log keeps the steps
        if kind == "step-passed" and ep == self.episode and self.progress_panel.tracker is self.tracker:
            self.progress_panel.update_final_file()
        # qc: once more for the setting that deletes them by itself, when the app was closed at the earlier ones
        if kind == "step-passed" and event.get("step") in ("stack-render", "video-quality", "qc") and ep:
            # the engine saves the step's state only after announcing it: say which step just passed, so the offer
            # does not read it as still running (CP153). video-quality: the lossless intermediate is made.
            done = (str(event.get("job") or ""), str(event.get("step") or ""))
            QTimer.singleShot(0, lambda e=ep, d=done: self.offer_release_captures(e, d))
        if kind == "step-passed" and ep:
            self.confirm_handoff(ep, str(event.get("step") or ""))
        step_id = str(event.get("step") or "")
        if ep and kind in ("step-passed", "step-blocked", "step-failed") and \
                (ep, step_id) in getattr(self, "_open_when_ready", set()):
            # the person asked to choose before the pictures were made: open them as soon as they are
            self._open_when_ready.discard((ep, step_id))
            view = (self.services.programme_start_view if step_id == "programme-start"
                    else self.services.programme_end_view)
            ready = kind == "step-blocked"
            if kind == "step-passed":
                # a choice already on record: the pictures were made so it can be changed
                with contextlib.suppress(FstkError, OSError, ValueError):
                    ready = bool(view(ep)["thumbs"]) and view(ep).get("chosen") is not None
            if ready and ep == self.episode:
                opener = self.open_programme_start if step_id == "programme-start" else self.open_programme_end
                QTimer.singleShot(0, opener)
        if kind in ("step-start", "step-passed") and ep and ep == self.episode:
            done = (str(event.get("job") or ""), str(event.get("step") or "")) if kind == "step-passed" else None
            QTimer.singleShot(0, lambda e=ep, d=done: self._update_delete_button(e, passed=d))
        if kind == "step-start" and ep and ep == self.episode and self.banner.kind == "needs" and not self.banner.isHidden():
            # a standing message from before the run took this step up (an "interrupted" step it now runs) is
            # looked at again, so it does not outlive what it was about (CP157)
            # only that message: one put up since (a review the step went straight into) is not looked over again
            # (it could be taken down before the Reviews list caught up)
            shown = self.banner.text()
            QTimer.singleShot(0, lambda e=ep, t=shown: self._needs_you(e)
                              if self.episode == e and self.banner.text() == t else None)
        name = self._name_of(event.get("step"))
        short = ep.split(":")[-1]
        if kind in ("step-awaiting-review", "step-review-open"):
            self.notify("Needs your review", f"{short}: {name} is ready for you"
                        + ("; the run works on meanwhile" if kind == "step-review-open" else ""))
        elif kind in ("step-failed", "step-blocked"):
            self.notify(f"{name} {STATUS_WORDS[kind.removeprefix('step-')]}",
                        f"{short}: {plain('; '.join(event.get('issues') or []))}"[:200])
        extra = event.get("issues") or event.get("detail") or ""
        level = "error" if kind == "step-failed" else "warn" if kind in ("step-blocked", "step-stale") else "info"
        self.append_log(f"{short} {kind} {event.get('step', '')} {extra}".strip(), level)
        if ep == self.episode and kind != "verifying":
            self.update_progress()
            if kind.startswith("step-"):
                # Queue runs do not pass through on_event(); refresh the selected episode's overview strip from its
                # saved state after each step event, just as a run in this window does.
                QTimer.singleShot(0, lambda e=ep: self.update_stage_strip(e) if self.episode == e else None)
        if ep == self.episode and kind in ("step-awaiting-review", "step-review-open", "review-closed",
                                           "step-passed", "step-start"):
            self.refresh_reviews(ep)                     # a review appeared, or an approved one was applied

    def on_event(self, event: dict) -> None:
        if self.tracker is not None:
            self.tracker.on_event(event)
            if event["kind"] != "progress":
                self.update_progress()
        kind = event["kind"]
        passed = self.tracker.steps.get(event.get("step") or "") if self.tracker is not None else None
        run_ep = self.run_episode
        if kind != "progress" and run_ep and run_ep != self.episode:
            item = self._find_episode(run_ep)            # the running episode's line, when another is selected
            if item is not None:
                self._label_episode(item, run_ep)
        if kind == "step-passed" and passed is not None and passed.stage == "remux" \
                and self.progress_panel.tracker is self.tracker:
            self.progress_panel.update_final_file()              # the "Finished file" row gets its link
        if kind in ("step-awaiting-review", "step-review-open", "review-closed", "step-passed",
                    "step-start") and run_ep and run_ep == self.episode:
            self.refresh_reviews(run_ep)
            self.update_stage_strip(run_ep)
        name = self._name_of(event.get("step"))
        ep = (self.run_episode or self.episode or "").split(":")[-1]
        if kind in ("step-awaiting-review", "step-review-open"):
            self.notify("Needs your review", f"{ep}: {name} is ready for you"
                        + ("; the run works on meanwhile" if kind == "step-review-open" else ""))
        elif kind in ("step-failed", "step-blocked"):
            self.notify(f"{name} {STATUS_WORDS[kind.removeprefix('step-')]}",
                        f"{ep}: {plain('; '.join(event.get('issues') or []))}"[:200])
        if event["kind"] == "progress":
            frac = event.get("fraction")
            self.append_log(f"  [{event['step']}] {'' if frac is None else f'{frac:5.0%} '}{event.get('message', '')}")
        else:
            extra = event.get("issues") or event.get("detail") or ""
            level = "error" if kind == "step-failed" else "warn" if kind in ("step-blocked", "step-stale") else "info"
            self.append_log(f"{event['kind']} {event.get('step', '')} {extra}", level)
            if kind == "step-failed":
                self.set_log_open(True, remember=False)    # a failure opens the log once; closing it is remembered

    def _done(self) -> None:
        if self.thread:
            self.thread.quit()
            self.thread.wait()
        self.thread, self.worker = None, None
        self.progress_panel.set_running(False)
        self.progress_panel.set_allow_restart(True)
        self.set_run_enabled(True)
        if not self._queue_running():
            self.tick.stop()
        self.update_progress()
        self._running_plan = None
        self.refresh()
        if self.episode:
            self.show_episode(self.episode)
        if self._queued_plans:
            nxt = self._queued_plans.pop(0)
            self.append_log(f"starting the queued plan {nxt}")
            QTimer.singleShot(0, lambda: self.start_plan(nxt))

    @Slot(dict)
    def on_finished(self, state: dict) -> None:
        self.append_log(f"job {state['job']} finished: " +
                        ", ".join(f"{k}={v['status']}" for k, v in state["steps"].items()))
        run_tracker = self.tracker                       # the run's own; showing the episode afterwards replaces it
        run_ep = (run_tracker.plan.get("episode") if run_tracker is not None else None) or self.episode
        if run_tracker is not None:
            snap = run_tracker.snapshot()
            if snap.state == "finished":
                self.notify("Run complete", f"{run_ep}: all {snap.total} steps done")
        self._done()
        steps = state["steps"]
        here = run_ep == self.episode                    # the run's episode is the one on screen
        waiting = [s for s, st in steps.items() if st.get("status") == "awaiting-review"]
        failed = [s for s in worst_first(list(steps), lambda k: steps[k].get("status"))
                  if steps[s].get("status") in ("failed", "blocked")]
        if waiting and not self._queued_plans:
            self.set_banner(f"Waiting for you: {', '.join(self._name_of(w) for w in waiting)} — look at it and "
                            "decide.", "warn", [("Review now", self.open_first_review)], kind="needs")
            self.tabs.setCurrentWidget(self.review_page)
        elif failed:
            first = self._name_of(failed[0])
            issue = _in_brief("; ".join(steps[failed[0]].get("issues") or []))
            actions, redo = [], None
            if here and self.tracker is not None and failed[0] in self.tracker.steps:
                row = list(self.tracker.steps).index(failed[0])
                actions.append(("Show details", lambda r=row: self.progress_panel.show_message(r)))
                redo = self._step_to_redo(failed[0], "; ".join(steps[failed[0]].get("issues") or []))
                if redo:
                    actions.append((f"Restart from “{self._name_of(redo)}”", lambda sid=redo: self.restart_step(sid)))
                elif self.progress_panel.can_restart(failed[0], steps[failed[0]].get("status", "")):
                    actions.append(("Restart from here", lambda sid=failed[0]: self.restart_step(sid)))
            space = self._space_message(run_ep, first, "; ".join(steps[failed[0]].get("issues") or []))
            self.set_banner(("" if here else f"{run_ep}: ") + (space or (redo and self._redo_words(first, redo)) or
                            f"Stopped: {first} "
                            f"{STATUS_WORDS[steps[failed[0]]['status']]}" + (f": {issue}" if issue else ".")),
                            "warn" if space else "bad", actions, kind="needs")
        elif all(st.get("status") == "passed" for st in steps.values()):
            final = self._final_output_of_run(run_tracker, run_ep)
            # a run of another episode than the one on screen says whose it was (S02E15's page showed "Finished…
            # Final output: … S02E07 …" with no episode named)
            whose = "" if here else f"{run_ep}: "
            if final is not None:
                self.append_log(f"final output: {final}")
                self.set_banner(f"{whose}Finished: all {len(steps)} steps are done. Final output: {final.name}",
                                "good", [("Show in folder", lambda p=final: self.reveal_file(p))])
                self.reveal_file(final)
            else:
                self.set_banner(f"{whose}Finished: all {len(steps)} steps are done.", "good")

    def _final_output_of_run(self, tracker: ProgressTracker | None, episode: str | None) -> Path | None:
        """After a delivery or re-encode run: its final file, when it exists."""
        if tracker is None or not episode or not any(s.stage == "remux" for s in tracker.steps.values()):
            return None
        try:
            path = self.services.final_file(episode)
        except (FstkError, OSError):
            return None
        return path if path is not None and path.is_file() else None

    def reveal_file(self, path: Path) -> None:
        """Open the folder holding ``path``, with the file selected where the system can do that."""
        from fstk.ui.reveal import reveal

        LOG.info("action reveal-file path=%s", path)
        reveal(path)

    @Slot(str)
    def on_failed(self, message: str) -> None:
        self.append_log(f"ERROR: {message}", "error")
        self.set_log_open(True, remember=False)
        self._done()
        first = message.splitlines()[0] if message else "The run stopped."
        self.set_banner(first, "bad")
        if message.startswith("Not started:"):            # a tool check failed before anything ran
            self.show_run_problem(message)

    def show_run_problem(self, message: str) -> None:
        """Say why a plan did not start (a method so tests can replace the dialog)."""
        QMessageBox.warning(self, "Plan not started", message)

    def _name_of(self, step_id: str | None) -> str:
        if not step_id:
            return ""
        if self.tracker is not None and step_id in self.tracker.steps:
            return self.progress_panel.step_label(self.tracker.steps[step_id])
        return step_name("", step_id)

    def append_log(self, text: str, level: str = "info") -> None:
        if level == "info" and text.startswith(("ERROR", "WARNING")):
            level = "error" if text.startswith("ERROR") else "warn"
        (LOG.warning if level != "info" else LOG.info)("%s", text)     # the file log stamps its own lines
        shown = f"{time.strftime('%H:%M:%S')}  {text}"                  # the running log: when, at a glance
        self._log_lines.append((shown, level))
        del self._log_lines[:-5000]
        if not self.log_problems.isChecked() or level != "info":
            self._put_log(shown, level)
        self.log_last.setText(text.splitlines()[0][:200] if text else "")


def main(argv: list[str] | None = None) -> int:
    real_run = argv is None
    argv = list(sys.argv[1:] if argv is None else argv)
    set_windows_app_id()                       # before any window: the taskbar shows our icon, not Python's
    app = QApplication.instance() or QApplication([sys.argv[0], *argv])
    app.setWindowIcon(app_icon())
    if real_run:                                     # not a test: keep an application log and catch crashes
        from fstk.core import applog

        applog.setup_logging()
        applog.install_qt_handler()
    profile = argv[argv.index("--profile") + 1] if "--profile" in argv else None
    try:
        services = Services.load(profile)
    except FstkError as exc:
        QMessageBox.critical(None, "FromStunToKill", str(exc))
        return 2
    from fstk.ui.services import apply_app_prefs

    apply_app_prefs(services.profile)
    if real_run:
        applog.log_environment(services.profile)
    window = MainWindow(services)
    if real_run:                                     # errors in buttons/windows are shown, not only logged
        _report_ui_error.stamp = code_stamp()              # this copy's own files (mixed old and new parts)
        previous = sys.excepthook

        def hook(exc_type, exc, tb):
            previous(exc_type, exc, tb)
            _report_ui_error(exc_type, exc, tb)

        sys.excepthook = hook
        import threading

        from fstk.core.frozen import freeze, load_ahead
        from fstk.ui.hangwatch import HangWatch

        window.hang_watch = HangWatch(window)               # a window that stops answering says where it is stuck
        window.hang_watch.start()
        package, stamp = Path(__file__).resolve().parents[1], _report_ui_error.stamp
        threading.Thread(target=lambda: load_ahead(freeze(package, stamp, code_stamp), LOAD_FIRST, ("fstk.cli",)),
                         name="keep-code", daemon=True).start()
    window.show()
    window.start_link()
    code = app.exec()
    if real_run:
        applog.shutdown()
    return code




def _machine_of(presence) -> str:
    """A peer's machine name as its owner set it ("Laptop2"), else its shared-folder device id."""
    name = (presence.detail or {}).get("machine")
    return str(name) if name else presence.device


ICON_DIR = Path(__file__).resolve().parents[1] / "data" / "icons"
#: Windows groups taskbar buttons by this id; without it the window counts as Python's (Python's icon, Python's
#: group). Shortcuts made by tools/windows/make-shortcut.ps1 carry the same id, so a pinned app and the running window
#: are one button.
APP_USER_MODEL_ID = "FromStunToKill.App"


def set_windows_app_id() -> bool:
    """Tell Windows this process is FromStunToKill, not pythonw.exe. Must run before the first window appears."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        return ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID) == 0
    except (AttributeError, OSError):
        return False


def app_icon():
    """The app's icon: ``data/icons/fstk.ico`` (Windows) or ``fstk.png``, else one drawn here (a silver disc with
    its center hole, on a dark tile) so a copy without the files still has an icon."""
    from PySide6.QtGui import QIcon

    for name in (("fstk.ico", "fstk.png") if sys.platform == "win32" else ("fstk.png", "fstk.ico")):
        path = ICON_DIR / name
        if path.is_file():
            icon = QIcon(str(path))
            if not icon.isNull() and icon.availableSizes():
                return icon
    return _drawn_icon()


def _drawn_icon():
    from PySide6.QtCore import QPointF, QRectF
    from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPen, QPixmap, QRadialGradient

    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(QColor(0, 0, 0, 0))
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(0, 0, 0, 0)))
        p.setBrush(QColor("#1f2a44"))
        p.drawRoundedRect(QRectF(0, 0, size, size), size * 0.18, size * 0.18)
        c, r = QPointF(size / 2, size / 2), size * 0.42
        g = QRadialGradient(c, r)
        g.setColorAt(0.0, QColor("#f4f6fa"))
        g.setColorAt(0.55, QColor("#b9c3d6"))
        g.setColorAt(0.8, QColor("#e8ecf3"))
        g.setColorAt(1.0, QColor("#8f9bb3"))
        p.setBrush(QBrush(g))
        p.drawEllipse(c, r, r)
        p.setBrush(QColor("#e0a030"))
        p.drawEllipse(c, r * 0.3, r * 0.3)
        p.setBrush(QColor("#1f2a44"))
        p.drawEllipse(c, r * 0.1, r * 0.1)
        p.end()
        icon.addPixmap(pm)
    return icon


if __name__ == "__main__":
    raise SystemExit(main())
