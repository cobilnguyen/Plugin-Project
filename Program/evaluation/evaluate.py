"""Measure the drop detector against every set you have reviewed.

    .venv/bin/python Program/evaluation/evaluate.py                     # current settings
    .venv/bin/python Program/evaluation/evaluate.py --settings my.json  # try changed settings
    .venv/bin/python Program/evaluation/evaluate.py --explain           # why each missed drop was missed

Sets are listed in evaluation/sets.json. Each one pairs a video with a reviewed
drops.csv in evaluation/sets/: yes is a real drop, no is a false one, and rows you
added by hand are drops the detector missed. Unreviewed rows are ignored. A set may
also name its audio ("audio": "1:L" or a file, as for --audio), its kind of sound
("kind": room, line or mixed; default room) and an "offset" for a separate file.
Results are reported for each kind of sound, since each kind has its own settings.
Add a set with drop_finder.py <video> --add-to-evaluation, or the review page button.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import audio  # noqa: E402
import detectors  # noqa: E402
import drop_finder as df  # noqa: E402

TOLERANCE = 2.0  # seconds; hand-marked times are about a reaction time late


def score(drops, rows):
    """Match each detected drop to the nearest reviewed row within the tolerance."""
    labelled = [(df.seconds_of(r["time"]), r["accept"]) for r in rows if r["accept"] in ("yes", "no")]
    times = np.array([t for t, _ in labelled])
    out = {"found": [], "false": [], "unknown": []}
    matched = set()
    for d in drops:
        i = int(np.abs(times - d["seconds"]).argmin()) if len(times) else -1
        if i < 0 or abs(times[i] - d["seconds"]) > TOLERANCE:
            out["unknown"].append(d)
            continue
        out["found" if labelled[i][1] == "yes" else "false"].append(d)
        matched.add(i)
    out["missed"] = [t for i, (t, a) in enumerate(labelled) if a == "yes" and i not in matched]
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    p.add_argument("--settings", type=Path, help="JSON settings to test (default: built-in)")
    p.add_argument("--sets", type=Path, default=HERE / "sets.json")
    p.add_argument("--explain", action="store_true", help="show why each missed drop was missed")
    p.add_argument("--list", action="store_true", help="list false hits and new, unreviewed hits")
    a = p.parse_args()
    totals = {}  # kind -> {"labels", "real", "count": {label: {found, false, unknown}}}
    for name, entry in json.loads(a.sets.read_text(encoding="utf-8")).items():
        video = Path(entry["video"]).expanduser()
        rows = df.read_rows(HERE / entry["drops"])
        if not video.exists():
            print(f"{name}: skipped, video not found at {video}")
            continue
        kind = entry.get("kind", "room")
        spec = entry.get("audio")
        spec = str(Path(spec).expanduser()) if spec and spec.startswith("~") else spec
        try:
            wav, info = audio.prepare(audio.parse(spec, video.resolve()), video.resolve(), entry.get("offset"))
        except audio.AudioError as e:
            print(f"{name}: skipped, {e}")
            continue
        module, s = detectors.load(kind, a.settings)
        log = []
        drops, _ = module.detect(wav, s, log)
        r = score(drops, rows)
        t = totals.setdefault(kind, {"labels": module.labels(s), "real": 0, "count": {}})
        t["real"] += len(r["found"]) + len(r["missed"])
        for k in ("found", "false", "unknown"):
            for d in r[k]:
                t["count"].setdefault(d["breakdown"], {"found": 0, "false": 0, "unknown": 0})[k] += 1
        print(f"{name} ({info['label']}, {kind}): {len(r['found'])} of {len(r['found']) + len(r['missed'])} real drops found, "
              f"{len(r['false'])} false, {len(r['unknown'])} not reviewed")
        if a.list:
            for k in ("false", "unknown"):
                print(f"  {k}:", " ".join(df.clock(d["seconds"])[:8] for d in r[k]) or "none")
        if a.explain and r["missed"] and hasattr(module, "explain"):
            for t_, text in zip(r["missed"], module.explain(wav, s, r["missed"], log)):
                print(f"  missed {df.clock(t_)[:8]}\n      {text}")
    if not any(t["real"] for t in totals.values()):
        return print("No reviewed drops to measure against.")
    for kind, t in totals.items():
        real, names = t["real"], t["labels"]
        print(f"\nAll {kind} sets: {real} real drops. Using the searches cumulatively:")
        print("  searches               found          false hits     not reviewed")
        f = fa = u = 0
        for i, n in enumerate(names):
            c = t["count"].get(n, {"found": 0, "false": 0, "unknown": 0})
            f, fa, u = f + c["found"], fa + c["false"], u + c["unknown"]
            print(f"  {' + '.join(names[:i + 1]):22} {f:3} ({f / max(real, 1):4.0%})    "
                  f"{fa:3} ({fa / max(f + fa, 1):4.0%})    {u}")
        print(f"  missed by every search: {real - f}")


if __name__ == "__main__":
    main()
