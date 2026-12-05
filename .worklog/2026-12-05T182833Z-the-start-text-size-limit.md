**Their words:**

> When you say "When there are more rules than fit in the start text" what is that fit limit exactly ?

**What I did:**

- I looked up the limit in `solution/scripts/recall.py` (`CAP = 9000` characters) and where it comes from in the bring-rules-back design: Claude Code caps hook-injected context at 10,000 characters. That figure is from the docs and was never probed.
- I explained what counts towards the limit, the order in which the text is shortened, and roughly how many rules fit. I changed no code.

**Files changed:** this entry only (not committed; the branch for pull request #7 is already pushed).

**Where it stands:** answered; pull request #7 is still waiting for their review.
