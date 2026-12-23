#!/bin/sh
# Double-click to install or update 360 Drop Reframer on a Mac. See INSTALL.md.
cd "$(dirname "$0")/.." || exit 1
# Terminal keeps a finished window open, so close this one when the user presses Return.
close_window() {
  osascript -e 'tell application "Terminal" to close (every window whose tty of selected tab is "'"$(tty)"'")' \
    >/dev/null 2>&1 &
}
clear
echo "Installing 360 Drop Reframer"
echo
# macOS blocks each downloaded file until it is allowed. Allowing this one file allows the rest.
xattr -dr com.apple.quarantine . 2>/dev/null
chmod +x Mac/*.command 2>/dev/null
if ! xcode-select -p >/dev/null 2>&1; then
  echo "First, Apple's command line tools are needed. They include Python."
  echo "A window is asking to install them: click Install and wait until it says it's done."
  echo "Then double-click 1. Install again."
  xcode-select --install 2>/dev/null
  echo
  echo "Press Return to close this window."
  read -r _
  close_window
  exit 1
fi
/usr/bin/python3 Program/install.py
echo
echo "Press Return to close this window."
read -r _
close_window
