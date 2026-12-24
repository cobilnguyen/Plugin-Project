# Review page

The page is generated: edit `Program/finder/review_template.html`, never a set's `review.html`.
`drop_finder.reopen()` rebuilds `review.html` from the template every time a set is reopened, so
template changes reach existing sets. One self-contained file: HTML, CSS and JS, no libraries,
no build step. Theme: always dark, flat grey "studio" look (owner likes it); orange = active or
selected, blue = bass curve.

## Building (`review_server.write_page`)

Placeholders replaced in the template:

| Placeholder | Value |
|---|---|
| `__NAME__` | video file name |
| `__SOURCE__` | audio label, e.g. `track 1, all channels mixed (line audio)` |
| `__TABLE__` | absolute path of `drops.csv` |
| `__COMMAND__` | terminal command to serve the page (shown if audio can't play) |
| `__AUDIO__` | file URI of the analysis WAV (used when opened as a file) |
| `__DATA__` | JSON: `curve`, `slow` (dB, 10 per second, clipped -40..10), `low`, `high`, `drops` (`seconds`, `time`, `breakdown`, `accept`, `hold`, `view`, `rise`, `sub_rise`), `hold`, `views_on` |

## Server (`review_server.serve(page, wav, table, port, add=None, choices=None, ready=None)`)

`ThreadingHTTPServer` on `127.0.0.1`. Port 8360 by default (`launcher` falls back to a free port;
the experimental review uses 8361). Every POST needs `Content-Type: application/json` and a Host
of `localhost`/`127.0.0.1` (other websites can't post here). One lock serialises writes.
Responses are `no-store`.

| Method, path | Does |
|---|---|
| `GET /` | the page |
| `GET /audio.wav` | the analysis WAV, with byte ranges (browsers need them to seek) |
| `GET /accept` | all rows of `drops.csv` (JSON) |
| `GET /hold`, `GET /views` | set hold; views on |
| `GET /audio-choices` | Change audio options (404 if `choices` is None) |
| `POST /accept` | `{time, accept, add?}`: set yes/no/move for a row, or add a drop or camera move |
| `POST /view` | `{time, view}`: per-drop view |
| `POST /views` | `{on: [...]}`: views switched on (A and B always; a view in use can't be switched off) |
| `POST /hold` | `{hold}`: set hold (0-3600 s) into `effect.json` |
| `POST /remove` | `{time}`: remove a camera move (drops are marked no instead, never removed) |
| `POST /add-to-evaluation` | Save as test data (calls `add`; errors returned as text with 500) |
| `POST /choose-audio` | opens the system Open dialog for an audio file |
| `POST /switch-audio` | `{file|track, channel, kind}`: rerun analysis with other audio |
| `POST /hello` | `{}` → `{id}`: a page has opened (secret id) |
| `POST /alive` | `{id}`: check-in; 404 if the id is unknown (the page then says hello again) |
| `POST /bye` | body = the id as text/plain (from `navigator.sendBeacon`): the page closed. Exempt from the JSON check; Host still checked |

The server refuses switching a camera move into a drop or back.

**Auto-stop:** pages say hello on load, check in every 30 s and when shown again, and say bye on
`pagehide` (and hello again on a bfcache `pageshow`). Once a page has said hello and none is left,
`serve` stops after `PAGE_GRACE` (5 s; covers reloads) and returns True. A page silent for
`PAGE_TIMEOUT` (600 s) counts as closed. No hello ever → runs until Control-C. Tests patch both
constants. Don't make the timeout short: background tabs' timers are throttled.

## Page behaviour

- Header: video name, "Audio analyzed" + Change audio button (`#chaudio`, hidden unless
  served with choices), `#savenote` "Your choices save automatically..." (shown only when
  served; says closing the page stops the server), counts chip (`#count`).
- Controls: Previous/Next, Next to review, Replay, Selected time, Yes/No, view dropdown,
  + Drop here, + Camera move here, Hold box, Views on boxes, Save as test data (`#test`).
- Curve: bass level (blue), slow average (grey), dashed `low`/`high` lines, markers per row
  (solid orange real drop, dashed not a drop, dotted to review, blue dash-dot camera move).
- Table of drops (card style) and a "How to use this page" help panel (`<details>`, open by
  default, remembers being closed); `#how` at its end says how choices are saved.
- Errors: `#error` (audio can't play), `#unsaved` (a save failed; the change is reverted).
- Saves are queued one at a time, in order. Opened directly as a file (not served), choices are
  kept in the browser and the page offers a `drops.csv` download instead.

Keys: **Space** play/pause (a focused button isn't also clicked); **Y**/**N** mark the drop
nearest the playhead once anything has played (else the selected one; camera moves skipped);
**↓**/**↑** next/previous; **U** next unreviewed; **P** replay; **A** add a drop at the playhead;
**M** add a camera move; **1-8** view A-H for the selected drop, **0** rotation.

## Editing checklist

- Check the element IDs the script uses still exist after changing markup.
- Syntax-check the script (there's no node): extract the last `<script>` block and run
  `osascript -l JavaScript` on `new Function(source)`.
- Run `tests/phase3/test_review_views.py`, `tests/phase4/test_moves.py`, `tests/phase4/test_change_audio.py`,
  `tests/phase4/test_auto_stop.py`.
- Check the look by screenshot: build `tests/phase4/tools/shot.swift` with `swiftc`, serve a
  scratch copy (`drop_finder.py VIDEO --review --port N -o <scratch>`), run
  `shot http://localhost:N out.png 1280 700`. Never serve the owner's own results for this.
- The experimental program inserts its banner after `<header>` and changes the title; keep
  those two anchors (`<header>\n`, `<title>Drops:`) or update `mark_page`.
