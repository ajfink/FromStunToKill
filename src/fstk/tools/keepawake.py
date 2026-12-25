"""Keep the computer awake while work runs (owner 2026-12-21). Only sleep is held off: the screen may still turn off,
and the hold ends by itself if the app goes away, however it ends.

* Windows: ``SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)``, bound to the calling thread, so ``hold`` and
  ``release`` are called from one lasting thread (``Keeper``'s).
* macOS: ``caffeinate -i -w <this process>``.
* Linux: a systemd ``sleep:idle`` inhibitor. Desktops suspend through logind, which refuses while the inhibitor is
  held. The holder is ``cat`` reading a pipe from this process: when the app ends, even killed, the pipe closes, ``cat``
  ends and so does the hold. From systemd 257 the inhibitor also refuses a suspend chosen from the menu or by the lid.
"""
from __future__ import annotations

import logging
import os
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable

from fstk.tools import process

LOG = logging.getLogger("fstk.keepawake")
RETRY_S = 300
WHY = "Work on a LaserDisc is running"
_ES_CONTINUOUS, _ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001


def plugged_in() -> bool:
    """On mains power, or no battery at all. When it cannot be told: no, so a laptop is never run down by mistake."""
    try:
        import psutil

        read = getattr(psutil, "sensors_battery", None)
        battery = read() if read is not None else None
    except Exception:
        LOG.debug("power source not readable", exc_info=True)
        return False
    return battery is None or battery.power_plugged is True


def _windows_state(flags: int) -> bool:
    import ctypes

    call = ctypes.windll.kernel32.SetThreadExecutionState            # type: ignore[attr-defined]
    call.argtypes, call.restype = [ctypes.c_uint32], ctypes.c_uint32
    return bool(call(flags))


def holder_command(system: str) -> list[str] | None:
    """The helper program that holds off sleep on macOS and Linux."""
    if system == "macos":
        return ["caffeinate", "-i", "-w", str(os.getpid())]
    if system == "linux":
        return ["systemd-inhibit", "--what=sleep:idle", "--mode=block", "--who=FromStunToKill", f"--why={WHY}", "cat"]
    return None


class Keeper:
    """``KeepAwake`` on a thread of its own. Starting its helper program can take a minute while files are being copied to a
    network drive: the window stood still for 67 s in it (Minty 2026-12-24)."""

    def __init__(self, inner: KeepAwake | None = None):
        self.inner = inner or KeepAwake()
        self._wanted, self._ends = False, False
        self._look = threading.Event()
        self._thread: threading.Thread | None = None

    def update(self, wanted: bool) -> bool:
        """Ask for it, from a timer. Returns whether it was asked for: it is held a moment later."""
        self._wanted = bool(wanted)
        if self._thread is None and wanted:
            self._thread = threading.Thread(target=self._run, name="keep-awake", daemon=True)
            self._thread.start()
        self._look.set()
        return self._wanted

    @property
    def held(self) -> bool:
        return self.inner.held

    def release(self, wait: float = 3.0) -> None:
        """The app closes. Should the thread be waiting still, the hold ends with the app anyway."""
        self._wanted, self._ends = False, True
        self._look.set()
        if self._thread is not None:
            self._thread.join(wait)
            self._thread = None

    def _run(self) -> None:
        while True:
            self._look.wait()
            self._look.clear()
            ends = self._ends
            try:
                self.inner.update(self._wanted)
            except Exception:
                LOG.exception("keeping the computer awake")
            if ends:
                return


class KeepAwake:
    """``update(wanted)`` from a timer: holds off sleep while wanted, lets go when not."""

    def __init__(self, system: str | None = None, *, windows_state: Callable[[int], bool] = _windows_state):
        from fstk.config.profile import current_os

        self.system = system or current_os()
        self._windows_state = windows_state
        self._child: subprocess.Popen | None = None
        self.held = False
        self._retry_at: float | None = None      # it did not work: when to try again (never every tick)
        self._failures = 0
        self._errors = None                      # what the helper program said (a file: a pipe could fill up)

    def update(self, wanted: bool) -> bool:
        if not wanted:
            self.release()
            self._retry_at, self._failures = None, 0
            return False
        if self._child is not None and self._child.poll() is not None:
            why = f"{self._child.args[0]} ended (exit code {self._child.returncode}){self._said()}"
            self._drop_child()
            self.held = False
            self._failed(f"this computer is no longer kept awake: {why}")
        elif self.held and self._failures:               # it outlived a tick: this time it was granted
            LOG.info("this computer is kept awake again")
            self._failures = 0
        if not self.held and (self._retry_at is None or time.monotonic() >= self._retry_at):
            self._hold()
        return self.held

    def _failed(self, message: str) -> None:
        """Said the first time only; tried again after RETRY_S while work runs (minty 2026-12-22: refused at 00:31,
        allowed at 06:59, and a night's work ran without it)."""
        self._failures += 1
        self._retry_at = time.monotonic() + RETRY_S
        LOG.log(logging.WARNING if self._failures == 1 else logging.DEBUG, "%s; trying again every %d minutes", message,
                RETRY_S // 60)

    def _said(self) -> str:
        try:
            self._errors.seek(0)
            text = " ".join(self._errors.read(2000).decode("utf-8", "replace").split())
        except (OSError, ValueError, AttributeError):
            return ""
        return f": {text}" if text else ""

    def _hold(self) -> None:
        try:
            if self.system == "windows":
                self.held = self._windows_state(_ES_CONTINUOUS | _ES_SYSTEM_REQUIRED)
            elif (cmd := holder_command(self.system)) is not None:
                if self._failures and cmd[0] == "systemd-inhibit":
                    # a desktop may ask for a password first (Linux Mint, owner 2026-12-22): once, not at every retry.
                    # Before systemd 257 there is no such option: the retry then just fails, asking nothing.
                    cmd = [cmd[0], "--no-ask-password", *cmd[1:]]
                if self._errors is not None:
                    self._errors.close()
                self._errors = tempfile.TemporaryFile()      # noqa: SIM115 (kept open while the helper runs)
                self._child = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                               stderr=self._errors, **process.hidden())
                self.held = True
        except (OSError, AttributeError, ValueError) as exc:
            self._failed(f"this computer cannot be kept awake: {exc}")
            return
        if self.held:
            LOG.log(logging.DEBUG if self._failures else logging.INFO, "keeping this computer awake while work runs")
        else:
            self._failed("this computer cannot be kept awake: the system refused")

    def release(self) -> None:
        if not self.held:
            return
        self.held = False
        if self.system == "windows":
            self._windows_state(_ES_CONTINUOUS)
        else:
            self._drop_child()
        LOG.info("this computer may sleep again")

    def _drop_child(self) -> None:
        child, self._child = self._child, None
        if child is None:
            return
        try:
            if child.stdin is not None:
                child.stdin.close()                      # Linux: ``cat`` reads the end and the hold is gone
            if child.poll() is None and self.system == "macos":
                child.terminate()
            child.wait(2)
        except (OSError, subprocess.TimeoutExpired):
            child.kill()
            child.wait()
