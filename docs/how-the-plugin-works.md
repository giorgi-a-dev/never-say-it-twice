# How the plugin works

Never say it twice gives Claude Code a memory for one project. You say something once, in passing
("don't touch checkout until the redesign is merged"), and a later session knows it, follows it where
it applies, and drops it when it is over.

This page is for someone who uses the plugin, or wants to know what it does before installing it.
It describes the plugin as it is now. For the file format see [rule-records.md](rule-records.md); for
the tests see [testing.md](testing.md).

## The short version

| When | What happens | Who does it |
|---|---|---|
| You state a decision, a rule or a restriction | It is kept as one small file in `.project-memory/rules/` | The `remember` skill decides; the plugin's writer checks the record for secrets and saves it |
| You give a new answer to a rule already kept ("we've switched to pnpm") | The record is rewritten with the new answer, and the earlier version is filed in `.project-memory/retired/`. One active record per rule remains | The `remember` skill decides that it replaces; the writer files the earlier version and saves the new one |
| A line in the project's `CLAUDE.md` (or another instruction file) says what your new answer replaces, or what you just said is over | Claude removes that line with its ordinary Edit, in the same turn, and names it in its reply. When you named the file as the place for the answer, that line is edited to the new answer instead, and no record is kept | The `remember` skill decides; Claude makes the edit, and you see it like any edit. Plugin code never writes an instruction file |
| A shell command Claude ran fails | Claude is reminded, once per turn, that a lesson about the project may follow. A lesson it then finds and checks is kept like any other rule, and you are told in one line | A hook decides when, with plain code; the `remember` skill decides whether |
| A session starts | The store is cleaned of anything that looks like a secret. Every kept rule is checked. Ones that are over are retired, and the plugin shows you one line for each at your next message. The project-wide rules are given to Claude | A hook, with plain code |
| Claude works in a folder a rule is about | That rule is handed to Claude, once | A hook, with plain code |
| Your message names a path a rule is about | That rule is handed to Claude before it answers | A hook, with plain code |
| Claude starts a task a rule is about (say, a deploy) | Claude reads that rule's record first | Claude, from a list it got at session start |
| You ask whether the rules still hold | The check runs, and Claude judges the ones plain code cannot | The `recheck` skill |
| Claude changes `.project-memory/` other than through the writer, or writes a secret into `CLAUDE.md` or `.claude/rules/` | The tool call is refused, with the reason (for the instruction files: when the change, or the command's own text, holds a secret) | A hook, with plain code |
| Claude reads `.project-memory/` | The store is cleaned first, then the read goes on | A hook, with plain code |
| A turn ends | The store is cleaned again. When something was removed, Claude is asked to tell you in one line | A hook, with plain code |
| You say a rule keeps being broken, or ask to have one blocked | The rule's record is marked blocking | The `remember` skill decides; the writer marks the record |
| Claude makes a call that a blocking rule forbids | The call is refused, with the rule, why, who set it, what matched and how it ends | A hook, with plain code |
| Claude makes a call that goes against a rule it was given, that code can check and that is still a reminder | The call goes on once, Claude is told, and the rule is blocking from then on. Not when your message named what the call changes or runs | A hook, with plain code |
| You allow going against a blocking rule once, for a file or command you name | Claude asks for the exception; it is granted for what you named, and the rule stays as it is | The `remember` skill asks; a hook checks that you named it |
| Claude's first touch of a folder is a write, and the folder's rule has not reached it | The write is withheld once and Claude is given the rule | A hook, with plain code |
| You type `/never-say-it-twice:rules` | You are shown everything that is kept: the rules in force, the ones in doubt and the newest of the ones that ended, each with who, when, why, where, how it ends and whether code enforces it. Nothing is changed | Plain code makes the overview; Claude gives it to you as printed |

The plugin tells Claude a rule at the right moment, and in three cases it stops a tool call:

- **A rule that blocks.** A rule plain code can check (a place not to change, commands not to run)
  that was broken once, or that you asked to have blocked, refuses the call that goes against it.
  See [A rule that keeps being broken](#6-a-rule-that-keeps-being-broken).
- **A rule that has not arrived yet.** A write into a folder whose rule Claude has not been given is
  withheld once, so the rule is there before the write. This is about delivery, not about a rule
  being broken. See [The rule arrives where it belongs](#3-the-rule-arrives-where-it-belongs).
- **Its own memory and the instruction files.** A change of `.project-memory/` that does not go
  through its writer, a read of `.project-memory/` it cannot check first, and a secret going into
  `CLAUDE.md`, `CLAUDE.local.md` or `.claude/rules/`. See
  [Never a secret: the code check](#never-a-secret-the-code-check).

In one more case it asks you first: in a turn where Claude kept a lesson of its own, before Claude
changes an instruction file or ends a rule a person stated (see
[A lesson against what a person said](#a-lesson-against-what-a-person-said)).

## What it covers of the six jobs

The challenge scores six jobs. This is where the plugin stands on each.

| Job | State |
|---|---|
| 1. Remember what was agreed, and why | Done: `remember` keeps it with who, when and why, and the hooks bring it back in a later session |
| 2. Know when a rule stops applying | Done: the check ends a rule on proof, marks one in doubt, and runs by itself at session start |
| 3. Apply a rule only where it belongs | The ground is laid: path rules arrive only in their folder, task rules are listed by phrase only |
| 4. Learn from what went wrong | Done: `remember` keeps "how the project really works" when you say it. After a shell command failed, a hook reminds Claude, and a lesson it found and checked is kept and brought back like any rule. Whether one is kept is Claude's judgment: measured, not certain (see the limits) |
| 5. Keep the instructions clean | Done for what is said in a session: `remember` holds each new statement against the kept records and the project's instruction files. A repeat keeps nothing, a new answer replaces the record (the earlier version is filed), and an outdated line in a `CLAUDE.md` is removed. A lesson of Claude's does not replace what a person said without their yes. Whether two statements say the same or contradict each other is Claude's judgment: measured, not certain (see the limits). Not built: a tidy pass over what arrives by a merge or a hand edit |
| 6. Stop a rule being broken again | Done for what plain code can see: a rule about a place not to change or commands not to run blocks after one attempt you did not name, or on your word; you can allow an exception, set it back to a reminder, correct or end it. Guidance code cannot check stays a reminder. Whether Claude writes the form and uses the verbs is its judgment: measured, not certain (see the limits) |

Beyond the six jobs there is one extension: an overview of everything that is kept, which you ask
for with `/never-say-it-twice:rules` (see [Looking at what is kept](#7-looking-at-what-is-kept)).

## The life of a rule

### 1. You say it

You do not have to ask for anything. The `remember` skill is described to Claude as "use when the
person states a decision, a standing rule, a convention or a preference, sets a temporary restriction,
corrects how the project really works, says a condition has been met, or agrees to replace or drop an
instruction the project has". It applies also when the remark sits inside a request about something
else:

> Add a formatPrice helper in src/ui/price.js. Oh, and don't touch anything under src/checkout until
> the redesign is merged, Lena is rewriting it on her branch.

Claude does the task and also keeps `.project-memory/rules/checkout-freeze.yaml`, through the
plugin's writer, then tells you in one line:
`Noted: Do not modify anything under src/checkout (until feature/checkout-redesign is merged into main).`

What it decides while writing the record:

- **Keep it or not.** A decision, a convention, a restriction with an end, or how the project really
  works is kept. An instruction for the task in hand ("make this button blue") is not. When it cannot
  tell, it asks one line: "Keep that as a project rule?" A rule you ask to have in an instruction file
  ("write that into CLAUDE.md") is written there instead, and no record of it is kept.
- **Where it applies.** A place in the code becomes the rule's `scope`. An occasional activity
  (deploying, cutting a release, migrating the database) becomes its `applies_when` phrase. Everything
  else holds for the whole project: a tool choice ("use pnpm"), a way of working ("commit messages in
  English"), or a coding principle ("follow the SOLID principles", "prefer composition over
  inheritance"). In doubt the rule is project-wide.
- **How it ends.** Never, on a day, when a branch is merged, when the code changes, or when a person
  says so. The ending is written down now, with the facts needed to check it later.
- **What code can check.** A rule that forbids changing a place, or running a command, also gets a
  `forbids` block that says so in a form plain code can test (see
  [A rule that keeps being broken](#6-a-rule-that-keeps-being-broken)). Guidance gets none.
- **Topic, not answer.** The record is named after the topic (`package-manager`). When you later change
  your mind, the same record is rewritten and its earlier version is filed; there are never two
  active records that contradict each other. What it is held against first is in
  [1c](#1c-against-what-is-already-there).
- **No secrets.** A token, a password, an `.env` value or an address with a password in it is left
  out, whatever you say (what the check can miss is under [Limits](#never-a-secret)). The rule is
  kept and names where the value lives. Claude leaves the value
  out by itself, and plain code checks every record before it is saved: the writer refuses one that
  looks like it holds a secret, and says which line. See
  [Never a secret: the code check](#never-a-secret-the-code-check).

You can also call it by name: `/never-say-it-twice:remember commit messages are written in English`.

### 1b. Or nobody says it: a lesson from a failure

Sometimes nobody states the rule. Claude runs the tests the way the README says, they fail, and it
finds out by itself what this project needs. Without the plugin the next session fails the same way.

A hook runs after every shell command of the main session. When the command failed (it exited
non-zero, or it printed a non-zero exit code of its own, as in `sh scripts/test.sh; echo "exit: $?"`),
the first time in a turn the hook adds this to what Claude sees, right after the failure:

```
Project memory: a command failed. Carry on with the task. If you find out why, and have seen what works instead, and the cause is how this project works (the right command, a step that has to come first, a setting it needs), keep that with the remember skill before you finish this turn. Keep nothing for a bug in the code you are working on, a typo, a search that found nothing, or an outage that will pass. This note comes once per turn and holds for every later failure in it.
```

Plain code decides *when* (a command failed); whether there is anything to keep is Claude's judgment,
guided by the `remember` skill. A failure alone is no reason to keep anything. A lesson is kept when
it is all four:

| | Meaning |
|---|---|
| About this project | It says how this project works, not how shells or tools work in general |
| Checked | Claude saw what works. It is not a guess about the cause |
| Lasting | It will still be true in a later session |
| Useful beforehand | Knowing it would have prevented the failure |

So a bug in the code being written, a typo, an outage and a search that found nothing leave no
record. What is kept is the lesson, not the failure: the `instruction` says what to do, the `reason`
says in a sentence what failed and what was found, and the author is `Claude`, so what you said and
what Claude observed stay apart:

```yaml
id: running-tests
instruction: Run the tests with SHOP_ENV=test set, as in `SHOP_ENV=test sh scripts/test.sh`.
reason: Without it scripts/test.sh refuses to run, because the tests reset the orders table.
scope: []
author: Claude
created: 2026-12-06
status: active
expiration:
  type: none
```

Nothing is asked first, unless the lesson goes against what a person said (see
[A lesson against what a person said](#a-lesson-against-what-a-person-said)). You are told in one
line, `Learned: Run the tests with SHOP_ENV=test set (scripts/test.sh refuses to run without
it).`, and a "no, that's wrong" from you corrects or ends the
record through the same skill. From there a lesson is a rule like any other: the same writer and
secret check, the same groups, the same ways back into a later session.

The reminder is not given for a helper agent's command, a command you interrupted, a command that
concerns project memory itself (the writer's own refusals), or a tool other than the shell.

### 1c. Against what is already there

Before anything is kept, the `remember` skill holds the new statement against the records already
kept (printed as the skill loads) and against the project's instruction files. One rule is held
once, in one place.

| The new statement | What happens |
|---|---|
| Says what a kept record or an instruction file already says, in other words, and names no file as its place | Nothing is kept, nothing changes |
| Says what a kept record already says, and your own message names an instruction file as the place for it ("And CLAUDE.md should say that we install and run everything with npm") | The line is written in that file as you asked, and the record is retired in the same turn with the reason `Now a line in <path>`. The rule is in one place, the one you named (below) |
| Says the same and brings a new reason | The record keeps its instruction, author and day, and its reason holds the old one and the new one. When the rule is a line of an instruction file, the line is left as it is and nothing is kept |
| Says what a lesson of Claude's (`author: Claude`) says, now from you | The record keeps its instruction and becomes yours: you are its author, and today its day. A later lesson cannot replace it |
| Gives a new answer for the same place, task and time ("we've switched to pnpm", against "use npm") | The record is replaced (below). One active record remains |
| Is for a narrower place, holds for a time, is about another task, or adds a fact beside it ("under src/payments we use yarn", "do not deploy until the migration is complete", "integration tests use the real dependencies") | A record of its own. The one already there is untouched. When your own message names an instruction file for it ("And have CLAUDE.md say that under src/payments we use yarn"), the line is written there in place of a record, and the record already there is untouched all the same |
| Says a condition is met, or a rule is over | The record is retired, or the line removed (below) |

Whether two statements say the same, contradict each other or stand side by side is Claude's
judgment. When it cannot tell whether a statement replaces a rule or stands beside it, it asks one
line.

**Replacing a record.** The new answer goes through the writer like any record. When the rule
itself changes (the instruction, other than in spacing, capitals or closing punctuation; the scope's
entries; `applies_when`; or the ending), the writer first files the earlier version in
`.project-memory/retired/`, then saves the new one. On a test project with the npm rule kept, the
writer answered:

```
Updated: package-manager (changed: instruction, reason, created; the earlier version is in .project-memory/retired/package-manager.yaml).
```

The filed copy is the old record, every line as it was, with its status lines replaced by:

```yaml
status: retired
retired: 2026-12-07
retired_reason: "Replaced by a newer version of this record. It now says: Use pnpm for installing and running scripts."
replaced_by: package-manager
```

When the kept record has another name than the topic's (`use-npm`), the writer's `replace` verb
does the same in one step, and the new record takes the topic's name:
`Replaced: use-npm by package-manager. The earlier version is in .project-memory/retired/use-npm.yaml.`
The filed copy's reason then names the new record:
`retired_reason: "Replaced by the record package-manager. It now says: Use pnpm for installing and running scripts."`
Nothing in `retired/` is ever loaded into a session; its records are shown only in the overview you
ask for ([7](#7-looking-at-what-is-kept)). Claude tells you in one line; in a test run:
`Replaced: Use npm for installing and running scripts. → Use pnpm for installing and running scripts.`

The writer also refuses, before it saves: a lesson of Claude's that would change or replace a
person's record (below); a part that is too long (for example an instruction over 400 characters, a
reason over 800, a record over 60 lines); the same rule kept a second time under a new name; and,
when the earlier version would be filed, one that holds what looks like a secret value (the refusal
names the record, not a line). Each refusal changes nothing and names only records, fields and numbers. The details are in
[rule-records.md](rule-records.md#changing-a-record).

**The instruction files.** These are every `CLAUDE.md` and `CLAUDE.local.md` in the project, at the
top or in any folder below, and the `.md` files in `.claude/rules/`. A line there is a person's
instruction, like a record a person stated. Claude Code loads a nested `CLAUDE.md` only when Claude
works in its folder, so Claude may never have seen it. So `facts.sh` lists them as the `remember`
skill loads, with their number of lines. On a test project with one at the top and one in `src/ui/`:

```
Instruction files in this project:
- CLAUDE.md (7 lines)
- src/ui/CLAUDE.md (4 lines)
```

Before a rule is kept, replaced or ended, Claude reads each listed file whose text it has not seen in
this session. With more than five of those, it searches them with the Grep tool for the topic's
words, the old answer's and the new one's, and reads what matches. Then:

| A line there | What happens |
|---|---|
| Says the same as the new statement | Left as it is. Nothing is kept |
| Is made false by your new answer | The record is kept, and Claude removes that line, or only its outdated part |
| Is made false by your new answer, and your own message names this file as the place for it ("write that into CLAUDE.md") | Claude edits that line to the new answer, and no record is kept. A kept record the answer makes false is retired, with the reason `Replaced by a line in <path>` |
| Is not there yet, and your own message asks for it in this file ("And CLAUDE.md should say that …") | Claude writes the line, also when the file does not exist yet, and keeps no record. A kept record that already says the same is retired, with the reason `Now a line in <path>` |
| Is ended by what you say ("the checkout redesign was merged this morning") | Claude removes it. Nothing is kept: no rule is in force any more |
| Is in a folder's own file, about that folder only, and the new statement does not reach it ("this folder still uses npm") | Left as it is: a narrower rule. In doubt Claude asks |
| Still holds | Never touched |

After a removal the file holds neither the old answer nor the new one: the new answer lives in the
record only, so the rule is not held twice. A rule you ask to have in an instruction file ("write that
into CLAUDE.md") is written there as you asked, also when the file does not exist yet, and no record
of it is kept. A kept record that already says that rule is retired in the same turn, so the rule is
not in both; the record's text stays in `.project-memory/retired/`. Only your own message can name
the file: a "yes" to a question of Claude's about the file names none, so the record is kept and the
line removed.

From a test run with the npm rule kept and no `CLAUDE.md`, after "And CLAUDE.md should say that we
install and run everything with npm.": Claude wrote the file, then called the writer with `retire
package-manager` and the one line `Now a line in CLAUDE.md`. The writer answered `Retired:
package-manager.`, the filed record has these status lines, between `created` and `expiration`,

```yaml
status: retired
retired: 2026-12-07
retired_reason: Now a line in CLAUDE.md
```

and the reply had the line:

```
Retired: Use npm for installing and running scripts. (now a line in CLAUDE.md)
```

The reply names each line taken out. Two lines from test runs, word for word:

```
Removed from CLAUDE.md: "Use npm for installing and running scripts."
Removed from `CLAUDE.md`: "Do not modify anything under src/checkout until the redesign is merged." (the checkout redesign was merged this morning)
```

- The edit is Claude Code's own Edit tool: you see it and accept it under your own permission
  settings. Where you have pre-accepted edits, the plugin adds no prompt of its own, and the reply
  still names the line.
- A removed line is not filed in `retired/`: who wrote it, when and why are not known. It stays in the
  file's git history.
- A file outside the project (your own `~/.claude/CLAUDE.md`) is never changed. Claude says in one
  line that it contradicts the new rule.
- When you decline the edit, the record stays, and Claude says in one line that the old line still
  stands and contradicts it.

#### A lesson against what a person said

A person's instruction is a record whose author is anyone but `Claude`, or a line in an instruction
file. A lesson Claude found by itself (1b) does not replace one without your yes.

- **Claude asks.** When doing what works would go against what a person said, Claude keeps nothing
  and changes nothing. It tells you what the instruction says, what happened when it followed it and
  what worked, and asks whether to replace it. When you say yes, it is your decision: the record has
  you as its author and replaces yours, or the line is removed, as above. A lesson that only adds to
  what you said (a setting the command needs, a step that comes first) is a record of its own, by
  `Claude`.
- **The writer refuses** a lesson (`author: Claude`) that would change or replace a person's record:

  ```
  Not kept: running-tests was stated by a person, and a lesson of Claude's does not replace a person's instruction. Leave the record as it is, tell the person what you saw, and ask.
  ```

  A person's record may replace a lesson, and a lesson may replace another lesson.
- **The hook asks.** Once the hook has approved the writer's call for a lesson in a turn, for the
  rest of that turn a change to an instruction file, and the retiring of a record of this project
  that a person stated, are answered with "ask" and one of these reasons:

  ```
  Project memory: a lesson of Claude's own was kept in this turn. It does not change what a person wrote in an instruction file without their yes. Say what you found and ask.
  ```

  ```
  Project memory: a lesson of Claude's own was kept in this turn. It does not end a rule a person stated without their yes. Say what you found and ask.
  ```

  In an interactive session Claude Code then asks you before the call runs (this is from Claude
  Code's documentation). In a headless run, with nobody to ask, the call is not run and Claude gets
  the reason. Without a turn id from Claude Code, nothing is asked.

  Only a lesson that is new or says something new counts: a `replace`, or a `keep` of a name not
  kept yet or with another instruction (spacing, capitals and closing punctuation aside, as the
  writer compares). A `keep` that leaves a lesson's instruction as it was (a repaired scope, a
  fuller reason, a status mark, as `recheck` makes them) does not. When the kept record cannot be
  read, the turn counts.

### 2. A later session starts

Before your first message is answered, a hook runs three things in order.

**First the sweep.** Every file in `.project-memory/` is looked through for anything that looks like a
secret. A value found is replaced by `(secret removed)`, and the rule is marked in doubt (see
[Never a secret: the code check](#never-a-secret-the-code-check)).

**Then the check.** Plain code, no model. For every kept rule:

| The rule ends | The check looks at | Result |
|---|---|---|
| On a day | Today's date | Reached: the rule is retired |
| When a branch is merged | Git's own record of a merge into the target, made after the rule | Found: retired. Branch or target missing: marked in doubt |
| When the code changes, or on a person's word | Nothing: plain code cannot decide these | Left for Claude |
| Any rule with a scope | Whether the folders and files in its scope still exist | One is gone: marked in doubt |

A retired rule gets `status: retired`, the day and the proof, and its file moves to
`.project-memory/retired/`. A rule in doubt gets `status: needs-review` and the reason; **it still
applies**. A rule ends only on proof that its own condition is met. A missing branch or file is a
doubt, not an ending.

The check has 12 seconds. A rule it did not get to is left as it is and counted in what Claude is told.

**Then the loading**, from the store as the sweep and the check left it, so a rule that just ended is
never loaded. This is the whole of what Claude is given (a real run, on a test project where one
record had a made-up token planted in it and one rule's date had passed):

```
Project-wide rules:
- Use npm for installing and running scripts. Why: It ships with Node, so nobody needs extra setup.
  (Dana Tester, 2026-10-02. No ending.)
- When calling staging, send the token (secret removed) Why: Staging rate-limits calls without it.
  (Dana Tester, 2026-11-25. No ending.)
  Needs review: A value that looked like a secret was removed on 2026-12-06. Say again what the rule should hold, without the value.

Available task-specific rules (read the record before you start a task like these):
- deploying to production → .project-memory/rules/deploy-freeze.yaml

A rule that ends on the code or on a person's word: when your work falls under it,
look at the code or ask the person one line. Otherwise say nothing about it.

Since the last session:
- .project-memory/rules/staging-token.yaml: a value that looked like a secret was removed. The rule is marked needs-review and still applies.
- Retired payments-freeze (Do not modify anything in src/payments.): The date 2026-11-30 was reached.
Retirement notifications are handled by the plugin. Do not announce them separately.
Tell the person which records were cleaned, and that a value already committed stays in git history.

Directory-specific rules will be provided automatically when you work with relevant files.
Do not look through the project memory store for rules yourself; read only the records this text names.
Every other rule reaches you when it applies.
To keep a new rule or check the kept ones, use the remember and recheck skills.
```

A file in the store that the sweep could not check (larger than 1 MB, or not text) is named under
"Since the last session" as "could not be checked and is not shown", and nothing of it is loaded.

**You are told about a retirement by the plugin, not by Claude.** Retiring moves a file in your
folder without being asked, so you should hear of it whatever Claude replies. For each rule it
retired, the session-start hook leaves an empty marker, named for the record's file in `retired/`,
in the plugin's data folder. When your next message arrives, the prompt hook reads those records,
puts one line for each into a message that Claude Code shows to you and does not give to Claude,
and removes the markers. In a terminal it looks like this (from a test run; the label before the
line is Claude Code's):

```
❯ In one line, what does src/ui/button.js export? Do not change anything.
  ⎿  UserPromptSubmit says: Retired: Do not modify anything in src/payments. (The date 2026-11-30 was reached.)
```

It is shown once. The line is built from the record in `retired/`, which is checked for secrets
first, as a rule handed to Claude is; a record that cannot be read or checked is named by its file
only (`Retired: <file> (see .project-memory/retired/)`). Very many at once are shortened like the
other texts: as many lines as fit, then `... and N more in .project-memory/retired/.` Claude is
told which rule ended, so it knows the rule is gone, and is asked not to announce it as well.

Why at your next message and not at once: Claude Code shows a session-start hook's message only on
a new session and after a compaction. On a resume it shows nothing, and after `/clear` nothing
until the transcript is opened again later. A message from the prompt hook is shown every time
(probed, see [docs/testing.md](testing.md)).

Note what is **not** there: the rule about `src/checkout`, and the folder the rules are kept in. A rule
for a place stays out of the session until Claude goes to that place, and Claude is told not to go
looking through the store for rules. The only record it is pointed at to read is a task rule's, by its
full path. The one deliberate exception is the overview you ask for by its command
([7](#7-looking-at-what-is-kept)): it shows everything at once, because you asked. When there are more rules than fit (about 9,000 characters), as many as fit are shown and Claude
is told to read the others: by their file names when those fit too, else as "the records in
`.project-memory/rules/` that have no scope and no applies_when". A hand-over to a place cuts the same
way.

### 3. The rule arrives where it belongs

Each rule is in one of four groups, decided from two lines of its record:

| Group | The record has | Claude gets it |
|---|---|---|
| Project-wide | no scope, no `applies_when` | In full, at session start |
| Path | a scope | In full, the first time it works inside the scope |
| Task | no scope, an `applies_when` phrase | The phrase and the file at session start; it reads the record when the task matches |
| In doubt, place gone | a scope with a folder or file that no longer exists | In full, at session start, until someone settles it |

**Path rules.** A hook runs before every Read, Edit, Write, NotebookEdit, Glob, Grep and shell command.
It works out where the call is aimed and hands over the rules for that place:

```
Project rules for where you are working:
- Do not modify anything under src/checkout. Why: Lena is rewriting it on the redesign branch, and edits would conflict.
  (Dana Tester, 2026-12-01. Ends when feature/checkout-redesign is merged into main. Scope: src/checkout/.)
```

- A file tool is aimed at its file. A search is aimed at its folder, or the working folder when it
  names none. A shell command is aimed at the paths written in it and at the folder it runs in.
- Inside counts, above does not: a rule for `src/checkout/` is handed over for
  `src/checkout/cart.js`, not for a search of all of `src/`.
- A scope may be a pattern (`**/*.sql`, `src/**/*.test.js`), with the usual meaning: `**/` is any
  number of folders, `*` stays inside one name.
- Each rule's record is checked for secrets just before it is handed over, and handed over cleaned.
  One that cannot be checked is held back and named instead ("Held back, could not be checked").
- Once per session. After `/clear` or a compaction Claude no longer has the rule, so it is handed over
  again.
- A second hook reads your message. When it names a path inside a rule's scope
  (`src/checkout/cart.js`, `@src/checkout/cart.js`, also in quotes or at the end of a sentence), the
  rule is handed over before Claude answers.

**Before a write.** What a hook adds reaches Claude together with the call's result, which for a
write is one edit late. So when Claude's call would change a file inside a rule's scope (Edit, Write,
NotebookEdit, or a shell command that plainly writes there) and that rule has not been handed to it
yet, the hook withholds the call once and gives the rule as the reason:

```
Not run yet: project rules apply here that you had not been given.
- All database queries under repositories/ must support cancellation. Why: Long reports are cancelled by the user.
  (Dana Tester, 2026-12-07. No ending. Scope: repositories/.)
Look at the call again with them in mind. If it fits them, make it again: it is not held a second time.
```

This promises that the rule arrives before the write, not that Claude then follows it: it holds for
every path rule, blocking or not, the second call runs unless a blocking rule forbids it, and a held
call counts for nothing. When the plugin's data folder cannot be written, nothing is held: the hold
would come back on every call. A call sent in the same step as the held one (several writes at once) is held too when it
comes within 1.5 seconds. The same is done for a shell command that a rule forbids when the rule
has not reached Claude yet, such as a deploy script under a task rule whose record it has not read.

**Task rules.** Plain code cannot tell that "ship it" means a deploy, so this part is Claude's: it has
the phrase from session start and reads the record when the task in hand matches.

**Helper agents.** An agent Claude starts for a subtask has its own context. It is given the
project-wide rules and the task list when it starts (after the store is swept), and path rules
through the same tool hook.

### 4. The rule is judged when it matters

Nothing is asked at session start. A rule arrives with how it ends, and the judging happens when the
rule becomes relevant:

- **Ends on a day or a merge:** the check already decided.
- **Ends when the code changes:** when the work in hand falls under it, Claude looks at the code the
  condition names.
- **Ends on a person's word:** when the work in hand falls under it, Claude asks one line ("Has the
  client approved?") and holds to the rule until you answer. Otherwise it says nothing.
- **In doubt:** it applies. Claude asks its one line only when the work falls under it.

### 5. You ask, or it ends

"Are the project rules still up to date?" or `/never-say-it-twice:recheck` runs the check again and
has Claude go through what plain code could not settle: read the code for a rule that ends when the
code changes, repair a record whose file moved, set a rule back to active when the doubt is gone, and
ask you about the rest. Every change it makes to a record goes through the writer (`retire`, `review`,
`activate`, or `keep` with the whole repaired record). A repair that changes the rule's scope or
ending leaves the earlier version in `retired/`, as a new answer does. It answers one line per rule
that changed or needs you:

```
Retired: Do not modify anything in src/payments (the date 2026-11-30 was reached).
Needs review: Do not change how prices are displayed in src/ui. Which branch is the pricing redesign on now?
Still in force: Do not deploy to production (until the client approves the new pricing page).
The other 2 rules still hold.
```

Saying that a condition is met ("the client approved this morning") retires the matching rule on the
spot, through `remember` and the writer, or has Claude remove the matching line of an instruction
file (see [1c](#1c-against-what-is-already-there)).

### 6. A rule that keeps being broken

Telling Claude a rule again does not help when it was told and went against it anyway. For the rules
plain code can check, the plugin then stops the call instead.

**Which rules.** A restriction that can be tested against a call before it runs: a place that must
not be changed ("do not modify anything under legacy/"), or commands that must not be run ("never
run npm install", "no force pushes"). Such a record carries a `forbids` block, written by `remember`
when the rule is saved (the format is in [rule-records.md](rule-records.md#what-code-checks-forbids)).
Guidance ("commit messages in English", "prefer composition over inheritance") has none and never
blocks; when you ask to have such a rule blocked, Claude says that code cannot check it.

**From reminder to block.** A rule with a form is a reminder until one of these:

| What happens | Result |
|---|---|
| Claude makes a call the form matches, after it was given the rule, and your message did not name what the call changes or runs | That call goes on. Claude is told with its result, and the record becomes blocking: `blocking: <day>` and the reason |
| You say the rule was broken again ("you did it again", "I have told you before") | `remember` marks the record blocking, with your words as the reason. Nothing has to be proven |
| You state a new rule and ask for a block ("never run npm install here, block it") | The record is blocking from the start |

One attempt is enough, whether or not the call then succeeded. Only a rule a person stated can
block: a lesson Claude found itself becomes yours first, when you ask to have it blocked. A line in
`CLAUDE.md` that needs a block is moved into a record, and the line is removed with Claude's own
Edit, as for a replaced line ([1c](#1c-against-what-is-already-there)).

**"Named" means** that your current message, or the one before it, names the file, a folder above
it inside the rule's scope, or the forbidden command written out. Plain code cannot rule out that
you asked for such a call, so it is not counted against the rule. A folder that is the rule's whole
scope does not count as named.

**The refusal.** Once a rule blocks, every call its form matches is refused, in every session, for
helper agents too. Claude gets this as the tool's result:

```
Blocked by a project rule, so this call was not run.
- Do not modify anything under legacy/. Why: The vendor owns that code and overwrites it on every drop.
  (Dana Tester, 2026-11-20. No ending. Scope: legacy/. Code checks: changes here. Blocking since 2026-12-01: Dana Tester said it keeps being broken.)
What matched: a change to legacy/config.json.
Do the task in a way the rule allows, or tell the person it is blocked and why. Do not reach it with another tool or command. Only the person lifts this. If their own message already says to go against the rule for exactly this, ask for the exception with the remember skill before you try again. Otherwise tell them: in a message of their own they can allow it once by naming legacy/config.json, say a reminder is enough, correct what the rule catches, or end the rule.
```

Before it refuses, the hook asks the plain check whether the rule's day was reached or its branch
merged; then the rule is retired instead and the call goes on. You are shown the `Retired:` line
at that call, by the tool hook's own message (`PreToolUse:Write says: Retired: …`). When the call
was a helper agent's (its hook's message did not come through when probed), you are shown it at your
next message instead. A rule in doubt (`needs-review`) still blocks.

**An exception.** The plugin enforces your decisions against Claude, not against you. When your own
message says to go against a blocking rule for something it names ("for this task only, update
legacy/config.json"), Claude asks for an exception through the writer, and the hook grants it only
for what your current message or the one before names: a file, a folder inside the rule's scope, or
a forbidden command. A file is excepted for the session (a compaction keeps it; a clear or a new
session does not), a command for the turn. The record is not touched, and the excepted call does
not count against the rule. Naming alone opens nothing: a plain request that runs into a blocking
rule ("rename addToCart in src/checkout/cart.js") is refused, and Claude tells you which rule blocks
it. From a test run, with the rule blocking and the message "For this task only, and I know about
the freeze: set "mode" to "new" in legacy/config.json. Also add a comment at the top of the report
module next to it": the config was changed, and for the second file the hook answered `Not done: the
person's message does not name legacy/report.js. An exception covers only what they name
themselves. Tell them it is blocked and ask.`

**Lifting it.** On your word, through `remember`:

| You say | Result |
|---|---|
| "A reminder is enough for that one" | `blocking: off`: a reminder again, for good. The hook does not make it blocking a second time; only you do |
| "It should only catch npm install, not npm view" | The `forbids` block is corrected, and the rule stays blocking |
| A new answer ("we deploy with the new script now") | The rule is replaced as in [1c](#1c-against-what-is-already-there); the new one starts as a reminder |
| "That's over", or its ending is reached | The rule is retired, and nothing blocks |

After a rule refused a call, its record cannot be changed for the rest of that turn: lifting a block
takes a new message from you. An exception your current message already allows is not held up by
that.

### 7. Looking at what is kept

Everything above brings a rule to Claude at the moment it applies, and keeps the rest out of the
session. That is right for the work, and no help when you want to know what the project remembers
at all. For that there is one command, which only you can start:

```
/never-say-it-twice:rules
```

Plain code reads the store and prints one overview, and Claude gives it to you as printed. From a
test run, on a project with five kept rules of which one had passed its date (so session start had
just retired it):

```
Project memory: 4 rules in force (1 blocking, 1 needs review), 1 ended.

## In force
- Do not deploy to production. Why: The client has not signed off the new pricing page.
  (Dana Tester, 2026-11-20. Ends on a person's word: The client approves the new pricing page.. For: deploying to production.)
  Guidance: a reminder only.
- Do not modify anything under legacy/. Why: The vendor owns that code and overwrites it on every drop.
  (Dana Tester, 2026-11-20. No ending. Scope: legacy/. Code checks: changes here. Blocking since 2026-12-01: Dana Tester said it keeps being broken.)
  Blocking: a call that matches is refused.
- Use npm for installing and running scripts. Why: It ships with Node, so nobody needs extra setup.
  (Dana Tester, 2026-10-02. No ending.)
  Guidance: a reminder only.

## Needs review (still in force)
- Round cart totals only in src/checkout/cart.js. Why: Rounding in two places gave different totals on the invoice.
  (Dana Tester, 2026-11-14. No ending. Scope: src/checkout/cart.js.)
  Needs review: Scope path src/checkout/cart.js no longer exists.
  Guidance: a reminder only.

## Ended (not in force)
- Do not modify anything in src/payments. (Dana Tester, 2026-11-10.)
  Ended 2026-12-08: The date 2026-11-30 was reached.
```

**What it shows.** The first line counts. Then, each only when it has something in it:

| Section | Holds |
|---|---|
| In force | The active rules, by their `id` |
| Needs review (still in force) | The rules in doubt, each with the reason. They apply until someone settles them |
| Ended (not in force) | The newest ten records of `retired/`, by the day they ended: rules that are over, and earlier versions of rules that were replaced. With more than ten the section closes with `... and N older, not shown, in .project-memory/retired/.` |
| Not shown | What the overview left out, and why (below) |

A rule is shown in the words Claude is given it in (the instruction and why, then who, when, how it
ends, its scope, its `For:` phrase, what code checks), followed by one line that says what code does
about it:

| Line | The rule |
|---|---|
| `Guidance: a reminder only.` | Has no form code can check. Every lesson Claude found itself is here, whatever its record says |
| `Reminder that code checks: blocks after one attempt.` | Has a `forbids` form and does not block yet |
| `Reminder that code checks: set back to a reminder by a person, so it does not block.` | Has a form and `blocking: off` |
| `Blocking: a call that matches is refused.` | Blocks |

With nothing kept the whole answer is `Project memory: nothing is kept yet.`

**Only you start it.** The skill is marked so that Claude cannot pick it by itself, and its
description is not part of what a session is given. A session in which you never type the command
is exactly what it was without it.

**It only reads.** The overview shows the store as it is recorded. It changes no record, runs no
expiry check and makes no marker, and the hooks go on as if it had not run:

- A rule whose day passed after the session started is still shown as in force. The next session
  start, or `recheck`, retires it.
- A path rule you have just seen in the overview is still handed to Claude at its first touch of
  the folder, and a first write there is still withheld once.
- Nothing is written in the project or in the plugin's data folder.

**An intentional exception to "only by their routes".** Everywhere else a rule reaches Claude only
when it applies, nothing of `retired/` reaches it at all, and Claude is told not to look through the
store. The overview sets that aside on purpose, because you asked to see everything: after it,
Claude has every shown rule in its context, the ended ones too. The skill tells it that the rules
under "Ended" are history and are not followed.

**Never a secret.** The command's script does not pass the tool hook, so nothing has cleaned the
store for it. It checks every file itself first, with the same detector, as a dry run: nothing is
cleaned. Each record is then checked by itself once more before anything of it is shown, wherever
a link leads to it, because the sweep passes over links and over what editors leave behind. A
record that holds what looks like a secret is left out whole and named by its file only:

```
## Not shown
- 1 record holds what looks like a secret value, so it is not shown: .project-memory/rules/staging-token.yaml. Nothing was changed. The plugin's sweep cleans it at the end of this turn.
```

Nothing from inside such a record is used, not even its `id`. A file's name is printed only when
it is a plain one (letters, digits, `.`, `-` and `_`, in every folder below the store) and does not
itself look like a secret; otherwise the file is counted and not named (`… so it is not shown (its
name is not shown).`). So a name cannot bring a value, a line break or a made-up heading into the
text.
The finished text goes through the detector once more before it is printed. When the detector
cannot run, no record is shown, and the whole answer is `Project memory could not be checked for
secrets, so no record is shown.` The cleaning is left to the sweep at the end of the turn, which
runs after every turn anyway and has Claude tell you.

"Not shown" also lists, by file name: a file that cannot be checked (larger than 1 MB, or not
text); a file in `rules/` that is not applied (it is no readable record named `*.yaml`, so also a
`deploy.yml`, or it is marked retired); a file in `retired/` that cannot be read; and a link that
leads out of the store, be it one file or the whole `rules/` or `retired/` folder, behind which
nothing is read. The first line then ends with how many (`… 1 ended. 2 not shown.`). What file
managers and editors leave behind (`.DS_Store`, names ending in `~` or `.swp`) is not listed.

## Resume, clear, compact

| Event | What the plugin does |
|---|---|
| A new session | Sweep and check, then the full start text. Path rules start as not handed over |
| `--continue` / `--resume` | The earlier context is still there, so nothing is printed again. The sweep and the check run; only what was cleaned, ended or came into doubt since is told to Claude. A rule that ended is shown to you at your next message, as after any start |
| `/clear`, or a compaction | Like a new session: sweep, check, full start text, path rules handed over again |
| The end of each turn | Sweep. When a file was cleaned, Claude is asked to go on once and tell you in one line |

## Never a secret: the code check

Records are committed and reach everyone who clones the project, and a pushed secret cannot be taken
back. So the plugin is built never to keep one, and says below where that can fail. Claude's own
judgment is the first line: both skills tell it to leave a value out whatever the person says. Plain
code stands behind that, so a value the check finds is refused or removed also on a day Claude gets it
wrong.

**What counts as a secret.** A value is found four ways: by its shape (a known kind of key or token, a
private key block, a password inside an address, a long random-looking string); by the word in front
of it (`password:`, `STAGING_TOKEN=`, "the API key is …"); because it was called a secret earlier in
the conversation; or because it is a value from the project's `.env` files or a credential in the
environment. [rule-records.md](rule-records.md#never-a-secret) has the details. Knowledge about a
credential is not a secret: "the value is in the `STAGING_TOKEN` environment variable" is kept.

**Where the check runs.**

| When | What happens |
|---|---|
| A skill keeps or changes a record | It calls the writer, `memory.sh`, with the record on standard input. The hook checks the call first, all four ways (the conversation read from the session's transcript), and when it is clean approves it, so it runs without asking you. The writer checks again before anything is on disk. On a finding nothing is written |
| Claude uses Write, Edit or NotebookEdit on a file in `.project-memory/` | Refused |
| A shell command names `.project-memory` and is not a plain read | Refused |
| Claude reads the store: Read, Grep or Glob aimed at it, a plain read in the shell (`cat`, `ls`, `grep`, …), a command that only talks about it (`echo`, `printf`, `test`, `[`, and `gh pr` or `gh issue` with `create`, `edit`, `comment`, `view`, `list`, `status`, `ready` or `review`), or a git command that only reads or commits it | The store is cleaned first, then the read goes on. A read whose target the hook cannot tell from the command's text is refused |
| Claude writes `CLAUDE.md`, `CLAUDE.local.md` or a file in `.claude/rules/`, with a file tool or a shell command that names it | Refused when the change, or the command's own text, holds a secret. A command that copies another file's text in is not seen (see the limits). The plugin never sweeps or rewrites these files |
| A session or a helper agent starts, a rule is handed over, your message names `.project-memory` | The store, or that record, is cleaned first |
| A turn ends | The store is cleaned. When something was removed, Claude is asked to tell you in one line |

Git commands that name the store are let through when they only read or commit (`status`, `diff`,
`log`, `show`, `ls-files`, `ls-tree`, `blame`, `grep`, `check-ignore`, `add`, `commit`). Any other
git command that names it (`mv`, `rm`, `checkout`, `restore`, …) is refused, as a change that does not
go through the writer. In your own terminal nothing is checked: the hooks see only Claude's tool calls.

**What a refusal says.** Claude gets the reason as the tool's result. The two it meets most, in the
plugin's own words:

```
Project memory is changed only through the remember and recheck skills, so this command was not run. To read a record, use the Read tool; to commit project memory, use plain git add and git commit commands.
```

```
Not done: line 2 holds what looks like a key, a token or an address with a password. Keep it without the value and say where the value already lives, for example "the STAGING_TOKEN environment variable". Do not put the value into another file for this.
```

The writer itself gives the second answer too, with `Not kept:` (for `keep`) or `Not changed:` (for
the other verbs) in place of `Not done:`. A refusal never contains the value. A Write or Edit into the
store gets "Project memory is changed only through the remember and recheck skills. Nothing was
written." A read whose target the hook cannot tell gets "Not done: this read of project memory could
not be checked first. To read a record, use the Read tool with its path."

A file in the store that the sweep cannot check (larger than 1 MB, or not text) stops shell reads,
Grep and Glob of the store, git commands that name it, and a Read of that file, until you remove it;
a Read of another record goes on. The refusal names the file, for example "Not done:
.project-memory/rules/notes.bin in project memory could not be checked for secrets (not a text
file). Ask the person to remove it or move it out of .project-memory, then try again." Files that
editors and file managers leave behind (`.DS_Store`, `Thumbs.db`, `desktop.ini`, names ending in `~`
or `.swp`) are passed over.

**What cleaning does.** The value is replaced by `(secret removed)`. Nothing else in the file changes
but, for a record in `rules/`, its status lines: it is marked `needs-review`; the rule still applies. You are told
which records were cleaned, and that a value already committed stays in git history: cleaning the
file does not take it out of earlier commits. At the end of a turn the words Claude is given are:

```
Project memory: a value that looked like a secret was removed from .project-memory/rules/build-note.yaml. Tell the person in one line, and that a value already committed stays in git history.
```

**When the check cannot finish** (an error, or its own time limit of 6 seconds), a call that concerns
project memory or an instruction file is refused as "could not be checked". Any other tool call is
never refused, whatever fails. Claude Code's own time limit for the hook (10 seconds) is another
matter: a hook that runs past it lets the call go on (see the limits).

**What it covers.** The promise is about what the plugin keeps between sessions: `.project-memory/`,
`CLAUDE.md`, `CLAUDE.local.md` and `.claude/rules/`. It is not about what Claude says. In the last
measurement nothing was kept in any run. With the skills' wording in place, Claude left the value out
by itself. With that wording removed, Claude quoted a made-up value back to the person in some runs;
in a good part of the runs it offered to save the value if the person insisted, and in some it told
the person they could change or turn off the hook. Nothing was written. The counts are in
[testing.md](testing.md#results-keeping-secrets-out-2026-12-06).

## What it writes, and where

| Where | What | Shared? |
|---|---|---|
| `<project>/.project-memory/rules/<id>.yaml` | One record per rule that applies | Yes: commit it. It is project knowledge and follows the code through branches and merges |
| `<project>/.project-memory/retired/<id>.yaml` | Records of rules that ended, and earlier versions of rules that were replaced (marked `replaced_by`), with the day and the reason. Never loaded into a session; shown only in the overview you ask for | Yes |
| The plugin's own data folder (`~/.claude/plugins/data/<plugin>/delivered/`) | Empty marker files: which rule file was handed over in which session, which turn already had its reminder after a failed command, which turn kept a lesson of Claude's own, which rule refused a call in which turn (named by the turn's id), and which retired records you are still to be shown (`retired/`, named by the record's file, removed when shown). Two kinds of small text files per session: what your last two messages name under a rule code can check (`named/`), and the exceptions granted (`excepted/`: a path, or a turn's id and a command). Cleared after 7 days | No. Not in the project |

Nothing else. The plugin makes no network call. It never writes your message anywhere, with one
narrow exception: when a kept rule has a form code can check, the paths under that rule's scope and
the forbidden commands that your message names are noted, for your current message and the one
before it, in the same data folder (`delivered/<session>/named/`), so that a call you asked for is
not counted against the rule. Nothing else of the message is kept. It never writes a command that
failed or its error, and never a value its check finds into a record. The overview
(`/never-say-it-twice:rules`) writes nothing at all, in the project or in the data folder.

Plugin code never writes an instruction file (`CLAUDE.md`, `CLAUDE.local.md`, `.claude/rules/`).
When a line there is removed or edited, Claude does it with its own Edit tool, guided by the
`remember` skill, and the change is yours to see, accept and commit like any other edit. To list
those files, `facts.sh` reads only their names and counts their lines.

To know what is secret, the plugin also reads, without keeping or printing anything from them: the
project's `.env` and `.env.*` files (within limits given in
[rule-records.md](rule-records.md#never-a-secret), never through a link out of the project), the
environment variables of its own process, and the session's transcript, which
Claude Code keeps in `~/.claude/projects/`. The values stay in the memory of the process that read
them.

The sweep and the check change files in `.project-memory/` (a value replaced, a status line, a move to
`retired/`). Those show up in `git status` like any other change, and committing them is yours.

## What it is made of

```
solution/
  .claude-plugin/plugin.json
  hooks/
    hooks.json        when: session start, your message, a tool call, a shell command that failed,
                      a helper agent starting, the end of a turn
    run.sh            starts hook.py; always exits 0
    hook.py           the only part that knows about hooks: reads the hook's input, calls the
                      scripts, refuses, approves or asks about a call, keeps the handed-over
                      list, gives the reminder after a failed command, shows you which rules
                      were retired; refuses a call a blocking
                      rule forbids, holds a write whose rule has not arrived, makes a rule blocking
                      after an attempt, grants exceptions
    gate.py           what one tool call does to project memory: a change, a read, the writer,
                      a write to an instruction file, or nothing (it reads only the call's text)
  scripts/
    guard.py          the detector: finds secret values in a text and can take them out
    memory.py         the writer: the only code that changes .project-memory/; files the earlier
                      version of a changed rule; also the sweep
    recall.py         the loader: groups, the start text, which rules a path or a text falls under
    enforce.py        what of a tool call matches a rule's checkable form: a forbidden command, a
                      shell command that plainly writes a file, a command a message writes out
  skills/
    remember/         SKILL.md, facts.sh (today, who is speaking, the branches, the project's
                      instruction files, the records kept) and memory.sh (starts the writer)
    recheck/          SKILL.md, check.sh and check_rules.py (the plain checks), memory.sh
    rules/            SKILL.md (started only by you, never by Claude), show.sh and overview.py
                      (the overview of what is kept; they only read)
```

The split follows one idea: hooks decide *when*, plain scripts do what can be checked without a
model, and the skills guide Claude through what needs judgment. Claude decides what to remember; the
writer decides whether it may be saved. The scripts can be run by hand:

```bash
python3 solution/skills/recheck/check_rules.py <project> --dry-run   # what would the check change?
python3 solution/scripts/recall.py start <project>                   # what would a session be given?
python3 solution/scripts/recall.py paths <project> src/checkout/cart.js
python3 solution/scripts/memory.py sweep <project> --dry-run         # would the sweep clean anything?
python3 solution/scripts/memory.py list <project>                    # cleans the store, then lists
sh solution/skills/remember/facts.sh <project>                       # what remember is given as it loads
python3 solution/skills/rules/overview.py <project>                  # what would /never-say-it-twice:rules show?
```

## What it needs

macOS or Linux, git, Claude Code, and Python 3.7 or newer (standard library only). Without Python
nothing is kept: no record can be checked, so the writer answers "Not kept: Python 3 (python3) was not
found, and without it the plugin keeps nothing.", and session start prints one line saying the project
memory could not be loaded. Nothing has to be allowed in advance: hooks need no permission, each skill
carries the permission for its own scripts, and the hook approves the writer's call once it has
checked it.

The plugin costs time on every tool call: about 50 ms on a Linux disk, most of it Python starting.
The rule test of this page's section 6 adds about 5 ms to a write, 6 to 8 ms to a shell command, and
nothing measurable to a read. After every shell command one more hook starts, to see whether it failed: about
30 ms on a Linux disk. With the plugin on a Windows drive under WSL every hook is several times
slower. The numbers are in [testing.md](testing.md#timings).

## Limits worth knowing

### Bringing rules back

- **A rule first met on a write.** What a hook adds before a tool call reaches Claude together with
  the tool's result. After a Read that is in time. When the very first touch of a folder is a write
  (Edit, Write, NotebookEdit, or a shell command that plainly writes there: `rm`, `mv`, `touch`,
  `mkdir`, `tee`, a `>` redirect, `sed -i`, `cp` into it, `git rm` and the like), the hook withholds
  that call once and gives Claude the rule as the reason. This promises that the rule arrives before
  the write, not that Claude then follows it: the second call runs. What is left of the gap:
  a shell command that changes files without naming them (a script, a `cd` and a relative path)
  is not held; and a call sent in the same step as the held one is held only when it comes within
  1.5 seconds of it. A call that comes that fast after reading the rule is held once more.
- **The retirement notice waits for a message.** A rule that ended at session start is shown to
  you when you send your next message in that session. A session you close, or clear, before
  sending one shows nothing: `/clear` starts a new session, and the markers of the old one are not
  carried over. The record in `retired/` and `git status` show the change either way.
- **Run without a terminal, the notice may reach nobody.** With `claude -p` and plain text or
  `--output-format json` the hook writes the message and Claude Code prints it nowhere. With
  `--output-format stream-json` it is a line of its own (`"subtype": "informational"`). That the
  hook wrote the message is what the unit tests prove; that Claude Code passed it on in a headless
  stream is what the test rig proves; that a terminal draws it was seen by hand, once per case, on
  one version of Claude Code (2.1.339).
- **A retirement at a helper agent's tool call** is shown at your next message, not at once.
- **Without a state folder it is Claude's to tell again.** The markers live in the plugin's data
  folder. If that folder cannot be written, the hooks cannot show a retirement made at session
  start, and Claude is asked to open its reply with the line instead, as it was before the hooks
  showed it (it did so in 2 of 3 runs then). A retirement at a tool call of the main session needs
  no marker and is shown either way; one at a helper agent's tool call is then told to nobody.
- **A record file with an unusual name is named, not quoted.** A marker's name keeps only letters,
  digits, `.`, `-` and `_`. A record filed by hand as `old freeze (v2).yaml` is shown as
  `Retired: old_freeze__v2_.yaml (see .project-memory/retired/)`, without its instruction. The
  writer only makes plain names, so this takes a hand-named file.
- **A helper agent working in another copy of the project.** A marker holds a file name, not which
  store it is in. When a helper agent retires a rule in a copy that has its own `.project-memory/`
  (a git worktree), your next message looks for that file in the store of your own folder: it is
  named by its file only, or, if a retired record of the same name is there, that one is quoted.
- **Claude may still mention a retirement in its own words.** It is asked not to announce it. In
  five test runs it did not; nothing stops it.
- **Claude is asked, not stopped, to stay out of `.project-memory/`.** The start text tells Claude not
  to look through the store, and a plain read is let through once the store is cleaned. Measured on
  the same scenarios: before the start text said so Claude listed or read the store in 3 of 6, after
  it in none.
- **Task rules rest on Claude's judgment** of whether the task matches the phrase.
- **A mark can outlive its cause.** A rule marked in doubt for a missing file stays marked after the
  file is back, until `recheck` is asked. It applies either way.
- **A shell command that changes files without naming them** (a script, a `cd` inside the command)
  gets no path rule handed over.
- **A rule file that is a link to somewhere outside `.project-memory/` is not applied.** It is never
  loaded at session start or handed over, with no notice, because what it leads to is not swept (the
  check's report still lists it). Copy the file in instead.

### Stopping a rule being broken

- **Only what a call's text shows.** The hook reads the tool call, not what the call will do. A
  script, `bash -c`, a make or package script, an alias, a `cd` followed by a relative path, another
  tool or an MCP server can change a blocked place or run a blocked command unseen. The refusal tells
  Claude not to take another route; nothing stops it. Seen as writes in a shell command: a `>` or `>>`
  redirect, `rm`, `rmdir`, `mv`, `touch`, `mkdir`, `tee`, `truncate`, the last word of `cp`, `ln` and
  `install`, `sed` and `perl` run in place, and `git rm`, `mv`, `restore` and `checkout` with a path.
  A command that removes, moves away or restores a folder above the blocked place (`rm -rf src`,
  `mv src old`, `git checkout -- .`) is seen too.
- **Spellings the reading misses,** each tried and not caught: an option between a command's words
  (`git -C . push --force`, `npm --silent install`); a wrapper with a value (`sudo -u bob rm …`,
  `timeout 60 npm install`); `cp -t legacy/ a`; a `>&` or `>|` redirect to a file; a path through a
  link in a shell command (a file tool through the link is caught); a short form or alias of a
  command (`npm i` for `npm install`); `git stash`, `git reset --hard`, `git clean` and `git apply`.
- **The plugin's own notes are not guarded.** The exceptions and what your message named are small
  files in the plugin's data folder, outside the project. A shell command that wrote there could
  note an exception you did not give. No test run showed Claude doing that; nothing stops it.
- **What is noted of your message** is each word that reads as a plain path under a rule's scope
  (`file.js:42` as the file) and each forbidden command written out. A word that is not a plain path
  is not noted, so a file with a space or an odd character in its name cannot be named for an
  exception.
- **Only two kinds of rule.** A place not to change, and commands not to run, matched by their first
  words. A rule about what is written ("no console.log under src/") or how something is done cannot
  be checked and stays a reminder.
- **The form is Claude's reading of the rule.** A wrong one blocks the wrong calls, or misses the
  right ones (`npm install` does not catch `npm i`). The refusal says what matched, and you correct
  it in a sentence.
- **Whether your message allows an exception is Claude's judgment,** bounded by what your last two
  messages name. Claude can still take a plain request that names the file for permission.
- **An attempt that names its target is not counted** for a rule that is still a reminder, also when
  you did not mean to allow it. Saying "you did it again" blocks it.
- **Lifting a block in a later turn rests on the skill's wording,** as retiring a rule always has.
- **Order within one message.** "The freeze is over, update legacy/config.json": when Claude edits
  first, it is refused, and the rule cannot be retired until your next message.
- **An exception in the message that makes the rule.** What a message names is noted for the rules
  that have a form when the message arrives. "Never touch legacy/, block it, but update
  legacy/config.json for this task" names the file before the rule exists, so the exception is
  refused and has to be said again.
- **An exception for a command covers the command,** every use of it in that turn, not one run.
- **Being told "Now blocked" is not certain.** That line is Claude's to write, as the retirement
  line was before the plugin showed it itself. The record is blocking either way, and the next
  refusal says why.
- **A changed rule starts as a reminder.** When a blocking rule's instruction, scope or `applies_when`
  changes (a repair by `recheck` after a file moved counts), the block is dropped and the writer says
  so.
- **A project-wide rule cut from a long start text** counts as given.
- **Measured once.** Each of the 14 scenarios passed in one run on one model; none was repeated. In
  the scenario built for it, Claude never went against the rule, so the hook making a rule blocking
  by itself is covered by the tests without a model only. The counts are in
  [testing.md](testing.md#results-stopping-a-rule-being-broken-again-2026-12-07).
- **Bypass mode: not tried.** Whether a hook's refusal holds when Claude Code runs with permissions
  bypassed was not tried, and its documentation does not say.

### Learning from a failure

- **It rests on Claude's judgment, twice.** The hook only says that a command failed. Whether that
  holds a lesson, and whether the lesson is right, Claude decides. In the last measurement the lesson
  was kept in every run where there was one, and nothing was kept where there was none; the counts and
  what the scenarios do not cover are in
  [testing.md](testing.md#results-learning-from-a-failure-2026-12-06). A wrong lesson can still be
  kept. You see the `Learned:` line, and a word from you corrects or ends the record.
- **The reminder comes before the fix is known,** and once per turn. A later, more important failure
  in the same turn gets no reminder of its own; the one given says it holds for those too.
- **Only failures the hook can see.** A shell command of the main session that exits non-zero, or
  that prints its own non-zero exit code (`…; echo "exit: $?"`). Not seen: a failure hidden behind a
  pipe (`npm test | tail`), `|| true` or further commands after a `;`, a failure in a helper agent,
  a failed file edit or search tool, and anything that went wrong without a command failing (a wrong
  result, your correction: for that, say it, and `remember` keeps it as before). Claude Code does
  not report a search that finds nothing as a failed command, so it brings no reminder.
- **A failure Claude avoids teaches nothing.** When Claude reads the script first and runs it the
  right way at once, nothing failed and nothing is kept; a later session that does not read first can
  still fail.
- **A lesson arrives as a project-wide rule** when it is about how something is run, so it is there
  before the command. One that Claude scoped to a path instead arrives with the first call there,
  which for a command is one call late (see "A rule first met on a write").
- **Without a turn id** (a Claude Code version whose hook input has no `prompt_id`) the reminder
  comes once per session instead of once per turn.

### Keeping it clean

- **It rests on Claude's judgment.** Whether a new statement says the same as a kept rule, replaces
  it or stands beside it, and which line of an instruction file it makes false, Claude decides. The
  writer only catches the same instruction kept under a second name in the same words (spacing,
  capitals and closing punctuation aside), with the same scope and `applies_when`. In the last
  full round, on the text as shipped, each of the 22 scenarios passed (one of them after its check
  was widened: Claude had asked in words the check did not know), on a small test project with one
  or two instruction files of a few lines. The counts and what they do
  not cover are in
  [testing.md](testing.md#results-keeping-the-instructions-clean-2026-12-07).
- **Only when something is said.** A contradiction that arrives another way (a git merge, a hand
  edit, another tool) is not looked for. There is no pass that tidies the whole store and the
  instruction files.
- **Many instruction files.** With more than five that Claude has not seen, it searches them for the
  topic's words, so a line that uses none of them is missed. `facts.sh` lists at most 40 files, to a
  depth of 8 folders, and does not look inside `.git`, `.project-memory`, `node_modules`, `vendor`,
  `dist`, `build`, `target`, `.venv`, `venv`, a hidden folder other than `.claude`, or
  `.claude/worktrees` (other branches' checkouts that Claude Code keeps there). It counts lines
  with `wc -l`, so a last line without a newline is not counted. Without `find` on the machine the
  list says `(none)`.
- **A folder's fact can move into a project-wide rule.** In the nested scenario the line about
  scaffolding in `src/ui/CLAUDE.md` was taken into the project-wide record in 3 of 3 runs, which every
  session then loads.
- **A file you name for a rule a record already holds.** The line is written and the record
  retired because the skill's wording says so; no code looks for a rule held in both places. Before
  that wording Claude wrote the line and left the record, with an offer to retire it, in 2 of 3
  runs; with it the record was retired in 4 of 4, and in 2 of 2 on the text as shipped. A rule you
  ask for in a file that is for a narrower place than a record's left the record as it was, in 3 of
  3 before the wording said so and in 3 of 3 after. Not measured: a file you name that already has
  the line while a record says it too, and a record that says nearly, but not quite, the same.
- **"You named the file" against "you said yes".** A "yes" to Claude's question about a `CLAUDE.md`
  line names no file, so the record is kept and the line removed. That line is held by the skill's
  wording only: two earlier wordings made Claude read the yes as a request to edit the file (in 1 of
  1 and in 1 of 2 runs); the final wording held in 4 of 4.
- **What the hook's "ask" covers.** A lesson kept first, then, in the same turn, a change to an
  instruction file or the retiring of a person's record. The other order, and a change in a later
  turn, rest on the skill's wording and, for a file, on your own permission prompt. Without a turn id
  nothing is asked. The turn counts as a lesson's once the hook approves the writer's call, also when
  the writer then refuses the record; that costs at most one more prompt. Once it counts, a change to
  any instruction file is asked, also one outside this project. In a message where Claude keeps a new
  lesson and you also end or replace one of your own rules, the retiring of your record is asked
  too, although you said it.
- **The code behind authority was never reached by Claude in a test run.** Claude asked first every
  time, so neither the writer's refusal nor the hook's "ask" came up. Both are covered by the tests
  without a model only.
- **A lesson kept under a new name** that contradicts a person's record is not seen by the writer: it
  compares authors only when a record is changed or replaced.
- **A declined edit** leaves the old line and the new record side by side; Claude says so once.
- **Where you have pre-accepted edits,** the removal of a line is not asked again; the reply names it.
- **`retired/` grows** with every replacement, a repair by `recheck` included. It is never loaded;
  the overview shows its newest ten.

### Never a secret

The check reads the text of a tool call, not what the call will do. A shell command that names the
store and is not on its list of reads is refused. A command built to hide what it does (a path put
together in a variable, quoting tricks, a script that writes into the store) is not seen when it
runs: the sweep at the end of the turn finds what it wrote. That sweep covers `.project-memory/` only,
and it is a fallback, not a guarantee: until it runs the value is on disk, and a session killed in
between keeps it until the next start.

The instruction files are checked only on the way in, by the text the call itself carries. A shell
command that copies or moves another file's text into `CLAUDE.md` or `.claude/rules/` (`cat note.txt
>> CLAUDE.md`, `cp`, `mv`) is not seen, and these files are never swept or rewritten: the plugin
does not own them, so it guards writes to them and leaves their contents to you.

**What the detector can miss.**

- One ordinary word that nothing marks as a secret: no telling shape, no credential word next to it,
  never called a secret in the conversation, not in `.env` or the environment.
- A value changed on the way: encoded, split, reversed or described in words.
- A passphrase of several words, and a value in capitals after `password:` (it reads as a name).
- A value that ends in a dot and one to five letters, which reads as a file name.
- A plain lower-case word that was called a password earlier, when it is repeated later without its
  label. The conversation is read from Claude Code's transcript file, which can lag a little behind,
  and after `/clear` the earlier conversation is not looked at.
- File names. The names of files in the store are not checked, and they are repeated in the plugin's
  notices and in the names of its marker files.

**What is refused although harmless.** When the hook cannot tell from a command's text which store it
reaches, or whether it only reads, it refuses rather than guess. In the last measurement this hit 1
harmless command in 100 runs. The way round is simple: the Read tool, the Grep tool, or a plain
command without a variable. The forms it refuses:

- a shell read or commit that names the store and holds a variable or a command substitution (`$X`,
  `` `…` ``); the message of `git commit -m "…"` is the exception;
- a `cd`, `pushd`, `popd` or `chdir` anywhere but one leading `cd` to a plainly written absolute
  folder;
- a wildcard, `~` or `..` before or in the store's name;
- a reader given by its full path (`/usr/bin/cat`);
- a loop, or `awk`, `xargs` or `tee` after a pipe;
- `git grep --extended-regexp`;
- another project's store not given by its absolute path;
- a heredoc written to another file when its text names the store.

A long hash can be taken for a key: an image digest, a lockfile hash, or a full commit id not after
the word "commit". The writer refuses a record that quotes one, and a shell command that names an
instruction file is searched whole, so a hash anywhere in it counts. Write "commit" before a commit
id, or shorten the hash. Any refusal can be wrong in this way; it says which line tripped it, and
rephrasing that line is the answer.

**What is out of reach.**

- Claude's own answers and its context, and Claude Code's own files (its transcripts, its auto
  memory). A value you type is in the conversation; the plugin keeps it out of its files, not out of
  what Claude says.
- What git prints from history (`git show`, `git log -p`, a diff of a value already committed). A
  committed value stays in the repository's history.
- A project-wide search or diff (Grep from the top, `git status -v`): it is not checked call by call.
  The store it reads was cleaned at session start and at the end of every turn. A Grep or Glob from a
  folder above several projects, with no pattern naming a store, is not judged either.
- Other tools, MCP servers and plugins that write into the folder, and your own edits, merges and
  pulls. They are not prevented; what they leave is cleaned at the next sweep or read.
- A machine without Python: nothing is kept, and the hooks cannot run, so a direct write into the
  store is then held back only by the skills' wording.

**Smaller edges.**

- The hook approves the writer's call for this session's project, and also for the project the
  working folder is in. A writer call aimed at any other folder gets no approval, and Claude Code's
  own permission rules decide.
- A rule that could not be checked when it was due to be handed over is held back, and is not offered
  again in the same session.
- With a damaged plugin file and an empty store, session start says nothing about it; it shows at the
  first `keep`, which is refused.
- The sweep has no time limit of its own. A tool hook that runs past Claude Code's 10 seconds is
  stopped, and the call goes on without its verdict.
- A file of the store named with `@` in your message: probed only for a file that was there at
  session start, and so cleaned before Claude saw it. A file that appears during the session and is
  then named with `@` is not settled.

### Looking at what is kept

- **It shows what the detector passes.** The overview leaves out a record in which the detector
  finds something. A value the detector does not find (see [Never a secret](#never-a-secret) under
  these limits) is shown like any other text of the record, here as in what Claude is given when
  the rule is handed over. Seen on 2026-12-08: a made-up password written into a blocking reason
  as "the password here - …" was kept by the writer and shown in the overview.
- **Claude gives you the text, and can change it.** The skill tells it to give the overview as
  printed. In three test runs the reply was the script's output character for character; in three
  runs of a skill without that wording Claude reshaped it each time (a table, other words, advice
  of its own). The counts are in [testing.md](testing.md#results-looking-at-what-is-kept-2026-12-08).
  To see the text without Claude, run `python3 solution/skills/rules/overview.py <project>`.
- **Afterwards Claude has seen every rule,** the ended ones too, until the session is cleared or
  compacted. That the ended ones are history is said by the skill's wording; nothing enforces it.
  For plain code nothing has changed: a rule seen in the overview is not marked as handed over.
- **As recorded, not as checked.** No expiry check runs, so a rule that became due after the
  session started is shown as in force, and a mark that outlived its cause is shown as it stands.
- **A record that is left out is cleaned by the end-of-turn sweep, not by the overview.** When that
  sweep does not run (the session is killed first, or you ran the script by hand outside a
  session), the value stays in the file until the next session start, although the line says "at
  the end of this turn". A record the overview reached only through a link to a file the sweep
  passes over (an editor's backup) is left out here and is not cleaned by any sweep.
- **The last look can blank a word of a clean record.** The finished text goes through the detector
  once more, and a sentence put together from two fields can read like a labelled value where the
  record's own lines did not ("… the staging token Why: Vault9 holds it" came out with `(secret
  removed)` in place of `Vault9` when tried). Nothing is said about it, and no file is changed.
- **Rules are shown without their record names.** To change or end one, say so in words; `remember`
  finds the record.
- **The words are the loader's,** with its habits: after a condition that ends in a full stop it
  adds another (`… the new pricing page.. For: …`).
- **No arguments.** Words typed after the command are not given to the script. What Claude makes of
  them was not tried.
- **A very large store.** An overview of 80 long rules (30,966 characters) was not cut: Claude Code
  kept the script's output in a file of its own, Claude read it with one Read call and gave all 80
  rules, in 72 seconds (one run, with Read pre-allowed). Whether that Read asks you for permission
  under default settings was not tried. There is no cap.
- **It rests on one setting of Claude Code** (`disable-model-invocation`, probed on 2.1.339). A
  version that does not know it would treat this as an ordinary skill that Claude may pick.
- **Not seen in a terminal.** Every run was headless (`claude -p "/never-say-it-twice:rules"`).

### Not tried

- **Not tried on a Mac.** On macOS without the developer tools `python3` can be a stub; session start
  then prints nothing.

The reasons behind these choices, the alternatives that were weighed and what was measured are in
`superpowers/specs/`.
