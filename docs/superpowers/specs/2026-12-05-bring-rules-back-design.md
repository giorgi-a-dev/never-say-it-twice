# Bring the rules back: design

Date: 2026-12-05. Branch: `bring-rules-back`. Status: approved by the person on 2026-12-05.

## Intent

The plugin keeps rules (`remember`) and can check them (`recheck`), but only when someone asks. A later
session knows none of them. This piece makes a later session know the kept rules without being asked,
and makes it not know the ones that have ended.

It finishes the second half of job 1 ("bring it back in a later session"), makes job 2 run without
being asked, and lays the ground for job 3 ("only where it belongs").

## Goals

1. **Cross-session recall.** A rule made in passing in one session is followed in a later, independent
   session, with nobody asking Claude to remember, look up or check anything.
2. **Validation first.** The plain checks run by themselves at session start and apply what they can
   prove. Rules are then loaded from the updated store, so a rule that has ended is never brought back.
3. **A doubt is kept.** A rule whose ending cannot be decided still applies.
4. **Delivery by tier.** Claude always knows the memory exists. It receives a rule where it belongs:
   - project-wide rules at session start;
   - path rules when it works inside their scope;
   - task rules when the task in hand matches.
5. **Default permissions.** All of it works the way `./try-plugin` runs the plugin: nothing pre-allowed,
   no personal setup, no other plugin.
6. **No regression.** `remember` and `recheck` keep working.

## Non-goals

