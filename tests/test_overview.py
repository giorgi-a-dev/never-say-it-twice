#!/usr/bin/env python3
"""Tests for solution/skills/rules/overview.py, which prints what the project remembers for the
person who typed /never-say-it-twice:rules.

Run: python3 tests/test_overview.py

Each test builds the throwaway shop project from make-fixture.sh, keeps records in its
.project-memory/ and reads what the overview prints. No model is involved.
"""
import pathlib
import subprocess
import sys
import unittest

from test_check_rules import REPO, Shop

sys.path.insert(0, str(REPO / "solution" / "scripts"))
sys.path.insert(0, str(REPO / "solution" / "skills" / "rules"))
import overview  # noqa: E402
import recall  # noqa: E402

SCRIPT = REPO / "solution" / "skills" / "rules" / "overview.py"
NOTHING = "Project memory: nothing is kept yet.\n"
IN_FORCE = "## In force"
NEEDS_REVIEW = "## Needs review (still in force)"
ENDED = "## Ended (not in force)"
GUIDANCE = "Guidance: a reminder only."
REMINDER = "Reminder that code checks: blocks after one attempt."
SET_BACK = "Reminder that code checks: set back to a reminder by a person, so it does not block."
BLOCKING = "Blocking: a call that matches is refused."
EDITS = "forbids:\n  edits: true"


def record(rule_id, instruction=None, reason="A reason.", scope="[]", applies_when=None, author="Dana Tester",
           created="2026-11-20", status="active", after_status=(), expiration="type: none", extra=""):
    """A record as remember writes it. scope is YAML text: '[]' or '\\n  - legacy/'. after_status are
    the lines that belong to the status (review_reason, retired, retired_reason); extra comes after
    the expiration (a forbids block, the blocking lines)."""
    lines = ["id: " + rule_id, "instruction: " + (instruction or "Rule %s." % rule_id), "reason: " + reason,
             "scope: " + scope]
    if applies_when:
        lines.append("applies_when: " + applies_when)
    lines += ["author: " + author, "created: " + created, "status: " + status]
    lines += list(after_status)
    lines.append("expiration:")
    lines += ["  " + line for line in expiration.splitlines()]
    if extra:
        lines.append(extra)
    return "\n".join(lines) + "\n"


def retired(rule_id, day="2026-12-05", why="The date 2026-11-30 was reached.", **more):
    """A record as it lies in retired/. day=None leaves the retired: line out, why=None the reason."""
    after = (["retired: " + day] if day else []) + (["retired_reason: " + why] if why else [])
    return record(rule_id, status="retired", after_status=after, **more)


def under(text, heading):
    """The lines under a heading, up to the next blank line."""
    lines = text.splitlines()
    if heading not in lines:
        return ""
    block = []
    for following in lines[lines.index(heading) + 1:]:
        if not following.strip():
            break
        block.append(following)
    return "\n".join(block)


