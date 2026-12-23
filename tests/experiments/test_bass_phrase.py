"""Checks the experimental bass_phrase detector on made-up bass envelopes with known answers.
A second or two.

    .venv/bin/python tests/experiments/test_bass_phrase.py

Each case: kicks, a breakdown with no kicks, then kicks again from the drop. Checks that
bass_phrase finds exactly bass_rms's drops, and that its tempo, on-beat, breakdown length,
phrase and grid-agreement measurements match what was made.
"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Program"))
from finder.detectors import bass_phrase, bass_rms  # noqa: E402
from finder.detectors.bass_rms import FPS  # noqa: E402

failures = []


def check(ok, label):
    print(("ok    " if ok else "FAIL  ") + label)
    if not ok:
        failures.append(label)


def envelope(sections):
    """Bass, sub-bass and rest power every 10 ms. sections: (beats, bpm_from, bpm_to, kicks)."""
    times, t = [], 4.0  # 4 s of quiet first
    marks = []
    for beats, a, b, kicks in sections:
        marks.append(t)
        for n in range(beats):
            bpm = a + (b - a) * n / max(beats - 1, 1)
            if kicks:
                times.append(t)
            t += 60 / bpm
    marks.append(t)
    n = int((t + 4) * FPS)
    bass = np.full(n, 1e-5)
    k = np.arange(int(0.3 * FPS))
    for x in times:
        i = int(round(x * FPS))
        bass[i:i + len(k)] += np.exp(-k / (0.08 * FPS))[:n - i]
    rest = np.full(n, 1e-2)
    return np.array([bass, bass, rest]), marks


def run(name, sections, expect):
    power, marks = envelope(sections)
    s = bass_phrase.settings_for("line")
    ref, _ = bass_rms.find_drops(power, bass_rms.settings_for("line"))
    drops, _ = bass_rms.find_drops(power, s)
    found = [{k: d[k] for k in ref[0]} for d in drops] if ref else drops
    check(found == ref, f"{name}: finds the same drops as bass_rms ({len(ref)})")
    drop_t = marks[-2]  # the last section starts on the drop
    near = [d for d in drops if abs(d["seconds"] - drop_t) < 0.05]
    check(len(near) == 1, f"{name}: drop found at {drop_t:.2f} s")
    if not near:
        return
    m = bass_phrase.measure_phrase(power, s, [near[0]["seconds"]])[0]
    print("      " + ", ".join(f"{k} {v}" for k, v in m.items()))
    for key, want, tol in expect:
        got = m[key]
        if key == "agree" and got is not None and abs(want or 0) == 0.5:
            got = abs(got)  # +0.5 and -0.5 beats are the same place
        ok = got is None if want is None else got is not None and abs(got - want) <= tol
        check(ok, f"{name}: {key} {got} (expected {want}" + ("" if want is None else f" +-{tol}") + ")")


def buildup():
    """Build-up measurements on made-up low-mid, mid and high bands, drop at 20 s."""
    s = bass_phrase.settings_for("line")
    n, drop = 30 * FPS, 20 * FPS
    t = np.arange(n) / FPS

    def hits(times, n=n):
        x = np.full(n, 1e-4)
        k = np.arange(int(0.05 * FPS))
        for h in times:
            i = int(h * FPS)
            x[i:i + len(k)] += np.exp(-k / 2)[:n - i]
        return x

    steady = np.arange(0, 30, 0.25)  # a hit every quarter second all through
    flat = np.array([np.full(n, 1e-2), hits(steady), np.full(n, 1e-3)])
    # Riser: the high band climbs 24 dB over the 8 s before the drop. Lift: low-mid falls 12 dB.
    # Roll: hits every 0.25 s until 4 s before, then every 0.0625 s. Gap: all quiet for 0.5 s.
    ramp = np.clip((t - 12) / 8, 0, 1)
    high = 1e-3 * 10 ** (2.4 * ramp)
    lowmid = 1e-2 * 10 ** (-1.2 * ramp)
    roll = np.concatenate([np.arange(0, 16, 0.25), np.arange(16, 19.5, 0.0625), np.arange(20, 30, 0.25)])
    built = np.array([lowmid, hits(roll), high])
    built[:, drop - FPS // 2:drop] = 1e-7
    m_flat, m_built = bass_phrase.measure_buildup(flat, s, [20.0, 20.0])[0], bass_phrase.measure_buildup(built, s, [20.0])[0]
    print("      flat:  " + ", ".join(f"{k} {v}" for k, v in m_flat.items()))
    print("      built: " + ", ".join(f"{k} {v}" for k, v in m_built.items()))
    check(abs(m_flat["riser"]) < 1 and abs(m_flat["lift"]) < 0.1 and abs(m_flat["roll"]) < 0.3 and abs(m_flat["gap"]) < 2,
          "no build-up: riser, lift, roll and gap near 0")
    check(m_built["riser"] > 15, f"riser: high band climbs ({m_built['riser']} dB, made 24 dB over the window)")
    check(m_built["lift"] > 0.5, f"lift: centre of weight climbs ({m_built['lift']} octaves)")
    check(m_built["roll"] >= 1, f"roll: hits speed up ({m_built['roll']}, made 4 times as dense)")
    check(m_built["gap"] < -20, f"gap: quiet before the drop ({m_built['gap']} dB)")
    check(bass_phrase.measure_buildup(flat, s, [3.0])[0]["riser"] is None, "too near the start: not measured")


def main():
    run("128 BPM, 64-beat breakdown", [(64, 128, 128, True), (64, 128, 128, False), (64, 128, 128, True)],
        [("tempo", 128, 0.3), ("on_beat", 0, 0.05), ("bd_beats", 64, 0.5), ("phrase16", 0, 0.5),
         ("phrase32", 0, 0.5), ("agree", 0, 0.05)])
    run("128 BPM, 62-beat breakdown", [(64, 128, 128, True), (62, 128, 128, False), (64, 128, 128, True)],
        [("bd_beats", 62, 0.5), ("phrase16", 2, 0.5), ("agree", 0, 0.05)])
    # 63 beats then one beat at double tempo: the drop comes half a beat off the earlier grid.
    run("drop half a beat late", [(64, 128, 128, True), (63, 128, 128, False), (1, 256, 256, False),
                                  (64, 128, 128, True)],
        [("on_beat", 0, 0.05), ("agree", 0.5, 0.06)])
    run("tempo ramp 124 to 128 before the breakdown",
        [(64, 124, 128, True), (32, 128, 128, False), (64, 128, 128, True)],
        [("tempo", 128, 0.3), ("bd_beats", 32, 0.5), ("phrase32", 0, 0.5),
         ("agree", 0.2, 0.1)])  # a known limit: the grid before is fitted across the ramp
    run("new track at 140 BPM after the breakdown", [(64, 126, 126, True), (64, 126, 126, False), (64, 140, 140, True)],
        [("tempo", 140, 0.3), ("pre_tempo", 126, 0.3), ("on_beat", 0, 0.05), ("bd_beats", None, 0),
         ("agree", None, 0)])
    run("half-time 87.5 BPM kicks read as 175", [(32, 87.5, 87.5, True), (32, 87.5, 87.5, False), (32, 87.5, 87.5, True)],
        [("tempo", 175, 0.3), ("on_beat", 0, 0.05)])
    buildup()
    print(f"\n{'FAILED: ' + str(len(failures)) if failures else 'All passed'}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
