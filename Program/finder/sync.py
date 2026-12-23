"""Line up a separate audio file with the video's own audio (SPEC.md section 5, "Sync").

1. Rough match: onset curves every 10 ms. A few 5-minute pieces of the file are each
   found in the whole video audio, and must agree.
2. Fine match: every 60 s through the file, 10 s of waveform are matched to the video
   audio near the rough position (GCC-PHAT, which copes with room echo).
3. The checkpoints are fitted with a straight line, so a recorder whose clock runs
   slightly fast or slow (drift) is corrected. If they don't fit a line, they are
   followed point by point instead.

A map is a list of knots (video seconds, file seconds), joined by straight lines and
extended past the ends along the first and last segments.
"""
import numpy as np

from finder.audio import RATE, AudioError, Reader

VERSION = "1"
FEAT_HZ = 100
STEP = 60.0      # seconds between fine checkpoints (closer for short files: at least 10, 5 s apart)
WINDOW = 10.0    # seconds of waveform per checkpoint
SEARCH = 0.5     # seconds searched either side of the expected position
MIN_PSR = 8.0    # peak-to-sidelobe ratio a checkpoint needs
INLIER = 0.010   # seconds a checkpoint may sit off the fitted line
CURVED = 0.002   # if the line misses an inlier by more, follow the checkpoints instead


class SyncError(AudioError):
    pass


def constant(offset):
    """The file starts `offset` seconds into the video, with no drift."""
    return {"knots": [[offset, 0.0], [offset + 1.0, 1.0]], "offset": offset, "drift_ppm": 0.0,
            "mode": "given offset"}


def _extend(x, y, q):
    q = np.asarray(q, float)
    out = np.interp(q, x, y)
    lo, hi = q < x[0], q > x[-1]
    out[lo] = y[0] + (q[lo] - x[0]) * (y[1] - y[0]) / (x[1] - x[0])
    out[hi] = y[-1] + (q[hi] - x[-1]) * (y[-1] - y[-2]) / (x[-1] - x[-2])
    return out


def file_time(knots, t):
    return _extend(knots[:, 0], knots[:, 1], t)


def video_time(knots, tau):
    return _extend(knots[:, 1], knots[:, 0], tau)


