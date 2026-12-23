"""What the double-click files in Mac/ and Windows/ run (2. Find Drops, 3. Make Drops File), so nothing has to be typed.

    .venv/bin/python Program/launcher.py find [video] [--no-browser]
    .venv/bin/python Program/launcher.py make [video]

Without a video, the system's Open dialog asks for one. The last video used is remembered in
Results/last-video.txt.
"""
import argparse
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

import paths

HERE = paths.HERE
LAST = paths.RESULTS / "last-video.txt"
VIDEO_TYPES = {".mp4", ".mov", ".m4v", ".mkv", ".insv", ".360"}


def say(text=""):
    print(text, flush=True)


def last_video():
    try:
        p = Path(LAST.read_text(encoding="utf-8").strip())
        return p if p.is_file() else None
    except OSError:
        return None


def ask_video(prompt):
    last = last_video()
    start = last.parent if last else Path.home() / ("Movies" if paths.MAC else "Videos")
    say("A window is open for choosing the video. (It may be behind this one.)")
    try:
        video = paths.choose_file(prompt, start)
    except OSError as e:
        say(f"The file window couldn't open ({e}).")
        typed = input("Drag the video file into this window, then press Return: ").strip().strip("'\"")
        video = Path(typed) if typed else None
    if not video:
        sys.exit("No video chosen. Nothing was done.")
    video = video.expanduser().resolve()
    if not video.is_file():
        sys.exit(f"Can't find {video}.")
    if video.suffix.lower() not in VIDEO_TYPES:
        say(f"Note: {video.name} doesn't look like a video file; trying anyway.")
    return video


def remember(video):
    LAST.parent.mkdir(parents=True, exist_ok=True)
    LAST.write_text(str(video), encoding="utf-8")


def find(video, browser=True):
    import audio
    import drop_finder as df
    video = video or ask_video("Choose the 360 video of the set")
    remember(video)
    out = paths.RESULTS / video.stem
    say(f"\nVideo: {video}")
    try:
        if (out / "drops.csv").exists() and (out / "settings.json").exists() and (out / "review.html").exists():
            say("This video was analyzed before. Opening its review page with your earlier choices.")
            import json
            info = json.loads((out / "settings.json").read_text(encoding="utf-8")).get("audio", {})
            sync = info.get("sync", {})
            offset = sync.get("offset") if sync.get("mode") == "given offset" else None
            wav, _ = audio.prepare(audio.parse(info.get("spec"), video), video, offset)
        else:
            say("Finding the drops. The first time, reading the audio takes a minute or two...")
            result = df.analyze(video, out)
            say("\n".join(result["notes"]))
            say(result["summary"])
            wav = result["wav"]
    except audio.AudioError as e:
        sys.exit(f"\nProblem: {e}")

    def opened(url):
        say("\nThe review page is opening in your browser. If it doesn't, open this address: " + url)
        say("Your choices are saved as you make them.")
        say("When you've finished reviewing, click this window and press Control-C to stop the review page.\n"
            "Then double-click 3. Make Drops File.")
        if browser:
            threading.Timer(0.3, webbrowser.open, [url]).start()

    args = (out / "review.html", wav, out / "drops.csv")
    kw = dict(add=lambda: df.add_to_evaluation(out, video), choices=df.AudioChoices(video, out), ready=opened)
    try:
        df.serve(*args, 8360, **kw)
    except OSError:  # 8360 taken, e.g. another review page still open
        df.serve(*args, 0, **kw)


def make(given):
    video = given or last_video()
    if video and not given:
        answer = input(f"Make the drops file for {video.name}? Press Return for yes, or type n and Return "
                       "to choose another video: ").strip().lower()
        if answer.startswith("n"):
            video = None
    video = video or ask_video("Choose the video to make the drops file for")
    remember(video)
    out = paths.RESULTS / video.stem
    if not (out / "drops.csv").exists():
        sys.exit(f"\n{video.name} hasn't been analyzed yet. Double-click 2. Find Drops first.")
    r = subprocess.run([sys.executable, str(HERE / "make_drops.py"), str(video)])
    if r.returncode:
        sys.exit(r.returncode)
    drops = out / f"{video.stem}.drops"
    say(f"\nThe drops file is {drops}")
    say("It is shown in a Finder window now." if paths.MAC else "It is shown in File Explorer now.")
    say("In Resolve, choose it under Drop File in the DropReframer effect (see INSTALL.md, step 5).")
    paths.reveal(drops)


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("step", choices=["find", "make"])
    p.add_argument("video", nargs="?", type=Path)
    p.add_argument("--no-browser", action="store_true")
    a = p.parse_args()
    video = a.video.expanduser().resolve() if a.video else None
    try:
        find(video, not a.no_browser) if a.step == "find" else make(video)
    except KeyboardInterrupt:
        say("\nStopped.")


if __name__ == "__main__":
    main()
