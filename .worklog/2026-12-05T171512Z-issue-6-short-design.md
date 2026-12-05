**Their words:**

> It's basically against how we've designed when and where the relevant rules should surface. i.e. Script provides them at session start and then tool hook and UserPromptSubmit when relevant - remember ?

> go with 1, and keep in mind the semantics along with examples is as follows:
> ```
> [pasted: their description of how rules surface: an example session-start text, the tool hook pushing a checkout rule on a Read, task rules pulled, and a table on why both the prompt hook and the tool hook exist, about 45 lines]
> ```
> Check if we are in line with this approach after you fix the issue with the  .project-memory/ folder read

**What I did:**

- After their first message I laid out three ways to fix issue #6: change the wording and measure, refuse reads in plain code, or both. I recommended the first. They chose it.
- I compared the plugin with their pasted description. I read the start text and the hand-over code in `solution/scripts/recall.py` and the hook wiring. I also ran the prompt-hook matcher on a throwaway project: "Fix the checkout bug" hands over nothing, and "src/checkout/page.tsx is slow" hands over the checkout rule. That matches their table.
- I wrote the short design: `docs/superpowers/specs/2026-12-05-rules-only-by-their-routes-design.md`. It covers the change, the checks, the docs to update, where the plugin already matches their description, and where it is different on purpose.
- I asked them to approve it and to settle one point: whether a task line shows the record's full path or only its file name, as in their example. I did not change any code.

**Files changed:** `docs/superpowers/specs/2026-12-05-rules-only-by-their-routes-design.md` (new, not committed).

**Where it stands:** waiting for them to approve the short design and answer the one question.
