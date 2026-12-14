"""ld-decode's own measurements of each capture, for the episode report (CP217)."""
from __future__ import annotations

import json

from fstk.quality import sidecar


def _sidecar(path, fields):
    path.write_text(json.dumps({"videoParameters": {"activeVideoStart": 134, "activeVideoEnd": 894,
                                                    "firstActiveFieldLine": 20, "lastActiveFieldLine": 259},
                                "fields": fields}))


def test_a_sidecar_gives_its_signal_to_noise_and_the_dropouts_a_viewer_can_see(tmp_path):
    fields = [{"vitsMetrics": {"wSNR": 36.0 + i % 3, "bPSNR": 39.0}} for i in range(10)]
    fields[2]["dropOuts"] = {"startx": [200, 10, 880], "endx": [240, 60, 900], "fieldLine": [100, 100, 30]}
    fields[5]["dropOuts"] = {"startx": [300], "endx": [310], "fieldLine": [5]}             # a VBI line
    _sidecar(tmp_path / "L1.tbc.json", fields)
    s = sidecar.summarize(tmp_path / "L1.tbc.json", "L1")
    assert s["fields"] == 10 and s["white_snr_db"]["median"] == 37.0 and s["black_psnr_db"]["median"] == 39.0
    d = s["dropouts"]
    assert (d["count"], d["in_picture"], d["fields_with"]) == (4, 2, 2)     # off the left edge and the VBI: not seen
    assert d["in_picture_samples"] == 40 + 14 and d["longest_samples"] == 50


def test_the_summaries_are_kept_and_survive_a_freed_download_folder(tmp_path, monkeypatch):
    path = tmp_path / "L1.tbc.json"
    _sidecar(path, [{"vitsMetrics": {"wSNR": 38.0}}])
    reports = tmp_path / "reports"
    reports.mkdir()
    first = sidecar.collect({"L1": path}, reports)
    assert first["L1"]["white_snr_db"]["median"] == 38.0
    monkeypatch.setattr(sidecar, "summarize", lambda *a: (_ for _ in ()).throw(AssertionError("read again")))
    assert sidecar.collect({"L1": path}, reports)["L1"]["white_snr_db"]["median"] == 38.0   # unchanged: cached
    path.unlink()
    assert sidecar.collect({"L1": path}, reports)["L1"]["white_snr_db"]["median"] == 38.0   # gone: still known
