"""What changes in the finished picture when a few frame fixes change (ADR 0049): pure functions over the scripts.

A file made again for a handful of frame fixes differs from the one before it in those frames and, through the steps
after them, in their nearest neighbors. Everything else is the same picture, so it need not be scanned, written or encoded
again. These functions say which frames those are. Whenever that cannot be said for certain they answer ``None``, and the
whole episode is done as before.
"""
from __future__ import annotations

import ast

from fstk.media.finish import CARDS_BEGIN, CARDS_END, DOTS_BEGIN, DOTS_END
from fstk.media.frame_replace import base_sha
from fstk.media.scenes import frames_of

PATCH_BEGIN, PATCH_END = "# --- frames made again (fstk.media.remake) ---", "# --- end of the frames made again ---"
#: a decision about a frame's spots looks at the two frames on either side; the chroma cleanup averages as far
REACH = 2
#: more frames than this are not "a few": the episode is done again as a whole
ALWAYS_FEW, MOST_FRAMES, MOST_SHARE = 60, 3000, 0.05


def _value(text: str, name: str):
    """The literal a script assigns to ``name``, or None."""
    lines = [line for line in text.splitlines() if line.startswith(f"{name} = ")]
    if len(lines) != 1:
        return None
    try:
        return ast.literal_eval(lines[0].split(" = ", 1)[1])
    except (SyntaxError, ValueError):
        return None


def fixed_frames(chain_text: str) -> tuple[str, frozenset[int]] | None:
    """(sha of the encode script the chain is built on, frames its operator fixes and redrawn scenes replace). A chain without fixes is that
    script itself, or that script behind the fixes' guard line."""
    first = chain_text.split("\n", 1)[0]
    if not first.startswith("# fstk-manualfix-base-sha256:"):
        return base_sha(chain_text), frozenset()
    sha, redrawn = first.split(":", 1)[1].strip(), frames_of(chain_text)
    if redrawn is None:
        return None
    if "\nMANUAL_FIXES = " not in chain_text:
        return (sha, redrawn) if "# --- operator frame fixes: none ---" in chain_text else None
    fixes = _value(chain_text, "MANUAL_FIXES")
    if fixes is None:
        return None
    return sha, redrawn | frozenset(n for a, b, *_ in fixes for n in range(int(a), int(b) + 1))


def few(frames, total: int) -> bool:
    return len(frames) <= max(ALWAYS_FEW, min(MOST_FRAMES, MOST_SHARE * total))


def spread(frames, reach: int, total: int) -> set[int]:
    return {k for n in frames for k in range(max(0, n - reach), min(total, n + reach + 1))}


def ranges(frames) -> list[tuple[int, int]]:
    """Sorted runs (first, last) of consecutive frames."""
    out: list[tuple[int, int]] = []
    for n in sorted(frames):
        if out and n == out[-1][1] + 1:
            out[-1] = (out[-1][0], n)
        else:
            out.append((n, n))
    return out


def patched_source(full: str, patch: str, frames: list[int], chain_sha: str) -> str:
    """The script the finishing builds on: the whole picture written for an earlier file, with the frames that are now
    different taken from ``patch`` (in the order of ``frames``)."""
    return "\n".join([
        f"# fstk-lossless-of-chain-sha256: {chain_sha}",
        "import vapoursynth as vs",
        "core = vs.core",
        f"out = core.bs.VideoSource({full!r})",
        PATCH_BEGIN,
        f"PATCH_FRAMES = {sorted(frames)!r}",
        f"_patch = core.bs.VideoSource({patch!r})",
        "assert _patch.num_frames == len(PATCH_FRAMES), ('frames made again', _patch.num_frames, len(PATCH_FRAMES))",
        "_patch = core.std.AssumeFPS(_patch, fpsnum=out.fps_num, fpsden=out.fps_den)",
        "_total, _parts, _at = out.num_frames, [], 0",
        "for _i, _n in enumerate(PATCH_FRAMES):",
        "    if _n > _at:",
        "        _parts.append(out[_at:_n])",
        "    _parts.append(_patch[_i])",
        "    _at = _n + 1",
        "if _at < _total:",
        "    _parts.append(out[_at:])",
        "out = core.std.Splice(_parts)",
        "assert out.num_frames == _total, ('frames made again changed the frame count', out.num_frames)",
        PATCH_END,
        "out.set_output()", ""])


