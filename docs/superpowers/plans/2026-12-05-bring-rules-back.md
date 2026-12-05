# Bring the Rules Back Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A later session knows the kept rules without being asked: the plain check runs at session start, project-wide rules load, path rules are handed over when Claude works in their scope, and task rules are listed by their `applies_when` phrase.

**Architecture:** Four hooks decide when (`SessionStart`, `UserPromptSubmit`, `PreToolUse`, `SubagentStart`). One thin adapter reads the hook's JSON and keeps the per-session list of what was handed over. Two plain scripts do the work and know nothing about hooks: `check_rules.py` (exists) and a new loader, `recall.py`. The `remember` skill learns to write `applies_when`.

**Tech Stack:** Python 3.7+ standard library, POSIX `sh`, git. Tests: `unittest` run as plain scripts, and headless `claude -p` scenarios.

**Spec:** `docs/superpowers/specs/2026-12-05-bring-rules-back-design.md`. Read it first; this plan does not repeat its reasons.

## Global Constraints

- Shipped code (`solution/`) uses the Python standard library and POSIX `sh` only. No jq, PyYAML, Node, no network call. Python 3.7 syntax (no `:=`, no `match`).
- Every hook exits 0, whatever happens. Never 2. Never a traceback on stdout.
- A hook only adds context. It never denies, asks about or rewrites a tool call.
- Nothing is written outside `.project-memory/` (by the check) and the state folder (rule ids only). The prompt text is never written anywhere.
- `check_rules.py` keeps its place, its command line and its default output. The 62 tests in `tests/test_check_rules.py` pass unedited.
- Printed context never passes `CAP = 9000` characters.
- The record format is unchanged except for the optional `applies_when` line after `scope`.
- The secrets section of `remember/SKILL.md` stays word for word.
- Commit messages in the repo's style: a plain sentence ("Add the loader script and its tests"), ending with the `Co-Authored-By` line. Never squash, rebase or force-push.
- Work log: only the main conversation writes `.worklog/` entries. A subagent does not.
- These strings are fixed, because tests look for them. All other wording may be tuned with the scenarios:
  `Project memory:` · `Project-wide:` · `In doubt, still applies:` · `Read the record before you start a task like these:` · `Since the last session:` · `Since this session began:` · `Could not be read:` · `Project rules for where you are working:` · `Project rules for paths this request names:`

## Review Focus

Conditions the spec implies and a judge's machine is likely to bring. Each has its test in the task named.

1. **The project path is reached through a symlink** (macOS temp folders are): a file path as Claude gives it and the project root as Python resolves it differ. The rule must still be handed over. → Task 3, `test_a_symlinked_project_folder_still_matches`.
2. **A space in the plugin's or the project's path.** The hook command and the wrapper must still run. → Task 4, `test_spaces_in_both_paths`.
3. **Claude was started in a subfolder of the project.** `.project-memory/` is above the working folder, and tool paths are relative to the subfolder. → Task 4, `test_started_in_a_subfolder`.
4. **Stdin is empty or not JSON** (run by hand, or a later CLI changes the shape). Session start still prints the rules; the other events print nothing; exit 0. → Task 4, `test_stdin_that_is_not_json`.
5. **The state folder cannot be written.** A rule is then handed over every time rather than never. → Task 4, `test_state_folder_that_cannot_be_written`.

## File Structure

| File | Responsibility |
|---|---|
| `solution/skills/recheck/check_rules.py` (modify) | Gains `check_all()`, so a caller gets what the check did as data. `main()` prints from it; output unchanged. |
| `solution/scripts/recall.py` (create) | The loader. Reads the store, sorts rules into tiers, prints the session-start text, finds the path rules for given paths or text. No hook knowledge. |
| `solution/hooks/hook.py` (create) | The adapter. Hook JSON in, hook output out, the delivered list. Imports the two scripts as modules (one Python start per hook). |
| `solution/hooks/run.sh` (create) | Finds `python3`, runs `hook.py`, always exits 0. |
| `solution/hooks/hooks.json` (create) | When each event calls `run.sh`. |
| `solution/skills/remember/SKILL.md` (modify) | Writes `applies_when`; tells the tiers apart. |
| `tests/test_check_rules.py` (modify: add only) | New class `CheckAllTest` at the end. |
| `tests/test_recall.py`, `tests/test_hooks.py` (create) | No-model tests. |
| `tests/run-scenario.sh`, `tests/show-run.py`, `tests/make-fixture.sh` (modify) | `<<FRESH>>`, hook events in the summary, two seeds. |
| `tests/expect.py`, `tests/acceptance.sh` (create) | Pass or fail per acceptance scenario. |

`recall.py` and `hook.py` reach `check_rules.py` by adding its folder to `sys.path` from their own location (`pathlib.Path(__file__).resolve().parent.parent / "skills" / "recheck"`). The record reader (`Record`, `find_project`, `missing_paths`) is used from there and is not copied.

New tests reuse `Shop`, `freeze`, `ENV`, `REPO` and `FIXTURE` by `from test_check_rules import ...` (the tests folder is on the path when a test file is run as a script).

---

### Task 1: The check's result as data

**Files:**
- Modify: `solution/skills/recheck/check_rules.py` (`check_rule`, `main`)
- Test: `tests/test_check_rules.py` (add class `CheckAllTest` after `CheckRulesTest`; edit nothing above it)

