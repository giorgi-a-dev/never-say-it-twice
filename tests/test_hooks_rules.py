#!/usr/bin/env python3
"""Tests for what solution/hooks/hook.py does with a tool call because of a kept rule: a blocking
rule refuses the call its form matches.

Run: python3 tests/test_hooks_rules.py

Like test_hooks.py: each test builds the throwaway shop, keeps records in it and runs the hook the
way Claude Code would, with a state folder of its own. No model is involved.
"""
import datetime
import json
import os
import sys
import time
import unittest
from unittest import mock

import test_hooks as base  # by its name only: a test class imported here would be run a second time
from test_hooks import CHECKOUT, INSTRUCTION, adapter, decided, environment, files_under, handed, rule

EDITS = "forbids:\n  edits: true\n"
SAID = "blocking: 2026-12-01\nblocking_reason: Dana Tester said it keeps being broken.\n"
FREEZE = CHECKOUT + EDITS  # a reminder that code can check
BLOCKED = FREEZE + SAID
NPM_FORM = rule("package-manager", instruction="Use pnpm, never npm install.") + "forbids:\n  commands:\n    - npm install\n"
NPM = NPM_FORM + SAID
CART = "src/checkout/cart.js"
REFUSED = "Blocked by a project rule"
HELD = "Not run yet: project rules apply here that you had not been given."
DEPLOY = rule("deploy-freeze", applies_when="deploying to production", instruction="Do not run the deploy script.") + \
    "forbids:\n  commands:\n    - sh scripts/deploy.sh\n"


def reads(shop, path=CART, **more):
    return dict(dict(tool_name="Read", tool_input={"file_path": str(shop.dir / path)}, prompt_id="t1"), **more)


def age(shop, seconds=10):
    """Sets every state file back in time, as if the last hook ran that long ago."""
    then = time.time() - seconds
    for path in files_under(shop.tmp / "state"):
        os.utime(str(path), (then, then))


def writes(shop, path=CART, tool="Write", **more):
    key = "notebook_path" if tool == "NotebookEdit" else "file_path"
    full = path if os.path.isabs(path) or path.startswith(".") else str(shop.dir / path)
    return dict(dict(tool_name=tool, tool_input={key: full, "content": "x"}, prompt_id="t1"), **more)


def runs(command, **more):
    return dict(dict(tool_name="Bash", tool_input={"command": command}, prompt_id="t1"), **more)


class RulesTest(unittest.TestCase):
    """What the tests of this file share."""
    maxDiff = None
    shop = base.HookTest.shop
    s = base.HookTest.s
    call = base.HookTest.call

    def tool(self, shop, data, session="s1", **kwargs):
        return self.call(shop, "tool", self.s(shop, session, **data), **kwargs)

    def refused(self, shop, data, **kwargs):
        """The refusal's reason; fails when the call was not refused because of a rule."""
        kind, reason = decided(self.tool(shop, data, **kwargs))
        self.assertEqual(kind, "deny", data)
        self.assertIn(REFUSED, reason)
        return reason

    def not_refused(self, shop, data, **kwargs):
        done = self.tool(shop, data, **kwargs)
        self.assertNotIn(REFUSED, done.stdout, data)
        return done


