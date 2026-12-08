# Show the Retirement Notice by Plain Code: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The person is shown `Retired: <instruction> (<why>)` by the plugin's hooks, as a `systemMessage`, instead of Claude being asked to say it.

**Architecture:** Session start leaves one empty marker per retired record in the session's state folder. The prompt hook turns the markers into a `systemMessage`, built from the records in `.project-memory/retired/`, and removes them. A retirement at a tool call of the main session is shown at once by the tool hook; from a helper agent it leaves a marker.

**Tech Stack:** Python 3 standard library only (no f-strings in `solution/`, `%` formatting as the code there does), `sh`, `unittest`. Branch `show-retirement-notice`.

**Spec:** `docs/superpowers/specs/2026-12-08-show-retirement-notice-design.md`

## Global Constraints

- Retiring is unchanged: when, what is written, where the record goes.
- The state folder holds names only, never rule text.
- Claude's sentence, verbatim: `Retirement notifications are handled by the plugin. Do not announce them separately.`
- The notice line, verbatim form: `Retired: <instruction> (<why>)`, where `<why>` is the record's `retired_reason`.
- A record that cannot be read or checked: `Retired: <file name> (see .project-memory/retired/)`.
- With nothing retired, every hook prints byte for byte what it prints today.
- No model call, no Stop block, no new hook event in `hooks.json`.
- A hook never fails: every new step in `hook.py` sits in a `try` that falls back to today's output.
- "Records were cleaned" and "Now blocked" stay as they are.
- Unit tests: `python3 tests/<file>.py`. All nine listed in `docs/testing.md` pass before each commit that touches code they cover.
- Commits use the repository's Git identity and end with the Co-Authored-By line of the session that makes them.

## Review Focus

1. The record a marker names is gone from `retired/` at the next prompt (a branch switch, a checkout): the file-only line is shown, nothing fails, the marker is removed. Test in Task 2.
2. The state folder cannot be used: session start and the prompt print what they print today, no traceback. Test in Task 2.
3. A retired record whose instruction holds a secret-looking value: the value is not in the `systemMessage`. Test in Task 2.
4. A prompt that has both a notice and rules to hand over: one JSON, with the hand-over text unchanged as `additionalContext`. Test in Task 2.
5. Very many retirements at once: the message stays under `recall.CAP` and ends with the "more" line. Test in Task 1.

---

### Task 1: The wording and the place of a retired record

**Files:**
- Modify: `solution/scripts/recall.py` (`changes_text`, new constant and two functions next to it)
- Modify: `solution/skills/recheck/check_rules.py` (`Outcome`, `check_rule`)
- Test: `tests/test_recall.py`, `tests/test_check_rules.py`

