# Job 6, Task 3: the writer checks the form, and block, unblock, except

**Their words:**

go ahead

**What I did:**

- Task 3, tests first: 18 new tests for the writer and one for the gate, seen failing, then the code.
- `memory.py`: `keep` and `replace` check a `forbids` block and refuse one on a lesson; the new verbs `block` and `unblock` write the two `blocking` lines right after the form; `except` changes nothing and says what was excepted; `keep` carries a record's blocking lines over when instruction, scope and `applies_when` stay as they were, refuses a blocking record sent without its form, and drops the lines when the rule changed.
- `gate.py` knows the three new verbs as the writer's call. Until Task 7 the hook approves an `except` call like any other writer call; it changes nothing.
- Two things beyond the plan: a `forbids` block with no line under it is refused ("forbids has no edits or commands line."); and `keep` takes a record sent back with exactly the blocking lines it already has, because that is how the record is listed to Claude. Blocking lines that differ are refused as planned.
- The second of those I coded together with the rest and wrote its test right after, not before.
- I added the blocking states, the three verbs and the `keep` rules to `docs/rule-records.md`.
- I ran every test without a model before committing: 443 pass.

**Files changed:**

- `solution/scripts/memory.py`, `solution/hooks/gate.py`, `solution/skills/remember/memory.sh`, `solution/skills/recheck/memory.sh`
- `tests/test_memory.py`, `tests/test_gate.py`
- `docs/rule-records.md`

**Where it stands:** waiting for them: Task 3 of 10 is committed. The hook still refuses nothing because of a rule; that starts with Task 4.
