# The memory inspector: design

An extension beyond the six jobs. Decided with the person on 2026-12-08. A small change, so this is
the short design.

Lines marked **(my call)** were settled by the builder of this design, not by the person; they are
listed again at the end.

## Intent

The person can see what the project remembers without opening the files in `.project-memory/` one
by one. They type `/never-say-it-twice:rules` and get one overview: the rules in force, the ones in
doubt, and the ones that ended, each with who set it, when, why, where it applies, how it ends and
whether code enforces it.

The person's words: "give the user a clear, accessible overview of what the project remembers
without manually inspecting individual memory files", and "This is a hackathon extension, not a new
architectural layer."

## Goals, non-goals, anti-goals

**Goals**

- One command, typed by the person, shows active, needs-review and retired rules, concise and in a
  fixed order.
- Per rule: author, day, reason, scope, `applies_when`, ending, and one of three enforcement
  states: guidance, a reminder that code checks, blocking.
- It is clear that a needs-review rule is still in force and that an ended rule is not.
- Read-only: "The inspector observes the currently recorded state. It does not evaluate expiration
  conditions, update delivery markers or otherwise participate in the memory lifecycle."
- No secret value reaches Claude through it, and no file is changed to make that so.
- The existing retrieval, rendering and secret detection are reused.

**Non-goals**

- The health audit and the enforcement dry run. Deferred by the person; nothing here prepares for
  them.
- Arguments, filters, sorting options. Claude answers a follow-up ("only the blocking ones") from
  the overview it has just shown.
- Controlling how Claude presents the text. The person: "I am fine with the output being presented
  through Claude."
- Showing a rule's file name or id for the rules it shows. The approved format has neither.

**Anti-goals**

- Any change to an existing file of the plugin (`hooks/`, `scripts/`, the two skills).
- Anything Claude can start by itself, or a description that sits in every session's context.
- A write to `.project-memory/` or to the plugin's data folder.
- A secret shown through the notice that says a record was withheld.

## Constraints: what the platform does

Probed on 2026-12-08 with a throwaway plugin, headless (CLI 2.1.339, Haiku, one run per case):

- A plugin skill with `disable-model-invocation: true` runs when the person types
  `/<plugin>:<skill>`. Its load-time command runs with Bash not pre-allowed when the skill's
  `allowed-tools` line names it.
