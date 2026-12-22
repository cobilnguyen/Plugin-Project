# 360 Drop Reframer: spec

Draft 4, 2026-12-21. Target: DaVinci Resolve 21.2 (free edition), macOS, Apple Silicon.

## 1. Goal

Turn a 360 video of a DJ set into a normal flat video. The camera stays on the DJ, moves to another angle (such as the crowd) on a drop, then returns to the DJ after a set time.

The editor chooses the angles once (DJ, crowd, decks, wide). The tool finds the drops in the audio and places keyframes that move between those angles. The keyframes stay editable.

**Not in version 1:** stitching raw camera files, stabilization, tracking people, stereo 3D/VR180, live use, Windows.

## 2. What the free edition allows

| Fact | Effect on the design | Source |
|---|---|---|
| The built-in VR nodes (PanoMap, LatLong Patcher, Spherical Stabilizer) are Studio only | We need our own reframing effect | Resolve manual; Fusion tool reference |
| Fuses (Lua plugins with GPU code) run in free Resolve | The reframing effect can be a Fuse, with no compiler needed | Fuse Read Me |
| On-screen Fuse widgets need Studio | Angles are set with sliders, not by dragging in the viewer | Fuse Read Me |
| The Fairlight Frequency Analyzer is described only as a visual display, and the scripting API lists no function that returns frequency data | We must analyze the audio file ourselves | Resolve manual; scripting API files |
| Python scripting is reported removed from free 21.1 and later | No Python inside Resolve | Third-party report quoting the release notes |
| Lua scripts are reported to run from the Scripts menu, but without file access or custom windows | Analysis has to happen outside Resolve | One third-party test, on 21.1 for macOS |
| The Fusion page works at a clip's source resolution, not the timeline's | Reframing there keeps the most detail | Resolve manual |

## 3. Design

```
DJ audio ──> [1. Drop Finder] ──> drops.csv ──> keyframed effect
             (runs outside Resolve)  (you review)        │ drag onto clip
                                                         v
360 clip ──────────────> [2. Reframe Fuse, as an Edit page effect] ──> flat video
```

**Part 1, Drop Finder:** a small Python program run from the terminal. It reads audio, finds drops, and produces a ready-made Edit page effect with its keyframes already set.

**Part 2, Reframe Fuse:** a Fusion effect that turns the 360 image into a flat view and holds the saved angles.

Edit page effects are text files in Resolve's templates folder, so the Drop Finder can write one for each set. You drag it onto the clip and never need to open Fusion or run a script in Resolve. Phase 0 showed that this works and that the keyframes survive. Pasting a node into the Fusion page is the backup.

### Alternatives considered

- **One native OpenFX plugin (C++/Metal).** Could put everything behind one button inside Resolve, but needs Xcode and much more code. It is also unconfirmed that Resolve accepts keyframes written by a plugin. This is the upgrade path if version 1 proves useful.
- **Use KartaVR's Reframe360 Ultra directly.** It already reframes, and is a single Fuse under LGPL 3.0. We will use it as a quality reference and for early tests. It has no saved angles, which our keyframing relies on. Since this project will be shared for free, we can build on its code: our Fuse then stays under LGPL 3.0, with its source included and the original authors credited.

## 4. Reframe Fuse

**Input:** equirectangular video (2:1 image). Raw files such as `.insv` or `.360` must first be exported from the camera maker's app.

**Controls**

| Control | Purpose |
|---|---|
| **View A** | The DJ. The camera starts here and returns here after every drop |
| **View B** | The crowd. Where the camera goes on a drop |
| Views C to H | Optional extra angles, such as decks or a wide shot |
| Settings for each view | Each stores yaw, pitch and roll, plus two fields of view: one for horizontal video, one for vertical |
| Edit View | Off, or A to H. Shows that view full-time while you aim it |
| Home view | The view the camera returns to. View A (the DJ) by default |
| Drop views | Where drops go. `B` by default (always the crowd); `B,C,D` takes turns, returning home in between |
| Position | **The keyframed control, filled in by the Drop Finder.** 1 = home, 2 = first drop, 3 = home, 4 = second drop, and so on: odd numbers are always home. 1.5 = halfway through a move |
| Turn direction | Shortest (default), Left or Right: which way the camera turns when leaving home. It returns the same way it came |
| Projection | Flat, with optional tiny planet |
| Output size | Matches the timeline by default, and picks the horizontal or vertical field of view from its shape; can be set by hand |

