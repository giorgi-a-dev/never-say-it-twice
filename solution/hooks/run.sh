#!/bin/sh
# run.sh <event>: runs hook.py for one hook event, with the hook's JSON on standard input, and never fails.
# <event> is session-start, prompt, tool, ran, failed, helper-start or stop (hooks.json says which Claude Code event calls which).
# A hook that fails, or exits 2, can stop or change what Claude does, so this always exits 0. Until it
# has found python3 it uses shell builtins only: the PATH may hold nothing else.
case "$0" in */*) here="${0%/*}" ;; *) here="." ;; esac

if ! command -v python3 >/dev/null 2>&1; then
  if [ "$1" = "session-start" ]; then
    echo "Project memory could not be loaded: Python 3 (python3) was not found on this machine."
  fi
  exit 0
fi
# -I: nothing from the environment or the project folder (PYTHONPATH, a stray json.py) is imported.
# -B: no __pycache__ is written into the plugin's folder.
python3 -I -B "$here/hook.py" "$1"
exit 0
