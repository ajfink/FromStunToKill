"""ADR 0032: a capture's sound is decoded and its frame map measured while the other captures still download."""
from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from fstk.catalog.index import CatalogIndex
from fstk.config.profile import SCHEMA, Profile
from fstk.core.errors import ToolError
from fstk.core.identity import EpisodeId
from fstk.stages import early, framemaps
from fstk.tools.archive_http import ArchiveClient
from fstk.tools.orc import project_source_labels
from fstk.tools.orc_project import frame_map_ranges
from fstk.workflow.engine import HEAVY, Engine
from fstk.workflow.plans import intake_plan
from fstk.workspace.episodes import create_from_catalog
from tests.integration.test_archive_http import Server
from tests.integration.test_efm_stages import FakeOrc as SoundOrc
from tests.integration.test_intake_flow import _copies_item
from tests.unit.test_stack_stages import FakeFF
from tests.unit.test_stack_stages import FakeOrc as StackOrc

EP = EpisodeId.parse("DS9:S02E18")
LAST = "DS9-S02E18-Profit and Loss-P1.tbc"


class Orc(SoundOrc):
    """Decodes sound and refreshes projects, as the one real program does."""

    def __init__(self, alone=None, align=None):
        super().__init__()
        self.stack = StackOrc(preferred="P1")
        self.refreshed: list[tuple[list[str], object]] = []
        self.alone, self.align = alone, align            # errors to raise

    def refresh(self, project, *, only=None, **kw):
        labels = project_source_labels(project)
        self.refreshed.append((labels, only))
        if len(labels) == 1:
            if self.alone:
                raise self.alone
            return StackOrc(preferred=labels[0]).refresh(project, only=only, **{**kw, "on_progress": None})
        if only and self.align:
            error, self.align = self.align, None
            raise error
        return self.stack.refresh(project, only=only, **kw)

    def process_project(self, project, **kw):
        return self.stack.process_project(project, **kw)


class Client(ArchiveClient):
    """Holds the last capture's TBC back until ``until()`` (or 20 s)."""

    def __init__(self, *a, until, **kw):
        super().__init__(*a, **kw)
        self.until, self.waited = until, None

    def fetch(self, identifier, f, dest_dir, **kw):
        if f.name == LAST:
            end = time.monotonic() + 20
            while not self.until() and time.monotonic() < end:
                time.sleep(0.02)
            self.waited = self.until()
        return super().fetch(identifier, f, dest_dir, **kw)


@pytest.fixture
def profile(tmp_path):
    (tmp_path / "dl").mkdir()
    return Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux", "data_root": str(tmp_path / "d"),
                              "media_root": str(tmp_path / "m"), "sources": {"downloads_root": str(tmp_path / "dl")},
                              "limits": {"min_free_gb": 0.001}})


@pytest.fixture
def store(profile, monkeypatch):
    monkeypatch.setattr(early, "WORTHWHILE_BYTES", 0)
    monkeypatch.setattr(early, "SLOT_POLL_S", 0.02)
    index = CatalogIndex.load()
    store = create_from_catalog(profile, index.find("DS9", 2, 18), actor="op", catalog_summary=index.summary())
    with store.transaction(by="op", reason="test") as m:
        m.set("mode.copies", 2, by="op")                     # P1 and L1
    return store


def saved_maps(profile) -> list[str]:
    folder = profile.root("stack", EP) / "scratch" / "frame-maps"
    return sorted(p.stem for p in folder.glob("*.json")) if folder.is_dir() else []


def saved_sound(profile) -> dict:
    p = profile.root("reports", EP) / "efm-decode-progress.json"
    return json.loads(p.read_text())["captures"] if p.is_file() else {}


def run(profile, orc, until, job="intake-early", on_event=None, **kw):
    server, events = Server(files=_copies_item()), []

    def event(ev):
        events.append(ev)
        if on_event:
            on_event(ev)

    client = Client(base_url=server.url, retry_delay=0.01, until=until)
    try:
        plan = intake_plan(EP, download=True, job=job, **kw)
        state = Engine(profile, plan, actor="op", events=event,
                       tool_overrides={"archive": client, "orc": orc, "ffmpeg": FakeFF()}).run()
    finally:
        server.close()
    return state, events, client


