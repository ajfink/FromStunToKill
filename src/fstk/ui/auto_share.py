"""Episodes that go to a faster computer by themselves, and the ones that arrive (ADR 0036).

The decisions are ``workspace.auto_share``'s; the hand-off, the copying, the checks, the receipt and the removal of the
sender's copy are the ordinary hand-off's. This is only what a person would do by hand:

* sending: at the moment a run has combined the captures, or for an episode that waits here (with the second setting also
  one not combined yet, asked just before its run would start), ask where it should go; let the run end there; hand it
  over;
* taking: answer such a hand-off at once, yes or no, from what is true here now;
* nobody took it, or it was refused: take it back and carry on here.

``decide`` runs in the run's own thread and ``gate`` in the queue's; everything else on the window's thread, reading the shared folder in the
background.
"""
from __future__ import annotations

import contextlib
import logging
import threading
import time

from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot

from fstk.core.errors import FstkError
from fstk.ui.machines_view import load_async
from fstk.workspace.auto_share import AGAIN_S, TAKE_WITHIN_S, WITHDRAW_AFTER_S, Offer
from fstk.workspace.machines import short_name

LOG = logging.getLogger("fstk.ui")


LOOKING = "looking whether a faster computer finishes it sooner"
LOOK_AGAIN_S = 10 * 60            # a run about to start is held for one look, not for one every time it is asked about


class _Bell(QObject):
    """A look made in another thread has found a computer: the window's thread hands the episode over."""
    rang = Signal()

    def __init__(self, answer):
        super().__init__()
        self._answer = answer
        self.rang.connect(self._ring, Qt.ConnectionType.QueuedConnection)

    @Slot()
    def _ring(self) -> None:
        self._answer()


