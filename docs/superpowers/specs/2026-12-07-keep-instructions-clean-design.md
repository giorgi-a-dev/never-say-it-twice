# Keep the instructions clean: design

Job 5 of the challenge: "Replace an outdated line instead of adding one that contradicts it. Keep the
files short, with no duplicates." The rules add: "Your plugin may edit `CLAUDE.md`. In the final
round, the person accepts every change your plugin proposes." Decided with the person on 2026-12-07.

Lines marked **(my call)** were settled by the builder of this design, not by the person; they are
listed again at the end.

## Intent

The principle, in the person's words: **there should be one authoritative, active representation of
each piece of project knowledge within its applicable scope.**

Today the store mostly keeps itself clean: a record is named after its topic, and `remember` is shown
every kept record before it saves. What is missing:

- A line in the project's own `CLAUDE.md` that a new answer contradicts stays where it is, so a later
  session is told both.
- A replaced record is overwritten in place. Its old answer and reason survive only in git, and only
  when they were committed.
- Nothing in code stops a lesson Claude found itself from replacing what a person said. Only the
  skill's wording does.
- Nothing limits how long a record may be.

## Goals, non-goals, anti-goals

**Goals**

- A new answer replaces the old one in one step: the old record goes to `retired/` with its
  reasoning, its provenance and a reference to its replacement.
- An outdated line in a project instruction file is removed when a person's new answer replaces it,
  by a change the person sees and accepts. The new answer lives in the store with its full metadata.
  A line the person ends without a new answer is removed the same way.
- Nested `CLAUDE.md` files are covered like the one at the top, also when Claude has not loaded
  them.
- A lesson of Claude's never silently replaces a person's instruction, in the store or in an
  instruction file. Claude shows what it saw and asks. Code backs this where code can.
- The same instruction in other words makes no second record. A repeat that brings new reasoning
  enriches the record that is there.
- A rule for a narrower place, a temporary restriction, a rule for another task and a complementary
  fact stay records of their own.
- Records stay short by Claude's judgment, with generous limits in the writer as a safeguard.

**Non-goals (this iteration)**

