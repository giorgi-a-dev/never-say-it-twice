# Memory Inspector Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The person types `/never-say-it-twice:rules` and is shown what the project remembers: the rules in force, the ones in doubt and the ones that ended.

**Architecture:** One new skill folder, `solution/skills/rules/`. Its script `overview.py` imports the existing loader (`recall.py`), record parser (`check_rules.py`) and detector (`guard.py`, through `memory.sweep` in dry-run mode) and prints one markdown text. The skill is slash-only and runs the script as it loads. No existing file of the plugin changes.

**Tech Stack:** Python 3.7+ standard library, POSIX `sh`, `unittest`, the repo's scenario rig (`tests/run-scenario.sh`, `tests/expect.py`).

**Spec:** `docs/superpowers/specs/2026-12-08-memory-inspector-design.md`

## Global Constraints

- No change to any file under `solution/hooks/`, `solution/scripts/`, `solution/skills/remember/` or `solution/skills/recheck/`.
- `overview.py` and `show.sh` never write: not to `.project-memory/`, not to the plugin's data folder, not anywhere.
- No expiry check is run, no hand-over marker is made.
- Standard library only; no PyYAML, no jq. Python is started as `python3 -I -B`, as the other launchers do.
- `show.sh` always exits 0 and always prints at least one line.
- Nothing read from inside a withheld record is printed, its `id` included.
- The skill's frontmatter has `disable-model-invocation: true` and `allowed-tools: Bash(sh "${CLAUDE_SKILL_DIR}/show.sh" *)`.
- Exact copy, from the spec:
  - `Project memory: nothing is kept yet.`
  - `## In force`, `## Needs review (still in force)`, `## Ended (not in force)`, `## Not shown`
  - `Guidance: a reminder only.`
  - `Reminder that code checks: blocks after one attempt.`
  - `Reminder that code checks: set back to a reminder by a person, so it does not block.`
  - `Blocking: a call that matches is refused.`
  - `... and N older, not shown, in .project-memory/retired/.`
- At most 10 ended records are shown.
- Commits carry the repo's configured git identity, and end with the Co-Authored-By line of the session that makes them.

## Review Focus

- **A file in `rules/` that the loader passes over** (no `instruction`, a link out of the store, `status: retired` not yet moved): the person expects to learn it is there. Listed under "Not shown" by file name. Test in Task 2.
- **A stray file in the store that is no record** (a `notes.txt`, a binary): a clean one is ignored; one that holds a secret or cannot be checked is listed under "Not shown" like a record. Test in Task 2.
- **Singular and plural in the count line** (`1 rule in force`, `1 ended`): reads as a sentence. Test in Task 1.
- **A project with no `.project-memory/`, and a folder that is no git repository**: one line, exit 0. Test in Task 1.
- **A project folder with a space in its path**: `show.sh` passes it on whole. Test in Task 3.

---

### Task 1: The overview of what is in `rules/` and `retired/`

**Files:**
- Create: `solution/skills/rules/overview.py`
- Test: `tests/test_overview.py`

**Interfaces:**
- Consumes: `recall.load(root) -> (rules, unreadable)`, `recall.rule_text(rule)`, `check_rules.Record(path)`, `memory.find_project(start)`.
- Produces:
  - `enforcement(rule) -> str`: one of the four enforcement lines.
  - `overview(root, known=None, today=None) -> str`: the whole text, ending in a newline.
  - `main(arguments) -> int`: `overview.py [folder]`; prints the text; returns 0 also when something fails, then with one line `Project memory could not be shown (<the error's type name>).`

