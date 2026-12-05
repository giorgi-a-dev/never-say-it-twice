# Bring the rules back: design approved, CLAUDE.md note, plan written

- **Their words:**

  Go with option 2. Leave the existing behavior unchanged.

  My intention is that `.project-memory/` and its rule records are source-controlled alongside the codebase. Project memory is versioned project knowledge, not an independent store shared across branches. Switching to an older branch where the relevant code didn't exist would normally also mean that its associated rules are absent.

  I don't consider the remaining edge cases significant enough to justify reopening job 2. Let's not introduce additional complexity to accommodate them.

  Add a short note to `CLAUDE.md` establishing that project memory files are intended to be source-controlled and evolve alongside the codebase through commits, branches and merges.

  I agree with the other two decisions. Proceed with the agreed design.

- **What I did:**
  - I recorded their decision in the design document: the check stays as job 2 left it, a mark stays until `recheck` is asked, and project memory is versioned with the code. I set the document's status to approved, taking "proceed with the agreed design" as the approval.
  - I added a short section to `CLAUDE.md`, "Project memory is versioned with the code", above "This repo". I did not touch the work log section.
  - I added their decisions of today to my memory note on the plugin's design decisions.
  - I checked one more thing by running it: headless Claude started with `--include-hook-events` puts every hook's output into the transcript, so the test rig can show what was handed over.
  - I made two details in the design more exact while planning: a rule shown at session start because its place is gone is not handed over a second time on touch, and two acceptance scenarios got prompts that really test what they are meant to.
  - I wrote the implementation plan with the writing-plans skill: eight tasks (the check's result as data, the loader in two steps, the hooks, the test rig, the `remember` change, acceptance and regression, the pull request), with file layout, interfaces, the tests by name and the acceptance scenarios with their pass or fail checks.
  - I asked them to read the plan and choose how it is carried out. I listed the calls of mine in the design they had not yet seen in the chat.

- **Files changed:**
  - `CLAUDE.md`
  - `docs/superpowers/specs/2026-12-05-bring-rules-back-design.md`
  - `docs/superpowers/plans/2026-12-05-bring-rules-back.md` (new)
  - Nothing is committed yet; all of it is on the branch `bring-rules-back` in the working folder.

- **Where it stands:** waiting for them: to confirm the plan and choose between a fresh agent per task with a reviewer each, or me doing all tasks in this session. No plugin code is written yet.