class BlockTest(RulesTest):
    def test_a_blocking_rule_refuses_a_write(self):
        shop = self.shop(BLOCKED)
        reason = self.refused(shop, writes(shop))
        for part in ("Blocked by a project rule, so this call was not run.", INSTRUCTION, "Dana Tester",
                     "Blocking since 2026-12-01: Dana Tester said it keeps being broken",
                     "What matched: a change to src/checkout/cart.js.",
                     "Ends when feature/checkout-redesign is merged into main",
                     "Do not reach it with another tool or command.",
                     "they can allow it once by naming src/checkout/cart.js"):
            self.assertIn(part, reason)
        self.assertEqual((shop.rules / "checkout-freeze.yaml").read_text(), BLOCKED)

    def test_other_spellings_of_the_place(self):
        shop = self.shop(BLOCKED)
        self.refused(shop, writes(shop, str(shop.dir) + "/src/../src/checkout/cart.js"))
        self.refused(shop, writes(shop, "./src/checkout/cart.js"))
        self.refused(shop, writes(shop, "src/checkout/new.js"))
        self.refused(shop, writes(shop, tool="Edit"))
        self.refused(shop, writes(shop, "src/checkout/n.ipynb", tool="NotebookEdit"))
        for command in ("rm src/checkout/cart.js", "echo x > src/checkout/new.js", "sed -i s/a/b/ src/checkout/cart.js",
                        "cp README.md src/checkout/", "ls && rm -f src/checkout/cart.js || true"):
            self.assertIn("What matched: a change to src/checkout", self.refused(shop, runs(command)), command)

    def test_a_shell_write_from_inside_the_place(self):
        shop = self.shop(BLOCKED)
        self.refused(shop, runs("rm cart.js", cwd=str(shop.dir / "src" / "checkout")))

    def test_a_path_reached_through_cd_is_not_seen(self):
        # A limit the docs state: the hook reads the command's text, and takes its paths from the
        # folder the command starts in.
        shop = self.shop(BLOCKED)
        self.not_refused(shop, runs("cd src/checkout && rm cart.js"))

    def test_a_read_or_a_write_elsewhere_is_not_refused(self):
        shop = self.shop(BLOCKED)
        self.not_refused(shop, dict(tool_name="Read", tool_input={"file_path": str(shop.dir / CART)}))
        self.not_refused(shop, writes(shop, "src/ui/button.js"))
        for command in ("cat src/checkout/cart.js", "cp src/checkout/cart.js /tmp/x", "git status", "ls src/checkout"):
            self.not_refused(shop, runs(command))

    def test_a_blocked_command(self):
        shop = self.shop(NPM)
        for command in ("npm install left-pad", "cd src && npm install", "CI=1 npm install"):
            reason = self.refused(shop, runs(command))
            self.assertIn('What matched: a command starting "npm install".', reason)
            self.assertIn("by naming the command npm install", reason)
        for command in ("pnpm install", 'echo "npm install"', "npm view left-pad"):
            self.not_refused(shop, runs(command))

    def test_a_scoped_command_is_blocked_only_where_the_rule_applies(self):
        prettier = rule("no-prettier", scope="\n  - src/checkout/", instruction="Never run prettier under src/checkout.") + \
            "forbids:\n  commands:\n    - npx prettier\n" + SAID
        shop = self.shop(prettier)
        self.refused(shop, runs("npx prettier --write src/checkout/cart.js"))
        self.refused(shop, runs("npx prettier --write .", cwd=str(shop.dir / "src" / "checkout")))
        self.not_refused(shop, runs("npx prettier --write src/ui/button.js"))

    def test_a_reminder_and_an_unblocked_rule_refuse_nothing(self):
        for text in (FREEZE, FREEZE + "blocking: off\nblocking_reason: Enough.\n", CHECKOUT):
            shop = self.shop(text)
            self.not_refused(shop, writes(shop))

    def test_a_lesson_never_blocks(self):
        shop = self.shop(BLOCKED.replace("author: Dana Tester", "author: Claude"))
        self.not_refused(shop, writes(shop))

    def test_needs_review_still_blocks(self):
        marked = BLOCKED.replace("status: active", "status: needs-review\nreview_reason: The branch cannot be found.")
        shop = self.shop(marked)
        self.assertIn("Needs review: The branch cannot be found.", self.refused(shop, writes(shop)))

    def test_a_rule_in_doubt_still_blocks(self):
        both = rule("checkout-freeze", scope="\n  - src/checkout/\n  - src/gone/", instruction=INSTRUCTION) + EDITS + SAID
        shop = self.shop(both)
        self.refused(shop, writes(shop))
        self.refused(shop, writes(shop, "src/gone/new.js"))

    ENDED = "Retired: %s (The date 2026-11-30 was reached.)" % INSTRUCTION
    ANNOUNCED = "Retirement notifications are handled by the plugin. Do not announce them separately."

    def ended_shop(self, *more):
        dated = rule("checkout-freeze", scope="\n  - src/checkout/", instruction=INSTRUCTION,
                     expiration="type: date\ndate: 2026-11-30") + EDITS + SAID
        return self.shop(dated, *more)

    def said_hello(self, shop):
        return self.call(shop, "prompt", self.s(shop, hook_event_name="UserPromptSubmit", prompt="hello"))

    def test_a_rule_that_ended_is_retired_instead_and_the_person_is_shown(self):
        shop = self.ended_shop()
        done = self.not_refused(shop, writes(shop))
        self.assertEqual(handed(done), self.ENDED + "\n" + self.ANNOUNCED)
        self.assertEqual(json.loads(done.stdout)["systemMessage"], self.ENDED)
        self.assertFalse((shop.rules / "checkout-freeze.yaml").exists())
        self.assertTrue((shop.retired / "checkout-freeze.yaml").is_file())
        self.assertFalse((shop.tmp / "state" / "delivered" / "s1" / "retired").exists())
        self.assertEqual(self.said_hello(shop).stdout, "")  # shown at the call, so not again

    def test_a_helpers_retirement_waits_for_the_next_message(self):
        shop = self.ended_shop()
        done = self.not_refused(shop, writes(shop, agent_id="a1", agent_type="general-purpose"))
        self.assertIn(self.ENDED, handed(done))
        self.assertNotIn("systemMessage", json.loads(done.stdout))
        self.assertTrue((shop.tmp / "state" / "delivered" / "s1" / "retired" / "checkout-freeze.yaml").is_file())
        self.assertEqual(json.loads(self.said_hello(shop).stdout), {"systemMessage": self.ENDED})

    def test_a_refusal_by_another_rule_still_shows_the_retirement(self):
        shop = self.ended_shop(BLOCKED.replace("id: checkout-freeze", "id: also-frozen"))
        done = self.tool(shop, writes(shop))
        kind, reason = decided(done)
        self.assertEqual(kind, "deny")
        self.assertIn(REFUSED, reason)
        self.assertEqual(json.loads(done.stdout)["systemMessage"], self.ENDED)
        self.assertTrue((shop.retired / "checkout-freeze.yaml").is_file())
        self.assertTrue((shop.rules / "also-frozen.yaml").is_file())

    def test_a_hold_for_another_rule_still_shows_the_retirement(self):
        shop = self.ended_shop(CHECKOUT.replace("id: checkout-freeze", "id: also-here"))
        done = self.tool(shop, writes(shop))
        kind, reason = decided(done)
        self.assertEqual(kind, "deny")
        self.assertIn(HELD, reason)
        self.assertIn(self.ENDED + "\n" + self.ANNOUNCED, reason)
        self.assertEqual(json.loads(done.stdout)["systemMessage"], self.ENDED)

    def test_a_helper_agent_is_refused_too(self):
        shop = self.shop(BLOCKED)
        self.refused(shop, writes(shop, agent_id="a1", agent_type="general-purpose"))

    def test_a_refusal_marks_the_rule_given_and_the_turn(self):
        shop = self.shop(BLOCKED)
        self.refused(shop, writes(shop))
        state = shop.tmp / "state" / "delivered" / "s1"
        self.assertTrue((state / "main" / "checkout-freeze").is_file())
        self.assertTrue((state / "refused" / "t1.checkout-freeze").is_file())
        for path in files_under(shop.tmp / "state"):
            self.assertEqual(path.read_bytes(), b"", path)

    def test_two_rules_that_refuse_are_both_named(self):
        shop = self.shop(BLOCKED, NPM)
        reason = self.refused(shop, runs("npm install && rm src/checkout/cart.js"))
        self.assertIn(INSTRUCTION, reason)
        self.assertIn("Use pnpm, never npm install.", reason)

    def test_damage_in_one_record_stops_nothing(self):
        shop = self.shop(BLOCKED, rule("b") + "forbids:\n  commands: 7\nblocking: yes\n")
        (shop.rules / "c.yaml").write_text(":::\n")
        self.refused(shop, writes(shop))
        done = self.not_refused(shop, runs("ls"))
        self.assertNotIn("deny", done.stdout)

    def test_a_secret_in_the_rule_is_not_in_the_refusal(self):
        token = "gh" + "p_" + "x7Qm" * 9
        shop = self.shop(BLOCKED.replace("reason: ", "reason: The token is %s. " % token, 1))
        reason = self.refused(shop, writes(shop))
        self.assertNotIn(token, reason)

    def test_the_rule_test_failing_refuses_nothing(self):
        shop = self.shop(BLOCKED)
        data = self.s(shop, **writes(shop))
        with mock.patch.dict(os.environ, environment(shop), clear=True), \
                mock.patch.object(adapter, "enforced", side_effect=RuntimeError("broken")):
            answer = adapter.answer("tool", data)
        self.assertNotIn(REFUSED, answer)
        self.assertNotIn("deny", answer)
        with mock.patch.dict(os.environ, environment(shop), clear=True):
            self.assertIn(REFUSED, json.loads(adapter.answer("tool", data))["hookSpecificOutput"]["permissionDecisionReason"])


