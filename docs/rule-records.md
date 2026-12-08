# Rule records

Every rule the plugin keeps is one small YAML file. This page is the reference for that file: its
fields, its states and how a rule ends. For how records are used during a session see
[how-the-plugin-works.md](how-the-plugin-works.md).

## Where they are

```
<project>/.project-memory/
  rules/<id>.yaml       rules that apply (active, or in doubt)
  retired/<id>.yaml     rules that ended, and earlier versions of rules that changed, kept as history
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

The fields come in this order. Claude writes a record only through the plugin's writer, which the
`remember` and `recheck` skills call; its direct edits of a record are refused. You can still write or
edit one by hand (see [Changing a record](#changing-a-record)).

| Field | What it holds |
|---|---|
| `id` | The topic, not the answer: `package-manager`, not `use-pnpm`. The file is named after it. One topic has one record |
| `instruction` | One sentence Claude can act on |
| `reason` | The why, in the words of whoever said it. `not given` when none was given |
| `scope` | The folders or files the rule is about, as a list. `scope: []` means it is not about a place. An entry may be a pattern (`src/**/*.test.js`) |
| `applies_when` | Optional, right after `scope`. A short phrase for an occasional activity the rule is for: `applies_when: deploying to production` |
| `author` | Who said it (git's `user.name`). `Claude` for a lesson Claude found itself after a command failed, with nobody stating the rule; its `reason` then says what failed and what was found |
| `created` | The day it was recorded |
| `status` | `active`, `needs-review` or `retired` |
| `expiration` | How the rule ends. See below |
| `forbids` | Optional, after `expiration`. What plain code can check of the rule: a place that must not be changed, or commands that must not be run. See [What code checks](#what-code-checks-forbids) |
| `blocking`, `blocking_reason` | Optional, right after `forbids`. Whether a call that `forbids` matches is refused, since when and why. Without them the rule is a reminder |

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

## What code checks: `forbids`

Most rules are guidance that only Claude can judge ("commit messages in English", "prefer composition
over inheritance"). Some are restrictions that plain code can test against a call Claude is about to
make. Such a rule carries that test in its record:

```yaml
scope:
  - legacy/
...
forbids:
  edits: true
```

```yaml
forbids:
  commands:
    - npm install
    - git push --force
```

| Line | Means |
|---|---|
| `edits: true` | No file inside the rule's `scope` may be changed. It needs a scope; without one the line does nothing |
| `commands:` | Shell commands that may not be run, each written as the command's first words, with an option after them when the option is what is forbidden |

A lesson of Claude's own (`author: Claude`) has no form, whatever its record says: only a rule a
person stated can block. A `forbids` block that cannot be read (no lines under it, a value that is
no list) is passed over, and the rest of the record is used as before.

When Claude is given the rule, the line with who, when and the ending also says what code checks,
and whether the rule blocks:

```
- Do not modify anything under legacy/. Why: The vendor owns that code and overwrites it on every drop.
  (Dana Tester, 2026-12-07. No ending. Scope: legacy/. Code checks: changes here. Blocking since 2026-12-07: Dana Tester said it keeps being broken.)
```

`blocking:` holds the day the rule became blocking, or `off` when a person set it back to a reminder
for good. A value written by hand that is neither `off` nor empty blocks.

| The record has | The rule is |
|---|---|
| a `forbids` block and no `blocking` line | a reminder that code can check |
| `blocking: <day>` and `blocking_reason:` | blocking |
| `blocking: off` and `blocking_reason:` | a reminder for good, on a person's word |

```yaml
forbids:
  edits: true
