#!/usr/bin/env python3
"""Tests for solution/scripts/enforce.py: what of a tool call matches a rule's checkable form.

Run: python3 tests/test_enforce.py

Plain functions on text: no project, no hook, no model.
"""
import pathlib
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "solution" / "scripts"))
import enforce  # noqa: E402


class CommandTest(unittest.TestCase):
    def match(self, command, *entries):
        return enforce.matched_command(command, list(entries))

    def test_first_words_and_parts(self):
        self.assertEqual(self.match("npm install left-pad", "npm install"), "npm install")
        self.assertEqual(self.match("cd app && npm install", "npm install"), "npm install")
        self.assertEqual(self.match("CI=1 sudo npm   install", "npm install"), "npm install")
        self.assertEqual(self.match("echo $(npm install)", "npm install"), "npm install")
        self.assertEqual(self.match("(npm install)", "npm install"), "npm install")
        self.assertEqual(self.match("pnpm install", "npm install"), "")
        self.assertEqual(self.match("npm view left-pad", "npm install"), "")
        self.assertEqual(self.match("npm", "npm install"), "")

    def test_the_first_entry_that_matches_is_given(self):
        self.assertEqual(self.match("npm ci", "npm install", "npm ci"), "npm ci")
        self.assertEqual(self.match("ls", "npm install", "npm ci"), "")
        self.assertEqual(self.match("npm ci"), "")

    def test_options_anywhere_after(self):
        self.assertEqual(self.match("git push origin main --force", "git push --force"), "git push --force")
        self.assertEqual(self.match("git push --force origin main", "git push --force"), "git push --force")
        self.assertEqual(self.match("git push origin main", "git push --force"), "")
        self.assertEqual(self.match("git push --force-with-lease", "git push --force"), "")

    def test_words_that_are_only_talked_about(self):
        for command in ('echo "npm install"', 'git commit -m "npm install fix"', "grep 'npm install' README.md",
                        'git commit -m "fix; npm install"', "echo npm install"):
            self.assertEqual(self.match(command, "npm install"), "", command)

    def test_quotes_around_the_command_itself(self):
        self.assertEqual(self.match('"npm" install', "npm install"), "npm install")
        self.assertEqual(self.match("npm 'install'", "npm install"), "npm install")

    def test_a_command_that_cannot_be_split(self):
        self.assertEqual(self.match("npm install '", "npm install"), "")
        self.assertEqual(enforce.command_parts("npm install '"), [])

    def test_wrappers_and_settings_are_passed_over(self):
        self.assertEqual(enforce.command_parts("A=1 B=2 env time npm ci && ! ls"), [["npm", "ci"], ["ls"]])


class WrittenTest(unittest.TestCase):
    def test_plain_writers(self):
        w = enforce.written_paths
        self.assertEqual(w("rm -rf legacy/old"), ["legacy/old"])
        self.assertEqual(w("echo x > legacy/a.txt"), ["legacy/a.txt"])
        self.assertEqual(w("echo x >legacy/a.txt"), ["legacy/a.txt"])
        self.assertEqual(w("cat a >> legacy/a.txt 2>/dev/null"), ["legacy/a.txt"])
        self.assertEqual(w("cp a.txt legacy/"), ["legacy/"])
        self.assertEqual(w("sed -i.bak s/a/b/ legacy/a.txt"), ["s/a/b/", "legacy/a.txt"])
        self.assertEqual(w("perl -pi -e s/a/b/ legacy/a.txt"), ["s/a/b/", "legacy/a.txt"])
        self.assertEqual(w("git checkout -- legacy/a.txt"), ["legacy/a.txt"])
        self.assertEqual(w("git rm -q legacy/a.txt"), ["legacy/a.txt"])
        self.assertEqual(w("ls legacy && mv legacy/a legacy/b"), ["legacy/a", "legacy/b"])
        self.assertEqual(w("sudo touch 'legacy/my file.txt'"), ["legacy/my file.txt"])

    def test_reads_write_nothing(self):
        w = enforce.written_paths
        self.assertEqual(w("cp legacy/a.txt /tmp/a.txt"), ["/tmp/a.txt"])
        self.assertEqual(w("sed -n 1p legacy/a.txt"), [])
        self.assertEqual(w("cat legacy/a.txt | grep x"), [])
        self.assertEqual(w("git status legacy"), [])
        self.assertEqual(w("ls legacy 2>&1 >/dev/null"), [])
        self.assertEqual(w('echo "a > legacy/a.txt"'), [])
        self.assertEqual(w("rm legacy/a '"), [])


