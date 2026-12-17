"""Executable stand-ins used by tests that exercise tool discovery and subprocess adapters."""
from __future__ import annotations

import os
import shutil
import stat
import sys
from pathlib import Path


def existing_executable(path: Path) -> Path:
    """Create a real executable file when a test only needs a tool to exist."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        shutil.copyfile(sys.executable, path)
    else:
        path.write_text(f"#!{sys.executable}\npass\n", encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def fake_tool(path: Path, source: str) -> Path:
    """Write a small Python fake with a native runner (a .cmd wrapper on Windows)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        script = path.with_name(f"{path.name}.fake.py")
        script.write_text(source, encoding="utf-8")
        wrapper = path.with_name(f"{path.name}.cmd")
        with wrapper.open("w", encoding="utf-8", newline="\r\n") as stream:
            stream.write(f'@echo off\n"{sys.executable}" "{script}" %*\nexit /b %errorlevel%\n')
        return wrapper

    path.write_text(f"#!{sys.executable}\n{source}", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path