class AutoShare:
    def __init__(self, window):
        self.w = window
        self._bell = _Bell(self.tick)
        self._looked: dict[str, float] = {}          # episode → when it was last asked about before its run started
        self._looking: set[str] = set()
        self._lock = threading.Lock()
        self._chosen: dict[str, Offer] = {}          # to be handed over as soon as its run has ended
        self._again_at: dict[str, float] = {}        # episode → not offered again before this
        self._busy = self._once_more = False         # one look at a time
        self._said: dict[str, str] = {}              # episode → why it stays, as last written in the log

    @property
    def services(self):
        return self.w.services

    def on(self) -> bool:
        return bool(self.services.app_prefs()["auto_share"]) and self.w.profile_has_shared()

    # ------------------------------------------------------------------ sending
    def decide(self, episode: str, stage: str) -> bool:
        """Asked by the run as each step passes: does the rest go to another computer?"""
        if stage != "stack-render" or not self.on() or not self._may_offer(episode):
            return False
        offer = self._look(episode, just_combined=True)
        if offer is None:
            return False
        with self._lock:
            self._chosen[episode] = offer
        return True

    def gate(self, episode: str, kind: str = "delivery") -> str:
        """Why the queue does not start this episode now ("" = it may). Asked by the queue twice a second: reading the
        shared folder is left to a thread."""
        with self._lock:
            offer = self._chosen.get(episode)
            if offer is not None:
                return f"goes to {short_name(offer.machine)}, which finishes it sooner"
            if kind != "delivery" or episode in self._looking:
                return LOOKING if episode in self._looking else ""
            if time.monotonic() - self._looked.get(episode, -1e9) < LOOK_AGAIN_S:
                return ""
        if not self.w.profile_has_shared() or not self.services.shares_captures() or not self._may_offer(episode):
            return ""
        with self._lock:
            self._looking.add(episode)
        threading.Thread(target=self._look_before, args=(episode,), name="auto-share-look", daemon=True).start()
        return LOOKING

    def _look_before(self, episode: str) -> None:
        offer = None
        try:
            offer = self._look(episode)
        except Exception:
            LOG.exception("automatic sending: could not look for %s", episode)
        finally:
            with self._lock:
                if offer is not None and not self._chosen:
                    self._chosen[episode] = offer
                self._looked[episode] = time.monotonic()
                self._looking.discard(episode)
        if offer is not None:
            with contextlib.suppress(RuntimeError):          # the window has closed meanwhile
                self._bell.rang.emit()

    def _may_offer(self, episode: str) -> bool:
        with self._lock:
            return episode not in self._chosen and time.monotonic() >= self._again_at.get(episode, 0.0) and \
                not self._chosen                       # one at a time: the receiver's state must be seen to change

    def _look(self, episode: str, **kw) -> Offer | None:
        try:
            offer, why = self.services.auto_share_offer(episode, **kw)
        except (FstkError, OSError, ValueError) as exc:
            offer, why = None, [str(exc)]
        text = offer.text() if offer else "stays here: " + "; ".join(why)
        if self._said.get(episode) != text:
            self._said[episode] = text
            LOG.info("automatic sending episode=%s: %s", episode, text)
        return offer

    def tick(self) -> None:
        """About once a minute, and when another computer rings."""
        if not self.w.profile_has_shared():
            return
        if self._busy:
            self._once_more = True
            return
        self._busy = True
        load_async(self._work, self._worked, self.w)

    def _work(self) -> list[tuple[str, str, object]]:
        """In the background: (what, episode, detail) for the window's thread to do."""
        from fstk.workflow.queue import QUEUED, RUNNING

        out: list[tuple[str, str, object]] = []
        try:
            items = {i.episode: i for i in list(self.w.queue_runner.store.items) if i.status in (QUEUED, RUNNING)}
            for rec in self.services.auto_handoffs():
                if rec["age_s"] > WITHDRAW_AFTER_S:
                    out.append(("back", rec["episode"], f"{short_name(rec['to'].rsplit('-', 1)[0])} did not answer"))
            with self._lock:
                chosen = dict(self._chosen)
            for episode, offer in chosen.items():
                item = items.get(episode)
                if item is not None and item.status == RUNNING:
                    continue                                    # a step beside the combine is still finishing
                out.append(("send", episode, offer) if item is not None else ("drop", episode, ""))
            if chosen or not self.on():
                return out
            for episode, item in items.items():
                # waiting its turn here: in the queue, or started and behind another episode's heavy step
                waits = item.status == QUEUED or (item.status == RUNNING and item.waiting_turn)
                if item.kind != "delivery" or not waits or not self._may_offer(episode):
                    continue
                offer = self._look(episode)
                if offer is None:
                    continue
                with self._lock:
                    self._chosen[episode] = offer
                if item.status == QUEUED:
                    out.append(("send", episode, offer))
                elif not self.w.queue_runner.end_waiting(item.id):       # it got its turn meanwhile: it stays
                    with self._lock:
                        self._chosen.pop(episode, None)
                break
        except Exception:
            LOG.exception("automatic sending: could not look")
        return out

    def _worked(self, todo) -> None:
        self._busy = False
        if self._once_more:                             # rung while it looked
            self._once_more = False
            QTimer.singleShot(0, self.tick)
        for what, episode, detail in todo or []:
            if what == "send":
                self._send(episode, detail)
            elif what == "back":
                self.take_back(episode, str(detail))
            else:
                with self._lock:
                    self._chosen.pop(episode, None)

    def _send(self, episode: str, offer: Offer) -> None:
        try:
            self.services.handoff(episode, to=offer.device, actor=self.w.actor, send_media=True, via="direct",
                                  note="sent automatically", auto={"need_gib": offer.need_gib, "captures_gib": offer.captures_gib})
        except (FstkError, OSError) as exc:
            LOG.warning("automatic sending of %s: %s", episode, exc)
            self._rest(episode)
            self.w.append_log(f"{episode} was not sent to {short_name(offer.machine)}: {exc}", "warn")
            return
        with self._lock:
            self._chosen.pop(episode, None)
            self._again_at[episode] = time.monotonic() + AGAIN_S
        self.w.append_log(f"sent automatically: {offer.text()}")
        if self.w.episode == episode:
            self.w.show_episode(episode)
        self.w.set_banner(f"{offer.text()}. Keep FromStunToKill open here until it has the files.", "info")
        self.w.queue_panel.refresh()
        self.w.publish_machine_status()

    def _rest(self, episode: str) -> None:
        with self._lock:
            self._chosen.pop(episode, None)
            self._again_at[episode] = time.monotonic() + AGAIN_S

    def is_mine(self, episode: str) -> bool:
        """This computer's standing hand-off of the episode was made by the app, not by a person."""
        with contextlib.suppress(FstkError, OSError, ValueError):
            return (self.services.handoff_record(episode) or {}).get("auto") is not None
        return False

    def take_back(self, episode: str, why: str) -> None:
        """Nobody took it: it carries on here, where it stopped."""
        self._rest(episode)
        try:
            self.services.reclaim(episode, actor=self.w.actor)
        except (FstkError, OSError) as exc:              # taken over after all, or the shared folder is away
            LOG.info("automatic sending: %s is not taken back: %s", episode, exc)
            return
        self.w.append_log(f"{episode} carries on here: {why}")
        self.w._queue_next_run(episode)
        if self.w.episode == episode:
            self.w.show_episode(episode)

    # ------------------------------------------------------------------ taking
    def incoming(self, item: dict) -> bool:
        """A hand-off another computer's app made by itself: answered here at once, without asking anybody. False: not
        one of those, or it could not be answered just now (looked at again at the next check, while it is fresh)."""
        from datetime import UTC, datetime

        handoff = item.get("handoff") or {}
        if handoff.get("auto") is None:
            return False
        episode, source = item["episode"], item["from"]
        name = short_name(source.rsplit("-", 1)[0])
        with contextlib.suppress(ValueError, TypeError):
            if (datetime.now(UTC) - datetime.fromisoformat(handoff["utc"])).total_seconds() > TAKE_WITHIN_S:
                LOG.info("automatic hand-off of %s from %s is too old to take: its sender takes it back", episode, name)
                return True
        running, queued = self.w.machine_jobs()
        try:
            why = item.get("blocked") or self.services.auto_share_refusal(handoff, running, queued)
            if why:
                self.services.decline_handoff(episode, source=source, handoff=handoff, actor=self.w.actor, why=why)
                self.w.append_log(f"did not take {episode} from {name}: {why}")
                return True
            report = self.services.adopt(episode, source=source, actor=self.w.actor)
        except (FstkError, OSError) as exc:
            LOG.warning("automatic hand-off of %s from %s: %s", episode, name, exc)
            self.w.append_log(f"could not take {episode} from {name}: {exc}", "warn")
            return False
        self.w.append_log(f"took over {episode} from {name} automatically: this computer finishes it sooner")
        self.w.notify("Episode taken over", f"{episode} came from {name}")
        self.w.refresh()
        self.w._after_takeover(episode, report)
        self.w.publish_machine_status()
        return True
