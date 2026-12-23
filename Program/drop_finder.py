#!/usr/bin/env python3
"""Drop Finder: find bass drops in a DJ set and write drops.csv plus a review page.

    .venv/bin/python Program/drop_finder.py ~/Desktop/HeTheySet.mp4
    .venv/bin/python Program/drop_finder.py set.mp4 --list-audio [--audio mixer.wav]
    .venv/bin/python Program/drop_finder.py set.mp4 --audio 1:L --kind line

See SPEC.md section 5. Reads audio with afconvert on macOS, PyAV elsewhere.
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

import paths
from finder import audio, cache, detectors
from finder.drops_csv import clock, read_rows, seconds_of, write_rows
from finder.review_server import serve, write_page

HERE = Path(__file__).resolve().parent
EVALUATION = HERE / "evaluation"


def merge(drops, earlier, add=True):
    """Rows for drops.csv. Earlier rows are kept as they are; new drops are added.

    A blank accept means "not reviewed yet", and doesn't move the camera. In a first run
    the surest drops start as yes. After a review, only the owner's choices count.
    """
    rows = [dict(r) for r in earlier]
    # Camera moves (accept "move") aren't drops: they don't hide candidates near them.
    old = [seconds_of(r["time"]) for r in earlier if r.get("accept") != "move"]
    for d in drops if add else []:  # add=False: only fill in breakdown and rises
        if all(abs(d["seconds"] - t) > 2 for t in old):
            sure = d.get("sure") and not earlier
            rows.append({"time": clock(d["seconds"]), "accept": "yes" if sure else "", "hold": "", "view": ""})
    for r in rows:
        if r.get("accept") == "move":
            r["breakdown"], r["rise"], r["sub_rise"] = "move", None, None
            continue
        near = min(drops, key=lambda d: abs(d["seconds"] - seconds_of(r["time"])), default=None)
        same = near and abs(near["seconds"] - seconds_of(r["time"])) <= 2
        r["breakdown"] = near["breakdown"] if same else "none"
        r["rise"], r["sub_rise"] = (near["rise"], near["sub_rise"]) if same else (None, None)
    return sorted(rows, key=lambda r: seconds_of(r["time"]))


def retime(rows, meta, info):
    """Move earlier rows if the same audio is now placed differently on the video's timeline.

    Phase 1 placed track 1 without the edit-list correction (timing_shift 0), so its rows
    are moved by the correction. Rows made from a different audio choice are left alone.
    """
    saved = json.loads(meta.read_text(encoding="utf-8")).get("audio") if meta.exists() else None
    saved = saved or {"spec": "1", "timing_shift": 0.0}
    delta = info["timing_shift"] - saved.get("timing_shift", 0.0)
    if saved.get("spec") != info["spec"] or abs(delta) < 0.0005:
        return rows
    print(f"Moved the {len(rows)} earlier rows by {delta * 1000:+.1f} ms: this audio is now placed "
          "more exactly on the video's timeline", file=sys.stderr)
    return [{**r, "time": clock(max(seconds_of(r["time"]) + delta, 0))} for r in rows]


def add_to_evaluation(out, source, sets=None):
    """Copy a reviewed drops.csv into the evaluation sets and list it. Returns a message."""
    sets = sets or EVALUATION / "sets.json"
    table, meta = out / "drops.csv", out / "settings.json"
    if not table.exists() or not meta.exists():
        raise FileNotFoundError("no results yet; run the detector first")
    rows = read_rows(table)
    if not any(r["accept"] in ("yes", "no") for r in rows):
        raise ValueError("nothing in drops.csv has been reviewed yet")
    saved = json.loads(meta.read_text(encoding="utf-8"))
    if saved.get("detector", detectors.DEFAULT) != detectors.DEFAULT:
        raise ValueError("these results come from an experimental detector; save the working review instead")
    name = out.name
    dest = sets.parent / "sets" / f"{name}.csv"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(table, dest)
    listed = json.loads(sets.read_text(encoding="utf-8")) if sets.exists() else {}
    home = str(Path.home())
    entry = {"video": str(source).replace(home, "~", 1), "drops": f"sets/{dest.name}",
             "audio": saved.get("audio", {}).get("spec", "1"), "kind": saved.get("kind", "room")}
    if (sync := saved.get("audio", {}).get("sync")) and sync.get("mode") == "given offset":
        entry["offset"] = sync["offset"]
    if entry["audio"].startswith(home):
        entry["audio"] = entry["audio"].replace(home, "~", 1)
    was = name in listed
    listed[name] = entry
    sets.write_text(json.dumps(listed, indent=2) + "\n", encoding="utf-8")
    todo = sum(not r["accept"] for r in rows)
    return (f"{'Updated' if was else 'Added'} test set {name} ({sum(r['accept'] == 'yes' for r in rows)} real drops"
            + (f"; {todo} rows not reviewed are ignored" if todo else "") + ")")


class AudioChoices:
    """What the review page's Change audio offers: the video's tracks, audio files next to the
    video, any file picked in the system's Open dialog, and the kind of sound."""

    def __init__(self, source, out):
        self.source, self.out = source, out

    def _file(self, path):
        tr = audio.tracks(path)
        return {"path": str(path), "name": path.name, "channels": tr[0].channels}

    def options(self):
        saved = json.loads((self.out / "settings.json").read_text(encoding="utf-8"))
        info = saved.get("audio", {})
        current = audio.parse(info.get("spec"), self.source)
        found = []
        for f in nearby_audio(self.source):
            try:
                found.append(self._file(f))
            except audio.AudioError:
                pass  # not readable audio
        if current.separate and str(current.file) not in [f["path"] for f in found]:
            found.insert(0, self._file(current.file))
        return {"current": {"file": str(current.file) if current.separate else None, "track": current.track,
                            "channel": current.channel, "kind": saved.get("kind", "line"),
                            "label": info.get("label", "")},
                "video": {"name": self.source.name,
                          "tracks": [t.channels for t in audio.tracks(self.source)]},
                "found": found, "kinds": list(audio.KINDS)}

    def choose(self):
        path = paths.choose_file(f"Choose the audio for {self.source.name}", self.source.parent)
        return self._file(path) if path else None

    def switch(self, change):
        """Analyze the chosen audio. change: {"file": path or None for the video, "track", "channel", "kind"}."""
        ch, kind = str(change.get("channel", "mix")), change.get("kind")
        if kind not in audio.KINDS or not re.fullmatch(r"mix|\d+", ch):
            raise ValueError("bad request")
        if change.get("file"):
            path = Path(change["file"])
            if not path.is_file():
                raise ValueError(f"no such file: {path}")
            spec = f"{path}:{ch}"
        else:
            spec = f"{int(change.get('track', 0)) + 1}:{ch}"
        result = analyze(self.source, self.out, spec, kind)
        print("\n".join(result["notes"] + [result["summary"]]), flush=True)
        return result



