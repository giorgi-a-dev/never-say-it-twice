# Issue #5: the notice built and measured, the branch review running

**Their words:**

> Approved, proceed with the plan and the build

**What I did:**

- I wrote the plan, `docs/superpowers/plans/2026-12-08-show-retirement-notice.md` (five tasks), and built it myself in this session, test first, on the branch `show-retirement-notice`. They had asked for the plan and the build in one go, so I did not stop between the two.
- Task 1: `recall.py` no longer asks Claude to announce a retirement (their sentence instead) and has the notice's lines and shortening; `check_rules.py` reports where a retired record went.
- Task 2: `hook.py`: session start leaves an empty marker per retired record in the session's state folder; the prompt hook shows the lines to the person as `systemMessage`, built from the records in `retired/` and checked for secrets, and removes the markers.
- Task 3: `hook.py`: a rule retired at a tool call of the main session is shown at once on the tool hook's answer; from a helper agent's call a marker is left.
- Task 4: the rig got `shown:` and `not-shown:` checks; `expire` passes on the plugin's own line and only measures whether Claude mentions the retirement; `recall-wide` checks that nothing is shown.
- Task 5: I ran all 541 tests without a model (pass) and `./check` (all good). I ran `expire` five times and `recall-wide` once through headless Claude: `expire` passed 5 of 5 with the plugin's line in the transcript, Claude's reply mentioned the retirement in 0 of 5, `recall-wide` passed. I also ran the real plugin in a terminal through tmux on a test project in the scratch folder: the line stood under the first message of a new session, and, after I added a second ended rule and resumed with `--continue`, under the next message and not the one after.
- I updated `docs/how-the-plugin-works.md`, `docs/testing.md`, `README.md`, the description in `hooks.json`, and added "changed later" notes to the two earlier designs and an as-built part to this change's design.
- Three calls I made while building, written in the design's as-built part: no fallback when the plugin's state folder cannot be written (nothing is shown then); a retired record without a reason is shown with "no reason written"; a hold or refusal by another rule carries the message too.
- I started a helper agent to review the whole branch, read-only. It had not reported back when I wrote this entry.

**Files changed:**

- `solution/hooks/hook.py`, `solution/hooks/hooks.json`, `solution/scripts/recall.py`, `solution/skills/recheck/check_rules.py`
- `tests/test_hooks.py`, `tests/test_hooks_rules.py`, `tests/test_recall.py`, `tests/test_check_rules.py`, `tests/test_expect.py`, `tests/expect.py`, `tests/show-run.py`, `tests/acceptance.sh`
- `README.md`, `docs/how-the-plugin-works.md`, `docs/testing.md`
- `docs/superpowers/plans/2026-12-08-show-retirement-notice.md` (new), `docs/superpowers/specs/2026-12-08-show-retirement-notice-design.md`, `docs/superpowers/specs/2026-12-05-bring-rules-back-design.md`, `docs/superpowers/specs/2026-12-07-stop-rule-being-broken-design.md`
- `.worklog/2026-12-08T085803Z-issue-5-notice-built-and-measured-review-running.md` (this entry)

**Where it stands:** not finished: the build is committed on the branch (seven commits), not pushed. The review of the branch is running; after it I fix what it finds, push, and open the pull request for them to merge.