The effect works with any source resolution and frame rate, with nothing to set.

**Setting View A (DJ) and View B (crowd)**

1. Set Edit View to A. Use the yaw, pitch, roll and field of view sliders to frame the DJ.
2. Set Edit View to B and frame the crowd the same way.
3. Set Edit View to Off. The camera now follows the keyframes.

Views are saved with the clip and can be changed at any time, before or after the keyframes are made. Aiming a view never adds keyframes.

Only Position is keyframed, which means:

- Changing View B updates every move to or from the crowd. No new analysis is needed.
- Sliding a pair of keyframes retimes that move.

**Motion rules**

- By default, moves take the shortest way round: 170° to -170° turns 20°, not 340°.
- If two views are within 5° of directly opposite, Shortest always turns right, so it never varies between drops.
- Left and Right force the direction, even if it's the longer way.
- Moves stay smooth when yaw, pitch and roll change together, with the horizon level throughout if both views are level.
- No visible seam or gap where the left and right edges of the 360 image meet. KartaVR's effect leaves a 40° gap when its output shape (16:9) differs from the source shape (2:1). Ours must read the source by its own size, never the output's, and is tested with 2:1 video going to both 16:9 and 9:16.

## 5. Drop Finder

**Input:** the 360 video, plus a separate audio file if there is one (WAV, MP3, M4A or AIFF).

**Choosing the audio (`--audio`):** sets are recorded in many ways, so the user picks which audio to analyze. It can come from:

| Source | Examples |
|---|---|
| A track in the video | camera mic; mixer recorded straight into the camera; mixer plus a mic, mixed together |
| One channel of a video track | mixer on the left channel, a mic on the right |
| A separate file | mixer recording, or an external mic recorder |

- **Choosing:** `--audio N` or `N:CH` picks track N of the video; `--audio FILE` or `FILE:CH` picks a separate file. CH is `L`, `R`, `mix` or a channel number from 1. Tracks and channels are counted from 1, as `--list-audio` shows them.
- **Listing:** `--list-audio` shows every audio track and channel in the video, plus any separate file, with a short sample of each so the user can tell them apart. It also flags when left and right carry different sources.
- **Default:** the first audio track of the video, both channels mixed. Any other track, channel or file has to be chosen.
- **Kind of sound:** each choice is marked `line` (mixer, direct and clean), `room` (camera or external mic, with echo, crowd and automatic gain) or `mixed` (both together). The kind selects the detection settings. `line` uses the values tuned in phase 1 (`HeTheySet.mp4` is line audio: the mixer recorded straight into the camera). `room` and `mixed` use the same values until there are reviewed sets of those kinds. The default is `line` for every source, since the owner records the mixer into the camera; `--kind` changes it.
- **Sync:** only a separate file needs it. The program lines it up with the video's own audio automatically and keeps checking the match through the set, because two devices can drift apart over time. `--offset S` (the file starts S seconds into the video, negative if before) overrides the automatic result. If the video has no audio to match against, `--offset` is required.
  - Rough match: onset curves every 10 ms; three 5-minute pieces of the file are each found in the whole video audio and must agree (match strength at least 8).
  - Fine match: every 60 s of the file (closer in short files, at least 10 points), 10 s of waveform are matched within ±0.5 s with GCC-PHAT, which copes with room echo. A point needs a peak-to-sidelobe ratio of at least 8.
  - The points are fitted with a straight line (offset and drift). Points more than 10 ms off the line are dropped. If the rest still miss the line by over 2 ms, the map follows the points instead.
  - The synced audio is resampled onto the video's timeline, so everything after it (detection, review page, evaluation) works unchanged.
  - The sync is aligned to the sound as the camera heard it, including the sound's travel time from the speakers, which is what an editor syncing by waveform also gets.
