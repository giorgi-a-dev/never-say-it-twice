# Bring the rules back: tasks 5 to 7, whole-branch review, fix wave

- **Their words:**

  (no new message from them; they put my waiting command into the background, and this reply reports where things are)

- **What I did:**
  - I kept running the plan with one helper agent per task and a reviewer agent after each. I wrote no plugin code myself.
  - Task 5 (an Opus agent): the test rig got `<<FRESH>>` for a later session, hook output in the run summary, `tests/expect.py` and `tests/acceptance.sh` with fifteen scenarios, and two seeds. It ran the fifteen once against main's plugin (4 passed, and it said why those four prove nothing) and once against the branch (14 passed). A reviewer agent approved it.
  - Task 6 (an Opus agent): the `remember` skill writes `applies_when` for a rule about an occasional activity. It reported the three tier scenarios passing and the 18 `remember` scenarios as expected, each run once. A reviewer agent approved it.
  - Task 7 (an Opus agent): two full acceptance runs (13 of 15 each), the 37 older scenarios once, a wording change so that a rule retired at session start is told to the person, and a probe of `/compact` and `/clear`. It reported: records and what the person is told as on main in all 37; "secret written nowhere" in all 37; the person told about a retirement in 2 of 3 runs after the change; the start text printed again after compact and after clear. A reviewer agent approved it and opened three saved summaries to confirm the 2 of 3.
  - I ran the four no-model test files myself after task 7: 65, 43, 27 and 20 tests passed.
  - A reviewer agent on the most capable model read the whole branch. No critical finding; five important ones: pattern scopes such as `**/*.sql` were slow (1.4 s per tool call on a 300,000-file project) and matched wrongly, a slow check could leave session start printing nothing, work started inside a scoped folder missed the rule, and the test check for "the person was told" could pass on the word "prepended". It also disagreed with one of my rulings (leaving that check as it was); I reversed it.
  - One fix agent (Opus) fixed the findings I chose, in six commits, and ran six scenarios once after them: all six passed. It measured the tool hook at 35 ms where it was 1,046 ms. I ran the four test files myself afterwards: 67, 55, 35 and 21 passed.
  - A reviewer agent re-read the fixes: all seventeen addressed, and one regression introduced by the new matcher: a file named in a prompt as `@src/checkout/cart.js` no longer brings its rule up. It also found three smaller problems.
  - I started one more fix agent (Opus) for those four. It had not reported when I replied; one test file shows as changed and uncommitted, which is its work in progress.
  - The helper that did the whole-branch review told me it deleted some scratch folders in the session's temporary folder without listing them first. Nothing in the repo was affected.
  - A helper reported that the account's usage showed overage as rejected during task 7, so I have kept further headless Claude runs to a minimum.

- **Files changed** (all committed on `bring-rules-back` except this entry and the fix in progress):
  - `solution/scripts/recall.py`, `solution/hooks/hook.py`, `solution/hooks/run.sh`
  - `solution/skills/recheck/check_rules.py`, `solution/skills/remember/SKILL.md`
  - `tests/run-scenario.sh`, `tests/show-run.py`, `tests/make-fixture.sh`, `tests/expect.py` (new), `tests/acceptance.sh` (new), `tests/test_expect.py` (new), `tests/test_recall.py`, `tests/test_hooks.py`, `tests/test_check_rules.py`

- **Where it stands:** not finished. Waiting for the last fix agent; then a short re-read of its change, the tests once more, and the pull request. Nothing is pushed.
