#!/usr/bin/env python3
"""EXPERIMENTAL Drop Finder: the detector being worked on, kept apart from the one that works.

WARNING: experimental and being tweaked. Its detector, measurements and results can change
from one version to the next. For real work use 2. Find Drops (drop_finder.py).

    .venv/bin/python Program/find_drops_experimental.py VIDEO            analyze with the experimental detector
    .venv/bin/python Program/find_drops_experimental.py VIDEO --review   review those results in the browser
    .venv/bin/python Program/find_drops_experimental.py --report         measure it on the reviewed sets

Results go to Results/<video name>/experimental/, never to Results/<video name>/ itself, so the
working Drop Finder's drops.csv, review and .drops file are left alone. The first run there
starts from a copy of the working review (and its audio choice), so only new detections need
reviewing. Each run also writes phrase.csv there: the beat and phrase measurements for every
row. make_drops.py works on these results too: make_drops.py VIDEO --out Results/<name>/experimental.

The detector is named in finder/detectors/experimental.json (now bass_phrase; see its module).
Measure it against the working one with evaluate.py --settings Program/finder/detectors/experimental.json.
"""
import argparse
import csv
import json
import shutil
import sys
from pathlib import Path

import numpy as np

import drop_finder as df
import paths
from finder import audio, detectors, review_server
from finder.drops_csv import clock, read_rows, seconds_of
from finder.detectors import bass_rms

HERE = Path(__file__).resolve().parent
SETTINGS = HERE / "finder" / "detectors" / "experimental.json"
SETS = HERE / "evaluation" / "sets.json"
MEASURES = ("tempo", "pulse", "on_beat", "pre_tempo", "bd_beats", "phrase16", "phrase32", "agree",
            "riser", "lift", "roll", "gap")
# For the separation table: how each measurement is compared (on_beat and agree by size).
COMPARED = (("pulse", None), ("on_beat", abs), ("agree", abs), ("bd_beats", None), ("phrase16", None),
            ("phrase32", None), ("riser", None), ("lift", None), ("roll", None), ("gap", None))
WARNING = ("EXPERIMENTAL Drop Finder: it's being tweaked, so its results can change from one version to the\n"
           "next. For real work use 2. Find Drops. Results go in Results/<video name>/experimental.")
BANNER = ('<style>#test{display:none!important}</style>'  # Save as test data: refused here anyway
          '<p style="margin:0 0 8px;padding:6px 10px;border:1px solid #c8792a;color:#f0b070;font-size:12px">'
          '<strong>EXPERIMENTAL</strong> Drop Finder: being tweaked, so results can change between versions. '
          'For real work use 2. Find Drops. Save as test data isn\'t available here.</p>\n')
TOLERANCE = 2.0  # seconds, as in evaluate.py


def experimental_folder(source, out=None):
    return (out or paths.RESULTS / source.stem / "experimental").expanduser().resolve()


def seed(main, out):
    """Start the experimental folder from the working review, once. Returns its audio choice."""
    if (out / "drops.csv").exists() or not (main / "drops.csv").exists():
        return None
    out.mkdir(parents=True, exist_ok=True)
    for name in ("drops.csv", "settings.json", "effect.json"):
        if (main / name).exists():
            shutil.copy2(main / name, out / name)
    saved = json.loads((main / "settings.json").read_text(encoding="utf-8")) if (main / "settings.json").exists() else {}
    sync = saved.get("audio", {}).get("sync") or {}
    return {"spec": saved.get("audio", {}).get("spec"), "kind": saved.get("kind"),
            "offset": sync.get("offset") if sync.get("mode") == "given offset" else None}


def snap(fast, t):
    """A hand-marked time is late: use the steepest bass rise from 2 s before to 0.5 s after."""
    fps = bass_rms.FPS
    a, b = max(int((t - 2) * fps), 1), int((t + 0.5) * fps)
    return (a + int(np.argmax(np.diff(fast[a - 1:b])))) / fps if b > a else t