- **Reading and timing:** macOS `afconvert` reads every track (`--read-track`), at 12 kHz with all channels; the channel is picked or mixed afterwards. `afconvert` ignores MP4/MOV edit lists and drops all the encoder priming it knows about, so each track is moved by priming / rate − edit-list start (plus any empty edit). In `HeTheySet.mp4` that is +22.67 ms (2112 priming, edit list starts at 1024). Checked against AVFoundation, which plays files as players do: 0.00 ms off at 1 min, 58 min and 1h56m, and on every track and channel of a test clip. One case it can't see: an AAC track re-exported by AVFoundation without an edit list kept 2112 priming samples that neither `afinfo` nor the edit list reports (44 ms late). `tests/phase2/test_audio.py` checks a new file against AVFoundation.
- **Cache:** each track's 12 kHz extract (about 340 MB for 2 hours of stereo) and each prepared analysis copy (about 170 MB) are kept in `~/Library/Caches/drop-finder/`, keyed by file size and modification time.
- **Recorded:** the chosen source and kind are saved in `settings.json`, shown on the review screen, and kept with each evaluation set, so results are compared by kind of sound.
- **Room audio:** loud venues and automatic gain can flatten the difference between quiet and loud bass. Room settings therefore also compare bass with the rest of the sound, and use looser limits. Expect more mistakes, so review matters more.

**Frame rate:** keyframes are stored by frame number, so the program reads the frame rate from the video file. You only enter it (`--fps`) if the timeline runs at a different rate from the clip.

**Set length:** there is no limit. Sets usually run 1 to 2 hours, but timing must be as accurate at the end of any set as at the start:

- Audio is read in small pieces, so memory use doesn't grow with length.
- Each keyframe is calculated directly from the drop's time and the exact frame rate (for example 30000/1001, not 29.97), so rounding errors can't add up.
- When the audio is a separate file, sync is checked at regular points through the whole set, and drift is corrected between them.

**What counts as a drop:** a stretch with little bass, followed by a fast rise to strong bass that lasts.

**Method** (revised in phase 1: RMS spike over a slow baseline)

1. Convert to mono and measure power every 10 ms in three bands: bass (30 to 150 Hz), sub-bass (30 to 60 Hz) and the rest (150 to 5500 Hz).
2. For bass and sub-bass, compute a **fast RMS** (0.4 s) and a **slow baseline** (RMS of the 8, 4 or 2 s ending 0.5 s earlier). Both are in dB against the typical loud level of the surrounding 5 minutes, so quiet and loud parts of a set are treated alike.
3. Mark a possible drop when the bass spikes above a low baseline, and the sub-bass confirms it within half a second.
4. Keep it if it also passes the checks below.
5. Place the drop on the first strong bass hit, not on the smoothed curve.

| Setting (line audio, tuned on `HeTheySet.mp4`) | Value |
|---|---|
| Long breakdown | 8 s baseline at least 8 dB below typical, spike at least 9 dB |
| Medium breakdown | 4 s baseline at least 6 dB below typical, spike at least 6 dB |
| Short breakdown | 2 s baseline at least 6 dB below typical, spike at least 6 dB |
| Bass level reached | within 4 dB of typical |
| Sub-bass level reached | within 8 dB of typical |
| Sudden, not a slow fade-in | half-second bass peaks jump at least 4 dB in about 1 s |
| Bass must last | at least 65% of the next 4 s, to allow gaps in a syncopated bassline |
| Bass against the rest of the sound | gains at least 4 dB, which rejects whole-volume changes |
| Minimum gap between drops | 8 s (a long-breakdown drop wins over a medium or short one) |

In a first run, long-breakdown drops start as yes. Medium and short ones have a blank `accept`, which means "not reviewed" and doesn't move the camera. Running again keeps every choice and adds only new drops, as not reviewed. `--force` starts again from nothing. Line (mixer) audio will get its own values in phase 2.

**Likely false hits:** quick bass swaps between tracks (at most listed as short breakdowns), and a track starting after silence (listed, for you to accept or reject).

**Review screen (a feature of the plugin, not just a test tool):** the program writes `drops.csv` with time, breakdown length, a yes/no column and a hold column, plus a review page showing the bass curve with drops marked. `--review` opens it from a local server, so choices save straight to `drops.csv`. On the page you can:

- play from just before any drop, or from anywhere on the curve
- switch a drop between yes and no, with buttons or the Y and N keys
- jump to the next unreviewed drop (U)
- add a drop the detector missed, at the playhead (A)

Then generate keyframes from the reviewed file. Every review also becomes test data for the detector (see below).

**Keyframes for each accepted drop**

1. The camera holds on the home view, View A (the DJ).
2. It moves to View B (the crowd), or the next drop view if there are several, and **lands exactly on the drop**. By default the move starts 0.5 s before, with ease in/out.
3. It stays there for the **hold time**, counted from the drop.
4. It moves back to the home view, starting when the hold time ends.

