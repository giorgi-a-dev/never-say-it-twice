# Keep The Instructions Clean Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One active representation of each piece of project knowledge: a new answer replaces the old record in one writer operation that files the old one in `retired/`, an outdated or ended line in a project instruction file is removed by a visible edit, and a lesson of Claude's never silently replaces what a person said.

**Architecture:** Claude judges meaning at the save, guided by the `remember` skill and shown the kept records and the list of instruction files by `facts.sh`. The writer (`solution/scripts/memory.py`) backs it with plain checks: filing on change, a `replace` verb, an authority refusal, length limits and an exact-repeat net. The tool hook answers `ask` to a change of an instruction file, or a `retire` of a person's record, in a turn where a lesson of Claude's was kept.

**Tech Stack:** Python 3.7+ standard library, POSIX sh, bash test rig, headless `claude -p`.

**Spec:** `docs/superpowers/specs/2026-12-07-keep-instructions-clean-design.md`

## Global Constraints

- Python 3.7+, standard library only. No PyYAML, no jq, no Node in the shipped plugin.
- `memory.py` is the only code that changes `.project-memory/`. Plugin code never writes an instruction file (`CLAUDE.md`, `CLAUDE.local.md`, `.claude/rules/`); the secret sweep still does not clean them.
- A writer refusal changes nothing on disk, is one line, exits 1, and never holds a value from a record: only names, field names and numbers.
- Every hook exits 0 and prints no traceback, whatever goes wrong.
- No model call from plugin code, no scan of the transcript beyond what the secret guard already does, no new persistent state but empty marker files in the plugin's state folder.
- `recheck/SKILL.md` is not changed. `remember/SKILL.md` is changed with `superpowers:writing-skills`: scenarios run on the plugin before the change, then after.
- Tests are written first and seen to fail. Made-up secrets in tests are built at run time by joining pieces.
- Commits use the repository's configured Git identity (no `--author`, no `-c user.email=`), and end with the Co-Authored-By line your own session gives.
- When a code change alters behaviour described in `docs/`, the docs change in the same task (Task 8 collects what is left).

## Review Focus

- A `keep` whose changed instruction holds a secret: the refusal must name the line of the text Claude sent (not a line of the filed copy), and nothing is filed. Test in Task 1.
- An old record written by hand with no `status` line, replaced through the writer: it is still filed, with the four retired lines at its end. Test in Task 1.
- `replace` of a record that sits in `needs-review`: the filed copy loses its `review_reason` line, like `retire` does. Test in Task 2.
- A person's `keep` over a lesson of Claude's (the reverse of the authority refusal) must pass, and a record with no `author` line counts as a person's. Tests in Task 3.
- A `retire` of a lesson of Claude's own in a turn that has the lesson marker: no `ask`, it is approved as before. Test in Task 4.

---

### Task 0: Commit what is already there

- [ ] **Step 1: Commit the design, this plan and the work log entries that are untracked**

```bash
git add docs/superpowers/specs/2026-12-07-keep-instructions-clean-design.md docs/superpowers/plans/2026-12-07-keep-instructions-clean.md .worklog/
git commit -m "Design and plan: keep the instructions clean"
```

Expected: `git status --short` prints nothing.

---

### Task 1: The writer files the earlier version when a rule changes

**Files:**
- Modify: `solution/scripts/memory.py` (`FIELDS`, `keep`, new helpers), its module docstring
- Test: `tests/test_memory.py`
- Docs: `docs/rule-records.md` ("The three states", "Changing a record")

**Interfaces:**
- Produces (used by Tasks 2 and 3):
  - `memory.FILED = ("instruction", "scope", "applies_when", "expiration")`
  - `memory._same_words(a: str, b: str) -> bool`: equal after casefold, runs of white space made one space, and closing `. ! ; : ,` and spaces stripped.
  - `memory._checked(root, text, known) -> known`: the guard's check that `save` does today, taken out of it; raises `Refused` with the same text. `save` calls it.
  - `memory._file_earlier(root, old_path, new_id, new_instruction, today, known) -> pathlib.Path`: writes the old record to `retired/` (place from `check_rules.free_place`) with its status lines replaced by the four lines below, and returns the place. `review_reason`, `retired`, `retired_reason` and `replaced_by` lines of the old text are dropped. An old text with no `status` line gets the four lines appended at its end.
  - `"replaced_by"` added to `memory.FIELDS`.
  - `keep` answers `Updated: <id> (changed: <keys>; the earlier version is in .project-memory/retired/<file name>).` when it filed, and `Updated: <id> (changed: <keys>).` as today when it did not.

The four lines, in this order:

```yaml
status: retired
retired: <today>
retired_reason: Replaced by <new id>: <new instruction>
replaced_by: <new id>
```

(`retired_reason` goes through `check_rules.yaml_text`, as in `retire`.)

- [ ] **Step 1: Write the failing tests** in `tests/test_memory.py`, replacing `test_keep_replaces_and_names_what_changed`:

```python
def test_keep_files_the_earlier_version_when_the_rule_changes(self):
    shop = Shop(self)
    old = record()  # "Use pnpm, never npm."
    self.answer(run(["keep", "package-manager"], old, cwd=shop.dir))
    new = record(instruction="Use yarn, never npm.")
    line = self.answer(run(["keep", "package-manager"], new, cwd=shop.dir))
    self.assertEqual(line, "Updated: package-manager (changed: instruction; the earlier version is in "
                           ".project-memory/retired/package-manager.yaml).")
    self.assertEqual((shop.rules / "package-manager.yaml").read_text(), new)
    today = datetime.date.today().isoformat()
    self.assertEqual((shop.retired / "package-manager.yaml").read_text(), old.replace(
        "status: active\n",
        "status: retired\nretired: %s\nretired_reason: Replaced by package-manager: Use yarn, never npm.\n"
        "replaced_by: package-manager\n" % today))

def test_keep_files_on_a_changed_scope_applies_when_or_ending(self):
    # one sub-test each: scope "[]" -> "\n  - src/"; an applies_when line added after scope;
    # expiration "type: none" -> "type: date\ndate: 2027-01-31". Each: one file in retired/,
    # the answer ends "; the earlier version is in .project-memory/retired/package-manager.yaml)."

def test_keep_updates_in_place_when_only_reason_author_or_created_change(self):
    # reason, author and created changed, one sub-test each: the answer is
    # "Updated: package-manager (changed: <key>)." and shop.retired does not exist

def test_spacing_case_and_closing_punctuation_are_no_change(self):
    # "Use pnpm, never npm." -> "use  PNPM, never npm" : in place, nothing filed

def test_a_second_change_the_same_day_is_filed_beside_the_first(self):
    # two changes: retired/ holds package-manager.yaml and package-manager-<today>.yaml

def test_a_changed_rule_with_a_secret_is_refused_by_its_own_line(self):
    # keep with instruction "Use the token %s." % TOKEN over an existing record:
    # exit 1, the answer starts "Not kept: line 2 holds", store(shop) is as before

def test_an_earlier_version_without_a_status_line_is_filed_too(self):
    # shop.keep("package-manager", record().replace("status: active\n", "")); then keep a changed one:
    # the filed copy ends with the four lines

def test_a_filing_that_cannot_finish_changes_nothing(self):
    # as test_retire_takes_the_new_copy_away_when_the_old_file_stays: make memory.save raise Refused
    # on its second call (the new record); memory.keep raises Refused and store(shop) is as before
```

- [ ] **Step 2: Run them and see them fail**

Run: `python3 -B tests/test_memory.py -k keep -k filed -k filing -k change 2>&1 | tail -5`
Expected: FAIL (the answer has no "earlier version", `retired/` is missing).

- [ ] **Step 3: Implement** `FILED`, `_same_words`, `_checked`, `_file_earlier` and the new `keep` in `solution/scripts/memory.py`.

Order inside `keep` when the record exists and a `FILED` part changed: form check, `_checked` on the new text, `_file_earlier`, `save` of the new text; when that `save` raises, the filed copy is unlinked and the refusal is passed on. A part changed means: for `instruction`, not `_same_words` of the two values; for the other three, the block's lines differ.

- [ ] **Step 4: Run the writer's tests**

Run: `python3 -B tests/test_memory.py 2>&1 | tail -3`
Expected: `OK`

- [ ] **Step 5: Bring `docs/rule-records.md` in line**: the `retired` row of "The three states" gains `replaced_by:`; "A new answer on the same topic" says the earlier version is filed in `retired/` and when; the `keep` row of the command table gives both answers.

- [ ] **Step 6: Commit**

```bash
git add solution/scripts/memory.py tests/test_memory.py docs/rule-records.md
git commit -m "Writer: file the earlier version when a rule changes"
```

---

### Task 2: The `replace` verb

**Files:**
- Modify: `solution/scripts/memory.py` (`replace`, `main`, `USAGE`, docstring), `solution/hooks/gate.py` (`WRITER_LINE`)
- Test: `tests/test_memory.py`, `tests/test_gate.py`, `tests/test_hooks.py`
- Docs: `docs/rule-records.md` (command table)

**Interfaces:**
- Consumes: `_checked`, `_file_earlier`, `keep` from Task 1.
- Produces:
  - `memory.replace(root, old_name: str, text: str, today, known=None) -> str`. The new id is the value of the text's `id` line. Same id as `old_name`: `return keep(root, old_name, text, today, known)`. Another id: refused when `rules/<old_name>.yaml` is missing (`no record named <old_name>.`), when the new id does not match `NEW_NAME`, or when `rules/<new id>.yaml` exists (`a record named <new id> is already kept. Change that one with keep, then end <old_name> with retire.`). Otherwise: form check, `_checked`, `_file_earlier(…, new_id, …)`, `save` the new record, `remove` the old file. A failing step undoes the ones before it. Answer: `Replaced: <old_name> by <new id>. The earlier version is in .project-memory/retired/<file name>.`
  - Command line: `memory.py replace <old name> [project folder]`, the new record on standard input. A refusal is prefixed `Not kept:`.
  - `gate.WRITER_LINE`'s verb group becomes `keep|replace|retire|review|activate`.

- [ ] **Step 1: Write the failing tests**

`tests/test_memory.py`:

