"""Tests the review server's view picker and hold endpoints (/view, /views, /hold). About 1 s.

Run from the project folder: .venv/bin/python tests/phase3/test_review_views.py
"""
import json
import socket
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Program"))
from finder import drops_csv, review_server  # noqa: E402

failed = 0


def check(name, cond, detail=""):
    global failed
    if not cond:
        failed += 1
        print(f"FAIL {name} {detail}")


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    table = tmp / "drops.csv"
    table.write_text("time,breakdown,accept,hold,view\n00:01:00.000,long,yes,,\n00:02:00.000,short,,,\n")
    (tmp / "review.html").write_text("page")
    (tmp / "audio.wav").write_bytes(b"RIFF")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    threading.Thread(target=review_server.serve, args=(tmp / "review.html", tmp / "audio.wav", table, port),
                     daemon=True).start()
    base = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            urllib.request.urlopen(base + "/views", timeout=1)
            break
        except OSError:
            time.sleep(0.05)

    def call(path, body=None, host=None):
        req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        if host:
            req.add_header("Host", host)
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def views_in_file():
        return [r["view"] for r in drops_csv.read_rows(table)]

    check("A and B start on", call("/views") == (200, '["A", "B"]'), call("/views"))
    check("a view that's off is refused", call("/view", {"time": "00:01:00.000", "view": "C"})[0] == 409)
    st, body = call("/views", {"on": ["c"]})
    check("switch C on", (st, body) == (200, '["A", "B", "C"]'), (st, body))
    check("effect.json written", json.loads((tmp / "effect.json").read_text()) == {"views_on": ["A", "B", "C"]})
    check("choose C", call("/view", {"time": "00:01:00.000", "view": "c"}) == (200, "saved"))
    check("C saved in drops.csv", views_in_file() == ["C", ""], views_in_file())
    st, body = call("/views", {"on": []})
    check("C can't be switched off while used", st == 409 and "pick another view" in body, (st, body))
    check("back to Rotation", call("/view", {"time": "00:01:00.000", "view": ""}) == (200, "saved"))
    check("C switched off once unused", call("/views", {"on": []}) == (200, '["A", "B"]'))
    check("B always allowed", call("/view", {"time": "00:02:00.000", "view": "B"}) == (200, "saved"))
    check("unknown letter refused", call("/view", {"time": "00:01:00.000", "view": "Z"})[0] == 400)
    check("unknown time refused", call("/view", {"time": "00:09:00.000", "view": "A"})[0] == 404)
    check("bad views body refused", call("/views", {"on": "C"})[0] == 400)
    check("other sites refused", call("/view", {"time": "00:01:00.000", "view": "A"}, host="evil.example")[0] == 403)
    check("yes/no still saved", call("/accept", {"time": "00:02:00.000", "accept": "no"}) == (200, "saved"))
    rows = drops_csv.read_rows(table)
    check("other columns kept", [(r["accept"], r["view"]) for r in rows] == [("yes", ""), ("no", "B")], rows)
    check("hold starts at the default", call("/hold") == (200, "15"), call("/hold"))
    check("hold saved", call("/hold", {"hold": 20.5}) == (200, "20.5"))
    saved = json.loads((tmp / "effect.json").read_text())
    check("hold and views kept together", saved == {"views_on": ["A", "B"], "hold": 20.5}, saved)
    check("hold read back", call("/hold") == (200, "20.5"))
    for bad in (-1, 4000, "x", True, None):
        check(f"bad hold {bad!r} refused", call("/hold", {"hold": bad})[0] == 400)
    check("hold unchanged after bad input", call("/hold") == (200, "20.5"))
    table.write_text(table.read_text().replace("00:02:00.000,short,no,,B", "00:02:00.000,short,no,,E"))
    check("a view typed into drops.csv counts as on", "E" in json.loads(call("/views")[1]))

print("All passed" if not failed else f"{failed} failed")
sys.exit(1 if failed else 0)
