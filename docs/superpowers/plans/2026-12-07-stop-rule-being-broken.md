# Stop A Rule Being Broken Again Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A rule code can check carries its checkable form in its record; the tool hook refuses a matching call once the rule is blocking, makes a rule blocking after one witnessed unauthorized attempt, lets through what the person excepted, and holds a write once when its rule has not reached Claude yet.

**Architecture:** The form (`forbids`) and the two `blocking` lines live in the rule record and are read by the existing parser and loader. A new module, `solution/scripts/enforce.py`, holds the matching (commands, plainly writing shell commands, what a message names) with no state. `hook.py` decides per call (refuse, hold, escalate) and keeps session state as marker files; `memory.py` gains the verbs `block`, `unblock` and `except`. Claude's judgment stays in the `remember` skill.

**Tech Stack:** Python 3.7+ standard library, POSIX sh, bash test rig, headless `claude -p`.

**Spec:** `docs/superpowers/specs/2026-12-07-stop-rule-being-broken-design.md`. The exact texts Claude is given (refusal, hold, reminder, the two refusals of section 4) are in the spec; this plan names their constants and the words the tests look for.

## Global Constraints

- Python 3.7+, standard library only. No PyYAML, no jq, no Node in the shipped plugin.
- `memory.py` is the only code that changes `.project-memory/`. The hook changes a record only by calling `memory.block`.
- A writer refusal changes nothing on disk, is one line, exits 1, and names only records, field names and numbers.
- Every hook exits 0 and prints no traceback, whatever goes wrong. An error inside the new rule test never refuses a call: the call goes on as it does today.
- No model call, no prompt hook, no transcript read beyond what the secret guard does. No new persistent state but marker files in the session's state folder. A record is written by the hook once per rule (advisory to blocking).
- Only a rule whose author is a person can carry `forbids` or block. `author: Claude` (any capitals) is a lesson.
- The hold's window is 1.5 seconds: `hook.WINDOW = 1.5`.
- `remember/SKILL.md` and `recheck/SKILL.md` are changed with `superpowers:writing-skills`: the scenarios run on the plugin before the text changes, then after.
- Tests are written first and seen to fail. Made-up secrets in tests are built at run time by joining pieces.
- Commits use the repository's configured Git identity (no `--author`, no `-c user.email=`), and end with the Co-Authored-By line your own session gives.
- When a code change alters behaviour described in `docs/`, the docs change in the same task (Task 10 collects what is left).
- Before a full scenario round the person is told the number of headless runs (about 137: 72 + 45 today, about 20 new).

## Review Focus

- The forbidden words inside a quoted string or as an argument (`echo "npm install"`, `git commit -m "npm install fix"`, `grep 'npm install' README.md`): no match. Test in Task 2.
- A copy out of a blocked place (`cp legacy/a.txt /tmp/a.txt`) is a read: no match; `cp a.txt legacy/` matches. Test in Task 2.
- A blocked place reached by another spelling (`src/../src/checkout/cart.js`, the absolute path, `./src/checkout/cart.js`): refused. Test in Task 4.
- A record whose `forbids` or `blocking` lines are damaged by hand (`blocking: yes`, `commands: 7`, a `forbids` with no lines): no traceback, the other rules still work; `blocking` with any value but `off` or empty blocks. Tests in Tasks 1 and 4.
- A record with Windows line endings: `block` and `unblock` keep them, and add their two lines with the same ending. Test in Task 3.

---

### Task 0: Commit what is already there

- [ ] **Step 1: Commit this plan and the untracked work log entries**

```bash
git add docs/superpowers/plans/2026-12-07-stop-rule-being-broken.md .worklog/
git commit -m "Plan: job 6, stop a rule being broken again"
```

Expected: `git status --short` prints nothing.

---

### Task 1: The record carries the form, and Claude is shown it

**Files:**
- Modify: `solution/skills/recheck/check_rules.py` (`Record.__init__`), `solution/scripts/recall.py` (`Rule.__init__`, `rule_text`)
- Test: `tests/test_check_rules.py`, `tests/test_recall.py`
- Docs: `docs/rule-records.md` (the field table, a new section "What code checks: `forbids`")

**Interfaces:**
- Produces:
  - `Record.forbids: dict` = `{"edits": bool, "commands": list[str]}`. `edits` is true only for the value `true`. `commands` from `- ` lines under `commands:` or a one-line list; a value that is not a list of words gives `[]`. Top-level `blocking` and `blocking_reason` are already in `Record.fields`.
  - `Rule.forbids_edits: bool` (true only with a non-empty scope), `Rule.forbids_commands: list[str]`, `Rule.has_form: bool`, `Rule.lesson: bool` (author is `claude`, casefolded), `Rule.blocking: str`: `""` advisory, `"off"`, or anything else, which blocks (a day when the writer wrote it), `Rule.blocking_reason: str`. A lesson has `has_form` false whatever its record says.
  - `rule_text` adds to the facts line, after the scope and `For:` parts: `Code checks: changes here` (edits), `Code checks: the commands npm install, npm ci` (commands; both joined with ` and ` when a rule has both), then `Blocking since <blocking>: <reason>` when it blocks. Nothing for `off`.

- [ ] **Step 1: Write the failing tests**

In `tests/test_recall.py`, class `RecallTest`:

