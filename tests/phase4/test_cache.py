"""Checks the audio cache clean-up (Program/finder/cache.py) and install.py --clear-cache. A second.

    .venv/bin/python tests/phase4/test_cache.py

Works in a temporary cache with sparse files (large sizes, no disk space): test sets are always
kept, the set in use is kept, then the most recently used sets up to the limit, older ones go.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
import temp_cache  # noqa: E402,F401
sys.path.insert(0, str(ROOT / "Program"))
from finder import cache  # noqa: E402

GB = 10 ** 9
failures = []


def check(ok, label):
    print(("ok    " if ok else "FAIL  ") + label)
    if not ok:
        failures.append(label)


def fake(folder, key, gb, age_days, kinds=("t0", "a0123456789")):
    """Cache files for one source, gb in all, last used age_days ago."""
    when = time.time() - age_days * 86400
    for k in kinds:
        f = folder / f"{key}-{k}.wav"
        with open(f, "wb") as h:
            h.truncate(int(gb * GB / len(kinds)))
        os.utime(f, (when, when))


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        folder, videos = tmp / "cache", tmp / "videos"
        folder.mkdir()
        videos.mkdir()
        test_video, current = videos / "TestSet.mp4", videos / "Tonight.mp4"
        for v in (test_video, current):
            v.write_bytes(b"x" * 100)
        sets = tmp / "sets.json"
        sets.write_text(json.dumps({
            "TestSet": {"video": str(test_video), "drops": "sets/TestSet.csv", "audio": "1"},
            "Gone": {"video": str(videos / "Gone.mp4"), "drops": "sets/Gone.csv", "audio": "1"}}))

        fake(folder, cache.stat_key(test_video), 3, 300)          # test set: oldest, still kept
        fake(folder, "Gone-555-666", 1, 200)                       # test set whose video is missing
        fake(folder, cache.stat_key(current), 1.5, 100)           # the set being opened now
        for name, age in (("New", 1), ("Mid", 5), ("Old", 30), ("Older", 60)):
            fake(folder, f"{name}-123-456", 1.5, age)
        (folder / "notes.txt").write_text("not a cache file")
        fake(folder, "Sync-77-88", 0.5, 2, kinds=("t0", "s0abc", "sync-mono-1.json"))

        before = cache.groups(folder)
        check(len(before) == 8, f"groups by source file: {len(before)} (expected 8)")
        result = cache.clean({cache.stat_key(current)}, limit=5 * GB, folder=folder, sets=sets)
        after = cache.groups(folder)
        left = {k.split("-")[0] for k in after}
        # Not test sets, newest first: Tonight (in use) 1.5, New 1.5, Sync 0.5 = 3.5; Mid would make 5.0 (fits);
        # Old would make 6.5: Old and Older go.
        check(left == {"TestSet", "Gone", "Tonight", "New", "Sync", "Mid"}, f"kept: {sorted(left)}")
        check(result["removed"] == 2 and abs(result["freed"] - 3 * GB) < 10, f"removed 2 sets, 3 GB: {result}")
        check(abs(result["tests"] - 4 * GB) < 10 and abs(result["size"] - 9 * GB) < 10,
              "test sets (4 GB) don't count toward the limit")
        check(after[cache.stat_key(current)]["used"] > time.time() - 60, "the set in use is marked as just used")
        check((folder / "notes.txt").exists(), "files that aren't cache files are left alone")
        check("removed 2 older sets (3.0 GB)" in cache.cleaned_note(result), "note: " + cache.cleaned_note(result))

        again = cache.clean({cache.stat_key(current)}, limit=5 * GB, folder=folder, sets=sets)
        check(again["removed"] == 0 and cache.cleaned_note(again) == "", "a second clean-up removes nothing")

        tiny = cache.clean({cache.stat_key(current)}, limit=1 * GB, folder=folder, sets=sets)
        left = {k.split("-")[0] for k in cache.groups(folder)}
        check(left == {"TestSet", "Gone", "Tonight"}, f"limit below the set in use: it's kept anyway ({sorted(left)})")

        freed = cache.clear(folder=folder, sets=sets)
        left = {k.split("-")[0] for k in cache.groups(folder)}
        check(left == {"TestSet", "Gone"} and abs(freed - 1.5 * GB) < 10, f"clear: test sets kept ({sorted(left)})")
        cache.clear(everything=True, folder=folder, sets=sets)
        check(not cache.groups(folder), "clear everything: empty")
        check(tiny["removed"] == 3, f"tight limit removed 3 sets ({tiny['removed']})")

    # install.py --clear-cache, as a terminal user runs it, on the temporary cache.
    c = Path(os.environ["DROP_FINDER_CACHE"])
    c.mkdir(parents=True, exist_ok=True)
    fake(c, "Other-1-2", 0.2, 3)
    r = subprocess.run([sys.executable, str(ROOT / "Program/install.py"), "--clear-cache"],
                       capture_output=True, text=True)
    check(r.returncode == 0 and not cache.groups(c) and "Cleared 0.2 GB" in r.stdout,
          "install.py --clear-cache: " + (r.stdout.strip() or r.stderr.strip()[-300:]))
    print(f"\n{'FAILED: ' + str(len(failures)) if failures else 'All passed'}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
