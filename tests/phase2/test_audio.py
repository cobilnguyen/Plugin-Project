"""Check choosing tracks and channels, and timing against AVFoundation.

    .venv/bin/python tests/phase2/test_audio.py [video, default ~/Desktop/HeTheySet.mp4] [--clip-only]

Set DROP_FINDER_DECODER=pyav to test the PyAV decoder (the one used on Windows) instead.

Builds a 20 s test clip from the video: its video and audio, plus a second track of
generated stereo PCM (left: 10 ms bursts at k + 0.25 s; right: a 440 Hz tone on even
seconds). Then checks that:
- tracks and channels are found and chosen as asked
- prepared audio lines up with AVFoundation (which applies edit lists) within 0.2 ms,
  on the clip and at three points of the full video
- the listing tells same-source and different-source channels apart
Needs the Xcode command line tools (swiftc) for the reference reader.
"""
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

from tools import BUILD, audio, timing_error, tool

TOL_MS = 0.2


def make_pcm(path, seconds=20, rate=48000):
    t = np.arange(seconds * rate) / rate
    left = np.zeros_like(t)
    for k in range(seconds):
        left[int((k + .25) * rate):int((k + .25) * rate) + 480] = 0.7
    right = 0.3 * np.sin(2 * np.pi * 440 * t) * ((t % 2) < 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.stack([left, right], 1) * 32767).astype("<i2").tobytes())


def main():
    args = [a for a in sys.argv[1:] if a != "--clip-only"]
    video = Path(args[0] if args else "~/Desktop/HeTheySet.mp4").expanduser().resolve()
    print(f"decoder: {audio.decoder()}")
    failures = []

    def check(ok, text):
        print(("ok    " if ok else "FAIL  ") + text)
        if not ok:
            failures.append(text)

    # Spec parsing
    for spec, want in (("2", (1, "mix", False)), ("1:L", (0, "1", False)), ("2:r", (1, "2", False)),
                       ("1:3", (0, "3", False)), (None, (0, "mix", False))):
        c = audio.parse(spec, video)
        check((c.track, c.channel, c.separate) == want, f"--audio {spec} -> track {c.track + 1}, channel {c.channel}")
    for bad in ("0", "1:0", "/no/such/file.wav"):
        try:
            audio.parse(bad, video)
            check(False, f"--audio {bad} refused")
        except audio.AudioError:
            check(True, f"--audio {bad} refused")

    BUILD.mkdir(parents=True, exist_ok=True)
    pcm, clip = BUILD / "lr.wav", BUILD / "multi.mov"
    make_pcm(pcm)
    subprocess.run([str(tool("compose")), str(video), "60", "20", str(pcm), str(clip)], check=True)
    tr = audio.tracks(clip)
    check(len(tr) == 2 and all(t.channels == 2 for t in tr), f"test clip: {len(tr)} audio tracks found")
    edits = audio.edit_starts(clip)
    print(f"      edit list starts: {edits}, timing shifts: "
          f"{[round(audio.timing_shift(clip, i) * 1000, 2) for i in range(len(tr))]} ms")

    # Timing on the clip, for each track and channel.
    for spec, track, ch in (("1", 0, "mix"), ("2", 1, "mix"), ("2:L", 1, "1"), ("2:R", 1, "2")):
        wav, _ = audio.prepare(audio.parse(spec, clip), clip)
        err, corr = timing_error(wav, clip, track, ch, 4.0, 10.0)
        check(abs(err) < TOL_MS and corr > 0.95, f"clip --audio {spec}: {err:+.3f} ms against AVFoundation (corr {corr:.3f})")

    # Channels carry what they should.
    r = audio.Reader(audio.prepare(audio.parse("2:L", clip), clip)[0])
    left = r.read(0, 2 * audio.RATE)
    r = audio.Reader(audio.prepare(audio.parse("2:R", clip), clip)[0])
    right = r.read(0, 2 * audio.RATE)
    burst = slice(int(.25 * audio.RATE), int(.26 * audio.RATE))
    tone = slice(int(.4 * audio.RATE), int(.9 * audio.RATE))
    check(np.abs(left[burst]).mean() > .3 and np.abs(left[tone]).mean() < .01, "left channel has the bursts only")
    check(np.abs(right[tone]).mean() > .1 and np.abs(right[burst]).max() < .35, "right channel has the tone only")

    # Listing
    with tempfile.TemporaryDirectory() as tmp:
        lines = audio.describe(clip, Path(tmp))
        text = "\n".join(lines)
        print("      " + text.replace("\n", "\n      "))
        check(text.count("carry the same sound") == 1 and text.count("differ") == 1,
              "listing: track 1 same sound, track 2 differs")
        check(len(list(Path(tmp).glob("*.wav"))) == 6, "listing: 6 samples written")

    # Timing through the full video.
    if video.stat().st_size > 1e8 and "--clip-only" not in sys.argv:
        wav, info = audio.prepare(audio.parse(None, video), video)
        length = audio.Reader(wav).frames / audio.RATE
        print(f"      full video timing shift {info['timing_shift'] * 1000:+.2f} ms")
        for at in (60.0, length / 2, length - 30):
            err, corr = timing_error(wav, video, 0, "mix", at, 10.0)
            check(abs(err) < TOL_MS and corr > 0.95, f"full video at {at:.0f} s: {err:+.3f} ms (corr {corr:.3f})")

    for p in audio.CACHE.glob(f"{audio._stat_key(clip)}*"):
        p.unlink()
    print(f"\n{'FAILED: ' + str(len(failures)) if failures else 'All passed'}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