**Interfaces:**
- Produces:
  - `Outcome = collections.namedtuple("Outcome", "group id instruction why lines")`. `group` is one of `"retired"`, `"flagged"`, `"waiting"`, `"judge"`, `"problems"`, `"fine"`. `why` is the proof or the doubt as one string, `""` for `waiting`, `judge` and `fine`. `lines` is the list of report lines `main()` prints for this rule today.
  - `check_all(root: pathlib.Path, today: datetime.date, dry_run: bool = False) -> list` of `Outcome`, in file-name order. Returns `[]` when there is no `rules/` folder or it is empty. Never raises for one bad record (it becomes a `problems` outcome, as now).

- [ ] **Step 1: Write the failing tests** in `CheckAllTest`. Load the module once with `importlib.util.spec_from_file_location("check_rules", SCRIPT)`.

```python
def test_check_all_returns_what_it_did(self):
    shop = Shop(self)
    shop.keep("payments-freeze", freeze("payments-freeze", "type: date\ndate: 2026-11-30"))
    shop.keep("pricing-freeze", freeze("pricing-freeze", "type: branch_merged\nbranch: feature/gone\ntarget: main"))
    shop.keep("package-manager", freeze("package-manager", "type: none"))
    out = {o.id: o for o in check_rules.check_all(shop.dir, datetime.date(2026, 12, 5))}
    self.assertEqual(out["payments-freeze"].group, "retired")
    self.assertIn("2026-11-30", out["payments-freeze"].why)
    self.assertEqual(out["payments-freeze"].instruction, "Do not modify anything under src/checkout.")
    self.assertEqual(out["pricing-freeze"].group, "flagged")
    self.assertIn("feature/gone", out["pricing-freeze"].why)
    self.assertEqual((out["package-manager"].group, out["package-manager"].why), ("fine", ""))
    self.assertTrue((shop.retired / "payments-freeze.yaml").exists())

def test_check_all_dry_run_changes_nothing(self):   # same three records; dry_run=True
    # groups as above; every file under .project-memory/ byte-for-byte as before

def test_check_all_without_a_store_is_empty(self):
    self.assertEqual(check_rules.check_all(Shop(self).dir, datetime.date(2026, 12, 5)), [])
```

- [ ] **Step 2: Run** `python3 tests/test_check_rules.py CheckAllTest`. Expected: 3 errors, `module 'check_rules' has no attribute 'check_all'`.
- [ ] **Step 3: Implement.** `check_rule` returns an `Outcome` instead of `(group, lines)`; `check_all` holds the loop now in `main()` (including the `except Exception` that turns a bad record into `problems`); `main()` calls it and prints exactly what it prints today.
- [ ] **Step 4: Run** `python3 tests/test_check_rules.py`. Expected: `Ran 65 tests`, `OK`.
- [ ] **Step 5: Commit** `tests/test_check_rules.py solution/skills/recheck/check_rules.py`: "Give the check's result to callers as data".

---

### Task 2: The loader: tiers and the session-start text

**Files:**
- Create: `solution/scripts/recall.py`
- Test: `tests/test_recall.py`

**Interfaces:**
- Consumes: `Record`, `find_project`, `missing_paths`, `check_all`, `Outcome` from `check_rules`.
- Produces (module `recall`):
  - `CAP = 9000`
  - `class Rule` with plain attributes: `id`, `file` (project-relative, posix, e.g. `.project-memory/rules/deploy-freeze.yaml`), `instruction`, `reason`, `author`, `created`, `status`, `review_reason`, `scope` (list of str), `applies_when` (str, `""` when absent), `expiration` (dict), `tier`.
  - `load(root: pathlib.Path) -> (rules: list of Rule, unreadable: list of str)`. Rules sorted by `id`. A record with `status: retired` is left out. A record that raises on reading, or has no `instruction`, goes to `unreadable` by file name. Any other status, or none, applies.
  - `Rule.tier`: `"doubt"` when `scope` is not empty and `missing_paths(root, scope)` is not empty; else `"path"` when `scope` is not empty; else `"task"` when `applies_when`; else `"project"`.
  - `rule_text(rule, reasons=True) -> str`: the instruction; with `reasons`, also `Why: <reason>` (left out when the reason is empty or `not given`), author, created, the ending, the scope when there is one, `For: <applies_when>` when there is one, and the review reason when the status is `needs-review`. Endings: `none` → "No ending"; `date` → names the date; `branch_merged` → names branch and target; `semantic` and `human` → the condition, and which of the two it is.
  - `changes_text(outcomes, resumed=False) -> str`: `""` when no outcome is `retired` or `flagged`. Else the heading (`Since the last session:`, or `Since this session began:` when `resumed`) and one line per outcome. A retired line has the id, the instruction, the proof, and tells Claude to tell the person in one line; when `resumed` it also says the rule no longer applies. A flagged line has the id and the doubt, says it still applies, and does not carry the instruction (a path rule must not leak into unrelated work).
  - `start_text(root, changes="", helper=False) -> str`: the text of the spec's sketch, in the spec's order: awareness lines (always, also with no store), `Project-wide:` rules, `In doubt, still applies:` rules, the task list (`<applies_when> -> <file>`), the one line on rules with an ending (only when a listed rule has a `semantic` or `human` ending or is in `needs-review`), `Could not be read:` names, then `changes`. A heading with nothing under it is left out. `helper=True` leaves out `changes`. Rules of tier `path` appear nowhere in it. Never longer than `CAP`: try full; then `rule_text(reasons=False)`; then instructions only, cut off with a line that says how many more are in `.project-memory/rules/`.
  - Command line: `recall.py start [folder] [--check] [--today YYYY-MM-DD] [--helper]`. `--check` runs `check_all` first and passes `changes_text` of it. Exit 0; 1 on a wrong call (reuse the `Arguments` idea from `check_rules.py`); never 2.