| Setting | Default | Purpose |
|---|---|---|
| `--hold` | 15 s | How long to stay before returning to the DJ |
| `--duration` | 0.5 s | Length of each move. `0` makes a hard cut |

- **Not every drop has to move the camera.** Only drops marked yes in `drops.csv` do. A `hold` column there can override the hold time for a single drop.
- **If another accepted drop comes before the camera is back home,** it stays where it is and the hold time starts again from the new drop. It never jumps between drop views without going home first.
- If the video ends during a hold, there is no return move.

### Updating the detector

The detector must stay open to change for as long as the plugin is used. Each reviewed set should make it possible to improve it, without touching the review screen, the Fuse or the keyframe step.

- **One contract:** everything after detection reads only `drops.csv` (time, breakdown, accept, hold). Any detector, or a hand-made file, works with the rest of the plugin.
- **Settings file:** every detection value is in `Settings` in `drop_finder.py`. `--settings file.json` overrides any of them, and unknown names are refused. Each run saves the settings and detector version it used as `settings.json` next to `drops.csv`.
- **Searches are a list.** Each search has a name, baseline length, breakdown level and spike size, so a search can be added, removed or retuned in the settings file alone.
- **Reviews are kept.** Rerunning with new settings keeps every yes, no, hold and hand-added drop, and adds only new detections, as not reviewed.
- **Reviewed sets are the test data.** Copy a reviewed `drops.csv` into `evaluation/sets/` and list it with its video in `evaluation/sets.json`. `evaluation/evaluate.py` then reports found, false and missed drops over all sets for any settings file. `--explain` shows which rule rejected each missed drop, and `--list` names the false hits. Change the detector only if the result improves over all sets, not just one.
- **Versioning:** raise `VERSION` in `drop_finder.py` whenever detection changes.
- **Replaceable algorithm (built in phase 2):** detectors live in `detectors/`, one module each, with one entry point: `detect(wav, settings)` takes the 12 kHz mono analysis audio and returns drops (time, a label such as breakdown length, whether it starts as yes, and optional measurements) plus curves for the review page. The review screen, `drops.csv`, evaluation and keyframes work with any detector. The settings file names the detector (`"detector": "bass_rms"`), and each detector has values for room, line and mixed audio. The contract is written at the top of `detectors/__init__.py`.
- **Saving a review as test data (built in phase 2):** the review page's "Save as test data" button, or `--add-to-evaluation`, copies the reviewed `drops.csv` into `evaluation/sets/` and lists it in `sets.json` with its video, audio choice and kind. Saving again updates the set. `evaluate.py` reports each kind of sound separately.
- **The detector doesn't learn by itself.** Automatic tuning and a trained scorer are ideas for after all phases (section 10).

## 6. Workflow

1. Export the 360 video as equirectangular MP4 or MOV.
2. Run the Drop Finder on the video, choosing which audio to analyze (a track or channel of the video, or a separate file), and review the drops in the review screen. Add the reviewed set to the evaluation data.
3. Generate the effect. It is saved to Resolve's effects folder; restart Resolve if it doesn't appear.
4. Put the **uncut** clip on the timeline and drag the effect onto it.
5. Set View A (DJ) and View B (crowd), then play it back.

Trim after this step.

**For both YouTube and Instagram:** finish the 16:9 version, duplicate the timeline, and change the copy to 9:16. The drops, keyframes and angles carry over; only the vertical fields of view may need adjusting.

## 7. Image quality

A flat view uses only a slice of the 360 image. For a 90° view, the detail available at the centre is roughly:

| 360 source | Comparable flat width |
|---|---|
| 3840 wide (4K) | about 1220 px |
| 4320 wide (`HeTheySet.mp4`) | about 1380 px |
| 5760 wide (5.7K) | about 1830 px |
| 7680 wide (8K) | about 2440 px |

The effect accepts any of these, but it can't add detail. 4K 360 footage will look somewhat soft at 1080p with a 90° view, and softer when zoomed in. 5.7K roughly matches 1080p, and 8K leaves room to zoom.

**Vertical video:** sharpness depends on the longer side, so a 9:16 view about 90° tall (59° wide) is as sharp as a 16:9 view 90° wide. Cropping a vertical slice out of the horizontal view instead would be much softer.

