# Job 6: the implementation plan

**Their words:**

I approve. proceed with the plan

**What I did:**

- I read the parts of the code the plan has to name exactly: the writer (`memory.py`), the record parser and the plain check (`check_rules.py`), the gate's writer handling, the loader's matching, the test helpers, the fixture seeds and the acceptance script.
- I wrote the plan `docs/superpowers/plans/2026-12-07-stop-rule-being-broken.md`: eleven tasks (0 to 10), tests first in each. A new module `solution/scripts/enforce.py` for the matching, three writer verbs, four steps in the tool hook, 14 scenarios, the skill text with `superpowers:writing-skills`, then timings, docs and the full round.
- I checked the plan against the design doc myself and corrected what did not fit together (the shape of a match, how an exception is looked up, one garbled test line).
- No plugin code is written.

**Files changed:**

- `docs/superpowers/plans/2026-12-07-stop-rule-being-broken.md` (new, not committed: Task 0 of the plan commits it with this entry)

**Where it stands:** waiting for them: to read the plan and say how it is carried out (a helper agent per task with a review after each, or me in this session with one review at the end).
