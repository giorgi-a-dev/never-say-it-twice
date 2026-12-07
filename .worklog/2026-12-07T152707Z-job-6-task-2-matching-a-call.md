# Job 6, Task 2: matching a call against a rule's form

**Their words:**

yes, continue

**What I did:**

- Task 2, tests first: `tests/test_enforce.py` with ten tests, seen failing (no module), then `solution/scripts/enforce.py`. It tells whether a shell command is a forbidden command, which paths a shell command plainly writes, and which forbidden commands a message writes out. It has no state and no hook uses it yet.
- One thing I did differently from the plan: the plan said to take a part's words with the gate's `words_of`. That splits a quoted string at its spaces, and it cannot tell a `>` inside quotes from a redirect. I wrote a small scanner in `enforce.py` that keeps a quoted string as one word and finds the redirect targets; the gate is still used to split a command into its parts. A command with a quote left open matches nothing.
- I added tests beyond the plan's list: a part in brackets, quotes around the command's own words, `pnpm install` not read as `npm install` in a message.
- I named the module and its test file in `docs/how-the-plugin-works.md` and `docs/testing.md`.
- I ran every test without a model before committing: 424 pass.

**Files changed:**

- `solution/scripts/enforce.py` (new), `tests/test_enforce.py` (new)
- `docs/how-the-plugin-works.md`, `docs/testing.md`

**Where it stands:** waiting for them: Task 2 of 10 is committed. Nothing refuses a call yet. Task 3 (the writer's checks and the verbs `block`, `unblock`, `except`) is next.
