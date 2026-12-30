"""Letters of credits and titles from their whole card (ADR 0052): what is a card, which frames, and what is left alone."""
from __future__ import annotations

from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from fstk.quality import cards

W, H, FIRST, LAST = 480, 200, 60, 109


def _scene(n: int, shift: float = 1.0, seed: int = 3) -> np.ndarray:
    b = cv2.GaussianBlur(np.random.default_rng(seed).normal(0, 1, (H, W + 400)).astype(np.float32), (0, 0), 9)
    x = int(n * shift)
    y = 60 + 14 * b[:, x:x + W] / b.std()
    return (y + np.random.default_rng(1000 + n).normal(0, 1.5, (H, W))).astype(np.float32)


def _ink(text: str = "MARVIN RUSH", soft: float = 0.6) -> np.ndarray:
    a = np.zeros((H, W), np.uint8)
    x = 40
    for c in text:                                     # apart from each other, as credits are set
        cv2.putText(a, c, (x, 120), cv2.FONT_HERSHEY_DUPLEX, 1.1, 255, 4, cv2.LINE_AA)
        x += cv2.getTextSize(c, cv2.FONT_HERSHEY_DUPLEX, 1.1, 4)[0][0] + 5
    return cv2.GaussianBlur(a.astype(np.float32) / 255, (0, 0), soft)


INK = _ink()


def _dotted(y: np.ndarray, n: int) -> np.ndarray:
    out, hit = y.copy(), (INK > .8) & (np.random.default_rng(n).random(INK.shape) < .3)
    hit[n % 2::2] = False
    out[hit] = 40
    return out


