"""Tests the keyframe step (keyframes.py, effect_setting.py, make_drops.py). About 5 s.

Run from the project folder: .venv/bin/python tests/phase3/test_keyframes.py
The end-to-end check reads only the header of ~/Desktop/HeTheySet.mp4 (skipped if missing).
"""
import random
import re
import subprocess
import sys
import tempfile
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Program"))
import effect_setting  # noqa: E402
import keyframes  # noqa: E402

LUA = "/opt/homebrew/bin/lua"
VIDEO = Path.home() / "Desktop/HeTheySet.mp4"
failed = 0


def check(name, cond, detail=""):
    global failed
    if not cond:
        failed += 1
        print(f"FAIL {name} {detail}")


def keys(drops, fps=24, **kw):
    return keyframes.all_keys(keyframes.plan(drops, fps, **kw))


def one(t, h=None):
    return [(F(str(t)), h)]


# --- Controls in the .setting match the Fuse ---
fuse = (ROOT / "Program/resolve/DropReframer.fuse").read_text()
ids = re.findall(r'AddInput\([^,]+,\s*"(\w+)"', fuse)
ids += [f"{l}{c}" for l in effect_setting.LETTERS for c in ("FieldOfView", "Pitch", "Yaw", "Roll")
        if f'l .. "{c}"' in fuse]
ids += [f"UseView{l}" for l in effect_setting.LETTERS[2:] if '"UseView" .. l' in fuse]
ids = [i for i in ids if i not in ("Image", "UseView", *effect_setting.HIDDEN)]  # "UseView" .. l is a prefix
check("every Fuse control is exposed", set(ids) == set(effect_setting.CONTROLS),
      f"only in Fuse: {set(ids) - set(effect_setting.CONTROLS)}, only in setting: {set(effect_setting.CONTROLS) - set(ids)}")

# --- Basic move at 24 fps: drop at 60 s ---
k = keys(one(60))
check("single drop", k == [(1428, 1), (1440, 2), (1800, 2), (1812, 3)], k)
check("row hold overrides", keys(one(60, 5)) == [(1428, 1), (1440, 2), (1560, 2), (1572, 3)])
check("cut", keys(one(60), duration=0) == [(1439, 1), (1440, 2), (1799, 2), (1800, 3)], keys(one(60), duration=0))
check("longer move", keys(one(60), duration=1) == [(1416, 1), (1440, 2), (1800, 2), (1824, 3)])

# --- A drop before the camera is home restarts the hold (b1, c1, min-home) ---
def visits(times, **kw):
    return [len(m.drops) for m in keyframes.plan([(F(str(t)), None) for t in times], 24, **kw)]

check("drop during hold joins", visits([60, 70]) == [2])
check("hold restarts from the new drop", keys([(F(60), None), (F(70), None)])[-2:] == [(2040, 2), (2052, 3)])
check("drop during return joins (b1)", visits([60, 75.2]) == [2])
check("move-in overlapping the return joins (c1)", visits([60, 75.8]) == [2])
check("under min-home joins", visits([60, 77.4]) == [2])
check("over min-home is a new visit", visits([60, 78.1]) == [1, 1])
check("min-home 0: just home is a new visit", visits([60, 76.0], min_home=0) == [1, 1])
check("min-home 0: overlap still joins", visits([60, 75.8], min_home=0) == [2])
check("chain of drops", visits([60, 70, 80, 90, 120]) == [4, 1])
k2 = keys([(F(60), None), (F("78.1"), None)])
check("second visit uses positions 3 to 5", [p for _, p in k2] == [1, 2, 2, 3, 3, 4, 4, 5], k2)

# --- Ends and starts ---
m = keyframes.plan(one(60), 24, end_frame=1700)
check("video ends during hold: no return", not m[0].returns and m[0].keys == [(1428, 1), (1440, 2)], m[0].keys)
check("return starting before the end is kept", keyframes.plan(one(60), 24, end_frame=1805)[0].returns)
check("drop at 0.2 s starts at frame 0", keys(one(0.2))[0] == (0, 1), keys(one(0.2)))
check("drop at 0", keys(one(0))[0] == (0, 2), keys(one(0)))
check("clip offset", keys(one(60), offset=F(1, 2))[1] == (1428, 2))

# --- Exact frame rates over 12 hours ---
for fps in (F(24), F(25), F(30000, 1001), F(24000, 1001), F(60000, 1001)):
    rng = random.Random(int(fps * 1000))
    t, times = F(5), []
    while t < 12 * 3600:
        times.append(t)
        t += F(rng.randint(20000, 400000), 1000)
    plan = keyframes.plan([(x, None) for x in times], fps, min_home=0)
    worst_land = worst_home = F(0)
    frames_ok = True
    for mv in plan:
        land = [f for f, p in mv.keys if p % 2 == 0][0]
        home = mv.keys[-1][0]
        worst_land = max(worst_land, abs(land / fps - mv.drops[0]))
        worst_home = max(worst_home, abs(home / fps - (mv.drops[-1] + 15 + F(1, 2))))
    allk = keyframes.all_keys(plan)
    frames_ok = all(a[0] < b[0] and a[1] <= b[1] for a, b in zip(allk, allk[1:]))
    check(f"{float(fps):.3f} fps: lands within half a frame", worst_land <= F(1, 2) / fps,
          f"{float(worst_land * fps):.3f} frames")
    check(f"{float(fps):.3f} fps: home within 1 frame", worst_home <= 1 / fps, f"{float(worst_home * fps):.3f} frames")
    check(f"{float(fps):.3f} fps: frames rise, positions never fall", frames_ok)
    check(f"{float(fps):.3f} fps: {len(plan)} visits", len(plan) == len(times))

