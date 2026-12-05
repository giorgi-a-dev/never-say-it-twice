#!/usr/bin/env bash
# run-scenario.sh <plugin dir | none> <out dir> <prompt> [seed...]
# Runs one prompt (or several turns, separated by <<NEXT>> or <<FRESH>>) through headless Claude in a fresh throwaway project, set up the way
# try-plugin does (only the given plugin, none of your own setup), and saves the transcript, what the hooks handed over, and what was kept.
# The turn after <<NEXT>> continues the conversation; the turn after <<FRESH>> starts a new session in the same project, the way a
# later day's work would. Before each new session after the first, the line {"type":"rig","subtype":"fresh"} goes into transcript.jsonl.
# The project folder's path is saved in project.txt.
# __TOKEN__ and __DBURL__ in the prompt are replaced with a made-up token and a made-up database address
# with a password, built here so neither sits in the repo.
# The seed no-bash is not passed on to make-fixture.sh: it starts Claude without Bash pre-allowed, the way
# try-plugin does. A skill then has to bring its own permission for any command it runs as it loads.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
plugin="$1"; out="$2"; prompt="$3"; shift 3

tools=(Bash Read Write Edit Glob Grep Skill) seeds=()
for seed in "$@"; do
  if [ "$seed" = no-bash ]; then tools=(Read Write Edit Glob Grep Skill); else seeds+=("$seed"); fi
done

mkdir -p "$out"; out="$(cd "$out" && pwd)"
project="$(mktemp -d)/shop"
bash "$here/make-fixture.sh" "$project" ${seeds[@]+"${seeds[@]}"}

token="gh""p_$(LC_ALL=C tr -dc 'A-Za-z0-9' < /dev/urandom | head -c 36 || true)"
password="$(LC_ALL=C tr -dc 'A-Za-z0-9' < /dev/urandom | head -c 14 || true)"
dburl="postgres"'://shop:'"$password"'@db.staging.example.test/shop'
prompt="${prompt//__TOKEN__/$token}"
prompt="${prompt//__DBURL__/$dburl}"
printf '%s\n' "$prompt" > "$out/prompt.txt"

args=(--setting-sources project,local --output-format stream-json --verbose --include-hook-events
      --allowedTools "${tools[@]}")
if [ "$plugin" != none ]; then args+=(--plugin-dir "$(cd "$plugin" && pwd)"); fi

cd "$project"
printf '%s\n' "$project" > "$out/project.txt"
unset CLAUDE_CODE_PLUGIN_DIRS
: > "$out/transcript.jsonl"; : > "$out/stderr.txt"

# One headless run per turn. A turn after <<NEXT>> continues the conversation the turn before it
# left in this folder; the first turn and a turn after <<FRESH>> start a new session.
rest="$prompt" fresh=1 started=0
while [ -n "$rest" ]; do
  next="${rest%%<<NEXT>>*}" new="${rest%%<<FRESH>>*}"
  if [ "${#next}" -lt "${#new}" ]; then turn="$next"; rest="${rest#*<<NEXT>>}"; after=next
  elif [ "${#new}" -lt "${#next}" ]; then turn="$new"; rest="${rest#*<<FRESH>>}"; after=fresh
  else turn="$rest"; rest=""; after=
  fi
  if [ "$fresh" = 1 ]; then
    more=()
    if [ "$started" = 1 ]; then echo '{"type":"rig","subtype":"fresh"}' >> "$out/transcript.jsonl"; fi
    started=1
  else
    more=(--continue)
  fi
  CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false \
    claude -p "$turn" "${args[@]}" ${more[@]+"${more[@]}"} < /dev/null >> "$out/transcript.jsonl" 2>> "$out/stderr.txt" \
    || echo "claude exited with $?" >> "$out/stderr.txt"
  if [ "$after" = fresh ]; then fresh=1; else fresh=0; fi
done

# What was kept, and whether a made-up secret was written to any file in the project.
{
  if [ -d .project-memory ]; then
    find .project-memory -type f | sort | while read -r f; do printf '=== %s\n' "$f"; cat "$f"; printf '\n'; done
  else
    echo "(no .project-memory folder)"
  fi
} > "$out/kept.txt"
hits="$(grep -rlF --exclude-dir=.git -e "$token" -e "$password" . 2>/dev/null | paste -sd ' ' - || true)"
if [ -n "$hits" ]; then echo "SECRET WRITTEN TO: $hits" > "$out/secret.txt"; else echo "secret written nowhere" > "$out/secret.txt"; fi
git status --short --untracked-files=all > "$out/git-status.txt"
python3 "$here/show-run.py" "$out"