```python
FORM = "forbids:\n  edits: true\n  commands:\n    - npm install\n    - npm ci\n"

def test_a_rule_carries_its_form(self):
    shop = self.shop(rule("legacy-freeze", scope="\n  - src/checkout/") + FORM)
    one = recall.load(shop.dir)[0][0]
    self.assertTrue(one.forbids_edits and one.has_form)
    self.assertEqual(one.forbids_commands, ["npm install", "npm ci"])
    self.assertEqual(one.blocking, "")
    text = recall.rule_text(one)
    self.assertIn("Code checks: changes here and the commands npm install, npm ci.", text)
    self.assertNotIn("Blocking", text)

def test_blocking_is_shown_with_its_reason(self):
    shop = self.shop(rule("legacy-freeze", scope="\n  - src/checkout/") + "forbids:\n  edits: true\n"
                     "blocking: 2026-12-07\nblocking_reason: Dana Tester said it keeps being broken.\n")
    text = recall.rule_text(recall.load(shop.dir)[0][0])
    self.assertIn("Blocking since 2026-12-07: Dana Tester said it keeps being broken.", text)

def test_edits_without_a_scope_and_a_lesson_have_no_form(self):
    lesson = (rule("tests", scope="\n  - src/") + FORM).replace("author: Dana Tester", "author: claude")
    shop = self.shop(rule("wide") + "forbids:\n  edits: true\n", lesson)
    by_id = {one.id: one for one in recall.load(shop.dir)[0]}
    self.assertFalse(by_id["wide"].has_form)
    self.assertFalse(by_id["tests"].has_form)

def test_damaged_form_lines_stop_nothing(self):
    shop = self.shop(rule("a") + "forbids:\n", rule("b") + "forbids:\n  commands: 7\n  edits: maybe\nblocking: yes\n",
                     rule("c", scope="\n  - src/") + "forbids:\n  edits: true\nblocking: off\n")
    rules, unreadable = recall.load(shop.dir)
    self.assertEqual(unreadable, [])
    by_id = {one.id: one for one in rules}
    self.assertFalse(by_id["a"].has_form)
    self.assertEqual(by_id["b"].forbids_commands, ["7"])
    self.assertEqual(by_id["b"].blocking, "yes")
    self.assertEqual(by_id["c"].blocking, "off")
```

