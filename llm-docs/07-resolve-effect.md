# The Resolve effect: DropReframer

**Scope:** changes to the effect's behaviour are outside the current scope (detector and UI/UX
only). Ask the owner first. Resolve can't be driven from here: anything that needs checking in
Resolve must be handed to the owner as steps, and Resolve's folders must not be changed while it
runs (`pgrep -x Resolve`).

## Files and install

- `Program/resolve/DropReframer.fuse`: the Fuse (Lua for controls and logic, plus a DCTL GPU
  kernel for the unwarp). Registered as `Fuse.DropReframer`, category DropReframer.
- `Program/resolve/DropReframer.setting`: wraps the Fuse so it appears under **Effects** in the
  Edit page Effects panel.
- `install.py` copies them into Resolve's Fusion folder:
  - Mac: `~/Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/`
  - Windows: `%APPDATA%\Blackmagic Design\DaVinci Resolve\Support\Fusion\` (not yet verified on a PC)
  - `Fuses/DropReframer/DropReframer.fuse` and `Templates/Edit/Effects/DropReframer/DropReframer.setting`.
- The owner's Mac also has `DropReframer HeTheySet.setting` (a reference effect with baked
  keyframes). Never remove or ship it.

## Controls (Inspector order; `drops/effect_setting.py` `CONTROLS` must match, a test checks)

`DropFile`, `LoadDrops` (button), `Status`, `EditView`, `Position`, `HomeView`, `DropViews`,
`VisitViews`, `TurnDirection`, then per view A-H: (`UseViewC`..`UseViewH` for C-H) and
`<L>FieldOfView`, `<L>Pitch`, `<L>Yaw`, `<L>Roll`; then `RectilinearProjection`, `TinyPlanet`,
`AutoResolution`, `Width`, `Height`, `OutputSTMap`, `Edges`. Hidden: `DropData`. Starting value
that differs from the Fuse default: `BYaw` 180 (View B looks behind the camera, so moves are
visible before aiming).

| Control | Meaning |
|---|---|
| View A / B | DJ (home) / crowd (default drop view) |
| Views C-H | Optional; ticking Use View shows their controls. Off views are skipped |
| Field Of View, Pitch, Yaw, Roll | Same names, ranges, defaults and sign conventions as KartaVR's Reframe360 Ultra (FOV 1 = 90° across the output width) |
| Edit View | Off or A-H: shows one view full-time with an orange frame. Changing a view's sliders switches Edit View to it (detected in the drawing code, `DR_changedView`); moving Position by hand switches it Off |
| Home View | Where the camera returns (A) |
| Drop Views | `B`, or `B,C,D` to take turns |
| Visit Views | Per-visit view from `drops.csv`'s view column (`C,,D`); blank = Drop Views |
| Position | The only keyframed control. Odd = home, even 2n = visit n's view, 1.5 = halfway |
| Turn Direction | Shortest (default), Left, Right; the return goes back the same way |
| Projection, Image | KartaVR's projection sliders and image options |

## Motion rules (tested by `tests/phase3/test_motion.lua` against the Fuse itself)

- Keyframes are linear; easing is applied in the Fuse to Position's fraction, so sliding a
  keyframe keeps its easing.
- Shortest way round (170° → -170° turns 20°). Within 5° of opposite, Shortest always turns
  right. Left/Right force direction.
- Yaw, pitch, roll move together smoothly; horizon stays level if both views are level.
- No seam where the 360 image's edges meet: the source is read by its own size, never the
  output's (KartaVR leaves a 40° gap when output and source shapes differ).

## Load Drops (how keyframes get in)

Free Resolve constraints found in phase 3: a button's script has **no file access** (`io` and
`bmd.readfile` missing), but the Fuse's drawing code (`Process`) has both. So:

1. The user chooses the `.drops` file under Drop File and moves the playhead once: `Process`
   reads the file (through `MapPath`) into the hidden `DropData` text control.
2. The Load Drops button script (`DR_LoadScript`) finds the Fuse (on the Edit page it's given
   the group round it; falls back to `comp:FindTool("DropReframer1")`), parses `DropData`, and
   in one undo step ("Load Drops"):
   - builds the whole Position curve with `comp:BezierSpline`, `SetKeyFrames(keys, true)` with
     linear segments, and connects it to Position. Handles are given **as offsets** from the
     keyframe (how a script must give them); positions are tried as a fallback; one-by-one
     `AddModifier` + `Position[frame] = value` is the last resort (it leaves an extra keyframe
     and smooth handles that overshoot, which made the camera drift during holds).
   - checks playback: mid-move must read halfway (e.g. 1.5), mid-hold exactly the hold value
     (e.g. 2). Status reports the method and this check, e.g. "Loaded 340 keyframes for
     HeTheySet (handles as offsets). Tried handles as offsets: mid-move 1.5000, mid-hold 2.0000."
   - deletes the previous curve, sets Visit Views and ticks the Use View boxes listed in `views`.
3. Reloading replaces keyframes (never doubles them). Views aimed on the clip are kept.

Tested outside Resolve by `tests/phase3/test_load_drops.lua` (runs the button script against
stubs). `comp:Paste` of a curve doesn't work from a button (returns false).

## Lua and kernel constraints

- Resolve runs **LuaJIT (Lua 5.1)**: no 5.2+ features (`goto`, integer division `//`, bitwise
  operators, `utf8`, `table.unpack` without fallback). Syntax-check with
  `/opt/homebrew/bin/luac -p Program/resolve/DropReframer.fuse` (Lua 5.5 at that path, not on PATH;
  it accepts 5.5 syntax, so also avoid newer features by inspection).
- The kernel is compiled by Resolve as Metal on Mac (CUDA/OpenCL on Windows, untested). Don't
  use Metal type names as variables (a variable named `half` gave a black picture). Check with
  `tests/phase3/test_metal.py` (compiles each kernel as Metal) and `tests/phase3/test_kernel.py`
  (compares every pixel with KartaVR's kernel compiled as C++; worst 0.009 source px).
- Only Fusion's portable kernel macros and math are used.

## User-side notes

- The effect goes on the **whole, uncut** clip: keyframes count from the clip's first frame.
  Trim afterwards. (Load Drops again on a clip trimmed after the effect was put on is untested.)
- Timeline needs "Stretch frame to all corners" for mismatched resolution; the effect reads the
  whole frame as 360×180°, horizontal or vertical timeline alike. Vertical video is made by
  cropping 9:16 from the horizontal result.
- Keyframes may not appear in every Resolve keyframe view (the owner asked about the Edit page
  timeline's keyframe track, then resolved it themselves; the cause wasn't recorded).