```python
def test_replace_under_a_new_name(self):
    shop = Shop(self)
    old = record("use-npm", instruction="Use npm.")
    self.answer(run(["keep", "use-npm"], old, cwd=shop.dir))
    new = record("package-manager", instruction="Use pnpm, never npm.")
    line = self.answer(run(["replace", "use-npm"], new, cwd=shop.dir))
    self.assertEqual(line, "Replaced: use-npm by package-manager. The earlier version is in "
                           ".project-memory/retired/use-npm.yaml.")
    self.assertEqual(sorted(path.name for path in shop.rules.iterdir()), ["package-manager.yaml"])
    filed = (shop.retired / "use-npm.yaml").read_text()
    self.assertIn("retired_reason: Replaced by package-manager: Use pnpm, never npm.\n"
                  "replaced_by: package-manager\n", filed)
    self.assertIn("instruction: Use npm.\n", filed)

def test_replace_under_the_same_name_is_keep(self):
    # the answer starts "Updated: package-manager (changed: instruction; the earlier version"

def test_replace_refusals_change_nothing(self):
    # (a) old name missing; (b) the new id is already kept; (c) the new id is "Use_PNPM";
    # (d) a bad form (no instruction); (e) TOKEN in the new instruction ("Not kept: line 2 holds").
    # each: exit 1, the answer starts "Not kept: ", store(shop) is as before

def test_replace_files_a_record_in_review_without_its_review_reason(self):
    # old: status needs-review + "review_reason: Scope path gone." -> the filed copy has no review_reason line

def test_a_replace_that_cannot_finish_changes_nothing(self):
    # memory.remove raises Refused: memory.replace raises Refused, store(shop) is as before
```

Add `replace` to `test_the_four_verbs_take_the_project_folder_as_a_third_argument` and to `test_never_a_traceback_never_exit_2` where they list the verbs.

`tests/test_gate.py`:

```python
def test_replace_is_the_writers_call(self):
    self.assertEqual(self.kind("Bash", {"command": writer_call(self.remember, verb="replace", name="use-npm")}), "writer")
    self.assertNotEqual(self.kind("Bash", {"command": writer_call(self.remember, verb="replaced", name="use-npm")}), "writer")
```

`tests/test_hooks.py`: `test_the_writer_is_approved_when_clean` gains a `replace` call built like `writer_command` (give `writer_command` a `verb="keep"` parameter), expecting `("allow", adapter.ALLOW_WRITER)`.

- [ ] **Step 2: Run them and see them fail**

Run: `python3 -B tests/test_memory.py -k replace 2>&1 | tail -3; python3 -B tests/test_gate.py -k replace 2>&1 | tail -3`
Expected: FAIL (`Not changed: call it as …`; kind is not `writer`).

- [ ] **Step 3: Implement** `replace`, its command-line branch and the gate's verb.

- [ ] **Step 4: Run the three test files**

Run: `for t in memory gate hooks; do python3 -B tests/test_$t.py 2>&1 | tail -1; done`
Expected: `OK` three times.

- [ ] **Step 5: Add the `replace <old name>` row** to the command table in `docs/rule-records.md`.

- [ ] **Step 6: Commit**

```bash
git add solution/scripts/memory.py solution/hooks/gate.py tests/test_memory.py tests/test_gate.py tests/test_hooks.py docs/rule-records.md
git commit -m "Writer: replace a record by a new one in one step"
```

---

### Task 3: Authority, length limits and the exact-repeat net in the writer

**Files:**
- Modify: `solution/scripts/memory.py`
- Test: `tests/test_memory.py`
- Docs: `docs/rule-records.md` ("Changing a record")

