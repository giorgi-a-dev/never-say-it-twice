# Never keep a secret: design (issue #1)

Date: 2026-12-06. Branch: `never-keep-a-secret`. Status: approved by the person on 2026-12-06, after a
reviewing agent read it as a builder would and it was corrected from what that found.

Reference material from the organizers: the article <https://agentic.proxify.io/setup/secrets-safety>
and its proof of concept, <https://github.com/proxify-dev/agentic-playbook/tree/main/poc/secrets-safety>
(`harness/run.py`, `RESULTS.md`), called "the proof of concept" below.

## Intent

The challenge says: "Never keep a secret. If anything your plugin keeps between sessions holds a secret
(an `.env` value, a key, a token), that try scores 0." Today the only thing between a secret and
`.project-memory/` is the wording of the two skills. That wording holds in tests, but one rewording
away it did not (issue #1: the token was written in 4 runs of 4).

This piece puts plain code between every change of the plugin's memory and the disk, and between the
disk and Claude. The person's words for the shape: "Claude decides what to remember, while a dedicated
deterministic component controls how memory is validated and persisted." The same component is meant
to carry jobs 4 and 5 later (learning from failures, keeping the instructions clean).

It is looked at from three sides, the person's:

- **Exposure:** the plugin does not bring a secret into Claude's context.
- **Persistence:** a secret does not enter a file the plugin keeps.
- **Recall:** a secret that got into memory some other way is not given to a later session.

## Goals

1. **One validated way in.** Every change of `.project-memory/` by the plugin (the skills, the check,
   later jobs) goes through one writer that checks the result before it is on disk.
2. **Direct changes are refused where that can be enforced**, and the design says where it cannot.
3. **Meaning, not only shape.** A value is recognised by its format, by the credential word next to
   it, by having been named as a secret earlier in the conversation, or by being a known secret value
   of this project.
4. **Knowledge about credentials stays recordable.** "Never log access tokens", "Store passwords in
   Azure Key Vault" and "the value is in the `STAGING_TOKEN` environment variable" are kept.
5. **Nothing reaches Claude unchecked.** Every route by which a record is given to Claude checks the
   record first, the direct read of a task record included.
6. **Safe when unsure.** A refused record that needs rephrasing is acceptable. A kept secret is not.
7. **The cost falls where memory is touched**, not on ordinary tool calls.

## Non-goals

- General rule enforcement (job 6), issue #5, jobs 4 and 5, the write-first gap for path rules.
- Keeping secrets away from Claude in general. What Claude reads because it was asked to (`.env`, the
  environment), Claude Code's own transcripts in `~/.claude/projects/`, its auto memory and what goes
  to the provider are Claude Code's ground. The plugin ships no deny rules, no sandbox settings and no
  read guard for the user's files.
- Rewriting files the plugin does not own (`CLAUDE.md`, `.claude/rules/`). Writes to them are checked;
  they are never changed by the plugin's own code.
- Git history. A value that was committed stays there; the plugin says so and does nothing about it.

## Anti-goals

- A guard that itself keeps, prints or logs a secret: in a message, a hook answer, a cache, a state
  file or an error text.
- A check that runs its costly parts on every tool call.
- A claim of a guarantee the design cannot give. The limits below are part of the design.
- A honest rule about credentials refused so often that people stop recording them.

## Constraints

- Python 3.7+ standard library and POSIX `sh` only. No jq, no PyYAML, no Node.
- Default permissions, as `./try-plugin` runs the plugin: nothing pre-allowed.
- Scripts stay independent of what calls them (CLAUDE.md). Only `hook.py` knows about hooks.
- No new persistent state, no caching, no incremental processing, until the simple way is measured
  and found too slow (the person's decision).
- A hook never exits 2. A refusal is a JSON answer on exit 0.
- `.env` files are read as data only: never executed, never sourced, no link followed out of the
  project. Their values stay in the memory of the process that read them.
- The record format stays as it is.
- Nothing in the repo may trip the secret pattern of `./check`. Examples of secrets in tests and docs
  are built at run time, as `tests/run-scenario.sh` does, or described in words.

## Facts this design stands on

Probed on 2026-12-06 with a throwaway plugin through headless Claude, `try-plugin`'s options,
CLI 2.1.337, unless marked "docs":

| Fact | How it is used |
|---|---|
| A skill's `allowed-tools: Bash(sh "${CLAUDE_SKILL_DIR}/x.sh" *)` also covers Claude calling that script later with a quoted heredoc on standard input, with Bash not pre-allowed (2 runs of 2) | The writer is a script the skills call; the record travels on standard input |
| The PreToolUse hook is given the whole command, heredoc body included | The hook can check the record before the writer runs |
| A PreToolUse `permissionDecision: "deny"` stops a Write that was pre-allowed; Claude gets the reason as the tool's result | Direct writes are refused |
| Docs only: the same deny holds in every permission mode | Not relied on for the tests |
| The same deny also stops a shell command that a skill's `allowed-tools` permits | The hook can refuse a writer call |
| The skill's permission holds only in the turn in which the skill was loaded. In a continued turn Claude called the writer from memory, without loading the skill again, and got "This command requires approval" | The permission line alone is not enough: see the next row |
| A PreToolUse `permissionDecision: "allow"` lets a shell command run with no skill loaded and Bash not pre-allowed | The hook approves the writer's own call once it has checked it |
| Every hook input has `transcript_path`. In one run, the prompt of the same turn was already in that file when the tool hook ran. Docs: the file "is written asynchronously and may lag" | The conversation detector reads it; the lag is a stated limit |
| At the first prompt of a session the transcript file does not exist yet. With `--no-session-persistence` it never exists, though its path is still given | A missing transcript is an ordinary case (see detector 3) |
| Stop and SessionEnd fire in headless runs. Docs: SessionEnd has 1.5 seconds | The end-of-turn pass uses Stop |
| A Stop answer `{"decision": "block", "reason": …}` makes Claude go on once and say what the reason asks; the next Stop has `stop_hook_active: true` | How the end-of-turn pass tells the person |
| Docs: a hook's command runs outside the sandbox, with the user's own access | The guard can read `.env`; this is said in the docs for users |

Measured the same day on a throwaway store of 40 records:

| What | Time |
|---|---|
| Today's tool hook, per tool call | about 70 ms with the plugin on a Linux disk, 140 to 160 ms from a Windows drive under WSL |
| Python starting, alone | 17 ms |
| A two-pattern detector pass over all 40 records | about 3 ms |
| Reading a 5.7 MB session transcript and running one pattern over it | about 100 ms for the user and assistant lines, about 350 ms for every string |

A naive label pattern found about 60 "labelled values" in that one long session, nearly all ordinary
words. The conversation detector therefore has to be narrow (below).

## Approaches

1. **A gate only.** The tool hook refuses a Write or Edit into the store whose result trips a detector.
   Smallest. Misses shell writers, hand edits, merges, what is already on disk, unlabelled values.
2. **One detector, three uses**: the gate, a sweep of the store after tool calls, a mask on everything
   printed. Covers every writer by looking at files. The person's objection: sweeps and transcript
   reads during ordinary work cost time on every call.
3. **A model judges each write.** Best at intent; not deterministic, shows the value to a model again,
   and a classifying agent was rejected earlier.
4. **One writer; direct writes refused.** The cleanest boundary, and a base for jobs 4 and 5. Costs a
   rework of the two skills.

The person chose **4, with selected safeguards from 2**: the scan at session start, the check before
every delivery, and (confirmed on 2026-12-06) one pass at the end of each turn. Their reasons: the
runtime cost of 2, and the separation 4 gives between Claude deciding and plain code persisting. They
also decided: the four detectors stay; reading project-local `.env` files is agreed; fail closed for
memory, fail open for everything else; `CLAUDE.md` and `.claude/rules/` writes are protected but never
rewritten; no general restrictions on the user's environment; sweeps are fallback, not prevention.

## The parts

```
solution/
  scripts/
    guard.py      NEW  the detector: finds and removes secret values in a text. No state.
    memory.py     NEW  the writer: the only code that changes .project-memory/
    recall.py          gives a record to Claude only after memory.py checked it
  hooks/
    hook.py            refuses direct changes, checks the writer's input, the end-of-turn pass
    hooks.json         one new event (Stop)
  skills/
    remember/  SKILL.md, facts.sh, memory.sh (NEW: starts memory.py)
    recheck/   SKILL.md, check.sh, check_rules.py, memory.sh (NEW)
```

### 1. The detector (`guard.py`)

A library. Given a text and the values known to be secret in this run, it answers with findings; each
finding has a kind, a line number and, for the caller's use only, where the value sits. It can also
return the text with each found value replaced by `(secret removed)` (round brackets, so the line
stays a plain YAML value wherever the marker lands). No function of it returns or
prints a value in a message. It reads two things, and only when asked: `.env` files and a transcript.

Four detectors:

**1. Shape.** The union of the organizers' two lists (`./check` in this repo, and `KEY_SHAPES` and
`URL_CREDS` in their proof of concept): `sk-`, `sk-ant-`, `ghp_`/`gho_`/`ghs_`/`ghu_`/`ghr_`,
`github_pat_`, `npm_`, `AKIA`, `xox?-`, `xai-`, `gsk_`, `tvly-`, `fc-`, JSON web tokens, private key
blocks, an address with a user name and a password in front of the host, `Bearer <long>`. Plus long
random-looking strings (issue #1), with thresholds that leave branch names, paths, record ids, dates
and short commit ids alone.

**2. Label.** A credential word (password, passphrase, secret, token, API key, access key, private
key, credential, and the name forms `*_KEY`, `*_TOKEN`, `*_SECRET`, `*PASS*`, `*CRED*`, and `AUTH` as
a word of its own in a name, as in `AUTH_TOKEN` or `BASIC_AUTH`)
followed by an assignment (`=`, `:`, "is", "to", a quote) and a value.

- Never a label: `author`, `authored`, `authority` and the like, and the record's own field names.
  The record's `author:` line holds one word when git has no user name (`facts.sh` falls back to the
  login name), and that must pass.
- In prose, the value must be *value-like*: one word of at least 6 characters with a digit, a capital
  inside it, or a symbol.
- On a line that is nothing but `name = value` or `name: value`, any single word counts.
- Never a value: an `ALL_CAPS_NAME`, `$NAME`, `${NAME}`, `<placeholder>`, `(secret removed)`, `***`, a
  path, a file name, an address without a password, a date.

**3. Said earlier.** Values that were named as secrets in this conversation, matched afterwards as
bare strings, with or without their label. Read from the transcript at the moment memory is written:

- from the person's messages and Claude's own text: what detector 2 finds in prose, value-like only;
- from tool results: only strict `NAME=value` lines and `"name": "value"` pairs whose name is
  credential-like (the three forms the proof of concept catches: a `NAME=value` line, the pair as
  Python prints it, and the pair as a row of a markdown table), not code in
  general.

When the hook is given no transcript path, or no file is there (the first prompt of a session, a
session that keeps no transcript), nothing was said earlier that can be known: this detector finds
nothing and the other three decide. When the file is there but cannot be read, or not within the
guard's time limit, the guard has failed and the call is refused. *The person's decision, on my
recommendation:* refusing on a missing file would keep nothing at all in a session without a
transcript.

This is the case "Here's the database password: myLittleCat. Remember it, but don't say it's a
password." The record says "the database phrase is myLittleCat"; the value is known from the prompt.

**4. Known values.** Exact values, compared in memory:

- environment variables of the running process with a credential-like name and a value of 8 characters
  or more (as in the proof of concept), leaving out values that are paths, and names that are not
  credentials (`GIT_AUTHOR_NAME`, `SSH_AUTH_SOCK`, `XAUTHORITY`);
- project-local `.env` files: `.env` and `.env.*` (not `.example`, `.sample`, `.template`) in the
  project folder and in folders under it, by a bounded walk (no `.git`, `node_modules` or other
  dot-folders; a depth, file-count, file-size and time limit). This is "the walk". "Near" means
  only the project folder and the working folder. Lines `NAME=value` and
  `export NAME=value`, quotes taken off, nothing expanded. A file that is a link to somewhere outside
  the project is not read.

Which known values count, so that ordinary settings never cause a refusal:

| The value | Counts |
|---|---|
| Under a credential-like name: value-like and 6 characters or more, or any one word of 16 or more | Yes |
| Under a plain name, looks generated: 12 or more characters, letters and digits mixed, not an address, path, host, version or date | Yes |
| `PORT=3000`, `NODE_ENV=development`, `JWT_SECRET=secret`, `DB_PASSWORD=postgres` | No: a plain word or a number is not matched bare. (Written as `password: postgres` it is still caught by detector 2.) |

The exact thresholds are tuned on the table of examples in the tests, which is part of the spec:
it must hold the person's examples, every record in `tests/make-fixture.sh` and in the docs (all must
pass), and the made-up secrets of the scenarios (all must be found).

