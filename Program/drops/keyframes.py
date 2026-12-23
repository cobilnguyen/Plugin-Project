"""Turns accepted drops into Position keyframes for the DropReframer effect (SPEC.md section 5).

Position: 1 = home, 2 = first drop view, 3 = home, 4 = next drop view, ... Every value is
an integer frame number counted from the clip's first frame, computed directly from each
drop's exact time and the exact frame rate, so rounding never adds up over a long set.
"""
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction

from finder import audio

DEFAULT_HOLD = 15  # seconds on the drop view before returning home


@dataclass
class Move:
    """One visit to a drop view: the drops it covers and its keyframes."""
    drops: list          # drop times (Fraction seconds) covered by this visit
    keys: list           # [(frame, position)]
    returns: bool        # False if the video ends before the return


def seconds(text):
    """'HH:MM:SS.mmm' (or plain seconds) -> exact Fraction."""
    parts = text.strip().split(":")
    total = Fraction(0)
    for p in parts:
        total = total * 60 + Fraction(p)
    return total


def parse_rate(text):
    """'30000/1001', '24', '29.97' -> exact Fraction. NTSC-style rates become N*1000/1001."""
    r = Fraction(text)
    for base in (24, 30, 48, 60, 120):
        ntsc = Fraction(base * 1000, 1001)
        if r != base and abs(float(r) - float(ntsc)) < 0.006:
            return ntsc
    return r


def video_timing(path):
    """(frame rate, seconds before the first frame, frame count) of a video's first video track."""
    tracks = [t for t in audio.mp4_tracks(path) if t["handler"] == b"vide"]
    if not tracks:
        raise ValueError(f"no video track found in {path.name}; give the frame rate with --fps")
    t = tracks[0]
    frames = sum(c for c, _ in t["stts"])
    deltas = Counter()
    for c, d in t["stts"]:
        deltas[d] += c
    if not t["scale"] or not deltas:
        raise ValueError(f"can't read the frame rate of {path.name}; give it with --fps")
    delta, count = deltas.most_common(1)[0]
    if count != frames:
        print(f"Note: {path.name} has a variable frame rate; using the most common, "
              f"{float(Fraction(t['scale'], delta)):.3f} fps.")
    lead, media = audio.edit_lead(t, path)
    return Fraction(t["scale"], delta), Fraction(lead) - Fraction(media), frames


def to_frame(t, fps):
    """Nearest frame to time t (Fractions): halves round up."""
    x = t * fps
    return (x + Fraction(1, 2)).__floor__()


def plan(drops, fps, hold=DEFAULT_HOLD, duration=0.5, min_home=2, end_frame=None, offset=0):
    """drops: [(time, hold or None)] of accepted drops, any order. Times are seconds in the
    file's own timing; offset is the time of the clip's first frame (from the video's edit
    list). Returns [Move].

    Rules (SPEC.md section 5): the move lands on the drop and starts `duration` before; the
    camera stays for the hold (counted from the drop), then returns over `duration`. A drop
    that would leave the camera home for less than `min_home` (including one during the hold
    or the return) keeps it where it is and restarts the hold. If the video ends before the
    return starts, there is no return.
    """
    fps, offset = Fraction(fps), Fraction(offset)
    hold, duration, min_home = Fraction(str(hold)), Fraction(str(duration)), Fraction(str(min_home))
    cut = duration == 0
    items = sorted((Fraction(t), Fraction(str(h)) if h is not None else hold) for t, h in drops)

    def frame(t):
        return to_frame(t - offset, fps)

    runs = []  # [list of (time, hold)]
    for t, h in items:
        if runs:
            last_t, last_h = runs[-1][-1]
            home_at = frame(last_t + last_h + duration)
            leave_at = frame(t - duration) if not cut else frame(t) - 1
            if leave_at < home_at or (leave_at - home_at) < min_home * fps:
                runs[-1].append((t, h))
                continue
        runs.append([(t, h)])

    moves = []
    for n, run in enumerate(runs, start=1):
        first_t = run[0][0]
        last_t, last_h = run[-1]
        out_pos, drop_pos, home_pos = 2 * n - 1, 2 * n, 2 * n + 1
        land = frame(first_t)
        leave = land - 1 if cut else frame(first_t - duration)
        keys = []
        if land <= 0:
            keys.append((0, drop_pos))
        else:
            keys += [(max(0, leave), out_pos), (land, drop_pos)]
        back = frame(last_t + last_h + duration)
        ret = back - 1 if cut else frame(last_t + last_h)
        returns = end_frame is None or ret < end_frame
        if returns:
            ret = max(ret, keys[-1][0])
            keys += [(ret, drop_pos), (max(back, ret + 1), home_pos)]
        # Drop duplicate frames (a hold of zero length), keeping the later value
        clean = {}
        for f, p in keys:
            clean[f] = p
        moves.append(Move([t for t, _ in run], sorted(clean.items()), returns))
    return moves


def all_keys(moves):
    keys = {}
    for m in moves:
        for f, p in m.keys:
            keys[f] = p
    return sorted(keys.items())
