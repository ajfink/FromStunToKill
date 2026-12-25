"""Install the app's packages for GitHub's ``picture-chain`` job, as the launcher installs them on a user's machine: the
plugin versions of ``vendor/vapoursynth-plugins/LOCK.json`` (macOS: the vendored wheels). ``--open`` takes the newest that
pyproject.toml allows instead: the weekly job, which finds a release that breaks the picture chain before anyone updates.
"""
from __future__ import annotations

import shutil
import subprocess
import sys

import fstk_launch as launcher


def main(argv: list[str]) -> int:
    pip = [sys.executable, "-m", "pip", "install"]
    if "--open" in argv:
        subprocess.run([*pip, "-e", f"{launcher.APP}[dev,gui,media]"], check=True)
    else:
        wheels = launcher.vendored_wheels()
        if launcher.is_mac_arm64() and not wheels:
            raise SystemExit("the vendored macOS wheels are missing or do not match LOCK.json")
        if wheels:
            subprocess.run([*pip, *map(str, wheels)], check=True)
        subprocess.run([*pip, *launcher.requirements()], check=True)
        subprocess.run([*pip, "-e", f"{launcher.APP}[dev]"], check=True)
    # tells vspipe where this Python's library is; without it every script stops (``fstk_launch.configure_vapoursynth``)
    subprocess.run([shutil.which("vapoursynth") or "vapoursynth", "config"], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
