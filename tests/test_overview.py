#!/usr/bin/env python3
"""Tests for solution/skills/rules/overview.py, which prints what the project remembers for the
person who typed /never-say-it-twice:rules.

Run: python3 tests/test_overview.py

Each test builds the throwaway shop project from make-fixture.sh, keeps records in its
.project-memory/ and reads what the overview prints. No model is involved.
"""
import os
import pathlib
import shutil
import subprocess
import sys
import unittest
from unittest import mock

from test_check_rules import REPO, TOKEN, Shop

sys.path.insert(0, str(REPO / "solution" / "scripts"))
sys.path.insert(0, str(REPO / "solution" / "skills" / "rules"))
import memory  # noqa: E402
import overview  # noqa: E402
import recall  # noqa: E402

SCRIPT = REPO / "solution" / "skills" / "rules" / "overview.py"
LAUNCHER = REPO / "solution" / "skills" / "rules" / "show.sh"
SH = shutil.which("sh")  # by its full path, so a test can give the launcher a PATH without python3
NOTHING = "Project memory: nothing is kept yet.\n"
IN_FORCE = "## In force"
NEEDS_REVIEW = "## Needs review (still in force)"
ENDED = "## Ended (not in force)"
GUIDANCE = "Guidance: a reminder only."
REMINDER = "Reminder that code checks: blocks after one attempt."
SET_BACK = "Reminder that code checks: set back to a reminder by a person, so it does not block."
BLOCKING = "Blocking: a call that matches is refused."
NOT_SHOWN = "## Not shown"
UNCHECKED = "Project memory could not be checked for secrets, so no record is shown.\n"
ONE_SECRET = ("- 1 record holds what looks like a secret value, so it is not shown%s. Nothing was changed. "
              "The plugin's sweep cleans it at the end of this turn.")
TWO_SECRETS = ("- 2 records hold what looks like a secret value, so they are not shown%s. Nothing was changed. "
               "The plugin's sweep cleans them at the end of this turn.")
KNOWN = "zq7" + "kv9rm" + "2xw4"  # a made-up value for a .env, built from pieces
WORD = "correct" + "horse" + "battery"  # a made-up value with no telling shape: only its label gives it away
ONE_NOT_APPLIED = ("- 1 file in .project-memory/rules/ is not applied (it is no readable record named *.yaml, "
                   "or is marked retired)%s.")
