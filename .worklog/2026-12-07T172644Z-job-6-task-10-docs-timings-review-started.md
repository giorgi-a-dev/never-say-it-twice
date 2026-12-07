# Job 6, Task 10 (first part): timings, docs, and the review started

**Their words:**

go ahead, yes

**What I did:**

- Timings: I added three rows to `tests/time-hooks.py` (a write, a shell command, a refused call) and timed this branch against main on the Linux disk. A first measurement had a read at 2.4 ms more than main; I made reads and searches skip the rule test, and measured again: a read 0.2 ms more, a write 4.5 ms, a shell command 4.7 ms, a refused call 57 ms. The aim was within 5 ms.
- Docs: I rewrote the job 6 parts of `docs/how-the-plugin-works.md` (the three cases in which a call is stopped, the short table, job 6's state, a new section "A rule that keeps being broken", the hold in the section on where a rule arrives, what the plugin is made of, the cost, and a list of limits), added the timings and the test count to `docs/testing.md`, and extended the description line in `hooks.json`.
- I ran every test without a model (506 pass) and committed that part.
- I ran `./check`: one FAIL, the README that is still the challenge brief, which is outside this job; everything else passes.
- I started one helper agent to review the whole branch against the design doc and the plan, read-only, with the plan's review focus. It had not reported back when I wrote this.
- Not done yet: the full scenario round (I hold it until the review's fixes are in), the design doc's "built, and where it differs" section, the push and the pull request.

**Files changed:**

- `solution/hooks/hook.py`, `solution/hooks/hooks.json`
- `tests/time-hooks.py`
- `docs/how-the-plugin-works.md`, `docs/testing.md`

**Where it stands:** not finished: Task 10 is under way. Waiting for the reviewer's report; then fixes, the full round, and the pull request.