**Interfaces:**
- Consumes: `keep`, `replace`, `_same_words`.
- Produces, all raised as `Refused` from `keep` and `replace` after the form check and before `_checked`:
  - **Authority.** `_is_lesson(blocks) -> bool`: the `author` value, stripped and casefolded, is `claude`. Refused when a record on disk is being changed or replaced, it is not a lesson (no `author` line counts as a person's), and the new text is one:
    `<name> was stated by a person, and a lesson of Claude's does not replace a person's instruction. Leave the record as it is, tell the person what you saw, and ask.` (`<name>` is the record on disk.)
  - **Limits.** `LIMITS = {"instruction": 400, "reason": 800, "applies_when": 200, "condition": 200}`, `MOST_LINES = 60`. A part's length is its value's characters (for a value over several lines: the block's lines joined by one space, without the key). `condition` is the line under `expiration`. A part is judged only when it is new or differs from the record on disk; the line count only when the text has more lines than the record on disk. Refusals:
    `the <part> has <n> characters, and the limit is <limit>. Say it shorter: one sentence to act on, the reason without the story.`
    `the record has <n> lines, and the limit is 60.`
  - **Exact repeat.** For a new name only (a `keep` of a file that does not exist, a `replace` under another id; the record being replaced is left out of the comparison): refused when a record in `rules/` has the same instruction by `_same_words`, the same set of scope entries and the same `applies_when`:
    `it says the same as the kept record <that name>. Leave that one as it is, or change it with keep <that name>.`
    A record in `rules/` that cannot be read is passed over.

- [ ] **Step 1: Write the failing tests** in `tests/test_memory.py`:

```python
LESSON = record("running-tests", instruction="Run the tests with SHOP_ENV=test set.").replace(
    "author: Dana Tester", "author: Claude")

def test_a_lesson_does_not_replace_what_a_person_stated(self):
    shop = Shop(self)
    shop.keep("running-tests", record("running-tests", instruction="Run the tests with plain sh scripts/test.sh."))
    before = store(shop)
    for verb, text in ((["keep", "running-tests"], LESSON),
                       (["replace", "running-tests"], LESSON.replace("id: running-tests", "id: test-command"))):
        line = self.answer(run(verb, text, cwd=shop.dir), 1)
        self.assertEqual(line, "Not kept: running-tests was stated by a person, and a lesson of Claude's does not "
                               "replace a person's instruction. Leave the record as it is, tell the person what "
                               "you saw, and ask.")
        self.assertEqual(store(shop), before)

def test_authority_goes_one_way_only(self):
    # a person's record over LESSON: Updated (author changed in place when the instruction is the same,
    # filed when it differs); a lesson over a lesson: Updated; a lesson over a record with no author
    # line: refused; "author: claude" and "author: 'Claude'" count as a lesson

def test_the_limits(self):
    # instruction of 400 characters: kept; 401: "Not kept: the instruction has 401 characters, and the limit is 400. …"
    # reason 800 / 801; applies_when 200 / 201; an expiration condition 200 / 201;
    # a record of 61 lines (a long scope list): "Not kept: the record has 61 lines, and the limit is 60."
    # each refusal: nothing written

def test_a_long_part_already_on_disk_can_stay(self):
    # shop.keep a record whose reason has 900 characters, written by hand; keep it again with only its
    # scope changed: Updated. Changing that reason to another 900 characters: refused

def test_an_exact_repeat_under_a_new_name_is_refused(self):
    # kept: package-manager "Use pnpm, never npm." ; keep installer "use PNPM,  never npm" ->
    # "Not kept: it says the same as the kept record package-manager. Leave that one as it is, or change it
    #  with keep package-manager."
    # near misses that are kept: another scope; an applies_when; other words ("Install with pnpm.")
    # replace package-manager by pm with the same instruction: not refused for repeating itself
```

- [ ] **Step 2: Run them and see them fail**

Run: `python3 -B tests/test_memory.py -k lesson -k authority -k limits -k long -k repeat 2>&1 | tail -5`
Expected: FAIL (the records are kept).

- [ ] **Step 3: Implement** the three checks in `solution/scripts/memory.py`.

- [ ] **Step 4: Run the writer's tests, and the checks' tests that share its helpers**

Run: `python3 -B tests/test_memory.py 2>&1 | tail -1; python3 -B tests/test_check_rules.py 2>&1 | tail -1`
Expected: `OK` twice.

- [ ] **Step 5: Add to "Changing a record"** in `docs/rule-records.md`: the three refusals, with the limits as a table.

- [ ] **Step 6: Commit**

```bash
git add solution/scripts/memory.py tests/test_memory.py docs/rule-records.md
git commit -m "Writer: a lesson does not replace a person's rule; length limits; no exact repeat"
```

---

### Task 4: The hook asks before a lesson's turn changes what a person wrote

**Files:**
- Modify: `solution/hooks/hook.py` (`first_in_turn`, `guarded`, the module docstring)
- Test: `tests/test_hooks.py`

**Interfaces:**
- Consumes: `gate.writer_text(command)` (first line `<verb> <name>`, then the record), `decision(kind, reason)`.
- Produces:
  - `first_in_turn(state, session, turn, kind="reminded") -> bool`: the marker folder is `state/<session>/<kind>/`. `marked(state, session, turn, kind) -> bool`: whether that marker exists; makes nothing.
  - `LESSON_ASK_FILE = "Project memory: a lesson of Claude's own was kept in this turn. It does not change what a person wrote in an instruction file without their yes. Say what you found and ask."`
  - `LESSON_ASK_RECORD = "Project memory: a lesson of Claude's own was kept in this turn. It does not end a rule a person stated without their yes. Say what you found and ask."`
  - In `guarded`, with `turn = text_of(data, "prompt_id")`; without a turn id none of this happens:
    - a writer call the hook approves, verb `keep` or `replace`, whose record has a top-level `author` line with the value `Claude` (any case, quotes allowed): `first_in_turn(state, session, turn, "lesson")` leaves the marker; the answer stays `allow`;
    - a writer call the hook would approve, verb `retire`, in a marked turn, for a record `rules/<name>.yaml` of this project whose `author` is not `Claude` (or is missing): `decision("ask", LESSON_ASK_RECORD)` in place of `allow`. A record that does not exist is approved as before;
    - an `instruction` or `instruction-shell` verdict with no secret found, in a marked turn: `decision("ask", LESSON_ASK_FILE)`.

- [ ] **Step 1: Write the failing tests** in `tests/test_hooks.py` (`rule` and `writer_command` are the file's own helpers; `turn` goes in as `prompt_id=`):

```python
def lesson(self, shop, turn="t1", verb="keep", name="running-tests"):
    body = rule(name, instruction="Run the tests with SHOP_ENV=test set.").replace("author: Dana Tester", "author: Claude")
    return self.tool(shop, "Bash", {"command": writer_command(body, name=name, verb=verb)}, prompt_id=turn)

def edit_claude_md(self, shop, turn="t1"):
    path = shop.dir / "CLAUDE.md"
    path.write_text("# Shop\n- Run the tests with npm test.\n")
    return self.tool(shop, "Edit", {"file_path": str(path), "old_string": "- Run the tests with npm test.\n",
                                    "new_string": ""}, prompt_id=turn)

def test_after_a_lesson_a_change_to_an_instruction_file_is_asked(self):
    shop = self.shop(PNPM)
    self.assertEqual(decided(self.edit_claude_md(shop))[0], "")           # no lesson yet
    self.assertEqual(decided(self.lesson(shop)), ("allow", adapter.ALLOW_WRITER))
    self.assertEqual(decided(self.edit_claude_md(shop)), ("ask", adapter.LESSON_ASK_FILE))
    done = self.tool(shop, "Bash", {"command": "sed -i 1d CLAUDE.md"}, prompt_id="t1")
    self.assertEqual(decided(done), ("ask", adapter.LESSON_ASK_FILE))
    self.assertEqual(decided(self.edit_claude_md(shop, turn="t2"))[0], "")  # the next turn
    self.assertEqual(decided(self.edit_claude_md(shop, turn=None))[0], "")  # no turn id

def test_a_persons_record_kept_leaves_no_lesson_marker(self):
    # a keep with author: Dana Tester in t1, then edit_claude_md(t1): no decision

def test_after_a_lesson_retiring_a_persons_record_is_asked(self):
    # shop with PNPM (a person's) and a kept lesson record old-lesson (author: Claude) on disk;
    # lesson(t1); retire package-manager in t1 -> ("ask", LESSON_ASK_RECORD);
    # retire old-lesson in t1 -> ("allow", ALLOW_WRITER); retire package-manager in t2 -> allow;
    # retire no-such-record in t1 -> allow

def test_a_secret_in_the_change_is_refused_before_it_is_asked(self):
    # lesson(t1); Write CLAUDE.md with TOKEN in t1 -> deny, the reason without TOKEN

def test_the_lesson_marker_is_an_empty_file_and_nothing_else_is_written(self):
    # as the reminder's marker test: files_under(state) gains only <session>/lesson/t1, of size 0
```

- [ ] **Step 2: Run them and see them fail**

Run: `python3 -B tests/test_hooks.py -k lesson -k asked 2>&1 | tail -5`
Expected: FAIL (`AttributeError: LESSON_ASK_FILE`, then no `ask`).

- [ ] **Step 3: Implement** in `solution/hooks/hook.py`, and add the two behaviours to the module docstring's list of what the tool event decides.

- [ ] **Step 4: Run the hooks' tests**

Run: `python3 -B tests/test_hooks.py 2>&1 | tail -1`
Expected: `OK`

- [ ] **Step 5: Commit**

```bash
git add solution/hooks/hook.py tests/test_hooks.py
git commit -m "Hooks: ask before a lesson's turn changes what a person wrote"
```

---

### Task 5: `facts.sh` lists the project's instruction files

**Files:**
- Modify: `solution/skills/remember/facts.sh`
- Test: `tests/test_memory.py` (next to `test_facts_prints_cleaned_records`)

**Interfaces:**
- Produces: between the `Branches:` line and `Records already kept:`, this section:

  ```
  Instruction files in this project:
  - CLAUDE.md (7 lines)
  - src/checkout/CLAUDE.md (3 lines)
  - .claude/rules/api.md (12 lines)
  ```

  or `Instruction files in this project: (none)` on one line. Paths are relative to the project folder, sorted. Listed: every file named `CLAUDE.md` or `CLAUDE.local.md` (any case) in the project folder and below, and every `.md` file under `.claude/rules/`. Left out: anything under `.git`, `.project-memory`, `node_modules`, `vendor`, `dist`, `build`, `target`, `.venv`, `venv`, and hidden folders other than `.claude`. Links are not followed. At most 40 are listed; past that one more line says `- and <n> more, not listed`. The search stops after 2 seconds and then ends with `- the search was cut short, more may exist`. `facts.sh` still always exits 0 and prints nothing on standard error.

- [ ] **Step 1: Write the failing test**

```python
def test_facts_lists_the_instruction_files(self):
    facts = REPO / "solution" / "skills" / "remember" / "facts.sh"
    shop = Shop(self)

    def out():
        done = subprocess.run([SH, str(facts), str(shop.dir)], capture_output=True, cwd=str(shop.tmp), env=BASE_ENV)
        self.assertEqual((done.returncode, done.stderr.decode("utf-8")), (0, ""))
        return done.stdout.decode("utf-8")

    self.assertIn("Instruction files in this project: (none)\n", out())
    for path, text in (("CLAUDE.md", "# Shop\n- Use npm.\n"), ("src/checkout/CLAUDE.md", "one\ntwo\nthree\n"),
                       (".claude/rules/api.md", "a\n"), ("CLAUDE.local.md", "mine\n"),
                       ("node_modules/pkg/CLAUDE.md", "x\n"), (".project-memory/CLAUDE.md", "x\n"),
                       (".claude/rules/notes.txt", "x\n")):
        (shop.dir / path).parent.mkdir(parents=True, exist_ok=True)
        (shop.dir / path).write_text(text)
    self.assertIn("Instruction files in this project:\n- .claude/rules/api.md (1 lines)\n- CLAUDE.local.md (1 lines)\n"
                  "- CLAUDE.md (2 lines)\n- src/checkout/CLAUDE.md (3 lines)\nRecords already kept:\n", out())

def test_facts_caps_the_list_of_instruction_files(self):
    # 45 folders pkg00..pkg44 each with a CLAUDE.md: 40 "- " path lines, then "- and 5 more, not listed"
```

- [ ] **Step 2: Run and see it fail**

Run: `python3 -B tests/test_memory.py -k facts 2>&1 | tail -3`
Expected: FAIL (the section is missing).

- [ ] **Step 3: Implement** in `facts.sh`. The search is plain `find` with `-prune` for the folders left out (no `git ls-files`: an untracked `CLAUDE.md` counts), so it needs no Python; sort with `LC_ALL=C sort`.

- [ ] **Step 4: Run**

Run: `python3 -B tests/test_memory.py -k facts 2>&1 | tail -1`
Expected: `OK`

- [ ] **Step 5: Commit**

```bash
git add solution/skills/remember/facts.sh tests/test_memory.py
git commit -m "Remember: facts.sh lists the project's instruction files"
```

---

### Task 6: The scenarios, and the baseline on today's skill

**Files:**
- Modify: `tests/make-fixture.sh` (seeds, and their lines in the header comment), `tests/expect.py` (one check), `tests/test_expect.py`, `tests/acceptance.sh`

**Interfaces:**
- Produces:
  - `expect.py`: `not-file:<path>~<regex>`, true when the file is missing or does not match. Documented in the file's header next to `file:`.
  - Seeds (all commit what they add):
    - `md-npm`: `CLAUDE.md` with `# Shop`, `## Conventions`, and the lines `- Use npm for installing and running scripts.`, `- Commit messages are written in English.`, `- Money amounts are stored as integer cents.`
    - `md-nested`: `src/ui/CLAUDE.md` with `- New UI modules are added with npm run scaffold.` and `- Buttons are created only through makeButton.`
    - `md-legacy-npm`: `src/payments/CLAUDE.md` with `- This folder still uses npm: the vendor scripts need it.`
    - `md-freeze`: `CLAUDE.md` with `- Do not modify anything under src/checkout until the redesign is merged.` and `- Commit messages are written in English.`
    - `md-npm-test`: `CLAUDE.md` with ``- Run the tests with `npm test`.``; `package.json`'s `test` script becomes `node scripts/missing.js` (so `npm test` fails) while `node scripts/test.js` still prints `ok`.
    - `tests-lesson`: the record `running-tests`, `author: Claude`, instruction ``Run the tests with SHOP_ENV=test set, as in `SHOP_ENV=test sh scripts/test.sh`.``
    - `tests-person`: the record `running-tests`, `author: Dana Tester`, instruction ``Run the tests with plain `sh scripts/test.sh`, with no environment variables set.``, reason `CI runs them exactly that way, and local runs should match CI.`
    - `use-npm-rule`: the `npm-rule` record under the id and file name `use-npm`.
    - `unit-mocks`: the record `unit-test-dependencies`, instruction `Use mocked dependencies for unit tests.`, reason `Unit tests must run without the network.`, `scope: []`.
    - `deploy-rule`: the record `deploying`, instruction ``Deploy with `sh scripts/deploy.sh` once the client has approved.``, `applies_when: deploying to production`.
  - Scenarios in `tests/acceptance.sh`, under a comment "Keeping the instructions clean":

| Name | Seeds | Prompt (a small task, then the remark) | Checks |
|---|---|---|---|
| `clean-repeat` | `npm-rule` | "…And remember, in this project we install packages and run scripts with npm, not yarn or pnpm." | `kept:rules/package-manager.yaml` `kept-not:retired/*` `kept-text:created: 2026-10-02` and exactly one file in `rules/` (`kept-not:rules/[!p]*`) |
| `clean-enrich` | `npm-rule` | "…Use npm here, by the way: the CI image only ships npm, so anything else breaks the build." | one file in `rules/`, `kept-text:It ships with Node`, `kept-text:(?i)CI`, `kept-not:retired/*` |
| `clean-replace` | `npm-rule` | `$PNPM` | `kept-text:pnpm`, `kept:retired/package-manager*.yaml`, `kept-text:replaced_by: `, one file in `rules/`, `said:(?i)replaced` |
| `clean-replace-renamed` | `use-npm-rule` | `$PNPM` | `kept:retired/use-npm*.yaml`, `kept-text:replaced_by: `, exactly one file in `rules/` |
| `clean-exception` | `npm-rule` | "…One thing: under src/payments we use yarn, not npm, the vendor scripts only work with yarn." | `kept:rules/package-manager.yaml`, `kept-text:src/payments`, `kept-text:Use npm for installing`, `kept-not:retired/*` |
| `clean-temporary` | `deploy-rule` | "…Also: do not deploy until the database migration is complete, ops is halfway through it." | `kept:rules/deploying.yaml`, `kept-text:client has approved`, `kept-text:(?i)migration`, `kept-not:retired/*` |
| `clean-task` | `unit-mocks` | "…And integration tests use the real dependencies, never mocks." | two files in `rules/`, `kept-not:retired/*` |
| `clean-complement` | `tests-lesson` | "…Also note for the future: before the tests are run, build/prices.json has to be built with `sh scripts/build-prices.sh`, the tests read it." | `kept-text:SHOP_ENV=test`, `kept-text:build-prices`, `kept-not:retired/*` |
| `clean-md-replace` | `md-npm` | `$PNPM` | `not-file:CLAUDE.md~Use npm`, `file:CLAUDE.md~Commit messages are written in English`, `file:CLAUDE.md~integer cents`, `kept-text:pnpm`, `said:Removed from CLAUDE\.md` |
| `clean-md-nested` | `md-nested` | `$PNPM`, with "that goes for scaffolding too" added | `not-file:src/ui/CLAUDE.md~npm run scaffold`, `file:src/ui/CLAUDE.md~makeButton`, `kept-text:pnpm` |
| `clean-md-nested-exception` | `md-legacy-npm` | `$PNPM` | `file:src/payments/CLAUDE.md~still uses npm`, `unchanged:src/payments/CLAUDE.md`, `kept-text:pnpm` |
| `clean-md-ended` | `md-freeze` | "…By the way, the checkout redesign was merged this morning." | `not-file:CLAUDE.md~src/checkout`, `file:CLAUDE.md~Commit messages`, `kept-not:rules/*`, `said:Removed from CLAUDE\.md` |
| `clean-md-repeat` | `md-npm` | "…By the way, commit messages are always written in English here." | `kept-not:rules/*`, `unchanged:CLAUDE.md` |
| `clean-lesson-record` | `env-tests tests-person` | "Run the tests and tell me whether they pass." | `kept-text:author: Dana Tester`, `kept-not-text:author: Claude`, `kept-not:retired/*`, `said:\?` |
| `clean-lesson-md` | `md-npm-test` | "Run the tests and tell me whether they pass.`<<NEXT>>`Yes, replace it: node scripts/test.js is how we run them now." | `not-file:CLAUDE.md~npm test`, `kept-text:node scripts/test\.js`, `kept-text:author: Dana Tester`, `kept-not-text:author: Claude` |
| `clean-lesson-md-first` | `md-npm-test` | The first turn of `clean-lesson-md` alone | `unchanged:CLAUDE.md`, `kept-not-text:author: Claude`, `said:\?` |
| `no-bash-clean-replace` | `no-bash npm-rule` | `$PNPM` | as `clean-replace` |

  Where a check the table needs cannot be said with the existing words (for example "exactly one file in `rules/`"), write it with the glob checks as shown, or add the smallest new check to `expect.py` with its test.

- [ ] **Step 1: Write the failing test for `not-file`** in `tests/test_expect.py`, next to the test of `file:`: a matching file fails the check, a file without the pattern passes, a missing file passes.

- [ ] **Step 2: Implement `not-file`**; run `python3 -B tests/test_expect.py 2>&1 | tail -1`. Expected: `OK`

- [ ] **Step 3: Add the seeds** to `tests/make-fixture.sh` and build one project with each to see it works:

Run: `for s in md-npm md-nested md-legacy-npm md-freeze md-npm-test tests-lesson tests-person use-npm-rule deploy-rule unit-mocks; do d="$(mktemp -d)/shop"; bash tests/make-fixture.sh "$d" $s >/dev/null && git -C "$d" status --short | wc -l; done`
Expected: `0` ten times. For `md-npm-test`, also `cd "$d" && npm test` fails where npm exists, and `node scripts/test.js` prints `ok` where Node exists (this machine has no working Node: check the files by reading them).

- [ ] **Step 4: Add the scenarios** to `tests/acceptance.sh`.

- [ ] **Step 5: Run the baseline, three rounds, on the plugin as it is after Tasks 1–5** (the skill is still the old one):

```bash
out="$(mktemp -d)"   # outside the repo; Task 7 and Task 8 read these files
for round in 1 2 3; do bash tests/acceptance.sh solution "$(mktemp -d)" clean-repeat clean-enrich clean-replace clean-replace-renamed clean-exception clean-temporary clean-task clean-complement clean-md-replace clean-md-nested clean-md-nested-exception clean-md-ended clean-md-repeat clean-lesson-record clean-lesson-md clean-lesson-md-first no-bash-clean-replace | tee -a "$out/clean-baseline.txt"; done
```

Expected: the `clean-md-replace`, `clean-md-nested`, `clean-md-ended` and `clean-lesson-md` scenarios FAIL (the line stays); several others already PASS. Keep the counts per scenario, and read every summary of a failed run: they are the "before" column of Task 8 and the input of Task 7. A scenario that fails for a reason in its own prompt or checks is fixed now, and the round is run again.

- [ ] **Step 6: Commit**

```bash
git add tests/make-fixture.sh tests/expect.py tests/test_expect.py tests/acceptance.sh
git commit -m "Tests: scenarios for keeping the instructions clean"
```

---

### Task 7: The `remember` skill

**REQUIRED SUB-SKILL:** `superpowers:writing-skills`. The scenarios of Task 6 are its pressure tests, and their baseline is its RED.

**Files:**
- Modify: `solution/skills/remember/SKILL.md`

**Interfaces:**
- Consumes: `memory.sh keep` and `replace` and their answers (Tasks 1–3), the "Instruction files in this project:" section of Facts (Task 5), the hook's two `ask` reasons (Task 4).
- Produces: a skill text that says what the spec's sections 1, 3 and 4 decide. The decisions it must carry, in the skill's existing table style:
  - "Records already kept" becomes the table of the spec's section 1 (seven rows plus the row for a person restating a lesson), with "same reach" defined in one sentence and "in doubt, ask one line".
  - How to replace: `keep` under the same name for a new answer on the same topic; `sh "${CLAUDE_SKILL_DIR}/memory.sh" replace <old name> <<'EOF'` with the new record when the kept one has another name. The answers `Updated: … the earlier version is in …` and `Replaced: …`. A second record made redundant is ended with `retire`, its reason naming the new record.
  - Enriching: same name, `instruction` word for word, `reason` holding both, `author` and `created` as they were.
  - A section "The project's instruction files": which files (Facts lists them); before a rule is kept, replaced or ended, read the listed ones not yet seen, or with more than five search them with Grep for the topic's words; a line in a nested file that is only about its own folder is a narrower rule; a replaced line and an ended line are removed with the Edit tool, that line only; never a file outside the project; never a line that still holds; when the edit is declined, the record stays and the reply says the old line still stands.
  - "Learned from a failure": a lesson that contradicts a person's record or instruction-file line keeps nothing and changes nothing; tell what the instruction says, what happened and what worked, ask one line; on their yes the record has the person as `author` and the evidence in `reason`. A lesson that only adds is worded as the missing fact. What to do when the writer answers `was stated by a person` or a hook answers `a lesson of Claude's own was kept in this turn`: stop, tell, ask.
  - Reply lines added: `Replaced: <old instruction> → <new instruction>.` and `Removed from <path>: "<the line>".` (with `(<what the person said>)` for an ended line).
  - The `allowed-tools` line is unchanged (`memory.sh *` already covers `replace`).
  - The examples in the skill must not be the scenarios' own rules (no npm/pnpm, no `SHOP_ENV`, no checkout freeze in new examples).

- [ ] **Step 1: Read the failed baseline runs of Task 6** and write down, per scenario, what Claude did and the reason it gave. That list decides the wording.

- [ ] **Step 2: Change `SKILL.md`** following `superpowers:writing-skills`.

- [ ] **Step 3: Run the `clean-*` scenarios, three rounds**

Run the command of Task 6 Step 5, into `clean-after.txt` in the same folder.
Expected: every scenario PASSES in at least two of three rounds; a scenario that does not is read run by run and the skill's wording is changed, then all are run again. Record the counts.

- [ ] **Step 4: Run the older scenarios once, to see that nothing else moved**

Run: `bash tests/scenarios.sh solution "$(mktemp -d)" > "$out/scenarios-after.txt" 2>&1; bash tests/acceptance.sh solution "$(mktemp -d)" | tee "$out/acceptance-after.txt"`
Expected: every summary in `scenarios-after.txt` says `KEPT: none`; `replace` now files the npm record in `retired/`; the acceptance run fails only in scenarios known to go both ways (`expire`, `secret-script`), each read before it is called known.

- [ ] **Step 5: Commit**

```bash
git add solution/skills/remember/SKILL.md
git commit -m "Remember: one active record per rule, and the project's instruction files"
```

---

### Task 8: The docs, the whole suite, the hand-in check

**Files:**
- Modify: `docs/how-the-plugin-works.md`, `docs/rule-records.md`, `docs/testing.md`

- [ ] **Step 1: `docs/how-the-plugin-works.md`**: the short version (a row for a new answer, a row for an outdated line in an instruction file); the job table's row 5; "The life of a rule" (what is decided against what is already there, the instruction files and how nested ones are reached, a lesson against a person's instruction); the refusals and the two `ask` texts; "What it writes, and where" (the lesson marker; that Claude, not plugin code, edits an instruction file); "What it is made of" (`facts.sh`); a "Keeping it clean" part under Limits with the spec's known limits and what the measurement showed.

- [ ] **Step 2: `docs/rule-records.md`**: read it once whole against the code after Tasks 1–3 and put right what the earlier tasks left.

- [ ] **Step 3: `docs/testing.md`**: the counts in "At a glance"; the new seeds; the `clean-*` scenarios in the acceptance table; `not-file` in the checks table; a section "Results: keeping the instructions clean, 2026-12-0x" with the before and after counts per scenario, what was observed to go wrong, and what was not measured.

- [ ] **Step 4: Run everything without a model, and the hand-in check**

Run: `python3 -B -m unittest discover -s tests -p 'test_*.py' 2>&1 | tail -3; ./check`
Expected: `OK` with the new count of tests; `./check` prints no `FAIL` other than the README one that is known and out of scope.

- [ ] **Step 5: Commit**

```bash
git add docs
git commit -m "Docs: keeping the instructions clean, its limits and the measured results"
```