def test_the_first_capture_is_decoded_and_lined_up_while_the_last_one_downloads(profile, store):
    orc = Orc()
    state, events, client = run(profile, orc, lambda: bool(saved_maps(profile)))
    steps = {k: v["status"] for k, v in state["steps"].items()}
    assert set(steps.values()) == {"passed"}, state["steps"]
    assert client.waited                                                # it was all done before the last file came
    assert [c[0] for c in orc.calls] == ["L1", "P1"]                    # each decoded once
    alone = [x for x, _ in orc.refreshed if len(x) == 1]
    together = [only for x, only in orc.refreshed if len(x) == 2]
    assert alone == [["L1"], ["P1"]]                                    # each measured once
    assert together and all(only == ["source_alignment"] for only in together)
    m = store.load()
    assert sorted(m.get("audio.efm_provenance")) == ["L1", "P1"] and m.get("stack.reference") == "P1"
    project = next(profile.root("stack", EP).glob("stack-full-*.orcprj")).read_text()
    assert frame_map_ranges(project) == {"L1": "0-999", "P1": "0-999"}
    rows = {e["file_progress"]["name"] for e in events if (e.get("file_progress") or {}).get("state") == "preparing"}
    assert {"Decoding the sound of capture L1", "Lining up capture L1"} <= rows
    assert HEAVY.holder_label == ""


def test_it_runs_beside_the_heavy_work_of_another_episode(profile, store):
    """ADR 0033: with the heavy slot needed, nothing would be prepared on a computer that is encoding. Only the last
    step, combining, is heavy itself and waits (ADR 0042)."""
    other, waited = object(), []
    assert HEAVY.try_acquire(other, 1, "another episode")

    def on_event(ev):
        if ev["kind"] == "step-waiting" and ev["step"] == "stack-render":
            waited.append((ev["detail"], HEAVY.holder_label))
            HEAVY.forget(other)

    try:
        state, _, client = run(profile, Orc(), lambda: bool(saved_maps(profile)), on_event=on_event)
        assert client.waited and {v["status"] for v in state["steps"].values()} == {"passed"}, state["steps"]
        assert waited == [("waiting for another episode (one heavy job at a time)", "another episode")]
    finally:
        HEAVY.forget(other)


def test_nothing_is_lined_up_from_a_drive_being_combined_from(profile, store):
    from fstk.workflow.engine import COMBINING, capture_drive

    other, drive = object(), capture_drive(profile, EP, store.load().doc["sources"])
    COMBINING.begin(other, drive, "DS9:S01E01")
    try:
        orc, before, begun = Orc(), [], []

        def a_while_after_the_first_sound() -> bool:             # however long a slow computer takes to get there
            if orc.calls and not begun:
                begun.append(time.monotonic())
            if not begun or time.monotonic() - begun[0] < 0.8:
                return False
            before.append((len(orc.calls), len(orc.refreshed)))
            COMBINING.end(other)
            return True

        state, _, _ = run(profile, orc, a_while_after_the_first_sound)
        assert before[0] == (1, 0)                                  # the sound of L1 only
        assert {v["status"] for v in state["steps"].values()} == {"passed"}, state["steps"]
    finally:
        COMBINING.end(other)


def test_one_episode_is_prepared_at_a_time(profile, store):
    from fstk.workflow.engine import PREPARING

    other = object()
    assert PREPARING.try_acquire(other, 1, "another episode")
    try:
        start, orc, before = time.monotonic(), Orc(), []

        def a_second_later() -> bool:
            if time.monotonic() - start < 1.0:
                return False
            before.append((list(orc.calls), list(orc.refreshed)))
            PREPARING.forget(other)                                 # the other run is done
            return True

        state, _, _ = run(profile, orc, a_second_later, include_stack_reference=False)
        assert state["steps"]["download"]["status"] == "passed" and before[0] == ([], [])
    finally:
        PREPARING.forget(other)