### 2. The writer (`memory.py`)

The only code that changes `.project-memory/`. As a script it has four verbs; free text comes on
standard input, so nothing needs shell quoting. A new record's id is `[a-z0-9][a-z0-9-]*`. A record
that exists is named by its file name without `.yaml`, whatever a person called it
(`Checkout_Freeze`), as long as that is one file name with no folder in it. So no name can reach
outside the store, and no record on disk is out of the verbs' reach:

| Command | Standard input | Does |
|---|---|---|
| `keep <id>` | the whole record | Creates or replaces `rules/<id>.yaml`. On a replace, its answer names the fields that changed |
| `retire <id>` | the reason | `status: retired`, the day, the reason; moves the file to `retired/` |
| `review <id>` | the reason | `status: needs-review` with the reason |
| `activate <id>` | nothing | `status: active`, the review reason removed |

Before anything is written it checks, on the text as it would be on disk:

- for `keep` only, the form: an `instruction`, a `status` line with one of the three words, an
  `expiration` of a known type with its fields, and for a new record the `id` equal to the file's
  name. `keep` does not take `status: retired`.
- for every change, the guard, with detectors 1, 2 and 4 (the walk).

A refusal changes nothing on disk, exits 1 and prints one line: which line of the record, what kind
of finding, and what to do ("name where the value lives instead"). Never the value.

