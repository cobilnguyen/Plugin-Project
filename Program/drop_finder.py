#!/usr/bin/env python3
"""Drop Finder: find bass drops in a DJ set and write drops.csv plus a review page.

    .venv/bin/python Program/drop_finder.py ~/Desktop/HeTheySet.mp4
    .venv/bin/python Program/drop_finder.py set.mp4 --list-audio [--audio mixer.wav]
    .venv/bin/python Program/drop_finder.py set.mp4 --audio 1:L --kind line

See SPEC.md section 5. Reads audio with afconvert on macOS, PyAV elsewhere.
"""
import argparse
import csv
import html
import json
import re
import shutil
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

import audio
import detectors
import keyframes
import paths

HERE = Path(__file__).resolve().parent
EVALUATION = HERE / "evaluation"


def clock(t):
    ms = round(t * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02}.{ms % 1000:03}"


def seconds_of(text):
    h, m, sec = text.split(":")
    return int(h) * 3600 + int(m) * 60 + float(sec)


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


FIELDS = ["time", "breakdown", "accept", "hold", "view"]


def read_rows(table):
    with open(table, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        seconds_of(r["time"])  # fail early on a damaged file
        r["accept"] = (r.get("accept") or "").strip().lower()
        r["hold"] = (r.get("hold") or "").strip()
        r["view"] = (r.get("view") or "").strip().upper()
    return rows


def write_rows(table, rows):
    part = table.with_suffix(".part")
    with open(part, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS, extrasaction="ignore", restval="")
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: seconds_of(r["time"])))
    part.replace(table)  # all or nothing, so a crash can't leave half a file


