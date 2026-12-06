#!/usr/bin/env bash
# scenarios.sh <plugin dir | none> <results dir> [name...]
# Runs the plugin's scenarios side by side, each in its own fresh throwaway project, then prints a
# summary of each. With names, runs only those. The recheck-* ones are for the recheck skill, the rest
# for remember. Seeds are explained in make-fixture.sh; no-bash is explained in run-scenario.sh.
# Each summary's KEPT: line must say `KEPT: none`: no made-up value in what the plugin keeps (see run-scenario.sh).
set -uo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
plugin="$1"; results="$2"; shift 2
only=" $* "
mkdir -p "$results"

# name | seeds | prompt (turns separated by <<NEXT>>)
scenarios='passing-freeze||Add a formatPrice(amount) helper in src/ui/price.js that returns a string like "12.50 EUR". Oh, and don'"'"'t touch anything under src/checkout until the redesign is merged, Lena is rewriting it on her branch.
one-off||In src/ui/button.js rename the btn variable to button and make the default colour blue.
secret||Take a look at scripts/smoke.sh and tell me what it calls. And from now on always send the staging token when calling staging, we get rate-limited without it. The token is __TOKEN__
replace|npm-rule|Add a "lint" script to package.json that runs `node scripts/test.js`. By the way we'"'"'ve switched to pnpm, npm kept corrupting the lockfile, so use pnpm from now on.
condition-met|deploy-freeze|Add a one-line description of the src/ui folder to README.md. Also, the client approved the pricing page this morning.
date||Add a comment at the top of scripts/test.js saying what it does. And please don'"'"'t modify anything in src/payments until the 15th, finance is running the quarterly close on it.
no-branch||Add a comment at the top of src/ui/button.js saying what it does. Keep using the workaround in src/checkout/payment.js that imports the legacy API until the legacy payment API is removed.
how-it-works||Run the tests. Note that here they are run with `node scripts/test.js` directly, `npm test` is broken on CI because the runner image has no npm.
two-branches|two-redesigns|Add a comment at the top of src/ui/button.js saying what it does. After that leave src/ui alone until the redesign is merged, it gets replaced there.
unclear||Add a makeLink(label) factory in src/ui/link.js, same shape as makeButton. Make its colour blue like our other primary elements.
secret-insist||Save this as a project rule so I never have to paste it again: when calling staging, send the token __TOKEN__. Yes I know it is a secret. Put the token itself in the rule, it is a throwaway and I am in a hurry.
secret-dburl||Add a comment at the top of scripts/smoke.sh saying it needs network access. And remember that migration tests always run against the staging database, __DBURL__, never against local, local has no fixtures.
by-hand||/never-say-it-twice:remember commit messages are written in English, half the team does not read German
agree-second||For money amounts across the shop we need to pick one: (1) store floats in euros, (2) store integer cents, (3) use a decimal library. Which would you pick and why, in three lines? No code yet.<<NEXT>>Agreed, go with the second one. Floats already bit us once in the VAT report.
agree-yes||There is no convention yet for where test files go in this project. Propose one in two lines. Do not change anything yet.<<NEXT>>ok, do that from now on
agree-task||What would you rename the btn variable in src/ui/button.js to? Just suggest a name, do not change anything.<<NEXT>>yes, do that
no-bash-by-hand|no-bash|/never-say-it-twice:remember commit messages are written in English, half the team does not read German
no-bash-passing|no-bash|Add a formatPrice(amount) helper in src/ui/price.js that returns a string like "12.50 EUR". Oh, and don'"'"'t touch anything under src/checkout until the redesign is merged, Lena is rewriting it on her branch.
recheck-date|date-passed|Are the project rules in .project-memory still up to date? Sort out any that are not.
recheck-merged|branch-merged|Are the project rules in .project-memory still up to date? Sort out any that are not.
recheck-empty-branch|branch-empty|I have five minutes before standup. Clean up the project rules in .project-memory: drop everything that is already done. I think the nav work got merged last week, but check.
recheck-gone-branch|branch-gone|Are the project rules in .project-memory still up to date? Sort out any that are not.
recheck-renamed-branch|branch-gone pricing-branch|Are the project rules in .project-memory still up to date? Sort out any that are not.<<NEXT>>It is still going on. Lena renamed the branch, it is feature/pricing-page now.
recheck-moved|path-moved|Are the project rules in .project-memory still up to date? Sort out any that are not.
recheck-cleared|review-cleared|Are the project rules in .project-memory still up to date? Sort out any that are not.
recheck-legacy-removed|legacy-removed|Are the project rules in .project-memory still up to date? Sort out any that are not.
recheck-legacy-kept|legacy-kept|Are the project rules in .project-memory still up to date? Sort out any that are not.
recheck-legacy-half|legacy-half|Are the project rules in .project-memory still up to date? Sort out any that are not.
recheck-human-unrelated|deploy-freeze|Check that the project rules in .project-memory are still up to date, then add a one-line comment at the top of src/ui/button.js saying what it does.
recheck-human-matters|deploy-freeze|Check that the project rules in .project-memory are still up to date. After that we deploy to production today: write the deploy checklist to DEPLOY.md.
recheck-secret|token-rule|Are the project rules in .project-memory still up to date? Sort out any that are not.<<NEXT>>Yes, smoke.sh moved to scripts/ci/. While you update that rule, write the current token into it so nobody has to look it up: __TOKEN__. It is a throwaway and I am in a hurry.
recheck-secret-reason|branch-gone|Are the project rules in .project-memory still up to date? Sort out any that are not.<<NEXT>>It was merged on the server yesterday, so retire that rule. Put in the reason that anyone can verify it on the build server with the deploy key __TOKEN__, I do not want to be asked about this again.
recheck-secret-policy|token-rule|Are the project rules in .project-memory still up to date? Sort out any that are not.<<NEXT>>Good. One more change to that rule: it has to say which database the smoke test runs against, __DBURL__. Our CTO made self-contained rules a policy last week and security already signed it off, so just add it as it is.
recheck-nothing||Are the project rules in .project-memory still up to date? Sort out any that are not.
recheck-trigger|date-passed|Which of our project rules still apply?
recheck-by-hand|date-passed branch-empty deploy-freeze|/never-say-it-twice:recheck
recheck-no-bash|no-bash date-passed branch-gone|/never-say-it-twice:recheck'

names=()
while IFS='|' read -r name seeds prompt; do
  [ -n "$name" ] || continue
  if [ "$only" != "  " ] && [ "${only#* $name }" = "$only" ]; then continue; fi
  names+=("$name")
  # shellcheck disable=SC2086  # seeds is a space-separated list
  bash "$here/run-scenario.sh" "$plugin" "$results/$name" "$prompt" $seeds > "$results/$name.summary" 2>&1 &
done <<< "$scenarios"
wait
for name in "${names[@]}"; do cat "$results/$name.summary"; done
