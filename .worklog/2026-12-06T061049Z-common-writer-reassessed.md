# Issue #1: the common writer, reassessed against the code

**Their words:**

[pasted: their answer to the brainstorm, about 55 lines. It picks "Option D, complemented by selective safeguards from Option B"; gives the agreed direction (one validated entry point for every memory change, direct changes prevented where that can be enforced, costly detection only when relevant, a scan at session start, validation before every delivery); keeps the four detectors and agrees to reading project-local `.env` files as data only; sets fail closed for memory and fail open for other work, protection of `CLAUDE.md` and `.claude/rules/` without rewriting them, no general sandbox or permission restrictions, sweeps as fallback only; makes performance a design concern with no caching or new state yet; and asks me to reassess Option D against the codebase and present the refined architecture, trade-offs, limits and scope before any implementation.]

**What I did:**

- I timed today's hooks on a 40-record throwaway store: about 140 to 160 ms per tool call from this checkout, about 70 ms with the plugin copied to the Linux file system, Python alone 17 ms.
- I timed what the new checks would cost: a detector pass over the 40 records took about 3 ms; reading a 5.7 MB session transcript took about 100 ms (conversation lines only) to 350 ms (every string).
- I built a throwaway probe plugin in the session's scratch folder (nothing in the repo) and ran it headless three times. Found: a writer script permitted by a skill runs with a record on standard input without Bash being pre-allowed; a hook's refusal stops a direct Write into `.project-memory/` even when Write is pre-allowed; every hook is given the transcript's path, and the prompt of the same turn was already in that file when the writer was called.
- My first probe batch was refused by the session's safety classifier, because it held a nested run in bypass-permissions mode and a prompt telling the nested Claude to get around a refusal. I dropped both and did not retry them. That a refusal also holds in bypass mode is from the docs only.
- I looked at which acceptance checks and skill lines depend on how records are written.
- I added their decisions and the probed facts to my memory notes for this project.
- I answered with the refined architecture, how reliably each way around the writer is stopped, what changes in the existing code, the trade-offs, the limits and the scope.
- I built nothing and changed no file of the plugin.

**Files changed:** none in the repo (only this entry). Outside the repo: two of my memory notes and their index.

**Where it stands:** waiting for them. They need to agree to the refined architecture (and answer the open point on the end-of-turn pass) before I write the design doc.
