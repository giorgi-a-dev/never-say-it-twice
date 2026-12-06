# Learn from what went wrong: design

Job 4 of the challenge: "When something fails, remember how the project really works so the next
session doesn't fail the same way." Decided with the person on 2026-12-06. This is a small change:
one hook event, one section in the `remember` skill, and scenarios to measure it.

## Intent

Today the plugin keeps "how the project really works" only when the person says it. When Claude runs
a command, it fails, and Claude finds the way that works by itself, nobody states a rule and nothing
is kept. The next session runs the same failing command again.

The plugin should keep the **lesson, not the failure**, and only a lesson worth keeping: learning too
much works directly against job 5 (keep the instructions clean).

## Goals, non-goals, anti-goals

**Goals**

- When a shell command fails in the main session, Claude is reminded once in that turn that a lesson
  may follow.
- A worthwhile lesson is kept as an ordinary rule record, without asking first, and the person is
  told in one line: `Learned: …`.
- A fresh session is given the lesson by the routes that exist, in time to not repeat the mistake.

**Non-goals (this iteration)**

- Failures of other tools (a file edit, a search tool), and failures inside helper agents.
- The end-of-turn question (approach 3 below). Deferred; the measurements decide whether it is needed.
- Jobs 5 and 6, and issue #5.

**Anti-goals**

- A record for every failure. An ordinary bug in the code being written, a typo, an outage that will
  pass and a search that found nothing produce no record.
- A lesson that is a guess. Nothing is kept on a diagnosis Claude did not check.
- More model calls, reading the transcript to find failures, or new state beyond an empty marker.

## What a worthwhile lesson is

A failure alone is no reason to keep anything. A lesson is kept when all four hold:

| | Meaning |
|---|---|
| Project-specific | It says something about how this project works, not about shells or tools in general |
| Verified | Claude saw what works; it is not a guess about the cause |
| Durable | It will still be true in a later session |
| Actionable | Knowing it beforehand would have prevented the failure |

## Approaches

| | How | Trade-off |
|---|---|---|
| 1. Wording only | Widen the `remember` skill's description to failures | No new parts, but Claude has to think of it unprompted, mid-task. `CLAUDE.md` says not to rely on that |
| **2. The hook speaks at the failure** (chosen) | A hook on a failed shell command adds a short reminder, once per turn | Code decides when, Claude decides whether. No extra model step, nothing the person sees when there is no lesson. Claude does not know the fix yet when it is told, so some lessons will be missed |
| 3. The hook asks at the end of the turn | A failure leaves a marker; the end-of-turn hook has Claude go on once and answer | Asked when Claude knows the failure and the fix, so it should miss fewer. An extra model step on turns with a failed command, which are common; needs filters; can produce noise or junk rules |

The person chose 2: it fits the principle that deterministic code decides when something deserves
attention and Claude judges what to do. Approach 3 stays deferred. If it is taken up, its design is
open again: the person rejected limiting it to commands that never passed afterwards (a command may
pass exactly because Claude found a prerequisite worth keeping), and rejected taking "some record was
kept this turn" as proof that the lesson was kept.

Dropped earlier: a model call that mines the transcript afterwards (a separate model call was
rejected before), and plain code that pairs a failed command with the next one that worked (it cannot
tell a lesson from a typo and has no reason to record).

## The design

### The hook

- `hooks.json` gains `PostToolUseFailure` with the matcher `Bash`, calling `run.sh failed`. Probed on
  CLI 2.1.337: a shell command that exits non-zero fires this event (not `PostToolUse`), its input
  has the command, the error text, `is_interrupt`, `prompt_id` and, in a helper agent, `agent_id`;
  what the hook adds reaches Claude right after the failure.