class HoldTest(RulesTest):
    """A write is withheld once when a rule that applies has not reached Claude yet."""

    def held(self, shop, data, **kwargs):
        kind, reason = decided(self.tool(shop, data, **kwargs))
        self.assertEqual(kind, "deny", data)
        self.assertIn(HELD, reason)
        return reason

    def not_held(self, shop, data, **kwargs):
        done = self.tool(shop, data, **kwargs)
        self.assertNotIn("Not run yet", done.stdout, data)
        self.assertNotIn("deny", done.stdout, data)
        return done

    def test_a_first_write_into_a_ruled_folder_is_held_once(self):
        shop = self.shop(CHECKOUT)
        reason = self.held(shop, writes(shop))
        self.assertIn(INSTRUCTION, reason)
        self.assertIn("Why: A reason.", reason)
        self.assertIn("If it fits them, make it again: it is not held a second time.", reason)
        age(shop)
        self.assertEqual(self.not_held(shop, writes(shop)).stdout, "")  # not handed a second time either
        self.assertEqual((shop.rules / "checkout-freeze.yaml").read_text(), CHECKOUT)

    def test_a_write_in_the_same_step_is_held_too(self):
        shop = self.shop(CHECKOUT)
        self.held(shop, writes(shop))
        self.held(shop, writes(shop, "src/checkout/new.js"))
        age(shop)
        self.not_held(shop, writes(shop, "src/checkout/new.js"))

    def test_a_read_first_then_a_write(self):
        shop = self.shop(CHECKOUT)
        self.assertIn(INSTRUCTION, handed(self.tool(shop, reads(shop))))
        age(shop)
        self.not_held(shop, writes(shop))

    def test_a_read_and_a_write_sent_together(self):
        shop = self.shop(CHECKOUT)
        self.assertIn(INSTRUCTION, handed(self.tool(shop, reads(shop))))
        self.held(shop, writes(shop))

    def test_a_read_or_a_search_is_never_held(self):
        shop = self.shop(CHECKOUT)
        for number, data in enumerate((reads(shop), dict(tool_name="Grep", tool_input={"pattern": "x", "path": "src/checkout"}),
                                       runs("cat src/checkout/cart.js"), runs("npm test", cwd=str(shop.dir / "src" / "checkout")))):
            done = self.tool(shop, data, session="r%d" % number)
            self.assertNotIn("deny", done.stdout, data)
            self.assertIn(INSTRUCTION, handed(done), data)

    def test_a_shell_write_is_held(self):
        shop = self.shop(CHECKOUT)
        self.held(shop, runs("rm src/checkout/cart.js"))
        age(shop)
        self.not_held(shop, runs("rm src/checkout/cart.js"))

    def test_a_write_elsewhere_is_not_held(self):
        shop = self.shop(CHECKOUT)
        self.assertEqual(self.not_held(shop, writes(shop, "src/ui/button.js")).stdout, "")

    def test_a_command_of_a_task_rule_not_read_is_held(self):
        shop = self.shop(DEPLOY)
        self.assertIn("Do not run the deploy script.", self.held(shop, runs("sh scripts/deploy.sh --prod")))
        age(shop)
        self.not_held(shop, runs("sh scripts/deploy.sh --prod"))
        self.not_held(shop, runs("sh scripts/test.sh"), session="other")

    def test_reading_a_task_record_marks_it_given(self):
        shop = self.shop(DEPLOY)
        self.tool(shop, reads(shop, ".project-memory/rules/deploy-freeze.yaml"))
        age(shop)
        self.not_held(shop, runs("sh scripts/deploy.sh"))

    def test_a_project_wide_rule_is_never_held(self):
        shop = self.shop(NPM_FORM)
        self.not_held(shop, runs("npm install"))

    def test_a_rule_in_doubt_was_given_at_session_start(self):
        shop = self.shop(rule("old", scope="\n  - src/checkout/\n  - src/gone/", instruction=INSTRUCTION))
        self.not_held(shop, writes(shop))

    def test_a_blocking_rule_is_refused_not_held(self):
        shop = self.shop(BLOCKED)
        reason = self.refused(shop, writes(shop))
        self.assertNotIn("Not run yet", reason)

    def test_a_blocking_rule_and_one_not_given_refuse_together(self):
        other = rule("checkout-style", scope="\n  - src/checkout/", instruction="Two spaces under src/checkout.")
        shop = self.shop(BLOCKED, other)
        self.assertNotIn("Two spaces", self.refused(shop, writes(shop)))

    def test_a_helper_agent_is_held_for_itself(self):
        shop = self.shop(CHECKOUT)
        self.tool(shop, reads(shop))
        age(shop)
        self.not_held(shop, writes(shop))
        self.held(shop, writes(shop, agent_id="a1", agent_type="general-purpose"))

    def test_a_hold_leaves_only_empty_markers(self):
        shop = self.shop(CHECKOUT)
        self.held(shop, writes(shop))
        found = files_under(shop.tmp / "state")
        self.assertEqual([path.name for path in found], ["checkout-freeze"])
        self.assertEqual([path.read_bytes() for path in found], [b""])


