from __future__ import annotations

import json
from collections import Counter

import pytest

from fstk.catalog.index import CatalogIndex
from fstk.config.profile import SCHEMA, Profile
from fstk.core.errors import FstkError
from fstk.core.identity import EpisodeId
from fstk.manifest.v38 import export_v38
from fstk.workflow.engine import Engine
from fstk.workflow.plans import intake_plan
from fstk.workspace.episodes import create_from_catalog, create_from_local
from fstk.workspace.local_source import LocalSourceError, inspect_local_source
from tests.integration.test_archive_http import FILES, Server

EP = EpisodeId.parse("DS9:S02E18")


@pytest.fixture
def profile(tmp_path):
    (tmp_path / "dl").mkdir()
    return Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux", "data_root": str(tmp_path / "d"),
                              "media_root": str(tmp_path / "m"), "sources": {"downloads_root": str(tmp_path / "dl")},
                              "limits": {"min_free_gb": 0.001}})


def test_catalog_to_inventory(profile):
    index = CatalogIndex.load()
    entry = index.find("DS9", 2, 18)
    store = create_from_catalog(profile, entry, actor="op", catalog_summary=index.summary())
    with pytest.raises(FstkError, match="already has a workspace"):
        create_from_catalog(profile, entry, actor="op")
    with pytest.raises(FstkError, match="two-part"):
        create_from_catalog(profile, index.find("DS9", 1, 1), actor="op")
    server = Server()
    try:
        from fstk.tools.archive_http import ArchiveClient

        # the catalog identifier is the real one; serve the fake item under it
        client = ArchiveClient(base_url=server.url, retry_delay=0.01)
        plan = intake_plan(EP, download=True, job="intake-test", include_stack_reference=False)
        events = []
        state = Engine(profile, plan, actor="op", events=events.append, tool_overrides={"archive": client}).run()
    finally:
        server.close()
    assert [state["steps"][s]["status"] for s in ("download", "inventory")] == ["passed", "passed"], state
    m = store.load()
    src = m.doc["sources"]
    assert src["archive_item_verified"] is True and src["source_provenance"]["mode"] == "archive-download"
    assert m.capture_labels == ["L1", "P1"]
    tbc = m.capture("L1")["files"]["tbc"]
    assert tbc["name"].endswith("L1.tbc") and len(tbc["md5"]) == 32 and tbc["bytes"] == len(FILES[tbc["name"]])
    v38 = export_v38(m)                                    # v38 shape stays exportable
    assert v38["captures"][0]["tbc_md5"] == tbc["md5"]
    assert any(e["kind"] == "progress" for e in events)
    assert store.verify() == []


def _local_folder(tmp_path, labels=("L1", "P2"), series="VOY", code="S01E01", title="Caretaker"):
    folder = tmp_path / f"{series} {code} rip"
    folder.mkdir(parents=True)
    for x in labels:
        base = folder / f"{series}-{code}-{title}-{x}.tbc"
        base.write_bytes(b"t" * 100)
        (folder / (base.name + ".json")).write_text("{}")
    return folder


def test_local_folder_workspace_and_inventory(profile, tmp_path):
    folder = _local_folder(tmp_path)
    store = create_from_local(profile, folder, actor="op")
    m = store.load()
    assert str(m.episode) == "VOY:S01E01" and m.title == "Caretaker"
    plan = intake_plan("VOY:S01E01", download=False, job="local", include_stack_reference=False)
    state = Engine(profile, plan, actor="op").run()
    assert state["steps"]["inventory"]["status"] == "passed", state
    m = store.load()
    assert m.capture_labels == ["L1", "P2"] and m.doc["sources"]["source_provenance"]["mode"] == "local-inventory"
    report = json.loads((profile.root("reports", m.episode) / "capture-inventory.json").read_text())
    assert report["captures"][0]["files"]["tbc"]["hash_scope"] == "full"


def test_local_source_rules(tmp_path):
    # deliberate change (owner 2026-12-10): one capture is enough; it is processed without stacking
    assert [c["label"] for c in inspect_local_source(_local_folder(tmp_path / "a", labels=("L1",)))["captures"]] == ["L1"]
    f = _local_folder(tmp_path / "b")
    (f / "VOY-S01E01-Caretaker-L1.tbc.json").unlink()
    with pytest.raises(LocalSourceError, match="no matching JSON sidecar"):
        inspect_local_source(f)
    g = _local_folder(tmp_path / "c")
    (g / "VOY-S01E02-Parallax-P9.tbc").write_bytes(b"x")
    (g / "VOY-S01E02-Parallax-P9.tbc.json").write_text("{}")
    # ADR 0015 (deliberate change): two episodes' names no longer raise here; the folder is unidentified and the
    # person names it (adding it raises NeedsName; the inventory refuses a folder naming several episodes)
    scan = inspect_local_source(g)
    assert not scan["identified"] and scan["episode"] is None and scan["episode_codes"] == ["S01E01", "S01E02"]
    h = _local_folder(tmp_path / "d")
    (h / "capture.lds").write_bytes(b"rf")
    assert inspect_local_source(h)["raw_rf_files"] == ["capture.lds"]