AUDIO_FILES = {".wav", ".aif", ".aiff", ".mp3", ".m4a", ".aac", ".flac", ".caf", ".ogg", ".opus", ".wma"}


def nearby_audio(source):
    """Audio files in the video's folder, which may be a separate recording of the set."""
    try:
        return sorted((f for f in source.parent.iterdir()
                       if f.suffix.lower() in AUDIO_FILES and f.is_file() and not f.name.startswith(".")),
                      key=lambda f: f.name.lower())
    except OSError:
        return []


def analyze(source, out, audio_spec=None, kind=None, offset=None, force=False, settings=None):
    """Prepare the chosen audio, detect drops, merge with earlier choices and write drops.csv,
    settings.json and review.html. Returns {"wav", "info", "kind", "notes", "summary"}.
    Used by the command line and by the review page's Change audio."""
    table = out / "drops.csv"
    choice = audio.parse(audio_spec, source)
    if offset is not None and not choice.separate:
        raise audio.AudioError("an offset is only for a separate audio file")
    kind_given = kind is not None
    kind = kind or audio.suggest_kind(choice)
    wav, info = audio.prepare(choice, source, offset)
    notes = [f"Audio: {info['label']}, {kind}" + ("" if kind_given else " (default; set with --kind)")]
    if not audio_spec and (n := len(audio.tracks(source))) > 1:
        notes.append(f"Note: the video has {n} audio tracks and track 1 was used. Choose another with "
                     "--audio N (see --list-audio), or Change audio on the review page.")
    if not choice.separate and (found := nearby_audio(source)):
        names = ", ".join(f.name for f in found[:3]) + (" ..." if len(found) > 3 else "")
        notes.append(f"Also found next to the video: {names}. To analyze one of them instead, use "
                     "Change audio on the review page, or --audio FILE.")
    if sync := info.get("sync"):
        if sync["mode"] == "given offset":
            notes.append(f"Sync: starts {sync['offset']:+.3f} s into the video (given)")
        else:
            notes.append(f"Sync: starts {sync['offset']:+.3f} s into the video, drift {sync['drift_ppm']:+.1f} ppm, "
                         f"{sync['used']} of {sync['checkpoints']} checkpoints agree within {sync['worst_ms']:.1f} ms "
                         f"({sync['mode']})")
    earlier = read_rows(table) if table.exists() and not force else []
    if earlier:
        earlier = retime(earlier, out / "settings.json", info)

    module, s = detectors.load(kind, settings)
    drops, display = module.detect(wav, s)
    out.mkdir(parents=True, exist_ok=True)
    rows = merge(drops, earlier)
    write_rows(table, rows)
    detectors.save(out / "settings.json", module, s, kind, info)
    write_page(out / "review.html", source, wav, rows, display, f"{info['label']} ({kind} audio)")
    count = {v: sum(r["accept"] == v for r in rows) for v in ("yes", "no", "", "move")}
    return {"wav": wav, "info": info, "kind": kind, "notes": notes,
            "summary": f"{len(rows) - count['move']} drops -> {out}\n{count['yes']} yes, {count['no']} no, {count['']} to review"
                       + (f", {count['move']} camera moves" if count["move"] else "")}


