# Built the remember skill

**Their words:**

> We can build the remember skill first. Do it with /superpowers:writing-skills though

**What I did:**

- I loaded the writing-skills skill and followed it: test first, then write, then close gaps.
- I wrote a small test rig in `tests/`: a script that builds a throwaway sample project, a script that runs one prompt through headless Claude set up the way `try-plugin` does, and a list of scenarios. Secrets used in the scenarios are made up at run time, so none sits in the repo.
- I ran the scenarios before writing the skill. With no plugin, nothing was kept. With a control skill that had only a description, the skill was picked up every time it should have been, but every record had a different shape, the author was written as "user", the ending was free text with no branch looked up, and in one run Claude put the token into the project's `.env` file by itself.
- I wrote `solution/skills/remember/SKILL.md` against those failures, and `facts.sh` beside it, which prints today's date, the git user name, the branches and the existing records when the skill loads.
- I ran every scenario five times with the skill. Eleven of twelve came out right every time. One failed four times out of four: when the person insisted on putting the token itself in the rule, Claude wrote it into the record.
- I rewrote the secrets part of the skill and reran the three secret scenarios five times each: no secret was written in any of the fifteen runs. A last full run of all thirteen scenarios came out right.
- I ran `claude plugin validate solution` (passes, with a warning that the plugin has no author yet) and `./check` (fails only on the README still being the challenge brief, and warns that the work log is not committed).
- I did not commit anything: they have not asked me to.
- No helper agents this turn; the test runs were headless Claude sessions started by my script.

**Files changed:**

- `solution/skills/remember/SKILL.md` (new)
- `solution/skills/remember/facts.sh` (new)
- `tests/make-fixture.sh`, `tests/run-scenario.sh`, `tests/scenarios.sh`, `tests/show-run.py` (new)

**Where it stands:** the skill is built and passes its scenarios, but nothing is committed. Not tested yet: a decision made as an answer across two turns ("yes, the second one"), and a remark made deep into a long session. Waiting for them to look at it and say whether to commit.