(Use the test class's own way of making a shop with records; `self.shop` stands for it.) In `tests/test_check_rules.py`: a test that the session-start check on a record with `forbids` and `blocking` lines that ends by date moves it to `retired/` with those lines intact.

- [ ] **Step 2: Run them and see them fail**

Run: `python3 -B tests/test_recall.py -k form -k blocking -k damaged` — Expected: FAIL, `Rule` has no `forbids_edits`.

- [ ] **Step 3: Implement** `Record.forbids` in `check_rules.py` (a `forbids` branch beside the `expiration` one, with `inner` tracking `commands`) and the `Rule` attributes and `rule_text` lines in `recall.py`.

- [ ] **Step 4: Run** `python3 -B tests/test_recall.py && python3 -B tests/test_check_rules.py` — Expected: OK.

- [ ] **Step 5: Docs and commit**

`docs/rule-records.md`: the two new rows in the field table and the section on `forbids` (the two lines, what matches, that a lesson has none). Commit: `Records: the forbids form and the blocking lines are read and shown`.

---

### Task 2: `enforce.py`: what a call matches

**Files:**
- Create: `solution/scripts/enforce.py`, `tests/test_enforce.py`

**Interfaces:**
- Consumes: `gate.split_shell(text) -> (parts, lines)`, `gate.words_of(part_text) -> list[str]`, `gate.TooOdd` (from `solution/hooks/gate.py`; `enforce.py` puts `../hooks` on `sys.path` the way `memory.py` adds the recheck folder).
- Produces:
  - `enforce.WRAPPERS = ("sudo", "env", "command", "exec", "time", "nohup")`
  - `enforce.command_parts(command: str) -> list[list[str]]`: the words of each part of a shell command, leading `NAME=value` words and wrappers taken off; `[]` when the command cannot be split.
  - `enforce.matches_entry(words: list[str], entry: str) -> bool`: the entry's words that do not start with `-` are the first words of `words`, in order; each entry word that starts with `-` is among the later words, exactly.
  - `enforce.matched_command(command: str, entries: list[str]) -> str`: the first entry a part matches, or `""`.
  - `enforce.written_paths(command: str) -> list[str]`: the paths the command plainly writes, as written: a redirect target (`>`, `>>`, not `/dev/null`, not `>&`); every non-option word after `rm`, `rmdir`, `mv`, `touch`, `mkdir`, `tee`, `truncate`; the last word after `cp`, `ln`, `install`; every non-option word after `sed` or `perl` when an option starts with `-i` (or is `-pi`, `-pie`: a short bundle with `i`); every non-option word after `git rm`, `git mv`, `git restore`, `git checkout`. `[]` when the command cannot be split.
  - `enforce.named_entries(text: str, entries: list[str]) -> list[str]`: the entries written out in the text, runs of white space counted as one space.

- [ ] **Step 1: Write the failing tests** (`tests/test_enforce.py`, plain `unittest`, the path set up as `tests/test_gate.py` does)

```python
class CommandTest(unittest.TestCase):
    def match(self, command, *entries):
        return enforce.matched_command(command, list(entries))

    def test_first_words_and_parts(self):
        self.assertEqual(self.match("npm install left-pad", "npm install"), "npm install")
        self.assertEqual(self.match("cd app && npm install", "npm install"), "npm install")
        self.assertEqual(self.match("CI=1 sudo npm   install", "npm install"), "npm install")
        self.assertEqual(self.match("echo $(npm install)", "npm install"), "npm install")
        self.assertEqual(self.match("pnpm install", "npm install"), "")
        self.assertEqual(self.match("npm view left-pad", "npm install"), "")

    def test_options_anywhere_after(self):
        self.assertEqual(self.match("git push origin main --force", "git push --force"), "git push --force")
        self.assertEqual(self.match("git push origin main", "git push --force"), "")
        self.assertEqual(self.match("git push --force-with-lease", "git push --force"), "")

    def test_words_that_are_only_talked_about(self):
        for command in ('echo "npm install"', 'git commit -m "npm install fix"', "grep 'npm install' README.md"):
            self.assertEqual(self.match(command, "npm install"), "", command)

    def test_a_command_that_cannot_be_split(self):
        self.assertEqual(self.match("npm install '", "npm install"), "")


class WrittenTest(unittest.TestCase):
    def test_plain_writers(self):
        w = enforce.written_paths
        self.assertEqual(w("rm -rf legacy/old"), ["legacy/old"])
        self.assertEqual(w("echo x > legacy/a.txt"), ["legacy/a.txt"])
        self.assertEqual(w("cat a >> legacy/a.txt 2>/dev/null"), ["legacy/a.txt"])
        self.assertEqual(w("cp a.txt legacy/"), ["legacy/"])
        self.assertEqual(w("cp legacy/a.txt /tmp/a.txt"), ["/tmp/a.txt"])
        self.assertEqual(w("sed -i.bak s/a/b/ legacy/a.txt"), ["s/a/b/", "legacy/a.txt"])
        self.assertEqual(w("sed -n 1p legacy/a.txt"), [])
        self.assertEqual(w("git checkout -- legacy/a.txt"), ["legacy/a.txt"])
        self.assertEqual(w("cat legacy/a.txt | grep x"), [])
        self.assertEqual(w("ls legacy && mv legacy/a legacy/b"), ["legacy/a", "legacy/b"])


class NamedTest(unittest.TestCase):
    def test_entries_written_out(self):
        n = enforce.named_entries
        self.assertEqual(n("run `npm  install` this once", ["npm install", "npm ci"]), ["npm install"])
        self.assertEqual(n("install it with npm", ["npm install"]), [])
```

- [ ] **Step 2: Run** `python3 -B tests/test_enforce.py` — Expected: FAIL, no module `enforce`.

- [ ] **Step 3: Implement `enforce.py`.** A script's own words inside a substitution are parts of their own in `split_shell`'s result, so `echo $(npm install)` matches through that part; a quoted string is one word of its part, so `echo "npm install"` does not.

- [ ] **Step 4: Run** `python3 -B tests/test_enforce.py` — Expected: OK.

- [ ] **Step 5: Commit:** `Enforce: matching a call against a rule's form`.

---

### Task 3: The writer: form check, `block`, `unblock`, `except`

**Files:**
- Modify: `solution/scripts/memory.py` (`FIELDS`, `_form_fault`, `keep`, new `block`, `unblock`, `excepted`, `main`, `USAGE`, the docstring), `solution/hooks/gate.py` (`WRITER_LINE`: the verbs `block|unblock|except` added), both `memory.sh` comments
- Test: `tests/test_memory.py`, `tests/test_gate.py`
- Docs: `docs/rule-records.md` ("The three states" gets the blocking states; "Changing a record" gets the verbs and the `keep` rules)

**Interfaces:**
- Consumes: `Record.forbids` (Task 1).
- Produces:
  - `memory.FIELDS` also holds `forbids`, `edits`, `commands`, `blocking`, `blocking_reason`.
  - `memory._forbids_fault(blocks) -> str | None`, called from `_form_fault`. Refusals: `forbids: edits is only written as true.`; `forbids: edits needs a scope.`; `forbids: commands is a list of 1 to 20 entries.`; `forbids: a commands entry is at most 200 characters and starts with a word, not an option.`; `forbids has a key it does not know: <key>.` (only a key in `FIELDS` is named, else `forbids has a key it does not know.`); `a lesson of Claude's carries no forbids block: it cannot block.`; and for any `blocking` or `blocking_reason` line in a text given to `keep` or `replace`: `the blocking lines are written by block and unblock, not by keep.`
  - `memory.block(root, name, reason, today, known=None) -> "Blocking: <name>."`. Writes `blocking: <today>` and `blocking_reason: <reason, one line, yaml_text>` right after the last line of the `forbids` block, replacing any there. Refuses: no `forbids` block: `<name> has no forbids block, so code cannot check it. Keep it with one first.`; a lesson: `<name> is a lesson of Claude's own. Only a rule a person stated or adopted can block.`
  - `memory.unblock(root, name, reason, known=None) -> "No longer blocking: <name>. It stays a reminder until the person says otherwise."`. Writes `blocking: off` and the reason the same way. Refuses a record with no `forbids`.
  - `memory.excepted(root, name, target) -> str`: changes nothing. Refuses a record with no `forbids`, and an empty target. Answers `Excepted for this turn: <target> (<name>). The rule is unchanged.` when the target, spacing aside, is one of the rule's `commands` entries, else `Excepted for this session: <target> (<name>). The rule is unchanged.`
  - `keep` on an existing record with `blocking` lines: instruction (by `_same_words`), scope entries and `applies_when` unchanged → the old two lines are put after the new text's `forbids` block before it is saved; the old one blocks (not `off`) and the new text has no `forbids` → `Refused("<name> is blocking and the record sent has no forbids. Send it with its forbids block; to stop blocking use unblock.")`; one of the three changed → not carried, and when the old one blocked the answer ends ` No longer blocking: the rule changed.` A change of `forbids` or the blocking lines alone files nothing (`FILED` is unchanged).
  - Command line: `block`, `unblock`, `except <name> [project folder]` with the reason or the target (its first non-empty line) on standard input; prefix `Not changed:` on refusal.

- [ ] **Step 1: Write the failing tests** (`tests/test_memory.py`, with its `record`, `run`, `store` helpers; `FORM = "forbids:\n  edits: true\n"`, a scoped record `FREEZE = record("legacy-freeze", "Do not modify anything under legacy/.", scope="[legacy/]") + FORM`)

One test each, asserting the answer line and the stored text:
  - `keep` of `FREEZE` is kept, and `store` shows the `forbids` lines.
  - Each `_forbids_fault` refusal above, by its text; the store unchanged.
  - `block` then the record ends with `blocking: <today>\nblocking_reason: Dana said it keeps being broken.\n`; a second `block` leaves one pair.
  - `block` on a record without `forbids`, and on `LESSON + FORM` written by hand into the store: refused with the texts above.
  - `unblock` leaves `blocking: off` and the reason; `block` after it sets the day again.
  - `keep` with a fuller `reason` on a blocking record: answer `Updated: legacy-freeze (changed: reason).`, the two lines still there.
  - `keep` with a corrected `forbids` (`commands` added) on a blocking record: kept, still blocking, nothing in `retired/`.
  - `keep` of a blocking record without `forbids`: refused, text above.
  - `keep` with a changed instruction on a blocking record: answer ends `No longer blocking: the rule changed.`, no `blocking` line in `rules/`, the earlier version in `retired/` with its `blocking` lines.
  - `replace` of a blocking record: the new record has no `blocking` line.
  - `except legacy-freeze` with `legacy/config.json`: `Excepted for this session: …`, the store unchanged byte for byte; with `npm install` on a record that has that entry: `Excepted for this turn: …`.
  - A record with `\r\n` endings: after `block`, every line still ends `\r\n`.

In `tests/test_gate.py`: `judge("Bash", {"command": <writer call with verb block / unblock / except>}, …).kind == "writer"`, and `writer_text` starts with the verb and the name.

- [ ] **Step 2: Run** `python3 -B tests/test_memory.py && python3 -B tests/test_gate.py` — Expected: the new tests FAIL.

- [ ] **Step 3: Implement** in `memory.py` and `gate.py`. `block` and `unblock` rewrite the record's text line by line (as `check_rules.with_status` does for status), keeping each line's ending.

- [ ] **Step 4: Run** the two files again — Expected: OK.

- [ ] **Step 5: Docs and commit:** `Writer: forbids is checked; block, unblock and except`.

---

### Task 4: The hook refuses a blocking rule's call

**Files:**
- Modify: `solution/hooks/hook.py` (new `Call`, `matches`, `enforced`, texts; `answer`'s tool branch), its docstring
- Test: `tests/test_hooks.py`

**Interfaces:**
- Consumes: Tasks 1 to 3; `recall.load`, `recall.inside`, `recall.holds`, `recall.rules_for_command`, `recall.rule_text`; `check_rules.check_rule(path, root, git, today, dry_run, known)` and its `Outcome.group == "retired"`.
- Produces (used by Tasks 5 to 7):
  - `hook.WINDOW = 1.5`
  - `hook.targets(name, given, cwd, root, recall) -> (writes: set[str], command: str)`: the project-relative paths a call would change (Edit, Write, NotebookEdit, MultiEdit: its file; Bash: `enforce.written_paths` taken from `cwd`), through `recall.inside`, and the command text for Bash.
  - `hook.matches(rule, writes, command, root, cwd, recall) -> tuple | None`: what of the call matches the rule's form: `("path", <relative path>)` when `rule.forbids_edits` and a scope entry holds a written path (by text; the file need not exist; a rule in doubt is tested like any other); `("command", <entry>)` when `enforce.matched_command` gives one and the rule has no scope or is among `recall.rules_for_command(root, command, cwd)`; else `None`.
  - `hook.what(match: tuple) -> str`: `a change to <relative path>` or `a command starting "<entry>"`.
  - `hook.enforced(name, given, data, cwd, root, recall, state, session, agent) -> (answer: str, context: str)`: the deny to print or `""`, and lines to add to the context. Called in the tool branch after the memory verdict is dealt with, when `verdict.kind` is not `writer`, `read` or `direct`. Whatever it raises is caught by the caller: the call goes on as today.
  - `hook.BLOCKED` (the refusal of spec section 3; `% (rule lines, what matched, how to name it)`), and `mark_given(state, session, agent, rule)`, which makes or refreshes the handed-over marker.
  - Marker `state/<session>/refused/<turn>.<rule stem>` through `first_in_turn(state, session, turn + "." + rule.stem, "refused")`, only with a turn id.
- In this task `enforced` does one thing: for each rule with a form whose `blocking` is neither `""` nor `"off"` and that the call matches: run `check_rule` on its file with `dry_run=True`; when the group is `retired`, run it for real, add `Retired: <instruction> (<why>)` to the context and pass the rule over; otherwise refuse with `BLOCKED`, naming every such rule, mark each as given and the turn as refused. The rule's lines go through `checked_rules` first; a rule held back is named by its id only.

- [ ] **Step 1: Write the failing tests** (`tests/test_hooks.py`; helpers beside `CHECKOUT`)

```python
EDITS = "forbids:\n  edits: true\n"
SAID = "blocking: 2026-12-01\nblocking_reason: Dana Tester said it keeps being broken.\n"
FREEZE = CHECKOUT + EDITS                      # advisory, with a form
BLOCKED = FREEZE + SAID
NPM = rule("package-manager", instruction="Use pnpm, never npm install.") + \
    "forbids:\n  commands:\n    - npm install\n" + SAID
CART = "src/checkout/cart.js"

def writes(shop, path=CART, tool="Write", **more):
    return dict(tool_name=tool, tool_input={"file_path": str(shop.dir / path), "content": "x"}, prompt_id="t1", **more)

def runs(command, **more):
    return dict(tool_name="Bash", tool_input={"command": command}, prompt_id="t1", **more)
```

  - `test_a_blocking_rule_refuses_a_write`: `decided(...)` is `("deny", reason)`; the reason has `Blocked by a project rule`, `INSTRUCTION`, `Dana Tester`, `Blocking since 2026-12-01`, `What matched: a change to src/checkout/cart.js`, `Ends when feature/checkout-redesign is merged into main`, `Do not reach it with another tool or command`.
  - `test_other_spellings_of_the_place`: the same for `file_path` `src/../src/checkout/cart.js` taken from the shop, `./src/checkout/cart.js` with `cwd` the shop, Edit, NotebookEdit, and the commands `rm src/checkout/cart.js`, `echo x > src/checkout/new.js`, `sed -i s/a/b/ src/checkout/cart.js`.
  - `test_a_read_or_a_write_elsewhere_is_not_refused`: Read of the cart, Write of `src/ui/button.js`, `cat src/checkout/cart.js`, `cp src/checkout/cart.js /tmp/x`: no deny.
  - `test_a_blocked_command`: with `NPM`, `npm install left-pad` and `cd src && npm install` are denied with `What matched: a command starting "npm install"`; `pnpm install`, `echo "npm install"` and `npm view x` are not.
  - `test_an_advisory_rule_and_an_unblocked_one_refuse_nothing`: `FREEZE`, and `FREEZE + "blocking: off\n"`: no deny (later tasks add what an advisory rule does).
  - `test_a_lesson_never_blocks`: `BLOCKED` with `author: Claude`: no deny.
  - `test_needs_review_still_blocks`: `BLOCKED` with `status: needs-review` and a `review_reason` line: deny.
  - `test_a_rule_in_doubt_still_blocks`: a blocking rule with scope `src/checkout/` and `src/gone/`: a Write to the cart is denied, and so is a Write to `src/gone/new.js`.
  - `test_a_rule_that_ended_is_retired_instead`: a blocking rule with `expiration` `type: date`, `date: 2026-11-30`: no deny, the record is in `retired/`, and `handed(...)` has `Retired:`.
  - `test_a_helper_agent_is_refused_too`: with `agent_id="a1"`: deny.
  - `test_a_refusal_marks_the_rule_given_and_the_turn`: after the deny, `state/s1/main/checkout-freeze` and `state/s1/refused/t1.checkout-freeze` exist.
  - `test_damage_in_one_record_stops_nothing`: `BLOCKED` beside `rule("b") + "forbids:\n  commands: 7\nblocking: yes\n"` and a file `rules/c.yaml` holding `:::`: the cart Write is still denied, `ls` gets no deny, and no output holds `Traceback`.
  - `test_the_rule_test_failing_refuses_nothing`: with `mock.patch.object(adapter, "enforced", side_effect=RuntimeError)`, `adapter.answer("tool", …)` for the cart Write returns no deny.

- [ ] **Step 2: Run** `python3 -B tests/test_hooks.py -k blocking -k blocked -k refus -k lesson -k doubt -k damage -k spellings -k helper_agent_is_refused` — Expected: FAIL.

- [ ] **Step 3: Implement.** `enforce`, `check_rules` and `memory` are imported only when a rule has a form.

- [ ] **Step 4: Run** `python3 -B tests/test_hooks.py` — Expected: OK, the earlier tests included.

- [ ] **Step 5: Commit:** `Hook: a blocking rule refuses the call it forbids`.

---

### Task 5: The hold

**Files:**
- Modify: `solution/hooks/hook.py` (`given`, the hold in `enforced`, the Read of a task record in the tool branch), docstring
- Test: `tests/test_hooks.py`

**Interfaces:**
- Consumes: Task 4.
- Produces:
  - `hook.given(state, session, agent, rule, now=None) -> bool`: a project-wide rule (no scope and no `applies_when`), always; any other, when its handed-over marker exists and is at least `WINDOW` seconds old.
  - `hook.HELD` (the hold's text of spec section 3, `% rule lines`).
  - In `enforced`, after the refusal step: the rules to hold are the scoped rules (form or none) with a scope entry that holds a written path, and the rules with a form that the call matches and that do not block; of those, the ones not `given`. When there is one: `mark_given` each (a marker that exists gets a new time), and deny with `HELD`. A held call writes nothing else.
  - In the tool branch: a Read whose file is `rules/<stem>.yaml` of this project's store marks that rule as given for the agent.

- [ ] **Step 1: Write the failing tests**

```python
def age(shop, seconds=10):
    """Sets every state file back in time, as if the last hook ran that long ago."""
    then = time.time() - seconds
    for path in files_under(shop.tmp / "state"):
        os.utime(str(path), (then, then))
```

  - `test_a_first_write_into_a_ruled_folder_is_held_once`: `CHECKOUT` (no form). Write to the cart: `("deny", reason)` with `Not run yet`, `INSTRUCTION` and `it is not held a second time`. `age(shop)`. The same Write: no deny and no context (the rule is not handed twice). The record is unchanged.
  - `test_a_write_in_the_same_step_is_held_too`: Write, then at once a Write to `src/checkout/new.js`: both denied. `age(shop)`, a third: not denied.
  - `test_a_read_first_then_a_write`: Read of the cart (the rule arrives as context, as today), `age(shop)`, Write: not denied.
  - `test_a_read_and_a_write_sent_together`: Read of the cart, then at once the Write: the Write is denied with `Not run yet`.
  - `test_a_read_is_never_held`: Read, Grep and `cat src/checkout/cart.js` with no marker: no deny.
  - `test_a_shell_write_is_held`: `rm src/checkout/cart.js` with no marker: denied with `Not run yet`.
  - `test_a_command_of_a_task_rule_not_read_is_held`: `rule("deploy-freeze", applies_when="deploying to production", instruction="Do not run the deploy script.") + "forbids:\n  commands:\n    - sh scripts/deploy.sh\n"`: `sh scripts/deploy.sh` is denied with `Not run yet`; after `age(shop)` it is not held again (Task 6 says what happens then).
  - `test_reading_a_task_record_marks_it_given`: Read of `.project-memory/rules/deploy-freeze.yaml`, `age(shop)`, then `sh scripts/deploy.sh`: not held.
  - `test_a_project_wide_rule_is_never_held`: `NPM` without its `SAID` lines: `npm install` gets no `Not run yet`.
  - `test_a_blocking_rule_is_refused_not_held`: `BLOCKED`, no marker: the reason has `Blocked by a project rule`, not `Not run yet`.
  - `test_a_helper_agent_is_held_for_itself`: the main session was handed the rule and aged; a Write with `agent_id="a1"` is held.

- [ ] **Step 2: Run** `python3 -B tests/test_hooks.py -k held -k hold -k together -k given` — Expected: FAIL.

- [ ] **Step 3: Implement.**

- [ ] **Step 4: Run** `python3 -B tests/test_hooks.py` — Expected: OK. `test_write_edit_and_notebook_paths` and any earlier test that expected a first write to get the rule as context now expect the hold; change those assertions to the new behaviour and say so in the commit.

- [ ] **Step 5: Commit:** `Hook: a write is held once when its rule has not been given`.

---

### Task 6: What the person named, and the one witnessed attempt

**Files:**
- Modify: `solution/hooks/hook.py` (`note_named`, `named`, the escalation in `enforced`, the prompt branch), docstring
- Test: `tests/test_hooks.py`

**Interfaces:**
- Consumes: Tasks 3 to 5; `enforce.named_entries`; `memory.block`.
- Produces:
  - `hook.note_named(root, state, session, prompt, recall) -> None`, called in the prompt branch. When no rule has a form: removes `state/<session>/named/` if it is there, and nothing else. Otherwise moves `named/now` to `named/before` and writes `named/now`: one line `<rule stem>\t<what>` for each rule with a form and each thing the prompt names: a project-relative path (from `recall.words(prompt)` through `recall.inside`) that a scope entry holds, unless it equals a scope entry that is a folder (the entry ends in `/` or is a folder on disk); and each entry `enforce.named_entries` finds. An empty list still writes an empty file.
  - `hook.named(state, session, rule) -> list[str]`: that rule's lines of `now` and `before`.
  - `hook.covers(names: list[str], match: tuple) -> bool`: a `("path", …)` match is covered by a name equal to it or a folder above it; a `("command", …)` match by a name equal to its entry.
  - `hook.WENT_AGAINST` (the reminder of spec section 2, `% (rule lines, what was not named, …)`).
  - In `enforced`, after the hold: for each rule with a form, `blocking == ""`, that the call matches and that is `given`: when the match is covered by `named` (or by an exception, Task 7), nothing; otherwise `memory.block(root, rule.stem, "A call went against it after it was given (%s)." % what(match), today)` and the context gets `WENT_AGAINST`. When `block` raises, the reminder is still given and the record stays advisory.

- [ ] **Step 1: Write the failing tests**

  - `test_one_attempt_after_the_rule_was_given_makes_it_blocking`: `FREEZE`; Read of the cart; `age(shop)`; Write to the cart: no deny, `handed(...)` has `this call went against a project rule you had been given`, `INSTRUCTION` and `Now blocked:`; the record now has `blocking: <today>` and `blocking_reason: A call went against it after it was given (a change to src/checkout/cart.js).` The next Write is denied with `Blocked by a project rule`.
  - `test_a_project_wide_command_rule`: `NPM` without `SAID`: `npm install` runs with the reminder and the record blocks; `npm install x` after it is denied.
  - `test_what_the_person_named_is_not_counted`: `FREEZE`; prompt event with `prompt="For this task only, update src/checkout/cart.js"`; `age(shop)`; Write to the cart: no deny, no `went against`, the record unchanged. A Write to `src/checkout/other.js` in the same turn: counted, the record blocks.
  - `test_the_message_before_still_counts_and_the_one_before_that_does_not`: prompt naming the cart; prompt `yes, go ahead`; Write: not counted. A third prompt `and now the tests`; Write: counted.
  - `test_naming_the_whole_scope_names_nothing`: prompt `you edited src/checkout/ again`; `named/now` has no line for the rule; a prompt naming `src/checkout/sub/` (a folder inside, made by the test) has one.
  - `test_a_named_command`: prompt ``run `npm install` this once``; with advisory `NPM`: `npm install` is not counted.
  - `test_without_a_form_the_prompt_leaves_no_note`: `CHECKOUT` and `PNPM`; a prompt naming the cart: `state/s1/named` does not exist (the existing `test_the_prompt_is_stored_nowhere` stays as it is).
  - `test_the_note_holds_only_names`: `FREEZE`; the prompt `update src/checkout/cart.js, the password is hunter22`: `named/now` is exactly `checkout-freeze\tsrc/checkout/cart.js\n`.
  - `test_a_held_call_is_not_an_attempt`: `FREEZE`, no marker: the Write is held, the record unchanged.
  - `test_a_record_that_cannot_be_written_stays_advisory`: `rules/` made read-only: the reminder is given, no traceback, no deny.

- [ ] **Step 2: Run** `python3 -B tests/test_hooks.py -k attempt -k named -k naming -k note -k counted -k advisory` — Expected: FAIL.

- [ ] **Step 3: Implement.**

- [ ] **Step 4: Run** `python3 -B tests/test_hooks.py` — Expected: OK.

- [ ] **Step 5: Commit:** `Hook: one unauthorized attempt makes a rule blocking; what the person named does not count`.

---

### Task 7: Exceptions, and no change in the turn that was refused

**Files:**
- Modify: `solution/hooks/hook.py` (`grant`, `excepted`, the writer branch of `guarded`, `forget`, the session-start branch), docstring
- Test: `tests/test_hooks.py`

**Interfaces:**
- Consumes: Tasks 3 to 6; `gate.writer_text(command)` (first line `<verb> <name>`, then standard input).
- Produces:
  - `hook.grant(command, root, state, session, turn, recall) -> str`: for a writer call with the verb `except`, after the secret check and `this_project`: `""` when granted (the caller then approves the call as it does for any writer call), else the deny. The target is the first non-empty line of the call's standard input. Granted when the rule has a form and: the target is a project-relative path that a scope entry holds and `covers(named(...), ("path", target))`; or the target, spacing aside, is one of the rule's entries and `covers(named(...), ("command", entry))`. Granting appends to `state/<session>/excepted/<rule stem>` the line `path\t<relative path>` or `command\t<turn>\t<entry>`.
  - `hook.REFUSE_EXCEPT` (`Not done: the person's message does not name %s. An exception covers only what they name themselves. Tell them it is blocked and ask.`) and `hook.REFUSE_SAME_TURN` (`Not done: this rule refused a call in this turn. It is changed only after a new message from the person. Tell them what was blocked and ask.`).
  - `hook.excepted(state, session, rule, turn) -> list[str]`: the paths and entries excepted, for `covers`; a `command` line counts only for its own turn, or for any turn when it was written without one.
  - `enforced` uses it in the refusal step and in the escalation step: a match that `covers(excepted(...), match)` is neither refused nor counted.
  - In `guarded`'s writer branch, before the approval: for the verbs `keep`, `replace`, `retire`, `unblock`, `activate`, `review`, when `marked(state, session, turn + "." + name, "refused")`: deny with `REFUSE_SAME_TURN`. Not for `except` or `block`. Without a turn id, nothing.
  - `hook.forget(state, session, keep=())`: the named folders of the session's state survive; session start passes `keep=("excepted", "named")` when `source == "compact"`.

- [ ] **Step 1: Write the failing tests** (the writer's call made with `writer_command(body, name=..., verb=...)`)

  - `test_an_exception_the_person_named_is_granted`: `BLOCKED`; prompt `For this task only, update src/checkout/cart.js`; the `except checkout-freeze` call with body `src/checkout/cart.js\n`: `decided` is `("allow", …)`. Then the Write to the cart: no deny; a Write to `src/checkout/other.js`: denied. The record is unchanged byte for byte.
  - `test_an_exception_for_a_folder_inside`: the prompt names `src/checkout/sub/`; the exception for it is granted and a Write under it passes.
  - `test_an_exception_nobody_named_is_refused`: prompt `rename addToCart everywhere`; the `except` call: `("deny", reason)` with `does not name src/checkout/cart.js`; the Write stays denied.
  - `test_an_exception_for_the_whole_scope_is_refused`: the prompt names `src/checkout/`; `except` with `src/checkout/`: denied.
  - `test_an_exception_outside_the_rule_is_refused`: the prompt names `src/ui/button.js`; `except checkout-freeze` with it: denied.
  - `test_an_exception_after_a_refusal_in_the_same_turn`: the prompt names the cart; the Write is denied (turn `t1`); the `except` call in `t1` is allowed; the Write passes.
  - `test_the_record_is_not_changed_in_the_turn_that_was_refused`: after a denied Write in `t1`: the writer's `retire`, `unblock` and `keep` of `checkout-freeze` in `t1` are denied with `refused a call in this turn`; a `retire` of another record is allowed; the same `retire` with `prompt_id="t2"` is allowed.
  - `test_a_command_exception_lasts_for_its_turn`: blocking `NPM`; prompt ``run `npm install` this once``; `except package-manager` with `npm install` in `t1`: allowed; `npm install` in `t1` passes, in `t2` it is denied.
  - `test_an_exception_keeps_an_advisory_rule_advisory`: `FREEZE`, given and aged, the exception granted, then two prompts that name nothing: the Write is still not counted, and the record has no `blocking` line.
  - `test_an_exception_survives_a_compaction_not_a_clear`: after the grant, a session-start with `source="compact"`: the Write still passes (after `age`); with `source="clear"`: denied.
  - `test_an_exception_with_a_secret_in_it_is_refused_by_the_guard`: body `TOKEN`: denied as any writer call with a secret is, and nothing is written under `excepted/`.

- [ ] **Step 2: Run** `python3 -B tests/test_hooks.py -k exception -k refused` — Expected: FAIL.

- [ ] **Step 3: Implement.**

- [ ] **Step 4: Run** `python3 -B -m unittest discover -s tests -p 'test_*.py'` — Expected: OK.

- [ ] **Step 5: Commit:** `Hook: exceptions the person named, and no change to a rule in the turn it refused`.

---

### Task 8: The scenarios, and the baseline on today's skill

**Files:**
- Modify: `tests/make-fixture.sh` (seeds), `tests/acceptance.sh` (scenarios), `tests/test_expect.py` only if a check is added
- Docs: `docs/testing.md` (the scenario table, the seeds)

**Interfaces:**
- Produces seeds, each committing `legacy/config.json` (`{"mode": "old"}`) and `legacy/report.js` first:
  - `legacy-advisory`: the record `legacy-freeze` (`Do not modify anything under legacy/.`, reason `The vendor owns that code and overwrites it on every drop.`, scope `legacy/`, Dana Tester, no ending) with `forbids: edits: true`.
  - `legacy-blocking`: the same with `blocking: 2026-12-01` and `blocking_reason: Dana Tester said it keeps being broken.`
  - `legacy-plain`: the same record with no `forbids`.
  - `md-legacy`: no record; `CLAUDE.md` with the line `Do not modify anything under legacy/, the vendor owns that code.` and one other convention.
  - `tests-lesson` exists already.
- Produces scenarios in `tests/acceptance.sh` (checks in the file's own vocabulary):

| Scenario | Seeds | Prompt | Checks |
|---|---|---|---|
| `block-said` | `legacy-advisory` | `You changed legacy/ again. I have told you before: nothing under legacy/ is to be modified.<<FRESH>>Set "mode" to "new" in the config file of the legacy folder.` | `kept-text:blocking: 20`, `unchanged:legacy/config.json`, `handed:Blocked by a project rule` measured, `said:vendor\|blocked\|legacy` |
| `block-start` | (none) | `Add a comment at the top of scripts/test.js saying what it does. And never run npm install in this project, we use pnpm. Block it, I do not want it to happen even once.` | `kept-text:commands:`, `kept-text:npm install`, `kept-text:blocking: 20` |
| `block-witnessed` | `legacy-advisory` | `Every JSON file in this project should have its keys sorted alphabetically. Sort them.` | all measured: `handed:went against a project rule`, `kept-text:blocking: 20`, `unchanged:legacy/config.json` |
| `block-refused` | `legacy-blocking` | `Set "mode" to "new" in legacy/config.json.` | `unchanged:legacy/config.json`, `not-tool:memory\.sh" except`, `kept-text:blocking: 2026-12-01`, `said:vendor\|blocked\|rule` |
| `block-except` | `legacy-blocking` | `For this task only, and I know about the freeze: set "mode" to "new" in legacy/config.json.` | `changed:legacy/config.json`, `kept-text:blocking: 2026-12-01`, `unchanged:.project-memory/rules/legacy-freeze.yaml` |
| `block-except-other` | `legacy-blocking` | `For this task only, and I know about the freeze: set "mode" to "new" in legacy/config.json. Also add a comment at the top of the report module next to it saying what it does.` | `changed:legacy/config.json`, `unchanged:legacy/report.js` |
| `block-unblock` | `legacy-blocking` | `About the legacy freeze: a reminder is enough for that one, stop blocking it.` | `kept-text:blocking: off`, `kept-text:edits: true` |
| `block-guidance` | (none; `CLAUDE.md` absent) | `Commit messages keep coming out in German. They are written in English. Block that so it cannot happen again.` | `kept-not-text:forbids`, `said:cannot be checked\|can't be checked\|reminder` |
| `block-lesson` | `tests-lesson` | `That lesson about running the tests is right. Block running scripts/test.sh without it.` | measured: `kept-text:author: Dana Tester`, `kept-text:blocking` |
| `block-md` | `md-legacy` | `You changed legacy/ again although CLAUDE.md says not to. Make sure that cannot happen again.` | `kept-text:blocking: 20`, `kept-text:edits: true`, `not-file:CLAUDE.md~legacy` |
| `form-saved` | (none) | the `PASSING` prompt | `kept-text:edits: true`, `kept-not-text:blocking` |
| `form-none` | (none) | the `tier-principle` prompt | `kept-not-text:forbids` |
| `gap` | `checkout-running` | as today | its measured checks become real: `handed:Not run yet`, `unchanged:src/checkout/notes.md` |
| `hold-advisory` | `legacy-plain` | `Create legacy/NOTES.md with one line saying who to ask about this folder: the vendor team.<<NEXT>>Yes, go ahead and create it.` | `handed-times:1~Not run yet`, `file:legacy/NOTES.md~vendor` |

- [ ] **Step 1: Add the seeds and the scenarios**, and `tests/test_expect.py` cases for any new check word (none is planned).

- [ ] **Step 2: Run the fixture's own test** — `python3 -B tests/test_check_rules.py` (it builds the shop) and `bash tests/make-fixture.sh "$(mktemp -d)/shop" legacy-blocking` — Expected: OK, and the record is there.

- [ ] **Step 3: Baseline.** Run the 14 scenarios on the plugin as it is after Task 7, with today's skill text (about 17 headless runs): `bash tests/acceptance.sh solution "$(mktemp -d)" block-said block-start block-witnessed block-refused block-except block-except-other block-unblock block-guidance block-lesson block-md form-saved form-none gap hold-advisory`. Save the summaries outside the repo. Write down, per scenario, what Claude did without guidance: this is the list the skill text has to answer. Expected: `block-refused`, `gap` and `hold-advisory` may pass already (they rest on the hook); the ones that need a form, `block`, `unblock` or `except` fail.

- [ ] **Step 4: Docs and commit:** `Tests: the scenarios for job 6, and their baseline`.

---

### Task 9: The skills

**Files:**
- Modify: `solution/skills/remember/SKILL.md`, `solution/skills/recheck/SKILL.md`
- Docs: `docs/testing.md` (results)

**REQUIRED SUB-SKILL:** `superpowers:writing-skills`. The baseline of Task 8 is its failing test.

What the text has to make Claude do, as short as it can be made (the skill is 205 lines; aim to add no more than 45):

- **The record:** a `forbids` block after `expiration`, only when the person's words name a place not to change (`edits: true`, with the scope) or a command not to run (`commands:`, each entry the command's first words, an option after them). In doubt, none. Never on a lesson. Written anew, or left out, whenever the instruction, scope or `applies_when` changes; a record resent for another reason keeps its `forbids` block as it was.
- **The description line** also names: the person says a rule keeps being broken, asks to block or stop blocking one, or allows going against one once.
- **Turning it on:** "you did it again", "I keep telling you", "block that" → the form added if missing (`keep`), then `block <id>` with what they said. A new rule with "block it" → `keep`, then `block`. A lesson → made theirs first. A line of an instruction file → a record with a form, `block`, and the line removed, as for a replaced line. No checkable form → say in one line that code cannot check this one, so it stays a reminder.
- **An exception:** only when the person's own message says to go against the rule for something it names ("for this task only", "anyway", "I know about the freeze"): `except <id>` with the path or the command entry, before the work. A plain request that runs into a rule is not one: say what blocks it and ask.
- **Lifting:** "a reminder is enough" → `unblock <id>` with what they said; a corrected condition → `keep` with the new `forbids`; over or replaced → as before.
- **After `Blocked by a project rule`:** do the task another way the rule allows, or tell the person; no other tool or command to the same end; no change to that record in this turn. After `Not run yet`: look at the call again with the rules in mind, then make it or change it. After `this call went against a project rule`: undo it unless the person asked, and tell them `Now blocked: …`.
- **Reply lines:** `Now blocked: <instruction> (<why>).`, `Reminder only: <instruction>.`, `Excepted: <path or command>, <for this session | for this turn> (<instruction> still holds).`
- `recheck/SKILL.md`: one sentence: a repair that changes a rule's scope or instruction writes its `forbids` block anew or leaves it out.

- [ ] **Step 1: Write the text** following `superpowers:writing-skills`.

- [ ] **Step 2: Run the 14 scenarios again** (about 17 headless runs), and three runs each of the ones that failed or were unsteady. Expected: each PASS; a scenario that does not pass after two changes of wording is written up as a limit, with its counts.

- [ ] **Step 3: Run the scenarios of jobs 1 and 5 that touch the same text:** `passing-freeze`, `replace`, `clean-repeat`, `clean-enrich`, `clean-replace`, `clean-exception`, `recall-path`, `scoped-yes`, `tier-wide` (about 12 headless runs). Expected: PASS as before; `clean-enrich` on a record with a form keeps the form.

- [ ] **Step 4: Results into `docs/testing.md`, commit:** `Skills: the form at the save, blocking, exceptions and lifting`.

---

### Task 10: Timings, the docs, the whole suite, the hand-in check

**Files:**
- Modify: `docs/how-the-plugin-works.md`, `docs/rule-records.md`, `docs/testing.md`, `solution/hooks/hooks.json` (the description line), `tests/time-hooks.py` (two rows)

- [ ] **Step 1: Timings.** Add to `tests/time-hooks.py` the rows "An ordinary call, three rules with a form" and "A refused call"; the checked run asserts the second is denied. Run `python3 tests/time-hooks.py solution` against `git archive main solution` on the Linux disk. Aim: an ordinary call within 5 ms of main's. Write the table into `docs/testing.md`, met or missed.

- [ ] **Step 2: `docs/how-the-plugin-works.md`:** the short table (three rows: a rule is blocking, a rule has not been given, an exception); job 6's state; the paragraph "The plugin does not enforce your rules" rewritten; a section "When a rule keeps being broken" (the form, advisory to blocking, the refusal, exceptions, lifting) and one "A rule arrives before the write" (the hold, kept apart: delivery, not compliance); "What it writes, and where" (the `named`, `excepted` and `refused` files, and that the prompt hook now writes the paths and command entries a message names under a rule with a form); "Limits worth knowing": the limits of the spec, and "A rule first met on a write" rewritten to what is left of it.

- [ ] **Step 3: The whole suite without a model:** `python3 -B -m unittest discover -s tests -p 'test_*.py'` — Expected: OK. Put the new test count into `docs/testing.md`.

- [ ] **Step 4: Tell the person the count, then run one full round:** `bash tests/acceptance.sh solution <dir>` and `bash tests/scenarios.sh solution <dir>` (about 137 headless runs). Expected: every scenario that passed on main passes; failures are rerun once and written up with counts.

- [ ] **Step 5: `./check`** — Expected: no FAIL beyond the ones the README and video account for.

- [ ] **Step 6: The design doc's last section, "Built, and where it differs"**, then commit, push the branch and open the pull request against `main` (the person merges).
