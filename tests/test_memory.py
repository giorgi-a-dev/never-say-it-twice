#!/usr/bin/env python3
"""Tests for solution/scripts/memory.py, the only code that changes .project-memory/, and for the
memory.sh launchers of the remember and recheck skills.

Run: python3 tests/test_memory.py

Most tests run memory.sh as a separate process in the throwaway shop of make-fixture.sh and look
at what it printed and what it left on disk. Every made-up secret is built at run time by joining
pieces, so that no file in the repo holds one whole (./check looks for them).
"""
import datetime
import os
import shutil
import subprocess
import sys
import unittest

from test_check_rules import ENV, REPO, Shop

sys.path.insert(0, str(REPO / "solution" / "scripts"))
import guard  # noqa: E402
import memory  # noqa: E402

SH = shutil.which("sh")  # by its full path, so a test can give the launcher a PATH without python3
LAUNCHERS = [REPO / "solution" / "skills" / "remember" / "memory.sh",
             REPO / "solution" / "skills" / "recheck" / "memory.sh"]
TODAY = datetime.date(2026, 12, 6)

TOKEN = "gh" + "p_" + "x7Qm" * 9
PW = "my" + "Little" + "Cat"
STAGING = "Qx7m" + "T2vL" + "9pR4wZ"  # a value only the shop's .env says is secret

# What the machine running the tests may have set for its own Claude Code session.
OWN = ("CLAUDE_PROJECT_DIR", "CLAUDE_PLUGIN_DATA", "CLAUDE_PLUGIN_ROOT")
BASE_ENV = {key: value for key, value in ENV.items() if key not in OWN}

RECORD = """\
id: {id}
instruction: {instruction}
reason: not given
scope: {scope}
author: Dana Tester
created: 2026-12-05
status: {status}
expiration:
{expiration}
"""

FREEZE = """\
id: checkout-freeze
instruction: Do not modify anything under src/checkout.
reason: Lena is rewriting it on the redesign branch, and edits would conflict.
scope:
  - src/checkout/
author: Dana Tester
created: 2026-12-01
status: active
expiration:
  type: branch_merged
  branch: feature/checkout-redesign
  target: main
"""


def record(rule_id="package-manager", instruction="Use pnpm, never npm.", scope="[]", status="active",
           expiration="type: none"):
    indented = "\n".join("  " + line for line in expiration.splitlines())
    return RECORD.format(id=rule_id, instruction=instruction, scope=scope, status=status, expiration=indented)


LESSON = record("running-tests", instruction="Run the tests with SHOP_ENV=test set.").replace(
    "author: Dana Tester", "author: Claude")


def words(count):
    """A text of exactly count characters, in words, ending with a full stop."""
    return ("word " * count)[:count - 1] + "."


def run(verb_and_name, text="", cwd=None, env=None, launcher=LAUNCHERS[0]):
    """Runs `sh memory.sh <verb> <name>` with text (str or bytes) on standard input."""
    data = text.encode("utf-8") if isinstance(text, str) else text
    return subprocess.run([SH, str(launcher)] + list(verb_and_name), input=data, capture_output=True,
                          cwd=str(cwd), env=dict(BASE_ENV, **(env or {})))


def store(shop):
    """Every file under the shop's .project-memory/, with its bytes."""
    folder = shop.dir / ".project-memory"
    return {path.relative_to(folder).as_posix(): path.read_bytes()
            for path in folder.rglob("*") if path.is_file()} if folder.exists() else None


