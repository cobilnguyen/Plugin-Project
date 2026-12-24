# Overview: workflow, glossary, layout

## End-to-end workflow (user's view)

1. **Download and install.** The user downloads the repo's ZIP (link in README/INSTALL.md),
   unzips it, and double-clicks `1. Install` in the `Mac/` or `Windows/` folder. This creates
   `.venv` in the tool's folder, installs `numpy` (plus `av` on Windows), and copies the effect
   into Resolve's Fusion folder.
2. **Find Drops.** Double-click `2. Find Drops`. An Open dialog asks for the 360 video. The
   Drop Finder reads the audio (about 35 s for a 2 h set the first time; cached after), finds
   drops (about 12 s), writes `Results/<video name>/`, starts a local web server and opens the
   **review page** in the browser. If the video was analysed before, it reopens it with the
   earlier choices instead.
3. **Review.** On the page the user listens to each drop and marks it yes (real drop) or no.
   They can add missed drops, add camera moves (a turn that isn't a drop), set the hold time,
   choose a view per drop, and optionally switch to other audio (Change audio). Every change
   is saved to `drops.csv` immediately; there is no confirm step. When done, they close
   the page; the server stops by itself a few seconds later (Control-C also works).
4. **Make Drops File.** Double-click `3. Make Drops File`. It reuses the last video, turns the
   accepted drops into Position keyframes, writes `Results/<name>/<name>.drops`, and reveals it.
5. **Resolve.** On the Edit page, drag the **DropReframer** effect onto the whole, uncut clip.
   In the Inspector choose the `.drops` file under **Drop File**, move the playhead once, click
   **Load Drops**. Aim View A (DJ) and View B (crowd) with the view sliders. Play back. Trim
   only after this.

Changing a finished set: reopen it with Find Drops, change choices, Make Drops File, Load Drops again.

## Glossary

| Term | Meaning |
|---|---|
| Drop | The moment strong bass returns after a breakdown (low-bass stretch). The camera turns to the crowd so it lands exactly on the drop |
| Breakdown | The stretch of little bass before a drop. Searches are named by its length: long, medium, short |
| Search | One pass of the detector with a given baseline length and thresholds (long 8 s, medium 4 s, short 2 s) |
| accept | `drops.csv` column: `yes` (real drop, moves the camera), `no` (not a drop), blank (not reviewed; doesn't move the camera), `move` (camera move, not a drop) |
| Camera move | A user-added turn that isn't a drop. Keyframed like a drop, never used to score or train the detector |
| Hold | Seconds the camera stays on the drop view before returning home (default 15) |
| View A-H | Saved camera angles in the effect. A = DJ (home), B = crowd. C-H optional |
| Visit | One trip from home to a drop view and back. Drops during a hold extend the same visit |
| Position | The effect's only keyframed control: 1 home, 2 first drop view, 3 home, 4 second drop view, ... odd = home, 1.5 = halfway |
| `.drops` file | Plain text written by `make_drops.py`, read by the effect's Load Drops button |
| Line / room / mixed | Kind of sound analysed: mixer (line), camera or mic (room), or both. Selects detector settings |
| Test set (evaluation set) | A reviewed `drops.csv` copied into `Program/evaluation/sets/` and listed in `sets.json`, used to score detectors |
| Working detector | `bass_rms`, the default everywhere |
| Experimental detector | `bass_phrase`, run only by `find_drops_experimental.py` |
| Analysis copy | The 12 kHz mono WAV, on the video's timeline, that detection reads and the review page plays |

## Repo layout

```
INSTALL.md  README.md  LICENSE
Mac/        1. Install.command  2. Find Drops.command  3. Make Drops File.command  4. Uninstall.command
Windows/    the same four as .bat (CRLF line endings, kept by .gitattributes)
Program/    launcher.py, install.py, drop_finder.py, make_drops.py, find_drops_experimental.py,
            paths.py, requirements.txt, COPYING, CREDITS.md
  finder/            audio.py, sync.py, cache.py, drops_csv.py, review_server.py, review_template.html
  finder/detectors/  __init__.py, bass_rms.py, bass_phrase.py, experimental.json
  drops/             keyframes.py, effect_setting.py
  resolve/           DropReframer.fuse, DropReframer.setting
  evaluation/        evaluate.py, sets.json, sets/*.csv
Results/    created on first use: one folder per video (gitignored)
tests/      phase0-phase4, experiments/, temp_cache.py
llm-docs/   this folder
SPEC.md, HANDOFF-*.md
.venv/      created by install (gitignored)
```

## What ships

GitHub's Download ZIP is built by `git archive`, which honours `.gitattributes`. These are
marked `export-ignore` and left out: `tests/`, `SPEC.md`, `HANDOFF-*.md`, `llm-docs/`,
`.gitignore`, `.gitattributes`. Everything else ships, including the experimental program
(with warnings) and the evaluation sets (drop times only, no audio). Audio and video files are
gitignored and never committed.

## Platforms

- **macOS (Apple M1 tested):** audio read with the built-in `afconvert`/`afinfo`. Install uses
  Apple's `/usr/bin/python3` (3.9, from the Xcode command line tools).
- **Windows:** audio read with PyAV (needs Python 3.12+). Install uses `py -3`, offering winget
  Python if missing. **Nothing has been run on Windows yet**; the PyAV route is rehearsed on the Mac.
- Resolve 21.2 free edition. The Fuse runs under Resolve's LuaJIT (Lua 5.1) with a DCTL kernel
  (Metal on Mac; CUDA/OpenCL on Windows, untested).