def test_inventory_refuses_folder_for_another_episode(profile, tmp_path):
    folder = _local_folder(tmp_path, series="VOY", code="S01E01")
    store = create_from_local(profile, folder, actor="op")
    with store.transaction(by="op", reason="point at wrong folder") as m:
        other = _local_folder(tmp_path / "x", series="VOY", code="S01E02", title="Parallax")
        m.set_sources({**m.doc["sources"], "downloads_override": str(other)})
    state = Engine(profile, intake_plan("VOY:S01E01", download=False, job="wrong", include_stack_reference=False),
                   actor="op").run()
    st = state["steps"]["inventory"]
    assert st["status"] == "blocked" and "the capture files are named S01E02, not S01E01" in st["issues"][0]


def _copies_item():
    """Four copies of S02E18 with real ld-decode-shaped sidecars: P1 cleanest, L1 ordinary, M1 many dropouts, L2
    short of fields."""
    from tests.unit.test_copies import sidecar

    files = {}
    spec = {"P1": dict(wsnr=41.2), "L1": dict(wsnr=38.3), "M1": dict(wsnr=38.6, drops=40, width=200),
            "L2": dict(wsnr=38.9, fields=900)}
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        for label, kw in spec.items():
            base = f"DS9-S02E18-Profit and Loss-{label}"
            files[base + ".tbc.json"] = sidecar(Path(tmp) / "s.json", **kw).read_bytes()
            files[base + ".tbc"] = (label * 3).encode() * 50000
            files[base + ".efm"] = (label * 2).encode() * 20000
    return files


def _run_intake(profile, server, job):
    from fstk.tools.archive_http import ArchiveClient

    client = ArchiveClient(base_url=server.url, retry_delay=0.01)
    plan = intake_plan(EP, download=True, job=job, include_stack_reference=False)
    return Engine(profile, plan, actor="op", tool_overrides={"archive": client}).run()


def test_only_the_best_copies_are_downloaded_and_a_raised_count_adds_to_them(profile):
    """ADR 0021: every sidecar first, then the best ``mode.copies``; raising the count fetches the next best and the
    download manifest grows (every earlier row kept)."""
    from fstk.tools.archive_http import read_download_manifest

    index = CatalogIndex.load()
    store = create_from_catalog(profile, index.find("DS9", 2, 18), actor="op", catalog_summary=index.summary())
    with store.transaction(by="op", reason="test") as m:
        m.set("mode.copies", 2, by="op")
    files = _copies_item()
    server = Server(files=files)
    try:
        state = _run_intake(profile, server, "intake-copies-2")
        assert [state["steps"][s]["status"] for s in ("download", "inventory")] == ["passed", "passed"], state
        folder = profile.episode_downloads(EP, store.load().doc["sources"])
        names = {p.name for p in folder.iterdir()}
        assert {n for n in files if n.endswith(".tbc.json")} <= names           # every sidecar
        assert {n for n in names if n.endswith(".tbc")} == {"DS9-S02E18-Profit and Loss-P1.tbc",
                                                              "DS9-S02E18-Profit and Loss-L1.tbc"}
        expected_payloads = {n for n in files if n.endswith((".tbc", ".efm")) and n.rsplit("-", 1)[-1][:2]
                             in {"P1", "L1"}}
        assert {n for n in names if n.endswith((".tbc", ".efm"))} == expected_payloads
        from urllib.parse import unquote

        requested = [unquote(path.rsplit("/", 1)[-1]) for path, _ in server.requests
                     if path.startswith("/download/")]
        assert Counter(n for n in requested if n.endswith((".tbc", ".efm"))) == Counter(
            {n: 1 for n in expected_payloads})
        m = store.load()
        assert m.capture_labels == ["L1", "P1"]
        dl = m.doc["sources"]["download"]["copies"]
        assert dl["count"] == 2 and dl["chosen"] == ["P1", "L1"] and dl["in_item"] == 4
        ranking = json.loads((profile.root("reports", EP) / "copy-ranking.json").read_text())
        assert [c["label"] for c in ranking["copies"]] == ["P1", "L1", "M1", "L2"]
        assert ranking["copies"][3]["incomplete"] and ranking["copies"][2]["many_dropouts"]
        first = {r["Name"] for r in read_download_manifest(folder / "download-manifest.csv")}

        with store.transaction(by="op", reason="test") as m:          # raised to 3: M1 is next
            m.set("mode.copies", 3, by="op")
        state = _run_intake(profile, server, "intake-copies-3")
        assert [state["steps"][s]["status"] for s in ("download", "inventory")] == ["passed", "passed"], state
        assert store.load().capture_labels == ["L1", "M1", "P1"]
        rows = {r["Name"] for r in read_download_manifest(folder / "download-manifest.csv")}
        assert first < rows and "DS9-S02E18-Profit and Loss-M1.tbc" in rows
        requested = [unquote(path.rsplit("/", 1)[-1]) for path, _ in server.requests
                     if path.startswith("/download/")]
        expected_payloads = {n for n in files if n.endswith((".tbc", ".efm"))
                             and n.rsplit("-", 1)[-1][:2] in {"P1", "L1", "M1"}}
        assert Counter(n for n in requested if n.endswith((".tbc", ".efm"))) == Counter(
            {n: 1 for n in expected_payloads})  # only chosen copies, each fetched once
    finally:
        server.close()


