# 360 Drop Reframer: download, install and use

360 Drop Reframer turns a 360 video of a DJ set into a normal flat video. The camera stays on
the DJ, turns to the crowd on each drop, then comes back.

It has two parts, and this guide sets up both:

- **Drop Finder** listens to the set and finds the drops. You check them on a page in your web
  browser.
- **DropReframer** is an effect for DaVinci Resolve. It reads the drops and moves the camera.

**You need:**

- a Mac or a Windows PC
- DaVinci Resolve 21.2 (the free version is fine)
- an internet connection while installing

You don't need a GitHub account, and you won't need to type any commands.

Windows support is new and hasn't been tested on a Windows PC yet. If something goes wrong,
please report what happened.

## 1. Download

1. Click this link: **[download 360 Drop Reframer](https://github.com/cobilnguyen/Plugin-Project/archive/refs/heads/main.zip)**.
   A ZIP file downloads. You don't need to sign in or click anything on GitHub.
2. Find it in your Downloads folder and double-click it to unzip it. On a Mac, Safari may have
   unzipped it already. You get a folder called `Plugin-Project-main`.
3. Rename the folder to `360 Drop Reframer`, and move it somewhere it can stay, such as your
   Documents folder. Do this before installing.

Inside the folder:

| Folder | What's in it |
|---|---|
| **Mac** | The files to double-click on a Mac |
| **Windows** | The files to double-click on Windows |
| **Results** | Your results, one folder per video. It appears the first time you use the tool. |
| **Program** | The tool itself. You don't need to open it. |

Open the folder for your computer. It has four files, numbered in the order you use them:

| File | What it does |
|---|---|
| **1. Install** | Sets everything up. Once, and again after an update. |
| **2. Find Drops** | Finds the drops in a set and opens the review page. |
| **3. Make Drops File** | Makes the file the Resolve effect reads. |
| **4. Uninstall** | Removes the tool from your computer and Resolve. Only if you no longer want it. |

## 2. Install

**Quit DaVinci Resolve first.** The installer won't run while Resolve is open.

### Mac

1. Open the **Mac** folder and double-click **1. Install**.
2. The first time, macOS blocks it, because it was downloaded from the internet and isn't from
   the App Store. A message says Apple couldn't check it. Click **Done**, then:
   - open **System Settings > Privacy & Security**;
   - scroll down to the message about "1. Install" and click **Open Anyway**;
   - enter your password if asked, then click **Open Anyway** again.

   You only do this once. Install unblocks the other files in the folder.
3. A Terminal window opens and shows what it's doing. If macOS asks whether Terminal may access
   a folder, such as Documents, click **Allow**. If this is the first time this Mac needs
   Apple's developer tools, a window asks to install them. Click **Install**, wait for it to
   finish (a few minutes), then double-click **1. Install** again.
4. When it says **Installed**, press Return to close the window.

### Windows

1. Open the **Windows** folder and double-click **1. Install**.
2. If Windows says "Windows protected your PC", click **More info**, then **Run anyway**.
3. If Python isn't installed, the window offers to install it. Press **Y**. When Python is
   installed, close the window and double-click **1. Install** again. If it can't install
   Python itself, it opens python.org: download the installer, run it, then double-click
   **1. Install** again.
4. When it says **Installed**, press any key to close the window.

The installer gets two small packages the Drop Finder needs and puts them inside the tool's
folder (in a hidden folder called `.venv`). It also copies the DropReframer effect into Resolve. Nothing else on your computer is
changed.

## 3. Use it for a set

Do these steps for each new set.

### Step 1: Get the video ready

Export the 360 video as an equirectangular MP4 or MOV, the usual export from 360 camera apps.
If you also have a recording from the mixer, put it in the same folder as the video. The Drop
Finder will notice it.

### Step 2: Find the drops

1. Double-click **2. Find Drops**.
2. A window opens for choosing the video. It may be hidden behind the other windows. Choose the
   set's video and click **Open**.
3. Wait while it listens to the set. The first time can take a minute or two for a long set.
4. The review page opens in your web browser.

Leave the 2. Find Drops window open while you review. The review page needs it.

### Step 3: Review the drops

The review page lists every drop it found. For each one, listen and decide if it's a real drop.

- Click a time to hear the drop from 8 seconds before it.
- Press **Y** for a real drop and **N** for not a drop. They mark the drop nearest to where
  you're listening. **↓** goes to the next one.
- **Add a drop here** (or **A**) adds a drop it missed, at the point you're listening to.
- **Add a camera move here** (or **M**) turns the camera at that point, like a drop, for a moment
  that isn't a drop. Camera moves are never used to judge or improve the drop finder. Each one
  has a **Remove** button in the list.
- **Hold** is how long the camera stays on the crowd before turning back. 15 seconds is the
  default.
- **View** chooses where the camera goes for a drop. B is the crowd.

**Everything is saved the moment you make a choice.** There's no button to confirm or save the
review. The page explains the rest of its controls.

When you've finished reviewing:

1. Close the review page. The 2. Find Drops window stops it by itself a few seconds later.
2. Press **Return** in that window to close it.
3. Go on to step 4.

**Only if you want to use other audio.** The **Change audio** button, at the top next to
"Audio analyzed", is for when you'd rather use other audio than the video's own sound, for
example the mixer recording. You don't need it to finish a review. Choose the audio from the
list, or click **Choose another file…**. Then say what kind of sound it is:

- **Line:** recorded straight from the mixer
- **Room:** the camera's or a microphone's sound
- **Mixed:** both together

Click **Analyze**, the orange button at the bottom right of that window. It finds the drops
again in the new audio. Your choices are kept, and any new drops it finds are added for you to
review.

### Step 4: Make the drops file

1. Double-click **3. Make Drops File**.
2. It asks if it's for the video you just reviewed. Press **Return** for yes.
3. A Finder or File Explorer window opens with the new file selected. It ends in `.drops`, and
   it's in the **Results** folder, in a folder named after the video.

### Step 5: Put the effect on the video in Resolve

1. In Resolve, open **Project Settings** (the gear at the bottom right):
   - set the timeline resolution to **3840 x 2160**;
   - under **Image Scaling**, set "Mismatched resolution files" to **Stretch frame to all corners**;
   - set the timeline frame rate to the video's frame rate.
2. Put the **whole, uncut** video on the timeline.
3. On the **Edit** page, open the **Effects** panel. Find **DropReframer** under **Effects** and
   drag it onto the clip.
4. Select the clip and open the **Inspector**. Under **Drop File**, choose the `.drops` file from
   step 4.
5. **Move the playhead once** (click anywhere on the timeline), then click **Load Drops**.
   **Status** says how many keyframes it loaded.

### Step 6: Aim the camera

1. View **A** is the DJ and view **B** is the crowd. Move a view's sliders (Pitch, Yaw, Field Of
   View) to aim it. An orange frame shows which view you're editing.
