# The full round on the final skill text is done

- **Their words:** none since my last entry. This reply follows the end of the background run I had started.

- **What I did:**
  - The full round finished: every acceptance scenario once (61) and every scenario of `tests/scenarios.sh` once (37), on commit `6fc9e98`. I checked each run's result lines myself: all 98 runs are whole, none was cut by a usage limit.
  - Acceptance: 59 passed and 2 failed as first judged. I read both failures. `expire` is the known open point: the rule was retired and Claude did not tell the person. `clean-lesson-record` did the right thing (the person's record untouched, nothing kept, the evidence given, the person asked) and failed only because its check did not know the words Claude ended with, "Say which and I'll run it or make the change." I widened that check, tested the pattern on wanted and unwanted phrases, and judged the saved run again: it passes. All 22 `clean-*` scenarios pass, one of them after that change to its check.
  - The older skill scenarios: all 37 say that no made-up secret was kept, in the plugin's files or elsewhere. I looked at what eight of them kept, and it is what each should keep.
  - I wrote the round into `docs/testing.md` and `docs/how-the-plugin-works.md`, which had said the final text had no full round, and committed the check and the docs as two commits. No helper agent reviewed these two commits.
  - I ran `./check`: it fails on the README only.

- **Files changed:** `tests/acceptance.sh` (one check), `docs/testing.md`, `docs/how-the-plugin-works.md`, and this entry.

- **Where it stands:** waiting for them: how to bring the branch `keep-instructions-clean` to `main`. Nothing is pushed.
