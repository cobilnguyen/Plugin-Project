"""Experiment: does an STFT "highs cut out, then everything hits" rule help find drops?

    .venv/bin/python tests/phase1/flux_experiment.py ~/Desktop/HeTheySet.mp4 tests/phase1/hethey_drops.txt

The rule: 2-10 kHz is busy, falls by at least DEPTH dB for a half-beat or a beat, then a
transient hits most frequency bands at once. Tested alone and with the RMS detector.
"""
import subprocess
import sys
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Program"))
from finder import audio  # noqa: E402
from finder.detectors import bass_rms as bd  # noqa: E402
from finder.drops_csv import clock  # noqa: E402


def analysis_audio(source):
    return audio.prepare(audio.parse(None, source), source)[0]

RATE, HOP, SIZE = 24000, 240, 1024  # 10 ms hop, 43 ms window
EDGES = [30, 150, 500, 2000, 4000, 6500, 10000]
FPS = RATE // HOP
GAPS = (0.24, 0.48)  # half-beat and beat at 125 bpm


def extract(source):
    base = analysis_audio(source)
    out = base.with_name(base.stem + "-24k.wav")
    if not out.exists():
        part = out.with_suffix(".part")
        subprocess.run(["afconvert", str(source), str(part), "-f", "WAVE",
                        "-d", f"LEI16@{RATE}", "-c", "1", "--mix"], check=True)
        part.rename(out)
    return out