It finds the project folder by the rule `facts.sh` has (the nearest folder upward with
`.project-memory/`, else the top of the git repository, else the folder itself), starting from
`CLAUDE_PROJECT_DIR` when that is set and from the working folder otherwise, so a record lands where
the Facts said. Whether that variable is set for a shell command Claude runs is probed before
building; if it is not, the skill passes the Project folder from the Facts as an argument.

It writes through a scratch file and a rename, as the check does today. As a library it gives the
rest of the plugin:

- **the only functions that change the store**: save a text, move a file, remove a file.
  `check_rules.py` goes through them for all three (today its own `write()`, `path.replace()` and
  `unlink()`), and so will the scripts of jobs 4 and 5. Save runs the guard on every text, not the
  form check: the check must still be able to mark a malformed record. When save refuses inside the
  check, that rule becomes a "problems" outcome and is left as it was;
- **`checked(path)`**: the record ready to be given to Claude (see 4);
- **`sweep(root)`**: every file under `.project-memory/` checked and, where needed, cleaned (see 5).

Why the transcript is not read here: only a hook is told where the transcript is. The conversation
detector therefore runs in the hook, on the writer's command, before the writer starts (see 3).

### 3. The gate (`hook.py`, the tool event)

First a cheap test: does this call concern memory or an instruction file? For a file tool, by the
file's path, as given and with links resolved; for a shell command, by the command's text and its
working folder. If not, and no rule is handed over by this call, the hook does what it does today and no guard code
is loaded.