def test_a_new_project_on_a_finished_download_fetches_nothing_more(profile, tmp_path):
    """Minty 2026-12-21: 6 of 12 captures finished by another machine on a shared drive; the new project asked for
    room for the other 6. Run through the real download step."""
    from fstk.ui.services import Services
    from fstk.workspace.removal import remove_episode

    index = CatalogIndex.load()
    store = create_from_catalog(profile, index.find("DS9", 2, 18), actor="op", catalog_summary=index.summary())
    with store.transaction(by="op", reason="test") as m:
        m.set("mode.copies", 2, by="op")
    server = Server(files=_copies_item())
    try:
        assert _run_intake(profile, server, "intake-first")["steps"]["download"]["status"] == "passed"
        remove_episode(profile, EP, {"project"}, actor="op")                    # the other machine's project is gone
        store = create_from_catalog(profile, index.find("DS9", 2, 18), actor="op", catalog_summary=index.summary())
        n = len(server.requests)
        state = _run_intake(profile, server, "intake-second")                   # no count recorded, on any route
        assert Services(profile).copies_status(EP)["count"] is None
        assert state["steps"]["download"]["status"] == "passed", state
        assert not [p for p, _ in server.requests[n:] if p.startswith("/download/")]       # not one byte fetched
        assert store.load().capture_labels == ["L1", "P1"]
    finally:
        server.close()


def test_a_local_folder_with_more_copies_than_the_count_uses_the_best(profile, tmp_path):
    from tests.unit.test_copies import sidecar

    folder = tmp_path / "VOY S01E01 rip"
    folder.mkdir()
    for label, w in (("L1", 38.0), ("P1", 41.0), ("P2", 40.5)):
        base = folder / f"VOY-S01E01-Caretaker-{label}.tbc"
        base.write_bytes(b"t" * 100)
        sidecar(folder / (base.name + ".json"), wsnr=w, fields=50)
    store = create_from_local(profile, folder, actor="op")
    with store.transaction(by="op", reason="test") as m:
        m.set("mode.copies", 2, by="op")
    state = Engine(profile, intake_plan("VOY:S01E01", download=False, job="local", include_stack_reference=False),
                   actor="op").run()
    assert state["steps"]["inventory"]["status"] == "passed", state
    assert store.load().capture_labels == ["P1", "P2"]
    assert (folder / "VOY-S01E01-Caretaker-L1.tbc").is_file()              # the folder is never touched


def test_a_download_reports_its_bytes_so_the_time_left_comes_from_its_rate(profile):
    """Owner 2026-12-14: progress events of a real download path carry bytes done and total (and the sidecars'
    phase too), which the progress tracker turns into speed and time left."""
    from fstk.tools.archive_http import ArchiveClient

    index = CatalogIndex.load()
    store = create_from_catalog(profile, index.find("DS9", 2, 18), actor="op", catalog_summary=index.summary())
    with store.transaction(by="op", reason="test") as m:
        m.set("mode.copies", 2, by="op")
    files = _copies_item()
    server = Server(files=files)
    try:
        events = []
        client = ArchiveClient(base_url=server.url, retry_delay=0.01)
        Engine(profile, intake_plan(EP, download=True, job="bytes", include_stack_reference=False), actor="op",
               events=events.append, tool_overrides={"archive": client}).run()
        moves = [e for e in events if e["kind"] == "progress" and e.get("phase") == "move"]
        assert moves and all(e["bytes_total"] > 0 and 0 <= e["bytes_done"] <= e["bytes_total"] for e in moves)
        assert any(e["message"].startswith("Sidecar") for e in moves)
        last = [e for e in moves if not e["message"].startswith("Sidecar")][-1]
        assert last["bytes_done"] == last["bytes_total"]
        file_events = [e["file_progress"] for e in events
                       if e["kind"] == "progress" and e.get("file_progress")]
        expected_files = {n for n in files if n.endswith(".tbc.json")
                          or (n.endswith((".tbc", ".efm"))
                              and n.rsplit("-", 1)[-1][:2] in {"P1", "L1"})}
        assert {f["name"] for f in file_events} == expected_files
        assert all({"done", "total", "state"} <= set(f) for f in file_events)
        assert {f["state"] for f in file_events} >= {"starting", "downloading", "verified"}
    finally:
        server.close()