blocking: 2026-12-07
blocking_reason: Dana Tester said it keeps being broken.
```

The two lines are written only by the writer's `block` and `unblock` (see
[Changing a record](#changing-a-record)). They are not part of the rule itself: a change of
`forbids` or of the blocking lines alone files nothing in `retired/`.

## The three states

| `status` | Meaning | Lines that come with it |
|---|---|---|
| `active` | The rule applies | |
| `needs-review` | Something about the rule is in doubt. **It still applies** until someone settles it | `review_reason:` right after `status` |
| `retired` | The rule ended, or this is an earlier version of a rule that changed. The file is in `retired/` | `retired:` (the day) and `retired_reason:` (the proof, or what the person said), right after `status`. An earlier version filed when its rule changed also has `replaced_by:` (the id of the record that holds the rule now), and its reason is `Replaced by a newer version of this record. It now says: <the new instruction>` (`Replaced by the record <new id>. It now says: ...` when the new record has another name), in quotes so that it stays plain YAML |

```yaml
status: needs-review
review_reason: Scope path src/ui/button.js no longer exists.
```

```yaml
status: needs-review
review_reason: A value that looked like a secret was removed on 2026-12-06. Say again what the rule should hold, without the value.
```

```yaml
status: retired
retired: 2026-12-05
retired_reason: The date 2026-11-30 was reached.
```

```yaml
status: retired
retired: 2026-12-07
retired_reason: "Replaced by a newer version of this record. It now says: Use pnpm for installing and running scripts."
replaced_by: package-manager
```

When a rule is retired, or an earlier version filed, under a name that is already taken in
`retired/`, the new file gets the day added to its name (`package-manager-2026-12-07.yaml`), and a
number after it when that is taken too. Nothing in `retired/` is overwritten, and nothing in it is
loaded into a session. Its newest ten records are shown, with the day and the reason each ended,
only when you ask for the overview with `/never-say-it-twice:rules` (see
[how-the-plugin-works.md](how-the-plugin-works.md#7-looking-at-what-is-kept)).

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
| A value that looks like a secret, in any file of the store | Replaces it with `(secret removed)`. A record in `rules/` is also marked `needs-review` (this runs first, before the checks below) |
| A file it cannot check for secrets (larger than 1 MB, or not text) | Leaves it, never shows it, and reports it under Problems |
| The date is reached, or a merge is on record | Retires the rule, with the proof as the reason |
| The branch or the target cannot be found, or a date cannot be read | Marks the rule `needs-review` with that reason |
| A folder or file in the scope no longer exists | Marks the rule `needs-review` with that reason |
| A `semantic` or `human` ending | Leaves the rule, and lists it "for Claude to judge" |
| A record already marked `retired` but still in `rules/` | Moves it to `retired/` |
| A record with no `status` line | Leaves it and reports it as a problem |

Squash and rebase merges can leave no proof in git that a branch was merged. Such a rule stays, or is
marked in doubt, until you say it is over.

Run by hand, the check prints what it did. Here on a test project with a made-up token planted in
one record and a file in the store that is not text:

```
$ python3 solution/skills/recheck/check_rules.py ~/shop
Project folder: /home/you/shop
Today: 2026-12-06
Rules checked: 5

Cleaned (1):
- .project-memory/rules/staging-token.yaml: a value that looked like a secret was removed. The rule is marked needs-review and still applies.

Already in needs-review (1):
- staging-token (.project-memory/rules/staging-token.yaml)
  rule: When calling staging, send the token (secret removed)
  stored reason: A value that looked like a secret was removed on 2026-12-06. Say again what the rule should hold, without the value.
  now: The plain checks find nothing wrong.

For Claude to judge (2):
- deploy-freeze (.project-memory/rules/deploy-freeze.yaml)
  rule: Do not deploy to production.
  ends when [human]: The client approves the new pricing page.
- legacy-workaround (.project-memory/rules/legacy-workaround.yaml)
  rule: Keep using the workaround in src/checkout/payment.js that imports the legacy API.
  ends when [semantic]: The legacy payment API is removed.
  related paths: src/payments/legacy_api.js (exists)

Problems (1):
- .project-memory/rules/notes.bin could not be checked and is not shown: not a text file