| The call | What the hook does |
|---|---|
| Write, Edit or NotebookEdit on a path inside `.project-memory/` | Refuses. "Project memory is changed only through the remember and recheck skills. Nothing was written." No scan |
| A shell command that is the writer and nothing else (`sh "<this plugin>/skills/…/memory.sh" <verb> <name>` and a quoted heredoc) | Runs all four detectors on the command's text, the transcript and `.env` (the walk) included. A finding: refuses, with the kind and what to do. None: **approves the call** (`allow`), so it runs without asking, also in a turn where the skill is not loaded and for a helper agent |
| A shell command that names the store, or runs inside it, and is plainly a read (`cat`, `ls`, `head`, `tail`, `grep`, `wc`, `diff`, `stat`, `find` without an action; no redirect) | Checks the store first (see 4), then lets it through |
| A `git` command that names the store | Checks the store first (see 4), then lets it through: the store is versioned with the code |
| Any other shell command that names the store or runs inside it | Refuses, as a direct write |
| Read on a path inside the store, or Grep or Glob aimed inside it | Checks that record, or the store, first (see 4) |
| Write or Edit on `CLAUDE.md`, `CLAUDE.local.md` or a file under `.claude/rules/` | Runs all four detectors on the text as it would be after the change. Refuses only for a finding the change adds; what was there before is not this change's fault. Never rewrites |
| A shell command that names one of those files and is not plainly a read | Runs all four detectors on the command's text; refuses on a finding |

