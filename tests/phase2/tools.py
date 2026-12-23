"""Shared helpers for the phase 2 tests: AVFoundation reference audio and lag measurement."""
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
import temp_cache  # noqa: E402,F401  (before Program's modules: the tests get their own cache)
sys.path.insert(0, str(ROOT / "Program"))
from finder import audio  # noqa: E402

BUILD = audio.CACHE / "tests"


def tool(name):
    """Compile a Swift helper once (needs the Xcode command line tools)."""
    out = BUILD / name
    src = Path(__file__).with_name(name + ".swift")
    if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
        BUILD.mkdir(parents=True, exist_ok=True)
        subprocess.run(["swiftc", "-O", str(src), "-o", str(out)], check=True)
    return out


def av_read(path, track, start, seconds, channel="mix"):
    """AVFoundation's audio at 12 kHz (zero-phase FFT resampling), one channel or the mix."""
    raw = BUILD / "av.f32"
    r = subprocess.run([str(tool("avread")), str(path), str(track), str(start), str(seconds), str(raw)],
                       capture_output=True, text=True, check=True)
    ch, rate = map(int, r.stdout.split())
    x = np.fromfile(raw, "<f4").astype(np.float64).reshape(-1, ch)
    x = x.mean(1) if channel == "mix" else x[:, int(channel) - 1]
    k = rate // audio.RATE
    spec = np.fft.rfft(x)
    spec[len(x) // (2 * k):] = 0
    return np.fft.irfft(spec, len(x))[::k]


def lag(a, b):
    """Samples by which b is later than a (sub-sample), and the correlation."""
    n = len(a) + len(b)
    c = np.fft.irfft(np.fft.rfft(b, n) * np.conj(np.fft.rfft(a, n)), n)
    c = np.concatenate((c[-len(a) + 1:], c[:len(b)]))
    k = int(np.argmax(c))
    y0, y1, y2 = c[k - 1], c[k], c[k + 1]
    return k - (len(a) - 1) + 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2), c[k] / np.sqrt((a * a).sum() * (b * b).sum())


def timing_error(wav, path, track, channel, at, seconds=10.0, pad=0.2):
    """ms by which the prepared audio is late against AVFoundation around `at` seconds, searched
    within +-pad seconds, and the normalised correlation at that lag."""
    ref = av_read(path, track, at, seconds, channel)
    r = audio.Reader(wav)
    p = int(pad * audio.RATE)
    ours = r.read(int(at * audio.RATE) - p, int(at * audio.RATE) + len(ref) + p).astype(np.float64)
    r.close()
    n = 1 << int(np.ceil(np.log2(len(ours) + len(ref))))
    c = np.fft.irfft(np.fft.rfft(ours, n) * np.conj(np.fft.rfft(ref, n)), n)[:2 * p + 1]
    k = int(np.argmax(c))
    frac = 0.0
    if 0 < k < 2 * p:
        y0, y1, y2 = c[k - 1], c[k], c[k + 1]
        frac = 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2)
    seg = ours[k:k + len(ref)]
    corr = c[k] / np.sqrt((ref * ref).sum() * (seg * seg).sum())
    return (k + frac - p) / audio.RATE * 1000, corr
