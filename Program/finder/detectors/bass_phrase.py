"""EXPERIMENTAL detector, being tweaked: bass_rms's drops plus beat, phrase and build-up
measurements (SPEC section 9, "Experimental detector"). Run it with
Program/find_drops_experimental.py; bass_rms stays the default everywhere else.

It finds exactly the drops bass_rms finds. It only adds, for each one:
    tempo      BPM after the drop (folded into 95-190, so half and double time read alike)
    pulse      how steady the beat after the drop is, 0 to 1
    on_beat    drop time minus the nearest beat after it, in beats (-0.5 to 0.5)
    pre_tempo  BPM before the breakdown (folded the same way)
    bd_beats   breakdown length in beats: from the beat after the last kick to the drop
    phrase16   bd_beats' distance from the nearest multiple of 16 beats (4 bars), 0 to 8
    phrase32   the same for 32 beats (8 bars), 0 to 16
    agree      the beat grid from before the breakdown, carried to the drop, minus the grid
               after it, in beats (-0.5 to 0.5)
bd_beats, phrase16, phrase32 and agree are blank when the tempos before and after differ by
over 2% (a new track, or half against double time), since beats then can't be counted across.
A tempo ramp just before the breakdown throws agree off by about 0.2 beats (see the test).

Build-up, over the 8 s before the drop (ending 0.3 s before it), from three bands above the
bass: low-mid 150-600 Hz, mid 600-2000 Hz, high 2000-5500 Hz:
    riser      dB the high band climbs over the window (straight-line fit): risers, noise sweeps
    lift       octaves the sound's centre of weight across the three bands climbs: rising pitch
    roll       log2 of hits per second (sharp rises in mid or high) in the last 2 s against the
               first 4 s: a snare roll that doubles its speed gives 1
    gap        dB the three bands together dip in the last second, against the window's usual
               quiet moments (10th percentile): the pause before the drop (negative is a gap)
The measurements decide nothing yet. They're for find_drops_experimental.py --report, which
shows whether they separate real drops from false ones on the reviewed sets.

The beat grid is local: tempo and phase are fitted to the 12 s after the drop and the 12 s
before the breakdown, so tempo changes elsewhere in the set don't matter.
"""
import wave
from dataclasses import dataclass

import numpy as np

from . import bass_rms
from .bass_rms import FPS, envelopes, fast_level

NAME = "bass_phrase"
VERSION = "0.3-experimental"


@dataclass
class Settings(bass_rms.Settings):
    """bass_rms's values, plus the beat-grid measurement's."""
    grid_window: float = 12.0   # seconds of beats fitted after the drop and before the breakdown
    bpm_low: float = 95.0       # tempos are folded into bpm_low to 2 x bpm_low
    min_breakdown: float = 2.0  # seconds of low bass before a drop for a breakdown to be measured
    build_window: float = 8.0   # seconds before the drop measured for a build-up
    max_breakdown: float = 120.0


KINDS = {"room": {}, "line": {}, "mixed": {}}


def settings_for(kind, overrides=None):
    return Settings.load(overrides or {}, Settings.load(KINDS[kind]))


def labels(s):
    return bass_rms.labels(s)


def onsets(sub):
    """Kick onsets: how fast the sub-bass level rises, every 10 ms, with slow changes removed.
    Sub-bass (30-60 Hz) follows the kick more than the bassline does, whose off-beat notes
    pull the bass band's tempo to the wrong multiple (0.2 on the reviewed sets)."""
    level = bass_rms.db(bass_rms.smooth(sub, 3))
    rise = np.maximum(np.diff(level, prepend=level[0]), 0)
    return np.maximum(rise - bass_rms.smooth(rise, FPS), 0)