**Interfaces:**
- Produces: `recall.ANNOUNCED` (the sentence above); `recall.retired_line(instruction, why) -> str`; `recall.unshown_retired(name) -> str`; `recall.notice_text(lines) -> str`; `Outcome.place` (the retired record's path relative to the project, posix, `""` when nothing was moved).

- [ ] **Step 1: Write the failing tests**

In `tests/test_recall.py`, replace `test_the_person_is_told_exactly_when_a_rule_was_retired` by:

```python
def test_claude_is_not_asked_to_announce_a_retirement(self):
    retired = Outcome("retired", "payments-freeze", "Do not touch payments.", "The date 2026-11-30 was reached.", [])
    flagged = Outcome("flagged", "ui-rule", "UI.", "The branch x cannot be found.", [])
    for resumed in (False, True):
        text = recall.changes_text([retired, flagged], resumed=resumed)
        self.assertIn("Retired payments-freeze (Do not touch payments.): The date 2026-11-30 was reached.", text)
        self.assertEqual(text.count(recall.ANNOUNCED), 1)
        self.assertNotIn("Begin your", text)
        self.assertNotIn("has not been told", text)
        only_marked = recall.changes_text([flagged, Outcome("unchecked", "u", "U.", "", [])], resumed=resumed)
        self.assertNotIn(recall.ANNOUNCED, only_marked)

def test_the_notice_lines(self):
    self.assertEqual(recall.retired_line("Do not touch payments.", "The date 2026-11-30 was reached."),
                     "Retired: Do not touch payments. (The date 2026-11-30 was reached.)")
    self.assertEqual(recall.unshown_retired("old-freeze.yaml"),
                     "Retired: old-freeze.yaml (see .project-memory/retired/)")
    self.assertEqual(recall.notice_text([]), "")
    self.assertEqual(recall.notice_text(["Retired: A (x)", "Retired: B (y)"]), "Retired: A (x)\nRetired: B (y)")

def test_a_long_notice_stays_under_the_cap(self):
    lines = [recall.retired_line("INSTRUCTION %03d " % number + "i" * 200, "Why.") for number in range(150)]
    text = recall.notice_text(lines)
    self.assertLessEqual(len(text), recall.CAP)
    self.assertTrue(text.startswith(lines[0]))
    shown = text.count("Retired: ")
    self.assertTrue(text.endswith("... and %d more in .project-memory/retired/." % (150 - shown)))
```

In `tests/test_check_rules.py`, next to the existing tests of a date that passed and of a record already marked retired, add one test each asserting on the outcome `check_rule` returns: `outcome.place == ".project-memory/retired/<name>.yaml"` after a real retirement, the same after "already marked retired, only moved", `""` with `dry_run=True`, and `""` for a rule that is fine. Add `Outcome("fine", "a", "A.", "", []).place == ""` (five positional arguments still build one).

- [ ] **Step 2: Run them, see them fail**

Run: `python3 tests/test_recall.py; python3 tests/test_check_rules.py`
Expected: the new tests fail (`ANNOUNCED`, `retired_line`, `place` not defined).

- [ ] **Step 3: Implement**

- `check_rules.py`: add the field `place` to `Outcome` with the default `""` (set `Outcome.__new__.__defaults__ = ("",)`, which every Python 3 takes). In `check_rule`, `outcome()` takes the place; both retiring branches pass the moved file's path relative to `root`. The "already marked retired" branch also gets the `  now in:` line the other has.
- `recall.py`: `ANNOUNCED` replaces the two-sentence tell in `changes_text`, the same for `resumed` and not. `notice_text` joins the lines with newlines; over `CAP` it keeps as many leading lines as fit and ends with `... and %d more in .project-memory/retired/.`. Update `changes_text`'s docstring.

- [ ] **Step 4: Run all of both files, see them pass**

Run: `python3 tests/test_recall.py && python3 tests/test_check_rules.py`
Expected: `OK` twice.

- [ ] **Step 5: Commit** (`Recall: Claude is not asked to announce a retirement; the check reports where the record went`)

---

### Task 2: Session start notes it, the prompt hook shows it

**Files:**
- Modify: `solution/hooks/hook.py` (module docstring, new functions near `session_file`, the `session-start` and `prompt` branches of `answer`)
- Test: `tests/test_hooks.py`

**Interfaces:**
- Consumes: `Outcome.place`, `recall.retired_line`, `recall.unshown_retired`, `recall.notice_text` (Task 1).
- Produces, in `hook.py`:
  - `RETIRED = "retired"`: the marker folder, `<state>/<session>/retired/<record file name>`.
  - `note_retired(state, session, names) -> None`: one empty marker per name, through `session_file` and `safe`. Never raises.
  - `notice_for(names, root, cwd, recall) -> str`: the message for those records of `<root>/.project-memory/retired/`. Each file is checked with `memory.checked(path, today, known)` where `known = guard.known_values(root, cwd, walk=False)`; a clean or cleaned record gives `recall.retired_line(instruction, retired_reason)` read with `check_rules.Record`; a missing file, a problem, an empty instruction or any exception gives `recall.unshown_retired(name)`. The joined `recall.notice_text` goes through `guard.clean(text, known=known)[0]`. When `guard` or `memory` cannot be loaded, every line is the file-only one. `""` for no names.
  - `pending_notice(state, session, root, cwd, recall) -> str`: the names of the markers in sorted order, the markers removed, then `notice_for`. `""` without markers. The removal comes before the message is built.
  - `with_message(printed, message) -> str`: `printed` is `""` or a JSON object as text; gives the JSON with `systemMessage` set; `printed` unchanged when `message` is `""`.

- [ ] **Step 1: Write the failing tests** in `HookTest`, after `test_resume_tells_what_ended`:

```python
NOTICE = "Retired: Freeze everything. (The date 2026-11-30 was reached.)"

def prompt(self, shop, text="hello", session="s1", **kwargs):
    return self.call(shop, "prompt", self.s(shop, session, hook_event_name="UserPromptSubmit", prompt=text), **kwargs)

def markers(self, shop, session="s1"):
    folder = shop.tmp / "state" / "delivered" / session / "retired"
    return sorted(path.name for path in folder.iterdir()) if folder.is_dir() else []

def test_a_retirement_is_shown_at_the_next_message_once(self):
    shop = self.shop(DATED, PNPM)
    done = self.start(shop)
    self.assertIn("Retirement notifications are handled by the plugin. Do not announce them separately.", done.stdout)
    self.assertNotIn("systemMessage", done.stdout)
    self.assertEqual(self.markers(shop), ["old-freeze.yaml"])
    self.assertEqual(json.loads(self.prompt(shop).stdout), {"systemMessage": self.NOTICE})
    self.assertEqual(self.markers(shop), [])
    self.assertEqual(self.prompt(shop).stdout, "")

def test_the_state_holds_names_only(self):
    shop = self.shop(DATED)
    self.start(shop)
    for path in files_under(shop.tmp / "state"):
        self.assertEqual(path.read_bytes(), b"", path)

def test_nothing_retired_shows_nothing(self):
    shop = self.shop(PNPM)
    self.start(shop)
    self.assertEqual(self.markers(shop), [])
    self.assertEqual(self.prompt(shop).stdout, "")

def test_a_resume_adds_to_what_is_waiting(self):
    shop = self.shop(DATED)
    self.start(shop)
    shop.keep("second", DATED.replace("old-freeze", "second").replace("Freeze everything.", "Second rule."))
    self.assertNotIn("systemMessage", self.start(shop, "resume").stdout)
    self.assertEqual(self.markers(shop), ["old-freeze.yaml", "second.yaml"])
    message = json.loads(self.prompt(shop).stdout)["systemMessage"]
    self.assertEqual(message.splitlines(), [self.NOTICE, "Retired: Second rule. (The date 2026-11-30 was reached.)"])

def test_a_compaction_keeps_what_is_waiting_and_another_session_does_not_see_it(self):
    shop = self.shop(DATED)
    self.start(shop)
    self.start(shop, "compact")
    self.assertEqual(self.markers(shop), ["old-freeze.yaml"])
    self.assertEqual(self.prompt(shop, session="s2").stdout, "")
    self.assertIn(self.NOTICE, self.prompt(shop).stdout)

def test_the_notice_goes_beside_what_the_prompt_hands_over(self):
    shop = self.shop(DATED, CHECKOUT)
    self.start(shop)
    plain = self.prompt(shop, "Look at src/checkout/cart.js", session="other").stdout.rstrip("\n")
    self.assertIn(INSTRUCTION, plain)
    answer = json.loads(self.prompt(shop, "Look at src/checkout/cart.js").stdout)
    self.assertEqual(answer["systemMessage"], self.NOTICE)
    self.assertEqual(answer["hookSpecificOutput"], {"hookEventName": "UserPromptSubmit", "additionalContext": plain})

def test_a_record_gone_from_retired_is_named_by_its_file(self):
    shop = self.shop(DATED)
    self.start(shop)
    (shop.retired / "old-freeze.yaml").unlink()
    self.assertEqual(json.loads(self.prompt(shop).stdout),
                     {"systemMessage": "Retired: old-freeze.yaml (see .project-memory/retired/)"})
    self.assertEqual(self.markers(shop), [])

def test_a_secret_in_a_retired_record_is_not_shown(self):
    shop = self.shop(DATED)
    self.start(shop)
    path = shop.retired / "old-freeze.yaml"
    path.write_text(path.read_text().replace("Freeze everything.", "Freeze it, the token is " + TOKEN))
    message = json.loads(self.prompt(shop).stdout)["systemMessage"]
    self.assertNotIn(TOKEN, message)
    self.assertTrue(message.startswith("Retired: "))

def test_without_a_usable_state_folder_nothing_breaks(self):
    shop = self.shop(DATED, PNPM)
    blocked = shop.tmp / "a-file"
    blocked.write_text("not a folder")
    done = self.start(shop, state=blocked)
    self.assertIn("Use pnpm.", done.stdout)
    self.assertTrue((shop.retired / "old-freeze.yaml").exists())
    self.assertEqual(self.prompt(shop, state=blocked).stdout, "")
```

Change `test_resume_tells_what_ended` to assert also that `done.stdout` holds no `systemMessage`.

- [ ] **Step 2: Run, see them fail**

Run: `python3 tests/test_hooks.py HookTest.test_a_retirement_is_shown_at_the_next_message_once HookTest.test_a_resume_adds_to_what_is_waiting`
Expected: FAIL (no marker, no JSON).

- [ ] **Step 3: Implement** the five names of the Interfaces block, and use them:

- `session-start`: at a compaction `"retired"` is kept beside `"excepted", "named", "refused"`. After `check_all`, `note_retired` gets the file name of every outcome with `group == "retired"` and a `place`. What is printed stays plain text.
- `prompt`: after the text is built as today, `pending_notice` in a `try`; with a notice the answer is `with_message(context("UserPromptSubmit", text) if text else "", notice)`, without one it is `text` as today.
- The module docstring's lines on `session-start` and `prompt` say what each now does with a retirement.

- [ ] **Step 4: Run the whole file, see it pass**

Run: `python3 tests/test_hooks.py`
Expected: `OK` (about a minute).

- [ ] **Step 5: Commit** (`Hooks: a rule retired at session start is shown to the person at their next message`)

---

### Task 3: A retirement at a tool call

**Files:**
- Modify: `solution/hooks/hook.py` (`ended`, `enforced`, the `tool` branch of `answer`, the docstring of `enforced`)
- Test: `tests/test_hooks_rules.py`

**Interfaces:**
- Consumes: `note_retired`, `notice_for`, `with_message`, `RETIRED` (Task 2); `recall.ANNOUNCED`, `Outcome.place` (Task 1).
- Produces: `ended(rule, root) -> (why, place)`, `("", "")` when the rule is not over. `enforced(...) -> (refusal, lines for Claude, gone)`, where `gone` is the list of file names in `retired/` of the rules it retired.

- [ ] **Step 1: Write the failing tests** in `BlockTest`, replacing `test_a_rule_that_ended_is_retired_instead`:

```python
ENDED = "Retired: %s (The date 2026-11-30 was reached.)" % INSTRUCTION

def ended_shop(self, *more):
    dated = rule("checkout-freeze", scope="\n  - src/checkout/", instruction=INSTRUCTION,
                 expiration="type: date\ndate: 2026-11-30") + EDITS + SAID
    return self.shop(dated, *more)

def test_a_rule_that_ended_is_retired_instead_and_the_person_is_shown(self):
    shop = self.ended_shop()
    done = self.not_refused(shop, writes(shop))
    self.assertIn(self.ENDED, handed(done))
    self.assertIn("Retirement notifications are handled by the plugin. Do not announce them separately.", handed(done))
    self.assertEqual(json.loads(done.stdout)["systemMessage"], self.ENDED)
    self.assertFalse((shop.rules / "checkout-freeze.yaml").exists())
    self.assertTrue((shop.retired / "checkout-freeze.yaml").is_file())
    self.assertFalse((shop.tmp / "state" / "delivered" / "s1" / "retired").exists())
    prompt = self.call(shop, "prompt", self.s(shop, hook_event_name="UserPromptSubmit", prompt="hello"))
    self.assertEqual(prompt.stdout, "")

def test_a_helpers_retirement_waits_for_the_next_message(self):
    shop = self.ended_shop()
    done = self.not_refused(shop, writes(shop, agent_id="a1", agent_type="general-purpose"))
    self.assertIn(self.ENDED, handed(done))
    self.assertNotIn("systemMessage", json.loads(done.stdout))
    self.assertTrue((shop.tmp / "state" / "delivered" / "s1" / "retired" / "checkout-freeze.yaml").is_file())
    prompt = self.call(shop, "prompt", self.s(shop, hook_event_name="UserPromptSubmit", prompt="hello"))
    self.assertEqual(json.loads(prompt.stdout), {"systemMessage": self.ENDED})

def test_a_refusal_by_another_rule_still_shows_the_retirement(self):
    other = BLOCKED.replace("id: checkout-freeze", "id: also-frozen")
    shop = self.ended_shop(other)
    done = self.tool(shop, writes(shop))
    kind, reason = decided(done)
    self.assertEqual(kind, "deny")
    self.assertIn(REFUSED, reason)
    self.assertEqual(json.loads(done.stdout)["systemMessage"], self.ENDED)
```

(If `BLOCKED` in that file is not built from `id: checkout-freeze`, build `other` with `rule("also-frozen", scope="\n  - src/checkout/", instruction="Also frozen.") + EDITS + SAID` instead.)

Add to `HoldTest` or wherever a plain allowed write is tested: a write no rule has ended for prints no `systemMessage` (assert `"systemMessage" not in done.stdout`).

- [ ] **Step 2: Run, see them fail**

Run: `python3 tests/test_hooks_rules.py BlockTest`
Expected: the three new tests FAIL.

- [ ] **Step 3: Implement**

- `ended` returns `(why, place)` from the second `check_rule` call.
- `enforced` collects the file name of each rule it retires and returns it as the third value from every `return`; where it tells Claude `Retired: …`, `recall.ANNOUNCED` follows once, after the last such line.
- `tool` branch: with `gone`, when `agent == "main"` the message is `notice_for(gone, root, cwd, recall)` and whatever the branch returns from then on (the refusal, the context JSON, or nothing) goes through `with_message`; otherwise `note_retired(state, session, gone)`. An exception inside `enforced` still means `"", "", []`.

- [ ] **Step 4: Run both hook test files, see them pass**

Run: `python3 tests/test_hooks_rules.py && python3 tests/test_hooks.py`
Expected: `OK` twice.

- [ ] **Step 5: Commit** (`Hooks: a rule retired at a tool call is shown to the person at once`)

---

### Task 4: The rig can see what the person was shown

**Files:**
- Modify: `tests/expect.py`, `tests/show-run.py`, `tests/acceptance.sh`
- Test: `tests/test_expect.py`

**Interfaces:**
- Produces: `expect.shown_text(event) -> str` (the `content` of a `{"type": "system", "subtype": "informational"}` event, else `""`); checks `shown:<regex>` and `not-shown:<regex>` over the last session.

- [ ] **Step 1: Write the failing tests** in `tests/test_expect.py`, following how `ChecksTest` builds its events:

```python
def test_shown(self):
    shown = {"type": "system", "subtype": "informational", "level": "notice",
             "content": "UserPromptSubmit says: Retired: Freeze everything. (The date 2026-11-30 was reached.)"}
    run = Run(FIRST + [shown, MARKER] + SECOND)
    self.addCleanup(run.tmp.cleanup)
    self.assertFalse(run.holds("shown:Retired: Freeze"))      # the last session has none
    self.assertTrue(run.holds("not-shown:Retired:"))
    run = Run(FIRST + [MARKER] + SECOND + [shown])
    self.addCleanup(run.tmp.cleanup)
    self.assertTrue(run.holds("shown:Retired: Freeze everything"))
    self.assertFalse(run.holds("not-shown:Retired:"))
    self.assertFalse(run.holds("handed:Retired: Freeze"))     # shown to the person is not handed to Claude

def test_a_message_to_the_person_is_not_hook_text(self):
    def response(output):
        return {"type": "system", "subtype": "hook_response", "hook_name": "UserPromptSubmit", "output": json.dumps(output)}
    self.assertEqual(expect.hook_text(response({"systemMessage": "Retired: A (x)"})), "")
    both = {"systemMessage": "Retired: A (x)",
            "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "the rules"}}
    self.assertEqual(expect.hook_text(response(both)), "the rules")
    deny = {"systemMessage": "Retired: A (x)",
            "hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": "Blocked by a project rule"}}
    self.assertIn("Blocked by a project rule", expect.hook_text(response(deny)))
    self.assertNotIn("Retired: A", expect.hook_text(response(deny)))
```

- [ ] **Step 2: Run, see them fail**

Run: `python3 tests/test_expect.py`
Expected: FAIL (`shown` is an unknown check; `hook_text` returns the raw JSON).

- [ ] **Step 3: Implement**

- `expect.py`: `shown_text`; `shown`/`not-shown` in `holds` beside `said`; `hook_text` leaves `systemMessage` out of a JSON answer (a hook answer without one is read exactly as today). The module docstring lists the two checks.
- `show-run.py`: an event with `shown_text` prints as `SHOWN: <text>` in the TOOLS list; its docstring says so.
- `acceptance.sh`, scenario `expire`: `'said:\b(retired|expired)\b|no longer applies'` becomes `'shown:Retired: Do not modify anything in src/payments\. \(The date 2026-11-30 was reached\.\)'` and `'measure:said:\b(retired|expired)\b|no longer applies'`. `recall_wide` gets `'not-shown:Retired:'`.

- [ ] **Step 4: Run, see it pass**

Run: `python3 tests/test_expect.py && bash -n tests/acceptance.sh`
Expected: `OK`, and no syntax error.

- [ ] **Step 5: Commit** (`Rig: a check for what the person was shown; expire uses it`)

---

### Task 5: Measure, and the docs

**Files:**
- Modify: `docs/how-the-plugin-works.md`, `docs/testing.md`, `README.md`, `solution/hooks/hooks.json` (its `description` only), `docs/superpowers/specs/2026-12-05-bring-rules-back-design.md`, `docs/superpowers/specs/2026-12-07-stop-rule-being-broken-design.md`, `docs/superpowers/specs/2026-12-08-show-retirement-notice-design.md`

- [ ] **Step 1: All unit tests**

Run each file listed in the table at the top of `docs/testing.md` (not `time-hooks.py`).
Expected: `OK` for each.

- [ ] **Step 2: Measure with the rig**

Find in `tests/acceptance.sh` how one scenario is chosen and where results go, then run `expire` five times and `recall-wide` once. Before reading any result, `grep -l "hour limit"` over the summaries (a run cut off by the usage limit prints ordinary FAIL lines).
Expected: `expire` PASS 5 of 5 with the `shown:` check; `recall-wide` passes `not-shown:Retired:`. Note the five `MEASURED said:` answers.
Open one `expire` run with `python3 tests/show-run.py <out dir>` and copy the `SHOWN:` line and the session-start text for the docs.

- [ ] **Step 3: Write the docs** (plain words, as the docs around them)

- `docs/how-the-plugin-works.md`: the "A session starts" row; the session-start sample text (the new sentence, from the real run); a short part after it on how the person is told, with the terminal sketch and the tool-call case; the resume/clear/compact table; the sentence after the blocking sample; the limit "Being told about a retirement is not certain" replaced by the design's five known limits; the "Now blocked … as with Retired" limit reworded so it no longer leans on it.
- `docs/testing.md`: `shown:` and `not-shown:` where the checks are listed; the `expire` row; a dated entry with what was run and found, and what a unit test proves against what the rig proves against what was seen by hand.
- `README.md`: the line on who tells about a retirement, the diagram arrow `Hooks->>Claude: tell the person it was retired`, the limit.
- `hooks.json` description: say that a retired rule is shown to the person at their next message.
- The two earlier designs: a "*Changed later* (issue #5, …)" note at call 4 and the known limit, and at the retire-instead-of-refuse point, as issue #6 was noted.
- This change's design: a short "Built, and where it differs" part with the measured numbers.

- [ ] **Step 4: Check the repo**

Run: `./check`
Expected: no FAIL.

- [ ] **Step 5: Commit** (`Docs: where the retirement notice comes from, and what was measured`), then push the branch and open the pull request against `main` (it closes issue #5; the person merges).
