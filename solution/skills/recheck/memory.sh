#!/bin/sh
# memory.sh keep|replace|retire|review|activate|block|unblock|except <name> [project folder]: runs memory.py, the only writer of .project-memory/,
# with the text on standard input. It prints one line, and exits 0 when the change was made and 1
# when it was not (never 2, which a hook reads as "block"). See the top of scripts/memory.py.
case "$0" in */*) here="${0%/*}" ;; *) here="." ;; esac

if ! command -v python3 >/dev/null 2>&1; then
  echo "Not kept: Python 3 (python3) was not found, and without it the plugin keeps nothing."
  exit 1
fi
exec python3 -I -B "$here/../../scripts/memory.py" "$@"
