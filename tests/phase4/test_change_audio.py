"""Check Change audio on the review page, through the review server as the page uses it.

    .venv/bin/python tests/phase4/test_change_audio.py [video, default ~/Desktop/HeTheySet.mp4]

Builds a 5 min clip of the video (1:00 to 6:00, four accepted drops in it) with a separate audio
file next to it: the clip's own audio from 3 s in, quieter. Then checks that the page lists that
file, switches to it (synced, as room sound) keeping a yes, switches back to the video's left
channel as line sound, and refuses bad requests. The Open dialog itself needs a person: use
Choose another file... on the page. Needs swiftc (phase 2 compose helper).
"""
import json
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Program"))
sys.path.insert(0, str(ROOT / "tests/phase2"))
from tools import tool  # noqa: E402

import drop_finder as df  # noqa: E402
from finder import audio, drops_csv, review_server  # noqa: E402

failures = []


def check(ok, text):
    print(("ok    " if ok else "FAIL  ") + text)
    if not ok:
        failures.append(text)
    return ok


def call(port, path, body=None):
    req = urllib.request.Request(f"http://localhost:{port}{path}", method="POST" if body is not None else "GET",
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def main():
    video = Path(sys.argv[1] if len(sys.argv) > 1 else "~/Desktop/HeTheySet.mp4").expanduser().resolve()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp).resolve()  # /var is /private/var on macOS
        silence = tmp / "silence.wav"
        with wave.open(str(silence), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(48000)
            w.writeframes(bytes(2 * 48000))
        clip = tmp / "set" / "NewSet.mov"
        clip.parent.mkdir()
        subprocess.run([str(tool("compose")), str(video), "60", "300", str(silence), str(clip)], check=True,
                       capture_output=True)
        # The separate recording: the clip's audio from 3 s in, 6 dB quieter, next to the clip.
        r = audio.Reader(audio.prepare(audio.Choice(clip), clip)[0])
        x = r.read(3 * audio.RATE, r.frames) * 0.5
        r.close()
        sep = clip.with_name("mixer.wav")
        with wave.open(str(sep), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(audio.RATE)
            w.writeframes((x * 32767).astype("<i2").tobytes())

        out = tmp / "out"
        res = df.analyze(clip, out)
        check(any("Also found next to the video: mixer.wav" in n for n in res["notes"]),
              "command line mentions mixer.wav")
        rows = drops_csv.read_rows(out / "drops.csv")
        first = rows[0]["time"]
        drops_csv.set_accept(out / "drops.csv", first, "yes")
        print(f"      video audio: {len(rows)} drops, marked {first} yes")

        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        threading.Thread(target=review_server.serve, args=(out / "review.html", res["wav"], out / "drops.csv", port,
                                                None, df.AudioChoices(clip, out)), daemon=True).start()
        time.sleep(0.5)

        st, body = call(port, "/audio-choices")
        a = json.loads(body) if st == 200 else {}
        check(st == 200 and [f["name"] for f in a.get("found", [])] == ["mixer.wav"]
              and a["current"]["file"] is None and a["current"]["kind"] == "line"
              and a["video"]["tracks"] == [2, 1], f"choices: {body[:200]!r}")

        st, body = call(port, "/switch-audio", {"file": str(sep), "channel": "mix", "kind": "room"})
        check(st == 200, f"switch to mixer.wav as room: {st} {body[:200]!r}")
        saved = json.loads((out / "settings.json").read_text())
        sync = saved["audio"].get("sync", {})
        check(saved["audio"]["spec"] == str(sep) and saved["kind"] == "room", f"settings: {saved['audio']['spec']}, {saved['kind']}")
        check(abs(sync.get("offset", 99) - 3.0) < 0.002, f"synced: starts {sync.get('offset')} s into the video (3.0 expected)")
        rows = drops_csv.read_rows(out / "drops.csv")
        kept = [r for r in rows if abs(drops_csv.seconds_of(r["time"]) - drops_csv.seconds_of(first)) < 0.05]
        check(kept and kept[0]["accept"] == "yes", f"yes kept on {first}: {kept[:1]}")
        st, page = call(port, "/")
        check(b"mixer.wav" in page and b"room audio" in page, "page now says mixer.wav, room audio")
        st, body = call(port, "/audio.wav?123")
        check(st == 200 and len(body) == res["wav"].stat().st_size and body != res["wav"].read_bytes(),
              "audio.wav now serves the synced file")
        st, body = call(port, "/audio-choices")
        check(json.loads(body)["current"]["file"] == str(sep), "choices show mixer.wav as current")

        st, body = call(port, "/switch-audio", {"file": None, "track": 0, "channel": "1", "kind": "line"})
        saved = json.loads((out / "settings.json").read_text())
        check(st == 200 and saved["audio"]["spec"] == "1:L" and saved["kind"] == "line",
              f"back to the video's left channel as line: {saved['audio']['spec']}")

        for bad, why in (({"file": None, "kind": "loud"}, "unknown kind"),
                         ({"file": str(tmp / "nope.wav"), "kind": "line"}, "missing file"),
                         ({"file": None, "channel": "x;rm", "kind": "line"}, "bad channel")):
            st, body = call(port, "/switch-audio", bad)
            check(st == 400, f"refuses {why}: {st} {body[:80]!r}")
        st, body = call(port, "/switch-audio", {"file": None, "track": 0, "channel": "3", "kind": "line"})
        check(st == 500 and b"channel" in body, f"reports a channel the track hasn't got: {body[:100]!r}")

        for p in audio.CACHE.glob(f"{audio._stat_key(clip)}*"):
            p.unlink()
    print(f"\n{'FAILED: ' + str(len(failures)) if failures else 'All passed'}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