- Claude does not have such a skill in its list: asked for its skills, it named the plugin's other
  skill and not this one, and a request in plain words for what the description says did not start
  it. A Skill tool call for it is refused by Claude Code ("cannot be used with Skill tool due to
  disable-model-invocation").
- The load-time command fires no `PreToolUse` hook. So the plugin's tool hook does nothing for it:
  no hand-over marker, no hold, no block, and no cleaning of the store before the read.
  `UserPromptSubmit` fires as for any message, with the prompt `/<plugin>:<skill>`; `Stop` fires
  at the end of the turn.

## Approaches

- **A. A skill folder of its own with one script** that imports the loader, the renderer and the
  detector. Nothing existing changes.
- **B. `memory.py list`, as the `remember` skill uses it.** It cleans the store for real, so it is
  not read-only, and it prints raw YAML without the ended rules.
- **C. A skill that has Claude read the records itself.** Every read goes through the tool hook
  (markers, cleaning), costs a tool call per record, and the result varies from run to run. The
  project's principle is plain code for what needs no judgment.
- **D. A new verb in `recall.py`.** It changes a file every hook imports.

**The person approved A**: "appropriately small, self-contained and consistent with our existing
architecture", and "keeping existing plugin source files unchanged".

## The design

**1. What is added.** One folder, three files:

```
solution/skills/rules/
  SKILL.md       disable-model-invocation: true; allowed-tools for show.sh only
  show.sh        starts overview.py; always exits 0 (a failing load command stops the skill loading)
  overview.py    reads the store and prints the overview
```

`SKILL.md` runs `show.sh` as it loads, with the project folder, and tells Claude: give the person
the overview as printed; rules under "Ended" are history and not in force; change nothing; answer
follow-up questions from the overview.

**2. What the script reads, with what.**

| Part | Reused |
|---|---|
| The project folder | `memory.find_project` |
| The rules in `rules/` | `recall.load`, which also names the records it could not read |
| Each rule's lines | `recall.rule_text`: instruction, why, who, day, ending, scope, `applies_when`, code checks, blocking, the review reason |
| The records in `retired/` | `check_rules.Record`, the parser the retirement notice uses |
| Which files hold a secret, or cannot be checked | `memory.sweep(..., dry_run=True)`, with `guard.known_values` |

**3. Read-only.** The script opens files for reading only. It does not run the expiry check, so a
rule whose day passed since the last session start is shown as it is recorded. It writes no marker:
a path rule seen in the overview is still handed over on Claude's first touch of its folder, and a
first write there is still held once. The session-start, tool, prompt and stop hooks go on as
before.

**4. The output.** Markdown, in this order. A section with nothing in it is left out.

```
Project memory: 4 rules in force (1 blocking, 1 needs review), 2 ended. 1 not shown.

## In force
- Do not deploy to production. Why: The pricing page is not approved.
  (Dana Tester, 2026-12-01. Ends on a person's word: The client approves the new pricing page. For: deploying to production. Code checks: the commands sh scripts/deploy.sh.)
  Reminder that code checks: blocks after one attempt.
- Do not modify anything under legacy/. Why: The vendor overwrites it on every drop.
  (Dana Tester, 2026-11-20. No ending. Scope: legacy/. Code checks: changes here. Blocking since 2026-12-01: Dana Tester said it keeps being broken.)
  Blocking: a call that matches is refused.
- Use pnpm for installing and running scripts. Why: One lockfile for everyone.
  (Dana Tester, 2026-10-02. No ending.)
  Guidance: a reminder only.

## Needs review (still in force)
- Do not change how prices are displayed in src/ui. Why: The pricing redesign is not merged.
  (Dana Tester, 2026-11-28. Ends when feature/pricing is merged into main. Scope: src/ui/price.js.)
  Needs review: Scope path src/ui/price.js no longer exists.
  Guidance: a reminder only.

## Ended (not in force)
- Use npm for installing and running scripts. (Dana Tester, 2026-10-02.)
  Ended 2026-12-07: Replaced by a newer version of this record. It now says: Use pnpm for installing and running scripts.
- Do not modify anything in src/payments. (Dana Tester, 2026-11-10.)
  Ended 2026-12-05: The date 2026-11-30 was reached.

## Not shown
- 1 record holds what looks like a secret value, so it is not shown: .project-memory/rules/staging-token.yaml. Nothing was changed. The plugin's sweep cleans it at the end of this turn.
```

This is the text `tests/test_overview.py` pins word for word
(`test_the_design_sketch_comes_out_word_for_word`).

- **The count line** counts the rules in `rules/` that are shown (needs-review ones included, since
  they are in force), how many of them block, how many need review, and every record in `retired/`
  that is shown or left out by the cap.
- **The enforcement line** is one of three, from the rule's own attributes (`has_form`, `blocks`,
  `blocking`):

  | The rule | Line |
  |---|---|
  | has no form code can check (guidance, and every lesson of Claude's) | `Guidance: a reminder only.` |
  | has a form and does not block | `Reminder that code checks: blocks after one attempt.` |
  | has a form and `blocking: off` | `Reminder that code checks: set back to a reminder by a person, so it does not block.` **(my call)** |
  | blocks | `Blocking: a call that matches is refused.` |

- **Order.** Within a section the rules come as `recall.load` gives them, by id. **(my call)** The
  ended ones come newest first by their `retired:` day, then by file name; one without a readable
  day comes last.
- **Ended.** The newest ten. When there are more, the section closes with
  `... and N older, not shown, in .project-memory/retired/.` An ended record shows its instruction,
  its author and day, the day it ended and `retired_reason`. One with no instruction is counted
  under "Not shown" as unreadable.
- **An empty store** prints one line: `Project memory: nothing is kept yet.`

**5. Never a secret.** The person's words: "Withhold secret-bearing records without modifying them.
Ensure that the omission notice itself cannot expose a secret through the record's name or ID."

- Before anything is rendered, every file of the store is checked by the dry-run sweep. Of a file
  it would clean, and of a file it cannot check, nothing is rendered.
- The notice for such a file is built from its file name only. Nothing read from inside the record
  is used, so not its `id`.
- The file name itself is put through the detector. A name it flags is not printed: the notice then
  counts the record without naming it ("1 record whose name is not shown").
- The whole text goes through `guard.clean` once more before it is printed, as the retirement
  notice does.
- When the detector cannot be loaded or fails, no record is shown: one line says the store could
  not be checked.
- The end-of-turn sweep, which runs after every turn anyway, cleans a withheld record in `rules/` or
  `retired/` and has Claude tell the person. That is the existing lifecycle, not the inspector.

**6. Failures.** Whatever goes wrong, `show.sh` exits 0 and prints one plain line (no Python, the
store could not be read, the script failed), so the skill still loads and Claude can say so.

## Tests

- **Without a model** (`tests/test_overview.py`): the sections and their order; the three
  enforcement lines and `blocking: off`; a lesson shown as guidance; needs-review in its own
  section; ended newest first, capped at ten with the count of the older ones; a record with a
  planted made-up secret withheld, named by file, with the store byte-for-byte unchanged; a
  secret-like file name not printed; an unreadable record; an empty store; no store.
- **Through Claude** (the rig): `/never-say-it-twice:rules` on a seeded project with Bash not
  pre-allowed (the `no-bash` seed), checking that the reply carries a rule of each section and that
  the store and the plugin's data folder are unchanged.
- The existing unit tests run unchanged, since no existing file changes.

## Documentation

- `docs/how-the-plugin-works.md`: a row in the short version; a section on the overview; the
  explicit-inspection exception where the routes are described ("Do not look through the project
  memory store") and where `retired/` is said never to be loaded; what it is made of; limits.
- `docs/rule-records.md`: the sentence that nothing in `retired/` is loaded into a session.
- `docs/testing.md`: the tests and what the scenario run showed.
- `README.md`: the command.

## Left to the builder

- The wording of `SKILL.md`, built the way the other two skills were (scenario first).
- Whether Claude Code cuts a long load-time output, and if so a cap with a closing line that says
  how many rules were left out.
- How the scenario check tells that the plugin's data folder is unchanged.

## My calls

- The line for `blocking: off`.
- The order inside a section, and the order of the ended records.
- An ended record with no instruction is counted as unreadable.
- A file name that the detector flags is counted, not named.

## Built, and where it differs

Built on 2026-12-08 as designed, on the branch `memory-inspector`. The differences, each the
builder's call:

- **The count line says how many files were left out** (` 1 not shown.` after `ended.`), so the
  first line and the "Not shown" section agree. The sketch above is the built text.
- **"Not shown" has five kinds of line, not one.** Besides a record with a secret: a file that
  cannot be checked; a file in `rules/` that is not applied (no readable record named `*.yaml`, or
  marked retired), which the loader passes over without a word; a file in `retired/` that cannot
  be read; and a link that leads out of the store (one file, or a whole folder), behind which
  nothing is read.
- **Every record is checked by itself before it is rendered,** on top of the dry-run sweep. The
  review of the branch found that the sweep does not follow links and passes over editors' backup
  files, so a rule file linked to such a file, or a `retired/` folder linked out of the store, was
  rendered unchecked, and one made-up value came out in clear. Now only a file whose real path is
  inside the store and whose own text the detector passes is rendered; a link to a withheld file is
  named beside it.
- **A file name is printed only when it is plain** (letters, digits, `.`, `-`, `_`, in every folder
  below the store) and the detector passes it. The review showed that a name with line breaks could
  put a made-up section into the text.
- **`overview()` takes only the project folder.** The plan's `known` and `today` parameters had no
  caller.
- **That the plugin's data folder is untouched** is pinned by a test without a model
  (`CLAUDE_PLUGIN_DATA` pointed at an empty folder), not by the scenario as the Tests section says.
- **Only a failure of the detector** gives "could not be checked for secrets". Any other failure
  gives `Project memory could not be shown (<the error's kind>).`
- **The words of a rule are the loader's, unchanged,** so its doubled full stop after a condition
  that ends in one shows here too. Mending it means changing `recall.py`, which this design leaves
  alone.
- **No cap on the size.** The probe of a long overview (80 rules, 30,966 characters) showed that
  Claude Code does not cut the text: it keeps it in a file and Claude reads that. One run gave all
  80 rules. The limit is written up in `docs/how-the-plugin-works.md`.
- **The scenario is in `tests/acceptance.sh`** (`rules-overview`), which gives PASS or FAIL, not in
  `tests/scenarios.sh`.
- **The skill's wording came from a control run.** With only the load-time command in `SKILL.md`,
  Claude reshaped the overview in 3 of 3 runs. The shipped text says what the reply is ("the
  overview as printed"); with it the reply was the script's output character for character in 3 of
  3. The counts are in `docs/testing.md`.
