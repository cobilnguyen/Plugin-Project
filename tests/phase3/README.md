# Phase 3, step 1: probe (about 5 minutes)

Before the real effect is built, this answers three questions about Edit page effects:

1. Does the source reach the effect at full size (4320x2160), or already scaled to the timeline?
2. Does the comp's frame format follow the timeline (1920x1080, and 1080x1920 for vertical)?
3. When the effect's output is a different size from the source, how does Resolve fit it into the timeline?

## Setup

1. Quit Resolve, then run `tests/phase3/install_dev.sh tests/phase3/probe/*` from the project folder.
2. Open Resolve. Make two timelines with the untrimmed `HeTheySet.mp4`: one **1920x1080** and one **1080x1920** (Timeline > Timeline Settings, untick "Use Project Settings").
3. On the Edit page, drag **DropReframer Probe** (Effects, search "Probe") onto the clip in each timeline.
4. Open **Workspace > Console**. Each change prints a `[DropReframerProbe]` line. The same text is shown in the effect's **Info** box in the Inspector, if Resolve allows it.

The picture is the 360 image stretched to the output size, with a **red border**, a **white circle** and a **yellow cross** in the centre.

## On each timeline

Click each **Output Size** button in turn: Source, Comp Format, 1920x1080, 1080x1920. For each one, note:

- the Info or Console line (Source, Comp format, Output);
- whether all four red edges are visible (if not, the output is cropped);
- whether the circle is round (if not, the output is squeezed);
- whether there are black bars, and where.

A phone photo of the viewer for each button is enough instead of notes.

| Timeline | Button | Info line | Red border all round? | Circle round? | Bars? |
|---|---|---|---|---|---|
| 1920x1080 | Source | | | | |
| 1920x1080 | Comp Format | | | | |
| 1920x1080 | 1920x1080 | | | | |
| 1920x1080 | 1080x1920 | | | | |
| 1080x1920 | Source | | | | |
| 1080x1920 | Comp Format | | | | |
| 1080x1920 | 1920x1080 | | | | |
| 1080x1920 | 1080x1920 | | | | |

**If the effect isn't listed, or shows an error or a black picture:** copy the Console text.

## What we hope to see

- Source: 4320x2160.
- Comp format matches each timeline, so the effect can size itself with no setting.
- With Comp Format chosen: a round circle and the red border on all four sides, in both timelines.

**Result (2026-12-22):** on the Edit page the effect receives the clip already scaled to the timeline: Source 1920x1080, Comp format 1920x1080 at 24 fps. The 1080x1920 timeline gave no separate reading.

# Phase 3, step 2: the same probe on the Fusion page (not needed: the owner keeps the Edit page workflow, 2026-12-22)

Phase 0 found that MediaIn on the Fusion page carries the full 4320x2160. This step checks that our Fuse gets that size there, and how Resolve fits its output into each timeline.

1. Make the vertical timeline with **File > New Timeline**, not the media pool's "Create New Timeline Using Selected Clips" (that one uses the project's 1920x1080 and already adds the clip). Untick **Use Project Settings**, and on the **Format** tab set **1080x1920**. Drag the untrimmed clip in once. Check the viewer is tall before going on.
2. On each timeline (1920x1080 and 1080x1920), with no effects on the clip on the Edit page:
   1. Open the **Fusion** page.
   2. Click the line between MediaIn1 and MediaOut1, press `Shift+Space`, search **DropReframerProbe** and add it, so the graph reads MediaIn1 → DropReframerProbe1 → MediaOut1.
   3. Select the probe and click each **Output Size** button in turn.
   4. Go back to the **Edit** page each time and look at the timeline viewer: red border on all four sides? Circle round? Black bars?
3. Copy the Console lines, and note or photograph what the Edit page viewer shows for each button.

**Results (2026-12-22, Edit page):** on a 1080x1920 timeline the source and comp format are both 1080x1920. On both timelines, Resolve stretches the effect's output to fill the frame: an output of the timeline's shape is clean, and any other shape comes out squashed.

# Phase 3, step 3: UHD timeline with Stretch, and vertical as a squeezed frame (about 15 minutes)

The probe has a new **Squeezed 9:16** button, so reinstall it first: quit Resolve, then run `tests/phase3/install_dev.sh tests/phase3/probe/*`.

## A. Horizontal: 3840x2160 with Stretch

1. **File > New Timeline**, untick **Use Project Settings**. On the **Format** tab set **3840x2160**, and under **Image Scaling** set **Mismatched resolution files** to **Stretch frame to all corners**.
2. Drag the untrimmed clip in once, then drag **DropReframer Probe** onto it on the Edit page.
3. Click **Source**. Record the Console line, and check that the 360 picture fills the frame with no black bars.

## B. Vertical: the same timeline, rendered to 1080x1920

1. On the same timeline, click **Squeezed 9:16**. The circle should look like a wide, flat oval in the viewer. That's expected.
2. On the **Deliver** page, choose **Custom**, set the resolution to **1080x1920**, and render about 5 seconds (set In and Out points).
3. Look for a setting that controls how the timeline is fitted to a different render size (in the render settings, or in **Project Settings > Image Scaling > Output Scaling**). Set it to **Stretch frame to all corners** if it exists, and note where it was.
4. Open the rendered file. **Pass:** it's 1080x1920, the circle is round, and the red border is on all four sides.

