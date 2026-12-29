"""Episode records (ADR 0053) from debug bundles of finished episodes: for each episode the newest bundle whose delivery passed.

    python tools/records_from_bundles.py OUT_FOLDER BUNDLE.zip [BUNDLE.zip ...]
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
import zipfile
from pathlib import Path

from fstk.workspace.records import write_record


def main(out: str, *bundles: str) -> int:
    best: dict[str, tuple[str, str, str]] = {}
    for b in bundles:
        with zipfile.ZipFile(b) as z:
            names = z.namelist()
            build = json.loads(z.read("build.json"))["running"] if "build.json" in names else {}
            for m in (n for n in names if re.fullmatch(r"episodes/[^/]+/manifest/manifest\.json", n)):
                ep = m.split("/")[1]
                states = sorted(n for n in names if n.startswith(f"episodes/{ep}/plans/delivery-") and n.endswith("/state.json"))
                steps = json.loads(z.read(states[-1]))["steps"].values() if states else []
                if not any(s.get("stage") == "qc-report" for s in steps) or any(s.get("status") != "passed" for s in steps):
                    continue
                done = max(s.get("finished_utc") or "" for s in steps)
                if done > best.get(ep, ("",))[0]:
                    best[ep] = (done, b, build.get("checkpoint") or "")
    for ep, (done, b, app) in sorted(best.items()):
        series, code = ep.rsplit("-", 1)
        with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(b) as z:
            for n in z.namelist():
                if n.startswith(f"episodes/{ep}/") and ".." not in n and not n.endswith("/") and "/logs/" not in n:
                    path = Path(tmp) / n
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(z.read(n))
            computer = re.sub(r"^fstk-debug-|-CP\d+.*$", "", Path(b).name)
            files = write_record(Path(tmp) / "episodes" / ep, Path(out) / series / code, names={computer}, app=app, when=done)
        print(ep, app, len(files), "files")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