def patch_file(text: str) -> str | None:
    """The file a script takes frames made again from, when it does."""
    for line in text.splitlines():
        if line.startswith("_patch = core.bs.VideoSource("):
            return str(ast.literal_eval(line[len("_patch = core.bs.VideoSource("):-1]))
    return None


def _block(lines: list[str], begin: str, end: str) -> tuple[list[str], list[str]]:
    """(the lines without the block, the block)."""
    if begin not in lines or end not in lines:
        return lines, []
    a, b = lines.index(begin), lines.index(end)
    return [*lines[:a], *lines[b + 1:]], lines[a:b]


def _split(text: str) -> tuple[list[str], set[int], dict[tuple, None], set[tuple[int, int]], list[str], set[tuple], list[str]] | None:
    """(the lines every finishing of one picture shares, frames from a patch, dropout repairs, (frame, checksum) of the frames
    with dots mended, how they are mended, (first, last, checksum) of the cards, how their letters are laid on)."""
    lines, inside, shared = text.splitlines(), False, []
    lines, mending = _block(lines, DOTS_BEGIN, DOTS_END)
    lines, laying = _block(lines, CARDS_BEGIN, CARDS_END)
    if not any(line.startswith("# fstk-lossless-of-chain-sha256:") for line in lines):
        return None                                     # built on the chain itself: what it reads cannot be compared
    for line in lines:
        if line == PATCH_BEGIN:
            inside = True
        elif line == PATCH_END:
            inside = False
        elif not inside and not line.startswith(("# fstk-finish-base-sha256:", "# fstk-lossless-of-chain-sha256:",
                                                 "DROPOUT_FIXES = ")):
            shared.append(line)
    if inside:
        return None
    patch = _value(text, "PATCH_FRAMES") if PATCH_BEGIN in lines else []
    repairs = _value(text, "DROPOUT_FIXES") if "\nDROPOUT_FIXES = " in text else []
    dots = _value(text, "DOT_FRAMES") if mending else []
    cards = _value(text, "CARD_FRAMES") if laying else []
    if patch is None or repairs is None or dots is None or cards is None:
        return None
    return (shared, set(patch), dict.fromkeys(tuple(r) for r in repairs), {tuple(x) for x in dots},
            [x for x in mending if not x.startswith(("DOT_FRAMES = ", "_dots = "))], {tuple(x) for x in cards},
            [x for x in laying if not x.startswith(("CARD_FRAMES = ", "_cards = "))])


def changed_frames(before: str, now: str, total: int) -> list[int] | None:
    """The frames in which the pictures of two finishing scripts can differ; None when that cannot be told. ``[]``: the same
    picture. Both must read the same whole lossless picture and be alike in everything but frames made again and repairs."""
    a, b = _split(before), _split(now)
    if a is None or b is None or a[0] != b[0] or any(a[k] and b[k] and a[k] != b[k] for k in (4, 6)):
        return None
    made = a[1] | b[1]
    # dots are mended from the frames on either side, and a repair copies from a frame with its dots mended
    made |= {n for n, _crc in a[3] ^ b[3]} | {n for n, _crc in a[3] | b[3] if {n - 1, n + 1} & made}
    differ = made | {r[0] for r in a[2].keys() ^ b[2].keys()}
    differ |= {r[0] for r in (*a[2], *b[2]) if r[0] + r[1] in made}      # a repair that copies from a frame made again
    differ |= {n for first, last, _crc in a[5] ^ b[5] for n in range(first, last + 1)}
    if any("mv.Degrain2" in line for line in b[0]):
        differ = spread(differ, REACH, total)
    return sorted(n for n in differ if 0 <= n < total)


def selection_script(script: str, frames: list[int]) -> str:
    """Only ``frames`` of a script's picture, in order."""
    return "\n".join([
        "import vapoursynth as vs", "core = vs.core", "ns = {}",
        f"exec(compile(open({script!r}, encoding='utf-8').read(), {script!r}, 'exec'), ns)",
        "vs.clear_outputs()",
        f"out = core.std.Splice([ns['out'][a:b + 1] for a, b in {ranges(frames)!r}])",
        "out.set_output()", ""])
