# 360 Drop Reframer: spec

Draft 4, 2026-12-21. Target: DaVinci Resolve 21.2 (free edition), macOS (Apple Silicon) and Windows. Windows is supported from version 1 (owner, 2026-12-22) but not yet tested on a Windows PC.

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
DJ audio ──> [1. Drop Finder] ──> drops.csv ──> make_drops.py ──> <set>.drops
             (runs outside Resolve)  (you review)                         │ Load Drops
                                                                          v
360 clip ──────────────> [2. DropReframer, one Edit page effect for every set] ──> flat video
```

**Part 1, Drop Finder:** small Python programs run from the terminal. `drop_finder.py` reads audio, finds drops and serves the review page. `make_drops.py` turns the reviewed drops into a `.drops` file holding the Position keyframes, the views for each visit, and which views to switch on.

**Part 2, Reframe Fuse:** a Fusion effect that turns the 360 image into a flat view and holds the saved angles.

**One effect for every set (owner, 2026-12-22).** DropReframer is installed once. On the clip, you choose the set's `.drops` file under Drop File and click **Load Drops**, which writes real, editable Position keyframes, Visit Views and the Use View boxes. Resolve stays open, and there is no new effect per set. This works around two limits found in phase 3: a Fuse button's script has no file access in free Resolve, while the Fuse's drawing code does. So the drawing code reads the file into a hidden Drop Data control, and the button turns that text into keyframes. Phase 3 first wrote one effect file per set; that was dropped because every set added an entry to the Effects list and needed Resolve restarted.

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
| Views C to H | Optional extra angles, such as decks or a wide shot. Off by default: ticking **Use View C** (and so on) shows that view's controls. A view that is off is skipped in Drop views, and Home falls back to A (owner, 2026-12-22) |
| Settings for each view | Field Of View, Pitch, Yaw and Roll, with the same names, ranges, defaults and meaning as KartaVR's Reframe360 Ultra, so values copied from KartaVR give the same picture. Field Of View is KartaVR's focal-length value: 1 = 90° across the output's width, higher zooms in |
| Edit View | Off, or A to H. Shows that view full-time while you aim it, with an orange frame round the picture so it can't be left on by mistake. Changing a view's sliders switches Edit View to that view. The effect notices this while drawing, by comparing each view with the last frame drawn; the first frame after loading only sets the starting point, and playback never counts as a change. Moving Position by hand (a new value on the same frame) switches Edit View off. Once the effect has keyframes, the Position slider edits the keyframe at the playhead, so moves are previewed by moving the playhead (owner, 2026-12-22) |
| Home view | The view the camera returns to. View A (the DJ) by default |
| Drop views | Where drops go. `B` by default (always the crowd); `B,C,D` takes turns, returning home in between |
| Visit views | Filled in by `make_drops.py` from the `view` column of `drops.csv`: the view for each visit, in order (`C,,D`). A blank entry uses Drop views. Editable by hand |
| Position | **The keyframed control, filled in by the Drop Finder.** 1 = home, 2 = first drop, 3 = home, 4 = second drop, and so on: odd numbers are always home. 1.5 = halfway through a move |
| Turn direction | Shortest (default), Left or Right: which way the camera turns when leaving home. It returns the same way it came |
| Projection | KartaVR's Rectilinear Projection and Tiny Planet Projection sliders, with the same blend; the effect defaults to flat (rectilinear) |
| Image | KartaVR's Auto Resolution (on by default: the output is the size of the frame the effect receives, which is the timeline's), Width and Height, Output ST Map, and Edges |

The effect works with any source resolution and frame rate, with nothing to set.

**Same workflow and controls as KartaVR (owner, 2026-12-22).** The unwarping works and is controlled like KartaVR's: drag it onto the clip on the Edit page, on a timeline with **Stretch frame to all corners**, and it doesn't care whether the timeline is horizontal or vertical. It reads the whole frame it receives as the 360×180° image. Our additions are the views, Edit View, home and drop views, Position and turn direction. The owner makes vertical video by cropping 9:16 out of the horizontal picture.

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
- **Minimum requirement:** it must unwarp 360 video at least as well as KartaVR's Reframe360 Ultra does (owner, 2026-12-21). KartaVR's gap comes from its Fuse sizing the source by the output (`srcSize = dst.DataWindow`).

**Implementation (decided 2026-12-21)**

- Our own Fuse and GPU kernel, written from scratch; KartaVR is used only as the reference to match. Wrapped as an Edit page effect (`.setting`), as in phase 0.
- Easing is done in the Fuse on the fraction of Position, so keyframes are linear and a slid keyframe keeps its easing. 1.5 is still halfway.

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
- **Reading on Windows (phase 4):** PyAV (pip `av`, FFmpeg's decoders bundled in the wheel; Python 3.12+). FFmpeg applies edit lists and priming itself, and each frame is placed by its presentation time, so no correction is needed. macOS keeps `afconvert`; `DROP_FINDER_DECODER=pyav` forces PyAV for testing. Checked on this Mac with `DROP_FINDER_DECODER=pyav tests/phase2/test_audio.py`: 0.000 ms against AVFoundation on every track and channel of the test clip and at 1 min, 58 min and 1h56m of `HeTheySet.mp4`. The full set decodes in about 20 s. A full Drop Finder run gives the same 115 drops at the same times as `afconvert`.
- **Cache:** each track's 12 kHz extract (about 340 MB for 2 hours of stereo) and each prepared analysis copy (about 170 MB) are kept in `~/Library/Caches/drop-finder/`, keyed by file name, size and modification time. **Clean-up (owner, 2026-12-23):** after each set, Find Drops and `drop_finder.py` keep the test sets' audio (sets listed in `evaluation/sets.json`, so detector work stays fast), then the most recently used other sets up to 5 GB, and remove older sets' files (`Program/finder/cache.py`). The set in use is always kept and marked as used. `evaluate.py` and the experimental program never remove anything. `install.py --clear-cache` empties it now, keeping test sets unless `--all`.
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

Made by a separate script, `make_drops.py <video>` (owner, 2026-12-21). It reads only `drops.csv` and the video's frame rate, so a hand-made `drops.csv` works too. The logic is in `keyframes.py`.

1. The camera holds on the home view, View A (the DJ).
2. It moves to View B (the crowd), or the next drop view if there are several, and **lands exactly on the drop**. By default the move starts 0.5 s before, with ease in/out.
3. It stays there for the **hold time**, counted from the drop.
4. It moves back to the home view, starting when the hold time ends.

| Setting | Default | Purpose |
|---|---|---|
| `--hold` | 15 s | How long to stay before returning to the DJ. Set for the whole set in the review page's **Hold** box (filled in with 15, saved in `effect.json`); `--hold` overrides it. After the keyframes are made, a move is retimed by sliding its keyframes in Resolve, so there is no per-drop hold box (owner, 2026-12-22) |
| `--duration` | 0.5 s | Length of each move. `0` makes a hard cut |
| `--min-home` | 2 s | Shortest time the camera stays home between drops (see below) |

- **Not every drop has to move the camera.** Only drops marked yes in `drops.csv` do. A `hold` column there can override the hold time for a single drop.
- **Choosing the view for a drop (owner, 2026-12-22):** a `view` column in `drops.csv` (A to H, case ignored; blank uses the Drop views rotation). Each visit uses its first drop's view. A drop that comes during a hold keeps the camera where it is, as above, so its own view is ignored and `make_drops.py` says so. Views C to H named in the column are switched on in the effect. `drop_finder.py` and the review page keep the column. The review page has a View dropdown for each drop and for the selected one (keys 1 to 8 for A to H, 0 for Rotation). It lists only the views switched on under **Views on**: A and B always, C to H when ticked. These are saved in `effect.json` next to `drops.csv`, and `make_drops.py` switches the same views on in the effect. The page can't read the clip's Use View boxes in Resolve, so it keeps its own list. A view can't be switched off while a drop uses it, and a view typed into `drops.csv` by hand counts as on (owner, 2026-12-22).
- **If another accepted drop comes before the camera is back home,** it stays where it is and the hold time starts again from the new drop. It never jumps between drop views without going home first.
- **This includes a drop during the return move, and a drop whose move would start before the return ends** (owner, 2026-12-21). The return is never written, so the viewer never sees a half-finished return; the camera stays on its current drop view and the hold restarts.
- **Minimum time at home (`--min-home`, adjustable; owner, 2026-12-21):** a drop that would leave the camera home for less than this counts as during the hold, as above.
- If the video ends during a hold, there is no return move.

### Updating the detector

The detector must stay open to change for as long as the plugin is used. Each reviewed set should make it possible to improve it, without touching the review screen, the Fuse or the keyframe step.

- **One contract:** everything after detection reads only `drops.csv` (time, breakdown, accept, hold, view). Any detector, or a hand-made file, works with the rest of the plugin.
- **Settings file:** every detection value is in the detector's `Settings` (`Program/finder/detectors/bass_rms.py` for the current detector). `--settings file.json` overrides any of them, and unknown names are refused. Each run saves the settings and detector version it used as `settings.json` next to `drops.csv`.
- **Searches are a list.** Each search has a name, baseline length, breakdown level and spike size, so a search can be added, removed or retuned in the settings file alone.
- **Reviews are kept.** Rerunning with new settings keeps every yes, no, hold and hand-added drop, and adds only new detections, as not reviewed.
- **Reviewed sets are the test data.** Copy a reviewed `drops.csv` into `evaluation/sets/` and list it with its video in `evaluation/sets.json`. `evaluation/evaluate.py` then reports found, false and missed drops over all sets for any settings file. `--explain` shows which rule rejected each missed drop, and `--list` names the false hits. Change the detector only if the result improves over all sets, not just one.
- **Versioning:** raise the detector's `VERSION` (in `Program/finder/detectors/bass_rms.py`, now 1.1) whenever detection changes.
- **Replaceable algorithm (built in phase 2):** detectors live in `detectors/`, one module each, with one entry point: `detect(wav, settings)` takes the 12 kHz mono analysis audio and returns drops (time, a label such as breakdown length, whether it starts as yes, and optional measurements) plus curves for the review page. The review screen, `drops.csv`, evaluation and keyframes work with any detector. The settings file names the detector (`"detector": "bass_rms"`), and each detector has values for room, line and mixed audio. The contract is written at the top of `detectors/__init__.py`.
- **Saving a review as test data (built in phase 2):** the review page's "Save as test data" button, or `--add-to-evaluation`, copies the reviewed `drops.csv` into `evaluation/sets/` and lists it in `sets.json` with its video, audio choice and kind. Saving again updates the set. `evaluate.py` reports each kind of sound separately.
- **The detector doesn't learn by itself.** Automatic tuning and a trained scorer are ideas for after all phases (section 10).
- **Experimental detector (owner, 2026-12-23):** work on a new detector happens beside the working one, not in it. `Program/find_drops_experimental.py` (ships in the ZIP, with a warning that it's experimental and being tweaked) runs the detector named in `Program/finder/detectors/experimental.json` (now `bass_phrase`) and writes to `Results/<name>/experimental/`, starting from a copy of the working review. `bass_rms` stays the default for Find Drops, the review page, `drop_finder.py` and evaluation. A change moves from the experimental detector to the default only when the owner decides, after `evaluate.py` shows it better over all sets. See "Experimental detector" in section 9.

## 6. Workflow

1. Export the 360 video as equirectangular MP4 or MOV.
2. Run the Drop Finder on the video, choosing which audio to analyze (a track or channel of the video, or a separate file), and review the drops in the review screen. Add the reviewed set to the evaluation data.
3. On the review page, set Hold, the views that are on, and any view for a particular drop.
4. Run `make_drops.py` on the video. It writes `<set>.drops` next to `drops.csv`.
5. In Resolve, use a 3840x2160 timeline with **Stretch frame to all corners**. Put the **uncut** clip on it and drag **DropReframer** onto it.
6. Under Drop File, choose the `.drops` file, then click **Load Drops**.
7. Aim the views: moving a view's sliders switches Edit View to it, shown by an orange frame. Set Edit View to Off, then play it back.

Trim after this step.

**For both YouTube and Instagram:** finish the 16:9 version, then make the vertical version by cropping 9:16 out of it (the owner's workflow). On a 3840x2160 timeline the crop keeps all the source's detail (section 7).

## 7. Image quality

A flat view uses only a slice of the 360 image. For a 90° view, the detail available at the centre is roughly:

| 360 source | Comparable flat width |
|---|---|
| 3840 wide (4K) | about 1220 px |
| 4320 wide (`HeTheySet.mp4`) | about 1380 px |
| 5760 wide (5.7K) | about 1830 px |
| 7680 wide (8K) | about 2440 px |

The effect accepts any of these, but it can't add detail. 4K 360 footage will look somewhat soft at 1080p with a 90° view, and softer when zoomed in. 5.7K roughly matches 1080p, and 8K leaves room to zoom.

**What the effect receives (phase 3 probe):** an Edit page effect gets the clip already scaled to the timeline. On a 3840x2160 timeline with Stretch frame to all corners, that is 3840 of the source's 4320 px across and all 2160 down, which is about 1230 px of comparable detail for a 90° view instead of 1380. A 1920x1080 timeline halves that.

**Vertical video:** a 9:16 crop of a 16:9 view rendered on a 3840x2160 timeline keeps all the source's detail, because the render already holds several output pixels per source pixel. Cropping from a 1080p render would be much softer, since the crop then has to be scaled up.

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

The reframing effect and the keyframes were planned as phases 3 and 4. They were merged on 2026-12-21: the keyframe step is small, and the effect is best judged with real moves on real drops.

| Phase | What gets built | Checkpoint: what to review |
|---|---|---|
| **0. Risk tests** | Keyframed test node and checklist in `tests/phase0/`, run on a real 360 set | Results of the five tests in Resolve |
| **1. Drop Finder** | Bass analysis, `drops.csv`, review page. Built and tuned first on `HeTheySet.mp4` (line audio recorded into the camera) | Detected drops against drops you hear in a real set |
| **2. Audio sources** | Choosing the audio: tracks, channels or a separate file, and line, room or mixed. Syncing a separate file to the video. Detection settings for line audio. Needs a set with mixer audio, ideally one with mixer and mic on separate channels or files. Also: detection as a replaceable module, and saving a review as test data | Sync at several points through a full set, and detection on line audio |
| **3. Reframe effect and keyframes** | Our own reframing effect (views A to H, home and drop views, Position, 16:9 and 9:16, as an Edit page effect), and turning `drops.csv` into Position keyframes on an effect to drag onto the clip | A full edit in Resolve: picture quality, and moves landing on the drops in both formats |
| **4. Sharing** | Installer, install guide, licence and credits. The review screen and evaluation tools are included | Install on a Mac that has never had the tool |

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

**Open: real-recording sync check.** Sync has been tested only on files made from `HeTheySet.mp4`'s own audio. It hasn't been checked on a recording from a second device (its own clock, mic and gain) against the camera audio, because no such recording exists yet. Nothing in phases 3 and 4 depends on it, since they work from the video's own audio. To close it:

- Optional, quick: play music through speakers for 10 to 20 minutes while the camera records line-in and a phone records in the room, started at a different time. Run the sync, then listen to a check file with camera audio on the left and the synced recording on the right, at several points.
- Full: a real set with a separate mixer or mic recording, synced and checked the same way through the whole set.

Waiting for recordings, not part of phase 2:

- Detection settings for room and mixed audio, which need reviewed sets of those kinds. Until then they use the line values.
- More reviewed line sets, so line settings are tuned on more than one set.

**Phase 3 results so far**

- **Probe, step 1 (2026-12-22, `tests/phase3/probe/`, Edit page effect, 1920x1080 timeline):** the effect receives the clip at **1920x1080**, not 4320x2160. Resolve scales the clip to the timeline before an Edit page Fusion effect sees it. A 1920-wide 360 image gives only about 610 px of real detail across a 90° view, against about 1380 at full size (section 7), so an Edit page effect can't meet the quality goal. The comp format is the timeline's (1920x1080, 24 fps).
- **Vertical timeline (1080x1920, Edit page effect):** the source arrives at 1080x1920 and the comp format is 1080x1920. So the effect always sees a timeline-sized frame, and the comp format gives the output size for both shapes.
- **Output fitting:** Resolve stretches the effect's output to fill the timeline frame, with no crop or bars. An output of the timeline's shape is clean; any other shape is squashed. The effect must output exactly the comp format's size.
- **Owner's preference (2026-12-22):** keep the Edit page drag-onto-clip workflow, like KartaVR's. Open: how to get enough source detail through it (KartaVR's Edit page effect has the same limit).
- **Step 3A (3840x2160 timeline, Stretch frame to all corners, as in the owner's KartaVR workflow):** the effect receives 3840x2160, and the comp format is 3840x2160. The effect reads this frame as the full 360×180° image, so detail is 3840 of the source's 4320 px across (89%) and all 2160 down.
- **Step 3B (vertical drawn squeezed into the 16:9 frame, rendered to 1080x1920): failed.** Not pursued, because the owner makes vertical video by cropping 9:16 out of the 16:9 picture.
- **Built (2026-12-22), not yet tried in Resolve:**
  - `resolve/DropReframer.fuse`: our own kernel and controls, and `resolve/DropReframer.setting`, the Edit page effect without keyframes. Dev install: `tests/phase3/install_dev.sh`.
  - `keyframes.py`, `effect_setting.py` and `make_drops.py`. The exact frame rate and the video's edit list come from the MP4 header, through `audio.mp4_tracks` (refactored from `edit_starts`; the phase 2 audio tests still pass). `make_drops.py` refuses a `drops.csv` whose `settings.json` predates the timing correction, so moves are never placed 22.7 ms early.
  - **Kernel against KartaVR** (`tests/phase3/test_kernel.py`): both kernels compiled as C++. Over 36 views (all projections, 16:9, 9:16, 2:1 and 1:1 outputs, Field Of View 0.2 to 1.7), every pixel samples within 0.009 source px of KartaVR's position. KartaVR gives NaN at the exact image centre; ours doesn't.
  - **Motion logic** (`tests/phase3/test_motion.lua`, run against the Fuse itself): 60 checks, covering turn directions, the 5° rule, easing, the same way back, no jumps, horizon level, and drop views taking turns.
  - **Keyframes** (`tests/phase3/test_keyframes.py`): hold restarts (b1, c1, min-home), cuts, the video ending during a hold, drops near the start, and 12 hours at 24, 25, 23.976, 29.97 and 59.94 fps. Every move lands within half a frame and is home within 1 frame. Also an end-to-end run whose `.setting` loads as a Lua table.
  - **Metal build check** (`tests/phase3/test_metal.py`): each kernel is compiled as Metal on this Mac with stand-ins for Resolve's DCTL names. It was added after the first try in Resolve showed a black picture: the kernel used `half`, a type name in Metal, as a variable. The probe's and KartaVR's kernels pass it as controls.
  - **Real set (2026-12-22):** after `drop_finder.py` moved the owner's `drops.csv` by +22.7 ms (133 rows, every review kept), `make_drops.py` made **DropReframer HeTheySet**: 85 accepted drops gave 85 visits and 340 keyframes at 24 fps, with a 15 s hold. For example, the drop at 82.153 s lands on frame 1972 (82.167 s). `drop_finder.py --review` only serves the page from the last full run; it doesn't reanalyse or retime.
  - **Step 4 in Resolve (owner, 2026-12-22):** after the `half` fix the effect unwarps correctly. Use View hides and shows the optional views' controls in the Edit page Inspector. Moves are smooth, and the effect works on the vertical timeline. Playback speed was not checked.
  - **Automatic Edit View, first try (2026-12-22):** the orange frame showed, and Edit View survived saving and reopening, but Edit View didn't switch. Likely cause: the guard against switching during loading was a flag set after the first frame was drawn, and Fusion runs drawing separately from the code that handles control changes, so that code never saw the flag. Replaced by remembering each control's first reported value and switching only when it changes later. Each switch prints `[DropReframer] Edit View -> X` to the Console.
  - **Automatic Edit View, second try (2026-12-22): works.** The fix above didn't help: nothing printed. The switching moved to the drawing code (`DR_changedView`), and Resolve then switched Edit View to B, A, C and E as each was adjusted. The control-change function's own Console lines never appeared, although it does hide and show Use View's controls, so it now does only that. Ticking Use View doesn't switch Edit View; the owner doesn't need it to. Adding a view to Drop Views when Use View is ticked was asked for but not built: it would also put the view into the rotation for every drop without a view of its own, which defeats choosing views per drop. Owner's decision (2026-12-22): Drop Views stays as the user sets it; ticking Use View doesn't change it.
  - **Checkpoint, full edit (owner, 2026-12-22): passed.** Everything works as expected with **DropReframer HeTheySet**, including moves landing on the drops.
  - **One effect for every set (owner's concern, 2026-12-22):** an effect file per set should be avoided. Load Drops probe (`tests/phase3/load_probe/`):
    - A button's script in free Resolve has no file access: Lua's `io` and `bmd.readfile` are both missing.
    - On the Edit page the button is given the group round the Fuse; `comp:FindTool` finds the Fuse.
    - The button can set keyframes from text: `AddModifier("Position", "BezierSpline")` followed by `Position[frame] = value` set all 3 test keyframes.
    - The Fuse's drawing code does have `io` and `bmd.readfile`.
    - **Load Drops, first try (2026-12-22):** keyframes were replaced, not doubled. But an extra keyframe appeared at the playhead, the easing changed, and the camera drifted during holds. The button had fallen back to setting keyframes one by one, which leaves the keyframe Resolve adds when Position is first animated, and gives smooth curves that overshoot around each hold. Fixed by building the whole curve with `comp:BezierSpline`, writing every keyframe into it at once with straight segments marked linear, and only then attaching it to Position. Status now names the method used.
    - **Second try (2026-12-22):** "one step" and no extra keyframe, but the camera still drifted during holds. **DropReframer HeTheySet** has keyframes on the same frames and no drift (owner). So a curve written by script doesn't behave like one loaded from an effect file. Load Drops now makes the curve the way an effect file does: `comp:Paste` of a BezierSpline with exactly the same keyframes and handles, connected to Position. The earlier curve is deleted. Writing by script and setting keyframes one by one remain as fallbacks, and Status reports a read-back check (mid-move should be 1.5, mid-hold 2).
    - **Third try (2026-12-22):** paste didn't take effect, and the fallback wrote the curve by script. The read-back showed the problem: the first keyframe was stored correctly (1960 = 1, handle {1964, 1.333}), yet the curve evaluated to 1.0041 mid-move instead of 1.5, and 2.1709 mid-hold instead of 2, which is the drift. Likely reason the paste wasn't used: the pasted curve was looked for in the comp's tool list, which probably doesn't list curves. Now the curve gets a free name before pasting, is found by that name, and Status reports what the paste did.
    - **Fourth try (2026-12-22):** `comp:Paste` returned false, so a button can't paste a curve. Working theory: a script must give handles as offsets from the keyframe, whereas an effect file gives them as positions. Read as offsets, our handle {1964, 1.333} would sit about 1,964 frames away, which fits both readings. Load Drops now writes the curve with offset handles, checks that it plays back straight (mid-move halfway between the keyframes, mid-hold exactly the hold value), and otherwise tries position handles. It keeps the one that passes, deletes the others, and reports both readings.
      Result in Resolve: "Loaded 340 keyframes for HeTheySet (handles as offsets). Tried handles as offsets: mid-move 1.5000, mid-hold 2.0000." Offsets pass on the first try, so the theory holds: a script gives handles as offsets, an effect file as positions. Position handles stay as a fallback in case a later Resolve changes this.
      Owner checked playback against DropReframer HeTheySet: it matches. The probe effects (DropReframerProbe, DropLoadProbe) were removed from Resolve's folders; DropReframer HeTheySet stays installed as a reference. Their sources stay in tests/phase3.
      `make_effect.py` renamed to `make_drops.py` (owner, 2026-12-22), since it writes the `.drops` file, not an effect.
  - **Known limit (per-set effect only, superseded):** a regenerated per-set effect lost the views aimed on the clip. With Load Drops this no longer applies: checked by the owner on 2026-12-22, B Yaw kept its value after `make_drops.py --hold 8` and Load Drops, and the camera came back after 8 s.

**Phase 4 results (2026-12-22)**

- **Owner's decisions (2026-12-22):** Windows as well as macOS. One `install.py` for both, run with the system Python: Apple's `python3` from the Xcode command line tools on macOS (3.9), python.org or winget Python 3.12+ on Windows. It makes `.venv` in the tool's folder and installs `requirements.txt` (numpy; plus `av` on Windows). Users clone or unzip the repo and run the tools from that folder. `install.py --uninstall` removes only `DropReframer.fuse` and `DropReframer.setting` (other effects such as DropReframer HeTheySet stay), `.venv` and the audio cache, and keeps `output/`. Licence files: `LICENSE` (LGPL 3.0) and `COPYING` (GPL 3.0, which the LGPL builds on), texts from gnu.org. `CREDITS.md` has the acknowledgement decided in section 11.
- **Built:** `install.py`, `paths.py` (per-OS folders, venv Python, command quoting, cache, Resolve running check), `requirements.txt`, `INSTALL.md`, `LICENSE`, `COPYING`, `CREDITS.md`, `tests/phase4/test_install.py`, and a short `README.md` pointing to `INSTALL.md` (owner, 2026-12-22). In Resolve the effect is listed under **Effects** in the Edit page Effects panel (owner).
- **Changes for Windows:** PyAV decoder (section 5); audio cache in `%LOCALAPPDATA%\drop-finder\Cache` on Windows (`DROP_FINDER_CACHE` overrides it); every text file read and written as UTF-8, since Windows' default is not; printed commands quoted for cmd/PowerShell; the review command uses `.venv\Scripts\python.exe`. Resolve's Fusion folder on Windows is taken as `%APPDATA%\Blackmagic Design\DaVinci Resolve\Support\Fusion` (not checked on a Windows PC). The Fuse needs no change: its kernel uses only Fusion's portable macros and math, and the Drop File is opened through `MapPath`. Untested on Windows: the kernel under CUDA/OpenCL, the folder path, and the whole workflow.
- **Python 3.9:** the code ran unchanged except for reading WAVs: `afconvert` writes WAVE_FORMAT_EXTENSIBLE, which Python's `wave` reads only from 3.12, so `audio.Reader` now parses the WAV header itself. On 3.9 with numpy 2.0.2, the keyframe, review-page and audio tests pass, and a full Drop Finder run gives the same 115 drops as on 3.15.
- **Wheels:** `av` 19.1 (abi3) and numpy 2.5 exist for Windows x64 and ARM64 on Python 3.12 and 3.13.
- **Fresh-install rehearsal** (`tests/phase4/test_install.py`, on this Mac, everything in a temp folder): copies the files git would ship, installs, runs `drop_finder.py`, the review page and `make_drops.py` on `HeTheySet.mp4`, then uninstalls. All passed with Apple's `python3` 3.9 (afconvert), and with Homebrew Python 3.15 and PyAV, the Windows route. All earlier tests still pass.
- **Change audio (owner's request, 2026-12-22):** Drop Finder always analyses the video's own audio first. If audio files sit in the video's folder, the terminal and the review page say so. The review page's **Change audio** offers the video's tracks, those files, and any file picked in the system's own Open dialog (owner's choice over uploading or typing a path: AppleScript `choose file` on macOS, Windows Forms OpenFileDialog through PowerShell on Windows). It asks for the channel and the kind of sound (owner's choice), then reruns the analysis exactly as the command line does, so choices are kept and retimed as on any rerun. `tests/phase4/test_change_audio.py` (5 min clip with a separate file starting 3 s in): lists the file, syncs it at +3.000 s as room sound, keeps a yes, serves the new audio, switches back to the video's left channel, and refuses bad requests. All passed. The Open dialog itself and the page in a browser are untested until the owner tries them.
- **Instructions for non-coders (owner's request, 2026-12-22):** the owner chose a plain-language guide plus double-click files over a guide alone. This is not section 10's version: the tool is still Python, and Terminal windows still open, but nothing is typed. Added `Install`, `Find Drops` and `Make Drops File`, as `.command` files for Mac and `.bat` files for Windows, and `launcher.py` behind them. Find Drops opens the system's Open dialog for the video, analyses it (or reopens earlier results with their audio choice), serves the review page and opens the browser. Make Drops File reuses the last video and shows the `.drops` file in Finder or Explorer. `Install (Mac)` removes the download quarantine from the folder, so macOS's "Open Anyway" is needed only once; it also asks for Apple's command line tools when missing. `Install (Windows)` offers to install Python with winget, or opens python.org. `INSTALL.md` was rewritten: a direct ZIP link (no GitHub page or account), double-click steps, and the commands moved to a "For terminal users" section. `.gitattributes` keeps `.bat` files CRLF and `.command` files LF. `tests/phase4/test_install.py` now also runs `launcher.py find` and `launcher.py make`, and a Mac double-click file before installing; all passed. It also found that its file list split names on spaces, so the double-click files had been left out of the rehearsal; fixed. Developer files (`tests/`, `SPEC.md`, `HANDOFF-*.md`, `.gitignore`, `.gitattributes`) are marked `export-ignore`, so GitHub's Download ZIP leaves them out (owner, 2026-12-22). Checked with `git archive` of the working files, which GitHub's ZIP uses: they are left out, the `.command` files stay executable after macOS's own unzip (`ditto`), and the `.bat` files have CRLF. The repo is public and its ZIP link answers. Untested: macOS Gatekeeper's first-run block and Open Anyway, the real GitHub ZIP after publishing, and anything on Windows.
- **Folder layout (owner's choice, 2026-12-22):** so users can see what to double-click, the top level now holds only `Mac/` and `Windows/` (each with `1. Install`, `2. Find Drops`, `3. Make Drops File`), `Results/` (was `output/`, one folder per video), `Program/` (all code, `resolve/`, `evaluation/`, `requirements.txt`), and the guide, README, licence and credits files. `.venv` stays at the top level, so dev commands are now `.venv/bin/python Program/drop_finder.py` and so on. `tests/` stays at the top level, left out of the ZIP. Sections before this one name files by their old paths: read `make_drops.py` as `Program/make_drops.py`, `resolve/` as `Program/resolve/` and `output/` as `Results/`. `paths.py` has `ROOT` (the tool's folder) and `RESULTS`. One ZIP for both systems (owner's choice over separate Mac and Windows downloads through GitHub Releases), so pushing is the only publishing step. All tests pass after the move, and the owner's HeTheySet results open from `Results/`.
- **Owner's walkthrough, first round (2026-12-22, NiionMitis.mp4 from a fresh download of the pushed ZIP):** install worked, including macOS's Open Anyway; Find Drops found 72 drops (37 pre-marked yes). Feedback and changes:
  - *Terminal windows stayed open after "Press Return to close this window"* (Terminal keeps finished windows by default). The Mac double-click files now close their own window on Return through AppleScript (`close every window whose tty is` this one's). Tested: a window opened, ran and closed itself with no prompt. The review page's end message now says to press Control-C, since closing the window while the review page runs makes macOS ask about stopping Python.
  - *Change audio and Analyze were hard to find.* Change audio is now a bordered button, and the guide says Analyze is at the bottom right of its window.
  - *Camera moves (owner's request):* a keyframed turn that isn't a drop, never used to measure or train the detector. Stored in `drops.csv` as accept `move` (breakdown `move`). Added with **Add a camera move here** or **M**, drawn as blue dash-dot markers, removed with **Remove** (`/remove`, which deletes only camera moves; drops are marked no instead). It can have its own view. `make_drops.py` keyframes it like a drop. Evaluation reads only yes and no rows, so moves are ignored. Re-analysis keeps moves as they are, and a detected drop next to a move still appears. The server refuses to switch a move into a drop or back. `tests/phase4/test_moves.py`: all passed.
  - *Y and N mark the drop nearest the playhead (owner's request),* once anything has been played. Before that, the selected drop, as before. Camera moves are skipped.
  - *Guide:* new section "Changing a set you've already done" (reopen with Find Drops, change, Make Drops File, Load Drops again). Untested: Load Drops again on a clip trimmed after the effect was put on, so the guide says to check that the moves still land.
- **Second round (2026-12-23): the new review features didn't appear after updating.** Cause: reopening a set served its saved `review.html`, built by the old tool when the set was first analysed, and the owner had moved the Results folder into the new download as the guide says. Fix: `drop_finder.reopen()` rebuilds `review.html` from the current template every time a set is reopened (Find Drops and `--review`). It uses the saved audio choice and detector settings, and fills in breakdown and rises without adding rows, so `drops.csv` stays exactly as it was (about 2 s for a 2 h set). Checked on a copy of NiionMitis: new page, `drops.csv` byte-identical. `test_install.py` now covers it, and reads the review page's address from the launcher's output, since 8360 may already be taken by another open review page.
- **Review page restyle (owner's request, 2026-12-23):** grouped buttons that show their keys, a counts chip, a marker legend, a card-style table, and the long instruction paragraph replaced by a "How to use this page" panel in short sections (open by default; the page remembers if it is closed). **Space** plays and pauses; a focused button isn't also clicked. Checked by screenshots in WebKit (light and dark) with a test-only snapshot tool built with swiftc; Space to play and pause, and Terminal windows closing on Return, both confirmed by the owner on a fresh download (2026-12-23).
- **Dark-grey studio theme (owner's request, 2026-12-23):** the review page now looks like a music-production app's dark grey screen, as the owner asked for one like Ableton Live 12's: flat grey panels, a darker well behind the curves, small dense text, square-cornered flat buttons, orange for active and selected, blue for the bass curve. Always dark; it no longer follows the system's light mode. Only the styles changed. Checked by screenshot.
- **Walkthrough finished in Resolve (owner, 2026-12-23):** NiionMitis.drops loaded with Load Drops; the keyframes turned to the crowd and returned as expected, with no visible errors. The whole workflow on a new set (install, Find Drops, review, Make Drops File, Resolve) now works end to end.
- **Tidier download and code grouped by role (owner's request, 2026-12-23):** "reorganize so a user can easily find what to run, keeping every function." Owner's choices: tidy the current layout but keep `INSTALL.md`'s name, and group `Program/` by role.
  - *Top level:* `COPYING` and `CREDITS.md` moved into `Program/`; `LICENSE` stays at the top so GitHub still detects the licence. README links to `Program/CREDITS.md`. The top of the download is now `INSTALL.md`, `README.md`, `LICENSE`, `Mac/`, `Windows/`, `Program/` (and `Results/` once used).
  - *`4. Uninstall`* added to `Mac/` and `Windows/` (open item from the first handoff). It runs `install.py --uninstall` with the system Python (`/usr/bin/python3`, `py -3`), since it removes `.venv`; it still lists what it removes and asks y/N. Extra arguments pass through, which is how the test aims it at a test folder. INSTALL.md: four files in the table, and Uninstalling now says to double-click it (the command stays for terminal users).
  - *`Program/`:* the scripts that run stay at the top (`launcher.py`, `install.py`, `drop_finder.py`, `make_drops.py`, `paths.py`). `finder/` holds `audio.py`, `sync.py`, `detectors/`, `review_template.html` and two files split out of `drop_finder.py` (613 lines, now 271): `drops_csv.py` (reading and changing `drops.csv` and `effect.json`) and `review_server.py` (building `review.html` and serving it). `drops/` holds `keyframes.py` and `effect_setting.py`. `resolve/` and `evaluation/` are unchanged. `AudioChoices` stays in `drop_finder.py`, since Change audio reruns `analyze`; that keeps imports one way: `drop_finder` uses `finder/*`, `review_server` uses `drops_csv`. `make_drops.py` had its own copy of the `effect.json` and hold reader; it now uses `drops_csv`'s.
  - *Checked:* every test passes, with tests importing from the new places (`from finder import audio`, and so on). `test_install.py` now uninstalls through `Mac/4. Uninstall.command`; it passed with Apple's Python 3.9 and with Python 3.15 and PyAV (115 drops, as before). `evaluate.py` gives byte-identical output to the previous commit, and so do `make_drops.py`'s `.drops` and `keyframes.csv` for HeTheySet (on a scratch copy), with and without an `effect.json` hold and views. The test caught one break that a names check missed: `audio.py`'s import of `sync` inside a function; fixed. `4. Uninstall.bat` is untested (no Windows PC).
  - *Paths in earlier sections:* read `audio.py`, `sync.py`, `detectors/` and `review_template.html` as `Program/finder/...`, and `keyframes.py` and `effect_setting.py` as `Program/drops/...`. Functions such as `read_rows`, `set_accept` and `serve` that earlier sections place in `drop_finder.py` are now in `finder/drops_csv.py` and `finder/review_server.py`.
- **NiionMitis saved as test data (owner, 2026-12-23):** the owner's reviewed `drops.csv` from the walkthrough (`~/Downloads/Plugin-Project-main 3/Results/NiionMitis`) was added with `--add-to-evaluation` as `evaluation/sets/NiionMitis.csv` (line audio, track 1). It has 72 rows: 27 detected drops marked yes (16 long, 11 medium), 10 added by hand (missed), and 35 marked no (12 long, 10 medium, 13 short). `evaluate.py` over both sets, detector 1.1:

  | Set | Real drops found | False hits |
  |---|---|---|
  | HeTheySet | 71 of 85 (84%) | 44 |
  | NiionMitis | 25 of 37 (68%) | 35 |
  | Both, long | 58 of 122 (48%) | 19 of 77 (25%) |
  | Both, long + medium | 86 (70%) | 40 of 126 (32%) |
  | Both, all three searches | 96 (79%) | 79 of 175 (45%) |

  On NiionMitis the short search added no real drops and 13 false ones. Long drops were false 12 times out of 28, against 7 of 49 on HeTheySet, so the settings tuned on HeTheySet don't carry over well. Two of the 27 detected yes drops weren't matched on the rerun (25 found plus 10 added still leaves 2 missing); not yet looked into.
- **Experimental detector: beat and phrase measurements (owner's request, 2026-12-23).** The owner asked for a measurement of phrase alignment, as a separate experimental Drop Finder, so the detector can be worked on while the working one stays as it is.
  - *Built:* `Program/find_drops_experimental.py`, `Program/finder/detectors/bass_phrase.py` (registered beside `bass_rms`, which stays `DEFAULT`), `Program/finder/detectors/experimental.json` (names the experimental detector), `tests/experiments/test_bass_phrase.py`. Three modes: `VIDEO` analyses into `Results/<name>/experimental/`, seeded once from the working `drops.csv`, `settings.json` and `effect.json` and their audio choice, and writes `phrase.csv` (measurements for every row); `VIDEO --review` serves that folder on port 8361; `--report [--csv FILE]` measures every reviewed row of the evaluation sets. The experimental review page refuses Save as test data and offers no Change audio. `add_to_evaluation` now refuses results whose `settings.json` names a detector other than the default, and `drop_finder.py --add-to-evaluation` prints its errors without a traceback. `make_drops.py --out Results/<name>/experimental` works on experimental results. Nothing else in the working path changed.
  - *`bass_phrase` 0.2:* finds exactly `bass_rms`'s drops (checked: `evaluate.py --settings Program/finder/detectors/experimental.json` gives byte-identical output) and adds, per drop: tempo and pulse strength from the 12 s after it; on_beat (drop minus nearest beat); the tempo before the breakdown (12 s before the bass stops); breakdown length in beats, from the beat after the last kick to the drop, and its distance from a multiple of 16 and 32 beats; and agree (the grid before the breakdown carried to the drop, against the grid after). The grid is local, so tempo changes elsewhere in the set don't matter; breakdown length and agree are left blank when the two tempos differ by over 2%. Tempo is fitted by a Fourier match to sub-bass onsets over 95-190 BPM, with the tempo's double and quadruple counted as support.
  - *Synthetic test (all passed):* 128 BPM with 64- and 62-beat breakdowns, a drop half a beat off the earlier grid, a 124-128 BPM ramp, a new track at 140 BPM, and half-time kicks. Known limits shown by it: a tempo ramp just before the breakdown puts agree about 0.2 beat off, and half-time kicks make the breakdown 1 beat long.
  - *Grid on the reviewed sets:* version 0.1 used bass-band onsets and only the tempo itself. Its tempos after real drops ranged from 114 to 177 BPM (10th to 90th percentile), and the next 12 s agreed on the tempo for only 57% of them: the bassline's off-beat notes pull the estimate to the wrong multiple. Sub-bass onsets with double and quadruple support: tempo stable over the next 12 s for 92% of real drops, 10th to 90th percentile 130 to 143 BPM. Drops sit a median 21 ms before the beat, and 76% within 0.15 beat of that.
  - *Result (both sets, 98 real drops found, 79 false hits):* the measurements don't separate real drops from false ones.

    | | on the beat | grids agree | breakdown on 4 bars (within 1 beat) | on 8 bars |
    |---|---|---|---|---|
    | chance | 30% | 30% | 12% | 6% |
    | real drops | 71% of 98 | 61% of 56 | 16% of 56 | 11% of 56 |
    | false hits | 63% of 79 | 62% of 29 | 7% of 29 | 7% of 29 |
    | long search: real / false | 78% / 53% | 57% / 33% | 24% / 22% | 16% / 22% |

    False hits are on the beat almost as often as real drops (quick bass swaps and fills are on the beat too). Breakdown length counted from where the bass stops doesn't land on phrase boundaries: real drops' lengths modulo 16 beats are spread out, with a weak cluster at 15-0 (14 of 56, against about 19% by chance). Where the bass stops is evidently not where the musical breakdown starts (filter sweeps, bass fades, DJ EQ moves). False hits mostly follow short bass gaps (median 6 beats, against 18 for real drops), which the breakdown searches already capture. Breakdown length and agree could be measured for only 56 of 98 real drops, mainly because the tempos before and after differ by over 2% (often a wrong estimate inside a riser or breakdown, not a real change).
  - *Owner's decisions (2026-12-23):* try the build-up before the drop next. The experimental program ships in the ZIP, with a warning that it's experimental and being tweaked.
- **Experimental detector: build-up measurements, `bass_phrase` 0.3 (2026-12-23).**
  - *Built:* four measurements over the 8 s before each drop (ending 0.3 s before it), from three bands above the bass (150-600, 600-2000 and 2000-5500 Hz, read in a second pass over the analysis audio). **riser:** dB the high band climbs (straight-line fit). **lift:** octaves the centre of weight across the three bands climbs. **roll:** log2 of hits per second (a 3 dB rise in 10 ms in mid or high) in the last 2 s against the first 4 s. **gap:** dB the three bands together dip in the last second, against the window's 10th percentile. Still measurements only: the drops found are unchanged (checked with `evaluate.py`).
  - *Synthetic test:* flat sound gives all four near 0. A made-up build-up (high band +24 dB, low-mid -12 dB, hits four times as dense, 0.5 s of quiet) gives riser 18.4 dB, lift 0.58 octaves, roll 1.8, gap -45 dB. A first version of roll counted dB rises (dense hits undercounted, 0.68) and gap compared with the median (steady hits read as a -6 dB gap); both fixed before measuring real sets.
  - *Report:* `--report` now also prints, for each measurement, the medians for real drops and false hits, and how often a real drop's value is above a false hit's (50% is no help). Both sets, 98 real drops found against 79 false hits:

    | Measurement | Real (median) | False (median) | Real higher | HeTheySet | NiionMitis | Short search |
    |---|---|---|---|---|---|---|
    | gap | -2.65 dB | -0.60 dB | 29% (deeper in 71%) | 29% | 23% | 29% |
    | roll | 0.28 | -0.05 | 65% | 72% | 49% | 82% |
    | riser | 1.1 dB | 1.6 dB | 46% | 45% | 51% | 54% |
    | lift | 0.24 | 0.24 | 51% | 51% | 51% | 48% |
    | breakdown length (beats) | 17.9 | 6.2 | 69% | 77% | 59% | - |

    **The pause before the drop is the clearest cue so far,** consistent in both sets and in every search. Roll helps on HeTheySet only. Riser and lift don't help, possibly because the analysis audio stops at 6 kHz (12 kHz sampling), and noise sweeps reach higher. As a hard filter, the gap would cost too much: on the medium and short searches, keeping only drops with a gap of at least 1 dB keeps 27 of 40 real drops and 25 of 60 false hits. Better uses would be ranking, or deciding which drops start as yes; not decided.
  - *Shipping (owner):* `find_drops_experimental.py` ships. It prints a warning at every run ("experimental, being tweaked; for real work use 2. Find Drops"), its `--help` says the same, and its review pages carry an EXPERIMENTAL banner (added after the shared template builds the page; Save as test data hidden). INSTALL.md's terminal section lists its three commands under a warning. `tests/phase4/test_install.py` now runs it in the fresh install: passes with Apple's Python 3.9 and with Python 3.15 and PyAV.
  - *Owner's decision (2026-12-23):* the gap is held, not used yet. Once there are 4 to 5 reviewed sets, it's combined with roll and breakdown length in a small scorer, in the experimental detector. Still open: Whether to add bands above 6 kHz, which needs a higher analysis sample rate (more cache space, and a change to the shared audio step).
- **Tests use a temporary cache (owner, 2026-12-23):** tests had been adding test clips, synced files and compiled helpers to the user's real cache (about 280 MB here, never reused, since each test clip gets a new modification time). `tests/temp_cache.py` now gives each test run its own temporary `DROP_FINDER_CACHE`, deleted at the end, unless one is already set. The real cache was cleared of those leftovers, keeping HeTheySet and NiionMitis. All affected tests pass and add nothing to the real cache; `test_sync.py` now takes about 43 s, since it reads HeTheySet's audio afresh.
- **Cache clean-up (owner, 2026-12-23):** the cache only grew (about 0.5 GB per 2-hour set). Owner's choice: automatic clean-up with test sets kept and a 5 GB limit for other sets, plus `install.py --clear-cache [--all]`. Files are grouped by source file (all of one video's or audio file's files go together); recency is the newest file time in a group, and Find Drops marks the set it opens as used, since macOS doesn't reliably record reads. Recency decides, not size: once the next older set doesn't fit, it and every older one go. A test set whose video is missing is still kept, by name. Files that aren't cache files are left alone. `audio._stat_key` now comes from `cache.stat_key` (one definition). `tests/phase4/test_cache.py` (sparse files, so no disk space) passes, as does `install.py --clear-cache` run as a user would; all other tests and the install rehearsal pass. On this Mac, HeTheySet and NiionMitis are both recognised as test sets, so nothing would be removed. Also removed by hand: an older HeTheySet analysis copy (168 MB) from before a timing fix.
- **Guide, step 3 reworded (owner, 2026-12-23):** the owner read Change audio's **Analyze** as the way to confirm a finished review, since it came just before "When you've finished". Step 3 now says choices save themselves and there's no confirm button, gives the finishing steps first (close the page, Control-C, go to step 4), and puts Change audio after them under "Only if you want to use other audio", noting that Analyze adds any new drops for review.
- **Review page: "Your choices save automatically" (owner, 2026-12-23):** a note under "Audio analyzed" says choices save as they're made, there's nothing to confirm, and what to do when finished (close the page, Control-C, 3. Make Drops File). Shown only when the page is served; opened as a file, it doesn't save by itself, and the help panel's last line says so. Script syntax-checked; page tests pass; checked by screenshot on a scratch copy. Existing sets get it when reopened, since `reopen()` rebuilds the page.
- **Documentation for LLM agents (owner, 2026-12-23):** `llm-docs/` holds dense reference docs for AI coding agents, checked against the code at `29e49d3`: `README.md` (scope, status, reading order), `llms.txt` (one-line map of every file), and `01-overview` to `08-development` (workflow and glossary; modules and call flows; every data format; detection, evaluation and the experimental detector; audio and cache; the review page; the Resolve effect; commands, tests, rules, gotchas). Left out of the ZIP (`export-ignore`), like SPEC and the handoffs. Where they disagree, the code and then SPEC win; update them when changing what they describe.
- **Review page stops by itself when closed (owner, 2026-12-23):** the review server used to run until Control-C. Now each served page says hello (`POST /hello` → a secret id), checks in every 30 s (`/alive`, and when it becomes visible again), and says bye on `pagehide` (`navigator.sendBeacon('bye', id)`, text/plain, so the id is what proves it's our page). Once a page has opened and none is left, the server stops after `PAGE_GRACE` = 5 s (a reload, including Change audio's, says bye then hello within milliseconds). A page silent for `PAGE_TIMEOUT` = 10 min counts as closed (browser quit or crashed); Chrome slows timers in background tabs to about once a minute, so the timeout is kept long. If no page ever opens, it runs until Control-C as before. A save being written finishes before it returns. `serve` returns True when it stopped this way. Wording updated in the launcher, the page's save note and INSTALL.md (step 3 and "Changing a set": close the page, then press Return). Tested by `tests/phase4/test_auto_stop.py` (protocol, reload, two tabs, timeout, refused wrong id/Host/content type, a save just before closing, and a real WebKit page via `tests/phase4/tools/close_page.swift`: bye 0.2 s after leaving, reload keeps it up); test_moves, test_review_views, test_change_audio and test_install still pass. Not yet tried in Chrome, Firefox or on Windows.
- **Download contents kept (owner, 2026-12-23):** a review of the shipped files found only `Program/evaluation/evaluate.py`, `sets.json` and `sets/*.csv` unnecessary for users (the cache clean-up and Save as test data cope without `sets.json`, though it shows the owner's `~/Desktop/...` paths). The owner chose to keep shipping them as they are.
- **Checkpoint (open):** install on a Mac that has never had the tool. The owner hasn't decided which Mac or account yet, and has no Windows PC for now. The owner has no Mac without the tool for now and will do that later. The walkthrough on a new set that came first is done (above).

## 10. After all phases: ideas to act on later

Not scheduled. Revisit once phases 0 to 4 are done. Nothing here is decided.

**A version for people who aren't coders**

- Goal: no Terminal, no command-line options and no Python to install; it installs and works like a Resolve plugin such as KartaVR, not as a standalone app. Set aside on 2026-12-21 as too much work for now.
- Likely approach: the Drop Finder becomes a web page shipped in the plugin folder, with audio reading, the edit-list correction, detection, sync and the review screen in JavaScript. The effect, a Fuse, then picks up the accepted drops. Python stays as the reference detector for `evaluate.py`, with a test that both find the same drops.
- Unknowns to test first: whether Safari and Chrome can read the audio straight from a 30 GB video (if not, the user exports the audio from Resolve first); whether a Fuse in free Resolve can read a file or open a page; and whether the effect can take drop times from a file or needs them written in as keyframes.
- Other routes considered: everything inside Resolve (a Fuse button reads exported audio; depends on file access, and there's no proper review screen), or a bundled Python helper (blocked by macOS unless signed and notarized, which needs an Apple Developer account, and about 60 MB larger).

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
- Windows is supported as well as macOS, from version 1 (owner, 2026-12-22). Not yet tested on Windows.
- The plugin will be shared for free, not sold. Licence: LGPL 3.0. Confirmed by the owner on 2026-12-22: no Reframe360 code is used (our kernel was written from scratch and checked against KartaVR's), but Stefan Sietzen, David Kohen and Andrew Hazelden are credited as an acknowledgement.

- **Working version (owner, 2026-12-23):** the plugin as committed on 2026-12-23 is the working version of the whole system: install, Find Drops, review, Make Drops File, Load Drops and the DropReframer effect. From here on, work is limited to improvements and experimental ideas for the drop detector, and UI/UX adjustments. Detector ideas go in the experimental detector first (`find_drops_experimental.py`); the working path changes only when the owner decides.

**Open**

1. Confirm the camera model, and whether 5.7K or 8K 360 recording is practical for full sets.
2. Whether to tune the detector automatically or train a scorer from reviews, whether to collect other users' reviewed sets, and whether to use the owner's own music files as data: see section 10, after all phases.