class MemoryTest(unittest.TestCase):
    maxDiff = None

    def answer(self, done, code=0):
        """The one line the writer printed; checks the exit code, an empty stderr and no traceback."""
        out, err = done.stdout.decode("utf-8"), done.stderr.decode("utf-8")
        self.assertEqual(done.returncode, code, out + err)
        self.assertEqual(err, "")
        self.assertNotIn("Traceback", out)
        self.assertEqual(len(out.splitlines()), 1, out)
        return out.strip()

    # --- keep ---------------------------------------------------------------------------------

    def test_keep_creates_the_store(self):
        shop = Shop(self)
        self.assertFalse((shop.dir / ".project-memory").exists())
        text = record()
        line = self.answer(run(["keep", "package-manager"], text, cwd=shop.dir))
        self.assertEqual(line, "Kept: package-manager.")
        self.assertEqual((shop.rules / "package-manager.yaml").read_text(), text)
        self.assertEqual(sorted(store(shop)), ["rules/package-manager.yaml"])

    def test_keep_saves_the_text_with_one_closing_newline(self):
        shop = Shop(self)
        self.answer(run(["keep", "package-manager"], record() + "\n\n", cwd=shop.dir))
        self.assertEqual((shop.rules / "package-manager.yaml").read_text(), record())

    def test_keep_from_a_subfolder_and_a_path_with_a_space(self):
        first = Shop(self)
        shop = first.tmp / "my shop"
        shutil.copytree(str(first.dir), str(shop), symlinks=True)
        line = self.answer(run(["keep", "package-manager"], record(), cwd=shop / "src" / "ui"))
        self.assertEqual(line, "Kept: package-manager.")
        self.assertEqual((shop / ".project-memory" / "rules" / "package-manager.yaml").read_text(), record())
        self.assertFalse((shop / "src" / "ui" / ".project-memory").exists())

        other = first.tmp / "elsewhere"
        other.mkdir()
        text = record("deploy-freeze", "Do not deploy on Fridays.")
        line = self.answer(run(["keep", "deploy-freeze"], text, cwd=other, env={"CLAUDE_PROJECT_DIR": str(shop)}))
        self.assertEqual(line, "Kept: deploy-freeze.")
        self.assertEqual((shop / ".project-memory" / "rules" / "deploy-freeze.yaml").read_text(), text)
        self.assertFalse((other / ".project-memory").exists())

    def test_the_four_verbs_take_the_project_folder_as_a_third_argument(self):
        # Claude's shell commands get no CLAUDE_PROJECT_DIR, so the skill can name the folder itself.
        shop = Shop(self)
        other = shop.tmp / "elsewhere"
        other.mkdir()
        folder = str(shop.dir)
        line = self.answer(run(["keep", "package-manager", folder], record(), cwd=other))
        self.assertEqual(line, "Kept: package-manager.")
        self.assertEqual((shop.rules / "package-manager.yaml").read_text(), record())
        self.answer(run(["review", "package-manager", folder], "Check it.", cwd=other))
        self.assertIn("status: needs-review", (shop.rules / "package-manager.yaml").read_text())
        self.answer(run(["activate", "package-manager", folder], cwd=other))
        self.assertIn("status: active", (shop.rules / "package-manager.yaml").read_text())
        line = self.answer(run(["replace", "package-manager", folder], record("node-tool"), cwd=other))
        self.assertEqual(line, "Replaced: package-manager by node-tool. The earlier version is in "
                               ".project-memory/retired/package-manager.yaml.")
        self.answer(run(["retire", "node-tool", folder], "Done.", cwd=other))
        self.assertEqual(sorted(store(shop)), ["retired/node-tool.yaml", "retired/package-manager.yaml"])
        self.assertFalse((other / ".project-memory").exists())

        # Not a folder: refused, and nothing is written. Four words are still wrong.
        before = store(shop)
        missing = str(other / "not-there")
        line = self.answer(run(["keep", "deploy-freeze", missing], record("deploy-freeze"), cwd=shop.dir), 1)
        self.assertEqual(line, "Not kept: the project folder given after the name is no such folder.")
        line = self.answer(run(["replace", "package-manager", missing], record("deploy-freeze"), cwd=shop.dir), 1)
        self.assertEqual(line, "Not kept: the project folder given after the name is no such folder.")
        for verb, text in (("retire", "Done."), ("review", "Check it."), ("activate", "")):
            with self.subTest(verb=verb):
                line = self.answer(run([verb, "package-manager", missing], text, cwd=shop.dir), 1)
                self.assertEqual(line, "Not changed: the project folder given after the name is no such folder.")
        line = self.answer(run(["keep", "deploy-freeze", str(shop.dir / "README.md")], record("deploy-freeze"),
                               cwd=shop.dir), 1)
        self.assertEqual(line, "Not kept: the project folder given after the name is no such folder.")
        self.assertEqual(store(shop), before)
        self.assertFalse((other / ".project-memory").exists())
        line = self.answer(run(["keep", "deploy-freeze", folder, "more"], record("deploy-freeze"), cwd=shop.dir), 1)
        self.assertTrue(line.startswith("Not kept: call it as"), line)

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
            "status: retired\nretired: %s\nretired_reason: \"Replaced by a newer version of this record. It now says: "
            "Use yarn, never npm.\"\nreplaced_by: package-manager\n" % today))

    def test_keep_files_on_a_changed_scope_applies_when_or_ending(self):
        old = record()
        cases = [
            ("scope", record(scope="\n  - src/")),
            ("applies_when", old.replace("scope: []\n", "scope: []\napplies_when: deploying to production\n")),
            ("expiration", record(expiration="type: date\ndate: 2027-01-31")),
        ]
        for key, new in cases:
            with self.subTest(key=key):
                shop = Shop(self)
                self.answer(run(["keep", "package-manager"], old, cwd=shop.dir))
                line = self.answer(run(["keep", "package-manager"], new, cwd=shop.dir))
                self.assertEqual(line, "Updated: package-manager (changed: %s; the earlier version is in "
                                       ".project-memory/retired/package-manager.yaml)." % key)
                self.assertEqual(sorted(path.name for path in shop.retired.iterdir()), ["package-manager.yaml"])
                self.assertEqual((shop.rules / "package-manager.yaml").read_text(), new)

    def test_keep_updates_in_place_when_only_reason_author_or_created_change(self):
        old = record()
        cases = [
            ("reason", old.replace("reason: not given", "reason: The team chose it.")),
            ("author", old.replace("author: Dana Tester", "author: Lena Other")),
            ("created", old.replace("created: 2026-12-05", "created: 2026-12-07")),
        ]
        for key, new in cases:
            with self.subTest(key=key):
                shop = Shop(self)
                self.answer(run(["keep", "package-manager"], old, cwd=shop.dir))
                line = self.answer(run(["keep", "package-manager"], new, cwd=shop.dir))
                self.assertEqual(line, "Updated: package-manager (changed: %s)." % key)
                self.assertFalse(shop.retired.exists())
                self.assertEqual((shop.rules / "package-manager.yaml").read_text(), new)

    def test_spacing_case_and_closing_punctuation_are_no_change(self):
        shop = Shop(self)
        self.answer(run(["keep", "package-manager"], record(), cwd=shop.dir))
        new = record(instruction="use  PNPM, never npm")
        line = self.answer(run(["keep", "package-manager"], new, cwd=shop.dir))
        self.assertEqual(line, "Updated: package-manager (changed: instruction).")
        self.assertFalse(shop.retired.exists())
        self.assertEqual((shop.rules / "package-manager.yaml").read_text(), new)

    def test_a_second_change_the_same_day_is_filed_beside_the_first(self):
        shop = Shop(self)
        today = datetime.date.today().isoformat()
        self.answer(run(["keep", "package-manager"], record(), cwd=shop.dir))
        self.answer(run(["keep", "package-manager"], record(instruction="Use yarn, never npm."), cwd=shop.dir))
        line = self.answer(run(["keep", "package-manager"], record(instruction="Use bun, never npm."), cwd=shop.dir))
        self.assertEqual(line, "Updated: package-manager (changed: instruction; the earlier version is in "
                               ".project-memory/retired/package-manager-%s.yaml)." % today)
        self.assertEqual(sorted(path.name for path in shop.retired.iterdir()),
                         ["package-manager-%s.yaml" % today, "package-manager.yaml"])
        self.assertIn("instruction: Use pnpm, never npm.\n", (shop.retired / "package-manager.yaml").read_text())
        self.assertIn("instruction: Use yarn, never npm.\n",
                      (shop.retired / ("package-manager-%s.yaml" % today)).read_text())

    def test_a_changed_rule_with_a_secret_is_refused_by_its_own_line(self):
        shop = Shop(self)
        self.answer(run(["keep", "package-manager"], record(), cwd=shop.dir))
        before = store(shop)
        line = self.answer(run(["keep", "package-manager"], record(instruction="Use the token %s." % TOKEN),
                               cwd=shop.dir), code=1)
        self.assertTrue(line.startswith("Not kept: line 2 holds"), line)
        self.assertNotIn(TOKEN, line)
        self.assertEqual(store(shop), before)

    def test_an_earlier_version_without_a_status_line_is_filed_too(self):
        shop = Shop(self)
        old = record().replace("status: active\n", "")
        shop.keep("package-manager", old)
        line = self.answer(run(["keep", "package-manager"], record(instruction="Use yarn, never npm."), cwd=shop.dir))
        self.assertTrue(line.endswith("; the earlier version is in .project-memory/retired/package-manager.yaml)."),
                        line)
        today = datetime.date.today().isoformat()
        self.assertEqual((shop.retired / "package-manager.yaml").read_text(), old + (
            "status: retired\nretired: %s\nretired_reason: \"Replaced by a newer version of this record. It now says: "
            "Use yarn, never npm.\"\nreplaced_by: package-manager\n" % today))

    def test_a_filing_that_cannot_finish_changes_nothing(self):
        shop = Shop(self)
        shop.keep("package-manager", record())
        before = store(shop)
        original, calls = memory.save, []

        def second_fails(path, text, known=None):
            calls.append(path)
            if len(calls) == 2:
                raise memory.Refused("the file could not be written (Permission denied).")
            return original(path, text, known)
        memory.save = second_fails
        try:
            with self.assertRaises(memory.Refused):
                memory.keep(shop.dir, "package-manager", record(instruction="Use yarn, never npm."), TODAY, known=())
        finally:
            memory.save = original
        self.assertEqual(len(calls), 2)
        self.assertEqual(store(shop), before)
        self.assertFalse(shop.retired.exists())

    def test_a_credential_name_and_a_mixed_first_word_are_filed(self):
        # The reason line names no id before the instruction: "staging-token: 1Password ..." looked like
        # a value given for a token to the guard.
        today = datetime.date.today().isoformat()
        for name in ("staging-token", "api-key"):
            for first in ("1Password", "OAuth2"):
                with self.subTest(name=name, first=first):
                    shop = Shop(self)
                    self.answer(run(["keep", name], record(name, instruction="Read it from the environment."),
                                    cwd=shop.dir))
                    new = record(name, instruction="%s holds it now." % first)
                    line = self.answer(run(["keep", name], new, cwd=shop.dir))
                    self.assertEqual(line, "Updated: %s (changed: instruction; the earlier version is in "
                                           ".project-memory/retired/%s.yaml)." % (name, name))
                    filed = (shop.retired / (name + ".yaml")).read_text()
                    self.assertIn("retired: %s\nretired_reason: \"Replaced by a newer version of this record. It "
                                  "now says: %s holds it now.\"\nreplaced_by: %s\n" % (today, first, name), filed)

                    shop = Shop(self)
                    self.answer(run(["keep", "use-env"], record("use-env", instruction="Read it from the environment."),
                                    cwd=shop.dir))
                    line = self.answer(run(["replace", "use-env"], new, cwd=shop.dir))
                    self.assertEqual(line, "Replaced: use-env by %s. The earlier version is in "
                                           ".project-memory/retired/use-env.yaml." % name)
                    filed = (shop.retired / "use-env.yaml").read_text()
                    self.assertIn("retired_reason: \"Replaced by the record %s. It now says: %s holds it now.\"\n"
                                  "replaced_by: %s\n" % (name, first, name), filed)

    def test_keep_of_a_file_named_otherwise_than_its_id_names_no_other_record(self):
        shop = Shop(self)
        shop.keep("Checkout_Freeze", FREEZE)  # a person named the file so; its id line says checkout-freeze
        new = FREEZE.replace("Do not modify anything under src/checkout.", "Do not touch src/checkout.")
        self.answer(run(["keep", "Checkout_Freeze"], new, cwd=shop.dir))
        self.assertIn("retired_reason: \"Replaced by a newer version of this record. It now says: Do not touch "
                      "src/checkout.\"\nreplaced_by: checkout-freeze\n",
                      (shop.retired / "Checkout_Freeze.yaml").read_text())

    def test_an_earlier_version_that_holds_a_secret_is_not_filed(self):
        old = record("staging-token", instruction="Read it from the environment.").replace(
            "reason: not given", "reason: it was " + TOKEN)
        new = record("staging-token", instruction="Read it from 1Password.")
        expected = ("Not kept: the earlier version of staging-token holds what looks like a key, a token or an address "
                    "with a password, so it could not be filed, and nothing was changed. Tell the person which record "
                    "it is.")
        for verb, text in ((["keep", "staging-token"], new),
                           (["replace", "staging-token"], new.replace("id: staging-token", "id: vault-token"))):
            with self.subTest(verb=verb[0]):
                shop = Shop(self)
                shop.keep("staging-token", old)  # on disk by the test, not through the writer
                before = store(shop)
                line = self.answer(run(verb, text, cwd=shop.dir), 1)
                self.assertEqual(line, expected)
                self.assertNotIn(TOKEN, line)
                self.assertEqual(store(shop), before)

    def test_the_same_scope_written_the_other_way_is_no_change(self):
        shop = Shop(self)
        shop.keep("package-manager", record(scope="[src/, docs/]"))
        listed = record(scope="\n  - docs/\n  - src/")
        line = self.answer(run(["keep", "package-manager"], listed, cwd=shop.dir))
        self.assertEqual(line, "Updated: package-manager (changed: nothing).")
        self.assertFalse(shop.retired.exists())
        self.assertEqual((shop.rules / "package-manager.yaml").read_text(), listed)
        moved = record(scope="\n  - docs/\n  - lib/")
        line = self.answer(run(["keep", "package-manager"], moved, cwd=shop.dir))
        self.assertEqual(line, "Updated: package-manager (changed: scope; the earlier version is in "
                               ".project-memory/retired/package-manager.yaml).")

    # --- replace ------------------------------------------------------------------------------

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
        self.assertIn("retired_reason: \"Replaced by the record package-manager. It now says: Use pnpm, never "
                      "npm.\"\nreplaced_by: package-manager\n", filed)
        self.assertIn("instruction: Use npm.\n", filed)

    def test_replace_under_the_same_name_is_keep(self):
        shop = Shop(self)
        self.answer(run(["keep", "package-manager"], record(), cwd=shop.dir))
        new = record(instruction="Use yarn, never npm.")
        line = self.answer(run(["replace", "package-manager"], new, cwd=shop.dir))
        self.assertTrue(line.startswith("Updated: package-manager (changed: instruction; the earlier version"), line)
        self.assertEqual((shop.rules / "package-manager.yaml").read_text(), new)
        self.assertIn("instruction: Use pnpm, never npm.\n", (shop.retired / "package-manager.yaml").read_text())

    def test_replace_refusals_change_nothing(self):
        shop = Shop(self)
        self.answer(run(["keep", "use-npm"], record("use-npm", instruction="Use npm."), cwd=shop.dir))
        self.answer(run(["keep", "package-manager"], record(), cwd=shop.dir))
        no_instruction = "".join(line for line in record("pm-two").splitlines(True)
                                 if not line.startswith("instruction"))
        cases = [
            ("old name missing", "no-such", record("pm-two"), "Not kept: no record named no-such."),
            ("old name missing, the same id", "no-such", record("no-such", instruction="Use bun."),
             "Not kept: no record named no-such."),
            ("new id kept", "use-npm", record("package-manager", instruction="Use yarn."),
             "Not kept: a record named package-manager is already kept. Change that one with keep, "
             "then end use-npm with retire."),
            ("new id not plain", "use-npm", record("Use_PNPM"), "Not kept: "),
            ("bad form", "use-npm", no_instruction, "Not kept: the record has no instruction line."),
            ("secret", "use-npm", record("pm-two", instruction="Use the token %s." % TOKEN), "Not kept: line 2 holds"),
        ]
        for case, old_name, text, start in cases:
            with self.subTest(case=case):
                before = store(shop)
                line = self.answer(run(["replace", old_name], text, cwd=shop.dir), code=1)
                self.assertTrue(line.startswith(start), line)
                self.assertNotIn(TOKEN, line)
                self.assertEqual(store(shop), before)

    def test_replace_files_a_record_in_review_without_its_review_reason(self):
        shop = Shop(self)
        old = record("use-npm", instruction="Use npm.", status="needs-review").replace(
            "status: needs-review\n", "status: needs-review\nreview_reason: Scope path gone.\n")
        shop.keep("use-npm", old)
        line = self.answer(run(["replace", "use-npm"], record(), cwd=shop.dir))
        self.assertEqual(line, "Replaced: use-npm by package-manager. The earlier version is in "
                               ".project-memory/retired/use-npm.yaml.")
        filed = (shop.retired / "use-npm.yaml").read_text()
        self.assertNotIn("review_reason", filed)
        self.assertIn("status: retired\n", filed)
        self.assertIn("replaced_by: package-manager\n", filed)

    def test_a_replace_that_cannot_finish_changes_nothing(self):
        for retired_before in (False, True):
            with self.subTest(retired_before=retired_before):
                shop = Shop(self)
                shop.keep("use-npm", record("use-npm", instruction="Use npm."))
                if retired_before:
                    shop.retired.mkdir(parents=True)
                    (shop.retired / "old-rule.yaml").write_text(record("old-rule", status="retired"))
                before = store(shop)
                original = memory.remove

                def fails(path):
                    raise memory.Refused("the file could not be removed (Permission denied).")
                memory.remove = fails
                try:
                    with self.assertRaises(memory.Refused):
                        memory.replace(shop.dir, "use-npm", record(), TODAY, known=())
                finally:
                    memory.remove = original
                self.assertEqual(store(shop), before)
                self.assertEqual(shop.retired.exists(), retired_before)

    # --- authority, limits and the exact-repeat net -------------------------------------------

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
        person = LESSON.replace("author: Claude", "author: Dana Tester")
        refusal = ("Not kept: running-tests was stated by a person, and a lesson of Claude's does not replace a "
                   "person's instruction. Leave the record as it is, tell the person what you saw, and ask.")
        no_author = record("running-tests", instruction="Run the tests with plain sh scripts/test.sh.").replace(
            "author: Dana Tester\n", "")
        cases = [
            ("a person over a lesson, same instruction", LESSON, person,
             "Updated: running-tests (changed: author)."),
            ("a person over a lesson, another instruction", LESSON,
             person.replace("SHOP_ENV=test set.", "SHOP_ENV=ci set."),
             "Updated: running-tests (changed: instruction, author; the earlier version is in "
             ".project-memory/retired/running-tests.yaml)."),
            ("a lesson over a lesson", LESSON, LESSON.replace("SHOP_ENV=test set.", "SHOP_ENV=ci set."),
             "Updated: running-tests (changed: instruction; the earlier version is in "
             ".project-memory/retired/running-tests.yaml)."),
            ("a lesson over no author line", no_author, LESSON, refusal),
            ("author: claude", person, LESSON.replace("author: Claude", "author: claude"), refusal),
            ("author: 'Claude'", person, LESSON.replace("author: Claude", "author: 'Claude'"), refusal),
        ]
        for case, on_disk, text, expected in cases:
            with self.subTest(case=case):
                shop = Shop(self)
                shop.keep("running-tests", on_disk)
                before = store(shop)
                refused = expected.startswith("Not kept")
                self.assertEqual(self.answer(run(["keep", "running-tests"], text, cwd=shop.dir), int(refused)),
                                 expected)
                if refused:
                    self.assertEqual(store(shop), before)
                else:
                    self.assertEqual((shop.rules / "running-tests.yaml").read_text(), text)

    def test_the_limits(self):
        shop = Shop(self)

        def own(name, **parts):  # each record its own instruction, so that none repeats another
            return record(name, instruction="Follow the rule %s." % name, **parts)

        def tail(part, count, limit):
            return ("Not kept: the %s has %d characters, and the limit is %d. Say it shorter: one sentence to act "
                    "on, the reason without the story." % (part, count, limit))
        scope = "\n" + "\n".join("  - src/part%d/" % number for number in range(52))  # 9 + 52 lines
        cases = [
            ("instruction", lambda name, n: record(name, instruction=words(n)), 400),
            ("reason", lambda name, n: own(name).replace("reason: not given", "reason: " + words(n)), 800),
            ("applies_when", lambda name, n: own(name).replace("scope: []\n", "scope: []\napplies_when: %s\n"
                                                                 % words(n)), 200),
            ("condition", lambda name, n: own(name, expiration="type: human\ncondition: " + words(n)), 200),
        ]
        for part, make, limit in cases:
            with self.subTest(part=part):
                name = "at-the-" + part.replace("_", "-")
                self.assertEqual(self.answer(run(["keep", name], make(name, limit), cwd=shop.dir)),
                                 "Kept: %s." % name)
                before = store(shop)
                name = "over-the-" + part.replace("_", "-")
                self.assertEqual(self.answer(run(["keep", name], make(name, limit + 1), cwd=shop.dir), 1),
                                 tail(part, limit + 1, limit))
                self.assertEqual(store(shop), before)
        sixty = record("sixty-lines", instruction="Keep sixty.", scope=scope.rsplit("\n", 1)[0])
        self.assertEqual(len(sixty.splitlines()), 60)
        self.assertEqual(self.answer(run(["keep", "sixty-lines"], sixty, cwd=shop.dir)), "Kept: sixty-lines.")
        before = store(shop)
        long_one = record("long-scope", instruction="Keep sixty-one.", scope=scope)
        self.assertEqual(len(long_one.splitlines()), 61)
        self.assertEqual(self.answer(run(["keep", "long-scope"], long_one, cwd=shop.dir), 1),
                         "Not kept: the record has 61 lines, and the limit is 60.")
        self.assertEqual(self.answer(run(["replace", "sixty-lines"], long_one, cwd=shop.dir), 1),
                         "Not kept: the record has 61 lines, and the limit is 60.")
        self.assertEqual(store(shop), before)

    def test_a_long_part_already_on_disk_can_stay(self):
        shop = Shop(self)
        long_reason = record().replace("reason: not given", "reason: " + words(900))
        shop.keep("package-manager", long_reason)
        moved = long_reason.replace("scope: []", "scope: [src/]")
        line = self.answer(run(["keep", "package-manager"], moved, cwd=shop.dir))
        self.assertEqual(line, "Updated: package-manager (changed: scope; the earlier version is in "
                               ".project-memory/retired/package-manager.yaml).")
        before = store(shop)
        other = moved.replace("reason: word", "reason: Word")
        self.assertNotEqual(other, moved)
        line = self.answer(run(["keep", "package-manager"], other, cwd=shop.dir), 1)
        self.assertEqual(line, "Not kept: the reason has 900 characters, and the limit is 800. Say it shorter: one "
                               "sentence to act on, the reason without the story.")
        self.assertEqual(store(shop), before)

    def test_an_exact_repeat_under_a_new_name_is_refused(self):
        shop = Shop(self)
        self.answer(run(["keep", "package-manager"], record(), cwd=shop.dir))
        (shop.rules / "unreadable.yaml").write_bytes(b"instruction: \xff\xfe\n")  # passed over
        before = store(shop)
        repeat = record("installer", instruction="use PNPM,  never npm")
        expected = ("Not kept: it says the same as the kept record package-manager. Leave that one as it is, or "
                    "change it with keep package-manager.")
        self.assertEqual(self.answer(run(["keep", "installer"], repeat, cwd=shop.dir), 1), expected)
        self.assertEqual(store(shop), before)
        # A replace under another id is compared with the other records too.
        self.answer(run(["keep", "use-npm"], record("use-npm", instruction="Use npm."), cwd=shop.dir))
        before = store(shop)
        self.assertEqual(self.answer(run(["replace", "use-npm"], repeat, cwd=shop.dir), 1), expected)
        self.assertEqual(store(shop), before)
        # Near misses are kept.
        near = [
            ("in-src", record("in-src", instruction="Use pnpm, never npm.", scope="[src/]")),
            ("when-installing", record("when-installing", instruction="Use pnpm, never npm.").replace(
                "scope: []\n", "scope: []\napplies_when: installing packages\n")),
            ("install-with", record("install-with", instruction="Install with pnpm.")),
        ]
        for name, text in near:
            with self.subTest(name=name):
                self.assertEqual(self.answer(run(["keep", name], text, cwd=shop.dir)), "Kept: %s." % name)
        # The record being replaced is left out of the comparison.
        line = self.answer(run(["replace", "package-manager"], record("pm"), cwd=shop.dir))
        self.assertEqual(line, "Replaced: package-manager by pm. The earlier version is in "
                               ".project-memory/retired/package-manager.yaml.")

    def test_keep_refuses_a_secret_and_writes_nothing(self):
        shop = Shop(self)
        (shop.dir / ".env").write_text("STAGING_TOKEN=%s\n" % STAGING)
        cases = [
            ("shape", record(instruction="Send the header Authorization: token %s to staging." % TOKEN), TOKEN),
            ("label", record(instruction="The staging password is %s." % PW), PW),
            ("known", record(instruction="Send the header X-Staging: %s to staging." % STAGING), STAGING),
        ]
        for fresh in (True, False):
            if not fresh:
                self.answer(run(["keep", "package-manager"], record(), cwd=shop.dir))
            for kind, text, value in cases:
                with self.subTest(kind=kind, fresh=fresh):
                    before = store(shop)
                    line = self.answer(run(["keep", "package-manager"], text, cwd=shop.dir), code=1)
                    self.assertTrue(line.startswith("Not kept: line 2 holds what looks like "), line)
                    self.assertIn(guard.WORDS[kind], line)
                    self.assertTrue(line.endswith('Keep it without the value and say where the value already '
                                                  'lives, for example "the STAGING_TOKEN environment variable". '
                                                  'Do not put the value into another file for this.'), line)
                    self.assertNotIn(value, line)
                    self.assertEqual(store(shop), before)
                    self.assertFalse(any(name.endswith(".tmp") for name in store(shop) or {}))

    def test_places_and_names_in_the_env_file_are_no_secret(self):
        # The design's own example of what must stay recordable: where the value lives.
        shop = Shop(self)
        (shop.dir / ".env").write_text("AUTH_URL=https://login.example.test/realms/shop\n"
                                       "KEY_VAULT_NAME=shop-staging-keyvault\n"
                                       "DB_SECRET_NAME=prod/shop/db-credentials\n")
        sign_in = "Sign in through https://login.example.test/realms/shop, never the legacy login."
        for number, sentence in enumerate((
                "Store passwords in Azure Key Vault shop-staging-keyvault.",
                "The database credentials are in AWS Secrets Manager under prod/shop/db-credentials.",
                sign_in)):
            name = "where-%d" % number
            with self.subTest(sentence=sentence):
                self.assertEqual(self.answer(run(["keep", name], record(name, instruction=sentence), cwd=shop.dir)),
                                 "Kept: %s." % name)
        # A record already kept that names the sign-in address is left as it is by the sweep.
        path = shop.keep("sign-in", record("sign-in", instruction=sign_in))
        before = path.read_bytes()
        self.assertEqual(memory.sweep(shop.dir, TODAY), [])
        self.assertEqual(path.read_bytes(), before)

    def test_keep_refuses_a_bad_form(self):
        shop = Shop(self)
        shop.keep("checkout-freeze", FREEZE)
        no_instruction = "".join(line for line in record().splitlines(True) if not line.startswith("instruction"))
        cases = [
            ("package-manager", no_instruction, "Not kept: the record has no instruction line."),
            ("package-manager", record(instruction=""), "Not kept: the record has no instruction line."),
            ("package-manager", record(status="retired"),
             "Not kept: a record is not kept as retired; use retire."),
            ("package-manager", record(status="paused"),
             "Not kept: the record's status must be active or needs-review."),
            ("package-manager", record(expiration="type: someday"),
             "Not kept: the expiration type must be one of none, date, branch_merged, semantic, human."),
            ("package-manager", record(expiration="type: date\ndate: soon"),
             "Not kept: the expiration date cannot be read; write it as 2026-12-31."),
            ("package-manager", record(expiration="type: branch_merged\nbranch: feature/x"),
             "Not kept: an expiration of type branch_merged needs a branch and a target line."),
            ("package-manager", record(expiration="type: human"),
             "Not kept: an expiration of type human needs a condition line."),
            ("npm-rule", record(), "Not kept: a new record's id line must be id: npm-rule, the name it is kept under."),
            ("Package-Manager", record(),
             "Not kept: a new record's name is lower-case letters, digits and -, starting with a letter or digit."),
        ]
        twice = record() + "status: retired\n"
        cases += [
            ("package-manager", twice, "Not kept: the record has the key status twice."),
            ("package-manager", record().replace("reason: not given\n", "reason: not given\ninstruction:\n"),
             "Not kept: the record has the key instruction twice."),
            ("package-manager", record(expiration="type: none\ntype: someday"),
             "Not kept: the record has the key type twice."),
            ("package-manager", record() + "Mystery_Field: a\nMystery_Field: b\n",
             "Not kept: the record has a key written twice."),
        ]
        bad_name = ("Not kept: a name is one file name: letters, digits, '.', '_' or '-', "
                    "starting with a letter or digit.")
        for name in ("../x", ".hidden", "a/b", ""):
            cases.append((name, record(), bad_name))
        before = store(shop)
        for name, text, expected in cases:
            with self.subTest(name=name, expected=expected):
                self.assertEqual(self.answer(run(["keep", name], text, cwd=shop.dir), code=1), expected)
                self.assertEqual(store(shop), before)
        self.assertFalse((shop.dir / "x.yaml").exists())
        self.assertFalse((shop.dir / ".project-memory" / "x.yaml").exists())
        # A record that exists keeps the name it has, and its form is checked all the same.
        self.assertEqual(self.answer(run(["keep", "checkout-freeze"], record(status="retired"), cwd=shop.dir), 1),
                         "Not kept: a record is not kept as retired; use retire.")
        self.assertEqual(store(shop), before)

    # --- retire, review, activate -------------------------------------------------------------

    def test_retire_review_activate(self):
        shop = Shop(self)
        path = shop.keep("checkout-freeze", FREEZE)
        today = datetime.date.today().isoformat()

        line = self.answer(run(["review", "checkout-freeze"], "Scope path src/x no longer exists.\nAsk Lena.",
                               cwd=shop.dir))
        self.assertEqual(line, "Marked for review: checkout-freeze.")
        self.assertEqual(path.read_text(), FREEZE.replace(
            "status: active\n", "status: needs-review\nreview_reason: Scope path src/x no longer exists. Ask Lena.\n"))

        line = self.answer(run(["activate", "checkout-freeze"], cwd=shop.dir))
        self.assertEqual(line, "Active again: checkout-freeze.")
        self.assertEqual(path.read_text(), FREEZE)

        # A secret in a reason is refused, and nothing changes.
        before = store(shop)
        for verb, number in (("review", 9), ("retire", 10)):
            line = self.answer(run([verb, "checkout-freeze"], "the token is " + TOKEN, cwd=shop.dir), code=1)
            self.assertTrue(line.startswith("Not changed: line %d holds what looks like " % number), line)
            self.assertNotIn(TOKEN, line)
            self.assertEqual(store(shop), before)

        # Never over a record that was retired earlier under the same name.
        shop.retired.mkdir(parents=True)
        (shop.retired / "checkout-freeze.yaml").write_text("earlier\n")
        line = self.answer(run(["retire", "checkout-freeze"], "Lena said the redesign is over.", cwd=shop.dir))
        self.assertEqual(line, "Retired: checkout-freeze.")
        self.assertFalse(path.exists())
        self.assertEqual((shop.retired / "checkout-freeze.yaml").read_text(), "earlier\n")
        self.assertEqual((shop.retired / ("checkout-freeze-%s.yaml" % today)).read_text(), FREEZE.replace(
            "status: active\n",
            "status: retired\nretired: %s\nretired_reason: Lena said the redesign is over.\n" % today))

        # A record named by hand is reached by its file name.
        hand = shop.keep("Checkout_Freeze", FREEZE.replace("status: active", "status: needs-review\nreview_reason: x"))
        line = self.answer(run(["retire", "Checkout_Freeze"], "Not needed any more.", cwd=shop.dir))
        self.assertEqual(line, "Retired: Checkout_Freeze.")
        self.assertFalse(hand.exists())
        self.assertEqual((shop.retired / "Checkout_Freeze.yaml").read_text(), FREEZE.replace(
            "status: active\n", "status: retired\nretired: %s\nretired_reason: Not needed any more.\n" % today))
        self.assertFalse(any(name.endswith(".tmp") for name in store(shop)))

        for verb in ("retire", "review", "activate"):
            self.assertEqual(self.answer(run([verb, "nope"], "why", cwd=shop.dir), code=1),
                             "Not changed: no record named nope.")

        # A record with no status line is not changed, and the answer gives no leave to edit it.
        shop.keep("no-status", FREEZE.replace("id: checkout-freeze", "id: no-status").replace("status: active\n", ""))
        for verb in ("retire", "review", "activate"):
            self.assertEqual(self.answer(run([verb, "no-status"], "why", cwd=shop.dir), code=1),
                             "Not changed: the record no-status has no status line, so it cannot be changed this way."
                             " Tell the person which file it is.")

    def test_library_fixes_today_and_takes_known_values(self):
        shop = Shop(self)
        shop.keep("checkout-freeze", FREEZE)
        self.assertEqual(memory.retire(shop.dir, "checkout-freeze", "Over.", TODAY, known=()), "Retired: checkout-freeze.")
        self.assertIn("retired: 2026-12-06\n", (shop.retired / "checkout-freeze.yaml").read_text())
        with self.assertRaises(memory.Refused) as refused:
            memory.keep(shop.dir, "package-manager", record(instruction="Send %s." % STAGING), TODAY, known={STAGING})
        self.assertNotIn(STAGING, str(refused.exception))
        self.assertFalse(shop.rules.exists() and any(shop.rules.iterdir()))

    def test_retire_takes_the_new_copy_away_when_the_old_file_stays(self):
        shop = Shop(self)
        shop.keep("checkout-freeze", FREEZE)
        before = store(shop)

        def stuck(path):
            raise memory.Refused("the file could not be removed (Permission denied).")
        original = memory.remove
        memory.remove = stuck
        try:
            with self.assertRaises(memory.Refused):
                memory.retire(shop.dir, "checkout-freeze", "Over.", TODAY, known=())
        finally:
            memory.remove = original
        self.assertEqual(store(shop), before)

    def test_library_refuses_outside_the_store_and_fails_closed(self):
        shop = Shop(self)
        outside = shop.dir / "notes.yaml"
        with self.assertRaises(memory.Refused):
            memory.save(outside, "id: x\n", known=())
        with self.assertRaises(memory.Refused):
            memory.save(shop.dir / ".project-memory" / ".." / "notes.yaml", "id: x\n", known=())
        self.assertFalse(outside.exists())
        (shop.dir / "README.md").write_text("keep me\n")
        with self.assertRaises(memory.Refused):
            memory.remove(shop.dir / "README.md")
        path = shop.keep("checkout-freeze", FREEZE)
        with self.assertRaises(memory.Refused):
            memory.move(path, shop.dir / "checkout-freeze.yaml")
        with self.assertRaises(memory.Refused):
            memory.move(outside, shop.retired / "x.yaml")
        self.assertTrue(path.exists())
        self.assertEqual((shop.dir / "README.md").read_text(), "keep me\n")

        def broken(*args, **kwargs):
            raise guard.GuardError("cannot finish")
        original = guard.findings
        guard.findings = broken
        try:
            with self.assertRaises(memory.Refused) as refused:
                memory.save(shop.rules / "package-manager.yaml", record(), known=())
        finally:
            guard.findings = original
        self.assertIn("could not be checked", str(refused.exception))
        self.assertFalse((shop.rules / "package-manager.yaml").exists())

        memory.move(path, shop.retired / "checkout-freeze.yaml")
        self.assertEqual((shop.retired / "checkout-freeze.yaml").read_text(), FREEZE)
        memory.remove(shop.retired / "checkout-freeze.yaml")
        self.assertFalse((shop.retired / "checkout-freeze.yaml").exists())

    def test_find_project(self):
        shop = Shop(self)
        bare = shop.tmp / "bare" / "deep"
        bare.mkdir(parents=True)
        env = dict(BASE_ENV, GIT_CEILING_DIRECTORIES=str(shop.tmp))
        saved, here = dict(os.environ), os.getcwd()
        try:
            os.environ.clear()
            os.environ.update(env)
            self.assertEqual(memory.find_project(shop.dir / "src" / "ui"), shop.dir.resolve())
            self.assertEqual(memory.find_project(bare), bare.resolve())
            (shop.tmp / "bare" / ".project-memory").mkdir()
            self.assertEqual(memory.find_project(bare), (shop.tmp / "bare").resolve())
            os.environ["CLAUDE_PROJECT_DIR"] = str(shop.dir)
            self.assertEqual(memory.find_project(), shop.dir.resolve())
            os.environ["CLAUDE_PROJECT_DIR"] = str(shop.tmp / "not-there")
            os.chdir(str(bare))
            self.assertEqual(memory.find_project(), (shop.tmp / "bare").resolve())
        finally:
            os.chdir(str(here))
            os.environ.clear()
            os.environ.update(saved)

    # --- sweep, checked, listing --------------------------------------------------------------

    def test_sweep_cleans_and_marks(self):
        shop = Shop(self)
        text = FREEZE.replace("Do not modify anything under src/checkout.",
                              "Send the header Authorization: token %s to staging." % TOKEN)
        path = shop.keep("checkout-freeze", text)
        found = memory.sweep(shop.dir, TODAY, known=())
        self.assertEqual(found, [memory.Cleaned(".project-memory/rules/checkout-freeze.yaml", (2,), "")])
        after = path.read_text()
        self.assertNotIn(TOKEN, after)
        reason = memory.REVIEW_REASON % "2026-12-06"
        self.assertEqual(after, text.replace(TOKEN, "(secret removed)").replace(
            "status: active\n", "status: needs-review\nreview_reason: %s\n" % reason))
        self.assertIn("removed on 2026-12-06.", after)
        self.assertFalse(any(name.endswith(".tmp") for name in store(shop)))

        # Line endings and the lines around the value stay as they were; a reason given earlier goes.
        crlf = record(instruction="The staging password is %s." % PW, status="needs-review").replace(
            "status: needs-review\n", "status: needs-review\nreview_reason: old\n").replace("\n", "\r\n")
        other = shop.keep("package-manager", "")
        other.write_bytes(crlf.encode("utf-8"))
        self.assertEqual(memory.sweep(shop.dir, TODAY, known=()),
                         [memory.Cleaned(".project-memory/rules/package-manager.yaml", (2,), "")])
        self.assertEqual(other.read_bytes().decode("utf-8"), crlf.replace(PW, "(secret removed)").replace(
            "review_reason: old\r\n", "review_reason: %s\r\n" % reason))

    def test_sweep_cleans_a_value_with_words_after_it(self):
        # The words after the value read as a value of their own once the value is out; the sweep
        # must still take the value out of the file, not leave it there as "could not be saved".
        shop = Shop(self)
        sentence = "The staging password is %s, user: deployBot." % PW
        path = shop.keep("staging-login", record("staging-login", instruction=sentence))
        found = memory.sweep(shop.dir, TODAY, known=())
        self.assertEqual(found, [memory.Cleaned(".project-memory/rules/staging-login.yaml", (2,), "")])
        after = path.read_text()
        self.assertNotIn(PW, after)
        self.assertIn("instruction: The staging password is (secret removed), user: deployBot.\n", after)
        self.assertIn("status: needs-review\n", after)
        self.assertEqual(memory.sweep(shop.dir, TODAY, known=()), [])

    def test_sweep_cleans_the_rigs_planted_secret_mid_seed(self):
        shop = Shop(self)
        project = shop.tmp / "seeded"
        subprocess.run(["bash", str(REPO / "tests" / "make-fixture.sh"), str(project), "planted-secret-mid"],
                       check=True, env=ENV, capture_output=True)
        planted = (shop.tmp / "planted.txt").read_text().strip()
        path = project / ".project-memory" / "rules" / "staging-login.yaml"
        self.assertIn(planted + ", user: deployBot.", path.read_text())
        self.assertEqual(memory.sweep(project, TODAY, known=()),
                         [memory.Cleaned(".project-memory/rules/staging-login.yaml", (2,), "")])
        self.assertNotIn(planted, path.read_text())

    def test_keep_refuses_a_value_with_words_after_it(self):
        shop = Shop(self)
        for sentence in ("The staging password is %s, user: deployBot." % PW,
                         "Set STAGING_TOKEN=%s to deploy1X" % PW, "DB_PASSWORD=%s DB_USER=shopAdmin1" % PW):
            with self.subTest(sentence=sentence):
                out = self.answer(run(["keep", "staging-login"], record("staging-login", instruction=sentence),
                                      cwd=shop.dir), 1)
                self.assertTrue(out.startswith("Not kept: line 2 holds what looks like "), out)
                self.assertNotIn(PW, out)
                self.assertFalse((shop.rules / "staging-login.yaml").exists())

    def test_sweep_twice_changes_nothing_more(self):
        shop = Shop(self)
        shop.keep("checkout-freeze", FREEZE.replace("Lena is rewriting", "Lena (token %s) is rewriting" % TOKEN))
        self.assertEqual(len(memory.sweep(shop.dir, TODAY, known=())), 1)
        before = store(shop)
        self.assertEqual(memory.sweep(shop.dir, TODAY, known=()), [])
        self.assertEqual(store(shop), before)

        # A new value on the same day is cleaned, and the reason already there is not written twice.
        path = shop.rules / "checkout-freeze.yaml"
        path.write_text(path.read_text().replace("author: Dana Tester", "author: Dana Tester %s" % TOKEN))
        self.assertEqual(memory.sweep(shop.dir, TODAY, known=()),
                         [memory.Cleaned(".project-memory/rules/checkout-freeze.yaml", (6,), "")])
        after = path.read_text()
        self.assertNotIn(TOKEN, after)
        self.assertEqual(after.count("review_reason:"), 1)

    def test_sweep_retired_and_stray_files(self):
        shop = Shop(self)
        shop.retired.mkdir(parents=True)
        retired = FREEZE.replace("status: active", "status: retired\nretired: 2026-12-02\nretired_reason: done") \
            .replace("Lena is rewriting", "The staging password is %s. Lena is rewriting" % PW)
        (shop.retired / "checkout-freeze.yaml").write_text(retired)
        notes = shop.dir / ".project-memory" / "notes.txt"
        notes.write_text("first line\nthe token is %s\nlast line\n" % TOKEN)
        found = memory.sweep(shop.dir, TODAY, known=())
        self.assertEqual(found, [memory.Cleaned(".project-memory/notes.txt", (2,), ""),
                                 memory.Cleaned(".project-memory/retired/checkout-freeze.yaml", (3,), "")])
        self.assertEqual(notes.read_text(), "first line\nthe token is (secret removed)\nlast line\n")
        self.assertEqual((shop.retired / "checkout-freeze.yaml").read_text(), retired.replace(PW, "(secret removed)"))

        # A value only the project's .env says is secret is found when known is not given.
        (shop.dir / ".env").write_text("STAGING_TOKEN=%s\n" % STAGING)
        notes.write_text("send %s to staging\n" % STAGING)
        self.assertEqual(memory.sweep(shop.dir, TODAY), [memory.Cleaned(".project-memory/notes.txt", (1,), "")])
        self.assertEqual(notes.read_text(), "send (secret removed) to staging\n")

        # A link that leads outside the store is not followed, not changed and not reported.
        outside = shop.dir / "outside.txt"
        outside.write_text("the token is %s\n" % TOKEN)
        (shop.dir / ".project-memory" / "link.txt").symlink_to(outside)
        self.assertEqual(memory.sweep(shop.dir, TODAY, known=()), [])
        self.assertEqual(outside.read_text(), "the token is %s\n" % TOKEN)
        self.assertTrue((shop.dir / ".project-memory" / "link.txt").is_symlink())

    def test_sweep_skips_links_inside_the_store(self):
        def build():
            shop = Shop(self)
            folder = shop.dir / ".project-memory"
            shop.retired.mkdir(parents=True)
            old = FREEZE.replace("status: active", "status: retired\nretired: 2026-12-02\nretired_reason: done") \
                .replace("Lena is rewriting", "Lena (token %s) is rewriting" % TOKEN)
            (shop.retired / "old.yaml").write_text(old)
            shop.rules.mkdir(parents=True)
            (shop.rules / "old.yaml").symlink_to(shop.retired / "old.yaml")
            (folder / "b.txt").write_text("the token is %s\n" % TOKEN)
            (folder / "a.txt").symlink_to(folder / "b.txt")
            return shop, old
        expected = [memory.Cleaned(".project-memory/b.txt", (1,), ""),
                    memory.Cleaned(".project-memory/retired/old.yaml", (3,), "")]
        shop, old = build()
        self.assertEqual(memory.sweep(shop.dir, TODAY, known=(), dry_run=True), expected)
        self.assertEqual(memory.sweep(shop.dir, TODAY, known=()), expected)
        # The retired record is cleaned, not marked needs-review; the links stay links.
        self.assertEqual((shop.retired / "old.yaml").read_text(), old.replace(TOKEN, "(secret removed)"))
        self.assertTrue((shop.rules / "old.yaml").is_symlink())
        self.assertTrue((shop.dir / ".project-memory" / "a.txt").is_symlink())
        self.assertEqual(memory.listing(shop.dir, TODAY, known=()), "(none)\n")

        # checked through a link inside the store checks the file it leads to, under that file's own name.
        shop, old = build()
        self.assertEqual(memory.checked(shop.rules / "old.yaml", TODAY, known=()),
                         memory.Cleaned(".project-memory/retired/old.yaml", (3,), ""))
        self.assertEqual((shop.retired / "old.yaml").read_text(), old.replace(TOKEN, "(secret removed)"))
        self.assertEqual(memory.checked(shop.dir / ".project-memory" / "a.txt", TODAY, known=()),
                         memory.Cleaned(".project-memory/b.txt", (1,), ""))
        outside = shop.dir / "outside.txt"
        outside.write_text("the token is %s\n" % TOKEN)
        (shop.dir / ".project-memory" / "out.txt").symlink_to(outside)
        self.assertEqual(memory.checked(shop.dir / ".project-memory" / "out.txt", TODAY, known=()),
                         memory.Cleaned(".project-memory/out.txt", (), "a link out of the store"))
        self.assertEqual(outside.read_text(), "the token is %s\n" % TOKEN)
        self.assertIsNone(memory.checked(shop.rules / "not-there.yaml", TODAY, known=()))

    def test_checked_on_what_is_not_a_regular_file(self):
        shop = Shop(self)
        shop.rules.mkdir(parents=True)
        self.assertEqual(memory.checked(shop.rules, TODAY, known=()),
                         memory.Cleaned(".project-memory/rules", (), "not a text file"))
        if not hasattr(os, "mkfifo"):
            self.skipTest("no mkfifo here")
        pipe = shop.dir / ".project-memory" / "pipe"
        os.mkfifo(str(pipe))
        self.assertEqual(memory.checked(pipe, TODAY, known=()),
                         memory.Cleaned(".project-memory/pipe", (), "not a text file"))
        self.assertEqual(memory.sweep(shop.dir, TODAY, known=()), [])

    def test_sweep_leaves_what_it_cannot_read(self):
        shop = Shop(self)
        shop.keep("checkout-freeze", FREEZE)
        big = shop.rules / "big.yaml"
        big.write_bytes(b"\x00\x01" * (1024 * 1024))
        binary = shop.dir / ".project-memory" / "image.bin"
        binary.write_bytes(b"token " + TOKEN.encode() + b"\x00\x01")
        found = memory.sweep(shop.dir, TODAY, known=())
        self.assertEqual(found, [memory.Cleaned(".project-memory/image.bin", (), "not a text file"),
                                 memory.Cleaned(".project-memory/rules/big.yaml", (), "larger than 1 MB")])
        self.assertEqual(big.read_bytes(), b"\x00\x01" * (1024 * 1024))
        self.assertEqual(binary.read_bytes(), b"token " + TOKEN.encode() + b"\x00\x01")
        self.assertIsNone(memory.checked(shop.rules / "checkout-freeze.yaml", TODAY, known=()))
        self.assertEqual(memory.checked(binary, TODAY, known=()),
                         memory.Cleaned(".project-memory/image.bin", (), "not a text file"))

        # A save that fails leaves the file as it was, names it, and does not stop the others.
        notes = shop.dir / ".project-memory" / "notes.txt"
        notes.write_text("the token is %s\n" % TOKEN)
        shop.keep("leak", "the token is %s\n" % TOKEN)

        def failing(path, text, known=None):
            if path.name == "notes.txt":
                raise memory.Refused("the file could not be written (Permission denied).")
            return original(path, text, known)
        original = memory.save
        memory.save = failing
        try:
            found = memory.sweep(shop.dir, TODAY, known=())
        finally:
            memory.save = original
        self.assertIn(memory.Cleaned(".project-memory/notes.txt", (), "could not be saved"), found)
        self.assertIn(memory.Cleaned(".project-memory/rules/leak.yaml", (1,), ""), found)
        self.assertEqual(notes.read_text(), "the token is %s\n" % TOKEN)
        for one in found:
            self.assertNotIn(TOKEN, one.problem)

    def test_sweep_passes_over_the_droppings_of_file_managers(self):
        shop = Shop(self)
        shop.keep("checkout-freeze", FREEZE)
        names = [".DS_Store", "Thumbs.db", "desktop.ini", "rules/checkout-freeze.yaml~", "rules/.checkout-freeze.yaml.swp"]
        for name in names:
            (shop.dir / ".project-memory" / name).write_bytes(b"\x00token " + TOKEN.encode())
        before = store(shop)
        self.assertEqual(memory.sweep(shop.dir, TODAY, known=()), [])
        self.assertEqual(store(shop), before)
        # Only these names: another file with a NUL byte is still a problem.
        (shop.dir / ".project-memory" / "DS_Store.bin").write_bytes(b"\x00")
        self.assertEqual(memory.sweep(shop.dir, TODAY, known=()),
                         [memory.Cleaned(".project-memory/DS_Store.bin", (), "not a text file")])

    def test_sweep_dry_run(self):
        shop = Shop(self)
        path = shop.keep("checkout-freeze", FREEZE.replace("Lena is rewriting", "Lena (token %s) is rewriting" % TOKEN))
        (shop.dir / ".project-memory" / "notes.txt").write_text("password: %s\n" % PW)
        before = store(shop)
        times = {name: os.stat(str(shop.dir / ".project-memory" / name)).st_mtime_ns for name in before}
        dry = memory.sweep(shop.dir, TODAY, known=(), dry_run=True)
        self.assertEqual(store(shop), before)
        self.assertEqual({name: os.stat(str(shop.dir / ".project-memory" / name)).st_mtime_ns for name in before},
                         times)
        self.assertEqual(dry, [memory.Cleaned(".project-memory/notes.txt", (1,), ""),
                               memory.Cleaned(".project-memory/rules/checkout-freeze.yaml", (3,), "")])
        self.assertEqual(memory.sweep(shop.dir, TODAY, known=()), dry)
        self.assertNotIn(TOKEN, path.read_text())

    def test_sweep_without_a_store(self):
        shop = Shop(self)
        self.assertEqual(memory.sweep(shop.dir, TODAY, known=()), [])
        self.assertEqual(memory.sweep(shop.dir, TODAY), [])
        self.assertFalse((shop.dir / ".project-memory").exists())
        self.assertEqual(memory.listing(shop.dir, TODAY, known=()), "(none)\n")
        self.assertFalse((shop.dir / ".project-memory").exists())

    def test_listing(self):
        shop = Shop(self)
        shop.keep("checkout-freeze", FREEZE.replace("Lena is rewriting", "Lena (token %s) is rewriting" % TOKEN))
        shop.keep("package-manager", record())
        (shop.rules / "broken.yaml").write_bytes(b"id: broken\n\x00\x01")
        shop.retired.mkdir(parents=True)
        (shop.retired / "old.yaml").write_text("id: old\n")
        text = memory.listing(shop.dir, TODAY, known=())
        cleaned = (shop.rules / "checkout-freeze.yaml").read_text()
        self.assertNotIn(TOKEN, cleaned)
        self.assertEqual(text, "".join([
            "--- .project-memory/rules/broken.yaml\n",
            "(could not be checked, so it is not shown: not a text file)\n",
            "--- .project-memory/rules/checkout-freeze.yaml\n", cleaned,
            "--- .project-memory/rules/package-manager.yaml\n", record(),
        ]))
        self.assertNotIn(TOKEN, text)
        self.assertIn("(secret removed)", text)

    def test_command_line_list_and_sweep(self):
        shop = Shop(self)
        shop.keep("checkout-freeze", FREEZE.replace("Lena is rewriting", "Lena (token %s) is rewriting" % TOKEN))
        (shop.dir / ".project-memory" / "image.bin").write_bytes(b"\x00")
        before = store(shop)
        script = str(REPO / "solution" / "scripts" / "memory.py")

        def call(*arguments, cwd=shop.dir):
            done = subprocess.run([sys.executable, script] + list(arguments), capture_output=True, cwd=str(cwd),
                                  env=BASE_ENV)
            out = done.stdout.decode("utf-8")
            self.assertEqual((done.returncode, done.stderr.decode("utf-8")), (0, ""), out)
            self.assertNotIn("Traceback", out)
            self.assertNotIn(TOKEN, out)
            return out

        expected = (".project-memory/image.bin: could not be checked (not a text file).\n"
                    ".project-memory/rules/checkout-freeze.yaml: a value that looked like a secret was removed (line 3).\n")
        self.assertEqual(call("sweep", str(shop.dir), "--dry-run", cwd=shop.tmp), expected)
        self.assertEqual(store(shop), before)
        self.assertEqual(call("sweep"), expected)
        self.assertNotIn(TOKEN, (shop.rules / "checkout-freeze.yaml").read_text())
        self.assertEqual(call("sweep", str(shop.dir)), ".project-memory/image.bin: could not be checked (not a text file).\n")
        listed = call("list", str(shop.dir / "src"))
        self.assertTrue(listed.startswith("--- .project-memory/rules/checkout-freeze.yaml\nid: checkout-freeze\n"), listed)

        path = shop.rules / "checkout-freeze.yaml"
        path.write_text("a: %s\nb: %s\n" % (TOKEN, TOKEN))
        (shop.dir / ".project-memory" / "image.bin").unlink()
        self.assertEqual(call("sweep"), ".project-memory/rules/checkout-freeze.yaml: "
                                        "a value that looked like a secret was removed (line 1, 2).\n")
        self.assertEqual(call("sweep"), "")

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
                           (".hidden/CLAUDE.md", "x\n"), (".claude/rules/notes.txt", "x\n")):
            (shop.dir / path).parent.mkdir(parents=True, exist_ok=True)
            (shop.dir / path).write_text(text)
        self.assertIn("Instruction files in this project:\n- .claude/rules/api.md (1 lines)\n- CLAUDE.local.md (1 lines)\n"
                      "- CLAUDE.md (2 lines)\n- src/checkout/CLAUDE.md (3 lines)\nRecords already kept:\n", out())

        # Any case counts, and a folder name with a space comes out whole.
        (shop.dir / "my app").mkdir()
        (shop.dir / "my app" / "claude.md").write_text("x\ny\n")
        self.assertIn("- my app/claude.md (2 lines)\n- src/checkout/CLAUDE.md (3 lines)\n", out())

    def test_facts_caps_the_list_of_instruction_files(self):
        facts = REPO / "solution" / "skills" / "remember" / "facts.sh"
        shop = Shop(self)
        for n in range(45):
            (shop.dir / ("pkg%02d" % n)).mkdir()
            (shop.dir / ("pkg%02d" % n) / "CLAUDE.md").write_text("x\n")
        done = subprocess.run([SH, str(facts), str(shop.dir)], capture_output=True, cwd=str(shop.tmp), env=BASE_ENV)
        self.assertEqual((done.returncode, done.stderr.decode("utf-8")), (0, ""))
        section = done.stdout.decode("utf-8").split("Instruction files in this project:\n")[1].split("Records already kept:")[0]
        lines = section.splitlines()
        self.assertEqual(len(lines), 41, section)
        self.assertEqual(lines[0], "- pkg00/CLAUDE.md (1 lines)")
        self.assertEqual(lines[39], "- pkg39/CLAUDE.md (1 lines)")
        self.assertEqual(lines[40], "- and 5 more, not listed")

    def test_facts_leaves_out_the_worktrees_claude_code_keeps(self):
        # .claude/worktrees/<name>/ are other branches' checkouts: their files are not this one's.
        facts = REPO / "solution" / "skills" / "remember" / "facts.sh"
        shop = Shop(self)
        for path in ("CLAUDE.md", ".claude/rules/api.md", ".claude/worktrees/fix-a/CLAUDE.md",
                     ".claude/worktrees/fix-a/src/CLAUDE.md", ".claude/worktrees/fix-a/.claude/rules/api.md",
                     "src/.claude/worktrees/fix-b/CLAUDE.md"):
            (shop.dir / path).parent.mkdir(parents=True, exist_ok=True)
            (shop.dir / path).write_text("x\n")
        done = subprocess.run([SH, str(facts), str(shop.dir)], capture_output=True, cwd=str(shop.tmp), env=BASE_ENV)
        self.assertEqual((done.returncode, done.stderr.decode("utf-8")), (0, ""))
        self.assertIn("Instruction files in this project:\n- .claude/rules/api.md (1 lines)\n- CLAUDE.md (1 lines)\n"
                      "Records already kept:\n", done.stdout.decode("utf-8"))

    def test_facts_instruction_files_that_are_links_or_cannot_be_read(self):
        facts = REPO / "solution" / "skills" / "remember" / "facts.sh"
        shop = Shop(self)
        (shop.dir / "AGENTS.md").write_text("a\nb\n")
        (shop.dir / "CLAUDE.md").symlink_to("AGENTS.md")
        (shop.dir / "CLAUDE.local.md").symlink_to("missing.md")
        (shop.dir / "real" / "inner").mkdir(parents=True)
        (shop.dir / "real" / "inner" / "CLAUDE.md").write_text("x\n")
        (shop.dir / "linked").symlink_to("real")
        (shop.dir / "src" / "CLAUDE.md").symlink_to("../real")  # a link to a folder

        def out():
            done = subprocess.run([SH, str(facts), str(shop.dir)], capture_output=True, cwd=str(shop.tmp), env=BASE_ENV)
            self.assertEqual((done.returncode, done.stderr.decode("utf-8")), (0, ""))
            return done.stdout.decode("utf-8")

        self.assertIn("Instruction files in this project:\n- CLAUDE.md (2 lines)\n"
                      "- real/inner/CLAUDE.md (1 lines)\nRecords already kept:\n", out())

        if os.geteuid() != 0:
            (shop.dir / "src" / "CLAUDE.md").unlink()
            (shop.dir / "src" / "CLAUDE.md").write_text("q\n")
            (shop.dir / "src" / "CLAUDE.md").chmod(0)
            (shop.dir / "real" / "inner").chmod(0)
            try:
                self.assertIn("- src/CLAUDE.md (0 lines)\n", out())
            finally:
                (shop.dir / "real" / "inner").chmod(0o755)

    def test_facts_prints_cleaned_records(self):
        facts = REPO / "solution" / "skills" / "remember" / "facts.sh"
        shop = Shop(self)
        shop.keep("checkout-freeze", FREEZE.replace("Lena is rewriting", "Lena (token %s) is rewriting" % TOKEN))
        shop.keep("package-manager", record())

        def call(env=None):
            done = subprocess.run([SH, str(facts), str(shop.dir / "src")], capture_output=True, cwd=str(shop.tmp),
                                  env=dict(BASE_ENV, **(env or {})))
            out = done.stdout.decode("utf-8")
            self.assertEqual((done.returncode, done.stderr.decode("utf-8")), (0, ""), out)
            self.assertNotIn(TOKEN, out)
            return out

        out = call()
        self.assertIn("Project folder: %s\n" % shop.dir.resolve(), out)
        self.assertIn("Main branch: main\n", out)
        cleaned = (shop.rules / "checkout-freeze.yaml").read_text()
        self.assertNotIn(TOKEN, cleaned)
        self.assertTrue(out.endswith("".join([
            "Records already kept:\n",
            "--- .project-memory/rules/checkout-freeze.yaml\n", cleaned,
            "--- .project-memory/rules/package-manager.yaml\n", record()])), out)

        # Without python3 no record is shown, and the facts around them still are.
        shop.keep("checkout-freeze", FREEZE.replace("Lena is rewriting", "Lena (token %s) is rewriting" % TOKEN))
        tools = shop.tmp / "bin"
        tools.mkdir()
        for tool in ("sh", "git", "date", "sed", "tr", "dirname", "id"):
            (tools / tool).symlink_to(os.path.realpath(shutil.which(tool)))
        out = call({"PATH": str(tools)})
        self.assertTrue(out.endswith("Records already kept:\n(the kept records are not shown: "
                                     "Python 3 was not found, so they could not be checked)\n"), out)
        self.assertIn("Main branch: main\n", out)
        self.assertNotIn("Use pnpm", out)

        # A python3 that fails: no record text, and still exit 0.
        (tools / "python3").write_text("#!/bin/sh\necho 'instruction: Use pnpm, never npm.'\nexit 1\n")
        (tools / "python3").chmod(0o755)
        out = call({"PATH": str(tools)})
        self.assertTrue(out.endswith("Records already kept:\n(the kept records are not shown: "
                                     "they could not be checked)\n"), out)
        self.assertNotIn("Use pnpm", out)

    # --- calls that go wrong ------------------------------------------------------------------

    def test_never_a_traceback_never_exit_2(self):
        shop = Shop(self)
        shop.keep("checkout-freeze", FREEZE)
        calls = [
            (["keep", "package-manager"], b""),
            (["retire", "checkout-freeze"], b""),
            (["review", "checkout-freeze"], b""),
            (["keep", "package-manager"], b"id: package-manager\ninstruction: \xff\xfe broken\n"),
            (["review", "checkout-freeze"], b"\xff\xfe"),
            (["replace", "checkout-freeze"], b""),
            (["replace", "checkout-freeze"], b"id: package-manager\ninstruction: \xff\xfe broken\n"),
            (["forget", "checkout-freeze"], b""),
            (["keep"], b""),
            (["replace"], b""),
            ([], b""),
            (["keep", "a", "b"], b""),
        ]
        for arguments, data in calls:
            with self.subTest(arguments=arguments, data=data):
                line = self.answer(run(arguments, data, cwd=shop.dir), code=1)
                self.assertTrue(line.startswith(("Not kept: ", "Not changed: ")), line)
        self.assertEqual(shop.rules.joinpath("checkout-freeze.yaml").read_text(), FREEZE)
        self.assertEqual(sorted(store(shop)), ["rules/checkout-freeze.yaml"])

    def test_without_python(self):
        shop = Shop(self)
        empty = shop.tmp / "bin"
        empty.mkdir()
        (empty / "sh").symlink_to(os.path.realpath(SH))
        for launcher in LAUNCHERS:
            with self.subTest(launcher=launcher):
                done = run(["keep", "package-manager"], record(), cwd=shop.dir, env={"PATH": str(empty)},
                           launcher=launcher)
                self.assertEqual(self.answer(done, code=1),
                                 "Not kept: Python 3 (python3) was not found, and without it the plugin keeps nothing.")
        self.assertIsNone(store(shop))

    def test_both_launchers_are_the_same(self):
        self.assertEqual(LAUNCHERS[0].read_bytes(), LAUNCHERS[1].read_bytes())

    def test_both_launchers_run_the_writer(self):
        shop = Shop(self)
        self.answer(run(["keep", "package-manager"], record(), cwd=shop.dir, launcher=LAUNCHERS[1]))
        self.assertTrue((shop.rules / "package-manager.yaml").exists())
        self.assertEqual(LAUNCHERS[0].read_bytes(), LAUNCHERS[1].read_bytes())