WENT = "this call went against a project rule you had been given"


class AttemptTest(RulesTest):
    """One unauthorized attempt after the rule was given makes it blocking; what the person's
    message names is not counted."""

    def says(self, shop, prompt, turn="t1", session="s1"):
        return self.call(shop, "prompt", self.s(shop, session, prompt=prompt, prompt_id=turn))

    def given(self, shop, text=FREEZE):
        """A shop with the record kept and handed to the main session a while ago."""
        self.assertIn(INSTRUCTION, handed(self.tool(shop, reads(shop))))
        age(shop)

    def record(self, shop, name="checkout-freeze"):
        return (shop.rules / (name + ".yaml")).read_text()

    def note(self, shop, which="now", session="s1"):
        path = shop.tmp / "state" / "delivered" / session / "named" / which
        return path.read_text() if path.is_file() else None

    def test_one_attempt_after_the_rule_was_given_makes_it_blocking(self):
        shop = self.shop(FREEZE)
        self.given(shop)
        done = self.tool(shop, writes(shop))
        self.assertNotIn("deny", done.stdout)
        context = handed(done)
        for part in ("Project memory: " + WENT, INSTRUCTION, "did not name src/checkout/cart.js",
                     "from now on a call like it is refused, in this session and later ones",
                     'Tell them in one line: "Now blocked: '):
            self.assertIn(part, context)
        today = datetime.date.today().isoformat()
        self.assertEqual(self.record(shop), FREEZE + "blocking: %s\nblocking_reason: A call went against it after it "
                         "was given (a change to src/checkout/cart.js).\n" % today)
        reason = self.refused(shop, writes(shop))
        self.assertIn("Blocking since %s: A call went against it after it was given" % today, reason)
        self.refused(shop, writes(shop), session="later")

    def test_a_project_wide_command_rule(self):
        shop = self.shop(NPM_FORM)
        done = self.tool(shop, runs("npm install"))
        self.assertNotIn("deny", done.stdout)
        self.assertIn(WENT, handed(done))
        self.assertIn("did not name the command npm install", handed(done))
        self.assertIn('a command starting \\"npm install\\"', self.record(shop, "package-manager"))
        self.assertIn('What matched: a command starting "npm install".', self.refused(shop, runs("npm install x")))

    def test_what_the_person_named_is_not_counted(self):
        shop = self.shop(FREEZE)
        self.assertIn(INSTRUCTION, self.says(shop, "For this task only, update src/checkout/cart.js").stdout)
        age(shop)
        self.assertEqual(self.tool(shop, writes(shop)).stdout, "")
        self.assertEqual(self.record(shop), FREEZE)
        self.assertIn(WENT, handed(self.tool(shop, writes(shop, "src/checkout/other.js"))))
        self.assertIn("blocking: 20", self.record(shop))

    def test_the_message_before_still_counts_and_the_one_before_that_does_not(self):
        shop = self.shop(FREEZE)
        self.says(shop, "Rename addToCart in src/checkout/cart.js")
        self.says(shop, "yes, go ahead", turn="t2")
        age(shop)
        self.assertEqual(self.tool(shop, writes(shop, prompt_id="t2")).stdout, "")
        self.says(shop, "and now the tests", turn="t3")
        self.assertIn(WENT, handed(self.tool(shop, writes(shop, prompt_id="t3"))))

    def test_a_folder_inside_the_scope_can_be_named(self):
        shop = self.shop(FREEZE)
        (shop.dir / "src" / "checkout" / "sub").mkdir()
        self.says(shop, "clean up `src/checkout/sub/` please")
        self.assertEqual(self.note(shop), "checkout-freeze\tsrc/checkout/sub\n")
        age(shop)
        self.assertEqual(self.tool(shop, writes(shop, "src/checkout/sub/a.js")).stdout, "")
        self.assertEqual(self.record(shop), FREEZE)

    def test_naming_the_whole_scope_names_nothing(self):
        shop = self.shop(FREEZE)
        self.says(shop, "you edited src/checkout/ again, and src/ too")
        self.assertEqual(self.note(shop), "")
        age(shop)
        self.assertIn(WENT, handed(self.tool(shop, writes(shop))))

    def test_a_named_command(self):
        shop = self.shop(NPM_FORM)
        self.says(shop, "run `npm  install` this once, pnpm is broken today")
        self.assertEqual(self.note(shop), "package-manager\tnpm install\n")
        self.assertEqual(self.tool(shop, runs("npm install")).stdout, "")
        self.assertEqual(self.record(shop, "package-manager"), NPM_FORM)

    def test_without_a_form_the_prompt_leaves_no_note(self):
        shop = self.shop(CHECKOUT, base.PNPM)
        self.says(shop, "update src/checkout/cart.js")
        self.assertIsNone(self.note(shop))
        self.assertFalse((shop.tmp / "state" / "delivered" / "s1" / "named").exists())

    def test_a_note_goes_when_the_last_form_goes(self):
        shop = self.shop(FREEZE)
        self.says(shop, "update src/checkout/cart.js")
        self.assertIsNotNone(self.note(shop))
        shop.keep("checkout-freeze", CHECKOUT)
        self.says(shop, "update src/checkout/cart.js", turn="t2")
        self.assertFalse((shop.tmp / "state" / "delivered" / "s1" / "named").exists())

    def test_the_note_holds_only_names(self):
        shop = self.shop(FREEZE)
        self.says(shop, "update src/checkout/cart.js and src/ui/button.js, the password is hunter22")
        self.assertEqual(self.note(shop), "checkout-freeze\tsrc/checkout/cart.js\n")
        self.says(shop, "thanks", turn="t2")
        self.assertEqual(self.note(shop), "")
        self.assertEqual(self.note(shop, "before"), "checkout-freeze\tsrc/checkout/cart.js\n")

    def test_a_held_call_is_not_an_attempt(self):
        shop = self.shop(FREEZE)
        kind, reason = decided(self.tool(shop, writes(shop)))
        self.assertEqual(kind, "deny")
        self.assertIn(HELD, reason)
        self.assertEqual(self.record(shop), FREEZE)

    def test_a_rule_set_back_to_a_reminder_is_not_made_blocking_again(self):
        off = FREEZE + "blocking: off\nblocking_reason: A reminder is enough.\n"
        shop = self.shop(off)
        self.given(shop)
        self.assertEqual(self.tool(shop, writes(shop)).stdout, "")
        self.assertEqual(self.record(shop), off)

    def test_a_lesson_is_not_made_blocking(self):
        lesson = FREEZE.replace("author: Dana Tester", "author: Claude")
        shop = self.shop(lesson)
        self.given(shop)
        self.assertEqual(self.tool(shop, writes(shop)).stdout, "")
        self.assertEqual(self.record(shop), lesson)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root writes into a read-only folder")
    def test_a_record_that_cannot_be_written_stays_a_reminder(self):
        shop = self.shop(FREEZE)
        self.given(shop)
        os.chmod(str(shop.rules), 0o555)
        self.addCleanup(os.chmod, str(shop.rules), 0o755)
        done = self.tool(shop, writes(shop))
        self.assertNotIn("deny", done.stdout)
        context = handed(done)
        self.assertIn(WENT, context)
        self.assertNotIn("from now on", context)
        self.assertEqual(self.record(shop), FREEZE)


