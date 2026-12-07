# The duplication case is being fixed

- **Their words:**

  > I want the duplication case fixed as well: "When you name CLAUDE.md for a rule that a record already holds, the rule ends up in both. Fixing it is one row in the skill plus a measurement."

- **What I did:**
  - I settled what the fix does, in line with how the neighbouring case already works: when they name an instruction file for a rule that a kept record already holds, the line is written in that file and the record is retired, with the reason that the rule now lives as a line there. The rule is then in one place, the one they named.
  - I sent it to the helper agent that wrote the skill's text, with a scenario to add and run three times before the change and three times after, eight neighbouring scenarios to run twice each so nothing else moves, one full round of all `clean-*` scenarios on the final text, and the docs to bring in line. These are real headless Claude sessions on this account, about fifty. It is working on it; I do not know its results yet.
  - They did not answer the question of how to bring the branch to `main`, so that stays open. Nothing is pushed.

- **Files changed:** this entry.

- **Where it stands:** not finished: the fix is being written and measured; a review of it follows, then the branch question again.
