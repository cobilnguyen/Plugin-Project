# 360 Drop Reframer: spec

Draft 4, 2026-12-21. Target: DaVinci Resolve 21.2 (free edition), macOS, Apple Silicon.

## 1. Goal

Turn a 360 video of a DJ set into a normal flat video whose camera moves to a new angle on each drop.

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
| Views A to H | Each stores yaw, pitch and roll, plus two fields of view: one for horizontal video, one for vertical |
| Edit View | Shows one view full-time while you adjust it |
| Sequence | Order of angles, for example `A,B,A,C` (repeats) |
| Position | **The keyframed control.** 1 = first angle in the sequence, 2 = second, and so on. 1.5 = halfway through a move |
| Projection | Flat, with optional tiny planet |
| Output size | Matches the timeline by default, and picks the horizontal or vertical field of view from its shape; can be set by hand |

The effect works with any source resolution and frame rate, with nothing to set.

Only Position is keyframed, which means:

- Changing view B updates every move to or from B. No new analysis is needed.
- Sliding a pair of keyframes retimes that move.

**Motion rules**

- Moves take the shortest way round: 170° to -170° turns 20°, not 340°.
- Rotation is interpolated as a whole (quaternions), so diagonal moves stay smooth.
- No visible seam or gap where the left and right edges of the 360 image meet. KartaVR's effect leaves a 40° gap when its output shape (16:9) differs from the source shape (2:1). Ours must read the source by its own size, never the output's, and is tested with 2:1 video going to both 16:9 and 9:16.

## 5. Drop Finder

**Input:** the 360 video, plus a mixer recording when there is one (WAV, MP3 or M4A).

- **Mixer recording (usual case):** drops are found in the mixer audio. The program lines it up with the video automatically by matching it against the camera's audio. It keeps checking the match through the set, because two devices can drift apart over time. `--offset` overrides the automatic result.
- **Camera audio only (fallback):** loud venues and automatic gain can flatten the difference between quiet and loud bass. This mode therefore also compares bass with the rest of the sound, and uses looser limits. Expect more mistakes, so review matters more.

**Frame rate:** keyframes are stored by frame number, so the program reads the frame rate from the video file. You only enter it (`--fps`) if the timeline runs at a different rate from the clip.

**Set length:** there is no limit. Sets usually run 1 to 2 hours, but timing must be as accurate at the end of any set as at the start:

- Audio is read in small pieces, so memory use doesn't grow with length.
- Each keyframe is calculated directly from the drop's time and the exact frame rate (for example 30000/1001, not 29.97), so rounding errors can't add up.
- Mixer sync is checked at regular points through the whole set, and drift is corrected between them.

**What counts as a drop:** a stretch with little bass, followed by a fast rise to strong bass that lasts.

**Method**

1. Convert to mono and isolate 30 to 150 Hz (kick and sub-bass).
2. Measure bass level every 10 ms, smoothed over about 400 ms.
3. Compare it with the typical loud level of the surrounding minutes, so quiet and loud parts of a set are treated alike.
4. Mark a drop when all the conditions below are met.
5. Place the drop on the first strong bass hit, not on the smoothed curve.

| Setting | Starting value |
|---|---|
| "Little bass" level | 12 dB or more below typical |
| Minimum quiet time | 6 s (ignores blips under 0.5 s) |
| "Lots of bass" level | within 4 dB of typical |
| Maximum rise time | 1 s |
| Bass must last | 4 s |
| Minimum gap between moves | 20 s |

These are starting guesses, to be tuned on real sets.

**Likely false hits:** quick bass swaps between tracks (handled by minimum quiet time), and a track starting after silence (listed, for you to accept or reject).

**Review:** the program writes `drops.csv` with time, confidence and a yes/no column, plus a page showing the bass curve with drops marked. Edit the file, then generate keyframes.

**Keyframes for each accepted drop**

