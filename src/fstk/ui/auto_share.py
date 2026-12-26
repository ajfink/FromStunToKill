"""Episodes that go to a faster computer by themselves, and the ones that arrive (ADR 0036, 0042).

The decisions are ``workspace.auto_share``'s; the hand-off, the copying, the checks, the receipt and the removal of the
sender's copy are the ordinary hand-off's. This is only what a person would do by hand:

* an episode is prepared (downloaded, lined up, combined, its sound chosen): put its finished file in the queue here, and
  before that starts, ask where it should go: a faster computer that is free, or this one;
* with the second setting, just before the captures are combined, ask whether a faster computer should do that too, and send
  it the captures (ADR 0043);
* sending: also at the moment a run has combined the captures (an episode prepared before ADR 0042), or for an episode
  that waits here; let the run end there; hand it over;
* taking: answer such a hand-off at once, yes or no, from what is true here now;
* nobody took it, or it was refused: take it back and carry on here.

The two parts of a two-part story go as one (ADR 0038). Part I stops after it is combined, Part II is combined next, and
then both are handed over together, or neither.

``decide`` runs in the run's own thread and ``gate`` in the queue's; everything else on the window's thread, reading the shared folder
and the episode's files in the background.
"""
from __future__ import annotations

import contextlib
import logging
import threading
import time

from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot

from fstk.core.errors import FstkError
from fstk.ui.background import ask
from fstk.ui.machines_view import load_async
from fstk.workspace.auto_share import AGAIN_S, TAKE_WITHIN_S, WITHDRAW_AFTER_S, Offer
from fstk.workspace.machines import short_name

LOG = logging.getLogger("fstk.ui")


