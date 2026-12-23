"""Check syncing a separate audio file, with files made from the video's own audio.

    .venv/bin/python tests/phase2/test_sync.py [--full] [video, default ~/Desktop/HeTheySet.mp4]

Each test file is a stretch of the video's audio with a known start and clock drift,
then changed so it doesn't match sample for sample: a different tone balance, room
echo, noise and a gain change. Sync must recover the map within 1 ms everywhere, and
must refuse a file that isn't the same set. --full adds a file covering the whole set.
This shows the method works and holds over length; it doesn't replace a check with a
real mixer recording against camera audio.
"""
import sys
import time
import wave
from pathlib import Path

import numpy as np

from tools import BUILD, audio

from finder import sync  # noqa: E402  (tools puts the project on the path)

R = audio.RATE
TOL_MS = 1.0
made = []  # synced copies in the cache, removed at the end


def make_file(ref, out, start, seconds, drift_ppm, seed=1, shuffle=False):
    """file(tau) = video audio at start + (1 + drift) * tau, then altered."""
    rng = np.random.default_rng(seed)
    r = audio.Reader(ref)
    b = drift_ppm * 1e-6
    n = int(seconds * R)
    block, pad = 60 * R, R
    echo = rng.standard_normal(int(0.4 * R)) * np.exp(-np.arange(int(0.4 * R)) / (0.08 * R))
    echo[0] = 8.0
    echo /= np.abs(echo).sum() / 4
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(R)
        order = rng.permutation(max(n // block, 1)) if shuffle else None
        for k, n0 in enumerate(range(0, n, block)):
            src0 = (order[k % len(order)] * block) if shuffle else n0
            idx = np.arange(src0 - pad, src0 + block + pad)
            p = (start + (1 + b) * idx / R) * R
            a0 = int(np.floor(p.min())) - 1
            x = r.read(a0, int(np.ceil(p.max())) + 2).astype(np.float64)
            y = np.interp(p - a0, np.arange(len(x)), x)
            m = len(y) + len(echo)
            spec = np.fft.rfft(y, m) * np.fft.rfft(echo, m)
            f = np.fft.rfftfreq(m, 1 / R)
            spec *= np.where(f < 150, 2.0, 1.0) * np.where(f > 3000, 0.3, 1.0)  # more bass, duller top
            y = np.fft.irfft(spec, m)[:len(y)] * 0.5
            y += rng.standard_normal(len(y)) * 0.01
            y = y[pad:pad + min(block, n - n0)]
            w.writeframes((np.clip(y, -1, 1 - 1 / 32768) * 32768).round().astype("<i2").tobytes())
    r.close()


def run(name, video, ref, start, seconds, drift, failures, **kw):
    path = BUILD / f"sync-{name}.wav"
    make_file(ref, path, start, seconds, drift, **kw)
    t0 = time.time()
    choice = audio.Choice(path, separate=True)
    wav, info = audio.prepare(choice, video)
    s = info["sync"]
    knots = np.array(json_knots(video, choice), float)
    tau = np.linspace(0, seconds, 200)
    truth = start + (1 + drift * 1e-6) * tau
    err = np.abs(sync.video_time(knots, tau) - truth).max() * 1000
    ok = err < TOL_MS
    print(f"{'ok  ' if ok else 'FAIL'}  {name}: start {start:+.3f} s, drift {drift:+.0f} ppm -> found "
          f"{s['offset']:+.4f} s, {s['drift_ppm']:+.1f} ppm, {s['used']}/{s['checkpoints']} checkpoints, "
          f"{s['mode']}; worst map error {err:.3f} ms ({time.time() - t0:.0f} s)")
    if not ok:
        failures.append(name)
    made.append(wav)
    return wav


def json_knots(video, choice):
    """The knots prepare() used, from its cached sync result."""
    import json
    shift = audio.timing_shift(choice.file, choice.track)
    mono = audio.own_timeline(choice, shift)
    return json.loads((audio.CACHE / f"{audio._stat_key(video)}-sync-{mono.stem}-{sync.VERSION}.json").read_text())["knots"]


def main():
    args = [a for a in sys.argv[1:] if a != "--full"]
    video = Path(args[0] if args else "~/Desktop/HeTheySet.mp4").expanduser().resolve()
    ref, _ = audio.prepare(audio.Choice(video), video)
    length = audio.Reader(ref).frames / R
    BUILD.mkdir(parents=True, exist_ok=True)
    failures = []

    run("10min-late", video, ref, 612.345, 600, +40, failures)
    run("starts-before-video", video, ref, -30.5, 900, -25, failures)
    run("short-90s", video, ref, 3000.0, 90, 0, failures)
    if "--full" in sys.argv:
        run("whole-set", video, ref, 3.21, length - 10, +60, failures)

    # Not the same set: the same audio cut into shuffled minutes must be refused or fail
    # to line up anywhere near a real map.
    path = BUILD / "sync-shuffled.wav"
    make_file(ref, path, 0, 1200, 0, shuffle=True, seed=7)
    try:
        audio.prepare(audio.Choice(path, separate=True), video)
        print("FAIL  shuffled file was synced instead of refused")
        failures.append("shuffled")
    except sync.SyncError as e:
        print(f"ok    shuffled file refused: {e}")

    # A given offset is used as it is.
    path = BUILD / "sync-10min-late.wav"
    wav, info = audio.prepare(audio.Choice(path, separate=True), video, offset=612.345)
    made.append(wav)
    r = audio.Reader(wav)
    got = r.read(int(700 * R), int(700 * R) + 10)
    f = audio.Reader(path)
    want = f.read(round((700 - 612.345) * R), round((700 - 612.345) * R) + 10)
    ok = info["sync"]["mode"] == "given offset" and np.allclose(got, want, atol=2e-4)
    print(f"{'ok  ' if ok else 'FAIL'}  --offset 612.345 places the file as given")
    if not ok:
        failures.append("offset")

    for p in made:
        p.unlink(missing_ok=True)
    for p in BUILD.glob("sync-*.wav"):
        stem = audio._stat_key(p)
        for c in audio.CACHE.glob(f"*{stem}*"):
            c.unlink()
        p.unlink()
    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'All passed'}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
