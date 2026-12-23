#!/bin/sh
# Double-click to run this step of 360 Drop Reframer. See INSTALL.md.
cd "$(dirname "$0")/.." || exit 1
# Terminal keeps a finished window open, so close this one when the user presses Return.
close_window() {
  osascript -e 'tell application "Terminal" to close (every window whose tty of selected tab is "'"$(tty)"'")' \
    >/dev/null 2>&1 &
}
clear
if [ ! -x .venv/bin/python ]; then
  echo "360 Drop Reframer isn't installed yet. Double-click 1. Install first."
else
  .venv/bin/python Program/launcher.py find
fi
echo
echo "Press Return to close this window."
read -r _
close_window