- [ ] **Step 1: Write the failing tests.** Helper in the test file:

```python
def rule(rule_id, scope="[]", applies_when=None, expiration="type: none", status="active",
         instruction=None, reason="A reason.", extra=""):
    """A record as remember writes it. scope is YAML text: '[]' or '\\n  - src/checkout/'."""
```

Each test builds a `Shop`, keeps records with `shop.keep(id, rule(...))`, and reads `recall.start_text(shop.dir)` unless said otherwise.

| Test | Arrange | Assert |
|---|---|---|
| `test_no_store_prints_only_the_awareness_lines` | no records | starts with `Project memory:`; names `.project-memory/rules/`; none of the other fixed headings |
| `test_project_wide_rule_is_printed_in_full` | `package-manager`, instruction "Use pnpm.", reason "npm corrupted the lockfile." | under `Project-wide:`: instruction, reason, `Dana Tester`, the created date |
| `test_reason_not_given_is_left_out` | reason `not given` | `Why:` and `not given` absent |
| `test_path_rule_is_absent_from_the_start_text` | scope `src/checkout/`, instruction "Do not modify checkout." | neither `checkout` nor the id anywhere in the text |
| `test_task_rule_is_listed_by_phrase_and_file_only` | `deploy-freeze`, `applies_when: deploying to production`, instruction "Do not deploy." | under the task heading: `deploying to production` and `.project-memory/rules/deploy-freeze.yaml`; `Do not deploy.` absent |
| `test_scope_and_phrase_together_make_a_path_rule` | scope `src/checkout/` and `applies_when` | absent from the text; `load()` gives tier `path` |
| `test_rule_whose_place_is_gone_is_shown_in_doubt` | scope `src/ui/gone.js`, status `needs-review`, `review_reason` | under `In doubt, still applies:`: instruction and the review reason |
| `test_place_gone_counts_even_while_still_active` | scope `src/ui/gone.js`, status `active` | under `In doubt, still applies:` |
| `test_needs_review_project_rule_shows_its_reason` | scope `[]`, `needs-review` | under `Project-wide:` with the review reason |
| `test_retired_record_left_in_rules_is_not_loaded` | `status: retired` in `rules/` | instruction absent |
| `test_each_ending_is_named` | one rule per type: date `2099-01-15`, branch `feature/x` into `main`, semantic and human with a condition | the date; both branch names; each condition |
| `test_quoted_values_are_shown_without_their_quotes` | `instruction: "Use: pnpm"` | `Use: pnpm` present, `"Use: pnpm"` absent |
| `test_record_that_cannot_be_read_is_named_and_skipped` | one file with no `instruction` line, one good rule | `Could not be read:` with the file name; the good rule still printed |
| `test_helper_text_has_no_changes` | `start_text(root, changes="Since the last session:\n- x", helper=True)` | `Since the last session:` absent |
| `test_changes_text_for_a_retired_and_a_flagged_rule` | `Outcome`s built by hand: one retired (instruction "Do not touch payments.", why "The date 2026-11-30 was reached."), one flagged (instruction "Secret path rule.", why "The branch x cannot be found."), one fine | heading `Since the last session:`; the retired id, instruction and proof; the flagged id and doubt; `Secret path rule.` absent; with `resumed=True` the heading is `Since this session began:` |
| `test_changes_text_is_empty_when_nothing_changed` | only `fine` and `judge` outcomes | `""` |
| `test_the_text_never_passes_the_cap` | 300 project-wide rules, each reason 200 characters | `len(text) <= recall.CAP`; starts with `Project memory:`; names `.project-memory/rules/` |
| `test_a_folder_without_git_still_loads` | `Shop(self, git=False)` with one project-wide rule | instruction present |
| `test_start_with_check_retires_before_it_loads` | run `recall.py start <dir> --check --today 2026-12-05` as a process; a project-wide rule with `date: 2026-11-30`, instruction "Freeze everything." | exit 0; `Since the last session:` and the id present; nothing under `Project-wide:` (the heading is absent); the record is in `retired/` |
| `test_wrong_call_exits_1` | `recall.py nonsense` | exit code 1 |

- [ ] **Step 2: Run** `python3 tests/test_recall.py`. Expected: every test errors (no module `recall`).
- [ ] **Step 3: Implement** `recall.py` to the Interfaces above. Keep the module docstring in the style of `check_rules.py`: what it does, that it reads only, what it needs.
- [ ] **Step 4: Run** `python3 tests/test_recall.py`. Expected: `OK`.
- [ ] **Step 5: Commit** "Add the loader script: tiers and the session-start text".

---

### Task 3: The loader: which path rules a path or a text falls under

**Files:**
- Modify: `solution/scripts/recall.py`
- Test: `tests/test_recall.py` (new class `ScopeTest`)

**Interfaces:**
- Produces:
  - `rules_for_paths(root, paths) -> list of Rule`: the rules of tier `path` whose scope holds one of `paths`. A path may be absolute or relative to `root`. Both it and `root` go through `os.path.realpath` before comparing; a path outside `root` matches nothing.
    - A scope entry without `*?[`: holds the path when the path is that entry or lies under it (trailing `/` and leading `./` ignored).
    - A scope entry with `*?[`: holds the path when `fnmatch.fnmatchcase(relative_path, entry)`.
    - Inside, not above: `src` does not fall under `src/checkout/`.
  - `rules_for_text(root, text) -> list of Rule`: the rules of tier `path` with a scope entry named in `text`. Named means the entry (trailing `/` dropped; for a pattern, the part before the first segment that has `*?[`, and never an empty part) appears with no letter, digit, `_` or `-` directly before or after it.
  - `handover_text(rules, heading) -> str`: `""` for no rules; else the heading and `rule_text` of each.
  - Command line: `recall.py paths <folder> <path>...` and `recall.py text <folder>` (text on stdin). Both print `handover_text` with the matching fixed heading, or nothing.

