"""ld-ac3-demodulate and ld-ac3-decode, fetched and installed by fstk for Dolby Digital (AC-3) raw RF discs.

ld-decode (pinned in ``fstk.install.lddecode``, vhs-decode 0.3.8.1) decodes AC-3 RF through
``sox | ld-ac3-demodulate | ld-ac3-decode``. The two programs are not on PyPI; they ship in the vhs-decode GitHub
release that matches the pinned decoder, 0.3.8 (owner 2026-12-21: "bundle download prompts in for these"):

* Windows x86-64: ``decode_suite_full_v0.3.8_windows_x86_64.7z`` (``decode/ld-ac3-*.exe``, plus the DLLs they
  import from the same folder, found by reading their import tables). Unpacked with 7-Zip (the archive uses the
  BCJ2 filter).
* Linux x86-64: ``tbc-tools_linux_x86_64_v.0.3.8.tar.xz``, whose ``tbc-tools-x86_64.AppImage`` holds
  ``usr/bin/ld-ac3-*`` (they need only the system's C and C++ libraries). Unpacked with ``unsquashfs`` when present,
  else with the AppImage's own ``--appimage-extract``.
* macOS, Linux arm64: there is no 0.3.8 build. The newer bundle (v0.4.0, tbc-tools 3.2.5) has neither program, only
  ``ac3-decoder`` (the decode half, other arguments) and no demodulator, while v0.4.0's own ld-decode still calls the
  two old programs; so the newer release cannot be used either (checked 2026-12-21).

Both files were checked against GitHub's listed SHA-256 on 2026-12-21. The tools go into fstk's per-machine tools
folder, ``<tools>/ld-ac3``, never system-wide.
"""
from __future__ import annotations

import platform
import shutil
import struct
import subprocess
import tarfile
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

RELEASE = "0.3.8"
FOLDER = "ld-ac3"
PROGRAMS = ("ld-ac3-demodulate", "ld-ac3-decode")
BASE = f"https://github.com/oyvindln/vhs-decode/releases/download/{RELEASE}/"


@dataclass(frozen=True)
class Bundle:
    name: str
    size: int
    sha256: str


BUNDLES = {
    ("windows", "x86_64"): Bundle("decode_suite_full_v0.3.8_windows_x86_64.7z", 220377611,
                                  "b93719f465ad2023df6f461541ef2bbf89517b6f7bcddb57a49cf03237e09872"),
    ("linux", "x86_64"): Bundle("tbc-tools_linux_x86_64_v.0.3.8.tar.xz", 55655744,
                                "693a9392112c44ac4d96285fd403e7525ee5e8d4a4d167ffd173b8806c53841f"),
}


class Ac3ToolsError(Exception):
    """Why the AC-3 tools could not be installed, in plain words."""


def arch(machine: str | None = None) -> str:
    m = (machine if machine is not None else platform.machine()).lower()
    return {"amd64": "x86_64", "x64": "x86_64", "aarch64": "arm64"}.get(m, m)


def bundle_for(system: str, machine: str | None = None) -> Bundle | None:
    return BUNDLES.get((system, arch(machine)))


def unavailable_reason(system: str, machine: str | None = None) -> str:
    """Why there is nothing to install here (for the setup line and the app's message)."""
    return (f"no build of ld-ac3-demodulate and ld-ac3-decode matches fstk's ld-decode ({RELEASE}) for "
            f"{'macOS' if system == 'macos' else system} {arch(machine)}; the newer release has no demodulator. "
            "Build them from https://github.com/happycube/ld-decode (tools/ld-ac3-decoder) and set their paths in "
            "Settings, or decode this disc's AC-3 on a Windows or Linux machine.")


def folder(tools: Path) -> Path:
    return tools / FOLDER


def installed(tools: Path, system: str) -> dict[str, Path]:
    exe = ".exe" if system == "windows" else ""
    found = {p: folder(tools) / f"{p}{exe}" for p in PROGRAMS}
    return {p: f for p, f in found.items() if f.is_file()}


