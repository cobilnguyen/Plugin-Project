"""make_drops: turn a reviewed drops.csv into the drops file the DropReframer effect loads.

    .venv/bin/python Program/make_drops.py ~/Desktop/HeTheySet.mp4 [--hold 15] [--duration 0.5]
                                    [--min-home 2] [--fps 30000/1001]

Reads Results/<video name>/drops.csv (rows with accept=yes, and camera moves: accept=move; a
row's hold column overrides --hold) and the video's exact frame rate, and writes "<video name>.drops" and keyframes.csv
next to drops.csv. In Resolve, drag DropReframer onto the untrimmed clip, choose the .drops
file under Drop File and click Load Drops. One effect serves every set.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import effect_setting
import keyframes
import paths

HERE = Path(__file__).resolve().parent
FORMAT = "DropReframer drops 1"


def drops_text(name, video, fps, hold, letters, views_on, keys):
    """The .drops file: one "name value" line each, read by the effect's Load Drops button."""
    return "\n".join([
        FORMAT,
        f"set {name}",
        f"video {video}",
        f"fps {fps.numerator}" + (f"/{fps.denominator}" if fps.denominator != 1 else ""),
        f"hold {hold:g}",
        f"visits {','.join(letters)}",
        f"views {','.join(views_on)}",
        "keys " + "; ".join(f"{f} {p}" for f, p in keys),
    ]) + "\n"


def clock(frame, fps):
    ms = round(frame / fps * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02}.{ms % 1000:03}"