2. When both look right, set **Edit View** to **Off** and play the video back.
3. **Trim the video only now**, after the effect is on. The camera moves are timed from the
   start of the uncut clip.

For a vertical video (Instagram, TikTok), finish the horizontal version first, then crop a 9:16
frame out of it.

## Things to know

- The effect must go on the **uncut** clip, on a 3840 x 2160 timeline with "Stretch frame to all
  corners". A smaller timeline gives a softer picture.
- If **Status** warns about the frame rate, set the timeline's frame rate to the video's.
- Your results are kept in the **Results** folder.

## Changing a set you've already done

You can go back to any set, even after it has keyframes in Resolve, for example to fix a drop,
add a camera move, change the hold, or switch to a mixer recording.

1. Double-click **2. Find Drops** and choose the same video. The review page opens with all your
   earlier choices. (It doesn't listen to the set again.)
2. Make your changes. To use other audio, use **Change audio** (step 3).
3. Close the review page, press Return in the 2. Find Drops window, and double-click **3. Make Drops File**. Press
   Return to use the same video. The drops file is replaced.
4. In Resolve, select the clip that has DropReframer on it. **Move the playhead once**, then
   click **Load Drops**. The camera moves are replaced with the new ones, and the views you aimed
   stay as they are. If you trimmed the clip since, play past a drop or two to check the moves
   still land on them.

If Drop File in the Inspector still shows the right file, you don't need to choose it again.

## Updating the tool

1. Download the new version as in section 1, and unzip it.
2. Move the **Results** folder from your old `360 Drop Reframer` folder into the new one.
3. Replace the old folder with the new one, then double-click **1. Install** again.

Your sets keep working: the next time you open one with **2. Find Drops**, its earlier choices are
there.

## Troubleshooting

- **"DaVinci Resolve is open"**: quit Resolve completely, then double-click 1. Install again.
- **DropReframer isn't in Resolve's Effects panel**: restart Resolve. If it's still missing,
  double-click 1. Install again with Resolve closed.
- **The window for choosing the video doesn't appear**: look behind your other windows. If it
  never appears, drag the video file into the 2. Find Drops window and press Return.
- **"isn't installed yet"**: double-click 1. Install first.
- **The installer says it couldn't install the packages**: check the internet connection and
  double-click 1. Install again.
- **A Mac says the file "can't be opened"**: see Install, Mac, step 2.

## Uninstalling

Quit Resolve, then double-click **4. Uninstall** in the **Mac** or **Windows** folder. It lists
what it will remove (the effect in Resolve, and the tool's packages and cache) and asks first:
type `y` and press Return. Your results in **Results** are kept. Then delete the folder if you
don't need it.

Terminal users can run `python3 Program/install.py --uninstall` on a Mac or
`py Program\install.py --uninstall` on Windows instead.

---

## For terminal users

Everything above can also be done with commands. You can also get the tool with
`git clone https://github.com/cobilnguyen/Plugin-Project.git`.

### Where to run commands

Run commands in a terminal opened in the tool's folder (the one holding Mac, Windows and
Program):

- **Mac:** in Terminal, type `cd ` (with a space), drag the folder into the window and press
  Return.
- **Windows:** click File Explorer's address bar in the folder, type `powershell` and press Enter.

`PY` below is the tool's own Python, made by the installer: `.venv/bin/python` on a Mac, or
`.venv\Scripts\python` on Windows.

### Commands

| Command | What it does |
|---|---|
| `python3 Program/install.py` (Mac), `py Program\install.py` (Windows) | Install or update. `--uninstall` removes the effect, `.venv` and the cache. `--no-resolve` sets up Python only. `--resolve-dir DIR` names Resolve's Fusion folder if it isn't in the usual place. |
| `PY Program/drop_finder.py VIDEO` | Find the drops. Results go to `Results/<video name>/`. |
| `PY Program/drop_finder.py VIDEO --review` | Serve the review page at `http://localhost:8360`. Stops when the page is closed, or with Ctrl-C. |
| `PY Program/drop_finder.py VIDEO --list-audio` | List the video's audio tracks and channels, with short samples. |
| `PY Program/drop_finder.py VIDEO --audio 2:L` | Analyze track 2, left channel. `--audio mixer.wav` analyzes a separate file, synced automatically (or give `--offset SECONDS`). `--kind room` or `--kind mixed` sets the kind of sound; line is the default. |
| `PY Program/make_drops.py VIDEO` | Write `Results/<name>/<name>.drops`. `--hold SECONDS` overrides the page's hold. `--fps 30000/1001` sets the timeline frame rate if it differs from the video's. |
| `PY Program/launcher.py find` and `PY Program/launcher.py make` | What the double-click files run. |
| `python3 Program/install.py --clear-cache` (Mac), `py Program\install.py --clear-cache` (Windows) | Delete the cached audio now, except the test sets'. `--all` clears those too. Results are kept. |
| `PY Program/drop_finder.py VIDEO --add-to-evaluation` | Save a reviewed set as test data. |
| `PY Program/evaluation/evaluate.py [--explain]` | Measure the detector against the saved test sets. |

**Experimental Drop Finder.** Warning: this is experimental and is being tweaked: its detector and
results can change from one version to the next, so use **2. Find Drops** for real work. It's
for trying improvements to the drop detector without touching the one that works.

| Command | What it does |
|---|---|
| `PY Program/find_drops_experimental.py VIDEO` | Find drops with the experimental detector. Results go to `Results/<video name>/experimental/`, starting from a copy of your review, so your working results are never changed. It also writes `phrase.csv` with its measurements for every drop. |
| `PY Program/find_drops_experimental.py VIDEO --review` | Review those results at `http://localhost:8361`. Save as test data isn't available here. |
| `PY Program/find_drops_experimental.py --report` | Measure the experimental detector's beat, phrase and build-up measurements against the saved test sets. |

### Where things are

- Effect: `DropReframer.fuse` goes in `Fuses/DropReframer/`, and `DropReframer.setting` in
  `Templates/Edit/Effects/DropReframer/`. Both are inside Resolve's Fusion folder:
  - Mac: `~/Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/`
  - Windows: `%APPDATA%\Blackmagic Design\DaVinci Resolve\Support\Fusion\`
- Audio cache, about 0.5 GB per 2-hour set and safe to delete: `~/Library/Caches/drop-finder` on
  a Mac, `%LOCALAPPDATA%\drop-finder\Cache` on Windows. Find Drops keeps it in check by itself:
  the test sets' audio is always kept, then your most recently used sets up to 5 GB, and older
  sets' audio is removed (they read it again if reopened). Your results are never touched.
- Audio is read with macOS's built-in `afconvert`, or with PyAV on Windows.