## 8. Done when

- **Reframing:** matches KartaVR's node at the same angle, with no seam or tilt errors.
- **Views:** a user can set View A (DJ) and View B (crowd) with sliders only, and changing either one updates every move without new keyframes.
- **Return:** after every drop move, the camera is back on the home view at the hold time plus the move length, within 1 frame. Tested with drops closer together than the hold time, and near the end of the video.
- **Formats:** the same node gives correct 16:9 and 9:16 results without new keyframes.
- **Detection:** on at least three real sets with drops marked by hand, finds 85% of drops with at most 1 in 5 false using line (mixer) audio. For room (camera or mic) audio, the first target is 70% found with at most 1 in 3 false, checked in phase 1 against the owner's drop times and revised from there.
- **Sync:** a separate audio file lines up with the video within 1 frame at every point checked, whatever the set's length.
- **Timing:** detected drops are within 50 ms of the marked ones.
- **Moves:** keyframes land within 1 frame of the intended time anywhere in a clip of any length, including at 29.97 fps. Tested on real sets and on a generated 12-hour audio file with drops at known times.
- **Speed:** analysis takes under 2 minutes per hour of audio, at any length. Our effect should play a 4320x2160, 24 fps clip at full speed on an M1, as KartaVR's does in phase 0.

## 9. Build phases and checkpoints

Work stops at every checkpoint. The next phase starts only after the owner has reviewed the work, published it to GitHub, and said to continue.

| Phase | What gets built | Checkpoint: what to review |
|---|---|---|
| **0. Risk tests** | Keyframed test node and checklist in `tests/phase0/`, run on a real 360 set | Results of the five tests in Resolve |
| **1. Drop Finder** | Bass analysis, `drops.csv`, review page. Built and tuned first on `HeTheySet.mp4` (line audio recorded into the camera) | Detected drops against drops you hear in a real set |
| **2. Audio sources** | Choosing the audio: tracks, channels or a separate file, and line, room or mixed. Syncing a separate file to the video. Detection settings for line audio. Needs a set with mixer audio, ideally one with mixer and mic on separate channels or files. Also: detection as a replaceable module, and saving a review as test data | Sync at several points through a full set, and detection on line audio |
| **3. Reframe Fuse** | Views A to H, home and drop views, position, 16:9 and 9:16, as an Edit page effect | Picture quality and movement in Resolve |
| **4. Keyframes** | Turning `drops.csv` into an effect to drag onto the clip | A full edit: moves land on the drops in both formats |
| **5. Sharing** | Installer, install guide, licence and credits. The review screen and evaluation tools are included | Install on a Mac that has never had the tool |

**Phase 0 results (2026-12-21, Resolve 21.2 on an M1)**

1. KartaVR's GPU Fuse runs.
2. Keyframes survive, both in a pasted node and in an Edit page effect. We use the effect.
3. 4320x2160 video reaches the Fusion page at full size. Larger sizes are untested.
4. The trimmed clip test passed.
5. Playback is about 24 fps on a 24 fps clip.

Forcing a 16:9 output in KartaVR's effect splits the picture behind the camera. Leaving its Auto Resolution on fixes that, but gives a 2:1 picture with black bars, so our own effect must produce 16:9 and 9:16 itself.

**Phase 1 results (2026-12-21, `HeTheySet.mp4`, 1h56m; line audio: the mixer recorded straight into the camera)**

Phase 1 first treated this as camera-mic (room) audio. The owner confirmed on 2026-12-21 that it is line audio, so these results are measured against the line target.

- **Owner's full review (133 rows):** 85 real drops, of which 71 were detected (84%). 44 of the 115 detections were false (38%).

  | Searches used | Real drops found | False hits |
  |---|---|---|
  | long | 42 (49%) | 7 of 49 (14%) |
  | long + medium | 61 (72%) | 18 of 79 (23%) |
  | long + medium + short | 71 (84%) | 44 of 115 (38%) |

  This misses the line target (85% found, at most 1 in 5 false): long + medium gives 72% found and 23% false, and all three searches give 84% found and 38% false. (Long + medium would meet the looser room target of 70% and 1 in 3.) The short search adds 10 real drops for 26 false ones. All three stay on, because the review step catches false hits, but a missed drop has to be found by ear. Only long drops start as yes.
