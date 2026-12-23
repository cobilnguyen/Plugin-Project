"""Install or uninstall 360 Drop Reframer (see INSTALL.md).

    python3 Program/install.py      macOS (or double-click Mac/1. Install)
    py Program\install.py           Windows (or double-click Windows\1. Install)
    ... install.py --uninstall      remove what install.py added

Installing makes .venv in the tool's folder with the Python running this script, installs
requirements.txt into it, and copies the DropReframer effect into DaVinci Resolve's Fusion
folder. Run it again to update after getting a new version. Quit Resolve first.
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

import paths

HERE = paths.HERE
FILES = [  # (file in this folder, folder under Resolve's Fusion folder)
    (HERE / "resolve/DropReframer.fuse", Path("Fuses/DropReframer")),
    (HERE / "resolve/DropReframer.setting", Path("Templates/Edit/Effects/DropReframer")),
]
MIN_PYTHON = (3, 12) if paths.WINDOWS else (3, 9)  # PyAV wheels need 3.12 on Windows


def fail(text):
    print(f"\nStopped: {text}", file=sys.stderr)
    sys.exit(1)


def run(args, **kw):
    print("  $ " + paths.command_line(args))
    return subprocess.run([str(a) for a in args], **kw)


def resolve_installed():
    if paths.MAC:
        return any(Path(d, "DaVinci Resolve/DaVinci Resolve.app").exists()
                   for d in ("/Applications", Path.home() / "Applications"))
    return Path(os.environ.get("ProgramFiles", r"C:\Program Files"),
                "Blackmagic Design/DaVinci Resolve/Resolve.exe").exists()


def install_python():
    py = paths.venv_python()
    if py.exists() and subprocess.run([str(py), "-c", "pass"]).returncode != 0:
        print("The existing .venv doesn't run; making it again.")
        shutil.rmtree(paths.ROOT / ".venv")
    if not py.exists():
        print(f"Making .venv with Python {sys.version.split()[0]} ({sys.executable})")
        if run([sys.executable, "-m", "venv", paths.ROOT / ".venv"]).returncode:
            fail("couldn't make .venv (see above)")
    print("Installing packages (numpy" + ("" if paths.MAC else ", av") + ")")
    run([py, "-m", "pip", "install", "--quiet", "--upgrade", "pip"])
    if run([py, "-m", "pip", "install", "--quiet", "-r", HERE / "requirements.txt"]).returncode:
        fail("pip couldn't install the packages (see above). Check the internet connection and run again.")
    if paths.MAC and os.environ.get("DROP_FINDER_DECODER", "").lower() == "pyav":
        # PyAV on a Mac: how the Windows set-up is tested here (tests/phase4/test_install.py)
        if run([py, "-m", "pip", "install", "--quiet", "av>=14"]).returncode:
            fail("pip couldn't install av (needs Python 3.12 or later)")
    check = ("import numpy\nfrom finder import audio\n"
             "d = audio.decoder()\n"
             "audio._av() if d == 'pyav' else None\n"
             "print('numpy', numpy.__version__, '| audio decoder:', d)")
    r = subprocess.run([str(py), "-c", check], cwd=HERE, capture_output=True, text=True)
    if r.returncode:
        fail("the installed packages don't load:\n" + r.stderr.strip())
    print("  " + r.stdout.strip())


def install_resolve(fusion):
    if not resolve_installed():
        print("Note: DaVinci Resolve wasn't found in the usual place. The effect is copied anyway;\n"
              "      it appears once Resolve is installed.")
    for src, sub in FILES:
        dest = fusion / sub
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest / src.name)
        print(f"  {src.name} -> {dest}")


def uninstall(fusion, yes):
    targets = [fusion / sub / src.name for src, sub in FILES]
    venv, cache = paths.ROOT / ".venv", paths.CACHE
    print("This removes:")
    for t in targets:
        print(f"  {t}" + ("" if t.exists() else "  (not there)"))
    print(f"  {venv}  (the tool's Python)")
    size = sum(f.stat().st_size for f in cache.rglob("*") if f.is_file()) if cache.exists() else 0
    print(f"  {cache}  (audio cache, {size / 1e6:.0f} MB)")
    print(f"It keeps the tool's folder, your results in {paths.RESULTS}, and any other effects.")
    if not yes and input("Remove? [y/N] ").strip().lower() != "y":
        print("Nothing removed.")
        return
    for t in targets:
        if t.exists():
            t.unlink()
        try:
            t.parent.rmdir()  # only if empty
        except OSError:
            pass
    for d in (venv, cache):
        if d.exists():
            shutil.rmtree(d)
    print("Removed. Delete the tool's folder too if you don't need the tool any more.")


def main():
    p = argparse.ArgumentParser(description="Install or uninstall 360 Drop Reframer.")
    p.add_argument("--uninstall", action="store_true", help="remove the effect, .venv and the audio cache")
    p.add_argument("--yes", action="store_true", help="with --uninstall: don't ask")
    p.add_argument("--no-resolve", action="store_true", help="only set up Python; leave Resolve alone")
    p.add_argument("--resolve-dir", type=Path, help="Resolve's Fusion folder, if not the usual one")
    p.add_argument("--clear-cache", action="store_true",
                   help="delete the cached audio, except the test sets' (results are kept)")
    p.add_argument("--all", action="store_true", help="with --clear-cache: the test sets' audio too")
    a = p.parse_args()
    if a.clear_cache:
        from finder import cache
        freed = cache.clear(everything=a.all)
        print(f"Cleared {cache.gb(freed)} of cached audio from {paths.CACHE}"
              + ("." if a.all else "; the test sets' audio is kept (add --all to clear it too).")
              + " Results are kept. A set reads its audio again the next time it's opened.")
        return

    if not (paths.MAC or paths.WINDOWS):
        fail("only macOS and Windows are supported.")
    fusion = a.resolve_dir or paths.resolve_fusion_dir()
    real = fusion.resolve() == paths.resolve_fusion_dir().resolve()  # a test folder may be changed any time
    if not a.no_resolve and real and paths.resolve_running():
        fail("DaVinci Resolve is open. Quit it and run this again.")
    if a.uninstall:
        uninstall(fusion, a.yes)
        return
    if sys.version_info < MIN_PYTHON:
        fail(f"this needs Python {'.'.join(map(str, MIN_PYTHON))} or later; this is "
             f"{sys.version.split()[0]}. See INSTALL.md.")

    print("1. Python")
    install_python()
    if not a.no_resolve:
        print("2. DaVinci Resolve effect")
        install_resolve(fusion)
    py = paths.command_line([paths.venv_python().relative_to(paths.ROOT)])
    folder = "Mac" if paths.MAC else "Windows"
    print(f"\nInstalled. To use it, double-click 2. Find Drops in the {folder} folder.\n"
          f"Or in a terminal, in {paths.ROOT}:\n"
          f"  {py} Program/drop_finder.py <video>            find drops\n"
          f"  {py} Program/drop_finder.py <video> --review   review them in the browser\n"
          f"  {py} Program/make_drops.py <video>             write the .drops file for Load Drops\n"
          "Then in Resolve, find DropReframer under Effects in the Edit page Effects panel (see INSTALL.md).")


if __name__ == "__main__":
    main()