check("parse 29.97", keyframes.parse_rate("29.97") == F(30000, 1001))
check("parse 30000/1001", keyframes.parse_rate("30000/1001") == F(30000, 1001))
check("parse 24", keyframes.parse_rate("24") == 24)
check("parse 23.976", keyframes.parse_rate("23.976") == F(24000, 1001))
check("seconds", keyframes.seconds("01:02:03.456") == F("3723.456"))

# --- The .setting loads as Fusion's format (a Lua table) and holds the keyframes ---
LOADER = r"""
local mt = { __index = function(_, k) return function(t) return t end end }
setmetatable(_G, mt)
ordered = function() return function(t) return t end end
Fuse = setmetatable({}, mt)
local f = assert(io.open(arg[1])); local text = f:read("a"); f:close()
local s = assert(load("return " .. text))()
local n, group = 0, nil
for name, g in pairs(s.Tools) do group = g end
local inputs = 0
for _ in pairs(group.Inputs) do inputs = inputs + 1 end
local spl = group.Tools.DropReframerPosition
if spl then for _ in pairs(spl.KeyFrames) do n = n + 1 end end
print(inputs, n)
"""


def load_setting(path):
    r = subprocess.run([LUA, "-", str(path)], input=LOADER, capture_output=True, text=True)
    if r.returncode:
        return None
    return tuple(int(x) for x in r.stdout.split())


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    plain = tmp / "plain.setting"
    plain.write_text(effect_setting.build("DropReframer"))
    check("plain effect loads", load_setting(plain) == (len(effect_setting.CONTROLS) + 1, 0), load_setting(plain))

    if VIDEO.exists():
        out = tmp / "out"
        out.mkdir()
        (out / "drops.csv").write_text("time,breakdown,accept,hold,view\n"
                                       "00:01:00.000,long,yes,,c\n00:01:10.000,short,yes,,D\n"
                                       "00:01:30.000,short,no,,\n00:05:00.000,long,yes,5,\n")

        def run(*extra):
            return subprocess.run([sys.executable, str(ROOT / "Program" / "make_drops.py"), str(VIDEO), "--out", str(out),
                                   *extra], capture_output=True, text=True)

        r = run()
        check("make_drops runs", r.returncode == 0, r.stderr[-500:])
        made = out / f"{VIDEO.stem}.drops"
        check("drops file written", made.exists())
        check("summary", "3 accepted drops -> 2 visits" in r.stdout, r.stdout)
        check("view during a hold is reported", "asks for view D" in r.stdout, r.stdout)
        if made.exists():
            lines = made.read_text().splitlines()
            fields = dict(l.split(" ", 1) for l in lines[1:])
            check("drops file header", lines[0] == "DropReframer drops 1", lines[0])
            check("drops file fields", fields["set"] == VIDEO.stem and fields["fps"] == "24"
                  and fields["hold"] == "15" and fields["visits"] == "C," and fields["views"] == "C", fields)
            keys = [tuple(map(int, k.split())) for k in fields["keys"].split("; ")]
            check("drops file has the 8 keyframes", len(keys) == 8 and keys[0] == (1428, 1), keys)
        check("no effect written into Resolve", not any(out.glob("*.setting")))
        (out / "effect.json").write_text('{"hold": 5}')
        r = run()
        check("hold from the review page", "hold 5 s" in r.stdout and "hold 5" in made.read_text(), r.stdout)
        r = run("--hold", "8")
        check("--hold wins over the review page", "hold 8 s" in r.stdout, r.stdout)
        r = run("--fps", "30000/1001")
        check("exact NTSC rate in the file", "fps 30000/1001" in made.read_text())
        (out / "effect.json").unlink()
        (out / "drops.csv").write_text("time,breakdown,accept,hold,view\n00:01:00.000,long,yes,,K\n")
        r = run()
        check("bad view refused", r.returncode != 0 and "isn't one of A to H" in (r.stdout + r.stderr), r.stdout + r.stderr)
    else:
        print(f"skip end-to-end: {VIDEO} not found")

# drop_finder keeps the view column when it rewrites drops.csv
import drop_finder  # noqa: E402
with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp) / "drops.csv"
    t.write_text("time,breakdown,accept,hold,view\n00:01:00.000,long,yes,,c\n")
    rows = drop_finder.read_rows(t)
    drop_finder.write_rows(t, rows)
    check("drop_finder keeps view", t.read_text().splitlines() == ["time,breakdown,accept,hold,view",
                                                                    "00:01:00.000,long,yes,,C"], t.read_text())

print("All passed" if not failed else f"{failed} failed")
sys.exit(1 if failed else 0)