- **14 drops were missed by every search.** About half have almost no change in bass level, so a bass detector can't find them; they need another cue. Most of the rest come close to the limits (breakdown 5 to 7 dB, spike 5 to 6 dB). One, 00:42:37, is rejected by the sudden-jump rule because the bass builds over about a second.
- **Not changed after this review.** No measurement cleanly separates real short drops from false ones (10 against 26), and five long false hits are too few for a rule. Any change made only from this set would probably not carry over to other sets.
- **The old confidence score was removed** after the first review: all 13 drops it pre-marked no were real, and all 5 false ones scored high.
- **Generated audio, 1 and 12 hours:** every drop found, worst timing error 3 ms, no false hits from quick bass swaps, slow fade-ins or whole-volume dips. This shows timing holds over length, not that real drops are within 50 ms.
- **Speed:** about 35 s to extract the audio once, then about 12 s to analyze. Peak memory was about 930 MB for 12 hours.
- **Review page:** `drop_finder.py <video> --review` serves it at `http://localhost:8360`. Yes/No buttons or the Y and N keys save straight to `drops.csv`. "Add a drop here" marks one that was missed. Opened directly as a file, the page keeps choices in the browser and offers a `drops.csv` download instead. Embedded browsers can block the audio when the file is opened directly.
- **Tested and not used: highs cut out, then a broadband hit** (STFT at 24 kHz, 2 to 10 kHz gap of a half-beat or a beat, then spectral flux in at least 5 of 6 bands; `tests/phase1/flux_experiment.py`). With a 10 dB gap it lands within 2 s of 5 of the 9 drops, but only 1 is within half a second of the bass hit; the rest are mostly fills nearby. Requiring it cuts the drops found from 8 to 4. Adding it, with a bass cut also required, gives 9 of 9 but 13 more candidates, and places 01:00:32 about 1 s early. The highs rarely reach near-zero even though this is line audio, so it is the music (DJs often keep hi-hats or effects running through a breakdown) rather than crowd noise or room echo. Whether the camera's line input applies automatic gain is not known.

Checked in phase 2: `afconvert` reads any track, so no other reader is needed. The priming question was real: phase 1 times were 22.67 ms early (see "Reading and timing" in section 5).

**Phase 2 results (2026-12-21): complete except the real-recording sync check**

Built and tested:

