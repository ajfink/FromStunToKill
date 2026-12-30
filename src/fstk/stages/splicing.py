"""An encode of a file made again from the one before it, when only a few frames differ (ADR 0049).

In a lossless FFV1 file every frame is a packet of its own. When the picture differs from an earlier encode in a few known
frames, those are encoded and put between the earlier file's packets, which are copied. The result is accepted only when it
is packet for packet what a whole encode would have to be: every other packet is the earlier file's, the changed ones are
the new frames', the times are the same, and the stream describes itself the same way. Otherwise the whole is encoded.
"""
from __future__ import annotations

import logging
import threading
from fractions import Fraction
from pathlib import Path

from fstk.core.errors import ArtifactError, FstkError
from fstk.core.fsio import atomic_write_bytes, read_json
from fstk.media import remake
from fstk.tools import process

LOG = logging.getLogger("fstk.encode")
#: what two streams must agree on for one to continue the other
SAME = ("codec_name", "profile", "width", "height", "pix_fmt", "sample_aspect_ratio", "display_aspect_ratio", "color_range",
        "color_space", "color_transfer", "color_primaries", "field_order", "level", "r_frame_rate", "extradata_hash")


def made_from(script: Path, out: Path, d: dict) -> dict:
    """What a finished encode is, for a later one: the script, the file and everything that shapes its pictures."""
    from fstk.core.hashing import Fingerprint

    st = Path(out).stat()
    return {"script": str(script), "script_sha256": Fingerprint.of(script).sha256, "file": str(out), "bytes": st.st_size,
            "mtime_ns": st.st_mtime_ns, **_shape(d)}


def _shape(d: dict) -> dict:
    return {"settings": d["settings"]["video"], "chroma": d["chroma"], "frames": int(d["frames"]),
            "convert_470m": bool(d.get("convert_470m")), "locked_dar": d.get("locked_dar"), "capture": d["capture"]}


def basis(report: Path, script: Path, d: dict) -> dict | None:
    """{"file", "frames"}: the earlier encode this one can be made from and the frames that differ; None when it cannot."""
    from fstk.core.hashing import Fingerprint

    if d["settings"]["video"].get("encoder") != "ffv1" or d.get("keyframes"):
        return None
    try:
        was = read_json(report).get("made_from") or {}
        if any(was.get(k) != v for k, v in _shape(d).items()):
            return None
        st = Path(was["file"]).stat()
        if (st.st_size, st.st_mtime_ns) != (was["bytes"], was["mtime_ns"]):
            return None
        old = Path(was["script"])
        if Fingerprint.of(old).sha256 != was["script_sha256"]:
            return None
        frames = remake.changed_frames(old.read_text(encoding="utf-8"), Path(script).read_text(encoding="utf-8"),
                                       int(d["frames"]))
    except (OSError, ValueError, KeyError, TypeError, FstkError):
        return None
    if frames is None or not remake.few(frames, int(d["frames"])):
        return None
    return {"file": was["file"], "frames": frames}


def packets(ff, path: Path, *, cancel=None) -> list[tuple[int, str]]:
    """(time, hash) of every video packet, read by copying."""
    res = process.run([ff.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-i", str(path), "-map", "0:v:0", "-c", "copy",
                       "-f", "framehash", "-hash", "murmur3", "-"], capture_stdout=True, cancel=cancel,
                      log_path=ff._log("packet-list"))
    rows = [line.split(",") for line in (res.stdout or b"").decode("ascii", "replace").splitlines()
            if line and not line.startswith("#")]
    if res.returncode != 0 or not rows or any(len(r) < 6 for r in rows):
        raise ArtifactError(f"the packets of {path.name} could not be read: {res.describe()}")
    return [(int(r[2]), f"{r[4].strip()}:{r[5].strip()}") for r in rows]


def _stream(ff, path: Path) -> dict:
    data = ff._probe_json(["-select_streams", "v:0", "-show_streams", "-show_data_hash", "md5"], path, what="stream")
    raw = data["streams"][0]
    return {k: raw.get(k) for k in SAME}


