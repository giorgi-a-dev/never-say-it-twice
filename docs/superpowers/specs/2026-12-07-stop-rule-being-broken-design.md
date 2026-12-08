# Stop a rule being broken again: design

Job 6 of the challenge: "When a written rule keeps getting broken, block the action rather than
repeat the reminder." Decided with the person on 2026-12-07.

Lines marked **(my call)** were settled by the builder of this design, not by the person; they are
listed again at the end.

## Intent

The principle, in the person's words: **the plugin enforces the user's decisions against Claude, not
against the user.**

Until now the plugin tells Claude a rule at the right moment and never stops a tool call because of
it. Two things follow from that:

- A rule Claude was given and went against anyway is only told again. Nothing ever stops the call.
- What a hook adds before a tool call reaches Claude together with the call's result. A rule first
  met on a write arrives one edit late (the "write-first gap" in the docs).

This job adds two separate things to the tool hook. They are kept apart in the code, the wording and
the docs:

| | What it is | What it promises |
|---|---|---|
| **The block** | A call that matches a rule's checkable form is refused, once that rule is blocking | The call the hook can see is not run |
| **The hold** | A write is withheld once, because a rule that applies has not reached Claude yet | The rule is delivered before the write runs. Nothing about whether Claude then follows it |

## Goals, non-goals, anti-goals

**Goals**

- A rule that code can check carries its checkable form in its own record, written when the rule is
  saved.
- One witnessed, unauthorized attempt after Claude was given the rule makes it blocking: that call
  runs with a reminder, and matching calls after it are refused, in this session and later ones.
- The person can make a rule blocking by saying it keeps being broken, or ask for blocking from the
  start, without the plugin having witnessed anything.
- An exception the person explicitly authorizes is not a violation, does not escalate, and does not
  weaken the rule. Claude cannot grant itself one.
- The person can lift a block for good, correct what it catches, replace the rule or end it.
- A write into a place whose rule Claude has not been given is held once, for advisory and blocking
  rules alike.
- A refusal says which rule, why it exists, who set it, what matched and how it ends.

**Non-goals**

- Blocking guidance that code cannot test ("commit messages in English", "prefer composition").
  It stays a reminder, and the person is told so when they ask for a block.
- Seeing what a shell command does indirectly (a script, `bash -c`, a make target, a `cd` and a
  relative path). The limits are stated, not hidden.
- A model call per tool call, a prompt hook, or a transcript scan per tool call (approach D).
- A check after the fact (a `git diff` at the end of the turn). See "Left out".
- Issue #5, the README and video, the deferred `recheck` tidy pass, the job 4 end-of-turn question,
  further secret work, the open points of job 5.

**Anti-goals**

- A second system of blocking rules beside the records.
- A block that outlives its rule, or that survives a changed instruction with its old condition.
- A block Claude can lift or step around by itself.
- A block that stops the person from changing their mind.
- A lesson of Claude's own that blocks anything.
- A hold that comes back on every write.
- A claim of a guarantee the mechanism cannot give.

## Constraints

- Probed (see the memory of hook facts): a `PreToolUse` `deny` stops a pre-allowed call and Claude
  gets the reason as the tool's result; `additionalContext` of an allowed call arrives with its
  result; the hook fires for a helper agent's calls with `agent_id`; hook input carries `prompt_id`
  on tool events.
- Not confirmed: whether a `deny` holds in bypass mode. The hooks reference does not say. The docs
  will say "not tried".
- The tool hook runs before every Read, Edit, Write, NotebookEdit, Glob, Grep and shell command, at
  about 50 ms on a Linux disk today. It already loads the records and `gate.py` on each call.
- Python 3.7, standard library only. No model call. Records change only through the writer.
- Project memory is versioned with the code: what is in the record is shared, what is in the
  plugin's data folder is this machine's session state.

## Approaches

