# 360 Drop Reframer: documentation for LLM agents

Dense reference for AI coding agents working on this repo. Each file stands alone and fits in
one read. Facts here were checked against the code at commit `29e49d3` (2026-12-23). Where this
folder and the code disagree, the code wins; where it and `SPEC.md` disagree, `SPEC.md` wins (it
is the owner's source of truth and records every decision). Update this folder when you change
something it describes.

## What the project is

A free (LGPL 3.0) tool for DaVinci Resolve 21.2, free edition, on macOS and Windows. It turns a
360° video of a DJ set into a flat video: the camera stays on the DJ, turns to the crowd on each
drop (the moment the bass comes back in after a breakdown), then comes back.

Two parts:

1. **Drop Finder** (Python, runs outside Resolve): finds drops in the set's audio, serves a
   browser review page where the user marks each drop yes/no, then writes a `.drops` file.
2. **DropReframer** (a Fusion Fuse in Lua, used as an Edit page effect in Resolve): unwarps the
   360° image into a flat view, and its **Load Drops** button turns the `.drops` file into
   keyframes on its Position control.

## Status and scope (read before changing anything)

- Commit `29e49d3` is the owner's **working version**. From here on, work is limited to
  **drop detector improvements and experiments** and **UI/UX adjustments**. Anything else needs
  the owner's go-ahead.
- Detector ideas go into the **experimental detector** first (`Program/finder/detectors/bass_phrase.py`,
  run by `Program/find_drops_experimental.py`), never into the working detector `bass_rms`.
- Never commit or push; the owner publishes. Ask before deciding anything that is the owner's
  call. Record decisions and results in `SPEC.md`.

## Files in this folder

| File | Read it for |
|---|---|
| [llms.txt](llms.txt) | One-line map of every source file, for quick lookup |
| [01-overview.md](01-overview.md) | End-to-end workflow, glossary, repo layout, what ships in the ZIP |
| [02-architecture.md](02-architecture.md) | Every module, its job and key functions; import graph; call flows |
| [03-data-formats.md](03-data-formats.md) | Every file the tool reads or writes, column by column |
| [04-drop-detection.md](04-drop-detection.md) | Detector contract, the working algorithm, evaluation, the experimental detector and its findings |
| [05-audio-and-cache.md](05-audio-and-cache.md) | Reading audio, timing correction, syncing a separate file, the cache and its clean-up |
| [06-review-page.md](06-review-page.md) | Review server endpoints, page template, element IDs, keys |
| [07-resolve-effect.md](07-resolve-effect.md) | The Fuse: controls, Position, motion rules, Load Drops, Lua constraints, install paths |
| [08-development.md](08-development.md) | Commands, tests, environment, owner's rules, gotchas, change checklists |

## Reading order by task

- **Improve drop detection:** 04, then 05 (audio), 03 (`drops.csv`, `sets.json`, `phrase.csv`), 08.
- **Change the review page:** 06, then 03 (`drops.csv`, `effect.json`), 08.
- **Change a user-facing message or the guide:** 01, then `INSTALL.md` itself, 08.
- **Anything touching Resolve:** 07, and ask the owner first (out of the current scope).

## Other docs in the repo

- `SPEC.md`: design, decisions, and every phase's results. Long; section 9 "Phase 4 results"
  and section 5 "Updating the detector" matter most now.
- `HANDOFF-phase4-checkpoint.md`: the latest session handoff (state of the owner's Mac, open items).
- `INSTALL.md`: the user guide (plain language, double-click workflow; terminal commands at the end).
- `Program/CREDITS.md`, `LICENSE` (LGPL 3.0), `Program/COPYING` (GPL 3.0).
