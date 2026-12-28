"""S03E04, whose own Archive item holds S02E04's captures, from the uploader's ready-made stack (CP327)."""
from __future__ import annotations

import hashlib
from types import SimpleNamespace

import pytest

from fstk.catalog import readystack
from fstk.catalog.index import CatalogIndex
from fstk.config.profile import SCHEMA, Profile
from fstk.core.errors import GateError
from fstk.core.identity import EpisodeId
from fstk.stages.intake import _row, archive_mixups, copy_label
from fstk.tools.archive_http import ArchiveClient, RemoteFile, Selection, read_download_manifest
from fstk.workspace import pressing
from fstk.workspace.episodes import HIDDEN_MARKER, create_from_catalog, is_hidden
from fstk.workspace.local_source import inspect_local_source

ITEM = "DS9-S03-LaserDisc-1-of-3"
EP = EpisodeId.parse("DS9:S03E04")
NAMES = ["DS9-S03E04-Equilibrium-v2.tbc", "DS9-S03E04-Equilibrium-v2.tbc.json", "DS9-S03E04-Equilibrium.efm",
         "DS9-S03E05-Second Skin-v2.tbc", "DS9-S03E05-Second Skin-v2.tbc.json", "DS9-S03E05-Second Skin.efm"]


def _client(files: dict[str, bytes]) -> ArchiveClient:
    rows = [{"name": n, "size": str(len(b)), "md5": hashlib.md5(b).hexdigest()} for n, b in files.items()]
    c = ArchiveClient()
    c.metadata = lambda identifier: {"metadata": {"title": identifier}, "files": rows}
    return c


def test_names_put_the_sound_beside_its_picture():
    got = readystack.local_names(NAMES, "DS9", "S03E04")
    assert got == {"DS9-S03E04-Equilibrium-v2.tbc": "DS9-S03E04-Equilibrium-ST1.tbc",
                   "DS9-S03E04-Equilibrium-v2.tbc.json": "DS9-S03E04-Equilibrium-ST1.tbc.json",
                   "DS9-S03E04-Equilibrium.efm": "DS9-S03E04-Equilibrium-ST1.efm"}
    newer = [*NAMES, "DS9-S03E04-Equilibrium-v10.tbc", "DS9-S03E04-Equilibrium-v10.tbc.json"]
    assert "DS9-S03E04-Equilibrium-v10.tbc" in readystack.local_names(newer, "DS9", "S03E04")
    assert readystack.local_names([*NAMES, "DS9-S03E04-Equilibrium-v3.tbc"], "DS9", "S03E04") == got    # no sidecar
    assert readystack.local_names(NAMES, "VOY", "S03E04") == {}
    # the label is read as a capture's everywhere, and as no country's pressing
    assert copy_label("DS9-S03E04-Equilibrium-ST1.efm") == "ST1"
    assert pressing.language_of("DS9-S03E04-Equilibrium-ST1.tbc") == "en"


def test_the_picker_offers_it_from_the_season_item():
    e = CatalogIndex.load().find("DS9", 3, 4)
    assert e.selectable and e.identifier == ITEM and e.title == "Equilibrium" and e.capture_labels == ("ST1",)
    assert sorted(f["name"].split("-ST1")[1] for f in e.selected_files) == [".efm", ".tbc", ".tbc.json"]
    assert e.raw_efm_count == 1 and e.selected_bytes == 82_104_025_810
    text = " ".join(e.warnings)
    assert "S02E04's by mistake" in text and "Needs the DVD" in text


def test_only_an_episode_without_its_own_captures_uses_a_stack():
    from_stacks = [x.code for x in CatalogIndex.load().entries if readystack.is_stack_item(x.identifier)]
    assert from_stacks == ["S03E04"]
    asked = []
    own = SimpleNamespace(selection=lambda ident: asked.append(ident) or "all of it")
    assert readystack.selection(own, "DS9-S03E05-LaserDisc-Copies", EP) == "all of it" and len(asked) == 1