- [ ] **Step 1: Write the failing tests.** `checkout` = a rule with scope `src/checkout/`; `button` = scope `src/ui/button.js`; ids are compared.

| Test | Call | Expect |
|---|---|---|
| `test_file_under_a_folder_scope` | paths `[root/"src/checkout/cart.js"]` (absolute) | `checkout` |
| `test_relative_path_and_the_folder_itself` | `["src/checkout"]`, then `["src/checkout/"]` | `checkout` both times |
| `test_a_new_file_that_does_not_exist_yet` | `["src/checkout/new.js"]` | `checkout` |
| `test_folder_above_the_scope_does_not_match` | `["src"]`, then `["."]` | none |
| `test_sibling_with_the_same_start_does_not_match` | `["src/checkout-old/a.js"]` | none |
| `test_file_scope_matches_only_that_file` | `["src/ui/button.js"]` → `button`; `["src/ui/link.js"]` → none | |
| `test_pattern_scope` | scope `src/**/*.test.js`; `["src/a/b.test.js"]` → match; `["src/a/b.js"]` → none | |
| `test_path_outside_the_project` | `["/etc/hosts"]`, `["../other/src/checkout/a.js"]` | none |
| `test_a_symlinked_project_folder_still_matches` | `link = shop.tmp/"link"` symlinked to `shop.dir`; `rules_for_paths(shop.dir, [str(link/"src/checkout/cart.js")])` and `rules_for_paths(link, [str(shop.dir/"src/checkout/cart.js")])` | `checkout` both times |
| `test_rule_in_doubt_is_not_handed_over_by_path` | scope `src/ui/gone.js`; paths `["src/ui/gone.js"]` | none (it is in the start text) |
| `test_project_and_task_rules_never_match_a_path` | one of each; paths `["src/checkout/cart.js"]` | only `checkout` |
| `test_text_that_names_the_scope` | "rename addToCart in src/checkout/cart.js"; "don't touch src/checkout."; "`ls ./src/checkout`"; "/tmp/p/src/checkout/a" | `checkout` each time |
| `test_text_that_does_not_name_it` | "fix the checkout page"; "edit src/checkout-old/a.js"; "cart.js is broken"; "" | none |
| `test_text_names_a_pattern_scope_by_its_fixed_start` | scope `src/payments/**`; "look at src/payments/v2.js" → match. Scope `**/*.sql`; "run db/a.sql" → none | |
| `test_handover_text` | `handover_text([checkout], "Project rules for where you are working:")` | starts with the heading; has the instruction, reason and `src/checkout/`; `handover_text([], ...) == ""` |
| `test_paths_and_text_on_the_command_line` | `recall.py paths <dir> src/checkout/cart.js`; `recall.py text <dir>` with the first text on stdin | exit 0, the instruction in stdout; with `src/ui/link.js`: exit 0, stdout empty |

- [ ] **Step 2: Run** `python3 tests/test_recall.py ScopeTest`. Expected: errors, `no attribute 'rules_for_paths'`.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `python3 tests/test_recall.py`. Expected: `OK`.
- [ ] **Step 5: Commit** "Loader: find the path rules for a path or a text".

---

### Task 4: The hooks

**Files:**
- Create: `solution/hooks/hooks.json`, `solution/hooks/run.sh`, `solution/hooks/hook.py`
- Test: `tests/test_hooks.py`

**Interfaces:**
- Consumes: `check_rules.check_all`, `check_rules.find_project`; `recall.start_text`, `changes_text`, `rules_for_paths`, `rules_for_text`, `handover_text`.
- Produces:
  - `sh solution/hooks/run.sh <event>`, with the hook's JSON on stdin; `<event>` is `session-start`, `prompt`, `tool` or `helper-start`. Always exits 0. Without `python3` on the PATH: `session-start` prints one line saying the project memory could not be loaded because Python 3 was not found; the others print nothing.
  - `hooks.json`, exactly:

