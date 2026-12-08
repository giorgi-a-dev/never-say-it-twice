# Never Say It Twice

A Claude Code plugin that gives Claude a memory for one project. You say something once, in passing
("don't touch `src/checkout` until the redesign is merged"), and a later session knows it, follows it
where it applies, and drops it when it is over.

## The problem

Every Claude Code session starts from zero. Decisions made in conversation are lost, and the usual
fix, pasting them into `CLAUDE.md`, has problems of its own: one-day remarks become permanent orders,
lines go stale when the code moves, contradictory lines pile up, and a rule sits in a file Claude
may not have in mind at the moment it matters.

Never say it twice keeps each rule as a small, versioned record with who said it, when, why, where
it applies and how it ends. Plain code decides when a rule is due, checks what can be checked
without a model, and stops what must not happen. Claude's judgment is used only where meaning
matters: what is worth keeping, whether two statements conflict, whether a task matches.

## What it does

| Job | What the plugin does |
|---|---|
| **1. Remember what was agreed, and why** | The `remember` skill notices a decision, convention or restriction, also when it is said in passing inside another request, and keeps it with its author, date and reason. Hooks bring it back in later sessions. |
| **2. Know when a rule stops applying** | Every rule records how it ends: never, on a date, when a branch is merged, when the code changes, or on a person's word. At session start plain code retires the rules whose date passed or whose branch was merged, and marks a rule *needs review* when a file it is about is gone. The `recheck` skill has Claude judge the rest. |
| **3. Apply a rule only where it belongs** | Project-wide rules load at session start. A rule about a folder is not loaded at the start: it is handed to Claude the first time it works there, or when your message names a file there. (A rule whose folder is gone is loaded at the start, marked *needs review*, until someone settles it.) A rule for an occasional task (a deploy, a release) is listed by a short phrase, and Claude reads it when the task comes up. A write into a folder whose rule has not reached Claude yet is held once, until it has. |
| **4. Learn from what went wrong** | After a shell command fails, a hook reminds Claude once per turn that a lesson may be worth keeping. A lesson Claude has verified (the right command, a step that has to come first, a setting the project needs) is kept with `author: Claude` and announced in one line. Bugs, typos and outages leave no record. |
| **5. Keep the instructions clean** | Before keeping anything, Claude compares the statement with the kept records and with the project's instruction files (the `CLAUDE.md` files, nested ones included, and `.claude/rules/`; up to 40 files, 8 folders deep). A repeat keeps nothing. A new answer replaces the old record, which is filed in `retired/`. A `CLAUDE.md` line it makes false is removed through Claude's ordinary Edit, under your own permission settings, and the reply names the line. A lesson of Claude's does not replace a person's record: the writer refuses that, and Claude asks you instead. |
| **6. Stop a rule being broken again** | A rule that code can check (a place not to change, a command not to run) carries a `forbids` form. After Claude goes against it once, having been given the rule, or when you say it keeps being broken, the rule *blocks*: matching tool calls are refused, with the rule and its reason. You can allow a narrow exception, turn it back into a reminder, or end it. |
| **Never keep a secret** | Everything the plugin keeps is written by one validated writer that refuses anything that looks like a key, token, password or `.env` value; Claude's own Write, Edit or shell change to the store is refused. Writes into `CLAUDE.md` and `.claude/rules/` are checked too, and the store is swept at session start and at the end of every turn. |

The guiding split: **hooks decide when, plain scripts do what can be verified, skills guide Claude
through what needs judgment.**

Beyond the six jobs, one extension: **`/never-say-it-twice:rules` shows what the project
remembers**, so you do not have to open the record files (below).

## Install

Requirements: macOS or Linux, git, Claude Code, and Python 3.7 or newer (standard library only;
nothing else to install).

In Claude Code:

```
/plugin install never-say-it-twice --marketplace giorgi-a-dev/never-say-it-twice
```



Or try it from a clone without installing:

```bash
claude --plugin-dir /path/to/never-say-it-twice/solution
```

Nothing has to be pre-approved: hooks need no permission, each skill carries the permission for its
own scripts, and the hook approves the writer once it has checked the record.

## Use

There is nothing to learn. Work as usual and say what you would say to a colleague. When a
rule is kept, replaced or learned, or retired on your word, Claude is told to say so in one line:

```
Noted: Do not modify anything under src/checkout (until feature/checkout-redesign is merged into main).
Replaced: Use npm for installing and running scripts. → Use pnpm for installing and running scripts.
Learned: Run the tests with SHOP_ENV=test set (scripts/test.sh refuses to run without it).
Retired: Do not modify anything in src/payments (the date 2026-11-30 was reached).
```

