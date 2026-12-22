"""ld-ac3-demodulate and ld-ac3-decode fetched from the vhs-decode 0.3.8 release (owner 2026-12-21)."""
from __future__ import annotations

import hashlib
import io
import struct
import sys
import tarfile
from pathlib import Path

import pytest

from fstk.install import ac3tools


def _pe(imports: list[str]) -> bytes:
    """A minimal PE32+ file whose import table names ``imports``."""
    sec_rva, sec_raw = 0x1000, 0x200
    # import descriptors (20 bytes each, then a zero one), then the names
    names_off = 20 * (len(imports) + 1)
    blob, desc, pos = b"", b"", names_off
    for name in imports:
        desc += struct.pack("<IIIII", 0, 0, 0, sec_rva + pos, 0)
        blob += name.encode() + b"\0"
        pos += len(name) + 1
    section = desc + b"\0" * 20 + blob
    opt = bytearray(240)                                   # PE32+ optional header with 16 data directories
    struct.pack_into("<H", opt, 0, 0x20B)
    struct.pack_into("<II", opt, 112 + 8, sec_rva, len(section))     # directory 1: imports
    header = bytearray(sec_raw)
    header[:2] = b"MZ"
    struct.pack_into("<I", header, 0x3C, 0x40)
    header[0x40:0x44] = b"PE\0\0"
    struct.pack_into("<HHIIIHH", header, 0x44, 0x8664, 1, 0, 0, 0, len(opt), 0)
    header[0x58:0x58 + len(opt)] = opt
    sh = 0x58 + len(opt)
    header[sh:sh + 8] = b".idata\0\0"
    struct.pack_into("<IIII", header, sh + 8, len(section), sec_rva, len(section), sec_raw)
    return bytes(header) + section


def test_pe_imports_and_the_dlls_a_program_needs(tmp_path):
    assert ac3tools.pe_imports(_pe(["getopt.dll", "KERNEL32.dll"])) == ["getopt.dll", "KERNEL32.dll"]
    assert ac3tools.pe_imports(b"not a program") == []
    prog = tmp_path / "ld-ac3-decode.exe"
    prog.write_bytes(_pe(["Qt6Core.dll", "KERNEL32.dll"]))
    core = tmp_path / "Qt6Core.dll"
    core.write_bytes(_pe(["pcre2-16.dll", "zlib1.dll"]))
    for n in ("pcre2-16.dll", "zlib1.dll", "avcodec-61.dll"):
        (tmp_path / n).write_bytes(_pe([]))
    available = {p.name.lower(): p for p in tmp_path.glob("*.dll")}
    got = sorted(p.name for p in ac3tools.dll_closure([prog], available))
    assert got == ["Qt6Core.dll", "pcre2-16.dll", "zlib1.dll"]                # not avcodec, not system DLLs


def test_the_appimages_squashfs_is_found_after_its_runtime():
    sb = bytearray(96)
    sb[:4] = b"hsqs"
    struct.pack_into("<H", sb, 28, 4)
    decoy = b"hsqs" + b"\0" * 40                            # the runtime can contain the magic too
    data = b"\x7fELF" + b"x" * 100 + decoy + b"y" * 50 + bytes(sb)
    assert ac3tools.squashfs_offset(data) == data.index(bytes(sb))
    with pytest.raises(ac3tools.Ac3ToolsError):
        ac3tools.squashfs_offset(b"nothing here")


def test_only_windows_and_linux_x86_64_have_a_matching_build():
    assert ac3tools.bundle_for("windows", "AMD64").name.endswith("windows_x86_64.7z")
    assert ac3tools.bundle_for("linux", "x86_64").name.startswith("tbc-tools_linux_x86_64_v.0.3.8")
    assert ac3tools.bundle_for("macos", "arm64") is None and ac3tools.bundle_for("linux", "aarch64") is None
    why = ac3tools.unavailable_reason("macos", "arm64")
    assert "macOS" in why and "no demodulator" in why


def _bundle_for(payload: bytes, name: str) -> ac3tools.Bundle:
    return ac3tools.Bundle(name, len(payload), hashlib.sha256(payload).hexdigest())


