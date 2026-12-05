# Job 2: short design, and a finding that `remember` fails to load under default permissions

**Their words:**

> go with option 1.

(They also ran `/usage` and `/context` in Claude Code itself; those were not messages to me.)

**What I did:**

- I took their pick: the script applies the conclusive results itself.
- I started one helper agent to read the Claude Code docs on how a skill runs a command as it loads. It reported that such a command is never asked about: unless it is already allowed, the skill fails to load; that a failing command also stops the load; that a skill can allow its own command with an `allowed-tools` line in its frontmatter; and how hooks receive input and treat exit codes. It listed several points it could not confirm, among them whether typing the skill's name and Claude calling it behave the same.
- I checked the first point myself with the real CLI, in throwaway projects outside the repo, with default permissions and Bash not pre-allowed (the way `try-plugin` starts Claude). With the plugin as merged, `remember` failed to load both when called by name and when a rule was said in passing; the message was "Shell command permission check failed ... This command requires approval" and nothing was kept. With a scratch copy of the plugin that had one added `allowed-tools` line, both cases saved a correct record. These were four headless runs; I could not test an interactive session.
- I did not change `remember` in the repo.
- I tried the git checks the new script would rely on, in a scratch copy of the test project: finding the merge commit that brought a branch in, reading main's reflog in a form a script can parse, and spotting a branch whose remote was deleted. All worked. A branch with no commits of its own gave no proof of a merge, as wanted.
- I looked at the records left by yesterday's test runs (110 files) to see which shapes Claude really writes. The skill's records are regular; the runs made before the skill existed had other shapes (a single path instead of a list, folded text), so the script's reader has to be tolerant and must never rewrite a whole file.
- I wrote the short design in the chat: what gets built, how a check goes, what the script decides and writes, Claude's half, tests, what is not in this job, what must never happen, the approaches, and the calls I made myself (the names, Python 3 with the standard library only, the script never moving a rule back to active, no question about a human condition when no task is in hand).
- I saved one note for later sessions: a skill's load-time command needs its own permission line, and the test rig hides the problem because it pre-allows Bash.
- I built nothing in the repo.

**Files changed:** none (only this log entry).

**Where it stands:** waiting for them, on two answers: whether the design is approved, and whether the one-line fix for `remember` goes first in its own pull request (my recommendation) or inside the job 2 pull request.
