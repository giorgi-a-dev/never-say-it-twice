# Job 6, Task 10 (second part): the review's fixes, and the full round started

**Their words:**

None since my last entry. The reviewer's report arrived in between; that is a helper agent's report, not a message from them.

**What I did:**

- The helper agent that reviewed the whole branch reported: no critical issue, six important ones, eight minor ones, and eight things it declined to judge. It ran its own experiments against the hook in a throwaway project and changed nothing in the repo.
- I fixed the six important ones, each with a test written first and seen failing: a command that also names `.project-memory` skipped the rule test; a state folder that cannot be written held every write for ever; a folder above a blocked place could be removed or moved unseen (`rm -rf src`); `git checkout <branch>` counted as a write when the branch's name looked like the blocked place; a block could be lifted in the refused turn by adding a folder argument to the writer's call; a rule with a pattern scope could be named whole.
- I also fixed five of the minor ones, because of what they do in use: a compaction dropped the "refused in this turn" marker; a blocking rule whose form did not match was not delivered before a write (their decision was "advisory and blocking alike"); a forbidden command inside `if`/`for`, given by its absolute path, or split over two lines was not seen; `perl -M…` and `git restore --staged` counted as writes; the note of what a message names took any word.
- The other minor ones I did not fix. Those that are limits of the reading are now listed in `docs/how-the-plugin-works.md`.
- Five exception tests of mine needed time to pass between the rule's hand-over and the write, now that a blocking rule is delivered by a hold too; I changed those tests.
- Timings again, three runs: a read is level with main, a write 3.7 to 6.0 ms more, a shell command 5.9 to 7.6 ms more. The aim of 5 ms is missed for a shell command; I wrote that into `docs/testing.md`.
- Every test without a model: 522 pass. I committed the fix pass.
- I started the full scenario round in the background: first the 74 acceptance scenarios (87 headless runs). It had not finished when I wrote this.
- I saved a note in my memory about scenario rounds cut off by the usage limit.

**Files changed:**

- `solution/hooks/hook.py`, `solution/scripts/enforce.py`
- `tests/test_hooks_rules.py`, `tests/test_enforce.py`
- `docs/how-the-plugin-works.md`, `docs/testing.md`
- my memory notes outside the repo

**Where it stands:** not finished: the full round is running. Then: its results into the docs, the design doc's "built, and where it differs" section, the push and the pull request.
