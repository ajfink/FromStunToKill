"""One pressing per episode, by language (ADR 0027). Legion 2026-12-23: DS9 S02E02 had a Japanese disc among the US
ones; Orc lined nothing up and the step failed twice after half an hour each."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from fstk.config.profile import SCHEMA, Profile
from fstk.core.errors import ArtifactError, FstkError
from fstk.stages.intake import CaptureInventory, copy_groups, copy_label, one_pressing
from fstk.ui.services import Services
from fstk.workspace import copies, pressing

S02E02 = [f"DS9-S02E02-The Circle-{x}.tbc" for x in
          ("JP-L1", "JP-L3", "JP-P1", "JP-P2", "L1", "L3-BAD", "M1", "P1", "P2")]


def _manifest(**values):
    return SimpleNamespace(get=lambda key: values.get(key.replace(".", "_")))


@pytest.mark.parametrize("name, language, label", [
    ("DS9-S02E02-The Circle-JP-P1.tbc.json", "ja", "JP-P1"),
    ("DS9-S02E02-The Circle-P1.efm.7z", None, "P1"),
    ("DS9-S03E01-The Search, Part I-L1B.tbc", None, "L1B"),
    ("X-DE-M2.efm", "de", "DE-M2"),
    ("DS9-S02E02-The Circle-US-L3-BAD.tbc", "en", "US-L3-BAD"),
    ("IT-L1.tbc", None, None),                     # a film called "IT" is not an Italian disc
    ("ALIENS_A.tbc", None, None)])
def test_the_file_name_says_the_language(name, language, label):
    assert pressing.named_language(name) == language
    if label:
        assert copy_label(name) == label


def test_two_pressings_with_the_same_label_are_two_captures():
    files = [SimpleNamespace(name=n) for n in S02E02]
    assert len(copy_groups(files)) == 9            # P1 and JP-P1 were one, and L3-BAD belonged to none


def test_english_is_used_unless_the_person_picks_another():
    files = [SimpleNamespace(name=n) for n in S02E02] + [SimpleNamespace(name="notes.txt")]
    kept, language, left = one_pressing(files, _manifest())
    assert language == "en" and [copy_label(f.name) for f in kept[:-1]] == ["L1", "L3-BAD", "M1", "P1", "P2"]
    assert kept[-1].name == "notes.txt" and len(left["ja"]) == 4
    kept, language, _ = one_pressing(files, _manifest(mode_pressing="ja"))
    assert language == "ja" and [copy_label(f.name) for f in kept[:-1]] == ["JP-L1", "JP-L3", "JP-P1", "JP-P2"]
    only = [SimpleNamespace(name="X-JP-L1.tbc"), SimpleNamespace(name="X-JP-L2.tbc")]
    assert one_pressing(only, _manifest()) == (only, "ja", {})              # no English one: what there is
    marks = {"DS9-S02E02-The Circle-M1": "de"}
    assert one_pressing(files, _manifest(mode_pressing_marks=marks))[2]["de"] == [S02E02[6]]


def test_a_copy_marked_bad_ranks_last():
    good, bad = copies.CopyScore("L1", 1000, 38.0, 1, 100), copies.CopyScore("L3-BAD", 1000, 42.0, 1, 90,
                                                                             marked_bad=True)
    ranked = copies.rank([bad, good])
    assert [s.label for s in ranked] == ["L1", "L3-BAD"] and "BAD" in ranked[1].reason


def test_orc_finding_nothing_in_common_is_said_plainly():
    from fstk.tools.orc import source_alignment_decision

    report = {"completed": True, "saved": True, "nodes": [{"stage": "source_align", "tool": "source_alignment",
                                                           "status": "success", "statistics": {"sourceCount": 2}}]}
    with pytest.raises(ArtifactError, match="Pressing"):
        source_alignment_decision(report, ["C3", "C5"])


# ------------------------------------------------------------------------------------------ the app
@pytest.fixture
def svc(tmp_path, monkeypatch):
    (tmp_path / "dl").mkdir()
    s = Services(Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux",
                                    "data_root": str(tmp_path / "d"), "media_root": str(tmp_path / "m"),
                                    "sources": {"downloads_root": str(tmp_path / "dl")}}))
    monkeypatch.setattr(s.profile, "save", lambda *a, **k: None)
    return s


@pytest.fixture
def episode(svc):
    ep = str(svc.create_from_catalog(svc.catalog().find("DS9", 2, 2), actor="op"))
    m = svc.workspace(ep).store.load()
    folder = svc.profile.episode_downloads(m.episode, m.doc["sources"])
    folder.mkdir(parents=True)
    fields = [{"vitsMetrics": {"wSNR": 40.0}} for _ in range(10)]
    for n in S02E02:
        (folder / n).write_bytes(b"x" * 64)
        (folder / (n + ".json")).write_text(json.dumps({"videoParameters": {"system": "NTSC"}, "fields": fields}))
    return ep


def _inventory(svc, ep):
    """Run "List the captures" as the engine would, and record what it found."""
    from fstk.stages.base import StageContext

    ws = svc.workspace(ep)
    ctx = StageContext(svc.profile, ws.episode, ws.store, "op")
    ctx.root("reports").mkdir(parents=True, exist_ok=True)
    stage = CaptureInventory()
    plan = stage.plan(ctx, {})
    out = stage.run(ctx, plan)
    with ws.store.transaction(by="op", reason="test") as m:
        m.set_sources({**m.doc["sources"], **out.sources_update})
    return plan, {"outputs": [{"path": plan.data["report"]}]}


def _used(svc, ep):
    return [c["files"]["tbc"]["name"] for c in svc.workspace(ep).store.load().doc["sources"]["captures"]]


def test_the_inventory_lists_one_pressing_and_follows_the_choice(svc, episode):
    plan, state = _inventory(svc, episode)
    assert _used(svc, episode) == S02E02[4:] and "Japanese (JP-L1, JP-L3, JP-P1, JP-P2)" in plan.summary
    stage = CaptureInventory()
    assert stage.still_current(state) is None
    assert svc.set_pressing(episode, "ja", {}, actor="op")
    assert "Japanese" in stage.still_current(state)
    view = svc.pressing_view(episode)
    assert view["language"] == "ja" and view["redo"] and view["counts"] == {"en": 6, "ja": 4}      # the catalog also has an L2
    _, state = _inventory(svc, episode)
    assert _used(svc, episode) == S02E02[:4] and stage.still_current(state) is None
    assert not svc.pressing_view(episode)["redo"]
    assert not svc.set_pressing(episode, "ja", {}, actor="op")                       # nothing changed


def test_a_mixed_inventory_that_never_combined_is_made_again(svc, episode, tmp_path):
    """The Legion's S02E02 as CP291 left it: it repairs itself when the episode is continued."""
    report = tmp_path / "capture-inventory.json"
    report.write_text(json.dumps({"captures": [{"files": {"tbc": {"name": n}}} for n in (S02E02[2], S02E02[4])]}))
    state = {"outputs": [{"path": str(report)}]}
    assert "different pressings" in CaptureInventory().still_current(state)
    (tmp_path / "stack-reference.json").write_text("{}")                             # one that worked is left alone
    assert CaptureInventory().still_current(state) is None


