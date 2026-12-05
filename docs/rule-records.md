# Rule records

Every rule the plugin keeps is one small YAML file. This page is the reference for that file: its
fields, its states and how a rule ends. For how records are used during a session see
[how-the-plugin-works.md](how-the-plugin-works.md).

## Where they are

```
<project>/.project-memory/
  rules/<id>.yaml       rules that apply (active, or in doubt)
  retired/<id>.yaml     rules that ended, kept as history
```

The folder belongs in version control. It is project knowledge: it follows the code through commits,
branches and merges, and reaches everyone who clones the project. A branch where some code does not
exist yet normally does not have the rules about it either.

## A record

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

The fields come in this order. The `remember` skill writes them; you can also write or edit a record
by hand.

| Field | What it holds |
|---|---|
| `id` | The topic, not the answer: `package-manager`, not `use-pnpm`. The file is named after it. One topic has one record |
| `instruction` | One sentence Claude can act on |
| `reason` | The why, in the words of whoever said it. `not given` when none was given |
| `scope` | The folders or files the rule is about, as a list. `scope: []` means it is not about a place. An entry may be a pattern (`src/**/*.test.js`) |
| `applies_when` | Optional, right after `scope`. A short phrase for an occasional activity the rule is for: `applies_when: deploying to production` |
| `author` | Who said it (git's `user.name`) |
| `created` | The day it was recorded |
| `status` | `active`, `needs-review` or `retired` |
| `expiration` | How the rule ends. See below |

`scope` and `applies_when` together decide when Claude is given the rule:

| `scope` | `applies_when` | The rule is |
|---|---|---|
| empty | absent | project-wide: loaded at every session start |
| paths | absent or present | a path rule: handed over when Claude works inside a path |
| empty | present | a task rule: listed by its phrase at session start, read when the task matches |

`applies_when` is only for an activity most sessions never do (deploying, cutting a release, migrating
the database). A rule everyday work runs into (which package manager, how the tests are run, how
commit messages are written, a coding principle such as "follow the SOLID principles" or "prefer
composition over inheritance") stays project-wide. In doubt, leave the line out: a rule wrongly made a
task rule can be missed, one wrongly made project-wide costs a line.

## The three states

| `status` | Meaning | Lines that come with it |
|---|---|---|
| `active` | The rule applies | |
| `needs-review` | Something about the rule is in doubt. **It still applies** until someone settles it | `review_reason:` right after `status` |
| `retired` | The rule ended. The file is in `retired/` | `retired:` (the day) and `retired_reason:` (the proof, or what the person said), right after `status` |

```yaml
status: needs-review
review_reason: Scope path src/ui/button.js no longer exists.
```

```yaml
status: retired
retired: 2026-12-05
retired_reason: The date 2026-11-30 was reached.
```

When a rule is retired under a name that is already taken in `retired/`, the new file gets the day
added to its name. Nothing in `retired/` is overwritten.

## How a rule ends

The ending is written when the rule is recorded, with what is needed to check it later.

| The rule ends | `type` | Fields after `type` | Who decides |
|---|---|---|---|
| Never | `none` | | |
| On a day | `date` | `date:` the first day the rule no longer applies | The check, plain code |
| When a branch is merged | `branch_merged` | `branch:` and `target:` | The check, plain code |
| When the code changes | `semantic` | `condition:` one sentence. `related_paths:` the files to look at | Claude, by reading the code |
| When a person or an outside event decides | `human` | `condition:` one sentence | You |

```yaml
expiration:
  type: date
  date: 2026-12-15
```

```yaml
expiration:
  type: semantic
  condition: The legacy payment API is removed.
  related_paths:
    - src/payments/legacy_api.js
```

```yaml
expiration:
  type: human
  condition: The client approves the new pricing page.
```

## What counts as proof

**A rule ends on proof that its own condition is met, and on nothing else.** A doubt is not an
ending; a rule in doubt is marked `needs-review` and keeps applying.

| The rule ends | Proof | Not proof |
|---|---|---|
| On a day | Today is that day or later | |
| When a branch is merged | A merge of that branch into the target, made after the rule, that git has on record: a merge commit that brought the branch in, a commit message of git or a hosting service that names it, or the target's reflog | The branch is gone. The target already contains it. Someone thinks it was merged |
| When the code changes | The code shows the condition itself | A missing file alone. Code that stopped following the rule |
| On a person's word | The person says so | Everything else |
| Any rule | The person says it is over | A path in its scope is gone: the code may have moved |

What the check does with what it finds:

| It finds | It does |
|---|---|
| The date is reached, or a merge is on record | Retires the rule, with the proof as the reason |
| The branch or the target cannot be found, or a date cannot be read | Marks the rule `needs-review` with that reason |
| A folder or file in the scope no longer exists | Marks the rule `needs-review` with that reason |
| A `semantic` or `human` ending | Leaves the rule, and lists it "for Claude to judge" |
| A record already marked `retired` but still in `rules/` | Moves it to `retired/` |
| A record with no `status` line | Leaves it and reports it as a problem |

Squash and rebase merges can leave no proof in git that a branch was merged. Such a rule stays, or is
marked in doubt, until you say it is over.

Run by hand, the check prints what it did:

```
$ python3 solution/skills/recheck/check_rules.py ~/shop
Project folder: /home/you/shop
Today: 2026-12-05
Rules checked: 4

For Claude to judge (2):
- deploy-freeze (.project-memory/rules/deploy-freeze.yaml)
  rule: Do not deploy to production.
  ends when [human]: The client approves the new pricing page.
- legacy-workaround (.project-memory/rules/legacy-workaround.yaml)
  rule: Keep using the workaround in src/checkout/payment.js that imports the legacy API.
  ends when [semantic]: The legacy payment API is removed.
  related paths: src/payments/legacy_api.js (exists)

No change (2): checkout-freeze, package-manager
```

`--dry-run` prints the same and changes nothing. `--today 2026-12-31` checks as if it were that day.

## Changing a record

- **A new answer on the same topic:** the same file is rewritten in place, with the new instruction,
  reason, author and day, and the scope and `applies_when` the new answer calls for. There are never
  two records for one topic.
- **By hand:** edit the file. Keep the field order, and keep `status` as one of the three words.
  A record the plugin cannot read (no `instruction` line) is skipped and named at session start; it
  never stops the others.
- **A change by the plugin** replaces the `status` line and the lines that belong to it. Every other
  line stays exactly as written.

## Never a secret

A key, a token, a password, an `.env` value or an address with a password in it is never written
into a record or a reason line, whatever is said in the moment ("it's a throwaway", "put the token
itself in", "it's company policy"). Records are committed and reach everyone who clones the project,
and a pushed secret cannot be taken back. The rule itself is kept and names where the value lives,
for example "the `STAGING_TOKEN` environment variable".
