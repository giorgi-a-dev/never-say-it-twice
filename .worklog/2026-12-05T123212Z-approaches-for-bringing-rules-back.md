# Bring the rules back: the approaches laid out

- **Their words:**

  Go with 2, lay out the approaches

- **What I did:**
  - They chose option 2 from my earlier question: the record gets one optional line, written by `remember` at save time, that says in plain words when a rule applies.
  - I measured what a Python hook start costs on this machine: about 16 ms for Python itself, about 200 ms for `check_rules.py --dry-run` started from this repo on the Windows drive.
  - I laid out three ways to deliver the rules: (A) an index at session start that Claude reads from by itself, (B) hooks that push path rules on first touch with only the task rules' "when" phrases listed at start, (C) B plus a line per scoped path at start. I recommended B and named its known gap (a rule first met on a write arrives one edit late), and listed what I dropped and why.
  - I asked them to pick one.

- **Files changed:** none besides this entry.

- **Where it stands:** waiting for them to pick an approach. No design document and no code yet.