class OverviewTest(unittest.TestCase):
    maxDiff = None

    def shop(self, kept=(), ended=()):
        """A shop with these (name, text) pairs in rules/ and in retired/."""
        shop = Shop(self)
        for name, text in kept:
            shop.keep(name, text)
        if ended:
            shop.retired.mkdir(parents=True, exist_ok=True)
        for name, text in ended:
            (shop.retired / (name + ".yaml")).write_text(text)
        return shop

    def text(self, shop):
        return overview.overview(shop.dir)

    # --- Nothing kept ---

    def test_no_store(self):
        self.assertEqual(self.text(Shop(self)), NOTHING)

    def test_an_empty_store(self):
        shop = Shop(self)
        shop.rules.mkdir(parents=True)
        self.assertEqual(self.text(shop), NOTHING)

    # --- The count line ---

    def test_count_line(self):
        shop = self.shop(
            kept=[("a", record("a")), ("b", record("b")),
                  ("c", record("c", scope="\n  - legacy/", extra=EDITS + "\nblocking: 2026-12-01\nblocking_reason: Said so.")),
                  ("d", record("d", status="needs-review", after_status=["review_reason: In doubt."]))],
            ended=[("e", retired("e")), ("f", retired("f"))])
        self.assertEqual(self.text(shop).splitlines()[0],
                         "Project memory: 4 rules in force (1 blocking, 1 needs review), 2 ended.")

    def test_count_line_for_one(self):
        shop = self.shop(kept=[("a", record("a"))], ended=[("e", retired("e"))])
        self.assertEqual(self.text(shop).splitlines()[0],
                         "Project memory: 1 rule in force (0 blocking, 0 needs review), 1 ended.")

    # --- The sections ---

    def test_sections_in_order(self):
        shop = self.shop(
            kept=[("a", record("a")), ("d", record("d", status="needs-review", after_status=["review_reason: In doubt."]))],
            ended=[("e", retired("e"))])
        lines = self.text(shop).splitlines()
        self.assertEqual([line for line in lines if line.startswith("## ")], [IN_FORCE, NEEDS_REVIEW, ENDED])
        self.assertEqual(lines[1], "")
        self.assertTrue(self.text(shop).endswith("\n"))
        self.assertFalse(self.text(shop).endswith("\n\n"))

    def test_a_section_with_nothing_in_it_is_left_out(self):
        text = self.text(self.shop(kept=[("a", record("a"))]))
        self.assertIn(IN_FORCE, text)
        self.assertNotIn(NEEDS_REVIEW, text)
        self.assertNotIn(ENDED, text)
        only_ended = self.text(self.shop(ended=[("e", retired("e"))]))
        self.assertEqual(only_ended.splitlines()[0],
                         "Project memory: 0 rules in force (0 blocking, 0 needs review), 1 ended.")
        self.assertNotIn(IN_FORCE, only_ended)
        self.assertIn(ENDED, only_ended)

    def test_a_rule_is_shown_as_the_loader_renders_it(self):
        shop = self.shop(kept=[("deploy-freeze", record(
            "deploy-freeze", instruction="Do not deploy to production.", reason="The pricing page is not approved.",
            applies_when="deploying to production", created="2026-12-01",
            expiration="type: human\ncondition: The client approves the new pricing page."))])
        rule = recall.load(shop.dir)[0][0]
        block = recall.rule_text(rule) + "\n  " + overview.enforcement(rule)
        self.assertIn("\n" + block + "\n", self.text(shop))
        self.assertEqual(under(self.text(shop), IN_FORCE), "\n".join([
            "- Do not deploy to production. Why: The pricing page is not approved.",
            # The two full stops are the loader's: it adds one after a condition that ends in one.
            "  (Dana Tester, 2026-12-01. Ends on a person's word: The client approves the new pricing page.. "
            "For: deploying to production.)",
            "  " + GUIDANCE]))

    def test_rules_come_by_id(self):
        shop = self.shop(kept=[("b", record("b")), ("a", record("a")), ("c", record("c"))])
        firsts = [line for line in under(self.text(shop), IN_FORCE).splitlines() if line.startswith("- ")]
        self.assertEqual(firsts, ["- Rule a. Why: A reason.", "- Rule b. Why: A reason.", "- Rule c. Why: A reason."])

    # --- Enforcement ---

    def enforcement_of(self, text):
        shop = self.shop(kept=[("legacy-freeze", text)])
        return under(self.text(shop), IN_FORCE).splitlines()[-1]

    def test_guidance(self):
        self.assertEqual(self.enforcement_of(record("legacy-freeze")), "  " + GUIDANCE)

    def test_a_reminder_that_code_checks(self):
        self.assertEqual(self.enforcement_of(record("legacy-freeze", scope="\n  - legacy/", extra=EDITS)), "  " + REMINDER)

    def test_a_reminder_for_commands(self):
        form = "forbids:\n  commands:\n    - npm install"
        self.assertEqual(self.enforcement_of(record("legacy-freeze", extra=form)), "  " + REMINDER)

    def test_set_back_to_a_reminder(self):
        text = record("legacy-freeze", scope="\n  - legacy/", extra=EDITS + "\nblocking: off\nblocking_reason: A reminder is enough.")
        self.assertEqual(self.enforcement_of(text), "  " + SET_BACK)

    def test_blocking(self):
        text = record("legacy-freeze", scope="\n  - legacy/",
                      extra=EDITS + "\nblocking: 2026-12-01\nblocking_reason: Dana Tester said it keeps being broken.")
        shop = self.shop(kept=[("legacy-freeze", text)])
        block = under(self.text(shop), IN_FORCE).splitlines()
        self.assertIn("Blocking since 2026-12-01: Dana Tester said it keeps being broken.", block[1])
        self.assertEqual(block[-1], "  " + BLOCKING)

    def test_a_lesson_is_guidance_whatever_its_record_says(self):
        text = record("legacy-freeze", scope="\n  - legacy/", author="Claude", extra=EDITS + "\nblocking: 2026-12-01")
        self.assertEqual(self.enforcement_of(text), "  " + GUIDANCE)

    def test_edits_without_a_scope_is_guidance(self):
        self.assertEqual(self.enforcement_of(record("legacy-freeze", extra=EDITS)), "  " + GUIDANCE)

    # --- Needs review ---

    def test_needs_review_has_its_own_section(self):
        shop = self.shop(kept=[
            ("a", record("a")),
            ("pricing", record("pricing", instruction="Do not change how prices are displayed in src/ui.",
                               status="needs-review", after_status=["review_reason: Scope path src/ui/price.js no longer exists."]))])
        text = self.text(shop)
        self.assertNotIn("prices", under(text, IN_FORCE))
        self.assertEqual(under(text, NEEDS_REVIEW).splitlines(), [
            "- Do not change how prices are displayed in src/ui. Why: A reason.",
            "  (Dana Tester, 2026-11-20. No ending.)",
            "  Needs review: Scope path src/ui/price.js no longer exists.",
            "  " + GUIDANCE])

    # --- Ended ---

    def test_an_ended_record(self):
        why = '"Replaced by a newer version of this record. It now says: Use pnpm for installing and running scripts."'
        shop = self.shop(ended=[("package-manager", retired(
            "package-manager", day="2026-12-07", why=why, instruction="Use npm for installing and running scripts.",
            created="2026-10-02") + "replaced_by: package-manager\n")])
        self.assertEqual(under(self.text(shop), ENDED).splitlines(), [
            "- Use npm for installing and running scripts. (Dana Tester, 2026-10-02.)",
            "  Ended 2026-12-07: Replaced by a newer version of this record. It now says: Use pnpm for installing "
            "and running scripts."])

    def test_an_ended_record_without_a_reason_or_an_author(self):
        text = retired("old", why=None).replace("author: Dana Tester\n", "")
        shop = self.shop(ended=[("old", text)])
        self.assertEqual(under(self.text(shop), ENDED).splitlines(), [
            "- Rule old. (2026-11-20.)", "  Ended 2026-12-05: no reason written"])

    def test_ended_newest_first(self):
        shop = self.shop(ended=[
            ("a", retired("a", day="2026-12-01")), ("b", retired("b", day="2026-12-07")),
            ("c", retired("c", day="2026-12-05")), ("d", retired("d", day=None)),
            ("e", retired("e", day="2026-12-05"))])
        block = under(self.text(shop), ENDED).splitlines()
        self.assertEqual(block[0::2], ["- Rule b. (Dana Tester, 2026-11-20.)", "- Rule c. (Dana Tester, 2026-11-20.)",
                                       "- Rule e. (Dana Tester, 2026-11-20.)", "- Rule a. (Dana Tester, 2026-11-20.)",
                                       "- Rule d. (Dana Tester, 2026-11-20.)"])
        self.assertEqual(block[-1], "  Ended on a day that is not written: The date 2026-11-30 was reached.")

    def test_ended_capped_at_ten(self):
        shop = self.shop(ended=[("r%02d" % number, retired("r%02d" % number, day="2026-11-%02d" % number))
                                for number in range(1, 14)])
        text = self.text(shop)
        block = under(text, ENDED).splitlines()
        self.assertEqual(len([line for line in block if line.startswith("- ")]), 10)
        self.assertEqual(block[0], "- Rule r13. (Dana Tester, 2026-11-20.)")
        self.assertNotIn("Rule r03.", text)
        self.assertEqual(block[-1], "... and 3 older, not shown, in .project-memory/retired/.")
        self.assertIn(", 13 ended.", text.splitlines()[0])

    def test_ten_ended_have_no_closing_line(self):
        shop = self.shop(ended=[("r%02d" % number, retired("r%02d" % number)) for number in range(1, 11)])
        self.assertNotIn("older", self.text(shop))

    def test_a_folder_inside_retired_is_passed_over(self):
        shop = self.shop(ended=[("e", retired("e"))])
        (shop.retired / "old.yaml").mkdir()
        self.assertIn(", 1 ended.", self.text(shop))

    # --- Run as a script ---

    def run_script(self, *arguments, cwd=None, env=None):
        return subprocess.run([sys.executable, "-I", "-B", str(SCRIPT)] + [str(one) for one in arguments],
                              cwd=str(cwd) if cwd else None, env=env, capture_output=True, text=True)

    def test_run_as_a_script(self):
        shop = self.shop(kept=[("a", record("a"))], ended=[("e", retired("e"))])
        done = self.run_script(shop.dir, env=shop.env)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(done.stdout, self.text(shop))

    def test_run_in_a_subfolder_without_an_argument(self):
        shop = self.shop(kept=[("a", record("a"))])
        env = {name: value for name, value in shop.env.items() if name != "CLAUDE_PROJECT_DIR"}
        done = self.run_script(cwd=shop.dir / "src", env=env)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(done.stdout, self.text(shop))

    def test_run_for_a_folder_that_is_not_there(self):
        shop = Shop(self, git=False)
        done = self.run_script(shop.dir / "no" / "such", env=shop.env)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(done.stdout, NOTHING)

    def test_a_failure_is_one_line_and_exit_0(self):
        shop = self.shop(kept=[("a", record("a"))])
        done = self.run_script(shop.dir, "one", "too", "many", env=shop.env)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(len(done.stdout.splitlines()), 1)
        self.assertTrue(done.stdout.startswith("Project memory could not be shown"), done.stdout)


if __name__ == "__main__":
    unittest.main()
