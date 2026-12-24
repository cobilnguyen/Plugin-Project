# Handoff: 360 Drop Reframer, working version (commit `29e49d3`): detector and UI/UX work only

You are picking up a DaVinci Resolve plugin project at /Users/cobinguyen/Plugin Project. It reframes 360 video of DJ sets: the camera stays on the DJ, turns to the crowd on each drop, then comes back. Target: Resolve 21.2 free edition, macOS (Apple M1) and Windows.

**Start with `llm-docs/README.md`** (LLM-oriented reference: scope, module map, data formats, detector, review page, effect, tests). Keep it current when you change something it describes. **Then read SPEC.md.** It is the source of truth. For this work, read section 9's "Phase 4 results" in full (decisions, every change, what was tested), then section 5's "Updating the detector" and "Cache", then section 11. Earlier sections name files by older paths. Two entries in the phase 4 results give the mapping: "Folder layout" (`output/` became `Results/`, code moved into `Program/`) and "Tidier download and code grouped by role" (modules moved into `Program/finder/` and `Program/drops/`).

## Where things stand

**Working version (owner, 2026-12-23):** commit `29e49d3` ("Phase 4: Cleaning up instructions From here the program is now usable"), pushed to `origin/main`, is the working version of the plugin system. Since then there are uncommitted changes (see "Since `29e49d3`" below); the owner commits. From here on, only two kinds of work: improvements and experimental ideas for the drop detector (in the experimental detector first), and UI/UX adjustments. Anything else (new features, changes to the Resolve effect's behaviour, the install route, file formats) needs the owner's go-ahead first. Keep the working path's behaviour unchanged unless the owner decides otherwise, and check it as before (`evaluate.py` output, the install rehearsal, all tests).

Phase 4 is built and everything below is in `29e49d3`. Everything the phase asked for is done: installer, install guide, licence, credits, and the review screen and evaluation tools in the download. **The checkpoint is not done:** an install on a Mac that has never had the tool. The owner has no such Mac yet and will do it later. There is no phase 5: section 9 ends at phase 4. Section 10's ideas count as new work unless they're detector improvements; ask what the owner wants next.

### In the working version, `29e49d3` (all from 2026-12-23, all tested)

The full test suite passed just before the commit: every Python and Lua test, the Metal check, the install rehearsal, `luac -p` on the Fuse, and `evaluate.py`'s output unchanged. git recorded the moved files as renames.

1. **Tidier download, `Program/` grouped by role** (SPEC: "Tidier download and code grouped by role").
   - `COPYING` and `CREDITS.md` moved into `Program/`. `LICENSE`, `INSTALL.md` (name kept, owner's choice) and `README.md` stay at the top.
   - `4. Uninstall` for Mac and Windows: runs `install.py --uninstall` with the system Python, since it deletes `.venv`, and passes extra arguments through.
   - `drop_finder.py` split into `finder/drops_csv.py` and `finder/review_server.py`. `make_drops.py` reuses `drops_csv`'s `effect.json` and hold reader.
   - `evaluate.py` output, and HeTheySet's `.drops` and `keyframes.csv`, are byte-identical to the previous commit.
2. **NiionMitis saved as test data** (`Program/evaluation/sets/NiionMitis.csv`, in `sets.json`). Both sets with `bass_rms`: 79% of 122 real drops found, 45% of hits false. The HeTheySet tuning carries over poorly: on NiionMitis the short search found no real drops.
3. **Experimental Drop Finder** (SPEC: "Experimental detector", two entries). `Program/find_drops_experimental.py` runs `bass_phrase` (named in `Program/finder/detectors/experimental.json`), which finds exactly `bass_rms`'s drops and adds measurements only.
   - It writes to `Results/<name>/experimental/`, seeded once from the working review. `--review` serves on port 8361. `--report` measures every reviewed row of the test sets and prints how often a real drop scores above a false hit.
   - **It ships in the ZIP (owner)**, with a warning at every run, in `--help`, as a banner on its review page (Save as test data hidden there), and in INSTALL.md's terminal section.
   - `drop_finder.add_to_evaluation` refuses results from a detector other than the default.
   - Findings (`bass_phrase` 0.3):
     - The beat grid works: tempo stable for 92% of real drops.
     - Beat and phrase measures don't separate real drops from false hits.
     - The pause before the drop (`gap`) separates in both sets and every search: a real drop's dip is deeper in 71% of real/false pairs.
     - `roll` helps on HeTheySet only. `riser` and `lift` don't help.
   - **Owner's decision:** `gap` is held until there are 4-5 reviewed sets, then combined with `roll` and breakdown length in a small scorer, in the experimental detector. So more reviewed sets come first.
4. **Cache clean-up** (SPEC section 5 "Cache", and "Cache clean-up" in the phase 4 results). `Program/finder/cache.py`.
   - **Automatic:** after each set, Find Drops and `drop_finder.py` keep the test sets' audio (those listed in `evaluation/sets.json`), then the most recently used other sets up to 5 GB (owner's limit), and remove older sets' files. The set in use is always kept and marked as used.
   - **Manual:** `install.py --clear-cache` empties the cache now, keeping test sets unless `--all`.
   - `evaluate.py` and the experimental program never remove anything.
   - `audio._stat_key` is now `cache.stat_key`. Tested by `tests/phase4/test_cache.py`.
5. **Tests use a temporary cache.** `tests/temp_cache.py` gives each run its own `DROP_FINDER_CACHE`, deleted at the end, unless one is already set. It's imported by `tests/phase2/tools.py` (which covers test_audio, test_sync and test_change_audio) and by `test_metal.py`. `test_sync.py` now takes about 43 s, since it reads HeTheySet's audio afresh.
6. **`test_install.py`** now also runs the experimental program in the fresh install, and uninstalls through `Mac/4. Uninstall.command`. It passes with Apple's Python 3.9, and with Python 3.15 and PyAV.
7. **INSTALL.md step 3 reworded** (SPEC: "Guide, step 3 reworded"). The owner had read Change audio's **Analyze** as the way to confirm a finished review. Step 3 now says choices save themselves and there's no confirm button, and gives the finishing steps first (close the page, Control-C, step 4). Change audio comes after them, under "Only if you want to use other audio".
8. **Review page note: "Your choices save automatically"** (SPEC: "Review page: Your choices save automatically"). Under "Audio analyzed", it says there's nothing to confirm and what to do when finished (close the page, Control-C, 3. Make Drops File). It shows only when the page is served (`#savenote` in `Program/finder/review_template.html`). Opened as a file, the page doesn't save by itself, and the help panel's last line (`#how`) says so. Existing sets get the note when reopened.

**ZIP checked locally (2026-12-23):** `git archive` of `29e49d3` (what GitHub's Download ZIP uses), unzipped with `ditto`, has only INSTALL.md, README.md, LICENSE, Mac, Windows and Program at the top. All four `.command` files are executable, `4. Uninstall.bat` has CRLF, the experimental program, `cache.py` and NiionMitis's test data are in it, and `tests/`, SPEC.md and the handoffs are left out.

**Still to check, by the owner:** the real GitHub ZIP downloaded in a browser (not yet done since this push), and that a fresh download with an older Results folder moved in reopens a set. The copies in ~/Downloads are all from before `29e49d3`.

### Since `29e49d3` (2026-12-23, not committed)

- **`llm-docs/`: documentation for LLM agents** (SPEC: "Documentation for LLM agents").
  - `README.md` gives scope, status and reading order; `llms.txt` maps every file; `01-overview` to `08-development` cover the workflow, modules, data formats, detection, audio and cache, the review page, the Resolve effect, and dev rules and tests.
  - Checked against the code at `29e49d3`: endpoint payloads, every CLI flag, and the links between doc files.
  - Update the docs when you change something they describe. Where they disagree, the code wins, then SPEC.
- **`.gitattributes`:** added `llm-docs/ export-ignore`. A `git archive` built from the working files leaves out `llm-docs/`, `tests/`, SPEC and the handoffs, and still ships `Program/`.
- **Download contents stay as they are (owner):** reviewing the shipped files found only `Program/evaluation/evaluate.py`, `sets.json` and `sets/*.csv` unnecessary for users (`sets.json` shows the owner's `~/Desktop/...` paths; nothing breaks without them). The owner chose to keep shipping them. Don't raise it again unless something changes.
- **Review page stops by itself when closed (owner asked; UI/UX)** (SPEC: "Review page stops by itself when closed").
  - `Program/finder/review_server.py`: pages `POST /hello` (→ secret id), `/alive` every 30 s and when shown again, and `/bye` on `pagehide` via `navigator.sendBeacon` (text/plain body = the id; exempt from the JSON check, Host still checked).
  - Once a page has said hello and none is left, `serve` stops after `PAGE_GRACE` = 5 s and returns True. Reloads, including Change audio's, say bye then hello within milliseconds, so they don't stop it. A page silent for `PAGE_TIMEOUT` = 10 min counts as closed. It's kept long because Chrome throttles background tabs' timers to about once a minute. If no page ever opens, it runs until Control-C. Control-C still works.
  - It waits for a save being written before returning, then prints "The review page was closed, so it has stopped."
  - Script added near `#savenote` in `review_template.html`.
  - Wording changed in `launcher.py`'s message, the page's save note, and INSTALL.md step 3 and "Changing a set": close the page, then press Return in the window.
  - Tests: new `tests/phase4/test_auto_stop.py` (about 25 s), which also builds `tests/phase4/tools/close_page.swift` and runs it against a real WebKit page: the bye arrives 0.2 s after leaving, and a reload keeps the server up. It passed three runs in a row. `test_moves`, `test_review_views`, `test_change_audio` and the full `test_install` pass. Python 3.9 compile OK; the page script was syntax-checked with `osascript`.
  - **Not yet tried:** Chrome, Firefox, Windows. The owner was asked to close a review tab in Chrome and check that the Find Drops window says it stopped.
- `llm-docs/` updated for it (01, 06, 08), and SPEC has entries for both of the above.

### Done earlier beyond the phase, at the owner's request (all in SPEC)

- Windows support: PyAV decoder, Windows folders, `.bat` files. **Nothing has run on Windows.**
- Python 3.9 support, so Apple's command line tools' `python3` works.
- Change audio on the review page, with the system's Open dialog.
- Double-click files, a direct ZIP link, a plain-language INSTALL.md, and the folder layout.
- Camera moves (accept `move`): keyframed, never used for evaluation.
- Y/N mark the drop nearest the playhead. Mac Terminal windows close on Return.
- The review page is rebuilt from the current template whenever a set is reopened.
- Review page restyle (help panel, Space plays and pauses), then a dark-grey studio theme, which the owner likes.

## Layout

```
INSTALL.md  README.md  LICENSE
Mac/      1. Install.command  2. Find Drops.command  3. Make Drops File.command  4. Uninstall.command
Windows/  the same as .bat (CRLF, kept by .gitattributes)
Program/  scripts that run: launcher.py, install.py (--uninstall, --clear-cache), drop_finder.py (analyze,
          reopen, AudioChoices, tidy_cache), make_drops.py, find_drops_experimental.py (EXPERIMENTAL),
          paths.py (ROOT, RESULTS, CACHE, venv path, Open dialog); requirements.txt, COPYING, CREDITS.md
  finder/            audio.py, sync.py, cache.py, drops_csv.py (drops.csv, effect.json),
                     review_server.py, review_template.html
  finder/detectors/  bass_rms.py (the working detector, DEFAULT), bass_phrase.py (EXPERIMENTAL),
                     experimental.json (names the experimental detector)
  drops/             keyframes.py, effect_setting.py
  resolve/           DropReframer.fuse, .setting
  evaluation/        evaluate.py, sets.json, sets/ (HeTheySet.csv, NiionMitis.csv)
Results/  one folder per video (gitignored); experimental results in Results/<name>/experimental/
tests/    phase0-phase4, experiments/ (test_bass_phrase.py), temp_cache.py; left out of the ZIP by
          export-ignore, with SPEC.md, HANDOFF-*.md and llm-docs/
llm-docs/ documentation for LLM agents (README.md, llms.txt, 01-08)
.venv     at the top level (dev venv: Homebrew Python 3.15)
```

Modules import as packages from `Program/` (`from finder import audio`); scripts and tests put `Program/` on the path. Imports run one way: `drop_finder` → `finder/*`, `review_server` → `drops_csv`, `drops/keyframes` → `finder/audio`, `finder/audio` → `finder/cache`. `cache.py` needs no numpy, so `install.py` (system Python) can use it. `AudioChoices` stays in `drop_finder.py` because Change audio reruns `analyze`; moving it into `review_server` would make a circular import.

Dev commands: `.venv/bin/python Program/drop_finder.py VIDEO`, `... Program/make_drops.py VIDEO`, `... Program/evaluation/evaluate.py`, `... Program/find_drops_experimental.py --report`.

## Rules from the owner

- Never commit or push; the owner publishes to GitHub. The repo is public, and the ZIP link in README and INSTALL.md serves whatever is pushed.
- Ask before deciding anything that is the owner's call. Report results honestly, and record decisions and results in SPEC.md as you go.
- Be concise and technical; the owner is an experienced coder. Save tokens. Test on short sections before full runs.
- Source video: ~/Desktop/HeTheySet.mp4 (30 GB, 1h56m, 24 fps). Walkthrough set: ~/Desktop/NiiONMitis/NiionMitis.mp4 (7.9 GB). Never change or copy either, and keep audio and video out of the repo.
- Don't change Resolve's folders while Resolve is open (`pgrep -x Resolve`). `install.py` refuses only when targeting the real Resolve folder.
- Always call `.venv/bin/python`, never a bare `python3`. There's no ffmpeg; use `afconvert` and `afinfo`. `swiftc` is for test tools only.
- Lua 5.5 is at /opt/homebrew/bin (not on PATH); `luac -p` syntax-checks Fuses. Resolve runs LuaJIT (5.1): no 5.2+ features in Fuses.
- No subagents or web research unless blocked.
- **Detector work happens in the experimental detector** (`bass_phrase`, or a new module named in `experimental.json`), never in `bass_rms`. The working detector changes only when the owner decides, after `evaluate.py` shows the change is better over all sets. After any change to shared code, check that `evaluate.py`'s output is unchanged, both by default and with `--settings Program/finder/detectors/experimental.json`, since `bass_phrase` reuses `bass_rms`'s functions.
- SPEC section 10's "version for non-coders" (a JavaScript rewrite with no Terminal) is still out of scope. The double-click files and plain guide were the owner's request and stay within the Python tool.

## State on this Mac

- **Resolve:** closed at handoff. Installed: `DropReframer.fuse` and `DropReframer.setting` (identical to the current ones), and `DropReframer HeTheySet.setting` (the owner's reference; don't remove it or ship it). KartaVR is also installed; `tests/phase3/test_kernel.py` reads it.
- **Owner's HeTheySet results** are in `Results/HeTheySet/`. Their Resolve project's Drop File still points at the old `output/` path, so it needs choosing again before the next Load Drops.
- **Downloads:** the latest test install is `~/Downloads/Plugin-Project-main 3`, from before the reorganization (its `.venv` is installed). Its `Results/NiionMitis/` is fully reviewed (72 rows: 27 detected drops marked yes, 10 added by hand, 35 no) and `NiionMitis.drops` exists. The owner did the Resolve steps on NiionMitis and it worked. They asked why the keyframes didn't show in the Edit page timeline's keyframe track, then said they had figured it out. The cause wasn't given; if it matters, ask whether it belongs in INSTALL.md. `Plugin-Project-main` and `Plugin-Project-main 2` are older copies.
- **Audio cache:** `~/Library/Caches/drop-finder`, shared by every copy, keyed by file name, size and modification time.
  - It holds only HeTheySet and NiionMitis, about 1 GB. That includes a `-t0-pyav` extract that only the PyAV rehearsal uses.
  - Test leftovers and an older HeTheySet analysis copy were cleared on 2026-12-23.
  - Both sets are test sets, so the automatic clean-up keeps them. Set `DROP_FINDER_CACHE` to point a run at another folder.

## Tests (all passing at handoff)

```
.venv/bin/python tests/phase4/test_install.py         # clean copy -> install -> find/review/make -> experimental -> launcher -> reopen -> Mac/4. Uninstall
.venv/bin/python tests/phase4/test_change_audio.py    # needs swiftc (phase 2 compose helper)
.venv/bin/python tests/phase4/test_moves.py
.venv/bin/python tests/phase4/test_cache.py           # cache clean-up and --clear-cache, sparse files
.venv/bin/python tests/phase4/test_auto_stop.py       # review server stops when its pages close; ~25 s; WebKit part needs swiftc
.venv/bin/python tests/phase3/test_keyframes.py
.venv/bin/python tests/phase3/test_review_views.py
.venv/bin/python tests/phase3/test_kernel.py          # needs KartaVR
.venv/bin/python tests/phase3/test_metal.py           # needs swiftc
.venv/bin/python tests/phase2/test_audio.py [--clip-only]   # DROP_FINDER_DECODER=pyav tests the Windows decoder
.venv/bin/python tests/phase2/test_sync.py            # ~43 s: reads HeTheySet into a temporary cache
.venv/bin/python tests/phase1/test_synthetic.py
.venv/bin/python tests/experiments/test_bass_phrase.py      # experimental detector, synthetic, known answers
/opt/homebrew/bin/lua tests/phase3/test_load_drops.lua      # 45 passed
/opt/homebrew/bin/lua tests/phase3/test_motion.lua          # 85 passed
.venv/bin/python Program/evaluation/evaluate.py             # detector score over the test sets, ~7 s
.venv/bin/python Program/find_drops_experimental.py --report [--csv FILE]   # experimental measurements, ~10 s
```

`test_install.py --python /opt/homebrew/bin/python3.15 --decoder pyav` rehearses the Windows route on this Mac.

For a refactor, compare outputs with the last commit as well as running the tests: `git archive HEAD Program | tar -x -C <scratch>`, then diff `evaluate.py`'s output and `make_drops.py --out <scratch copy>` (`.drops`, `keyframes.csv`) between the old and new code.

To check the review page's look, build `tests/phase4/tools/shot.swift` (WebKit screenshots), serve a scratch copy with `--review --port N -o <scratch>`, and screenshot it. Don't serve the owner's results for that.

## Open items (raise with the owner; don't decide)

1. **Checkpoint:** an install on a Mac that has never had the tool. It could be a new macOS user account on this M1 (Resolve's user folders are per account). The owner hasn't chosen.
2. **Windows:** fully untested. That covers the Fuse kernel under CUDA/OpenCL, `%APPDATA%\Blackmagic Design\DaVinci Resolve\Support\Fusion`, the `.bat` files (including `4. Uninstall.bat`), the winget Python offer, the PowerShell Open dialog and PyAV on Windows. The owner has no Windows PC yet.
3. **Untested in real use:** Load Drops again on a clip trimmed after the effect was put on (the guide says to check), and Change audio with a real mixer recording (only a synthetic file has been tested).
4. **More reviewed sets** are the next step for the detector (the scorer waits for 4-5). A room-audio set would also allow the room settings to be tuned for the first time.
5. **Analysing above 6 kHz for risers:** not decided. The recommended route ("Option B") is a separate high-band measurement for the experimental detector only: a few MB per set, cached, with the working path unchanged. The alternative is raising the shared 12 kHz rate, which changes `bass_rms`'s results slightly, roughly doubles analysis time and cache size, and needs every set's audio read again.
6. **Unexplained:** on NiionMitis, 2 of the 27 detected drops marked yes aren't matched when `evaluate.py` reruns the detector.
7. **Auto-stop in other browsers:** only WebKit has been tested. Ask whether the owner tried closing the review page in Chrome (and later, on Windows).
8. **Housekeeping:** `HANDOFF-phase4.md` and this file are committed but left out of the ZIP. The owner may want them out of the repo.

## Gotchas

- zsh expands an unquoted `--include=*.py` in grep; quote it.
- On macOS a temp folder's `/var/...` resolves to `/private/var/...`; resolve paths before comparing.
- Port 8360 is often taken by the owner's open review page. The launcher falls back to a free port, and tests read the printed address. The experimental review uses 8361.
- File names have spaces (`Mac/2. Find Drops.command`); use `splitlines()`, not `split()`, on `git ls-files`.
- `afconvert` writes WAVE_FORMAT_EXTENSIBLE, which Python's `wave` reads only from 3.12; `audio._wav_header` handles it.
- Text files are read and written as UTF-8 explicitly (Windows defaults differ). Keep doing that.
- The review page is generated: change `Program/finder/review_template.html`, not a set's `review.html`. `reopen()` rebuilds it. The experimental program adds its banner afterwards (`mark_page`).
- Some imports sit inside functions (`audio.prepare` imports `sync`; `launcher.find` imports `drop_finder`; `install.py --clear-cache` imports `finder.cache`). When moving modules, grep for indented imports too.
- There's no linter in the venv. To find undefined or unused names, use a small `symtable`/`ast` script on the changed files.
- Tests must import `tests/temp_cache.py` before any `Program/` module if they read audio, or they fill the owner's real cache.
- To test the experimental program on a real set without touching the owner's results, use `-o <scratch>`: it still seeds from `Results/<name>/` (read only).
- Synthetic tests with known answers caught real measurement flaws this phase (dB flux undercounting dense hits; a median baseline reading steady hits as a gap). Write one before trusting a new measurement on real sets.
- Claude Code blocks `rm -rf "$VAR/..."`: write `"${VAR:?}/..."` or a literal path, or use fresh folder names.
- Before editing the page script, check the element IDs it uses still exist, and syntax-check it with `osascript -l JavaScript` (there's no node).
