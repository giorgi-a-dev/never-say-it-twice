**Their words:**

> I want to add some points to the @CLAUDE.md so the existing part is retained intact. Add the following sections at the beginning and commit only .md file, do not include any other files from a working dir:
>
> [pasted: "Architectural principles" section with two subsections, "Separate orchestration from intelligence" and "Keep the plugin self-contained", about 15 lines]

> no need for a PR

**What I did:**

- I put the pasted sections at the very top of `CLAUDE.md`, word for word, and diffed the rest against the old file to check it was unchanged.
- I committed only `CLAUDE.md` (52b274f), first on a new branch. When they said no PR was needed, I fast-forwarded `main` to that commit and deleted the branch. Nothing was pushed.
- I left the untracked work-log files, this one included, out of the commit.

**Files changed:** CLAUDE.md

**Where it stands:** Done. The commit is on local `main` and has not been pushed.