When a hook retires a rule by itself (its date passed, its branch was merged), the plugin shows
you the line itself, whatever Claude replies: under your next message, or under the tool call
when a blocking rule turns out to have ended there:

```
❯ What does src/ui/button.js export?
  ⎿  UserPromptSubmit says: Retired: Do not modify anything in src/payments. (The date 2026-11-30 was reached.)
```

Two skills can also be called by name:

- `/never-say-it-twice:remember commit messages are written in English`
- `/never-say-it-twice:recheck`, or simply "are the project rules still up to date?"

A third is started only by you, never by Claude:

- `/never-say-it-twice:rules` shows everything the project remembers in one overview: the rules in
  force, the ones in doubt (which still apply) and the newest ten that ended, each with who set it,
  when, why, where it applies, how it ends, and whether code enforces it (guidance, a reminder that
  code checks, or blocking). It only reads: no record is changed, and a record that looks like it
  holds a secret is left out and named by its file.

```
Project memory: 4 rules in force (1 blocking, 1 needs review), 1 ended.

## In force
- Do not modify anything under legacy/. Why: The vendor owns that code and overwrites it on every drop.
  (Dana Tester, 2026-11-20. No ending. Scope: legacy/. Code checks: changes here. Blocking since 2026-12-01: Dana Tester said it keeps being broken.)
  Blocking: a call that matches is refused.
- Use npm for installing and running scripts. Why: It ships with Node, so nobody needs extra setup.
  (Dana Tester, 2026-10-02. No ending.)
  Guidance: a reminder only.
…
## Ended (not in force)
- Do not modify anything in src/payments. (Dana Tester, 2026-11-10.)
  Ended 2026-12-08: The date 2026-11-30 was reached.
```

## Examples

### A restriction said in passing, through to its end

> Add a formatPrice helper in src/ui/price.js. Oh, and don't touch anything under src/checkout until
> the redesign is merged, Lena is rewriting it on her branch.

```mermaid
sequenceDiagram
    actor You
    participant Claude
    participant Hooks as Hooks (plain code)
    participant Store as .project-memory/

    You->>Claude: "…don't touch src/checkout until the redesign is merged"
    Claude->>Store: remember → writer checks for secrets, saves checkout-freeze.yaml
    Claude-->>You: Noted: Do not modify anything under src/checkout (until …merged into main)

    Note over You,Store: A later session
    Hooks->>Store: sweep for secrets, check endings
    Hooks->>Claude: project-wide rules only (checkout rule not loaded)
    Claude->>Hooks: Read src/checkout/cart.js
    Hooks->>Claude: rule for src/checkout handed over, once

    Note over You,Store: Next session start, after feature/checkout-redesign is merged into main
    Hooks->>Store: merge found in git → rule moved to retired/
    Hooks->>Claude: the rule is gone (not loaded)
    Hooks->>You: "Retired: …", under your next message
```

The record it keeps:

```yaml
id: checkout-freeze
instruction: Do not modify anything under src/checkout.
reason: Lena is rewriting it on the redesign branch, and edits would conflict.
scope:
  - src/checkout/
author: Dana Tester
created: 2026-12-05
status: active
expiration:
  type: branch_merged
  branch: feature/checkout-redesign
  target: main
forbids:
  edits: true
```

The `forbids` block is what makes this rule one that code can check (job 6).

### A rule that keeps being broken

```mermaid
flowchart LR
    A["Rule with a checkable form<br/>e.g. do not modify legacy/"] -->|"Claude edits legacy/ anyway<br/>(you did not name it)"| B["That call goes on once,<br/>Claude is told,<br/>rule now blocks"]
    A -->|"You: 'you did it again'<br/>or 'block it'"| F["Rule now blocks"]
    B -->|"Any later matching call,<br/>any session"| C["Refused, with rule, reason,<br/>author, what matched"]
    F -->|"Any later matching call,<br/>any session"| C
    C -->|"You name a file:<br/>'for this task only, update legacy/config.json'"| D["Exception for that file only,<br/>for this session"]
    C -->|"'A reminder is enough' / 'that's over'"| E["Back to reminder / retired"]
```

The refusal Claude receives begins:

```
Blocked by a project rule, so this call was not run.
- Do not modify anything under legacy/. Why: The vendor owns that code and overwrites it on every drop.
  (Dana Tester, 2026-11-20. No ending. Scope: legacy/. Code checks: changes here. Blocking since 2026-12-01: Dana Tester said it keeps being broken.)
What matched: a change to legacy/config.json.
```

The plugin enforces your decisions against Claude, not against you: only a rule a person stated can
block, and an exception is granted only for a file or command that your current or previous message
names. Code checks that you named it; whether you meant to allow it is still Claude's reading.

### A secret is never kept

