"""Basic properties of this computer: processor, memory, graphics, operating system (owner, 2026-12-23).

Kept as ``system`` in the machine's own ``device.json`` in the shared folder, so timings from different machines can
be read against what each one is. Only what describes the hardware and the system: no serial numbers, addresses,
user names or list of programs. Whatever a system does not tell is left out; nothing here raises.
"""
from __future__ import annotations

import contextlib
import functools
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

GIB = 2 ** 30
_DISPLAY_CLASS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
#: display "adapters" that are software, not graphics hardware
_SOFTWARE_GPU = re.compile(r"microsoft (basic|remote)|virtual|parsec|displaylink|mirror", re.I)
_NO_NAME = re.compile(r"to be filled|default string|system (product|manufacturer|version)|^(none|unknown|n/?a|invalid)$",
                      re.I)


def _clean(text: object) -> str:
    return " ".join(re.sub(r"\((R|TM|C)\)", "", str(text or ""), flags=re.I).replace("\0", " ").split())


def _named(text: object) -> str:
    """A maker's or model's name, or "" for the placeholders some boards carry."""
    text = _clean(text)
    return "" if _NO_NAME.search(text) else text


def _run(*cmd: str) -> str:
    from fstk.tools import process

    exe = shutil.which(cmd[0]) or (f"/usr/sbin/{cmd[0]}" if Path(f"/usr/sbin/{cmd[0]}").is_file() else "")
    if not exe:
        return ""
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        return subprocess.run([exe, *cmd[1:]], capture_output=True, text=True, errors="replace", timeout=5,
                              **process.hidden()).stdout
    return ""


def _read(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


# ------------------------------------------------------------------------------ Windows (registry only, no programs)
def _windows() -> dict[str, Any]:
    import winreg

    def value(key: str, name: str) -> Any:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
                return winreg.QueryValueEx(k, name)[0]
        except OSError:
            return None

    nt = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
    bios = r"HARDWARE\DESCRIPTION\System\BIOS"
    gpus = []
    for i in range(16):
        key = rf"{_DISPLAY_CLASS}\{i:04d}"
        name = _clean(value(key, "DriverDesc"))
        if name and not _SOFTWARE_GPU.search(name):
            size = value(key, "HardwareInformation.qwMemorySize")
            gpus.append(_gpu(name, size if isinstance(size, int) else None, value(key, "DriverVersion")))
    return {**windows_os(value(nt, "ProductName"), value(nt, "CurrentBuildNumber"), value(nt, "UBR"),
                         value(nt, "DisplayVersion")),
            "model": model_name(value(bios, "SystemManufacturer"), value(bios, "SystemFamily"),
                                value(bios, "SystemVersion"), value(bios, "SystemProductName")),
            "processor": _clean(value(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString")),
            "graphics": gpus}


def windows_os(product: object, build: object, ubr: object, release: object) -> dict[str, str]:
    """Windows 11 still calls itself "Windows 10" in the registry; the build number tells (22000 and later)."""
    name = _clean(product) or "Windows"
    with contextlib.suppress(TypeError, ValueError):
        if int(str(build)) >= 22000:
            name = name.replace("Windows 10", "Windows 11")
    full = f"{build}.{ubr}" if build and ubr is not None else str(build or "")
    return {"os_name": name, "os_version": _clean(release), "os_build": full}


def model_name(maker: object, *names: object) -> str:
    """"LENOVO", "Legion 5 15ACH6H", …, "82JU" → "LENOVO Legion 5 15ACH6H (82JU)"."""
    maker, words = _named(maker), [n for n in map(_named, names) if n]
    code = words[-1] if words else ""
    best = words[0] if words else ""
    text = best if not maker or best.casefold().startswith(maker.casefold()) else f"{maker} {best}"
    return (f"{text} ({code})" if code and code.casefold() not in text.casefold() else text).strip()


def _gpu(name: str, memory: int | None = None, driver: object = None) -> dict[str, Any]:
    out: dict[str, Any] = {"name": name}
    if memory:
        out["memory_gb"] = round(memory / GIB, 1)
    if driver:
        out["driver"] = str(driver)
    return out


# ------------------------------------------------------------------------------ macOS
def _mac() -> dict[str, Any]:
    def ctl(key: str) -> str:
        return _run("sysctl", "-n", key).strip()

    chip = _clean(ctl("machdep.cpu.brand_string"))
    out: dict[str, Any] = {"os_name": "macOS", "os_version": platform.mac_ver()[0], "os_build": ctl("kern.osversion"),
                           "model": ctl("hw.model"), "processor": chip}
    fast, efficient = ctl("hw.perflevel0.physicalcpu"), ctl("hw.perflevel1.physicalcpu")
    if fast.isdigit() and efficient.isdigit():
        out["performance_cores"], out["efficiency_cores"] = int(fast), int(efficient)
    if chip.startswith("Apple"):
        out["graphics"] = [_gpu(f"{chip} (built in, shares the memory)")]
    return out


# ------------------------------------------------------------------------------ Linux
def _linux() -> dict[str, Any]:
    release = dict(re.findall(r'^(\w+)="?([^"\n]*)"?$', _read("/etc/os-release"), re.M))
    dmi = "/sys/class/dmi/id/"
    return {"os_name": release.get("NAME") or "Linux", "os_version": release.get("VERSION") or release.get(
                "VERSION_ID", ""), "kernel": platform.release(),
            "model": model_name(_read(dmi + "sys_vendor"), _read(dmi + "product_family"), _read(dmi + "product_version"),
                                _read(dmi + "product_name")),
            "processor": linux_processor(_read("/proc/cpuinfo")), "graphics": linux_graphics(_run("lspci", "-mm"))}


def linux_processor(cpuinfo: str) -> str:
    m = re.search(r"^(?:model name|Model|Hardware)\s*:\s*(.+)$", cpuinfo, re.M)
    return _clean(m.group(1)) if m else ""


def linux_graphics(lspci: str) -> list[dict[str, Any]]:
    out = []
    for line in lspci.splitlines():
        parts = re.findall(r'"([^"]*)"', line)
        if len(parts) >= 3 and re.search(r"VGA|3D|Display", parts[0]):
            maker = re.sub(r"\s*(Corporation|Inc\.?|\[AMD/ATI\]|, Inc\..*)", "", parts[1]).strip(" ,")
            out.append(_gpu(_clean(f"{maker} {parts[2]}")))
    return out


# ------------------------------------------------------------------------------ all of them
@functools.lru_cache(maxsize=1)
def system_info() -> dict[str, Any]:
    """This computer's properties, read once per run of the app. Empty values are left out."""
    out: dict[str, Any] = {"os_name": platform.system()}
    with contextlib.suppress(Exception):
        found = (_windows if sys.platform == "win32" else _mac if sys.platform == "darwin" else _linux)()
        out.update({k: v for k, v in found.items() if v})
    out.setdefault("processor", _clean(platform.processor()))
    with contextlib.suppress(Exception):
        import psutil

        out["cores"], out["threads"] = psutil.cpu_count(logical=False), psutil.cpu_count()
        out["memory_gb"] = round(psutil.virtual_memory().total / GIB, 1)
    with contextlib.suppress(OSError):
        out["system_drive_gb"] = round(shutil.disk_usage(os.environ.get("SYSTEMDRIVE", "C:") + "\\"
                                                         if sys.platform == "win32" else "/").total / GIB)
    out["architecture"] = platform.machine()
    return {k: v for k, v in out.items() if v}