- Position holds at N until the move starts, then reaches N+1 at the end.
- **The move finishes exactly on the drop.** By default it starts 0.5 s before, with ease in/out.
- `--duration` changes the length of the move and still finishes on the drop. `--duration 0` makes a hard cut on the drop.

## 6. Workflow

1. Export the 360 video as equirectangular MP4 or MOV.
2. Run the Drop Finder on the video, plus the mixer recording if you have one, and review `drops.csv`.
3. Generate the effect. It is saved to Resolve's effects folder; restart Resolve if it doesn't appear.
4. Put the **uncut** clip on the timeline and drag the effect onto it.
5. Set views A to H and the sequence, then play it back.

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
- **Formats:** the same node gives correct 16:9 and 9:16 results without new keyframes.
- **Detection:** on at least three real sets with drops marked by hand, finds 85% of drops with at most 1 in 5 false using mixer audio. For camera audio, the first target is 70% found with at most 1 in 3 false, checked in phase 1 against the owner's drop times and revised from there.
- **Sync:** mixer and camera audio line up within 1 frame at every point checked, whatever the set's length.
- **Timing:** detected drops are within 50 ms of the marked ones.
- **Moves:** keyframes land within 1 frame of the intended time anywhere in a clip of any length, including at 29.97 fps. Tested on real sets and on a generated 12-hour audio file with drops at known times.
- **Speed:** analysis takes under 2 minutes per hour of audio, at any length. Our effect should play a 4320x2160, 24 fps clip at full speed on an M1, as KartaVR's does in phase 0.

## 9. Build phases and checkpoints

Work stops at every checkpoint. The next phase starts only after the owner has reviewed the work, published it to GitHub, and said to continue.

| Phase | What gets built | Checkpoint: what to review |
|---|---|---|
| **0. Risk tests** | Keyframed test node and checklist in `tests/phase0/`, run on a real 360 set | Results of the five tests in Resolve |
| **1. Drop Finder** | Bass analysis, `drops.csv`, review page. Built and tuned first on camera audio (`HeTheySet.mp4`) | Detected drops against drops you hear in a real set |
| **2. Mixer audio** | Lining up a mixer recording with the camera audio, and tuning detection for it. Needs a set with both | Sync at several points through a full set |
| **3. Reframe Fuse** | Views A to H, sequence, position, 16:9 and 9:16, as an Edit page effect | Picture quality and movement in Resolve |
| **4. Keyframes** | Turning `drops.csv` into an effect to drag onto the clip | A full edit: moves land on the drops in both formats |
| **5. Sharing** | Installer, install guide, licence and credits | Install on a Mac that has never had the tool |

**Phase 0 results (2026-12-21, Resolve 21.2 on an M1)**

1. KartaVR's GPU Fuse runs.
2. Keyframes survive, both in a pasted node and in an Edit page effect. We use the effect.
3. 4320x2160 video reaches the Fusion page at full size. Larger sizes are untested.
4. The trimmed clip test passed.
5. Playback is about 24 fps on a 24 fps clip.

Forcing a 16:9 output in KartaVR's effect splits the picture behind the camera. Leaving its Auto Resolution on fixes that, but gives a 2:1 picture with black bars, so our own effect must produce 16:9 and 9:16 itself.

## 10. Decisions and open questions

**Decided**

- Main camera: Insta360 (X4, to be confirmed), usually recorded in 4K at 24 fps. The plugin is not tied to any resolution or frame rate.
- Mixer audio is the main source, with camera audio as the fallback.
- Moves finish on the drop.
- Final videos are both horizontal (YouTube) and vertical (Instagram), from one set of keyframes.
- The plugin will be shared for free, not sold. Licence: LGPL 3.0, crediting Stefan Sietzen, David Kohen and Andrew Hazelden if their Reframe360 code is used.

**Open**

1. Confirm the camera model, and whether 5.7K or 8K 360 recording is practical for full sets.
2. Is Windows support wanted after version 1, now that others will use it?