def resolve(profile, name: str, system: str) -> Path | None:
    """``sox``, ``ldac3demodulate`` or ``ldac3decode``: the profile's (or PATH's) copy, else fstk's own install of
    the two AC-3 programs, else None."""
    try:
        return Path(profile.tool(name))
    except Exception:
        pass
    if name == "sox":
        return None
    from fstk.install.lddecode import default_tools_dir

    program = {"ldac3demodulate": "ld-ac3-demodulate", "ldac3decode": "ld-ac3-decode"}[name]
    return installed(default_tools_dir(system), system).get(program)


# ------------------------------------------------------------------ Windows: which DLLs a program needs

def pe_imports(data: bytes) -> list[str]:
    """The DLL names a Windows program or DLL imports (its import table), or [] for anything else."""
    try:
        if data[:2] != b"MZ":
            return []
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        if data[pe:pe + 4] != b"PE\0\0":
            return []
        nsec, = struct.unpack_from("<H", data, pe + 6)
        opt_size, = struct.unpack_from("<H", data, pe + 20)
        opt = pe + 24
        magic, = struct.unpack_from("<H", data, opt)
        dirs = opt + (112 if magic == 0x20B else 96)
        imp_rva, = struct.unpack_from("<I", data, dirs + 8)
        sections = []
        for i in range(nsec):
            s = opt + opt_size + 40 * i
            vsize, vaddr, rsize, raw = struct.unpack_from("<IIII", data, s + 8)
            sections.append((vaddr, max(vsize, rsize), raw))

        def off(rva: int) -> int:
            for vaddr, size, raw in sections:
                if vaddr <= rva < vaddr + size:
                    return rva - vaddr + raw
            raise ValueError(rva)

        names, p = [], off(imp_rva) if imp_rva else None
        while p is not None:
            name_rva = struct.unpack_from("<IIIII", data, p)[3]
            if not name_rva:
                break
            q = off(name_rva)
            names.append(data[q:data.index(b"\0", q)].decode("ascii", "replace"))
            p += 20
        return names
    except (struct.error, ValueError, IndexError):
        return []


def dll_closure(programs: list[Path], available: Mapping[str, Path]) -> list[Path]:
    """The DLLs from ``available`` (lower-case name → file) that ``programs`` need, directly or through each other."""
    need: dict[str, Path] = {}
    todo = list(programs)
    while todo:
        for name in pe_imports(todo.pop().read_bytes()):
            key = name.lower()
            if key in available and key not in need:
                need[key] = available[key]
                todo.append(available[key])
    return list(need.values())


# ------------------------------------------------------------------ unpacking

def _unpack_windows(archive: Path, work: Path, dest: Path, sevenzip: str, run: Callable[[list[str]], int]) -> None:
    out = work / "unpacked"
    rc = run([sevenzip, "e", "-y", f"-o{out}", str(archive), "decode/ld-ac3-*.exe", "decode/*.dll"])
    progs = [out / f"{p}.exe" for p in PROGRAMS]
    if rc != 0 or not all(p.is_file() for p in progs):
        raise Ac3ToolsError(f"7-Zip could not unpack the AC-3 tools from {archive.name} (exit code {rc})")
    dlls = {p.name.lower(): p for p in out.glob("*.dll")}
    dest.mkdir(parents=True, exist_ok=True)
    for f in [*progs, *dll_closure(progs, dlls)]:
        shutil.copy2(f, dest / f.name)


def squashfs_offset(data: bytes) -> int:
    """Where an AppImage's squashfs 4.0 image starts (its runtime comes first)."""
    i = -1
    while (i := data.find(b"hsqs", i + 1)) >= 0:
        if struct.unpack_from("<H", data, i + 28)[0] == 4:
            return i
    raise Ac3ToolsError("the AppImage holds no squashfs image")


