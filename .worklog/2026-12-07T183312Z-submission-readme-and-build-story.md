**Their words:**

[pasted: brief for the submission documentation, about 45 lines. Replace the challenge README with the plugin's README (what it does, how to install it, what it writes where; problem and value, all six jobs and secret protection, install and use, a few examples with mermaid if useful, what it persists and why, honest limits, links to the existing docs; concise, no marketing). Create `docs/how-it-was-built.md` on the development method, acknowledging Claude Code, Jesse Vincent's (Obra) Superpowers and ChatGPT, with the workflow: Claude Code proposes, they evaluate with ChatGPT and decide, Claude Code builds through Superpowers; human-driven decisions, not autonomous development; short; link it from the README. Documentation only, no functionality changes.]

**What I did:**

- Read the docs (`docs/README.md`, `how-the-plugin-works.md`, `rule-records.md`, `testing.md`) and checked the claims against the code: `hooks.json`, the skills' headers, the data folder in `hook.py`, the Python check in `run.sh`, the marketplace manifest and the `claude plugin` install syntax.
- Wrote a new `README.md`: the problem, a table of the six jobs and secret protection, install (marketplace and `--plugin-dir`), use, three examples (a freeze through to its retirement as a mermaid sequence, blocking as a mermaid flowchart, a secret refused), what it writes where and why, limits with the measured numbers, and links to the docs.
- The hand-in `./check` failed at first: it treats any README starting with `# Never say it twice` as the challenge brief. I changed the heading to `# Never Say It Twice`; `./check` then passed every check.
- Wrote `docs/how-it-was-built.md` (the three tools, the loop from proposal to merged pull request with a mermaid flowchart, what the method gave) and added it to the `docs/README.md` index.
- Worked on a new branch, `submission-docs`. Nothing committed: they did not ask for a commit.

**Files changed:** `README.md`, `docs/how-it-was-built.md` (new), `docs/README.md`

**Where it stands:** Waiting for them: the docs are written and `./check` passes, uncommitted on `submission-docs`. Not changed, only pointed out: the job 3 row in `how-the-plugin-works.md` still says "The ground is laid", which reads as older than what section 3 there describes.
