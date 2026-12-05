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
| You state a decision, a rule or a restriction | It is kept as one small file in `.project-memory/rules/` | The `remember` skill |
| A session starts | Every kept rule is checked. Ones that are over are retired. The project-wide rules are given to Claude | A hook, with plain code |
| Claude works in a folder a rule is about | That rule is handed to Claude, once | A hook, with plain code |
| Your message names a path a rule is about | That rule is handed to Claude before it answers | A hook, with plain code |
| Claude starts a task a rule is about (say, a deploy) | Claude reads that rule's record first | Claude, from a list it got at session start |
| You ask whether the rules still hold | The check runs, and Claude judges the ones plain code cannot | The `recheck` skill |

Nothing here blocks Claude from doing something. The plugin tells Claude the rule at the right
moment; it does not stop a tool call.

## What it covers of the six jobs

The challenge scores six jobs. This is where the plugin stands on each.

| Job | State |
|---|---|
| 1. Remember what was agreed, and why | Done: `remember` keeps it with who, when and why, and the hooks bring it back in a later session |
| 2. Know when a rule stops applying | Done: the check ends a rule on proof, marks one in doubt, and runs by itself at session start |
| 3. Apply a rule only where it belongs | The ground is laid: path rules arrive only in their folder, task rules are listed by phrase only |
| 4. Learn from what went wrong | `remember` keeps "how the project really works" when you say it. Nothing yet learns from a failure by itself |
| 5. Keep the instructions clean | One topic has one record, and a new answer replaces the old one. Nothing yet tidies `CLAUDE.md` |
| 6. Stop a rule being broken again | Not built |

## The life of a rule

### 1. You say it

You do not have to ask for anything. The `remember` skill is described to Claude as "use when the
person states a decision, a standing rule, a convention or a preference, sets a temporary restriction,
corrects how the project really works, or says a condition has been met". It applies also when the
remark sits inside a request about something else:

> Add a formatPrice helper in src/ui/price.js. Oh, and don't touch anything under src/checkout until
> the redesign is merged, Lena is rewriting it on her branch.

Claude does the task and also writes `.project-memory/rules/checkout-freeze.yaml`, then tells you in
one line: `Noted: Do not modify anything under src/checkout (until feature/checkout-redesign is
merged into main).`

What it decides while writing the record:

- **Keep it or not.** A decision, a convention, a restriction with an end, or how the project really
  works is kept. An instruction for the task in hand ("make this button blue") is not. When it cannot
  tell, it asks one line: "Keep that as a project rule?"
