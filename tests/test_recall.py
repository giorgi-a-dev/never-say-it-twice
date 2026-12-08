#!/usr/bin/env python3
"""Tests for solution/scripts/recall.py, the loader that brings the kept rules back.

Run: python3 tests/test_recall.py

Each test builds the throwaway shop project from make-fixture.sh, keeps records in its
.project-memory/ and reads what the loader would print. No model is involved.
"""
import base64
import os
import pathlib
import subprocess
import sys
import time
import unittest
from unittest import mock

from test_check_rules import ENV, HUGE, REPO, Shop, freeze, huge_retired

sys.path.insert(0, str(REPO / "solution" / "scripts"))
import recall  # noqa: E402
from check_rules import Outcome  # noqa: E402
from memory import Cleaned  # noqa: E402

SCRIPT = REPO / "solution" / "scripts" / "recall.py"
TASKS = "Available task-specific rules (read the record before you start a task like these):"
HEADINGS = ("Project-wide rules:", "In doubt, still applies:", TASKS,
            "Since the last session:", "Could not be read:")


def rule(rule_id, scope="[]", applies_when=None, expiration="type: none", status="active",
         instruction=None, reason="A reason.", extra=""):
    """A record as remember writes it. scope is YAML text: '[]' or '\\n  - src/checkout/'."""
    lines = ["id: " + rule_id, "instruction: " + (instruction or "Rule %s." % rule_id), "reason: " + reason,
             "scope: " + scope]
    if applies_when:
        lines.append("applies_when: " + applies_when)
    lines += ["author: Dana Tester", "created: 2026-11-20", "status: " + status]
    if extra:
        lines.append(extra)
    lines.append("expiration:")
    lines += ["  " + line for line in expiration.splitlines()]
    return "\n".join(lines) + "\n"


def under(text, heading):
    """The lines under a heading, up to the next blank line."""
    lines = text.splitlines()
    for number, line in enumerate(lines):
        if line.startswith(heading):
            block = []
            for following in lines[number + 1:]:
                if not following.strip():
                    break
                block.append(following)
            return "\n".join(block)
    return ""


