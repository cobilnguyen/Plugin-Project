"""Check timing and false hits on generated audio with a drop at a known time.

    .venv/bin/python tests/phase1/test_synthetic.py [hours, default 1]

A 5-minute pattern repeats. It has one real drop and four things that must be ignored.
"""
import resource
import sys
import tempfile
import time
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Program"))
from finder.audio import RATE  # noqa: E402
from finder.detectors.bass_rms import Settings, envelopes, find_drops  # noqa: E402

LENGTH, DROP = 300, 200.123
hours = float(sys.argv[1]) if len(sys.argv) > 1 else 1
t = np.arange(LENGTH * RATE) / RATE
beat = (t - DROP) % 0.5  # 120 bpm, with a kick exactly on the drop
bass = .3 * np.sin(2 * np.pi * 55 * beat) * np.exp(-beat / .15)
rest = np.random.default_rng(1).normal(0, .03, len(t))
level = np.ones(len(t))
level[(t >= 60) & (t < 62)] = .01                          # quick bass swap: "short" only
slow = (t >= 100) & (t < 120)
level[slow] = 10 ** ((np.clip((t[slow] - 108) / 12, 0, 1) * 30 - 30) / 20)  # slow fade-in
level[(t >= DROP - 16) & (t < DROP)] = .01                 # real breakdown, then drop
mix = bass * level + rest
mids = (t >= 150) & (t < 170)                              # bass goes, then returns without sub
mix[mids] = rest[mids] + np.where(t[mids] < 160, .01 * bass[mids],
                                  .3 * np.sin(2 * np.pi * 120 * beat[mids]) * np.exp(-beat[mids] / .15))
mix[(t >= 250) & (t < 260)] *= .1                          # whole sound dips, not just bass
pattern = (np.clip(mix, -1, 1) * 32767).astype("<i2").tobytes()

with tempfile.TemporaryDirectory() as folder:
    path = Path(folder) / "set.wav"
    copies = round(hours * 3600 / LENGTH)
    with wave.open(str(path), "wb") as w:
        w.setparams((1, 2, RATE, 0, "NONE", ""))
        for _ in range(copies):
            w.writeframes(pattern)
    start = time.time()
    drops, _ = find_drops(envelopes(path), Settings())
    took = time.time() - start

expected = np.arange(copies) * LENGTH + DROP
got = np.array([d["seconds"] for d in drops if d["breakdown"] == "long"])
other = {round(d["seconds"] % LENGTH) for d in drops if d["breakdown"] != "long"}
assert other <= {62}, f"unexpected extra candidates at {other} s in the pattern"
assert len(got) == len(expected), f"expected {len(expected)} drops, got {len(got)}: {got[:8]}"
error = np.abs(got - expected).max() * 1000
assert error <= 50, f"worst timing error {error:.0f} ms"
print(f"OK: {hours:g} h, {len(got)} drops, no false hits, worst timing error {error:.0f} ms, "
      f"{took:.0f} s, peak memory {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.0f} MB")
