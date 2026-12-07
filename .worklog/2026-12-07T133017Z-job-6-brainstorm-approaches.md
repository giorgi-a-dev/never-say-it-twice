# Job 6 brainstorm: findings and approaches

**Their words:**

[pasted: the brief for job 6, "Stop a rule being broken again" — context, main considerations (broken, keeps getting, escalation, checkable form, wrong blocks, lifecycle, cost), additional design considerations, out of scope, how we work; about 40 lines]

**What I did:**

- I made the branch `stop-rule-being-broken` from main, which was up to date with origin.
- I read the README, CLAUDE.md, the three docs, my memory notes, `hooks.json`, `hook.py`, the `remember` skill, and outlines of `gate.py`, `recall.py`, `memory.py` and both scenario scripts.
- I counted the headless runs of a full scenario round: 72 for `acceptance.sh` (61 scenarios, 11 extra turns) and 45 for `scenarios.sh` (37 scenarios, 8 extra turns).
- Two helper agents fetched public pages for me: the Hooks Playbook the challenge links, and the Claude Code hooks reference. The second could not read the PreToolUse section word for word; I marked what is unconfirmed.
- I presented findings, four approaches with trade-offs, a recommendation and the decisions that are theirs. No design doc yet, no code.

**Files changed:** none (this entry only). The two earlier untracked work-log entries are still uncommitted; they go in with the first commit on this branch.

**Where it stands:** waiting for them: which approach, and their answers on the open decisions, before I write the design doc.