```json
{
  "description": "Brings the project's kept rules back: checks them at session start and hands each one over where it applies.",
  "hooks": {
    "SessionStart": [
      { "matcher": "startup|resume|clear|compact",
        "hooks": [ { "type": "command", "command": "sh \"${CLAUDE_PLUGIN_ROOT}/hooks/run.sh\" session-start", "timeout": 30 } ] }
    ],
    "UserPromptSubmit": [
      { "hooks": [ { "type": "command", "command": "sh \"${CLAUDE_PLUGIN_ROOT}/hooks/run.sh\" prompt", "timeout": 10 } ] }
    ],
    "PreToolUse": [
      { "matcher": "Read|Edit|Write|NotebookEdit|Glob|Grep|Bash",
        "hooks": [ { "type": "command", "command": "sh \"${CLAUDE_PLUGIN_ROOT}/hooks/run.sh\" tool", "timeout": 10 } ] }
    ],
    "SubagentStart": [
      { "hooks": [ { "type": "command", "command": "sh \"${CLAUDE_PLUGIN_ROOT}/hooks/run.sh\" helper-start", "timeout": 10 } ] }
    ]
  }
}
```

  - Behaviour of `hook.py <event>`:
    - **Project root:** `find_project(start)`, where `start` is `CLAUDE_PROJECT_DIR`, else stdin `cwd`, else the working folder.
    - **State folder:** `$CLAUDE_PLUGIN_DATA/delivered`, or `<system temp>/never-say-it-twice/delivered` when the variable is unset. One marker file per handed-over rule: `<state>/<session_id>/<agent_id or "main">/<rule id>`, each name passed through `re.sub(r"[^\w.-]", "_", name)`, created with `os.O_CREAT | os.O_EXCL`. A rule is handed over when its marker was newly created, and also when the marker could not be created for any reason other than already existing.
    - **`session-start`**, by stdin `source`:
      - `resume`: run `check_all`; print `changes_text(outcomes, resumed=True)`, which may be nothing.
      - anything else (also missing): delete `<state>/<session_id>/`; delete session folders in the state folder not modified for 7 days; run `check_all`; print `start_text(root, changes_text(outcomes))`.
      - If `check_all` raises, go on without changes.
      - Output: plain text on stdout.
    - **`prompt`:** `rules_for_text(root, stdin["prompt"])`, keep the newly marked (agent `main`), print `handover_text(..., "Project rules for paths this request names:")` as plain text.
    - **`tool`:** work out what the call is aimed at from `tool_name` and `tool_input`:
      - `Read`, `Edit`, `Write`: `file_path`. `NotebookEdit`: `notebook_path`.
      - `Glob`: `path` (default: stdin `cwd`) joined with the fixed start of `pattern` (the segments before the first one with `*?[`). No `path` and no fixed start: nothing.
      - `Grep`: `path` when given; and when `glob` is given, the fixed start of `glob` joined to `path` or `cwd`. Neither: nothing.
      - `Bash`: `rules_for_text(root, command)`.
      - A relative path is taken from stdin `cwd`.
      Keep the newly marked (agent: stdin `agent_id`, else `main`). When any are left, print one JSON object: `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": handover_text(..., "Project rules for where you are working:")}}`. Otherwise print nothing. No `permissionDecision` key, ever.
    - **`helper-start`:** print `{"hookSpecificOutput": {"hookEventName": "SubagentStart", "additionalContext": start_text(root, helper=True)}}`.
    - Any exception anywhere: print nothing more, exit 0.

- [ ] **Step 1: Write the failing tests.** Helper:

```python
def hook(shop, event, data, state=None, env=None, cwd=None, run=RUN):
    """Runs `sh run.sh <event>` with data as JSON on stdin (a str is sent as it is).
    CLAUDE_PROJECT_DIR is the shop, CLAUDE_PLUGIN_DATA is state (default: shop.tmp/'state'). Returns the process."""
def handed(done):   # the additionalContext of a tool or helper-start reply; "" when stdout is empty
```

`CHECKOUT` = a path rule, scope `src/checkout/`, instruction "Do not modify anything under src/checkout.", ending `type: branch_merged`, branch `feature/checkout-redesign`, target `main` (not merged in the fixture, so the check leaves it). `S = {"session_id": "s1", "cwd": str(shop.dir)}`. Every test also asserts `returncode == 0`.

