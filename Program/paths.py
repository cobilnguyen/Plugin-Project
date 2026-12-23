"""Where things are on macOS and Windows. Standard library only: install.py imports it
before the venv exists, with whatever Python the user has (3.9 or later)."""
import os
import shlex
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent  # the Program folder
ROOT = HERE.parent  # the tool's folder: Mac, Windows, Results, Program, .venv
RESULTS = ROOT / "Results"  # one folder per video
WINDOWS = os.name == "nt"
MAC = sys.platform == "darwin"

if os.environ.get("DROP_FINDER_CACHE"):
    CACHE = Path(os.environ["DROP_FINDER_CACHE"])
elif MAC:
    CACHE = Path.home() / "Library/Caches/drop-finder"
elif WINDOWS:
    CACHE = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "drop-finder/Cache"
else:
    CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "drop-finder"
"""Extracted and prepared audio, a few hundred MB per set."""


def venv_python(root=ROOT):
    """The tool's own Python, inside .venv."""
    return root / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")


def command_line(args):
    """A command as the user's shell wants it typed: cmd/PowerShell on Windows, sh elsewhere."""
    return subprocess.list2cmdline([str(a) for a in args]) if WINDOWS else shlex.join(str(a) for a in args)


def quote(arg):
    return command_line([arg])


def resolve_fusion_dir():
    """Resolve's per-user Fusion folder (holds Fuses/ and Templates/)."""
    if MAC:
        return Path.home() / "Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion"
    if WINDOWS:
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData/Roaming")
        return Path(base) / "Blackmagic Design/DaVinci Resolve/Support/Fusion"
    raise OSError("only macOS and Windows are supported")


def resolve_running():
    """True if DaVinci Resolve is open (its files must not be changed then)."""
    try:
        if WINDOWS:
            out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Resolve.exe", "/NH"],
                                 capture_output=True, text=True).stdout
            return "resolve.exe" in out.lower()
        return subprocess.run(["pgrep", "-x", "Resolve"], capture_output=True).returncode == 0
    except OSError:
        return False


def choose_file(prompt, start=None):
    """Show the system's own Open dialog and return the chosen file, or None if cancelled.
    Raises OSError if no dialog can be shown."""
    start = Path(start) if start and Path(start).is_dir() else Path.home()
    if MAC:
        esc = lambda t: str(t).replace("\\", "\\\\").replace('"', '\\"')
        r = subprocess.run(["osascript", "-e", "activate",
                            "-e", f'set f to choose file with prompt "{esc(prompt)}" '
                                  f'default location (POSIX file "{esc(start)}")',
                            "-e", "POSIX path of f"], capture_output=True, text=True)
        if r.returncode:
            if "-128" in r.stderr:  # the user clicked Cancel
                return None
            raise OSError(r.stderr.strip() or "the file dialog failed")
        return Path(r.stdout.strip())
    if WINDOWS:
        q = lambda t: "'" + str(t).replace("'", "''") + "'"
        script = (
            "Add-Type -AssemblyName System.Windows.Forms;"
            "$d = New-Object System.Windows.Forms.OpenFileDialog;"
            f"$d.Title = {q(prompt)}; $d.InitialDirectory = {q(start)};"
            "$d.Filter = 'Audio and video|*.wav;*.aif;*.aiff;*.mp3;*.m4a;*.aac;*.flac;*.ogg;*.opus;*.wma;"
            "*.mp4;*.mov;*.mkv|All files|*.*';"
            "$owner = New-Object System.Windows.Forms.Form -Property @{TopMost = $true};"
            "[Console]::OutputEncoding = [Text.Encoding]::UTF8;"
            "if ($d.ShowDialog($owner) -eq 'OK') { $d.FileName }")
        r = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", script],
                           capture_output=True, text=True, encoding="utf-8")
        if r.returncode:
            raise OSError(r.stderr.strip() or "the file dialog failed")
        return Path(r.stdout.strip()) if r.stdout.strip() else None
    raise OSError("no file dialog on this system")


def reveal(path):
    """Show a file selected in Finder or File Explorer."""
    if os.environ.get("DROP_REFRAMER_NO_REVEAL"):  # tests
        return
    try:
        if MAC:
            subprocess.run(["open", "-R", str(path)])
        elif WINDOWS:
            subprocess.run(["explorer", "/select,", str(path)])
    except OSError:
        pass
