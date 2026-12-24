# Data formats

Every file the tool reads or writes. Times in CSVs are `HH:MM:SS.mmm` on the **video's own
timeline** (first frame = 0, edit lists and AAC priming already corrected). All text is UTF-8;
CSVs are read with `utf-8-sig` (tolerates a BOM from spreadsheet apps).

## Per set: `Results/<video stem>/`

| File | Written by | Read by |
|---|---|---|
| `drops.csv` | `drop_finder.analyze`, review server | review page, `make_drops.py`, `add_to_evaluation` |
| `settings.json` | `detectors.save` (each analysis) | `reopen`, `retime`, `add_to_evaluation`, cache |
| `effect.json` | review server (Hold, Views on) | `make_drops.py`, review page |
| `review.html` | `review_server.write_page` | the browser (via the server) |
| `<stem>.drops` | `make_drops.py` | the Resolve effect's Load Drops |
| `keyframes.csv` | `make_drops.py` | people (a readable list of the keyframes) |
| `audio-samples/` | `--list-audio` | people (short WAV samples of each track/channel) |
| `experimental/` | `find_drops_experimental.py` | same files as above for the experimental detector, plus `phrase.csv` |

`Results/last-video.txt`: the last video used by the launcher (one path).

### `drops.csv`

Header exactly: `time,breakdown,accept,hold,view` (`drops_csv.FIELDS`; other columns are dropped
on write). One row per candidate drop or camera move, sorted by time. Writes are atomic.

| Column | Values |
|---|---|
| `time` | `HH:MM:SS.mmm`. For detected drops, the first strong bass hit |
| `breakdown` | `long`, `medium`, `short` (which search found it), `none` (no detection within 2 s: added by hand), `move` (camera move). Refreshed from the current detector on every analyse/reopen |
| `accept` | `yes`, `no`, blank (not reviewed: doesn't move the camera), `move` |
| `hold` | blank, or seconds for this drop only (overrides the set's hold) |
| `view` | blank (use the Drop Views rotation) or `A`-`H` |

Example:
```
time,breakdown,accept,hold,view
00:00:08.353,short,no,,B
00:01:22.153,medium,yes,,B
```

Rules: rerunning keeps every existing row exactly (times may be retimed once if the audio's
timing correction changed) and adds only new detections more than 2 s from existing rows, as
blank. In a first run only `sure` drops (the long search) start as `yes`. `--force` starts over.

### `settings.json`

```json
{"detector": "bass_rms", "detector_version": "1.1", "kind": "line",
 "audio": {"spec": "1", "label": "track 1, all channels mixed",
           "file": "/abs/path/video.mp4", "timing_shift": 0.022667,
           "sync": {...only for a separate file: offset, drift_ppm, mode, used, checkpoints, worst_ms}},
 "fast": 0.4, "guard": 0.5, "searches": [["long", 8.0, -8.0, 9.0], ...], ...}
```

`detector`, `detector_version`, `kind`, `audio` are metadata (`detectors.META`); everything else
is the detector's `Settings`. It can be passed back as `--settings`. `audio.spec` uses the
`--audio` syntax: `N` or `N:CH` (track N of the video, CH = `L`, `R`, `mix` or a number) or
`FILE` / `FILE:CH`.

### `effect.json`

`{"hold": 15, "views_on": ["A", "B", "D"]}`. Written by the page's Hold box and Views on boxes.
Missing or damaged reads as `{}`; hold defaults to `keyframes.DEFAULT_HOLD` (15), valid 0-3600.

### `<stem>.drops` (format `DropReframer drops 1`)

One `name value` line each:
```
DropReframer drops 1
set HeTheySet
video HeTheySet.mp4
fps 24                      (or e.g. 30000/1001)
hold 15
visits B,B,B,,,,            (view per visit, in order; blank = Drop Views rotation)
views D                     (views C-H to switch on; comma separated; may be empty)
keys 1960 1; 1972 2; 2332 2; 2344 3; ...
```

`keys` are `frame position` pairs. Frames count from the uncut clip's first frame at the
timeline frame rate. Position: odd = home, even 2n = visit n's view, fractions = mid-move. Each
visit is 4 keys: move start (odd), landing on the drop (even), hold end (even), back home (odd).
Example: `1960 1; 1972 2` = turn starts at frame 1960, lands on the drop at 1972 (0.5 s at
24 fps). A visit whose video ends during the hold has no return keys.

### `keyframes.csv`

`visit,view,drop times,frame,time,position`, one row per keyframe, e.g.
`1,B,82.153,1960,00:01:21.667,1`. For people only.

### `phrase.csv` (experimental folder only)

`time,accept,category,search,measured_at,tempo,pulse,on_beat,pre_tempo,bd_beats,phrase16,phrase32,agree,riser,lift,roll,gap`.
`category`: `real, found` / `real, missed` / `false hit` / `false, not found now` / `not reviewed`
(relative to what `bass_rms` finds now, within 2 s). `measured_at`: the detection time, or for a
missed drop the steepest bass rise near the hand-marked time. Measurement meanings are in
04-drop-detection.md.

## Evaluation: `Program/evaluation/`

`sets.json`:
```json
{"HeTheySet": {"video": "~/Desktop/HeTheySet.mp4", "drops": "sets/HeTheySet.csv", "audio": "1", "kind": "line"},
 "NiionMitis": {"video": "~/Desktop/NiiONMitis/NiionMitis.mp4", "drops": "sets/NiionMitis.csv", "audio": "1", "kind": "line"}}
```
Optional `"offset"` (seconds) for a separate audio file with a given offset. `sets/<name>.csv`
is a copy of a reviewed `drops.csv`. In scoring, yes = real drop, no = false hit, blank =
ignored, `none` rows marked yes = drops the detector missed. `HeTheySet.csv` keeps phase-1 times
(22.7 ms early); scoring allows 2 s, so it doesn't matter.

## Cache files

See 05-audio-and-cache.md. Names: `<stem>-<size>-<mtime_ns>-t<track>[-pyav].wav`,
`-a<sha10>.wav`, `-s<sha10>.wav`, `-sync-<name>-<version>.json`, in `~/Library/Caches/drop-finder`
(Mac) or `%LOCALAPPDATA%\drop-finder\Cache` (Windows), or `$DROP_FINDER_CACHE`.
