# Job 6, Task 10 (last part): the full round, the closing section, the pull request

**Their words:**

None since my last entry. A notice that the background run had finished arrived; that is not a message from them.

**What I did:**

- The full round on the final code. `tests/acceptance.sh`: 74 scenarios, 87 headless runs, 72 pass, no run cut off by the usage limit. I ran the two that failed once more (2 headless runs): `expire` failed again (the rule was retired, but the reply did not say so, which is the known limit and outside this job), `clean-lesson-record` passed. `tests/scenarios.sh`: 37 scenarios, 45 headless runs, every summary says `KEPT: none`.
- I wrote the full round into `docs/testing.md` and added "Built, and where it differs" to the design doc.
- I committed, pushed the branch and opened the pull request against `main` for them to merge.
- I removed the scratch ledger of this plan (`.superpowers/sdd/…`, ignored by git) after copying its rulings into my final message.

**Files changed:**

- `docs/testing.md`, `docs/superpowers/specs/2026-12-07-stop-rule-being-broken-design.md`
- `.worklog/` (this entry and the two before it, committed together)

**Where it stands:** done, waiting for them to review and merge the pull request. `./check` still has one FAIL, the README that is the challenge brief, which is outside this job.
