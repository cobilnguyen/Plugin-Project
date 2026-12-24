# Drop detection: contract, working detector, evaluation, experiments

**Scope rule:** the working detector (`bass_rms`) is not changed without the owner's decision.
New ideas go into the experimental detector first, are measured with `evaluate.py` and
`find_drops_experimental.py --report` on every test set, and move to the default only when the
owner decides. After any change to shared code, `evaluate.py`'s output must be unchanged, both
by default and with `--settings Program/finder/detectors/experimental.json`.

## Detector contract (`Program/finder/detectors/__init__.py`)

A detector is a module with:

| Name | Meaning |
|---|---|
| `NAME`, `VERSION` | Recorded in `settings.json`. Raise `VERSION` whenever detection changes |
| `Settings` | Dataclass of its values. `Settings.load(dict, base)` refuses unknown names |
| `settings_for(kind, overrides)` | Values for `room`, `line` or `mixed` audio, with overrides on top |
| `detect(wav, settings, log=None)` | → `(drops, display)` |
| `labels(settings)` | Breakdown labels, surest first (for cumulative results) |
| `explain(wav, settings, times, log)` | Optional: one text per missed time (for `evaluate.py --explain`) |

- `wav`: 12 kHz mono 16-bit WAV on the video's timeline (`audio.prepare`).
- `drops`: `[{"seconds", "breakdown" (label), "sure" (start as yes on a first run), optional
  measurements such as "rise", "sub_rise"}]`.
- `display`: `{"curve", "slow" (dB arrays at "fps"), "fps", "low", "high"}` for the review page.
- `log`: if a list, rejected candidates are appended as `(seconds, label, reason)`.

Registry: `DETECTORS = {bass_rms.NAME: bass_rms, bass_phrase.NAME: bass_phrase}`,
`DEFAULT = "bass_rms"`. A settings file names its detector (`"detector": "bass_phrase"`);
without one, `DEFAULT`. `load(kind, path)` and `save(path, module, settings, kind, audio)`.

Everything after detection reads only `drops.csv`, so any detector (or a hand-made file) works
with the review page, evaluation and keyframes.

## Working detector: `bass_rms` 1.1 (`detectors/bass_rms.py`)

A drop = a stretch with little bass, then a fast rise to strong bass that lasts.

1. `envelopes(wav)`: mean power every 10 ms (`HOP = 120` samples, `FPS = 100`) in three bands,
   via zero-phase FFT band-pass, a minute at a time: bass 30-150 Hz, sub-bass 30-60 Hz, rest
   150-5500 Hz.
2. `fast_level`: 0.4 s RMS in dB, minus the **typical level** (75th percentile over the
   surrounding 300 s, sampled once a second), so loud and quiet parts are judged alike.
3. `baseline`: trailing RMS over the search's baseline length, ending 0.5 s (`guard`) earlier,
   also relative to typical.
4. For each search (surest first), a candidate is where bass baseline <= low, fast >= `high`,
   fast - baseline >= delta, **and** the sub-bass spikes the same way within half a second
   (sub only needs to reach `sub_high`).
5. Filters: half-second bass peaks must jump >= `jump` dB in about a second (rejects slow
   fade-ins); bass >= `high` for >= `sustain_share` of the next `sustain` s; bass must gain >=
   `balance` dB against the rest band (rejects whole-volume changes); near start/end rejected.
6. Within a search, strongest first; drops < `min_gap` s from an already kept drop (from a surer
   search) are dropped.
7. Time = `first_hit`: first 10 ms frame near the rise within 6 dB of the following kicks.

Settings (line values, tuned in phase 1 on HeTheySet; room and mixed currently the same):

| Setting | Value | Meaning |
|---|---|---|
| `fast` | 0.4 s | RMS that must spike |
| `guard` | 0.5 s | baseline ends this long before now |
| `searches` | `("long", 8, -8, 9)`, `("medium", 4, -6, 6)`, `("short", 2, -6, 6)` | name, baseline s, breakdown level dB (<=), spike dB (>=) |
| `high` | -4 dB | spike must reach this |
| `sub_high` | -8 dB | sub-bass must reach this |
| `jump` | 4 dB | peak jump in about a second |
| `sustain`, `sustain_share` | 4 s, 0.65 | bass must last |
| `balance` | 4 dB | gain against the rest band |
| `min_gap` | 8 s | between drops |
| `ref_window` | 300 s | typical level window |

