#!/bin/sh
# facts.sh [project folder]: prints the facts a memory record needs, so none of them is guessed:
# today's date, who is speaking, the branches that exist, and the records already kept.
# Reads only. Makes no network call.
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
echo "Records already kept:"
found=0
for f in .project-memory/rules/*.yaml; do
  [ -f "$f" ] || continue
  found=1
  echo "--- $f"
  cat "$f"
done
[ "$found" = 1 ] || echo "(none)"
