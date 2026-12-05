**Their words:**

> - one side note: I think we have very limited examples for project-wide examples, not only "Use pnpm instead of npm." kind of rule but also some coding general rules like "follow SOLID principals..." or "prefer composition over inheritence" also are good examples I think 
> - Leave full path, no need to change that
>
> [pasted: their approval of the design with three amendments (the start text says outright not to browse the store; no folder in the skill descriptions; task-yes checks that only the relevant record is read), full path for task records, keep the write-first gap and no blocking, "Update the design document accordingly and proceed", about 12 lines]

**What I did:**

- I folded the amendments and the side note into the design, wrote a four-task plan, and built it myself on the branch `rules-only-by-their-routes`, test first.
- Start text (`solution/scripts/recall.py`): no folder named. It ends with the lines from their example, plus a line telling Claude not to look through the store. The headings match their example, and the task line keeps the full path.
- Scenarios: I added checks that Claude touches nothing under `.project-memory/`. `task-yes` now has two other records beside the deploy rule and must read only the deploy record. I also added a `tier-principle` scenario.
- I measured `main` against the branch with the same checks. On `main`, Claude browsed the store in 3 of 6 scenarios; on the branch, in none. `recheck` still started in 18 of 18 of its scenarios after its description dropped the folder.
- I did not change the `remember` skill. Coding principles ("prefer composition over inheritance", SOLID) were already kept project-wide in 4 of 4 runs without a change. I put them into the docs as examples instead.
- The `expire` scenario (the person told about a retired rule) failed on both versions alike, 1 of 3 runs told on each. That is issue #5, so I left it.
- A helper reviewer agent read the whole branch. It reported no critical findings and three important ones:
  - left-out rules under the size cap reached Claude by no route;
  - naming them crowded out the rules themselves;
  - the test rig could not see a Grep or Glob aimed at the store.
- I fixed all three, test first. I re-scored the saved runs with the fixed rig (same verdicts) and reran 8 scenarios on the final wording: 8 of 8 pass. I deferred three minor findings and listed them in the pull request.
- I updated the docs (`how-the-plugin-works.md`, `rule-records.md`, `testing.md`, and a note in the older design). Then I pushed the branch and opened pull request #7.

**Files changed:** `solution/scripts/recall.py`, `solution/skills/recheck/SKILL.md`, `tests/acceptance.sh`, `tests/expect.py`, `tests/test_recall.py`, `tests/test_hooks.py`, `tests/test_expect.py`, `docs/how-the-plugin-works.md`, `docs/rule-records.md`, `docs/testing.md`, `docs/superpowers/specs/2026-12-05-bring-rules-back-design.md`, `docs/superpowers/specs/2026-12-05-rules-only-by-their-routes-design.md` (new), `docs/superpowers/plans/2026-12-05-rules-only-by-their-routes.md` (new), and this entry with the four earlier uncommitted work-log entries.

**Where it stands:** done on my side; waiting for them to review and merge pull request #7.