def test_a_download_that_is_cut_off_or_altered_is_refused(tmp_path, monkeypatch):
    payload = b"archive bytes"
    monkeypatch.setitem(ac3tools.BUNDLES, ("linux", "x86_64"), _bundle_for(payload, "t.tar.xz"))
    with pytest.raises(ac3tools.Ac3ToolsError, match="cut off"):
        ac3tools.install(tmp_path, "linux", env={}, run=lambda c: 0, say=lambda t: None, machine="x86_64",
                         fetch_file=lambda url, dest: dest.write_bytes(payload[:-1]))
    with pytest.raises(ac3tools.Ac3ToolsError, match="checksum"):
        ac3tools.install(tmp_path, "linux", env={}, run=lambda c: 0, say=lambda t: None, machine="x86_64",
                         fetch_file=lambda url, dest: dest.write_bytes(b"X" * len(payload)))
    assert not ac3tools.installed(tmp_path, "linux")


def test_windows_install_unpacks_with_7zip_and_keeps_only_the_needed_dlls(tmp_path, monkeypatch):
    payload = b"7z bytes"
    monkeypatch.setitem(ac3tools.BUNDLES, ("windows", "x86_64"), _bundle_for(payload, "suite.7z"))
    ran = []

    def seven(cmd):
        ran.append(cmd)
        out = Path(next(a for a in cmd if a.startswith("-o"))[2:])
        out.mkdir(parents=True)
        (out / "ld-ac3-demodulate.exe").write_bytes(_pe(["getopt.dll"]))
        (out / "ld-ac3-decode.exe").write_bytes(_pe(["KERNEL32.dll"]))
        (out / "getopt.dll").write_bytes(_pe([]))
        (out / "Qt6Gui.dll").write_bytes(_pe([]))
        return 0

    with pytest.raises(ac3tools.Ac3ToolsError, match="7-Zip"):
        ac3tools.install(tmp_path, "windows", env={}, run=seven, say=lambda t: None, machine="AMD64",
                         fetch_file=lambda url, dest: dest.write_bytes(payload))
    got = ac3tools.install(tmp_path, "windows", env={}, run=seven, say=lambda t: None, sevenzip="7z.exe",
                           machine="AMD64", fetch_file=lambda url, dest: dest.write_bytes(payload))
    assert set(got) == {"ld-ac3-demodulate", "ld-ac3-decode"}
    assert sorted(p.name for p in (tmp_path / "ld-ac3").iterdir()) == [
        "getopt.dll", "ld-ac3-decode.exe", "ld-ac3-demodulate.exe"]
    assert ran[-1][:3] == ["7z.exe", "e", "-y"] and "decode/ld-ac3-*.exe" in ran[-1]


def test_linux_install_takes_the_two_programs_out_of_the_appimage(tmp_path, monkeypatch):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:xz") as tar:
        data = b"appimage"
        info = tarfile.TarInfo("tbc-tools/tbc-tools-x86_64.AppImage")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    payload = buf.getvalue()
    monkeypatch.setitem(ac3tools.BUNDLES, ("linux", "x86_64"), _bundle_for(payload, "t.tar.xz"))
    monkeypatch.setattr(ac3tools.shutil, "which", lambda n: None)          # no unsquashfs: the AppImage unpacks

    def extract(cmd, cwd, **kw):
        assert cmd[1:] == ["--appimage-extract", "usr/bin/ld-ac3-*"]
        for p in ac3tools.PROGRAMS:
            f = Path(cwd) / "squashfs-root" / "usr" / "bin" / p
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b"\x7fELF")

    monkeypatch.setattr(ac3tools.subprocess, "run", extract)
    got = ac3tools.install(tmp_path, "linux", env={}, run=lambda c: 0, say=lambda t: None, machine="x86_64",
                           fetch_file=lambda url, dest: dest.write_bytes(payload))
    assert sorted(got) == ["ld-ac3-decode", "ld-ac3-demodulate"]
    if sys.platform != "win32":                       # Windows has no executable bit
        assert all(p.stat().st_mode & 0o100 for p in got.values())
