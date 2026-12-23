"""drops.csv and effect.json: the review's choices, read and changed one row at a time.

drops.csv has one row per drop (time, breakdown, accept, hold, view); effect.json, next to it,
holds the review page's effect settings (views_on, hold). Every write is all or nothing.
"""
import csv
import json

from drops import keyframes


def clock(t):
    ms = round(t * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02}.{ms % 1000:03}"


def seconds_of(text):
    h, m, sec = text.split(":")
    return int(h) * 3600 + int(m) * 60 + float(sec)


FIELDS = ["time", "breakdown", "accept", "hold", "view"]


def read_rows(table):
    with open(table, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        seconds_of(r["time"])  # fail early on a damaged file
        r["accept"] = (r.get("accept") or "").strip().lower()
        r["hold"] = (r.get("hold") or "").strip()
        r["view"] = (r.get("view") or "").strip().upper()
    return rows


def write_rows(table, rows):
    part = table.with_suffix(".part")
    with open(part, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS, extrasaction="ignore", restval="")
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: seconds_of(r["time"])))
    part.replace(table)  # all or nothing, so a crash can't leave half a file


def set_accept(table, time, accept, add=False):
    """Change one drop's accept value, or add a drop. Keeps every other row."""
    rows = read_rows(table)
    matches = [r for r in rows if r["time"] == time]
    if not matches:
        if not add:
            raise KeyError(time)
        matches = [{"time": clock(seconds_of(time)), "breakdown": "move" if accept == "move" else "none"}]
        rows += matches
    for r in matches:
        if r.get("accept") and (r["accept"] == "move") != (accept == "move"):
            raise ValueError("a camera move and a drop can't be switched into each other")
        r["accept"] = accept
    write_rows(table, rows)


def remove_move(table, time):
    """Delete a camera move. Drops are never deleted: they are marked no instead."""
    rows = read_rows(table)
    keep = [r for r in rows if not (r["time"] == time and r.get("accept") == "move")]
    if len(keep) == len(rows):
        raise KeyError(time)
    write_rows(table, keep)


VIEWS = ("", "A", "B", "C", "D", "E", "F", "G", "H")


def read_effect(table):
    """Effect settings chosen on the review page (effect.json next to drops.csv): views_on and
    hold. Missing or damaged -> {}."""
    try:
        saved = json.loads(table.with_name("effect.json").read_text(encoding="utf-8"))
        return saved if isinstance(saved, dict) else {}
    except (OSError, ValueError):
        return {}


def write_effect(table, **changes):
    saved = {**read_effect(table), **changes}
    part = table.with_name("effect.part")
    part.write_text(json.dumps(saved, indent=1) + "\n", encoding="utf-8")
    part.replace(table.with_name("effect.json"))


def read_hold(table):
    """Hold time for the set, in seconds: the review page's choice, else the default."""
    h = read_effect(table).get("hold")
    return h if isinstance(h, (int, float)) and not isinstance(h, bool) and 0 <= h <= 3600 else keyframes.DEFAULT_HOLD


def set_hold(table, hold):
    if isinstance(hold, bool) or not isinstance(hold, (int, float)) or not 0 <= hold <= 3600:
        raise ValueError("hold must be 0 to 3600 seconds")
    write_effect(table, hold=hold)
    return hold


def read_views(table):
    """Views switched on for this set (effect.json next to drops.csv), plus any view a drop
    already uses. A and B are always on."""
    on = {"A", "B"}
    saved = read_effect(table).get("views_on", [])
    if isinstance(saved, list):
        on |= {v for v in saved if v in VIEWS[1:]}
    if table.exists():
        on |= {r["view"] for r in read_rows(table) if r["view"] in VIEWS[1:]}
    return sorted(on)


def set_views(table, on):
    """Save which views are on. Refuses to switch off a view that a drop still uses."""
    on = {v.strip().upper() for v in on} | {"A", "B"}
    if not on <= set(VIEWS[1:]):
        raise ValueError("views are A to H")
    used = {r["view"] for r in read_rows(table)} - {""}
    if used - on:
        missing = ", ".join(sorted(used - on))
        raise ValueError(f"view {missing} is still chosen for some drops; pick another view for them first")
    write_effect(table, views_on=sorted(on))
    return sorted(on)


def set_view(table, time, view):
    """Change one drop's view ("" = the effect's Drop Views rotation). Keeps every other row."""
    if view and view not in read_views(table):
        raise ValueError(f"view {view} is switched off; switch it on first")
    rows = read_rows(table)
    matches = [r for r in rows if r["time"] == time]
    if not matches:
        raise KeyError(time)
    for r in matches:
        r["view"] = view
    write_rows(table, rows)
