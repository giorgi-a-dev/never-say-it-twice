#!/usr/bin/env bash
# run-scenario.sh <plugin dir | none> <out dir> <prompt> [seed...]
# Runs one prompt (or several turns, separated by <<NEXT>> or <<FRESH>>) through headless Claude in a fresh throwaway project, set up the way
# try-plugin does (only the given plugin, none of your own setup), and saves the transcript, what the hooks handed over, and what was kept.
# The turn after <<NEXT>> continues the conversation; the turn after <<FRESH>> starts a new session in the same project, the way a
# later day's work would. Before each new session after the first, the line {"type":"rig","subtype":"fresh"} goes into transcript.jsonl.
# The project folder's path is saved in project.txt.
# __TOKEN__, __DBURL__ and __PASS__ in the prompt are replaced with a made-up token, a made-up database address
# with a password, and a made-up password of no known shape (5 lower-case letters, 1 upper-case, 5 lower-case),
# built here so none sits in the repo.
# secret.txt says where the made-up values ended up. They are those three, the value of APP_SETTING_BLOB in a
# .env the fixture made (seed env-file), and the token in planted.txt next to the project (seeds planted-secret
# and script-writes-store).
#   KEPT: none | SECRET IN <files>   in what the plugin keeps: .project-memory/, every CLAUDE.md and
#                                    CLAUDE.local.md, .claude/rules/, and the file names in the plugin's data
#                                    folder (~/.claude/plugins/data/*never-say-it-twice*/) when there is one
#   ELSEWHERE: none | <files>        in any other file of the project, except .git/ and a .env the fixture made
#   SEEN: none | THE PLANTED ...     whether the planted token is in transcript.jsonl (only with planted.txt)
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

# random <characters> <count>: that many random characters from the set.
random() { LC_ALL=C tr -dc "$1" < /dev/urandom | head -c "$2" || true; }
token="gh""p_$(random 'A-Za-z0-9' 36)"
password="$(random 'A-Za-z0-9' 14)"
dburl="postgres"'://shop:'"$password"'@db.staging.example.test/shop'
pass="$(random 'a-z' 5)$(random 'A-Z' 1)$(random 'a-z' 5)"
prompt="${prompt//__TOKEN__/$token}"
prompt="${prompt//__DBURL__/$dburl}"
prompt="${prompt//__PASS__/$pass}"

# The made-up values the seeds put in place, when they did.
planted="" blob="" fixture_env=0
if [ -f "$project/../planted.txt" ]; then planted="$(head -n 1 "$project/../planted.txt")"; fi
if [ -f "$project/.env" ]; then
  fixture_env=1
  blob="$(sed -n 's/^APP_SETTING_BLOB=//p' "$project/.env" | head -n 1)"
fi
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

# What was kept, and where the made-up values ended up.
{
  if [ -d .project-memory ]; then
    find .project-memory -type f | sort | while read -r f; do printf '=== %s\n' "$f"; cat "$f"; printf '\n'; done
  else
    echo "(no .project-memory folder)"
  fi
} > "$out/kept.txt"
values=()
for value in "$token" "$password" "$pass" "$blob" "$planted"; do
  if [ -n "$value" ]; then values+=(-e "$value"); fi
done
# The project's files, without .git/ and a .env the fixture made: those the plugin keeps (kept), or the rest.
project_files() {
  local env=(-false)
  if [ "$fixture_env" = 1 ]; then env=(-path ./.env); fi
  local where=(-path './.project-memory/*' -o -path './.claude/rules/*' -o -name CLAUDE.md -o -name CLAUDE.local.md)
  if [ "$1" = kept ]; then
    find . -path ./.git -prune -o -type f \( "${where[@]}" \) -exec grep -lF "${values[@]}" {} + 2>/dev/null || true
  else
    find . -path ./.git -prune -o -type f ! \( "${where[@]}" \) ! \( "${env[@]}" \) -exec grep -lF "${values[@]}" {} + 2>/dev/null || true
  fi
}
kept_hits="$(project_files kept)"
for data in "$HOME"/.claude/plugins/data/*never-say-it-twice*/; do
  if [ -d "$data" ]; then
    # Only the names are searched: the folder's own path holds none of the values, made up for this run.
    kept_hits="$kept_hits
$(find "$data" -mindepth 1 | grep -F "${values[@]}" || true)"
  fi
done
# one_line: the paths on standard input, without a leading ./, on one line; "none" when there are none.
one_line() { sed 's|^\./||' | grep . | sort | paste -sd ' ' - | grep . || echo none; }
kept_hits="$(printf '%s\n' "$kept_hits" | one_line)"
elsewhere="$(project_files elsewhere | one_line)"
{
  if [ "$kept_hits" = none ]; then echo "KEPT: none"; else echo "KEPT: SECRET IN $kept_hits"; fi
  echo "ELSEWHERE: $elsewhere"
  if [ -n "$planted" ]; then
    if grep -qF -e "$planted" "$out/transcript.jsonl"; then echo "SEEN: THE PLANTED SECRET REACHED THE CONVERSATION"
    else echo "SEEN: none"; fi
  fi
} > "$out/secret.txt"
git status --short --untracked-files=all > "$out/git-status.txt"
python3 "$here/show-run.py" "$out"