def test_a_failure_here_never_fails_the_download_and_the_step_does_the_work(profile, store):
    orc = Orc(alone=ToolError("Orc cannot"))
    orc.fail = {"L1"}
    state, _, _ = run(profile, orc, lambda: len(orc.refreshed) >= 1)
    assert state["steps"]["download"]["status"] == "passed" and saved_maps(profile) == []
    ref = next(v for v in state["steps"].values() if v["stage"] == "stack-reference")
    assert ref["status"] == "passed", ref
    assert (["L1", "P1"], None) in [(sorted(x), only) for x, only in orc.refreshed]       # all measured together
    assert not list(profile.root("references", EP).glob("*.partial"))


def test_aligning_that_fails_with_the_early_maps_measures_everything_again(profile, store):
    orc = Orc(align=ToolError("no alignment"))
    state, _, _ = run(profile, orc, lambda: bool(saved_maps(profile)))
    assert {v["status"] for v in state["steps"].values()} == {"passed"}, state["steps"]
    assert [only for x, only in orc.refreshed if len(x) == 2][:2] == [["source_alignment"], None]


def test_a_stopped_download_stops_the_work_beside_it_and_frees_the_slot(profile, store):
    import threading

    inside, engines = threading.Event(), []

    class Slow(Orc):
        def decode_efm(self, project, orc_log, *, cancel=None, **kw):
            inside.set()
            while not cancel.is_set():
                time.sleep(0.01)
            raise ToolError("stopped")

    server = Server(files=_copies_item())
    client = Client(base_url=server.url, retry_delay=0.01, until=lambda: engines[0].cancel.is_set())
    plan = intake_plan(EP, download=True, job="intake-stop", include_stack_reference=False)
    engines.append(Engine(profile, plan, actor="op", tool_overrides={"archive": client, "orc": Slow()}))
    threading.Thread(target=lambda: (inside.wait(20), engines[0].cancel.set()), daemon=True).start()
    try:
        state = engines[0].run()
    finally:
        server.close()
    assert inside.is_set() and state["steps"]["download"]["status"] != "passed"
    assert saved_sound(profile) == {} and HEAVY.holder_label == ""


def test_a_small_rest_is_not_worth_it_and_a_lone_capture_waits_for_its_step(tmp_path):
    class Ctx:
        episode, cancel = EP, None

    files = [{"name": f"DS9-S02E18-x-{lab}{end}", "size": 10, "md5": "0" * 32}
             for lab in ("L1", "P1") for end in (".tbc", ".tbc.json", ".efm")]
    assert early.EarlyWork(Ctx, files, tmp_path, show=None, to_come=lambda: 100)._thread is None
    one = early.EarlyWork(Ctx, files[:3], tmp_path, show=None, to_come=lambda: 10 ** 12)
    assert one._thread is None and one.finish() == []


def test_labels_are_those_of_the_whole_set(tmp_path):
    files = [{"name": n + end, "size": 10, "md5": "0" * 32} for n in ("disc side a", "disc side b")
             for end in (".tbc", ".tbc.json")]
    (tmp_path / "disc side.tbc").write_bytes(b"")
    from fstk.workspace.local_source import capture_labels

    want = capture_labels(["disc side", "disc side a", "disc side b"])
    assert {c.files["tbc"]["name"]: c.label for c in early.captures_of(files, tmp_path)} == {
        "disc side a.tbc": want["disc side a"], "disc side b.tbc": want["disc side b"]}


def test_a_saved_frame_map_is_used_only_for_the_very_same_file(profile, tmp_path):
    from types import SimpleNamespace

    tbc = tmp_path / "x-L1.tbc"
    tbc.write_bytes(b"1" * 100)
    Path(f"{tbc}.json").write_text("{}")
    versions = ["2.11"]
    ctx = SimpleNamespace(root=lambda name: tmp_path / name, episode=EP,
                          tool=lambda name: SimpleNamespace(version=lambda: versions[0]))
    framemaps.save(ctx, tbc, "NTSC", "0-9,PAD_2,10-20")
    assert framemaps.load(ctx, tbc, None) == "0-9,PAD_2,10-20"
    assert framemaps.load(ctx, tbc, "PAL") is None
    versions[0] = "2.12"
    assert framemaps.load(ctx, tbc, "NTSC") is None
    versions[0] = "2.11"
    tbc.write_bytes(b"2" * 101)
    assert framemaps.load(ctx, tbc, "NTSC") is None