def grid(onset, a, b, s):
    """Tempo (BPM), first beat time (s) and pulse strength (0 to 1) of frames a to b, or None.

    The onset curve is compared with a pure beat at each tempo (a Fourier transform at that
    tempo): the best match gives the tempo, and its phase gives where the beats fall. Matches
    at twice and four times the tempo count too (halved, then quartered), since off-beat notes
    and hi-hat-like hits sit there and should support the beat, not compete with it.
    """
    a, b = max(int(a), 0), min(int(b), len(onset))
    if b - a < 4 * FPS:
        return None
    o = onset[a:b]
    if o.sum() <= 0:
        return None
    t = np.arange(a, b) / FPS

    def strength(bpms):
        f = np.asarray(bpms)[:, None] / 60
        x = np.exp(-2j * np.pi * f * t) @ o
        support = sum(w * np.abs(np.exp(-2j * np.pi * f * h * t) @ o) for h, w in ((2, 0.5), (4, 0.25)))
        return x, np.abs(x) + support

    coarse = np.arange(s.bpm_low, 2 * s.bpm_low, 0.5)
    _, m = strength(coarse)
    fine = np.arange(coarse[m.argmax()] - 0.6, coarse[m.argmax()] + 0.6, 0.02)
    x, m = strength(fine)
    k = int(m.argmax())
    bpm, period = float(fine[k]), 60 / float(fine[k])
    first = (-np.angle(x[k]) / (2 * np.pi) * period) % period  # beats at first + n * period
    return bpm, float(first), float(np.abs(x[k]) / o.sum())


def wrap(beats):
    return (beats + 0.5) % 1 - 0.5


def breakdown_start(fast, i, s):
    """Frame where the bass last stopped before frame i, or None if there's no clear breakdown."""
    j = i - FPS // 2
    while j > 0 and fast[j] < s.high and i - j < s.max_breakdown * FPS:
        j -= 1
    if j <= 0 or fast[j] < s.high or (i - j) < s.min_breakdown * FPS:
        return None
    return j


def last_kick(bass, first, period, a, j):
    """Time of the last beat with a kick, on the grid fitted to frames a to j. The bass level
    falls below the limit (frame j) about half a beat after the last kick, so the beats up to
    one after j are checked: a kick is within 6 dB of the window's median beat."""
    n0, n1 = int(np.ceil((a / FPS - first) / period)), int((j / FPS - first) / period) + 1
    beats = first + np.arange(n0, n1 + 1) * period
    r = max(int(0.04 * FPS), 1)
    power = np.array([bass[max(int(b * FPS) - r, 0):int(b * FPS) + r + 1].max(initial=0) for b in beats])
    kicks = np.flatnonzero(power >= 0.25 * np.median(power[:-2] if len(power) > 4 else power))
    return float(beats[kicks[-1]]) if len(kicks) else float(beats[-1])


BUILD_BANDS = ((150, 600), (600, 2000), (2000, 5500))


def bands(path, edges=BUILD_BANDS):
    """Mean power every 10 ms in each band, read a minute at a time (as bass_rms.envelopes)."""
    rate, hop = bass_rms.RATE, bass_rms.HOP
    block, pad = 60 * rate, rate
    out = []
    with wave.open(str(path)) as w:
        n = w.getnframes() // hop * hop
        for start in range(0, n, block):
            end = min(start + block, n)
            a, b = max(0, start - pad), min(n, end + pad)
            w.setpos(a)
            x = np.frombuffer(w.readframes(b - a), "<i2").astype(np.float32) / 32768
            spectrum = np.fft.rfft(x)
            f = np.fft.rfftfreq(len(x), 1 / rate)
            rows = []
            for lo, hi in edges:
                gain = (np.clip((f - lo * .85) / (lo * .15), 0, 1) * np.clip((hi * 1.15 - f) / (hi * .15), 0, 1))
                y = np.fft.irfft(spectrum * gain, len(x))[start - a:end - a]
                rows.append((y * y).reshape(-1, hop).mean(1))
            out.append(np.array(rows))
    return np.concatenate(out, axis=1)


def slope_total(y):
    """How much a straight line fitted to y climbs from start to end."""
    x = np.arange(len(y)) / FPS
    return float(np.polyfit(x, y, 1)[0] * len(y) / FPS)


