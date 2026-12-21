#!/usr/bin/env python3
"""Drop Finder: find bass drops in a DJ set and write drops.csv plus a review page.

    .venv/bin/python drop_finder.py ~/Desktop/HeTheySet.mp4

See SPEC.md section 5. Phase 1: camera audio only (macOS, uses afconvert).
"""
import argparse
import csv
import html
import json
import re
import shlex
import subprocess
import sys
import threading
import wave
from dataclasses import asdict, dataclass, fields
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

RATE = 12000  # analysis sample rate: plenty for bass and for judging "the rest"
HOP = 120     # 10 ms
FPS = RATE // HOP  # envelope frames per second
BASS = (30, 150)
SUB = (30, 60)
REST = (150, 5500)
CACHE = Path.home() / "Library/Caches/drop-finder"
VERSION = "1.1"  # change whenever detection changes, so results show what made them


@dataclass
class Settings:
    """Camera-audio values. All levels are dB relative to the local typical level."""
    fast: float = 0.4          # seconds: the RMS that must spike
    guard: float = 0.5         # the baseline stops this long before "now"
    # Searches, surest first: name, baseline seconds, breakdown level the baseline must
    # be at or below, and dB the spike must rise above it.
    searches: tuple = (("long", 8.0, -8.0, 9.0), ("medium", 4.0, -6.0, 6.0),
                       ("short", 2.0, -6.0, 6.0))
    high: float = -4.0         # the spike must reach this
    sub_high: float = -8.0     # sub-bass only has to reach this
    jump: float = 4.0          # dB the peaks must jump in about a second
    sustain: float = 4.0       # seconds the bass must last
    sustain_share: float = 0.65  # allows short gaps in a syncopated bassline
    balance: float = 4.0       # dB the bass must gain against the rest of the sound
    min_gap: float = 8.0       # seconds between drops
    ref_window: float = 300.0  # seconds used to judge the typical level

    def save(self, path):
        data = {"detector_version": VERSION, **asdict(self)}
        path.write_text(json.dumps(data, indent=2) + "\n")

    @classmethod
    def load(cls, path):
        """Read settings from JSON. Anything left out keeps its default."""
        data = json.loads(Path(path).read_text())
        data.pop("detector_version", None)
        known = {f.name for f in fields(cls)}
        if unknown := set(data) - known:
            raise ValueError(f"unknown settings in {path}: {', '.join(sorted(unknown))}")
        if "searches" in data:
            data["searches"] = tuple((str(n), float(b), float(lo), float(d))
                                     for n, b, lo, d in data["searches"])
        return cls(**{k: v if k == "searches" else float(v) for k, v in data.items()})


def extract_audio(source):
    """Extract mono 12 kHz audio once, and reuse it while the source is unchanged."""
    st = source.stat()
    out = CACHE / f"{source.stem}-{st.st_size}-{int(st.st_mtime)}.wav"
    if not out.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        part = out.with_suffix(".part")
        print("Extracting audio...", file=sys.stderr)
        subprocess.run(["afconvert", str(source), str(part), "-f", "WAVE",
                        "-d", f"LEI16@{RATE}", "-c", "1", "--mix"], check=True)
        part.rename(out)
    return out


def envelopes(path):
    """Mean power every 10 ms for the bass, sub-bass and the rest, read a minute at a time."""
    block, pad = 60 * RATE, RATE
    out = []
    with wave.open(str(path)) as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (RATE, 1, 2):
            raise ValueError(f"expected {RATE} Hz mono 16-bit: {path}")
        n = w.getnframes() // HOP * HOP
        for start in range(0, n, block):
            end = min(start + block, n)
            a, b = max(0, start - pad), min(n, end + pad)
            w.setpos(a)
            x = np.frombuffer(w.readframes(b - a), "<i2").astype(np.float32) / 32768
            spectrum = np.fft.rfft(x)
            f = np.fft.rfftfreq(len(x), 1 / RATE)
            bands = []
            for lo, hi in (BASS, SUB, REST):
                # Zero-phase band-pass, so the filter doesn't delay the drop.
                gain = (np.clip((f - lo * .85) / (lo * .15), 0, 1)
                        * np.clip((hi * 1.15 - f) / (hi * .15), 0, 1))
                y = np.fft.irfft(spectrum * gain, len(x))[start - a:end - a]
                bands.append((y * y).reshape(-1, HOP).mean(1))
            out.append(np.array(bands))
    return np.concatenate(out, axis=1)