def stft(read, frames):
    """Power and spectral flux (mean dB rise over 30 ms) in each band, every 10 ms."""
    f = np.fft.rfftfreq(SIZE, 1 / RATE)
    bands = [np.flatnonzero((f >= a) & (f < b)) for a, b in zip(EDGES, EDGES[1:])]
    window = np.hanning(SIZE).astype("f4")

    def block(s):
        e = min(s + 3000, frames)
        x = read((s - 3) * HOP - SIZE // 2, (e - 1) * HOP + SIZE // 2)
        m = np.abs(np.fft.rfft(np.lib.stride_tricks.sliding_window_view(x, SIZE)[::HOP] * window))
        level = 20 * np.log10(m + 1e-3)
        flux = np.maximum(level[3:] - level[:-3], 0)
        return np.array([(m[3:, b] ** 2).sum(1) for b in bands]
                        + [flux[:, b].mean(1) for b in bands], "f4")

    with ThreadPoolExecutor(4) as pool:
        out = np.concatenate(list(pool.map(block, range(0, frames, 3000))), 1)
    return out[:len(bands)], out[len(bands):]


def wav_reader(path):
    with wave.open(str(path)) as w:
        n = w.getnframes()

    def read(a, b):
        p, q = max(a, 0), min(b, n)
        with wave.open(str(path)) as w:
            w.setpos(p)
            x = np.frombuffer(w.readframes(q - p), "<i2").astype("f4") / 32768
        return np.pad(x, (p - a, b - q))
    return read, n // HOP


def scores(power, flux):
    """Per frame: depth of a highs gap ending here, and bands spiking just after."""
    highs = power[3:].sum(0)
    db = 10 * np.log10(highs + 1e-6)
    n = len(db)
    c = np.concatenate(([0.0], np.cumsum(highs, dtype=float)))
    i = np.arange(n)

    def mean_db(a, b):  # mean level of frames a..b before now
        lo, hi = np.maximum(i - a, 0), np.maximum(i - b, 0)
        return 10 * np.log10((c[hi] - c[lo]) / np.maximum(hi - lo, 1) + 1e-6)

    depth = np.full(n, -99.0)
    typical = np.interp(i, i[::FPS], bd.typical_level(db, 300)[::FPS])
    for gap in GAPS:
        g = int(gap * FPS)
        before = mean_db(g + 4 * FPS + 5, g + 5)
        busy = before >= typical - 6
        # Leave out 40 ms at the end, where the STFT window already sees the hit.
        depth = np.maximum(depth, np.where(busy, before - mean_db(g, 4), -99))
    strong = np.array([f >= np.percentile(f, 95) for f in flux])
    near = np.array([np.convolve(s, np.ones(13), "same") > 0.5 for s in strong])  # +-60 ms
    return depth, near.sum(0)


def events(depth, spikes, minimum, bands=5):
    """Times where the whole pattern happens, strongest first within 20 s."""
    hits = np.flatnonzero((depth >= minimum) & (spikes >= bands))
    kept = []
    for i in hits[np.argsort(-depth[hits])]:
        if all(abs(i - k) >= 20 * FPS for k in kept):
            kept.append(i)
    return np.sort(np.array(kept, float)) / FPS


def with_bass(times, fast, s):
    """Keep events where the bass also cuts out in the gap, then returns and lasts."""
    kept = []
    for t in times:
        i = int(t * FPS)
        after = fast[i + FPS // 4:i + FPS // 4 + int(s.sustain * FPS)]
        if fast[max(i - FPS // 2, 0):i + 10].min() <= s.low and np.mean(after >= s.high) >= s.sustain_share:
            kept.append(t)
    return np.array(kept)


def near(times, t, tolerance=2.0):
    return len(times) > 0 and np.abs(np.asarray(times) - t).min() <= tolerance


def self_test():
    """A generated drop with exactly this pattern must be found, and only there."""
    t = np.arange(120 * RATE) / RATE
    rng = np.random.default_rng(2)
    x = rng.normal(0, .05, len(t)).astype("f4")
    beat = (t % .48)
    x += (.4 * np.sin(2 * np.pi * 55 * beat) * np.exp(-beat / .1)).astype("f4")
    hit = 60.0
    x[(t >= hit - .48) & (t < hit)] *= .005
    burst = (t >= hit) & (t < hit + .1)
    x[burst] += rng.normal(0, .3, burst.sum())
    frames = len(x) // HOP

    def read(a, b):
        return np.pad(x[max(a, 0):min(b, len(x))], (max(-a, 0), max(b - len(x), 0)))
    found = events(*scores(*stft(read, frames)), 15)
    assert len(found) == 1 and abs(found[0] - hit) < .1, found
    print(f"Self-test OK: generated drop at {hit:.2f} s found at {found[0]:.2f} s")


def main():
    self_test()
    source = Path(sys.argv[1]).expanduser().resolve()
    marked = []
    for line in open(sys.argv[2]).read().split():
        h, m, s = map(int, line.split(":"))
        marked.append(h * 3600 + m * 60 + s)
    marked = np.array(marked)
    drops, (fast, _) = bd.find_drops(
        bd.envelopes(analysis_audio(source)),
        # The detector as it was for this experiment: long breakdowns only.
        bd.Settings(searches=bd.Settings().searches[:1], min_gap=20))
    rms = np.array([d["seconds"] for d in drops])
    sure = np.array([d["seconds"] for d in drops if d["strength"] >= .5])
    depth, spikes = scores(*stft(*wav_reader(extract(source))))
    length = len(depth) / FPS
    count = lambda times: sum(near(times, m) for m in marked)  # noqa: E731

    print(f"RMS alone: {count(rms)}/9 marked, {len(rms)} candidates "
          f"({count(sure)}/9, {len(sure)} pre-marked yes)\n")
    print("depth | flux alone: marked, events, by chance | RMS AND flux | RMS OR flux")
    for minimum in (3, 6, 10, 15, 20):
        e = events(depth, spikes, minimum)
        chance = len(marked) * min(1, len(e) * 4 / length)
        both = [t for t in rms if near(e, t)]
        extra = [t for t in e if not near(rms, t)]
        print(f"{minimum:3} dB | {count(e)}/9 {len(e):4} {chance:5.1f} | {count(both)}/9 of {len(both):2}"
              f" | {count(list(rms) + extra)}/9 of {len(rms) + len(extra)}")

    # Being within 2 s isn't enough: a fill just before a drop also has this pattern.
    e = events(depth, spikes, 10)
    print("\nSeconds from the bass hit (or the marked time, if RMS missed it) to the 10 dB flux event:")
    for m in marked:
        t = rms[np.abs(rms - m).argmin()] if near(rms, m) else m
        if near(e, m):
            print(f"  {clock(m)[:8]}  {e[np.abs(e - t).argmin()] - t:+.2f}")
    print("\ndepth | flux with a bass cut: marked, events, by chance | RMS OR that | added to RMS")
    for minimum in (6, 8, 10, 12, 15):
        e = with_bass(events(depth, spikes, minimum), fast, bd.Settings())
        extra = [t for t in e if not near(rms, t, 20)]
        print(f"{minimum:3} dB | {count(e)}/9 {len(e):3} {len(marked) * len(e) * 4 / length:4.1f} | "
              f"{count(list(rms) + extra)}/9 of {len(rms) + len(extra)} | "
              + " ".join(clock(t)[:8] for t in extra))
        weak = [d for d in drops if d["strength"] < .5 and near(e, d["seconds"])]
        print("       weak RMS drops it backs up:", " ".join(clock(d["seconds"])[:8] for d in weak) or "none")

    def at(t, r=.5):
        w = slice(int((t - r) * FPS), int((t + r) * FPS))
        return depth[w].max(), spikes[w].max()
    print("\nWithin 0.5 s of each drop: deepest gap, bands spiking (of 6)")
    for m in marked:
        t = rms[np.abs(rms - m).argmin()] if near(rms, m) else m
        d, k = at(t, .5 if near(rms, m) else 1.5)
        print(f"  {clock(m)[:8]}  {d:5.1f} dB  {k}{'' if near(rms, m) else '  (missed by RMS)'}")
    others = [t for t in rms if not near(marked, t)]
    random = np.random.default_rng(3).uniform(10, length - 10, 2000)
    for name, group in (("marked, found by RMS", [t for t in rms if near(marked, t)]),
                        ("other RMS candidates", others), ("random moments", random)):
        v = np.array([at(t) for t in group])
        print(f"  {name:21} median gap {np.median(v[:, 0]):4.1f} dB, "
              f">=10 dB {np.mean(v[:, 0] >= 10):4.0%}, 5+ bands {np.mean(v[:, 1] >= 5):4.0%}")


if __name__ == "__main__":
    main()