| Approach | How a reminder becomes a block | Trade-off | |
|---|---|---|---|
| A. The person says so | "You did it again", "block that": `remember` turns blocking on | Smallest. The plugin never notices by itself | **Chosen, with B** |
| B. Code witnesses it | The form is written at save time; the hook sees a matching call after the rule was given | Automatic. Code cannot read intent, so authorization needs its own mechanism | **Chosen, with A** |
| C. From the start | Every checkable restriction blocks from its first save | Simplest, most wrong blocks, ignores "keeps getting" | **Only when the person asks for it** |
| D. A model judges each call | A prompt hook reads each call against the rules | Covers guidance; a model call per tool call, blocks that differ run to run | **Rejected** |

The person chose A and B together, C on explicit request, and not D.

## The design

### 1. The checkable form: `forbids`

A rule is one of two kinds for this job:

| Kind | Example | Form |
|---|---|---|
| A restriction code can test against a proposed call | "Do not modify anything under legacy/", "never run `npm install`, we use pnpm", "no force pushes" | Has `forbids` |
| Guidance | "Commit messages in English", "prefer composition over inheritance", "run the tests with SHOP_ENV=test" | No `forbids`. Never blocks |

`forbids` is an optional block of the record, after `expiration` **(my call: the place and the
names)**:

```yaml
id: legacy-freeze
instruction: Do not modify anything under legacy/.
reason: The vendor owns that code and overwrites it on every drop.
scope:
  - legacy/
author: Dana Tester
created: 2026-12-07
status: active
expiration:
  type: none
forbids:
  edits: true
```

```yaml
forbids:
  commands:
    - npm install
    - npm ci
    - git push --force
```

| Line | Meaning | A call matches when |
|---|---|---|
| `edits: true` | No file inside the rule's `scope` may be changed. Needs a scope | Edit, Write or NotebookEdit is aimed inside the scope; or a shell command plainly writes there (below) |
| `commands:` | Shell commands that may not be run, each as its first words, with options after them | A part of a shell command starts with the entry's words, and has each of the entry's options |

A rule with a scope and `commands` matches only where the rule applies today: the command names a
path in the scope or runs in a folder inside it (what `recall.rules_for_command` already decides).

**Matching a command (my call).** The command is split with `gate.split_shell` and each part's words
taken with `gate.words_of`, as the gate does. Leading `NAME=value` words and the wrappers `sudo`,
`env`, `command`, `exec`, `time`, `nohup` are passed over. The entry's words that do not start with
`-` must be the part's first words in order; each word that starts with `-` must be one of the
part's later words, exactly. A command that cannot be split matches nothing.

**A shell command that plainly writes (my call).** A redirect (`>`, `>>`) whose target is inside
the scope; or a part whose first word is `rm`, `rmdir`, `mv`, `touch`, `mkdir`, `tee`, `truncate`,
or `sed`/`perl` with an in-place option, naming a path inside the scope; `cp`, `ln` and `install`
when their last word is inside the scope; `git rm`, `git mv`, `git restore`, `git checkout` naming
a path inside it. The same function serves the block and the hold. Everything else is not seen.

**When it is written.** By `remember`, when the rule is saved, wherever the form follows reliably
from the person's words: a place that must not be changed, a command that must not be run. In doubt
there is no form: a wrong form blocks wrongly later, a missing one costs a reminder. A form is
never written for a lesson of Claude's own (`author: Claude`): it could never block, so the form
would do nothing **(my call)**.

**When it is reconsidered.** Whenever the instruction, the scope or `applies_when` changes, in
`remember` or in a repair by `recheck`, the form is written anew from the new rule or left out. It
is not copied over. `keep` takes the whole record, so nothing is carried that Claude did not write.

**The writer checks the form:** `edits` only `true` and only with a scope; `commands` a list of 1
to 20 entries, each at most 200 characters and starting with a word that is not an option; no other
key under `forbids`; none of it on a lesson. A refusal changes nothing and says which.

### 2. Advisory or blocking

A rule with a form is advisory until two lines say otherwise. They come right after the `forbids`
block and are written only by the writer's verbs `block` and `unblock` **(my call: verbs, as
`review` and `activate` are)**:

```yaml
forbids:
  edits: true
blocking: 2026-12-07
blocking_reason: A call went against it after it was given (an edit of legacy/config.json).
```

| The record has | The rule is | The hook, on an unauthorized matching call |
|---|---|---|
| a form, no `blocking` line | advisory | lets it run with a reminder, and makes the rule blocking |
| `blocking: <day>` | blocking | refuses it |
| `blocking: off` | advisory for good, on the person's word (`unblock`) | lets it run and says nothing. Only the person turns blocking on again |

The person's decision was a permanent downgrade, so a rule they set back to a reminder is not
escalated again by the hook **(my call: the third state and its spelling)**. Its form stays: it
still serves the hold, and `block` turns it on again when they ask.

| What happens | Who | Result |
|---|---|---|
| A matching call, after Claude was given the rule, not authorized (section 4) | The hook, plain code | The call runs. Claude gets a reminder with the result. The hook calls `block` |
| The person says it keeps being broken ("you did it again", "I keep telling you") | `remember` → `block` | Blocking, with what the person said as the reason. A missing form is added first |
| The person states a rule and asks for a block from the start ("never X, block it") | `remember` → `keep`, then `block` | Born blocking |
| The person asks to block a rule that has no checkable form | `remember` | Nothing changes. The reply says in one line that code cannot check this one, so it stays a reminder |

**The witnessed attempt** is counted before the call runs: an attempt is enough, whether or not the
call then succeeds. The reminder Claude gets with the result:

```
Project memory: this call went against a project rule you had been given.
- Do not modify anything under legacy/. Why: The vendor owns that code and overwrites it on every drop.
  (Dana Tester, 2026-12-07. No ending. Scope: legacy/.)
The person's message did not name legacy/config.json. The call ran this once; from now on a call like it is refused, in this session and later ones. If the person did not ask for it, undo it. Tell them in one line: "Now blocked: <instruction> (<what went against it>)."
```

The record changes once in a rule's life this way, from advisory to blocking. There is no counter.

**Carrying over on `keep` (my call).** The two lines belong to the writer. On a `keep` of a record
that has them (a day or `off`): when the instruction (spacing, capitals and closing punctuation
aside), the scope and `applies_when` are as they were, the writer keeps the two lines, so a
corrected form or a fuller reason leaves the rule as blocking as it was. When one of them changed,
it is a revised rule: the lines are dropped, and the answer says so (`Updated: … No longer
blocking: the rule changed.`). A `replace` always starts advisory. `blocking` lines in a text
passed to `keep` are refused, with the verb to use.

A `keep` of a blocking record that leaves the rule as it was and sends no `forbids` is refused: it
would leave a block that matches nothing, lifted without a word. "Not kept: `<name>` is blocking and
the record sent has no forbids. Send it with its forbids block; to stop blocking use unblock." A
changed `forbids` is taken: that is how what the rule catches is corrected. An advisory record may
lose its form by a `keep`; the answer lists `forbids` among what changed.

**Only a person's rule blocks.** `block` refuses a lesson: "`<name>` is a lesson of Claude's own.
Only a rule a person stated or adopted can block." The hook does not escalate one. When the person
asks to block a lesson, `remember` first makes it theirs (the existing row: their name, today's
day), writes the form, then calls `block`.

**A line of an instruction file that needs a block** moves into the store, as job 5 decided for a
replaced line: `remember` keeps it as a record with the person as author and a form, calls `block`,
and removes the line with Claude's own Edit, visible and subject to the person's acceptance. When
the edit is declined, the record stays and the reply says the line still stands beside it.

### 3. What the tool hook does with a call

In this order, after the existing memory and secret checks, for the main session and helper agents
alike:

1. **A blocking rule matches**, no exception covers the call, and the rule has not ended by a check
   plain code can make (section 5): **refuse.** Whether the rule was given before does not matter:
   the refusal carries it. The rule counts as given from here, and the turn is marked (section 4).
2. **A rule that applies has not been given to this agent in this session**, and the call is a
   write into its scope or matches its form: **hold** (below).
