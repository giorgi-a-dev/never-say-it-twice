# Issue #1: the design doc after the reviewer's read

**Their words:**

(none since my last entry: this reply follows a helper agent's report, not a message from them)

**What I did:**

- A helper agent read the design as a builder would and reported three questions and nine contradictions. Among them: a line of the design itself tripped the secret pattern of `./check`; the name form for "auth" would have matched the record's own `author:` line; the check changes the store in two places besides its write function; some records could not be reached by any verb.
- I probed four things the review showed the design leaned on without evidence, with the throwaway plugin in the scratch folder (four headless runs):
  - a hook's refusal also stops a shell command that a skill's permission line allows;
  - an end-of-turn answer makes Claude go on once and tell the person;
  - the skill's permission holds only in the turn the skill was loaded: in a continued turn the writer's call needed approval and the rule was not kept;
  - a hook's own approval lets the writer's call run with no skill loaded;
  - a session started with `--no-session-persistence` has no transcript file at all.
- I corrected the design from all of this. The larger changes: the hook approves the writer's own call once it has checked it; a missing transcript leaves the conversation detector empty instead of refusing (marked open, the person's call); the three functions that change the store; records named by their file name; the marker `(secret removed)`; what the test rig counts as "kept".
- I ran `./check` again: its secret test passes. Its one FAIL is the README still being the challenge brief, as before.
- I added the newly probed facts to my memory notes.
- A helper agent did the review; I did the probes and the corrections. Nothing of the plugin is built or changed. Nothing is committed.

**Files changed:**

- `docs/superpowers/specs/2026-12-06-never-keep-a-secret-design.md` (corrected)

**Where it stands:** waiting for them. The design is handed over for approval, with one question that is theirs: what a memory write does when the session has no transcript.
