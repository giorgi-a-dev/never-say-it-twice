# Show the retirement notice by plain code: design

Issue #5. Decided with the person on 2026-12-08. A small change, so this is the short design.

Lines marked **(my call)** were settled by the builder of this design, not by the person; they are
listed again at the end.

## Intent

When a rule has ended (its date passed, its branch merged), plain code retires it and moves its
record from `.project-memory/rules/` to `.project-memory/retired/`. That changes a file in the
person's folder without being asked, so the person should hear about it.

Today only Claude tells them: the session-start text asks Claude to open its reply with
`Retired: …`. It did so in 2 of 3 measured runs, and in neither of the two `expire` runs of the
last full round. Telling needs no judgment, so it belongs in plain code.

## Goals, non-goals, anti-goals

**Goals**

- The person is shown one line per retired rule by the plugin's hooks, whatever Claude replies.
- The same on every kind of session start: new, resumed, cleared, compacted.
- Shown once. A session where nothing was retired shows nothing.
- Claude still knows which rules ended, as today.

**Non-goals**

- The retirement itself: when it happens, what it writes, where the record goes. Unchanged.
- The notices "records were cleaned" and "Now blocked". They rest on Claude in the same way and
  stay as they are.
- A retirement Claude makes itself through the writer (`recheck`, "that's over"): Claude is in
  that conversation and answers with its own line.

**Anti-goals**

- A model call, or a turn Claude is made to take, to deliver the notice.
- The same retirement told twice (once by the plugin, once by Claude).
- Rule text copied into the plugin's data folder.

## Constraints: what the platform does

Probed on 2026-12-08 with a throwaway plugin, headless and in a real terminal (CLI 2.1.339, one run
per case). A hook's JSON answer may carry `systemMessage`. Claude Code shows it to the person as
`<hook name> says: <text>`; the model does not get it. It can sit beside `additionalContext` and
beside a refusal in the same answer.

| Hook | In the terminal | Headless, `--output-format stream-json` |
|---|---|---|
| Session start: new session | shown, before the first prompt | no line of its own; only inside the raw hook output |
| Session start: compaction | shown | not probed |
| Session start: resume | **not shown** | no line of its own |
| Session start: `/clear` | **not shown live** (only when that transcript is replayed later) | not probed |
| The person's message (`UserPromptSubmit`) | shown, under the message | an `informational` line |
| A tool call of the main session (`PreToolUse`) | shown, under the tool line | an `informational` line |
| A tool call of a helper agent | not probed | **no** `informational` line |

- Headless with plain text output or `--output-format json`, no `systemMessage` appears anywhere.
- `/clear` starts a new `session_id`. Resume and compaction keep it.
- From the docs only: the message shares the 10,000-character cap of hook output.

## Approaches

- **A. The message from the session-start hook itself** (what the issue proposed). The smallest
  change. Silent on resume and after `/clear`, and a headless run shows only that the hook wrote
  it, not that it was delivered.
- **B. Hold it, and show it at the person's next message.** Session start notes what was retired;
  the prompt hook shows it. The same on every kind of start, and a headless run has a delivery
  line. Costs a small note in the session's state, and the notice comes under the first message
  instead of above it.
- **C. Both:** A where the terminal shows it, B for the rest. Earliest notice, but two paths, and a
  hook cannot know whether its message was displayed.

**The person picked B:** "Consistency across session types is more important than displaying the
notification immediately at startup."

## The design

**1. Retiring is unchanged and immediate.** Only the telling is deferred.

**2. Session start notes what it retired.** For each rule the check retired, the hook leaves one
empty marker file in the session's state folder (the one that already holds what was handed over),
named for the record's file in `retired/`. Names only, never rule text. One marker per record, so a
second start before the next message adds to the first and overwrites nothing. A compaction keeps
the markers, as it keeps the exceptions.

**3. Claude is told as before, and not asked to announce.** The line `- Retired <id>
(<instruction>): <why>` stays in the session-start text and in the resume text. The line that asked
Claude to begin its reply with the notice is replaced by the person's wording:

> Retirement notifications are handled by the plugin. Do not announce them separately.

**4. The prompt hook shows the notice.** When markers are there, it builds one line per record
from the record in `retired/`, in today's form, puts them in `systemMessage`, and removes the
markers. What Claude is handed with the prompt is unchanged and goes beside it as
`additionalContext`. With no marker the hook prints exactly what it prints today.

```
❯ Add a comment at the top of src/payments/legacy_api.js
  ⎿  UserPromptSubmit says: Retired: Do not modify anything in src/payments. (The date 2026-11-30 was reached.)
```

The label before the line is Claude Code's, not ours.

