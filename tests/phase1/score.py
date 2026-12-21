"""Score a drops.csv against times marked by ear.

    .venv/bin/python tests/phase1/score.py output/HeTheySet/drops.csv tests/phase1/hethey_drops.txt
"""
import csv
import sys

TOLERANCE = 2.0


def seconds(t):
    h, m, s = t.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


found = [(seconds(r["time"]), r) for r in csv.DictReader(open(sys.argv[1]))]
marked = [seconds(t) for t in open(sys.argv[2]).read().split()]
used = set()
hits = 0
for t in marked:
    best = min((f for f in found if f[0] not in used and abs(f[0] - t) <= TOLERANCE),
               key=lambda f: abs(f[0] - t), default=None)
    label = f"{int(t) // 3600:02}:{int(t) // 60 % 60:02}:{int(t) % 60:02}"
    if best:
        used.add(best[0])
        hits += 1
        print("found ", label, f"{best[0] - t:+.2f} s  {best[1]['breakdown']}, {best[1]['accept'] or 'to review'}")
    else:
        print("missed", label)
print(f"{hits} of {len(marked)} found")
print("Others:")
for t, r in found:
    if t not in used:
        print("  ", r["time"], r["breakdown"], r["accept"] or "to review")
