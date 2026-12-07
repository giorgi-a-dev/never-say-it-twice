# Job 6, Task 9: the skill text

**Their words:**

go ahead, yes

**What I did:**

- I loaded `superpowers:writing-skills`. Its failing test was the baseline of Task 8 (6 of 14 scenarios).
- I wrote the text. `remember/SKILL.md` gained four sections (what code can check, a rule that keeps being broken, going against a blocking rule once, when a hook stops a call), three reply lines, one row in each of two tables, and its description now names the moments ("broken again", "block it", "make sure that cannot happen", a block lifted, a rule set aside once, the hook's refusal). The description is 1,013 characters, under the 1,024 the skill format allows. The file went from 205 to 271 lines; my aim of at most 45 more lines was missed by 21.
- `recheck/SKILL.md` gained two sentences on a repair that changes a rule's scope.
- I changed the hook's refusal text: it now says to ask for the exception with the remember skill when the person's message already allows it. In the baseline Claude had read "they can allow it once by naming …" as "they have to say it again".
- I ran the 14 scenarios again (16 headless runs): 14 of 14 pass. I read five of the runs: Claude used `block`, `except` and `unblock`, was refused the exception for the file the message did not name, and built no hooks or settings files of its own.
- I ran nine scenarios of the earlier jobs on the same text (11 headless runs): all pass.
- I did not run the wording micro-tests the skill-writing method describes (five repetitions per variant against a control), and no scenario was repeated: each result is one run.
- I wrote the results and what they do not show into `docs/testing.md`, and updated two sentences in `docs/how-the-plugin-works.md`.
- I ran every test without a model before committing: 506 pass.

**Files changed:**

- `solution/skills/remember/SKILL.md`, `solution/skills/recheck/SKILL.md`, `solution/hooks/hook.py`
- `docs/testing.md`, `docs/how-the-plugin-works.md`

**Where it stands:** waiting for them: Task 9 of 10 is committed. Task 10 is left: timings, the full rewrite of the docs' job 6 parts, the full scenario round (about 150 headless runs), `./check`, the design doc's "built, and where it differs" section, the final review by a fresh reviewer, and the pull request.