def measure_rows(wav, rows, module, s, unreviewed=False):
    """Each reviewed row (and unreviewed ones if asked) with how bass_rms sees it (category,
    search) and the phrase measurements."""
    power = bass_rms.envelopes(wav)
    drops, _ = bass_rms.find_drops(power, s)
    fast, _ = bass_rms.fast_level(power[0], s)
    found = np.array([d["seconds"] for d in drops])
    out = []
    for r in rows:
        if r.get("accept") not in ("yes", "no") and not (unreviewed and not r.get("accept")):
            continue
        t = seconds_of(r["time"])
        k = int(np.abs(found - t).argmin()) if len(found) else -1
        hit = k >= 0 and abs(found[k] - t) <= TOLERANCE
        if not r["accept"]:
            category = "not reviewed"
        elif r["accept"] == "no":
            category = "false hit" if hit else "false, not found now"
        else:
            category = "real, found" if hit else "real, missed"
        when = float(found[k]) if hit else snap(fast, t)
        out.append({"time": r["time"], "accept": r["accept"], "category": category,
                    "search": drops[k]["breakdown"] if hit else "", "measured_at": clock(when)})
    for row, m in zip(out, module.measure(wav, s, [seconds_of(x["measured_at"]) for x in out], power)):
        row.update(m)
    return out


def write_csv(path, rows, extra=()):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, [*extra, "time", "accept", "category", "search", "measured_at", *MEASURES],
                           extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def mark_page(page):
    """Put the experimental warning at the top of a review page built by the shared template."""
    text = page.read_text(encoding="utf-8")
    if "EXPERIMENTAL</strong>" not in text:
        text = text.replace("<title>Drops:", "<title>EXPERIMENTAL Drops:", 1).replace("<header>\n", "<header>\n" + BANNER, 1)
        page.write_text(text, encoding="utf-8")


def separation(rows):
    """For each measurement: medians for real drops and false hits, and how often a real drop
    scores higher than a false hit (0.5 is no help; near 0 or 1 separates well)."""
    real = [r for r in rows if r["category"] == "real, found"]
    false = [r for r in rows if r["category"] == "false hit"]
    lines = ["  measurement    real (median)   false (median)   real higher   rows (real/false)"]
    for key, how in COMPARED:
        get = (lambda r, k=key, h=how: None if r[k] is None else (h(r[k]) if h else r[k]))
        x = np.array([v for v in map(get, real) if v is not None], float)
        y = np.array([v for v in map(get, false) if v is not None], float)
        if len(x) < 3 or len(y) < 3:
            continue
        higher = float(((x[:, None] > y[None, :]).mean() + 0.5 * (x[:, None] == y[None, :]).mean()))
        name = f"|{key}|" if how else key
        lines.append(f"  {name:13} {np.median(x):13.2f}   {np.median(y):14.2f}   {higher:10.0%}   {len(x):4}/{len(y)}")
    return "\n".join(lines)


def summary(rows):
    """One line per group: how often each measurement says 'on the beat' or 'on the phrase'."""
    def share(vals, test):
        vals = [v for v in vals if v is not None]
        return f"{sum(map(test, vals)) / len(vals):4.0%} of {len(vals):3}" if vals else "   -      "

    groups = [("real, found", lambda r: r["category"] == "real, found"),
              ("real, missed", lambda r: r["category"] == "real, missed"),
              ("false hit", lambda r: r["category"] == "false hit")]
    for label in ("long", "medium", "short"):
        groups += [(f"  {label}: real", lambda r, l=label: r["category"] == "real, found" and r["search"] == l),
                   (f"  {label}: false", lambda r, l=label: r["category"] == "false hit" and r["search"] == l)]
    lines = ["  group               on beat (<0.15)   grids agree (<0.15)   4-bar phrase (<=1)   8-bar phrase (<=1)",
             "  chance                    30%                30%                  12%                   6%"]
    for name, keep in groups:
        g = [r for r in rows if keep(r)]
        if not g:
            continue
        lines.append(f"  {name:18} {share([r['on_beat'] for r in g], lambda v: abs(v) < 0.15):>17}"
                     f"  {share([r['agree'] for r in g], lambda v: abs(v) < 0.15):>19}"
                     f"  {share([r['phrase16'] for r in g], lambda v: v <= 1):>19}"
                     f"  {share([r['phrase32'] for r in g], lambda v: v <= 1):>19}")
    return "\n".join(lines)


