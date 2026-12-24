# Development: commands, tests, rules, gotchas

## Owner's rules (binding)

- **Scope:** only drop detector improvements/experiments and UI/UX adjustments. Anything else
  (new features, effect behaviour, install route, file formats) needs the owner's go-ahead.
- **Never commit or push.** The owner publishes to a public GitHub repo; the README's ZIP link
  serves whatever is pushed.
- Ask before deciding anything that is the owner's call. Report results honestly, including
  failures. Record decisions and results in `SPEC.md` (section 9 "Phase 4 results" entries;
  section 11 for standing decisions) and keep `HANDOFF-*.md` current when asked.
- Detector changes go into the experimental detector first (see 04-drop-detection.md).
- Be concise and technical (the owner is an experienced coder). Test on short sections before
  full runs.
- Source videos: `~/Desktop/HeTheySet.mp4` (30 GB, 1h56m, 24 fps, line audio) and
  `~/Desktop/NiiONMitis/NiionMitis.mp4` (7.9 GB). Never change, copy or commit them; no audio or
  video in the repo.
- Don't change Resolve's folders while Resolve runs (`pgrep -x Resolve`).
- No subagents or web research unless blocked.

## Environment (owner's Mac)

- Always use `.venv/bin/python` (Homebrew Python 3.15), never a bare `python3`. Code must still
  run on Apple's `/usr/bin/python3` 3.9 (check with `/usr/bin/python3 -m py_compile ...`).
- No ffmpeg: use `afconvert` and `afinfo`. `swiftc` is available, for test tools only.
- Lua 5.5 at `/opt/homebrew/bin/lua` and `luac` (not on PATH).
- No linter, no node. For undefined/unused names, a short `symtable`/`ast` script; for page JS,
  `osascript -l JavaScript`.

## Commands

```
.venv/bin/python Program/drop_finder.py VIDEO [-o DIR] [--audio SPEC] [--kind line|room|mixed]
        [--offset S] [--force] [--settings FILE]      analyse (keeps earlier choices)
.venv/bin/python Program/drop_finder.py VIDEO --review [--port 8360] [-o DIR]
.venv/bin/python Program/drop_finder.py VIDEO --list-audio [--audio FILE]
.venv/bin/python Program/drop_finder.py VIDEO --add-to-evaluation [-o DIR]
.venv/bin/python Program/make_drops.py VIDEO [--out DIR] [--hold S] [--duration 0.5] [--min-home 2] [--fps 30000/1001]
.venv/bin/python Program/launcher.py find|make [VIDEO] [--no-browser]
.venv/bin/python Program/evaluation/evaluate.py [--settings FILE] [--explain] [--list]
.venv/bin/python Program/find_drops_experimental.py VIDEO | VIDEO --review | --report [--csv FILE]
python3 Program/install.py [--uninstall [--yes]] [--no-resolve] [--resolve-dir DIR] [--clear-cache [--all]]
```

Environment variables: `DROP_FINDER_CACHE` (cache folder), `DROP_FINDER_DECODER=pyav` (force
PyAV on a Mac), `DROP_REFRAMER_NO_REVEAL=1` (launcher doesn't open Finder/Explorer).

## Tests (all pass at `29e49d3`)

```
.venv/bin/python tests/phase4/test_install.py         # clean copy of shipped files -> install -> find/review/make
                                                      #   -> experimental -> launcher -> reopen -> Mac/4. Uninstall
    (--python /opt/homebrew/bin/python3.15 --decoder pyav rehearses the Windows route)
.venv/bin/python tests/phase4/test_change_audio.py    # Change audio with a separate file; needs swiftc
.venv/bin/python tests/phase4/test_moves.py           # camera moves
.venv/bin/python tests/phase4/test_cache.py           # cache clean-up and --clear-cache (sparse files)
.venv/bin/python tests/phase4/test_auto_stop.py       # review server stops when its pages close; WebKit part needs swiftc
.venv/bin/python tests/phase3/test_keyframes.py       # keyframe plan, frame rates, .setting
.venv/bin/python tests/phase3/test_review_views.py    # review server: views, hold
.venv/bin/python tests/phase3/test_kernel.py          # kernel vs KartaVR (needs KartaVR installed)
.venv/bin/python tests/phase3/test_metal.py           # kernels compile as Metal; needs swiftc
.venv/bin/python tests/phase2/test_audio.py [--clip-only]   # timing vs AVFoundation
.venv/bin/python tests/phase2/test_sync.py            # sync on synthetic files (~43 s)
.venv/bin/python tests/phase1/test_synthetic.py       # detector on generated audio, 1 h and 12 h
.venv/bin/python tests/experiments/test_bass_phrase.py  # experimental measurements, known answers
/opt/homebrew/bin/lua tests/phase3/test_load_drops.lua  # Load Drops button script (45 checks)
/opt/homebrew/bin/lua tests/phase3/test_motion.lua      # motion rules against the Fuse (85 checks)
```

Tests that read audio must import `tests/temp_cache.py` first (directly or via
`tests/phase2/tools.py`), so they don't fill the owner's real cache.

## Change checklists

**Any change to shared code (audio, detectors, drops_csv, drop_finder):**
1. `evaluate.py` output identical to before (save it first), default and with the experimental settings.
2. The relevant tests above, and `test_install.py` if anything ships differently.
3. For refactors, compare outputs with the last commit: `git archive HEAD Program | tar -x -C <scratch>`,
   then diff `evaluate.py` and `make_drops.py --out <scratch copy>` (`.drops`, `keyframes.csv`).

**UI/UX change:** the review page checklist in 06-review-page.md; user-facing wording also in
`INSTALL.md` (plain language, no jargon, double-click first, terminal commands at the end).

**Before finishing:** record it in `SPEC.md`; update this folder if it describes what changed.

## Gotchas

- zsh expands an unquoted `--include=*.py` in grep; quote it.
- macOS temp folders resolve `/var/...` → `/private/var/...`; resolve paths before comparing.
- Port 8360 is often taken by the owner's open review page; tests read the printed address.
- File names have spaces (`Mac/2. Find Drops.command`): use `splitlines()`, not `split()`, on
  `git ls-files`; quote paths in shell.
- `.bat` files must keep CRLF, `.command` files LF (`.gitattributes`). New `.command` files need
  the executable bit.
- Text files: always pass `encoding="utf-8"` (Windows defaults differ).
- Reviewed `drops.csv` rows must survive any change: `merge` keeps earlier rows exactly.
- Don't serve or modify the owner's `Results/` for experiments or screenshots; use `-o <scratch>`
  (the experimental program still seeds read-only from `Results/<name>/`).
- Claude Code blocks `rm -rf "$VAR/..."`: use `"${VAR:?}/..."` or literal paths.
- Synthetic known-answer tests have caught real flaws in new measurements; write one first.