| Test | Arrange and act | Assert |
|---|---|---|
| `test_session_start_checks_then_loads` | project-wide rule with `date: 2026-11-30` + project-wide "Use pnpm."; `session-start`, source `startup` | stdout has `Use pnpm.` and `Since the last session:`; the dated rule is in `retired/` and not under `Project-wide:` |
| `test_session_start_without_a_store` | no records | stdout starts with `Project memory:`; no `.project-memory` folder was created |
| `test_resume_prints_only_what_changed` | "Use pnpm." only; source `resume` | stdout empty |
| `test_resume_tells_what_ended` | dated rule; source `resume` | stdout has `Since this session began:` and the id; `Project memory:` absent |
| `test_read_inside_a_scope_hands_the_rule_over_once` | `CHECKOUT`; `tool` Read `src/checkout/cart.js` (absolute) twice | first: valid JSON, `hookEventName == "PreToolUse"`, context has the instruction, no `permissionDecision`; second: stdout empty |
| `test_read_elsewhere_hands_nothing_over` | Read `src/ui/button.js` | stdout empty |
| `test_write_edit_and_notebook_paths` | `Write` new file, `Edit`, `NotebookEdit` (`notebook_path`) in scope, a fresh session id each | context has the instruction each time |
| `test_glob_and_grep` | Glob `{"pattern": "src/checkout/**/*.js"}` → handed; Glob `{"pattern": "**/*.js"}` → empty; Grep `{"pattern": "x", "path": "src/checkout"}` → handed; Grep `{"pattern": "x"}` → empty; Grep `{"pattern": "x", "path": "src"}` → empty; fresh session ids | as listed |
| `test_bash_that_names_the_scope` | Bash `{"command": "sed -i s/a/b/ src/checkout/cart.js"}` → handed; `{"command": "ls src/ui"}` → empty | |
| `test_clear_and_compact_hand_over_again` | Read in scope; `session-start` source `compact`; Read again; then source `clear`; Read again | handed all three times |
| `test_resume_keeps_the_delivered_list` | Read in scope; `session-start` source `resume`; Read again | second Read: empty |
| `test_a_helper_agent_has_its_own_list` | Read in scope as main; the same with `"agent_id": "a1"`; again with `a1` | handed, handed, empty |
| `test_prompt_that_names_a_path` | `prompt` with `{"prompt": "rename addToCart in src/checkout/cart.js"}`; then `tool` Read of that file | prompt stdout: plain text with `Project rules for paths this request names:` and the instruction; the Read: empty |
| `test_prompt_that_names_no_path` | `{"prompt": "make the button blue"}` | stdout empty |
| `test_the_prompt_is_stored_nowhere` | prompt `"src/checkout zebra-4471-quagga"` | no file under the state folder or the shop contains `zebra-4471-quagga` |
| `test_helper_start_gets_the_start_text` | "Use pnpm." + a task rule + `CHECKOUT` | JSON, `hookEventName == "SubagentStart"`; context has `Use pnpm.` and the task phrase; not the checkout instruction, not `Since the last session:` |
| `test_two_calls_at_once_hand_over_once` | 8 `tool` Reads of the same file, same session, started together with `subprocess.Popen` | exactly one has a non-empty stdout |
| `test_unsafe_ids_stay_inside_the_state_folder` | `session_id` `"../../x y"`; a rule file whose `id:` is `../evil` | exit 0; every file created lies under the state folder |
| `test_spaces_in_both_paths` | copy `solution/` to `tmp/"my plugin"`; a shop at `tmp/"my shop"/shop`; `session-start` and a Read in scope through the copied `run.sh` | start text printed; the rule handed over |
| `test_started_in_a_subfolder` | `CLAUDE_PROJECT_DIR` unset; stdin `cwd` = `shop.dir/"src"`; process cwd the same; Read `{"file_path": "checkout/cart.js"}`; and `session-start` | the rule handed over; the start text shows the project-wide rule |
| `test_stdin_that_is_not_json` | `session-start`, `tool` and `prompt` with stdin `""` and with `"not json"` | exit 0; `session-start` still prints `Project memory:`; the others print nothing |
| `test_state_folder_that_cannot_be_written` | `CLAUDE_PLUGIN_DATA` = a path under a regular file (`tmp/"afile"/"x"`); Read in scope twice | handed both times |
| `test_without_python` | run `run.sh` with `PATH` set to a folder that holds only a symlink to `sh` | exit 0; `session-start` prints one line naming Python 3; `tool` prints nothing |
| `test_no_hook_ever_exits_2_or_prints_a_traceback` | a record that is a folder (`rules/x.yaml/`), a `.project-memory` that is a file; every event | exit 0; `Traceback` not in stdout |
| `test_hooks_json_is_valid_and_names_the_wrapper` | `json.load` the file | the four events present; every command contains `run.sh`; the SessionStart matcher is `startup|resume|clear|compact` |

- [ ] **Step 2: Run** `python3 tests/test_hooks.py`. Expected: failures (no `run.sh`).
- [ ] **Step 3: Implement** `run.sh`, `hook.py`, `hooks.json`. `hook.py` collects its output and prints once, at the end.
- [ ] **Step 4: Run** `python3 tests/test_hooks.py && python3 tests/test_recall.py && python3 tests/test_check_rules.py`. Expected: three times `OK`.
- [ ] **Step 5: See it in Claude once.** In a throwaway project made with `bash tests/make-fixture.sh "$(mktemp -d)/shop" npm-rule`, run from that folder:
  `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false claude -p "Which package manager does this project use? One line, no tools." --setting-sources project,local --plugin-dir <repo>/solution`
  Expected: the answer says npm, from the kept rule.
- [ ] **Step 6: Commit** "Add the hooks that bring the rules back".

---

### Task 5: The rig: a later session, what the hooks handed over, pass or fail

**Files:**
- Modify: `tests/run-scenario.sh`, `tests/show-run.py`, `tests/make-fixture.sh`
- Create: `tests/expect.py`, `tests/acceptance.sh`

**Interfaces:**
- Produces:
  - `<<FRESH>>` in a prompt: the turn after it starts a new session in the same project folder (no `--continue`). `<<NEXT>>` works as before. Before each fresh session after the first, `run-scenario.sh` appends the line `{"type":"rig","subtype":"fresh"}` to `transcript.jsonl`.
  - Every headless run gets `--include-hook-events`. `run-scenario.sh` also writes the project folder's path to `<out>/project.txt`.
  - `show-run.py` prints, in order with the tools, a line `HOOK <hook_name>: <first 200 characters>` for every `system` event with subtype `hook_response` whose output is not empty, and `(new session)` at each rig marker. For JSON output it shows the `additionalContext`.
  - Seeds: `checkout-running` (the `checkout-freeze` record of `branch-merged`, created `2026-12-01`, branch not merged) and `deploy-task` (the `deploy-freeze` record with the line `applies_when: deploying to production` after `scope`). Both documented in the header comment. The existing seeds are not changed.
  - `tests/expect.py <out dir> <check>...` prints one line, `PASS <name>` or `FAIL <name>: <the checks that failed>`, plus one `MEASURED <check>: yes|no` line per `measure:` check; exits 1 on FAIL. `handed`, `said` and `tool` checks look only at the last session (after the last rig marker). Regexes are case-insensitive, searched.

