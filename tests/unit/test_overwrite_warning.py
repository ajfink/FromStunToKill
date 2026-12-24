"""Owner 2026-12-24: "if something is going to be overwritten, have the user confirm that's what they want"."""
from __future__ import annotations

import json

import pytest

import tests.unit.test_engine  # noqa: F401  (registers the t-* test stages)
from fstk.workflow.engine import PLAN_SCHEMA, Engine
from tests.unit.test_ui import EP, services  # noqa: F401  (fixture)


@pytest.fixture
def src(tmp_path):
    p = tmp_path / "source.txt"
    p.write_text("a b c")
    return p


def plan_file(services, src, job, name="measure"):  # noqa: F811
    ws = services.workspace(EP)
    p = ws.state_dir / "plans" / f"{job}.plan.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"schema": PLAN_SCHEMA, "episode": str(EP), "job": job, "steps": [
        {"id": "m", "stage": "t-measure", "params": {"source": str(src), "name": name}, "after": []},
        {"id": "n", "stage": "t-needs-frames", "params": {}, "after": ["m"]}]}))
    return p


def test_nothing_made_or_nothing_redone_needs_no_question(services, src):  # noqa: F811
    first = plan_file(services, src, "delivery-a")
    assert not services.may_overwrite(EP)
    assert services.would_overwrite(first) is None                       # nothing made yet
    assert not (services.workspace(EP).job_dir("delivery-a") / "state.json").exists()      # looking saves nothing
    _, state = services.run_plan(first, actor="op")
    assert state["steps"]["m"]["status"] == "passed" and services.may_overwrite(EP)
    assert services.would_overwrite(first) is None                       # finished, and nothing changed since
    before = (services.workspace(EP).job_dir("delivery-a") / "state.json").read_bytes()
    src.write_text("a b c d")
    found = services.would_overwrite(first)
    assert found["steps"] == ["t-measure"] and found["finished"] is None
    assert (services.workspace(EP).job_dir("delivery-a") / "state.json").read_bytes() == before


def test_a_new_job_with_another_instruction_says_what_it_replaces(services, src):  # noqa: F811
    services.run_plan(plan_file(services, src, "delivery-a"), actor="op")
    found = services.would_overwrite(plan_file(services, src, "delivery-b", name="other"))
    assert "t-measure" in found["steps"]


def test_a_failed_step_is_no_finished_work(services, src):  # noqa: F811
    services.run_plan(plan_file(services, src.with_name("missing.txt"), "delivery-a"), actor="op")
    assert services.would_overwrite(plan_file(services, src, "delivery-b")) is None


def test_a_big_file_whose_date_moved_is_not_read_just_to_ask(services, src, monkeypatch):  # noqa: F811
    import os

    from fstk.core.hashing import Fingerprint
    from fstk.workflow import engine

    path = plan_file(services, src, "delivery-a")
    services.run_plan(path, actor="op")
    os.utime(src, (1, 1))
    monkeypatch.setattr(engine, "LOOK_AHEAD_READS_BYTES", 0)
    monkeypatch.setattr(Fingerprint, "of", classmethod(lambda *a, **k: pytest.fail("read a file")))
    assert services.would_overwrite(path) is None


@pytest.fixture
def window(services, src, qtbot, monkeypatch):  # noqa: F811
    from fstk.ui.app import MainWindow

    services.run_plan(plan_file(services, src, "delivery-a"), actor="op")
    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    w.show_episode("S01E20")
    w.started = []
    monkeypatch.setattr(w, "start_plan", lambda path: w.started.append(path) or True)
    monkeypatch.setattr(w, "_dvd_decided", lambda ep: True)
    return w


@pytest.mark.gui
@pytest.mark.parametrize("yes", [True, False])
def test_the_button_asks_and_only_yes_starts(window, services, src, qtbot, monkeypatch, yes):  # noqa: F811
    from PySide6.QtWidgets import QMessageBox

    monkeypatch.setattr(services, "write_delivery_plan", lambda ep: plan_file(services, src, "delivery-b", "other"))
    seen = {}

    def fake_exec(box):
        seen.update(text=box.informativeText(), default=box.defaultButton().text())
        seen["buttons"] = {b.text(): b for b in box.buttons()}
        seen["which"] = next(b for t, b in seen["buttons"].items() if (t == "Replace and run") == yes)
        return 0

    monkeypatch.setattr(QMessageBox, "exec", fake_exec)
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda box: seen["which"])
    window.run_delivery()
    window.run_delivery()                                                  # pressed twice: one question
    qtbot.waitUntil(lambda: not window._looking_ahead, timeout=10000)
    assert "t-measure" in seen["text"] and "Cancel" in seen["default"]
    assert len(window.started) == (1 if yes else 0)
    left = services.workspace(EP).state_dir / "plans" / "delivery-b.plan.json"
    assert left.exists() is yes                                            # a declined plan leaves nothing behind


@pytest.mark.gui
def test_the_button_starts_at_once_when_nothing_is_replaced(window, services, src, qtbot, monkeypatch):  # noqa: F811
    monkeypatch.setattr(services, "write_delivery_plan", lambda ep: plan_file(services, src, "delivery-a"))
    monkeypatch.setattr(window, "confirm_overwrite", lambda *a: pytest.fail("asked for nothing"))
    window.run_delivery()
    qtbot.waitUntil(lambda: bool(window.started), timeout=10000)


@pytest.mark.gui
def test_the_question_names_the_finished_file_and_what_happens_to_it(window, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QMessageBox

    said = []
    monkeypatch.setattr(QMessageBox, "exec", lambda box: said.append(box.informativeText()) or 0)
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda box: None)
    assert window.confirm_overwrite("DS9:S01E20", {"steps": ["encode-final"], "maybe": ["remux"],
                                                   "finished": tmp_path / "Show - S01E20.mkv"}) is False
    assert "Show - S01E20.mkv, stays until you approve the new one" in said[0]
    assert "unless the steps above give the same result" in said[0]


def test_looking_ahead_sends_no_events(services, src):  # noqa: F811
    path = plan_file(services, src, "delivery-a")
    services.run_plan(path, actor="op")
    src.write_text("changed words here now")
    events = []
    ahead = Engine(services.profile, json.loads(path.read_text()), actor="x", events=events.append).look_ahead()
    assert ahead["redo"] == ["m"] and events == []
