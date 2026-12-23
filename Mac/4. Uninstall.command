#!/bin/sh
# Double-click to uninstall 360 Drop Reframer from a Mac. See INSTALL.md.
# Runs with Apple's Python, since it removes the tool's own Python (.venv).
cd "$(dirname "$0")/.." || exit 1
# Terminal keeps a finished window open, so close this one when the user presses Return.
close_window() {
  osascript -e 'tell application "Terminal" to close (every window whose tty of selected tab is "'"$(tty)"'")' \
    >/dev/null 2>&1 &
}
clear
echo "Uninstalling 360 Drop Reframer"
echo
if ! xcode-select -p >/dev/null 2>&1; then
  echo "Apple's command line tools aren't installed, so 360 Drop Reframer was never installed here."
else
  /usr/bin/python3 Program/install.py --uninstall "$@"
fi
echo
echo "Press Return to close this window."
read -r _
close_window