def onsets(path):
    """Rises in loudness every 10 ms, in a low and a mid band, summed and normalised."""
    r = Reader(path)
    hop, block = RATE // FEAT_HZ, 60 * RATE
    out = []
    prev = None
    for start in range(0, r.frames // hop * hop, block):
        x = r.read(start, min(start + block, r.frames // hop * hop))
        spec = np.fft.rfft(x)
        f = np.fft.rfftfreq(len(x), 1 / RATE)
        bands = []
        for lo, hi in ((40, 150), (300, 4000)):
            y = np.fft.irfft(spec * ((f >= lo) & (f < hi)), len(x))
            bands.append(np.log10((y * y).reshape(-1, hop).mean(1) + 1e-10))
        e = np.array(bands)
        d = np.diff(e, axis=1, prepend=e[:, :1] if prev is None else prev)
        prev = e[:, -1:]
        out.append(np.clip(d, 0, None).sum(0))
    r.close()
    o = np.concatenate(out) if out else np.zeros(0)
    o -= o.mean()
    return o / (o.std() + 1e-9)


def _ncc(ref, piece):
    """Normalised cross-correlation of piece against every position of ref."""
    n = 1 << int(np.ceil(np.log2(len(ref) + len(piece))))
    c = np.fft.irfft(np.fft.rfft(ref, n) * np.conj(np.fft.rfft(piece, n)), n)[:len(ref) - len(piece) + 1]
    cs = np.concatenate(([0.0], np.cumsum(ref.astype(np.float64) ** 2)))
    energy = np.sqrt(np.maximum(cs[len(piece):] - cs[:-len(piece)], 1e-9))
    return c / (energy * np.linalg.norm(piece) + 1e-9)


def rough(ref_on, file_on):
    """Offset (video time of file time 0) from a few pieces of the file, or raise."""
    piece = min(len(file_on), int(300 * FEAT_HZ), len(ref_on))
    if piece < 20 * FEAT_HZ:
        raise SyncError("the audio file or the video audio is too short to sync (under 20 s)")
    starts = sorted({int(p * (len(file_on) - piece)) for p in (.2, .5, .8)})
    found = []
    for s in starts:
        c = _ncc(ref_on, file_on[s:s + piece])
        k = int(np.argmax(c))
        spread = np.median(np.abs(c - np.median(c))) * 1.4826 + 1e-9
        z = (c[k] - np.median(c)) / spread
        found.append(((k - s) / FEAT_HZ, float(z)))
    good = [o for o, z in found if z >= 8]
    agree = [o for o in good if sum(abs(o - p) < 1.0 for p in good) >= min(2, len(starts))]
    if not agree:
        raise SyncError("could not match the audio file to the video audio "
                        f"(match strengths {', '.join(f'{z:.0f}' for _, z in found)}; need 8). "
                        "Check it is the same set, or give --offset")
    return float(np.median(agree)), found


def _gcc(x, y):
    """Lag (samples, sub-sample) of x inside y, and its peak-to-sidelobe ratio. PHAT weighting."""
    n = 1 << int(np.ceil(np.log2(len(x) + len(y))))
    g = np.fft.rfft(y, n) * np.conj(np.fft.rfft(x, n))
    f = np.fft.rfftfreq(n, 1 / RATE)
    g = g / (np.abs(g) + 1e-12) * ((f >= 100) & (f <= 5000))
    c = np.fft.irfft(g, n)[:len(y) - len(x) + 1]
    k = int(np.argmax(c))
    frac = 0.0
    if 0 < k < len(c) - 1:
        a, b, d = c[k - 1], c[k], c[k + 1]
        if (den := a - 2 * b + d) < 0:
            frac = 0.5 * (a - d) / den
    side = np.concatenate((c[:max(k - 24, 0)], c[k + 25:]))
    psr = (c[k] - side.mean()) / (side.std() + 1e-12) if len(side) > 10 else 0.0
    return k + frac, float(psr)


def checkpoints(seconds):
    usable = seconds - 2 * WINDOW
    step = min(STEP, max(5.0, usable / 10))
    return np.arange(WINDOW, seconds - WINDOW + 1e-9, step) if usable > 0 else np.zeros(0)


def fine(ref, file, offset):
    """Checkpoints (file seconds, offset seconds, psr) every STEP seconds of the file."""
    rr, fr = Reader(ref), Reader(file)
    w, m = int(WINDOW * RATE), int(SEARCH * RATE)
    points, o = [], offset
    for tau in checkpoints(fr.frames / RATE):
        sx = int(round(tau * RATE)) - w // 2
        sy = int(round((tau + o) * RATE)) - w // 2 - m
        if sy < 0 or sy + w + 2 * m > rr.frames:
            continue  # the video audio doesn't cover this part of the file
        x = fr.read(sx, sx + w)
        if np.abs(x).max() < 1e-3:
            continue  # silence
        lag, psr = _gcc(x, rr.read(sy, sy + w + 2 * m))
        if psr >= MIN_PSR:
            here = (sy + lag - sx) / RATE
            if abs(here - o) < SEARCH * 0.9:
                points.append((float(tau), here, psr))
                o = here  # follow any drift
    rr.close()
    fr.close()
    return points


def fit(points):
    """Robust straight line offset = a + b * file_time, and the points that agree with it."""
    t = np.array([p[0] for p in points])
    o = np.array([p[1] for p in points])
    i, j = np.triu_indices(len(t), 1)
    keep = t[j] > t[i]
    b = float(np.median((o[j] - o[i])[keep] / (t[j] - t[i])[keep])) if keep.any() else 0.0
    a = float(np.median(o - b * t))
    inl = np.abs(o - a - b * t) < INLIER
    if inl.sum() >= 2:
        b, a = np.polyfit(t[inl], o[inl], 1) if np.ptp(t[inl]) > 0 else (0.0, float(o[inl].mean()))
    inl = np.abs(o - a - b * t) < INLIER
    return float(a), float(b), inl, t, o


def match(ref, file):
    """Sync map from the file's own times to the video's, with a short report."""
    offset, pieces = rough(onsets(ref), onsets(file))
    points = fine(ref, file, offset)
    tried = len(checkpoints(Reader(file).frames / RATE))
    if len(points) < 3:
        raise SyncError(f"only {len(points)} of {tried} checkpoints matched the video audio; "
                        "give --offset")
    a, b, inl, t, o = fit(points)
    if inl.sum() < max(3, 0.3 * len(points)):
        raise SyncError(f"checkpoints don't agree ({int(inl.sum())} of {len(points)}); give --offset")
    worst = float(np.abs(o[inl] - a - b * t[inl]).max())
    if worst <= CURVED:
        knots = [[a + (1 + b) * x, x] for x in (t[inl][0], t[inl][-1])]
        mode = "straight line"
    else:
        # Follow the checkpoints, smoothed with a running median of three.
        oi, ti = o[inl], t[inl]
        sm = np.array([np.median(oi[max(k - 1, 0):k + 2]) for k in range(len(oi))])
        knots = [[x + y, x] for x, y in zip(ti, sm)]
        mode = "follows checkpoints"
    if knots[-1][1] - knots[0][1] < 1e-6:
        knots = [knots[0], [knots[0][0] + 1.0, knots[0][1] + 1.0]]
    return {"knots": knots, "offset": round(a, 5), "drift_ppm": round(b * 1e6, 2),
            "checkpoints": tried, "matched": len(points), "used": int(inl.sum()),
            "worst_ms": round(worst * 1000, 2), "mode": mode,
            "rough": [[round(x, 2), round(z, 1)] for x, z in pieces]}