def report(sets_path, csv_path):
    """Phrase measurements on every reviewed row of every evaluation set."""
    every = []
    for name, entry in json.loads(sets_path.read_text(encoding="utf-8")).items():
        video = Path(entry["video"]).expanduser()
        if not video.exists():
            print(f"{name}: skipped, video not found at {video}")
            continue
        spec = entry.get("audio")
        spec = str(Path(spec).expanduser()) if spec and spec.startswith("~") else spec
        try:
            wav, info = audio.prepare(audio.parse(spec, video.resolve()), video.resolve(), entry.get("offset"))
        except audio.AudioError as e:
            print(f"{name}: skipped, {e}")
            continue
        module, s = detectors.load(entry.get("kind", "room"), SETTINGS)
        rows = measure_rows(wav, read_rows(sets_path.parent / entry["drops"]), module, s)
        for r in rows:
            r["set"] = name
        every += rows
        print(f"\n{name} ({info['label']}): {len(rows)} reviewed rows")
        print(summary(rows))
        print(separation(rows))
    if len({r["set"] for r in every}) > 1:
        print("\nAll sets")
        print(summary(every))
        print(separation(every))
    print("\non beat: drop within 0.15 beat of the grid after it. grids agree: the grid before the breakdown,\n"
          "carried forward, within 0.15 beat. phrase: breakdown length within 1 beat of a multiple of 16 or 32\n"
          "beats. Measured at the detection for found drops and false hits, and at the steepest bass rise\n"
          "near the hand-marked time for missed ones. 'of N' counts rows where it could be measured.\n"
          "real higher: how often a real drop's value is above a false hit's (50% means no help).")
    if csv_path:
        write_csv(csv_path, every, extra=("set",))
        print(f"Every row: {csv_path}")


def main():
    p = argparse.ArgumentParser(description=WARNING)
    p.add_argument("source", type=Path, nargs="?", help="video (or audio file)")
    p.add_argument("-o", "--out", type=Path, help="output folder (default: Results/<name>/experimental)")
    p.add_argument("--audio", help="as for drop_finder.py (default: the working results' choice, else track 1)")
    p.add_argument("--kind", choices=audio.KINDS, help="as for drop_finder.py")
    p.add_argument("--offset", type=float, help="as for drop_finder.py")
    p.add_argument("--force", action="store_true", help="start again from nothing in the experimental folder")
    p.add_argument("--review", action="store_true", help="review the experimental results in a browser")
    p.add_argument("--port", type=int, default=8361, help="port for --review (the working review uses 8360)")
    p.add_argument("--report", action="store_true", help="measure the experimental detector on the evaluation sets")
    p.add_argument("--sets", type=Path, default=SETS, help="evaluation sets for --report")
    p.add_argument("--csv", type=Path, help="with --report: write every measured row to this file")
    a = p.parse_args()
    print(WARNING + "\n", file=sys.stderr)
    try:
        if a.report:
            return report(a.sets, a.csv)
        if not a.source:
            p.error("give a video, or --report")
        source = a.source.expanduser().resolve()
        if not source.is_file():
            p.error(f"no such file: {source}")
        out = experimental_folder(source, a.out)
        main_out = (paths.RESULTS / source.stem).resolve()
        if out == main_out:
            p.error("the experimental results must go in their own folder, not the working one")
        table = out / "drops.csv"
        if a.review:
            if not (out / "settings.json").exists() or not table.exists():
                p.error("no experimental results yet; run without --review first")
            wav = df.reopen(source, out)
            mark_page(out / "review.html")
            # No "Save as test data" or Change audio here: both belong to the working results.
            def refuse():
                raise ValueError("Not for experimental results: save the working review as test data.")
            return review_server.serve(out / "review.html", wav, table, a.port, refuse)
        if a.force and table.exists():
            table.unlink()
        seeded = None if a.force else seed(main_out, out)
        if seeded:
            print(f"Started from the working review in {main_out}", file=sys.stderr)
        spec = a.audio or (seeded or {}).get("spec")
        kind = a.kind or (seeded or {}).get("kind")
        offset = a.offset if a.offset is not None else (seeded or {}).get("offset")
        result = df.analyze(source, out, spec, kind, offset, a.force, SETTINGS)
        mark_page(out / "review.html")
        module, s = detectors.load(result["kind"], SETTINGS)
        write_csv(out / "phrase.csv", measure_rows(result["wav"], read_rows(table), module, s, unreviewed=True))
    except audio.AudioError as e:
        sys.exit(f"error: {e}")
    print("\n".join(result["notes"]), file=sys.stderr)
    print("EXPERIMENTAL detector: " + result["summary"])
    print(f"Beat and phrase measurements: {out / 'phrase.csv'}")
    review = [paths.venv_python(), HERE / "find_drops_experimental.py", source, "--review"]
    if out != experimental_folder(source):
        review += ["--out", out]
    print("Review: " + paths.command_line(review))


if __name__ == "__main__":
    main()
