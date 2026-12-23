"""Bass RMS detector: a fast bass spike over a slow, low baseline (SPEC.md section 5, Method).

Audio in (a 12 kHz mono WAV on the video's timeline), drops out. See detectors/__init__.py.
"""
import wave
from dataclasses import asdict, dataclass, fields

import numpy as np

from finder.audio import RATE

HOP = 120     # 10 ms
FPS = RATE // HOP  # envelope frames per second
BASS = (30, 150)
SUB = (30, 60)
REST = (150, 5500)
NAME = "bass_rms"
VERSION = "1.1"  # change whenever detection changes, so results show what made them


@dataclass
class Settings:
    """Line-audio values, tuned in phase 1 on HeTheySet (mixer recorded into the camera).
    All levels are dB relative to the local typical level."""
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

    @classmethod
    def load(cls, data, base=None):
        """Settings from a dict (a settings file), over base. Unknown names are refused."""
        known = {f.name for f in fields(cls)}
        if unknown := set(data) - known:
            raise ValueError(f"unknown settings: {', '.join(sorted(unknown))}")
        data = dict(data)
        if "searches" in data:
            data["searches"] = tuple((str(n), float(b), float(lo), float(d))
                                     for n, b, lo, d in data["searches"])
        values = asdict(base or cls())
        values["searches"] = tuple(tuple(x) for x in values["searches"])
        values.update({k: v if k == "searches" else float(v) for k, v in data.items()})
        return cls(**values)


# Values for each kind of sound, over the defaults above (the line values tuned in phase 1).
# Room and mixed audio aren't tuned yet: they need reviewed sets of those kinds.
KINDS = {"room": {}, "line": {}, "mixed": {}}


def settings_for(kind, overrides=None):
    return Settings.load(overrides or {}, Settings.load(KINDS[kind]))


def labels(s):
    """Breakdown labels, surest search first, for cumulative results."""
    return [n for n, *_ in s.searches]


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
                          "sure": name == s.searches[0][0],
                          "strength": round(strength, 2),
                          "rise": round(rise, 1), "sub_rise": round(sub_rise, 1)})
        # Strongest first, and never in place of a drop from a surer search.
        for d in sorted(found, key=lambda d: -d["strength"]):
            if all(abs(d["seconds"] - k["seconds"]) >= s.min_gap for k in kept):
                kept.append(d)
            elif log is not None:
                log.append((d["seconds"], d["breakdown"], f"within {s.min_gap:g} s of a stronger drop"))
    return sorted(kept, key=lambda d: d["seconds"]), (fast, first_slow)


def detect(wav, s, log=None):
    """Drops in the audio, and curves for the review page."""
    drops, (fast, slow) = find_drops(envelopes(wav), s, log)
    return drops, {"curve": fast, "slow": slow, "fps": FPS, "low": s.searches[0][2], "high": s.high}


def explain(wav, s, times, log):
    """For each missed drop time: rejected candidates nearby, then the measurements behind each rule."""
    bass, sub, rest = envelopes(wav)
    fast, typical = fast_level(bass, s)
    sub_fast, sub_typical = fast_level(sub, s)
    out = []
    for t in times:
        i0 = int(t * FPS)
        # Hand-marked times are late, so look from 2 s before to 0.5 s after.
        w = slice(max(i0 - 2 * FPS, 1), i0 + FPS // 2)
        i = w.start + int(np.argmax(np.diff(fast[w.start - 1:w.stop])))  # steepest rise
        half, last = FPS // 2, int(s.sustain * FPS)
        parts = [f"at {_mmss(i / FPS)}: bass reaches {fast[i:i + FPS].max():+.0f} dB (need {s.high:+.0f}), "
                 f"peak jump {fast[i:i + half].max() - fast[i - 2 * half:i - half].max():.0f} dB (need {s.jump:.0f}), "
                 f"lasts {np.mean(fast[i:i + last] >= s.high):.0%} (need {s.sustain_share:.0%})"]
        for name, seconds, low, delta in s.searches:
            b = baseline(bass, typical, seconds, s)[i]
            sb = baseline(sub, sub_typical, seconds, s)[i]
            parts.append(f"{name}: baseline {b:+.0f}/{sb:+.0f} dB (need {low:+.0f}), "
                         f"spike {fast[i:i + FPS].max() - b:.0f}/{sub_fast[i:i + FPS].max() - sb:.0f} dB (need {delta:.0f})")
        near = [f"rejected {_mmss(x)} ({name}): {why}" for x, name, why in log if -3 <= x - t <= 1.5]
        out.append("\n      ".join(near + parts))
    return out


def _mmss(t):
    ms = round(t * 1000)
    return f"{ms // 60000 % 60:02}:{ms // 1000 % 60:02}.{ms % 1000:03}"
