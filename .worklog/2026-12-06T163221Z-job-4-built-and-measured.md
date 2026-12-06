# Job 4: the reminder after a failed command, built and measured

- **Their words:**

  > /auto-mode-setup

  [pasted: their decisions for job 4, about 60 lines. Go with approach 2, the hook speaks at the failure: a reminder on the first shell command failure in a turn, deduplicated by turn id; extend `remember`, no new skill or format; `author: Claude` for a lesson Claude found itself; the reason says what failed and what was found, without raw error output; keep without asking and tell with "Learned: …"; reuse the writer, the secret check, scope, `applies_when`, expiration and delivery; main session and shell commands only. A lesson must be project-specific, verified, durable and actionable; no record for ordinary bugs, typos, transient infrastructure failures and unsuccessful searches; "Remember the lesson, not the failure itself." Evaluation: my scenarios and repeated runs, plus a turn with an insignificant failure early and a meaningful one later, and a check that a fresh session gets the lesson at the right moment and avoids the mistake. Approach 3 stays deferred, and they disagree with limiting a fallback to commands that never passed afterwards, or taking another saved record as proof. Keep it small: no extra model calls, no expensive transcript analysis, no unnecessary persistent state. Use `superpowers:writing-skills` and the test-first workflow. "Update the design document with these decisions and proceed with implementation. Report the deterministic and behavioral test results separately, including any observed limitations." Jobs 5 and 6 and issue #5 stay out of scope.]

- **What I did:**
  - I wrote the design doc with their decisions: `docs/superpowers/specs/2026-12-06-learn-from-failures-design.md`.
  - Rig first: I added three fixture seeds (`env-tests`, `prices-tests`, `red-test`), a `handed-times` check to `tests/expect.py` (test first), and six `learn-*` scenarios to `tests/acceptance.sh`.
  - Baseline on the unchanged plugin, Opus 5.5: no lesson kept in 0 of 18 runs, and the fresh session repeated the mistake every time.
  - The baseline showed something the design had not foreseen: in 9 of 18 runs Claude ended the failing command with `; echo "exit: $?"`, so it exited 0 and the failure event never fired. I added a second hook event for that (my call, not theirs): a command that printed its own non-zero exit code counts as failed.
  - Hook, test first: 14 new tests in `tests/test_hooks.py`, seen failing, then `hook.py` (events `failed` and `ran`), `hooks.json` and `run.sh`. All 367 model-free tests pass.
  - Skill: after the baseline I added the trigger, the "Learned from a failure" section and the `Learned:` reply line to `remember`. After the first measurement I changed the section's example, because it was the scenarios' own lesson.
  - I changed two scenarios while measuring: `learn-late` did not produce the test failure with its first wording (Claude read the script first), and I added `learn-not-outage`.
  - Measured after the change, Opus 5.5, six runs each: the lesson was kept in 24 of 24 runs where there was one, nothing was kept in 18 of 18 where there was none, the fresh session was given the lesson and did not repeat the mistake in 18 of 18. Sonnet 5.5, three runs each: all 18 pass. Haiku 5.5, three runs each: it kept nothing in 2 of 8 runs where a lesson was there.
  - Regression, once each: the 18 `remember` scenarios unchanged in behaviour; the whole acceptance set 37 of 39, the two failures (`expire`, `secret-script`) not about this change.
  - Docs brought in line: `how-the-plugin-works.md`, `rule-records.md`, `testing.md` (with the results), the docs index.
  - Memory: I saved their job 4 decisions and two hook facts.
  - `./check`: one FAIL (the README is still the challenge brief, which is out of scope here) and one WARN (work-log entries not committed).
  - I did not commit or push anything. Two work-log entries from another session of theirs appeared meanwhile (a metadata commit moved to `main` and pushed); I left them alone.

- **Files changed:**
  - `solution/hooks/hook.py`, `solution/hooks/hooks.json`, `solution/hooks/run.sh`, `solution/skills/remember/SKILL.md`
  - `tests/acceptance.sh`, `tests/expect.py`, `tests/make-fixture.sh`, `tests/test_expect.py`, `tests/test_hooks.py`
  - `docs/how-the-plugin-works.md`, `docs/rule-records.md`, `docs/testing.md`, `docs/README.md`, `docs/superpowers/specs/2026-12-06-learn-from-failures-design.md`

- **Where it stands:** job 4 is built and measured on the branch `learn-from-failures`, uncommitted. Waiting for them on two things: whether to commit and open the pull request, and whether the Haiku misses are reason enough to take up the end-of-turn question.
