"""Install from a clean copy of the project, run the workflow, uninstall. Touches nothing real:
the copy, Resolve folder and audio cache are all in a temporary folder.

    .venv/bin/python tests/phase4/test_install.py [video] [--python /usr/bin/python3] [--decoder pyav]

Copies the files git would ship (tracked and new, not ignored; no HANDOFF-*.md), runs
install.py with the given Python (default: Apple's /usr/bin/python3, as on a fresh Mac), then
drop_finder.py, the review page and make_drops.py on the video (default ~/Desktop/HeTheySet.mp4,
only read), then uninstalls with Mac/4. Uninstall, checking each step.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
failures = []


def check(ok, text):
    print(("ok    " if ok else "FAIL  ") + text)
    if not ok:
        failures.append(text)
    return ok


def served(args, cwd, env):
    """Run a command that serves the review page; return (page, everything it printed). Reads the
    address it prints, since 8360 may already be taken (another review page open)."""
    srv = subprocess.Popen([str(a) for a in args], cwd=cwd, env=env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True)
    said, url = [], None
    for line in srv.stdout:
        said.append(line)
        m = re.search(r"Review page: (http://localhost:\d+)", line)
        if m:
            url = m[1]
            break
    page = ""
    for _ in range(50):
        try:
            page = urllib.request.urlopen(url, timeout=2).read().decode() if url else ""
            break
        except OSError:
            time.sleep(0.2)
    srv.terminate()
    return page, "".join(said) + srv.communicate()[0]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("video", nargs="?", default="~/Desktop/HeTheySet.mp4")
    p.add_argument("--python", default="/usr/bin/python3")
    p.add_argument("--decoder", choices=["afconvert", "pyav"])
    a = p.parse_args()
    video = Path(a.video).expanduser().resolve()

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        tool, fusion = tmp / "tool", tmp / "Fusion"
        env = dict(os.environ, DROP_FINDER_CACHE=str(tmp / "cache"), DROP_REFRAMER_NO_REVEAL="1")
        if a.decoder:
            env["DROP_FINDER_DECODER"] = a.decoder
        files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT,
                               capture_output=True, text=True, check=True).stdout.splitlines()
        for f in files:
            if f.startswith("HANDOFF") or not (ROOT / f).is_file():
                continue
            (tool / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / f, tool / f)

        def run(*args, **kw):
            return subprocess.run([str(x) for x in args], cwd=tool, env=env, capture_output=True,
                                  text=True, **kw)

        if os.name != "nt":
            r = run("sh", "Mac/2. Find Drops.command", input="\n")
            check("isn't installed yet" in r.stdout, "Find Drops before installing says to install first")
        r = run(a.python, "Program/install.py", "--resolve-dir", fusion)
        print("      " + "\n      ".join(l for l in r.stdout.splitlines() if "numpy" in l and "|" in l))
        if not check(r.returncode == 0, f"install.py with {a.python}"):
            print(r.stdout[-2000:], r.stderr[-2000:])
            return
        check((fusion / "Fuses/DropReframer/DropReframer.fuse").is_file(), "Fuse copied")
        check((fusion / "Templates/Edit/Effects/DropReframer/DropReframer.setting").is_file(), "effect copied")
        py = tool / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")

        r = run(py, "Program/drop_finder.py", video)
        out = tool / "Results" / video.stem
        check(r.returncode == 0 and (out / "drops.csv").is_file(), "drop_finder.py: " + (r.stdout.strip().splitlines() or ["?"])[-1])

        srv = subprocess.Popen([str(py), "Program/drop_finder.py", str(video), "--review", "--port", "8379"],
                               cwd=tool, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        page = ""
        for _ in range(50):
            try:
                page = urllib.request.urlopen("http://127.0.0.1:8379", timeout=1).read().decode()
                break
            except OSError:
                time.sleep(0.2)
        srv.terminate()
        srv.wait()
        check("<title>Drops:" in page, "review page served")

        r = run(py, "Program/make_drops.py", video)
        check(r.returncode == 0 and (out / f"{video.stem}.drops").is_file(), "make_drops.py: " + (r.stdout.strip().splitlines() or ["?"])[0])

        # The experimental Drop Finder ships too: it must run, warn, and leave the working results alone.
        before = (out / "drops.csv").read_bytes()
        r = run(py, "Program/find_drops_experimental.py", video)
        exp = out / "experimental"
        check(r.returncode == 0 and "EXPERIMENTAL" in r.stderr and (exp / "phrase.csv").is_file()
              and "EXPERIMENTAL</strong>" in (exp / "review.html").read_text(encoding="utf-8")
              and (out / "drops.csv").read_bytes() == before,
              "find_drops_experimental.py: warns, writes experimental/, working drops.csv unchanged"
              + ("" if r.returncode == 0 else ":\n" + r.stderr[-800:]))

        # The double-click steps, given the video so no Open dialog is needed.
        shutil.rmtree(out)
        page, said = served([py, "Program/launcher.py", "find", video, "--no-browser"], tool, env)
        check("<title>Drops:" in page and "review page is opening" in said and (out / "drops.csv").is_file(),
              "launcher find: analyzed and served the review page")
        check((tool / "Results/last-video.txt").read_text().strip() == str(video), "launcher remembers the video")
        r = run(py, "Program/launcher.py", "make", video)
        check(r.returncode == 0 and (out / f"{video.stem}.drops").is_file() and "The drops file is" in r.stdout,
              "launcher make: wrote the drops file")

        # Reopening after an update: the page is rebuilt from the current template, drops.csv untouched.
        (out / "review.html").write_text("<title>Drops: old page</title>")
        before = (out / "drops.csv").read_bytes()
        page, said = served([py, "Program/launcher.py", "find", video, "--no-browser"], tool, env)
        check("analyzed before" in said and 'id="addmove"' in page and "old page" not in page
              and (out / "drops.csv").read_bytes() == before,
              "reopening rebuilds an old review page and leaves drops.csv as it was")

        keep = fusion / "Templates/Edit/Effects/DropReframer/Other.setting"
        keep.write_text("other effect")
        # The double-click file, as a user runs it (answers y), but aimed at the test Fusion folder.
        r = run("sh", "Mac/4. Uninstall.command", "--resolve-dir", fusion, input="y\n\n")
        check(r.returncode == 0 and "Removed." in r.stdout, "Mac/4. Uninstall"
              + ("" if "Removed." in r.stdout else ":\n" + r.stdout + r.stderr))
        check(not (fusion / "Fuses/DropReframer").exists(), "Fuse and its empty folder removed")
        check(keep.exists() and not (keep.parent / "DropReframer.setting").exists(), "effect removed, other effect kept")
        check(not (tool / ".venv").exists() and not (tmp / "cache").exists(), ".venv and cache removed")
        check((out / "drops.csv").exists(), "results kept")

    print(f"\n{'FAILED: ' + str(len(failures)) if failures else 'All passed'}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
