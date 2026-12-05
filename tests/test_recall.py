#!/usr/bin/env python3
"""Tests for solution/scripts/recall.py, the loader that brings the kept rules back.

Run: python3 tests/test_recall.py

Each test builds the throwaway shop project from make-fixture.sh, keeps records in its
.project-memory/ and reads what the loader would print. No model is involved.
"""
import pathlib
import subprocess
import sys
import unittest

from test_check_rules import ENV, REPO, Shop, freeze

sys.path.insert(0, str(REPO / "solution" / "scripts"))
import recall  # noqa: E402
from check_rules import Outcome  # noqa: E402

SCRIPT = REPO / "solution" / "scripts" / "recall.py"
HEADINGS = ("Project-wide:", "In doubt, still applies:", "Read the record before you start a task like these:",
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

    def test_no_store_prints_only_the_awareness_lines(self):
        text = self.text(Shop(self))
        self.assertTrue(text.startswith("Project memory:"))
        self.assertIn(".project-memory/rules/", text)
        for heading in HEADINGS:
            self.assertNotIn(heading, text)

    def test_project_wide_rule_is_printed_in_full(self):
        shop = Shop(self)
        shop.keep("package-manager", rule("package-manager", instruction="Use pnpm.",
                                          reason="npm corrupted the lockfile."))
        block = under(self.text(shop), "Project-wide:")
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
        block = under(text, "Read the record before you start a task like these:")
        self.assertIn("deploying to production", block)
        self.assertIn(".project-memory/rules/deploy-freeze.yaml", block)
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
        block = under(self.text(shop), "Project-wide:")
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
        self.assertTrue(text.startswith("Project memory:"))
        self.assertIn(".project-memory/rules/", text)
        self.assertIn("more rules", text)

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


class RecallCommandTest(unittest.TestCase):
    def run_recall(self, shop, *args):
        return subprocess.run([sys.executable, str(SCRIPT)] + list(args), env=shop.env, capture_output=True, text=True)

    def test_start_with_check_retires_before_it_loads(self):
        shop = Shop(self)
        shop.keep("old-freeze", rule("old-freeze", instruction="Freeze everything.",
                                     expiration="type: date\ndate: 2026-11-30"))
        done = self.run_recall(shop, "start", str(shop.dir), "--check", "--today", "2026-12-05")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Since the last session:", done.stdout)
        self.assertIn("old-freeze", done.stdout)
        self.assertNotIn("Project-wide:", done.stdout)
        self.assertTrue((shop.retired / "old-freeze.yaml").exists())

    def test_wrong_call_exits_1(self):
        shop = Shop(self)
        self.assertEqual(self.run_recall(shop, "nonsense").returncode, 1)


if __name__ == "__main__":
    unittest.main()
