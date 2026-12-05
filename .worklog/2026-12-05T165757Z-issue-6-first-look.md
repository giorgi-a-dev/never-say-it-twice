**Their words:**

> Let's address the #6 actually - current behavior is not by design

**What I did:**

- I started the design talk for issue #6 with the brainstorming skill. I built nothing.
- I read the session-start text in `solution/scripts/recall.py`, the acceptance scenarios in `tests/acceptance.sh`, the two skills, and the limits in `docs/how-the-plugin-works.md`.
- I found that the awareness line is not the only place that names the folder. Each task rule's line points at its record (`.project-memory/rules/<id>.yaml`), the overflow line says "Read them there", both skills name the folder, and a plain `ls` of a small project shows it anyway. So dropping the folder from the line alone may not stop Claude from reading the folder.
- I found that the `gap` scenario only measures the write-first case and does not fail on it.
- I asked them what is wrong about the current behavior for them, because the answer decides whether this is a wording change or touches the parked blocking job.

**Files changed:** this entry only.

**Where it stands:** waiting for their answer.
