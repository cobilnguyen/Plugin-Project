# Phase 0: does it work in free Resolve?

About 10 minutes, using a real stitched 360 video. Write the result next to each test.

## Setup

1. Quit and reopen DaVinci Resolve, so it finds the new Fuse.
2. Make a new project. In **File > Project Settings > Master Settings**, set the timeline to **1920x1080** and **24** fps (not 23.976). Do this first, because the frame rate locks once a timeline exists.
3. Import `HeTheySet.mp4` (4320x2160) and put it on a new timeline, untrimmed. If Resolve offers to change the frame rate, choose **Don't Change**.
4. Put the playhead on the first frame of the clip and open the **Fusion** page.

## Test 1: the reframing effect runs

1. Click an empty part of the node area, press `Shift+Space`, and search for `kvrReframe360Ultra`.
2. Add it, connect MediaIn1 to it, select it and press `2` to view it.

**Pass:** the effect is listed and shows a warped picture, not an error.
**Result:** Pass. The effect runs in Resolve 21 (screenshot, 2026-12-21).

Delete this node before the next test.

## Test 2: pasted keyframes survive

1. In the VS Code terminal, run `pbcopy < tests/phase0/keyframe_test.setting`. This copies the node and prints nothing.
2. In Fusion, click an empty part of the node area and paste (`Cmd+V`). A node called **DropTest** should appear.
3. Connect MediaIn1 to DropTest, and DropTest to MediaOut1.
4. Select DropTest, press `2`, and step through the frames below. Count from the clip's first frame. If Fusion's ruler doesn't start at 0, note its first number.

| Frame | Yaw in the Inspector | View |
|---|---|---|
| 0 to 24 | 0 | Front of the 360 image |
| 24 to 36 | 0 to 90 | Turning right |
| 36 to 60 | 90 | Right side |
| 60 to 72 | 90 to 180 | Turning right |
| 72 to 96 | 180 | Behind |
| 96 to 108 | 180 to 270 | Turning right |
| 108 onward | 270 | Left side |

**Pass:** the view turns right on those frames, the picture is the right way up, and Yaw has keyframes in the Inspector.
**If nothing appears when you paste:** note any message, and stop here.
**Result:** Keyframes pass: Yaw reads 180 at frame 93, and the ruler starts at 0. The pasted node showed an empty gap about 40 degrees wide behind the camera. See the note under test 2b.

## Test 2b: the same thing as an Edit page effect

1. Restart Resolve. On the Edit page, put a **fresh, untrimmed copy** of the clip on a new 24 fps, 1920x1080 timeline.
2. Open **Effects** and search for `DropTest`. Drag **DropTest Reframe360** (listed with KartaVR's effects) onto the clip.
3. Go to 0, 40, 80 and 115 frames from the start of the clip.

**Pass:** front, right, behind, left, with no gap behind the camera at frame 80, and Yaw has keyframes in the Inspector.
**Result:** Pass (reported 2026-12-21). Keyframes work. The gap was absent at first, then came back.

**About the gap:** with KartaVR's effect forced to 1920x1080, the picture is squeezed sideways by exactly 2 / (16/9) = 1.125, which leaves 40 degrees empty behind the camera. Measured by matching a screenshot to the original frame (98.7% match). Confirmed in Resolve: with Auto Resolution on (DropTest Reframe360), the gap is gone.

## Test 3: footage above 4K keeps full size

Select MediaIn1, press `1`, and read the size above the viewer.

**Pass:** 4320x2160. A smaller number means the free version reduces it.
**Result:** Pass (reported 2026-12-21).

## Test 4: trimmed clips

On the Edit page, trim exactly 1 second (24 frames) off the start of the clip, then return to Fusion.

The manual says Fusion's ruler covers the whole source clip, with yellow lines marking the part in use. So we expect the start of the clip to move to frame 24, and the first turn to still end on 36.

**Record:** the frame number at the first yellow line, and the frame where the first turn ends. Different numbers aren't a failure; they tell us how to number keyframes.
**Result:** Pass (reported 2026-12-21).

## Test 5: speed

Play the clip in Fusion with DropTest viewed, and read the fps at the bottom left.

**Result:** Pass. About 24 fps, which is full speed for this clip (reported 2026-12-21, not measured precisely).

## For phase 1: drop times

List 5 to 10 moments in the set where the camera should land on a new angle, to the nearest second. Pick a mix of obvious and subtle drops, spread across the set.

-
