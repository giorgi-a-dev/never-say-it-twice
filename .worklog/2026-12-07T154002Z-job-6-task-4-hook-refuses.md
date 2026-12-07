# Job 6, Task 4: the hook refuses a blocking rule's call

**Their words:**

[the output of the /context command: 375k of 800k tokens used, a table by category; about 60 lines]

go ahead

**What I did:**

- Task 4, tests first: 18 tests in a new file, `tests/test_hooks_rules.py`, seen failing, then the code in `solution/hooks/hook.py`.
- The tool hook now refuses a call that the form of a blocking rule matches: a change inside the rule's scope by a file tool or a plainly writing shell command, or a shell command that starts with a forbidden command. The refusal names the rule, why, who, what matched, how it ends and how the person lifts it. Before refusing, the plain check is asked whether the rule's day was reached or its branch merged; then the rule is retired and the call goes on. A lesson of Claude's never blocks; a rule in needs-review or with a missing scope path still does; a helper agent is refused too. An error in this part lets the call go on.
- Three of my tests were wrong at first, and I corrected the tests, not the code: two passed the working folder to the test helper instead of into the hook's input, and one expected a path reached through `cd` to be seen, which the design lists as a limit. That limit now has a test of its own.
- I put the tests in a new file instead of `tests/test_hooks.py`, which the plan named: that file has 1,586 lines.
- I updated `docs/how-the-plugin-works.md` (the plugin now refuses in this one case; job 6 marked as being built) and `docs/testing.md` (the new test file).
- I ran every test without a model before committing: 461 pass.

**Files changed:**

- `solution/hooks/hook.py`
- `tests/test_hooks_rules.py` (new)
- `docs/how-the-plugin-works.md`, `docs/testing.md`

**Where it stands:** waiting for them: Task 4 of 10 is committed. A record becomes blocking only through the writer's `block` verb so far. Tasks 5 (the hold), 6 (the witnessed attempt), 7 (exceptions) are next, then the scenarios and the skill text.
