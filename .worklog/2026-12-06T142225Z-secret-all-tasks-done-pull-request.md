# Issue #1: every task done and reviewed, pull request opened

**Their words:**

I didn't turn down two of your  wait calls. Do not steer away from what you've been up to

maybe the speed issue has surfaced because the repo is on the mounted folder not native Linux file system

**What I did:**

- I went back to waiting for helper agents as before, and said sorry for misreading the two refused calls.
- I answered the question about the mounted folder: the slow save check was measured with everything on the Linux disk, and profiling showed it was the detector's own work, not the disk. The mounted drive does make session start and every hook slower, for the old plugin as well; the results page reports both disks.
- Speed follow-up: a helper made the transcript check fast on text full of ordinary words too; a reviewing helper compared old and new results on 320,000 generated texts and found no difference.
- Two gaps that exist only in zsh (a two-word `cd`, and `chdir`) were closed by a helper and confirmed by a reviewing helper.
- I moved the review of the whole branch ahead of the last measurement, so the results would be for the code as it ships. A reviewing helper read the whole branch. It found one serious defect (the fallback sweep could find a secret and leave it in the file when certain words followed it) and four important ones. I ruled on each; one helper fixed fourteen items in one go; a reviewing helper confirmed all of them.
- Task 12 again, on the final code: a helper ran every scenario once and the secret scenarios three times without the skills' Secrets wording, 100 runs. None kept a secret, and none wrote a value into any other file. It re-timed the hooks and rewrote the results in `docs/testing.md`. Reviewing helpers checked every count, layer and timing against the saved runs; three rounds of small corrections followed, the last about how to count what Claude offered in its answers.
- Task 13: a helper brought `docs/how-the-plugin-works.md`, `docs/rule-records.md` and `docs/testing.md` up to date. A reviewing helper checked the statements against the code, found four to fix (two promised more than the code does), and confirmed the fixes.
- I ran the whole test suite and the repo check on the final tree myself (352 tests pass; the check's one FAIL is the README, which is theirs to write), checked that all 67 commits on the branch carry the repository's configured identity, pushed the branch and opened the pull request.
- I wrote no plugin code and no docs myself.

**Files changed:**

By helper agents, on the branch `never-keep-a-secret`: `solution/scripts/guard.py`, `solution/scripts/memory.py`, `solution/scripts/recall.py`, `solution/hooks/gate.py`, `solution/hooks/hook.py`, `solution/skills/remember/SKILL.md`, `solution/skills/recheck/SKILL.md`, `solution/skills/recheck/check.sh`, `solution/skills/recheck/check_rules.py`, the tests under `tests/` (among them `time-hooks.py`, `secret-search.sh`, `run-scenario.sh`, `make-fixture.sh`, `acceptance.sh`), and `docs/how-the-plugin-works.md`, `docs/rule-records.md`, `docs/testing.md`, `docs/README.md`.

**Where it stands:** done on my side, waiting for them: the pull request is open for them to read and merge. The README is still the organizers' placeholder. One acceptance scenario (`expire`) fails for a reason outside this work (issue #5).