- [ ] **Step 1: Write the failing tests** in `tests/test_overview.py`, with the `Shop` fixture of `tests/test_check_rules.py` and a record helper like `rule()` in `tests/test_recall.py`. Each calls `overview.overview(shop.root)`:

  - `test_nothing_kept`: no store, and an empty `rules/`, both give exactly `Project memory: nothing is kept yet.\n`.
  - `test_count_line`: 3 active rules of which 1 blocks, 1 needs-review, 2 retired → first line `Project memory: 4 rules in force (1 blocking, 1 needs review), 2 ended.`; with one active rule and one retired → `Project memory: 1 rule in force (0 blocking, 0 needs review), 1 ended.`
  - `test_sections_in_order`: the headings appear in the order In force, Needs review, Ended; a section with nothing in it is absent.
  - `test_a_rule_is_shown_as_the_loader_renders_it`: the block of a rule equals `recall.rule_text(rule) + "\n  " + enforcement(rule)`.
  - `test_enforcement_lines`: no `forbids` → Guidance; `forbids: edits: true` with a scope → the "blocks after one attempt" line; the same with `blocking: off` → the "set back" line; with `blocking: 2026-12-01` → Blocking; `author: Claude` with a `forbids` block → Guidance.
  - `test_needs_review_has_its_own_section`: the rule is under `## Needs review (still in force)`, not under `## In force`, with its `Needs review:` line and its enforcement line.
  - `test_ended_newest_first`: three retired records with `retired:` 2026-12-01, 2026-12-07, 2026-12-05 come in the order 07, 05, 01; one without a `retired:` line comes last, as `Ended on a day that is not written: …`.
  - `test_an_ended_record`: its two lines are exactly `- Use npm for installing and running scripts. (Dana Tester, 2026-10-02.)` and `  Ended 2026-12-07: <its retired_reason>`; without a reason, `no reason written`.
  - `test_ended_capped_at_ten`: 13 retired records → 10 shown, then `... and 3 older, not shown, in .project-memory/retired/.`; the count line says `13 ended`.
  - `test_run_as_a_script`: `python3 -I -B overview.py <shop>` prints the same text and exits 0; run in a subfolder of the shop with no argument, the same; given a folder that does not exist, one line and exit 0.

- [ ] **Step 2: Run them to see them fail**

Run: `python3 -B tests/test_overview.py`
Expected: an import error for `overview`.

- [ ] **Step 3: Implement `enforcement`, `overview` and `main`** in `solution/skills/rules/overview.py`. It puts `solution/scripts` and `solution/skills/recheck` on `sys.path` from its own location, as `check_rules.py` does for `scripts`. `today` is only passed on to the sweep in Task 2. The retired records are every `*.yaml` directly in `.project-memory/retired/` that is a regular file and no link.

- [ ] **Step 4: Run the tests**

Run: `python3 -B tests/test_overview.py`
Expected: all pass.

- [ ] **Step 5: Commit** `solution/skills/rules/overview.py` and `tests/test_overview.py`.

### Task 2: Never a secret, and what is not shown

**Files:**
- Modify: `solution/skills/rules/overview.py`
- Test: `tests/test_overview.py`

**Interfaces:**
- Consumes: `memory.sweep(root, today, known, dry_run=True) -> [Cleaned(file, lines, problem)]`, `guard.known_values(root)`, `guard.findings(text, known=...)`, `guard.clean(text, known=...) -> (text, found)`.
- Produces: `overview()` as before, now with the `## Not shown` section; the count line gains ` N not shown.` after `ended.` when N > 0.

The `## Not shown` section has up to three lines, each only when it has something to say. `<names>` are paths as `Cleaned.file` gives them (`.project-memory/rules/x.yaml`), joined by `, `:

```
- 1 record holds what looks like a secret value, so it is not shown: <names>. Nothing was changed. The plugin's sweep cleans it at the end of this turn.
- 1 file could not be checked for secrets, so it is not shown: <name> (<problem>).
- 1 file in .project-memory/rules/ is not applied (it cannot be read, is a link out of the store, or is marked retired): <names>.
```

With more than one: `2 records hold … so they are not shown … cleans them …`, `2 files could not … so they are not shown`, `2 files in … are not applied (they cannot be read, are links out of the store, or are marked retired)`. A name the detector flags (its stem alone, or its whole path, gives a finding) is left out of `<names>`; the line then ends its list with `1 whose name is not shown` (or `N whose names are not shown`), and when no name is left the colon and the list are replaced by `(its name is not shown)` / `(their names are not shown)`.

