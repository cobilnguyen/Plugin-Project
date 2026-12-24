# Architecture: modules, imports, call flows

All Python lives in `Program/`. Scripts are run as `python Program/<script>.py`, so `Program/`
is on `sys.path` and modules import as packages: `import paths`, `from finder import audio`,
`from drops import keyframes`. Tests and `evaluation/evaluate.py` insert `Program/` into
`sys.path` themselves. Python 3.9 compatible (Apple's `python3`); text files always read and
written as UTF-8 explicitly.

## Import graph (one way; keep it that way)

```
launcher.py ──> drop_finder ──> finder.audio ──> finder.cache ──> paths
     │               │──> finder.detectors ──> bass_rms, bass_phrase (──> bass_rms)
     │               │──> finder.drops_csv ──> drops.keyframes ──> finder.audio
     │               └──> finder.review_server ──> finder.drops_csv, finder.audio
     └──> finder.review_server, finder.cache
make_drops.py ──> drops.keyframes, drops.effect_setting, finder.drops_csv
find_drops_experimental.py ──> drop_finder, finder.*, detectors.bass_rms
install.py ──> paths (and finder.cache, imported inside main, for --clear-cache)
evaluation/evaluate.py ──> drop_finder, finder.audio, finder.detectors
```

- `finder/cache.py` and `install.py` need no numpy: `install.py` runs with the system Python
  before `.venv` exists.
- `AudioChoices` lives in `drop_finder.py`, not `review_server.py`, because Change audio reruns
  `drop_finder.analyze`; moving it would create a circular import.
- Some imports are inside functions (`audio.prepare` imports `sync`; `launcher.find` imports
  `drop_finder`; `install.py --clear-cache` imports `finder.cache`). Grep indented imports too
  when moving modules.

## Modules

### Scripts (top of `Program/`)

- **`launcher.py`**: behind the double-click files.
  - `find(video, browser)`: Open dialog if no video; remembers it in `Results/last-video.txt`;
    if `Results/<stem>/drops.csv` and `settings.json` exist, `drop_finder.reopen()`, else
    `drop_finder.analyze()`; `cache.clean()`; then `review_server.serve()` on port 8360,
    falling back to a free port; opens the browser.
  - `make(video)`: offers the last video, runs `make_drops.py` as a subprocess, reveals the
    `.drops` file (`paths.reveal`). `DROP_REFRAMER_NO_REVEAL=1` suppresses revealing (tests).
- **`drop_finder.py`**: the Drop Finder CLI and core.
  - `analyze(source, out, audio_spec, kind, offset, force, settings)`: prepare audio, detect,
    merge with earlier rows (`retime` first), write `drops.csv`, `settings.json`, `review.html`.
    Returns `{"wav", "info", "kind", "notes", "summary"}`.
  - `reopen(source, out)`: reuse the saved audio choice and detector settings; rebuild
    `review.html` from the current template; `drops.csv` unchanged. Returns the WAV path.
  - `merge(drops, earlier, add=True)`: earlier rows kept exactly; new detections more than 2 s
    from any earlier row are added (blank accept, or yes if `sure` on a first run); fills
    `breakdown`, `rise`, `sub_rise` from the nearest detection within 2 s, else `none`.
  - `retime(rows, meta, info)`: shifts earlier rows if the same audio's timing correction changed.
  - `add_to_evaluation(out, source)`: copies `drops.csv` to `evaluation/sets/<name>.csv`, lists
    it in `sets.json`. Refuses unreviewed sets and results from a non-default detector.
  - `AudioChoices`: what the page's Change audio offers (video tracks, audio files next to the
    video, Open dialog) and `switch()` (reruns `analyze` with the new audio).
  - `nearby_audio(source)`, `tidy_cache(source, out)`, `main()` (flags in 08-development.md).
- **`make_drops.py`**: reads `drops.csv` (yes and move rows; per-row hold and view),
  `effect.json` (hold, views on) and the video's exact frame rate and first-frame offset
  (`keyframes.video_timing`), calls `keyframes.plan`, writes `<stem>.drops` and `keyframes.csv`.
  Refuses a phase-1 `drops.csv` that predates the timing correction.