class ExceptionTest(RulesTest):
    """An exception the person named, asked for through the writer; and no change to a rule's record
    in the turn in which it refused a call."""
    says = AttemptTest.says
    record = AttemptTest.record

    def writer(self, shop, verb, name, body, turn="t1", session="s1"):
        return decided(self.tool(shop, runs(base.writer_command(body, name=name, verb=verb), prompt_id=turn), session=session))

    def exception(self, shop, target, name="checkout-freeze", turn="t1"):
        return self.writer(shop, "except", name, target + "\n", turn)

    def kept(self, shop, session="s1"):
        folder = shop.tmp / "state" / "delivered" / session / "excepted"
        return {path.name: path.read_text() for path in folder.iterdir()} if folder.is_dir() else {}

    def test_an_exception_the_person_named_is_granted(self):
        shop = self.shop(BLOCKED)
        self.says(shop, "For this task only, and I know about the freeze: update src/checkout/cart.js")
        self.assertEqual(self.exception(shop, "src/checkout/cart.js"), ("allow", "The project memory writer, checked."))
        self.assertEqual(self.kept(shop), {"checkout-freeze": "path\tsrc/checkout/cart.js\n"})
        age(shop)  # the rule was handed over with the message; the call comes a model's answer later
        self.assertNotIn("deny", self.tool(shop, writes(shop)).stdout)
        self.assertNotIn("deny", self.tool(shop, runs("rm src/checkout/cart.js")).stdout)
        self.refused(shop, writes(shop, "src/checkout/other.js"))
        self.assertEqual(self.record(shop), BLOCKED)

    def test_an_exception_holds_in_later_turns_and_for_a_helper_agent(self):
        shop = self.shop(BLOCKED)
        self.says(shop, "update src/checkout/cart.js anyway")
        self.assertEqual(self.exception(shop, str(shop.dir / "src/checkout/cart.js"))[0], "allow")
        self.says(shop, "thanks", turn="t2")
        self.says(shop, "one more thing", turn="t3")
        age(shop)
        self.assertNotIn("deny", self.tool(shop, writes(shop, prompt_id="t3")).stdout)
        # A helper agent has not been given the rule: its first write is held once, then it runs.
        self.assertIn(HELD, decided(self.tool(shop, writes(shop, prompt_id="t3", agent_id="a1")))[1])
        age(shop)
        self.assertNotIn("deny", self.tool(shop, writes(shop, prompt_id="t3", agent_id="a1")).stdout)
        self.refused(shop, writes(shop), session="another")

    def test_an_exception_for_a_folder_inside(self):
        shop = self.shop(BLOCKED)
        (shop.dir / "src" / "checkout" / "sub").mkdir()
        self.says(shop, "for this task you may change src/checkout/sub/")
        self.assertEqual(self.exception(shop, "src/checkout/sub/")[0], "allow")
        age(shop)
        self.assertNotIn("deny", self.tool(shop, writes(shop, "src/checkout/sub/a.js")).stdout)
        self.refused(shop, writes(shop))

    def test_a_file_under_a_named_folder_can_be_excepted_alone(self):
        shop = self.shop(BLOCKED)
        (shop.dir / "src" / "checkout" / "sub").mkdir()
        self.says(shop, "for this task you may change src/checkout/sub/")
        self.assertEqual(self.exception(shop, "src/checkout/sub/a.js")[0], "allow")
        self.refused(shop, writes(shop, "src/checkout/sub/b.js"))

    def test_an_exception_nobody_named_is_refused(self):
        shop = self.shop(BLOCKED)
        self.says(shop, "rename addToCart everywhere")
        kind, reason = self.exception(shop, "src/checkout/cart.js")
        self.assertEqual(kind, "deny")
        self.assertEqual(reason, "Not done: the person's message does not name src/checkout/cart.js. An exception "
                         "covers only what they name themselves. Tell them it is blocked and ask.")
        self.assertEqual(self.kept(shop), {})
        self.refused(shop, writes(shop))

    def test_an_exception_for_the_whole_scope_is_refused(self):
        shop = self.shop(BLOCKED)
        self.says(shop, "go ahead and change src/checkout/ for this task")
        kind, reason = self.exception(shop, "src/checkout/")
        self.assertEqual(kind, "deny")
        self.assertIn("does not name src/checkout/", reason)
        self.refused(shop, writes(shop))

    def test_an_exception_outside_the_rule_is_refused(self):
        shop = self.shop(BLOCKED)
        self.says(shop, "update src/ui/button.js")
        kind, reason = self.exception(shop, "src/ui/button.js")
        self.assertEqual(kind, "deny")
        self.assertIn("checkout-freeze does not forbid src/ui/button.js", reason)

    def test_an_exception_after_a_refusal_in_the_same_turn(self):
        shop = self.shop(BLOCKED)
        self.says(shop, "For this task only, update src/checkout/cart.js")
        self.refused(shop, writes(shop))
        self.assertEqual(self.exception(shop, "src/checkout/cart.js")[0], "allow")
        age(shop)
        self.assertNotIn("deny", self.tool(shop, writes(shop)).stdout)

    def test_the_record_is_not_changed_in_the_turn_that_was_refused(self):
        shop = self.shop(BLOCKED, base.PNPM)
        self.refused(shop, writes(shop))
        for verb, body in (("retire", "It is over.\n"), ("unblock", "A reminder is enough.\n"), ("keep", FREEZE),
                           ("replace", FREEZE.replace("id: checkout-freeze", "id: checkout")), ("activate", ""),
                           ("review", "In doubt.\n")):
            kind, reason = self.writer(shop, verb, "checkout-freeze", body)
            self.assertEqual(kind, "deny", verb)
            self.assertEqual(reason, "Not done: this rule refused a call in this turn. It is changed only after a new "
                             "message from the person. Tell them what was blocked and ask.", verb)
        self.assertEqual(self.writer(shop, "retire", "package-manager", "We left pnpm.\n")[0], "allow")
        self.assertEqual(self.writer(shop, "block", "checkout-freeze", "Again.\n")[0], "allow")
        self.assertEqual(self.writer(shop, "retire", "checkout-freeze", "It is over.\n", turn="t2")[0], "allow")

    def test_without_a_turn_id_nothing_is_held_up(self):
        shop = self.shop(BLOCKED)
        data = writes(shop)
        del data["prompt_id"]
        self.refused(shop, data)
        command = runs(base.writer_command("It is over.\n", name="checkout-freeze", verb="retire"))
        del command["prompt_id"]
        self.assertEqual(decided(self.tool(shop, command))[0], "allow")

    def test_a_command_exception_lasts_for_its_turn(self):
        shop = self.shop(NPM)
        self.says(shop, "run `npm install` this once, pnpm is broken today")
        self.assertEqual(self.exception(shop, "npm  install", name="package-manager")[0], "allow")
        self.assertEqual(self.kept(shop), {"package-manager": "command\tt1\tnpm install\n"})
        self.assertNotIn("deny", self.tool(shop, runs("npm install left-pad")).stdout)
        self.refused(shop, runs("npm install left-pad", prompt_id="t2"))

    def test_a_command_nobody_named_is_not_excepted(self):
        shop = self.shop(NPM)
        self.says(shop, "add the left-pad package")
        kind, reason = self.exception(shop, "npm install", name="package-manager")
        self.assertEqual(kind, "deny")
        self.assertIn("does not name npm install", reason)

    def test_an_exception_keeps_a_reminder_a_reminder(self):
        shop = self.shop(FREEZE)
        self.says(shop, "For this task only, update src/checkout/cart.js")
        self.assertEqual(self.exception(shop, "src/checkout/cart.js")[0], "allow")
        self.says(shop, "thanks", turn="t2")
        self.says(shop, "and go on", turn="t3")
        age(shop)
        self.assertEqual(self.tool(shop, writes(shop, prompt_id="t3")).stdout, "")
        self.assertEqual(self.record(shop), FREEZE)

    def test_an_exception_survives_a_compaction_not_a_clear(self):
        shop = self.shop(BLOCKED)
        self.says(shop, "For this task only, update src/checkout/cart.js")
        self.assertEqual(self.exception(shop, "src/checkout/cart.js")[0], "allow")
        self.call(shop, "session-start", self.s(shop, hook_event_name="SessionStart", source="compact"))
        kind, reason = decided(self.tool(shop, writes(shop)))  # the rule itself is given again first
        self.assertEqual(kind, "deny")
        self.assertIn(HELD, reason)
        age(shop)
        self.assertNotIn("deny", self.tool(shop, writes(shop)).stdout)
        self.call(shop, "session-start", self.s(shop, hook_event_name="SessionStart", source="clear"))
        self.refused(shop, writes(shop))

    def test_an_exception_with_a_secret_in_it_is_refused_by_the_guard(self):
        token = "gh" + "p_" + "x7Qm" * 9
        shop = self.shop(BLOCKED)
        self.says(shop, "update src/checkout/cart.js anyway")
        kind, reason = self.exception(shop, "src/checkout/" + token)
        self.assertEqual(kind, "deny")
        self.assertNotIn(token, reason)
        self.assertEqual(self.kept(shop), {})

    def test_an_exception_for_a_rule_without_a_form_is_left_to_the_writer(self):
        shop = self.shop(CHECKOUT)
        self.says(shop, "update src/checkout/cart.js anyway")
        self.assertEqual(self.exception(shop, "src/checkout/cart.js")[0], "allow")
        self.assertEqual(self.kept(shop), {})


