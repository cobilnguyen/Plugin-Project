"""The review server stops by itself once its pages are closed. About 15 seconds.

    .venv/bin/python tests/phase4/test_auto_stop.py

Talks to the server the way the page does (hello, alive, bye sent as text/plain like
navigator.sendBeacon), with a short grace and timeout. Checks it keeps running until a page has
opened, stops after the last page says bye, survives a reload (bye then hello) and a second tab,
counts a silent page as gone after the timeout, refuses a wrong id, Host or content type, and
keeps a save made just before closing. tests/phase4/tools/close_page.swift checks a real WebKit
page sends the bye.
"""
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Program"))
from finder import drops_csv, review_server  # noqa: E402

review_server.PAGE_GRACE = 0.5
review_server.PAGE_TIMEOUT = 2.5
failures = []


def check(ok, text):
    print(("ok    " if ok else "FAIL  ") + text)
    if not ok:
        failures.append(text)


class Server:
    def __init__(self, tmp):
        self.table = tmp / "drops.csv"
        self.table.write_text("time,breakdown,accept,hold,view\n00:01:22.153,medium,,,\n")
        (tmp / "review.html").write_text("page")
        (tmp / "audio.wav").write_bytes(b"RIFF")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.result = []
        self.thread = threading.Thread(target=lambda: self.result.append(review_server.serve(
            tmp / "review.html", tmp / "audio.wav", self.table, self.port)), daemon=True)
        self.thread.start()
        time.sleep(0.3)

    def call(self, path, body, kind="application/json", host=None):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        headers = {"Content-Type": kind}
        if host:
            headers["Host"] = host
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def hello(self):
        st, body = self.call("/hello", {})
        return json.loads(body)["id"] if st == 200 else None

    def bye(self, pid):
        return self.call("/bye", pid.encode(), "text/plain;charset=UTF-8")[0]

    def running(self, wait):
        self.thread.join(wait)
        return self.thread.is_alive()


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    for d in "abcd":
        (root / d).mkdir()

    s = Server(root / "a")
    check(s.running(1.5), "keeps running while no page has opened")
    pid = s.hello()
    check(bool(pid) and s.running(1.0), "keeps running while a page is open")
    st = s.call("/accept", {"time": "00:01:22.153", "accept": "yes"})[0]
    check(s.bye(pid) == 200, "bye accepted as text/plain")
    check(not s.running(2.0) and s.result == [True], f"stops after the last page closes ({s.result})")
    check(st == 200 and drops_csv.read_rows(s.table)[0]["accept"] == "yes", "a save made just before closing is kept")

    s = Server(root / "b")
    first = s.hello()
    s.bye(first)
    time.sleep(0.2)
    second = s.hello()
    check(s.running(1.5), "a reload (bye then hello within the grace) keeps it running")
    check(s.call("/alive", {"id": second})[0] == 200 and s.call("/alive", {"id": first})[0] == 404,
          "alive: known id 200, closed id 404 (the page then says hello again)")
    third = s.hello()
    s.bye(second)
    check(s.running(1.5), "a second tab still open keeps it running")
    check(s.bye("not-an-id") == 404, "bye with an unknown id is ignored")
    check(s.call("/bye", third.encode(), "text/plain", host="evil.example")[0] == 403, "bye from another Host refused")
    check(s.call("/hello", b"{}", "text/plain")[0] == 403, "hello without JSON refused (other websites can't open one)")
    check(s.running(0.1), "still running after the refused requests")
    s.bye(third)
    check(not s.running(2.0) and s.result == [True], "stops when the last tab closes")

    s = Server(root / "c")
    pid = s.hello()
    for _ in range(8):  # 4 s, past the 2.5 s timeout, checking in every 0.5 s
        s.call("/alive", {"id": pid})
        time.sleep(0.5)
    check(s.running(0.1), "a page that checks in keeps it running past the timeout")
    check(not s.running(4.0) and s.result == [True], "a page silent for the timeout counts as closed")

    s = Server(root / "d")
    s.hello()
    check(s.running(1.5), "no bye: keeps running within the timeout")

    # A real page in WebKit: built from the template, reloaded (stays up), then left (stops).
    if not shutil.which("swiftc"):
        print("skip  WebKit check (no swiftc)")
    else:
        tool = root / "close_page"
        subprocess.run(["swiftc", "-O", str(ROOT / "tests/phase4/tools/close_page.swift"), "-o", str(tool)], check=True)
        review_server.PAGE_GRACE, review_server.PAGE_TIMEOUT = 1.5, 60  # so only a bye can stop it
        folder = root / "e"
        folder.mkdir()
        wav = folder / "audio.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(12000)
            w.writeframes(bytes(2 * 12000 * 10))
        s = Server(folder)
        rows = drops_csv.read_rows(s.table)
        display = {"curve": np.zeros(1000), "slow": np.zeros(1000), "fps": 100, "low": -8, "high": -4}
        review_server.write_page(folder / "review.html", Path("set.mp4"), wav, rows, display, "test audio")
        page = subprocess.Popen([str(tool), f"http://localhost:{s.port}"], stdout=subprocess.PIPE, text=True)
        step = lambda: page.stdout.readline().strip()  # the tool prints loaded, reload, leave, exit
        while step() not in ("reload", ""):
            pass
        check(s.running(3.0), "WebKit: still running 3 s after the page reloaded")
        while step() not in ("leave", ""):
            pass
        check(not s.running(review_server.PAGE_GRACE + 2.5) and s.result == [True],
              "WebKit: stopped within the grace (+ the watcher's second) of leaving the page")
        page.wait(10)

if failures:
    sys.exit(f"\n{len(failures)} failed")
print("\nall passed")
