# Job 6, Task 7: exceptions, and no change in the turn that was refused

**Their words:**

go ahead

**What I did:**

- Task 7, tests first: 16 tests added to `tests/test_hooks_rules.py`. Twelve failed before the code; four say what must not happen and passed already.
- `hook.py`: the writer's `except` call is decided by the hook. It is granted only for a forbidden command, or a path under the rule's scope, that the person's current message or the one before names. A path is excepted for the session, a command for the turn; the rule's record is not touched. A call an exception covers is neither refused nor counted.
- `hook.py`: after a rule refused a call, the writer's `keep`, `replace`, `retire`, `unblock`, `activate` and `review` on that rule's record are refused for the rest of that turn. `except` and `block` are not. Without a turn id nothing is held up.
- `hook.py`: after a compaction the exceptions and the note of what the person named are kept; after a clear or a new session they are gone.
- Two things beyond the plan: an exception asked for something the rule does not forbid gets its own refusal text ("the rule … does not forbid …, so there is nothing to except"); and an `except` on a record with no form is let through to the writer, which says so itself.
- I updated `docs/how-the-plugin-works.md`: exceptions, the refused turn, and the new state files.
- I ran every test without a model before committing: 506 pass.

**Files changed:**

- `solution/hooks/hook.py`
- `tests/test_hooks_rules.py`
- `docs/how-the-plugin-works.md`

**Where it stands:** waiting for them: Task 7 of 10 is committed, and with it the code of job 6. Still to do: Task 8 (the scenarios and their baseline, about 17 headless runs), Task 9 (the skill text, about 17 runs again plus about 12), Task 10 (timings, docs, the full round of about 137 runs, the hand-in check, the pull request).