**Record:** the Console line from A; bars or not in A; where the fitting setting was in B, and what the rendered file looked like.

**Result (2026-12-22):** A passed: Source 3840x2160, Comp format 3840x2160. B failed, and isn't needed: vertical video is made by cropping 9:16 out of the horizontal picture.

# Phase 3, step 4: first look at the DropReframer effect (about 15 minutes)

1. Quit Resolve, then run `tests/phase3/install_dev.sh resolve/DropReframer.fuse resolve/DropReframer.setting`.
2. Open the 3840x2160 timeline with **Stretch frame to all corners** from step 3, and remove the probe from the clip.
3. Drag **DropReframer** (Effects, search "DropReframer") onto the clip.

Check, and note anything that's wrong or awkward:

- **The picture:** a flat view of the front of the 360 image, the right way up. Put KartaVR's effect on a second copy of the clip with the same values (Field Of View 1, everything else 0) and compare: it should be the same picture, with no gap or seam.
- **The Inspector:** Edit View, Position, Home View, Drop Views, Turn Direction, then View A to H (Field Of View, Pitch, Yaw, Roll each), then the projection and image controls. Are they all there, and in groups?
- **Views:** set Edit View to B: the picture shows behind the camera (B starts at Yaw 180). Change B's Yaw and Field Of View. Set Edit View to Off.
- **Moves:** drag Position slowly from 1 to 3: the camera turns to B and back, eased at both ends. Try Turn Direction Left and Right. Give View B a Pitch of -20 and check the horizon stays level during the move.
- **Speed:** play the clip; read the frame rate shown in the viewer.
- **Vertical:** put it on the 1080x1920 timeline: it should fill the frame with the same view, nothing squashed.

If it doesn't appear, shows an error or a black picture, copy the Console text (Workspace > Console).

**Result (2026-12-22):** the effect works: unwarping, Use View, smooth moves and the vertical timeline. Automatic Edit View worked on the second try, from the drawing code. The full edit with **DropReframer HeTheySet** passed the checkpoint: moves land on the drops.

# Phase 3, step 5: can a button load drops? (about 5 minutes)

So that one DropReframer effect serves every set, a **Load Drops** button would read the set's file and put the Position keyframes on the clip. This probe checks whether free Resolve allows that from the Edit page.

1. Quit Resolve, then run `tests/phase3/install_dev.sh tests/phase3/load_probe/DropLoadProbe.fuse tests/phase3/load_probe/DropLoadProbe.setting`.
2. Open Resolve. On any timeline, drag **DropLoadProbe** (Effects, search "DropLoadProbe") onto a clip. Put the playhead at the clip's start.
3. Drop File already points at `tests/phase3/load_probe/test_drops.txt`. Click **Load Drops**.
4. Open **Workspace > Console**, and copy the `[DropLoadProbe]` line, or the text in the **Status** box.
5. Step through the first 2 seconds of the clip: the picture should turn orange towards 1 s (frame 24 at 24 fps) and back by 2 s. Position should show keyframes in the Inspector.

**Record:** the Status or Console text, whether the picture changes, and whether Position has keyframes. Also try **Browse** on Drop File and pick the same file, to check the file picker opens.

**Result, first try (2026-12-22):** `file:` blank, `io: not available`, `bmd.readfile: not available`, so nothing was set. A button script in free Resolve can't read files. The blank file path suggests the button is given the group round the Fuse, not the Fuse itself.

**Probe 2:** reinstall as in step 1, and replace the effect on the clip. It finds the Fuse inside the group, and reads a **Drop Data** box (filled in with `0 1; 24 2; 48 1`, as if pasted) instead of a file. Then it sets the keyframes from it. On the first frame drawn, it also prints whether the drawing code has file access. Click **Load Drops**, then send both `[DropLoadProbe]` lines from the Console, and say whether the picture turns orange around 1 s and Position has keyframes.

**Result, probe 2 (2026-12-22):** the button is given the group (`GroupOperator`) and finds the Fuse; it has no file access, but it read the pasted text and set all 3 keyframes. The drawing code has file access. The picture turned orange around 1 s, and Browse opens a file picker.

# Phase 3, step 6: Load Drops in DropReframer (about 10 minutes)

1. Quit Resolve, then run `tests/phase3/install_dev.sh resolve/DropReframer.fuse resolve/DropReframer.setting`.
2. Open the 3840x2160 Stretch timeline, remove the old effect from the clip, and drag **DropReframer** onto the untrimmed clip.
3. At the top of the Inspector, click **Browse** next to Drop File and choose `output/HeTheySet/HeTheySet.drops`. Move the playhead once, so the effect reads the file.
4. Click **Load Drops**. Status should read "Loaded 340 keyframes for HeTheySet."
5. Check that Position has keyframes and that moves land on the drops, as in the full edit. Check also that keyframes still move when dragged.
6. Click Load Drops a second time: the keyframes should be replaced, not doubled.

If Status shows anything else, copy it, along with any `[DropReframer]` lines from the Console.