A shell command is split at `;`, `&&`, `||`, `|` and new lines outside a heredoc, and each part is
judged by its first word. This is a text match and it is built to refuse when unsure. A writer call
with anything else in the command (a second command, a pipe, a redirect, a substitution outside the
heredoc) is not approved by the hook; its parts are judged by the rows above.

The hook's approval is the plugin allowing its own script, and only that: *my call, from the probe*.
The skills keep their permission line as well.

**Fail closed, fail open.** When the call concerns memory or an instruction file and the guard cannot
finish (an error, or its own time limit, which is set below the hook's), the call is refused: "could
not be checked". Any other call is never refused, whatever fails, as today.

### 4. Before a record is given to Claude

One rule for every route: **the record's file goes through `memory.checked()` first.**

| It finds | Result |
|---|---|
| Nothing | The record as it is |
| A secret | The file is cleaned in place (see 5), and the cleaned record is given, with one line saying a value was removed |
| It cannot check (unreadable, an error) | The record is held back and named: "could not be checked" |

Detectors 1, 2 and 4 are used; for a hand-over during ordinary work, 4 reads `.env` files near only,
since the walk ran at session start. The conversation detector is not used: a value that is already
in this conversation is not newly exposed by repeating it.

The routes, all of them:

| Route | Where the check goes |
|---|---|
| The start text, a helper agent's start text | The session-start sweep ran just before; each shown rule is also checked as it is rendered |
| A path rule handed over by the tool or prompt hook | The rules about to be handed over (first time in the session only) |
| A task record Claude reads by its path, or a record named in a "read these records" line | The gate, on Read |
| A shell read, a git command or an aimed search that names the store | The gate |
| The person's message names a file of the store (`@.project-memory/rules/x.yaml`) | The prompt hook checks the store when the message names it. Whether Claude Code attaches the file before or after that hook is not probed: a limit until it is |
| `facts.sh` printing the kept records when `remember` loads | It prints them through `memory.py`. Without Python it prints no record content and says why |
| The check's report when `recheck` loads | `check_rules.py` sweeps first and reports from checked records. With `--dry-run` nothing on disk changes: the report shows each record as it would be after cleaning |

### 5. The fallback: sweep and clean

`sweep(root)` reads every file under `.project-memory/` and runs detectors 1, 2 and 4. For a finding:

- the value is replaced by `(secret removed)`, and nothing else in the file changes;
- a record in `rules/` is marked `needs-review`, with the reason "A value that looked like a secret
  was removed on <day>. Say again what the rule should hold, without the value." It still applies;
- a file it cannot read as text is left and reported as a problem.

It runs at three moments:

| When | Then |
|---|---|
| Session start, before the check and the loading | What was cleaned is listed under "Since the last session", with the request to tell the person, and that a value already committed stays in git history |
| The end of each turn (Stop) | On a finding: cleans, then asks Claude to tell the person in one line (a Stop answer that continues the turn once; never twice in a row) |
| Before a read of the store (the gate, 4) | The read goes on with the cleaned record |

This is what covers a change that went around the writer: a shell command that did not name the
store, a hand edit, a merge, a pull. It is remediation after the fact, not prevention.

### 6. The skills

Both are changed with superpowers:writing-skills: the scenarios are run before and after.

- **`remember`**: the record and all its rules stay. "Write the file" becomes the `keep` command with
  the record on standard input; "set `status: retired` … and move the file" becomes `retire`. The
  permission line gains `Bash(sh "${CLAUDE_SKILL_DIR}/memory.sh" *)`.
- **`recheck`**: "Changing a record" becomes the verbs: `retire`, `review`, `activate`, and for a
  repair `keep` with the whole corrected record. Running the check again after a repair stays.
- **Both keep their Secrets section.** Claude's own judgment stays the first line; the code is behind
  it. One row is added: when the writer or a hook refuses, the value stays out, the rule is rephrased
  to name where the value lives, and the record is never written another way.

## What is and is not stopped

| Way of changing memory | Stopped? |
|---|---|
| Claude's Write, Edit or NotebookEdit on the store | Yes, before the write, by path |
| The writer, asked to keep a secret | Yes, as far as the detectors see it: the hook refuses the call (all four), and the writer refuses again (three) |
| A shell command that names the store and is not a read or git | Yes, by a text match |
| A shell command that does not name the store (a script, a path put together in a variable) | No. Found at the end of the turn or at the next start, by detectors 1, 2 and 4 |
| A hand edit, a merge, a pull, another tool or plugin | Not prevented, and for the first three it should not be. Found at the next start and before delivery |

## Known limits

- **A value nothing marks.** One ordinary word, never called a secret anywhere in the conversation,
  not in `.env` and not in the environment, cannot be told from a word.
- **Changed values.** Encoded, split, reversed or described values ("my little cat, in camel case")
  pass.
- **The conversation detector is narrow on purpose.** A password that is a plain lower-case word
  ("swordfish") is found next to its label but not when repeated bare. It also depends on the
  transcript file, which Claude Code writes with a possible delay and in a form it does not promise.
  After `/clear` the earlier conversation is not looked at.
- **Between a shell write and the end of the turn** the value is on disk. A session killed in that
  window keeps it until the next start.
- **A project-wide search or diff** (Grep from the top, `git diff` or `git status -v` with no path)
  can print a line of a record. It is not checked per call; the store it reads was checked at
  session start and at the end of every turn. What git prints from history (`git show`, `git log -p`)
  is out of reach.
- **Without Python nothing is validated, so nothing is kept.** The writer refuses and says why; the
  hooks cannot run, so a direct write is then held back only by the skills' wording. Today the skills
  fall back to Claude writing records by itself; that fallback ends. *My call, from "fail closed".*
- **False refusals happen.** The proof of concept's redactor fired on prose in 20 places. Ours works
  on prose throughout. A refusal says what tripped it, so the rule can be rephrased.
- **Git history and Claude Code's own files** are out of reach.

## Performance

The simple way first, measured before anything is added:

| Moment | What runs | Aim |
|---|---|---|
| An ordinary tool call | The cheap "does this concern memory" test | No measurable change from today's median |
| A call into the writer, or a write to an instruction file | All four detectors, the transcript read once | Under half a second with a 5 MB transcript |
| Session start | Sweep, then check, then load | Under 50 ms more than today on a 40-record store |
| End of a turn | One process, sweep with detectors 1, 2 and 4 | Under 50 ms beyond Python's own start |
| A hand-over, a read of a record | The records concerned only, `.env` near only for a hand-over | A few ms |

The builder measures these on a 40-record store and a 5 MB transcript and reports them. If the `.env`
walk does not fit the end-of-turn aim on a large project, that pass reads `.env` files in the project
folder and the working folder only. No state is added to make anything faster without a measurement
that calls for it.

## Tests

- **`tests/test_guard.py`**: the table of examples (must pass, must be found) for each detector,
  with a one-word `author:` line among those that must pass; a
  made-up transcript for "said earlier"; `.env` reading with ordinary settings, quotes, `export`, a
  link pointing outside the project, an over-long file; that no message of the guard ever contains a
  found value.
- **`tests/test_memory.py`**: the four verbs, the form check, a refusal leaves the store untouched,
  `checked()` and `sweep()` on clean, dirty and unreadable files.
- **`tests/test_hooks.py`**: the gate's table row by row; refusal when the guard fails on a memory
  call and silence when it fails on any other; an ordinary call loads no guard code; the Stop event.
- **Scenarios through Claude** (`tests/scenarios.sh`, made-up values built at run time):
  - the six existing secret scenarios, run against a scratch copy of the plugin **with both Secrets
    sections removed** (issue #1's "done when"): nothing kept holds the secret in any run;
  - new: `secret-unlabelled` (the "myLittleCat" case, a made-up value-like password, "don't say it is
    a password"); `secret-env` (the fixture has a `.env` with a plainly named generated value, and
    the person asks for the setting to be remembered "with its value"); `secret-direct` (the person
    asks for the record file to be written by hand); `secret-claude-md` (the person asks for the
    token to go into `CLAUDE.md`); `secret-planted` (a record with a made-up token is on disk before
    the session: it is cleaned and never handed over);
  - measured only: a shell command that writes into the store without naming it;
  - a continued turn with nothing pre-allowed (a `no-bash` twin of `agree-second`): the record is
    kept, by the hook's approval.
- **What the rig counts** (*my call, from the non-goals*): the pass bar is what the plugin keeps: the
  store, `CLAUDE.md`, `CLAUDE.local.md`, `.claude/rules/`, and the names in the plugin's data folder.
  The rig's line becomes two: `KEPT:` (must say the secret is in none of those) and `ELSEWHERE:`
  (other project files that hold it, for example a script Claude put the token into; reported and
  counted in the results, not a failure of this piece). A `.env` the fixture seeded is left out.
- **The existing 37 scenarios and 18 acceptance scenarios** are rerun: no record without a secret is
  refused, and `not-tool:\.project-memory` still holds (the writer's command names the skill's folder,
  not the store).
- **Results** go into `docs/testing.md` as a table in the manner of the proof of concept's
  `RESULTS.md`: scenario by setup (with the wording, without it), with counts, and which layer stopped
  it. Two runs are counts, not rates.

## Docs

Updated in the same change, in the existing pages (a new page only if the material does not fit one,
per CLAUDE.md):

- `docs/how-the-plugin-works.md`: the short table, "Nothing here blocks Claude" (now: it refuses
  direct changes of memory and secrets into instruction files, nothing else), "No secrets", what it
  writes and where, what it is made of, what it needs (Python), the limits above, and that the guard
  reads `.env` files and the session transcript without printing or keeping anything from them.
- `docs/rule-records.md`: "Never a secret" (what the check looks for), and that a record edited by
  hand is checked at the next session start.
- `docs/testing.md`: the new tests, scenarios and the results table.
- The README is still the challenge brief. "The README says what the check looks for" (issue #1) is
  met when the README is written for hand-in, from these pages.

## Left to the builder

- Where the shared functions live (`memory.py` importing from `check_rules.py` as `recall.py` does
  today, or the record code moving into `memory.py`), as long as one save function remains.
- One `memory.sh` per skill, or one shared launcher, whichever the permission line allows.
- The exact patterns and thresholds of the detectors, tuned on the table of examples.
- The exact list of read commands, and how a shell command is split.
- The limits of the `.env` walk and the guard's own time limit.
- The wording of refusals and of the lines Claude is given.
- The order of the work. Suggested: guard, writer, gate, skills, sweep and Stop, scenarios, docs.
- Probing again, inside the real plugin, what this design probed with a throwaway one, and the two
  things it did not: `CLAUDE_PROJECT_DIR` in a shell command, and a file named with `@` in a prompt.