- `--audio`, `--kind`, `--offset` and `--list-audio`, in `audio.py`. The chosen source, kind, timing correction and sync result are saved in `settings.json` and shown on the review page.
- Timing correction for edit lists and priming. Reruns move earlier rows by any change in the correction for the same audio, so a phase 1 `drops.csv` moves +22.7 ms once. `evaluation/sets/HeTheySet.csv` keeps its phase 1 times; that doesn't affect scoring, which allows 2 s.
- Sync of a separate file (`sync.py`). The test files are made from the set's own audio, with a known start and drift, then changed in tone balance, echo, noise and gain. The worst map error was 0.017 ms for a 10-minute file starting at 612 s with +40 ppm drift, a 15-minute file starting 30.5 s before the video with −25 ppm, a 90 s file, and the whole set with +60 ppm. A file of the same set's minutes shuffled was refused. This shows the method and that it holds over 2 hours, not that real mixer audio matches camera audio as well.
- `HeTheySet` is now recorded as line audio in `evaluation/sets.json`. `line` is the default kind for every source (owner's decision, 2026-12-21).
- With no `--audio`, the audio baked into the video (track 1, channels mixed) is used. If the video has more than one audio track, the run says which it used and points to `--list-audio`.
- Detection moved to `detectors/bass_rms.py`, unchanged: `evaluate.py` gives exactly the phase 1 results (49%/72%/84% found, 14%/23%/38% false).
- Saving a review as test data, from the command line and the review page.
- Tests: `tests/phase2/test_audio.py` (about 30 s; needs the Xcode command line tools for the AVFoundation reference) and `tests/phase2/test_sync.py [--full]` (about 30 s; 1 min with `--full`).

Detector refinement waits until there is room audio (owner's decision, 2026-12-21).

**Open: real-recording sync check.** Sync has been tested only on files made from `HeTheySet.mp4`'s own audio. It hasn't been checked on a recording from a second device (its own clock, mic and gain) against the camera audio, because no such recording exists yet. Nothing in phases 3 to 5 depends on it, since they work from the video's own audio. To close it:

- Optional, quick: play music through speakers for 10 to 20 minutes while the camera records line-in and a phone records in the room, started at a different time. Run the sync, then listen to a check file with camera audio on the left and the synced recording on the right, at several points.
- Full: a real set with a separate mixer or mic recording, synced and checked the same way through the whole set.

Waiting for recordings, not part of phase 2:

- Detection settings for room and mixed audio, which need reviewed sets of those kinds. Until then they use the line values.
- More reviewed line sets, so line settings are tuned on more than one set.

## 10. After all phases: ideas to act on later

Not scheduled. Revisit once phases 0 to 5 are done. Nothing here is decided.

**Learning from reviews**

- Once there are about 3 to 5 reviewed sets, an automatic tuning script searches settings against all of them and proposes a new `settings.json`, for example the most drops found with at most 1 in 3 false.
- With 10 or more sets, a small model trained on the yes/no choices can rank or pre-mark candidates.
- Either result is accepted only if `evaluate.py` shows it better over all sets, with evaluation results before and after.
- Learning can't find drops the measurements don't show: about half the misses in `HeTheySet.mp4` have almost no bass change, so those need a new measurement, not more training.

**Collecting reviewed sets from other users**

- Collect measurements and reviews, not video or audio: sets are huge, the music is copyrighted, and camera audio records the crowd. A bundle holds the reviewed `drops.csv`, `settings.json`, band measurements every 10 ms (richer than today's detector needs, such as 8 bands plus high-frequency flux, so later detectors can still use old bundles), and a short form: audio source, genre, venue size, and whether the whole set was listened to. Optionally the 12 kHz analysis audio, with consent.
- Collect through a separate GitHub data repository, by pull request or an issue form, under a free licence such as CC0. An export command in the plugin makes the bundle.
- Automatic checks on each submission: nothing unreviewed, times within the set, known detector version, hand-added drops near a real change in the audio, and flags for odd yes rates.
- Human checks: the owner spot-checks about 10 random rows per set and accepts it at about 9 in 10 agreement. A written definition of a drop, with example clips, linked from the review screen.
- Measuring: count misses only for sets listened to in full, weight every set equally, keep about a quarter of the sets out of tuning as a test, and look into any set whose results differ sharply.

**Using the owner's own music files**

- Review single tracks with the same review screen (MP3, M4A, WAV or AIFF; copy-protected streaming downloads can't be read). The evaluation tool needs a small change to accept audio files as well as videos.
- Simulate camera audio from reviewed tracks (room echo, crowd noise, automatic gain, low-quality AAC), keeping the known drop times. Check first, on about 20 to 30 tracks, that simulated camera audio scores like real camera audio.
- Mix reviewed tracks into made-up DJ sets, with crossfades and bass swaps, to test false hits with known answers.
- Real reviewed sets stay the final test. Report tracks, made-up sets and real sets separately. The music and anything made from it stay on the owner's Mac; only drop times and measurements may be shared.

## 11. Decisions and open questions

**Decided**

- Main camera: Insta360 (X4, to be confirmed), usually recorded in 4K at 24 fps. The plugin is not tied to any resolution or frame rate.
- Audio can be a mixer recording, the camera mic, an external mic, or a mix of these, as a video track, one channel of a track, or a separate file. The user chooses which to analyze. Line (mixer) audio is preferred when available, since it gives the most accurate detection.
- Moves finish on the drop.
- View A is the DJ (home) and View B is the crowd. Each accepted drop visits View B, or the next drop view, then returns after an adjustable hold time (15 s by default).
- Turn direction can be set to Shortest, Left or Right.
- Final videos are both horizontal (YouTube) and vertical (Instagram), from one set of keyframes.
- The review screen is part of the plugin: every set is reviewed there before keyframes are made.
- The drop detector stays replaceable and is improved over time from reviewed sets, measured with `evaluation/evaluate.py`.
- The plugin will be shared for free, not sold. Licence: LGPL 3.0, crediting Stefan Sietzen, David Kohen and Andrew Hazelden if their Reframe360 code is used.

**Open**

1. Confirm the camera model, and whether 5.7K or 8K 360 recording is practical for full sets.
2. Is Windows support wanted after version 1, now that others will use it?
3. Whether to tune the detector automatically or train a scorer from reviews, whether to collect other users' reviewed sets, and whether to use the owner's own music files as data: see section 10, after all phases.
