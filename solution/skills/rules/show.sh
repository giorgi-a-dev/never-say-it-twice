#!/bin/sh
# show.sh [project folder]: runs overview.py, and never fails.
# The rules skill runs this as it loads, and a command that fails at that moment stops the whole
# skill from loading. So whatever goes wrong is printed for Claude to read, and this always exits 0.
# It only reads: nothing in the project or in the plugin's data folder is changed.
case "$0" in */*) here="${0%/*}" ;; *) here="." ;; esac

if ! command -v python3 >/dev/null 2>&1; then
  echo "The overview could not be shown: Python 3 (python3) was not found on this machine."
  exit 0
fi
# -I: nothing from the environment or the project folder (PYTHONPATH, a stray json.py) is imported.
# -B: no __pycache__ is written into the plugin's folder.
python3 -I -B "$here/overview.py" "$@" 2>&1 || echo "The overview could not be shown: the error is above."
exit 0