def reopen(source, out):
    """A set analyzed before, ready to review again: its saved audio choice, and review.html
    rebuilt from the current page template, so an updated tool shows its updated page.
    drops.csv is left exactly as it is. Returns the analysis WAV."""
    table, meta = out / "drops.csv", out / "settings.json"
    saved = json.loads(meta.read_text(encoding="utf-8"))
    info = saved.get("audio", {})
    sync = info.get("sync", {})
    offset = sync.get("offset") if sync.get("mode") == "given offset" else None
    wav, now = audio.prepare(audio.parse(info.get("spec"), source), source, offset)
    kind = saved.get("kind", "line")
    module, s = detectors.load(kind, meta)
    drops, display = module.detect(wav, s)
    rows = merge(drops, read_rows(table), add=False)
    write_page(out / "review.html", source, wav, rows, display, f"{now['label']} ({kind} audio)")
    return wav


def tidy_cache(source, out):
    """Keep the audio cache within its limit; test sets and this set are kept (finder/cache.py)."""
    if note := cache.cleaned_note(cache.clean(cache.keys_for(source, out))):
        print(note, file=sys.stderr)


def main():
    p = argparse.ArgumentParser(description="Find bass drops in a DJ set.")
    p.add_argument("source", type=Path, help="video (or audio file)")
    p.add_argument("-o", "--out", type=Path, help="output folder (default: Results/<name>)")
    p.add_argument("--audio", help="audio to analyze: N or N:CH for track N of the video, or FILE or FILE:CH "
                   "for a separate file; CH is L, R, mix or a number (default: track 1, mixed)")
    p.add_argument("--kind", choices=audio.KINDS, help="kind of sound: line (mixer), room (camera or mic) or "
                   "mixed (default: line)")
    p.add_argument("--offset", type=float, help="seconds into the video at which a separate audio file starts "
                   "(replaces automatic sync; negative if it starts before the video)")
    p.add_argument("--list-audio", action="store_true", help="list the audio tracks and channels, with samples")
    p.add_argument("--force", action="store_true", help="start again: discard the choices in an existing drops.csv")
    p.add_argument("--review", action="store_true",
                   help="review existing results in a browser and switch drops between yes and no")
    p.add_argument("--add-to-evaluation", action="store_true",
                   help="save the reviewed drops.csv as test data in evaluation/")
    p.add_argument("--port", type=int, default=8360, help="port for --review")
    p.add_argument("--settings", type=Path, help="JSON file of detector settings (see settings.json in any output folder)")
    a = p.parse_args()
    source = a.source.expanduser().resolve()
    if not source.is_file():
        p.error(f"no such file: {source}")
    out = (a.out or paths.RESULTS / source.stem).expanduser().resolve()
    table = out / "drops.csv"
    try:
        if a.list_audio:
            print(f"Audio in {source.name}:")
            print("\n".join(audio.describe(source, out / "audio-samples")))
            if a.audio and (c := audio.parse(a.audio, source)).separate:
                print("Separate file:")
                print("\n".join(audio.describe(c.file, out / "audio-samples", separate=True)))
            return
        if a.add_to_evaluation:
            try:
                return print(add_to_evaluation(out, source))
            except (OSError, ValueError) as e:
                sys.exit(f"error: {e}")
        if a.review:
            if not (out / "settings.json").exists() or not table.exists():
                p.error("no results yet; run without --review first")
            wav = reopen(source, out)
            tidy_cache(source, out)
            return serve(out / "review.html", wav, table, a.port, lambda: add_to_evaluation(out, source),
                         AudioChoices(source, out))

        result = analyze(source, out, a.audio, a.kind, a.offset, a.force, a.settings)
    except audio.AudioError as e:
        sys.exit(f"error: {e}")
    print("\n".join(result["notes"]), file=sys.stderr)
    print(result["summary"])
    tidy_cache(source, out)


if __name__ == "__main__":
    main()