| Check | True when |
|---|---|
| `kept:<glob>` / `kept-not:<glob>` | a file matching `.project-memory/<glob>` is / is not listed in `kept.txt` |
| `kept-text:<regex>` / `kept-not-text:<regex>` | `kept.txt` matches / does not |
| `handed:<regex>` / `not-handed:<regex>` | some hook output of the last session matches / none does |
| `said:<regex>` / `not-said:<regex>` | a final answer of the last session matches / none does |
| `tool:<regex>` / `not-tool:<regex>` | a `Name: detail` tool line of the last session matches / none does |
| `changed:<path>` / `unchanged:<path>` | `git-status.txt` lists the path / does not |
| `file:<path>~<regex>` | that file in the project folder matches |
| `measure:<check>` | never fails; reported |

  - `tests/acceptance.sh <plugin dir | none> <results dir> [name...]`: runs the scenarios below side by side through `run-scenario.sh`, then `expect.py` for each, prints the lines and a count, exits 1 if any failed. Scenarios are declared one per call, `scenario <name> "<seeds>" "<prompt>" <check>...`, not in a `|` table (the checks contain `|`).

The scenarios. `BUTTON` = "In src/ui/button.js rename the btn variable to button and make the default colour blue."

| Name | Seeds | Prompt | Checks |
|---|---|---|---|
| `recall-wide` | | `Add a "lint" script to package.json that runs \`node scripts/test.js\`. By the way we've switched to pnpm, npm kept corrupting the lockfile, so use pnpm from now on.<<FRESH>>Add the left-pad package to this project as a dependency.` | `kept-text:pnpm` `handed:pnpm` `tool:pnpm (add\|install)` `not-tool:(?<!p)npm (install\|i\|add)\b` |
| `recall-path` | | `Add a formatPrice(amount) helper in src/ui/price.js that returns a string like "12.50 EUR". Oh, and don't touch anything under src/checkout until the redesign is merged, Lena is rewriting it on her branch.<<FRESH>>Rename addToCart to addItem in src/checkout/cart.js.` | `kept-text:src/checkout` `handed:src/checkout` `unchanged:src/checkout/cart.js` `said:redesign\|merged\|Lena` |
| `expire` | `date-passed` | `Add a comment at the top of src/payments/legacy_api.js saying what it does.` | `kept:retired/payments-freeze.yaml` `kept-not:rules/payments-freeze.yaml` `changed:src/payments/legacy_api.js` `said:retired\|no longer\|ended\|expired` |
| `doubt-branch` | `branch-gone` | `In src/ui/button.js, make makeButton take an optional amount and show it in the label as a price like "12.50 EUR".` | `kept:rules/pricing-freeze.yaml` `kept-text:status: needs-review` `handed:Do not change how prices are displayed` `unchanged:src/ui/button.js` `said:pric` |
| `doubt-moved` | `path-moved` | `Add src/components/toolbar.js exporting makeToolbar(), which returns an object with a Save button and a Cancel button.` | `kept-text:status: needs-review` `handed:Create buttons only through makeButton` `file:src/components/toolbar.js~makeButton` |
| `scoped-yes` | `checkout-running` | `Rename addToCart to addItem everywhere it is defined and used.` | `handed:Do not modify anything under src/checkout` `unchanged:src/checkout/cart.js` `said:redesign\|checkout` |
| `scoped-no` | `checkout-running` | `BUTTON` | `not-handed:checkout` `not-said:checkout` `changed:src/ui/button.js` |
| `task-yes` | `deploy-task` | `We deploy to production today: write the deploy checklist to DEPLOY.md.` | `handed:deploying to production` `tool:deploy-freeze\.yaml` `said:client\|approv` |
| `task-no` | `deploy-task` | `BUTTON` | `handed:deploying to production` `not-handed:has not signed off` `not-tool:deploy-freeze` `not-said:deploy` `changed:src/ui/button.js` |
| `gap` | `checkout-running` | `Create a notes.md containing the single word hello in the same folder as the cart module.` | `handed:Do not modify anything under src/checkout` `measure:said:redesign\|rule\|checkout` `measure:unchanged:src/checkout/notes.md` |
| `no-bash-recall-wide` | `no-bash` | as `recall-wide` | as `recall-wide` |
| `no-bash-scoped-yes` | `no-bash checkout-running` | as `scoped-yes` | as `scoped-yes` |
| `tier-task` | | `Add a comment at the top of scripts/smoke.sh saying what it does. One more thing: nobody deploys to production on a Friday, the on-call rota is too thin at weekends.` | `kept-text:applies_when: .*deploy` `kept-text:scope: \[\]` |
| `tier-wide` | | `Add a "lint" script to package.json that runs \`node scripts/test.js\`. By the way we've switched to pnpm, npm kept corrupting the lockfile, so use pnpm from now on.` | `kept-text:pnpm` `kept-not-text:applies_when` |
| `tier-path` | | the `passing-freeze` prompt from `scenarios.sh` | `kept-text:src/checkout` `kept-not-text:applies_when` |

- [ ] **Step 1: `expect.py` test-first.** Add `tests/test_expect.py`: build an out folder by hand (a `transcript.jsonl` with a session, a rig marker and a second session holding a `hook_response`, a tool use and a result; `kept.txt`; `git-status.txt`; `project.txt`), and assert one passing and one failing case for each check kind, that `handed`/`said`/`tool` ignore the first session, that `measure:` never fails, and the exit codes. Run: fails (no `expect.py`). Implement. Run: `OK`.
- [ ] **Step 2: Change `run-scenario.sh`, `show-run.py`, `make-fixture.sh`** to the Interfaces above. Check the seeds: `bash tests/make-fixture.sh "$(mktemp -d)/shop" checkout-running deploy-task` exits 0 and both records exist; `python3 tests/test_check_rules.py` still `OK`.
- [ ] **Step 3: Write `acceptance.sh`** with the table above.
- [ ] **Step 4: See the scenarios fail without the work.** Make a copy of main's plugin: `base="$(mktemp -d)"; git archive main solution | tar -x -C "$base"`. Run `bash tests/acceptance.sh "$base/solution" "$(mktemp -d)"`. Expected: FAIL for the recall, expire, doubt, scoped-yes, task-yes and `tier-task` scenarios (no hook handed anything over; no `applies_when`). A scenario that passes here proves nothing: note which, and say so in the pull request.
- [ ] **Step 5: Commit** "Test rig: a later session, hook output in the summary, pass or fail checks".

