# Audio and cache

Everything after `finder/audio.py` sees one thing: a **12 kHz mono 16-bit WAV on the video's own
timeline** (`audio.RATE = 12000`). Detection, sync, the review page and evaluation all use it.
Changing the rate would change `bass_rms`'s results slightly and invalidate every cache entry.

## Choosing the audio

- `--audio N` / `N:CH`: track N of the video (counted from 1), channel CH = `L`, `R`, `mix` or a
  number from 1. `--audio FILE` / `FILE:CH`: a separate file (WAV, MP3, M4A, AIFF, ...).
  Default: track 1, all channels mixed. `audio.parse(spec, video)` → `Choice(file, track, channel)`.
- `--kind line|room|mixed` selects detector settings; default `line` (the owner records the
  mixer into the camera).
- `--list-audio` describes every track and channel, flags when L and R carry different sources,
  and writes short samples to `Results/<stem>/audio-samples/`.
- The review page's Change audio does the same through the browser (`AudioChoices`).

## Reading and timing

- **macOS:** `afconvert` reads any track (`--read-track`) at 12 kHz with all channels. It ignores
  MP4/MOV edit lists and drops the encoder priming it knows about, so each track is shifted by
  `priming / rate - edit-list start` (plus any empty edit). For `HeTheySet.mp4` that's +22.67 ms.
  `audio.mp4_tracks`/`edit_lead`/`timing_shift` parse the MP4 boxes. Verified against
  AVFoundation at 0.00 ms at 1 min, 58 min and 1h56m.
- **Windows (and `DROP_FINDER_DECODER=pyav` on a Mac, for testing):** PyAV; FFmpeg applies edit
  lists and priming and frames are placed by presentation time, so no correction is needed.
  Same 115 drops at the same times as afconvert on HeTheySet.
- `afconvert` writes WAVE_FORMAT_EXTENSIBLE, which Python's `wave` reads only from 3.12;
  `audio._wav_header` parses the header itself (Python 3.9 support).
- Audio is read in blocks (a minute at a time), so memory doesn't grow with set length.

Pipeline in `audio.prepare(choice, video, offset)`:
`extract(file, track)` (all channels, 12 kHz, cached as `-t<track>.wav`) →
`own_timeline(choice, shift)` (picks/mixes the channel, applies the timing shift; cached as
`-a<code>.wav`) → for a separate file, `sync.match` and a resampled copy on the video's timeline
(`-s<code>.wav`). Returns `(wav, info)` where `info` has `spec`, `label`, `file`,
`timing_shift`, and `sync` if any.

## Syncing a separate audio file (`finder/sync.py`)

- Rough: 10 ms onset curves; three 5-minute pieces of the file must each be found in the video's
  audio and agree (normalised cross-correlation strength >= 8).
- Fine: every 60 s (at least 10 points), 10 s of waveform matched within ±0.5 s with GCC-PHAT
  (copes with room echo); a point needs peak-to-sidelobe ratio >= 8.
- Fit a straight line (offset + drift); drop points > 10 ms off; if the rest still miss by > 2 ms,
  follow the points instead. `--offset S` overrides (S = seconds into the video the file starts).
- Tested on synthetic files made from the set's own audio (worst map error 0.017 ms). A real
  mixer recording hasn't been tested yet.

## The cache (`finder/cache.py`)

Location: `~/Library/Caches/drop-finder` (Mac), `%LOCALAPPDATA%\drop-finder\Cache` (Windows),
`$XDG_CACHE_HOME/drop-finder` elsewhere, or `$DROP_FINDER_CACHE`. Only rebuildable copies; safe
to delete; removed by uninstall.

| File | What | Size (2 h set) |
|---|---|---|
| `<key>-t<N>[-pyav].wav` | All channels of track N at 12 kHz | ~335 MB |
| `<key>-a<sha10>.wav` | Analysis copy (detector input, played by the review page). Code changes with audio choice, timing shift, decoder, `audio.VERSION` | ~168 MB |
| `<key>-sync-<name>-<ver>.json` | Sync result for a separate file | tiny |
| `<key>-s<sha10>.wav` | Separate file mapped onto the video's timeline | ~168 MB |

`key = <stem>-<size>-<mtime_ns>` of the source file (`cache.stat_key`, also `audio._stat_key`):
a changed or replaced file gets new entries.

**Automatic clean-up** (`cache.clean(keep)`), called by `launcher.find` and `drop_finder.py`
after each set: files are grouped by key; groups of **test sets** (videos and audio files listed
in `evaluation/sets.json`; a missing one is kept by name) are always kept; the set in use is
marked used (mtime touched) and kept; other groups are kept newest first while they total <=
`LIMIT` (5 GB); once one doesn't fit, it and all older groups are removed. Non-cache files are
left alone. `evaluate.py` and the experimental program never clean. A one-line note is printed
only when something was removed.

**Manual:** `install.py --clear-cache` (keeps test sets), `--all` (everything).

**Tests** use a temporary cache: `tests/temp_cache.py` sets `DROP_FINDER_CACHE` to a fresh temp
folder (deleted at exit) unless one is set. Import it before any `Program/` module, because
`paths.CACHE` is read at import.
