# Job 4: groundwork, a hook probe, and the approaches

- **Their words:** [pasted: a hand-over brief for this session, about 25 lines. It says where the plugin stands (jobs 1–3 built, issue #1 merged as pull request #8), names job 4 "Learn from what went wrong" as next, then jobs 5 and 6, lists what is still open (issue #5, the placeholder README, the undecided refusal wording), asks me to read `README.md`, `CLAUDE.md` and `docs/how-the-plugin-works.md`, to save a section "What you knew" to memory, to start from an up-to-date `main` on a new branch, and to brainstorm first: approaches, trade-offs, a recommendation, and a discussion before building anything.]

- **What I did:**
  - I read the brief's three files, the `remember` skill, the hooks, the record reference and the scenario scripts.
  - The pasted brief had no "What you knew" section in it. My memory folder for this project already held nine notes from the earlier sessions, so I saved nothing from the brief.
  - I checked that `main` matches `origin/main` and made the branch `learn-from-failures` from it.
  - I ran one throwaway probe plugin (in the scratch folder, headless, Haiku) to see what hooks get when a command fails: a failed shell command fires `PostToolUseFailure` with the command and the error text, a hook's added text reaches Claude right after it, and every tool call of a turn carries the same `prompt_id`. I added these three facts to my memory note on hook facts.
  - I laid out three ways to build job 4 with a recommendation, and asked them to pick. Nothing of the plugin was changed.

- **Files changed:** none in the repo besides this entry.

- **Where it stands:** waiting for them: which approach for job 4.