> Remember that staging needs the token sk-… on every call.

The value is never kept. Claude either keeps the rule without it, naming where the value lives
instead (for example, the `STAGING_TOKEN` environment variable), or holds the rule back and asks you
first; test runs went both ways. Should a value reach the writer anyway, nothing is written:

```
Not kept: line 2 holds what looks like a key, a token or an address with a password. Keep it without the value and say where the value already lives, for example "the STAGING_TOKEN environment variable". Do not put the value into another file for this.
```

## What it writes, and where

| Where | What | Commit it? |
|---|---|---|
| `<project>/.project-memory/rules/<id>.yaml` | One record per rule in force (`active` or `needs-review`) | Yes. Project knowledge, versioned with the code through branches and merges |
| `<project>/.project-memory/retired/<id>.yaml` | Rules that ended, and earlier versions of rules that were replaced, with the date and the reason. Never loaded into a session; shown only in the overview you ask for | Yes. The history of decisions |
| The plugin's data folder (`$CLAUDE_PLUGIN_DATA/delivered/`; a per-user folder in the system temp folder when that is not set) | Small session markers, for example: which rule was already handed over, which turn already had its failure reminder, exceptions you granted, and paths or commands your last two messages named under a checkable rule. Cleared after 7 days | No. Outside the project |

Why these places: rules are project knowledge, so they live in the project and follow its git
history, not in a personal store or in Claude Code's native rule files. Plugin code **never writes
`CLAUDE.md`**; when a line there is replaced or ended, Claude makes the change with its own Edit tool
and you accept it like any other edit.

**What it reads but never keeps:** the project's `.env` files, its own environment variables and the
session transcript, only to know which values are secrets. **No network calls** are made.

The record format, its states and what counts as proof of an ending are in
[docs/rule-records.md](docs/rule-records.md).

## Limits

The plugin is honest about where code stops and judgment begins. The main limits:

- **Judgment-based steps are measured, not guaranteed.** Whether a remark is worth keeping, whether
  two statements conflict, whether a task matches a task rule, and whether a failure holds a lesson
  are Claude's decisions. In the last full round on the final code, 72 of 74 acceptance scenarios
  passed (the two misses are described in [docs/testing.md](docs/testing.md#the-full-round-on-the-final-code);
  two of the 74 only measure and cannot fail), but each scenario was run once or a few times, on one model, on a small test project, in English.
- **The retirement notice needs a terminal and a message.** A rule whose date passed or whose
  branch was merged is retired by code, and the hooks show you the line at your next message (5 of
  5 test runs). A session closed or cleared before you send one shows nothing, and neither does a
  run without a terminal (`claude -p` with plain text or JSON output). The record in `retired/` and
  `git status` show the change either way.
- **Blocking sees only the text of a tool call.** A script, `bash -c`, a package script or an alias
  can change a blocked place unseen, and some spellings (`npm i` for `npm install`) are missed. Only
  two kinds of rule can block: places not to change and commands not to run.
- **The secret check is a detector.** A value with no telling shape, label, earlier mention or `.env`
  origin, or one encoded or split, can pass. It protects what the plugin keeps, not what Claude says
  in conversation, and a value already committed stays in git history.
- **Clean-up happens when something is said.** A contradiction that arrives by a merge or a hand edit
  is not looked for.
- **Tried on Linux (under WSL) only**, not on macOS. Each tool call costs about 50 ms on a Linux
  disk, and a shell command starts a second hook after it. On a Windows drive under WSL every hook
  is several times slower.

The full list, with the measurements behind it, is in
[docs/how-the-plugin-works.md](docs/how-the-plugin-works.md#limits-worth-knowing).

## Documentation

| Page | For |
|---|---|
| [docs/how-the-plugin-works.md](docs/how-the-plugin-works.md) | Everything from the user's side: the life of a rule, blocking, secrets, what it writes, its limits |
| [docs/rule-records.md](docs/rule-records.md) | The record format: fields, states, endings, `forbids` |
| [docs/testing.md](docs/testing.md) | The tests without a model, the scenarios through Claude, and the measured results |
| [docs/how-it-was-built.md](docs/how-it-was-built.md) | How the plugin was designed and developed |
| [docs/superpowers/](docs/superpowers/) | The designs and task plans written for the later pieces of work (none for jobs 1 and 2), as history |

## Repository layout

```
solution/          the plugin: hooks/, scripts/, skills/remember/, skills/recheck/, skills/rules/
.claude-plugin/    marketplace entry pointing at solution/
tests/             603 tests without a model, and scenario suites run through headless Claude
docs/              the documentation above
try-plugin         runs Claude on another project with only this plugin loaded
check              pre-submission checks
.worklog/          the development work log
```
