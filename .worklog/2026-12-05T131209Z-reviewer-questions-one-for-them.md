# Bring the rules back: reviewer's questions, one brought to them

- **Their words:**

  (no new message from them; this reply followed the reader agent's report)

- **What I did:**
  - The helper agent that read the design as a builder reported four questions. It changed no file.
  - I settled two of them in the design document, as my own calls:
    - A path rule whose scope path is gone can never be triggered by touch, so it is shown at session start until someone settles it. I added a scenario for it (seed `path-moved`).
    - `applies_when` is only for occasional activities (deploying, releasing, migrating); a rule everyday work runs into stays project-wide, and in doubt a rule is project-wide. I said which three old scenarios may gain the new line and that any other is a failure.
  - The fourth question (is the design approved, my calls included) is the approval itself, still to come.
  - I brought the third question to them, because it reaches back into what was decided for job 2: once the check runs at every session start, who sets a rule back to `active` when the missing path or branch that got it marked is there again? I gave three options and recommended that the check clears the marks it wrote itself.

- **Files changed:**
  - `docs/superpowers/specs/2026-12-05-bring-rules-back-design.md` (not committed)

- **Where it stands:** waiting for them, on that one question. After their answer the document is handed over for approval. Nothing is built.
