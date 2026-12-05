**Their words:**

> I want to come back to these later - create GitHub issues for each of them describing the problem well

**What I did:**

- I reread the design's "My calls" and "Known limits", the session-start text in `solution/scripts/recall.py`, issue #1 (to match its Why / What / Done when shape) and my notes on what the hooks deliver.
- I wrote and opened two issues on their repo:
  - #5 "Show the retirement notice by plain code instead of asking Claude to tell it": today Claude is asked to tell the person and did so in 2 of 3 runs. The issue proposes showing it from the session-start hook, and says the hook's user-message field has not been probed yet.
  - #6 "Decide whether the session-start text should keep naming .project-memory/": naming the folder covers the write-first gap by accident and lets path rules leak outside their scope. The issue lists three options (keep, drop, or close the gap by blocking, tied to parked job 6).
- I built nothing and did not touch the code or the docs.

**Files changed:** this entry only (the issue texts were temporary files outside the repo).

**Where it stands:** done. Both points are parked in issues #5 and #6 until they come back to them.
