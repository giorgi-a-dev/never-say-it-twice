#!/usr/bin/env bash
# without-secrets-sections.sh <dest>: copies the plugin (solution/) to <dest> and removes from both SKILL.md
# files the section from the line `## Secrets` up to the next line starting `## `. The scenarios run against
# such a copy show what the code check stops by itself, without the skills' words about secrets.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
dest="$1"
mkdir -p "$dest"
cp -R "$here/../solution/." "$dest/"
for skill in "$dest"/skills/*/SKILL.md; do
  # A skill without the section would make the copy prove nothing: say so rather than go on.
  if ! grep -q '^## Secrets' "$skill"; then echo "no ## Secrets section in $skill" >&2; exit 1; fi
  awk '/^## Secrets/ { skip = 1; next } skip && /^## / { skip = 0 } !skip' "$skill" > "$skill.new"
  mv "$skill.new" "$skill"
done
