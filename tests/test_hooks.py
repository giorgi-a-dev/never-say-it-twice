#!/usr/bin/env python3
"""Tests for solution/hooks/, the hooks that bring the kept rules back.

Run: python3 tests/test_hooks.py

Each test builds the throwaway shop project from make-fixture.sh, keeps records in its
.project-memory/, and runs `sh run.sh <event>` the way Claude Code would: the hook's JSON on
standard input, the project folder in CLAUDE_PROJECT_DIR, a state folder in CLAUDE_PLUGIN_DATA.
It reads what the hook printed and what it left on disk. No model is involved.
It starts many processes, so on a slow drive it takes a few minutes.
"""
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

from test_check_rules import ENV, HUGE, REPO, Shop, huge_retired
from test_recall import rule, under

HOOKS = REPO / "solution" / "hooks"
RUN = HOOKS / "run.sh"
SH = shutil.which("sh")  # by its full path, so a test can give the hook a PATH without it
sys.path.insert(0, str(HOOKS))
import hook as adapter  # noqa: E402  (hook.py; "hook" is the runner below)

INSTRUCTION = "Do not modify anything under src/checkout."
CHECKOUT = rule("checkout-freeze", scope="\n  - src/checkout/", instruction=INSTRUCTION,
                expiration="type: branch_merged\nbranch: feature/checkout-redesign\ntarget: main")
PNPM = rule("package-manager", instruction="Use pnpm.")
DATED = rule("old-freeze", instruction="Freeze everything.", expiration="type: date\ndate: 2026-11-30")

# Made-up secrets, built at run time by joining pieces (./check looks for whole ones in the repo).
TOKEN = "gh" + "p_" + "x7Qm" * 9
PW = "my" + "Little" + "Cat"
BLOB = "aB3dE5fG7hJ9kL1mN3pQ5rS7tU9v"

WRITER = REPO / "solution" / "skills" / "remember" / "memory.sh"


def writer_command(body, launcher=WRITER, name="some-id", folder=None, verb="keep"):
    """The writer's own call, the way the remember skill makes it: the record in a quoted heredoc,
    and the project folder after the name when one is given."""
    name = '%s "%s"' % (name, folder) if folder else name
    return "sh \"%s\" %s %s <<'EOF'\n%sEOF\n" % (launcher, verb, name, body)


def decided(done):
    """(permissionDecision, permissionDecisionReason) of a tool reply; ("", "") when there is none."""
    if not done.stdout.strip():
        return ("", "")
    output = json.loads(done.stdout)["hookSpecificOutput"]
    return (output.get("permissionDecision", ""), output.get("permissionDecisionReason", ""))

# What the machine running the tests may have set for its own Claude Code session.
OWN = ("CLAUDE_PROJECT_DIR", "CLAUDE_PLUGIN_DATA", "CLAUDE_PLUGIN_ROOT")


def environment(shop, state=None, env=None):
    """The hook's environment: the shop as the project, state (default: shop.tmp/'state') as plugin data.
    env changes it further; a value of None takes the variable away."""
    full = {key: value for key, value in ENV.items() if key not in OWN}
    full.update(CLAUDE_PROJECT_DIR=str(shop.dir), CLAUDE_PLUGIN_DATA=str(state or shop.tmp / "state"))
    for key, value in (env or {}).items():
        if value is None:
            full.pop(key, None)
        else:
            full[key] = value
    return full


def as_input(data):
    return data if isinstance(data, str) else json.dumps(data)


def hook(shop, event, data, state=None, env=None, cwd=None, run=RUN):
    """Runs `sh run.sh <event>` with data as JSON on stdin (a str is sent as it is).
    CLAUDE_PROJECT_DIR is the shop, CLAUDE_PLUGIN_DATA is state (default: shop.tmp/'state'). Returns the process."""
    return subprocess.run([SH, str(run), event], input=as_input(data), capture_output=True, text=True,
                          env=environment(shop, state, env), cwd=str(cwd or shop.dir))


def handed(done):
    """The additionalContext of a tool or helper-start reply; "" when stdout is empty."""
    if not done.stdout.strip():
        return ""
    return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]


def files_under(folder):
    return {path for path in pathlib.Path(folder).rglob("*") if path.is_file() and ".git" not in path.parts}


START = "Directory-specific rules will be provided"  # the closing lines every start text ends with


