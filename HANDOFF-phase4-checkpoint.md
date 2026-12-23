# Handoff: 360 Drop Reframer, phase 4 (sharing), checkpoint and follow-ups

You are picking up a DaVinci Resolve plugin project at /Users/cobinguyen/Plugin Project. It reframes 360 video of DJ sets: the camera stays on the DJ, turns to the crowd on each drop, then comes back. Target: Resolve 21.2 free edition, macOS (Apple M1) and Windows.

**Read SPEC.md first.** It is the source of truth. For this work, read section 9's "Phase 4 results" in full (decisions, every change, what was tested), then section 11. Earlier sections name files by their pre-phase-4 paths; the "Folder layout" entry in the phase 4 results explains the mapping.

## Where things stand

Phase 4 is built and pushed (last commit `64d6a23`). Everything the phase asked for is done: installer, install guide, licence, credits, and the review screen and evaluation tools in the download. **The checkpoint is not done:** an install on a Mac that has never had the tool. The owner has no such Mac yet and will do it later. Don't start phase 5 or anything new without the owner's go-ahead; ask what they want next.

Done beyond the phase at the owner's request, all recorded in SPEC:
- Windows support: PyAV decoder, Windows folders, `.bat` files. **Nothing has run on Windows.**
- Python 3.9 support, so Apple's command line tools' `python3` works.
- Change audio on the review page, with the system's Open dialog.
- Double-click files, a direct ZIP link, a plain-language INSTALL.md, and the folder layout.
- Camera moves (accept `move`): keyframed, never used for evaluation.
- Y/N mark the drop nearest the playhead.
- Mac Terminal windows close on Return.
- The review page is rebuilt from the current template whenever a set is reopened.
- Review page restyle (help panel, Space plays and pauses), then a dark-grey studio theme, which the owner likes.

## Layout

```
Mac/      1. Install.command  2. Find Drops.command  3. Make Drops File.command
Windows/  the same as .bat (CRLF, kept by .gitattributes)
Program/  all code: paths.py (ROOT, RESULTS, CACHE, venv path, Open dialog), install.py, launcher.py,
          drop_finder.py (analyze, reopen, review server, AudioChoices), make_drops.py, audio.py, sync.py,
          keyframes.py, effect_setting.py, detectors/, evaluation/, resolve/ (DropReframer.fuse, .setting),
          review_template.html, requirements.txt
Results/  one folder per video (gitignored); was output/
tests/    phase0 to phase4; left out of the ZIP by export-ignore, with SPEC.md and HANDOFF-*.md
.venv     at the top level (dev venv: Homebrew Python 3.15)
```

Dev commands: `.venv/bin/python Program/drop_finder.py VIDEO`, `... Program/make_drops.py VIDEO`, `... Program/evaluation/evaluate.py`.

## Rules from the owner

- Never commit or push; the owner publishes to GitHub. The repo is public, and the ZIP link in README and INSTALL.md serves whatever is pushed.
- Ask before deciding anything that is the owner's call. Report results honestly, and record decisions and results in SPEC.md as you go.
- Be concise and technical; the owner is an experienced coder. Save tokens. Test on short sections before full runs.
- Source video: ~/Desktop/HeTheySet.mp4 (30 GB, 1h56m, 24 fps). Walkthrough set: ~/Desktop/NiiONMitis/NiionMitis.mp4 (7.9 GB). Never change or copy either, and keep audio and video out of the repo.
- Don't change Resolve's folders while Resolve is open (`pgrep -x Resolve`). `install.py` refuses only when targeting the real Resolve folder.
- Always call `.venv/bin/python`, never a bare `python3`. There's no ffmpeg; use `afconvert` and `afinfo`. `swiftc` is for test tools only.
- Lua 5.5 is at /opt/homebrew/bin (not on PATH); `luac -p` syntax-checks Fuses. Resolve runs LuaJIT (5.1): no 5.2+ features in Fuses.
- No subagents or web research unless blocked.
- SPEC section 10's "version for non-coders" (a JavaScript rewrite with no Terminal) is still out of scope. The double-click files and plain guide were the owner's request and stay within the Python tool.

## State on this Mac

