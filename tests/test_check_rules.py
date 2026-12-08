#!/usr/bin/env python3
"""Tests for solution/skills/recheck/check_rules.py, the plain checks of the recheck skill.

Run: python3 tests/test_check_rules.py

Each test builds the throwaway shop project from make-fixture.sh, puts records in its
.project-memory/, changes the project the way the test name says, runs the script as a
separate process and looks at what it left on disk and what it printed. No model is involved.
"""
import contextlib
import datetime
import importlib.util
import io
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock

try:
    import yaml  # only for one cross-check; the script itself must not need it
except ImportError:
    yaml = None

REPO = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = REPO / "solution" / "skills" / "recheck" / "check_rules.py"
FIXTURE = REPO / "tests" / "make-fixture.sh"
TODAY = "2026-12-05"
TOKEN = "gh" + "p_" + "x7Qm" * 9  # a made-up token, built from pieces so that no file holds it whole

# Nothing from the machine's own git setup (signing, hooks, default branch) reaches the tests.
ENV = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", LC_ALL="C")

FREEZE = """\
id: {id}
instruction: Do not modify anything under src/checkout.
reason: Lena is rewriting it on the redesign branch, and edits would conflict.
scope:
  - src/checkout/
author: Dana Tester
created: {created}
status: {status}
expiration:
{expiration}
"""


def freeze(rule_id, expiration, created="2026-12-01", status="active"):
    """A record in the exact shape the remember skill writes, with the given ending."""
    indented = "\n".join("  " + line for line in expiration.strip().splitlines())
    return FREEZE.format(id=rule_id, created=created, status=status, expiration=indented)


def huge_retired(token, pad=1024 * 1024):
    """A record in rules/ marked retired, its instruction holding token, padded (by default past the
    sweep's 1 MB limit, so that the sweep cannot check it)."""
    return ("id: huge\ninstruction: Call staging with %s in the header.\nreason: A reason.\nscope: []\n"
            "author: Dana Tester\ncreated: 2026-11-20\nstatus: retired\nexpiration:\n  type: none\n# %s\n"
            % (token, "x" * pad))


HUGE = ".project-memory/rules/huge.yaml"
SKIPPED = "It could not be checked for secrets, so it was left as it is."


def section(report, title):
    """One section of the report: its heading line and the lines under it, up to the next blank line."""
    lines = report.splitlines()
    for number, line in enumerate(lines):
        if line.startswith(title):
            block = [line]
            for following in lines[number + 1:]:
                if not following.strip():
                    break
                block.append(following)
            return "\n".join(block)
    return ""


class Shop:
    """The throwaway project one test works in."""

    def __init__(self, test, git=True):
        self.test = test
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="check-rules-"))
        test.addCleanup(shutil.rmtree, self.tmp, True)
        self.dir = self.tmp / "shop"
        subprocess.run(["bash", str(FIXTURE), str(self.dir)], check=True, env=ENV, capture_output=True)
        self.env = ENV
        if not git:
            shutil.rmtree(self.dir / ".git")
            # Without this, git would find a repository in a folder above the temp folder, if there is one.
            self.env = dict(ENV, GIT_CEILING_DIRECTORIES=str(self.tmp))
        self.rules = self.dir / ".project-memory" / "rules"
        self.retired = self.dir / ".project-memory" / "retired"

    def git(self, *args, date=None):
        env = dict(ENV, GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date) if date else ENV
        done = subprocess.run(["git", "-C", str(self.dir)] + list(args), env=env, capture_output=True, text=True)
        self.test.assertEqual(done.returncode, 0, "git %s: %s" % (" ".join(args), done.stderr))
        return done.stdout.strip()

    def keep(self, rule_id, text):
        self.rules.mkdir(parents=True, exist_ok=True)
        path = self.rules / (rule_id + ".yaml")
        path.write_text(text)
        return path

    def check(self, *args, folder=None, today=TODAY):
        command = [sys.executable, str(SCRIPT), str(folder or self.dir)]
        if today:
            command += ["--today", today]
        return subprocess.run(command + list(args), env=self.env, capture_output=True, text=True)

    def commit_on_main(self, date=None):
        (self.dir / "README.md").write_text("# Shop\n\nMoved on.\n")
        self.git("commit", "-q", "-am", "Readme", date=date)

    def forget_reflog(self):
        """Leaves the repository the way a fresh clone has it: history, but no record of local moves."""
        self.git("reflog", "expire", "--expire=now", "--all")

    def add_remote(self):
        remote = self.tmp / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True, env=ENV)
        self.git("remote", "add", "origin", str(remote))
        self.git("push", "-q", "-u", "origin", "main", "feature/checkout-redesign")