class RecallTest(unittest.TestCase):
    def text(self, shop, **kwargs):
        return recall.start_text(shop.dir, **kwargs)

    def test_no_store_prints_only_the_closing_lines(self):
        text = self.text(Shop(self))
        self.assertEqual(text, recall.CLOSING)
        self.assertNotIn(".project-memory", text)
        self.assertIn("Directory-specific rules will be provided automatically when you work with relevant files.", text)
        self.assertIn("Do not look through the project memory store for rules yourself", text)

    FORM = "forbids:\n  edits: true\n  commands:\n    - npm install\n    - npm ci\n"

    def kept(self, *records):
        """A shop with these records kept, each under its id."""
        shop = Shop(self)
        for text in records:
            shop.keep(text.split("\n", 1)[0][len("id: "):], text)
        return shop

    def test_a_rule_carries_its_form(self):
        shop = self.kept(rule("legacy-freeze", scope="\n  - src/checkout/") + self.FORM)
        one = recall.load(shop.dir)[0][0]
        self.assertTrue(one.forbids_edits and one.has_form)
        self.assertEqual(one.forbids_commands, ["npm install", "npm ci"])
        self.assertEqual(one.blocking, "")
        text = recall.rule_text(one)
        self.assertIn("Code checks: changes here and the commands npm install, npm ci.", text)
        self.assertNotIn("Blocking", text)

    def test_a_form_of_one_kind_is_shown_alone(self):
        shop = self.kept(rule("a", scope="\n  - src/checkout/") + "forbids:\n  edits: true\n",
                         rule("b") + "forbids:\n  commands: [npm install]\n", rule("c"))
        texts = {one.id: recall.rule_text(one) for one in recall.load(shop.dir)[0]}
        self.assertIn("Scope: src/checkout/. Code checks: changes here.)", texts["a"])
        self.assertIn("No ending. Code checks: the commands npm install.)", texts["b"])
        self.assertNotIn("Code checks", texts["c"])

    def test_blocking_is_shown_with_its_reason(self):
        shop = self.kept(rule("legacy-freeze", scope="\n  - src/checkout/") + "forbids:\n  edits: true\n"
                         "blocking: 2026-12-07\nblocking_reason: Dana Tester said it keeps being broken.\n")
        one = recall.load(shop.dir)[0][0]
        self.assertEqual(one.blocking, "2026-12-07")
        self.assertIn("Blocking since 2026-12-07: Dana Tester said it keeps being broken.)", recall.rule_text(one))

    def test_edits_without_a_scope_and_a_lesson_have_no_form(self):
        lesson = (rule("tests", scope="\n  - src/") + self.FORM).replace("author: Dana Tester", "author: claude")
        shop = self.kept(rule("wide") + "forbids:\n  edits: true\n", lesson)
        by_id = {one.id: one for one in recall.load(shop.dir)[0]}
        self.assertFalse(by_id["wide"].has_form)
        self.assertTrue(by_id["tests"].lesson)
        self.assertFalse(by_id["tests"].has_form)
        self.assertNotIn("Code checks", recall.rule_text(by_id["tests"]))

    def test_damaged_form_lines_stop_nothing(self):
        shop = self.kept(rule("a") + "forbids:\n", rule("b") + "forbids:\n  commands: 7\n  edits: maybe\nblocking: yes\n",
                         rule("c", scope="\n  - src/") + "forbids:\n  edits: true\nblocking: off\n")
        rules, unreadable = recall.load(shop.dir)
        self.assertEqual(unreadable, [])
        by_id = {one.id: one for one in rules}
        self.assertFalse(by_id["a"].has_form)
        self.assertEqual(by_id["b"].forbids_commands, ["7"])
        self.assertFalse(by_id["b"].forbids_edits)
        self.assertEqual(by_id["b"].blocking, "yes")
        self.assertEqual(by_id["c"].blocking, "off")
        self.assertNotIn("Blocking", recall.rule_text(by_id["c"]))

    def test_no_folder_is_named_but_a_task_record(self):
        shop = Shop(self)
        shop.keep("package-manager", rule("package-manager", instruction="Use pnpm."))
        shop.keep("checkout-freeze", rule("checkout-freeze", scope="\n  - src/checkout/"))
        shop.keep("gone", rule("gone", scope="\n  - src/ui/gone.js", instruction="Keep the button flat."))
        shop.keep("deploy-freeze", rule("deploy-freeze", applies_when="deploying to production"))
        text = self.text(shop, changes="Since the last session:\n- x")
        self.assertTrue(text.endswith(recall.CLOSING))
        task_line = "- deploying to production \u2192 .project-memory/rules/deploy-freeze.yaml"
        self.assertIn(task_line, under(text, TASKS))
        self.assertNotIn(".project-memory", text.replace(task_line, ""))

    def test_project_wide_rule_is_printed_in_full(self):
        shop = Shop(self)
        shop.keep("package-manager", rule("package-manager", instruction="Use pnpm.",
                                          reason="npm corrupted the lockfile."))
        block = under(self.text(shop), "Project-wide rules:")
        for fact in ("Use pnpm.", "npm corrupted the lockfile.", "Dana Tester", "2026-11-20"):
            self.assertIn(fact, block)

    def test_reason_not_given_is_left_out(self):
        shop = Shop(self)
        shop.keep("a-rule", rule("a-rule", reason="not given"))
        text = self.text(shop)
        self.assertIn("Rule a-rule.", text)
        self.assertNotIn("Why:", text)
        self.assertNotIn("not given", text)

    def test_path_rule_is_absent_from_the_start_text(self):
        shop = Shop(self)
        shop.keep("checkout-freeze", rule("checkout-freeze", scope="\n  - src/checkout/",
                                          instruction="Do not modify checkout."))
        text = self.text(shop)
        self.assertNotIn("checkout", text)
        self.assertNotIn("checkout-freeze", text)

    def test_task_rule_is_listed_by_phrase_and_file_only(self):
        shop = Shop(self)
        shop.keep("deploy-freeze", rule("deploy-freeze", applies_when="deploying to production",
                                        instruction="Do not deploy."))
        text = self.text(shop)
        block = under(text, TASKS)
        self.assertIn("deploying to production", block)
        self.assertIn("- deploying to production \u2192 .project-memory/rules/deploy-freeze.yaml", block)
        self.assertNotIn("Do not deploy.", text)

    def test_scope_and_phrase_together_make_a_path_rule(self):
        shop = Shop(self)
        shop.keep("both", rule("both", scope="\n  - src/checkout/", applies_when="changing the cart"))
        text = self.text(shop)
        self.assertNotIn("changing the cart", text)
        self.assertNotIn("both", text)
        self.assertEqual([r.tier for r in recall.load(shop.dir)[0]], ["path"])

    def test_rule_whose_place_is_gone_is_shown_in_doubt(self):
        shop = Shop(self)
        shop.keep("gone", rule("gone", scope="\n  - src/ui/gone.js", status="needs-review",
                               instruction="Keep the button flat.", extra="review_reason: Scope path src/ui/gone.js is gone."))
        block = under(self.text(shop), "In doubt, still applies:")
        self.assertIn("Keep the button flat.", block)
        self.assertIn("Scope path src/ui/gone.js is gone.", block)

    def test_place_gone_counts_even_while_still_active(self):
        shop = Shop(self)
        shop.keep("gone", rule("gone", scope="\n  - src/ui/gone.js", instruction="Keep the button flat."))
        self.assertIn("Keep the button flat.", under(self.text(shop), "In doubt, still applies:"))

    def test_needs_review_project_rule_shows_its_reason(self):
        shop = Shop(self)
        shop.keep("doubtful", rule("doubtful", status="needs-review", extra="review_reason: The branch x cannot be found."))
        block = under(self.text(shop), "Project-wide rules:")
        self.assertIn("Rule doubtful.", block)
        self.assertIn("The branch x cannot be found.", block)

    def test_retired_record_left_in_rules_is_not_loaded(self):
        shop = Shop(self)
        shop.keep("old", rule("old", status="retired", instruction="Old news."))
        self.assertNotIn("Old news.", self.text(shop))

    def test_each_ending_is_named(self):
        shop = Shop(self)
        shop.keep("a-date", rule("a-date", expiration="type: date\ndate: 2099-01-15"))
        shop.keep("a-branch", rule("a-branch", expiration="type: branch_merged\nbranch: feature/x\ntarget: main"))
        shop.keep("a-semantic", rule("a-semantic", expiration="type: semantic\ncondition: The checkout uses the new API."))
        shop.keep("a-human", rule("a-human", expiration="type: human\ncondition: The client signs off."))
        text = self.text(shop)
        for fact in ("2099-01-15", "feature/x", "main", "The checkout uses the new API.", "The client signs off."):
            self.assertIn(fact, text)
        self.assertIn("Ends when", text)

    def test_quoted_values_are_shown_without_their_quotes(self):
        shop = Shop(self)
        shop.keep("quoted", rule("quoted", instruction='"Use: pnpm"'))
        text = self.text(shop)
        self.assertIn("Use: pnpm", text)
        self.assertNotIn('"Use: pnpm"', text)

    def test_record_that_cannot_be_read_is_named_and_skipped(self):
        shop = Shop(self)
        shop.keep("broken", "id: broken\nreason: No instruction here.\n")
        shop.keep("good", rule("good", instruction="Use pnpm."))
        text = self.text(shop)
        self.assertIn("broken.yaml", under(text, "Could not be read:") or text.split("Could not be read:")[1])
        self.assertIn("Use pnpm.", text)

    def test_helper_text_has_no_changes(self):
        shop = Shop(self)
        text = self.text(shop, changes="Since the last session:\n- x", helper=True)
        self.assertNotIn("Since the last session:", text)
        self.assertTrue(text.endswith(recall.CLOSING))
        self.assertIn("Since the last session:", self.text(shop, changes="Since the last session:\n- x"))

    def test_changes_text_for_a_retired_and_a_flagged_rule(self):
        outcomes = [
            Outcome("retired", "payments-freeze", "Do not touch payments.", "The date 2026-11-30 was reached.", []),
            Outcome("flagged", "ui-rule", "Secret path rule.", "The branch x cannot be found.", []),
            Outcome("fine", "other", "Fine.", "", []),
        ]
        text = recall.changes_text(outcomes)
        self.assertTrue(text.startswith("Since the last session:"))
        for fact in ("payments-freeze", "Do not touch payments.", "The date 2026-11-30 was reached.",
                     "ui-rule", "The branch x cannot be found."):
            self.assertIn(fact, text)
        self.assertNotIn("Secret path rule.", text)
        self.assertNotIn("Fine.", text)
        resumed = recall.changes_text(outcomes, resumed=True)
        self.assertTrue(resumed.startswith("Since this session began:"))
        self.assertIn("no longer applies", resumed)

    def test_many_changes_stay_under_the_cap(self):
        outcomes = [Outcome("retired", "rule-%03d" % number, "INSTRUCTION " + "i" * 200,
                            "The branch feature/x was merged into main. " + "w" * 100, [])
                    for number in range(150)]
        for resumed in (False, True):
            text = recall.changes_text(outcomes, resumed=resumed)
            self.assertLessEqual(len(text), recall.CAP)
            self.assertIn("rule-000", text)
            self.assertNotIn("INSTRUCTION", text)
            self.assertIn("more changes", text)
            self.assertNotIn(".project-memory", text)

    def test_a_few_long_changes_first_drop_only_the_instructions(self):
        outcomes = [Outcome("retired", "rule-%02d" % number, "INSTRUCTION " + "i" * 200, "Why %02d." % number, [])
                    for number in range(40)]
        text = recall.changes_text(outcomes, resumed=True)
        self.assertLessEqual(len(text), recall.CAP)
        self.assertNotIn("INSTRUCTION", text)
        for number in range(40):
            self.assertIn("rule-%02d" % number, text)
            self.assertIn("Why %02d." % number, text)

    def test_changes_text_counts_the_rules_not_checked(self):
        unchecked = [Outcome("unchecked", "a", "A.", "", []), Outcome("unchecked", "b", "B.", "", [])]
        for resumed in (False, True):
            text = recall.changes_text(unchecked + [Outcome("fine", "c", "C.", "", [])], resumed=resumed)
            self.assertIn("2 rules were not checked", text)
            self.assertIn("still apply as recorded", text)
            self.assertNotIn("Retired", text)
            text = recall.changes_text(unchecked[:1] + [
                Outcome("retired", "d", "D.", "The date 2026-11-30 was reached.", [])], resumed=resumed)
            self.assertIn("1 rule was not checked", text)
            self.assertIn("Retired d", text)

    def test_claude_is_not_asked_to_announce_a_retirement(self):
        retired = Outcome("retired", "payments-freeze", "Do not touch payments.", "The date 2026-11-30 was reached.", [])
        flagged = Outcome("flagged", "ui-rule", "UI.", "The branch x cannot be found.", [])
        self.assertEqual(recall.ANNOUNCED,
                         "Retirement notifications are handled by the plugin. Do not announce them separately.")
        for resumed in (False, True):
            text = recall.changes_text([retired, flagged], resumed=resumed)
            self.assertIn("Retired payments-freeze (Do not touch payments.): The date 2026-11-30 was reached.", text)
            self.assertEqual(text.count(recall.ANNOUNCED), 1)
            self.assertNotIn("Begin your", text)
            self.assertNotIn("has not been told", text)
            only_marked = recall.changes_text([flagged, Outcome("unchecked", "u", "U.", "", [])], resumed=resumed)
            self.assertIn("ui-rule", only_marked)
            self.assertNotIn(recall.ANNOUNCED, only_marked)
            self.assertNotIn("Retired", only_marked)

    def test_claude_is_asked_to_tell_when_the_plugin_cannot_show_it(self):
        retired = Outcome("retired", "payments-freeze", "Do not touch payments.", "The date 2026-11-30 was reached.", [])
        tell = "Begin your %s reply with one line per retired rule"
        start = recall.changes_text([retired], shown=False)
        self.assertIn(tell % "first", start)
        self.assertIn('"Retired: <instruction> (<why it ended>)."', start)
        self.assertNotIn(recall.ANNOUNCED, start)
        resumed = recall.changes_text([retired], resumed=True, shown=False)
        self.assertIn(tell % "next", resumed)
        self.assertNotIn(recall.ANNOUNCED, resumed)
        flagged = Outcome("flagged", "ui-rule", "UI.", "The branch x cannot be found.", [])
        self.assertNotIn("Begin your", recall.changes_text([flagged], shown=False))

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
        self.assertGreater(shown, 0)
        self.assertTrue(text.endswith("... and %d more in .project-memory/retired/." % (150 - shown)))

    def test_changes_text_lists_what_was_cleaned(self):
        token = "gh" + "p_" + "x7Qm" * 9  # made up, built from pieces so that no file holds it whole
        cleaned = [Cleaned(".project-memory/rules/a.yaml", (2,), ""),
                   Cleaned(".project-memory/retired/b.yaml", (3, 4), ""),
                   Cleaned(".project-memory/rules/c.yaml", (), "not a text file")]
        lines = {
            "a": "- .project-memory/rules/a.yaml: a value that looked like a secret was removed. "
                 "The rule is marked needs-review and still applies.",
            "b": "- .project-memory/retired/b.yaml: a value that looked like a secret was removed.",
            "c": "- .project-memory/rules/c.yaml could not be checked and is not shown: not a text file",
        }
        tell = "Tell the person which records were cleaned, and that a value already committed stays in git history."
        flagged = Outcome("flagged", "ui-rule", "UI.", "The branch x cannot be found.", [])
        for resumed, heading in ((False, "Since the last session:"), (True, "Since this session began:")):
            text = recall.changes_text([flagged], resumed=resumed, cleaned=cleaned)
            self.assertEqual(text.splitlines()[:4], [heading, lines["a"], lines["b"], lines["c"]])
            self.assertIn("- ui-rule is in doubt", text)
            self.assertEqual(text.splitlines()[-1], tell)
            self.assertEqual(text.count(heading), 1)
        # Only a file that could not be checked: it is named, and there is nothing to tell about cleaning.
        text = recall.changes_text([], cleaned=cleaned[2:])
        self.assertEqual(text, "Since the last session:\n" + lines["c"])
        self.assertEqual(recall.changes_text([Outcome("fine", "a", "A.", "", [])], cleaned=[]), "")

        # Under the cap, what was cleaned and the lines to tell are kept ahead of the other changes.
        many = [Outcome("retired", "rule-%03d" % number, "I" * 200, "W" * 100, []) for number in range(150)]
        text = recall.changes_text(many, cleaned=cleaned[:1])
        self.assertLessEqual(len(text), recall.CAP)
        self.assertEqual(text.splitlines()[1], lines["a"])
        self.assertEqual(text.splitlines()[-1], tell)
        self.assertIn("more changes", text)

        # recall.py start --check sweeps the store first and says what it cleaned.
        shop = Shop(self)
        shop.keep("a", rule("a", instruction="Send the header Authorization: token %s to staging." % token))
        done = subprocess.run([sys.executable, str(SCRIPT), "start", str(shop.dir), "--check", "--today", "2026-12-05"],
                              env=ENV, capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertNotIn(token, done.stdout)
        self.assertNotIn(token, (shop.dir / ".project-memory" / "rules" / "a.yaml").read_text())
        self.assertIn(lines["a"], under(done.stdout, "Since the last session:"))
        self.assertIn(tell, under(done.stdout, "Since the last session:"))

    def test_start_text_leaves_held_records_out(self):
        shop = Shop(self)
        shop.keep("held-project", rule("held-project", instruction="HELD project rule."))
        shop.keep("held-task", rule("held-task", applies_when="HELD deploying", instruction="HELD task rule."))
        shop.keep("held-doubt", rule("held-doubt", scope="\n  - src/ui/gone.js", instruction="HELD doubt rule."))
        shop.keep("shown-project", rule("shown-project", instruction="Shown project rule."))
        shop.keep("shown-task", rule("shown-task", applies_when="releasing", instruction="Shown task rule."))
        shop.keep("shown-doubt", rule("shown-doubt", scope="\n  - src/ui/lost.js", instruction="Shown doubt rule."))
        held = [".project-memory/rules/held-%s.yaml" % kind for kind in ("project", "task", "doubt")]
        text = self.text(shop, held=held)
        self.assertNotIn("HELD", text)
        self.assertNotIn("held-", text)
        self.assertIn("Shown project rule.", under(text, "Project-wide rules:"))
        self.assertIn("Shown doubt rule.", under(text, "In doubt, still applies:"))
        self.assertIn("releasing \u2192 .project-memory/rules/shown-task.yaml", under(text, TASKS))
        self.assertIn("HELD project rule.", self.text(shop))

        # Nor is a held record named in the line that points to the rules left out under the cap.
        for number in range(12):
            name = "rule-%02d" % number
            shop.keep(name, rule(name, instruction="Instruction %s " % name + "y" * 1000))
        text = self.text(shop, held=held + [".project-memory/rules/rule-11.yaml"])
        self.assertIn("read these records in .project-memory/rules/:", text)
        self.assertIn("rule-10.yaml", text)
        self.assertNotIn("rule-11", text)
        self.assertNotIn("held-", text)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "as root, a read-only folder can still be written")
    def test_start_check_never_shows_a_record_it_could_not_clean(self):
        token = "gh" + "p_" + "x7Qm" * 9  # made up, built from pieces so that no file holds it whole
        shop = Shop(self)
        shop.keep("a", rule("a", instruction="Send the header Authorization: token %s to staging." % token))
        shop.keep("b", rule("b", instruction="Use pnpm."))
        rules = shop.dir / ".project-memory" / "rules"
        rules.chmod(0o555)
        self.addCleanup(rules.chmod, 0o755)
        done = subprocess.run([sys.executable, str(SCRIPT), "start", str(shop.dir), "--check", "--today", "2026-12-05"],
                              env=ENV, capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertNotIn(token, done.stdout)
        self.assertNotIn("Send the header", done.stdout)
        self.assertIn("- .project-memory/rules/a.yaml could not be checked and is not shown: could not be saved",
                      under(done.stdout, "Since the last session:"))
        self.assertIn("Use pnpm.", under(done.stdout, "Project-wide rules:"))

    def test_changes_text_is_empty_when_nothing_changed(self):
        outcomes = [Outcome("fine", "a", "A.", "", []), Outcome("judge", "b", "B.", "", [])]
        self.assertEqual(recall.changes_text(outcomes), "")

    def test_the_text_never_passes_the_cap(self):
        shop = Shop(self)
        for number in range(300):
            name = "rule-%03d" % number
            shop.keep(name, rule(name, instruction="Instruction %s " % name + "y" * 60, reason="x" * 200))
        text = self.text(shop)
        self.assertLessEqual(len(text), recall.CAP)
        self.assertTrue(text.endswith(recall.CLOSING))
        self.assertIn("more rules not shown here; read the records in .project-memory/rules/ that have no scope "
                      "and no applies_when", text)

    def test_overflow_names_the_records_left_out(self):
        shop = Shop(self)
        for number in range(12):
            name = "rule-%02d" % number
            shop.keep(name, rule(name, instruction="Instruction %s " % name + "y" * 1000))
        text = self.text(shop)
        self.assertLessEqual(len(text), recall.CAP)
        self.assertIn("Instruction rule-00", text)
        self.assertNotIn("Instruction rule-11", text)
        self.assertIn("more rules not shown here; read these records in .project-memory/rules/: ", text)
        self.assertIn("rule-11.yaml", text)
        self.assertNotIn("rule-00.yaml", text)
        self.assertNotIn("that have no scope", text)
        self.assertTrue(text.endswith(recall.CLOSING))

    def test_naming_the_records_left_out_never_shows_fewer_rules(self):
        shop = Shop(self)
        for number in range(200):
            name = "rule-%03d" % number
            shop.keep(name, rule(name, instruction="Instruction %s " % name + "y" * 70))
        text = self.text(shop)
        shown = [line for line in text.splitlines() if line.startswith("- Instruction rule-")]
        self.assertGreaterEqual(len(shown), 88)  # 92 before the closing lines; naming the 110 others would leave ~40
        self.assertIn("that have no scope and no applies_when", text)
        self.assertLessEqual(len(text), recall.CAP)

    def test_the_closing_lines_allow_the_records_the_text_names(self):
        self.assertIn("read only the records this text names", recall.CLOSING)

    def test_the_first_cut_drops_only_the_reasons(self):
        shop = Shop(self)
        for number in range(40):
            name = "rule-%02d" % number
            shop.keep(name, rule(name, instruction="Instruction %s." % name, reason="REASON%02d " % number + "r" * 300,
                                 expiration="type: human\ncondition: Sign-off %02d." % number))
        text = self.text(shop)
        self.assertLessEqual(len(text), recall.CAP)
        self.assertNotIn("more rules", text)
        for number in range(40):
            self.assertIn("Instruction rule-%02d." % number, text)
            self.assertIn("Sign-off %02d." % number, text)
            self.assertNotIn("REASON%02d" % number, text)
        self.assertIn("Dana Tester", text)

    def test_the_last_cut_keeps_rules_in_doubt_ahead_of_project_wide_ones(self):
        shop = Shop(self)
        for number in range(200):
            name = "rule-%03d" % number
            shop.keep(name, rule(name, instruction="Instruction %s." % name + "y" * 40))
        shop.keep("zzz-gone", rule("zzz-gone", scope="\n  - src/ui/gone.js", instruction="Keep the button flat."))
        text = self.text(shop)
        self.assertLessEqual(len(text), recall.CAP)
        self.assertIn("more rules", text)
        self.assertIn("Keep the button flat.", under(text, "In doubt, still applies:"))
        self.assertNotIn("Dana Tester", text)

    def test_a_folder_without_git_still_loads(self):
        shop = Shop(self, git=False)
        shop.keep("a-rule", rule("a-rule", instruction="Use pnpm."))
        self.assertIn("Use pnpm.", self.text(shop))


class ScopeTest(unittest.TestCase):
    CHECKOUT = "\n  - src/checkout/"

    def shop_with(self, *records):
        """A shop that keeps these (id, scope text) records; a rule's instruction is its id."""
        shop = Shop(self)
        for rule_id, scope in records:
            shop.keep(rule_id, rule(rule_id, scope=scope, instruction="Instruction of %s." % rule_id,
                                    reason="Reason of %s." % rule_id))
        return shop

    def ids(self, rules):
        return [r.id for r in rules]

    def by_paths(self, shop, paths, root=None):
        return self.ids(recall.rules_for_paths(root or shop.dir, paths))

    def by_text(self, shop, text):
        return self.ids(recall.rules_for_text(shop.dir, text))

    def test_fixed_start_of_a_pattern(self):
        self.assertEqual(recall.fixed_start("src/checkout/**/*.js"), "src/checkout")
        self.assertEqual(recall.fixed_start("**/*.js"), "")
        self.assertEqual(recall.fixed_start("src/ui/button.js"), "src/ui/button.js")
        self.assertEqual(recall.fixed_start("src/checkout/"), "src/checkout")

    def test_file_under_a_folder_scope(self):
        shop = self.shop_with(("checkout", self.CHECKOUT))
        self.assertEqual(self.by_paths(shop, [str(shop.dir / "src/checkout/cart.js")]), ["checkout"])

    def test_relative_path_and_the_folder_itself(self):
        shop = self.shop_with(("checkout", self.CHECKOUT))
        self.assertEqual(self.by_paths(shop, ["src/checkout"]), ["checkout"])
        self.assertEqual(self.by_paths(shop, ["src/checkout/"]), ["checkout"])
        self.assertEqual(self.by_paths(shop, ["./src/checkout/cart.js"]), ["checkout"])

    def test_a_new_file_that_does_not_exist_yet(self):
        shop = self.shop_with(("checkout", self.CHECKOUT))
        self.assertEqual(self.by_paths(shop, ["src/checkout/new.js"]), ["checkout"])

    def test_folder_above_the_scope_does_not_match(self):
        shop = self.shop_with(("checkout", self.CHECKOUT))
        self.assertEqual(self.by_paths(shop, ["src"]), [])
        self.assertEqual(self.by_paths(shop, ["."]), [])

    def test_sibling_with_the_same_start_does_not_match(self):
        shop = self.shop_with(("checkout", self.CHECKOUT))
        self.assertEqual(self.by_paths(shop, ["src/checkout-old/a.js"]), [])

    def test_file_scope_matches_only_that_file(self):
        shop = self.shop_with(("button", "\n  - src/ui/button.js"))
        self.assertEqual(self.by_paths(shop, ["src/ui/button.js"]), ["button"])
        self.assertEqual(self.by_paths(shop, ["src/ui/link.js"]), [])

    def test_pattern_scope(self):
        shop = self.shop_with(("tests", "\n  - src/**/*.test.js"))
        (shop.dir / "src/a").mkdir()
        (shop.dir / "src/a/b.test.js").write_text("x\n")
        self.assertEqual(self.by_paths(shop, ["src/a/b.test.js"]), ["tests"])
        self.assertEqual(self.by_paths(shop, ["src/a/b.js"]), [])

    def test_path_outside_the_project(self):
        shop = self.shop_with(("checkout", self.CHECKOUT))
        self.assertEqual(self.by_paths(shop, ["/etc/hosts"]), [])
        self.assertEqual(self.by_paths(shop, ["../other/src/checkout/a.js"]), [])

    def test_a_symlinked_project_folder_still_matches(self):
        shop = self.shop_with(("checkout", self.CHECKOUT))
        link = shop.tmp / "link"
        link.symlink_to(shop.dir)
        self.assertEqual(self.by_paths(shop, [str(link / "src/checkout/cart.js")]), ["checkout"])
        self.assertEqual(self.by_paths(shop, [str(shop.dir / "src/checkout/cart.js")], root=link), ["checkout"])

    def test_rule_in_doubt_is_not_handed_over_by_path(self):
        shop = self.shop_with(("gone", "\n  - src/ui/gone.js"))
        self.assertEqual(self.by_paths(shop, ["src/ui/gone.js"]), [])

    def test_project_and_task_rules_never_match_a_path(self):
        shop = self.shop_with(("checkout", self.CHECKOUT), ("everywhere", "[]"))
        shop.keep("task", rule("task", applies_when="deploying"))
        self.assertEqual(self.by_paths(shop, ["src/checkout/cart.js"]), ["checkout"])

    def test_text_that_names_the_scope(self):
        shop = self.shop_with(("checkout", self.CHECKOUT))
        for text in ("rename addToCart in src/checkout/cart.js", "don't touch src/checkout.", "`ls ./src/checkout`",
                     "%s/src/checkout/a" % shop.dir, 'look at "src/checkout/cart.js", please',
                     "look at @src/checkout/cart.js", "**src/checkout/cart.js**", "src/checkout's tests",
                     "_src/checkout/cart.js_", "`src/checkout/cart.js`", "(src/checkout/cart.js)",
                     "'src/checkout/cart.js'", "src/checkout/cart.js, then", "what is in src/checkout?",
                     "see src/checkout: it", "src/checkout; then", "not src/checkout!", "edit src/checkout/cart.js."):
            self.assertEqual(self.by_text(shop, text), ["checkout"], text)

    def test_a_name_that_starts_with_a_mark_is_also_kept_as_it_is(self):
        shop = self.shop_with(("scoped", "\n  - '@shop/ui/'"), ("private", "\n  - _private/"))
        for folder in ("@shop/ui", "_private"):
            (shop.dir / folder).mkdir(parents=True)
        self.assertEqual(self.by_text(shop, "look at @shop/ui/button.js"), ["scoped"])
        self.assertEqual(self.by_text(shop, "look at _private/notes_"), ["private"])

    def test_a_bad_character_class_spoils_only_its_own_entry(self):
        shop = self.shop_with(("checkout", self.CHECKOUT), ("bad", "\n  - src/[z-a]*.js"))
        self.assertEqual(self.by_paths(shop, ["src/checkout/cart.js"]), ["checkout"])
        self.assertEqual(self.by_text(shop, "look at src/checkout/cart.js"), ["checkout"])
        self.assertTrue(recall.start_text(shop.dir).endswith(recall.CLOSING))

    def test_a_very_long_word_costs_little(self):
        shop = self.shop_with(("checkout", self.CHECKOUT), ("sql", "\n  - '**/*.sql'"),
                              ("tests", "\n  - src/**/*.test.js"))
        blob = base64.b64encode(bytes(range(256)) * 1465).decode()  # 500K characters, with many /
        for name, call in (("prompt", lambda: recall.rules_for_text(shop.dir, "look at " + "a/" * 20000)),
                           ("command", lambda: recall.rules_for_command(shop.dir, "echo %s | base64 -d" % blob,
                                                                        str(shop.dir)))):
            started = time.monotonic()
            self.assertEqual(call(), [], name)
            self.assertLess(time.monotonic() - started, 2, name)

    def test_text_that_does_not_name_it(self):
        shop = self.shop_with(("checkout", self.CHECKOUT))
        for text in ("fix the checkout page", "edit src/checkout-old/a.js", "cart.js is broken", "",
                     "/tmp/p/src/checkout/a"):
            self.assertEqual(self.by_text(shop, text), [], text)

    def test_text_names_a_pattern_scope_as_a_pattern(self):
        shop = self.shop_with(("payments", "\n  - src/payments/**"))
        self.assertEqual(self.by_text(shop, "look at src/payments/v2.js"), ["payments"])
        shop = self.shop_with(("sql", "\n  - **/*.sql"))
        (shop.dir / "db").mkdir()
        (shop.dir / "db/a.sql").write_text("x\n")
        self.assertEqual(self.by_text(shop, "run db/a.sql"), ["sql"])

    def patterns_shop(self):
        """The review's table: four pattern scopes and a folder scope, each with a file it matches."""
        shop = self.shop_with(("tests-star", "\n  - src/**/*.test.js"), ("sql-any", "\n  - **/*.sql"),
                              ("co-star", "\n  - src/checkout/**"), ("js-one-level", "\n  - src/*.js"),
                              ("co-folder", self.CHECKOUT))
        (shop.dir / "src/ui/b.test.js").write_text("x\n")
        (shop.dir / "src/main.js").write_text("x\n")
        (shop.dir / "db").mkdir()
        (shop.dir / "db/a.sql").write_text("x\n")
        return shop

    def test_a_pattern_matches_with_glob_meaning(self):
        shop = self.patterns_shop()
        for path, expected in (("src/a.test.js", ["js-one-level", "tests-star"]),
                               ("top.sql", ["sql-any"]),
                               ("src/checkout", ["co-folder", "co-star"]),
                               ("src/lib/util.js", []),
                               ("src/checkout/cart.js", ["co-folder", "co-star"])):
            self.assertEqual(sorted(self.by_paths(shop, [path])), expected, path)

    def test_text_is_matched_token_by_token_with_the_same_matcher(self):
        shop = self.patterns_shop()
        for text, expected in (("cat src/main.js", ["js-one-level"]),
                               ("look in src", []),
                               ("psql -f db/a.sql", ["sql-any"]),
                               ("open src/checkout.test.js", ["js-one-level", "tests-star"]),  # not the folder
                               ("edit packages/web/src/checkout/x.js", [])):
            self.assertEqual(sorted(self.by_text(shop, text)), expected, text)

    def test_text_with_the_project_folder_in_front(self):
        shop = self.shop_with(("checkout", self.CHECKOUT))
        self.assertEqual(self.by_text(shop, "cat '%s/src/checkout/cart.js'" % shop.dir), ["checkout"])
        self.assertEqual(self.by_text(shop, "cat /elsewhere/src/checkout/cart.js"), [])

    def test_text_relative_to_a_working_folder(self):
        shop = self.shop_with(("checkout", self.CHECKOUT))
        found = recall.rules_for_text(shop.dir, "sed -i s/a/b/ checkout/cart.js", base=str(shop.dir / "src"))
        self.assertEqual(self.ids(found), ["checkout"])
        self.assertEqual(self.by_text(shop, "sed -i s/a/b/ checkout/cart.js"), [])

    def test_a_symlink_inside_a_scope(self):
        shop = self.shop_with(("checkout", self.CHECKOUT))
        (shop.dir / "shared").mkdir()
        (shop.dir / "shared/config.js").write_text("x\n")
        (shop.dir / "src/checkout/config.js").symlink_to(shop.dir / "shared/config.js")
        self.assertEqual(self.by_paths(shop, [str(shop.dir / "src/checkout/config.js")]), ["checkout"])
        self.assertEqual(self.by_text(shop, "cat src/checkout/config.js"), ["checkout"])

    def test_a_scope_folder_that_is_a_symlink(self):
        shop = self.shop_with(("legacy", "\n  - src/legacy/"))
        (shop.dir / "vendor/legacy").mkdir(parents=True)
        (shop.dir / "src/legacy").symlink_to(shop.dir / "vendor/legacy")
        self.assertEqual(self.by_paths(shop, [str(shop.dir / "src/legacy/a.js")]), ["legacy"])
        self.assertEqual(self.by_paths(shop, ["src/legacy"]), ["legacy"])

    def test_handover_text(self):
        shop = self.shop_with(("checkout", self.CHECKOUT))
        rules = recall.rules_for_paths(shop.dir, ["src/checkout/cart.js"])
        heading = "Project rules for where you are working:"
        text = recall.handover_text(rules, heading)
        self.assertTrue(text.startswith(heading))
        for fact in ("Instruction of checkout.", "Reason of checkout.", "src/checkout/"):
            self.assertIn(fact, text)
        self.assertEqual(recall.handover_text([], heading), "")

    def test_a_long_handover_stays_under_the_cap(self):
        shop = Shop(self)
        for number in range(150):
            name = "rule-%03d" % number
            shop.keep(name, rule(name, scope=self.CHECKOUT, instruction="Instruction %s " % name + "y" * 60,
                                 reason="REASON " + "x" * 300))
        rules = recall.rules_for_paths(shop.dir, ["src/checkout/cart.js"])
        self.assertEqual(len(rules), 150)
        heading = "Project rules for where you are working:"
        text = recall.handover_text(rules, heading)
        self.assertLessEqual(len(text), recall.CAP)
        self.assertTrue(text.startswith(heading))
        self.assertNotIn("REASON", text)
        self.assertIn("Instruction rule-000", text)
        self.assertIn("more rules for this place not shown here; read the records in .project-memory/rules/ whose "
                      "scope covers this place.", text)

    def test_a_handover_names_the_records_left_out_when_they_fit(self):
        shop = Shop(self)
        for number in range(12):
            name = "rule-%02d" % number
            shop.keep(name, rule(name, scope=self.CHECKOUT, instruction="Instruction %s " % name + "y" * 1000))
        text = recall.handover_text(recall.rules_for_paths(shop.dir, ["src/checkout/cart.js"]), "Heading:")
        self.assertLessEqual(len(text), recall.CAP)
        self.assertIn("more rules for this place not shown here; read these records in .project-memory/rules/: ", text)
        self.assertIn("rule-11.yaml", text)
        self.assertNotIn("rule-00.yaml", text)

    def test_a_handover_first_drops_only_the_reasons(self):
        shop = Shop(self)
        for number in range(30):
            name = "rule-%02d" % number
            shop.keep(name, rule(name, scope=self.CHECKOUT, instruction="Instruction %s." % name,
                                 reason="REASON " + "x" * 300))
        text = recall.handover_text(recall.rules_for_paths(shop.dir, ["src/checkout/cart.js"]), "Heading:")
        self.assertLessEqual(len(text), recall.CAP)
        self.assertNotIn("REASON", text)
        self.assertNotIn("more rules", text)
        self.assertIn("Dana Tester", text)
        for number in range(30):
            self.assertIn("Instruction rule-%02d." % number, text)

    def test_paths_and_text_on_the_command_line(self):
        shop = self.shop_with(("checkout", self.CHECKOUT))
        run = lambda *args, **kw: subprocess.run([sys.executable, str(SCRIPT)] + list(args), env=shop.env,  # noqa: E731
                                                 capture_output=True, text=True, **kw)
        done = run("paths", str(shop.dir), "src/checkout/cart.js")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Project rules for where you are working:", done.stdout)
        self.assertIn("Instruction of checkout.", done.stdout)
        done = run("text", str(shop.dir), input="rename addToCart in src/checkout/cart.js")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Project rules for paths this request names:", done.stdout)
        self.assertIn("Instruction of checkout.", done.stdout)
        for done in (run("paths", str(shop.dir), "src/ui/link.js"), run("text", str(shop.dir), input="fix the page")):
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(done.stdout, "")


class SpeedTest(unittest.TestCase):
    """The tool and prompt hooks run this before every call: a call outside every scope must not walk the project."""

    def setUp(self):
        self.shop = Shop(self)
        for rule_id, scope in (("sql", "\n  - '**/*.sql'"), ("tests", "\n  - src/**/*.test.js"),
                               ("migrations", "\n  - '**/migrations/**'"), ("checkout", "\n  - src/checkout/")):
            self.shop.keep(rule_id, rule(rule_id, scope=scope))
        for path in ("db/migrations/a.sql", "src/ui/b.test.js", "src/ui/c.test.js"):
            (self.shop.dir / path).parent.mkdir(parents=True, exist_ok=True)
            (self.shop.dir / path).write_text("x\n")
        self.walks, self.taken, self.asked = [], [], []  # glob walks started, files they gave, patterns asked about
        check_rules = sys.modules["check_rules"]
        iglob, real_missing = check_rules.glob.iglob, recall.missing_paths

        def counted_iglob(*args, **kwargs):
            self.walks.append(args[0])
            for found in iglob(*args, **kwargs):
                self.taken.append(found)
                yield found

        def counted_missing(root, paths):
            self.asked.extend(path for path in paths if recall.is_pattern(path))
            return real_missing(root, paths)

        for target, name, value in ((check_rules.glob, "iglob", counted_iglob),
                                    (check_rules.glob, "glob", lambda *a, **k: self.fail("glob.glob walks it all")),
                                    (recall, "missing_paths", counted_missing)):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_a_call_outside_every_scope_never_walks(self):
        self.assertEqual(recall.rules_for_paths(self.shop.dir, [str(self.shop.dir / "src/ui/button.js")]), [])
        self.assertEqual(recall.rules_for_paths(self.shop.dir, ["/etc/hosts"]), [])
        self.assertEqual(recall.rules_for_text(self.shop.dir, "make the button in src/ui/button.js blue"), [])
        self.assertEqual((self.walks, self.asked), ([], []))

    def test_a_pattern_that_matched_a_file_that_exists_needs_no_walk(self):
        found = recall.rules_for_paths(self.shop.dir, ["src/ui/b.test.js"])
        self.assertEqual([r.id for r in found], ["tests"])
        self.assertEqual((self.walks, self.asked), ([], []))

    def test_a_pattern_that_matched_a_new_file_still_asks_whether_its_place_exists(self):
        found = recall.rules_for_paths(self.shop.dir, ["src/ui/new.test.js"])
        self.assertEqual([r.id for r in found], ["tests"])
        self.assertEqual(self.asked, ["src/**/*.test.js"])
        self.assertEqual(len(self.walks), 1)

    def test_session_start_stops_each_walk_at_the_first_match(self):
        recall.start_text(self.shop.dir)
        self.assertEqual(len(self.taken), 3)  # one file for each of the three patterns


class RecallCommandTest(unittest.TestCase):
    def run_recall(self, shop, *args):
        return subprocess.run([sys.executable, str(SCRIPT)] + list(args), env=shop.env, capture_output=True, text=True)

    def test_start_with_check_leaves_a_record_the_sweep_could_not_check_alone(self):
        token = "gh" + "p_" + "x7Qm" * 9  # made up, built from pieces so that no file holds it whole
        shop = Shop(self)
        path = shop.keep("huge", huge_retired(token))
        shop.keep("b", rule("b", instruction="Use pnpm."))
        before = path.read_bytes()
        done = self.run_recall(shop, "start", str(shop.dir), "--check", "--today", "2026-12-05")
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertNotIn(token, done.stdout)
        self.assertNotIn("Retired huge", done.stdout)
        self.assertIn("- %s could not be checked and is not shown" % HUGE, done.stdout)
        self.assertIn("Use pnpm.", under(done.stdout, "Project-wide rules:"))
        self.assertEqual(path.read_bytes(), before)

    def test_start_with_check_retires_before_it_loads(self):
        shop = Shop(self)
        shop.keep("old-freeze", rule("old-freeze", instruction="Freeze everything.",
                                     expiration="type: date\ndate: 2026-11-30"))
        done = self.run_recall(shop, "start", str(shop.dir), "--check", "--today", "2026-12-05")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Since the last session:", done.stdout)
        self.assertIn("old-freeze", done.stdout)
        self.assertNotIn("Project-wide rules:", done.stdout)
        self.assertTrue((shop.retired / "old-freeze.yaml").exists())

    def test_wrong_call_exits_1(self):
        shop = Shop(self)
        self.assertEqual(self.run_recall(shop, "nonsense").returncode, 1)


if __name__ == "__main__":
    unittest.main()
