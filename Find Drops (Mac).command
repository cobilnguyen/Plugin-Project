#!/bin/sh
# Double-click to run this step of 360 Drop Reframer. See INSTALL.md.
cd "$(dirname "$0")" || exit 1
clear
if [ ! -x .venv/bin/python ]; then
  echo "360 Drop Reframer isn't installed yet. Double-click Install (Mac) first."
else
  .venv/bin/python launcher.py find
fi
echo
echo "Press Return to close this window."
read -r _