def test_only_captures_of_the_pressing_count_as_here(svc, episode):
    assert svc.copies_status(episode)["on_disk"] == ["L1", "L3-BAD", "M1", "P1", "P2"]
    svc.set_pressing(episode, "ja", {}, actor="op")
    assert svc.copies_status(episode)["on_disk"] == ["JP-L1", "JP-L3", "JP-P1", "JP-P2"]


def test_a_language_can_be_corrected_and_must_exist(svc, episode):
    with pytest.raises(FstkError, match="no German"):
        svc.set_pressing(episode, "de", {}, actor="op")
    stem = "DS9-S02E02-The Circle-M1"
    assert svc.set_pressing(episode, "de", {stem: "de", "DS9-S02E02-The Circle-P1": "en"}, actor="op")
    m = svc.workspace(episode).store.load()
    assert m.get("mode.pressing_marks") == {stem: "de"}                              # P1 already reads as English
    assert svc.pressing_view(episode)["counts"] == {"en": 5, "ja": 4, "de": 1}


def test_a_new_choice_restarts_the_last_intake_at_its_first_step(svc, episode):
    plan = json.loads(svc.write_intake_plan(episode).read_text())
    job = svc.workspace(episode).job_dir(plan["job"])
    job.mkdir(parents=True, exist_ok=True)
    (job / "plan.json").write_text(json.dumps(plan))
    (job / "state.json").write_text(json.dumps({"schema": "fstk-workflow-state-v1", "job": plan["job"],
                                               "steps": {s["id"]: {"status": "passed"} for s in plan["steps"]}}))
    assert svc.restart_for_pressing(episode, actor="op") == job / "plan.json"
    steps = json.loads((job / "state.json").read_text())["steps"]
    assert steps["download"]["status"] == steps["inventory"]["status"] == "stale"


def test_the_window_names_the_languages(svc, episode, monkeypatch):
    from PySide6.QtWidgets import QApplication, QRadioButton

    from fstk.ui.pressingdialog import PressingDialog

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(svc, "read_item_captures", lambda ep: [])
    dlg = PressingDialog("DS9:S02E02", svc.pressing_view(episode))
    texts = [b.text() for b in dlg.findChildren(QRadioButton) if b in dlg.group.buttons()]
    assert texts[0].startswith("English — ") and texts[1].startswith("Japanese — 4 captures, 4 on this computer")
    assert dlg.chosen() == "en" and dlg.ok.text() == "Use the English pressing"
    next(b for b in dlg.group.buttons() if b.objectName() == "pressing_ja").setChecked(True)
    assert dlg.chosen() == "ja" and "labels its LaserDisc sound as English" in dlg.note.text()
    row = next(r for r in range(dlg.table.rowCount()) if dlg.table.item(r, 0).text().endswith("-M1"))
    box = dlg.table.cellWidget(row, 1)
    box.setCurrentIndex(box.findData("fr"))
    app.processEvents()
    assert any(b.text().startswith("French — 1 capture,") for b in dlg.group.buttons()) and dlg.chosen() == "ja"
    assert dlg.marks() == {"DS9-S02E02-The Circle-M1": "fr"}
    dlg.deleteLater()