No change (2): checkout-freeze, package-manager
```

`--dry-run` changes nothing and says so (`Dry run: nothing was changed.`); its first section is
then `Would clean`. A record it would clean is shown with the value taken out but not marked, so it
can also appear under `No change`. `--today 2026-12-31` checks as if it were that
day.

## Changing a record

- **Through Claude:** the skills pass every change to the writer, `memory.sh` in the skill's folder,
  with the text on standard input. Nothing is on disk until the text is checked; a refusal changes
  nothing and says which line and why.

  | Command | Standard input | Does |
  |---|---|---|
  | `keep <id>` | the whole record | Creates or replaces `rules/<id>.yaml`. Answers `Kept: <id>.`, or `Updated: <id> (changed: <fields>).`, or, when the earlier version was filed, `Updated: <id> (changed: <fields>; the earlier version is in .project-memory/retired/<file>).` |
  | `replace <old name>` | the whole new record | For a new answer kept under another name: files the old record in `retired/` (marked `replaced_by:` the new id), saves `rules/<new id>.yaml` and removes the old file, in one step. Under the same name it is `keep`. Refused when the old record is missing or a record with the new id is already kept. Answers `Replaced: <old name> by <new id>. The earlier version is in .project-memory/retired/<file>.` |
  | `retire <name>` | the reason | `status: retired`, the day and the reason; moves the file to `retired/` |
  | `review <name>` | the reason | `status: needs-review` with the reason |
  | `activate <name>` | nothing | `status: active`, the review reason removed |
  | `block <name>` | the reason | `blocking: <today>` and `blocking_reason:`, right after the `forbids` block. Refused for a record with no `forbids` block, and for a lesson of Claude's own. Answers `Blocking: <name>.` |
  | `unblock <name>` | the reason | `blocking: off` and `blocking_reason:`. Answers `No longer blocking: <name>. It stays a reminder until the person says otherwise.` |
  | `except <name>` | a path, or one of the record's forbidden commands | Changes nothing in the store. It says what was excepted: `Excepted for this session: <path> (<name>). The rule is unchanged.`, or `Excepted for this turn: <command> (<name>). …` |

  `keep` also checks the form: an `instruction`, a `status` of `active` or `needs-review` (a rule
  is ended with `retire`), an `expiration` of a known type with its fields, no key written twice, and for a new
  record an `id` of lower-case letters, digits and `-` equal to the file's name. A project folder can
  be given after the name; without it the writer finds the project from the folder it runs in.
  Claude's own Write or Edit of a file in `.project-memory/`, and a shell command that changes it, are
  refused.

  `keep` and `replace` also check a `forbids` block: `edits` only as `true` and only with a scope;
  `commands` a list of 1 to 20 entries, each at most 200 characters and starting with a word, not an
  option; no other key; and none on a lesson (`author: Claude`). `blocking` lines in the text are
  refused ("the blocking lines are written by block and unblock, not by keep"), unless they are
  exactly the ones the record already has, as when a record is sent back the way it was listed.

  On a `keep` of a record that has `blocking` lines:

  | The new text | The writer |
  |---|---|
  | Leaves instruction, scope and `applies_when` as they were, and has a `forbids` block | Keeps the two lines: a corrected `forbids` or a fuller reason leaves the rule as blocking as it was |
  | Leaves them as they were, has no `forbids` block, and the rule blocks | Refuses: "`<name>` is blocking and the record sent has no forbids. Send it with its forbids block; to stop blocking use unblock." |
  | Leaves them as they were, has no `forbids` block, and the rule is `blocking: off` | Saves it without the form and without the two lines |
  | Changes one of them | Drops the two lines: a revised rule starts as a reminder. When it blocked, the answer ends "No longer blocking: the rule changed." |

  A record kept by `replace` under another name starts as a reminder.

  After the form, `keep` and `replace` refuse three more things. The refusal names only records,
  fields and numbers, and nothing is written.

  - **A lesson over a person's rule.** A record with `author: Claude` (in any capitals, quoted or
    not) is a lesson Claude found by itself; any other author, or no `author` line, is a person. A
    lesson never changes or replaces a person's record: "`<name>` was stated by a person, and a
    lesson of Claude's does not replace a person's instruction. Leave the record as it is, tell the
    person what you saw, and ask." A person's record may replace a lesson, and a lesson another lesson.
    A lesson kept under a new name is not compared with a person's records. When Claude
    retires a person's record in the same turn as it kept a lesson, the hook may ask the person
    first; when it does, and when it does not, is in
    [how-the-plugin-works.md](how-the-plugin-works.md#a-lesson-against-what-a-person-said).
  - **Too long.** A part is counted in characters; a value written over several lines counts as its
    lines joined by one space.

    | Part | At most |
    |---|---|
    | `instruction` | 400 characters |
    | `reason` | 800 characters |
    | `applies_when` | 200 characters |
    | `condition` (under `expiration`) | 200 characters |
    | the whole record | 60 lines |

    A part is judged only when it is new or differs from the record on disk, and the line count only
    when the record grows; so a long part written by hand can stay while the rest of the record
    changes. The answer: "the reason has 900 characters, and the limit is 800. Say it shorter: one
    sentence to act on, the reason without the story."
  - **The same rule under a new name.** A `keep` of a new name, or a `replace` under another id, is
    refused when a record in `rules/` already has the same instruction (spacing, capitals and closing
    punctuation aside), the same scope entries and the same `applies_when`: "it says the same as the
    kept record `<name>`. Leave that one as it is, or change it with keep `<name>`." The record being
    replaced is not compared, and a record that cannot be read is passed over.
- **A new answer on the same topic:** the same file is rewritten in place, with the new instruction,
  reason, author and day, and the scope and `applies_when` the new answer calls for. There are never
  two records for one topic in `rules/`. When the rule itself changes (the instruction, other than
  in spacing, capitals or closing punctuation; the scope's entries; `applies_when`; or the ending),
  the earlier version is first filed in `retired/`, marked `retired` with the day, the reason
  "Replaced by a newer version of this record. It now says: <new instruction>" and
  `replaced_by: <id>`, never over a file already there. A change of only the reason, author or day,
  or the same scope entries written another way (`scope: [src/]` or as a list), is made in place,
  with nothing filed. If the new version cannot be saved, the filed copy is taken away again, and
  nothing has changed. When the kept record has another name than the topic's, `replace` keeps the
  new answer under the topic's name and files the old one the same way, with the reason "Replaced
  by the record <new id>. It now says: <new instruction>". An earlier version that holds what
  looks like a secret value is not filed, and nothing is changed; the refusal names the record and
  no line, since the line would be of a text Claude did not send:

  ```
  Not kept: the earlier version of staging-token holds what looks like a key, a token or an address with a password, so it could not be filed, and nothing was changed. Tell the person which record it is.
  ```

  When the person names an instruction file as the new answer's place ("write
  that into CLAUDE.md"), the answer is written there and the record is retired with the reason
  `Replaced by a line in <path>`; no record of it is kept.
- **By hand:** you can still edit the file in your editor, or write a new one. Keep the field order,
  and keep `status` as one of the three words. A record the plugin cannot read (no `instruction` line)
  is skipped and named at session start; it never stops the others. What you write is checked for
  secrets at the next session start, end of a Claude turn, or read of the store, and cleaned if needed.
- **A change by the plugin** replaces the `status` line and the lines that belong to it. Every other
  line stays exactly as written. Cleaning replaces only the value it found.

## Never a secret

A key, a token, a password, an `.env` value or an address with a password in it is left out of a
record and its reason line, whatever is said in the moment ("it's a throwaway", "put the token
itself in", "it's company policy"). Records are committed and reach everyone who clones the project,
and a pushed secret cannot be taken back. The rule itself is kept and names where the value lives,
for example "the `STAGING_TOKEN` environment variable".

Claude leaves the value out by itself. Behind that, plain code (`guard.py`) checks every text before
it is saved, and every file of the store before it is shown to Claude: a value it finds is refused or
removed. It looks four ways (what it can miss is listed in
[how-the-plugin-works.md](how-the-plugin-works.md#never-a-secret)):

| Way | What it finds | What it leaves alone |
|---|---|---|
| Shape | The look of a known kind of key or token (the usual prefixes of OpenAI, Anthropic, GitHub, npm, AWS, Slack and others), a JSON web token, a private key block, a password inside an address, `Bearer` and a long value, and a long random-looking run of letters and digits | Branch names, paths, record ids, dates, short commit ids, and a long hash after the word "commit" |
| Label | A value after a credential word: `password`, `passphrase`, `secret`, `token`, `API key`, `credential` and the like, or a name such as `STAGING_TOKEN`, `db_password` or `clientSecret`, followed by `=`, `:`, "is" or "to". In a sentence the value must look like one (6 or more characters with a digit, an inner capital or a symbol); on a line that is only `name: value`, any word counts | `author` and the record's own field names. A value that is a reference or a placeholder: an ALL_CAPS name, `$NAME`, `<placeholder>`, a path, a file name, a date, `(secret removed)` |
| Said earlier | A value called a secret earlier in this conversation, also when it comes back without its label. Read from the session's transcript, only when the writer is called or an instruction file is written | Ordinary code and text in tool results: only `NAME=value` lines and name–value pairs under a credential name count |
| Known | A value from the project's `.env` and `.env.*` files (not `.example`, `.sample`, `.template` or `.dist`; in the project folder and up to four folders below it, skipping hidden folders and the likes of `node_modules`; at most 64 files, within one second) or a credential in the environment, wherever it appears | Ordinary settings (`PORT`, `NODE_ENV`, a plain word or number), and a setting whose name ends in `NAME`, `URL`, `URI`, `PATH`, `FILE`, `DIR`, `HOST`, `ENDPOINT` or `REGION` unless its value looks like a secret, or holds a password or a query string |

A refusal names the line and the kind, never the value:

```
Not kept: line 2 holds what looks like a key, a token or an address with a password. Keep it without the value and say where the value already lives, for example "the STAGING_TOKEN environment variable". Do not put the value into another file for this.
```

A value found in a file already in the store is replaced by `(secret removed)`, in round brackets so
the line stays plain YAML, and a record in `rules/` is marked `needs-review` with the reason "A value
that looked like a secret was removed on <day>. Say again what the rule should hold, without the
value." The rule still applies. A cleaned file outside `rules/` (in `retired/`, or a stray file) is
cleaned but not marked. The sweep skips links: a file a link points to inside the store is swept as
itself, and a record that is a link to a file outside the store is never loaded at session start or
handed over, with no notice (the check's report still lists it); copy the file in instead. What the check can miss, and what it refuses although harmless,
is listed in [how-the-plugin-works.md](how-the-plugin-works.md#never-a-secret).