def db(power):
    return 10 * np.log10(power + 1e-9)


def smooth(x, frames):
    """Centred moving average that shrinks at the ends."""
    c = np.concatenate(([0.0], np.cumsum(x, dtype=np.float64)))
    i = np.arange(len(x))
    a = np.maximum(i - frames // 2, 0)
    b = np.minimum(i - frames // 2 + frames, len(x))
    return (c[b] - c[a]) / (b - a)


def typical_level(level, window):
    """Local loud level: 75th percentile over the surrounding window, once a second."""
    sec = level[::FPS]
    half = int(window / 2)
    ref = [np.percentile(sec[max(0, i - half):i + half + 1], 75) for i in range(len(sec))]
    return np.interp(np.arange(len(level)) / FPS, np.arange(len(sec)), ref)


def first_hit(bass, rise, s):
    """Start of the first strong hit near the rise, on the 10 ms (unsmoothed) curve."""
    a = max(0, rise - int(.5 * FPS))
    after = bass[rise:rise + int(s.sustain * FPS)]
    strong = np.percentile(after, 90) / 4  # within 6 dB of the kicks that follow
    hits = np.flatnonzero(bass[a:rise + int(.5 * FPS)] >= strong)
    return a + int(hits[0]) if len(hits) else rise


def fast_level(power, s):
    """Fast RMS in dB against the local typical level, and that typical level."""
    fast = db(smooth(power, int(s.fast * FPS)))
    typical = typical_level(fast, s.ref_window)
    return fast - typical, typical


def baseline(power, typical, seconds, s):
    """Slow trailing RMS, in dB against the local typical level."""
    c = np.concatenate(([0.0], np.cumsum(power, dtype=np.float64)))
    end = np.maximum(np.arange(len(power)) - int(s.guard * FPS), 1)
    start = np.maximum(end - int(seconds * FPS), 0)
    return db((c[end] - c[start]) / (end - start)) - typical


def find_drops(power, s, log=None):
    """A drop is a fast RMS spike above a baseline low enough to mean a breakdown.

    Bass and sub-bass must both spike, then the bass must last and must have gained on
    the rest of the sound. Each search uses a shorter baseline, so it finds shorter
    breakdowns. Returns the drops, and the fast and slowest bass curves. If log is a
    list, every rejected candidate is added to it with the reason.
    """
    bass, sub, rest = power
    fast, typical = fast_level(bass, s)
    sub_fast, sub_typical = fast_level(sub, s)
    balance = db(smooth(bass, int(s.fast * FPS))) - db(smooth(rest, int(s.fast * FPS)))
    last_n, half = int(s.sustain * FPS), FPS // 2
    kept, first_slow = [], None
    for name, seconds, low, delta in s.searches:
        slow = baseline(bass, typical, seconds, s)
        sub_slow = baseline(sub, sub_typical, seconds, s)
        first_slow = slow if first_slow is None else first_slow
        # Sub-bass confirms: it must spike too, within half a second, but only has to leave
        # the breakdown zone, because many tracks carry their weight above 60 Hz.
        sub_hit = (sub_slow <= low) & (sub_fast >= s.sub_high) & (sub_fast - sub_slow >= delta)
        hit = ((slow <= low) & (fast >= s.high) & (fast - slow >= delta)
               & (smooth(sub_hit, FPS + 1) > 1e-6))
        slow_n = int((seconds + s.guard) * FPS)
        found = []
        def reject(why):
            if log is not None:
                log.append((i / FPS, name, why))

        for i in np.flatnonzero(hit[1:] & ~hit[:-1]) + 1:
            if i < max(slow_n, FPS) or i + last_n > len(fast):
                reject("too near the start or end")
                continue
            # The baseline lags behind a slow fade-in, which then looks like a spike. So
            # the half-second peaks must also jump within about a second.
            if (jump := fast[i:i + half].max() - fast[i - 2 * half:i - half].max()) < s.jump:
                reject(f"peaks jump only {jump:.0f} dB (need {s.jump:.0f})")
                continue
            after = slice(i, i + last_n)
            lasting = float(np.mean(fast[after] >= s.high))
            gained = np.median(balance[after]) - np.median(balance[i - slow_n:i])
            if lasting < s.sustain_share:
                reject(f"bass lasts {lasting:.0%} (need {s.sustain_share:.0%})")
                continue
            if gained < s.balance:
                reject(f"gains {gained:.0f} dB on the rest of the sound (need {s.balance:.0f})")
                continue
            rise = float(fast[i:i + FPS].max() - slow[i])
            sub_rise = float(sub_fast[i:i + FPS].max() - sub_slow[i])
            # Strength of the weaker spike: 6 dB scores 0, and 18 dB or more scores 1.
            strength = float(np.clip((min(rise, sub_rise) - 6) / 12, 0, 1)) * lasting
            found.append({"seconds": first_hit(bass, i, s) / FPS, "breakdown": name,
                          "strength": round(strength, 2),
                          "rise": round(rise, 1), "sub_rise": round(sub_rise, 1)})
        # Strongest first, and never in place of a drop from a surer search.
        for d in sorted(found, key=lambda d: -d["strength"]):
            if all(abs(d["seconds"] - k["seconds"]) >= s.min_gap for k in kept):
                kept.append(d)
            elif log is not None:
                log.append((d["seconds"], d["breakdown"], f"within {s.min_gap:g} s of a stronger drop"))
    return sorted(kept, key=lambda d: d["seconds"]), (fast, first_slow)


def clock(t):
    ms = round(t * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02}.{ms % 1000:03}"


def seconds_of(text):
    h, m, sec = text.split(":")
    return int(h) * 3600 + int(m) * 60 + float(sec)


def merge(drops, earlier):
    """Rows for drops.csv. Earlier rows are kept as they are; new drops are added.

    A blank accept means "not reviewed yet", and doesn't move the camera. In a first run
    the surest drops start as yes. After a review, only the owner's choices count.
    """
    rows = [dict(r) for r in earlier]
    old = [seconds_of(r["time"]) for r in earlier]
    for d in drops:
        if all(abs(d["seconds"] - t) > 2 for t in old):
            sure = d["breakdown"] == "long" and not earlier
            rows.append({"time": clock(d["seconds"]), "accept": "yes" if sure else "", "hold": ""})
    for r in rows:
        near = min(drops, key=lambda d: abs(d["seconds"] - seconds_of(r["time"])), default=None)
        same = near and abs(near["seconds"] - seconds_of(r["time"])) <= 2
        r["breakdown"] = near["breakdown"] if same else "none"
        r["rise"], r["sub_rise"] = (near["rise"], near["sub_rise"]) if same else (None, None)
    return sorted(rows, key=lambda r: seconds_of(r["time"]))


FIELDS = ["time", "breakdown", "accept", "hold"]


def read_rows(table):
    with open(table, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        seconds_of(r["time"])  # fail early on a damaged file
        r["accept"] = (r.get("accept") or "").strip().lower()
        r["hold"] = (r.get("hold") or "").strip()
    return rows


def write_rows(table, rows):
    part = table.with_suffix(".part")
    with open(part, "w", newline="") as f:
        w = csv.DictWriter(f, FIELDS, extrasaction="ignore", restval="")
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: seconds_of(r["time"])))
    part.replace(table)  # all or nothing, so a crash can't leave half a file


def write_page(path, source, audio, rows, curves, s):
    step = FPS // 10
    n = len(curves[0]) // step * step
    curve, slow = (np.clip(c[:n].reshape(-1, step).mean(1), -40, 10).round().astype(int).tolist()
                   for c in curves)
    data = {"curve": curve, "slow": slow, "low": s.searches[0][2], "high": s.high,
            "drops": [{"seconds": seconds_of(r["time"]), **{k: r[k] for k in
                       ("time", "breakdown", "accept", "hold", "rise", "sub_rise")}} for r in rows]}
    page = (Path(__file__).parent / "review_template.html").read_text()
    page = (page.replace("__NAME__", html.escape(source.name))
            .replace("__TABLE__", html.escape(str(path.with_name("drops.csv").resolve())))
            .replace("__COMMAND__", html.escape(review_command(source)))
            .replace("__AUDIO__", html.escape(audio.as_uri()))
            .replace("__DATA__", json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")))
    path.write_text(page)


def review_command(source):
    here = Path(__file__).resolve().parent
    return shlex.join([str(here / ".venv/bin/python"), str(here / "drop_finder.py"),
                       str(source), "--review"])


def set_accept(table, time, accept, add=False):
    """Change one drop's accept value, or add a drop. Keeps every other row."""
    rows = read_rows(table)
    matches = [r for r in rows if r["time"] == time]
    if not matches:
        if not add:
            raise KeyError(time)
        matches = [{"time": clock(seconds_of(time)), "breakdown": "none"}]
        rows += matches
    for r in matches:
        r["accept"] = accept
    write_rows(table, rows)


def serve(page, audio, table, port):
    """Serve the review page and its audio, and save yes/no changes. This Mac only."""
    lock = threading.Lock()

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
            if (self.path != "/accept" or host not in ("localhost", "127.0.0.1")
                    or self.headers.get("Content-Type") != "application/json"):
                return self.reply(403, "not allowed")
            try:
                change = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                time, accept = change["time"], change["accept"]
                if accept not in ("yes", "no"):
                    raise ValueError
                seconds_of(time)
            except (ValueError, KeyError, TypeError, AttributeError):
                return self.reply(400, "bad request")
            try:
                with lock:
                    set_accept(table, time, accept, change.get("add") is True)
            except KeyError:
                return self.reply(404, "this time is not in drops.csv")
            except (OSError, ValueError) as e:
                return self.reply(500, str(e))
            self.reply(200, "saved")

        def do_GET(self):
            if self.path == "/accept":
                try:
                    return self.reply(200, json.dumps(read_rows(table)), "application/json")
                except (OSError, KeyError, ValueError, AttributeError) as e:
                    return self.reply(500, f"drops.csv is missing or damaged ({e})")
            route = {"/": (page, "text/html; charset=utf-8"),
                     "/audio.wav": (audio, "audio/wav")}.get(self.path)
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
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def main():
    p = argparse.ArgumentParser(description="Find bass drops in a DJ set.")
    p.add_argument("source", type=Path, help="video or audio file")
    p.add_argument("-o", "--out", type=Path, help="output folder (default: output/<name>)")
    p.add_argument("--force", action="store_true", help="start again: discard the choices in an existing drops.csv")
    p.add_argument("--review", action="store_true",
                   help="review existing results in a browser and switch drops between yes and no")
    p.add_argument("--port", type=int, default=8360, help="port for --review")
    p.add_argument("--settings", type=Path, help="JSON file of detector settings (see settings.json in any output folder)")
    a = p.parse_args()
    source = a.source.expanduser().resolve()
    if not source.is_file():
        p.error(f"no such file: {source}")
    out = a.out or Path(__file__).resolve().parent / "output" / source.stem
    table = out / "drops.csv"
    if a.review:
        if not (out / "review.html").exists() or not table.exists():
            p.error("no results yet; run without --review first")
        return serve(out / "review.html", extract_audio(source), table, a.port)
    earlier = read_rows(table) if table.exists() and not a.force else []

    s = Settings.load(a.settings) if a.settings else Settings()
    audio = extract_audio(source)
    drops, curves = find_drops(envelopes(audio), s)
    out.mkdir(parents=True, exist_ok=True)
    rows = merge(drops, earlier)
    write_rows(table, rows)
    s.save(out / "settings.json")
    write_page(out / "review.html", source, audio, rows, curves, s)
    count = {v: sum(r["accept"] == v for r in rows) for v in ("yes", "no", "")}
    print(f"{len(rows)} drops -> {out}\n{count['yes']} yes, {count['no']} no, {count['']} to review")


if __name__ == "__main__":
    main()