def test_the_download_left_is_the_catalog_size_less_what_is_already_here(profile):
    """Owner 2026-12-14 (ETA plan part 3): a download not yet started is estimated from the bytes it still needs;
    the progress view of its plan carries them for the download step."""
    from fstk.core.rate import ARCHIVE, MB
    from fstk.ui.services import Services

    index = CatalogIndex.load()
    entry = index.find("DS9", 2, 18)
    create_from_catalog(profile, entry, actor="op", catalog_summary=index.summary())
    svc = Services(profile)
    assert svc.download_left(EP) == entry.selected_bytes
    store = svc.workspace(EP).store
    folder = profile.episode_downloads(EP, store.load().doc["sources"])
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "x.tbc").write_bytes(b"\0" * 1000)
    assert svc.download_left(EP) == entry.selected_bytes - 1000
    plan = intake_plan(EP, download=True, job="est", include_stack_reference=False)
    tracker = svc.progress_tracker(plan)
    assert set(tracker.bytes_hint.values()) == {entry.selected_bytes - 1000}
    assert svc.download_estimate(EP) == "no estimate yet"
    svc.timings().record_rate(ARCHIVE, 600 * 50 * MB, 600)
    assert svc.download_estimate(EP).endswith("at this machine's usual 50 MB/s")


def test_a_restarted_download_reads_again_only_the_file_it_stopped_in(profile, monkeypatch):
    """Owner 2026-12-17: when the app restarts during a download, the sidecars and the captures it had finished are
    not read again (each was recorded as checked the moment it was done); only the file it stopped in has its bytes
    on disk read, to continue its MD5, before the download resumes."""
    import threading

    import fstk.tools.archive_http as archive_http
    from fstk.tools.archive_http import ArchiveClient

    monkeypatch.setattr(archive_http, "CHUNK", 16 * 1024)
    index = CatalogIndex.load()
    store = create_from_catalog(profile, index.find("DS9", 2, 18), actor="op", catalog_summary=index.summary())
    with store.transaction(by="op", reason="test") as m:
        m.set("mode.copies", 2, by="op")
    stop_in = "DS9-S02E18-Profit and Loss-L1.tbc"            # the second copy chosen (P1 comes first)

    class Client(ArchiveClient):
        def __init__(self, *a, stop=False, **kw):
            super().__init__(*a, **kw)
            self.stop, self.read = stop, []

        def fetch(self, identifier, f, dest_dir, *, progress=None, cancel=None, checking=None, **kw):
            gone = threading.Event()

            def moving(name, have, size):
                if progress:
                    progress(name, have, size)
                if self.stop and name == stop_in and 0 < have < size:
                    gone.set()                                  # the app closes mid-file

            def reading(name, have, size):
                self.read.append(name)
                if checking:
                    checking(name, have, size)

            return super().fetch(identifier, f, dest_dir, progress=moving, checking=reading,
                                 cancel=gone if self.stop else cancel, **kw)

    server = Server(files=_copies_item())
    try:
        first = Client(base_url=server.url, retry_delay=0.01, stop=True)
        plan = intake_plan(EP, download=True, job="intake-a", include_stack_reference=False)
        state = Engine(profile, plan, actor="op", tool_overrides={"archive": first}).run()
        assert state["steps"]["download"]["status"] != "passed"
        folder = profile.episode_downloads(EP, store.load().doc["sources"])
        assert 0 < (folder / stop_in).stat().st_size < len(_copies_item()[stop_in])
        again = Client(base_url=server.url, retry_delay=0.01)
        plan = intake_plan(EP, download=True, job="intake-b", include_stack_reference=False)
        state = Engine(profile, plan, actor="op", tool_overrides={"archive": again}).run()
        assert state["steps"]["download"]["status"] == "passed", state
        assert set(again.read) == {stop_in}                     # nothing else on disk was read again
    finally:
        server.close()
