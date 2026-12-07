# Job 6, Task 1: the record carries the form

**Their words:**

Go ahead with preferred approach.
We are at the 81th of percentage of the 5 hour session so I don't think this window will be enough to finish implementation - so after commiting each task pause for my approval whether or not to continue.

**What I did:**

- I carry the plan out myself in this session, as they chose. I committed the plan (its Task 0) and went straight on to Task 1; I pause after Task 1's commit.
- Task 1, tests first: six new tests, seen failing, then the code. `check_rules.Record` now reads the `forbids` block (`edits`, `commands`); `recall.Rule` has the form, whether the rule is a lesson, and the `blocking` lines; the text Claude is given for a rule says what code checks and since when it blocks.
- One addition the plan did not name: a property `Rule.blocks` (has a form and `blocking` is neither empty nor `off`).
- I added the `forbids` section and the two field rows to `docs/rule-records.md`.
- I ran every test without a model before committing.

**Files changed:**

- `solution/skills/recheck/check_rules.py`, `solution/scripts/recall.py`
- `tests/test_recall.py`, `tests/test_check_rules.py`
- `docs/rule-records.md`
- `docs/superpowers/plans/2026-12-07-stop-rule-being-broken.md` (committed as Task 0)

**Where it stands:** waiting for them: Task 1 of 10 is committed; nothing in the hook refuses anything yet. Tasks 2 to 10 remain.
