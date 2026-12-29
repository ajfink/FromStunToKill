"""Which moments of a video-shot scene are drawn, how they are laid over the chain, and where the real picture is kept."""
from __future__ import annotations

import cv2
import numpy as np
import pytest

from fstk.core.errors import ArtifactError
from fstk.media import remake, scenes
from fstk.media.frame_replace import base_sha

BASE = "import vapoursynth as vs\ncore = vs.core\nout = core.bs.VideoSource('m.mkv')\nout.set_output()\n"


@pytest.mark.parametrize("head", [0, 1, 2, 3, 7])
def test_every_output_frame_shows_its_own_moment(head):
    for first in range(100, 105):
        got = scenes.slots(scenes.Scene(first, first + 41), head, 1000)
        assert [i + share for _n, i, share in got] == [(n + head) * 1.25 for n, _i, _s in got]
        assert [n for n, _i, _s in got] == list(range(got[0][0], got[-1][0] + 1))
        assert got[0][1] >= first and all(i + (share > 0) <= first + 41 for _n, i, share in got)
        assert (got[0][0] - 1 + head) * 1.25 < first and (got[-1][0] + 1 + head) * 1.25 > first + 41      # none left out
        fields = scenes.slots(scenes.Scene(first, first + 41, "60i"), head, 1000)
        assert [(i + share) / 2 for _n, i, share in fields] == [(n + head) * 1.25 for n, _i, _s in fields]


def test_a_scene_at_the_ends_of_the_episode_is_cut_with_them():
    assert scenes.output_range(scenes.Scene(0, 99), 40, 1000) == (0, 39)
    assert scenes.output_range(scenes.Scene(0, 40), 40, 1000) is None
    assert scenes.output_range(scenes.Scene(1200, 1400), 0, 1000) == (960, 999)
    with pytest.raises(ValueError):
        scenes.Scene.from_dict({"first": 5, "last": 4})


def test_the_frames_of_a_scene_are_read_back_from_the_script():
    part = {"drawn": "d.mkv", "real": "r.mkv", "order": [(10, "r", 0), (11, "d", 0), (12, "d", 1)]}
    text = scenes.layer(BASE, [part])
    compile(text, "x", "exec")
    assert text.count("out.set_output()") == 1 and scenes.frames_of(text) == {10, 11, 12} and scenes.frames_of(BASE) == frozenset()
    assert scenes.layer(BASE, []) == BASE
    head = f"# fstk-manualfix-base-sha256: {base_sha(BASE)}\n"
    assert remake.fixed_frames(head + text + "\n# --- operator frame fixes: none ---\n") == (base_sha(BASE), frozenset({10, 11, 12}))
    assert remake.fixed_frames(head + text.replace("[(10, 12)]", "?") + "\n# --- operator frame fixes: none ---\n") is None
    with pytest.raises(ArtifactError, match="share a frame"):
        scenes.layer(BASE, [part, part])


def _rgb(gray: np.ndarray) -> np.ndarray:
    return np.repeat(np.clip(gray * 257, 0, 65535).astype(np.uint16)[..., None], 3, 2)


def test_a_smear_is_replaced_and_movement_is_left_alone():
    rng = np.random.default_rng(1)
    big = cv2.GaussianBlur(rng.normal(0, 1, (240, 420)).astype(np.float32), (0, 0), 3)
    big = 90 + 40 * big / big.std()
    a, d, b = (big[:, x:x + 320].copy() for x in (0, 4, 8))
    same, part = scenes.guard(_rgb(d), _rgb(a), _rgb(b), .5)
    assert part == 0 and np.array_equal(same, _rgb(d))                          # it only moved: every piece is found again
    # a screen changes its text from one picture to the next; what is drawn between is neither
    a, d, b = (big[:, :320].copy() for _ in range(3))
    for p, word in ((a, "SHIELDS"), (b, "WARP 47")):
        p[80:160, 60:260] = 20
        ink = cv2.putText(np.zeros(p.shape, np.uint8), word, (66, 135), cv2.FONT_HERSHEY_SIMPLEX, 1.3, 255, 5)
        p[ink > 127] = 220
    d[80:160, 60:260] = cv2.GaussianBlur((a + b)[80:160, 60:260] / 2, (0, 0), 4)
    for share, real in ((.25, a), (.75, b)):
        got, part = scenes.guard(_rgb(d), _rgb(a), _rgb(b), share)
        text = (slice(95, 145), slice(75, 200))
        assert .05 < part < .5
        assert np.abs(got[text].astype(int) - _rgb(real)[text]).mean() / 257 < 2 < np.abs(d[text] - real[text]).mean()
        assert np.array_equal(got[200:, :], _rgb(d)[200:, :])                   # far from it nothing changes
