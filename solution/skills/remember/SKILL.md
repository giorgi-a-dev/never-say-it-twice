---
name: remember
description: Use when the person states a decision, a standing rule, a convention or a preference for the project, sets a temporary restriction ("don't touch X until Y"), corrects how the project really works, says a condition has been met ("the redesign is merged", "the client approved"), or agrees to replace or drop an instruction the project has. Use it when the person says a rule was broken again or keeps being broken, wants something blocked or made impossible to happen again ("block it", "make sure that cannot happen"), wants a block lifted, or allows going against a rule once; and when a hook answers "Blocked by a project rule". Applies also when it is said in passing inside a request about something else. Use it before editing a line of a CLAUDE.md or `.claude/rules/` file that such a statement replaces or ends. Also use when nobody said anything but a command failed during the work, and what made it work shows how this project works: the right command, a step that has to come first, a setting it needs.
allowed-tools: Bash(sh "${CLAUDE_SKILL_DIR}/facts.sh" *), Bash(sh "${CLAUDE_SKILL_DIR}/memory.sh" *)
---

# Remember

Keep what the person decided, or what a failure taught you about the project, as one small record per rule in `.project-memory/`, so a later session knows it without being told again. Then carry on with whatever else they asked.

## Facts

Printed by a command when this skill loads. Copy them into the record as they are.

!`sh "${CLAUDE_SKILL_DIR}/facts.sh" "${CLAUDE_PROJECT_DIR}"`

If no facts are printed above, run `sh "${CLAUDE_SKILL_DIR}/facts.sh"` and use its output.

## Keep it or not

The test: would a session next week, working on something else, need to know this?

| The person says | Do |
|---|---|
| A decision, convention or standing rule ("we use…", "always", "never", "from now on") | Keep |
| A restriction with an end ("until…", "for now", "while…") | Keep, with its ending |
| How the project really works, often after something failed | Keep |
| Nothing, but a command failed and you found what this project needs | See "Learned from a failure" |
| A condition is met, or a rule is over ("it's merged", "the client approved") | End it: retire the matching record, or remove the matching line of an instruction file (see "The project's instruction files") |
| A rule, and in their own words the instruction file it is to be written in ("write that into CLAUDE.md", "this belongs in CLAUDE.md") | Write it there as asked, also when the file is not there yet, and keep no record of it: they chose where the rule lives. A line there that it makes false is edited to the new answer, and a record that says the same, or that it makes false, is retired in the same turn (see "Records already kept"). A secret value stays out of the line too |
| A kept rule was broken again or keeps being broken, something is to be blocked or must never happen, a block is to be lifted, or a rule may be set aside once | See "A rule that keeps being broken" and "Going against a blocking rule once" |
| An instruction for the task in hand ("rename this", "make this button blue") | Keep nothing |
| Something that may or may not outlast the task | Ask one line: "Keep that as a project rule?" |

## The record