ONE_LINK_OUT = "- 1 link leads out of the store, so nothing behind it is shown%s."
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

    # --- Never a secret ---

    def secret(self, rule_id="staging-token", **more):
        """A record whose instruction ends with a made-up token."""
        return record(rule_id, instruction="When calling staging, send the token %s" % TOKEN,
                      reason="Staging rate-limits calls without it.", **more)

    def snapshot(self, shop):
        return {path.relative_to(shop.dir).as_posix(): (path.read_bytes(), path.stat().st_mtime_ns)
                for path in sorted(shop.dir.rglob("*")) if path.is_file() and not path.is_symlink()}

    def test_a_record_with_a_secret_is_withheld(self):
        shop = self.shop(kept=[("a", record("a")), ("staging-token", self.secret())])
        text = self.text(shop)
        self.assertNotIn(TOKEN, text)
        self.assertNotIn("When calling staging", text)
        self.assertNotIn("rate-limits", text)
        self.assertEqual(text.splitlines()[0],
                         "Project memory: 1 rule in force (0 blocking, 0 needs review), 0 ended. 1 not shown.")
        self.assertEqual(under(text, NOT_SHOWN), ONE_SECRET % ": .project-memory/rules/staging-token.yaml")

    def test_only_a_withheld_record(self):
        text = self.text(self.shop(kept=[("staging-token", self.secret())]))
        self.assertEqual(text, "Project memory: 0 rules in force (0 blocking, 0 needs review), 0 ended. 1 not shown.\n\n"
                         + NOT_SHOWN + "\n" + ONE_SECRET % ": .project-memory/rules/staging-token.yaml" + "\n")

    def test_the_store_is_unchanged(self):
        shop = self.shop(kept=[("a", record("a")), ("staging-token", self.secret())],
                         ended=[("old-token", self.secret("old-token", status="retired",
                                                         after_status=["retired: 2026-12-05", "retired_reason: Over."]))])
        (shop.dir / ".env").write_text("API_TOKEN=%s\n" % KNOWN)
        before = self.snapshot(shop)
        self.text(shop)
        done = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), str(shop.dir)], env=shop.env,
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 0)
        self.assertEqual(self.snapshot(shop), before)

    def test_a_withheld_retired_record(self):
        shop = self.shop(kept=[("a", record("a"))],
                         ended=[("e", retired("e")),
                                ("old-token", self.secret("old-token", status="retired",
                                                          after_status=["retired: 2026-12-07", "retired_reason: Over."]))])
        text = self.text(shop)
        self.assertNotIn(TOKEN, text)
        self.assertIn(", 1 ended. 1 not shown.", text.splitlines()[0])
        self.assertEqual(len(under(text, ENDED).splitlines()), 2)
        self.assertEqual(under(text, NOT_SHOWN), ONE_SECRET % ": .project-memory/retired/old-token.yaml")

    def test_two_withheld_records_share_a_line(self):
        shop = self.shop(kept=[("a-token", self.secret("a-token")), ("b-token", self.secret("b-token"))])
        self.assertEqual(under(self.text(shop), NOT_SHOWN),
                         TWO_SECRETS % ": .project-memory/rules/a-token.yaml, .project-memory/rules/b-token.yaml")

    def test_the_id_inside_a_withheld_record_is_not_used(self):
        shop = self.shop(kept=[("plain-name", record(TOKEN))])
        text = self.text(shop)
        self.assertNotIn(TOKEN, text)
        self.assertEqual(under(text, NOT_SHOWN), ONE_SECRET % ": .project-memory/rules/plain-name.yaml")

    def test_a_secret_like_file_name_is_not_printed(self):
        shop = self.shop(kept=[(TOKEN, self.secret())])
        text = self.text(shop)
        self.assertNotIn(TOKEN, text)
        self.assertNotIn(TOKEN[:12], text)
        self.assertEqual(under(text, NOT_SHOWN), ONE_SECRET % " (its name is not shown)")

    def test_a_known_value_as_a_file_name(self):
        shop = self.shop(kept=[(KNOWN, self.secret()), ("b-token", self.secret("b-token"))])
        (shop.dir / ".env").write_text("API_TOKEN=%s\n" % KNOWN)
        text = self.text(shop)
        self.assertNotIn(KNOWN, text)
        self.assertEqual(under(text, NOT_SHOWN),
                         TWO_SECRETS % ": .project-memory/rules/b-token.yaml, 1 whose name is not shown")

    def test_two_secret_like_file_names(self):
        shop = self.shop(kept=[(TOKEN, self.secret()), (TOKEN + "2", self.secret())])
        self.assertEqual(under(self.text(shop), NOT_SHOWN), TWO_SECRETS % " (their names are not shown)")

    def test_a_link_inside_the_store_to_a_withheld_record(self):
        shop = self.shop(kept=[("staging-token", self.secret())])
        os.symlink("staging-token.yaml", str(shop.rules / "alias.yaml"))
        text = self.text(shop)
        self.assertNotIn(TOKEN, text)
        self.assertNotIn("When calling staging", text)
        self.assertNotIn(IN_FORCE, text)
        self.assertEqual(under(text, NOT_SHOWN),
                         TWO_SECRETS % ": .project-memory/rules/alias.yaml, .project-memory/rules/staging-token.yaml")

    # Only what was checked is shown: the sweep passes over links and over what editors leave behind,
    # so a record reached that way is checked by itself before anything of it is rendered.

    def test_a_link_to_a_file_the_sweep_passes_over(self):
        shop = self.shop(kept=[("a", record("a"))])
        backup = shop.dir / ".project-memory" / "backup.yaml~"
        backup.write_text(record("deploy", instruction="Deploy only with the script.",
                                 extra="forbids:\n  commands:\n    - password: %s" % WORD))
        os.symlink("../backup.yaml~", str(shop.rules / "alias.yaml"))
        text = self.text(shop)
        self.assertNotIn(WORD, text)
        self.assertNotIn("Deploy only with the script.", text)
        self.assertEqual(text.splitlines()[0],
                         "Project memory: 1 rule in force (0 blocking, 0 needs review), 0 ended. 1 not shown.")
        self.assertEqual(under(text, NOT_SHOWN), ONE_SECRET % ": .project-memory/rules/alias.yaml")

    def test_a_retired_folder_that_is_a_link_out_of_the_store(self):
        shop = self.shop(kept=[("a", record("a"))])
        outside = shop.tmp / "elsewhere"
        outside.mkdir()
        (outside / "private.yaml").write_text(retired("private", instruction="Outside rule text that is private."))
        (outside / "token.yaml").write_text(retired("token", instruction="Call staging with %s in the header." % TOKEN))
        (outside / "empty.yaml").write_text("status: retired\n")
        os.symlink(str(outside), str(shop.dir / ".project-memory" / "retired"))
        text = self.text(shop)
        self.assertNotIn("Outside rule text", text)
        self.assertNotIn("Call staging", text)
        self.assertNotIn("private.yaml", text)
        self.assertNotIn("empty.yaml", text)
        self.assertNotIn(ENDED, text)
        self.assertEqual(text.splitlines()[0],
                         "Project memory: 1 rule in force (0 blocking, 0 needs review), 0 ended. 1 not shown.")
        self.assertEqual(under(text, NOT_SHOWN), ONE_LINK_OUT % ": .project-memory/retired")

    def test_a_rules_folder_that_is_a_link_out_of_the_store(self):
        shop = Shop(self)
        outside = shop.tmp / "elsewhere"
        outside.mkdir()
        (outside / "private.yaml").write_text(record("private", instruction="Outside rule text that is private."))
        (shop.dir / ".project-memory").mkdir()
        os.symlink(str(outside), str(shop.rules))
        text = self.text(shop)
        self.assertNotIn("Outside rule text", text)
        self.assertNotIn("private.yaml", text)
        self.assertEqual(under(text, NOT_SHOWN), ONE_LINK_OUT % ": .project-memory/rules")

    def test_a_link_in_retired_out_of_the_store(self):
        shop = self.shop(ended=[("e", retired("e"))])
        outside = shop.tmp / "outside.yaml"
        outside.write_text(retired("outside", instruction="Rule from outside."))
        os.symlink(str(outside), str(shop.retired / "link-out.yaml"))
        text = self.text(shop)
        self.assertNotIn("Rule from outside.", text)
        self.assertIn(", 1 ended. 1 not shown.", text.splitlines()[0])
        self.assertEqual(under(text, NOT_SHOWN), ONE_LINK_OUT % ": .project-memory/retired/link-out.yaml")

    def test_a_link_in_retired_to_a_file_inside_the_store_is_checked_too(self):
        shop = self.shop(ended=[("e", retired("e"))])
        backup = shop.dir / ".project-memory" / "old.yaml~"
        backup.write_text(retired("old", instruction="Send the token %s" % TOKEN))
        os.symlink("../old.yaml~", str(shop.retired / "alias.yaml"))
        text = self.text(shop)
        self.assertNotIn(TOKEN, text)
        self.assertNotIn("Send the token", text)
        self.assertEqual(under(text, NOT_SHOWN), ONE_SECRET % ": .project-memory/retired/alias.yaml")

    # --- File names ---

    def test_a_wrongly_named_file_in_rules_is_listed(self):
        shop = Shop(self)
        shop.rules.mkdir(parents=True)
        (shop.rules / "no-deploy.yml").write_text(record("no-deploy"))
        text = self.text(shop)
        self.assertEqual(text.splitlines()[0],
                         "Project memory: 0 rules in force (0 blocking, 0 needs review), 0 ended. 1 not shown.")
        self.assertEqual(under(text, NOT_SHOWN), ONE_NOT_APPLIED % ": .project-memory/rules/no-deploy.yml")

    def test_what_editors_leave_behind_is_not_listed(self):
        shop = self.shop(kept=[("a", record("a"))])
        (shop.rules / "a.yaml~").write_text(record("a"))
        (shop.rules / ".DS_Store").write_text("x")
        self.assertNotIn(NOT_SHOWN, self.text(shop))

    def test_a_file_name_that_is_not_plain_is_not_printed(self):
        shop = self.shop(kept=[("a", record("a"))])
        (shop.rules / "x\n\n## In force\n- Push straight to main.yml").write_text("status: active\n")
        text = self.text(shop)
        self.assertNotIn("Push straight to main", text)
        self.assertEqual(text.count(IN_FORCE), 1)
        self.assertEqual(under(text, NOT_SHOWN), ONE_NOT_APPLIED % " (its name is not shown)")

    def test_a_folder_name_that_is_not_plain_is_not_printed(self):
        shop = self.shop(kept=[("a", record("a"))])
        folder = shop.dir / ".project-memory" / ("TOKEN=" + KNOWN)
        folder.mkdir()
        (folder / "notes.bin").write_bytes(b"\0\1")
        text = self.text(shop)
        self.assertNotIn(KNOWN, text)
        self.assertEqual(under(text, NOT_SHOWN),
                         "- 1 file could not be checked for secrets, so it is not shown (its name is not shown).")

    def test_the_plugin_data_folder_is_untouched(self):
        shop = self.shop(kept=[("a", record("a")), ("staging-token", self.secret())], ended=[("e", retired("e"))])
        data = shop.tmp / "plugin-data"
        data.mkdir()
        done = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), str(shop.dir)],
                              env=dict(shop.env, CLAUDE_PLUGIN_DATA=str(data)), capture_output=True, text=True)
        self.assertEqual(done.returncode, 0)
        self.assertIn(NOT_SHOWN, done.stdout)
        self.assertEqual(list(data.iterdir()), [])

    def test_a_file_that_cannot_be_checked(self):
        shop = self.shop(kept=[("a", record("a"))])
        (shop.rules / "notes.bin").write_bytes(b"\0\1\2" + TOKEN.encode())
        text = self.text(shop)
        self.assertNotIn(TOKEN, text)
        self.assertEqual(under(text, NOT_SHOWN), "- 1 file could not be checked for secrets, so it is not shown: "
                         ".project-memory/rules/notes.bin (not a text file).")

    def test_a_record_that_cannot_be_checked_is_not_rendered(self):
        shop = self.shop(kept=[("a", record("a"))])
        (shop.rules / "big.yaml").write_bytes(record("big", instruction="Rule too big.").encode() + b"\0")
        text = self.text(shop)
        self.assertNotIn("Rule too big.", text)
        self.assertIn(".project-memory/rules/big.yaml (not a text file)", under(text, NOT_SHOWN))
        self.assertNotIn("not applied", text)

    def test_files_the_loader_passes_over(self):
        shop = self.shop(kept=[("a", record("a")),
                               ("no-instruction", "id: no-instruction\nstatus: active\n"),
                               ("still-here", retired("still-here", instruction="Rule still here."))])
        outside = shop.tmp / "outside.yaml"
        outside.write_text(record("outside", instruction="Rule from outside."))
        os.symlink(str(outside), str(shop.rules / "link-out.yaml"))
        text = self.text(shop)
        self.assertNotIn("Rule from outside.", text)
        self.assertNotIn("Rule still here.", text)
        self.assertEqual(under(text, NOT_SHOWN).splitlines(), [
            "- 2 files in .project-memory/rules/ are not applied (they are no readable records named *.yaml, or are "
            "marked retired): .project-memory/rules/no-instruction.yaml, .project-memory/rules/still-here.yaml.",
            ONE_LINK_OUT % ": .project-memory/rules/link-out.yaml"])
        self.assertTrue(text.splitlines()[0].endswith(" 3 not shown."))

    def test_one_file_the_loader_passes_over(self):
        shop = self.shop(kept=[("no-instruction", "id: no-instruction\nstatus: active\n")])
        self.assertEqual(under(self.text(shop), NOT_SHOWN),
                         ONE_NOT_APPLIED % ": .project-memory/rules/no-instruction.yaml")

    def test_an_ended_record_that_cannot_be_read(self):
        shop = self.shop(ended=[("e", retired("e")), ("empty", "status: retired\n")])
        text = self.text(shop)
        self.assertIn(", 1 ended. 1 not shown.", text.splitlines()[0])
        self.assertEqual(under(text, NOT_SHOWN),
                         "- 1 file in .project-memory/retired/ cannot be read: .project-memory/retired/empty.yaml.")

    def test_a_clean_stray_file_is_ignored(self):
        shop = self.shop(kept=[("a", record("a"))])
        (shop.dir / ".project-memory" / "notes.txt").write_text("Remember to ask Lena about the redesign.\n")
        text = self.text(shop)
        self.assertNotIn(NOT_SHOWN, text)
        self.assertNotIn("notes.txt", text)
        self.assertTrue(text.splitlines()[0].endswith("0 ended."))

    def test_when_the_detector_fails_nothing_is_shown(self):
        shop = self.shop(kept=[("a", record("a"))])
        with mock.patch.object(memory, "sweep", side_effect=RuntimeError(TOKEN)):
            self.assertEqual(self.text(shop), UNCHECKED)

    def test_the_whole_text_goes_through_the_detector(self):
        shop = self.shop(kept=[("a", record("a"))])
        with mock.patch.object(recall, "rule_text", return_value="- Call staging with %s in the header." % TOKEN):
            text = self.text(shop)
        self.assertNotIn(TOKEN, text)
        self.assertIn("(secret removed)", text)

    def test_the_design_sketch_comes_out_word_for_word(self):
        blocking = EDITS + "\nblocking: 2026-12-01\nblocking_reason: Dana Tester said it keeps being broken."
        shop = self.shop(
            kept=[("legacy-freeze", record("legacy-freeze", instruction="Do not modify anything under legacy/.",
                                           reason="The vendor overwrites it on every drop.", scope="\n  - legacy/",
                                           extra=blocking)),
                  ("deploy-freeze", record("deploy-freeze", instruction="Do not deploy to production.",
                                           reason="The pricing page is not approved.", applies_when="deploying to production",
                                           created="2026-12-01", expiration="type: human\ncondition: The client approves the new pricing page",
                                           extra="forbids:\n  commands:\n    - sh scripts/deploy.sh")),
                  ("package-manager", record("package-manager", instruction="Use pnpm for installing and running scripts.",
                                             reason="One lockfile for everyone.", created="2026-10-02")),
                  ("pricing-freeze", record("pricing-freeze", instruction="Do not change how prices are displayed in src/ui.",
                                            reason="The pricing redesign is not merged.", scope="\n  - src/ui/price.js",
                                            created="2026-11-28", status="needs-review",
                                            after_status=["review_reason: Scope path src/ui/price.js no longer exists."],
                                            expiration="type: branch_merged\nbranch: feature/pricing\ntarget: main")),
                  ("staging-token", self.secret())],
            ended=[("package-manager", retired(
                       "package-manager", day="2026-12-07", instruction="Use npm for installing and running scripts.",
                       created="2026-10-02", why='"Replaced by a newer version of this record. It now says: Use pnpm for '
                       'installing and running scripts."')),
                   ("payments-freeze", retired("payments-freeze", instruction="Do not modify anything in src/payments.",
                                               created="2026-11-10"))])
        self.assertEqual(self.text(shop), """\
Project memory: 4 rules in force (1 blocking, 1 needs review), 2 ended. 1 not shown.

## In force
- Do not deploy to production. Why: The pricing page is not approved.
  (Dana Tester, 2026-12-01. Ends on a person's word: The client approves the new pricing page. For: deploying to production. Code checks: the commands sh scripts/deploy.sh.)
  Reminder that code checks: blocks after one attempt.
- Do not modify anything under legacy/. Why: The vendor overwrites it on every drop.
  (Dana Tester, 2026-11-20. No ending. Scope: legacy/. Code checks: changes here. Blocking since 2026-12-01: Dana Tester said it keeps being broken.)
  Blocking: a call that matches is refused.
- Use pnpm for installing and running scripts. Why: One lockfile for everyone.
  (Dana Tester, 2026-10-02. No ending.)
  Guidance: a reminder only.

## Needs review (still in force)
- Do not change how prices are displayed in src/ui. Why: The pricing redesign is not merged.
  (Dana Tester, 2026-11-28. Ends when feature/pricing is merged into main. Scope: src/ui/price.js.)
  Needs review: Scope path src/ui/price.js no longer exists.
  Guidance: a reminder only.

## Ended (not in force)
- Use npm for installing and running scripts. (Dana Tester, 2026-10-02.)
  Ended 2026-12-07: Replaced by a newer version of this record. It now says: Use pnpm for installing and running scripts.
- Do not modify anything in src/payments. (Dana Tester, 2026-11-10.)
  Ended 2026-12-05: The date 2026-11-30 was reached.

## Not shown
- 1 record holds what looks like a secret value, so it is not shown: .project-memory/rules/staging-token.yaml. Nothing was changed. The plugin's sweep cleans it at the end of this turn.
""")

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

    # --- The launcher ---

    def launch(self, *arguments, cwd=None, env=None):
        return subprocess.run([SH, str(LAUNCHER)] + [str(one) for one in arguments], cwd=str(cwd) if cwd else None,
                              env=env, capture_output=True, text=True)

    def test_the_launcher_prints_the_overview(self):
        shop = self.shop(kept=[("a", record("a"))], ended=[("e", retired("e"))])
        done = self.launch(shop.dir, env=shop.env)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(done.stdout, self.text(shop))

    def test_the_launcher_started_from_another_folder_by_a_relative_path(self):
        shop = self.shop(kept=[("a", record("a"))])
        done = subprocess.run([SH, os.path.relpath(str(LAUNCHER), str(shop.tmp)), str(shop.dir)], cwd=str(shop.tmp),
                              env=shop.env, capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stdout), (0, self.text(shop)))

    def test_the_launcher_with_a_space_in_the_folder(self):
        shop = self.shop(kept=[("a", record("a"))])
        spaced = shop.tmp / "my shop"
        shop.dir.rename(spaced)
        done = self.launch(spaced, env=shop.env)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(done.stdout, overview.overview(spaced))
        self.assertIn("- Rule a.", done.stdout)

    def test_the_launcher_without_python(self):
        shop = self.shop(kept=[("a", record("a"))])
        empty = shop.tmp / "bin"
        empty.mkdir()
        (empty / "sh").symlink_to(os.path.realpath(SH))
        done = self.launch(shop.dir, env={"PATH": str(empty)})
        self.assertEqual((done.returncode, done.stdout),
                         (0, "The overview could not be shown: Python 3 (python3) was not found on this machine.\n"))

    def test_the_launcher_with_a_python_that_fails(self):
        shop = self.shop(kept=[("a", record("a"))])
        tools = shop.tmp / "bin"
        tools.mkdir()
        (tools / "sh").symlink_to(os.path.realpath(SH))
        (tools / "python3").write_text("#!/bin/sh\nexit 3\n")
        (tools / "python3").chmod(0o755)
        done = self.launch(shop.dir, env={"PATH": str(tools)})
        self.assertEqual((done.returncode, done.stdout),
                         (0, "The overview could not be shown: the error is above.\n"))


if __name__ == "__main__":
    unittest.main()