class ReviewTest(unittest.TestCase):
    """What the review of the whole branch found."""

    def test_a_command_inside_if_or_for(self):
        match = lambda command: enforce.matched_command(command, ["npm install"])
        self.assertEqual(match("if true; then npm install; fi"), "npm install")
        self.assertEqual(match("if npm install; then echo ok; else npm install; fi"), "npm install")
        self.assertEqual(match("while true; do npm install; done"), "npm install")
        self.assertEqual(enforce.written_paths("for f in a b; do rm legacy/$f; done"), ["legacy/$f"])

    def test_a_command_by_its_full_path_or_over_two_lines(self):
        match = lambda command: enforce.matched_command(command, ["npm install"])
        self.assertEqual(match("/usr/bin/npm install"), "npm install")
        self.assertEqual(match("npm \\\n  install left-pad"), "npm install")
        self.assertEqual(enforce.written_paths("/bin/rm -f legacy/a"), ["legacy/a"])

    def test_perl_with_a_module_and_git_restore_staged_write_nothing(self):
        self.assertEqual(enforce.written_paths("perl -Mstrict -ne print legacy/a.txt"), [])
        self.assertEqual(enforce.written_paths("perl -Mstrict -pi -e s/a/b/ legacy/a.txt"), ["s/a/b/", "legacy/a.txt"])
        self.assertEqual(enforce.written_paths("git restore --staged legacy/a.txt"), [])
        self.assertEqual(enforce.written_paths("git restore --staged --worktree legacy/a.txt"), ["legacy/a.txt"])

    def test_git_checkout_of_a_branch_writes_no_path(self):
        w = enforce.written_paths
        self.assertEqual(w("git checkout -b src/checkout/fix-typo"), [])
        self.assertEqual(w("git checkout -B legacy/next origin/main"), [])
        self.assertEqual(w("git checkout legacy/next", exists=lambda path: False), [])
        self.assertEqual(w("git checkout legacy/a.txt", exists=lambda path: True), ["legacy/a.txt"])
        self.assertEqual(w("git checkout main -- legacy/a.txt", exists=lambda path: False), ["legacy/a.txt"])
        self.assertEqual(w("git checkout legacy/a.txt"), ["legacy/a.txt"])  # nobody to ask: counted

    def test_paths_a_command_removes_moves_or_restores_whole(self):
        s = enforce.swept_paths
        self.assertEqual(s("rm -rf src"), ["src"])
        self.assertEqual(s("mv src old"), ["src"])
        self.assertEqual(s("git checkout -- ."), ["."])
        self.assertEqual(s("git restore ."), ["."])
        self.assertEqual(s("git rm -r src"), ["src"])
        self.assertEqual(s("mv a.txt src/"), ["a.txt"])  # the file goes away; the folder it goes into stays
        for command in ("cp README.md src/", "touch src", "mkdir -p src/new", "echo x > src", "git checkout -b src/x"):
            self.assertEqual(s(command), [], command)


class NamedTest(unittest.TestCase):
    def test_entries_written_out(self):
        n = enforce.named_entries
        self.assertEqual(n("run `npm  install` this once", ["npm install", "npm ci"]), ["npm install"])
        self.assertEqual(n("install it with npm", ["npm install"]), [])
        self.assertEqual(n("pnpm install is what we use", ["npm install"]), [])
        self.assertEqual(n("do a git push --force, just this once", ["git push --force"]), ["git push --force"])


if __name__ == "__main__":
    unittest.main()