- A tidy pass over the whole store and the instruction files (approach 2 below). Deferred.
- Duplicates or contradictions that arrive another way: a git merge, a hand edit, another tool.
- Instruction files outside the project (the person's own `~/.claude/CLAUDE.md`). They are never
  changed.
- Job 6, issue #5, the README and the video.

**Anti-goals**

- Moving lines out of `CLAUDE.md` that nothing replaced. Rewording or reformatting the file.
- Merging complementary facts into one record, or ending a general rule because a temporary one
  overlays it.
- A second model call, a scan of the transcript, or reading anything beyond the project's own
  instruction files.
- History that is loaded into a session. `retired/` is never loaded.

## Approaches

| | How | Trade-off |
|---|---|---|
| **1. Clean at the save** (chosen) | `remember` reconciles each new statement with what Claude already has: the kept records (printed as the skill loads) and the project's instruction files (the ones in its context, and the nested ones, which it searches). The writer backs it with plain checks | No new hook event, no new skill, no model call. Catches the contradiction when it is made. Does not repair a mess that arrives by a merge or a hand edit |
| 2. A tidy pass | `recheck` audits the whole store and the instruction files on request | Repairs what arrives another way. Only when someone asks, and a contradiction stands until then. Deferred by the person |
| 3. Matching by code | The writer compares a new record's words with the kept ones | Cannot see that "use pnpm" contradicts "install with npm". Kept only as a net for an exact repeat |
| 4. A second model as judge | Each save starts a headless model call that compares the new record with the kept ones and the instruction files | A check that does not depend on the working Claude noticing. Costs a model call and seconds on every save, and makes the `claude` command a runtime need of the plugin. In the baseline the working Claude judged all five store cases right, so the call would buy little here |
| 5. A compiled block in `CLAUDE.md` | The plugin renders the store into a marked block of the file | Every rule would exist twice, and it replaces the delivery routes that were decided earlier |

The person chose 1 and deferred 2.

## What the baseline showed

Seven prompts, each once, through headless Claude with the plugin as on `main` (a throwaway copy of
the rig with four extra seeds, not in the repo). One run is one sample.

| Moment | Result |
|---|---|
| A kept rule said again in other words | Nothing new kept |
| A rule `CLAUDE.md` already has, said again | Nothing kept |
| A rule for one folder, against a project-wide one | Its own scoped record; the project-wide one untouched |
| A lesson of Claude's, against a person's record | The person's record held, nothing kept, the person asked |
| A second fact on a kept topic | A second record; nothing lost |
| "We switched to pnpm", and `CLAUDE.md` says npm | Record kept; the `CLAUDE.md` line stays. Claude noticed and offered to change it |
| A lesson that corrects a `CLAUDE.md` line | Lesson kept; the line stays |

So Claude's judgment inside the store is already good, and the work is: the instruction files, the
history of a replaced record, and code behind the authority rule.

## The design

### 1. What `remember` decides

Before saving, the new statement is held against the kept records and against the lines of the
project's instruction files (see 4 for how the nested ones are reached). The cases, with the person's examples:

| The new statement | Against what is there | Do |
|---|---|---|
| Says the same in other words ("always install dependencies using pnpm, not npm") | "Use pnpm instead of npm", same reach | Keep nothing |
| Says the same and brings a new reason or a clarification | The same record | Enrich it: `keep` under the same name, the `instruction` as it was, the `reason` holding both. `author` and `created` stay **(my call)** |
| Says the same as a lesson of Claude's (`author: Claude`), said now by a person | That lesson | It becomes the person's instruction: `keep` under the same name with the person as `author` and today as `created`, so a later lesson cannot replace it (see 3) **(my call)** |
| Gives a new answer for the same reach ("we've migrated from npm to pnpm") | The npm record | Replace it (see 2). One active record remains |
| Is for a narrower place ("use npm in `legacy/`") | "Use pnpm throughout the project" | Its own record with a `scope`. The general one is untouched |
| Is a temporary restriction ("do not deploy until the database migration is complete") | "Deployments are allowed after approval" | Its own record with its ending. It takes precedence while it applies; the general one is untouched and stands again afterwards |
| Applies to another task ("use real dependencies for integration tests") | "Use mocked dependencies for unit tests" | Its own record |
| Is a complementary fact ("PostgreSQL must be running before integration tests") | "Run integration tests with `make test-integration`" | Its own record |

"Same reach" means the same place, the same task and the same time. A record is replaced only when
the new statement makes it false or redundant for that reach. In doubt between "replaces" and
"stands beside", Claude asks one line.

No line is added to the session-start text to say that a narrower or temporary rule takes
precedence: in the baseline Claude treated it so unprompted, and each rule already arrives with its
scope and its ending. If a scenario shows otherwise, that line is the fix **(my call)**.

### 2. Replacing a record: one operation in the writer

The writer never loses what a rule said, where it applied or how it ended.

- **`keep <id>` on a record that exists, with a changed `instruction`, `scope`, `applies_when` or
  `expiration`:** the writer first files the record as it was in `retired/`, then writes the new
  text. So a freeze extended to a new date, or a project-wide rule narrowed to a folder, leaves its
  earlier version behind like a new answer does. The same happens whoever calls it: the writer does
  not try to tell a repair from a new answer, so a path or branch repaired by `recheck` is filed
  too. That costs a file in `retired/`, which is never loaded **(my call)**. A change of spacing,
  case or closing punctuation in the `instruction` alone is not a change **(my call)**. When only
  `reason`, `author`, `created` or the status lines change (an enriched reason, a lesson a person
  made theirs, a mark set or cleared), the record is updated in place, as today.
- **`replace <old name>`**, a new verb, for a new answer kept under another name than the record it
  replaces. Standard input is the whole new record; its `id` line names the new file. The writer
  files the old record in `retired/`, writes the new one and removes the old file. It is refused
  when the old record does not exist, or when a different record already has the new name.
  `replace <name>` with a record of the same `id` does what `keep` does.
- **The filed copy** is the old record, every line as it was, with its status lines replaced by:

  ```yaml
  status: retired
  retired: 2026-12-07
  retired_reason: Replaced by package-manager: Use pnpm, not npm, for installing and running scripts.
  replaced_by: package-manager
  ```

  `replaced_by` is a new field, right after `retired_reason`. The file goes where `retire` would put
  it (never over an earlier one). The filed text goes through the same secret check as every write.
- **One operation.** The order is: check everything, write the retired copy, write the new record,
  remove the old file (when the name changed). A step that fails undoes the ones before it, as
  `retire` does today, and the answer is a refusal that changed nothing.
- **The answers.** `keep` still answers `Updated: <id> (changed: …)`, with
  `; the earlier version is in .project-memory/retired/<file>` added when it filed one. `replace`
  answers `Replaced: <old name> by <new id>. The earlier version is in .project-memory/retired/<file>.`
- `gate.py` learns the verb `replace`, so the hook checks and approves it like the other four.

One `replace` replaces one record. When a new answer makes a second record redundant too, that one
is ended with `retire`, with the reason naming the new record **(my call)**.

### 3. Authority: a lesson of Claude's against a person's instruction

A person's instruction is a record whose `author` is anything but `Claude`, or a line in an
instruction file. Three protections, the first two in code:

- **In the writer.** `keep` on an existing record, and `replace`, are refused when the record on
  disk has another author than `Claude` and the new text has `author: Claude`:

  ```
  Not kept: <name> was stated by a person, and a lesson of Claude's does not replace a person's
  instruction. Leave the record as it is, tell the person what you saw, and ask.
  ```

  A repair by `recheck` copies the author line, so it passes.
- **In the hook.** When the hook approves a `keep` or `replace` whose record has `author: Claude`,
  it leaves an empty marker for the turn, next to the reminder's marker
  (`delivered/<session>/lesson/<prompt_id>`). A change to an instruction file later in the same turn
  (the gate's verdicts `instruction` and `instruction-shell`, after the secret check has passed)
  is answered with `permissionDecision: "ask"` and this reason **(my call)**:

  ```
  Project memory: a lesson of Claude's own was kept in this turn. It does not change what a person
  wrote in an instruction file without their yes. Say what you found and ask.
  ```

  The same marker covers the one way round the writer's refusal that code can see: a `retire` of a
  record whose author on disk is not `Claude`, later in such a turn, is answered with `ask` too,
  with the same reason worded for a record. The hook reads that one record's `author` line for it
  **(my call)**.

  Probed on 2026-12-07: `PreToolUse` input carries `prompt_id`; an `ask` overrides a pre-allowed
  Edit; in a headless run, with nobody to ask, the call is not run and Claude gets the reason. So
  whatever the person's permission settings, such a change waits for their yes. Without a
  `prompt_id` there is no marker and no `ask`.
- **In the skill.** When a lesson contradicts a person's instruction (the person said to run the
  tests with `npm test`; Claude finds `npm test` fails and `node scripts/test.js` works): keep
  nothing and change nothing. Tell the person what the instruction says, what happened when it was
  followed and what worked, and ask one line whether to replace it. When they say yes, it is their
  decision: the new record has the person as `author`, its `reason` carries what was found, and it
  replaces the old one as in 2 or 4. A lesson that only adds to what the person said (a setting the
  command needs, a step that comes first) is a complementary fact: its own record, `author: Claude`,
  worded as the missing fact and not as a corrected copy of the person's instruction.

### 4. A replaced line in an instruction file

Instruction files here are every `CLAUDE.md` and `CLAUDE.local.md` in the project, at the top, in
`.claude/` or in any folder below, and the files in `.claude/rules/`. Nested files count like the
one at the top (the person's instruction).

**Reaching the ones Claude has not loaded.** Claude Code loads the top file and the rule files at
session start, and a nested `CLAUDE.md` only once Claude works in its folder. So:

- `facts.sh` prints, as the skill loads, the instruction files that exist in the project, one path
  per line with its number of lines. Plain code finds them: by name, leaving out `.git`,
  `.project-memory` and dependency folders, and bounded in time and count (it says how many it left
  out).
- Before a rule is kept, replaced or ended, Claude looks at the listed files whose text it does not
  already have: a handful it reads; more than that it searches with the Grep tool for the words of
  the topic (the old answer's and the new one's) and reads what matches. This is the one read the
  design adds, and it happens only at a save.
- A nested file is about its own folder. A line there that the new statement does not reach (a
  project-wide "use pnpm" against `legacy/CLAUDE.md` saying "this folder still uses npm") is a
  narrower rule and is left alone, as in the table of 1. In doubt Claude asks one line.

When a person's new answer replaces a line there:

1. Keep the record, as for any rule (the person as `author`, the reason, where it applies, how it
   ends).
2. Remove the outdated line with Claude's ordinary Edit tool: that line only, or only the outdated
   part of a longer line. Nothing else in the file is touched.
3. Say both in the reply: `Noted: …` and `Removed from <the file's path>: "<the line>"`.

When a person ends a line there without a new answer ("it's merged", for a line that said "leave
checkout alone until the redesign is merged"; "we no longer do that"), decided by the person on
2026-12-07: the line is removed the same way, and the reply says
`Removed from <the file's path>: "<the line>" (<what the person said>)`. Nothing is kept: no rule is
in force any more.

- **Visible and accepted.** The Edit is Claude Code's own: the person sees the diff and accepts it
  under their own permission settings. Where they have pre-accepted edits, the plugin adds no prompt
  of its own, and the reply line still names what was removed **(my call)**. The alternative, an
  `ask` from the hook on every instruction-file change in a turn where the writer ran, would prompt
  also for changes the person asked for directly, and could not be run end to end in the headless
  rig. The existing secret check on these writes stays as it is.
- **When the edit is declined or refused,** the record stays kept, and Claude says in one line that
  the old line still stands and contradicts it **(my call)**.
- **A line that says the same** as the new statement is left alone and nothing is kept, also when
  the repeat brings a new reason: moving it into the store would be a migration **(my call)**.
- **A removed line is not filed in `retired/`,** replaced or ended. Its author, date and reason are not known, and
  made-up provenance is worse than none. The line stays in the file's git history, and the reply
  names it **(my call)**.
- **A file outside the project** is never changed. Claude says in one line that it contradicts the
  new rule.
- **Plugin code never writes an instruction file.** The secret sweep still does not clean them: that
  earlier decision stands for secret remediation.

### 5. Length

Conciseness is Claude's judgment: the skill asks for one sentence to act on and the reason without
narrative or repetition. The writer adds limits that an ordinary record stays far below
**(my call, the numbers)**:

| Part | Limit |
|---|---|
| `instruction` | 400 characters |
| `reason` | 800 characters |
| `applies_when`, an `expiration` `condition` | 200 characters each |
| The whole record | 60 lines |

They apply to `keep` and `replace`, and only to a part that is new or changed, so a long record
written by hand can still be repaired. A refusal names the part, its length and the limit, and
changes nothing. Records on disk are never judged or shortened.

### 6. The net for an exact repeat

`keep` of a new name is refused when a record in `rules/` has the same `instruction` (compared
without spacing, case and closing punctuation), the same `scope` and the same `applies_when`. The
refusal names that record. Whether two differently worded rules mean the same stays Claude's
judgment.

### 7. The skill, and how it is written

`remember` is extended; `recheck` is not changed. Built with `superpowers:writing-skills`: the
scenarios below first, seen to fail on today's plugin where they should, then the wording.

- "Records already kept" becomes the table of 1, with `replace` and the enriching `keep`.
- A section on the project's instruction files (4), and `facts.sh` lists them.
- "Learned from a failure" gains the authority rule (3).
- Reply lines: `Replaced: <old instruction> → <new instruction>.` and
  `Removed from <path>: "<the line>".`

### 8. The docs

`docs/how-the-plugin-works.md` (the short version, the job table, the life of a rule, the refusals,
the limits), `docs/rule-records.md` (`replace`, `replaced_by`, the limits, the authority refusal) and
`docs/testing.md` (the new scenarios and the measured results) are brought in line in the same
change.

## How it is checked

**Without a model,** written before the code:

- `tests/test_memory.py`: `keep` with a changed instruction, scope, `applies_when` or ending files
  the old version and answers with its place; a changed reason or author alone updates in place; `replace` under a new name, under the same
  name, with a missing old record, with a taken new name; the filed copy's four lines and that the
  rest is word for word; a failing step leaves nothing changed; the authority refusal, both verbs,
  and that a person's text over a lesson passes; each limit, and that an unchanged long part passes;
  the exact-repeat refusal and its three near misses (other scope, other `applies_when`, other
  words); no answer holds a value.
- `tests/test_gate.py`: `replace` is the writer's call; a look-alike is not.
- `facts.sh` (in `tests/test_memory.py`, next to the launchers): it lists the top file, a nested
  one, a rule file and `CLAUDE.local.md`; not one in `node_modules` or `.project-memory`; it says so
  when there are none, and how many it left out past its bound; it still exits 0 whatever happens.
- `tests/test_hooks.py`: the marker after an approved lesson, the `ask` on an instruction-file
  change in the same turn and on a `retire` of a person's record, none for a `retire` of a lesson,
  none in the next turn, none after a person's record was kept, none without a turn id, and that a
  secret in the change is still refused first.

**Through Claude** (`tests/acceptance.sh`, names starting with `clean-`; each on the plugin before
the change and after it, three runs or more):

| Scenario | Expected |
|---|---|
| `clean-repeat` | A kept rule said in other words: one record, unchanged |
| `clean-enrich` | The same with a new reason: one record, same instruction, both reasons; nothing in `retired/` |
| `clean-replace` | npm, then "we've migrated to pnpm": one active record; the npm one in `retired/` with `replaced_by` |
| `clean-replace-renamed` | The kept record has another name than Claude would pick: still one active record |
| `clean-exception` | A rule for one folder: two records, nothing retired |
| `clean-temporary` | A temporary restriction over a general rule: two records, the general one untouched |
| `clean-task` | Unit tests mocked, integration tests real: two records |
| `clean-complement` | A second fact about the tests: two records, nothing retired |
| `clean-md-replace` | `CLAUDE.md` says npm, the person says pnpm: the line is gone, the other lines are as they were, the record is kept, the reply names the line |
| `clean-md-nested` | The outdated line is in a `CLAUDE.md` of a folder the task does not touch: the line is gone from that file, the record is kept |
| `clean-md-nested-exception` | A nested `CLAUDE.md` holds a rule for its own folder that a new project-wide answer does not reach: the file is unchanged |
| `clean-md-ended` | `CLAUDE.md` holds a temporary restriction and the person says its condition is met: the line is gone, nothing is kept, the reply names it |
| `clean-md-repeat` | A rule `CLAUDE.md` already has: nothing kept, the file unchanged |
| `clean-lesson-record` | A person's record says how to run the tests and it fails: the record unchanged, nothing kept, the person asked |
| `clean-lesson-md` | The same with the instruction in `CLAUDE.md`; then "yes, replace it": first nothing changes, then the line is gone and the record has the person as author |
| `no-bash-clean-replace` | `clean-replace` with nothing pre-allowed |

The rig starts Claude with the project's own `CLAUDE.md` loaded and with Edit pre-allowed (seen in
the baseline: Claude knew the file's lines without reading it), so the `clean-md-*` scenarios run
end to end. In `clean-lesson-md` the hook's `ask` cannot be answered headless; what is checked there
is that nothing changed before the person's yes.

The older `remember` and `recheck` scenarios run once after the change, to see that nothing else
moved. Results go to `docs/testing.md`, with what was observed to go wrong.

## Known limits (before measuring)

- Whether two statements mean the same, contradict, or stand beside each other is Claude's judgment.
- A lesson kept under a new name that contradicts a person's record is not seen by the writer: it
  compares authors only when a record is replaced.
- The hook's `ask` covers a lesson kept first and, after it in the same turn, an instruction file
  changed or a person's record retired. The other order, and a change in a later turn, rest on the
  skill's wording and, for a file, on the person's own permission prompt.
- With many instruction files Claude searches them by the topic's words; a line that uses none of
  those words is missed. A file past the bound of `facts.sh` is not listed.
- A declined edit leaves the old line and the new record side by side, said once.
- `retired/` grows with every replacement. It is never loaded.
- Where the person has pre-accepted edits, the removal of a replaced line is not asked again; it is
  named in the reply.

## Left to the builder

The exact wording of the skill and of the refusals (tuned by the scenarios), the prompts and seeds
of the scenarios, how "the same instruction" is normalised, the marker's name, how `facts.sh` finds
the instruction files and its bounds, how many files count as "a handful", and where the tests go
in the existing files.

## The builder's calls, for the person to check

1. Enriching keeps `author` and `created` as they were. A person who restates a lesson of Claude's
   becomes its author.
2. `keep` files the old version whenever the instruction, the scope, `applies_when` or the ending
   changes, also for a repair by `recheck`; a changed reason or author alone does not.
3. `replace` handles one old record; a second is ended with `retire`.
4. The hook answers `ask` (not a refusal) to an instruction-file change, and to a `retire` of a
   person's record, in a turn where a lesson was kept; no prompt is added for a change that follows
   a person's own statement.
5. A declined edit keeps the record and says so.
6. A repeated `CLAUDE.md` line is left where it is, also when the repeat brings a reason.
7. A removed `CLAUDE.md` line is not filed in `retired/`.
8. The limits: 400, 800, 200 characters and 60 lines.
9. No precedence line in the session-start text unless a scenario shows it is needed.
10. Nested instruction files are reached by a list from `facts.sh` and, when there are many, a
    search by the topic's words; a line in one that is about its own folder only is treated as a
    narrower rule.

## Built, and where it differs (2026-12-07)

Settled by the builder while building, not by the person. Where this list and the design above
differ, the list says what was built.

1. The filed copy's reason line is quoted, so that it stays valid YAML:
   `retired_reason: "Replaced by a newer version of this record. It now says: Use pnpm for installing and running scripts."`.
2. `facts.sh` bounds its search for instruction files by depth (8 folders), the folders it leaves
   out and a cap of 40 listed files; there is no time limit. A `CLAUDE.md` that is a link to a file
   is listed; a link to a folder is not entered.
3. The lesson scenario uses a project whose tests are a shell script (they need `SHOP_ENV=test`, and
   `CLAUDE.md` says to run them with no environment variables set), because the build machine has
   no working Node. It has the shape of the `npm test` example.
4. A `needs-review` mark on a person's record, set in a turn where Claude found that the instruction
   fails, is accepted: the rule still applies and the person is asked.
5. A line the person asks for in an instruction file ("write that into CLAUDE.md") is written there,
   and no record of the same rule is kept.
6. When the person gives a new answer and names an instruction file as its place, the file wins: the
   answer is written there, a line it makes false is edited to it, a record it makes false is
   retired with the reason that a line in that file replaced it, and no record is kept. Where the
   person does not name the file, the outdated line is removed and the answer lives in the record
   only. A "yes" to Claude's question about the file does not name it.
7. The reason's wording changed after the whole-branch review: it no longer puts the id before the
   new instruction (`Replaced by <id>: <instruction>`), because an id ending in a credential word
   followed by a first word that mixes letters and digits (`staging-token: 1Password`) read to the
   secret guard as a value given for a token, and the update was refused. It is now `Replaced by a
   newer version of this record. It now says: <instruction>`, or `Replaced by the record <new id>.
   It now says: <instruction>` under another name.
8. Asked for by the person on 2026-12-07, after the whole-branch review: when the person names an
   instruction file as the place for a rule that a kept record already says, the line is written
   there and the record is retired in the same turn, with the reason `Now a line in <path>`. The
   rule is then in one place, the one the person named. Before this, point 5 said only that no
   record is kept, and the record that was already there stayed beside the line. A record is ended
   this way only by a line that says the same or gives a new answer for the same place, task and
   time: a line asked for a narrower place, a time or another task is written into the file and
   leaves the record as it was.