- **`find_drops_experimental.py`**: experimental analyse/review/report (see 04-drop-detection.md).
- **`install.py`**: `install_python()` (venv, `pip install -r requirements.txt`, import check),
  `install_resolve(fusion)` (copies `resolve/DropReframer.fuse` to `Fuses/DropReframer/` and
  `resolve/DropReframer.setting` to `Templates/Edit/Effects/DropReframer/`), `uninstall()`
  (removes only those two files, `.venv` and the cache; keeps Results and other effects),
  `--clear-cache [--all]`. Refuses to touch the real Resolve folder while Resolve runs.
- **`paths.py`**: `HERE` (Program), `ROOT` (tool folder), `RESULTS`, `CACHE` (per OS, or
  `DROP_FINDER_CACHE`), `MAC`, `WINDOWS`, `venv_python()`, `command_line()`/`quote()` (prints
  commands quoted for the OS), `resolve_fusion_dir()`, `resolve_running()`, `choose_file()`
  (AppleScript `choose file` / PowerShell OpenFileDialog), `reveal()`.

### `finder/`

- **`audio.py`**: everything up to the analysis WAV (05-audio-and-cache.md). `RATE = 12000`,
  `KINDS`, `Choice`, `parse()`, `tracks()`, `mp4_tracks()`, `timing_shift()`, `extract()`,
  `own_timeline()`, `prepare()`, `Reader`, `describe()` (for `--list-audio`), `AudioError`.
- **`sync.py`**: `match(ref, file)` aligns a separate audio file to the video's audio; returns
  knots mapping file time to video time. `SyncError`.
- **`cache.py`**: `stat_key()`, `groups()`, `test_sets()`, `keys_for()`, `clean()`, `clear()`,
  `cleaned_note()`. `LIMIT = 5 GB`.
- **`drops_csv.py`**: `FIELDS`, `clock()`, `seconds_of()`, `read_rows()`, `write_rows()` (atomic
  via a `.part` file), `set_accept()`, `remove_move()`, `VIEWS`, `read_effect()`,
  `write_effect()`, `read_hold()`, `set_hold()`, `read_views()`, `set_views()`, `set_view()`.
- **`review_server.py`**: `write_page(path, source, wav, rows, display, label)` fills the
  template; `review_command()`; `serve(page, wav, table, port, add=None, choices=None, ready=None)`.
- **`review_template.html`**: the page (06-review-page.md).
- **`detectors/`**: registry and detectors (04-drop-detection.md).

### `drops/`

- **`keyframes.py`**: `seconds()`, `parse_rate()`, `video_timing(path)` → `(fps, offset, frames)`,
  `to_frame()`, `plan(drops, fps, hold, duration=0.5, min_home=2, end_frame, offset)` → `[Move]`,
  `all_keys(moves)`. Exact `Fraction` arithmetic, so long sets don't drift.
- **`effect_setting.py`**: `LETTERS`, `CONTROLS` (the Fuse's controls in Inspector order; a test
  checks they match the Fuse), `HIDDEN`, `STARTING_VALUES` (`BYaw` 180), `build()` (a `.setting`
  file with optional keyframes; used by tests and the earlier per-set-effect route).

### `resolve/`

- **`DropReframer.fuse`**, **`DropReframer.setting`**: see 07-resolve-effect.md.

## Call flows

**Find Drops, first run:** `launcher.find` → `drop_finder.analyze` → `audio.parse` →
`audio.prepare` (extract track → analysis copy, cached) → `detectors.load(kind, settings)` →
`module.detect(wav, s)` → `merge` → `drops_csv.write_rows` → `detectors.save(settings.json)` →
`review_server.write_page` → `cache.clean` → `review_server.serve`.

**Reopen:** `launcher.find` → `drop_finder.reopen` (same audio choice and detector from
`settings.json`; `merge(add=False)` only refreshes breakdown/rise; page rebuilt) → serve.

**A click on the page:** browser `POST /accept` → `drops_csv.set_accept` (read, change one row,
atomic write). Same pattern for `/view`, `/views`, `/hold`, `/remove`.

**Change audio:** `POST /switch-audio` → `AudioChoices.switch` → `drop_finder.analyze` with the
new spec (earlier choices kept and retimed) → page reloads with new audio.

**Make Drops File:** `launcher.make` → `make_drops.py` → `keyframes.video_timing` →
`keyframes.plan` → `.drops` + `keyframes.csv`.

**Load Drops (in Resolve):** the Fuse's drawing code reads the chosen file into the hidden
`DropData` control; the button script parses it and writes Position keyframes, Visit Views and
the Use View boxes (07-resolve-effect.md).
