"""The audio cache: what's in it, and keeping it within a size limit (SPEC section 5, "Cache").

Every cache file belongs to one source file (a video or a separate audio file), named by its
key: name, size and modification time. All files of one key form a group, kept or removed
together. Find Drops calls clean() after each set: the test sets' groups (those listed in
evaluation/sets.json) are always kept, then the most recently used other sets up to LIMIT,
and older ones are removed. Nothing here needs numpy, so install.py can use it.
"""
import json
import os
import re
import time
from pathlib import Path

import paths

LIMIT = 5 * 10 ** 9  # bytes of cached audio kept for sets that aren't test sets
SETS = paths.HERE / "evaluation" / "sets.json"
# <key>-t<track>[-pyav].wav, -a<code>.wav (analysis copy), -s<code>.wav (synced file), -sync-...json
NAME = re.compile(r"^(?P<key>.+-\d+-\d+)-(?:t\d+(?:-pyav)?|a[0-9a-f]+|s[0-9a-f]+|sync-.+)\.(?:wav|json)$")


def stat_key(path):
    """The cache key of a source file: a changed or replaced file gets a new key."""
    st = Path(path).stat()
    return f"{Path(path).stem}-{st.st_size}-{st.st_mtime_ns}"


def groups(folder=None):
    """{key: {"files", "size" (bytes), "used" (latest modification time)}} of the cache's files."""
    folder = Path(folder or paths.CACHE)
    out = {}
    for f in folder.iterdir() if folder.is_dir() else ():
        m = NAME.match(f.name)
        if not m or not f.is_file():
            continue
        st = f.stat()
        g = out.setdefault(m["key"], {"files": [], "size": 0, "used": 0})
        g["files"].append(f)
        g["size"] += st.st_size
        g["used"] = max(g["used"], st.st_mtime)
    return out


def test_sets(sets=SETS):
    """Keys of the test sets' videos and separate audio files, and the names (stems) of any that
    can't be found, whose files are then kept by name."""
    keys, stems = set(), set()
    try:
        listed = json.loads(Path(sets).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return keys, stems
    for entry in listed.values():
        for p in (entry.get("video"), entry.get("audio")):
            if not p or re.fullmatch(r"\d+(:\w+)?", p):  # a track number, not a file
                continue
            path = Path(p.rsplit(":", 1)[0] if re.search(r":(L|R|mix|\d+)$", p) else p).expanduser()
            try:
                keys.add(stat_key(path))
            except OSError:
                stems.add(path.stem)
    return keys, stems


def is_test(key, tests):
    keys, stems = tests
    return key in keys or key.rsplit("-", 2)[0] in stems


def keys_for(source, out):
    """Cache keys of a set's video and of its separate audio file, if it has one."""
    keys = {stat_key(source)}
    try:
        f = json.loads((Path(out) / "settings.json").read_text(encoding="utf-8")).get("audio", {}).get("file")
        if f and Path(f).exists():
            keys.add(stat_key(f))
    except (OSError, ValueError):
        pass
    return keys


def _remove(files):
    for f in files:
        try:
            f.unlink()
        except OSError:
            pass


def clean(keep=(), limit=LIMIT, folder=None, sets=SETS):
    """Mark the sets in keep as just used, then remove the least recently used sets that aren't
    test sets until the rest fit within limit. Returns {"removed", "freed", "size", "tests"}."""
    g = groups(folder)
    now = time.time()
    for k in keep:
        for f in g.get(k, {}).get("files", []):
            os.utime(f, (now, now))
        if k in g:
            g[k]["used"] = now
    tests = test_sets(sets)
    test_size = sum(v["size"] for k, v in g.items() if is_test(k, tests))
    others = sorted((k for k in g if not is_test(k, tests)), key=lambda k: -g[k]["used"])
    kept = removed = freed = 0
    for k in others:
        if k in keep or kept + g[k]["size"] <= limit:  # the set in use is never removed
            kept += g[k]["size"]
            continue
        # Over the limit: this set and every older one go, so recency decides, not size.
        for old in others[others.index(k):]:
            if old not in keep:
                _remove(g[old]["files"])
                removed += 1
                freed += g[old]["size"]
            else:
                kept += g[old]["size"]
        break
    return {"removed": removed, "freed": freed, "size": kept + test_size, "tests": test_size}


def clear(everything=False, folder=None, sets=SETS):
    """Empty the cache, keeping the test sets' audio unless everything. Returns bytes freed."""
    g = groups(folder)
    tests = test_sets(sets)
    freed = 0
    for k, v in g.items():
        if everything or not is_test(k, tests):
            _remove(v["files"])
            freed += v["size"]
    return freed


def gb(size):
    return f"{size / 1e9:.1f} GB"


def cleaned_note(result):
    """One line for the terminal, or "" if nothing was removed."""
    if not result["removed"]:
        return ""
    sets = "set" if result["removed"] == 1 else "sets"
    return (f"Audio cache: removed {result['removed']} older {sets} ({gb(result['freed'])}) to keep other sets under "
            f"{gb(LIMIT)}; they now use {gb(result['size'] - result['tests'])}, plus {gb(result['tests'])} for the "
            "test sets, which are always kept. A removed set reads its audio again if it's reopened.")