- **Resolve:** closed at handoff. Installed: `DropReframer.fuse`, `DropReframer.setting`, and `DropReframer HeTheySet.setting` (the owner's reference; don't remove it or ship it). KartaVR is also installed; `tests/phase3/test_kernel.py` reads it.
- **Owner's HeTheySet results** are in `Results/HeTheySet/` (renamed from `output/`). Their Resolve project's Drop File still points at the old `output/` path, so it needs choosing again before the next Load Drops.
- **Downloads:** the current test install is `~/Downloads/Plugin-Project-main 3` (latest theme, `.venv` installed). Its `Results/NiionMitis/` is fully reviewed (72 drops: 37 yes, 35 no, no camera moves) and `NiionMitis.drops` exists. The owner has done the Resolve steps on NiionMitis. It all worked: keyframes turned to the crowd and returned as expected, no visible errors. `Plugin-Project-main` and `Plugin-Project-main 2` are older copies.
- **Audio cache:** `~/Library/Caches/drop-finder`. It's shared by every copy and keyed by file size and modification time.

## Tests (all passing at handoff)

```
.venv/bin/python tests/phase4/test_install.py         # clean copy -> install -> find/review/make -> launcher -> reopen -> uninstall
.venv/bin/python tests/phase4/test_change_audio.py    # needs swiftc (phase 2 compose helper)
.venv/bin/python tests/phase4/test_moves.py
.venv/bin/python tests/phase3/test_keyframes.py
.venv/bin/python tests/phase3/test_review_views.py
.venv/bin/python tests/phase3/test_kernel.py          # needs KartaVR
.venv/bin/python tests/phase3/test_metal.py           # needs swiftc
.venv/bin/python tests/phase2/test_audio.py [--clip-only]   # DROP_FINDER_DECODER=pyav tests the Windows decoder
.venv/bin/python tests/phase2/test_sync.py
/opt/homebrew/bin/lua tests/phase3/test_load_drops.lua      # 45 passed
/opt/homebrew/bin/lua tests/phase3/test_motion.lua          # 85 passed
```

`test_install.py --python /opt/homebrew/bin/python3.15 --decoder pyav` rehearses the Windows route on this Mac. To check the review page's look, build `tests/phase4/tools/shot.swift` (WebKit screenshots), serve a scratch copy with `--review --port N -o <scratch>`, and screenshot it. Don't serve the owner's results for that.

## Open items (raise with the owner; don't decide)

1. **Checkpoint:** an install on a Mac that has never had the tool. It could be a new macOS user account on this M1 (Resolve's user folders are per account). The owner hasn't chosen.
2. **Windows:** fully untested. That covers the Fuse kernel under CUDA/OpenCL, `%APPDATA%\Blackmagic Design\DaVinci Resolve\Support\Fusion`, the `.bat` files, the winget Python offer, the PowerShell Open dialog and PyAV on Windows. The owner has no Windows PC yet.
3. **Uninstall** is the only step without a double-click file (`python3 Program/install.py --uninstall`). Offered a `4. Uninstall`; no answer yet.
4. **Untested in real use:** Load Drops again on a clip trimmed after the effect was put on (the guide says to check), and Change audio with a real mixer recording (only a synthetic file has been tested).
5. **Housekeeping:** `HANDOFF-phase4.md` and this file are committed but left out of the ZIP. The owner may want them out of the repo.

## Gotchas found this phase

- zsh expands an unquoted `--include=*.py` in grep; quote it.
- On macOS a temp folder's `/var/...` resolves to `/private/var/...`; resolve paths before comparing.
- Port 8360 is often taken by the owner's open review page. The launcher falls back to a free port, and tests read the printed address.
- File names have spaces (`Mac/2. Find Drops.command`); use `splitlines()`, not `split()`, on `git ls-files`.
- `afconvert` writes WAVE_FORMAT_EXTENSIBLE, which Python's `wave` reads only from 3.12; `audio._wav_header` handles it.
- Text files are read and written as UTF-8 explicitly (Windows defaults differ). Keep doing that.
- The review page is generated: change `Program/review_template.html`, not a set's `review.html`. `reopen()` rebuilds it.
- Before editing the page script, check the element IDs it uses still exist, and syntax-check it with `osascript -l JavaScript` (there's no node).
