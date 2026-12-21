"""Measure the drop detector against every set you have reviewed.

    .venv/bin/python evaluation/evaluate.py                     # current settings
    .venv/bin/python evaluation/evaluate.py --settings my.json  # try changed settings
    .venv/bin/python evaluation/evaluate.py --explain           # why each missed drop was missed

Sets are listed in evaluation/sets.json. Each one pairs a video with a reviewed
drops.csv in evaluation/sets/: yes is a real drop, no is a false one, and rows you
added by hand are drops the detector missed. Unreviewed rows are ignored.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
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


def explain(power, s, t, log):
    """For a missed drop: rejected candidates nearby, then the measurements behind each rule."""
    bass, sub, rest = power
    fast, typical = df.fast_level(bass, s)
    sub_fast, sub_typical = df.fast_level(sub, s)
    i0 = int(t * df.FPS)
    # Hand-marked times are late, so look from 2 s before to 0.5 s after.
    w = slice(max(i0 - 2 * df.FPS, 0), i0 + df.FPS // 2)
    i = w.start + int(np.argmax(np.diff(fast[w.start - 1:w.stop])))  # steepest rise
    half, last = df.FPS // 2, int(s.sustain * df.FPS)
    parts = [f"at {df.clock(i / df.FPS)[3:]}: bass reaches {fast[i:i + df.FPS].max():+.0f} dB (need {s.high:+.0f}), "
             f"peak jump {fast[i:i + half].max() - fast[i - 2 * half:i - half].max():.0f} dB (need {s.jump:.0f}), "
             f"lasts {np.mean(fast[i:i + last] >= s.high):.0%} (need {s.sustain_share:.0%})"]
    for name, seconds, low, delta in s.searches:
        b = df.baseline(bass, typical, seconds, s)[i]
        sb = df.baseline(sub, sub_typical, seconds, s)[i]
        parts.append(f"{name}: baseline {b:+.0f}/{sb:+.0f} dB (need {low:+.0f}), "
                     f"spike {fast[i:i + df.FPS].max() - b:.0f}/{sub_fast[i:i + df.FPS].max() - sb:.0f} dB (need {delta:.0f})")
    near = [f"rejected {df.clock(x)[3:]} ({name}): {why}" for x, name, why in log if -3 <= x - t <= 1.5]
    return "\n      ".join(near + parts)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    p.add_argument("--settings", type=Path, help="JSON settings to test (default: built-in)")
    p.add_argument("--sets", type=Path, default=HERE / "sets.json")
    p.add_argument("--explain", action="store_true", help="show why each missed drop was missed")
    p.add_argument("--list", action="store_true", help="list false hits and new, unreviewed hits")
    a = p.parse_args()
    s = df.Settings.load(a.settings) if a.settings else df.Settings()
    names = [n for n, *_ in s.searches] + ["none"]
    total = {n: {"found": 0, "false": 0, "unknown": 0} for n in names}
    real = missed = 0
    for name, entry in json.loads(a.sets.read_text()).items():
        video = Path(entry["video"]).expanduser()
        rows = df.read_rows(HERE / entry["drops"])
        if not video.exists():
            print(f"{name}: skipped, video not found at {video}")
            continue
        power = df.envelopes(df.extract_audio(video))
        log = []
        drops, _ = df.find_drops(power, s, log)
        r = score(drops, rows)
        real += len(r["found"]) + len(r["missed"])
        missed += len(r["missed"])
        for kind in ("found", "false", "unknown"):
            for d in r[kind]:
                total[d["breakdown"]][kind] += 1
        print(f"{name}: {len(r['found'])} of {len(r['found']) + len(r['missed'])} real drops found, "
              f"{len(r['false'])} false, {len(r['unknown'])} not reviewed")
        if a.list:
            for kind in ("false", "unknown"):
                print(f"  {kind}:", " ".join(df.clock(d["seconds"])[:8] for d in r[kind]) or "none")
        if a.explain:
            for t in r["missed"]:
                print(f"  missed {df.clock(t)[:8]}\n      {explain(power, s, t, log)}")
    if not real:
        return print("No reviewed drops to measure against.")
    print(f"\nAll sets: {real} real drops. Using the searches cumulatively:")
    print("  searches               found          false hits     not reviewed")
    f = fa = u = 0
    for i, n in enumerate(names[:-1]):
        f, fa, u = f + total[n]["found"], fa + total[n]["false"], u + total[n]["unknown"]
        print(f"  {' + '.join(names[:i + 1]):22} {f:3} ({f / real:4.0%})    "
              f"{fa:3} ({fa / max(f + fa, 1):4.0%})    {u}")
    print(f"  missed by every search: {real - f}")


if __name__ == "__main__":
    main()
