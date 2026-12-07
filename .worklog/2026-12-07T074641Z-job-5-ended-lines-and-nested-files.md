# Job 5: ended lines are removed, nested files are covered

- **Their words:**

  > - On your questionL I agree to remove the line when it's ended
  > - Make sure that nested CLAUDE.md files are not excluded

- **What I did:**
  - I wrote both into the design. An instruction-file line a person ends without a new answer is removed like a replaced one, and nothing is kept for it. The open question is closed.
  - Nested `CLAUDE.md` files: my design had left out instruction files Claude has not loaded, which is the case for a nested one until Claude works in its folder. Now `facts.sh` lists the project's instruction files as the skill loads, and before a save Claude reads the ones it has not seen, or searches them by the topic's words when there are many. A line in a nested file that is only about its own folder counts as a narrower rule and is left alone. How they are reached is my design; I marked it as my call (number 10) and named its limit.
  - I added three scenarios for it (a nested outdated line, a nested exception that must stay, an ended line), a test for the list, and took the contradicting non-goal and anti-goal out.
  - I added the two decisions to my memory note.
  - Nothing of the plugin was changed, and nothing was committed.

- **Files changed:** `docs/superpowers/specs/2026-12-07-keep-instructions-clean-design.md`, and this entry. One memory note, outside the repo.

- **Where it stands:** waiting for them: their approval of the design, then I write the implementation plan.