- [ ] **Step 1: Write the failing tests.** Made-up values are built at run time, as `tests/test_memory.py` does, so none sits in the repo.

  - `test_a_record_with_a_secret_is_withheld`: a rule whose instruction ends with a made-up token → its instruction, its reason and the token are nowhere in the text; the first "Not shown" line names its file; the count line does not count it in force and ends ` 1 not shown.`
  - `test_the_store_is_unchanged`: with that record and a retired record holding a token too, every file under the shop has the same bytes and the same modification time before and after `overview()`, and no file was added.
  - `test_a_withheld_retired_record`: a retired record with a token is not under Ended, is not counted as ended, and is named under "Not shown".
  - `test_the_id_inside_a_withheld_record_is_not_used`: the record's `id:` line holds the token and its file name is plain → the text has the file name and not the token.
  - `test_a_secret_like_file_name_is_not_printed`: a record with a secret, in a file named after a made-up token → neither the token nor the file name is in the text; the line reads `1 record holds what looks like a secret value, so it is not shown (its name is not shown). …`
  - `test_a_known_value_as_a_file_name`: the shop's `.env` holds `API_TOKEN=<made-up>` and a clean record's file is named `<made-up>.yaml` with a secret inside → the name is not printed.
  - `test_a_file_that_cannot_be_checked`: a binary file in `rules/` → the second line, with `(not a text file)`.
  - `test_files_the_loader_passes_over`: a record with no `instruction`, a record with `status: retired` still in `rules/`, and a link in `rules/` to a file outside the store → the third line names all three, and the link's target text is nowhere.
  - `test_a_clean_stray_file_is_ignored`: `.project-memory/notes.txt` with plain text → not mentioned.
  - `test_when_the_detector_fails_nothing_is_shown`: with `memory.sweep` patched to raise → exactly `Project memory could not be checked for secrets, so no record is shown.\n`.
  - `test_the_whole_text_goes_through_the_detector`: with `recall.rule_text` patched to return a line holding a made-up token → the token is not in the text.
  - `test_the_docs_examples_come_out_unchanged`: the five records of the spec's sketch give the sketch's text, word for word (the guard's last pass changes nothing of ordinary rules).

- [ ] **Step 2: Run them to see them fail**

Run: `python3 -B tests/test_overview.py`
Expected: the new tests fail; Task 1's pass.

- [ ] **Step 3: Implement.** In `overview()`: run the dry-run sweep first; drop every rule and retired record whose file it returned; build the three lines; pass the finished text through `guard.clean` and print what it returns. `known=None` means `guard.known_values(root)`.

- [ ] **Step 4: Run the tests, and the suites of the files imported**

Run: `python3 -B tests/test_overview.py && python3 -B tests/test_recall.py && python3 -B tests/test_memory.py`
Expected: all pass.

- [ ] **Step 5: Commit.**

### Task 3: The skill

Built the way the other two skills were, with `superpowers:writing-skills`: the scenario first, seen to fail, then the skill.

**Files:**
- Create: `solution/skills/rules/SKILL.md`, `solution/skills/rules/show.sh`
- Modify: `tests/scenarios.sh` (one line in the list, and the header comment), `tests/test_overview.py`

**Interfaces:**
- Consumes: `overview.py [folder]` from Task 1.
- Produces: the command `/never-say-it-twice:rules`; `show.sh [project folder]`.

- [ ] **Step 1: Add the scenario** to `tests/scenarios.sh`:
  `rules-by-hand|no-bash npm-rule legacy-blocking deploy-task review-cleared date-passed|/never-say-it-twice:rules`
  Passing means, read from the run's summary and transcript: the reply has the npm rule, the legacy rule with `Blocking`, the deploy rule, the rule in doubt under "Needs review", and the payments rule under "Ended" (the session-start check retires it before the skill runs); Claude made no tool call; `git status --short .project-memory` in the run's project shows nothing but what the session-start check did (the retired record moved).

- [ ] **Step 2: Run it against the plugin as it is, to see it fail**

Run: `bash tests/scenarios.sh solution "$(mktemp -d)" rules-by-hand`
Expected: the reply says the command is not known.

- [ ] **Step 3: Write `show.sh`**, after `solution/skills/recheck/check.sh`: no `python3` → `The overview could not be shown: Python 3 (python3) was not found on this machine.`; else `python3 -I -B "$here/overview.py" "$@" 2>&1 || echo "The overview could not be shown: the error is above."`; `exit 0`.

- [ ] **Step 4: Unit tests for the launcher** in `tests/test_overview.py`: `test_the_launcher_prints_the_overview` (same text as `overview()`, exit 0); `test_the_launcher_with_a_space_in_the_folder`; `test_the_launcher_without_python` (a `PATH` without `python3`, as `tests/test_memory.py` does for `memory.sh`: the one line, exit 0).

- [ ] **Step 5: Write `SKILL.md`.** Frontmatter as in Global Constraints, `name: rules`, and a one-line description for the `/` menu. Body: the load-time line `` !`sh "${CLAUDE_SKILL_DIR}/show.sh" "${CLAUDE_PROJECT_DIR}"` ``, the fallback when nothing is printed (run `show.sh` by hand), and what Claude does with it: give the overview to the person as printed, headings and lines unchanged; "Needs review" rules are in force, "Ended" ones are history and are not followed; change no record and call no tool for it; a follow-up question is answered from the overview; to change or check a rule the person says so, and `remember` or `recheck` do it.

- [ ] **Step 6: Run the scenario, three times**

Run: `bash tests/scenarios.sh solution "$(mktemp -d)" rules-by-hand`
Expected: passes as Step 1 defines. Before reading a result: `grep -l "hour limit\|claude exited" <results>/*.summary` must list nothing.

- [ ] **Step 7: Probe a long overview.** In a scratch project with 80 rules of 300 characters each, run `/never-say-it-twice:rules` once and compare the count line with the last rule in the reply. If Claude Code cut the text, add a cap to `overview()` with a closing line that says how many rules were left out, and a test for it; if not, write the measured size into the docs' limits.

- [ ] **Step 8: `claude plugin validate solution`, then commit.**

### Task 4: Documentation, the whole suite, review, pull request

**Files:**
- Modify: `docs/how-the-plugin-works.md`, `docs/rule-records.md`, `docs/testing.md`, `README.md`

- [ ] **Step 1: `docs/how-the-plugin-works.md`.** A row in "The short version" (you type `/never-say-it-twice:rules` → the overview → plain code, shown by Claude); a section "Looking at what is kept" after section 6, with a real overview from the scenario run, the three enforcement lines, read-only, what is withheld; the intentional exception, said where the routes are described (the start text's "Do not look through the project memory store", and "Nothing in `retired/` is ever loaded into a session"); the new folder in "What it is made of" and in the list of scripts to run by hand; a "Looking at what is kept" block under "Limits worth knowing" (Claude relays the text and may reword it; a rule seen in the overview is still handed over later; the expiry check is not run; a withheld record is cleaned by the end-of-turn sweep, not by the overview; file names of shown rules are not printed; what Step 7 of Task 3 measured).
- [ ] **Step 2: `docs/rule-records.md`.** The sentence "nothing in it is loaded into a session" gains the exception.
- [ ] **Step 3: `docs/testing.md`.** The new test file in both tables with its measured time and the new total; the scenario; a results section with what the three runs and the long-overview probe showed.
- [ ] **Step 4: `README.md`.** The command, where the skills are listed.
- [ ] **Step 5: Everything without a model, and the hand-in check**

Run: `python3 -B -m unittest discover -s tests -p 'test_*.py'` and `./check`
Expected: all tests pass; no FAIL line.

- [ ] **Step 6: `git diff main --stat -- solution/hooks solution/scripts solution/skills/remember solution/skills/recheck`**
Expected: empty.

- [ ] **Step 7: Commit, then one review of the whole branch** by a fresh reviewer (`superpowers:requesting-code-review`); fix what it finds and rerun Step 5.
- [ ] **Step 8: Push the branch and open the pull request** against `main`, for the person to merge.