def splice(ctx, vs, ff, d: dict, plan: dict, common: dict, rate, *, args_for, report) -> dict:
    """Write ``d["tmp"]`` from the earlier encode and the changed frames, and prove it. Raises when it is not proven."""
    old, frames, total = Path(plan["file"]), list(plan["frames"]), int(d["frames"])
    tmp = Path(d["tmp"])
    work = tmp.with_name(tmp.name + ".parts")
    work.mkdir(parents=True, exist_ok=True)
    new, script = work / "changed.mkv", work / "changed.vpy"
    try:
        if frames:
            report(0.02, f"encoding the {len(frames)} changed frame(s)", way="few")
            atomic_write_bytes(script, remake.selection_script(d["script"], frames).encode("utf-8"))
            args = args_for(**{**common, "frames": len(frames), "duration_s": float(len(frames) / rate), "out": str(new)})
            res = vs.encode(script, args, name="encode-changed", cancel=ctx.cancel)
            ctx.check_cancel()
            if res.returncode != 0 or not new.is_file():
                raise ArtifactError(f"the changed frames were not encoded ({res.describe()})")
            a, b = _stream(ff, old), _stream(ff, new)
            if a != b:
                raise ArtifactError("the changed frames' stream differs from the earlier file's: "
                                    + ", ".join(k for k in SAME if a[k] != b[k]))
        listing, at, used = [], 0, 0

        def take(path: Path, first: int, last: int) -> None:
            """Frames first..last of a file; the cut times lie half a frame before and after."""
            name = str(path).replace("\\", "/").replace("'", "'\\''")
            listing.append(f"file '{name}'\ninpoint {max(0.0, float((2 * first - 1) / (2 * rate))):.6f}\n"
                           f"outpoint {float((2 * last + 1) / (2 * rate)):.6f}\n")

        for lo, hi in remake.ranges(frames):
            if lo > at:
                take(old, at, lo - 1)
            take(new, used, used + hi - lo)
            used += hi - lo + 1
            at = hi + 1
        if at < total:
            take(old, at, total - 1)
        (work / "parts.txt").write_text("ffconcat version 1.0\n" + "".join(listing), encoding="utf-8")
        report(0.08, f"copying the other {total - len(frames)} frames from the earlier file")
        step = f"N*{rate.denominator}/({rate.numerator}*TB)"
        aspect = ["-aspect", common["aspect"]]
        # a part may begin at the nearest point its file can be entered at, a few frames early: a packet that is not later
        # than the one before it was already taken and is dropped (0: that one's time, 1: there was one)
        room = f"{float(Fraction(2, 5) / rate):.6f}/tb"
        early = f"noise=drop='if(ld(1)*lt(pts,ld(0)+{room}),1,0*st(1,1)*st(0,pts))'"
        res = ff.run(["-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(work / "parts.txt"), "-map", "0:v:0",
                      "-c", "copy", *aspect, *_title(args_for(**common)),
                      "-bsf:v", f"{early},setts=pts=round({step}):dts=round({step}):duration=round({rate.denominator}/({rate.numerator}*TB))",
                      str(tmp)], name="encode-splice", cancel=ctx.cancel)
        ctx.check_cancel()
        if res.returncode != 0 or not tmp.is_file():
            raise ArtifactError(f"the frames could not be put together ({res.describe()})")
        report(0.5, "comparing every frame of the new file with the earlier one")
        lists: dict[str, object] = {}

        def read(key: str, path: Path) -> None:
            try:
                lists[key] = packets(ff, path, cancel=ctx.cancel)
            except Exception as exc:
                lists[key] = exc

        jobs = [threading.Thread(target=read, args=x, name=f"packets-{x[0]}") for x in
                (("old", old), ("now", tmp), *((("new", new),) if frames else ()))]
        for j in jobs:
            j.start()
        for j in jobs:
            j.join()
        ctx.check_cancel()
        for got in lists.values():
            if isinstance(got, Exception):
                raise got
        problems = compare(lists["old"], lists["now"], lists.get("new") or [], frames, total)
        a, b = _stream(ff, old), _stream(ff, tmp)
        problems += [f"{k} is {b[k]!r}, was {a[k]!r}" for k in SAME if a[k] != b[k]]
        if problems:
            raise ArtifactError("; ".join(problems[:4]))
        checked = None
        if frames:
            report(0.9, "decoding the changed frames and comparing them with the chain")
            decode = ff.null_decode(new, cancel=ctx.cancel)
            if decode.errors or decode.frames != len(frames):
                raise ArtifactError(f"the changed frames do not decode cleanly ({decode.frames} of {len(frames)}, "
                                    f"{decode.errors[:2]})")
            from .encode import encode_fidelity

            checked = encode_fidelity(vs, ff, script, new, len(frames), cancel=ctx.cancel,
                                      convert_470m=bool(d.get("convert_470m")))
            if checked.issues:
                raise ArtifactError("; ".join(checked.issues[:2]))
        return {"from": old.name, "frames": frames, "copied": total - len(frames), "fidelity": checked}
    finally:
        import shutil

        shutil.rmtree(work, ignore_errors=True)


def _title(args: list[str]) -> list[str]:
    """The stream title of a whole encode, which copying does not carry over."""
    return [x for i, a in enumerate(args) if a == "-metadata:s:v:0" for x in (a, args[i + 1])]


def compare(old: list, now: list, new: list, frames: list[int], total: int) -> list[str]:
    """Why the spliced file is not what it must be, from the (time, hash) of every packet."""
    if len(old) != total or len(now) != total or len(new) != len(frames):
        return [f"{len(now)} frames put together from {len(old)} and {len(new)}; expected {total}"]
    issues = []
    late = [i for i, (a, b) in enumerate(zip(old, now, strict=True)) if a[0] != b[0]]
    if late:
        issues.append(f"{len(late)} frame(s) have another time, first {late[0]}")
    place = {n: i for i, n in enumerate(frames)}
    wrong = [i for i, row in enumerate(now) if row[1] != (new[place[i]][1] if i in place else old[i][1])]
    if wrong:
        issues.append(f"{len(wrong)} frame(s) are not the ones that were copied, first {wrong[0]}")
    return issues