def _unpack_linux(archive: Path, work: Path, dest: Path, run: Callable[[list[str]], int]) -> None:
    with tarfile.open(archive) as tar:
        member = next((m for m in tar.getmembers() if m.name.endswith("tbc-tools-x86_64.AppImage") and m.isfile()),
                      None)
        if member is None:
            raise Ac3ToolsError(f"{archive.name} holds no tbc-tools AppImage")
        image = work / "tbc-tools.AppImage"
        with tar.extractfile(member) as src, image.open("wb") as out:
            shutil.copyfileobj(src, out, 1 << 20)
    wanted = [f"usr/bin/{p}" for p in PROGRAMS]
    root = work / "squashfs-root"
    if shutil.which("unsquashfs"):
        offset = squashfs_offset(image.read_bytes())
        run(["unsquashfs", "-q", "-n", "-o", str(offset), "-d", str(root), str(image), *wanted])
    if not all((root / w).is_file() for w in wanted):
        image.chmod(0o755)               # the AppImage's own runtime unpacks it (no FUSE needed)
        from fstk.tools import process

        subprocess.run([str(image), "--appimage-extract", "usr/bin/ld-ac3-*"], cwd=work, capture_output=True,
                       timeout=600, check=False, **process.hidden())
    missing = [w for w in wanted if not (root / w).is_file()]
    if missing:
        raise Ac3ToolsError(f"could not unpack {', '.join(missing)} from the tbc-tools AppImage")
    dest.mkdir(parents=True, exist_ok=True)
    for w in wanted:
        target = dest / Path(w).name
        shutil.copy2(root / w, target)
        target.chmod(0o755)


def install(tools: Path, system: str, *, env: Mapping[str, str], run: Callable[[list[str]], int],
            say: Callable[[str], None], sevenzip: str | None = None, machine: str | None = None,
            fetch_file: Callable[[str, Path], None] | None = None) -> dict[str, Path]:
    """Download the pinned bundle, check its size and SHA-256, and put the two programs (Windows: and the DLLs they
    import) into ``<tools>/ld-ac3``. Returns program → path; raises ``Ac3ToolsError`` with what went wrong."""
    from fstk.install import orc as dl

    bundle = bundle_for(system, machine)
    if bundle is None:
        raise Ac3ToolsError(unavailable_reason(system, machine))
    if system == "windows" and not sevenzip:
        raise Ac3ToolsError("7-Zip is needed to unpack the AC-3 tools (setup installs it: `winget install 7zip.7zip`)")
    fetch_file = fetch_file or (lambda url, dest: dl.download(url, dest, env))
    work = Path(tempfile.mkdtemp(prefix="fstk-ac3-"))
    try:
        archive = work / bundle.name
        say(f"  Downloading {bundle.name} ({bundle.size / 1e6:.0f} MB) from the vhs-decode {RELEASE} release ...")
        try:
            fetch_file(BASE + bundle.name, archive)
        except Exception as exc:                        # the downloader's own error says why
            raise Ac3ToolsError(f"the download failed ({exc})") from exc
        size = archive.stat().st_size
        if size != bundle.size:
            raise Ac3ToolsError(f"the download is {size} bytes, not {bundle.size}; it was cut off - try again")
        digest = dl.sha256_of(archive)
        if digest != bundle.sha256:
            raise Ac3ToolsError(f"the download's checksum ({digest}) is not the release's ({bundle.sha256})")
        dest = folder(tools)
        if system == "windows":
            _unpack_windows(archive, work, dest, sevenzip, run)
        else:
            _unpack_linux(archive, work, dest, run)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    got = installed(tools, system)
    if len(got) != len(PROGRAMS):
        raise Ac3ToolsError("the AC-3 tools did not arrive in " + str(folder(tools)))
    say(f"  Installed {', '.join(PROGRAMS)} ({RELEASE}) into {folder(tools)}")
    return got
