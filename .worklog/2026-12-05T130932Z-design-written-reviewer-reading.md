# Bring the rules back: design written, reviewer reading it

- **Their words:**

  let's go with B

- **What I did:**
  - They chose approach B: hooks push path rules on first touch, and only the task rules' "when" phrases are listed at session start.
  - I made the branch `bring-rules-back` from main (main was level with origin).
  - I wrote the full design document: intent, goals, non-goals, constraints, the probed facts, the three approaches and their pick, the record's new `applies_when` line, what happens at session start, on resume, before a tool call, on a prompt and when a helper agent starts, the parts, the test plan with acceptance scenarios, my own calls listed separately, what is left to the builder, and known limits.
  - I ran one more probe in the scratchpad: context added by a `SubagentStart` hook does reach a helper agent. I moved that into the document's verified facts and made the helper-agent hook unconditional. I updated my memory note on hook facts with it.
  - I started a helper agent (general-purpose) as a fresh reader of the document, to report what a builder would still have to guess. It had not reported back when I replied.
  - I told them the document exists but is not ready for their review until the reader's questions are folded in.

- **Files changed:**
  - `docs/superpowers/specs/2026-12-05-bring-rules-back-design.md` (new, not committed)

- **Where it stands:** not finished. Waiting for the reader agent's report; then the document goes to them for approval. Nothing is built.