Only `long` drops start as yes (`sure`). The review page plots `curve` (fast) and `slow` (the
long search's baseline) with dashed lines at `low` and `high`.

## Evaluation (`Program/evaluation/evaluate.py`)

```
.venv/bin/python Program/evaluation/evaluate.py [--settings FILE] [--explain] [--list]
```

For each set in `sets.json`, prepares its audio (cached), runs the detector, and matches each
detection to the nearest reviewed yes/no row within `TOLERANCE = 2.0` s. Reports per set and,
per kind of sound, cumulatively by search: found, false hits, not reviewed, missed. `--explain`
prints why each missed drop was rejected; `--list` names false hits.

Current score (`bass_rms` 1.1, 2026-12-23):

| | Found | False hits |
|---|---|---|
| HeTheySet (85 real) | 71 (84%) | 44 |
| NiionMitis (37 real) | 25 (68%) | 35 |
| Both, long | 58 (48%) | 19 of 77 (25%) |
| Both, long + medium | 86 (70%) | 40 of 126 (32%) |
| Both, all three | 96 (79%) | 79 of 175 (45%) |

26 real drops are missed by every search; about half have almost no bass change (a bass
detector can't see them). On NiionMitis the short search found no real drops. Phase 1 found no
single measurement separating real short drops from false ones. Known false hits: quick bass
swaps between tracks, a track starting after silence. Unexplained: 2 of NiionMitis's 27
detected yes drops aren't matched on rerun.

Adding a test set: on a reviewed set's page, **Save as test data**, or
`drop_finder.py VIDEO --add-to-evaluation [--out FOLDER]`. Change the detector only if the result
improves over all sets, not one.

## Experimental detector: `bass_phrase` 0.3 (`detectors/bass_phrase.py`)

Finds exactly `bass_rms`'s drops (reuses `bass_rms.find_drops`) and adds measurements per drop.
Settings: `bass_rms.Settings` plus `grid_window` 12 s, `bpm_low` 95, `min_breakdown` 2 s,
`max_breakdown` 120 s, `build_window` 8 s. API: `measure(wav, s, times, power=None)` =
`measure_phrase(power, s, times)` + `measure_buildup(bands(wav), s, times)`.

| Measure | Meaning |
|---|---|
| `tempo`, `pulse` | BPM (folded into 95-190) and beat strength 0-1 from the 12 s after the drop |
| `on_beat` | drop minus nearest beat, beats (-0.5..0.5) |
| `pre_tempo` | BPM of the 12 s before the bass stopped |
| `bd_beats` | breakdown length in beats: beat after the last kick → drop |
| `phrase16`, `phrase32` | distance of `bd_beats` from a multiple of 16 / 32 beats |
| `agree` | pre-breakdown grid carried to the drop minus the post-drop grid, beats |
| `riser` | dB the 2-5.5 kHz band climbs over the 8 s before the drop |
| `lift` | octaves the centre of weight across 150-600 / 600-2000 / 2000-5500 Hz climbs |
| `roll` | log2 of hits per second (3 dB rise in 10 ms, mid or high) in the last 2 s vs the first 4 s |
| `gap` | dB the three bands dip in the last second vs the window's 10th percentile (negative = pause before the drop) |

`bd_beats`, `phrase*`, `agree` are blank when pre and post tempos differ by over 2%. Beat grid:
Fourier match of sub-bass onsets (`onsets(sub)`) at each tempo, with matches at 2x and 4x the
tempo counted as support (bass-band onsets picked wrong multiples because of off-beat bassline
notes). Known limits (from the synthetic test): a tempo ramp just before the breakdown puts
`agree` about 0.2 beat off; half-time kicks make `bd_beats` 1 beat long.

Findings on both sets (98 real drops found vs 79 false hits; "real higher" = share of
real/false pairs where the real drop's value is higher; 50% = no help):

| Measure | Real median | False median | Real higher |
|---|---|---|---|
| `gap` | -2.65 dB | -0.60 dB | 29% (real deeper in 71%; holds in both sets and every search) |
| `roll` | 0.28 | -0.05 | 65% (HeTheySet 72%, NiionMitis 49%) |
| `bd_beats` | 17.9 | 6.2 | 69% |
| `riser`, `lift`, `pulse`, `on_beat`, `agree`, `phrase*` | | | 39-55%: no help |

Owner's decision: `gap` is held until there are 4-5 reviewed sets, then combined with `roll`
and breakdown length in a small scorer, in the experimental detector. Open (owner): analysing
above 6 kHz for risers (preferred route: a separate high-band measurement for the experimental
detector only, leaving the shared 12 kHz audio alone).

## Experimental program (`Program/find_drops_experimental.py`)

```
.venv/bin/python Program/find_drops_experimental.py VIDEO [--audio ..] [--kind ..] [--offset ..] [--force] [-o DIR]
.venv/bin/python Program/find_drops_experimental.py VIDEO --review [--port 8361] [-o DIR]
.venv/bin/python Program/find_drops_experimental.py --report [--csv FILE] [--sets FILE]
```

- Uses the detector named in `finder/detectors/experimental.json`.
- Writes `Results/<stem>/experimental/` (never the working folder; refuses if `-o` points at it).
  The first run copies the working `drops.csv`, `settings.json`, `effect.json` and their audio
  choice, so only new detections need reviewing. Writes `phrase.csv` each run.
- Prints a warning every run ("experimental, being tweaked; for real work use 2. Find Drops");
  its review page gets an EXPERIMENTAL banner (`mark_page`) with Save as test data hidden and
  refused; no Change audio.
- `--report`: for every reviewed row of every test set, category vs current `bass_rms` and all
  measurements; prints share tables and the "real higher" separation table.
- `make_drops.py VIDEO --out Results/<stem>/experimental` works on its results.

## How to try a new idea

1. Add measurements or logic to `bass_phrase.py` (or a new module registered in
   `detectors/__init__.py` and named in `experimental.json`). Bump its `VERSION`.
2. Write a synthetic test with known answers in `tests/experiments/` first; it has caught real
   measurement flaws (dB flux undercounting dense hits, a median baseline reading steady hits
   as a gap).
3. Run `find_drops_experimental.py --report` and check consistency per set and per search, not
   just the total. Two sets is little data: avoid fitting thresholds to them.
4. Check `evaluate.py` default output is unchanged, and with the experimental settings it is
   unchanged too unless the idea is meant to change which drops are found.
5. Record the measurement, results and limits in `SPEC.md` (phase 4 results, "Experimental
   detector" entries) and report honestly to the owner.
