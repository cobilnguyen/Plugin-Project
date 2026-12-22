#!/bin/sh
# Dev install for phase 3: copies Fuses and Edit page effects into Resolve's folders.
# Refuses while Resolve is running. Usage: tests/phase3/install_dev.sh FILE...
set -e
if pgrep -q -f 'DaVinci Resolve.app/Contents/MacOS/Resolve'; then
  echo "Quit DaVinci Resolve first." >&2; exit 1
fi
R="$HOME/Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion"
for f in "$@"; do
  case "$f" in
    *.fuse)    d="$R/Fuses/DropReframer" ;;
    *.setting) d="$R/Templates/Edit/Effects/DropReframer" ;;
    *) echo "skip $f" >&2; continue ;;
  esac
  mkdir -p "$d"; cp "$f" "$d/"; echo "installed $(basename "$f") -> ${d#$R/}"
done
