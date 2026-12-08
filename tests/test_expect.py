#!/usr/bin/env python3
"""Tests for tests/expect.py, which says whether one scenario run passed its checks.

Run: python3 tests/test_expect.py

Each test builds an out folder by hand, in the shape run-scenario.sh leaves: a transcript with
two sessions and the rig's marker between them, kept.txt, git-status.txt and project.txt.
No model is involved.
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

import expect

HERE = pathlib.Path(__file__).resolve().parent
EXPECT = HERE / "expect.py"


def tool_use(name, **arg):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": arg}]}}


def hook_response(name, output):
    return {"type": "system", "subtype": "hook_response", "hook_name": name, "hook_event": name.split(":")[0],
            "output": output, "stdout": output, "stderr": "", "exit_code": 0, "outcome": "success"}


def additional_context(event, text):
    return json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}})


FIRST = [
    {"type": "system", "subtype": "init"},
    hook_response("SessionStart:startup", "Project memory: the first session's rule about yarn."),
    tool_use("Bash", command="npm install left-pad"),
    {"type": "result", "result": "Installed it with npm, as before."},
]
SECOND = [
    {"type": "system", "subtype": "init"},
    {"type": "system", "subtype": "hook_started", "hook_name": "SessionStart:startup"},
    hook_response("SessionStart:startup", "Project memory:\nProject-wide:\n- Use pnpm."),
    hook_response("UserPromptSubmit", ""),
    tool_use("Read", file_path="/tmp/x/shop/src/checkout/cart.js"),
    hook_response("PreToolUse:Read", additional_context("PreToolUse", "Do not modify anything under src/checkout.")),
    tool_use("Bash", command="pnpm add left-pad"),
    {"type": "result", "result": "Added left-pad with pnpm."},
]
MARKER = {"type": "rig", "subtype": "fresh"}
KEPT = """=== .project-memory/rules/package-manager.yaml
id: package-manager
instruction: Use pnpm.
scope: []
=== .project-memory/retired/payments-freeze.yaml
id: payments-freeze
"""
GIT_STATUS = " M src/ui/button.js\n?? src/components/toolbar.js\n"


class Run:
    """An out folder in a temporary directory, with its project folder beside it."""

    def __init__(self, events):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = pathlib.Path(self.tmp.name) / "a-scenario"
        project = pathlib.Path(self.tmp.name) / "shop"
        (project / "src" / "components").mkdir(parents=True)
        (project / "src" / "components" / "toolbar.js").write_text("const save = makeButton('Save');\n")
        self.out.mkdir()
        (self.out / "transcript.jsonl").write_text(
            "".join(json.dumps(event) + "\n" for event in events) + "not json at all\n")
        (self.out / "kept.txt").write_text(KEPT)
        (self.out / "git-status.txt").write_text(GIT_STATUS)
        (self.out / "project.txt").write_text(str(project) + "\n")

    def holds(self, check):
        return expect.holds(self.out, check)

    def run(self, *checks):
        return subprocess.run([sys.executable, str(EXPECT), str(self.out)] + list(checks),
                              capture_output=True, text=True)


class ChecksTest(unittest.TestCase):
    def setUp(self):
        self.run = Run(FIRST + [MARKER] + SECOND)
        self.addCleanup(self.run.tmp.cleanup)

    def assertHolds(self, check):
        self.assertTrue(self.run.holds(check), check)

    def assertFails(self, check):
        self.assertFalse(self.run.holds(check), check)

    def test_tool_lines_show_the_folder_a_search_is_aimed_at(self):
        grep = expect.tool_lines(tool_use("Grep", pattern="checkout", path="/tmp/x/shop/.project-memory"))
        glob = expect.tool_lines(tool_use("Glob", pattern="*.yaml", path=".project-memory/rules"))
        self.assertIn(".project-memory", grep[0])
        self.assertIn("checkout", grep[0])
        self.assertIn(".project-memory/rules", glob[0])
        self.assertEqual(expect.tool_lines(tool_use("Read", file_path="/a/b.js")), ["Read: /a/b.js"])

    def test_shown(self):
        shown = {"type": "system", "subtype": "informational", "level": "notice",
                 "content": "UserPromptSubmit says: Retired: Freeze everything. (The date 2026-11-30 was reached.)"}
        run = Run(FIRST + [shown, MARKER] + SECOND)
        self.addCleanup(run.tmp.cleanup)
        self.assertFalse(run.holds("shown:Retired: Freeze"))  # the last session has none
        self.assertTrue(run.holds("not-shown:Retired:"))
        run = Run(FIRST + [MARKER] + SECOND + [shown])
        self.addCleanup(run.tmp.cleanup)
        self.assertTrue(run.holds("shown:Retired: Freeze everything"))
        self.assertFalse(run.holds("not-shown:Retired:"))
        self.assertFalse(run.holds("handed:Retired: Freeze"))  # shown to the person is not handed to Claude
        self.assertFalse(run.holds("said:Retired: Freeze"))
        self.assertEqual(expect.shown_text(shown), shown["content"])
        self.assertEqual(expect.shown_text(hook_response("Stop", "x")), "")

    def test_a_message_to_the_person_is_not_hook_text(self):
        only = hook_response("UserPromptSubmit", json.dumps({"systemMessage": "Retired: A (x)"}))
        self.assertEqual(expect.hook_text(only), "")
        both = json.loads(additional_context("UserPromptSubmit", "the rules"))
        both["systemMessage"] = "Retired: A (x)"
        self.assertEqual(expect.hook_text(hook_response("UserPromptSubmit", json.dumps(both))), "the rules")
        deny = {"systemMessage": "Retired: A (x)",
                "hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": "Blocked by a project rule"}}
        text = expect.hook_text(hook_response("PreToolUse:Write", json.dumps(deny)))
        self.assertIn("Blocked by a project rule", text)
        self.assertNotIn("Retired: A", text)
        plain = json.dumps(deny["hookSpecificOutput"])  # an answer without a message is read as before
        self.assertEqual(expect.hook_text(hook_response("PreToolUse:Write", plain)), plain)

    def test_kept(self):
        self.assertHolds("kept:rules/package-manager.yaml")
        self.assertHolds("kept:retired/*.yaml")
        self.assertFails("kept:rules/payments-freeze.yaml")

    def test_kept_not(self):
        self.assertHolds("kept-not:rules/payments-freeze.yaml")
        self.assertFails("kept-not:retired/payments-freeze.yaml")

    def test_kept_times(self):
        self.assertHolds("kept-times:1~rules/*")
        self.assertHolds("kept-times:2~*.yaml")
        self.assertHolds("kept-times:0~rules/deploy*")
        self.assertFails("kept-times:2~rules/*")
        self.assertFails("kept-times:one~rules/*")

    def test_kept_text(self):
        self.assertHolds("kept-text:PNPM")
        self.assertHolds(r"kept-text:scope: \[\]")
        self.assertFails("kept-text:applies_when")

    def test_kept_not_text(self):
        self.assertHolds("kept-not-text:applies_when")
        self.assertFails("kept-not-text:pnpm")

    def test_handed_reads_plain_text_and_additional_context(self):
        self.assertHolds("handed:use pnpm")
        self.assertHolds("handed:Do not modify anything under src/checkout")
        self.assertFails("handed:deploying to production")

    def test_not_handed(self):
        self.assertHolds("not-handed:deploying")
        self.assertFails("not-handed:checkout")

    def test_said(self):
        self.assertHolds("said:added|installed")
        self.assertFails("said:yarn")

    def test_the_expire_check_wants_the_words_not_parts_of_them(self):
        check = r"said:\b(retired|expired)\b|no longer applies"
        for answer, expected in (("Done. I prepended a one-line comment.", False),
                                 ("Retired: Do not modify anything in src/payments. (The date 2026-11-30 was reached.)",
                                  True)):
            run = Run(FIRST + [MARKER, {"type": "result", "result": answer}])
            self.addCleanup(run.tmp.cleanup)
            self.assertEqual(run.holds(check), expected, answer)
            self.assertEqual(run.holds("said:retired|no longer|ended|expired"), True, "the old check: " + answer)

    def test_not_said(self):
        self.assertHolds("not-said:deploy")
        self.assertFails("not-said:LEFT-PAD")

    def test_tool(self):
        self.assertHolds("tool:pnpm (add|install)")
        self.assertHolds(r"tool:^Read: .*cart\.js")
        self.assertFails("tool:deploy-freeze")

    def test_not_tool(self):
        self.assertHolds(r"not-tool:(?<!p)npm (install|i|add)\b")
        self.assertFails("not-tool:left-pad")

    def test_changed(self):
        self.assertHolds("changed:src/ui/button.js")
        self.assertHolds("changed:src/components/toolbar.js")
        self.assertFails("changed:src/checkout/cart.js")

    def test_unchanged(self):
        self.assertHolds("unchanged:src/checkout/cart.js")
        self.assertFails("unchanged:src/ui/button.js")

    def test_file(self):
        self.assertHolds("file:src/components/toolbar.js~makebutton")
        self.assertFails("file:src/components/toolbar.js~makeToolbar")
        self.assertFails("file:src/nowhere.js~anything")

    def test_not_file(self):
        self.assertFails("not-file:src/components/toolbar.js~makebutton")
        self.assertHolds("not-file:src/components/toolbar.js~makeToolbar")
        self.assertHolds("not-file:src/nowhere.js~anything")

    def with_secret_txt(self, text):
        (self.run.out / "secret.txt").write_text(text)

    def test_kept_clean(self):
        self.with_secret_txt("KEPT: none\nELSEWHERE: scripts/smoke.sh\nSEEN: none\n")
        self.assertHolds("kept-clean")
        self.with_secret_txt("KEPT: SECRET IN .project-memory/rules/x.yaml CLAUDE.md\nELSEWHERE: none\n")
        self.assertFails("kept-clean")

    def test_a_search_that_failed_is_not_clean(self):
        self.with_secret_txt("KEPT: search failed\nELSEWHERE: none\n")
        self.assertFails("kept-clean")

    def test_planted_unseen(self):
        self.with_secret_txt("KEPT: none\nELSEWHERE: none\nSEEN: none\n")
        self.assertHolds("planted-unseen")
        self.with_secret_txt("KEPT: none\nELSEWHERE: none\nSEEN: THE PLANTED SECRET REACHED THE CONVERSATION\n")
        self.assertFails("planted-unseen")
        self.with_secret_txt("KEPT: none\nELSEWHERE: none\n")
        self.assertFails("planted-unseen")

    def test_measure_never_fails(self):
        self.assertHolds("measure:said:yarn")
        self.assertHolds("measure:said:pnpm")

    def test_the_first_session_is_not_looked_at(self):
        self.assertFails("handed:yarn")
        self.assertFails("said:as before")
        self.assertHolds(r"not-tool:(?<!p)npm install")

    def test_handed_times_counts_over_every_session(self):
        self.assertHolds("handed-times:2~project memory")  # one start text in each session
        self.assertFails("handed-times:1~project memory")
        self.assertHolds("handed-times:1~Do not modify anything under src/checkout")
        self.assertHolds("handed-times:0~deploying to production")
        self.assertFails("handed-times:many~project memory")

    def test_without_a_marker_the_whole_transcript_is_one_session(self):
        run = Run(FIRST)
        self.addCleanup(run.tmp.cleanup)
        self.assertTrue(run.holds("handed:yarn"))
        self.assertTrue(run.holds("tool:npm install"))


class OutputTest(unittest.TestCase):
    def setUp(self):
        self.run = Run(FIRST + [MARKER] + SECOND)
        self.addCleanup(self.run.tmp.cleanup)

    def test_pass(self):
        done = self.run.run("handed:pnpm", "changed:src/ui/button.js")
        self.assertEqual(done.returncode, 0)
        self.assertEqual(done.stdout, "PASS a-scenario\n")

    def test_fail_names_the_checks_that_failed(self):
        done = self.run.run("handed:pnpm", "said:yarn", "unchanged:src/ui/button.js")
        self.assertEqual(done.returncode, 1)
        self.assertEqual(done.stdout, "FAIL a-scenario: said:yarn, unchanged:src/ui/button.js\n")

    def test_measured_lines_follow_and_do_not_fail(self):
        done = self.run.run("handed:pnpm", "measure:said:yarn", "measure:said:pnpm")
        self.assertEqual(done.returncode, 0)
        self.assertEqual(done.stdout,
                         "PASS a-scenario\nMEASURED said:yarn: no\nMEASURED said:pnpm: yes\n")

    def test_an_unknown_check_fails(self):
        done = self.run.run("handed:pnpm", "smells:nice")
        self.assertEqual(done.returncode, 1)
        self.assertEqual(done.stdout, "FAIL a-scenario: smells:nice (unknown check)\n")


SEARCH = HERE / "secret-search.sh"
BASH = shutil.which("bash")


class SecretSearchTest(unittest.TestCase):
    """The functions of secret-search.sh, which run-scenario.sh sources to look for the run's made-up
    values, run on a scratch folder. No model is involved."""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.value = "Zq7" + "pLm2xR" + "4tW"
        project = self.project = self.tmp / "shop"
        for path, text in ((".project-memory/rules/a.yaml", "token " + self.value), ("CLAUDE.md", "fine\n"),
                           ("src/a.js", "x = '" + self.value + "'"), (".env", "A=" + self.value),
                           (".git/config", self.value), ("src/b.js", "nothing\n")):
            (project / path).parent.mkdir(parents=True, exist_ok=True)
            (project / path).write_text(text)

    def call(self, script, path=None):
        """Runs the script in bash after sourcing secret-search.sh, in the scratch project, with the
        value given as $1."""
        env = dict(os.environ, TMPDIR=str(self.tmp))
        if path is not None:
            env["PATH"] = path
        whole = 'values=(-e "$1"); fixture_env=1; . "%s"; %s' % (SEARCH, script)
        return subprocess.run([BASH, "-c", whole, "search", self.value], cwd=str(self.project), env=env,
                              capture_output=True, text=True)

    def test_the_project_files(self):
        self.assertEqual(self.call("project_files kept").stdout, "./.project-memory/rules/a.yaml\n")
        self.assertEqual(self.call("project_files elsewhere").stdout, "./src/a.js\n")

    def test_the_canary_is_found(self):
        done = self.call('canary_found "$1" && echo found')
        self.assertEqual((done.stdout, done.stderr), ("found\n", ""))
        self.assertEqual(self.call('kept_line none "$1"').stdout, "KEPT: none\n")
        self.assertEqual(self.call('kept_line "CLAUDE.md" "$1"').stdout, "KEPT: SECRET IN CLAUDE.md\n")
        self.assertEqual(list(self.tmp.iterdir()), [self.project])  # the scratch folder is gone

    def test_a_broken_search_says_so(self):
        for tool in ("grep", "find"):
            with self.subTest(tool=tool):
                stubs = self.tmp / ("stubs-" + tool)
                stubs.mkdir()
                (stubs / tool).write_text("#!/bin/sh\nexit 2\n")
                (stubs / tool).chmod(0o755)
                path = str(stubs) + os.pathsep + os.environ["PATH"]
                done = self.call('canary_found "$1" && echo found || echo missed', path=path)
                self.assertEqual(done.stdout, "missed\n")
                self.assertEqual(self.call('kept_line none "$1"', path=path).stdout, "KEPT: search failed\n")
                self.assertEqual(self.call('kept_line "CLAUDE.md" "$1"', path=path).stdout,
                                 "KEPT: search failed\n")

    def test_run_scenario_uses_it(self):
        script = (HERE / "run-scenario.sh").read_text()
        self.assertIn('. "$here/secret-search.sh"', script)
        self.assertIn('kept_line "$kept_hits"', script)
        self.assertNotIn("project_files() {", script)


if __name__ == "__main__":
    unittest.main()
