# Issue #1: design approved, implementation plan written

**Their words:**

approved, go with your recommendation on the missing transcript

**What I did:**

- I marked the design approved and wrote their decision into it: with no transcript file, the "said earlier" detector finds nothing and the other three decide; a transcript that is there but cannot be read is a failure of the guard and the write is refused.
- I noted the approval and that decision in my memory notes.
- I read the existing plan, the test helpers, the fixture maker and the scenario runners, so the plan names real helpers and commands.
- I wrote the implementation plan: `docs/superpowers/plans/2026-12-06-never-keep-a-secret.md`, 13 tasks (the detector in two tasks, the writer, the sweep, the check and loader going through the writer, the gate, the tool hook, session start and end of turn, the test rig and new scenarios, the two skills, the measurements, the docs and the pull request).
- I reviewed the plan against the design myself and fixed what I found: a line that tripped the secret pattern of `./check`, a missing test for a writer call with more in it, a muddled check for the planted-secret scenario, and two interface notes. `./check` reports no secrets.
- I built nothing and changed no file of the plugin. Nothing is committed.

**Files changed:**

- `docs/superpowers/specs/2026-12-06-never-keep-a-secret-design.md` (status and the transcript decision)
- `docs/superpowers/plans/2026-12-06-never-keep-a-secret.md` (new)

**Where it stands:** waiting for them. They need to read the plan and choose how it is carried out (a helper agent per task with a review after each, or me doing every task in this session) before any building starts.
