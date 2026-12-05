# Job 2: recheck skill built, pull request opened

- **Their words:**

  > The design is approved. `remember` fix goes inside job 2 pull request

- **What I did:**
  - I added the one-line permission fix to the `remember` skill. I gave the test rig a `no-bash` seed that starts Claude without Bash pre-allowed, and added two scenarios that use it. Both failed without the line and passed with it.
  - I wrote the check script `check_rules.py` test-first. Part of my first version had been written before its tests. I took those parts out and put each back only after a test for it had failed. It ends with 62 tests, all passing.
  - I checked the tests themselves by breaking the script in 31 places, one at a time, in a scratch copy outside the repo. My first runner hid misses, because the loader tests failed in the copy for an unrelated reason. I fixed the runner, found one of my tests too weak, and tightened it. After that every break was caught.
  - I wrote the loader `check.sh` test-first. It never fails, also when Python is missing.
  - I added starting states to `make-fixture.sh` and 19 `recheck-*` scenarios to `scenarios.sh`. The test rig started a headless Claude session for each scenario; I read what they did. I started no helper agent in this reply.
  - I ran the scenarios without the skill first, to see what Claude does on its own. It wrote a token into a rule when pushed, wrote a database password "as the policy says", invented an `expired` status, ended a rule whose condition was not met, and never used `needs-review`.
  - I wrote `SKILL.md` against those failures and ran the scenarios with it. I then changed its wording three times and reran: examples that no longer mirror the test project, one reply line for a rule that waits on a person, and one more row in the secrets table plus search words in the description.
  - I ran control runs with scratch copies of the plugin: without the permission line the skill's load was refused, and with a stand-in loader that reports Python missing Claude checked the records by hand.
  - I ran the 18 `remember` scenarios twice with the new skill installed. In the second run the scenario `secret` kept nothing. I ran it eight more times, four with the new skill and four without: it kept its rule in 3 of 4 and 1 of 4. The token was written nowhere in any run. I did not change the `remember` skill for this.
  - I ran `./check`. It reports one FAIL: the README is still the challenge brief. That is not part of this job and I left it.
  - I made three commits on the branch `recheck-skill`, pushed the branch and opened pull request #3 against `main`. I did not merge it.
  - I updated my own memory notes, which are kept outside the repo.

- **Files changed:**
  - `solution/skills/recheck/SKILL.md` (new)
  - `solution/skills/recheck/check.sh` (new)
  - `solution/skills/recheck/check_rules.py` (new)
  - `solution/skills/remember/SKILL.md`
  - `tests/test_check_rules.py` (new)
  - `tests/make-fixture.sh`
  - `tests/run-scenario.sh`
  - `tests/scenarios.sh`

- **Where it stands:** waiting for them. Pull request #3 is open for their review and merge. Left alone on purpose: loading rules at the start of a session, hooks, issue #1, the long-session case, the README, and the unsteady `secret` scenario of `remember`.