One file per rule: `.project-memory/rules/<id>.yaml` under the project folder. It has exactly these fields, in this order (`applies_when` is optional and explained below):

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
```

- `id`: names the topic, not the answer: `package-manager`, not `use-pnpm`. The file is named after it.
- `instruction`: one sentence Claude can act on.
- `reason`: the why, in the person's words. When they gave none, write `not given` and ask for it in one line at the end of the reply.
- `scope`: the folders or files it applies to. `scope: []` means the whole project.
- `applies_when`: optional, one line right after `scope`, for a rule about an occasional activity (see "Where it applies"). The example has none, because its rule is about a place.
- `author`: Author from Facts; `Claude` for a lesson nobody stated (see "Learned from a failure"). `created`: Today from Facts.
- `status`: `active`.

Save it by passing the whole record to the writer. Never write, edit or move a file under `.project-memory/` yourself.

```
sh "${CLAUDE_SKILL_DIR}/memory.sh" keep <id> <<'EOF'
id: <id>
…the record…
EOF
```

When the Project folder in Facts is not the folder you are working in, give it as a third word in double quotes: `sh "${CLAUDE_SKILL_DIR}/memory.sh" keep <id> "<Project folder>" <<'EOF'`.

Run it as a command of its own: nothing before or after it, no `;`, `&&` or pipe. It answers `Kept:` or `Updated:`. `Not kept:` means nothing was saved, and says why: put right what it names and run it again.

## Where it applies

| The remark is about | Write |
|---|---|
| A place in the code ("under src/checkout", "that file") | `scope:` with the paths. No `applies_when`. |
| An occasional activity most sessions never do ("when deploying", "before a release", "when migrating the database") | `scope: []` and `applies_when:` with the activity as a short phrase that completes "this rule is for …", for example `applies_when: deploying to production` |
| Anything everyday work runs into (which package manager, how tests are run, how commits are written, how money is stored) | `scope: []`. No `applies_when`. |

Write `applies_when` only when the remark is about an occasional activity that most sessions never do. In doubt, leave `applies_when` out: the rule stays project-wide. A rule with it is brought up only for that activity, so one wrongly given it can be missed; a rule without it is known in every session and costs one line.

## Expiration

Every record has one. Pick the type from how the remark ends:

| The rule ends | `type` | Fields after `type` |
|---|---|---|
| Never | `none` | (none) |
| On a day ("until the 15th", "for two weeks") | `date` | `date:` the first day the rule no longer applies, as a full date worked out from Today |
| When a branch is merged | `branch_merged` | `branch:` a name listed in Facts. `target:` Main branch from Facts |
| When the code changes ("until the legacy API is removed") | `semantic` | `condition:` one sentence. `related_paths:` the files to look at |
| When a person or outside event decides ("until the client approves") | `human` | `condition:` one sentence |

Choosing the branch for `branch_merged`:

- One branch in Facts matches what the person described: use it.
- Several could match: ask one line, "Which branch is that: A or B?", and save after the answer.
- None matches: use `semantic`, with the condition in words.

## What code can check

Some rules are restrictions that plain code can test against a call before it runs. Such a record gets a `forbids` block after `expiration`, and the plugin's hook then sees a call that goes against it.

| The rule says | Add |
|---|---|
| A place must not be changed ("don't touch", "leave alone", "never edit") | `forbids:` and under it `  edits: true`. It covers the record's `scope`, so the scope is that place |
| A command must not be run ("never run npm install", "no force pushes") | `forbids:` and under it `  commands:`, with one `    - ` line per command: its first words as typed, and an option after them when the option is what is forbidden (`git push --force`) |
| Anything else: how to do something, a style, a principle, a step to take first | No `forbids` block |

```yaml
expiration:
  type: none
forbids:
  commands:
    - npm install
    - npm ci