**5. Secret protection as for any rule shown.** Each record is checked the way a handed-over rule
is (the store's own check of that file, with the known values near), and the finished message goes
through the guard's last net. A record that cannot be read or checked is named by its file only:
`Retired: <file> (see .project-memory/retired/)`. **(my call)**

**6. A retirement at a tool call is shown at once.** When a blocking rule turns out to have ended
at a tool call, the tool hook's answer carries the same line as `systemMessage`, beside what it
answers today (the call goes on, or is held for another rule). Claude's line gets the sentence of
point 3. No marker is left, so the prompt hook does not show it again.

**7. From a helper agent's tool call, a marker instead.** The probe found no delivery line for a
helper's hook, so that retirement is noted as in point 2 and shown at the person's next message.
**(my call)**

**8. Shown at most once.** The markers are removed as the message is built, before it is printed.
A hook that died in between would lose the notice rather than repeat it. **(my call)**

**9. Under the size cap.** The message is shortened as the other texts are: as many lines as fit,
then a line saying how many more are in `.project-memory/retired/`.

## How it is checked

- **Unit tests** drive the hooks with their JSON input: a start that retires leaves a marker and
  the new sentence; the next prompt answers with the line and the marker is gone; the prompt after
  that answers as before; resume and two starts in a row; a compaction keeps the marker; a record
  with a planted value is not shown with it; the tool-call path from the main session and from a
  helper; nothing retired gives today's output unchanged.
- **The rig** gets a check `shown:<regex>` (and `not-shown:`) that looks at the `informational`
  lines of the last session. `expire` uses it in place of `said:`, and measures (without failing)
  whether Claude's reply announces the retirement as well.
- **Done when,** from the issue: `expire` shows the notice in 5 of 5 runs; a run where nothing was
  retired has no such line; the docs say where the notice comes from; and what was measured about
  Claude repeating it is written down.

A unit test proves the hook wrote the message. The rig's `informational` line proves Claude Code
passed it on in a headless stream. That the terminal draws it was seen by hand in the probe, once
per case, and is not checked by any test.

## Known limits

- **Headless with plain text or JSON output shows no notice.** The hook writes it and Claude Code
  drops it. The record in `retired/` and `git status` still show the change.
- **It waits for a message.** A session that is closed, or cleared, before the person sends one
  shows nothing: `/clear` starts a new session, and the markers of the old one are not carried
  over.
- **A retirement in a helper agent's tool call** is shown at the next message, not at once.
- **Claude may still mention a retirement** in its own words. It is asked not to announce it;
  whether it does is measured, not prevented.
- **The terminal display was probed once per case** on one CLI version.

## The docs

In the same change: `docs/how-the-plugin-works.md` (the session-start text, the resume table, the
blocking section, the limits), `docs/testing.md` (the new check and the runs), the root `README.md`
(its line about who tells, the diagram, the limit), and a "changed later" note at call 4 and the
known limit in `2026-12-05-bring-rules-back-design.md`.

## Left to the builder

- The marker folder's name, and how the record's place in `retired/` reaches the hook (the check
  already reports it as `now in:`; the "already marked retired, only moved" case does not yet).
- Where the code sits between `hook.py` and `recall.py`.
- How `expect.py` reads a hook answer that holds only a `systemMessage`, so `handed:` checks do not
  count it as handed to Claude.

## Built, and where it differs (2026-12-08)

Built as designed, by the plan `docs/superpowers/plans/2026-12-08-show-retirement-notice.md`.

- **Where the code is.** `recall.py` has Claude's sentence (`ANNOUNCED`), the line's form and the
  shortening (`notice_text`). `check_rules.py` gives each outcome the place of a record it retired
  (`Outcome.place`), also for a record that was already marked retired and only moved.
  `hook.py` has the markers (`note_retired`, `pending_notice`), the message (`notice_for`) and
  `with_message`, which adds it to whatever a hook answers.
- **The markers** are in `<state>/<session>/retired/`, named for the record's file in `retired/`.
- **A hold or a refusal by another rule carries the message too.** One call can retire one rule
  and be refused or held because of another; the person is shown the retirement on that answer.
- **A retired record without a `retired_reason` line** is shown with "no reason written".
- **When the state folder cannot be written, Claude is asked again** (decided while building,
  changed after the review of the branch). No marker can be made, so the hooks cannot show a
  retirement from session start. Showing it from the session-start hook instead would be the
  second path the person decided against. At first Claude was still told not to announce it, and
  nobody told the person; now the session-start text carries the earlier request to Claude
  ("Begin your first reply with …") in that one case. It is a limit in
  `docs/how-the-plugin-works.md`.
- **Left as limits after the review:** a record file with an unusual name is shown by a changed
  name and without its instruction; a helper agent's retirement in another copy of the project
  is looked up in the wrong store. Both are in `docs/how-the-plugin-works.md`.
- **The rig:** `shown:` and `not-shown:` in `tests/expect.py`; a hook's `systemMessage` no longer
  counts as handed to Claude; `tests/show-run.py` prints it as a `SHOWN:` line.

**Measured** (details in `docs/testing.md`, "Results: showing the retirement notice"):

- `expire`: 5 of 5 runs have the plugin's line. Claude's reply mentioned the retirement in 0 of 5.
- `recall-wide`, where nothing is retired: no such line.
- By hand, in a terminal, with the real plugin: the line stood under the first message of a new
  session, and under the next message of a resumed session after a second rule had ended. It was
  not shown a second time.
- 543 tests without a model pass.

Against the issue's "Done when": the notice reaches the person in 5 of 5 without Claude's reply;
Claude did not repeat it (measured, not prevented); a run with nothing retired shows no message;
the docs say where the notice comes from.

## The builder's calls, for the person to check

1. A record that cannot be read or checked is named by its file only (point 5).
2. A retirement in a helper agent's tool call is held for the next message (point 7).
3. Markers are removed before the message is printed: at most once, not at least once (point 8).
4. `expire` measures, and does not fail on, Claude also mentioning the retirement.
5. A session cleared or closed before any message shows no notice; this is written down as a
   limit, not built around.