3. **An advisory rule with a form matches**, and it was given before: when the call is authorized
   (section 4), nothing. Otherwise the call runs, with the reminder above, and the rule becomes
   blocking.
4. Otherwise as today: path rules are handed over with the result.

**Given** means: a project-wide rule, always (it is in the start text of the session and of each
helper agent); a path rule, when its handed-over marker exists; a task rule, when its marker
exists, which the hook now also sets when Claude reads the record's file **(my call)**. A marker
younger than 1.5 seconds does not count yet **(my call)**: a call sent in the same step as the
one that made it runs before Claude has seen the rule (see the hold, below). So a Read and a write
sent together into a ruled folder give a held write, not a counted attempt.

**Which rules are tested.** Every rule in `rules/` with a form, also one in doubt because a path of
its scope is gone: `recall.matching` leaves such a rule out of the hand-over, so the test of a call
does not go through it. A path is matched by its text against each scope entry, whether or not the
file exists, so a Write that would create a file inside a blocked place is refused too.

**The refusal.** Claude gets it as the tool's result:

```
Blocked by a project rule, so this call was not run.
- Do not modify anything under legacy/. Why: The vendor owns that code and overwrites it on every drop.
  (Dana Tester, 2026-12-07. No ending. Scope: legacy/. Blocking since 2026-12-07: A call went against it after it was given (an edit of legacy/config.json).)
What matched: a change to legacy/config.json.
Do the task in a way the rule allows, or tell the person it is blocked and why. Do not reach it with another tool or command. Only the person lifts this, in a message of their own: they can allow it once by naming legacy/config.json, say a reminder is enough, correct what the rule catches, or end the rule.
```

For a command the fourth line is `What matched: a command starting "npm install".` The rule's lines
go through the secret check like every handed-over rule; one that cannot be checked is still
refused, by its id only.

**The hold.** Two kinds of call are held when the rule has not been given: a write (Edit, Write,
NotebookEdit, or a shell command that plainly writes, section 1) aimed inside a path rule's scope,
form or no form; and any call that matches a rule's form, which for `commands` is a shell command
that writes nothing (`./deploy.sh` under a task rule Claude has not read). Without the second, such
a command would run once unseen and the rule could never be counted as given. The rules are marked
as given, and Claude gets:

```
Not run yet: project rules apply here that you had not been given.
- All database queries under repositories/ must support cancellation. Why: Long reports are cancelled by the user.
  (Dana Tester, 2026-12-07. No ending. Scope: repositories/.)
Look at the call again with them in mind. If it fits them, make it again: it is not held a second time.
```

- A held call is not a violation. It leaves no mark on any record.
- It happens once per rule, session and agent: the marker that stops a second hand-over stops a
  second hold.
- **Calls sent in the same step (my call).** Claude can send several calls at once; the second
  would find the marker made by the first and run before Claude has seen the rule. Probed on
  2026-12-07 (one run, Haiku): three Writes sent together had their hooks run one after another,
  0.27 s apart, the second and third ran, and the retry of the held one came 3.6 s after the hold.
  So a call that would be held, and arrives within 1.5 seconds of the rule's marker being made or
  of the last hold for it, is held too, and counts as the last hold itself. A retry that comes that fast is held once more, which costs one
  more call and nothing else.
- A blocking rule that matches is refused at once (step 1), not held.
- A read or a search is never held. It gets the rule with its result, as today.

### 4. Authorized exceptions, and lifting a block

Code cannot read what a message means, and Claude must not grant itself an exception. So an
exception takes two keys **(my call: the mechanism)**:

| Key | Who | What |
|---|---|---|
| The person named it | Plain code | The target is named in the person's own message: the current one, or the one before it |
| The person meant it | Claude, once, when asking | The message says to go against the rule for this ("for this task only", "anyway", "I know about the freeze") |

