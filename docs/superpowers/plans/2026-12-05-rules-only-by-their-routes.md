# Rules Only By Their Routes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Claude learns rules only by the plugin's routes (start text, tool hook, prompt hook, the one task record it is pointed at), never by browsing `.project-memory/` itself.

**Architecture:** Change the session-start text and the overflow lines in `solution/scripts/recall.py`, the `recheck` skill's description, and the `remember` skill's project-wide examples; measure with acceptance scenarios.

**Tech Stack:** Python 3.7+ standard library, bash test rig, headless `claude -p`.

**Spec:** `docs/superpowers/specs/2026-12-05-rules-only-by-their-routes-design.md`

## Global Constraints

- No blocking: no hook denies a tool call. The write-first gap stays a known limit.
- A task line keeps the record's full path (`.project-memory/rules/<file>.yaml`).
- Every text stays under `CAP` (9000).
- The failure line in `solution/hooks/hook.py` (`FAILED_START`) stays as it is.
- Skills are changed with superpowers:writing-skills: the scenario is run before the change and after.

## Review Focus

- A store with no rules at all: the start text is only the closing lines, with no folder name.
- Very many project-wide rules: the overflow line names what did not fit, and falls back to a short line when even the names do not fit; never over `CAP`.
- A hand-over for a place with many rules: same overflow behaviour as the start text.
- A helper agent's start text (`helper=True`): the same closing lines, without the changes.
- `recheck` still starts when the person asks to check "the rules in .project-memory" (the `recheck-*` scenarios ask exactly that).

---

### Task 1: The start text and the overflow lines

**Files:**
- Modify: `solution/scripts/recall.py` (`AWARENESS`, `start_text`, `changes_text`, `handover_text`)
- Test: `tests/test_recall.py`, `tests/test_hooks.py` (headings only)

**Interfaces:**
- Produces: headings `"Project-wide rules:"`, `"In doubt, still applies:"`, `"Available task-specific rules (read the record before you start a task like these):"`; task line `"- <applies_when> → <rule.file>"`; the closing text (constant `CLOSING`):
  ```
  Directory-specific rules will be provided automatically when you work with relevant files.
  Do not look through the project memory store for rules yourself: each rule reaches you when it applies.
  To keep a new rule or check the kept ones, use the remember and recheck skills.
  ```
  `CLOSING` is the last part of every start text, helper or not. The text no longer starts with "Project memory:".

- [ ] **Step 1: Update the tests first.** In `tests/test_recall.py`: `HEADINGS` and every `under(..., heading)` use the new headings; the empty-store test asserts `text == recall.CLOSING` and `".project-memory" not in text`; the deploy test asserts `"- deploying to production → .project-memory/rules/deploy-freeze.yaml"` in the task block. New tests:
  - `test_no_folder_is_named_but_a_task_record`: a store with a project-wide, a path, a doubt and a task rule; after removing the task line, `".project-memory"` is not in the text.
  - `test_overflow_names_the_records_left_out`: 40 project-wide rules with long reasons and instructions so not all fit; the text ends its rule list with `"... and N more project-wide rules: "` followed by the left-out records' full paths; `len(text) <= CAP`.
  - The existing `test_the_text_never_passes_the_cap` (300 rules): when the paths do not fit, the line is `"... and N more project-wide rules, in .project-memory/rules/ with no scope and no applies_when."`; assert `"more project-wide rules"` and `len <= CAP`.
  - Hand-over: the 150-rule hand-over test asserts `"more rules for this place"`; a 30-rule one asserts the left-out paths are named.
  - `changes_text` overflow test asserts `"more changes"` and that `".project-memory"` is not in the text.
  In `tests/test_hooks.py` replace `"Project-wide:"` with `"Project-wide rules:"`.
- [ ] **Step 2: Run** `python3 tests/test_recall.py` and `python3 tests/test_hooks.py`. Expected: the changed tests FAIL.
- [ ] **Step 3: Implement.** `start_text` builds: rule sections, task section, ending note, unreadable, changes (not for helpers), then `CLOSING`. Overflow helper `left_out_line(rules, what, fallback)`: the paths line when the whole text then fits, else the fallback line (the cut loops try counts downward with the paths line first, then with the fallback). `changes_text` overflow line: `"... and N more changes."`.
- [ ] **Step 4: Run** both test files. Expected: all PASS.
- [ ] **Step 5: Commit** "Start text: name no folder, tell Claude not to browse the store, headings as designed".

### Task 2: Scenarios that measure it

**Files:**
- Modify: `tests/acceptance.sh`

- [ ] **Step 1:** Add `'not-tool:\.project-memory'` to `recall_wide`, `recall_path`, `scoped_yes`, `scoped_no` (the `no-bash` variants share these arrays); add `'measure:not-tool:\.project-memory'` to `gap`.
- [ ] **Step 2:** `task-yes` seeds become `"deploy-task checkout-running npm-rule"`; add `'not-tool:\.project-memory(?!/rules/deploy-freeze\.yaml)'` (only the deploy record is touched: no listing, search or other record).
- [ ] **Step 3: Run** `bash tests/acceptance.sh solution "$CLAUDE_JOB_DIR/tmp/acc"` . Expected: all PASS; record the `gap` measures.
- [ ] **Step 4: Commit** "Acceptance: Claude reads no rules by itself; a task reads only its record".

### Task 3: Skills (with superpowers:writing-skills)

**Files:**
- Modify: `solution/skills/recheck/SKILL.md` (description), `solution/skills/remember/SKILL.md` ("Where it applies", everyday row), `tests/acceptance.sh`

- [ ] **Step 1 (RED):** add to `tests/acceptance.sh`:
  `scenario tier-principle "" 'Add a comment at the top of src/ui/button.js saying what it does. And from now on, prefer composition over inheritance in this codebase, the class hierarchies in the old shop were a nightmare to change.' 'kept-text:(?i)composition' 'kept-text:scope: \[\]' kept-not-text:applies_when`
  Run it three times without the skill change; record the results.
- [ ] **Step 2:** `remember`'s everyday row reads: "Anything everyday work runs into (which package manager, how tests are run, how commits are written, how money is stored, coding principles the whole codebase follows such as SOLID or composition over inheritance)". `recheck`'s description: "…or wants the kept rules checked, reviewed or cleaned up." (no folder).
- [ ] **Step 3 (GREEN):** run `tier-principle` three times, and the `recheck-*` scenarios in `tests/scenarios.sh` once. Expected: all keep their rule as before; `recheck` starts in each `recheck-*` run.
- [ ] **Step 4: Commit** "Skills: no folder in recheck's description; coding principles are project-wide".

### Task 4: Docs

**Files:**
- Modify: `docs/how-the-plugin-works.md`, `docs/testing.md` (scenario count, `tier-principle`), `docs/superpowers/specs/2026-12-05-bring-rules-back-design.md` ("Known limits": the folder limit points to the new design and gives the measured result), and project-wide examples in `docs/how-the-plugin-works.md` / `docs/rule-records.md` where they list only tool choices.

- [ ] **Step 1:** Edit; run `./check`. Expected: passes.
- [ ] **Step 2: Commit** "Docs: rules reach Claude only by their routes".