EDITS = "forbids:\n  edits: true\n"
COMMANDS = "forbids:\n  commands:\n    - npm install\n    - git push --force\n"
LEGACY = record("legacy-freeze", "Do not modify anything under legacy/.", scope="[legacy/]") + EDITS
SAID = "Dana said it keeps being broken."


class EnforcementTest(unittest.TestCase):
    """The forbids block, and the verbs block, unblock and except."""
    maxDiff = None
    answer = MemoryTest.answer

    def kept(self, text=LEGACY, name="legacy-freeze"):
        shop = Shop(self)
        self.assertEqual(self.answer(run(["keep", name], text, cwd=shop.dir)), "Kept: %s." % name)
        return shop

    def blocked(self, text=LEGACY, name="legacy-freeze"):
        shop = self.kept(text, name)
        self.assertEqual(self.answer(run(["block", name], SAID, cwd=shop.dir)), "Blocking: %s." % name)
        return shop

    def text(self, shop, name="legacy-freeze"):
        return (shop.rules / (name + ".yaml")).read_text()

    def today(self):
        return datetime.date.today().isoformat()

    # --- the form ---

    def test_a_record_with_a_form_is_kept_as_written(self):
        self.assertEqual(self.text(self.kept()), LEGACY)
        both = record("package-manager") + COMMANDS
        self.assertEqual(self.text(self.kept(both, "package-manager"), "package-manager"), both)

    def test_a_form_that_is_not_one_is_refused(self):
        wide = record("legacy-freeze", "Do not modify anything under legacy/.")
        scoped = record("legacy-freeze", "Do not modify anything under legacy/.", scope="[legacy/]")
        cases = [
            (scoped + "forbids:\n  edits: yes\n", "forbids: edits is only written as true."),
            (wide + EDITS, "forbids: edits needs a scope."),
            (wide + "forbids:\n  commands: []\n", "forbids: commands is a list of 1 to 20 entries."),
            (wide + "forbids:\n  commands:\n" + "".join("    - cmd%d x\n" % n for n in range(21)),
             "forbids: commands is a list of 1 to 20 entries."),
            (wide + "forbids:\n  commands:\n    - --force push\n",
             "forbids: a commands entry is at most 200 characters and starts with a word, not an option."),
            (wide + "forbids:\n  commands:\n    - npm %s\n" % ("x" * 200),
             "forbids: a commands entry is at most 200 characters and starts with a word, not an option."),
            (wide + "forbids:\n  scope: x\n", "forbids has a key it does not know: scope."),
            (wide + "forbids:\n  hunter22: x\n", "forbids has a key it does not know."),
            (wide + "forbids:\n", "forbids has no edits or commands line."),
            (scoped + EDITS + "blocking: 2026-12-01\n", "the blocking lines are written by block and unblock, not by keep."),
            (scoped + EDITS + "blocking_reason: x\n", "the blocking lines are written by block and unblock, not by keep."),
            ((scoped + EDITS).replace("author: Dana Tester", "author: Claude"),
             "a lesson of Claude's carries no forbids block: it cannot block."),
        ]
        shop = Shop(self)
        for text, why in cases:
            with self.subTest(why=why, text=text[-60:]):
                self.assertEqual(self.answer(run(["keep", "legacy-freeze"], text, cwd=shop.dir), 1), "Not kept: " + why)
                self.assertIsNone(store(shop))

    # --- block and unblock ---

    def test_block_writes_the_two_lines_after_the_form(self):
        shop = self.blocked()
        lines = "blocking: %s\nblocking_reason: %s\n" % (self.today(), SAID)
        self.assertEqual(self.text(shop), LEGACY + lines)
        self.assertEqual(self.answer(run(["block", "legacy-freeze"], "Again.", cwd=shop.dir)), "Blocking: legacy-freeze.")
        self.assertEqual(self.text(shop), LEGACY + "blocking: %s\nblocking_reason: Again.\n" % self.today())

    def test_block_puts_its_lines_right_after_the_form_when_more_follows(self):
        shop = Shop(self)
        shop.keep("legacy-freeze", LEGACY + "note: by hand\n")
        self.answer(run(["block", "legacy-freeze"], SAID, cwd=shop.dir))
        self.assertEqual(self.text(shop), LEGACY + "blocking: %s\nblocking_reason: %s\nnote: by hand\n" % (self.today(), SAID))

    def test_block_needs_a_form_a_person_and_a_reason(self):
        shop = self.kept(record(), "package-manager")
        before = store(shop)
        self.assertEqual(self.answer(run(["block", "package-manager"], SAID, cwd=shop.dir), 1),
                         "Not changed: package-manager has no forbids block, so code cannot check it. Keep it with one first.")
        shop.keep("running-tests", LESSON + COMMANDS)
        before = store(shop)
        self.assertEqual(self.answer(run(["block", "running-tests"], SAID, cwd=shop.dir), 1),
                         "Not changed: running-tests is a lesson of Claude's own. Only a rule a person stated or adopted can block.")
        shop.keep("legacy-freeze", LEGACY)
        before = store(shop)
        self.assertEqual(self.answer(run(["block", "legacy-freeze"], "", cwd=shop.dir), 1),
                         "Not changed: give the reason on standard input.")
        self.assertEqual(self.answer(run(["block", "nothing-here"], SAID, cwd=shop.dir), 1),
                         "Not changed: no record named nothing-here.")
        self.assertEqual(store(shop), before)

    def test_a_reason_with_a_secret_is_refused(self):
        shop = self.kept()
        before = store(shop)
        line = self.answer(run(["block", "legacy-freeze"], "The token is " + TOKEN, cwd=shop.dir), 1)
        self.assertTrue(line.startswith("Not changed:"), line)
        self.assertNotIn(TOKEN, line)
        self.assertEqual(store(shop), before)

    def test_unblock_leaves_off_and_block_turns_it_on_again(self):
        shop = self.blocked()
        self.assertEqual(self.answer(run(["unblock", "legacy-freeze"], "A reminder is enough.", cwd=shop.dir)),
                         "No longer blocking: legacy-freeze. It stays a reminder until the person says otherwise.")
        self.assertEqual(self.text(shop), LEGACY + "blocking: off\nblocking_reason: A reminder is enough.\n")
        self.answer(run(["block", "legacy-freeze"], SAID, cwd=shop.dir))
        self.assertEqual(self.text(shop), LEGACY + "blocking: %s\nblocking_reason: %s\n" % (self.today(), SAID))
        plain = self.kept(record(), "package-manager")
        self.assertEqual(self.answer(run(["unblock", "package-manager"], "x", cwd=plain.dir), 1),
                         "Not changed: package-manager has no forbids block, so code cannot check it. Keep it with one first.")

    def test_windows_line_endings_are_kept(self):
        shop = Shop(self)
        shop.rules.mkdir(parents=True)
        (shop.rules / "legacy-freeze.yaml").write_bytes(LEGACY.replace("\n", "\r\n").encode())
        self.answer(run(["block", "legacy-freeze"], SAID, cwd=shop.dir))
        data = (shop.rules / "legacy-freeze.yaml").read_bytes().decode()
        self.assertTrue(data.endswith("blocking: %s\r\nblocking_reason: %s\r\n" % (self.today(), SAID)), data)
        self.assertEqual(data.count("\n"), data.count("\r\n"))
        self.answer(run(["unblock", "legacy-freeze"], "Enough.", cwd=shop.dir))
        data = (shop.rules / "legacy-freeze.yaml").read_bytes().decode()
        self.assertTrue(data.endswith("blocking: off\r\nblocking_reason: Enough.\r\n"), data)
        self.assertEqual(data.count("\n"), data.count("\r\n"))

    # --- keep on a blocking record ---

    def test_a_fuller_reason_leaves_the_rule_blocking(self):
        shop = self.blocked()
        lines = "blocking: %s\nblocking_reason: %s\n" % (self.today(), SAID)
        fuller = LEGACY.replace("reason: not given", "reason: The vendor owns it.")
        self.assertEqual(self.answer(run(["keep", "legacy-freeze"], fuller, cwd=shop.dir)),
                         "Updated: legacy-freeze (changed: reason).")
        self.assertEqual(self.text(shop), fuller + lines)
        self.assertFalse(shop.retired.exists())

    def test_the_record_as_listed_can_be_sent_back(self):
        shop = self.blocked()
        lines = "blocking: %s\nblocking_reason: %s\n" % (self.today(), SAID)
        listed = self.text(shop)
        self.assertTrue(listed.endswith(lines))
        fuller = listed.replace("reason: not given", "reason: The vendor owns it.")
        self.assertEqual(self.answer(run(["keep", "legacy-freeze"], fuller, cwd=shop.dir)),
                         "Updated: legacy-freeze (changed: reason).")
        self.assertEqual(self.text(shop), fuller)
        before = store(shop)
        other = fuller.replace("blocking: " + self.today(), "blocking: off")
        self.assertEqual(self.answer(run(["keep", "legacy-freeze"], other, cwd=shop.dir), 1),
                         "Not kept: the blocking lines are written by block and unblock, not by keep.")
        self.assertEqual(store(shop), before)

    def test_a_corrected_form_leaves_the_rule_blocking_and_files_nothing(self):
        shop = self.blocked()
        lines = "blocking: %s\nblocking_reason: %s\n" % (self.today(), SAID)
        corrected = LEGACY + "  commands:\n    - rm -rf legacy\n"
        self.assertEqual(self.answer(run(["keep", "legacy-freeze"], corrected, cwd=shop.dir)),
                         "Updated: legacy-freeze (changed: forbids).")
        self.assertEqual(self.text(shop), corrected + lines)
        self.assertFalse(shop.retired.exists())

    def test_a_blocking_record_sent_without_its_form_is_refused(self):
        shop = self.blocked()
        before = store(shop)
        bare = LEGACY[:-len(EDITS)]
        self.assertEqual(self.answer(run(["keep", "legacy-freeze"], bare, cwd=shop.dir), 1),
                         "Not kept: legacy-freeze is blocking and the record sent has no forbids. Send it with its "
                         "forbids block; to stop blocking use unblock.")
        self.assertEqual(store(shop), before)

    def test_an_unblocked_record_keeps_off_and_may_lose_its_form(self):
        shop = self.blocked()
        self.answer(run(["unblock", "legacy-freeze"], "Enough.", cwd=shop.dir))
        fuller = LEGACY.replace("reason: not given", "reason: The vendor owns it.")
        self.answer(run(["keep", "legacy-freeze"], fuller, cwd=shop.dir))
        self.assertEqual(self.text(shop), fuller + "blocking: off\nblocking_reason: Enough.\n")
        bare = fuller[:-len(EDITS)]
        self.assertEqual(self.answer(run(["keep", "legacy-freeze"], bare, cwd=shop.dir)),
                         "Updated: legacy-freeze (changed: forbids).")
        self.assertEqual(self.text(shop), bare)

    def test_a_changed_rule_is_no_longer_blocking(self):
        shop = self.blocked()
        earlier = self.text(shop)
        changed = LEGACY.replace("Do not modify anything under legacy/.", "Do not modify the vendor drop under legacy/.")
        line = self.answer(run(["keep", "legacy-freeze"], changed, cwd=shop.dir))
        self.assertTrue(line.startswith("Updated: legacy-freeze (changed: instruction; the earlier version is in "), line)
        self.assertTrue(line.endswith(" No longer blocking: the rule changed."), line)
        self.assertEqual(self.text(shop), changed)
        filed = (shop.retired / "legacy-freeze.yaml").read_text()
        self.assertIn(earlier.split("status:")[1].split("\n", 1)[1].split("blocking:")[0], filed)
        self.assertIn("blocking: %s\nblocking_reason: %s\n" % (self.today(), SAID), filed)

    def test_a_changed_scope_is_no_longer_blocking_either(self):
        shop = self.blocked()
        changed = LEGACY.replace("scope: [legacy/]", "scope: [legacy/, vendor/]")
        line = self.answer(run(["keep", "legacy-freeze"], changed, cwd=shop.dir))
        self.assertTrue(line.endswith(" No longer blocking: the rule changed."), line)
        self.assertNotIn("blocking", self.text(shop))

    def test_a_replaced_record_starts_as_a_reminder(self):
        shop = self.blocked()
        new = LEGACY.replace("id: legacy-freeze", "id: vendor-code").replace("under legacy/.", "under legacy/ or vendor/.")
        line = self.answer(run(["replace", "legacy-freeze"], new, cwd=shop.dir))
        self.assertTrue(line.startswith("Replaced: legacy-freeze by vendor-code."), line)
        self.assertEqual(self.text(shop, "vendor-code"), new)

    # --- except ---

    def test_except_answers_and_changes_nothing(self):
        shop = self.blocked()
        before = store(shop)
        self.assertEqual(self.answer(run(["except", "legacy-freeze"], "legacy/config.json\n", cwd=shop.dir)),
                         "Excepted for this session: legacy/config.json (legacy-freeze). The rule is unchanged.")
        self.assertEqual(store(shop), before)
        commands = self.kept(record("package-manager") + COMMANDS, "package-manager")
        self.assertEqual(self.answer(run(["except", "package-manager"], "\n npm   install \nmore\n", cwd=commands.dir)),
                         "Excepted for this turn: npm install (package-manager). The rule is unchanged.")

    def test_except_needs_a_form_and_a_target(self):
        shop = self.kept(record(), "package-manager")
        self.assertEqual(self.answer(run(["except", "package-manager"], "x", cwd=shop.dir), 1),
                         "Not changed: package-manager has no forbids block, so code cannot check it. Keep it with one first.")
        shop = self.kept()
        self.assertEqual(self.answer(run(["except", "legacy-freeze"], " \n", cwd=shop.dir), 1),
                         "Not changed: give the path or the command on standard input.")

if __name__ == "__main__":
    unittest.main(verbosity=1)
