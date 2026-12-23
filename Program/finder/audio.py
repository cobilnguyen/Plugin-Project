"""Choosing, reading and lining up the audio to analyze (SPEC.md section 5, "Choosing the audio").

Everything after this module sees one thing: a 12 kHz mono 16-bit WAV on the video's own
timeline, so sample n is heard at n / RATE seconds into the video.

Two decoders (SPEC.md section 5, "Reading and timing"):
- afconvert, built into macOS and the default there. It ignores MP4/MOV edit lists, so the
  start of each track is corrected here from the edit list and the encoder priming.
- PyAV (pip package `av`, FFmpeg's decoders), the default elsewhere. FFmpeg applies edit lists
  and priming itself, and each frame carries its presentation time, so no correction is needed.
Set DROP_FINDER_DECODER=pyav or afconvert to choose.
"""
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np

import paths
from finder import cache

RATE = 12000
CACHE = paths.CACHE
VERSION = "2"  # change whenever the prepared audio would come out different
KINDS = ("room", "line", "mixed")


class AudioError(Exception):
    pass


@dataclass(frozen=True)
class Choice:
    """Which audio to analyze: a track of the video, or a separate file, and its channel."""
    file: Path
    track: int = 0           # audio track, counted from 0 (afconvert --read-track)
    channel: str = "mix"     # "mix" or a channel number counted from 1
    separate: bool = False   # a separate file, which must be synced to the video

    @property
    def spec(self):
        """The --audio value that gives this choice back."""
        ch = {"mix": "", "1": ":L", "2": ":R"}.get(self.channel, f":{self.channel}")
        return f"{self.file}{ch}" if self.separate else f"{self.track + 1}{ch}"

    def label(self, channels=None):
        where = self.file.name if self.separate else f"track {self.track + 1}"
        if self.channel == "mix":
            return where + ("" if channels == 1 else ", all channels mixed")
        return where + ", " + {"1": "left", "2": "right"}.get(self.channel, f"channel {self.channel}")


def parse(spec, video):
    """--audio value: N or N:CH for track N of the video, or FILE or FILE:CH.

    CH is L, R, mix or a channel number from 1. Nothing means track 1, channels mixed.
    """
    if not spec:
        return Choice(video)
    spec = str(spec)
    name, _, ch = spec.rpartition(":")
    if not name or not re.fullmatch(r"(?i)l|r|mix|\d+", ch) or Path(spec).expanduser().is_file():
        name, ch = spec, "mix"
    ch = {"l": "1", "r": "2"}.get(ch.lower(), ch.lower())
    if ch != "mix" and int(ch) < 1:
        raise AudioError(f"channels are counted from 1: {spec}")
    if re.fullmatch(r"\d+", name) and not Path(name).is_file():
        if int(name) < 1:
            raise AudioError(f"tracks are counted from 1: {spec}")
        return Choice(video, int(name) - 1, ch)
    path = Path(name).expanduser().resolve()
    if not path.is_file():
        raise AudioError(f"--audio {spec}: not a track number or a file")
    return Choice(path, 0, ch, separate=path != video)


def suggest_kind(choice):
    """Line unless told otherwise: the owner records the mixer into the camera (decided 2026-12-21)."""
    return "line"


# ---------------------------------------------------------------- reading files

@dataclass
class Track:
    channels: int
    rate: int
    seconds: float
    priming: int  # samples afconvert drops from the start (0 with PyAV)


def decoder():
    """'afconvert' or 'pyav': DROP_FINDER_DECODER if set, else afconvert where it exists."""
    name = os.environ.get("DROP_FINDER_DECODER", "").strip().lower()
    if name not in ("", "afconvert", "pyav"):
        raise AudioError(f"DROP_FINDER_DECODER={name}: use afconvert or pyav")
    if name == "afconvert" and not shutil.which("afconvert"):
        raise AudioError("afconvert is only on macOS; use DROP_FINDER_DECODER=pyav")
    return name or ("afconvert" if shutil.which("afconvert") else "pyav")


def _av():
    try:
        import av
    except ImportError:
        raise AudioError("reading audio needs PyAV: run install.py again, or "
                         "<venv python> -m pip install av") from None
    return av


def _open_av(path):
    av = _av()
    try:
        return av.open(str(path))
    except av.error.FFmpegError as e:
        raise AudioError(f"can't read {path.name}: {e}") from None


