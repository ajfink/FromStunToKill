"""The About window's Acknowledgements (owner 2026-12-16)."""
from __future__ import annotations

from urllib.parse import urlparse

import pytest


def test_every_acknowledgement_names_its_project_links_it_and_says_what_it_does():
    from fstk.ui.about import ACKNOWLEDGEMENTS

    names = [name for _, entries in ACKNOWLEDGEMENTS for name, _, _ in entries]
    assert len(names) == len(set(names))
    for _, entries in ACKNOWLEDGEMENTS:
        for name, url, what in entries:
            assert name and what
            u = urlparse(url)
            assert u.scheme == "https" and u.netloc, url


def test_the_projects_the_app_runs_are_acknowledged():
    """Each external tool and Python package the app depends on has an entry."""
    import tomllib
    from pathlib import Path

    from fstk.ui.about import ACKNOWLEDGEMENTS

    text = " ".join(f"{n} {u}" for _, e in ACKNOWLEDGEMENTS for n, u, _ in e).lower()
    for must in ("decode-orc", "ffmpeg", "x265", "vapoursynth", "tivtc", "mvtools", "7-zip", "pyside6"):
        assert must in text, must
    meta = tomllib.loads((Path(__file__).parents[2] / "pyproject.toml").read_text())["project"]
    deps = meta["dependencies"] + meta["optional-dependencies"]["media"] + meta["optional-dependencies"]["gui"]
    for dep in deps:
        key = dep.split(">")[0].split("=")[0].split("<")[0].strip().lower()
        key = {"opencv-python": "opencv", "soxr": "python-soxr", "vapoursynth-bestsource": "bestsource",
               "vapoursynth-mvutensils": "mvutensils", "vapoursynth-zsmooth": "zsmooth",
               "vapoursynth-znedi3": "znedi3", "vapoursynth-eedi3": "eedi3", "vapoursynth-akarin": "akarin",
               "vapoursynth-vszip": "vszip", "vapoursynth-tivtc": "tivtc", "vapoursynth-mvtools": "mvtools",
               "vapoursynth-resize2": "resize2", "vsjetpack": "vs-jetpack"}.get(key, key)
        assert key in text, dep


def test_the_about_window_shows_the_build_and_the_acknowledgements_with_links(qtbot):
    pytest.importorskip("PySide6")
    from fstk.ui.about import AboutDialog

    dlg = AboutDialog("<b>FromStunToKill</b><br>This window runs <b>CP229</b>.")
    qtbot.addWidget(dlg)
    assert dlg.text.openExternalLinks()
    plain = dlg.text.toPlainText()
    assert plain.index("CP229") < plain.index("GNU General Public License") < plain.index("Acknowledgements") < plain.index("Decode-Orc")
    assert 'href="https://github.com/decode-orc/decode-orc"' in dlg.text.toHtml()


def test_the_license_is_the_same_everywhere_and_the_readme_links_exist():
    """Owner 2026-12-24: "all the work we've done is GPL"."""
    import json
    import re
    import tomllib
    from pathlib import Path

    from fstk.ui.about import LICENSE_HTML

    root = Path(__file__).parents[2]
    text = (root / "LICENSE").read_text(encoding="utf-8")
    assert "GNU GENERAL PUBLIC LICENSE" in text and "Version 2, June 1991" in text and "END OF TERMS AND CONDITIONS" in text
    assert tomllib.loads((root / "pyproject.toml").read_text())["project"]["license"] == {"text": "GPL-2.0-or-later"}
    readme = (root / "README.md").read_text(encoding="utf-8")
    assert "either version 2 of the License, or (at your option) any later" in readme and "any later version" in LICENSE_HTML
    for link in re.findall(r"\]\((?!https?:|#)([^)#]+)\)", readme):
        assert (root / link).exists(), link
    # each bundled package says under which license, and where the source code of exactly this version is
    vendor = (root / "vendor/vapoursynth-plugins/README.md").read_text(encoding="utf-8")
    lock = json.loads((root / "vendor/vapoursynth-plugins/LOCK.json").read_text(encoding="utf-8"))
    for name, rec in lock["packages"].items():
        row = next(line for line in vendor.splitlines() if line.startswith(f"| {name} |"))
        assert f"| {rec['version']} |" in row
        if "GPL" in row:
            assert f"/{name}/{rec['version']}/#files" in vendor, name


def test_the_main_window_module_has_no_relative_imports():
    """The app starts ``ui/app.py`` as the main module (no parent package), so a relative import there fails when it
    runs: Help › About raised "attempted relative import with no known parent package" (Flex, CP230)."""
    import ast
    from pathlib import Path

    tree = ast.parse((Path(__file__).parents[2] / "src/fstk/ui/app.py").read_text(encoding="utf-8"))
    relative = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level]
    assert relative == []
