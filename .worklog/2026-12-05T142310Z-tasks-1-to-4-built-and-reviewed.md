# Bring the rules back: tasks 1 to 4 built and reviewed, task 5 running

- **Their words:**

  I'm good, go with fresh agent per task

- **What I did:**
  - I committed the design, the plan, the `CLAUDE.md` note and the work log entries so far on the branch `bring-rules-back` (commit 4229b3d).
  - I ran the plan with one helper agent per task and a separate reviewer agent after each, and kept a progress ledger outside git. I wrote no plugin code myself.
  - Task 1 (a Sonnet agent): `check_rules.py` gained `check_all()`, which gives a caller what the check did as data. A reviewer agent approved it. I ran the test file myself: 65 tests pass (the 62 old ones unedited).
  - Task 2 (a Sonnet agent): the new loader `solution/scripts/recall.py` sorts rules into tiers and prints the session-start text; it also added a `.gitignore` for `__pycache__/`. A reviewer agent approved it and noted that the shortening under the size cap did not follow the design. I ruled that the next task fixes it.
  - Task 3 (a Sonnet agent): the loader finds the path rules for a path or a text, and the shortening now follows the design. A reviewer agent approved it and noted that the text handed over on a tool call had no cap. I ruled that task 4 fixes it. I ran the loader's tests myself: 39 passed at that point.
  - Task 4 (an Opus agent): `solution/hooks/hooks.json`, `run.sh` and `hook.py`, with 25 tests, and the cap on the handover. It ran one live check in headless Claude: asked which package manager the project uses, Claude answered npm from the kept rule. A reviewer agent (Opus) found two things: the text printed on resume had no cap, and Python wrote cache files into the plugin folder. I sent those back with a third from the design (the tool hook touched its state folder in projects with no rules). The implementer fixed all three with tests; a second reviewer agent confirmed the fixes. The implementer reported 43 loader tests and 27 hook tests passing; I have not rerun those two files myself since the fix.
  - Task 5 (an Opus agent) is running: the test rig changes and two rounds of the fifteen acceptance scenarios through headless Claude. It had not reported when I replied.
  - One thing I got wrong and corrected: I had told every helper agent to sign its commits as Claude Fable 5.2. Seven commits written by Sonnet and Opus agents carry that line. I did not rewrite them, because the hand-in forbids rewriting history; later agents use their own line.

- **Files changed:**
  - `solution/skills/recheck/check_rules.py`
  - `solution/scripts/recall.py` (new)
  - `solution/hooks/hooks.json`, `solution/hooks/run.sh`, `solution/hooks/hook.py` (new)
  - `tests/test_check_rules.py`, `tests/test_recall.py` (new), `tests/test_hooks.py` (new)
  - `.gitignore` (new)
  - Committed earlier in this stretch: `CLAUDE.md`, `docs/superpowers/`, `.worklog/`

- **Where it stands:** not finished. Tasks 1 to 4 of 8 are done and reviewed. Task 5 is running; tasks 6 (the `remember` change), 7 (acceptance and regression) and 8 (pull request) are still to do.