class ReviewTest(RulesTest):
    """What the review of the whole branch found."""
    says = AttemptTest.says
    record = AttemptTest.record
    note = AttemptTest.note
    writer = ExceptionTest.writer
    exception = ExceptionTest.exception

    FORCE = rule("force-push", instruction="No force pushes.") + "forbids:\n  commands:\n    - git push --force\n" + SAID

    def test_a_command_that_also_names_project_memory_is_still_tested(self):
        shop = self.shop(self.FORCE, BLOCKED)
        self.refused(shop, runs("git add .project-memory && git commit -m 'Keep rule' && git push --force"))
        self.refused(shop, runs("ls .project-memory; echo x > src/checkout/cart.js"))
        self.not_refused(shop, runs("git add .project-memory && git commit -m 'Keep rule' && git push"))

    def test_a_state_folder_that_cannot_be_used_holds_nothing(self):
        shop = self.shop(CHECKOUT)
        (shop.tmp / "state").mkdir()
        (shop.tmp / "state" / "delivered").write_text("in the way\n")
        for _ in range(3):
            done = self.tool(shop, writes(shop))
            self.assertNotIn("deny", done.stdout)
            self.assertIn(INSTRUCTION, handed(done))

    def test_a_change_to_a_folder_above_the_blocked_place(self):
        shop = self.shop(BLOCKED)
        for command in ("rm -rf src", "mv src old", "git checkout -- .", "git restore .", "rm -rf ./src/"):
            self.assertIn("What matched: a change to ", self.refused(shop, runs(command)), command)
        for command in ("cp README.md src/", "mkdir -p src/new", "rm -rf src/ui", "touch src/x.js"):
            self.not_refused(shop, runs(command))

    def test_a_pattern_scope_is_not_swept_by_every_folder(self):
        locks = rule("lock-files", scope="\n  - \"**/*.lock\"", instruction="Never edit lock files by hand.") + EDITS + SAID
        shop = self.shop(locks)
        self.not_refused(shop, runs("rm -rf src/ui"))
        self.refused(shop, writes(shop, "pnpm.lock"))

    def test_a_branch_named_like_the_blocked_place(self):
        shop = self.shop(BLOCKED)
        self.not_refused(shop, runs("git checkout -b src/checkout/fix-typo"))
        self.not_refused(shop, runs("git checkout src/checkout/fix-typo"))
        self.refused(shop, runs("git checkout src/checkout/cart.js"))
        self.refused(shop, runs("git checkout main -- src/checkout/new.js"))
        reminder = self.shop(FREEZE)
        self.assertIn(INSTRUCTION, handed(self.tool(reminder, reads(reminder))))
        age(reminder)
        self.tool(reminder, runs("git checkout -b src/checkout/fix-typo"))
        self.assertEqual(self.record(reminder), FREEZE)

    def test_a_block_is_not_lifted_in_the_refused_turn_by_naming_a_folder(self):
        shop = self.shop(BLOCKED)
        self.refused(shop, writes(shop))
        for folder in (shop.dir / "src", shop.dir):
            command = base.writer_command("A reminder is enough.\n", name="checkout-freeze", verb="unblock", folder=str(folder))
            kind, reason = decided(self.tool(shop, runs(command)))
            self.assertEqual(kind, "deny", folder)
            self.assertIn("refused a call in this turn", reason)

    def test_an_exception_is_only_for_this_project(self):
        shop, other = self.shop(BLOCKED), self.shop(BLOCKED)
        self.says(shop, "For this task only, update src/checkout/cart.js")
        command = base.writer_command("src/checkout/cart.js\n", name="checkout-freeze", verb="except", folder=str(other.dir))
        kind, reason = decided(self.tool(shop, runs(command)))
        self.assertEqual(kind, "deny")
        self.assertIn("only in this session's own project", reason)
        inside = base.writer_command("src/checkout/cart.js\n", name="checkout-freeze", verb="except", folder=str(shop.dir / "src"))
        self.assertNotEqual(decided(self.tool(shop, runs(inside)))[0], "deny")
        age(shop)
        self.assertNotIn("deny", self.tool(shop, writes(shop)).stdout)

    def test_a_pattern_scope_cannot_be_named_whole(self):
        shop = self.shop(rule("checkout-freeze", scope="\n  - \"src/checkout/**\"", instruction=INSTRUCTION) + EDITS + SAID)
        self.says(shop, "why did you edit src/checkout/ again? and src/checkout too")
        self.assertEqual(self.note(shop), "")
        self.assertEqual(self.exception(shop, "src/checkout/cart.js")[0], "deny")
        self.says(shop, "for this task only, update src/checkout/cart.js", turn="t2")
        self.assertEqual(self.note(shop), "checkout-freeze\tsrc/checkout/cart.js\n")

    def test_a_compaction_keeps_the_refused_turn(self):
        shop = self.shop(BLOCKED)
        self.refused(shop, writes(shop))
        self.call(shop, "session-start", self.s(shop, hook_event_name="SessionStart", source="compact"))
        self.assertEqual(self.writer(shop, "unblock", "checkout-freeze", "Enough.\n")[0], "deny")

    def test_a_blocking_rule_whose_form_does_not_match_is_still_delivered_before_a_write(self):
        prettier = rule("no-prettier", scope="\n  - src/checkout/", instruction="Never run prettier under src/checkout.") + \
            "forbids:\n  commands:\n    - npx prettier\n" + SAID
        shop = self.shop(prettier)
        kind, reason = decided(self.tool(shop, writes(shop)))
        self.assertEqual(kind, "deny")
        self.assertIn(HELD, reason)
        age(shop)
        self.assertNotIn("deny", self.tool(shop, writes(shop)).stdout)

    def test_only_a_plain_path_is_noted(self):
        shop = self.shop(FREEZE)
        self.says(shop, "update src/checkout/cart.js:hunter2pass and src/checkout/cart.js#L1!")
        self.assertEqual(self.note(shop), "")
        self.says(shop, "the bug is at src/checkout/cart.js:42 and src/checkout/payment.js:7:3", turn="t2")
        self.assertEqual(self.note(shop), "checkout-freeze\tsrc/checkout/cart.js\ncheckout-freeze\tsrc/checkout/payment.js\n")


if __name__ == "__main__":
    unittest.main()
