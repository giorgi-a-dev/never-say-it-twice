# Job 6, Task 6: the one witnessed attempt, and what the person named

**Their words:**

go ahead

**What I did:**

- I checked first that the branch was clean and the ledger stood at Task 5, since the session had been restarted.
- Task 6, tests first: 14 tests added to `tests/test_hooks_rules.py`. Ten failed before the code; four say what must not happen and passed already.
- `hook.py`: when a kept rule has a form, the prompt hook notes which paths under that rule's scope and which of its forbidden commands the person's message names, for the current message and the one before. A folder that is the rule's whole scope is not noted.
- `hook.py`: a call that matches the form of a rule Claude had been given, that does not block yet and was not named, is let through once; the hook makes the rule blocking through the writer's `block` and tells Claude with the call's result. A rule set back to a reminder (`blocking: off`) and a lesson are not made blocking. When the record cannot be changed, Claude is told that instead and the rule stays a reminder.
- Two small departures from the design's wording: the reminder says "It was let through this once" where the design said "The call ran this once" (the hook speaks before the call runs); and there is a second closing for the case that the record could not be changed.
- I updated `docs/how-the-plugin-works.md`: the witnessed attempt, job 6's state, and the narrow exception to "never writes your message anywhere".
- I ran every test without a model before committing: 490 pass.

**Files changed:**

- `solution/hooks/hook.py`
- `tests/test_hooks_rules.py`
- `docs/how-the-plugin-works.md`

**Where it stands:** waiting for them: Task 6 of 10 is committed. Task 7 (exceptions for a rule that blocks, and no change to a rule in the turn it refused) is the last code task before the scenarios, which use headless runs.