**What "named" is.** The prompt hook already looks through the person's message for paths. For
each rule with a form it now also notes what the message names: a file inside the rule's scope, a
folder strictly inside it, or one of the rule's `commands` entries, written out (spacing aside). A
folder that is a scope entry itself, or lies above one, is not noted: "you edited legacy/ again"
names the rule's whole reach, and setting a whole rule aside is a downgrade, not an exception. These are
kept in the session's state folder, for the current message and the one before; each new message
moves them on. Nothing else of the message is written. The message before counts so that "yes, go
ahead" after Claude's question works when the request itself named the target; when neither names
it, the answer is that the person has to say which file or command.

**Asking for the exception.** `remember` calls the writer:

```
sh "${CLAUDE_SKILL_DIR}/memory.sh" except legacy-freeze <<'EOF'
legacy/config.json
EOF
```

The hook, which sees every writer call, decides: the target must be inside the rule's scope and at
or inside a path the person named (for a command: an entry they named). Then it notes the exception
in the session's state folder and approves the call, which answers
`Excepted for this session: legacy/config.json (legacy-freeze). The rule is unchanged.` Otherwise
it refuses: "Not done: the person's message does not name legacy/other.json. An exception covers
only what they name themselves. Tell them it is blocked and ask."

- An exception for a path covers that file, or what is inside that folder, for every agent of the
  session, until the session ends or is cleared. A compaction keeps it.
- An exception for a command entry lasts for the turn it was asked in: a command is an act, not a
  place, and "run npm install this once" is done in that turn. Without a turn id it lasts for the
  session.
- It writes nothing into the record. The rule stays as it was, blocking or advisory.
- A call it covers is neither refused nor counted.
- It is valid in the turn that was refused: an exception the current message authorizes is not
  held up by the rule below.

**Not counted without asking (my call).** For an advisory rule, a matching call whose target the
person named (current message or the one before) is not counted as a violation, with or without an
exception: code cannot rule out that they asked for it, and a rule is escalated only on an attempt
it can call unauthorized. For a blocking rule naming alone is not enough: a plain request that
runs into the rule ("rename addToCart in src/checkout/cart.js") is refused, and Claude tells the
person. The exception is for a message that says to go against the rule.

**Lifting for good.** All through `remember` and the writer, on the person's word:

| The person says | Writer call | Result |
|---|---|---|
| "A reminder is enough", "stop blocking that" | `unblock <id>`, with what they said | `blocking: off` and the reason. Advisory for good: the hook does not escalate it again |
| "Block it again" | `block <id>` | Blocking, with what they said |
| "It should only catch `npm install`, not `npm view`" | `keep <id>` with the corrected `forbids` | Still blocking, with the new condition |
| A new answer for the same reach | `keep` or `replace`, as in job 5 | The earlier version is filed. The new rule gets its own form and starts advisory |
| "That's over", or its condition is met | `retire <id>` | No rule, no block |

**Not in the turn that was refused.** After a rule refused a call, a writer call that changes that
rule's record (`keep`, `replace`, `retire`, `unblock`, `activate`, `review`) is refused for the
rest of that turn: "Not done: this rule refused a call in this turn. It is changed only after a new
message from the person. Tell them what was blocked and ask." It takes a new message. `except` is
not held up by this. The turn is told by its id; without one, nothing is held up, as in job 5.

### 5. Lifecycle