def test_a_sidecar_missing_for_another_episode_does_not_matter():
    sel = readystack.selection(_client({n: b"x" for n in NAMES if n != "DS9-S03E05-Second Skin-v2.tbc.json"}), ITEM, EP)
    assert [(f.name, f.remote) for f in sel.files] == [
        ("DS9-S03E04-Equilibrium-ST1.efm", "DS9-S03E04-Equilibrium.efm"),
        ("DS9-S03E04-Equilibrium-ST1.tbc", "DS9-S03E04-Equilibrium-v2.tbc"),
        ("DS9-S03E04-Equilibrium-ST1.tbc.json", "DS9-S03E04-Equilibrium-v2.tbc.json")]
    assert [RemoteFile(**_row(f)) for f in sel.files] == list(sel.files)          # as the plan keeps them
    assert _row(RemoteFile("a.tbc", 1, "m")) == {"name": "a.tbc", "size": 1, "md5": "m"}
    with pytest.raises(GateError, match="no stack of DS9:S03E04"):
        readystack.selection(_client({n: b"x" for n in NAMES if "S03E05" in n} | {NAMES[2]: b"x"}), ITEM, EP)


def test_the_download_asks_for_the_archives_name_and_saves_ours(tmp_path):
    files = {n: n.encode() * 50 for n in NAMES}
    client, asked = _client(files), []

    class Answer:
        status = 200

        def __init__(self, data):
            self.data = data

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self, _size):
            data, self.data = self.data, b""
            return data

    def opener(request, _timeout):
        import urllib.parse

        asked.append(urllib.parse.unquote(request.full_url).rsplit("/", 1)[1])
        return Answer(files[asked[-1]])

    client.open = opener
    folder = tmp_path / "DS9-S03E04-LaserDisc-Copies"
    folder.mkdir()
    manifest = client.download_item(readystack.selection(client, ITEM, EP), folder, source_url="x")
    assert sorted(asked) == sorted(NAMES[:3])
    assert sorted(r["Name"] for r in read_download_manifest(manifest)) == sorted(
        f"DS9-S03E04-Equilibrium-ST1.{s}" for s in ("tbc", "tbc.json", "efm"))
    scan = inspect_local_source(folder)
    assert scan["episode"] == "S03E04" and scan["series"] == "DS9" and len(scan["captures"]) == 1
    cap = scan["captures"][0]
    assert cap["label"] == "ST1" and cap["efm_file"] == "DS9-S03E04-Equilibrium-ST1.efm"


def test_a_project_kept_from_the_wrong_item_is_pointed_at_the_stack(tmp_path):
    prof = Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux", "data_root": str(tmp_path / "d"),
                              "media_root": str(tmp_path / "m"), "sources": {"downloads_root": str(tmp_path / "dl")}})
    entry = CatalogIndex.load().find("DS9", 3, 4)
    store = create_from_catalog(prof, entry, actor="t")
    with store.transaction(by="t", reason="as before CP327") as m:
        m.set_sources({**m.doc["sources"], "archive_item": "DS9-S03E04-LaserDisc-Copies"})
    (prof.episode_state_dir(EP) / HIDDEN_MARKER).write_text("{}", encoding="utf-8")
    assert is_hidden(prof, EP)
    again = create_from_catalog(prof, entry, actor="t")
    assert not is_hidden(prof, EP) and again.load().doc["sources"]["archive_item"] == ITEM


def test_the_refusal_of_the_wrong_item_says_what_to_do():
    ctx = SimpleNamespace(episode=EP, report=lambda *a, **k: None)
    sel = Selection("x", "x", (RemoteFile("DS9-S02E04-Invasive Procedures-L1.tbc", 1, "m"),))
    with pytest.raises(GateError, match="remove the episode from the list and add it again"):
        archive_mixups(ctx, "DS9-S03E04-LaserDisc-Copies", sel)
