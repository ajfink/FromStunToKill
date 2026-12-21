"""A picture of the LaserDisc sound clock measured against the DVD, so the ``ld-clock`` review has something to look at.

Top: for every stretch the measurement used, how far it sits from the fitted straight line (ms), along the episode.
The LD audio clock is one straight line, so the dots should lie in a flat band around 0. The green band is ±1/4
picture frame and the faint band ±1 frame. Each picture act is shaded, and its mean is drawn as a bar: an act whose
bar sits apart from the others points at the picture match for that act, not the sound. Bottom: how alike the LD
and DVD sound were in each stretch (grey: left out). Pure Pillow, like ``retime_chart``.
"""

from __future__ import annotations

from pathlib import Path

from fstk.media.retime_chart import AMBER, BG, DIM, GREEN, GREY, INK, PANEL, RED, clock

W, H = 1400, 720
LEFT, RIGHT = 92, 28
FRAME_MS = 1000.0 * 1001.0 / 30000.0


def residuals(summary: dict) -> list[dict]:
    """The used stretches: ``{t_s, residual_ms, corr}``, on the master (picture) timeline."""
    slope, icpt = float(summary["slope"]), float(summary["intercept_s"])
    out = []
    for w in summary.get("windows", []):
        if not w.get("used") or w.get("master_centre_s") is None:
            continue
        r = (float(w["master_centre_s"]) - (slope * float(w["wav_centre_s"]) + icpt)) * 1000.0
        out.append({"t_s": float(w["master_centre_s"]), "residual_ms": r, "corr": float(w.get("corr") or 0.0)})
    return out


def act_tone(mean_ms: float) -> str:
    return "good" if abs(mean_ms) <= FRAME_MS / 4 else "warn" if abs(mean_ms) <= FRAME_MS / 2 else "bad"


def render_clock_chart(summary: dict, path, *, title: str = "", span_s: float | None = None) -> Path:
    from PIL import Image, ImageDraw

    pts = residuals(summary)
    left_out = [w for w in summary.get("windows", []) if not w.get("used") and w.get("master_centre_s") is not None]
    acts = summary.get("per_act_residual_ms") or []
    span = max([span_s or 0.0, 1.0] + [p["t_s"] for p in pts] + [float(a.get("end_s", 0)) for a in acts])
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((LEFT, 12), title or "LaserDisc sound clock against the DVD", fill=INK)
    d.text((LEFT, 30), f"rate {float(summary['rate_hz']):.4f} Hz ({float(summary['rate_ppm']):+.1f} ppm "
                       f"±{float(summary['slope_stderr_ppm']):.1f})   start ±{float(summary['intercept_stderr_ms']):.1f} ms"
                       f"   {summary['windows_used']} of {summary['windows_total']} stretches used   spread (MAD) "
                       f"{float(summary['residual_mad_ms']):.1f} ms", fill=INK)
    d.text((LEFT, 48), "Dots: each stretch's distance from the straight-line clock. Green band ±1/4 frame, faint band "
                       "±1 frame. Bars: each picture act's average.", fill=DIM)
    reach = max([FRAME_MS * 1.25] + [min(abs(p["residual_ms"]), FRAME_MS * 4) for p in pts]) * 1.1
    top, bot = (LEFT, 80, W - RIGHT, 480), (LEFT, 530, W - RIGHT, 660)

    def x(t):
        return LEFT + (W - LEFT - RIGHT) * min(max(t / span, 0.0), 1.0)

    def y(v):
        v = max(-reach, min(reach, v))
        return top[1] + (top[3] - top[1]) * (0.5 - v / (2 * reach))

    def yc(c):
        return bot[3] - (bot[3] - bot[1]) * max(0.0, min(1.0, c))

    for box in (top, bot):
        d.rectangle(box, fill=PANEL, outline=(70, 70, 70))
    for i, a in enumerate(acts):                                   # acts, alternately shaded
        if i % 2:
            d.rectangle((x(float(a["start_s"])), top[1] + 1, x(float(a["end_s"])), top[3] - 1), fill=(40, 40, 46))
    d.rectangle((top[0], y(FRAME_MS), top[2], y(-FRAME_MS)), outline=(60, 80, 66))
    d.rectangle((top[0] + 1, y(FRAME_MS / 4), top[2] - 1, y(-FRAME_MS / 4)), fill=(32, 54, 38))
    for v, label in ((FRAME_MS, "+1 frame"), (0.0, "0 ms"), (-FRAME_MS, "-1 frame")):
        d.line((top[0], y(v), top[2], y(v)), fill=(90, 90, 90) if v == 0 else (60, 80, 66))
        d.text((8, y(v) - 6), label, fill=DIM)
    step = 60 if span <= 900 else 300 if span <= 3600 else 600
    for t in range(0, int(span) + 1, step):
        for box in (top, bot):
            d.line((x(t), box[1], x(t), box[3]), fill=(46, 46, 46))
        d.text((x(t) - 12, bot[3] + 6), clock(t), fill=DIM)
    d.text((8, bot[1] - 14), "alike (0-1)", fill=DIM)
    for p in pts:
        cx, cy = x(p["t_s"]), y(p["residual_ms"])
        col = GREEN if abs(p["residual_ms"]) <= FRAME_MS / 4 else AMBER if abs(p["residual_ms"]) <= FRAME_MS else RED
        d.ellipse((cx - 3, cy - 3, cx + 3, cy + 3), fill=col)
        if abs(p["residual_ms"]) > reach:
            d.text((cx + 6, cy - 6), f"{p['residual_ms']:+.0f}", fill=RED)
        c2 = yc(p["corr"])
        d.ellipse((cx - 3, c2 - 3, cx + 3, c2 + 3), fill=GREEN)
    for w in left_out:
        cx = x(float(w["master_centre_s"]))
        d.ellipse((cx - 2, yc(float(w.get("corr") or 0)) - 2, cx + 2, yc(float(w.get("corr") or 0)) + 2), fill=GREY)
    for a in acts:
        mean = float(a["mean_ms"])
        col = {"good": GREEN, "warn": AMBER, "bad": RED}[act_tone(mean)]
        x0, x1 = x(float(a["start_s"])), x(float(a["end_s"]))
        d.line((x0, y(mean), x1, y(mean)), fill=col, width=3)
        d.text((x0 + 4, top[1] + 6), f"act {int(a['act']) + 1}: {mean:+.1f} ms", fill=col)
    d.text((LEFT, H - 22), f"{len(pts)} stretches used, {len(left_out)} left out (sound too unlike to trust).", fill=DIM)
    path = Path(path)
    tmp = path.with_name(path.name + ".part")
    img.save(tmp, format="PNG")
    tmp.replace(path)
    return path
