"""Keep the computer awake while work runs (owner 2026-12-21). Only sleep is held off: the screen may still turn off,
and the hold ends by itself if the app goes away, however it ends.

* Windows: ``SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)``, bound to the calling thread, so ``hold`` and
  ``release`` are called from one lasting thread (the window's).
* macOS: ``caffeinate -i -w <this process>``.
* Linux: a systemd ``sleep:idle`` inhibitor. Desktops suspend through logind, which refuses while the inhibitor is
  held. The holder is ``cat`` reading a pipe from this process: when the app ends, even killed, the pipe closes, ``cat``
  ends and so does the hold. From systemd 257 the inhibitor also refuses a suspend chosen from the menu or by the lid.
"""
from __future__ import annotations

import logging
import os
import subprocess
from collections.abc import Callable

from fstk.tools import process

LOG = logging.getLogger("fstk.keepawake")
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


class KeepAwake:
    """``update(wanted)`` from a timer: holds off sleep while wanted, lets go when not."""

    def __init__(self, system: str | None = None, *, windows_state: Callable[[int], bool] = _windows_state):
        from fstk.config.profile import current_os

        self.system = system or current_os()
        self._windows_state = windows_state
        self._child: subprocess.Popen | None = None
        self.held = False
        self._gave_up = False         # it did not work for this stretch of work: said once, not tried every tick

    def update(self, wanted: bool) -> bool:
        if not wanted:
            self.release()
            self._gave_up = False
            return False
        if self._child is not None and self._child.poll() is not None:
            LOG.warning("this computer is no longer kept awake: %s ended (exit code %s)", self._child.args[0],
                        self._child.returncode)
            self._drop_child()
            self.held, self._gave_up = False, True
        if not self.held and not self._gave_up:
            self._hold()
        return self.held

    def _hold(self) -> None:
        try:
            if self.system == "windows":
                self.held = self._windows_state(_ES_CONTINUOUS | _ES_SYSTEM_REQUIRED)
            elif (cmd := holder_command(self.system)) is not None:
                self._child = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                               stderr=subprocess.DEVNULL, **process.hidden())
                self.held = True
        except (OSError, AttributeError, ValueError) as exc:
            LOG.warning("this computer cannot be kept awake: %s", exc)
            self._gave_up = True
            return
        if self.held:
            LOG.info("keeping this computer awake while work runs")
        else:
            LOG.warning("this computer cannot be kept awake: the system refused")
            self._gave_up = True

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
