#!/bin/sh
# facts.sh [project folder]: prints the facts a memory record needs, so none of them is guessed:
# today's date, who is speaking, the branches that exist, the project's instruction files (every
# CLAUDE.md and CLAUDE.local.md, any case, and the .md files in .claude/rules/, with their line
# counts, at most 40, not looking inside .git, .project-memory, node_modules and the like, nor in
# .claude/worktrees, where Claude Code keeps other branches' checkouts, nor deeper than 8 folders),
# and the records already kept.
# The records are printed by the plugin's memory.py, which first cleans out of the store any value
# that looks like a secret; without Python 3 no record is printed. Nothing else is changed. Makes no
# network call. Always exits 0: the remember skill runs this as it loads, and a command that fails
# at that moment stops the whole skill from loading.
case "$0" in */*) here="${0%/*}" ;; *) here="." ;; esac
here="$(cd "$here" 2>/dev/null && pwd)" || here="."  # the folders change below
start="${1:-}"
[ -d "$start" ] || start="$(pwd)"
cd "$start" || exit 0

# The project folder: the nearest folder upward that already has .project-memory/,
# otherwise the top of the git repository, otherwise the folder Claude started in.
root=""
dir="$(pwd)"
while :; do
  if [ -d "$dir/.project-memory" ]; then root="$dir"; break; fi
  [ "$dir" = "/" ] && break
  dir="$(dirname "$dir")"
done
[ -n "$root" ] || root="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
cd "$root" || exit 0

author="$(git config user.name 2>/dev/null)"
[ -n "$author" ] || author="$(id -un 2>/dev/null || echo unknown)"

main="$(git symbolic-ref --quiet --short refs/remotes/origin/HEAD 2>/dev/null | sed 's|^origin/||')"
if [ -z "$main" ]; then
  for b in main master; do
    if git show-ref --verify --quiet "refs/heads/$b" 2>/dev/null; then main="$b"; break; fi
  done
fi

echo "Project folder: $root"
echo "Today: $(date +%Y-%m-%d) ($(date +%A))"
echo "Author: $author"
echo "Main branch: ${main:-unknown}"
echo "Branches: $(git branch -a --format='%(refname:short)' 2>/dev/null | tr '\n' ' ')"

# The instruction files: plain find, links to folders not followed, a link to a file counts (CLAUDE.md ->
# AGENTS.md), a dangling one does not; errors from folders it may not read dropped.
files="$(find . -maxdepth 8 \( -type d \( -name .git -o -name .project-memory -o -name node_modules \
  -o -name vendor -o -name dist -o -name build -o -name target -o -name .venv -o -name venv \
  -o \( -name '.?*' ! -name .claude \) -o -path '*/.claude/worktrees' \) -prune \) -o \
  \( -type f -o -type l \) \( -iname CLAUDE.md -o -iname CLAUDE.local.md -o \( -path './.claude/rules/*' -iname '*.md' \) \) \
  -print 2>/dev/null | sed 's|^\./||' | LC_ALL=C sort 2>/dev/null |
  while IFS= read -r f; do [ -f "$f" ] && printf '%s\n' "$f"; done)"
if [ -z "$files" ]; then
  echo "Instruction files in this project: (none)"
else
  echo "Instruction files in this project:"
  count=0
  while IFS= read -r f; do
    count=$((count + 1))
    if [ "$count" -le 40 ]; then
      lines="$(wc -l 2>/dev/null < "$f" | tr -d ' ')"
      echo "- $f (${lines:-0} lines)"
    fi
  done <<LIST
$files
LIST
  [ "$count" -le 40 ] || echo "- and $((count - 40)) more, not listed"
fi
echo "Records already kept:"
if ! command -v python3 >/dev/null 2>&1; then
  echo "(the kept records are not shown: Python 3 was not found, so they could not be checked)"
elif records="$(python3 -I -B "$here/../../scripts/memory.py" list "$root" 2>/dev/null)"; then
  printf '%s\n' "$records"
else
  echo "(the kept records are not shown: they could not be checked)"
fi
exit 0
