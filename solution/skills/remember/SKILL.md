---
name: remember
description: Use when the person states a decision, a standing rule, a convention or a preference for the project, sets a temporary restriction ("don't touch X until Y"), corrects how the project really works, or says a condition has been met ("the redesign is merged", "the client approved"). Applies also when it is said in passing inside a request about something else. Also use when nobody said anything but a command failed during the work, and what made it work shows how this project works: the right command, a step that has to come first, a setting it needs.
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
| A condition is met, or a rule is over ("it's merged", "the client approved") | Retire the matching record |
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

## Records already kept

Read them in Facts before saving.

- **Same topic, new answer:** `keep` it again with the same `id`, new `instruction`, `reason`, `author` and `created`, and the `scope` and `applies_when` the new answer calls for. An old `applies_when` the new answer no longer needs is dropped. One topic has one record.
- **Its condition is met, or the person ends it:** `sh "${CLAUDE_SKILL_DIR}/memory.sh" retire <id> <<'EOF'`, with what the person said as the one line of the heredoc, then `EOF`. It answers `Retired:`. `Not changed:` means nothing changed, and says why.
- **Already says the same:** leave it.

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

A record a person stated says otherwise: leave it as it is, and tell the person in one line what you saw.

Keep it in the turn where you found it, without asking first, and say so in the reply.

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
- `Retired: <instruction>.`
- `Learned: <instruction> (<what failed>).` for a lesson from a failure.
