from __future__ import annotations

import shutil
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
V38_MANIFESTS = FIXTURES / "v38" / "manifests"


@pytest.fixture
def fixtures() -> Path:
    return FIXTURES


def v38_manifest_paths() -> list[Path]:
    return sorted(V38_MANIFESTS.iterdir())


def requires_tool(name: str):
    return pytest.mark.skipif(shutil.which(name) is None, reason=f"{name} not on PATH")


import os  # noqa: E402

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def pytest_collection_modifyitems(config, items):
    try:
        import PySide6  # noqa: F401
    except ImportError:
        skip = pytest.mark.skip(reason="PySide6 not installed (pip install -e .[gui])")
        for item in items:
            if "gui" in item.keywords:
                item.add_marker(skip)


@pytest.fixture(scope="session", autouse=True)
def _no_live_catalog_check():
    """A window checks the Archive catalog's age 1.5 s after opening, on a thread of its own; with an old snapshot
    that crawls archive.org. For the whole run, not per test: a window from one test can start its check during a
    later one."""
    try:
        from fstk.ui.services import Services
    except ImportError:                                   # no Qt in this environment
        yield
        return
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(Services, "refresh_catalog", lambda self, cancel=None: "")
        yield


@pytest.fixture(scope="session", autouse=True)
def _answers_at_once():
    """The window goes on without an answer that takes longer than a moment (``ui.background``); on a busy test machine
    a moment may not be enough. Tests of slow answers set their own."""
    try:
        from fstk.ui import background
    except ImportError:
        yield
        return
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(background, "WAIT_S", 20.0)
        yield


@pytest.fixture(autouse=True)
def _never_touch_the_operator_profile(monkeypatch, tmp_path):
    """``Profile.save()`` on a profile built in memory falls back to the per-user machine.json.

    Left alone that is the operator's real settings file: the suite overwrote it, and one test then wrote a
    single ``{`` into it, which took the real profile (and its ``.bak``) down (CP152).
    """
    monkeypatch.setenv("FSTK_PROFILE", str(tmp_path / "machine.json"))


@pytest.fixture(autouse=True)
def _never_write_records_into_the_code(monkeypatch):
    """The app keeps the records of finished episodes in its own folder (ADR 0053)."""
    try:
        from fstk.ui.services import Services
    except ImportError:
        return
    monkeypatch.setattr(Services, "records_root", staticmethod(lambda: None))


@pytest.fixture(autouse=True)
def _no_modal_volume_advice(monkeypatch):
    """The sandbox's small disks would make the start-up drive check open a modal box and hang a GUI test."""
    try:
        from fstk.ui.app import MainWindow
    except ImportError:                                   # no Qt in this environment
        return
    monkeypatch.setattr(MainWindow, "show_volume_advice", lambda self, advice: None)
    # never open a file manager from a test (a finished delivery opens the folder of its final file)
    monkeypatch.setattr(MainWindow, "reveal_file", lambda self, path: None)


@pytest.fixture(autouse=True)
def _stand_in_masters_are_bottom_field_first(monkeypatch, request):
    """Test masters are stand-ins ffprobe cannot read; cadence-evidence measures the field order (ADR 0024). They are
    taken as bottom field first, as Orc's masters are. Tests marked ``real_field_order`` measure for real."""
    if request.node.get_closest_marker("real_field_order"):
        return
    from fstk.media import fieldorder

    monkeypatch.setattr(fieldorder, "measure", lambda ff, master, frames, cancel=None: {
        "order": fieldorder.BFF, "tag": "bb", "idet": {"tff": 0, "bff": 1200, "progressive": 0, "undetermined": 0}})


@pytest.fixture
def reviews_wait(monkeypatch):
    """Settings › Processing › "Carry on while a review waits" off: a run stops at a review until it is decided. For
    tests of the reviews themselves; ``test_carry_on.py`` has the default (ADR 0034)."""
    monkeypatch.setattr("fstk.workflow.engine.carries_on", lambda profile: False)
    try:
        from fstk.ui.services import Services
    except ImportError:                                   # no Qt in this environment
        return
    monkeypatch.setattr(Services, "APP_PREFS", {**Services.APP_PREFS, "carry_on": False})