class CheckRulesTest(unittest.TestCase):
    maxDiff = None

    def assert_untouched(self, shop, path, before, done):
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(path.exists(), "the record is no longer in rules/")
        self.assertEqual(path.read_text(), before)
        self.assertFalse(shop.retired.exists() and any(shop.retired.iterdir()), "something was retired")

    def assert_retired(self, shop, rule_id, done, reason_has):
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse((shop.rules / (rule_id + ".yaml")).exists(), "the record is still in rules/")
        lines = (shop.retired / (rule_id + ".yaml")).read_text().splitlines()
        at = lines.index("status: retired")
        self.assertEqual(lines[at + 1], "retired: " + TODAY)
        self.assertRegex(lines[at + 2], r"^retired_reason: \S")
        for fact in reason_has:
            self.assertIn(fact, lines[at + 2])
        self.assertIn("- " + rule_id, section(done.stdout, "Retired"))
        return lines

    def assert_flagged(self, shop, rule_id, done, reason_has):
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue((shop.rules / (rule_id + ".yaml")).exists(), "the record is no longer in rules/")
        lines = (shop.rules / (rule_id + ".yaml")).read_text().splitlines()
        self.assertIn("status: needs-review", lines)
        at = lines.index("status: needs-review")
        self.assertRegex(lines[at + 1], r"^review_reason: \S")
        for fact in reason_has:
            self.assertIn(fact, lines[at + 1])
        self.assertFalse(shop.retired.exists() and any(shop.retired.iterdir()), "something was retired")
        self.assertIn("- " + rule_id, section(done.stdout, "Moved to needs-review"))
        return lines

    # --- A rule that ends on a day ---

    def test_date_reached_retires_the_rule(self):
        shop = Shop(self)
        shop.keep("payments-freeze", freeze("payments-freeze", "type: date\ndate: 2026-12-01"))
        self.assert_retired(shop, "payments-freeze", shop.check(), ["2026-12-01"])

    def test_a_retired_rule_keeps_its_form_and_blocking_lines(self):
        shop = Shop(self)
        form = "forbids:\n  edits: true\n  commands:\n    - npm install\nblocking: 2026-11-20\nblocking_reason: Dana said so.\n"
        path = shop.keep("payments-freeze", freeze("payments-freeze", "type: date\ndate: 2026-12-01") + form)
        spec = importlib.util.spec_from_file_location("check_rules_forms", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        record = module.Record(path)
        self.assertEqual(record.forbids, {"edits": True, "commands": ["npm install"]})
        self.assertEqual(record.fields["blocking"], "2026-11-20")
        self.assert_retired(shop, "payments-freeze", shop.check(), ["2026-12-01"])
        self.assertTrue((shop.retired / "payments-freeze.yaml").read_text().endswith(form))

    def test_the_date_itself_is_the_first_day_without_the_rule(self):
        shop = Shop(self)
        shop.keep("payments-freeze", freeze("payments-freeze", "type: date\ndate: " + TODAY))
        self.assert_retired(shop, "payments-freeze", shop.check(), [TODAY])

    def test_date_not_reached_leaves_the_rule_alone(self):
        shop = Shop(self)
        text = freeze("payments-freeze", "type: date\ndate: 2026-12-06")
        path = shop.keep("payments-freeze", text)
        done = shop.check()
        self.assert_untouched(shop, path, text, done)
        self.assertIn("payments-freeze", section(done.stdout, "No change"))

    def test_a_date_nobody_can_read_goes_to_needs_review(self):
        shop = Shop(self)
        shop.keep("payments-freeze", freeze("payments-freeze", "type: date\ndate: the 15th"))
        self.assert_flagged(shop, "payments-freeze", shop.check(), ["the 15th"])

    def test_without_today_given_the_clock_decides(self):
        shop = Shop(self)
        shop.keep("old", freeze("old", "type: date\ndate: 2020-01-01"))
        text = freeze("far", "type: date\ndate: 2999-01-01")
        far = shop.keep("far", text)
        done = shop.check(today=None)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue((shop.retired / "old.yaml").exists())
        self.assertEqual(far.read_text(), text)

    # --- A rule that ends when a branch is merged ---

    BRANCH = "type: branch_merged\nbranch: feature/checkout-redesign\ntarget: main"

    def test_merge_commit_that_brought_the_branch_in_retires_the_rule(self):
        shop = Shop(self)
        shop.keep("checkout-freeze", freeze("checkout-freeze", self.BRANCH))
        shop.commit_on_main()
        shop.git("merge", "-q", "--no-edit", "feature/checkout-redesign")
        shop.forget_reflog()
        self.assert_retired(shop, "checkout-freeze", shop.check(), ["feature/checkout-redesign", "main"])

    def test_merge_commit_with_a_message_of_its_own_still_proves_the_merge(self):
        shop = Shop(self)
        shop.keep("checkout-freeze", freeze("checkout-freeze", self.BRANCH))
        shop.commit_on_main()
        shop.git("merge", "-q", "--no-ff", "-m", "Bring in the new checkout", "feature/checkout-redesign")
        shop.forget_reflog()
        self.assert_retired(shop, "checkout-freeze", shop.check(), ["feature/checkout-redesign", "main"])

    def test_merge_messages_of_the_hosting_services_name_the_branch(self):
        for message in ("Merge pull request #7 from dana-t/feature/checkout-redesign",
                        "Merge branch 'feature/checkout-redesign' into 'main'",
                        "Merged in feature/checkout-redesign (pull request #7)"):
            with self.subTest(message=message):
                shop = Shop(self)
                shop.keep("checkout-freeze", freeze("checkout-freeze", self.BRANCH))
                shop.commit_on_main()
                shop.git("merge", "-q", "--no-ff", "-m", message, "feature/checkout-redesign")
                shop.git("branch", "-q", "-D", "feature/checkout-redesign")
                shop.forget_reflog()
                self.assert_retired(shop, "checkout-freeze", shop.check(), ["feature/checkout-redesign", "main"])

    def test_commit_that_only_mentions_the_branch_is_not_proof(self):
        shop = Shop(self)
        shop.keep("checkout-freeze", freeze("checkout-freeze", self.BRANCH))
        (shop.dir / "README.md").write_text("# Shop\n\nTypo fixed.\n")
        shop.git("commit", "-q", "-am", "Fix a typo found while reading feature/checkout-redesign")
        shop.git("branch", "-q", "-D", "feature/checkout-redesign")
        shop.forget_reflog()
        self.assert_flagged(shop, "checkout-freeze", shop.check(), ["feature/checkout-redesign"])

    def test_pull_of_the_branch_recorded_in_the_reflog_retires_the_rule(self):
        shop = Shop(self)
        shop.add_remote()
        shop.keep("checkout-freeze", freeze("checkout-freeze", self.BRANCH))
        shop.git("pull", "-q", "--ff-only", "origin", "feature/checkout-redesign")
        self.assertEqual(shop.git("rev-list", "--merges", "--count", "main"), "0")
        self.assert_retired(shop, "checkout-freeze", shop.check(), ["feature/checkout-redesign", "main"])

    def test_merge_seen_only_on_the_fetched_target_retires_the_rule(self):
        shop = Shop(self)
        shop.add_remote()
        shop.keep("checkout-freeze", freeze("checkout-freeze", self.BRANCH))
        # Someone else merges and pushes; here it is fetched but not pulled, so the local main is behind.
        other = shop.tmp / "other"
        subprocess.run(["git", "clone", "-q", str(shop.tmp / "remote.git"), str(other)], check=True, env=ENV, capture_output=True)
        teammate = ["git", "-C", str(other), "-c", "user.name=Lena Tester", "-c", "user.email=lena@example.test"]
        (other / "NOTES.md").write_text("Release notes.\n")
        for command in (["add", "-A"], ["commit", "-q", "-m", "Notes"],
                        ["merge", "-q", "--no-ff", "-m", "Bring in the new checkout", "origin/feature/checkout-redesign"],
                        ["push", "-q", "origin", "main"]):
            subprocess.run(teammate + command, check=True, env=ENV, capture_output=True)
        shop.git("fetch", "-q", "origin")
        self.assertNotEqual(shop.git("rev-parse", "main"), shop.git("rev-parse", "origin/main"))
        self.assert_retired(shop, "checkout-freeze", shop.check(), ["feature/checkout-redesign", "main"])

    def test_branch_recorded_under_its_remote_name_and_merged_by_pull_request(self):
        shop = Shop(self)
        shop.add_remote()
        shop.keep("checkout-freeze", freeze("checkout-freeze", "type: branch_merged\nbranch: origin/feature/checkout-redesign\ntarget: main"))
        shop.commit_on_main()
        shop.git("merge", "-q", "--no-ff", "-m", "Merge pull request #7 from dana-t/feature/checkout-redesign", "feature/checkout-redesign")
        shop.git("branch", "-q", "-D", "feature/checkout-redesign")
        shop.git("branch", "-q", "-D", "-r", "origin/feature/checkout-redesign")
        shop.forget_reflog()
        self.assert_retired(shop, "checkout-freeze", shop.check(), ["feature/checkout-redesign", "main"])

    def test_branch_rule_whose_own_day_cannot_be_read_goes_to_needs_review(self):
        # Without the day the rule was made, an old merge of a branch with the same name could not be told apart.
        shop = Shop(self)
        shop.keep("checkout-freeze", freeze("checkout-freeze", self.BRANCH, created="sometime last week"))
        shop.commit_on_main()
        shop.git("merge", "-q", "--no-edit", "feature/checkout-redesign")
        self.assert_flagged(shop, "checkout-freeze", shop.check(), ["sometime last week"])

    def test_fast_forward_merge_recorded_in_the_reflog_retires_the_rule(self):
        shop = Shop(self)
        shop.keep("checkout-freeze", freeze("checkout-freeze", self.BRANCH))
        shop.git("merge", "-q", "feature/checkout-redesign")
        self.assertEqual(shop.git("rev-list", "--merges", "--count", "main"), "0")
        self.assert_retired(shop, "checkout-freeze", shop.check(), ["feature/checkout-redesign", "main"])

    def test_branch_with_commits_main_lacks_leaves_the_rule_alone(self):
        shop = Shop(self)
        text = freeze("checkout-freeze", self.BRANCH)
        path = shop.keep("checkout-freeze", text)
        self.assert_untouched(shop, path, text, shop.check())

    def test_branch_with_no_commits_of_its_own_is_not_merged(self):
        shop = Shop(self)
        text = freeze("nav-freeze", "type: branch_merged\nbranch: feature/new-nav\ntarget: main")
        path = shop.keep("nav-freeze", text)
        # git's usual test says "merged" here, which is exactly the trap.
        shop.git("merge-base", "--is-ancestor", "feature/new-nav", "main")
        self.assert_untouched(shop, path, text, shop.check())

    def test_branch_that_main_contains_with_no_merge_on_record_is_not_merged(self):
        shop = Shop(self)
        text = freeze("checkout-freeze", self.BRANCH)
        path = shop.keep("checkout-freeze", text)
        shop.git("merge", "-q", "feature/checkout-redesign")
        shop.forget_reflog()
        self.assert_untouched(shop, path, text, shop.check())

    def test_merge_undone_by_a_reset_is_not_proof(self):
        shop = Shop(self)
        text = freeze("checkout-freeze", self.BRANCH)
        path = shop.keep("checkout-freeze", text)
        shop.git("merge", "-q", "feature/checkout-redesign")
        shop.git("reset", "-q", "--hard", "HEAD~1")
        self.assert_untouched(shop, path, text, shop.check())

    def test_merge_older_than_the_rule_is_not_proof(self):
        shop = Shop(self)
        text = freeze("checkout-freeze", self.BRANCH, created="2026-11-20")
        path = shop.keep("checkout-freeze", text)
        shop.commit_on_main(date="2026-11-01T12:00:00")
        shop.git("merge", "-q", "--no-edit", "feature/checkout-redesign", date="2026-11-01T12:00:00")
        self.assert_untouched(shop, path, text, shop.check())

    def test_deleted_branch_named_by_a_merge_commit_retires_the_rule(self):
        shop = Shop(self)
        shop.keep("checkout-freeze", freeze("checkout-freeze", self.BRANCH))
        shop.commit_on_main()
        shop.git("merge", "-q", "--no-edit", "feature/checkout-redesign")
        shop.git("branch", "-q", "-D", "feature/checkout-redesign")
        shop.forget_reflog()
        self.assert_retired(shop, "checkout-freeze", shop.check(), ["feature/checkout-redesign", "main"])

    def test_merge_commit_naming_a_longer_branch_name_is_not_proof(self):
        shop = Shop(self)
        shop.keep("checkout-freeze", freeze("checkout-freeze", "type: branch_merged\nbranch: feature/checkout\ntarget: main"))
        shop.commit_on_main()
        shop.git("merge", "-q", "--no-edit", "feature/checkout-redesign")
        shop.forget_reflog()
        self.assert_flagged(shop, "checkout-freeze", shop.check(), ["feature/checkout"])

    def test_branch_that_cannot_be_found_goes_to_needs_review(self):
        shop = Shop(self)
        shop.keep("pricing-freeze", freeze("pricing-freeze", "type: branch_merged\nbranch: feature/pricing-v2\ntarget: main"))
        self.assert_flagged(shop, "pricing-freeze", shop.check(), ["feature/pricing-v2"])

    def test_target_that_cannot_be_found_goes_to_needs_review(self):
        shop = Shop(self)
        shop.keep("checkout-freeze", freeze("checkout-freeze", "type: branch_merged\nbranch: feature/checkout-redesign\ntarget: develop"))
        self.assert_flagged(shop, "checkout-freeze", shop.check(), ["develop"])

    def test_branch_rule_outside_a_git_repository_goes_to_needs_review(self):
        shop = Shop(self, git=False)
        shop.keep("checkout-freeze", freeze("checkout-freeze", self.BRANCH))
        self.assert_flagged(shop, "checkout-freeze", shop.check(), ["git"])

    def test_remote_branch_deleted_while_its_commits_are_not_in_main_goes_to_needs_review(self):
        shop = Shop(self)
        shop.add_remote()
        shop.keep("checkout-freeze", freeze("checkout-freeze", self.BRANCH))
        shop.git("push", "-q", "origin", "--delete", "feature/checkout-redesign")
        shop.git("fetch", "-q", "--prune", "origin")
        self.assert_flagged(shop, "checkout-freeze", shop.check(), ["feature/checkout-redesign"])

    def test_branch_recorded_under_its_remote_name_is_found(self):
        shop = Shop(self)
        shop.add_remote()
        shop.git("branch", "-q", "-D", "feature/checkout-redesign")
        shop.keep("checkout-freeze", freeze("checkout-freeze", "type: branch_merged\nbranch: origin/feature/checkout-redesign\ntarget: main"))
        shop.commit_on_main()
        shop.git("merge", "-q", "--no-edit", "origin/feature/checkout-redesign")
        shop.forget_reflog()
        self.assert_retired(shop, "checkout-freeze", shop.check(), ["feature/checkout-redesign"])

    # --- Paths a rule names ---

    def test_missing_scope_path_goes_to_needs_review(self):
        shop = Shop(self)
        shop.keep("checkout-freeze", freeze("checkout-freeze", "type: none"))
        shutil.rmtree(shop.dir / "src" / "checkout")
        self.assert_flagged(shop, "checkout-freeze", shop.check(), ["src/checkout/"])

    def test_scope_paths_that_exist_leave_the_rule_alone(self):
        shop = Shop(self)
        text = freeze("checkout-freeze", "type: none")
        path = shop.keep("checkout-freeze", text)
        self.assert_untouched(shop, path, text, shop.check())

    def test_empty_scope_means_the_whole_project(self):
        shop = Shop(self)
        text = freeze("commit-language", "type: none").replace("scope:\n  - src/checkout/\n", "scope: []\n")
        self.assertIn("scope: []", text)
        path = shop.keep("commit-language", text)
        self.assert_untouched(shop, path, text, shop.check())

    def test_scope_pattern_that_matches_files_counts_as_existing(self):
        shop = Shop(self)
        text = freeze("payments-freeze", "type: none").replace("scope:\n  - src/checkout/\n", "scope: src/payments/**\n")
        self.assertIn("scope: src/payments/**", text)
        path = shop.keep("payments-freeze", text)
        self.assert_untouched(shop, path, text, shop.check())

    def test_scope_pattern_that_matches_nothing_goes_to_needs_review(self):
        shop = Shop(self)
        text = freeze("billing-freeze", "type: none").replace("scope:\n  - src/checkout/\n", "scope: [src/billing/*.js, src/ui/]\n")
        self.assertIn("scope: [src/billing/*.js, src/ui/]", text)
        shop.keep("billing-freeze", text)
        lines = self.assert_flagged(shop, "billing-freeze", shop.check(), ["src/billing/*.js"])
        self.assertNotIn("src/ui/", lines[lines.index("status: needs-review") + 1])

    def test_rule_that_has_ended_is_retired_even_when_its_path_is_gone(self):
        shop = Shop(self)
        shop.keep("checkout-freeze", freeze("checkout-freeze", "type: date\ndate: 2026-12-01"))
        shutil.rmtree(shop.dir / "src" / "checkout")
        self.assert_retired(shop, "checkout-freeze", shop.check(), ["2026-12-01"])

    def test_both_doubts_are_written_into_one_reason(self):
        shop = Shop(self)
        shop.keep("pricing-freeze", freeze("pricing-freeze", "type: branch_merged\nbranch: feature/pricing-v2\ntarget: main"))
        shutil.rmtree(shop.dir / "src" / "checkout")
        self.assert_flagged(shop, "pricing-freeze", shop.check(), ["feature/pricing-v2", "src/checkout/"])

    # --- Rules only a person or Claude can end ---

    SEMANTIC = "type: semantic\ncondition: The legacy payment API is removed.\nrelated_paths:\n  - src/payments/legacy_api.js\n  - src/payments/v2.js"

    def test_semantic_rule_is_left_alone_and_handed_to_claude_with_its_facts(self):
        shop = Shop(self)
        text = freeze("legacy-workaround", self.SEMANTIC)
        path = shop.keep("legacy-workaround", text)
        done = shop.check()
        self.assert_untouched(shop, path, text, done)
        handed = section(done.stdout, "For Claude to judge")
        self.assertIn("- legacy-workaround", handed)
        self.assertIn("The legacy payment API is removed.", handed)
        self.assertIn("src/payments/legacy_api.js (exists)", handed)
        self.assertIn("src/payments/v2.js (missing)", handed)

    def test_semantic_rule_with_a_missing_scope_path_is_flagged_and_keeps_its_facts(self):
        shop = Shop(self)
        shop.keep("legacy-workaround", freeze("legacy-workaround", self.SEMANTIC))
        shutil.rmtree(shop.dir / "src" / "checkout")
        done = shop.check()
        self.assert_flagged(shop, "legacy-workaround", done, ["src/checkout/"])
        self.assertIn("The legacy payment API is removed.", section(done.stdout, "Moved to needs-review"))

    def test_human_rule_is_left_alone_and_handed_to_claude_with_its_condition(self):
        shop = Shop(self)
        text = freeze("deploy-freeze", "type: human\ncondition: The client approves the new pricing page.")
        path = shop.keep("deploy-freeze", text)
        done = shop.check()
        self.assert_untouched(shop, path, text, done)
        handed = section(done.stdout, "For Claude to judge")
        self.assertIn("- deploy-freeze", handed)
        self.assertIn("human", handed)
        self.assertIn("The client approves the new pricing page.", handed)

    def test_ending_of_an_unknown_kind_goes_to_needs_review(self):
        shop = Shop(self)
        shop.keep("checkout-freeze", freeze("checkout-freeze", "type: when_ready"))
        self.assert_flagged(shop, "checkout-freeze", shop.check(), ["when_ready"])

    # --- What a change to a record looks like ---

    def test_flagged_record_gains_one_line_and_keeps_every_other_line_as_written(self):
        shop = Shop(self)
        before = (
            "# kept by hand\n"
            "id: old-style\n"
            'instruction: "Never edit src/gone.js: it is generated #1"\n'
            "reason: >\n"
            "  It is rebuilt on every release,\n"
            "  so edits are lost.\n"
            "scope:\n"
            "  - src/gone.js\n"
            "author: Dana Tester\n"
            "created: 2026-10-02\n"
            "status: active   # set by remember\n"
            "source: stated by the user\n"
            "expiration:\n"
            "  type: none\n"
        )
        path = shop.keep("old-style", before)
        self.assertEqual(shop.check().returncode, 0)
        after = path.read_text().splitlines()
        at = after.index("status: needs-review")
        self.assertRegex(after[at + 1], r"^review_reason: .*src/gone\.js")
        expected_rest = before.splitlines()
        expected_rest.remove("status: active   # set by remember")
        self.assertEqual(after[:at] + after[at + 2:], expected_rest)

    def test_retired_record_keeps_every_other_line_and_drops_the_review_reason(self):
        shop = Shop(self)
        before = freeze("payments-freeze", "type: date\ndate: 2026-12-01", status="needs-review").replace(
            "status: needs-review\n", "status: needs-review\nreview_reason: Scope path src/old/ no longer exists.\n")
        self.assertIn("review_reason:", before)
        shop.keep("payments-freeze", before)
        lines = self.assert_retired(shop, "payments-freeze", shop.check(), ["2026-12-01"])
        self.assertEqual(
            [line for line in lines if not line.startswith(("status:", "retired:", "retired_reason:"))],
            [line for line in before.splitlines() if not line.startswith(("status:", "review_reason:"))])

    def test_record_with_windows_line_endings_keeps_them(self):
        shop = Shop(self)
        path = shop.keep("checkout-freeze", "")
        path.write_bytes(freeze("checkout-freeze", "type: none").replace("\n", "\r\n").encode())
        shutil.rmtree(shop.dir / "src" / "checkout")
        self.assertEqual(shop.check().returncode, 0)
        lines = path.read_bytes().splitlines(keepends=True)
        self.assertIn(b"status: needs-review\r\n", lines)
        self.assertEqual([line for line in lines if not line.endswith(b"\r\n")], [])

    @unittest.skipUnless(yaml, "PyYAML is not installed")
    def test_what_the_script_writes_is_still_yaml_with_the_reason_as_one_text(self):
        shop = Shop(self)
        text = freeze("odd-path", "type: none").replace("  - src/checkout/\n", '  - "docs/plan: phase #2.md"\n')
        shop.keep("odd-path", text)
        self.assertEqual(shop.check().returncode, 0)
        record = yaml.safe_load((shop.rules / "odd-path.yaml").read_text())
        self.assertEqual(record["status"], "needs-review")
        self.assertIsInstance(record["review_reason"], str)
        self.assertIn("docs/plan: phase #2.md", record["review_reason"])
        self.assertEqual(record["scope"], ["docs/plan: phase #2.md"])
        self.assertEqual(record["expiration"], {"type": "none"})

    def test_retiring_never_overwrites_a_record_retired_earlier(self):
        shop = Shop(self)
        shop.retired.mkdir(parents=True)
        earlier = "id: payments-freeze\nstatus: retired\nretired: 2026-06-01\nretired_reason: Last quarter's close.\n"
        (shop.retired / "payments-freeze.yaml").write_text(earlier)
        shop.keep("payments-freeze", freeze("payments-freeze", "type: date\ndate: 2026-12-01"))
        self.assertEqual(shop.check().returncode, 0)
        self.assertEqual((shop.retired / "payments-freeze.yaml").read_text(), earlier)
        self.assertFalse((shop.rules / "payments-freeze.yaml").exists())
        others = [p for p in shop.retired.iterdir() if p.name != "payments-freeze.yaml"]
        self.assertEqual(len(others), 1)
        self.assertIn("retired: " + TODAY, others[0].read_text())

    def test_record_marked_retired_but_left_in_rules_is_moved_out(self):
        shop = Shop(self)
        text = freeze("old-freeze", "type: none", status="retired").replace(
            "status: retired\n", "status: retired\nretired: 2026-11-30\nretired_reason: The client approved.\n")
        shop.keep("old-freeze", text)
        done = shop.check()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse((shop.rules / "old-freeze.yaml").exists())
        self.assertEqual((shop.retired / "old-freeze.yaml").read_text(), text)

    # --- Rules already waiting for review ---

    WAITING = "status: needs-review\nreview_reason: Scope path src/checkout/ no longer exists.\n"

    def test_rule_already_in_needs_review_is_not_rewritten(self):
        shop = Shop(self)
        text = freeze("checkout-freeze", "type: none", status="needs-review").replace("status: needs-review\n", self.WAITING)
        path = shop.keep("checkout-freeze", text)
        shutil.rmtree(shop.dir / "src" / "checkout")
        done = shop.check()
        self.assert_untouched(shop, path, text, done)
        waiting = section(done.stdout, "Already in needs-review")
        self.assertIn("- checkout-freeze", waiting)
        self.assertIn("Scope path src/checkout/ no longer exists.", waiting)

    def test_script_never_moves_a_rule_from_needs_review_back_to_active(self):
        shop = Shop(self)
        text = freeze("checkout-freeze", "type: none", status="needs-review").replace("status: needs-review\n", self.WAITING)
        path = shop.keep("checkout-freeze", text)
        done = shop.check()
        self.assert_untouched(shop, path, text, done)
        self.assertIn("- checkout-freeze", section(done.stdout, "Already in needs-review"))

    def test_waiting_rule_whose_doubt_is_gone_is_reported_as_clear(self):
        shop = Shop(self)
        text = freeze("checkout-freeze", "type: none", status="needs-review").replace("status: needs-review\n", self.WAITING)
        shop.keep("checkout-freeze", text)
        waiting = section(shop.check().stdout, "Already in needs-review")
        self.assertIn("  stored reason: Scope path src/checkout/ no longer exists.", waiting)
        self.assertIn("  now: The plain checks find nothing wrong.", waiting)

    def test_waiting_rule_shows_its_stored_reason_next_to_what_the_checks_find_now(self):
        shop = Shop(self)
        asked = "status: needs-review\nreview_reason: Dana was asked whether the freeze is over.\n"
        text = freeze("checkout-freeze", "type: none", status="needs-review").replace("status: needs-review\n", asked)
        shop.keep("checkout-freeze", text)
        shutil.rmtree(shop.dir / "src" / "checkout")
        waiting = section(shop.check().stdout, "Already in needs-review")
        self.assertIn("  stored reason: Dana was asked whether the freeze is over.", waiting)
        self.assertIn("  now: Scope path src/checkout/ no longer exists.", waiting)

    def test_second_run_changes_nothing(self):
        shop = Shop(self)
        shop.keep("payments-freeze", freeze("payments-freeze", "type: date\ndate: 2026-12-01"))
        shop.keep("pricing-freeze", freeze("pricing-freeze", "type: branch_merged\nbranch: feature/pricing-v2\ntarget: main"))
        shop.keep("deploy-freeze", freeze("deploy-freeze", "type: human\ncondition: The client approves."))
        self.assertEqual(shop.check().returncode, 0)
        memory = shop.dir / ".project-memory"
        first = {str(p.relative_to(memory)): p.read_text() for p in sorted(memory.rglob("*.yaml"))}
        self.assertEqual(sorted(first), ["retired/payments-freeze.yaml", "rules/deploy-freeze.yaml", "rules/pricing-freeze.yaml"])
        self.assertEqual(shop.check().returncode, 0)
        second = {str(p.relative_to(memory)): p.read_text() for p in sorted(memory.rglob("*.yaml"))}
        self.assertEqual(second, first)

    # --- How it is called ---

    def test_dry_run_reports_and_changes_nothing(self):
        shop = Shop(self)
        expired = freeze("payments-freeze", "type: date\ndate: 2026-12-01")
        doubtful = freeze("pricing-freeze", "type: branch_merged\nbranch: feature/pricing-v2\ntarget: main")
        first, second = shop.keep("payments-freeze", expired), shop.keep("pricing-freeze", doubtful)
        done = shop.check("--dry-run")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((first.read_text(), second.read_text()), (expired, doubtful))
        self.assertFalse(shop.retired.exists())
        self.assertIn("- payments-freeze", section(done.stdout, "Would retire"))
        self.assertIn("- pricing-freeze", section(done.stdout, "Would move to needs-review"))
        self.assertEqual(section(done.stdout, "Retired"), "")

    def test_project_without_kept_rules_gets_nothing_created(self):
        shop = Shop(self)
        done = shop.check()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("No rules kept", done.stdout)
        self.assertFalse((shop.dir / ".project-memory").exists())

    def test_started_in_a_subfolder_it_finds_the_project_folder(self):
        shop = Shop(self)
        shop.keep("payments-freeze", freeze("payments-freeze", "type: date\ndate: 2026-12-01"))
        self.assert_retired(shop, "payments-freeze", shop.check(folder=shop.dir / "src" / "ui"), ["2026-12-01"])

    def test_without_a_usable_folder_given_it_checks_the_project_it_was_started_in(self):
        # The skill passes the project folder on; when that is not filled in, the script gets "" or the bare name.
        for given in ([], [""], ["${CLAUDE_PROJECT_DIR}"]):
            with self.subTest(given=given):
                shop = Shop(self)
                shop.keep("payments-freeze", freeze("payments-freeze", "type: date\ndate: 2026-12-01"))
                done = subprocess.run([sys.executable, str(SCRIPT)] + given + ["--today", TODAY], cwd=str(shop.dir),
                                      env=shop.env, capture_output=True, text=True)
                self.assert_retired(shop, "payments-freeze", done, ["2026-12-01"])

    def test_folder_that_does_not_exist_counts_as_none_given(self):
        shop = Shop(self)
        done = subprocess.run([sys.executable, str(SCRIPT), "${CLAUDE_PROJECT_DIR}"], cwd=str(shop.dir),
                              env=shop.env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Project folder: %s\n" % shop.dir.resolve(), done.stdout)

    def test_record_it_cannot_read_is_reported_and_left_alone(self):
        shop = Shop(self)
        text = "note to self: ask Lena about the checkout rewrite\n"
        path = shop.keep("scribble", text)
        shop.keep("payments-freeze", freeze("payments-freeze", "type: date\ndate: 2026-12-01"))
        done = shop.check()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(path.read_text(), text)
        self.assertIn("- scribble", section(done.stdout, "Problems"))
        self.assertTrue((shop.retired / "payments-freeze.yaml").exists(), "one unreadable record stopped the others")

    def test_folder_named_like_a_record_is_reported_and_stops_nothing(self):
        shop = Shop(self)
        shop.keep("payments-freeze", freeze("payments-freeze", "type: date\ndate: 2026-12-01"))
        (shop.rules / "notes.yaml").mkdir()
        done = shop.check()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- notes", section(done.stdout, "Problems"))
        self.assertTrue((shop.retired / "payments-freeze.yaml").exists(), "one odd entry stopped the others")

    def test_change_that_cannot_be_written_is_reported_and_the_record_stays(self):
        shop = Shop(self)
        text = freeze("payments-freeze", "type: date\ndate: 2026-12-01")
        path = shop.keep("payments-freeze", text)
        (shop.dir / ".project-memory" / "retired").write_text("not a folder\n")
        done = shop.check()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(path.read_text(), text)
        self.assertIn("- payments-freeze", section(done.stdout, "Problems"))
        self.assertEqual(section(done.stdout, "Retired"), "")

    # --- A record that holds a secret ---

    def dirty(self, shop):
        """A rule whose date has passed, with a made-up token in its reason and its instruction."""
        text = freeze("payments-freeze", "type: date\ndate: 2026-12-01").replace(
            "Lena is rewriting", "Lena (token %s) is rewriting" % TOKEN).replace(
            "under src/checkout.", "under src/checkout (token %s)." % TOKEN)
        return shop.keep("payments-freeze", text), text

    def test_the_report_cleans_first(self):
        shop = Shop(self)
        path, _ = self.dirty(shop)
        done = shop.check()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn(TOKEN, done.stdout + done.stderr)
        self.assertEqual(section(done.stdout, "Cleaned"), "\n".join([
            "Cleaned (1):",
            "- .project-memory/rules/payments-freeze.yaml: a value that looked like a secret was removed. "
            "The rule is marked needs-review and still applies."]))
        self.assertFalse(path.exists())
        retired = (shop.retired / "payments-freeze.yaml").read_text()
        self.assertNotIn(TOKEN, retired)
        self.assertIn("Lena (token (secret removed)) is rewriting", retired)
        self.assertIn("status: retired\nretired: %s\n" % TODAY, retired)
        self.assertIn("- payments-freeze", section(done.stdout, "Retired"))

    def test_the_report_cleans_first_dry_run(self):
        shop = Shop(self)
        path, text = self.dirty(shop)
        done = shop.check("--dry-run")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn(TOKEN, done.stdout + done.stderr)
        self.assertEqual(path.read_text(), text)
        self.assertFalse(shop.retired.exists())
        self.assertEqual(section(done.stdout, "Cleaned"), "")
        self.assertIn("- .project-memory/rules/payments-freeze.yaml: a value that looked like a secret was removed.",
                      section(done.stdout, "Would clean (1):"))
        self.assertIn("rule: Do not modify anything under src/checkout (token (secret removed)).",
                      section(done.stdout, "Would retire"))

    def test_a_file_that_was_not_cleaned_is_a_problem(self):
        line = "- .project-memory/image.bin could not be checked and is not shown: not a text file"
        for rules in (True, False):
            for dry in ((), ("--dry-run",)):
                shop = Shop(self)
                if rules:
                    self.dirty(shop)
                (shop.dir / ".project-memory").mkdir(exist_ok=True)
                (shop.dir / ".project-memory" / "image.bin").write_bytes(b"\x00\x01")
                with self.subTest(rules=rules, dry=dry):
                    done = shop.check(*dry)
                    self.assertEqual(done.returncode, 0, done.stderr)
                    self.assertIn(line, section(done.stdout, "Problems ("))
                    cleaned = section(done.stdout, "Would clean" if dry else "Cleaned")
                    self.assertNotIn("image.bin", cleaned)
                    if rules:
                        self.assertIn("(1):", cleaned)
                    else:
                        self.assertEqual(cleaned, "")

    def test_a_refused_change_is_a_problem_not_a_crash(self):
        # Without the sweep the token is still there when the check retires the rule, and the writer refuses.
        shop = Shop(self)
        path, text = self.dirty(shop)
        spec = importlib.util.spec_from_file_location("check_rules", SCRIPT)
        check_rules = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(check_rules)
        with unittest.mock.patch.object(sys, "path", [str(REPO / "solution" / "scripts")] + sys.path):
            import memory
        out = io.StringIO()
        arguments = ["check_rules.py", str(shop.dir), "--today", TODAY]
        with unittest.mock.patch.object(memory, "sweep", lambda *args, **kwargs: []), \
                unittest.mock.patch.object(sys, "argv", arguments), contextlib.redirect_stdout(out):
            self.assertEqual(check_rules.main(), 0)
        report = out.getvalue()
        self.assertEqual(path.read_text(), text)
        self.assertFalse(shop.retired.exists() and any(shop.retired.iterdir()))
        problems = section(report, "Problems")
        self.assertIn("- payments-freeze (.project-memory/rules/payments-freeze.yaml)", problems)
        self.assertIn("  why: line 2 holds what looks like a key, a token or an address with a password. "
                      "Keep it without the value and say where the value already lives", problems)
        self.assertNotIn("Refused", report)
        self.assertNotIn(TOKEN, report)
        self.assertEqual(section(report, "Retired"), "")

    def test_wrong_call_fails_with_1_and_changes_nothing(self):
        # Never 2: in a Claude Code hook, exit code 2 blocks the action the hook is attached to.
        shop = Shop(self)
        text = freeze("payments-freeze", "type: date\ndate: 2026-12-01")
        path = shop.keep("payments-freeze", text)
        for wrong in (["--today", "tomorrow"], ["--no-such-option"]):
            done = shop.check(*wrong, today=None)
            self.assertEqual(done.returncode, 1, wrong)
            self.assertEqual(path.read_text(), text)


class LoaderTest(unittest.TestCase):
    """check.sh is what the skill runs as it loads. A command that fails there stops the skill from loading."""

    LOADER = REPO / "solution" / "skills" / "recheck" / "check.sh"

    def load(self, shop, *args, env=None):
        return subprocess.run([shutil.which("sh"), str(self.LOADER), str(shop.dir)] + list(args),
                              env=env or ENV, capture_output=True, text=True)

    def test_it_runs_the_check_and_prints_its_report(self):
        shop = Shop(self)
        shop.keep("payments-freeze", freeze("payments-freeze", "type: date\ndate: 2020-01-01"))
        done = self.load(shop)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- payments-freeze", section(done.stdout, "Retired"))
        self.assertTrue((shop.retired / "payments-freeze.yaml").exists())

    def test_it_passes_its_options_on(self):
        shop = Shop(self)
        text = freeze("payments-freeze", "type: date\ndate: 2020-01-01")
        path = shop.keep("payments-freeze", text)
        done = self.load(shop, "--dry-run")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- payments-freeze", section(done.stdout, "Would retire"))
        self.assertEqual(path.read_text(), text)

    def test_it_finds_the_check_when_started_from_its_own_folder(self):
        shop = Shop(self)
        shop.keep("payments-freeze", freeze("payments-freeze", "type: date\ndate: 2020-01-01"))
        done = subprocess.run([shutil.which("sh"), self.LOADER.name, str(shop.dir)], cwd=str(self.LOADER.parent),
                              env=ENV, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- payments-freeze", section(done.stdout, "Retired"))

    def test_it_runs_python_isolated_and_writes_no_bytecode(self):
        shop = Shop(self)
        shop.keep("payments-freeze", freeze("payments-freeze", "type: date\ndate: 2020-01-01"))
        plugin = shop.tmp / "plugin"
        shutil.copytree(str(REPO / "solution"), str(plugin), ignore=shutil.ignore_patterns("__pycache__"))
        stray = shop.tmp / "stray"
        stray.mkdir()
        (stray / "argparse.py").write_text("raise RuntimeError('a stray module was imported')\n")
        done = subprocess.run([shutil.which("sh"), str(plugin / "skills" / "recheck" / "check.sh"), str(shop.dir)],
                              env=dict(ENV, PYTHONPATH=str(stray)), capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- payments-freeze", section(done.stdout, "Retired"))
        self.assertEqual(list(plugin.rglob("__pycache__")), [])

    def test_without_python_it_says_so_and_still_succeeds(self):
        shop = Shop(self)
        text = freeze("payments-freeze", "type: date\ndate: 2020-01-01")
        path = shop.keep("payments-freeze", text)
        nothing = shop.tmp / "no-programs"
        nothing.mkdir()
        done = self.load(shop, env=dict(ENV, PATH=str(nothing)))  # a machine with no python3 to find
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("The check did not run", done.stdout)
        self.assertIn("Python 3", done.stdout)
        self.assertEqual(path.read_text(), text)

    def test_when_the_check_fails_it_shows_why_and_still_succeeds(self):
        shop = Shop(self)
        done = self.load(shop, "--no-such-option")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("--no-such-option", done.stdout)
        self.assertIn("The check did not finish", done.stdout)


class CheckAllTest(unittest.TestCase):
    """check_all gives callers what the check did as data, the way main() prints it."""

    TODAY = datetime.date(2026, 12, 5)

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("check_rules", SCRIPT)
        cls.check_rules = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.check_rules)

    def three_rules(self):
        shop = Shop(self)
        shop.keep("payments-freeze", freeze("payments-freeze", "type: date\ndate: 2026-11-30"))
        shop.keep("pricing-freeze", freeze("pricing-freeze", "type: branch_merged\nbranch: feature/gone\ntarget: main"))
        shop.keep("package-manager", freeze("package-manager", "type: none"))
        return shop

    def everything_under_memory(self, shop):
        memory = shop.dir / ".project-memory"
        return {p.relative_to(memory).as_posix(): p.read_bytes() for p in sorted(memory.rglob("*")) if p.is_file()}

    def test_check_all_returns_what_it_did(self):
        shop = self.three_rules()
        out = {o.id: o for o in self.check_rules.check_all(shop.dir, self.TODAY)}
        self.assertEqual(out["payments-freeze"].group, "retired")
        self.assertIn("2026-11-30", out["payments-freeze"].why)
        self.assertEqual(out["payments-freeze"].instruction, "Do not modify anything under src/checkout.")
        self.assertEqual(out["pricing-freeze"].group, "flagged")
        self.assertIn("feature/gone", out["pricing-freeze"].why)
        self.assertEqual((out["package-manager"].group, out["package-manager"].why), ("fine", ""))
        self.assertTrue((shop.retired / "payments-freeze.yaml").exists())

    def test_an_outcome_says_where_the_retired_record_went(self):
        shop = self.three_rules()
        marked = freeze("marked", "type: none", status="retired")
        shop.keep("marked", marked)
        out = {o.id: o for o in self.check_rules.check_all(shop.dir, self.TODAY)}
        self.assertEqual(out["payments-freeze"].place, ".project-memory/retired/payments-freeze.yaml")
        self.assertEqual(out["marked"].place, ".project-memory/retired/marked.yaml")  # only moved out of rules/
        self.assertIn("  now in: .project-memory/retired/marked.yaml", out["marked"].lines)
        self.assertEqual(out["pricing-freeze"].place, "")
        self.assertEqual(out["package-manager"].place, "")

    def test_the_place_is_the_free_name_when_one_was_retired_earlier(self):
        shop = self.three_rules()
        shop.retired.mkdir(parents=True)
        (shop.retired / "payments-freeze.yaml").write_text("id: payments-freeze\nstatus: retired\n")
        out = {o.id: o for o in self.check_rules.check_all(shop.dir, self.TODAY)}
        place = out["payments-freeze"].place
        self.assertEqual(place, ".project-memory/retired/payments-freeze-2026-12-05.yaml")
        self.assertIn("retired_reason:", (shop.dir / place).read_text())

    def test_a_dry_run_and_a_plain_outcome_have_no_place(self):
        shop = self.three_rules()
        out = {o.id: o for o in self.check_rules.check_all(shop.dir, self.TODAY, dry_run=True)}
        self.assertEqual(out["payments-freeze"].place, "")
        self.assertEqual(self.check_rules.Outcome("fine", "a", "A.", "", []).place, "")

    def test_check_all_dry_run_changes_nothing(self):
        shop = self.three_rules()
        before = self.everything_under_memory(shop)
        out = {o.id: o for o in self.check_rules.check_all(shop.dir, self.TODAY, dry_run=True)}
        self.assertEqual(out["payments-freeze"].group, "retired")
        self.assertEqual(out["pricing-freeze"].group, "flagged")
        self.assertEqual(out["package-manager"].group, "fine")
        self.assertEqual(self.everything_under_memory(shop), before)
        self.assertFalse(shop.retired.exists() and any(shop.retired.iterdir()))

    def test_check_all_leaves_the_files_it_is_told_to_skip_unopened(self):
        shop = self.three_rules()
        path = shop.keep("huge", huge_retired(TOKEN, pad=10))  # small: without skip, the check would retire it
        before = self.everything_under_memory(shop)
        out = {o.id: o for o in self.check_rules.check_all(shop.dir, self.TODAY, skip=[HUGE])}
        self.assertEqual(out["huge"].group, "problems")
        self.assertEqual((out["huge"].instruction, out["huge"].why), ("", SKIPPED))
        self.assertEqual(out["huge"].lines, ["- huge (%s)" % HUGE, "  why: " + SKIPPED])
        self.assertEqual(out["payments-freeze"].group, "retired")
        self.assertEqual(path.read_bytes(), before["rules/huge.yaml"])
        self.assertFalse((shop.retired / "huge.yaml").exists())

    def test_the_report_leaves_a_record_the_sweep_could_not_check_where_it_is(self):
        shop = self.three_rules()
        path = shop.keep("huge", huge_retired(TOKEN))
        before = path.read_bytes()
        done = shop.check()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn(TOKEN, done.stdout)
        self.assertIn("- huge (%s)\n  why: %s" % (HUGE, SKIPPED), section(done.stdout, "Problems"))
        self.assertNotIn("huge", section(done.stdout, "Retired"))
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse((shop.retired / "huge.yaml").exists())

    def test_check_all_without_a_store_is_empty(self):
        self.assertEqual(self.check_rules.check_all(Shop(self).dir, self.TODAY), [])

    def test_check_all_past_its_deadline_leaves_every_rule_as_it_is(self):
        shop = self.three_rules()
        before = self.everything_under_memory(shop)
        out = self.check_rules.check_all(shop.dir, self.TODAY, deadline=time.monotonic() - 1)
        self.assertEqual([(o.group, o.id) for o in out], [
            ("unchecked", "package-manager"), ("unchecked", "payments-freeze"), ("unchecked", "pricing-freeze")])
        self.assertEqual(out[1].instruction, "Do not modify anything under src/checkout.")
        self.assertEqual(self.everything_under_memory(shop), before)

    def test_check_all_hands_the_known_values_to_every_write(self):
        # Gathering the known values walks the .env files: a check given them must not walk again for each change.
        shop = self.three_rules()
        with unittest.mock.patch.object(sys, "path", [str(REPO / "solution" / "scripts")] + sys.path):
            import guard
        calls = []
        real = guard.known_values
        with unittest.mock.patch.object(guard, "known_values", lambda *a, **k: calls.append(a) or real(*a, **k)):
            out = {o.id: o.group for o in self.check_rules.check_all(shop.dir, self.TODAY, known=frozenset())}
            self.assertEqual((out["payments-freeze"], out["pricing-freeze"]), ("retired", "flagged"))
            self.assertEqual(calls, [])
            self.check_rules.flag(self.check_rules.Record(shop.rules / "package-manager.yaml"), "A doubt.")
            self.assertEqual(len(calls), 1)  # without known, the writer gathers them itself, as before

    def test_check_all_checks_until_its_deadline(self):
        shop = self.three_rules()
        clock = iter([0, 0, 100, 100, 100])
        # Only the check's own clock: the writer's guard keeps the real one for its walk of .env files.
        own = unittest.mock.Mock(monotonic=lambda: next(clock))
        with unittest.mock.patch.object(self.check_rules, "time", own):
            out = self.check_rules.check_all(shop.dir, self.TODAY, deadline=50)
        self.assertEqual([o.group for o in out], ["fine", "retired", "unchecked"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
