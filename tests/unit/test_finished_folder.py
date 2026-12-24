"""The folder for finished files holds finished files, by series (ADR 0028; owner 2026-12-23)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from fstk.config.profile import SCHEMA, Profile
from fstk.core.identity import EpisodeId
from fstk.stages.encode import encode_root
from fstk.workflow.engine import EpisodeWorkspace
from fstk.workspace.leftovers import find_leftovers

DS9, VOY = EpisodeId.parse("DS9:S02E02"), EpisodeId.parse("VOY:S01E02")


@pytest.fixture
def prof(tmp_path):
    return Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux", "data_root": str(tmp_path / "d"),
                              "media_root": str(tmp_path / "m"), "roots": {"out": str(tmp_path / "done")}})


def test_every_series_has_its_folder(prof, tmp_path):
    done = tmp_path / "done"
    assert prof.root("out", DS9) == done / "DS9" / "S02E02" and prof.root("out", VOY) == done / "VOY" / "S01E02"
    assert prof.root("work", DS9) == tmp_path / "m" / "ds9-s02e02" / "work"          # no folder chosen: as before


def test_an_episode_already_in_the_old_folder_stays_there(prof, tmp_path):
    old = tmp_path / "done" / "S02E02"
    old.mkdir(parents=True)
    assert prof.root("out", DS9) == tmp_path / "done" / "DS9" / "S02E02"                  # empty: nothing to keep
    (old / "Deep Space 9 - S02E02 - The Circle - LD.mkv").write_bytes(b"x")
    assert prof.root("out", DS9) == old
    new = tmp_path / "done" / "DS9" / "S02E02"
    new.parent.mkdir()
    old.rename(new)                                                                       # moved by hand: found too
    assert prof.root("out", DS9) == new


def test_the_encode_goes_to_the_working_folder(prof):
    ctx = SimpleNamespace(root=lambda n: prof.root(n, DS9), episode=DS9)
    assert encode_root(ctx) == "work"
    out = prof.root("out", DS9)
    out.mkdir(parents=True)
    (out / "S02E02-23.976-padfixed-video.mkv").write_bytes(b"x")
    assert encode_root(ctx) == "work"
    (out / "S02E02-23.976-padfixed-video-r2.tmp.mkv").write_bytes(b"x")   # hours of encoding by an earlier version
    assert encode_root(ctx) == "out"


@pytest.mark.parametrize("kept_in", ["work", "out"])
def test_superseded_encodes_in_either_folder_are_leftovers(prof, kept_in):
    from fstk.manifest.model import Manifest

    out, work = prof.root("out", DS9), prof.root("work", DS9)
    out.mkdir(parents=True)
    work.mkdir(parents=True)
    names = {"work": "S02E02-23.976-padfixed-video-r3.mkv", "out": "S02E02-23.976-padfixed-video.mkv"}
    for root, folder in (("work", work), ("out", out)):
        (folder / names[root]).write_bytes(b"x")
    (work / "chain-lossless-ds9-s02e02-1.mkv").write_bytes(b"x")                          # not an encode: not listed
    final = out / "Deep Space 9 - S02E02 - The Circle - LD.mkv"
    final.write_bytes(b"x")
    m = Manifest.new(DS9, title="The Circle")
    m.set_artifact("final", root="out", name=final.name)
    m.set_artifact("padfixed_video", root=kept_in, name=names[kept_in])
    EpisodeWorkspace(prof, DS9).store.create(m, by="t", reason="setup")
    other = "out" if kept_in == "work" else "work"
    assert [x.path.name for x in find_leftovers(prof, DS9, m)] == [names[other]]