def tracks(path):
    """Audio tracks in a file, in afconvert's --read-track order (file order, as PyAV lists them)."""
    if decoder() == "pyav":
        with _open_av(path) as c:
            out = []
            for s in c.streams.audio:
                cc = s.codec_context
                secs = float(s.duration * s.time_base) if s.duration else (c.duration or 0) / 1e6
                out.append(Track(cc.channels, cc.sample_rate, secs, 0))
        if not out:
            raise AudioError(f"no audio found in {path.name}")
        return out
    r = subprocess.run(["afinfo", str(path)], capture_output=True, text=True)
    out = []
    for part in r.stdout.split("----")[1:]:
        if not (m := re.search(r"Data format:\s+(\d+) ch,\s+(\d+) Hz", part)):
            continue
        dur = re.search(r"estimated duration: ([\d.]+)", part)
        prime = re.search(r"valid frames \+ (\d+) priming", part)
        out.append(Track(int(m[1]), int(m[2]), float(dur[1]) if dur else 0.0,
                         int(prime[1]) if prime else 0))
    if not out:
        raise AudioError(f"no audio found in {path.name}")
    return out


def mp4_tracks(path):
    """Every track of an MP4/MOV, read from box headers only (quick even for a 30 GB file):
    dicts with handler (b"soun", b"vide", ...), scale (media timescale), duration (media
    units), edits [(duration in movie units, media time)], stts [(count, delta)] and
    movie_scale. Empty for other files."""
    with open(path, "rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(4)
        if f.read(4) not in (b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip"):
            return []
        movie_scale, found = 1, []

        def walk(start, end, trak):
            nonlocal movie_scale
            pos = start
            while pos + 8 <= end:
                f.seek(pos)
                n, kind = struct.unpack(">I4s", f.read(8))
                head = 8
                if n == 1:
                    n, head = struct.unpack(">Q", f.read(8))[0], 16
                elif n == 0:
                    n = end - pos
                if n < head:
                    break
                body = pos + head
                if kind in (b"moov", b"edts", b"mdia", b"minf", b"stbl"):
                    walk(body, pos + n, trak)
                elif kind == b"trak":
                    t = {"edits": [], "scale": 0, "duration": 0, "handler": b"", "stts": []}
                    walk(body, pos + n, t)
                    found.append(t)
                elif kind == b"mvhd":
                    f.seek(body)
                    v = f.read(1)[0]
                    f.seek(body + (20 if v else 12))
                    movie_scale = struct.unpack(">I", f.read(4))[0]
                elif kind == b"mdhd" and trak is not None:
                    f.seek(body)
                    v = f.read(1)[0]
                    f.seek(body + (20 if v else 12))
                    trak["scale"] = struct.unpack(">I", f.read(4))[0]
                    trak["duration"] = struct.unpack(">Q" if v else ">I", f.read(8 if v else 4))[0]
                elif kind == b"hdlr" and trak is not None:
                    f.seek(body + 8)
                    trak["handler"] = trak["handler"] or f.read(4)
                elif kind == b"stts" and trak is not None:
                    f.seek(body + 4)
                    count = struct.unpack(">I", f.read(4))[0]
                    for _ in range(min(count, 100000)):
                        trak["stts"].append(struct.unpack(">II", f.read(8)))
                elif kind == b"elst" and trak is not None:
                    f.seek(body)
                    v = f.read(1)[0]
                    f.seek(body + 4)
                    count = struct.unpack(">I", f.read(4))[0]
                    for _ in range(min(count, 1000)):
                        dur, media = struct.unpack(">Qq" if v else ">Ii", f.read(16 if v else 8))
                        f.read(4)  # rate
                        trak["edits"].append((dur, media))
                pos += n

        walk(0, size, None)
    for t in found:
        t["movie_scale"] = movie_scale
    return found


def edit_lead(t, path=None):
    """(seconds of empty edit before a track, first media time in seconds)."""
    lead, media = 0.0, 0.0
    edits = list(t["edits"])
    while edits and edits[0][1] == -1:
        lead += edits.pop(0)[0] / t["movie_scale"]
    if edits and t["scale"]:
        media = edits[0][1] / t["scale"]
    if path and len([e for e in edits if e[1] != -1]) > 1:
        print(f"Note: {path.name} has a track cut into several edits; only the first is used.",
              file=sys.stderr)
    return lead, media


def edit_starts(path):
    """For each sound track of an MP4/MOV: (seconds of empty edit before it, first media
    time in seconds). Empty for other files."""
    return [edit_lead(t, path) for t in mp4_tracks(path) if t["handler"] == b"soun"]


def timing_shift(path, track):
    """Seconds to add to the decoder's times to get the file's own (presentation) times."""
    if decoder() == "pyav":
        return 0.0  # frames are placed by their presentation times in _extract_av
    info = tracks(path)[track]
    edits = edit_starts(path)
    lead, media = edits[track] if track < len(edits) else (0.0, 0.0)
    return info.priming / info.rate - media + lead


_stat_key = cache.stat_key  # name, size and modification time: see finder/cache.py


def extract(path, track):
    """All channels of one track at 12 kHz, extracted once and kept in the cache."""
    pyav = decoder() == "pyav"
    out = CACHE / f"{_stat_key(path)}-t{track}{'-pyav' if pyav else ''}.wav"
    if not out.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        part = out.with_suffix(".part")
        print(f"Extracting audio from {path.name} (track {track + 1})...", file=sys.stderr)
        if pyav:
            _extract_av(path, track, part)
        else:
            subprocess.run(["afconvert", str(path), str(part), "--read-track", str(track),
                            "-f", "WAVE", "-d", f"LEI16@{RATE}"], check=True)
        part.replace(out)
    return out


def _extract_av(path, track, out):
    """One track at RATE, 16-bit, all channels, on the file's presentation timeline: sample n is
    heard at n / RATE s. Leading silence is added if the track starts late; anything before 0
    (priming the decoder didn't drop) is cut."""
    av = _av()
    with _open_av(path) as c:
        streams = c.streams.audio
        if track >= len(streams):
            raise AudioError(f"{path.name} has {len(streams)} audio track(s); there is no track {track + 1}")
        s = streams[track]
        channels = s.codec_context.channels
        resampler = av.AudioResampler(format="s16", rate=RATE)
        written, start, warned = 0, None, False
        with wave.open(str(out), "wb") as w:
            w.setnchannels(channels)
            w.setsampwidth(2)
            w.setframerate(RATE)

            def put(frames):
                nonlocal written
                for f in frames:
                    x = f.to_ndarray().reshape(-1, channels)
                    if written < 0:  # still inside the part before 0
                        cut = min(-written, len(x))
                        x, written = x[cut:], written + cut
                    w.writeframes(x.astype("<i2").tobytes())
                    written += len(x)

            try:
                for frame in c.decode(s):
                    if frame.pts is None:
                        continue
                    t = float(frame.pts * frame.time_base)
                    if start is None:
                        start = int(round(t * RATE))
                        if start > 0:
                            w.writeframes(bytes(2 * channels * start))
                        written = start  # negative: samples to cut
                    elif not warned and abs(t * RATE - written) > 0.01 * RATE:  # resampler delay is far below 10 ms
                        print(f"Note: {path.name} track {track + 1} has a gap or jump near {t:.1f} s; "
                              "audio after it may be off by up to its length.", file=sys.stderr)
                        warned = True
                    put(resampler.resample(frame))
                put(resampler.resample(None))
            except av.error.FFmpegError as e:
                raise AudioError(f"decoding {path.name} track {track + 1} failed: {e}") from None
    if start is None:
        raise AudioError(f"no audio decoded from {path.name} track {track + 1}")



def _wav_header(f, path):
    """(rate, bytes per sample, channels, data offset, frames) of a PCM WAV, including the
    WAVE_FORMAT_EXTENSIBLE kind afconvert writes, which Python's wave module reads only from 3.12."""
    riff, _, kind = struct.unpack("<4sI4s", f.read(12))
    if riff != b"RIFF" or kind != b"WAVE":
        raise AudioError(f"not a WAV file: {path}")
    fmt = None
    while True:
        head = f.read(8)
        if len(head) < 8:
            raise AudioError(f"no audio data in {path}")
        cid, size = struct.unpack("<4sI", head)
        if cid == b"fmt ":
            body = f.read(size + (size & 1))
            tag, channels, rate, _, align, bits = struct.unpack("<HHIIHH", body[:16])
            if tag == 0xFFFE and len(body) >= 26:
                tag = struct.unpack("<H", body[24:26])[0]  # first bytes of the subformat GUID
            if tag != 1:
                raise AudioError(f"not integer PCM: {path}")
            fmt = (rate, bits // 8, channels, align)
        elif cid == b"data":
            if fmt is None:
                raise AudioError(f"WAV data before its format: {path}")
            data = f.tell()
            f.seek(0, 2)
            size = min(size, f.tell() - data) if size else f.tell() - data
            return fmt[0], fmt[1], fmt[2], data, size // fmt[3]
        else:
            f.seek(size + (size & 1), 1)


class Reader:
    """Random access to one channel (or the mix) of a 12 kHz WAV, as floats."""

    def __init__(self, path, channel="mix"):
        self.f = open(path, "rb")
        rate, width, self.channels, self.data, self.frames = _wav_header(self.f, path)
        if (rate, width) != (RATE, 2):
            raise AudioError(f"expected {RATE} Hz 16-bit: {path}")
        if channel != "mix" and int(channel) > self.channels:
            raise AudioError(f"channel {channel} asked for, but the audio has {self.channels}")
        self.channel = channel

    def read(self, start, end):
        """Samples start..end-1; zeros outside the file."""
        out = np.zeros(max(end - start, 0), np.float32)
        a, b = max(start, 0), min(end, self.frames)
        if a < b:
            self.f.seek(self.data + 2 * self.channels * a)
            x = np.frombuffer(self.f.read(2 * self.channels * (b - a)), "<i2").reshape(-1, self.channels)
            x = x.mean(1) if self.channel == "mix" else x[:, int(self.channel) - 1]
            out[a - start:b - start] = x.astype(np.float32) / 32768
        return out

    def close(self):
        self.f.close()


# ---------------------------------------------------------------- preparing the analysis audio

def write_mapped(reader, out, frames, source_index):
    """Write `frames` samples; sample n takes the source at index source_index(n) (float)."""
    part = out.with_suffix(".part")
    block = 60 * RATE
    with wave.open(str(part), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        for n0 in range(0, frames, block):
            n = np.arange(n0, min(n0 + block, frames))
            p = source_index(n)
            a = int(np.floor(p.min())) - 1
            b = int(np.ceil(p.max())) + 2
            if b - a > 4 * len(n) + 10:
                raise AudioError("sync map is too steep")
            x = reader.read(a, b)
            y = np.interp(p - a, np.arange(len(x)), x, left=0, right=0)
            w.writeframes((np.clip(y, -1, 1 - 1 / 32768) * 32768).round().astype("<i2").tobytes())
    part.replace(out)


def own_timeline(choice, shift):
    """The chosen channel as mono, on the file's own timeline (edit list and priming applied)."""
    parts = [VERSION, choice.spec, shift] + (["pyav"] if decoder() == "pyav" else [])
    key = hashlib.sha1(json.dumps(parts).encode()).hexdigest()[:10]
    out = CACHE / f"{_stat_key(choice.file)}-a{key}.wav"
    if not out.exists():
        r = Reader(extract(choice.file, choice.track), choice.channel)
        lead = shift * RATE
        write_mapped(r, out, int(round(r.frames + lead)), lambda n: n - lead)
        r.close()
    return out


def prepare(choice, video, offset=None):
    """The analysis WAV for this choice, on the video's timeline, and a summary for settings.json.

    offset (seconds into the video at which a separate file starts) replaces automatic sync.
    """
    tr = tracks(choice.file)
    if choice.track >= len(tr):
        raise AudioError(f"{choice.file.name} has {len(tr)} audio track(s); there is no track {choice.track + 1}")
    info = tr[choice.track]
    if choice.channel != "mix" and int(choice.channel) > info.channels:
        raise AudioError(f"{choice.label()}: that track has {info.channels} channel(s)")
    shift = timing_shift(choice.file, choice.track)
    summary = {"spec": choice.spec, "label": choice.label(info.channels),
               "file": str(choice.file), "timing_shift": round(shift, 6)}
    mono = own_timeline(choice, shift)
    if not choice.separate:
        return mono, summary

    from finder import sync  # only separate files need it
    if offset is not None:
        result = sync.constant(offset)
        frames = int(round(tracks(video)[0].seconds * RATE)) if _has_audio(video) else None
    else:
        try:
            ref, _ = prepare(Choice(video), video)
        except AudioError as e:
            raise AudioError(f"the video has no audio to sync to ({e}); give --offset") from e
        cached = CACHE / f"{_stat_key(video)}-sync-{mono.stem}-{sync.VERSION}.json"
        if cached.exists():
            result = json.loads(cached.read_text(encoding="utf-8"))
        else:
            print("Syncing the audio file to the video...", file=sys.stderr)
            result = sync.match(ref, mono)
            cached.write_text(json.dumps(result), encoding="utf-8")
        frames = Reader(ref).frames
    summary["sync"] = {k: v for k, v in result.items() if k != "knots"}
    knots = np.array(result["knots"], float)
    if frames is None:  # no video audio: cover the whole file
        last = Reader(mono).frames / RATE
        frames = int(max(np.max(sync.video_time(knots, np.array([0.0, last]))), 0) * RATE)
    key = hashlib.sha1(json.dumps([VERSION, mono.name, result["knots"], frames]).encode()).hexdigest()[:10]
    out = CACHE / f"{_stat_key(video)}-s{key}.wav"
    if not out.exists():
        r = Reader(mono)
        write_mapped(r, out, frames, lambda n: sync.file_time(knots, n / RATE) * RATE)
        r.close()
    return out, summary


def _has_audio(path):
    try:
        tracks(path)
        return True
    except AudioError:
        return False


# ---------------------------------------------------------------- listing

def describe(path, out_dir, separate=False):
    """Lines describing every track and channel of a file, and short samples to listen to."""
    lines = []
    tr = tracks(path)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = "file-" + re.sub(r"\W+", "-", path.stem) if separate else "track"
    for t, info in enumerate(tr):
        src = extract(path, t)
        r = Reader(src)
        h, m = divmod(int(info.seconds) // 60, 60)
        head = path.name if separate else f"track {t + 1}"
        lines.append(f"  {head}: {info.channels} channel(s), {info.rate} Hz, {h}:{m:02}:{int(info.seconds) % 60:02}")
        at = int(r.frames / 3)
        n = 30 * RATE
        clip = {}
        for ch in ["mix"] + [str(c + 1) for c in range(info.channels)] if info.channels > 1 else ["mix"]:
            r.channel = ch
            clip[ch] = r.read(at, at + n)
        levels = {}
        for ch in clip:
            r.channel = ch
            levels[ch] = _level(r)
        for ch, x in clip.items():
            c = Choice(path, t, ch, separate)
            name = f"{stem}{'' if separate else t + 1}-{ch if ch == 'mix' else {'1': 'L', '2': 'R'}.get(ch, ch)}.wav"
            _write(out_dir / name, x)
            lines.append(f"    --audio {c.spec if not separate else shell_spec(path, ch)}"
                         f"   {c.label(info.channels)}, level {levels[ch]:.0f} dB   sample: {name}")
        if info.channels == 2:
            same, why = _compare(r)
            lines.append("    left and right " + ("carry the same sound" if same else "differ") + f" ({why})")
        r.close()
    s = int(tr[0].seconds / 3)
    lines.append(f"  Samples are 30 s from {s // 3600}:{s // 60 % 60:02}:{s % 60:02}, in {out_dir}")
    return lines


def shell_spec(path, ch):
    from paths import quote
    suffix = {"mix": "", "1": ":L", "2": ":R"}.get(ch, f":{ch}")
    return quote(f"{path}{suffix}")


def _level(r):
    """Typical loud level (75th percentile of 1 s RMS) in dBFS, from one minute in ten."""
    vals = []
    for start in range(0, r.frames, 600 * RATE):
        x = r.read(start, min(start + 60 * RATE, r.frames))
        x = x[:len(x) // RATE * RATE].reshape(-1, RATE)
        vals += list(10 * np.log10((x * x).mean(1) + 1e-12))
    return float(np.percentile(vals, 75)) if vals else -120.0


def _compare(r):
    """Do left and right carry the same source? Waveform correlation and level difference."""
    corr, diff = [], []
    for start in range(0, r.frames, 600 * RATE):
        r.channel = "1"
        a = r.read(start, min(start + 60 * RATE, r.frames))
        r.channel = "2"
        b = r.read(start, min(start + 60 * RATE, r.frames))
        if (a * a).sum() > 0 and (b * b).sum() > 0:
            corr.append(float(np.corrcoef(a, b)[0, 1]))
            diff.append(10 * np.log10((a * a).mean() / (b * b).mean()))
    r.channel = "mix"
    if not corr:
        return False, "one side is silent"
    c, d = float(np.median(corr)), float(np.median(diff))
    return c >= 0.3 and abs(d) < 6, f"waveform correlation {c:.2f}, left {d:+.0f} dB against right"


def _write(path, x):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((np.clip(x, -1, 1 - 1 / 32768) * 32768).round().astype("<i2").tobytes())