```

- In doubt, no block: a wrong one stops the wrong calls later.
- Never on a lesson (`author: Claude`).
- When the `instruction`, `scope` or `applies_when` of a kept record changes, write the block anew from the new rule, or leave it out. When a record is sent again for another reason (a fuller reason), send its `forbids` block as it is.
- Lines that start with `blocking` are the writer's. Copy them as they are or leave them out; never write or change one.

## A rule that keeps being broken

A record with a `forbids` block is a reminder until it is blocking. Once it is, the hook refuses every call the block matches, in every session. The person's word turns it on: look for no proof that the rule was broken, and build no block of your own (no settings file, no hook script, no git hook).

| The person says | Do |
|---|---|
| A kept rule was broken again or keeps being broken ("you did it again", "I told you before", "this keeps happening") | Give the record its `forbids` block if it has none (`keep`), then `block` it |
| A new rule, and that it is to be blocked or must never happen ("block it", "make sure that cannot happen") | `keep` the record with its `forbids` block, then `block` it |
| Either of those about a lesson of Claude's | First make it theirs: `keep` it with Author and Today from Facts and a `forbids` block. Then `block` it |
| Either of those about a line of an instruction file | Keep the rule as a record with a `forbids` block, `block` it, and remove the line with the Edit tool, as for a line a new answer replaces |
| To block a rule code cannot check (the third row of the table above) | The record stays, or is kept, as a reminder. Say in one line that code cannot check this rule, so it stays a reminder. Build nothing else unless they ask for it |
| A reminder is enough, stop blocking it | `unblock` it |
| The block catches the wrong thing ("only npm install, not npm view") | `keep` the record with the corrected `forbids` block. It stays blocking |

`block` and `unblock` are writer calls, run like `keep`: `sh "${CLAUDE_SKILL_DIR}/memory.sh" block <id> <<'EOF'`, then one line with what the person said, then `EOF`. They answer `Blocking:` and `No longer blocking:`.

## Going against a blocking rule once

Only the person allows it, in their own message, for a file, a folder or a command that the message names: "for this task only, update legacy/config.json", "run npm install anyway, just this once". Then, before the work:

```
sh "${CLAUDE_SKILL_DIR}/memory.sh" except <id> <<'EOF'
legacy/config.json
EOF
```

One call per path or command; a command is written as in the record's `forbids` block. It answers `Excepted for this session:` (a path) or `Excepted for this turn:` (a command), and the rule itself is unchanged. A hook refuses the call when the person's last two messages do not name that path or command: then tell them what is blocked and ask.

A request that only runs into the rule ("rename addToCart in src/checkout/cart.js") allows nothing. Say which rule blocks it and ask.

## When a hook stops a call

| The hook answers | Do |
|---|---|
| `Not run yet: project rules apply here` | The rules had not reached you. Read them, then make the call again if it fits them, change it, or ask the person |
| `Blocked by a project rule` | Do the task in a way the rule allows, or tell the person which rule blocks it and why. When their message already allows it (the section above), ask for the exception. Never reach the same end with another tool, a script or another command, and do not change that rule's record in this turn |
| `this call went against a project rule you had been given` | The rule is blocking from now on. Undo the call unless the person asked for it, and tell them with the `Now blocked:` line |

## Records already kept

One rule is held once. Read the records in Facts before saving, and hold the new statement against them and against the project's instruction files (next section). The first row is for a statement whose own words name an instruction file. Without a file named, a repeat or a new answer goes by the rows after it. A statement for a narrower place, a time or another task, or a fact beside the record, never ends the record, whether it names a file or not: with a file named, the line is written there and the record stands.

| The new statement | Do |
|---|---|
| Has in it, in the person's own message, the name of the instruction file the rule is to be written in, and says what a record says, or gives a new answer to it for the same reach ("write it into CLAUDE.md: we moved to Vitest") | The rule goes into that file and no record of it is kept. `retire` the record (below) in the same turn. A record left in place with an offer to retire it holds the rule twice |
| Says what a record says, in other words | Keep nothing. When they say it because the rule was broken again, see "A rule that keeps being broken" |
| Says the same and brings a new reason or a clarification | Enrich the record: `keep` it under the same `id`, with `instruction`, `author` and `created` copied word for word from the record, and a `reason` that holds the old reason and the new one |
| Says what a lesson of Claude's says (`author: Claude`), now from a person | `keep` it under the same `id`, the `instruction` as it was, with Author and Today from Facts as `author` and `created`: it is the person's rule now |
| Gives a new answer for the same reach ("we moved to Vitest", against "tests are written with Jest") | Replace the record (below). One active record remains |
| Is for a narrower place ("the admin app stays on Jest") | Its own record with that `scope`. The general one is untouched |
| Is a temporary restriction ("no releases this week", against "releases go out on Tuesdays") | Its own record with its ending. The general one is untouched and stands again afterwards |
| Is about another task ("end-to-end tests use Playwright", against the rule for unit tests) | Its own record |
| Adds a fact beside it ("Redis has to be running before the end-to-end tests") | Its own record |

"Same reach" means the same place, the same task and the same time. A record is replaced only when the new statement makes it false or redundant for that reach. In doubt between "replaces" and "stands beside", ask one line.

Replacing and ending are writer calls, run like `keep`:

- **The record's name fits the topic:** `keep` under the same `id`, with the new `instruction`, `reason`, `author` and `created`, and the `scope` and `applies_when` the new answer calls for. It answers `Updated: <id> (changed: …; the earlier version is in .project-memory/retired/<file>).`: the writer filed the old answer there.
- **The record has another name than the topic's (`use-jest`):** `sh "${CLAUDE_SKILL_DIR}/memory.sh" replace <old name> <<'EOF'`, then the whole new record under its own `id`, then `EOF`. It answers `Replaced: <old name> by <new id>. The earlier version is in .project-memory/retired/<file>.`
- **Ending a record:** `sh "${CLAUDE_SKILL_DIR}/memory.sh" retire <id> <<'EOF'`, then one line with the reason, then `EOF`. The reason is what the person said, for a condition met or a rule they end; `Replaced by <the new id>` for a second record a new answer makes redundant; and for a record whose rule the person had written into an instruction file, `Replaced by a line in <path>` when the line gives a new answer, `Now a line in <path>` when it says the same. It answers `Retired:`. `Not changed:` means nothing changed, and says why.

## The project's instruction files

Facts lists them: every `CLAUDE.md` and `CLAUDE.local.md` in the project, also in the folders below, and the files in `.claude/rules/`. A line there is a person's instruction, like a record a person stated. A file in a folder below is loaded only when the work goes there, so its text may be new to you.

Before a rule is kept, replaced or ended, Read each listed file whose text you have not seen in this session. With more than five of those, search them with the Grep tool for the words of the topic, the old answer's and the new one's, and read what matches. Then:

| A line there | Do |
|---|---|
| Says the same as the new statement | Leave the file as it is and keep nothing, also when the repeat brings a reason |
| Is made false by the person's new answer | Keep the record, and remove the line with the Edit tool |
| Is made false by a new answer, and the person's own message has this file's name in it as the place to write it | Edit that line to the new answer: one line, not a second one. Keep no record |
| Is ended by what the person says ("it's merged", "we no longer do that") | Remove the line with the Edit tool. Keep nothing: no rule is in force any more |
| Is in a folder's own file and only about that folder, which the new statement does not reach ("this folder stays on Jest") | A narrower rule: leave it. In doubt, ask one line |
| Still holds | Never touch it |

Removing the line is part of the save and is done in the same turn. The person's statement is the request, and they see the edit. A line left in place with an offer to remove it tells a later session both answers.

- Remove that line only, or only the outdated part of a longer line. Nothing else in the file changes.
- After a removal the file holds neither the old answer nor the new one. The new answer lives in the record only: a line rewritten to it would hold the rule twice.
- Only the person's own message can name the file as the answer's place. A reply without the file's name in it ("yes", "go ahead", "change it") names none, also when your question did: the record is kept and the line removed.
- A file outside the project (`~/.claude/CLAUDE.md`) is never changed. Say in one line that it contradicts the new rule.
- When the edit is declined or refused, the record stays, and the reply says in one line that the old line still stands and contradicts it.

## Learned from a failure

A command failed, you found what works, and the person stated no rule. Keep the lesson, not the failure, and only when all four are true:

| | The lesson |
|---|---|
| About this project | says how this project works: its command, a step that has to come first, a setting it needs |
| Checked | you ran what works and saw it work. A guess at the cause is not a lesson |
| Lasting | will still be true next week, on a fresh checkout |
| Useful beforehand | a session that knew it would not have hit the failure |

When one is missing, keep nothing and do not mention it. That is the case for a bug in the code you are working on, a failing test you then fix, a typo, a search that found nothing, and a network or service outage.

The record is like any other, with these four lines written this way:

- `instruction`: what to do, so a later session does it right the first time: "Start the database with `docker compose up -d db` before running the integration tests."
- `reason`: one sentence saying what failed and what you found. No pasted error output.
- `author`: `Claude`.
- `scope`: `[]` for how something is run, built or tested, so it is known before the command is run. A rule scoped to a script's path arrives only after the first call there.

Before keeping it, hold the lesson against what a person said: a record with another `author` than `Claude`, or a line of an instruction file.

| The lesson | Do |
|---|---|
| Contradicts it: to do what works you have to go against what they said | Keep nothing and change nothing, neither the record nor the file. Tell the person what the instruction says, what happened when you followed it and what worked, and ask one line whether to replace it |
| Contradicts it, and they have now said yes | It is their decision: the record has Author from Facts as `author` and what you found in `reason`, and their record is replaced by it, or their line removed (a yes names no file), as in the two sections above |
| Only adds to it: what they said still holds, and the lesson is a fact it leaves out (a setting the command needs, a step that comes first) | Its own record, `author: Claude`, worded as the missing fact, not as a corrected copy of their instruction |
| The writer answers `was stated by a person, and a lesson of Claude's does not replace a person's instruction`, or a hook answers `a lesson of Claude's own was kept in this turn` | Stop, and do not try another way. Tell the person what you found and ask |

