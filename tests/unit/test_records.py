"""The records of finished episodes that go to GitHub with the code (ADR 0053)."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from fstk.ui.services import Services
from fstk.workspace import records

ROOT = Path(__file__).resolve().parents[2]
REAL_ROOT = Services.records_root                                   # conftest puts another in its place


def _episode(tmp_path, *, by="anna@Annas-MacBook.local", extra=None) -> Path:
    d = tmp_path / "data" / "DS9" / "S01E20"
    for sub in ("manifest", "reports", "plans/delivery-ds9-s01e20-20260101t000000"):
        (d / sub).mkdir(parents=True)
    (d / "manifest/manifest.json").write_text(json.dumps({
        "identity": "DS9:S01E20", "title": "In the Hands of the Prophets",
        "sources": {"archive_item": "DS9-S01E20-LaserDisc-Copies", "archive_url": "https://archive.org/details/DS9-S01E20-LaserDisc-Copies",
                    "captures_released": {"by": by}, "captures": [{"label": "P1", "files": {"tbc": {"name": "P1.tbc", "bytes": 5, "md5": "ab", "path": "/Users/anna/x/P1.tbc"}}}]},
        "artifacts": {"dvd": {"path": "Z:\\Films\\My DVD.mkv"}},
        "values": {"mode.copies": {"by": by, "value": 5}, "video.head_trim": {"by": "stage:video-trim", "value": 1216},
                   "video.long": {"value": list(range(3000))}, "deliverable.note": {"value": "made on Annas-MacBook by anna@Annas-MacBook.local"}}}))
    (d / "plans/delivery-ds9-s01e20-20260101t000000/state.json").write_text(json.dumps({"steps": {"qc": {
        "stage": "qc-report", "status": "passed", "started_utc": "2026-01-01T00:00:00+00:00", "finished_utc": "2026-01-01T00:01:30+00:00"}}}))
    r = d / "reports"
    (r / "video-trim-20260101t000000.json").write_text('{"old": 1}')
    (r / "video-trim-20260102t000000.json").write_text(json.dumps({
        "file": "Z:\\FSTK Working Folder\\ds9-s01e20\\my master.mkv", "share": "\\\\server\\films\\a b.mkv", "unix": "/media/<user>/EVO SSD/DS9 x",
        "home": "~/FromStunToKill/work/m.mkv", "said": "could not read /home/anna/stack/m.mkv", "by": by, "mtime_ns": 5, "keep": [1, 2],
        "per file": {"/run/media/anna/EVO SSD/DS9 x/P1.tbc": "on anna's disk"}, "path_rewrites": {"/home/anna/a": "b"}}))
    (r / "quality-fixes-ds9-s01e20-20260102t000000.tsv").write_text("frame\tsrc\n9\t-1\n")
    (r / "qc-20260102t000000123456z.md").write_text("Checked `C:\\Users\\anna\\out\\Deep Space 9.mkv`\n")
    (r / "qc-20260102t000000123456z.json").write_text("{}")
    (r / "cadence-sheet.png").write_bytes(b"picture")
    for name, text in (extra or {}).items():
        (r / name).write_text(text)
    return d


def test_a_record_has_the_choices_and_reports_and_no_people_or_folders(tmp_path):
    out = tmp_path / "app" / "episodes" / "DS9" / "S01E20"
    names = records.write_record(_episode(tmp_path), out, names={"anna"}, app="CP340", when="2026-01-02")
    assert names == ["checks.md", "dropout-fixes.tsv", "episode.json", "video-trim.json"]
    everything = "".join(f.read_text(encoding="utf-8") for f in out.iterdir())
    assert not re.search(r"(?i)anna|macbook|<user>|Users|EVO SSD|Working Folder|server|[A-Z]:\\|~/", everything)
    doc = json.loads((out / "episode.json").read_text())
    assert doc["choices"] == {"mode.copies": 5} and doc["measured"]["video.head_trim"] == 1216
    assert doc["measured"]["video.long"] == "see the reports" and doc["app"] == "CP340"
    assert doc["source"]["captures"][0]["files"]["tbc"] == {"name": "P1.tbc", "bytes": 5, "md5": "ab"}
    assert doc["source"]["archive_url"].startswith("https://archive.org/details/DS9")
    assert doc["steps"] == [{"job": "delivery", "step": "qc", "stage": "qc-report", "status": "passed", "seconds": 90}]
    trim = json.loads((out / "video-trim.json").read_text())                 # the newest one
    assert trim == {"file": "my master.mkv", "share": "a b.mkv", "unix": "DS9 x", "home": "m.mkv", "said": "could not read m.mkv", "keep": [1, 2],
                    "per file": {"P1.tbc": "on computer's disk"}}


def test_a_local_copy_writes_to_the_folder_it_is_made_from(tmp_path, monkeypatch):
    from fstk.install import localcopy

    (tmp_path / "pyproject.toml").write_text("")
    monkeypatch.setenv("FSTK_SOURCE_ROOT", str(tmp_path))
    assert localcopy.watched_root() == tmp_path and REAL_ROOT() == tmp_path
    monkeypatch.setenv("FSTK_SOURCE_ROOT", str(tmp_path / "away"))
    assert REAL_ROOT() is None                                      # the shared folder cannot be reached


def test_a_new_run_replaces_the_old_record(tmp_path):
    d, out = _episode(tmp_path), tmp_path / "app" / "S01E20"
    records.write_record(d, out)
    (out / "gone-in-the-new-run.json").write_text("{}")
    (d / "reports/video-trim-20260103t000000.json").write_text('{"keep": 3}')
    records.write_record(d, out)
    assert json.loads((out / "video-trim.json").read_text()) == {"keep": 3} and not (out / "gone-in-the-new-run.json").exists()
    assert [p.name for p in out.parent.iterdir()] == ["S01E20"]


def test_a_record_that_still_names_somebody_is_not_written(tmp_path, monkeypatch):
    monkeypatch.setattr(records, "_clean", lambda doc, _scrub: doc)
    out = tmp_path / "app" / "S01E20"
    with pytest.raises(ValueError, match="names a person or a computer"):
        records.write_record(_episode(tmp_path), out)
    assert not out.exists()


def test_the_records_in_the_repository_are_text_without_people_or_folders():
    files = [f for f in (ROOT / "episodes").rglob("*") if f.is_file()]
    assert {f.suffix for f in files} <= {".json", ".tsv", ".md"}
    for f in files:
        if f.suffix == ".tsv" or f.name == "README.md":
            continue
        text = f.read_text(encoding="utf-8")
        assert not re.search(r"<user>|redacteduser|\b[A-Za-z]:\\|/Users/|/Volumes/|/home/|(?<![/\w])[\w.+-]+@[\w-]+", text), f
