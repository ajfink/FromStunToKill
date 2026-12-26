"""Episode › Other computers › Cancel the hand-off…, on either computer (ADR 0040, ``workspace.handoff_cancel``).

Like ``AutoShare``, this is taken out of the window: what is asked, what is said, and stopping a copy before its files
are deleted. The rules are the workspace module's.
"""
from __future__ import annotations

import logging

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QMessageBox

from fstk.core.errors import FstkError
from fstk.ui.machines_view import load_async
from fstk.workspace.machines import short_name

LOG = logging.getLogger("fstk.ui")

TITLE = "Cancel the hand-off"
#: the other computer answers within seconds when its app is open: after this long, not waiting is offered
PATIENCE_S = 60.0


def _names(episodes) -> str:
    return " and ".join(episodes)


def _machine(device: str) -> str:
    return short_name(str(device).rsplit("-", 1)[0])


class HandoffCancel:
    def __init__(self, window):
        self.w = window
        self._giving: set[str] = set()               # episodes being given back right now
        self._waiting_said: dict[str, str] = {}      # first episode of a cancel → what the banner says about it

    @property
    def services(self):
        return self.w.services

    def side(self, episode: str) -> str:
        return "going" if self.w.auto_share.going(episode) else self.services.handoff_side(episode)

    # ------------------------------------------------------------------ asked by the person here
    def ask(self) -> None:
        episode = self.w.episode
        if not episode:
            return
        side = self.side(episode)
        LOG.info("action handoff-cancel episode=%s side=%s", episode, side)
        {"going": self._keep, "out": self._cancel, "in": self._return}.get(side, self._nothing)(episode)

    def _nothing(self, episode: str) -> None:
        QMessageBox.information(self.w, TITLE, f"{episode} is not being handed off, or the other computer has all of it "
                                "already. To move it again, use Hand off to another machine….")

    def _sure(self, text: str, info: str, button: str) -> bool:
        box = QMessageBox(QMessageBox.Icon.Question, TITLE, text, parent=self.w)
        box.setInformativeText(info)
        yes = box.addButton(button, QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(box.addButton("Leave it as it is", QMessageBox.ButtonRole.RejectRole))
        box.exec()
        return box.clickedButton() is yes

    def _keep(self, episode: str) -> None:
        offer = self.w.auto_share.going(episode)
        to = _machine(offer.device) if offer else "the other computer"
        if not self._sure(f"Keep {episode} on this computer?", f"It was about to go to {to}. It carries on here instead, "
                          "and is not sent automatically again.", "Keep it here"):
            return
        stay = self.w.auto_share.keep(episode)
        if not stay:                                       # it went while the question was open
            self._cancel(episode, sure=True)
            return
        self.w.append_log(f"{_names(stay)}: kept here, not sent to {to}")
        self.w.set_banner(f"{_names(stay)} {'stay' if len(stay) > 1 else 'stays'} on this computer.", "good")
        self.w.queue_panel.refresh()

    # ---- sender
    def _cancel(self, episode: str, sure: bool = False) -> None:
        try:
            rec = self.services.handoff_record(episode)
        except (FstkError, OSError) as exc:
            QMessageBox.warning(self.w, TITLE, str(exc))
            return
        if rec is None:
            self._nothing(episode)
            return
        to, parts = _machine(rec["to"]), list((rec.get("together") or {}).get("parts") or [episode])
        if rec.get("cancel"):
            self._still_waiting(parts, to)
            return
        if episode in (getattr(self.w, "_finishing", None) or set()):
            QMessageBox.information(self.w, TITLE, f"{to} has everything, and this computer's copy is being removed: it is "
                                    f"too late to cancel. Hand it back from {to}.")
            return
        info = (f"{to} is asked to stop and to delete what it received. Then {_names(parts)} "
                f"{'carry' if len(parts) > 1 else 'carries'} on here. Nothing is lost on this computer."
                if rec.get("taken_by") else f"{to} has not taken it over yet: it is back here at once.")
        info += " It is not sent automatically again."
        if not sure and not self._sure(f"Cancel the hand-off of {_names(parts)} to {to}?", info, TITLE):
            return
        jobs = getattr(self.w, "_media_jobs", None) or {}
        self._when_stopped([p for p in parts if p in jobs], lambda: self._cancel_now(parts, to))

    def _cancel_now(self, parts: list[str], to: str) -> None:
        try:
            auto = self.w.auto_share.is_mine(parts[0])
            what, eps = self.services.cancel_handoff(parts[0], actor=self.w.actor)
        except (FstkError, OSError) as exc:
            self.w.append_log(f"the hand-off of {_names(parts)} was not canceled: {exc}", "warn")
            QMessageBox.warning(self.w, TITLE, str(exc))
            return
        if what == "back":
            self._back(eps, auto, f"the hand-off to {to} was canceled")
            return
        self.w.append_log(f"canceling the hand-off of {_names(eps)}: {to} was asked to let go of it")
        self._say_waiting(eps, to, late=False)
        self.w.check_peers()

    def _say_waiting(self, eps: list[str], to: str, *, late: bool) -> None:
        text = f"Canceling the hand-off of {_names(eps)}: waiting for {to} to delete what it received."
        if late:
            text += f" {to} has not answered. Is FromStunToKill open there, and up to date?"
        if self._waiting_said.get(eps[0]) == text:
            return
        self._waiting_said[eps[0]] = text
        self.w.set_banner(text, "warn" if late else "info",
                          [("Take it back without waiting…", lambda: self._still_waiting(eps, to))] if late else [])

    def _still_waiting(self, eps: list[str], to: str) -> None:
        if self._sure(f"Take {_names(eps)} back without waiting for {to}?",
                      f"{to} was asked to let go of it and has not answered yet. This computer has everything it needs to "
                      f"carry on. {to} deletes what it received the next time FromStunToKill runs there. If it already "
                      "works on the episode, both computers have it, and you choose there which one keeps it.",
                      "Take it back now"):
            self._take(eps, f"taken back without waiting for {to}")

    def _take(self, eps: list[str], why: str) -> None:
        try:
            if self.services.handoff_record(eps[0]) is None:
                return                                         # it is back already
            auto = self.w.auto_share.is_mine(eps[0])
            back = self.services.take_back_now(eps[0], actor=self.w.actor)
        except (FstkError, OSError) as exc:
            self.w.append_log(f"{_names(eps)} could not be taken back: {exc}", "warn")
            QMessageBox.warning(self.w, TITLE, str(exc))
            return
        self._back(back, auto, why)

    def _back(self, eps: list[str], auto: bool, why: str) -> None:
        """They are on this computer again. What the app had sent by itself was in the queue: it goes back there."""
        self._waiting_said.pop(eps[0], None)
        for ep in eps:
            self.services.keep_here(ep, actor=self.w.actor)
        if auto:
            self.w.auto_share.carry_on(eps, why)
        else:
            self.w.append_log(f"{_names(eps)}: {why}; {'they run' if len(eps) > 1 else 'it runs'} on this computer again")
        self.w.set_banner(f"{_names(eps)}: {why}. "
                          + (f"{'Their' if len(eps) > 1 else 'Its'} work is in the queue here again." if auto else
                             f"{'They are' if len(eps) > 1 else 'It is'} on this computer again."), "good")
        if self.w.episode:
            self.w.show_episode(self.w.episode)
        self.w.queue_panel.refresh()
        self.w.publish_machine_status()

    # ---- receiver
    def _return(self, episode: str) -> None:
        parts = self.services.handed_in_with(episode)
        source = self.services.adopted_from_name(episode)
        begun = self.services.begun_here(p for p in parts if self.services.was_adopted(p))
        info = (f"What came from {source} is deleted here, and {_names(parts)} "
                f"{'carry' if len(parts) > 1 else 'carries'} on there. {source} still has its own copy.")
        if begun:
            info += "\n\nThis computer has already worked on it: that work is deleted too and is done again there."
        if self._sure(f"Give {_names(parts)} back to {source}?", info, "Give it back"):
            self._give_back(parts, None, source)

    def _give_back(self, parts: list[str], request: dict | None, source: str) -> None:
        """Stop the copy, then delete and tell the sender, in the background."""
        if self._giving & set(parts):
            return
        self._giving |= set(parts)
        waiting = getattr(self.w, "_queue_after_bring", None) or set()
        was_waiting = waiting & set(parts)
        waiting -= was_waiting                               # not brought over again, and not queued
        for ep in parts:
            if (item := self.services.queue_item(ep)) is not None and request is None:
                self.w.queue_runner.cancel(item.id)          # its run here is stopped: somebody here said so
        self.w.set_banner(f"Giving {_names(parts)} back to {source}…", "info")

        def work():
            try:
                return self.services.give_back(parts, actor=self.w.actor, request=request)
            except Exception as exc:                          # reported, never silent
                return exc

        def done(result) -> None:
            self._giving -= set(parts)
            if isinstance(result, Exception):
                (getattr(self.w, "_queue_after_bring", None) or set()).update(
                    ep for ep in was_waiting if self.services.was_adopted(ep))
                LOG.warning("give back %s: %s", _names(parts), result)
                self.w.append_log(f"{_names(parts)} could not be given back to {source}: {result}", "warn")
                self.w.set_banner(f"{_names(parts)} could not be given back to {source}: {result}", "warn",
                                  [("Try again", lambda: self._give_back(parts, request, source))])
                return
            kept = [k for r in result or [] for k in r["kept"]]
            text = f"{_names(parts)} went back to {source}"
            text += ": the hand-off was canceled there." if request else "."
            gone = sum(r["bytes"] for r in result or []) / 2**30
            if gone >= 0.05:
                text += f" {gone:,.1f} GiB freed here."
            if kept:
                text += (f" {len(kept)} file(s) or folder(s) that were here before, or that {source} shares with this "
                         "computer, were kept.")
                LOG.info("give back %s: kept %s", _names(parts), "; ".join(kept[:20]))
            self.w.append_log(text)
            self.w.set_banner(text, "good")
            self.w.refresh()
            if not self.w.episodes.count():
                self.w.show_no_episode()
            self.w.queue_panel.refresh()
            self.w.publish_machine_status()

        self._when_stopped(parts, lambda: load_async(work, done, self.w), run=request is None)

    def _when_stopped(self, parts: list[str], then, *, run: bool = False, tries: int = 0) -> None:
        """``then`` once no copy of these episodes runs in this window (``run``: and no run of theirs in the queue)."""
        jobs = getattr(self.w, "_media_jobs", None) or {}
        for ep in parts:
            if ep in jobs:
                jobs[ep].set()
        busy = any(ep in jobs for ep in parts) or (run and any(
            i is not None and i.status == "running" for i in map(self.services.queue_item, parts)))
        if busy and tries < 600:                              # a tool may take some seconds to end
            QTimer.singleShot(200, lambda: self._when_stopped(parts, then, run=run, tries=tries + 1))
            return
        then()

    # ------------------------------------------------------------------ looked at with the other computers' status
    def check(self) -> None:
        self.w.looks.ask("cancels asked for", self.services.cancel_requests, self.requested)
        self.w.looks.ask("cancels answered", self.services.pending_cancels, self.answered)

    def requested(self, items) -> None:
        """Receiver: another computer wants a hand-off back."""
        for r in items or []:
            source = _machine(r["from"])
            if self._giving & set(r["episodes"]):
                continue
            if r["begun"]:
                try:
                    self.services.refuse_cancel(r, actor=self.w.actor)
                except (FstkError, OSError) as exc:
                    LOG.warning("cancel of %s: %s", _names(r["episodes"]), exc)
                    continue
                names = _names(r["episodes"])
                text = (f"{source} took {names} back, but this computer has already started on it: both have it now. To "
                        "give up the copy here: Episode › Other computers › Cancel the hand-off…." if r["taken_back"] else
                        f"{source} wanted {names} back, but this computer has already started on it, so it stays here. To "
                        "give it back anyway: Episode › Other computers › Cancel the hand-off….")
                self.w.append_log(text, "warn")
                self.w.set_banner(text, "warn")
                continue
            self.w.append_log(f"{source} canceled the hand-off of {_names(r['episodes'])}")
            self._give_back(r["episodes"], r, source)

    def answered(self, items) -> None:
        """Sender: what became of the cancels asked for here."""
        for c in items or []:
            eps, to = c["episodes"], _machine(c["to"])
            if c["state"] == "given":
                self._take(eps, f"the hand-off to {to} was canceled")
            elif c["state"] == "refused":
                self._waiting_said.pop(eps[0], None)
                text = (f"The hand-off of {_names(eps)} was not canceled: {c['why']}. To stop it anyway, choose Cancel the "
                        f"hand-off on {to}.")
                self.w.append_log(text, "warn")
                self.w.notify("Hand-off not canceled", text)
                self.w.set_banner(text, "warn")
                if self.w.episode in eps:
                    self.w.show_episode(self.w.episode)
            else:
                self._say_waiting(eps, to, late=c["age_s"] > PATIENCE_S or not c["reachable"])

    def gave_back(self, d: dict) -> None:
        """Sender: the other computer gave the episode back without being asked."""
        to = _machine(d["to"])
        with_it = self.services.handoff_record(d["episode"])
        if with_it is not None:                               # (the first of two parts brings the other along)
            self._take([d["episode"]], f"{to} gave it back")
