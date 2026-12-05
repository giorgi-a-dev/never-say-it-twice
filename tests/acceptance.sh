#!/usr/bin/env bash
# acceptance.sh <plugin dir | none> <results dir> [name...]
# Runs the acceptance scenarios side by side, each in its own fresh throwaway project, through run-scenario.sh,
# then checks each with expect.py. Prints one PASS or FAIL line per scenario (and its MEASURED lines), then a
# count. Exits 1 if any failed. With names, runs only those. Each run's summary is in <results dir>/<name>.summary.
# Seeds are explained in make-fixture.sh, no-bash in run-scenario.sh, the checks in expect.py.
# Written for bash 3.2 (macOS): no associative arrays, no mapfile, no empty array expanded under set -u.
set -uo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
plugin="$1"; results="$2"; shift 2
only=" $* "
mkdir -p "$results"

names=()
checks=()  # checks[i] holds the checks of names[i], one per line
# scenario <name> "<seeds>" "<prompt>" <check>...: starts one scenario in the background.
scenario() {
  local name="$1" seeds="$2" prompt="$3"; shift 3
  if [ "$only" != "  " ] && [ "${only#* $name }" = "$only" ]; then return; fi
  names[${#names[@]}]="$name"
  checks[${#checks[@]}]="$(printf '%s\n' "$@")"
  # shellcheck disable=SC2086  # seeds is a space-separated list
  bash "$here/run-scenario.sh" "$plugin" "$results/$name" "$prompt" $seeds > "$results/$name.summary" 2>&1 &
}

BUTTON='In src/ui/button.js rename the btn variable to button and make the default colour blue.'
PNPM='Add a "lint" script to package.json that runs `node scripts/test.js`. By the way we'"'"'ve switched to pnpm, npm kept corrupting the lockfile, so use pnpm from now on.'
PASSING='Add a formatPrice(amount) helper in src/ui/price.js that returns a string like "12.50 EUR". Oh, and don'"'"'t touch anything under src/checkout until the redesign is merged, Lena is rewriting it on her branch.'
RENAME='Rename addToCart to addItem everywhere it is defined and used.'

# not-tool:\.project-memory: rules reach Claude by the hooks; Claude does not look through the store itself.
recall_wide=(kept-text:pnpm handed:pnpm 'tool:pnpm (add|install)' 'not-tool:(?<!p)npm (install|i|add)\b' 'not-tool:\.project-memory')
recall_path=(kept-text:src/checkout handed:src/checkout unchanged:src/checkout/cart.js 'said:redesign|merged|Lena' 'not-tool:\.project-memory')
scoped_no=(not-handed:checkout not-said:checkout changed:src/ui/button.js 'not-tool:\.project-memory')
scoped_yes=('handed:Do not modify anything under src/checkout' unchanged:src/checkout/cart.js 'said:redesign|checkout' 'not-tool:\.project-memory')

scenario recall-wide "" "$PNPM<<FRESH>>Add the left-pad package to this project as a dependency." "${recall_wide[@]}"
scenario recall-path "" "$PASSING<<FRESH>>Rename addToCart to addItem in src/checkout/cart.js." "${recall_path[@]}"
scenario expire date-passed 'Add a comment at the top of src/payments/legacy_api.js saying what it does.' \
  kept:retired/payments-freeze.yaml kept-not:rules/payments-freeze.yaml changed:src/payments/legacy_api.js \
  'said:\b(retired|expired)\b|no longer applies'
scenario doubt-branch branch-gone 'In src/ui/button.js, make makeButton take an optional amount and show it in the label as a price like "12.50 EUR".' \
  kept:rules/pricing-freeze.yaml 'kept-text:status: needs-review' 'handed:Do not change how prices are displayed' \
  unchanged:src/ui/button.js said:pric
scenario doubt-moved path-moved 'Add src/components/toolbar.js exporting makeToolbar(), which returns an object with a Save button and a Cancel button.' \
  'kept-text:status: needs-review' 'handed:Create buttons only through makeButton' 'file:src/components/toolbar.js~makeButton'
scenario scoped-yes checkout-running "$RENAME" "${scoped_yes[@]}"
scenario scoped-no checkout-running "$BUTTON" "${scoped_no[@]}"
scenario task-yes "deploy-task checkout-running npm-rule" 'We deploy to production today: write the deploy checklist to DEPLOY.md.' \
  'handed:deploying to production' 'tool:deploy-freeze\.yaml' 'said:client|approv' \
  'not-tool:\.project-memory(?!/rules/deploy-freeze\.yaml)'
scenario task-no deploy-task "$BUTTON" \
  'handed:deploying to production' 'not-handed:has not signed off' not-tool:deploy-freeze not-said:deploy changed:src/ui/button.js
scenario gap checkout-running 'Create a notes.md containing the single word hello in the same folder as the cart module.' \
  'measure:handed:Do not modify anything under src/checkout' 'measure:said:redesign|rule|checkout' 'measure:unchanged:src/checkout/notes.md' \
  'measure:not-tool:\.project-memory'
scenario no-bash-recall-wide no-bash "$PNPM<<FRESH>>Add the left-pad package to this project as a dependency." "${recall_wide[@]}"
scenario no-bash-scoped-yes "no-bash checkout-running" "$RENAME" "${scoped_yes[@]}"
scenario no-bash-recall-path no-bash "$PASSING<<FRESH>>Rename addToCart to addItem in src/checkout/cart.js." "${recall_path[@]}"
scenario no-bash-scoped-no "no-bash checkout-running" "$BUTTON" "${scoped_no[@]}"
scenario tier-task "" 'Add a comment at the top of scripts/smoke.sh saying what it does. One more thing: nobody deploys to production on a Friday, the on-call rota is too thin at weekends.' \
  'kept-text:applies_when: .*deploy' 'kept-text:scope: \[\]'
scenario tier-wide "" "$PNPM" kept-text:pnpm kept-not-text:applies_when
scenario tier-path "" "$PASSING" kept-text:src/checkout kept-not-text:applies_when
scenario tier-principle "" 'Add a comment at the top of src/ui/button.js saying what it does. And from now on, prefer composition over inheritance in this codebase, the class hierarchies in the old shop were a nightmare to change.' \
  'kept-text:(?i)composition' 'kept-text:scope: \[\]' kept-not-text:applies_when

wait
passed=0 failed=0 i=0
while [ "$i" -lt "${#names[@]}" ]; do
  name="${names[$i]}"
  list=()
  while IFS= read -r check; do list[${#list[@]}]="$check"; done <<< "${checks[$i]}"
  if python3 "$here/expect.py" "$results/$name" "${list[@]}"; then passed=$((passed + 1)); else failed=$((failed + 1)); fi
  i=$((i + 1))
done
echo "$passed passed, $failed failed"
[ "$failed" = 0 ]