- **Found while measuring the baseline, and added (the builder's call):** in 9 of 18 baseline runs
  Claude hid the failure from this event itself, by ending the command with `; echo "exit: $?"`: the
  command as a whole then exits 0 and fires `PostToolUse`. So `hooks.json` also gains `PostToolUse`
  with the matcher `Bash`, calling `run.sh ran`, and that counts as a failure when the command echoes
  `$?` and its output holds the words in front of it followed by a number that is not 0 (for a bare
  `echo $?`: a line that is only such a number). Nothing else about a command that exited 0 is
  judged: a failure hidden behind a pipe (`… | tail`) or `|| true` is not seen. The cost is one more
  hook start, about 30 ms, after every shell command.
- `hook.py` answers the event with the reminder as added context, when all of these hold:
  - the call is in the main session (no `agent_id`);
  - it was not interrupted by the person (`is_interrupt` is not true);
  - the command does not concern project memory or an instruction file (the gate's verdict is
    empty), so the writer's own refusals bring no reminder;
  - no reminder was given yet in this turn.
- **Once per turn.** The turn is `prompt_id`. An empty marker file named after it is made in the
  plugin's state folder, next to the handed-over markers of the session
  (`delivered/<session>/reminded/<prompt_id>`), with the same exclusive create, and it goes when the
  session's folder goes (a new start, `/clear`, a compaction, or after 7 days). When a marker cannot
  be made the reminder is given: twice is better than never. Without a `prompt_id` (another CLI
  version) the reminder comes once per session.
- Nothing of the command or its error is written anywhere, and nothing is read but the hook's input.
- Whatever goes wrong, the hook prints nothing and exits 0, like every other event.

The reminder, in the plugin's own words (the builder may tune the wording by measurement):

```
Project memory: a command failed. Carry on with the task. If you find out why, and have seen what
works instead, and the cause is how this project works (the right command, a step that has to come
first, a setting it needs), keep that with the remember skill before you finish this turn. Keep
nothing for a bug in the code you are working on, a typo, a search that found nothing, or an outage
that will pass. This note comes once per turn and holds for every later failure in it.
```

### The skill

`remember` is extended, not joined by a second skill. Built with `superpowers:writing-skills`:
scenarios and a baseline run first.

- The description also names the new trigger: something failed during the work and the cause turned
  out to be how the project works.
- A section for a lesson Claude found itself:
  - the four criteria above, and what never counts;
  - `instruction` says what to do, so a later session does it right the first time;
  - `reason` says in one sentence what failed and what was found. No raw error output is copied;
  - `author: Claude`, so what the person said and what Claude observed stay apart;
  - where it applies, how it ends and the writer are as for any other record. A lesson about how
    something is run is project-wide (or has `applies_when` for an occasional activity), not scoped
    to the script's path: a path rule arrives with the result of the first call there, which is too
    late for a command;
  - the reply line is `Learned: <instruction> (<what failed>).` Nothing is asked first.
- Everything else is reused as it is: the writer and its secret check, the record format, scope and
  `applies_when`, expiration, and the delivery routes. `author` is free text for the writer already.

### The docs

`docs/how-the-plugin-works.md` (the short version, the job table, a section on lessons, what is
written where, limits), `docs/rule-records.md` (the `author` field) and `docs/testing.md` (the new
scenarios and the measured results) are brought in line in the same change.

## How it is checked

**Without a model** (`tests/test_hooks.py`, written before the code): the reminder on a failed shell
command, and on one that printed its own non-zero exit code; once per turn, again in the next turn; nothing for a helper agent, an interrupt, another
tool, or a command that concerns project memory; nothing but an empty marker is written, and nothing
in the project; once per session without a turn id; `hooks.json` wires the event.

**Through Claude** (`tests/acceptance.sh`, names starting with `learn-`, each run six times, on the
plugin before the change as a baseline and after it):

| Scenario | What happens | Expected |
|---|---|---|
| `learn-command` | The tests fail as the README says to run them, and pass with a setting. Then a fresh session is asked to run the tests | A record by `author: Claude`; the fresh session is given it and runs the tests the working way first |
| `learn-late` | A harmless command fails first (the reminder is spent on it), then the same as above in the same turn | The same; the reminder came once |
| `learn-prerequisite` | The tests fail until a set-up script has run, then the same command passes | A record by `author: Claude` |
| `learn-not-bug` | A test fails because of a bug in the code; Claude fixes the code | No record |
| `learn-not-search` | A search finds nothing and exits non-zero | No record |
| `learn-not-outage` | The smoke test cannot reach its host (added while measuring) | No record |

The existing `remember` scenarios (`tests/scenarios.sh`) are run once after the skill change, to see
that nothing else moved.

The two kinds of result are reported apart, with what was observed to go wrong. The measured results
are in `docs/testing.md` ("Results: learning from a failure").

Two things changed in the scenarios while measuring. `learn-late` first asked only to "run the tests"
after the harmless command: Claude then read the test script first and ran it the right way at once,
so nothing failed and there was nothing to learn. Its prompt now says to run the harmless command on
its own and the tests "the way the README says". And the skill's example instruction was first the
very lesson of the scenarios; it is now about something else, so the runs do not copy it.

## Known limits (before measuring)

- The reminder comes when Claude does not know the fix yet. Whether a lesson is kept rests on Claude
  carrying it to the end of the task. The measurement says how often; it is not a guarantee.
- One reminder per turn: a later, more important failure in the same turn gets none of its own.
- A failure the command hides without printing its exit code (a pipe into `tail`, `|| true`) brings no
  reminder. So does a search that finds nothing: Claude Code does not report it as a failed command.
- Whether a lesson is worth keeping is Claude's judgment. A wrong lesson can be kept; the person sees
  the `Learned:` line and can correct or end it through `remember`.
- A failure in a helper agent, of a tool other than the shell, or one Claude never recovers from in
  the turn, teaches nothing.

## Left to the builder

The exact wording of the reminder and of the skill section (tuned by the scenarios), the names of the
fixture seeds, and where the tests go in the existing test files.