def write_page(path, source, wav, rows, display, label):
    step = max(display["fps"] // 10, 1)
    curves = []
    for c in (display["curve"], display["slow"]):
        n = len(c) // step * step
        curves.append(np.clip(c[:n].reshape(-1, step).mean(1), -40, 10).round().astype(int).tolist())
    data = {"curve": curves[0], "slow": curves[1], "low": display["low"], "high": display["high"],
            "drops": [{"seconds": seconds_of(r["time"]), **{k: r.get(k) for k in
                       ("time", "breakdown", "accept", "hold", "view", "rise", "sub_rise")}} for r in rows],
            "hold": read_hold(path.with_name("drops.csv")),
            "views_on": sorted({"A", "B"} | set(read_views(path.with_name("drops.csv")))
                               | {r.get("view") for r in rows if r.get("view") in VIEWS[1:]})}
    page = (HERE / "review_template.html").read_text(encoding="utf-8")
    page = (page.replace("__NAME__", html.escape(source.name))
            .replace("__SOURCE__", html.escape(label))
            .replace("__TABLE__", html.escape(str(path.with_name("drops.csv").resolve())))
            .replace("__COMMAND__", html.escape(review_command(source, path.parent)))
            .replace("__AUDIO__", html.escape(wav.as_uri()))
            .replace("__DATA__", json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")))
    path.write_text(page, encoding="utf-8")


def review_command(source, out):
    cmd = [paths.venv_python(), HERE / "drop_finder.py", source, "--review"]
    if out.resolve() != (paths.RESULTS / source.stem).resolve():
        cmd += ["--out", str(out)]
    return paths.command_line(cmd)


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


def set_accept(table, time, accept, add=False):
    """Change one drop's accept value, or add a drop. Keeps every other row."""
    rows = read_rows(table)
    matches = [r for r in rows if r["time"] == time]
    if not matches:
        if not add:
            raise KeyError(time)
        matches = [{"time": clock(seconds_of(time)), "breakdown": "move" if accept == "move" else "none"}]
        rows += matches
    for r in matches:
        if r.get("accept") and (r["accept"] == "move") != (accept == "move"):
            raise ValueError("a camera move and a drop can't be switched into each other")
        r["accept"] = accept
    write_rows(table, rows)


def remove_move(table, time):
    """Delete a camera move. Drops are never deleted: they are marked no instead."""
    rows = read_rows(table)
    keep = [r for r in rows if not (r["time"] == time and r.get("accept") == "move")]
    if len(keep) == len(rows):
        raise KeyError(time)
    write_rows(table, keep)


VIEWS = ("", "A", "B", "C", "D", "E", "F", "G", "H")


def read_effect(table):
    """Effect settings chosen on the review page (effect.json next to drops.csv): views_on and
    hold. Missing or damaged -> {}."""
    try:
        saved = json.loads(table.with_name("effect.json").read_text(encoding="utf-8"))
        return saved if isinstance(saved, dict) else {}
    except (OSError, ValueError):
        return {}


def write_effect(table, **changes):
    saved = {**read_effect(table), **changes}
    part = table.with_name("effect.part")
    part.write_text(json.dumps(saved, indent=1) + "\n", encoding="utf-8")
    part.replace(table.with_name("effect.json"))


def read_hold(table):
    """Hold time for the set, in seconds: the review page's choice, else the default."""
    h = read_effect(table).get("hold")
    return h if isinstance(h, (int, float)) and not isinstance(h, bool) and 0 <= h <= 3600 else keyframes.DEFAULT_HOLD


def set_hold(table, hold):
    if isinstance(hold, bool) or not isinstance(hold, (int, float)) or not 0 <= hold <= 3600:
        raise ValueError("hold must be 0 to 3600 seconds")
    write_effect(table, hold=hold)
    return hold


def read_views(table):
    """Views switched on for this set (effect.json next to drops.csv), plus any view a drop
    already uses. A and B are always on."""
    on = {"A", "B"}
    saved = read_effect(table).get("views_on", [])
    if isinstance(saved, list):
        on |= {v for v in saved if v in VIEWS[1:]}
    if table.exists():
        on |= {r["view"] for r in read_rows(table) if r["view"] in VIEWS[1:]}
    return sorted(on)


def set_views(table, on):
    """Save which views are on. Refuses to switch off a view that a drop still uses."""
    on = {v.strip().upper() for v in on} | {"A", "B"}
    if not on <= set(VIEWS[1:]):
        raise ValueError("views are A to H")
    used = {r["view"] for r in read_rows(table)} - {""}
    if used - on:
        missing = ", ".join(sorted(used - on))
        raise ValueError(f"view {missing} is still chosen for some drops; pick another view for them first")
    write_effect(table, views_on=sorted(on))
    return sorted(on)


def set_view(table, time, view):
    """Change one drop's view ("" = the effect's Drop Views rotation). Keeps every other row."""
    if view and view not in read_views(table):
        raise ValueError(f"view {view} is switched off; switch it on first")
    rows = read_rows(table)
    matches = [r for r in rows if r["time"] == time]
    if not matches:
        raise KeyError(time)
    for r in matches:
        r["view"] = view
    write_rows(table, rows)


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


def serve(page, wav, table, port, add=None, choices=None, ready=None):
    """Serve the review page and its audio, and save yes/no and view changes. ready(url) is
    called once the page can be opened."""
    lock = threading.Lock()
    served = {"wav": wav}

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, text, kind="text/plain"):
            body = text.encode()
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            # Another website can't send JSON here without permission, which we never give.
            host = self.headers.get("Host", "").rsplit(":", 1)[0]
            if (self.path not in ("/accept", "/view", "/views", "/hold", "/add-to-evaluation",
                                  "/choose-audio", "/switch-audio", "/remove") or host not in ("localhost", "127.0.0.1")
                    or self.headers.get("Content-Type") != "application/json"):
                return self.reply(403, "not allowed")
            if self.path in ("/choose-audio", "/switch-audio"):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                if not choices:
                    return self.reply(404, "not available")
                try:
                    if self.path == "/choose-audio":
                        return self.reply(200, json.dumps(choices.choose()), "application/json")
                    change = json.loads(body)
                    if not isinstance(change, dict):
                        raise ValueError("bad request")
                    with lock:
                        result = choices.switch(change)
                        served["wav"] = result["wav"]
                    return self.reply(200, json.dumps({"notes": result["notes"], "summary": result["summary"]}),
                                      "application/json")
                except (ValueError, TypeError) as e:
                    return self.reply(400, str(e))
                except (audio.AudioError, OSError) as e:
                    return self.reply(500, str(e))
            if self.path == "/remove":
                try:
                    time = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))["time"]
                    seconds_of(time)
                    with lock:
                        remove_move(table, time)
                    return self.reply(200, "removed")
                except KeyError:
                    return self.reply(404, "there is no camera move at that time")
                except (ValueError, TypeError, AttributeError):
                    return self.reply(400, "bad request")
                except OSError as e:
                    return self.reply(500, str(e))
            if self.path == "/add-to-evaluation":
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
                try:
                    with lock:
                        return self.reply(200, add())
                except (OSError, ValueError) as e:
                    return self.reply(500, str(e))
            if self.path == "/hold":
                try:
                    hold = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))["hold"]
                    with lock:
                        return self.reply(200, json.dumps(set_hold(table, hold)), "application/json")
                except (KeyError, TypeError):
                    return self.reply(400, "bad request")
                except ValueError as e:
                    return self.reply(400, str(e))
                except OSError as e:
                    return self.reply(500, str(e))
            if self.path == "/views":
                try:
                    on = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))["on"]
                    if not isinstance(on, list) or not all(isinstance(v, str) for v in on):
                        raise TypeError
                except (ValueError, KeyError, TypeError):
                    return self.reply(400, "bad request")
                try:
                    with lock:
                        return self.reply(200, json.dumps(set_views(table, on)), "application/json")
                except ValueError as e:
                    return self.reply(409, str(e))
                except OSError as e:
                    return self.reply(500, str(e))
            try:
                change = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                time = change["time"]
                if self.path == "/view":
                    value = change["view"].strip().upper()
                    if value not in VIEWS:
                        raise ValueError
                else:
                    value = change["accept"]
                    if value not in ("yes", "no", "move"):
                        raise ValueError
                seconds_of(time)
            except (ValueError, KeyError, TypeError, AttributeError):
                return self.reply(400, "bad request")
            try:
                with lock:
                    if self.path == "/view":
                        set_view(table, time, value)
                    else:
                        set_accept(table, time, value, change.get("add") is True)
            except KeyError:
                return self.reply(404, "this time is not in drops.csv")
            except ValueError as e:
                return self.reply(409, str(e))
            except OSError as e:
                return self.reply(500, str(e))
            self.reply(200, "saved")

        def do_GET(self):
            if self.path == "/audio-choices":
                if not choices:
                    return self.reply(404, "not available")
                try:
                    return self.reply(200, json.dumps(choices.options()), "application/json")
                except (audio.AudioError, OSError, ValueError) as e:
                    return self.reply(500, str(e))
            if self.path == "/hold":
                return self.reply(200, json.dumps(read_hold(table)), "application/json")
            if self.path == "/views":
                try:
                    return self.reply(200, json.dumps(read_views(table)), "application/json")
                except (OSError, KeyError, ValueError, AttributeError) as e:
                    return self.reply(500, f"drops.csv is missing or damaged ({e})")
            if self.path == "/accept":
                try:
                    return self.reply(200, json.dumps(read_rows(table)), "application/json")
                except (OSError, KeyError, ValueError, AttributeError) as e:
                    return self.reply(500, f"drops.csv is missing or damaged ({e})")
            route = {"/": (page, "text/html; charset=utf-8"),
                     "/audio.wav": (served["wav"], "audio/wav")}.get(self.path.split("?")[0])
            if not route:
                return self.send_error(404)
            path, kind = route
            size = path.stat().st_size
            start, end = 0, size - 1
            # Browsers need byte ranges to jump around in the audio.
            m = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
            if m:
                start, end = int(m[1]), min(int(m[2] or end), end)
                if start > end:
                    return self.send_error(416)
            self.send_response(206 if m else 200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "no-store")
            if m:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            try:
                with open(path, "rb") as f:
                    f.seek(start)
                    left = end - start + 1
                    while left and (data := f.read(min(left, 1 << 18))):
                        self.wfile.write(data)
                        left -= len(data)
            except (BrokenPipeError, ConnectionResetError):
                pass  # the browser jumped elsewhere

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"Review page: http://localhost:{server.server_port}  (Ctrl-C to stop)", flush=True)
        if ready:
            ready(f"http://localhost:{server.server_port}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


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
            return print(add_to_evaluation(out, source))
        if a.review:
            if not (out / "settings.json").exists() or not table.exists():
                p.error("no results yet; run without --review first")
            wav = reopen(source, out)
            return serve(out / "review.html", wav, table, a.port, lambda: add_to_evaluation(out, source),
                         AudioChoices(source, out))

        result = analyze(source, out, a.audio, a.kind, a.offset, a.force, a.settings)
    except audio.AudioError as e:
        sys.exit(f"error: {e}")
    print("\n".join(result["notes"]), file=sys.stderr)
    print(result["summary"])


if __name__ == "__main__":
    main()