#: the steps of the first part after which only combining can be left
BEFORE_COMBINING = ("stack-reference", "efm-select")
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
        self._downloads: dict[str, float] = {}       # episode → when its first part was last seen not to be lined up yet
        self._looking: set[str] = set()
        self._lock = threading.Lock()
        self._chosen: dict[str, Offer] = {}          # to be handed over as soon as its run has ended
        self._first: Offer | None = None             # Part II is being combined before both parts go
        self._again_at: dict[str, float] = {}        # episode → not offered again before this
        self._answered: set[tuple] = set()           # hand-offs of two parts, answered with their other part
        self._handing: Offer | None = None           # being handed over: its files are read first, in the background
        self._stay = False                           # somebody wants that one to stay after all
        self._busy = self._once_more = False         # one look at a time
        self._said: dict[str, str] = {}              # episode → why it stays, as last written in the log
        self._needs_dvd: set[str] = set()            # prepared; its finished file waits for the DVD choice only

    @property
    def services(self):
        return self.w.services

    def on(self) -> bool:
        return bool(self.services.app_prefs()["auto_share"]) and self.w.profile_has_shared()

    # ------------------------------------------------------------------ prepared: on to the finished file
    def prepared(self, episode: str) -> None:
        """"Download and prepare" ended with everything done: the finished file joins the queue without a click. The
        queue asks ``gate`` before it starts, and that sends it to a faster computer when one is free."""
        if self.on():
            load_async(lambda: self._what_next(episode), lambda out: self._go_on(episode, *(out or ([], ""))), self.w)

    def _what_next(self, episode: str) -> tuple[list, str]:
        try:
            return self.services.finish_after_prepare(episode)
        except (FstkError, OSError, ValueError) as exc:
            LOG.warning("automatic sending: %s is prepared, its finished file cannot be queued: %s", episode, exc)
            return [], f"its finished file could not be queued: {exc}"

    def _go_on(self, episode: str, plans: list, why: str) -> None:
        self._needs_dvd.discard(episode)
        if why == "dvd":
            self._needs_dvd.add(episode)
            if not self.services.may_overwrite(episode):     # its place in the queue, also after a restart
                with contextlib.suppress(FstkError):
                    self.w.queue_runner.store.add(episode, "delivery")
                self.w.queue_panel.refresh()
            text = f"{episode} is prepared. Choose its DVD, or say that there is none: then it goes on by itself."
            self.w.append_log(text, "warn")
            self.w.notify("Choose the DVD", text)
            if self.w.episode == episode:
                self.w.set_banner(text, "warn", [("Choose DVD…", self.w.open_dvd)], kind="needs")
            return
        if why:
            self.w.append_log(f"{episode} is prepared: {why}")
        if not plans:
            return
        names = [self.services.enqueue_plan(p)[0].episode for p in plans]
        if self.w.queue_runner.store.running:                # a queue somebody stopped stays stopped
            with contextlib.suppress(FstkError):
                self.w.queue_runner.start()
        self.w.append_log(f"{' and '.join(names)} prepared: the finished file is in the queue")
        self.w.queue_panel.refresh()

    def dvd_chosen(self, episode: str) -> None:
        if episode in self._needs_dvd:
            self.prepared(episode)

    def asked_here(self, episode: str) -> None:
        """Somebody starts the finished file now: it is not started a second time once the DVD is chosen."""
        self._needs_dvd.discard(episode)

    # ------------------------------------------------------------------ sending
    def decide(self, episode: str, stage: str) -> bool:
        """Asked by the run as each step passes: does the rest go to another computer?"""
        if stage in BEFORE_COMBINING:
            return self.on() and self.services.shares_captures() and self._may_offer(episode) \
                and self.services.lined_up(episode, stage) and self._accept(self._look(episode, just_passed=stage))
        if stage != "stack-render":
            return False
        # Part II, combined ahead of its turn: it stops here in any case, the rest of it comes after Part I
        ahead = self._no_longer_ahead(episode)
        if not self.on() or not self._may_offer(episode):
            return ahead
        offer = self._look(episode, just_combined=True)
        if ahead and offer is None:
            with self._lock:                             # nobody after all: Part I goes on at once
                self._looked.update(dict.fromkeys(self._parts(episode), time.monotonic()))
        return self._accept(offer) or ahead

    def _accept(self, offer: Offer | None) -> bool:
        """Remember what an offer asks for: its episodes wait to be handed over, or Part II is combined first."""
        if offer is None:
            return False
        if offer.parts and not self._asked_for(offer):
            self._say(offer.episode, "stays here: the finished file of both parts is not asked for yet, or Part II is "
                                     "still being prepared")
            return False
        with self._lock:
            if self._chosen or (self._first is not None and (offer.combine_first or self._first.parts == offer.parts)):
                return False
            if offer.combine_first:
                self._first = offer
                self.w.queue_runner.store.ahead.add(offer.combine_first)
            else:
                self._chosen.update(dict.fromkeys(offer.episodes, offer))
        return True

    def _items(self, episode: str) -> list:
        """The episode's queue items that wait or run."""
        from fstk.workflow.queue import HELD, QUEUED, RUNNING

        return [i for i in list(self.w.queue_runner.store.items)
                if i.episode == episode and i.status in (QUEUED, HELD, RUNNING)]

    def _asked_for(self, offer: Offer) -> bool:
        """Both parts' finished files are in the queue, and nothing else of them is (Part II still being prepared would
        keep Part I waiting for hours)."""
        return all([i.kind for i in self._items(ep)] == ["delivery"] for ep in offer.parts)

    def _parts(self, episode: str) -> list[str]:
        group = next((i.group for i in self._items(episode) if i.group), "")
        return group.removeprefix("pair:").split("+") if group else [episode]

    def _no_longer_ahead(self, episode: str) -> bool:
        """Part II takes its place behind Part I again. False: it was not ahead."""
        store = self.w.queue_runner.store
        with self._lock:
            if self._first is not None and self._first.combine_first == episode:
                self._first = None
            if episode not in store.ahead:
                return False
            store.ahead.discard(episode)
            return True

    def _still_first(self) -> Offer | None:
        """The pair whose Part II is combined next, while that is still going to happen: a Part II that failed, was
        stopped or was removed from the queue lets Part I go on, and so does the setting turned off."""
        first = self._first
        if first is None:
            return None
        items = self._items(first.combine_first)
        if items and (any(i.status == "running" for i in items) or self.on()):
            return first
        self._no_longer_ahead(first.combine_first)
        return None

    def gate(self, episode: str, kind: str = "delivery") -> str:
        """Why the queue does not start this episode now ("" = it may). Asked by the queue twice a second: reading the
        shared folder is left to a thread."""
        with self._lock:
            offer = self._chosen.get(episode)
            if offer is not None:
                return f"goes to {short_name(offer.machine)}, which finishes it sooner"
            if episode in self._looking:
                return LOOKING
        if kind not in ("delivery", "intake"):
            return ""
        if (first := self._still_first()) is not None and episode in first.parts:
            return "" if episode == first.combine_first else (
                f"waits while {first.combine_first} is combined: then both parts go to {short_name(first.machine)}")
        with self._lock:
            if time.monotonic() - self._looked.get(episode, -1e9) < LOOK_AGAIN_S:
                return ""
        if not self.on() or not self._may_offer(episode):
            return ""
        if kind == "intake" and time.monotonic() - self._downloads.get(episode, -1e9) < LOOK_AGAIN_S:
            return ""
        if kind == "intake" and not (self.services.shares_captures() and self.services.lined_up(episode)):
            self._downloads[episode] = time.monotonic()  # still to be downloaded: its run asks when it gets there
            return ""
        if kind == "delivery" and self.services.dvd_unset(episode):
            return ""                                    # it waits for the DVD choice: asked once that is made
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
            self._accept(offer)
            with self._lock:
                self._looked[episode] = time.monotonic()
                self._looking.discard(episode)
        if offer is not None:
            with contextlib.suppress(RuntimeError):          # the window has closed meanwhile
                self._bell.rang.emit()

    def _may_offer(self, episode: str) -> bool:
        with self._lock:
            if self._first is not None and episode in self._first.parts:
                return False                           # settled already: Part II is combined first
            return time.monotonic() >= self._again_at.get(episode, 0.0) and \
                not self._chosen                       # one at a time: the receiver's state must be seen to change

    def _look(self, episode: str, **kw) -> Offer | None:
        try:
            offer, why = self.services.auto_share_offer(episode, **kw)
        except (FstkError, OSError, ValueError) as exc:
            offer, why = None, [str(exc)]
        self._say(episode, offer.text() if offer else "stays here: " + "; ".join(why))
        return offer

    def _say(self, episode: str, text: str) -> None:
        if self._said.get(episode) != text:
            self._said[episode] = text
            LOG.info("automatic sending episode=%s: %s", episode, text)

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
        from fstk.workflow.queue import HELD, QUEUED, RUNNING

        out: list[tuple[str, str, object]] = []
        try:
            items = {}
            for i in list(self.w.queue_runner.store.items):          # both parts of the work may be in it: the first counts
                if i.status in (QUEUED, HELD, RUNNING):
                    items.setdefault(i.episode, i)
            back: set = set()
            for rec in self.services.auto_handoffs():
                if rec["age_s"] > WITHDRAW_AFTER_S and rec["episode"] not in back:
                    back.update(((self.services.handoff_record(rec["episode"]) or {}).get("together") or {}).get("parts") or [])
                    out.append(("back", rec["episode"], f"{short_name(rec['to'].rsplit('-', 1)[0])} did not answer"))
            with self._lock:
                chosen = dict(self._chosen)
            for offer in {o.episode: o for o in chosen.values()}.values():
                if offer == self._handing:
                    continue
                mine = [items.get(ep) for ep in offer.episodes]
                if any(i is not None and i.status == RUNNING for i in mine):
                    continue                                    # a step beside the combine is still finishing
                out.append(("send" if all(mine) else "drop", offer.episode, offer))
            if chosen or not self.on():
                return out
            for episode, item in items.items():
                # waiting its turn here: in the queue, or started and behind another episode's heavy step
                waits = item.status == QUEUED or (item.status == RUNNING and item.waiting_turn)
                if not waits or item.paused or not self._may_offer(episode) or not (item.kind == "delivery" or (
                        item.kind == "intake" and self.services.shares_captures() and self.services.lined_up(episode))):
                    continue
                offer = self._look(episode)
                if not self._accept(offer):
                    continue
                if item.status == RUNNING and not self.w.queue_runner.end_waiting(item.id):
                    self._forget(offer)                         # it got its turn meanwhile: it stays
                elif item.status == QUEUED and not offer.combine_first:
                    out.append(("send", offer.episode, offer))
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
                self._forget(detail)

    def _forget(self, offer: Offer) -> None:
        with self._lock:
            for episode in offer.episodes:
                self._chosen.pop(episode, None)
        if offer.combine_first:
            self._no_longer_ahead(offer.combine_first)

    def _send(self, episode: str, offer: Offer) -> None:
        """Its files are read first, which takes a minute on a busy drive (the window stood still for it, Flex
        2026-12-25): in the background."""
        if self._handing is not None:                   # one at a time; asked again at the next look
            return
        self._handing, self._stay = offer, False

        def still() -> None:
            if self._stay:
                raise FstkError("it stays on this computer")

        how = {"to": offer.device, "actor": self.w.actor, "send_media": True, "via": "direct",
               "note": "sent automatically", "auto": {"need_gib": offer.need_gib, "captures_gib": offer.captures_gib},
               "still": still}
        ask(self._bell, lambda: self.services.handoff_both(offer.parts, **how) if offer.parts
            else self.services.handoff(episode, **how), lambda _out: self._sent(episode, offer),
            lambda exc: self._sent(episode, offer, exc))

    def _sent(self, episode: str, offer: Offer, exc: BaseException | None = None) -> None:
        self._handing, stay = None, self._stay
        if stay:
            if exc is None:                             # it was handed over at the very moment: back it comes
                self.take_back(episode, "kept here")
            return
        if exc is not None:
            if not isinstance(exc, (FstkError, OSError)):
                LOG.error("automatic sending of %s failed", episode, exc_info=exc)
            LOG.warning("automatic sending of %s: %s", episode, exc)
            self._rest(*offer.episodes)
            self.w.append_log(f"{' and '.join(offer.episodes)} not sent to {short_name(offer.machine)}: {exc}", "warn")
            return
        self._rest(*offer.episodes)
        self.w.append_log(f"sent automatically: {offer.text()}")
        if self.w.episode in offer.episodes:
            self.w.show_episode(self.w.episode)
        said = self.w._sending_said = f"{offer.text()}. Keep FromStunToKill open here until it has the files."
        self.w.set_banner(said, "info", self.w.cancel_handoff_buttons(episode))         # how far it is takes this place once they are fetched
        self.w.queue_panel.refresh()
        self.w.publish_machine_status()

    def _rest(self, *episodes: str) -> None:
        with self._lock:
            for episode in episodes:
                self._chosen.pop(episode, None)
                self._again_at[episode] = time.monotonic() + AGAIN_S

    def going(self, episode: str) -> Offer | None:
        """Where this episode is about to go: settled, and not handed over yet."""
        with self._lock:
            offer = self._chosen.get(episode)
            if offer is None and self._first is not None and episode in self._first.parts:
                offer = self._first
            return offer

    def keep(self, episode: str) -> list[str]:
        """Somebody wants it to stay: it does not go, now or later by itself. Returns the episodes that stay."""
        offer = self.going(episode)
        if offer is None:
            return []
        if offer == self._handing:
            self._stay = True
        self._forget(offer)
        parts = list(offer.parts or offer.episodes)
        self._rest(*parts)
        for ep in parts:
            self.services.keep_here(ep, actor=self.w.actor)
        return parts

    def is_mine(self, episode: str) -> bool:
        """This computer's standing hand-off of the episode was made by the app, not by a person."""
        with contextlib.suppress(FstkError, OSError, ValueError):
            return (self.services.handoff_record(episode) or {}).get("auto") is not None
        return False

    def take_back(self, episode: str, why: str) -> None:
        """Nobody took it: it carries on here, where it stopped. Both parts of a two-part story come back together."""
        self._rest(episode)
        try:
            back = self.services.reclaim(episode, actor=self.w.actor)
        except (FstkError, OSError) as exc:              # taken over after all, or the shared folder is away
            LOG.info("automatic sending: %s is not taken back: %s", episode, exc)
            return
        self.carry_on(back, why)

    def carry_on(self, back: list[str], why: str) -> None:
        """Episodes sent by the app itself are here again: their work joins the queue again."""
        self._rest(*back)
        self.w.append_log(f"{' and '.join(back)} {'carry' if len(back) > 1 else 'carries'} on here: {why}")
        for ep in back:                                    # in story order
            self.w._queue_next_run(ep)
        if self.w.episode in back:
            self.w.show_episode(self.w.episode)

    # ------------------------------------------------------------------ taking
    def incoming(self, item: dict, items: list[dict] | None = None) -> bool:
        """A hand-off another computer's app made by itself: answered here at once, without asking anybody. False: not
        one of those, or it could not be answered just now (looked at again at the next check, while it is fresh).
        ``items``: all hand-offs waiting here, among them the other part of a two-part story."""
        from datetime import UTC, datetime

        handoff = item.get("handoff") or {}
        if handoff.get("auto") is None:
            return False
        episode, source = item["episode"], item["from"]
        name = short_name(source.rsplit("-", 1)[0])
        if (key := (episode, source, handoff.get("utc"))) in self._answered:
            return True
        parts = [item]
        if (together := handoff.get("together")):
            if self._begun(together):                    # its other part is here already: this one follows, however late
                if not self._take(item, name):
                    return False
                self._answered.add(key)
                self._taken([item], name)
                return True
            by_name = {i["episode"]: i for i in items or []
                       if ((i.get("handoff") or {}).get("together") or {}).get("id") == together.get("id")}
            parts = [by_name.get(p) for p in together.get("parts") or []]
        with contextlib.suppress(ValueError, TypeError):
            if (datetime.now(UTC) - datetime.fromisoformat(handoff["utc"])).total_seconds() > TAKE_WITHIN_S:
                LOG.info("automatic hand-off of %s from %s is too old to take: its sender takes it back", episode, name)
                return True
        if not all(parts):
            return False                                 # the other part is on its way: they are taken together
        running, queued = self.w.machine_jobs()
        which = " and ".join(p["episode"] for p in parts)
        try:
            why = next((p["blocked"] for p in parts if p.get("blocked")), "") or \
                self.services.auto_share_refusal(handoff, running, queued)
            if why:
                for p in parts:
                    self.services.decline_handoff(p["episode"], source=source, handoff=p["handoff"], actor=self.w.actor,
                                                  why=why)
                    self._answered.add((p["episode"], source, p["handoff"].get("utc")))
                self.w.append_log(f"did not take {which} from {name}: {why}")
                return True
            if len(parts) > 1:                           # both can be taken over, before the first one is
                for p in parts:
                    self.services.check_adoptable(p["episode"], source=source, handoff=p["handoff"])
        except (FstkError, OSError, ValueError) as exc:
            LOG.warning("automatic hand-off of %s from %s: %s", which, name, exc)
            self.w.append_log(f"could not take {which} from {name}: {exc}", "warn")
            return False
        taken = []
        for p in parts:                                  # Part I first; a Part II that fails now follows at the next check
            if not self._take(p, name):
                break
            self._answered.add((p["episode"], source, p["handoff"].get("utc")))
            taken.append(p)
        if taken:
            self._taken(taken, name)
        return key in self._answered

    def _begun(self, together: dict) -> bool:
        """The other part of this very hand-off was taken over here."""
        with contextlib.suppress(FstkError, OSError, ValueError):
            return any(self.services.adopted_together(p).get("id") == together.get("id")
                       for p in together.get("parts") or [])
        return False

    def _take(self, item: dict, name: str) -> bool:
        try:
            item["report"] = self.services.adopt(item["episode"], source=item["from"], actor=self.w.actor)
        except (FstkError, OSError) as exc:
            LOG.warning("automatic hand-off of %s from %s: %s", item["episode"], name, exc)
            self.w.append_log(f"could not take {item['episode']} from {name}: {exc}", "warn")
            return False
        return True

    def _taken(self, items: list[dict], name: str) -> None:
        which = " and ".join(i["episode"] for i in items)
        self.w.append_log(f"took over {which} from {name} automatically: this computer finishes "
                          f"{'them' if len(items) > 1 else 'it'} sooner")
        self.w.notify("Episode taken over", f"{which} came from {name}")
        self.w.refresh()
        for i in items:
            self.w._after_takeover(i["episode"], i["report"])
        self.w.publish_machine_status()
