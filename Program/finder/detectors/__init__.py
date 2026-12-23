"""Detectors: each turns analysis audio into drops, so any of them can be swapped in.

A detector is a module with:
    NAME, VERSION
    Settings                 dataclass of its values
    settings_for(kind, overrides) -> Settings   values for room, line or mixed audio
    detect(wav, settings, log=None) -> (drops, display)
        wav: 12 kHz mono 16-bit WAV on the video's timeline (audio.prepare)
        drops: [{"seconds", "breakdown" (a label), "sure" (start as yes in a first run),
                 optional measurements such as "rise"}]
        display: {"curve", "slow" (dB arrays at "fps"), "low", "high"} for the review page
        log: if a list, rejected candidates are added as (seconds, label, reason)
    labels(settings) -> labels, surest first
    explain(wav, settings, times, log) -> one text per missed time (optional)

A settings file names its detector ("detector": "bass_rms"); without one, DEFAULT is used.
"""
import json
from dataclasses import asdict
from pathlib import Path

from . import bass_phrase, bass_rms

# bass_phrase is experimental: only find_drops_experimental.py asks for it.
DETECTORS = {bass_rms.NAME: bass_rms, bass_phrase.NAME: bass_phrase}
DEFAULT = bass_rms.NAME
META = ("detector", "detector_version", "kind", "audio")  # recorded, not settings


def load(kind, path=None):
    """The detector and its settings for this kind of sound, with a settings file over them."""
    data = json.loads(Path(path).read_text(encoding="utf-8")) if path else {}
    name = data.get("detector", DEFAULT)
    if name not in DETECTORS:
        raise ValueError(f"unknown detector {name!r} in {path}; known: {', '.join(DETECTORS)}")
    module = DETECTORS[name]
    return module, module.settings_for(kind, {k: v for k, v in data.items() if k not in META})


def save(path, module, settings, kind, audio):
    data = {"detector": module.NAME, "detector_version": module.VERSION, "kind": kind,
            "audio": audio, **asdict(settings)}
    Path(path).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