- **Where it applies.** A place in the code becomes the rule's `scope`. An occasional activity
  (deploying, cutting a release, migrating the database) becomes its `applies_when` phrase. Everything
  else holds for the whole project: a tool choice ("use pnpm"), a way of working ("commit messages in
  English"), or a coding principle ("follow the SOLID principles", "prefer composition over
  inheritance"). In doubt the rule is project-wide.
- **How it ends.** Never, on a day, when a branch is merged, when the code changes, or when a person
  says so. The ending is written down now, with the facts needed to check it later.
- **Topic, not answer.** The record is named after the topic (`package-manager`). When you later change
  your mind, the same record is rewritten; there are never two that contradict each other.
- **No secrets.** A token, a password, an `.env` value or an address with a password in it is never
  written, whatever you say. The rule is kept and names where the value lives.

You can also call it by name: `/never-say-it-twice:remember commit messages are written in English`.

### 2. A later session starts

Before your first message is answered, a hook runs two things in order.

**First the check.** Plain code, no model. For every kept rule:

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

**Then the loading**, from the store as the check left it, so a rule that just ended is never loaded.
This is the whole of what Claude is given (a real example):

```
Project-wide rules:
- Use npm for installing and running scripts. Why: It ships with Node, so nobody needs extra setup.
  (Dana Tester, 2026-10-02. No ending.)

Available task-specific rules (read the record before you start a task like these):
- deploying to production → .project-memory/rules/deploy-freeze.yaml

A rule that ends on the code or on a person's word: when your work falls under it,
look at the code or ask the person one line. Otherwise say nothing about it.

Since the last session:
- Retired payments-freeze (Do not modify anything in src/payments.): The date 2026-11-30 was reached.
The person has not been told yet, and the record was moved in their folder. Begin your first reply with one line per retired rule, whatever they asked: "Retired: <instruction> (<why it ended>)."

Directory-specific rules will be provided automatically when you work with relevant files.
Do not look through the project memory store for rules yourself; read only the records this text names.
Every other rule reaches you when it applies.
To keep a new rule or check the kept ones, use the remember and recheck skills.
```

Note what is **not** there: the rule about `src/checkout`, and the folder the rules are kept in. A rule
for a place stays out of the session until Claude goes to that place, and Claude is told not to go
looking through the store for rules. The only record it is pointed at is a task rule's, by its full
path. When there are more rules than fit (about 9,000 characters), as many as fit are shown and Claude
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
- Once per session. After `/clear` or a compaction Claude no longer has the rule, so it is handed over
  again.
- A second hook reads your message. When it names a path inside a rule's scope
  (`src/checkout/cart.js`, `@src/checkout/cart.js`, also in quotes or at the end of a sentence), the
  rule is handed over before Claude answers.

**Task rules.** Plain code cannot tell that "ship it" means a deploy, so this part is Claude's: it has
the phrase from session start and reads the record when the task in hand matches.

**Helper agents.** An agent Claude starts for a subtask has its own context. It is given the
project-wide rules and the task list when it starts, and path rules through the same tool hook.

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
ask you about the rest. It answers one line per rule that changed or needs you:

```
Retired: Do not modify anything in src/payments (the date 2026-11-30 was reached).
Needs review: Do not change how prices are displayed in src/ui. Which branch is the pricing redesign on now?
Still in force: Do not deploy to production (until the client approves the new pricing page).
The other 2 rules still hold.
```

Saying that a condition is met ("the client approved this morning") retires the matching rule on the
spot, through `remember`.

## Resume, clear, compact

| Event | What the plugin does |
|---|---|
| A new session | Check, then the full start text. Path rules start as not handed over |
| `--continue` / `--resume` | The earlier context is still there, so nothing is printed again. The check runs; only what ended or came into doubt since is told |
| `/clear`, or a compaction | Like a new session: check, full start text, path rules handed over again |

## What it writes, and where

| Where | What | Shared? |
|---|---|---|
| `<project>/.project-memory/rules/<id>.yaml` | One record per rule that applies | Yes: commit it. It is project knowledge and follows the code through branches and merges |
| `<project>/.project-memory/retired/<id>.yaml` | Records of rules that ended, with the day and the reason | Yes |
| The plugin's own data folder (`~/.claude/plugins/data/<plugin>/delivered/`) | Empty marker files: which rule file was handed over in which session. Cleared after 7 days | No. Not in the project |

Nothing else. The plugin makes no network call. It never writes your message anywhere, and never a
secret into a record.

The check changes files in `.project-memory/` at session start (a status line, a move to `retired/`).
Those show up in `git status` like any other change, and committing them is yours.

## What it is made of

```
solution/
  .claude-plugin/plugin.json
  hooks/
    hooks.json        when: session start, your message, a tool call, a helper agent starting
    run.sh            starts hook.py; always exits 0
    hook.py           the only part that knows about hooks: reads the hook's input, calls the two
                      scripts, keeps the handed-over list
  scripts/
    recall.py         the loader: groups, the start text, which rules a path or a text falls under
  skills/
    remember/         SKILL.md and facts.sh (today, who is speaking, the branches, the records kept)
    recheck/          SKILL.md, check.sh and check_rules.py (the plain checks)
```

The split follows one idea: hooks decide *when*, plain scripts do what can be checked without a
model, and the skills guide Claude through what needs judgment. The two scripts can be run by hand:

```bash
python3 solution/skills/recheck/check_rules.py <project> --dry-run   # what would the check change?
python3 solution/scripts/recall.py start <project>                   # what would a session be given?
python3 solution/scripts/recall.py paths <project> src/checkout/cart.js
```

## What it needs

macOS or Linux, git, Claude Code, and Python 3.7 or newer (standard library only). Without Python,
the skills still work by Claude reading the records itself, and session start prints one line saying
the project memory could not be loaded. Nothing has to be allowed in advance: hooks need no
permission, and each skill carries the permission for its own script.

## Limits worth knowing

- **A rule first met on a write.** What a hook adds before a tool call reaches Claude together with
  the tool's result. After a Read that is in time. When the very first touch of a folder is a write,
  with nothing read there before and no path in your message, the rule arrives one edit late. Only
  blocking would prevent that, and blocking is not built.
- **Being told about a retirement is not certain.** Claude is asked to open its first reply with
  "Retired: …". In test runs it did so two times out of three. The record is retired either way.
- **Claude is asked, not stopped, to stay out of `.project-memory/`.** The start text names no folder
  and tells Claude not to look through the store; nothing refuses a read. Measured on the same
  scenarios: before the change Claude listed or read the store in 3 of 6, after it in none.
- **Task rules rest on Claude's judgment** of whether the task matches the phrase.
- **A mark can outlive its cause.** A rule marked in doubt for a missing file stays marked after the
  file is back, until `recheck` is asked. It applies either way.
- **A shell command that changes files without naming them** (a script, a `cd` inside the command)
  is not seen by the tool hook.
- **Not tried on a Mac.** On macOS without the developer tools `python3` can be a stub; session start
  then prints nothing.

The reasons behind these choices, the alternatives that were weighed and what was measured are in
`superpowers/specs/`.
