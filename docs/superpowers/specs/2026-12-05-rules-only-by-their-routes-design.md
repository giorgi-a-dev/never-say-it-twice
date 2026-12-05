# Rules reach Claude only by their routes (issue #6)

A small change. Short design.

## Intent

Rules surface when and where the design says: the start script gives the project-wide rules and the
task phrases; the tool hook pushes a path rule when Claude touches its place; the prompt hook pushes it
earlier when the person's message names the path. Today the start text names `.project-memory/`, and
Claude often browses the folder by itself early in a session. That is a side door around all three
routes: path rules are read outside their place, and the write-first gap looked covered only because of
it. The person's words: "It's basically against how we've designed when and where the relevant rules
should surface."

Reads of the store that are by design stay: the one record a task line points to (pull, before a
matching task), and the `remember` and `recheck` skills working in the folder.

## Goals

- Nothing in the session-start text invites browsing the store.
- The start text reads like the person's example:

  ```
  Project-wide rules:
  - Use pnpm instead of npm.

  Available task-specific rules:
  - Deploying to production → <record>

  Directory-specific rules will be provided automatically when you work with relevant files.
  ```

- A scenario shows, by measurement, that Claude no longer reads `.project-memory/` when nothing sends it
  there.

## Non-goals

- Refusing reads of the store in plain code (approach 2). Kept as the fallback only if the measurement
  shows the wording does not hold; it is blocking, which is the parked job 6.
- Closing the write-first gap. It stays a known limit; the `gap` scenario now measures it honestly.
- The retirement notice (issue #5).

## Approaches

1. **Wording, then measure** (chosen). The start text stops naming the folder and says folder rules
   arrive by themselves; overflow lines name records instead of the folder; a check measures it. Still
   an instruction to the model, but the test says how well it holds.
2. **Plain code refuses reads of the store** outside the named task records and the skills. A hook
   cannot tell when a skill is running, so this breaks `recheck` or needs workarounds, and it is
   blocking (job 6, parked).
3. **Both**: 1 now, 2 only if 1 measures badly. Kept as the fallback.

The person chose 1, and approved this design with three amendments, now part of it: the start text
says outright not to browse the store; the skill descriptions stop naming the folder; `task-yes` checks
that only the relevant record is read. They kept the full path on a task line, kept the write-first gap
as a known limit, and ruled out blocking.

## The change

In `solution/scripts/recall.py`:

1. **The awareness line** no longer names the folder. It ends the start text, as in the example:
   "Directory-specific rules will be provided automatically when you work with relevant files." It
   also says outright not to look through the project memory store for rules: they reach Claude when
   they apply (*amendment*). The line about the `remember` and `recheck` skills stays, without the
   folder. Printed even when no rule is kept, as before.
2. **Headings** as in the example: `Project-wide rules:`, `Available task-specific rules:`, and the task
   line `- <applies_when> → <record>`, the record given by its full path
   (`.project-memory/rules/deploy-freeze.yaml`), as today: it points at one file, not at the folder.
3. **Overflow lines** (in the start text and in a hand-over) keep as many rules as fit, and tell Claude
   to read the others: by their file names when the names fit at that same count, else as "the
   records in .project-memory/rules/ that have no scope and no applies_when" (for a hand-over: "whose
   scope covers this place"). The closing lines say to read only the records the text names. *My call,
   settled after the final review: naming never costs a rule that would otherwise be shown.*
4. **The changes list** overflow says how many more changes there were, without naming the folders.
   *My call.*
5. **The failure line** in `solution/hooks/hook.py` ("Rules in .project-memory/rules/ still apply")
   stays: when loading failed, reading the folder is the only way left. *My call.*

In the skills (*amendment*): the `recheck` description no longer names `.project-memory/` ("the kept
rules checked" instead). The `remember` description names no folder already. Both bodies keep the
storage details. Changed with superpowers:writing-skills: the scenarios that start each skill are run
before and after.

Project-wide examples (*the person's side note*): the `remember` skill's "Where it applies" lists only
tool and workflow choices as everyday rules (package manager, tests, commits, money). Coding
principles the whole codebase follows ("follow SOLID principles", "prefer composition over
inheritance") are project-wide too, so the row gets them as examples, and so do the docs. A new
`tier-principle` scenario checks such a remark is kept with `scope: []` and no `applies_when`, seen
first without the change.

Tests: `tests/test_recall.py` updated for the new text. In `tests/acceptance.sh`, a check that no tool
call touches `.project-memory/` in the last session of `recall-wide`, `recall-path`, `scoped-yes`,
`scoped-no`; as a measure in `gap` and the `no-bash` ones. Not in the doubt and expire scenarios, where
`recheck` may legitimately read the store.

`task-yes` (*amendment*) gets a second and third record next to the deploy rule (the checkout path rule
and the npm project-wide rule), and checks that the deploy record is read and no other path under
`.project-memory/` is touched: no listing, no search, no other record.

Docs: `docs/how-the-plugin-works.md` (the start text, and the limit "Claude may look into
`.project-memory/` by itself" goes or becomes the measured result), and a note in the bring-rules-back
design's "Known limits" pointing here.

## Checked against the person's semantics

In line already:

- Path rules are not named at start. A Read of `src/checkout/page.tsx` makes the tool hook hand over the
  checkout rule (matcher `Read|Edit|Write|NotebookEdit|Glob|Grep|Bash`).
- The prompt hook matches path text only. Probed on `recall.rules_for_text`: "Fix the checkout bug" and
  "investigate why checkout is slow" hand over nothing (the tool hook will); "look at src/checkout/
  please" and "src/checkout/page.tsx is slow" hand over the checkout rule.
- Task rules are pull: the start text lists the phrase and the record, and Claude reads it before a
  matching task.

Different, and changed here: the folder named in the start text and in the `recheck` description; the
headings.

Different, and kept (earlier decisions, beyond the example):

- **A path rule whose place is gone** (tier `doubt`) is listed at start under "In doubt, still applies".
  No file there can be touched, so the tool hook could never push it.
- **The ending note** for rules that end on the code or a person's word, and **the changes list** after
  the check.

## Left to the builder

Exact wording of the skills line; the arrow character (`→` as in the example, plain text otherwise).
