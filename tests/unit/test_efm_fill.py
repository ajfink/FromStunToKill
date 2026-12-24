"""Silenced places in one capture's digital sound filled from other captures of the same disc (ADR 0029)."""
from __future__ import annotations

import wave

import numpy as np
import pytest

from fstk.media import efm_fill as F

N = 400_000


@pytest.fixture(autouse=True)
def small_blocks(monkeypatch):
    monkeypatch.setattr(F, "BLOCK", 1 << 16)                 # so places fall across block edges too


def disc(seed=1, n=N):
    rng = np.random.default_rng(seed)
    walk = np.cumsum(rng.normal(0, 120, (n, 2)), axis=0)
    walk -= np.linspace(0, 1, n)[:, None] * walk[-1]
    return (np.clip(walk * 0.05, -9000, 9000) + rng.normal(0, 800, (n, 2))).astype("<i2")


def save(path, samples):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(44100)
        w.writeframes(np.asarray(samples, "<i2").tobytes())
    return path


def muted(sound, *places):
    out = sound.copy()
    for start, length in places:
        out[start:start + length] = 0
        out[start - 6:start:2] += 40                         # the decoder's own guesses beside the silence
    return out


def read(path):
    return np.array(F.open_sound(path))


def test_silence_is_replaced_by_the_same_samples_from_other_captures(tmp_path):
    whole = disc()
    a = save(tmp_path / "A.wav", muted(whole, (F.BLOCK - 500, 1030), (300_000, 1030)))
    b = save(tmp_path / "B.wav", muted(whole, (120_000, 1030))[1472:])                     # starts one frame later
    c = save(tmp_path / "C.wav", np.vstack([disc(9, 700), whole]))                          # starts earlier
    before = a.read_bytes()
    doc = F.fill(("A", a), [("B", b, -1470), ("C", c, 690)], tmp_path / "out.wav")
    assert doc["written"] and doc["compared_with"] == {"B": -1472, "C": 700} and doc["left"] == []
    assert np.array_equal(read(tmp_path / "out.wav"), whole)
    assert a.read_bytes() == before                                                        # the decode is untouched
    assert len(doc["filled"]) == 2 and all(p["agreed"] for p in doc["filled"])             # B's own damage is no place
    assert abs(doc["filled"][1]["time_s"] - 300_000 / 44100) < 0.01
    assert [p.name for p in tmp_path.glob("*.tmp*")] == []


def test_one_other_capture_is_enough_for_silence_but_not_to_overrule_sound(tmp_path):
    whole = disc()
    heard = muted(whole, (200_000, 1030))
    heard[90_000:90_004] += 500                              # the two disagree here and neither is silent
    a = save(tmp_path / "A.wav", heard)
    doc = F.fill(("A", a), [("B", save(tmp_path / "B.wav", whole), 0)], tmp_path / "out.wav")
    got = read(tmp_path / "out.wav")
    assert np.array_equal(got[200_000:201_030], whole[200_000:201_030])
    assert np.array_equal(got[90_000:90_004], heard[90_000:90_004]) and len(doc["filled"]) == 1
    assert doc["filled"][0]["agreed"] is False


def test_what_is_silent_in_every_capture_stays_silent_with_soft_edges(tmp_path):
    whole = disc()
    hole = (200_000, 1030)
    a, b = (save(tmp_path / f"{x}.wav", muted(whole, hole)) for x in "AB")
    doc = F.fill(("A", a), [("B", b, 0)], tmp_path / "out.wav")
    got = read(tmp_path / "out.wav")
    assert doc["filled"] == [] and len(doc["left"]) == 1 and doc["left"][0]["edges_faded"]
    assert doc["left"][0]["ms"] == pytest.approx(23.4, abs=0.1)
    assert (got[200_000:201_030] == 0).all() and abs(int(got[199_999, 0])) <= 2 and abs(int(got[201_030, 0])) <= 2
    source = read(a)
    assert np.array_equal(got[:199_900], source[:199_900]) and np.array_equal(got[201_100:], source[201_100:])


def test_short_silence_is_left_for_the_prediction_and_a_clean_sound_needs_no_new_file(tmp_path):
    whole = disc()
    a = save(tmp_path / "A.wav", muted(whole, (200_000, 200)))                              # 4.5 ms
    doc = F.fill(("A", a), [], tmp_path / "out.wav")
    assert not doc["written"] and not (tmp_path / "out.wav").exists() and len(doc["left"]) == 1
    clean = save(tmp_path / "C.wav", whole)
    doc = F.fill(("C", clean), [("A", a, 0)], tmp_path / "out.wav")
    assert not doc["written"] and doc["filled"] == [] and doc["left"] == []


def test_different_sound_has_no_say(tmp_path):
    """Another language's pressing, or another side: nothing is taken from it."""
    whole = disc()
    a = save(tmp_path / "A.wav", muted(whole, (200_000, 1030)))
    doc = F.fill(("A", a), [("P", save(tmp_path / "P.wav", disc(5)), 0)], tmp_path / "out.wav")
    assert "P" in doc["not_comparable"] and doc["filled"] == [] and len(doc["left"]) == 1
    half = whole.copy()
    half[150_000:] = disc(6)[150_000:]                       # the same at first, then something else
    doc = F.fill(("A", a), [("H", save(tmp_path / "H.wav", half), 0)], tmp_path / "out.wav")
    assert doc["filled"] == [] and len(doc["left"]) == 1


def test_real_silence_in_the_program_is_not_a_place(tmp_path):
    whole = disc()
    whole[100_000:140_000] = 0
    a, b = (save(tmp_path / f"{x}.wav", whole) for x in "AB")
    doc = F.fill(("A", a), [("B", b, 0)], tmp_path / "out.wav")
    assert not doc["filled"]


def test_stopping_leaves_no_file(tmp_path):
    import threading

    stop = threading.Event()
    stop.set()
    a = save(tmp_path / "A.wav", disc())
    assert F.fill(("A", a), [], tmp_path / "out.wav", cancel=stop) == {}
    assert sorted(p.name for p in tmp_path.iterdir()) == ["A.wav"]
