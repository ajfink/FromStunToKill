"""A 5.1 that is silent where the LaserDisc is not: found when it is made, and in files finished before (CP311)."""
from __future__ import annotations

import shutil
import subprocess
import threading
import wave
from pathlib import Path

import numpy as np
import pytest

from fstk.media.retime_map import Piece
from fstk.media.retime_render import RATE, SourceEndedEarly, render_51
from fstk.media.silence import silent_stretches
from fstk.quality import soundcheck

SR = 8000
needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs FFmpeg")


def noise(seconds: float, level: float = 3000.0, sr: int = SR) -> np.ndarray:
    return (np.random.default_rng(1).standard_normal(round(seconds * sr)) * level).clip(-32768, 32767).astype("<i2")


def test_a_track_cut_off_is_silent_from_there():
    ld = noise(60)
    assert silent_stretches(ld, ld, SR) == []
    cut = ld.copy()
    cut[30 * SR:] = 0
    assert silent_stretches(ld, cut, SR) == [(30.0, 60.0)]
    assert silent_stretches(ld, ld[:30 * SR], SR) == [(30.0, 60.0)], "shorter counts the same"


def test_silence_on_both_and_short_or_quiet_passages_are_no_fault():
    ld = noise(60)
    quiet = ld.copy()
    ld[20 * SR:40 * SR] = 0
    quiet[20 * SR:40 * SR] = 0
    assert silent_stretches(ld, quiet, SR) == []
    short = noise(60)
    short[10 * SR:11 * SR] = 0
    assert silent_stretches(noise(60), short, SR) == []
    soft = (noise(60) / 200).astype("<i2")              # a quiet scene still has something in it
    assert silent_stretches(noise(60), soft, SR) == []


def _wav(path: Path, seconds: float, channels: int) -> Path:
    x = noise(seconds, sr=RATE)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(np.repeat(x[:, None], channels, axis=1).astype("<i2").tobytes())
    return path


@needs_ffmpeg
@pytest.mark.media
@pytest.mark.parametrize("dvd_s, whole", [(12.0, True), (11.8, True), (6.0, False)])
def test_a_dvd_that_ends_early_stops_the_render(tmp_path, dvd_s, whole):
    """Half a DVD used to give a full-length 5.1 whose second half was silent."""
    pieces = [Piece("dvd", 0.0, 12.0, 0.0, 12.0)]
    dvd, ld, out = _wav(tmp_path / "dvd.wav", dvd_s, 6), _wav(tmp_path / "ld.wav", 12, 2), tmp_path / "out.flac"
    kw = dict(total_s=12.0, dvd=dvd, dvd_selector="0:a:0", layout="5.1", ld_synced=ld, out=out, use_soxr=False,
              log_dir=tmp_path)
    if whole:
        render_51(pieces, **kw)
        assert out.is_file()
    else:
        with pytest.raises(SourceEndedEarly, match=r"only up to 0:06\.\d\d"):
            render_51(pieces, **kw)
        assert not list(tmp_path.glob("out*")), "nothing half-made is left"


def _finished(tmp_path: Path, name: str, silent_from: float | None) -> Path:
    ld, dvd = _wav(tmp_path / "a.wav", 40, 2), _wav(tmp_path / "b.wav", silent_from or 40, 6)
    out = tmp_path / "out" / "DS9" / name
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(ld), "-i", str(dvd), "-map", "0:a", "-map", "1:a",
                    "-filter:a:1", "apad=whole_dur=40", "-c:a", "flac", str(out)], check=True)
    return out


@needs_ffmpeg
@pytest.mark.media
def test_finished_files_are_found_and_checked(tmp_path):
    from fstk.tools.ffmpeg import FFmpeg

    good, bad = (_finished(tmp_path, n, s) for n, s in (("Deep Space 9 - S01E01 - Good - LD.mkv", None),
                                                        ("Deep Space 9 - S01E02 - Bad - LD-r2.mkv", 25.0)))
    (good.parent / "Some other film.mkv").write_bytes(b"x")
    broken = good.parent / "Deep Space 9 - S01E03 - Broken - LD.mkv"
    broken.write_bytes(b"not a video")
    assert soundcheck.finished_files([tmp_path / "out", tmp_path / "nowhere"]) == [good, bad, broken]
    before = bad.read_bytes()
    ff = FFmpeg("ffmpeg", "ffprobe")
    assert soundcheck.check_file(ff, good).status == soundcheck.OK
    res = soundcheck.check_file(ff, bad)
    assert res.status == soundcheck.SILENT and res.stretches[0][0] in (25.0, 25.5) and res.stretches[0][1] == 40.0
    assert soundcheck.check_file(ff, broken).status == soundcheck.FAILED
    assert bad.read_bytes() == before


@pytest.mark.gui
def test_the_window_lists_checks_and_names_the_bad_ones(qtbot, tmp_path):
    pytest.importorskip("PySide6")
    from fstk.ui.soundcheck_view import SoundCheckDialog

    files = [tmp_path / f"E{i} - LD.mkv" for i in range(3)]
    status = {files[0]: (soundcheck.OK, []), files[1]: (soundcheck.SILENT, [(60.0, 90.0)]), files[2]: (soundcheck.OK, [])}
    main = threading.get_ident()

    def check(path, cancel):
        assert threading.get_ident() != main
        s, st = status[path]
        return soundcheck.SoundCheck(path, s, stretches=st)

    dlg = SoundCheckDialog(lambda: files, check)
    qtbot.addWidget(dlg)
    qtbot.waitUntil(lambda: dlg.table.rowCount() == 3)
    assert dlg.start_button.isEnabled() and not dlg.stop_button.isEnabled()
    dlg.start()
    qtbot.waitUntil(lambda: len(dlg.results) == 3 and not dlg.stop_button.isEnabled())
    assert "silent" in dlg.table.item(1, 1).text() and "1 with silence" in dlg.status.text()
    assert not dlg.start_button.isEnabled(), "nothing is left to check"


@pytest.mark.gui
def test_closing_the_window_stops_the_check(qtbot, tmp_path):
    pytest.importorskip("PySide6")
    from fstk.ui.soundcheck_view import SoundCheckDialog

    seen = threading.Event()

    def check(path, cancel):
        assert cancel.wait(10)
        seen.set()
        raise RuntimeError("canceled")

    dlg = SoundCheckDialog(lambda: [tmp_path / "A - LD.mkv"], check)
    qtbot.waitUntil(lambda: dlg.table.rowCount() == 1)
    dlg.start()
    dlg.close()
    assert seen.wait(5)
    dlg.thread_.join(5)
    qtbot.waitUntil(lambda: not dlg.stop_button.isEnabled())
    assert dlg.start_button.isEnabled() and dlg.table.item(0, 1).text() == "Not checked yet"
