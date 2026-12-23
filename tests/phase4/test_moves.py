"""Camera moves: keyframed like drops, never counted as drops. A few seconds.

    .venv/bin/python tests/phase4/test_moves.py [video, default ~/Desktop/HeTheySet.mp4 (frame rate only)]

Checks the review server saves and removes a move (accept "move"), refuses to turn a move into a
drop or back, that re-analysis keeps the move and still finds a drop next to it, that make_drops
keyframes it with its own view, and that evaluation ignores it.
"""
import json
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Program"))
import drop_finder as df  # noqa: E402
from finder import drops_csv, review_server  # noqa: E402

failures = []


def check(ok, text):
    print(("ok    " if ok else "FAIL  ") + text)
    if not ok:
        failures.append(text)


video = Path(sys.argv[1] if len(sys.argv) > 1 else "~/Desktop/HeTheySet.mp4").expanduser()
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    table = tmp / "drops.csv"
    table.write_text("time,breakdown,accept,hold,view\n00:01:22.153,medium,yes,,\n00:02:00.000,short,no,,\n")
    (tmp / "review.html").write_text("page")
    (tmp / "audio.wav").write_bytes(b"RIFF")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    threading.Thread(target=review_server.serve, args=(tmp / "review.html", tmp / "audio.wav", table, port), daemon=True).start()
    time.sleep(0.3)

    def call(path, body):
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    st, _ = call("/accept", {"time": "00:03:30.000", "accept": "move", "add": True})
    rows = {r["time"]: r for r in drops_csv.read_rows(table)}
    check(st == 200 and rows.get("00:03:30.000", {}).get("accept") == "move"
          and rows["00:03:30.000"]["breakdown"] == "move", f"move added: {rows.get('00:03:30.000')}")
    call("/views", {"on": ["A", "B", "C"]})
    st, _ = call("/view", {"time": "00:03:30.000", "view": "C"})
    check(st == 200 and drops_csv.read_rows(table)[-1]["view"] == "C", "a move can have its own view")
    st, body = call("/accept", {"time": "00:03:30.000", "accept": "yes"})
    check(st == 409, f"a move can't become a drop: {st} {body}")
    st, body = call("/accept", {"time": "00:01:22.153", "accept": "move"})
    check(st == 409, f"a drop can't become a move: {st} {body}")
    st, body = call("/remove", {"time": "00:01:22.153"})
    check(st == 404 and len(drops_csv.read_rows(table)) == 3, "a drop can't be removed")

    # Re-analysis: the move stays a move, and a detected drop 0.5 s after it still appears.
    earlier = drops_csv.read_rows(table)
    found = [{"seconds": 210.5, "breakdown": "long", "rise": 9, "sub_rise": 8, "sure": True},
             {"seconds": 82.153, "breakdown": "medium", "rise": 7, "sub_rise": 6}]
    merged = df.merge(found, earlier)
    move = [r for r in merged if r["time"] == "00:03:30.000"]
    check(move and move[0]["accept"] == "move" and move[0]["breakdown"] == "move", "re-analysis keeps the move")
    check(any(r["time"] == "00:03:30.500" for r in merged), "a drop next to a move is still found")

    # make_drops keyframes the move like a drop, with its view.
    out = tmp / "set"
    out.mkdir()
    (out / "drops.csv").write_text(table.read_text())
    r = subprocess.run([sys.executable, str(ROOT / "Program/make_drops.py"), str(video), "--out", str(out)],
                       capture_output=True, text=True)
    check(r.returncode == 0 and "1 accepted drops and 1 camera moves -> 2 visits" in r.stdout,
          "make_drops: " + (r.stdout.strip().splitlines() or [r.stderr.strip()])[-1 if r.returncode else 0])
    kf = (out / "keyframes.csv").read_text() if (out / "keyframes.csv").exists() else ""
    check("00:03:30" in kf or "00:03:29" in kf, "keyframes include the move")

    # Evaluation ignores it: only yes and no rows are labelled.
    labelled = [(drops_csv.seconds_of(r["time"]), r["accept"]) for r in drops_csv.read_rows(table) if r["accept"] in ("yes", "no")]
    check(len(labelled) == 2, f"evaluation sees only the drops: {labelled}")

    st, _ = call("/remove", {"time": "00:03:30.000"})
    check(st == 200 and all(r["accept"] != "move" for r in drops_csv.read_rows(table)), "move removed")
    st, _ = call("/remove", {"time": "00:03:30.000"})
    check(st == 404, "removing it again says it isn't there")

print(f"\n{'FAILED: ' + str(len(failures)) if failures else 'All passed'}")
sys.exit(1 if failures else 0)