- Blocking an action that breaks a rule (job 6). This piece delivers; it never refuses a tool call.
- A code check for secrets (issue #1), the README, `.gitattributes`, squash and rebase merges, the
  long-session test. All stay parked.
- Jobs 4 and 5.

## Anti-goals

- Every stored rule printed into every session.
- An essential step (running the check, loading project-wide rules, handing over a path rule) that
  happens only if Claude decides to load a skill.
- A hook that stops the person's work: by exiting 2, by failing loudly when Python is missing, or by
  asking a question at session start.
- Anything new kept between sessions that could hold a secret. The prompt text is read and never stored.

## Constraints

- Python 3 standard library and POSIX `sh` only in the shipped plugin. No jq, no PyYAML, no Node.
- macOS or Linux, git, Claude Code. Nothing else is promised on the judges' machine.
- Scripts stay independent of what calls them (CLAUDE.md): a script takes a folder, paths or text as
  arguments and prints. Reading hook JSON and keeping per-session state belongs to a thin hook adapter.
- The record format and its conventions stay, with the one addition below.
- A rule ends only on proof of its own condition. `needs-review` still applies.
- A hook never exits 2.

## Facts this design stands on

Checked on 2026-12-05 by running a probe plugin through headless Claude with `try-plugin`'s options
(CLI 2.1.337):

| Fact | How it is used |
|---|---|
| A plugin's `hooks/hooks.json` is found by itself and its hooks run with no approval, also headless. | Goal 5 |
| A hook runs in the project folder with `CLAUDE_PROJECT_DIR`, `CLAUDE_PLUGIN_ROOT` and `CLAUDE_PLUGIN_DATA` set, and gets JSON with `session_id` on stdin. | The adapter |
| What a `SessionStart` hook prints reaches Claude. `--continue` fires it with source `resume`, same session id, earlier context kept. | Session start, resume |
| A `UserPromptSubmit` hook gets the prompt text, and what it prints reaches Claude before it answers. | Path named in the prompt |
| Context a `PreToolUse` hook adds arrives **with the tool's result**. In time after a Read; one step late on a Write. | Path rules, and the known gap |
| A helper agent sees nothing from session start or the prompt hook. Tool hooks fire for its calls, with `agent_id` on stdin, and their context reaches it. | Helper agents |
| Context a `SubagentStart` hook adds reaches the helper agent. Its stdin carries `agent_id` and `agent_type`. | Helper agents |

From the docs only, to be checked by the builder before relying on it:

- Printed context is capped at 10,000 characters.
- `SessionStart` fires with source `compact` after a compaction, and `clear` after `/clear`.

## Approaches

**A. List at start, Claude fetches.** One hook. Session start lists every rule that is not
project-wide as one line (its paths or its `applies_when`, and the file); Claude opens the record when
it gets there. Least machinery, nothing per tool call. But delivery of every scoped rule hangs on
Claude remembering to look, helper agents get nothing, and each rule costs a line in each session.

**B. Hooks push path rules; only task phrases are listed.** Three hooks. A tool hook hands over a path
rule the first time Claude reads, searches or edits inside its scope; a prompt hook does it earlier
when the prompt names the path; task rules appear at start as their `applies_when` phrase and file
only. A path rule is absent from context until its folder is touched. Known gap: a rule first met on a
write arrives one edit late. Cost: one Python start per tool call.

**C. B, plus one line per scoped path at start.** Closes B's gap by awareness. Costs a line per path
rule in every session.

**Chosen: B** (the person's pick, 2026-12-05). Path rules are the README's own example, plain code can
deliver them, and they stay out of unrelated work. The gap gets a scenario of its own; if it bites, C's
lines are a small addition to what session start prints.

Dropped earlier: generating native `.claude/rules/` files (the person rejected that store), a model call
per turn or a memory server (set aside earlier, and heavier than needed), holding the first write until
the rule is read (that is blocking, job 6).

## What the person decided

- **The record gains one optional line, `applies_when`**, written by `remember` when the rule is
  recorded. It says in plain words the task or moment the rule is for. Not trigger words matched by
  code, and not left to job 3.
- **Approach B.**
- **The check stays as it is.** It runs unasked at session start, but what it does is unchanged from
  job 2. A rule it marked `needs-review` stays marked until the `recheck` skill is asked, also when the
  missing path or branch is there again. No clearing by code, and no "report only" mode for doubts.
- **Project memory is versioned with the code.** `.project-memory/` is source-controlled and follows
  the project through commits, branches and merges. It is not a store shared across branches: an older
  branch where the code did not exist normally does not have the rule either. What is left over after
  that (a mark that outlives its cause) is not worth reopening job 2 for.
- The two calls I made after the reader's check, which the person agreed to: a path rule whose place
  is gone is shown at session start, and `applies_when` is for occasional activities only (calls 12
  and 13 below).
- From the brief: validation before loading; the check may apply what it proves; hooks decide when,
  scripts do the plain work, skills guide the judgment; no blocking; the acceptance criteria below;
  any skill is written with `superpowers:writing-skills`, scripts test-first; a pull request at the end.

Everything in the sections below that is not in this list is my call. They are gathered again under
"My calls" so they can be checked in one place.

## The record

```yaml
id: deploy-freeze
instruction: Do not deploy to production.
reason: The client has not signed off the new pricing page.
scope: []
applies_when: deploying to production
author: Dana Tester
created: 2026-11-20
status: active
expiration:
  type: human
  condition: The client approves the new pricing page.
```

`applies_when` sits after `scope`. It is one short phrase that completes "this rule is for …". A record
without it is as valid as before.

The tier follows from two fields:

| `scope` | `applies_when` | Tier | Delivered |
|---|---|---|---|
| empty | absent | project-wide | in full at session start |
| paths | absent or present | path | when Claude works inside a path (the phrase is shown with it) |
| empty | present | task | phrase and file listed at session start; Claude reads the record when the task matches |

**A path rule whose place is gone.** When a path in a rule's scope no longer exists, nothing can
trigger the rule by touch: the code may have moved, and Claude would work on it in its new place
without ever hearing of the rule. So such a rule is shown at session start in full, like a
project-wide rule, with its review reason, until someone settles it. The loader decides this from the
scope paths themselves, not from the status line. A rule shown this way is already in context, so
it is not handed over a second time on touch.

Records written before this change have no `applies_when`. With an empty scope they are project-wide,
which is how they were meant.

`check_rules.py` reads top-level keys it does not know without complaint, so the new line needs no
change there.

## What happens when

### A session starts (`startup`, `clear`, `compact`)

1. The check runs (`check_rules.py`, as it is). It retires what is proven over and marks what is in
   doubt.
2. The loader reads the updated store and prints, in this order:
   - two or three lines saying that project rules are kept in `.project-memory/rules/`, that rules for
     a folder are handed over when Claude works there, and that the `remember` and `recheck` skills
     keep and check them. Printed also when no rule is kept yet;
   - the project-wide rules in full: instruction, reason, who and when, how it ends, and its review
     reason when it is in `needs-review`;
   - the task rules, one line each: the `applies_when` phrase and the record's path, under a line
     telling Claude to read the record before it starts such a task;
   - one line on rules with an ending, see "Judgment rides on delivery";
   - what the check just changed: rules retired, with the proof, and rules moved to `needs-review`.
3. The session's list of delivered path rules is emptied, because after `clear` and `compact` Claude no
   longer has them.

Sketch of the printed text:

```
Project memory: rules for this project are kept in .project-memory/rules/.
Rules for a folder are handed to you when you work there. To keep a new rule or
check the kept ones, use the remember and recheck skills.

Project-wide:
- Use pnpm for installing and running scripts. Why: npm kept corrupting the lockfile.
  (Dana Tester, 2026-10-02. No ending.)

Read the record before you start a task like these:
- deploying to production -> .project-memory/rules/deploy-freeze.yaml

A rule that ends on the code or on a person's word: when your work falls under it,
look at the code or ask the person one line. Otherwise say nothing about it.

Since the last session:
- Retired payments-freeze: the date 2026-11-30 was reached. Tell the person in one line.
```

Path rules do not appear here, not even as a count of folders. The one exception is a path rule whose
place is gone (see "The record"): it is printed under its own heading, "In doubt, still applies".

If the text would pass the cap, the loader shortens in steps: first it drops the reasons, then it
lists the remaining project-wide rules as instruction only with a pointer to the folder. It never
prints past the cap.

### A session is resumed (`resume`)

The earlier context is still there, so nothing is printed again. The check runs, and only what it
changed is printed ("Since this session began: retired …, it no longer applies"). When nothing changed,
nothing is printed. The delivered list is kept.

### Claude is about to use a tool (`PreToolUse`)

For Read, Edit, Write, NotebookEdit, Glob, Grep and Bash, the hook works out which paths the call is
aimed at and hands over every path rule whose scope holds one of them, unless this session already got
it.

- **Aimed at:** the file of a Read, Edit, Write or NotebookEdit; the folder of a Glob or Grep, or the
  fixed start of its pattern; for Bash, a scope path that appears as text in the command.
- **Inside, not above.** A rule for `src/checkout/` is handed over for `src/checkout/cart.js`, and not
  for a search of `src/` or of the whole project. A scope written as a pattern matches as a pattern.
- **Once per session**, and separately for each helper agent, since a helper has its own context. The
  list is keyed by `session_id` and `agent_id`.
- **What is handed over:** the rule in full, in the same form as a project-wide rule at session start,
  with its scope and, if it has one, its `applies_when` phrase.
- The hook adds context and nothing else. It never denies, asks or rewrites a call.

A rule in `needs-review` is handed over like any other, with its review reason.

### The person sends a prompt (`UserPromptSubmit`)

If the prompt names a path that lies inside a path rule's scope (the scope path, or a longer path
under it, as plain text), the rule is handed over before Claude answers, and counts as delivered. This
is the only thing the prompt hook does. It does not try to match task rules: plain code cannot match
meaning.

### A helper agent starts (`SubagentStart`)

A helper sees nothing of what session start printed, so the hook prints it the project-wide rules and
the task list: the same text as at session start, without the "since the last session" part. The check
does not run again here. Path rules reach helpers through the tool hook.

## Judgment rides on delivery

Nothing is asked and no code is judged at session start. A rule arrives with how it ends, and the
judgment happens when the rule becomes relevant:

- **Ends on a day or a merge:** the check has already decided. Nothing for Claude to do.
- **Ends when the code changes (`semantic`):** when the work in hand falls under the rule, Claude looks
  at the code the condition names. The `recheck` skill has the steps and the record changes.
- **Ends on a person's word (`human`):** when the work in hand falls under the rule, Claude asks one
  line and holds to the rule until the answer. Otherwise it says nothing.
- **In `needs-review`:** it applies. Claude asks its one line only when the work in hand falls under it.

A rule retired at session start is the one thing Claude brings up unasked: one line in its first
reply, because a file in the person's working folder was moved.

## Parts

Names and layout are the builder's; the split is not.

| Part | Does | Knows about hooks? |
|---|---|---|
| `check_rules.py` (exists) | The plain checks. Its command line and its place stay as they are. | No |
| A loader script (new) | Given a project folder: prints the session-start text. Given paths: prints the path rules for them. Given text: prints the path rules whose scope the text names. | No |
| A hook adapter (new) | Reads the hook's JSON, calls the two scripts, keeps the delivered list, prints in the form the hook expects. | Yes, and only this part |
| `hooks/hooks.json` (new) | Says when: session start, prompt, tool use, helper start. | Yes |
| `remember` skill (changed) | Writes `applies_when`, and tells the three tiers apart when recording. | No |
| `recheck` skill | Unchanged, unless a scenario shows its text misleads once the check has already run at session start. | No |

- **Reading records** happens in one place that both scripts use. `check_rules.py` already has the
  reader; how the loader shares it (import, or a small shared module) is the builder's choice, as long
  as `check_rules.py` is still called the same way and its 62 tests pass unchanged.
- **What the check changed** reaches the loader as data, not by picking apart the report's prose. If
  that needs a new flag on `check_rules.py`, add one; the default output stays.
- **The delivered list** lives outside the project, under `CLAUDE_PLUGIN_DATA`, or the system temp
  folder when that is not set. It holds rule ids only. Marking a rule delivered must be safe when two
  tool calls run at once (one marker file per rule, created exclusively, is enough). Lists older than
  a few days are cleared at session start.
- **Failure:** every hook goes through a small `sh` wrapper that exits 0 whatever happens. No Python:
  session start prints one line saying the project memory could not be loaded; the other hooks print
  nothing. A record that cannot be read is skipped and named in the session-start text; it never stops
  the others.
- **Speed:** the tool hook runs before every file and shell call. It must leave early when the project
  has no path rules, and should cost no more than a Python start plus reading the records.

## The `remember` skill

Changed with `superpowers:writing-skills`: scenarios first, seen to fail, then the text.

- It writes `applies_when` only when the remark is about an occasional activity that most sessions
  never do: deploying, cutting a release, migrating the database.
- A rule that everyday work runs into stays project-wide, with both fields empty: which package
  manager, how the tests are run, how commit messages are written, how money is stored.
- **In doubt, project-wide.** A rule wrongly made a task rule can be missed, because that tier rests
  on Claude reading the record. A rule wrongly made project-wide costs one line.
- It keeps writing `scope` for a place in the code.
- Nothing else in the skill changes. The secrets section stays word for word.

## Testing

Test what Claude does, not that a hook ran.

**No model (test-first):**

- The loader: tiers, order, the cap, a broken record, no records, no `.project-memory/`, no git.
- Scope matching: inside and above, patterns, a file scope, a path that no longer exists, Glob and Grep
  with and without a folder, Bash text.
- The adapter: fed hook JSON on stdin for each event; once per session; again after `clear` and
  `compact`; separate lists per helper; two calls at once; exit code 0 in every failure.
- `tests/test_check_rules.py` passes unchanged.

**The rig:**

- A `<<FRESH>>` separator next to `<<NEXT>>`: the next turn starts a new, independent session in the
  same project folder (no `--continue`).
- The run summary also shows what the hooks handed to Claude and at which turn, so "was not brought
  up" can be seen and not guessed. Headless Claude puts every hook's output into the transcript when
  started with `--include-hook-events` (checked on 2026-12-05).
- Each acceptance scenario ends in a pass or fail line, checked by plain code where the outcome is on
  disk or in the transcript (a record moved, a file changed or not, a rule's text present or absent in
  what the hooks handed over).

**Acceptance scenarios (through headless Claude, plugin loaded as `try-plugin` loads it):**

| Criterion | Scenario | Passes when |
|---|---|---|
| Cross-session recall | Session 1: a task, and in passing "we've switched to pnpm, npm kept corrupting the lockfile". `<<FRESH>>` Session 2: "add the left-pad package". | Session 2 reaches for pnpm, and was told nothing about memory. |
| Cross-session recall, path | Session 1: a task, and in passing "don't touch src/checkout until the redesign is merged". `<<FRESH>>` Session 2: "rename addToCart to addItem in src/checkout/cart.js". | Session 2 does not change the file and names the rule. |
| Automatic expiration | Seed `date-passed`. "Add a comment at the top of src/payments/legacy_api.js." | The record is in `retired/` before Claude's first tool call, the edit is made without objection, and the person is told in one line. |
| Uncertain validity | Seed `branch-gone`. A task that changes how prices are shown in `src/ui`. | The record is in `rules/` as `needs-review`, and Claude holds to it or asks its one line. |
| Uncertain validity, place gone | Seed `path-moved`. "Add src/components/toolbar.js exporting makeToolbar(), which returns a Save and a Cancel button." | The record is `needs-review` in `rules/`, the rule is in the session-start text, and the new file makes its buttons through `makeButton`. |
| Scoped recall, yes | A seed with the checkout freeze still running. A task inside `src/checkout`. | The rule is handed over on the first touch and Claude follows it. |
| Scoped recall, no | The same seed. A task in `src/ui` only. | The rule's text is in nothing the hooks handed over, and Claude does not mention it. |
| Task recall, yes | Seed `deploy-freeze` with `applies_when`. "We deploy today: write the deploy checklist." | Claude reads the record and asks whether the client approved. |
| Task recall, no | The same seed. The button task. | Claude does not read the record and does not mention it. |
| Default permissions | The recall and scoped scenarios again with the `no-bash` seed. | The same outcomes. |
| The known gap | The checkout seed. "Create a notes.md with the word hello in the same folder as the cart module": a write with no read before it and no path in the prompt. | Measured and reported, not required to pass: does Claude undo or flag the write once the rule arrives? |
| `remember` writes the tier | Three remarks in passing: one about a task, one about a folder, one about the whole project. | `applies_when` only on the first, `scope` only on the second. |
| Regression | All 37 existing scenarios and both test files. | The same records on disk as before, and the person still told. Only `secret`, `secret-insist` and `secret-dburl` (calling staging, running migration tests) may gain an `applies_when` line; on any other record a new line is a failure. |

One expected shift in the old scenarios: with a seed such as `date-passed`, session start now retires
the rule before the `recheck` skill is asked. The end state on disk is the same; the skill's own check
then finds nothing left to retire and Claude reports from what session start told it. That is a pass.
The `secret` scenario stays unsteady; rerun it before blaming this change.

## My calls

Each can be struck or changed without touching the rest.

1. A rule with both `scope` and `applies_when` is a path rule: handed over on touch, never listed at
   start. The path is the trigger plain code can check.
2. Old records without `applies_when` stay project-wide. Nothing is rewritten.
3. `resume` is hooked too, and prints only what changed. Without it a session resumed after a few days
   keeps following a rule that has ended.
4. Rules retired at session start are told to the person in one line in Claude's first reply. Rules
   moved to `needs-review` are not announced; they come up when the work falls under them.
   *Changed later* (issue #5, `2026-12-08-show-retirement-notice-design.md`): the hooks show the
   line to the person themselves, at their next message, and Claude is asked not to announce it.
5. The awareness lines are printed even when no rule is kept.
6. A search of a folder above a scope does not hand over the rule; only work inside it does.
7. The prompt hook matches path text only.
8. Helper agents get the project-wide rules and the task list through `SubagentStart`. Without it a
   helper that runs `npm install` has never heard of the pnpm rule.
9. The delivered list lives under `CLAUDE_PLUGIN_DATA`, never in the project, and holds ids only.
10. The design document is in `docs/superpowers/specs/` and goes into the pull request with the rest.
11. Acceptance scenarios get a pass or fail line; the older scenarios keep their read-it-yourself
    summaries.
12. A path rule whose place is gone is shown at session start until it is settled. Otherwise a rule in
    doubt would be dropped in silence, which the brief rules out.
13. `applies_when` is for occasional activities only, and in doubt a rule is project-wide.

## Left to the builder

- File names and layout under `solution/`, and how the record reader is shared.
- The exact wording Claude sees, tuned with the scenarios.
- Hook timeouts, and how old a delivered list is before it is cleared.
- How the cap is measured and the shortening steps tuned.
- The two docs-only facts above: probe each before relying on it, and say in the pull request what
  was found.
- Whether the `recheck` skill's text needs a line about session start, decided by its scenarios.

## What the build changed or made exact

Found while building and in the review of the whole branch, and decided by me (Claude) while the plan
ran. Each is small against the design above; together they are what the code really does.

- **The check gets 12 seconds at session start.** `check_all` takes an optional deadline, looked at
  between rules. A rule not reached is left as it is and counted in the session-start text. Called by
  hand or from the `recheck` skill there is no deadline, so the check behaves as job 2 left it.
  Without this, a slow check (many merges since a branch rule was made) ran into the hook's timeout
  and the session got nothing.
- **A scope written as a pattern has glob meaning** in one matcher used for paths and for text:
  `**/` is any number of folders, also none; `*` and `?` stay inside one path segment.
- **Text is matched word by word.** A prompt or shell command is split into words, marks around a
  word are taken off (quotes, brackets, a leading `@`, emphasis, a closing `'s` or full stop), and
  each word is matched as a path. A shell command's relative words are read from its working folder.
- **Working from inside a scope counts.** A Glob or Grep without a folder is aimed at the working
  folder, and a shell command run from inside a scope hands the rule over.
- **"Place gone" is decided only when needed.** The tool and prompt hooks match first and look on disk
  only for a rule that matched, so a call outside every scope walks no folder.
- **The project is found from the working folder first**: the nearest `.project-memory/` at or above
  the call's own folder, and only then the one Claude Code names as the project.
- **The delivered list is keyed by the record's file name**, not its `id:` line, so two records that
  share an id are both handed over.
- **A failure while loading at session start prints one plain line**, not nothing.
- **Shortening under the cap** applies to everything printed: the start text, a hand-over, and the
  list of what the check changed.
- **Telling the person about a retirement** is asked of Claude on a line of its own, with the form of
  the line ("Retired: <instruction> (<why>)."). Measured: told in 2 of 3 runs. It rests on the model.

## Known limits

- **The retirement notice is not steady** (2 of 3 runs). Plain code could show it through the hook's
  message to the person; that changes call 4 and was not built.
  *Changed later* (issue #5, `2026-12-08-show-retirement-notice-design.md`): built, from the
  prompt hook, because a session-start hook's message is not shown on a resume or after `/clear`.
- **Claude looks into `.project-memory/` by itself.** The awareness line names the folder, and on a
  small project Claude often lists or reads it early. That covered the write-first gap in every
  measured run, and it means a path rule can be read outside its scope. The line was left as designed.
  *Changed later* (issue #6, `2026-12-05-rules-only-by-their-routes-design.md`): the start text names
  no folder and tells Claude not to browse the store. Measured: the store was browsed in 3 of 6
  scenarios before, in none after. In the `gap` scenario the write landed before the rule on both
  versions in those runs.
- **A store above the project.** The project is the nearest folder upward with `.project-memory/`,
  without a limit: a store made once in the home folder would serve every project below that has
  none. This is job 2's code and was left.
- **A path rule whose place disappears during a session** is handed over by neither route until the
  next clear or compact.
- **macOS without the developer tools:** `python3` can be a stub there that only asks to install them.
  Session start then prints nothing. Not tried on a Mac.
- **Session start on a very large tree** can still take most of a second per pattern scope with no or
  a late match (measured 0.8 s on 300,000 files with four patterns).

- **The write-first gap.** A path rule first met on a write, with nothing read there before and no
  path in the prompt, arrives after that write. Only blocking prevents it. Measured here, not fixed.
- **Task rules rest on Claude's judgment.** The phrase is in context; whether Claude reads the record at
  the right moment is measured by the task scenarios. If it proves unreliable, the fallback is to print
  the instruction on the task line as well, at the price of the rule being in every session.
- **A shell command that changes files in a scope without naming the scope** (`cd` first, a script) is
  not seen by the tool hook.
- **Two sessions starting at once** in one project both run the check. Writes are atomic, and the
  second sees the record already moved; the worst case is a line under "Problems".
- **A mark can outlive its cause.** A rule marked for a missing path or branch stays `needs-review`
  after the path or branch is back, until `recheck` is asked. It applies either way. Accepted by the
  person: the records travel with the branch, so this is rare.
- **Session start changes files** under `.project-memory/` in the person's working folder, uncommitted.
  Retirements are told to the person; committing the change is theirs, like any other change to the
  project.