def read_drops(table, default_hold):
    with open(table, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    drops = []
    for r in rows:
        if (r.get("accept") or "").strip().lower() not in ("yes", "move"):  # a camera move turns like a drop
            continue
        h = (r.get("hold") or "").strip()
        try:
            hold = float(h) if h else None
        except ValueError:
            raise ValueError(f"drops.csv: hold '{h}' at {r['time']} isn't a number of seconds")
        view = (r.get("view") or "").strip().upper()
        if view and view not in effect_setting.LETTERS:
            raise ValueError(f"drops.csv: view '{view}' at {r['time']} isn't one of A to H")
        drops.append((keyframes.seconds(r["time"]), hold if hold is not None else default_hold, view))
    return drops


def saved_effect(out):
    """Settings chosen on the review page (effect.json next to drops.csv), or {}."""
    try:
        saved = json.loads((out / "effect.json").read_text(encoding="utf-8"))
        return saved if isinstance(saved, dict) else {}
    except (OSError, ValueError):
        return {}


def visit_views(moves, view_of):
    """The view letter for each visit (first drop's view; blank = Drop Views rotation), and
    warnings for drops whose view was ignored because they came during a hold."""
    letters, notes = [], []
    for m in moves:
        first = view_of[m.drops[0]]
        letters.append(first)
        for t in m.drops[1:]:
            if view_of[t] and view_of[t] != first:
                notes.append(f"{float(t):.3f} s asks for view {view_of[t]} but comes during the hold of "
                             f"{float(m.drops[0]):.3f} s, so the camera stays on "
                             f"{first or 'the rotation view'}")
    return letters, notes


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("source", type=Path, help="the video drops.csv was made from")
    p.add_argument("--hold", type=float, help="seconds on the drop view before returning (default: the Hold "
                   f"set on the review page, else {keyframes.DEFAULT_HOLD})")
    p.add_argument("--duration", type=float, default=0.5, help="seconds each move takes; 0 makes a cut (default 0.5)")
    p.add_argument("--min-home", type=float, default=2, help="shortest time at home between drops (default 2)")
    p.add_argument("--fps", help="timeline frame rate, only if it differs from the clip's (e.g. 30000/1001)")
    p.add_argument("--out", type=Path, help="folder holding drops.csv (default Results/<video name>)")
    a = p.parse_args()
    for name in ("hold", "duration", "min_home"):
        if getattr(a, name) is not None and getattr(a, name) < 0:
            p.error(f"--{name.replace('_', '-')} can't be negative")

    source = a.source.expanduser().resolve()
    if not source.is_file():
        p.error(f"no such file: {source}")
    out = (a.out or paths.RESULTS / source.stem).expanduser().resolve()
    table = out / "drops.csv"
    if not table.is_file():
        p.error(f"no drops.csv in {out}: run drop_finder.py on the video and review it first")

    meta = out / "settings.json"
    try:
        saved = json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else {}
    except ValueError:
        saved = {}
    if meta.exists() and "audio" not in saved:
        sys.exit(f"drops.csv in {out} was made before the timing correction (phase 1), so its times "
                 f"may be early. Run drop_finder.py on the video once: it keeps every review and "
                 f"moves the times to match the video. Then run make_drops.py again.")

    hold = a.hold
    if hold is None:
        h = saved_effect(out).get("hold")
        hold = h if isinstance(h, (int, float)) and not isinstance(h, bool) and 0 <= h <= 3600 else keyframes.DEFAULT_HOLD
    try:
        fps, offset, frames = keyframes.video_timing(source)
        clip_seconds = frames / fps
        if a.fps:
            fps = keyframes.parse_rate(a.fps)
        end_frame = int(clip_seconds * fps)
        drops = read_drops(table, hold)
    except ValueError as e:
        sys.exit(f"Error: {e}")
    if not drops:
        sys.exit("No rows in drops.csv are marked yes, so there is nothing to keyframe.")

    view_of = {t: v for t, _, v in drops}
    moves = keyframes.plan([(t, h) for t, h, _ in drops], fps, hold, a.duration, a.min_home, end_frame, offset)
    letters, notes = visit_views(moves, view_of)
    values = {}
    if any(letters):
        values["VisitViews"] = ",".join(letters)
    # Views switched on: those ticked on the review page (effect.json) and any a drop uses
    v = saved_effect(out).get("views_on", [])
    ticked = set(v) if isinstance(v, list) else set()
    switched_on = sorted((ticked | set(letters)) & set(effect_setting.LETTERS[2:]))
    for l in switched_on:
        values[f"UseView{l}"] = 1
    keys = keyframes.all_keys(moves)
    drops_file = out / f"{source.stem}.drops"
    drops_file.write_text(drops_text(source.stem, source.name, fps, hold, letters, switched_on, keys), encoding="utf-8")
    with open(out / "keyframes.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["visit", "view", "drop times", "frame", "time", "position"])
        for n, m in enumerate(moves, start=1):
            times = " ".join(f"{float(t):.3f}" for t in m.drops)
            for fr, pos in m.keys:
                w.writerow([n, letters[n - 1] or "rotation", times, fr, clock(fr, fps), pos])

    print(f"Wrote {drops_file}")

    for note in notes:
        print("Note: " + note)
    if values.get("VisitViews"):
        print(f"Views chosen in drops.csv: {', '.join(sorted(set(letters) - {''}))}")
    if switched_on:
        print(f"Views Load Drops switches on: A, B, {', '.join(switched_on)}")
    joined = len(drops) - len(moves)
    with open(table, newline="", encoding="utf-8-sig") as f:
        n_moves = sum((r.get("accept") or "").strip().lower() == "move" for r in csv.DictReader(f))
    print(f"{len(drops) - n_moves} accepted drops" + (f" and {n_moves} camera moves" if n_moves else "")
          + f" -> {len(moves)} visits"
          + (f" ({joined} drops came during a hold and extended it)" if joined else "")
          + f", {len(keys)} keyframes at {float(fps):g} fps, hold {hold:g} s"
          + ("" if moves[-1].returns else "; the video ends during the last hold"))
    print(f"Keyframe list: {out / 'keyframes.csv'}")
    print("In Resolve: drag DropReframer onto the untrimmed clip, choose this .drops file under "
          "Drop File, move the playhead once, and click Load Drops. Resolve can stay open.")


if __name__ == "__main__":
    main()