def measure_buildup(b, s, times):
    """Build-up measurements before each time (seconds). b: bands() output."""
    db, smooth = bass_rms.db, bass_rms.smooth
    lowmid, mid, high = b
    high_level = db(smooth(high, FPS // 4))
    weights = np.array([smooth(x, FPS // 4) for x in b]) + 1e-12
    centres = np.log2([np.sqrt(lo * hi) for lo, hi in BUILD_BANDS])[:, None]
    centre = (weights * centres).sum(0) / weights.sum(0)
    # Hits: frames where mid or high rises 3 dB or more in 10 ms, at a local peak of the rise.
    rise = np.maximum.reduce([np.diff(db(smooth(x, 2)), prepend=0) for x in (mid, high)])
    peak = (rise >= 3) & (rise >= np.roll(rise, 1)) & (rise > np.roll(rise, -1))
    broad = db(smooth(lowmid + mid + high, FPS // 10))
    w, end_gap = int(s.build_window * FPS), int(0.3 * FPS)
    out = []
    for t in times:
        i = int(round(t * FPS))
        a, e = i - w, i - end_gap
        if a < 0 or i > len(high):
            out.append({k: None for k in ("riser", "lift", "roll", "gap")})
            continue
        late = (peak[i - 2 * FPS:e].sum() + 0.5) / ((e - (i - 2 * FPS)) / FPS)
        early = (peak[a:a + 4 * FPS].sum() + 0.5) / 4
        out.append({"riser": round(slope_total(high_level[a:e]), 1),
                    "lift": round(slope_total(centre[a:e]), 2),
                    "roll": round(float(np.log2(late / early)), 2),
                    "gap": round(float(broad[i - FPS:i - FPS // 20].min() - np.percentile(broad[a:i - FPS], 10)), 1)})
    return out


def measure(wav, s, times, power=None):
    """Beat, phrase and build-up measurements at each time. power: envelopes(wav), if read already."""
    power = envelopes(wav) if power is None else power
    return [{**p, **q} for p, q in zip(measure_phrase(power, s, times), measure_buildup(bands(wav), s, times))]


def measure_phrase(power, s, times):
    """Beat and phrase measurements at each time (seconds). Returns one dict per time."""
    bass = power[0]
    onset = onsets(power[1])
    fast, _ = fast_level(bass, s)
    w = int(s.grid_window * FPS)
    out = []
    for t in times:
        i = int(round(t * FPS))
        m = {k: None for k in ("tempo", "pulse", "on_beat", "pre_tempo", "bd_beats", "phrase16", "phrase32",
                               "agree")}
        post = grid(onset, i, i + w, s)
        if post:
            bpm, first, pulse = post
            period = 60 / bpm
            m.update(tempo=round(bpm, 2), pulse=round(pulse, 3),
                     on_beat=round(float(wrap((t - first) / period)), 3))
            j = breakdown_start(fast, i, s)
            pre = grid(onset, j - w, j, s) if j is not None else None
            if pre:
                pbpm, pfirst, _ = pre
                pperiod = 60 / pbpm
                m["pre_tempo"] = round(pbpm, 2)
                if abs(pbpm / bpm - 1) <= 0.02:
                    # The breakdown starts on the beat after the last kick.
                    start = last_kick(bass, pfirst, pperiod, j - w, j) + pperiod
                    beats = (t - start) / ((period + pperiod) / 2)
                    m.update(bd_beats=round(float(beats), 2),
                             phrase16=round(float(abs(beats - 16 * round(beats / 16))), 2),
                             phrase32=round(float(abs(beats - 32 * round(beats / 32))), 2))
                    carried = pfirst + round((t - pfirst) / pperiod) * pperiod
                    after = first + round((t - first) / period) * period
                    m["agree"] = round(float(wrap((carried - after) / period)), 3)
        out.append(m)
    return out


def detect(wav, s, log=None):
    """bass_rms's drops, each with beat, phrase and build-up measurements added."""
    power = envelopes(wav)
    drops, (fast, slow) = bass_rms.find_drops(power, s, log)
    for d, m in zip(drops, measure(wav, s, [d["seconds"] for d in drops], power)):
        d.update(m)
    return drops, {"curve": fast, "slow": slow, "fps": FPS, "low": s.searches[0][2], "high": s.high}


def explain(wav, s, times, log):
    return bass_rms.explain(wav, s, times, log)