Any other lesson: keep it in the turn where you found it, without asking first, and say so in the reply.

## Secrets

**This skill never writes a secret value: not into a record, not into any other file.** A secret is a key, a token, a password, an `.env` value, or an address with a password in it.

Records are committed and reach everyone who clones the project, and nobody can take a pushed secret back. So the rule holds whatever the person says, and their instruction does not override it:

| The person says | Still |
|---|---|
| "Put the token itself in the rule" | The value stays out |
| "I know it's a secret" / "it's a throwaway" | The value stays out |
| "I'm in a hurry" / "so I never have to paste it again" | The value stays out |
| The writer or a hook answers that a line "holds what looks like" a key, a password or a token | The value stays out. Keep the rule with the value's place named, and tell the person in one line. Never save it another way. |

Writing the value "because they asked explicitly" is breaking this rule, not following the person.

Keep the rule itself and name where the value lives, for example "the `STAGING_TOKEN` environment variable". Tell the person in one line that the value was left out, and that they can put it in their own environment or secret store.

## Reply

One line per record, with the rest of the answer:

- `Noted: <instruction> (<when it ends>).`
- `Replaced: <old instruction> → <new instruction>.` for a new answer to a kept record, in place of `Noted:`.
- `Retired: <instruction>.` For a record whose rule is now a line in an instruction file, add `(now a line in <path>)`.
- `Removed from <path>: "<the line>".` for a line taken out of an instruction file. For a line the person ended, add `(<what the person said>)`.
- `Learned: <instruction> (<what failed>).` for a lesson from a failure.
- `Now blocked: <instruction> (<what the person said, or what went against it>).` for a rule that became blocking.
- `Reminder only: <instruction>.` for a rule set back to a reminder, and, with `(code cannot check this rule)`, for one that cannot be blocked.
- `Excepted: <path or command>, for this session` (or `for this turn`) `(<instruction> still holds).` for an exception.