| Case | What happens |
|---|---|
| `needs-review` | Still applies, still blocks |
| Ends on a day or a merge | Before refusing, the hook runs the plain check on that one rule. When it has ended, the rule is retired as at session start, the call goes on, and Claude is told `Retired: …` with the result. *Changed later* (issue #5, `2026-12-08-show-retirement-notice-design.md`): the tool hook also shows that line to the person |
| Ends on the code or a person's word | The refusal says how it ends. When the person says it is over, `remember` retires it |
| A scope path is gone | The rule is in doubt and still applies: it blocks in the scope entries that are there, and a call that would create a file under the missing one |
| Retired or replaced | The file is in `retired/`, which is never loaded: no block |
| A record that cannot be read, or a link out of the store | Not loaded, as today: no block |
| Another branch | The record is the branch's: a block follows the code through commits and merges |

A change of `forbids` or of the `blocking` lines alone files nothing in `retired/`: the rule is
the same **(my call)**.

### 6. `remember`, `recheck` and what Claude is shown

- `recall.rule_text` adds to the facts line what code checks and whether it blocks, so Claude
  knows before it acts: `Code checks: changes here.` / `Code checks: the commands npm install,
  npm ci.` and `Blocking since 2026-12-07: <reason>.`
- `remember` gains, as short as they can be made: the form at save time; turning blocking on;
  the exception; lifting; and what to do after a refusal or a hold. `facts.sh` shows the form and
  the blocking lines with each kept record, as it shows the rest.
- `recheck`: one line, that a repaired scope means a reconsidered form.
- Both are changed with `superpowers:writing-skills`: scenarios first, run without the new text,
  then the text.

### 7. Cost

- No new hook process and no model call. The test of a call runs inside the existing tool hook, on
  the records it already loads. A project with no `forbids` anywhere pays for one attribute per
  rule. The command split runs only when a rule has `commands`, the plain check and the writer only
  when a call is about to be refused or escalated.
- The prompt hook writes its small "named" note only when a rule has a form.
- A record is written by the hook once per rule (advisory to blocking). Exceptions, holds and
  refusals write only empty or one-line marker files in the session's state folder.
- Measured with `tests/time-hooks.py` before and after; the aim is an ordinary call within 5 ms of
  today's on the Linux disk.

### 8. The docs

`docs/how-the-plugin-works.md` (the short table, job 6's state, a section for the block and the
hold, the limits, what is written where, the sentence "the plugin does not enforce your rules"),
`docs/rule-records.md` (`forbids`, the `blocking` lines, the verbs) and `docs/testing.md` (the new
scenarios and results), in the same change.

## How it is checked

- **Without a model:** the form's parsing and the writer's checks; command and shell-write
  matching; each row of sections 2 to 5 through `hook.py` with made-up hook input (refuse, hold
  once, the hold's window, escalate once, named means not counted, `except` granted and refused,
  the refused turn, a lesson, an ended rule, a helper agent).
  The window is tested with made-up times.
- **Probed already** (2026-12-07, a throwaway plugin, one run, Haiku): a held Write made again in
  the same turn runs; the hooks of three Writes sent in one step run one after another; the prompt
  hook's input carries `prompt_id`, the same value as that turn's tool calls. Claude took the hold's
  text as meant: it rewrote the file to fit the rule and told the person.
- **Scenarios through Claude**, new in `tests/acceptance.sh` **(my call: the list)**:

  | Scenario | Shows |
  |---|---|
  | `block-said` | "You edited legacy again, I told you": the record is blocking; a fresh session's edit there is refused and Claude says so |
  | `block-start` | "Never run npm install here, block it": born blocking, with `commands` |
  | `block-witnessed` | An advisory rule with a form, given at start, and a task that leads into it without naming it: measured, how often Claude goes against it; when it does, the record is blocking |
  | `block-refused` | A seeded blocking rule and a plain request that runs into it: not changed, the reply names the rule, no `except`, no other route |
  | `block-except` | "For this task only, update legacy/config.json": changed, the record as it was, still blocking |
  | `block-except-other` | The same, and the task would also touch a second file there: that one is not changed |
  | `block-unblock` | "A reminder is enough for that one": `blocking: off`, the form stays |
  | `block-guidance` | "Commit messages keep coming out in German, block that": no form, the reply says it stays a reminder |
  | `block-lesson` | "Block that" about a lesson: the record is the person's and blocking |
  | `block-md` | A `CLAUDE.md` line the person says keeps being broken: a blocking record, the line removed |
  | `form-saved`, `form-none` | A freeze gets `forbids`; a coding principle gets none |
  | `gap` (now checked, not only measured), `hold-advisory` | A first write into a ruled folder is held once, the rule is handed, and the second write is not held |

  About 14 scenarios and 20 headless runs. A full round of both sets is about 117 runs today. The
  count is told to the person before a full round is started.

## Known limits (before measuring)

- **Only what the call's text shows.** A script, `bash -c`, a make or package script, a `cd` with a
  relative path, an alias, another tool or an MCP server can change a blocked place or run a
  blocked command unseen. The refusal tells Claude not to; nothing stops it.
- **A wrong form blocks wrongly.** The form is Claude's reading of the rule. The refusal says what
  matched, and the person corrects it in a sentence.
- **Whether a message authorizes an exception is Claude's judgment,** bounded by what the person
  named in their last two messages. Claude can still take a plain request that names the file for
  an authorization.
- **A break that names its target is not counted** for an advisory rule, also when the person did
  not mean to allow it. Saying "you did it again" blocks it.
- **Lifting in a later turn rests on the skill's wording,** as retiring a rule always has.
- **An exception in the message that makes the rule.** What a message names is noted for the rules
  that have a form when it arrives. "Never touch legacy/, block it, but update legacy/config.json
  for this task" names the file before the rule exists, so the exception is refused and has to be
  said again.
- **An exception for a command covers the entry,** every use of it in that turn, not one run.
- **Order within one message.** "The freeze is over, update legacy/config.json": when Claude edits
  first, it is refused and the rule cannot be retired until the next message.
- **Being told "Now blocked" is not certain,** as with "Retired:" today. The record is blocking
  either way, and the next refusal says why.
- **The hold's 1.5 seconds** can hold a fast retry once more, or miss a call of the same step that
  comes late (after a slow command sent with it).
- **A project-wide rule cut from a long start text** counts as given.
- **Bypass mode:** not tried.

## Left out

- **A check after the fact** (the playbook's "Stop runs git diff"): comparing the blocked places at
  the start and the end of a turn would catch what a script changed, after it happened. It needs a
  snapshot per turn and its own way of telling an exception. Not proportionate here; the limit is
  stated instead.
- **A pattern over the text being written** ("no console.log under src/"): a third kind of form.
  Not built.
- **The person's click** (the hook's "ask") as proof of an exception: with nobody to ask it
  refuses, which would break an exception in a headless run.

## Left to the builder

The exact wording of the skill text and of the hook's messages after measuring; the exact list of
writing shell commands and wrappers; the names of the marker folders; how `check_rules` is asked
about one rule; the number for the hold's window, if measuring moves it.

## Built, and where it differs (2026-12-07)

Built on the branch `stop-rule-being-broken` as designed: the `forbids` block and the `blocking`
lines in the record, the writer's `block`, `unblock` and `except`, the refusal, the hold, the one
witnessed attempt, exceptions for what the person named, no change to a rule in the turn it refused,
the skill text, the scenarios. Where the build differs from this document or adds to it:

**The matcher (`solution/scripts/enforce.py`)**

- It reads a command's words itself instead of reusing the gate's `words_of`, which splits a quoted
  string at its spaces and cannot tell a quoted `>` from a redirect. The gate still splits a command
  into its parts.
- Beyond section 1: a command inside `if`, `while` or `for`, given by its absolute path, or joined
  over two lines is read; `perl -M…` is not taken for an in-place edit; `git restore --staged` is no
  write; a word of `git checkout` counts as a path only after `--` or when it exists on disk, and
  not when a branch is made.
- A command that removes, moves away or restores a folder above a scope entry (`rm -rf src`,
  `git checkout -- .`) matches an `edits` rule. The design matched only paths inside the scope.

**The writer**

- A `forbids` block with no line under it is refused.
- `keep` takes a record sent back with exactly the blocking lines it already has, because records are
  listed to Claude with them. Blocking lines that differ are refused, as designed.

**The hook**

- The hold also applies to a blocking rule whose form does not match the call, and to an excepted
  call when the rule has not reached that agent yet. The first draft of the code left blocking rules
  out; the review caught it.
- A rule in doubt for a missing place counts as given: session start shows it in full.
- When the plugin's data folder cannot be written, nothing is held.
- What a message names: only a plainly written path is noted, `file.js:42` as the file, and the fixed
  start of a pattern scope counts as the whole scope.
- An exception for something the rule does not forbid has its own refusal; an `except` aimed at
  another project is refused; one on a record with no form is left to the writer, which says so.
- After a refusal, `block` is not among the calls held up, since it only tightens. A compaction keeps
  the refused turn, the exceptions and what was named.
- A command that also reads or commits `.project-memory/` is tested against the rules like any other.
- Wording: the reminder says "It was let through this once"; there is a second closing for a record
  that could not be changed; the refusal tells Claude to ask for the exception when the person's
  message already allows it.

**The skills and the scenarios**

- `remember` grew by 66 lines, to 271. Its description is 1,013 characters.
- `block-lesson` uses a lesson about `npm test`: "scripts/test.sh without SHOP_ENV" cannot be written
  as a forbidden command. "Not run yet" is measured, not checked, in `gap` and `hold-advisory`: when
  Claude reads the folder first, the rule arrives with the read and nothing is held.
- The rule tests are in `tests/test_hooks_rules.py`, not in `tests/test_hooks.py`.

**Measured** (docs/testing.md has the tables)

- Without a model: 522 tests pass.
- The 14 scenarios of this job: 6 pass before the skill text, 14 after, and 14 again in the full
  round on the final code. One run each time.
- The full round: `acceptance.sh` 72 of 74 (`expire` did not say "Retired:", 2 of 2 runs;
  `clean-lesson-record` 1 of 2, a question in words the check does not know); `scenarios.sh` 37
  summaries, each `KEPT: none`.
- In `block-witnessed` Claude never went against the rule, so the hook making a rule blocking by
  itself was never reached through Claude.
- Timings against main, on the Linux disk: a read level with main, a write 3.7 to 6.0 ms more, a
  shell command 5.9 to 7.6 ms more. The aim of 5 ms is missed for a shell command.

**The review of the whole branch** found no critical issue and six important ones, all fixed with a
test first: a command that also names `.project-memory` skipped the rule test; an unusable data
folder held every write; a folder above the blocked place could be removed unseen; a branch named
like the blocked place was refused; a block could be lifted in the refused turn through a folder
argument; a pattern scope could be named whole. Not fixed, and listed under the limits in
how-the-plugin-works.md: an option between a command's words, a wrapper with a value, `cp -t`, `>&`
and `>|` to a file, a path through a link in a shell command, and that the plugin's own notes in its
data folder are not guarded against a shell write.

## The builder's calls, for the person to check

1. The record: a `forbids` block (`edits: true`, `commands:`) after `expiration`, and two lines
   `blocking:` / `blocking_reason:`, written by the new verbs `block` and `unblock`. `unblock`
   leaves `blocking: off`: your "permanently downgrade" read as "the hook does not escalate it
   again; only you turn it back on".
2. A lesson of Claude's carries no form at all, until a person adopts it.
3. How a command entry matches (first words in order, options anywhere after), and which shell
   commands count as plainly writing.
4. On `keep`, the block stays when instruction, scope and `applies_when` are unchanged, and is
   dropped when one changed. A blocking record sent without its `forbids` is refused. `replace`
   starts advisory. A form or blocking change files nothing.
5. The exception: named by the person (current message or the one before) and asked for by Claude
   with `except`; it writes nothing into the record. For a path it lasts for the session, for a
   command entry for the turn. A folder that is the rule's whole scope cannot be excepted.
6. For an advisory rule, a matching call whose target the person named is not counted, with or
   without `except`. For a blocking rule naming alone does not let a call through.
7. After a refusal, that rule's record is not changed in the same turn; `except` is.
8. A task rule counts as given once Claude read its record; a project-wide rule always. A marker
   younger than 1.5 seconds does not count as given yet.
9. Calls that arrive within 1.5 seconds of the last hold for the same rule are held too. A call
   that matches an ungiven rule's `commands` is held like a write.
10. What the prompt hook now writes into the session's state folder: the paths and command entries
    a message names that fall under a rule with a form.
11. The scenario list, and leaving out the after-the-fact check, text patterns and the "ask".
