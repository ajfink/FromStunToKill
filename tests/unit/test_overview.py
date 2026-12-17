from __future__ import annotations

from fstk.workspace.overview import DONE, FAILED, NEEDS, NOT_STARTED, PARTLY, RUNNING, cells, newest_steps


def test_newest_job_wins_per_step_but_a_never_run_step_does_not_hide_an_older_result():
    jobs = [{"job": "delivery-ds9-s01e20-20261124t100000", "steps": {"encode": "failed", "qc": "pending"}},
            {"job": "delivery-ds9-s01e20-20261125t100000", "steps": {"encode": "passed", "qc": "pending"}},
            {"job": "reencode-ds9-s01e20-20261126t100000", "steps": {"stack-render": "cancelled"}}]
    steps = newest_steps(jobs)
    assert steps["encode"] == "passed" and steps["qc"] == "pending"


def test_group_cells():
    c = cells({"download": "passed", "inventory": "passed", "stack-reference": "running", "efm-decode": "passed",
               "efm-select": "awaiting-review", "frame-fixes": "failed", "video-quality": "pending",
               "remux": "passed"})
    assert c["Download"] == DONE and c["Stack"] == RUNNING and c["Audio"] == NEEDS and c["Video"] == FAILED
    assert c["QC"] == DONE and c["Encode"] == NOT_STARTED and c["Delivered"] == NOT_STARTED
    assert cells({"remux": "passed", "qc": "pending"})["QC"] == PARTLY
    assert cells({"qc": "passed"})["Delivered"] == DONE


def test_services_rows_and_the_tab(tmp_path, qtbot):
    from fstk.ui.overview import OverviewView
    from tests.unit.test_ui import services as make_services

    services_ui = make_services.__wrapped__(tmp_path)

    rows = services_ui.overview_rows()
    assert [r.episode for r in rows] == ["DS9:S01E20"] and rows[0].mine
    view = OverviewView(services_ui.overview_rows)
    qtbot.addWidget(view)
    view.show_rows(rows)
    assert view.tree.topLevelItemCount() == 1 and "this one" in view.tree.topLevelItem(0).text(2)


def test_peer_rows_come_from_their_published_status(tmp_path, monkeypatch):
    from fstk.workspace.shared import Presence
    from tests.unit.test_ui import services as make_services

    s = make_services.__wrapped__(tmp_path)
    peer = Presence("FLEX-1", "active", "", "Rules of Acquisition", None,
                    {"machine": "LenovoFlex", "awaiting_reviews": ["delivery-x-20261130t1000/qc"],
                     "jobs": [{"job": "delivery-x-20261130t1000", "steps": {"qc": "awaiting-review"}}]}, False)
    monkeypatch.setattr(s, "all_presence", lambda: {"DS9:S02E07": [peer]})
    rows = [r for r in s.overview_rows() if not r.mine]
    assert len(rows) == 1 and rows[0].machine == "LenovoFlex" and rows[0].cells["QC"] == NEEDS
    assert rows[0].waiting == ["qc"]


def test_all_episodes_sort_by_show_then_season_then_episode_by_default(qtbot):
    """Owner 2026-12-17: the default order is show (alphabetically), season, episode — numbers as numbers."""
    from types import SimpleNamespace

    from PySide6.QtCore import Qt

    from fstk.ui.overview import OverviewView

    def row(ep, machine="LenovoFlex"):
        return SimpleNamespace(episode=ep, title="", machine=machine, mine=False, state="", cells={}, waiting=[])

    view = OverviewView(lambda: [])
    qtbot.addWidget(view)
    view.show_rows([row("VOY:S01E03"), row("DS9:S03E10", "Mac"), row("DS9:S04E01"), row("DS9:S03E9"),
                    row("DS9:S03E10"), row("DS9:S02E26"), row("FILM:Generations")])
    shown = [(view.tree.topLevelItem(i).text(0), view.tree.topLevelItem(i).text(2).split(" ")[0])
             for i in range(view.tree.topLevelItemCount())]
    assert shown == [("DS9:S02E26", "LenovoFlex"), ("DS9:S03E9", "LenovoFlex"), ("DS9:S03E10", "LenovoFlex"),
                     ("DS9:S03E10", "Mac"), ("DS9:S04E01", "LenovoFlex"), ("FILM:Generations", "LenovoFlex"),
                     ("VOY:S01E03", "LenovoFlex")]
    view.tree.sortByColumn(2, Qt.SortOrder.AscendingOrder)               # a click on a heading still works
    assert view.tree.topLevelItem(view.tree.topLevelItemCount() - 1).text(2).startswith("Mac")
    view.show_rows(view.rows)                                              # and survives a refresh
    assert view.tree.sortColumn() == 2