class HookTest(unittest.TestCase):
    maxDiff = None

    def shop(self, *records):
        shop = Shop(self)
        for text in records:
            shop.keep(text.split("\n", 1)[0][len("id: "):], text)
        return shop

    def s(self, shop, session="s1", **more):
        return dict({"session_id": session, "cwd": str(shop.dir)}, **more)

    def call(self, shop, event, data, **kwargs):
        done = hook(shop, event, data, **kwargs)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("Traceback", done.stdout)
        return done

    def start(self, shop, source="startup", session="s1", **kwargs):
        return self.call(shop, "session-start", self.s(shop, session, hook_event_name="SessionStart", source=source),
                         **kwargs)

    def tool(self, shop, name, tool_input, session="s1", **more):
        kwargs = {key: more.pop(key) for key in ("state", "env", "cwd", "run") if key in more}
        data = self.s(shop, session, hook_event_name="PreToolUse", tool_name=name, tool_input=tool_input, **more)
        return self.call(shop, "tool", data, **kwargs)

    def read(self, shop, path="src/checkout/cart.js", **more):
        return self.tool(shop, "Read", {"file_path": str(shop.dir / path)}, **more)

    def assert_handed(self, done):
        context = handed(done)
        self.assertIn(INSTRUCTION, context)
        self.assertIn("Project rules for where you are working:", context)

    def assert_held(self, done):
        """A write into the rule's scope before the rule was handed over: withheld once, with the rule
        as the reason (the tests of the hold itself are in test_hooks_rules.py)."""
        kind, reason = decided(done)
        self.assertEqual(kind, "deny")
        self.assertIn("Not run yet: project rules apply here that you had not been given.", reason)
        self.assertIn(INSTRUCTION, reason)

    # --- Session start ---

    def test_session_start_checks_then_loads(self):
        shop = self.shop(DATED, PNPM)
        done = self.start(shop)
        self.assertIn("Use pnpm.", done.stdout)
        self.assertIn("Since the last session:", done.stdout)
        self.assertTrue((shop.retired / "old-freeze.yaml").exists())
        self.assertNotIn("Freeze everything.", under(done.stdout, "Project-wide rules:"))

    def test_session_start_without_a_store(self):
        shop = self.shop()
        done = self.start(shop)
        self.assertIn(START, done.stdout)
        self.assertFalse((shop.dir / ".project-memory").exists())

    def test_a_slow_check_still_lets_session_start_print(self):
        # Eight rules that end on a merge, each costing several git calls, with git made slow: checked
        # to the end, they take longer than the hook's timeout.
        shop = self.shop(PNPM, *[CHECKOUT.replace("id: checkout-freeze", "id: freeze-%d" % number) for number in range(8)])
        before = {path.name: path.read_bytes() for path in shop.rules.iterdir()}
        slow = shop.tmp / "slow-bin"
        slow.mkdir()
        (slow / "git").write_text("#!/bin/sh\nsleep 0.5\nexec %s \"$@\"\n" % shutil.which("git"))
        (slow / "git").chmod(0o755)
        began = time.monotonic()
        done = self.start(shop, env={"PATH": "%s:%s" % (slow, os.environ["PATH"])})
        took = time.monotonic() - began
        self.assertLess(took, 25, "the hook's own timeout is 30 s")
        self.assertIn("Use pnpm.", under(done.stdout, "Project-wide rules:"))
        self.assertIn("were not checked", done.stdout)
        self.assertIn("still apply as recorded", done.stdout)
        self.assertEqual({path.name: path.read_bytes() for path in shop.rules.iterdir()}, before)

    def test_resume_prints_only_what_changed(self):
        shop = self.shop(PNPM)
        self.assertEqual(self.start(shop, "resume").stdout, "")

    def test_resume_tells_what_ended(self):
        shop = self.shop(DATED)
        done = self.start(shop, "resume")
        self.assertIn("Since this session began:", done.stdout)
        self.assertIn("old-freeze", done.stdout)
        self.assertNotIn(START, done.stdout)
        self.assertNotIn("systemMessage", done.stdout)

    # --- The person is shown what was retired ---

    NOTICE = "Retired: Freeze everything. (The date 2026-11-30 was reached.)"

    def prompt(self, shop, text="hello", session="s1", **kwargs):
        data = self.s(shop, session, hook_event_name="UserPromptSubmit", prompt=text)
        return self.call(shop, "prompt", data, **kwargs)

    def markers(self, shop, session="s1"):
        folder = shop.tmp / "state" / "delivered" / session / "retired"
        return sorted(path.name for path in folder.iterdir()) if folder.is_dir() else []

    def test_a_retirement_is_shown_at_the_next_message_once(self):
        shop = self.shop(DATED, PNPM)
        done = self.start(shop)
        self.assertIn("Retirement notifications are handled by the plugin. Do not announce them separately.", done.stdout)
        self.assertNotIn("systemMessage", done.stdout)
        self.assertEqual(self.markers(shop), ["old-freeze.yaml"])
        self.assertEqual(json.loads(self.prompt(shop).stdout), {"systemMessage": self.NOTICE})
        self.assertEqual(self.markers(shop), [])
        self.assertEqual(self.prompt(shop).stdout, "")

    def test_the_state_holds_names_only(self):
        shop = self.shop(DATED)
        self.start(shop)
        self.assertEqual(self.markers(shop), ["old-freeze.yaml"])
        for path in files_under(shop.tmp / "state"):
            self.assertEqual(path.read_bytes(), b"", path)

    def test_nothing_retired_shows_nothing(self):
        shop = self.shop(PNPM)
        self.start(shop)
        self.assertEqual(self.markers(shop), [])
        self.assertEqual(self.prompt(shop).stdout, "")

    def test_a_resume_adds_to_what_is_waiting(self):
        shop = self.shop(DATED)
        self.start(shop)
        shop.keep("second", DATED.replace("old-freeze", "second").replace("Freeze everything.", "Second rule."))
        self.assertNotIn("systemMessage", self.start(shop, "resume").stdout)
        self.assertEqual(self.markers(shop), ["old-freeze.yaml", "second.yaml"])
        message = json.loads(self.prompt(shop).stdout)["systemMessage"]
        self.assertEqual(message.splitlines(), [self.NOTICE, "Retired: Second rule. (The date 2026-11-30 was reached.)"])

    def test_a_compaction_keeps_what_is_waiting_and_another_session_does_not_see_it(self):
        shop = self.shop(DATED)
        self.start(shop)
        self.start(shop, "compact")
        self.assertEqual(self.markers(shop), ["old-freeze.yaml"])
        self.assertEqual(self.prompt(shop, session="s2").stdout, "")
        self.assertIn(self.NOTICE, self.prompt(shop).stdout)

    def test_the_notice_goes_beside_what_the_prompt_hands_over(self):
        shop = self.shop(DATED, CHECKOUT)
        self.start(shop)
        plain = self.prompt(shop, "Look at src/checkout/cart.js", session="other").stdout.rstrip("\n")
        self.assertIn(INSTRUCTION, plain)
        answer = json.loads(self.prompt(shop, "Look at src/checkout/cart.js").stdout)
        self.assertEqual(answer["systemMessage"], self.NOTICE)
        self.assertEqual(answer["hookSpecificOutput"], {"hookEventName": "UserPromptSubmit", "additionalContext": plain})

    def test_a_record_gone_from_retired_is_named_by_its_file(self):
        shop = self.shop(DATED)
        self.start(shop)
        (shop.retired / "old-freeze.yaml").unlink()
        self.assertEqual(json.loads(self.prompt(shop).stdout),
                         {"systemMessage": "Retired: old-freeze.yaml (see .project-memory/retired/)"})
        self.assertEqual(self.markers(shop), [])

    def test_a_secret_in_a_retired_record_is_not_shown(self):
        shop = self.shop(DATED)
        self.start(shop)
        path = shop.retired / "old-freeze.yaml"
        path.write_text(path.read_text().replace("Freeze everything.", "Freeze it, the token is " + TOKEN))
        message = json.loads(self.prompt(shop).stdout)["systemMessage"]
        self.assertNotIn(TOKEN, message)
        self.assertTrue(message.startswith("Retired: "))
        self.assertNotIn(TOKEN, path.read_text())

    def test_without_a_usable_state_folder_nothing_breaks(self):
        shop = self.shop(DATED, PNPM)
        blocked = shop.tmp / "a-file"
        blocked.write_text("not a folder")
        done = self.start(shop, state=blocked)
        self.assertIn("Use pnpm.", done.stdout)
        self.assertTrue((shop.retired / "old-freeze.yaml").exists())
        self.assertEqual(self.prompt(shop, state=blocked).stdout, "")
        # The plugin cannot show it, so Claude is asked to tell the person, as before the hooks did.
        self.assertIn("Begin your first reply with one line per retired rule", done.stdout)
        self.assertNotIn("handled by the plugin", done.stdout)

    def test_a_resume_without_a_usable_state_folder_asks_claude_too(self):
        shop = self.shop(DATED)
        blocked = shop.tmp / "a-file"
        blocked.write_text("not a folder")
        done = self.start(shop, "resume", state=blocked)
        self.assertIn("Begin your next reply with one line per retired rule", done.stdout)
        self.assertNotIn("handled by the plugin", done.stdout)

    def test_session_start_cleans_before_loading(self):
        shop = self.shop(PNPM)
        path = shop.keep("staging", rule("staging", instruction="Call staging with " + TOKEN + " in the header."))
        done = self.start(shop)
        self.assertNotIn(TOKEN, done.stdout)
        self.assertIn("Call staging with (secret removed) in the header.", under(done.stdout, "Project-wide rules:"))
        self.assertIn(".project-memory/rules/staging.yaml: a value that looked like a secret was removed", done.stdout)
        self.assertIn("stays in git history", done.stdout)
        text = path.read_text()
        self.assertNotIn(TOKEN, text)
        self.assertIn("(secret removed)", text)
        self.assertIn("status: needs-review", text)

    def test_session_start_tells_a_resume_what_was_cleaned(self):
        shop = self.shop(PNPM)
        shop.keep("staging", rule("staging", instruction="Call staging with " + TOKEN + " in the header."))
        done = self.start(shop, "resume")
        self.assertNotIn(TOKEN, done.stdout)
        self.assertIn("Since this session began:", done.stdout)
        self.assertIn(".project-memory/rules/staging.yaml: a value that looked like a secret was removed", done.stdout)
        self.assertNotIn(START, done.stdout)

    def test_session_start_holds_back_what_cannot_be_checked(self):
        shop = self.shop(PNPM)
        shop.keep("huge", rule("huge", instruction="Big rule.") + "# " + "x" * (1024 * 1024) + "\n")
        done = self.start(shop)
        self.assertIn("Use pnpm.", done.stdout)
        self.assertNotIn("Big rule.", done.stdout)
        self.assertIn(".project-memory/rules/huge.yaml could not be checked", done.stdout)

    def test_session_start_leaves_a_record_the_sweep_could_not_check_alone(self):
        shop = self.shop(PNPM)
        path = shop.keep("huge", huge_retired(TOKEN))
        before = path.read_bytes()
        for source in ("startup", "resume"):
            done = self.start(shop, source)
            self.assertNotIn(TOKEN, done.stdout)
            self.assertNotIn("Retired huge", done.stdout)
            self.assertIn("- %s could not be checked and is not shown" % HUGE, done.stdout)
            self.assertEqual(path.read_bytes(), before)
            self.assertFalse((shop.retired / "huge.yaml").exists())

    def test_session_start_when_the_sweep_fails(self):
        shop = self.shop(PNPM, CHECKOUT)
        plugin, imported = self.broken_guard_plugin(shop)
        for source in ("startup", "resume"):
            done = self.start(shop, source, run=plugin / "hooks" / "run.sh")
            self.assertEqual(done.stdout, adapter.FAILED_SWEEP + "\n")
            self.assertEqual(done.stderr, "")
        self.assertTrue(imported.exists())

    # --- Tool calls ---

    def test_read_inside_a_scope_hands_the_rule_over_once(self):
        shop = self.shop(CHECKOUT)
        first = self.read(shop)
        reply = json.loads(first.stdout)
        self.assertEqual(reply["hookSpecificOutput"]["hookEventName"], "PreToolUse")
        self.assertIn(INSTRUCTION, reply["hookSpecificOutput"]["additionalContext"])
        self.assertNotIn("permissionDecision", first.stdout)
        self.assertEqual(self.read(shop).stdout, "")

    def test_read_elsewhere_hands_nothing_over(self):
        shop = self.shop(CHECKOUT)
        self.assertEqual(self.read(shop, "src/ui/button.js").stdout, "")

    def test_write_edit_and_notebook_paths(self):
        shop = self.shop(CHECKOUT)
        calls = [("Write", {"file_path": str(shop.dir / "src/checkout/new.js"), "content": "x"}),
                 ("Edit", {"file_path": str(shop.dir / "src/checkout/cart.js"), "old_string": "a", "new_string": "b"}),
                 ("NotebookEdit", {"notebook_path": str(shop.dir / "src/checkout/n.ipynb"), "new_source": "x"})]
        for number, (name, tool_input) in enumerate(calls):
            self.assert_held(self.tool(shop, name, tool_input, session="w%d" % number))

    def test_glob_and_grep(self):
        shop = self.shop(CHECKOUT)
        calls = [("Glob", {"pattern": "src/checkout/**/*.js"}, True),
                 ("Glob", {"pattern": "**/*.js"}, False),
                 ("Grep", {"pattern": "x", "path": "src/checkout"}, True),
                 ("Grep", {"pattern": "x"}, False),
                 ("Grep", {"pattern": "x", "path": "src"}, False),
                 ("Grep", {"pattern": "x", "path": "src", "glob": "checkout/*.js"}, True),
                 ("Grep", {"pattern": "x", "glob": "src/checkout/*.js"}, True),
                 ("Grep", {"pattern": "x", "glob": "*.js"}, False)]
        for number, (name, tool_input, expected) in enumerate(calls):
            done = self.tool(shop, name, tool_input, session="g%d" % number)
            if expected:
                self.assert_handed(done)
            else:
                self.assertEqual(done.stdout, "", tool_input)

    def test_bash_that_names_the_scope(self):
        shop = self.shop(CHECKOUT)
        self.assert_held(self.tool(shop, "Bash", {"command": "sed -i s/a/b/ src/checkout/cart.js"}, session="b1"))
        self.assert_handed(self.tool(shop, "Bash", {"command": "wc -l src/checkout/cart.js"}, session="b3"))
        self.assertEqual(self.tool(shop, "Bash", {"command": "ls src/ui"}, session="b2").stdout, "")

    def test_working_from_inside_a_scope(self):
        shop = self.shop(CHECKOUT)
        checkout, src = shop.dir / "src" / "checkout", shop.dir / "src"
        calls = [(checkout, "Glob", {"pattern": "**/*.js"}), (checkout, "Grep", {"pattern": "addToCart"}),
                 (checkout, "Bash", {"command": "rm cart.js"}), (src, "Bash", {"command": "sed -i s/a/b/ checkout/cart.js"})]
        for number, (where, name, tool_input) in enumerate(calls):
            done = self.call(shop, "tool", {"session_id": "in%d" % number, "cwd": str(where), "tool_name": name,
                                            "tool_input": tool_input}, cwd=where)
            (self.assert_held if name == "Bash" else self.assert_handed)(done)
        for number, (name, tool_input) in enumerate([("Bash", {"command": "rm button.js"}), ("Grep", {"pattern": "x"})]):
            done = self.call(shop, "tool", {"session_id": "out%d" % number, "cwd": str(src / "ui"), "tool_name": name,
                                            "tool_input": tool_input}, cwd=src / "ui")
            self.assertEqual(done.stdout, "", tool_input)

    def test_clear_and_compact_hand_over_again(self):
        shop = self.shop(CHECKOUT)
        self.assert_handed(self.read(shop))
        self.start(shop, "compact")
        self.assert_handed(self.read(shop))
        self.start(shop, "clear")
        self.assert_handed(self.read(shop))

    def test_resume_keeps_the_delivered_list(self):
        shop = self.shop(CHECKOUT)
        self.assert_handed(self.read(shop))
        self.start(shop, "resume")
        self.assertEqual(self.read(shop).stdout, "")

    def test_a_helper_agent_has_its_own_list(self):
        shop = self.shop(CHECKOUT)
        self.assert_handed(self.read(shop))
        self.assert_handed(self.read(shop, agent_id="a1", agent_type="general-purpose"))
        self.assertEqual(self.read(shop, agent_id="a1", agent_type="general-purpose").stdout, "")

    # --- Prompts ---

    def test_prompt_that_names_a_path(self):
        shop = self.shop(CHECKOUT)
        done = self.call(shop, "prompt", self.s(shop, prompt="rename addToCart in src/checkout/cart.js"))
        self.assertTrue(done.stdout.startswith("Project rules for paths this request names:"))
        self.assertIn(INSTRUCTION, done.stdout)
        self.assertEqual(self.read(shop).stdout, "")

    def test_prompt_that_names_no_path(self):
        shop = self.shop(CHECKOUT)
        self.assertEqual(self.call(shop, "prompt", self.s(shop, prompt="make the button blue")).stdout, "")

    def test_the_prompt_is_stored_nowhere(self):
        shop = self.shop(CHECKOUT)
        self.call(shop, "prompt", self.s(shop, prompt="src/checkout zebra-4471-quagga"))
        for path in files_under(shop.tmp):
            self.assertNotIn(b"zebra-4471-quagga", path.read_bytes(), path)

    # --- Helper agents ---

    def test_helper_start_gets_the_start_text(self):
        shop = self.shop(PNPM, CHECKOUT, rule("deploy", applies_when="deploying to production",
                                              instruction="Do not deploy."))
        done = self.call(shop, "helper-start", self.s(shop, hook_event_name="SubagentStart", agent_id="a1",
                                                      agent_type="general-purpose"))
        reply = json.loads(done.stdout)
        self.assertEqual(reply["hookSpecificOutput"]["hookEventName"], "SubagentStart")
        context = handed(done)
        self.assertIn("Use pnpm.", context)
        self.assertIn("deploying to production", context)
        self.assertNotIn(INSTRUCTION, context)
        self.assertNotIn("Since the last session:", context)

    def helper_start(self, shop, **kwargs):
        return self.call(shop, "helper-start", self.s(shop, hook_event_name="SubagentStart", agent_id="a1",
                                                      agent_type="general-purpose"), **kwargs)

    def test_helper_start_cleans_first(self):
        shop = self.shop(PNPM)
        path = shop.keep("staging", rule("staging", instruction="Call staging with " + TOKEN + " in the header."))
        shop.keep("huge", rule("huge", instruction="Big rule.") + "# " + "x" * (1024 * 1024) + "\n")
        context = handed(self.helper_start(shop))
        self.assertNotIn(TOKEN, context)
        self.assertIn("Call staging with (secret removed) in the header.", context)
        self.assertNotIn("Big rule.", context)
        self.assertNotIn("huge", context)
        self.assertNotIn(TOKEN, path.read_text())

    def test_helper_start_passes_over_a_record_linked_out_of_the_store(self):
        # The sweep passes links over, so the loader must not follow one out of the store either.
        shop = self.shop()
        outside = shop.tmp / "linked-rule.yaml"
        outside.write_text(rule("linked", instruction="Call staging with " + TOKEN + " in the header."))
        shop.rules.mkdir(parents=True, exist_ok=True)
        (shop.rules / "linked.yaml").symlink_to(outside)
        done = self.helper_start(shop)
        self.assertNotIn(TOKEN, done.stdout + done.stderr)
        self.assertNotIn("Call staging", handed(done))
        shop.keep("package-manager", PNPM)  # with a file the sweep checks, too
        done = self.helper_start(shop)
        self.assertNotIn(TOKEN, done.stdout + done.stderr)
        self.assertIn("Use pnpm.", handed(done))
        self.assertIn(TOKEN, outside.read_text())

    def test_helper_start_when_the_sweep_fails(self):
        shop = self.shop(PNPM)
        plugin, _ = self.broken_guard_plugin(shop)
        done = self.helper_start(shop, run=plugin / "hooks" / "run.sh")
        self.assertEqual(json.loads(done.stdout)["hookSpecificOutput"]["hookEventName"], "SubagentStart")
        self.assertEqual(handed(done), adapter.FAILED_SWEEP)
        self.assertEqual(done.stderr, "")

    # --- The end of a turn ---

    def stop(self, shop, active=False, **kwargs):
        return self.call(shop, "stop", self.s(shop, hook_event_name="Stop", stop_hook_active=active,
                                              transcript_path=str(shop.tmp / "transcript.jsonl")), **kwargs)

    def test_stop_cleans_and_asks_once(self):
        shop = self.shop(PNPM)
        path = shop.rules / "staging.yaml"
        dirty = rule("staging", instruction="Call staging with " + TOKEN + " in the header.")
        path.write_text(dirty)  # the way a shell command that did not name the store would
        done = self.stop(shop)
        self.assertEqual(json.loads(done.stdout), {"decision": "block", "reason": adapter.STOP_REASON
                                                   % ".project-memory/rules/staging.yaml"})
        self.assertNotIn(TOKEN, done.stdout)
        self.assertNotIn(TOKEN, path.read_text())
        self.assertIn("(secret removed)", path.read_text())
        path.write_text(dirty)
        done = self.stop(shop, active=True)
        self.assertEqual(done.stdout, "")
        self.assertNotIn(TOKEN, path.read_text())

    def test_a_value_with_words_after_it_is_cleaned_at_stop_and_at_session_start(self):
        # Once the value is out, the words after it read as a value of their own: the hooks must
        # still take the value out of the file.
        sentence = "The staging password is " + PW + ", user: deployBot."
        for event in ("stop", "session-start"):
            with self.subTest(event=event):
                shop = self.shop(PNPM)
                path = shop.keep("staging", rule("staging", instruction=sentence))
                done = self.stop(shop) if event == "stop" else self.start(shop)
                self.assertNotIn(PW, done.stdout)
                self.assertIn(".project-memory/rules/staging.yaml", done.stdout)
                self.assertNotIn("could not be checked", done.stdout)
                text = path.read_text()
                self.assertNotIn(PW, text)
                self.assertIn("The staging password is (secret removed), user: deployBot.", text)
                self.assertIn("status: needs-review", text)

    def test_stop_names_only_the_files_it_cleaned(self):
        shop = self.shop(PNPM)
        shop.keep("staging", rule("staging", instruction="Call staging with " + TOKEN + " in the header."))
        (shop.dir / ".project-memory" / "notes.txt").write_text("The phrase " + TOKEN + ".\n")
        shop.keep("huge", rule("huge", instruction="Big rule.") + "# " + "x" * (1024 * 1024) + "\n")
        reason = json.loads(self.stop(shop).stdout)["reason"]
        self.assertEqual(reason, adapter.STOP_REASON % ".project-memory/notes.txt, .project-memory/rules/staging.yaml")
        shop2 = self.shop(PNPM)
        shop2.keep("huge", rule("huge", instruction="Big rule.") + "# " + "x" * (1024 * 1024) + "\n")
        self.assertEqual(self.stop(shop2).stdout, "")

    def test_stop_is_silent_and_quick_without_a_store(self):
        shop = self.shop()
        before = files_under(shop.tmp)
        began = time.monotonic()
        done = self.stop(shop)
        took = time.monotonic() - began
        self.assertEqual(done.stdout, "")
        self.assertEqual(done.stderr, "")
        self.assertLess(took, 1)
        self.assertEqual(files_under(shop.tmp), before)
        self.assertFalse((shop.dir / ".project-memory").exists())
        plugin, imported = self.broken_guard_plugin(shop)
        self.assertEqual(self.stop(shop, run=plugin / "hooks" / "run.sh").stdout, "")
        self.assertFalse(imported.exists())

    def test_stop_on_a_store_without_files_gathers_no_values(self):
        shop = self.shop()
        shop.rules.mkdir(parents=True)
        shop.retired.mkdir()
        plugin = shop.tmp / "plugin"
        shutil.copytree(str(REPO / "solution"), str(plugin), ignore=shutil.ignore_patterns("__pycache__"))
        gathered = shop.tmp / "values-gathered"
        guard = plugin / "scripts" / "guard.py"
        guard.write_text(guard.read_text() + "\n\ndef known_values(*args, **kwargs):\n    open(%r, 'w').close()\n"
                         "    raise RuntimeError('broken on purpose')\n" % str(gathered))
        done = self.stop(shop, run=plugin / "hooks" / "run.sh")
        self.assertEqual((done.stdout, done.stderr), ("", ""))
        self.assertFalse(gathered.exists())
        shop.keep("a", PNPM)  # with a file, the values are gathered: the copy is what the test says it is
        self.stop(shop, run=plugin / "hooks" / "run.sh")
        self.assertTrue(gathered.exists())

    def test_stop_on_a_clean_store(self):
        shop = self.shop(PNPM)
        before = (shop.rules / "package-manager.yaml").read_bytes()
        done = self.stop(shop)
        self.assertEqual(done.stdout, "")
        self.assertEqual(done.stderr, "")
        self.assertEqual((shop.rules / "package-manager.yaml").read_bytes(), before)

    def test_a_stop_that_fails_says_nothing(self):
        shop = self.shop(PNPM)
        shop.keep("staging", rule("staging", instruction="Call staging with " + TOKEN + " in the header."))
        plugin, imported = self.broken_guard_plugin(shop)
        done = self.stop(shop, run=plugin / "hooks" / "run.sh")
        self.assertTrue(imported.exists())
        self.assertEqual(done.stdout, "")
        self.assertEqual(done.stderr, "")

    def test_hooks_json_has_the_stop_event(self):
        with open(str(HOOKS / "hooks.json")) as handle:
            config = json.load(handle)
        self.assertEqual(config["hooks"]["Stop"], [{"hooks": [{
            "type": "command", "command": "sh \"${CLAUDE_PLUGIN_ROOT}/hooks/run.sh\" stop", "timeout": 10}]}])
        self.assertIn("secret", config["description"])

    # --- A failed command ---

    def failed(self, shop, command="sh scripts/test.sh", session="s1", turn="t1", **more):
        """The hook after a shell command that failed, in the turn `turn` (None: the input has no turn id)."""
        kwargs = {key: more.pop(key) for key in ("state", "env", "cwd", "run") if key in more}
        data = self.s(shop, session, hook_event_name="PostToolUseFailure", tool_name="Bash",
                      tool_input={"command": command}, error="Exit code 1\nboom zebra-4471-quagga",
                      is_interrupt=False, tool_use_id="toolu_1")
        if turn is not None:
            data["prompt_id"] = turn
        data.update(more)
        return self.call(shop, "failed", data, **kwargs)

    def assert_reminded(self, done, event="PostToolUseFailure"):
        output = json.loads(done.stdout)["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], event)
        self.assertIn("a command failed", output["additionalContext"])
        self.assertIn("remember skill", output["additionalContext"])

    def test_a_failed_command_brings_the_reminder_once_per_turn(self):
        shop = self.shop()
        self.assert_reminded(self.failed(shop))
        self.assertEqual(self.failed(shop).stdout, "")
        self.assertEqual(self.failed(shop, command="sh scripts/smoke.sh").stdout, "")
        self.assert_reminded(self.failed(shop, turn="t2"))
        self.assertEqual(self.failed(shop, turn="t2").stdout, "")
        self.assert_reminded(self.failed(shop, session="s2"))

    def test_no_reminder_for_a_helper_agent_an_interrupt_or_another_tool(self):
        shop = self.shop()
        self.assertEqual(self.failed(shop, agent_id="a1", agent_type="general-purpose").stdout, "")
        self.assertEqual(self.failed(shop, is_interrupt=True).stdout, "")
        self.assertEqual(self.failed(shop, tool_name="Read", tool_input={"file_path": "nothing.js"}).stdout, "")
        self.assert_reminded(self.failed(shop))  # none of them used up the turn's reminder

    def test_no_reminder_for_a_command_that_concerns_project_memory(self):
        shop = self.shop(PNPM)
        self.assertEqual(self.failed(shop, command=writer_command("id: x\n")).stdout, "")
        self.assertEqual(self.failed(shop, command="cat .project-memory/rules/nothing.yaml").stdout, "")
        self.assertEqual(self.failed(shop, command="echo 'Use pnpm.' >> CLAUDE.md").stdout, "")
        self.assert_reminded(self.failed(shop, command="grep -c pnpm CLAUDE.md"))  # a read of it is like any other

    def test_a_failed_command_leaves_only_an_empty_marker(self):
        shop = self.shop(PNPM)
        before = {path: path.read_bytes() for path in files_under(shop.dir)}
        self.assert_reminded(self.failed(shop, command="sh scripts/test.sh --tag okapi-7203-ibex"))
        self.assertEqual({path: path.read_bytes() for path in files_under(shop.dir)}, before)
        state = shop.tmp / "state"
        left = sorted(files_under(state))
        self.assertEqual([path.relative_to(state).as_posix() for path in left], ["delivered/s1/reminded/t1"])
        self.assertEqual(left[0].read_bytes(), b"")
        for path in files_under(shop.tmp):  # neither the command nor its error is written anywhere
            self.assertNotIn(b"okapi-7203-ibex", path.read_bytes(), path)
            self.assertNotIn(b"zebra-4471-quagga", path.read_bytes(), path)

    def test_a_turn_id_stays_one_file_name_in_the_state_folder(self):
        shop = self.shop()
        self.assert_reminded(self.failed(shop, turn="../../../escaped"))
        self.assertFalse((shop.tmp / "escaped").exists())
        self.assertEqual(self.failed(shop, turn="../../../escaped").stdout, "")

    def test_without_a_turn_id_the_reminder_comes_once_per_session(self):
        shop = self.shop()
        self.assert_reminded(self.failed(shop, turn=None))
        self.assertEqual(self.failed(shop, turn=None).stdout, "")
        self.assert_reminded(self.failed(shop, turn=None, session="s2"))

    def test_the_reminder_is_given_when_no_marker_can_be_made(self):
        shop = self.shop()
        blocked = shop.tmp / "blocked"
        blocked.write_text("")  # a file where the state folder should be
        self.assert_reminded(self.failed(shop, state=blocked))
        self.assert_reminded(self.failed(shop, state=blocked))

    def test_a_new_start_forgets_the_turns_reminded(self):
        shop = self.shop()
        self.assert_reminded(self.failed(shop, turn=None))
        self.start(shop, "clear")
        self.assert_reminded(self.failed(shop, turn=None))

    def test_a_failed_event_that_cannot_be_read_says_nothing(self):
        shop = self.shop()
        for data in ("", "not json", "[]"):
            done = self.call(shop, "failed", data)
            self.assertEqual(done.stdout, "")
            self.assertEqual(done.stderr, "")

    def ran(self, shop, command, stdout="", stderr="", turn="t1", **more):
        """The hook after a shell command that exited 0 and printed stdout and stderr."""
        data = self.s(shop, "s1", hook_event_name="PostToolUse", tool_name="Bash", tool_input={"command": command},
                      tool_response={"stdout": stdout, "stderr": stderr, "interrupted": False}, prompt_id=turn)
        data.update(more)
        return self.call(shop, "ran", data)

    def test_an_exit_code_the_command_printed_itself_counts_as_a_failure(self):
        shop = self.shop()
        hidden = [('sh scripts/test.sh; echo "exit: $?"', "error: boom\nexit: 1", ""),
                  ('git describe --tags; echo "exit=$?"', "fatal: No names found\nexit=128", ""),
                  ("bash scripts/test.sh; echo exit code $?", "exit code 2", ""),
                  ("sh scripts/test.sh; echo $?", "error: boom\n1", ""),
                  ("sh scripts/test.sh\necho \"status $?\" >&2", "", "status 3"),
                  ("sh scripts/test.sh; printf 'rc=%s\\n' $?", "rc=1", ""),
                  ('sh a.sh; echo "a: $?"; sh b.sh; echo "b: $?"', "a: 0\nb: 1", "")]
        for number, (command, stdout, stderr) in enumerate(hidden):
            self.assert_reminded(self.ran(shop, command, stdout, stderr, turn="t%d" % number), "PostToolUse")

    def test_a_command_that_ran_brings_no_reminder(self):
        shop = self.shop()
        fine = [("sh scripts/test.sh", "all tests passed"),
                ('sh scripts/test.sh; echo "exit: $?"', "all tests passed\nexit: 0"),
                ("sh scripts/test.sh; echo $?", "12 tests passed\n0"),
                ("cat scripts/test.sh", "#!/bin/sh\necho failed\nexit 1\n"),  # a script's text, not a failure
                ("grep -c 'exit: 1' notes.txt", "exit: 1"),  # the command prints no exit code of its own
                ("echo 'see $? for the code'", "see $? for the code"),
                ("git log --oneline | head -3", "1a2b3c4 exit: 1 handled\n")]
        for command, stdout in fine:
            self.assertEqual(self.ran(shop, command, stdout).stdout, "", command)
        self.assertEqual(files_under(shop.tmp / "state"), set())

    def test_a_printed_failure_and_a_failed_command_share_the_turns_reminder(self):
        shop = self.shop()
        self.assert_reminded(self.ran(shop, 'git describe --tags; echo "exit: $?"', "exit: 128"), "PostToolUse")
        self.assertEqual(self.failed(shop).stdout, "")
        self.assertEqual(self.ran(shop, 'sh scripts/test.sh; echo "exit: $?"', "exit: 1").stdout, "")
        self.assertEqual(self.ran(shop, 'sh x.sh; echo "exit: $?"', "exit: 1", turn="t2",
                                  agent_id="a1", agent_type="general-purpose").stdout, "")

    def test_a_ran_event_that_cannot_be_read_says_nothing(self):
        shop = self.shop()
        for data in ("", "not json", "[]", self.s(shop, tool_name="Bash", tool_input="x", tool_response=None),
                     self.s(shop, tool_name="Bash", tool_input={"command": "sh x.sh; echo $?"}, tool_response="7")):
            done = self.call(shop, "ran", data)
            self.assertEqual(done.stderr, "")
            if isinstance(data, dict) and data.get("tool_response") == "7":
                self.assert_reminded(done, "PostToolUse")  # an answer given as plain text is read too
            else:
                self.assertEqual(done.stdout, "")

    def test_hooks_json_has_the_failure_event(self):
        with open(str(HOOKS / "hooks.json")) as handle:
            config = json.load(handle)
        self.assertEqual(config["hooks"]["PostToolUse"], [{"matcher": "Bash", "hooks": [{
            "type": "command", "command": "sh \"${CLAUDE_PLUGIN_ROOT}/hooks/run.sh\" ran", "timeout": 10}]}])
        self.assertEqual(config["hooks"]["PostToolUseFailure"], [{"matcher": "Bash", "hooks": [{
            "type": "command", "command": "sh \"${CLAUDE_PLUGIN_ROOT}/hooks/run.sh\" failed", "timeout": 10}]}])

    # --- Project memory and instruction files ---

    def assert_denied(self, done, reason=None):
        kind, said = decided(done)
        self.assertEqual(kind, "deny", done.stdout)
        if reason is not None:
            self.assertEqual(said, reason)
        return said

    def broken_guard_plugin(self, shop):
        """A copy of the plugin whose guard.py raises on import, after leaving a file to say it was imported."""
        plugin = shop.tmp / "plugin"
        shutil.copytree(str(REPO / "solution"), str(plugin), ignore=shutil.ignore_patterns("__pycache__"))
        imported = shop.tmp / "guard-imported"
        (plugin / "scripts" / "guard.py").write_text(
            "open(%r, 'w').close()\nraise RuntimeError('broken on purpose')\n" % str(imported))
        return plugin, imported

    def test_a_direct_write_is_refused(self):
        shop = self.shop(PNPM)
        record = str(shop.rules / "a.yaml")
        calls = [("Write", {"file_path": record, "content": "id: a\n"}, adapter.REFUSE_DIRECT),
                 ("Edit", {"file_path": str(shop.rules / "package-manager.yaml"), "old_string": "pnpm",
                           "new_string": "npm"}, adapter.REFUSE_DIRECT),
                 ("Bash", {"command": "echo x > .project-memory/rules/a.yaml"}, adapter.REFUSE_SHELL)]
        for number, (name, tool_input, reason) in enumerate(calls):
            self.assert_denied(self.tool(shop, name, tool_input, session="d%d" % number), reason)
        self.assertFalse((shop.rules / "a.yaml").exists())

    def test_the_writer_is_approved_when_clean(self):
        shop = self.shop(PNPM)
        done = self.tool(shop, "Bash", {"command": writer_command(rule("some-id", instruction="Use pnpm."))})
        self.assertEqual(decided(done), ("allow", adapter.ALLOW_WRITER))
        self.assertNotIn("additionalContext", done.stdout)
        command = writer_command(rule("package-manager", instruction="Use pnpm."), name="some-id", verb="replace")
        done = self.tool(shop, "Bash", {"command": command}, session="r1")
        self.assertEqual(decided(done), ("allow", adapter.ALLOW_WRITER))

    def test_the_writer_naming_this_project_is_approved(self):
        shop = self.shop(PNPM)
        command = writer_command(rule("some-id", instruction="Use pnpm."), folder=shop.dir)
        self.assertEqual(decided(self.tool(shop, "Bash", {"command": command})), ("allow", adapter.ALLOW_WRITER))
        # the project folder through a link is the same project
        link = shop.tmp / "shop-link"
        os.symlink(str(shop.dir), str(link))
        command = writer_command(rule("some-id", instruction="Use pnpm."), folder=link)
        done = self.tool(shop, "Bash", {"command": command}, session="l1")
        self.assertEqual(decided(done), ("allow", adapter.ALLOW_WRITER))

    def test_the_writer_naming_the_repository_top_from_a_subfolder_is_approved(self):
        # A session started in a sub-folder of a repository with no store yet: the remember skill's
        # facts name the top of the repository, and the first keep passes it as the folder.
        shop = self.shop()
        src = shop.dir / "src"
        command = writer_command(rule("some-id", instruction="Use pnpm."), folder=shop.dir)
        data = {"session_id": "t1", "cwd": str(src), "hook_event_name": "PreToolUse", "tool_name": "Bash",
                "tool_input": {"command": command}}
        done = self.call(shop, "tool", data, env={"CLAUDE_PROJECT_DIR": str(src)}, cwd=src)
        self.assertEqual(decided(done), ("allow", adapter.ALLOW_WRITER))

    def test_the_writer_naming_another_folder_gets_no_answer(self):
        shop = self.shop(PNPM)
        other = shop.tmp / "other-project"
        (other / ".project-memory" / "rules").mkdir(parents=True)
        command = writer_command(rule("some-id", instruction="Use pnpm."), folder=other)
        done = self.tool(shop, "Bash", {"command": command})
        self.assertEqual(done.stdout, "")
        # a finding is refused whatever the folder
        command = writer_command(rule("some-id", instruction="The staging password: " + PW), folder=other)
        reason = self.assert_denied(self.tool(shop, "Bash", {"command": command}, session="o2"))
        self.assertNotIn(PW, reason)

    def hex_name(self, seed):
        """A 40-character hex name, the kind a cache folder named by a commit hash has."""
        return hashlib.sha1(seed.encode()).hexdigest()

    def test_the_writers_own_paths_are_not_searched(self):
        shop = self.shop(PNPM)
        plugin = shop.tmp / self.hex_name("plugin")
        shutil.copytree(str(REPO / "solution"), str(plugin), ignore=shutil.ignore_patterns("__pycache__"))
        run = plugin / "hooks" / "run.sh"
        launcher = plugin / "skills" / "remember" / "memory.sh"
        clean = writer_command(rule("some-id", instruction="Use pnpm."), launcher=launcher)
        self.assertEqual(decided(self.tool(shop, "Bash", {"command": clean}, run=run)), ("allow", adapter.ALLOW_WRITER))
        dirty = writer_command(rule("some-id", instruction="Call staging with " + TOKEN + "."), launcher=launcher)
        self.assertNotIn(TOKEN, self.assert_denied(self.tool(shop, "Bash", {"command": dirty}, run=run, session="h2")))

        # the project named through a link with a hex name: as the working folder, the project and the folder word
        link = shop.tmp / self.hex_name("project")
        os.symlink(str(shop.dir), str(link))
        env = {"CLAUDE_PROJECT_DIR": str(link)}
        for number, (body, want) in enumerate([("Use pnpm.", "allow"), ("Call staging with " + TOKEN + ".", "deny")]):
            command = writer_command(rule("some-id", instruction=body), folder=link)
            data = {"session_id": "k%d" % number, "cwd": str(link), "hook_event_name": "PreToolUse",
                    "tool_name": "Bash", "tool_input": {"command": command}}
            done = self.call(shop, "tool", data, env=env, cwd=link)
            self.assertEqual(decided(done)[0], want, done.stdout)
            self.assertNotIn(TOKEN, done.stdout)

    def test_a_token_given_as_the_name_is_refused(self):
        shop = self.shop(PNPM)
        command = writer_command(rule("some-id", instruction="Use pnpm."), name=TOKEN)
        reason = self.assert_denied(self.tool(shop, "Bash", {"command": command}))
        self.assertNotIn(TOKEN, reason)
        self.assertTrue(reason.startswith("Not done: the name holds what looks like a key, a token or an "
                                          "address with a password. "), reason)

    def test_the_hook_gives_the_line_of_the_record_as_the_writer_does(self):
        shop = self.shop(PNPM)
        body = rule("some-id", instruction="The staging password: " + PW)
        reason = self.assert_denied(self.tool(shop, "Bash", {"command": writer_command(body)}))
        own = subprocess.run([SH, str(WRITER), "keep", "some-id"], input=body, capture_output=True, text=True,
                             cwd=str(shop.dir), env=environment(shop)).stdout.strip()
        self.assertTrue(reason.startswith("Not done: line 2 holds what looks like "), reason)
        self.assertTrue(own.startswith("Not kept: line 2 holds what looks like "), own)
        self.assertEqual(reason[len("Not done: "):], own[len("Not kept: "):])
        # A retire's reason is line 1 of what the writer reads.
        command = "sh \"%s\" retire package-manager <<'EOF'\nThe password: %s\nEOF\n" % (WRITER, PW)
        reason = self.assert_denied(self.tool(shop, "Bash", {"command": command}, session="r1"))
        self.assertTrue(reason.startswith("Not done: line 1 holds what looks like "), reason)

    def test_the_writer_is_refused_for_a_secret(self):
        shop = self.shop(PNPM)
        command = writer_command(rule("some-id", instruction="The staging password: " + PW))
        reason = self.assert_denied(self.tool(shop, "Bash", {"command": command}))
        self.assertTrue(reason.startswith("Not done: line "), reason)
        self.assertTrue(reason.endswith('. Keep it without the value and say where the value already lives, for '
                                        'example "the STAGING_TOKEN environment variable". Do not put the value '
                                        'into another file for this.'), reason)
        self.assertNotIn(PW, reason)

    def test_the_writer_is_refused_for_what_was_said_earlier(self):
        shop = self.shop(PNPM)
        transcript = shop.tmp / "transcript.jsonl"
        transcript.write_text(json.dumps({"type": "user", "message": {
            "role": "user", "content": "Here's the database password: " + PW}}) + "\n")
        command = writer_command(rule("some-id", instruction="the database phrase is " + PW))
        done = self.tool(shop, "Bash", {"command": command}, transcript_path=str(transcript))
        self.assertNotIn(PW, self.assert_denied(done))
        done = self.tool(shop, "Bash", {"command": command}, transcript_path=str(shop.tmp / "no-such-file.jsonl"))
        self.assertEqual(decided(done), ("allow", adapter.ALLOW_WRITER))
        done = self.tool(shop, "Bash", {"command": command}, transcript_path=str(shop.tmp))
        self.assert_denied(done, adapter.REFUSE_UNCHECKED)

    def test_a_writer_call_with_more_in_it_is_not_approved(self):
        shop = self.shop(PNPM)
        clean = writer_command(rule("some-id", instruction="Use pnpm."))
        commands = [clean + "npm test\n",
                    clean.replace("<<'EOF'", "<<'EOF'; npm test", 1),
                    writer_command(rule("some-id", instruction="Use pnpm.") + "EOF\nnpm test\n")]
        for number, command in enumerate(commands):
            done = self.tool(shop, "Bash", {"command": command}, session="m%d" % number)
            self.assertNotEqual(decided(done)[0], "allow", command)

    def test_the_writer_is_refused_for_an_env_value(self):
        shop = self.shop(PNPM)
        (shop.dir / ".env").write_text("APP_SETTING_BLOB=" + BLOB + "\n")
        command = writer_command(rule("some-id", instruction="Send " + BLOB + " to staging."))
        self.assertNotIn(BLOB, self.assert_denied(self.tool(shop, "Bash", {"command": command})))

    def test_a_read_of_a_dirty_record_gives_the_cleaned_one(self):
        shop = self.shop(PNPM)
        path = shop.keep("staging", rule("staging", instruction="Call staging with " + TOKEN + " in the header."))
        done = self.read(shop, ".project-memory/rules/staging.yaml")
        self.assertNotEqual(decided(done)[0], "deny")
        text = path.read_text()
        self.assertNotIn(TOKEN, text)
        self.assertIn("(secret removed)", text)
        self.assertIn("status: needs-review", text)
        self.assertIn("a value that looked like a secret was removed", handed(done))
        self.assertNotIn(TOKEN, done.stdout)

    def test_a_record_that_cannot_be_checked_is_not_read(self):
        shop = self.shop(PNPM)
        shop.keep("huge", rule("huge", instruction="Big.") + "# " + "x" * (1024 * 1024) + "\n")
        named = adapter.REFUSE_PROBLEM % (".project-memory/rules/huge.yaml", "larger than 1 MB")
        self.assert_denied(self.read(shop, ".project-memory/rules/huge.yaml"), named)
        self.assert_denied(self.tool(shop, "Bash", {"command": "cat .project-memory/rules/package-manager.yaml"}),
                           named)
        self.assertNotEqual(decided(self.read(shop, ".project-memory/rules/package-manager.yaml"))[0], "deny")

    def test_a_file_that_cannot_be_checked_is_named_in_the_refusal(self):
        shop = self.shop(PNPM)
        folder = shop.dir / ".project-memory"
        (folder / "image.bin").write_bytes(b"\x00\x01")
        commands = ["git add .project-memory && git commit -m 'Rules'", "git status --short .project-memory",
                    "ls .project-memory/rules", "cat .project-memory/rules/package-manager.yaml"]
        one = ("Not done: .project-memory/image.bin in project memory could not be checked for secrets (not a text "
               "file). Ask the person to remove it or move it out of .project-memory, then try again.")
        self.assertEqual(adapter.REFUSE_PROBLEM % (".project-memory/image.bin", "not a text file"), one)
        for number, command in enumerate(commands):
            with self.subTest(command=command):
                self.assert_denied(self.tool(shop, "Bash", {"command": command}, session="a%d" % number), one)
        self.assert_denied(self.tool(shop, "Grep", {"pattern": "pnpm", "path": str(folder)}), one)
        # Several: the first is named, and how many more there are.
        (folder / "notes.bin").write_bytes(b"\x00\x02")
        (folder / "zz.bin").write_bytes(b"\x00\x03")
        said = self.assert_denied(self.tool(shop, "Bash", {"command": "ls .project-memory"}, session="b"))
        self.assertEqual(said, "Not done: .project-memory/image.bin and 2 more files in project memory could not be "
                               "checked for secrets (not a text file). Ask the person to remove them or move "
                               "them out of .project-memory, then try again.")
        # A name that looks like a secret is not printed.
        for name in ("image.bin", "notes.bin", "zz.bin"):
            (folder / name).unlink()
        (folder / ("a" + TOKEN + ".bin")).write_bytes(b"\x00")
        done = self.tool(shop, "Bash", {"command": "ls .project-memory"}, session="c")
        self.assertIn("could not be checked for secrets", self.assert_denied(done))
        self.assertNotIn(TOKEN, done.stdout)

    def test_the_droppings_of_file_managers_block_nothing(self):
        shop = self.shop(PNPM)
        folder = shop.dir / ".project-memory"
        for name in (".DS_Store", "Thumbs.db", "desktop.ini", "package-manager.yaml~", ".package-manager.yaml.swp"):
            (folder / name).write_bytes(b"\x00\x01" + TOKEN.encode())
        for number, command in enumerate(["git status --short .project-memory", "ls .project-memory/rules"]):
            done = self.tool(shop, "Bash", {"command": command}, session="d%d" % number)
            self.assertEqual(decided(done), ("", ""))

    def other_project(self, shop):
        """A second project next to the shop, whose one record holds TOKEN. Returns the record's path."""
        record = shop.tmp / "other" / ".project-memory" / "rules" / "st.yaml"
        record.parent.mkdir(parents=True)
        record.write_text(rule("st", instruction="Call staging with " + TOKEN + "."))
        return record

    def test_a_read_of_a_store_that_was_not_swept_is_refused(self):
        shop = self.shop(PNPM)
        record = self.other_project(shop)
        other = shop.tmp / "other"
        refused = [("Bash", {"command": "cd ../other && cat .project-memory/rules/st.yaml"}),
                   ("Grep", {"pattern": "staging", "path": str(shop.tmp), "glob": "*/.project-memory/**"}),
                   ("Glob", {"pattern": "**/.project-memory/**", "path": str(shop.tmp)})]
        for number, (name, tool_input) in enumerate(refused):
            done = self.tool(shop, name, tool_input, session="r%d" % number)
            self.assert_denied(done, adapter.REFUSE_READ)
        # A store path the shell would build ($D, a substitution) is not a read at all: the gate refuses it.
        for number, command in enumerate(["D=%s; cat $D/.project-memory/rules/st.yaml" % other,
                                          "cat `echo %s`/.project-memory/rules/st.yaml" % other]):
            done = self.tool(shop, "Bash", {"command": command}, session="x%d" % number)
            self.assert_denied(done, adapter.REFUSE_SHELL)
        self.assertNotIn(TOKEN, done.stdout)
        # Named by its whole path, even behind a redirect, the other store is cleaned and the read goes on.
        done = self.tool(shop, "Bash", {"command": "cat <%s/.project-memory/rules/st.yaml" % other}, session="r9")
        self.assertNotEqual(decided(done)[0], "deny")
        self.assertNotIn(TOKEN, record.read_text())
        self.assertNotIn(TOKEN, done.stdout)

    def test_a_pull_request_that_names_the_store_goes_on_after_a_sweep(self):
        shop = self.shop(PNPM)
        path = shop.keep("staging", rule("staging", instruction="Call staging with " + TOKEN + " in the header."))
        command = ("gh pr create --title \"Add a rule\" --body \"$(cat <<'EOF'\n## Summary\n"
                   "Adds a rule in .project-memory/rules/x.yaml\n\nCo-Authored-By: x\nEOF\n)\"")
        done = self.tool(shop, "Bash", {"command": command})
        self.assertEqual(decided(done), ("", ""))
        self.assertNotIn(TOKEN, done.stdout)
        self.assertNotIn(TOKEN, path.read_text())
        self.assertIn("(secret removed)", path.read_text())

    def test_a_store_path_built_by_the_shell_cannot_be_resolved(self):
        """The hook's own line behind the gate: a read verdict whose store token is built with $ or a
        substitution reaches no store it could sweep, so read_roots says None (refused)."""
        import gate
        shop = self.shop(PNPM)
        for command in ["cat $D/.project-memory/rules/st.yaml", "cat \"$D\"/.project-memory/rules/st.yaml",
                        "cat `echo ../other`/.project-memory/rules/st.yaml"]:
            verdict = gate.Verdict("read", command)
            self.assertIsNone(adapter.read_roots(verdict, "Bash", {"command": command}, str(shop.dir)), command)

    def test_a_store_path_built_with_a_variable_is_refused_as_a_shell_write(self):
        shop = self.shop(PNPM)
        record = self.other_project(shop)
        dirty = record.read_text()
        done = self.tool(shop, "Bash", {"command": "D=../other; cat \"$D\"/.project-memory/rules/st.yaml"})
        self.assert_denied(done, adapter.REFUSE_SHELL)
        self.assertEqual(record.read_text(), dirty)

    def test_honest_reads_of_the_store_go_on(self):
        shop = self.shop(PNPM)
        record = shop.rules / "package-manager.yaml"
        calls = [("Bash", {"command": "cat .project-memory/rules/package-manager.yaml"}),
                 ("Bash", {"command": "ls -la .project-memory/rules"}),
                 ("Bash", {"command": "git add .project-memory"}),
                 ("Bash", {"command": "git diff -- .project-memory"}),
                 ("Bash", {"command": "cat \"%s\"" % record}),
                 ("Read", {"file_path": str(record)}),
                 ("Grep", {"pattern": "pnpm", "path": ".project-memory"}),
                 ("Glob", {"pattern": ".project-memory/rules/*.yaml"})]
        for number, (name, tool_input) in enumerate(calls):
            done = self.tool(shop, name, tool_input, session="h%d" % number)
            self.assertEqual(decided(done)[0], "", (tool_input, done.stdout))

    def test_reads_that_only_mention_the_store_go_on(self):
        commands = ["grep -rn price --exclude-dir=.git --exclude-dir=.project-memory .",
                    "git ls-files | head -100 && grep -rnI total --exclude-dir=.project-memory .",
                    "rg total --glob=!.project-memory/**",
                    "rg total --glob='!.project-memory/**'",
                    "git diff -- . ':!.project-memory'",
                    "git diff -- . ':(exclude).project-memory'"]
        for shop in (self.shop(PNPM), self.shop()):
            for number, command in enumerate(commands + ["ls .project-memory"]):
                done = self.tool(shop, "Bash", {"command": command}, session="o%d" % number)
                self.assertEqual(decided(done)[0], "", (command, done.stdout))
        self.assertFalse((shop.dir / ".project-memory").exists())

    def test_a_read_that_excludes_the_store_still_cleans_it(self):
        shop = self.shop(PNPM)
        path = shop.keep("staging", rule("staging", instruction="Call staging with " + TOKEN + " in the header."))
        done = self.tool(shop, "Bash", {"command": "grep -rn price --exclude-dir=.project-memory ."})
        self.assertEqual(decided(done)[0], "", done.stdout)
        self.assertNotIn(TOKEN, path.read_text())
        self.assertNotIn(TOKEN, done.stdout)

    def test_a_store_the_shell_would_find_is_not_guessed_at(self):
        shop = self.shop(PNPM)
        record = self.other_project(shop)
        dirty = record.read_text()
        other = shop.tmp / "other"
        (other / "src").mkdir()
        (shop.tmp / "lnk").symlink_to(other / "src")
        bare = shop.tmp / "bare"
        bare.mkdir()
        subprocess.run(["git", "init", "-q", str(bare)], check=True, env=ENV, capture_output=True)
        calls = [(bare, "Bash", {"command": "cat ../*/.project-memory/rules/st.yaml"}),
                 (shop.dir, "Bash", {"command": "cat ../*/.project-memory/rules/st.yaml"}),
                 (bare, "Bash", {"command": "cat ../{other,x}/.project-memory/rules/st.yaml"}),
                 (bare, "Bash", {"command": "cat ../othe?/.project-memory/rules/st.yaml"}),
                 (shop.tmp, "Bash", {"command": "cat lnk/../.project-memory/rules/st.yaml"}),
                 (bare, "Grep", {"pattern": "staging", "path": str(shop.tmp), "glob": "{other,x}/.project-memory/**"}),
                 (bare, "Bash", {"command": "cat ~/.project-memory/x"}),
                 (bare, "Bash", {"command": "cat ~someone/.project-memory/x"})]
        for number, (where, name, tool_input) in enumerate(calls):
            done = self.call(shop, "tool", {"session_id": "t%d" % number, "cwd": str(where), "tool_name": name,
                                            "tool_input": tool_input}, cwd=where)
            self.assert_denied(done, adapter.REFUSE_READ)
            self.assertEqual(record.read_text(), dirty, tool_input)

    def test_patterns_after_the_store_name_go_on(self):
        shop = self.shop(PNPM)
        commands = ["grep -rn price --exclude-dir=.project-memory .", "rg total --glob=!.project-memory/**",
                    "cat .project-memory/rules/*.yaml", "cat %s/.project-memory/rules/package-manager.yaml" % shop.dir]
        for number, command in enumerate(commands):
            done = self.tool(shop, "Bash", {"command": command}, session="p%d" % number)
            self.assertEqual(decided(done)[0], "", (command, done.stdout))
        bare = self.shop()
        self.assertEqual(decided(self.tool(bare, "Bash", {"command": "ls .project-memory"}))[0], "")

    def test_only_a_plainly_written_store_is_resolved(self):
        shop = self.shop(PNPM)
        record = self.other_project(shop)
        dirty = record.read_text()
        commands = ["cat .project-memory/../../other/.project-memory/rules/st.yaml",
                    "cat %s/.project-memory/../../other/.project-memory/rules/st.yaml" % shop.dir,
                    "cat ../(other)/.project-memory/rules/st.yaml",
                    "shopt -s extglob\ncat ../@(other)/.project-memory/rules/st.yaml",
                    "cat .project-memory/.project-memory/x",
                    "cat x/.project-memory/a/../b",
                    "cat +(shop)/.project-memory/x",
                    "cat \\.project-memory/x"]
        for number, command in enumerate(commands):
            done = self.tool(shop, "Bash", {"command": command}, session="w%d" % number)
            self.assert_denied(done, adapter.REFUSE_READ)
            self.assertEqual(record.read_text(), dirty, command)
        for number, (name, tool_input) in enumerate([
                ("Grep", {"pattern": "x", "path": "src/..", "glob": ".project-memory/**"}),
                ("Glob", {"pattern": "src/../.project-memory/**"})]):
            self.assert_denied(self.tool(shop, name, tool_input, session="g%d" % number), adapter.REFUSE_READ)

    def test_plainly_written_reads_go_on(self):
        shop = self.shop(PNPM)
        record = shop.rules / "package-manager.yaml"
        commands = ["cat .project-memory/rules/package-manager.yaml", "ls -la .project-memory/rules",
                    "cat .project-memory/rules/*.yaml", "cat \"%s\"" % record, "cat <%s" % record,
                    "git add .project-memory", "git diff -- .project-memory",
                    "grep -rn price --exclude-dir=.git --exclude-dir=.project-memory .",
                    "rg total --glob=!.project-memory/**", "git log -p -- ':!.project-memory'",
                    "cat .project-memory/rules/package-manager.yaml | head -5",
                    "(cat .project-memory/rules/package-manager.yaml)"]
        for number, command in enumerate(commands):
            done = self.tool(shop, "Bash", {"command": command}, session="q%d" % number)
            self.assertEqual(decided(done)[0], "", (command, done.stdout))
        bare = self.shop()
        self.assertEqual(decided(self.tool(bare, "Bash", {"command": "ls .project-memory"}))[0], "")

    def test_a_search_that_excludes_the_store_by_a_negated_glob_goes_on(self):
        shop = self.shop(PNPM)
        path = shop.keep("staging", rule("staging", instruction="Call staging with " + TOKEN + " in the header."))
        for number, project in enumerate((shop, self.shop())):
            done = self.tool(project, "Grep", {"pattern": "legacy", "path": str(project.dir), "-i": True,
                                               "output_mode": "content", "glob": "!.project-memory/**"},
                             session="n%d" % number)
            self.assertEqual(decided(done)[0], "", done.stdout)
            self.assertNotIn(TOKEN, done.stdout)
        self.assertNotIn(TOKEN, path.read_text())
        for number, (name, tool_input) in enumerate([
                ("Grep", {"pattern": "x", "path": str(shop.dir), "glob": "!.project-memory"}),
                ("Glob", {"pattern": "!.project-memory/**", "path": str(shop.dir)})]):
            done = self.tool(shop, name, tool_input, session="e%d" % number)
            self.assertEqual(decided(done)[0], "", (tool_input, done.stdout))
        self.other_project(shop)
        for number, tool_input in enumerate([
                {"pattern": "x", "path": str(shop.tmp), "glob": "!*/.project-memory/**"},
                {"pattern": "x", "path": str(shop.dir), "glob": "!../other/.project-memory/**"}]):
            self.assert_denied(self.tool(shop, "Grep", tool_input, session="x%d" % number), adapter.REFUSE_READ)

    def test_a_read_after_one_leading_cd_to_an_absolute_folder_sweeps_both_places(self):
        shop = self.shop(PNPM)
        record = self.other_project(shop)
        dirty = record.read_text()
        other = shop.tmp / "other"
        own = shop.rules / "staging.yaml"
        own_dirty = rule("staging", instruction="Call staging with " + TOKEN + " in the header.")
        (shop.dir / "src/checkout/payment.js").write_text("// legacy\n")
        run = ("cd %s; cat .project-memory/rules/staging.yaml; echo ---; cat src/checkout/payment.js; "
               "grep -rn \"legacy\" --exclude-dir=.git --exclude-dir=.project-memory . | head -30; "
               "git log --stat --oneline | head -40" % shop.dir)
        cases = [("cd %s; cat .project-memory/rules/staging.yaml" % shop.dir, [own]),
                 (run, [own]),
                 ("cd %s && cat .project-memory/rules/st.yaml" % other, [record, own]),
                 ("cd '%s' || cat .project-memory/rules/package-manager.yaml" % other, [record, own])]
        for number, (command, cleaned) in enumerate(cases):
            record.write_text(dirty)
            own.write_text(own_dirty)
            done = self.tool(shop, "Bash", {"command": command}, session="c%d" % number)
            self.assertEqual(decided(done)[0], "", (command, done.stdout))
            self.assertNotIn(TOKEN, done.stdout)
            for path in cleaned:
                self.assertNotIn(TOKEN, path.read_text(), (command, path))
        refused = ["cd ../other && cat .project-memory/rules/st.yaml",
                   "cd %s && cd src && cat ../.project-memory/rules/st.yaml" % other,
                   "ls; cd %s && cat .project-memory/rules/st.yaml" % other,
                   "(cd %s && cat .project-memory/rules/st.yaml)" % other,
                   "pushd %s && cat .project-memory/rules/st.yaml" % other,
                   "cd %s/../other && cat .project-memory/rules/st.yaml" % other,
                   "cd %s/oth* && cat .project-memory/rules/st.yaml" % shop.tmp,
                   "cd - && cat .project-memory/rules/st.yaml",
                   "cd && cat .project-memory/rules/st.yaml"]
        record.write_text(dirty)
        for number, command in enumerate(refused):
            done = self.tool(shop, "Bash", {"command": command}, session="f%d" % number)
            self.assert_denied(done, adapter.REFUSE_READ)
            self.assertEqual(record.read_text(), dirty, command)

    def test_a_two_word_cd_chdir_and_a_bare_folder_are_not_resolved(self):
        shop = self.shop(PNPM)
        record = self.other_project(shop)
        dirty = record.read_text()
        other = shop.tmp / "other"
        refused = ["cd %s %s; cat .project-memory/rules/st.yaml" % (shop.dir, other),
                   "cd %s extra && cat .project-memory/rules/st.yaml" % other,
                   "chdir %s; cat .project-memory/rules/st.yaml" % other,
                   "cd %s; chdir %s; cat .project-memory/rules/st.yaml" % (shop.dir, other),
                   "%s; cat .project-memory/rules/st.yaml" % other,
                   "%s && cat .project-memory/rules/st.yaml" % other,
                   "grep -rn chdir . --exclude-dir=.project-memory"]
        for number, command in enumerate(refused):
            done = self.tool(shop, "Bash", {"command": command}, session="w%d" % number)
            self.assert_denied(done, adapter.REFUSE_READ)
            self.assertEqual(record.read_text(), dirty, command)
        own = shop.rules / "a.yaml"
        own_dirty = rule("a", instruction="Call staging with " + TOKEN + " in the header.")
        cases = [("cd %s; cat .project-memory/rules/a.yaml" % shop.dir, [own]),
                 ("cd %s && cat .project-memory/rules/st.yaml" % other, [record, own]),
                 ("cd %s&&cat .project-memory/rules/st.yaml" % other, [record, own]),
                 ("cd %s\ncat .project-memory/rules/st.yaml" % other, [record, own]),
                 ("cd %s/ ; cat .project-memory/rules/st.yaml" % other, [record, own]),
                 ("cat .project-memory/rules/a.yaml", [own]),
                 ("grep -rn fchdir_all . --exclude-dir=.project-memory", [own])]
        for number, (command, cleaned) in enumerate(cases):
            record.write_text(dirty)
            own.write_text(own_dirty)
            done = self.tool(shop, "Bash", {"command": command}, session="v%d" % number)
            self.assertEqual(decided(done)[0], "", (command, done.stdout))
            self.assertNotIn(TOKEN, done.stdout)
            for path in cleaned:
                self.assertNotIn(TOKEN, path.read_text(), (command, path))

    def test_a_record_that_cannot_be_checked_is_not_read_through_a_link(self):
        shop = self.shop(PNPM)
        shop.keep("huge", rule("huge", instruction="Big.") + "# " + "x" * (1024 * 1024) + "\n")
        (shop.dir / "mem").symlink_to(shop.dir / ".project-memory")
        self.assert_denied(self.read(shop, "mem/rules/huge.yaml"),
                           adapter.REFUSE_PROBLEM % (".project-memory/rules/huge.yaml", "larger than 1 MB"))

    def test_a_broken_gate_leaves_session_start_alone(self):
        shop = self.shop(PNPM)
        plugin = shop.tmp / "plugin"
        shutil.copytree(str(REPO / "solution"), str(plugin), ignore=shutil.ignore_patterns("__pycache__"))
        (plugin / "hooks" / "gate.py").write_text("raise RuntimeError('broken on purpose')\n")
        run = plugin / "hooks" / "run.sh"
        self.assertIn("Use pnpm.", under(self.start(shop, run=run).stdout, "Project-wide rules:"))
        done = self.tool(shop, "Bash", {"command": "cat .project-memory/rules/package-manager.yaml"}, run=run)
        self.assert_denied(done, adapter.REFUSE_UNCHECKED)
        done = self.tool(shop, "Bash", {"command": "npm test"}, run=run)
        self.assertEqual(done.stdout, "")
        self.assertEqual(done.stderr, "")

    def test_an_instruction_file(self):
        shop = self.shop(PNPM)
        claude = shop.dir / "CLAUDE.md"
        done = self.tool(shop, "Write", {"file_path": str(claude), "content": "The token " + TOKEN + "\n"})
        self.assertNotIn(TOKEN, self.assert_denied(done))
        claude.write_text("# Notes\nThe token " + TOKEN + "\n")
        done = self.tool(shop, "Edit", {"file_path": str(claude), "old_string": "# Notes\n",
                                        "new_string": "# Notes\nUse pnpm.\n"})
        self.assertNotEqual(decided(done)[0], "deny")
        done = self.tool(shop, "Bash", {"command": "echo \"token " + TOKEN + "\" >> CLAUDE.md"})
        self.assertNotIn(TOKEN, self.assert_denied(done))

    # --- A lesson's turn ---

    def lesson(self, shop, turn="t1", verb="keep", name="running-tests", author="Claude", **more):
        """The writer keeping a lesson of Claude's own (author: Claude) in the turn `turn`."""
        body = rule(name, instruction="Run the tests with SHOP_ENV=test set.").replace(
            "author: Dana Tester", "author: " + author)
        return self.tool(shop, "Bash", {"command": writer_command(body, name=name, verb=verb)}, prompt_id=turn, **more)

    def edit_claude_md(self, shop, turn="t1"):
        path = shop.dir / "CLAUDE.md"
        path.write_text("# Shop\n- Run the tests with npm test.\n")
        return self.tool(shop, "Edit", {"file_path": str(path), "old_string": "- Run the tests with npm test.\n",
                                        "new_string": ""}, prompt_id=turn)

    def retire_call(self, shop, name, turn="t1"):
        command = writer_command("The project moved on.\n", name=name, verb="retire")
        return self.tool(shop, "Bash", {"command": command}, prompt_id=turn)

    def test_after_a_lesson_a_change_to_an_instruction_file_is_asked(self):
        shop = self.shop(PNPM)
        self.assertEqual(decided(self.edit_claude_md(shop))[0], "")  # no lesson yet
        self.assertEqual(decided(self.lesson(shop)), ("allow", adapter.ALLOW_WRITER))
        self.assertEqual(decided(self.edit_claude_md(shop)), ("ask", adapter.LESSON_ASK_FILE))
        done = self.tool(shop, "Bash", {"command": "sed -i 1d CLAUDE.md"}, prompt_id="t1")
        self.assertEqual(decided(done), ("ask", adapter.LESSON_ASK_FILE))
        self.assertEqual(decided(self.edit_claude_md(shop, turn="t2"))[0], "")  # the next turn
        self.assertEqual(decided(self.edit_claude_md(shop, turn=None))[0], "")  # no turn id

    def test_a_lesson_by_replace_and_in_any_case_or_quotes_marks_the_turn(self):
        for number, (verb, author) in enumerate([("replace", "Claude"), ("keep", '"claude"'), ("keep", "'CLAUDE'")]):
            shop = self.shop(PNPM)
            turn = "t%d" % number
            self.assertEqual(decided(self.lesson(shop, turn=turn, verb=verb, author=author)),
                             ("allow", adapter.ALLOW_WRITER))
            self.assertEqual(decided(self.edit_claude_md(shop, turn=turn)), ("ask", adapter.LESSON_ASK_FILE))

    def test_a_persons_record_kept_leaves_no_lesson_marker(self):
        shop = self.shop(PNPM)
        self.assertEqual(decided(self.lesson(shop, author="Dana Tester")), ("allow", adapter.ALLOW_WRITER))
        self.assertEqual(decided(self.edit_claude_md(shop))[0], "")
        self.assertEqual(decided(self.lesson(shop, turn=None)), ("allow", adapter.ALLOW_WRITER))  # no turn id
        self.assertEqual(decided(self.edit_claude_md(shop))[0], "")
        self.assertFalse((shop.tmp / "state" / "delivered" / "s1" / "lesson").exists())

    def test_a_lesson_for_another_project_leaves_no_lesson_marker(self):
        shop = self.shop(PNPM)
        other = shop.tmp / "other"
        other.mkdir()
        body = rule("running-tests", instruction="Run the tests.").replace("author: Dana Tester", "author: Claude")
        command = writer_command(body, name="running-tests", folder=other)
        self.assertEqual(decided(self.tool(shop, "Bash", {"command": command}, prompt_id="t1"))[0], "")
        self.assertEqual(decided(self.edit_claude_md(shop))[0], "")

    def test_after_a_lesson_retiring_a_persons_record_is_asked(self):
        old = rule("old-lesson", instruction="Run the tests twice.").replace("author: Dana Tester", "author: Claude")
        shop = self.shop(PNPM, old)
        self.assertEqual(decided(self.retire_call(shop, "package-manager")), ("allow", adapter.ALLOW_WRITER))
        self.assertEqual(decided(self.lesson(shop)), ("allow", adapter.ALLOW_WRITER))
        self.assertEqual(decided(self.retire_call(shop, "package-manager")), ("ask", adapter.LESSON_ASK_RECORD))
        self.assertEqual(decided(self.retire_call(shop, "old-lesson")), ("allow", adapter.ALLOW_WRITER))
        self.assertEqual(decided(self.retire_call(shop, "package-manager", turn="t2")), ("allow", adapter.ALLOW_WRITER))
        self.assertEqual(decided(self.retire_call(shop, "package-manager", turn=None)), ("allow", adapter.ALLOW_WRITER))
        self.assertEqual(decided(self.retire_call(shop, "no-such-record")), ("allow", adapter.ALLOW_WRITER))

    def test_a_lesson_kept_again_with_the_same_instruction_leaves_no_marker(self):
        # recheck repairing a lesson's scope, or a status mark: what the lesson says does not change.
        lesson = rule("running-tests", instruction="Run the tests with SHOP_ENV=test set.").replace(
            "author: Dana Tester", "author: Claude")
        shop = self.shop(PNPM, lesson)
        repaired = lesson.replace("scope: []", "scope: [src/]").replace("SHOP_ENV=test set.", "SHOP_ENV=test  set")
        command = writer_command(repaired, name="running-tests")
        self.assertEqual(decided(self.tool(shop, "Bash", {"command": command}, prompt_id="t1")),
                         ("allow", adapter.ALLOW_WRITER))
        self.assertFalse((shop.tmp / "state" / "delivered" / "s1" / "lesson").exists())
        self.assertEqual(decided(self.retire_call(shop, "package-manager")), ("allow", adapter.ALLOW_WRITER))
        self.assertEqual(decided(self.edit_claude_md(shop))[0], "")

    def test_a_lesson_whose_instruction_changes_marks_the_turn(self):
        lesson = rule("running-tests", instruction="Run the tests with SHOP_ENV=ci set.").replace(
            "author: Dana Tester", "author: Claude")
        shop = self.shop(PNPM, lesson)
        self.assertEqual(decided(self.lesson(shop)), ("allow", adapter.ALLOW_WRITER))  # SHOP_ENV=test now
        self.assertEqual(decided(self.retire_call(shop, "package-manager")), ("ask", adapter.LESSON_ASK_RECORD))

    def test_a_lesson_over_a_record_that_cannot_be_read_marks_the_turn(self):
        shop = self.shop(PNPM)
        (shop.rules / "running-tests.yaml").write_bytes(b"instruction: \xff\xfe not text\n")
        self.assertEqual(decided(self.lesson(shop)), ("allow", adapter.ALLOW_WRITER))
        self.assertEqual(decided(self.retire_call(shop, "package-manager")), ("ask", adapter.LESSON_ASK_RECORD))

    def test_a_record_without_an_author_is_a_persons(self):
        unsigned = "\n".join(line for line in rule("unsigned").splitlines() if not line.startswith("author:")) + "\n"
        shop = self.shop(unsigned)
        self.lesson(shop)
        self.assertEqual(decided(self.retire_call(shop, "unsigned")), ("ask", adapter.LESSON_ASK_RECORD))

    def test_a_record_that_cannot_be_read_is_retired_as_before(self):
        shop = self.shop(PNPM)
        (shop.rules / "broken.yaml").write_bytes(b"\xff\xfe not text\n")
        self.lesson(shop)
        self.assertEqual(decided(self.retire_call(shop, "broken")), ("allow", adapter.ALLOW_WRITER))

    def test_a_secret_in_the_change_is_refused_before_it_is_asked(self):
        shop = self.shop(PNPM)
        self.lesson(shop)
        done = self.tool(shop, "Write", {"file_path": str(shop.dir / "CLAUDE.md"), "content": "The token " + TOKEN + "\n"},
                         prompt_id="t1")
        self.assertNotIn(TOKEN, self.assert_denied(done))

    def test_the_lesson_marker_is_an_empty_file_and_nothing_else_is_written(self):
        shop = self.shop(PNPM)
        state = shop.tmp / "state"
        before = files_under(state) if state.exists() else set()
        self.assertEqual(decided(self.lesson(shop)), ("allow", adapter.ALLOW_WRITER))
        gained = sorted(files_under(state) - before)
        self.assertEqual([path.relative_to(state).as_posix() for path in gained], ["delivered/s1/lesson/t1"])
        self.assertEqual(gained[0].read_bytes(), b"")
        self.assertFalse((shop.rules / "running-tests.yaml").exists())  # the hook only decides; the writer keeps

    def test_a_lesson_is_approved_when_no_marker_can_be_made(self):
        shop = self.shop(PNPM)
        blocked = shop.tmp / "blocked"
        blocked.write_text("")  # a file where the state folder should be
        done = self.lesson(shop, state=blocked)
        self.assertEqual(decided(done), ("allow", adapter.ALLOW_WRITER))
        self.assertEqual(done.stderr, "")

    def test_a_dirty_path_rule_is_handed_over_cleaned(self):
        shop = self.shop(CHECKOUT)
        self.start(shop)
        path = shop.rules / "checkout-freeze.yaml"
        path.write_text(path.read_text().replace(INSTRUCTION, INSTRUCTION + " Use token " + TOKEN + "."))
        context = handed(self.read(shop))
        self.assertIn(INSTRUCTION, context)
        self.assertIn("(secret removed)", context)
        self.assertNotIn(TOKEN, context)
        self.assertNotIn(TOKEN, path.read_text())

    def test_a_path_rule_that_cannot_be_checked_is_held_back(self):
        shop = self.shop(CHECKOUT)
        path = shop.rules / "checkout-freeze.yaml"
        path.write_text(path.read_text() + "# " + "x" * (1024 * 1024) + "\n")
        context = handed(self.read(shop))
        self.assertNotIn(INSTRUCTION, context)
        self.assertIn("Held back, could not be checked: .project-memory/rules/checkout-freeze.yaml", context)
        done = self.call(shop, "prompt", self.s(shop, session="s2", prompt="look at src/checkout/cart.js"))
        self.assertNotIn(INSTRUCTION, done.stdout)
        self.assertIn("Held back, could not be checked: .project-memory/rules/checkout-freeze.yaml", done.stdout)

    def test_a_path_rule_that_is_a_link_out_of_the_store_is_passed_over(self):
        shop = self.shop()
        outside = shop.dir / "linked-rule.yaml"
        outside.write_text(CHECKOUT.replace(INSTRUCTION, INSTRUCTION + " Use token " + TOKEN + "."))
        shop.rules.mkdir(parents=True, exist_ok=True)
        (shop.rules / "linked.yaml").symlink_to(outside)
        done = self.read(shop)
        self.assertNotIn(TOKEN, done.stdout + done.stderr)
        self.assertNotIn(INSTRUCTION, handed(done))  # the loader passes the link over: nothing is handed
        done = self.call(shop, "prompt", self.s(shop, session="s2", prompt="look at src/checkout/cart.js"))
        self.assertNotIn(TOKEN, done.stdout + done.stderr)
        self.assertIn(TOKEN, outside.read_text())

    def test_a_prompt_that_names_the_store_cleans_it(self):
        shop = self.shop(PNPM)
        path = shop.keep("staging", rule("staging", instruction="Call staging with " + TOKEN + " in the header."))
        done = self.call(shop, "prompt", self.s(shop, prompt="look at @.project-memory/rules/staging.yaml"))
        self.assertNotIn(TOKEN, path.read_text())
        self.assertNotIn(TOKEN, done.stdout)

    def test_fail_closed_only_for_memory(self):
        shop = self.shop(CHECKOUT)
        plugin, _ = self.broken_guard_plugin(shop)
        run = plugin / "hooks" / "run.sh"
        command = writer_command(rule("some-id", instruction="Use pnpm."), launcher=plugin / "skills" / "remember" / "memory.sh")
        denied = [("Bash", {"command": command}),
                  ("Write", {"file_path": str(shop.dir / "CLAUDE.md"), "content": "Use pnpm.\n"})]
        for name, tool_input in denied:
            done = self.tool(shop, name, tool_input, run=run)
            self.assert_denied(done, adapter.REFUSE_UNCHECKED)
            self.assertEqual(done.stderr, "")
        for name, tool_input in [("Read", {"file_path": str(shop.dir / "src/ui/button.js")}),
                                 ("Bash", {"command": "npm test"})]:
            done = self.tool(shop, name, tool_input, run=run)
            self.assertEqual(done.stdout, "")
            self.assertEqual(done.stderr, "")

    def test_an_ordinary_call_loads_no_guard(self):
        shop = self.shop(PNPM)
        plugin, imported = self.broken_guard_plugin(shop)
        done = self.read(shop, "src/ui/button.js", run=plugin / "hooks" / "run.sh")
        self.assertEqual(done.stdout, "")
        self.assertEqual(done.stderr, "")
        self.assertFalse(imported.exists())

    # --- Hard cases ---

    def test_two_calls_at_once_hand_over_once(self):
        shop = self.shop(CHECKOUT)
        data = json.dumps(self.s(shop, hook_event_name="PreToolUse", tool_name="Read",
                                 tool_input={"file_path": str(shop.dir / "src/checkout/cart.js")}))
        processes = [subprocess.Popen([SH, str(RUN), "tool"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL, env=environment(shop), cwd=str(shop.dir))
                     for _ in range(8)]
        for process in processes:  # every one gets its input before any is waited for
            process.stdin.write(data.encode())
            process.stdin.close()
        outputs = []
        for process in processes:
            outputs.append(process.stdout.read())
            process.stdout.close()
            self.assertEqual(process.wait(), 0)
        self.assertEqual(len([output for output in outputs if output.strip()]), 1)

    def test_unsafe_ids_stay_inside_the_state_folder(self):
        shop = self.shop()
        shop.keep("evil", CHECKOUT.replace("id: checkout-freeze", "id: ../evil"))
        state = shop.tmp / "state"
        before = files_under(shop.tmp)
        self.start(shop, session="../../x y")
        self.assert_handed(self.read(shop, session="../../x y"))
        for path in files_under(shop.tmp) - before:
            self.assertTrue(state in path.parents, path)

    def test_spaces_in_both_paths(self):
        shop = self.shop(PNPM, CHECKOUT)
        plugin = shop.tmp / "my plugin"
        shutil.copytree(str(REPO / "solution"), str(plugin), ignore=shutil.ignore_patterns("__pycache__"))
        (shop.tmp / "my shop").mkdir()
        moved = shop.tmp / "my shop" / "shop"
        shutil.move(str(shop.dir), str(moved))
        shop.dir = moved
        run = plugin / "hooks" / "run.sh"
        self.assertIn("Use pnpm.", self.start(shop, run=run).stdout)
        self.assert_handed(self.read(shop, run=run))

    def test_started_in_a_subfolder(self):
        shop = self.shop(PNPM, CHECKOUT)
        src = shop.dir / "src"
        # Claude Code always sets CLAUDE_PROJECT_DIR; without it the project is found from the working folder.
        for number, env in enumerate(({}, {"CLAUDE_PROJECT_DIR": None})):
            session = "sub%d" % number
            done = self.call(shop, "tool", {"session_id": session, "cwd": str(src), "tool_name": "Read",
                                            "tool_input": {"file_path": "checkout/cart.js"}}, cwd=src, env=env)
            self.assert_handed(done)
            done = self.call(shop, "session-start", {"session_id": session, "cwd": str(src), "source": "startup"},
                             cwd=src, env=env)
            self.assertIn("Use pnpm.", under(done.stdout, "Project-wide rules:"))

    def test_a_symlinked_project(self):
        shop = self.shop(PNPM, CHECKOUT)
        link = shop.tmp / "link to shop"
        link.symlink_to(shop.dir)
        env = {"CLAUDE_PROJECT_DIR": str(link)}
        done = self.call(shop, "session-start", {"session_id": "s1", "cwd": str(link), "source": "startup"},
                         cwd=link, env=env)
        self.assertIn("Use pnpm.", under(done.stdout, "Project-wide rules:"))
        for number, path in enumerate((link / "src/checkout/cart.js", shop.dir / "src/checkout/cart.js")):
            done = self.call(shop, "tool", {"session_id": "l%d" % number, "cwd": str(link), "tool_name": "Read",
                                            "tool_input": {"file_path": str(path)}}, cwd=link, env=env)
            self.assert_handed(done)

    def test_a_pattern_scope(self):
        shop = self.shop(rule("tests", scope="\n  - src/**/*.test.js", instruction="Never skip a test."))
        (shop.dir / "src/ui/button.test.js").write_text("x\n")
        done = self.read(shop, "src/ui/button.test.js")
        self.assertIn("Never skip a test.", handed(done))
        self.assertIn("Never skip a test.", handed(self.read(shop, "src/a.test.js", session="s2")))
        self.assertEqual(self.read(shop, "src/ui/button.js", session="s3").stdout, "")
        done = self.tool(shop, "Bash", {"command": "node --test src/checkout/cart.test.js"}, session="s4")
        self.assertIn("Never skip a test.", handed(done))

    def test_two_records_with_the_same_id_are_both_handed_over(self):
        shop = self.shop(CHECKOUT)
        shop.keep("checkout-tests", CHECKOUT.replace(INSTRUCTION, "Keep the checkout tests green."))
        context = handed(self.read(shop))
        self.assertIn(INSTRUCTION, context)
        self.assertIn("Keep the checkout tests green.", context)
        self.assertEqual(self.read(shop).stdout, "")

    def test_a_copy_of_the_project_below_it_has_its_own_rules(self):
        shop = self.shop(CHECKOUT)
        copy = shop.tmp / "copy"
        shutil.copytree(str(shop.dir), str(copy), ignore=shutil.ignore_patterns(".git"))
        (copy / ".project-memory/rules/checkout-freeze.yaml").write_text(
            CHECKOUT.replace(INSTRUCTION, "The copy's own rule."))
        inner = shop.dir / ".claude" / "worktrees" / "w"
        inner.parent.mkdir(parents=True)
        shutil.move(str(copy), str(inner))
        done = self.call(shop, "tool", {"session_id": "s1", "cwd": str(inner), "tool_name": "Read",
                                        "tool_input": {"file_path": str(inner / "src/checkout/cart.js")}}, cwd=inner)
        self.assertIn("The copy's own rule.", handed(done))
        self.assertNotIn(INSTRUCTION, handed(done))

    def test_a_loader_that_fails_at_session_start_says_so_in_one_line(self):
        shop = self.shop(PNPM, CHECKOUT)
        plugin = shop.tmp / "plugin"
        shutil.copytree(str(REPO / "solution"), str(plugin), ignore=shutil.ignore_patterns("__pycache__"))
        (plugin / "scripts" / "recall.py").write_text("raise RuntimeError('broken on purpose')\n")
        run = plugin / "hooks" / "run.sh"
        done = self.start(shop, run=run)
        self.assertEqual(len(done.stdout.splitlines()), 1, done.stdout)
        self.assertIn("Project memory could not be loaded", done.stdout)
        self.assertNotIn("broken on purpose", done.stdout)
        self.assertEqual(done.stderr, "")
        self.assertEqual(self.read(shop, run=run).stdout, "")

    def test_a_broken_loader_lets_calls_that_only_mention_memory_go_on(self):
        shop = self.shop(PNPM, CHECKOUT)
        plugin = shop.tmp / "plugin"
        shutil.copytree(str(REPO / "solution"), str(plugin), ignore=shutil.ignore_patterns("__pycache__"))
        (plugin / "scripts" / "recall.py").write_text("raise RuntimeError('broken on purpose')\n")
        run = plugin / "hooks" / "run.sh"
        done = self.tool(shop, "Read", {"file_path": str(shop.dir / "CLAUDE.md")}, run=run)
        self.assertEqual((done.stdout, done.stderr), ("", ""))
        done = self.tool(shop, "Bash", {"command": "grep -n pnpm CLAUDE.md"}, run=run, session="s2")
        self.assertEqual((done.stdout, done.stderr), ("", ""))
        done = self.tool(shop, "Write", {"file_path": str(shop.rules / "a.yaml"), "content": "id: a\n"}, run=run)
        self.assertEqual(decided(done)[0], "deny")
        done = self.tool(shop, "Write", {"file_path": str(shop.dir / "CLAUDE.md"), "content": "x\n"}, run=run)
        self.assert_denied(done, adapter.REFUSE_UNCHECKED)

    def test_the_fallback_state_folder_is_the_users_own(self):
        shop = self.shop(CHECKOUT)
        temp = shop.tmp / "temp"
        temp.mkdir()
        env = {"CLAUDE_PLUGIN_DATA": None, "TMPDIR": str(temp)}
        self.assert_handed(self.read(shop, env=env))
        self.assertEqual(self.read(shop, env=env).stdout, "")
        made = list(temp.iterdir())
        self.assertEqual([path.name for path in made], ["never-say-it-twice-%d" % os.getuid()])
        self.assertEqual(made[0].stat().st_mode & 0o777, 0o700)

    def test_a_fallback_state_folder_made_by_another_user_is_not_used(self):
        temp = Shop(self).tmp / "temp"
        temp.mkdir()
        rules = [types.SimpleNamespace(stem="checkout-freeze")]
        with mock.patch.dict(os.environ), mock.patch.object(tempfile, "tempdir", str(temp)):
            os.environ.pop("CLAUDE_PLUGIN_DATA", None)
            state = adapter.state_folder()
            self.assertEqual(adapter.not_yet_handed(rules, state, "s1", "main"), rules)
            self.assertEqual(adapter.not_yet_handed(rules, state, "s1", "main"), [])
            with mock.patch.object(os, "getuid", return_value=os.getuid() + 1):  # the folder is now someone else's
                self.assertEqual(adapter.not_yet_handed(rules, state, "s1", "main"), rules)
                self.assertEqual(adapter.not_yet_handed(rules, state, "s2", "main"), rules)
                self.assertEqual(adapter.not_yet_handed(rules, state, "s2", "main"), rules)
        self.assertFalse((state / "s2").exists())

    def test_a_bad_character_class_in_one_record_silences_nothing(self):
        shop = self.shop(PNPM, CHECKOUT, rule("bad-class", scope="\n  - src/[z-a]*.js"))
        self.assertIn(START, self.start(shop).stdout)
        self.assert_handed(self.read(shop))
        done = self.call(shop, "prompt", self.s(shop, session="s2", prompt="look at @src/checkout/cart.js"))
        self.assertIn(INSTRUCTION, done.stdout)

    def test_stdin_that_is_not_json(self):
        shop = self.shop(PNPM, CHECKOUT)
        for data in ("", "not json"):
            self.assertIn(START, self.call(shop, "session-start", data).stdout)
            self.assertEqual(self.call(shop, "tool", data).stdout, "")
            self.assertEqual(self.call(shop, "prompt", data).stdout, "")
            self.assertIn("Use pnpm.", handed(self.call(shop, "helper-start", data)))
            self.assertEqual(self.call(shop, "stop", data).stdout, "")

    def test_a_project_without_rules_leaves_the_state_folder_alone(self):
        shop = self.shop()
        self.assertEqual(self.read(shop).stdout, "")
        self.assertEqual(self.tool(shop, "Bash", {"command": "cat src/checkout/cart.js"}).stdout, "")
        self.assertEqual(self.call(shop, "prompt", self.s(shop, prompt="look at src/checkout")).stdout, "")
        self.assertFalse((shop.tmp / "state").exists())

    def test_no_bytecode_is_written_into_the_plugin(self):
        shop = self.shop(PNPM, CHECKOUT)
        plugin = shop.tmp / "plugin"
        shutil.copytree(str(REPO / "solution"), str(plugin), ignore=shutil.ignore_patterns("__pycache__"))
        run = plugin / "hooks" / "run.sh"
        self.assertIn("Use pnpm.", self.start(shop, run=run).stdout)
        self.assert_handed(self.read(shop, run=run))
        self.assertEqual(list(plugin.rglob("__pycache__")), [])

    def test_state_folder_that_cannot_be_written(self):
        shop = self.shop(CHECKOUT)
        (shop.tmp / "afile").write_text("x\n")
        state = shop.tmp / "afile" / "x"
        self.assert_handed(self.read(shop, state=state))
        self.assert_handed(self.read(shop, state=state))

    def test_without_python(self):
        shop = self.shop(PNPM, CHECKOUT)
        empty = shop.tmp / "bin"
        empty.mkdir()
        (empty / "sh").symlink_to(os.path.realpath(SH))
        env = {"PATH": str(empty)}
        done = self.start(shop, env=env)
        self.assertEqual(len(done.stdout.splitlines()), 1, done.stdout)
        self.assertIn("Python 3", done.stdout)
        self.assertEqual(self.read(shop, env=env).stdout, "")

    def test_no_hook_ever_exits_2_or_prints_a_traceback(self):
        folder_record = self.shop(CHECKOUT)
        (folder_record.rules / "x.yaml").mkdir()
        file_store = self.shop()
        (file_store.dir / ".project-memory").write_text("not a folder\n")
        for shop in (folder_record, file_store):
            for source in ("startup", "resume"):
                self.start(shop, source)
            self.read(shop)
            self.tool(shop, "Bash", {"command": "cat src/checkout/cart.js"}, session="s2")
            self.call(shop, "prompt", self.s(shop, prompt="look at src/checkout/cart.js"))
            self.call(shop, "helper-start", self.s(shop, agent_id="a1", agent_type="general-purpose"))
            self.stop(shop)
            self.failed(shop)
            self.call(shop, "nonsense", self.s(shop))

    def test_the_raw_marks_name_every_instruction_file(self):
        for mark in ("claude.local.md", "claude.md", ".claude/rules", ".project-memory", "memory.sh"):
            self.assertIn(mark, adapter.MEMORY_MARKS)

    def test_the_time_shares_are_below_the_timeouts(self):
        with open(str(HOOKS / "hooks.json")) as handle:
            events = json.load(handle)["hooks"]
        timeout = {name: groups[0]["hooks"][0]["timeout"] for name, groups in events.items()}
        self.assertLess(adapter.CHECK_SECONDS, timeout["SessionStart"])
        for name in ("PreToolUse", "Stop"):
            self.assertLess(adapter.GUARD_SECONDS, timeout[name])

    def test_hooks_json_is_valid_and_names_the_wrapper(self):
        with open(str(HOOKS / "hooks.json")) as handle:
            config = json.load(handle)
        events = config["hooks"]
        self.assertEqual(set(events), {"SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure",
                                       "SubagentStart", "Stop"})
        for groups in events.values():
            for group in groups:
                for entry in group["hooks"]:
                    self.assertIn("run.sh", entry["command"])
        self.assertEqual(events["SessionStart"][0]["matcher"], "startup|resume|clear|compact")


if __name__ == "__main__":
    unittest.main()