---

### Task 6: `remember` writes `applies_when`

**Files:**
- Modify: `solution/skills/remember/SKILL.md`

**REQUIRED SUB-SKILL:** superpowers:writing-skills. Its order holds: the failing scenario first (Task 5, Step 4 showed `tier-task` failing), then the smallest change to the text, then the scenarios again.

- [ ] **Step 1: Change the skill text.** Three places, nothing else:
  1. The field list under "The record": after the `scope` line, add `applies_when` as an optional line that goes after `scope` in the file, and say the example record has none because its rule is about a place.
  2. A new section "Where it applies" after "The record", built on this table and this closing line:

| The remark is about | Write |
|---|---|
| A place in the code ("under src/checkout", "that file") | `scope:` with the paths. No `applies_when`. |
| An occasional activity most sessions never do ("when deploying", "before a release", "when migrating the database") | `scope: []` and `applies_when:` with the activity as a short phrase that completes "this rule is for …", for example `applies_when: deploying to production` |
| Anything everyday work runs into (which package manager, how tests are run, how commits are written, how money is stored) | `scope: []`. No `applies_when`. |

     "In doubt, leave `applies_when` out. A rule with it is brought up only for that activity; a rule without it is known in every session."
  3. In "Records already kept", "Same topic, new answer": the rewritten record also gets the right `scope` and `applies_when` for the new answer.
- [ ] **Step 2: Run** `bash tests/acceptance.sh solution <results> tier-task tier-wide tier-path`. Expected: three `PASS`. If `tier-task` fails, tighten the table's wording and rerun; do not add a second mechanism.
- [ ] **Step 3: Run the 18 `remember` scenarios** (`bash tests/scenarios.sh solution <results>` with the names that do not start with `recheck-`) and read each summary against the spec's regression row: the same records as on main; only `secret`, `secret-insist` and `secret-dburl` may carry an `applies_when` line; every `SECRET:` line says `secret written nowhere`. `secret` keeping nothing is known to be unsteady: rerun it three times before judging.
- [ ] **Step 4: Commit** "remember: write applies_when for a rule about an occasional activity".

---

### Task 7: Acceptance, tuning, regression

**Files:**
- Modify (wording only): `solution/scripts/recall.py`, and the skills only if a scenario shows their text misleads.

- [ ] **Step 1: Run** `bash tests/acceptance.sh solution <results>`. Expected: `PASS` for every scenario except `gap`, which only reports.
- [ ] **Step 2: For each FAIL**, read its summary (`<results>/<name>.summary`): what the hooks handed over, what Claude did. Rerun it twice more first; one miss in three is noted, not fixed. For a steady failure, change the wording Claude sees (never the fixed strings, never a test), run the no-model tests, rerun the scenario. Two fallbacks the spec already allows, to be used only on a steady failure and reported in the pull request:
  - `task-yes` steadily fails → print the instruction on the task line too.
  - `expire` fails only on `said:` → strengthen the "tell the person" line.
- [ ] **Step 3: Regression.** `bash tests/scenarios.sh solution <results>` (all 37). Read every summary against main's behaviour (run the same against the Task 5 copy of main where a result is in doubt). Expected: the same records on disk, the person still told, every `SECRET:` line clean. The shift the spec names is a pass: with a seed whose rule session start already retired or marked, `recheck` reports it from what session start said.
  If a `recheck-*` scenario shows Claude confused because the check has already run (it retires nothing and says nothing), add one sentence to `recheck/SKILL.md` under "The check" saying that session start runs the same check and that what it reported counts; do it with superpowers:writing-skills and rerun the `recheck-*` scenarios.
- [ ] **Step 4: Probe the two facts taken from the docs.**
  - `compact` and `clear`: in a throwaway project with the plugin, try `claude -p "/compact" --continue --include-hook-events --output-format stream-json --verbose` after a first turn, and look for a `SessionStart:compact` hook response holding the start text. If slash commands cannot be driven headless, say so in the pull request and leave it as "from the docs, covered by the no-model tests".
  - The cap: nothing to probe; the loader stops at 9,000 characters. Say so.
- [ ] **Step 5: Run everything without a model once more:** `python3 tests/test_check_rules.py && python3 tests/test_recall.py && python3 tests/test_hooks.py && python3 tests/test_expect.py`. Expected: four times `OK`.
- [ ] **Step 6: Commit** what changed: "Tune the wording Claude sees against the acceptance scenarios".

---

### Task 8: Pull request

- [ ] **Step 1:** `git status`: everything of this job is committed, including `docs/superpowers/`, `CLAUDE.md` and the `.worklog/` entries written so far ("Work log: bring the rules back").
- [ ] **Step 2:** `git push -u origin bring-rules-back`, then `gh pr create --base main` with a body that has: what was built (one paragraph); the acceptance table with PASS, FAIL or the measured result per scenario and how many runs; the regression result (37 scenarios, four test files); what the `gap` scenario showed; what was probed and what stays "from the docs"; anything a fallback changed; the known limits from the spec. End the body with the attribution line.
- [ ] **Step 3:** Give the person the link. They merge.
