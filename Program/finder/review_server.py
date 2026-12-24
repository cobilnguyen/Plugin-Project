"""The review page: building review.html from the template, and serving it with its audio.

The server saves each yes/no, view and hold change to drops.csv and effect.json as it is made.
It stops by itself once every page it served has been closed (see serve).
"""
import html
import json
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

import paths
from finder import audio
from finder.drops_csv import (VIEWS, read_hold, read_rows, read_views, remove_move, seconds_of, set_accept,
                              set_hold, set_view, set_views)

HERE = Path(__file__).resolve().parent
PAGE_GRACE = 5  # seconds to wait after the last page closes, in case it is only reloading
PAGE_TIMEOUT = 600  # a page that hasn't checked in for this long is gone (browser quit or crashed)


def write_page(path, source, wav, rows, display, label):
    step = max(display["fps"] // 10, 1)
    curves = []
    for c in (display["curve"], display["slow"]):
        n = len(c) // step * step
        curves.append(np.clip(c[:n].reshape(-1, step).mean(1), -40, 10).round().astype(int).tolist())
    data = {"curve": curves[0], "slow": curves[1], "low": display["low"], "high": display["high"],
            "drops": [{"seconds": seconds_of(r["time"]), **{k: r.get(k) for k in
                       ("time", "breakdown", "accept", "hold", "view", "rise", "sub_rise")}} for r in rows],
            "hold": read_hold(path.with_name("drops.csv")),
            "views_on": sorted({"A", "B"} | set(read_views(path.with_name("drops.csv")))
                               | {r.get("view") for r in rows if r.get("view") in VIEWS[1:]})}
    page = (HERE / "review_template.html").read_text(encoding="utf-8")
    page = (page.replace("__NAME__", html.escape(source.name))
            .replace("__SOURCE__", html.escape(label))
            .replace("__TABLE__", html.escape(str(path.with_name("drops.csv").resolve())))
            .replace("__COMMAND__", html.escape(review_command(source, path.parent)))
            .replace("__AUDIO__", html.escape(wav.as_uri()))
            .replace("__DATA__", json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")))
    path.write_text(page, encoding="utf-8")


def review_command(source, out):
    cmd = [paths.venv_python(), paths.HERE / "drop_finder.py", source, "--review"]
    if out.resolve() != (paths.RESULTS / source.stem).resolve():
        cmd += ["--out", str(out)]
    return paths.command_line(cmd)



def serve(page, wav, table, port, add=None, choices=None, ready=None):
    """Serve the review page and its audio, and save yes/no and view changes. ready(url) is
    called once the page can be opened.

    Each open page says hello (gets an id), checks in every 30 s, and says bye when it closes.
    Once a page has said hello and none is left, the server stops after PAGE_GRACE seconds (a
    reload says bye then hello). A page silent for PAGE_TIMEOUT counts as closed. Control-C
    still stops it. Returns True if it stopped because the pages were closed."""
    lock = threading.Lock()
    served = {"wav": wav}
    pages_lock = threading.Lock()
    pages = {}  # page id -> last check-in (time.monotonic)
    state = {"seen": False, "empty_since": None, "closed": False}

    def page_event(kind, pid=None):
        """hello → new id; alive/bye → whether the id was known."""
        with pages_lock:
            if kind == "hello":
                pid = secrets.token_urlsafe(16)
                pages[pid] = time.monotonic()
                state["seen"], state["empty_since"] = True, None
                return pid
            if pid not in pages:
                return False
            if kind == "alive":
                pages[pid] = time.monotonic()
            else:
                del pages[pid]
                if not pages:
                    state["empty_since"] = time.monotonic()
            return True

    def all_closed():
        now = time.monotonic()
        with pages_lock:
            for pid, seen in list(pages.items()):
                if now - seen > PAGE_TIMEOUT:
                    del pages[pid]
                    if not pages:
                        state["empty_since"] = now - PAGE_GRACE
            since = state["empty_since"]
            return state["seen"] and not pages and since is not None and now - since >= PAGE_GRACE

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, text, kind="text/plain"):
            body = text.encode()
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            # Another website can't send JSON here without permission, which we never give.
            host = self.headers.get("Host", "").rsplit(":", 1)[0]
            if self.path == "/bye" and host in ("localhost", "127.0.0.1"):
                # Sent by navigator.sendBeacon as text/plain; the body is the page's secret id.
                pid = self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 100)).decode(errors="replace")
                return self.reply(200 if page_event("bye", pid) else 404, "bye")
            if (self.path not in ("/accept", "/view", "/views", "/hold", "/add-to-evaluation", "/choose-audio",
                                  "/switch-audio", "/remove", "/hello", "/alive")
                    or host not in ("localhost", "127.0.0.1")
                    or self.headers.get("Content-Type") != "application/json"):
                return self.reply(403, "not allowed")
            if self.path in ("/hello", "/alive"):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                if self.path == "/hello":
                    return self.reply(200, json.dumps({"id": page_event("hello")}), "application/json")
                try:
                    pid = json.loads(body)["id"]
                except (ValueError, KeyError, TypeError):
                    return self.reply(400, "bad request")
                return self.reply(200, "ok") if page_event("alive", pid) else self.reply(404, "unknown page")
            if self.path in ("/choose-audio", "/switch-audio"):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                if not choices:
                    return self.reply(404, "not available")
                try:
                    if self.path == "/choose-audio":
                        return self.reply(200, json.dumps(choices.choose()), "application/json")
                    change = json.loads(body)
                    if not isinstance(change, dict):
                        raise ValueError("bad request")
                    with lock:
                        result = choices.switch(change)
                        served["wav"] = result["wav"]
                    return self.reply(200, json.dumps({"notes": result["notes"], "summary": result["summary"]}),
                                      "application/json")
                except (ValueError, TypeError) as e:
                    return self.reply(400, str(e))
                except (audio.AudioError, OSError) as e:
                    return self.reply(500, str(e))
            if self.path == "/remove":
                try:
                    time = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))["time"]
                    seconds_of(time)
                    with lock:
                        remove_move(table, time)
                    return self.reply(200, "removed")
                except KeyError:
                    return self.reply(404, "there is no camera move at that time")
                except (ValueError, TypeError, AttributeError):
                    return self.reply(400, "bad request")
                except OSError as e:
                    return self.reply(500, str(e))
            if self.path == "/add-to-evaluation":
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
                try:
                    with lock:
                        return self.reply(200, add())
                except (OSError, ValueError) as e:
                    return self.reply(500, str(e))
            if self.path == "/hold":
                try:
                    hold = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))["hold"]
                    with lock:
                        return self.reply(200, json.dumps(set_hold(table, hold)), "application/json")
                except (KeyError, TypeError):
                    return self.reply(400, "bad request")
                except ValueError as e:
                    return self.reply(400, str(e))
                except OSError as e:
                    return self.reply(500, str(e))
            if self.path == "/views":
                try:
                    on = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))["on"]
                    if not isinstance(on, list) or not all(isinstance(v, str) for v in on):
                        raise TypeError
                except (ValueError, KeyError, TypeError):
                    return self.reply(400, "bad request")
                try:
                    with lock:
                        return self.reply(200, json.dumps(set_views(table, on)), "application/json")
                except ValueError as e:
                    return self.reply(409, str(e))
                except OSError as e:
                    return self.reply(500, str(e))
            try:
                change = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                time = change["time"]
                if self.path == "/view":
                    value = change["view"].strip().upper()
                    if value not in VIEWS:
                        raise ValueError
                else:
                    value = change["accept"]
                    if value not in ("yes", "no", "move"):
                        raise ValueError
                seconds_of(time)
            except (ValueError, KeyError, TypeError, AttributeError):
                return self.reply(400, "bad request")
            try:
                with lock:
                    if self.path == "/view":
                        set_view(table, time, value)
                    else:
                        set_accept(table, time, value, change.get("add") is True)
            except KeyError:
                return self.reply(404, "this time is not in drops.csv")
            except ValueError as e:
                return self.reply(409, str(e))
            except OSError as e:
                return self.reply(500, str(e))
            self.reply(200, "saved")

        def do_GET(self):
            if self.path == "/audio-choices":
                if not choices:
                    return self.reply(404, "not available")
                try:
                    return self.reply(200, json.dumps(choices.options()), "application/json")
                except (audio.AudioError, OSError, ValueError) as e:
                    return self.reply(500, str(e))
            if self.path == "/hold":
                return self.reply(200, json.dumps(read_hold(table)), "application/json")
            if self.path == "/views":
                try:
                    return self.reply(200, json.dumps(read_views(table)), "application/json")
                except (OSError, KeyError, ValueError, AttributeError) as e:
                    return self.reply(500, f"drops.csv is missing or damaged ({e})")
            if self.path == "/accept":
                try:
                    return self.reply(200, json.dumps(read_rows(table)), "application/json")
                except (OSError, KeyError, ValueError, AttributeError) as e:
                    return self.reply(500, f"drops.csv is missing or damaged ({e})")
            route = {"/": (page, "text/html; charset=utf-8"),
                     "/audio.wav": (served["wav"], "audio/wav")}.get(self.path.split("?")[0])
            if not route:
                return self.send_error(404)
            path, kind = route
            size = path.stat().st_size
            start, end = 0, size - 1
            # Browsers need byte ranges to jump around in the audio.
            m = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
            if m:
                start, end = int(m[1]), min(int(m[2] or end), end)
                if start > end:
                    return self.send_error(416)
            self.send_response(206 if m else 200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "no-store")
            if m:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            try:
                with open(path, "rb") as f:
                    f.seek(start)
                    left = end - start + 1
                    while left and (data := f.read(min(left, 1 << 18))):
                        self.wfile.write(data)
                        left -= len(data)
            except (BrokenPipeError, ConnectionResetError):
                pass  # the browser jumped elsewhere

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"Review page: http://localhost:{server.server_port}  (stops when you close the page, or Ctrl-C)",
              flush=True)
        done = threading.Event()

        def watch():
            while not done.wait(1):
                if all_closed():
                    state["closed"] = True
                    server.shutdown()
                    return

        threading.Thread(target=watch, daemon=True).start()
        if ready:
            ready(f"http://localhost:{server.server_port}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            done.set()
        with lock:  # let a save that is being written finish
            pass
        if state["closed"]:
            print("The review page was closed, so it has stopped.", flush=True)
        return state["closed"]