def _clip(show, count: int = 170, ink: np.ndarray = INK, damage=lambda y, n: y, scene=_scene) -> list:
    out = []
    for n in range(count):
        k = show(n) * ink
        y = damage(scene(n) * (1 - k) + 200 * k, n) if show(n) else scene(n)
        half = cv2.resize(k, (W // 2, H), interpolation=cv2.INTER_AREA)
        out.append(SimpleNamespace(y=np.clip(y, 0, 255), u=128 + 20 * half, v=128 - 15 * half))
    return out


def _run(clip: list) -> cards.Collector:
    f = cards.Finder()
    for n, p in enumerate(clip):
        f.take(n, p.y)
    c = cards.Collector(f.places, len(clip), (H, W))
    want = c.wanted()
    for n, p in enumerate(clip):
        if n in want:
            c.take(n, p)
    return c


def _on(n: int) -> float:
    return float(FIRST <= n <= LAST)


def test_a_card_is_found_with_its_exact_frames_and_its_letters_are_clean():
    clip = _clip(_on, damage=lambda y, n: _dotted(y, n) if n % 3 else y)
    got = _run(clip)
    assert [(c.first, c.last) for c in got.cards] == [(FIRST, LAST)]
    card = got.cards[0]
    solid = INK > .97
    assert card.letters[solid].mean() > .97 and card.letters[INK < .05].mean() < .001
    three, n = cards.pictures(card, 10, (H, W // 2)), 70
    y, u, _v = (a / 4 for a in cards.laid_on(cards.kept(clip[n]), three, 10))
    was, clean = clip[n].y, _scene(n) * (1 - INK) + 200 * INK
    hit = np.abs(was - clean) > 40
    assert hit.sum() > 200 and np.abs(y - clean)[hit].mean() < 4 < 100 < np.abs(was - clean)[hit].mean()
    assert np.abs(u - clip[n].u).max() < 6
    far = cv2.dilate((INK > .02).astype(np.uint8), np.ones((9, 61), np.uint8)) == 0
    assert np.abs(y - was)[far].max() <= .13                         # the moving picture stays the frame's own


def test_a_card_that_fades_is_used_only_where_it_is_whole():
    got = _run(_clip(lambda n: float(np.clip(min(n - 50, 125 - n) / 12, 0, 1))))
    assert len(got.cards) == 1
    c = got.cards[0]
    assert 60 <= c.first <= 62 and 113 <= c.last <= 115


def test_one_card_after_another_at_the_same_place():
    other = _ink("RICHARD LEE")
    a, b = _clip(_on), _clip(lambda n: float(LAST < n <= 155), ink=other)
    got = _run([*a[:LAST + 1], *b[LAST + 1:]])
    assert [(c.first, c.last) for c in got.cards] == [(FIRST, LAST), (LAST + 1, 155)]


def test_letters_that_stay_while_the_scene_changes_are_a_card_too():
    scene = lambda n: _scene(n, seed=3 if n < 85 else 5) + (0 if n < 85 else 45)           # noqa: E731
    got = _run(_clip(lambda _n: 1.0, scene=scene))
    assert len(got.cards) == 1 and got.cards[0].last - got.cards[0].first > 100


@pytest.mark.parametrize("what", ["a sign in the scene", "a screen that is filmed", "lights in a row", "a camera that comes to rest", "a short flash"])
def test_what_is_in_the_scene_is_left_alone(what):
    if what == "a sign in the scene":                                # there while the shot lasts, gone with it
        clip = _clip(_on, scene=lambda n: _scene(n, shift=0, seed=5 if _on(n) else 3) + 40 * _on(n))
    elif what == "a screen that is filmed":                          # comes by itself, but soft as film is
        clip = _clip(_on, ink=_ink(soft=2.6) * 1.0, scene=lambda n: _scene(n, shift=0))
    elif what == "lights in a row":
        ink = np.zeros((H, W), np.float32)
        for k in range(12):
            cv2.circle(ink, (60 + 24 * k, 100), 7, 1.0, -1)
        clip = _clip(_on, ink=ink)
    elif what == "a camera that comes to rest":
        sign = np.pad(INK, ((0, 0), (0, 60)))[:, :W]
        clip = [SimpleNamespace(y=_scene(n, shift=0) * (1 - k) + 200 * k, u=np.full((H, W // 2), 128.), v=np.full((H, W // 2), 128.))
                for n in range(170) for k in (np.roll(sign, max(0, 60 - n) // 2, 1),)]
    else:
        clip = _clip(lambda n: float(60 <= n <= 78))
    assert _run(clip).cards == []


def test_a_scan_taken_up_again_finds_the_same_card():
    clip = _clip(_on)
    f = cards.Finder()
    for n in range(100):
        f.take(n, clip[n].y)
    g = cards.Finder()
    g.places = f.places
    for n in range(20, len(clip)):
        g.take(n, clip[n].y)
    c = cards.Collector(g.places, len(clip), (H, W))
    want = c.wanted()
    for n in sorted(want):
        c.take(n, clip[n])
    assert [(k.first, k.last) for k in c.cards] == [(FIRST, LAST)]


def test_letters_that_every_card_has_there_and_strokes_that_are_mostly_damaged_are_cleaned_too():
    """S01E17's credits (2026-12-29): H, M and J went on flickering among clean letters."""
    def hurt(y, n):
        out = _dotted(y, n)
        if n % 9 < 5:                                                # the first letter's left stroke, in more than half of the frames
            out[96:122:2, 40:50] = np.where(INK[96:122:2, 40:50] > .5, 60, out[96:122:2, 40:50])
        return out
    before, after = (np.maximum(_ink("M"), np.roll(_ink(x), -55, axis=0)) for x in ("LEE WILSON", "TOM COLEMAN"))
    a = _clip(lambda n: float(12 <= n < FIRST), ink=before)
    b, c = _clip(_on, damage=hurt), _clip(lambda n: float(LAST < n <= 157), ink=after)
    got = _run([*a[:FIRST], *b[FIRST:LAST + 1], *c[LAST + 1:]])
    card = next(x for x in got.cards if x.first == FIRST)
    assert card.letters[INK > .97].mean() > .97
    three = cards.pictures(card, 10, (H, W // 2))
    lumas = np.stack([cards.laid_on(cards.kept(b[n]), three, 10)[0] / 4 for n in range(FIRST, LAST + 1)])
    assert np.abs(lumas - np.median(lumas, axis=0))[:, INK > .97].max() < 6          # nothing flickers in them


def test_what_holds_still_in_the_scene_far_from_the_letters_is_no_letter():
    """S01E15, "Michael Bofshever": pieces of a face and of a wall were taken for letters."""
    def scene(n):
        y = _scene(n, seed=3 if n < FIRST else 5)
        if FIRST <= n <= LAST:                                       # a shot with something bright and sharp that holds still
            for x, w in ((250, 9), (266, 14), (288, 10), (306, 15), (330, 9)):     # in a row, as letters are
                y[2:14, x:x + w] = 150
        return y
    got = _run(_clip(_on, scene=scene))
    assert len(got.cards) == 1
    c = got.cards[0]
    assert not c.letters[:40].any() and c.letters[INK > .97].mean() > .97
