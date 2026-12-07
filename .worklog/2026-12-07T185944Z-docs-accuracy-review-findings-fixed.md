# Docs accuracy review: findings checked and fixed

- **Their words:**

  (No new message from them. This reply followed the helper agent's report on the review they asked for in the entry before this one.)

- **What I did:**
  - The helper agent (the reviewer) reported: no critical findings, four important ones and about a dozen minor ones in `README.md` and `docs/how-it-was-built.md`, nothing wrong in `docs/README.md`. It said it read the hooks, the skills, the tests and about 35 work log entries, ran the tests without a model on a scratch copy (522 ran), and did not open `gate.py` or `enforce.py`.
  - I checked its findings myself before changing anything: I read the cited parts of `hook.py`, `recall.py`, `memory.py`, `facts.sh`, `hooks.json`, the `remember` skill, `tests/acceptance.sh`, `tests/expect.py`, `tests/run-scenario.sh`, `docs/testing.md`, `docs/how-the-plugin-works.md`, ten work log entries and the pull request list. All four important findings and the minor ones I acted on held.
  - I corrected `README.md`: the exception sentence (granted for what the person's current or previous message names; whether they meant it is Claude's reading), the retirement notice (Claude is asked, and a new limit says it was missing in 2 of 2 runs), the example record (now with its `forbids` block), the blocking flowchart (the "you did it again" path no longer says a call goes on), where a folder rule arrives, the instruction files searched (40 files, 8 folders deep), the removal of a `CLAUDE.md` line, the lesson against a person's record, the single writer, the secret example (runs went both ways), the data folder's fallback, the 72 of 74 note (two scenarios only measure), the cost of a shell command, and the row about `docs/superpowers/`.
  - I corrected `docs/how-it-was-built.md`: the build step no longer claims one process for all the work (jobs 1 and 2 had no written design or plan, job 4 no plan, three pieces were built by a helper agent per task, the routes work and job 6 in the main session with one review of the branch), the measuring step says the rig pre-allows tools, and "every behaviour was measured" became "the behaviours were measured".
  - One correction of my own first try: I had written "about 30 ms more" for the hook after a shell command. That number is in the docs and a design but I found no recorded measurement of it, so I took the number out.
  - I ran `./check`: no FAIL, one WARN (a work log entry not committed).
  - Left as they are, for them to decide: what the build story says about ChatGPT (the repo holds no record of it either way; it came from their brief), "formulate the prompts that opened each next stage" (the work log shows I drafted the hand-off prompts for jobs 3, 5 and 6 on request), and "reviewed and merged by the developer" (GitHub shows all eight pull requests merged by them with no review recorded).
  - Not touched, outside the files under review: `docs/how-the-plugin-works.md` line 58 ("The ground is laid" for job 3) and line 741 ("two times out of three" for the retirement notice, while `expire` failed in every recorded full round).
  - I did not commit anything. I did not run the scenario rounds or install the plugin from the marketplace.

- **Files changed:** `README.md`, `docs/how-it-was-built.md`

- **Where it stands:** done on my side, uncommitted on `submission-docs`. Waiting for them on the three statements about their own part in the build, and on whether the two lines in `how-the-plugin-works.md` should be corrected too.
