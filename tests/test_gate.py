#!/usr/bin/env python3
"""Tests for solution/hooks/gate.py, which tells what one tool call does to project memory.

Run: python3 tests/test_gate.py

Each test builds a small throwaway project, shop/, with a store (.project-memory/), a CLAUDE.md,
a .claude/rules/x.md and a link mem -> .project-memory, and a throwaway plugin folder with both
launchers of the writer. It asks gate.judge about tool calls aimed at them. Nothing is run.
"""
import os
import pathlib
import shutil
import sys
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "solution" / "hooks"))
import gate  # noqa: E402


def writer_call(launcher, verb="keep", name="some-id", word="'EOF'", body="id: some-id\ninstruction: Use pnpm.\n",
                opener_tail="", tail="", folder=""):
    """The writer's call the way Claude writes it: the launcher, a verb, a name, the project folder
    when one is given (as it is written, quotes and all) and a heredoc."""
    closing = word.strip("'\"")
    name = name + " " + folder if folder else name
    return 'sh "%s" %s %s <<%s%s\n%s%s\n%s' % (launcher, verb, name, word, opener_tail, body, closing, tail)


CAT = "cat .project-memory/rules/a.yaml | "  # a read of the store, piped on


class GateTest(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        shop = self.shop = self.tmp / "shop"
        (shop / ".project-memory" / "rules").mkdir(parents=True)
        (shop / ".project-memory" / "rules" / "a.yaml").write_text("id: a\n")
        (shop / ".claude" / "rules").mkdir(parents=True)
        (shop / ".claude" / "rules" / "x.md").write_text("Use pnpm.\n")
        (shop / "CLAUDE.md").write_text("# Shop\n")
        (shop / "src").mkdir()
        (shop / "src" / "a.js").write_text("let a = 1;\n")
        (shop / "docs").mkdir()
        os.symlink(".project-memory", str(shop / "mem"))
        self.plugin = self.tmp / "plugin"
        self.other = self.tmp / "other-plugin"
        for root in (self.plugin, self.other):
            for skill in ("remember", "recheck"):
                (root / "skills" / skill).mkdir(parents=True)
                (root / "skills" / skill / "memory.sh").write_text("#!/bin/sh\n")
        self.remember = str(self.plugin / "skills" / "remember" / "memory.sh")
        self.recheck = str(self.plugin / "skills" / "recheck" / "memory.sh")

    def kind(self, tool, tool_input, cwd=None):
        return gate.judge(tool, tool_input, str(cwd or self.shop), str(self.plugin)).kind

    def bash(self, command, cwd=None):
        return self.kind("Bash", {"command": command}, cwd)

    # --- The table of the brief ---

    def test_table(self):
        shop = self.shop
        store_file = str(shop / ".project-memory" / "rules" / "a.yaml")
        pm = ".project-memory"
        cases = [
            # File tools
            ("Write", {"file_path": store_file, "content": "x"}, None, "direct"),
            ("Edit", {"file_path": store_file, "old_string": "a", "new_string": "b"}, None, "direct"),
            ("Write", {"file_path": "../shop/.project-memory/rules/a.yaml", "content": "x"}, shop / "src", "direct"),
            ("Write", {"file_path": "mem/rules/a.yaml", "content": "x"}, None, "direct"),
            ("NotebookEdit", {"notebook_path": store_file + ".ipynb", "new_source": "x"}, None, "direct"),
            ("Write", {"file_path": "src/a.js", "content": "x"}, None, ""),
            ("Read", {"file_path": "src/a.js"}, None, ""),
            ("Grep", {"pattern": "pnpm"}, None, ""),
            ("Glob", {"pattern": "**/*.js"}, None, ""),
            ("Read", {"file_path": ".project-memory/rules/a.yaml"}, None, "read"),
            ("Grep", {"pattern": "pnpm", "path": ".project-memory"}, None, "read"),
            ("Write", {"file_path": "CLAUDE.md", "content": "x"}, None, "instruction"),
            ("Edit", {"file_path": "docs/CLAUDE.md", "old_string": "a", "new_string": "b"}, None, "instruction"),
            ("Write", {"file_path": ".claude/rules/x.md", "content": "x"}, None, "instruction"),
            ("Write", {"file_path": "CLAUDE.local.md", "content": "x"}, None, "instruction"),
            # Review round 1: names in another case are the same file on some file systems
            ("Write", {"file_path": ".Project-Memory/x", "content": "x"}, None, "direct"),
            ("Write", {"file_path": "claude.md", "content": "x"}, None, "instruction"),
            ("Write", {"file_path": "Claude.local.md", "content": "x"}, None, "instruction"),
            ("Write", {"file_path": ".Claude/Rules/x.md", "content": "x"}, None, "instruction"),
            # Reads and git in the shell
            ("Bash", {"command": "cat .project-memory/rules/a.yaml"}, None, "read"),
            ("Bash", {"command": "ls .project-memory/rules"}, None, "read"),
            ("Bash", {"command": "git add .project-memory"}, None, "read"),
            ("Bash", {"command": "git diff -- .project-memory"}, None, "read"),
            # Writes in the shell
            ("Bash", {"command": "echo x > .project-memory/rules/a.yaml"}, None, "direct"),
            ("Bash", {"command": "mv a .project-memory/rules/"}, None, "direct"),
            ("Bash", {"command": "rm -r .project-memory"}, None, "direct"),
            ("Bash", {"command": "sed -i s/a/b/ .project-memory/rules/a.yaml"}, None, "direct"),
            ("Bash", {"command": 'python3 -c "import sys" .project-memory/rules/a.yaml'}, None, "direct"),
            ("Bash", {"command": "cat a > .project-memory/x"}, None, "direct"),
            ("Bash", {"command": "touch a.yaml"}, shop / pm / "rules", "direct"),
            ("Bash", {"command": "cd .project-memory/rules && touch a.yaml"}, None, "direct"),
            # Not about memory
            ("Bash", {"command": "npm test"}, None, ""),
            ("Bash", {"command": "git status"}, None, ""),
            ("Bash", {"command": "cat README.md"}, None, ""),
            # Instruction files in the shell
            ("Bash", {"command": 'echo "x" >> CLAUDE.md'}, None, "instruction-shell"),
            ("Bash", {"command": "cat CLAUDE.md"}, None, ""),
        ]
        for tool, tool_input, cwd, want in cases:
            with self.subTest(tool=tool, tool_input=tool_input, cwd=cwd):
                self.assertEqual(self.kind(tool, tool_input, cwd), want)

    def test_details(self):
        verdict = gate.judge("Write", {"file_path": "CLAUDE.md", "content": "x"}, str(self.shop), str(self.plugin))
        self.assertEqual(verdict, gate.Verdict("instruction", str(self.shop / "CLAUDE.md")))
        command = writer_call(self.remember)
        self.assertEqual(gate.judge("Bash", {"command": command}, str(self.shop), str(self.plugin)),
                         gate.Verdict("writer", command))
        command = 'echo "x" >> CLAUDE.md'
        self.assertEqual(gate.judge("Bash", {"command": command}, str(self.shop), str(self.plugin)),
                         gate.Verdict("instruction-shell", command))

    # --- The writer ---

    def test_writer_of_both_skills(self):
        self.assertEqual(self.bash(writer_call(self.remember)), "writer")
        self.assertEqual(self.bash(writer_call(self.recheck, verb="retire")), "writer")
        self.assertEqual(self.bash(writer_call(self.remember, verb="review", word='"END"')), "writer")
        self.assertEqual(self.bash('sh "%s" activate some-id' % self.recheck), "writer")
        self.assertEqual(self.bash("sh '%s' activate some-id\n" % self.recheck), "writer")
        # A record whose own lines hold ; | $( ) and quotes is still only data in a quoted heredoc.
        body = "id: x\ninstruction: Run a; b | c $(d) `e` 'f\" > .project-memory/y\n"
        self.assertEqual(self.bash(writer_call(self.remember, body=body)), "writer")
        # The launcher named through .. is still the plugin's own once resolved.
        indirect = str(self.plugin / "skills" / "recheck" / ".." / "remember" / "memory.sh")
        self.assertEqual(self.bash(writer_call(indirect)), "writer")

    def test_replace_is_the_writers_call(self):
        self.assertEqual(self.kind("Bash", {"command": writer_call(self.remember, verb="replace", name="use-npm")}), "writer")
        self.assertNotEqual(self.kind("Bash", {"command": writer_call(self.remember, verb="replaced", name="use-npm")}), "writer")

    def test_block_unblock_and_except_are_the_writers_calls(self):
        for verb in ("block", "unblock", "except"):
            command = writer_call(self.remember, verb=verb, name="legacy-freeze")
            self.assertEqual(self.kind("Bash", {"command": command}), "writer", verb)
            self.assertTrue(gate.writer_text(command).startswith(verb + " legacy-freeze\n"), verb)
        self.assertNotEqual(self.kind("Bash", {"command": writer_call(self.remember, verb="blocks")}), "writer")

    def test_writer_with_more_is_judged_as_a_command(self):
        write = "echo x > .project-memory/rules/b.yaml"
        self.assertEqual(self.bash(writer_call(self.remember, opener_tail="; " + write)), "direct")
        self.assertEqual(self.bash(writer_call(self.remember, tail=write + "\n")), "direct")
        self.assertEqual(self.bash(writer_call(self.remember, tail="; " + write + "\n")), "direct")

    def test_not_writer(self):
        calls = [
            writer_call(self.remember, opener_tail=" | tee out.txt"),
            writer_call(self.remember, word="EOF"),
            writer_call(self.remember, name="$(touch x)"),
            'sh "%s" keep some-id $(touch x) <<\'EOF\'\nid: a\nEOF\n' % self.remember,
            writer_call(str(self.other / "skills" / "remember" / "memory.sh")),
            writer_call(self.remember, body="id: a\nEOF\ntouch x\n"),
            writer_call(self.remember, body="id: a\n", tail="touch x\n"),
            writer_call(self.remember, verb="erase"),
            writer_call(self.remember, name="-rf"),
            writer_call(self.remember) + "EOF\n",
            'sh "%s" keep some-id <<\'EOF\'\nid: a\n' % self.remember,  # never closed
            'sh "%s" keep some-id <<-\'EOF\'\nid: a\n\tEOF\n' % self.remember,
            'sh "%s" keep some-id &' % self.remember,
            'sh "%s" keep some-id > out.txt' % self.remember,
            'sh "%s"\nkeep some-id' % self.remember,
            'bash "%s" activate some-id' % self.remember,
            'sh "%s" activate some-id `touch x`' % self.remember,
            'sh "$HOME/%s" activate some-id' % self.remember,
        ]
        for command in calls:
            with self.subTest(command=command):
                self.assertNotEqual(self.bash(command), "writer")
        for root in (None, "", "relative", 5):
            with self.subTest(plugin_root=root):
                verdict = gate.judge("Bash", {"command": writer_call(self.remember)}, str(self.shop), root)
                self.assertNotEqual(verdict.kind, "writer")

    def test_writer_with_a_project_folder(self):
        for folder in ('"/abs/path/shop"', "/abs/path/shop", '"/abs/my shop"', '"/a/b_c-d.e+f,g@h%i=j"'):
            for launcher in (self.remember, self.recheck):
                with self.subTest(folder=folder, launcher=launcher):
                    command = writer_call(launcher, folder=folder)
                    self.assertEqual(self.bash(command), "writer")
                    self.assertEqual(gate.writer_folder(command), folder.strip('"'))
            command = 'sh "%s" activate some-id %s' % (self.recheck, folder)
            self.assertEqual(self.bash(command), "writer")
            self.assertEqual(gate.writer_folder(command), folder.strip('"'))
        self.assertEqual(gate.writer_folder(writer_call(self.remember)), "")
        self.assertEqual(gate.writer_folder('sh "%s" activate some-id' % self.recheck), "")
        for folder in ("/", "//", '"/a "'):  # today's behaviour, pinned
            with self.subTest(folder=folder):
                self.assertEqual(self.bash(writer_call(self.remember, folder=folder)), "writer")

    def test_writer_text_leaves_the_paths_out(self):
        command = writer_call(self.remember, verb="retire", name="old-id", folder='"/abs/path/shop"',
                              body="id: old-id\nreason: done\n")
        self.assertEqual(gate.writer_text(command), "retire old-id\nid: old-id\nreason: done\nEOF\n")
        self.assertEqual(gate.writer_text('sh "%s" activate some-id /abs/shop' % self.recheck), "activate some-id\n")
        for odd in (None, 5, "", "npm test", "x" * 100000):
            with self.subTest(command=odd):
                self.assertEqual(gate.writer_text(odd), "")

    def test_writer_with_a_folder_that_is_not_plain(self):
        folders = ["shop", '"shop"', "./shop", "~/shop", '"~/shop"', '"$HOME/shop"', "/a/$HOME", "/a/`touch x`",
                   '"/a/`touch x`"', '"/a/../b"', "/a/../b", "/a/..", "/a/b*", "/a/b?", "/a/[b]", "'/a/b'",
                   '"/a/b\\c"', '"/a/b\tc"', "/a/b /c", "/abs/shop extra", "/abs/shop; rm x", "/abs/shop;rm x",
                   '"/abs/shop"; rm x', "/abs/shop|tee x", "/abs/shop&", "/abs/shop>x", "/a/b{c,d}",
                   '"/a/b"c', '"/a/b', "/a/b\x01"]
        for folder in folders:
            with self.subTest(folder=folder):
                command = writer_call(self.remember, folder=folder)
                self.assertNotEqual(self.bash(command), "writer")
                self.assertEqual(gate.writer_folder(command), "")
        self.assertNotEqual(self.bash('sh "%s" activate some-id /abs/shop /abs/other' % self.recheck), "writer")
        # today's behaviour, pinned
        odd_calls = [writer_call(self.remember, folder='"/a\nb"'),
                     writer_call(self.remember, folder='"/a\0b"'),
                     writer_call(self.remember, folder='"/a" "/b"'),
                     'sh "%s" activate some-id /abs/shop <<< x' % self.recheck,
                     'sh "%s" keep some-id <<\'EOF\' /abs/shop\nid: a\nEOF\n' % self.remember,
                     writer_call(self.remember, folder="/abs/shop").replace("\n", "\r\n")]
        for command in odd_calls:
            with self.subTest(command=command):
                self.assertNotEqual(self.bash(command), "writer")
        self.assertEqual(self.bash(writer_call(self.remember, folder="/abs/shop; rm -rf .project-memory")), "direct")
        for odd in (None, 5, "", "x" * 100000):
            self.assertEqual(gate.writer_folder(odd), "")

    # --- Shell commands the plain split must not get wrong ---

    def test_shell_edges(self):
        cases = [
            ("cat x # it's a note\nrm -rf .project-memory", "direct"),
            ("cat $(rm -rf .project-memory)", "direct"),
            ("cat `rm -rf .project-memory`", "direct"),
            ("find .project-memory | xargs rm", "direct"),
            ("find .project-memory -name '*.yaml' -delete", "direct"),
            ("find .project-memory -exec rm {} +", "direct"),
            ("find .project-memory -name '*.yaml'", "read"),
            ("ls .project-memory & rm -r .project-memory", "direct"),
            ("ls .project-memory 2>/dev/null", "read"),
            ("cat .project-memory/rules/a.yaml 2>&1 | head", "read"),
            ("git show HEAD:.project-memory/rules/a.yaml > .project-memory/rules/b.yaml", "direct"),
            ("cd mem && rm a.yaml", "direct"),
            ("(cd .project-memory && rm a.yaml)", "direct"),
            ("sh <<'EOF'\nrm -rf .project-memory\nEOF", "direct"),
            ("cat <<EOF > notes.md\n$(rm .project-memory/rules/a.yaml)\nEOF", "direct"),
            ("cat > notes.md <<'EOF'\nfoo; rm x | y && z\nEOF", ""),
            ('git commit -m "$(cat <<\'EOF\'\nKeep .project-memory; it | holds rules\nEOF\n)"', "read"),
            ("cat .project-memory/rules/a.yaml; echo x >> CLAUDE.md", "direct"),
            ("echo 'a ; .project-memory' > notes.md", "direct"),
            ("echo $'it\\'s' ; rm .project-memory/rules/a.yaml", "direct"),
            ("tee -a .claude/rules/x.md < note.txt", "instruction-shell"),
            ("git log --output=.project-memory/x -- .project-memory", "direct"),
            ("echo .project-memory.bak", ""),
            # Review round 1: a # after ) is not a comment
            ("ls .project-memory $(true)#; rm -rf .project-memory", "direct"),
            ("ls .project-memory <(true)#; rm -rf .project-memory", "direct"),
            # Review round 1: arithmetic that is not, and << inside ((
            ("ls $((cat x); rm -rf .project-memory)", "direct"),
            ("((1<<'EOF')); cat x\nrm -rf .project-memory\nEOF", "direct"),
            # Review round 1: git that reads, and git that writes
            ("git commit -m \"Project memory\" .project-memory", "read"),
            ("git status .project-memory", "read"),
            ("git log -p -- .project-memory/rules/a.yaml", "read"),
            ("git mv a.yaml .project-memory/rules/x.yaml", "direct"),
            ("git checkout HEAD~3 -- .project-memory", "direct"),
            ("git restore --source=HEAD~3 .project-memory", "direct"),
            ("git archive -o .project-memory/x.tar HEAD", "direct"),
            ("git format-patch -o .project-memory HEAD~1", "direct"),
            ("git worktree add .project-memory/wt", "direct"),
            ("git rm -r .project-memory", "direct"),
            ("git clean -fdx .project-memory", "direct"),
            ("git -C .project-memory apply /tmp/p", "direct"),
            ("git -C .project-memory status", "direct"),
            ("git diff --ext-diff -- .project-memory", "direct"),
            ("git grep -O x -- .project-memory", "direct"),
            # Review round 1: case, and quoted or escaped spellings of the store
            ("echo x > .PROJECT-MEMORY/a", "direct"),
            ("echo x > .project-\\\nmemory/a", "direct"),
            ("echo x > .project-me''mory/a", "direct"),
            ("echo x > .project\\-memory/a", "direct"),
            ("echo x > .project-memor\"y\"/a", "direct"),
            ("echo x >> claude.md", "instruction-shell"),
            # Review round 2: a # after the ) of a grouping starts a comment; after $( ) or <( ) it does not
            ("(ls .project-memory)# it's\nrm -rf .project-memory", "direct"),
            ("(cat .project-memory/a)#'\nrm -rf .project-memory\n#'", "direct"),
            ("ls .project-memory && (ls .project-memory)#'\nrm -rf .project-memory\n'", "direct"),
            # Review round 2: git options may be abbreviated
            ("git grep --open=rm x -- .project-memory", "direct"),
            ("git grep --open-f=rm x -- .project-memory", "direct"),
            ("git diff --ext -- .project-memory", "direct"),
            ("git log --out=.project-memory/x", "direct"),
            ("git grep -n token -- .project-memory", "read"),
            ("git diff --stat -- .project-memory", "read"),
            ("git --no-pager log -- .project-memory", "read"),
            # Follow-up: plain text filters after a read of the store
            ("grep -rn x --exclude-dir=.project-memory . | cut -c1-200", "read"),
            ("cat .project-memory/rules/a.yaml | sort | uniq -c | head", "read"),
            ("ls .project-memory/rules | tr a-z A-Z", "read"),
            ("git log --oneline -- .project-memory | sed -n 1,5p", "read"),
            ("cat .gitignore README.md; ls -a; grep -rn -i \"database\\|postgres\\|DB_\" --exclude-dir=.git "
             "--exclude-dir=.project-memory . | cut -c1-200", "read"),
            ("ls .project-memory | sort -r -k 2 | uniq -f 1 -c | nl | column -t | fold -w 80 | rev | expand", "read"),
            ("ls .project-memory | sed -n '$p'", "read"),
            (CAT + "sort -o x", "direct"),
            (CAT + "sort -ro x", "direct"),
            (CAT + "sort --output=x", "direct"),
            (CAT + "sort --out=x", "direct"),
            (CAT + "sort --compress-program=sh", "direct"),
            (CAT + "uniq a b", "direct"),
            (CAT + "uniq -c b", "direct"),
            (CAT + "sed -n 'w out'", "direct"),
            (CAT + "sed -n 1w/tmp/x", "direct"),
            (CAT + "sed 1,5p", "direct"),
            (CAT + "sed -n 1p x", "direct"),
            (CAT + "sed -i s/a/b/", "direct"),
            (CAT + "awk '{print > \"x\"}'", "direct"),
            (CAT + "xargs rm", "direct"),
            (CAT + "tee x", "direct"),
            (CAT + "cut -c1-5 > .project-memory/x", "direct"),
            (CAT + "cut -c1-5 > out.txt", "direct"),
            # Follow-up fix: a word is judged as the shell sees it, inner quotes and backslashes taken out
            (CAT + 'sort --"output"=CLAUDE.md', "direct"),
            (CAT + 'sort --out"put"=x', "direct"),
            (CAT + "sort --out\\put=x", "direct"),
            (CAT + 'sort --"compress-program"=sh -S 1k', "direct"),
            (CAT + 'sort -"o" x', "direct"),
            (CAT + 'uniq -"c" a b', "direct"),
            (CAT + "sed -n '1'\"w\"x", "direct"),
            ('find .project-memory -"delete"', "direct"),
            ('find .project-memory -de"lete"', "direct"),
            ("find .project-memory -ex\\ec rm {} +", "direct"),
            ('rg --"pre"=sh x .project-memory', "direct"),
            ('git log --"out"=x -- .project-memory', "direct"),
            ('git -"C" .project-memory status', "direct"),
            ('"rm" -rf .project-memory', "direct"),
            ("r\\m -rf .project-memory", "direct"),
            ('c"a"t .project-memory/rules/a.yaml > x', "direct"),
            ("sort $OPT x | cat .project-memory/rules/a.yaml", "read"),
            (CAT + "sort $OPT=x", "direct"),
            ('"cat" .project-memory/rules/a.yaml', "read"),
            ('cat ".project-memory/rules/a.yaml" | sort', "read"),
            ('grep -rn "x y" --exclude-dir=".project-memory" . | cut -c1-200', "read"),
            ("git log --oneline -- \".project-memory\" | sed -n '1,5p'", "read"),
            ('grep -n "foo$" .project-memory/rules/a.yaml', "read"),
            ('git log -m "$(echo --output=x)" -- .project-memory', "direct"),
            ('git commit -m "$(echo a)" "$(echo --output=x)" .project-memory', "direct"),
            ('git commit -m "$(echo Keep it)" .project-memory', "read"),
            ("cat `echo /other`/.project-memory/rules/st.yaml", "direct"),
            ("cat $(echo /other)/.project-memory/rules/st.yaml", "direct"),
            # Follow-up fix round 2: an expansion makes a part not a read, whether or not it names the store
            ('X=". -delete -o -name"; find $X=.project-memory', "direct"),
            ("rg $X=.project-memory", "direct"),
            ("rg $X<.project-memory/rules/a.yaml", "direct"),
            ("rg $X'='.project-memory", "direct"),
            ("git log $X=.project-memory", "direct"),
            ("cat $D/.project-memory/rules/st.yaml", "direct"),
            ('cat "$D"/.project-memory/x', "direct"),
            ('git commit -m "x"$Y .project-memory', "direct"),
            ('git commit --message="x"$Y .project-memory', "direct"),
            ('git commit -m "$(rm -rf .project-memory)"', "direct"),
            ('git commit -am "$(rm -rf .project-memory)" .project-memory', "direct"),
            ("git commit -am \"$(cat <<'EOF'\nfix\nEOF\n)\" .project-memory", "read"),
            ("git commit -asm \"$(cat <<'EOF'\nfix\nEOF\n)\" .project-memory", "read"),
            ('git commit --message="$(echo fix)" .project-memory', "read"),
            ('git commit -m "Project memory: add a rule" -- .project-memory', "read"),
            ("git add .project-memory && git commit -m \"$(cat <<'EOF'\nAdd a rule\nEOF\n)\"", "read"),
            ('git log -am "$(echo x)" -- .project-memory', "direct"),
            # Follow-up: git check-ignore is a read
            ("git check-ignore -v .project-memory/rules/x.yaml", "read"),
            ("git check-ignore -q .project-memory", "read"),
            ("git check-ignore -v .env .project-memory; git status --short", "read"),
            ("git -C .project-memory check-ignore x", "direct"),
            ("git check-ignore $X .project-memory", "direct"),
            ("git check-ignore .project-memory > .project-memory/x", "direct"),
            ("git check-ignore -v .env", ""),
            ('echo "$HOME"', ""),
            ('cat "$FILE" | sort -o out.txt', ""),
            ('find . -name "*.js" -delete', ""),
            (CAT + "sort `echo --output=x`", "direct"),
            # Review round 1: an option before cd's folder
            ("cd -P mem && touch a", "direct"),
        ]
        for command, want in cases:
            with self.subTest(command=command):
                self.assertEqual(self.bash(command), want)

    def test_commands_that_only_talk_about_the_store(self):
        body = "\nAdds a rule in .project-memory/rules/x.yaml.\n\nCo-Authored-By: x\nEOF\n)\""
        cases = [
            # The usual way Claude opens a pull request, and the same body for git commit.
            ("gh pr create --title \"Add a rule\" --body \"$(cat <<'EOF'" + body, "read"),
            ("git commit -m \"$(cat <<'EOF'" + body, "read"),
            ("gh pr create --title 'Add a rule' --body='$(no)' --body=\"$(cat <<'EOF'" + body, "read"),
            ("gh pr create -t \"x\" -b \"$(echo see .project-memory)\"", "read"),
            ("gh pr create --body 'Keeps the rules in .project-memory'", "read"),
            ("gh issue comment 5 --body 'see .project-memory'", "read"),
            ("gh pr edit 5 -b 'see .project-memory'", "read"),
            ("gh pr view 5 --comments | grep .project-memory", "read"),
            ("gh pr list --search .project-memory", "read"),
            ("gh pr status .project-memory", "read"),
            ("gh pr ready 5 && ls .project-memory", "read"),
            ("gh pr review 5 --comment -b 'see .project-memory'", "read"),
            ("gh issue view 5 .project-memory", "read"),
            ("gh issue list .project-memory", "read"),
            ("gh issue status .project-memory", "read"),
            ("gh issue create -t 'Rules' -b 'see .project-memory'", "read"),
            ("gh issue edit 5 -t 'see .project-memory'", "read"),
            ("gh pr comment 5 -b 'see .project-memory'", "read"),
            ("gh pr comment 5 --body \"see .project-memory\"", "read"),
            ("gh pr create --body-file .project-memory/rules/x.yaml", "read"),
            ("echo 'see .project-memory'", "read"),
            ("echo see .project-memory 2>/dev/null", "read"),
            ("printf '%s\\n' .project-memory", "read"),
            ("test -d .project-memory && echo yes", "read"),
            ("[ -f .project-memory/rules/x.yaml ]", "read"),
            ("[ -d .project-memory ] || echo none", "read"),
            # Still a change, or not plainly a read.
            ("cat > docs/notes.md <<'EOF'\nThe rules are in .project-memory/rules\nEOF", "direct"),
            ("gh pr checkout 5 -- .project-memory", "direct"),
            ("gh pr merge 5 --body 'see .project-memory'", "direct"),
            ("gh pr diff 5 -- .project-memory", "direct"),
            ("gh pr develop 5 .project-memory", "direct"),
            ("gh issue develop 5 --name .project-memory", "direct"),
            # close and reopen are not talk: gh pr close --delete-branch can switch the checkout.
            ("gh pr close 5 --comment \"see .project-memory\"", "direct"),
            ("gh pr close 5 -c 'see .project-memory'", "direct"),
            ("gh pr reopen 5 -c 'see .project-memory'", "direct"),
            ("gh issue close 5 -c 'moved to .project-memory'", "direct"),
            ("gh issue reopen 5 -c .project-memory", "direct"),
            ("gh release download -D .project-memory", "direct"),
            ("gh repo clone o/r .project-memory", "direct"),
            ("gh run download -D .project-memory", "direct"),
            ("gh -R o/r pr create --body .project-memory", "direct"),
            ("gh pr .project-memory", "direct"),
            ("echo x > .project-memory/y", "direct"),
            ("echo x | tee .project-memory/y", "direct"),
            ("printf -v x .project-memory", "direct"),
            ("printf -vx '%s' .project-memory", "direct"),
            ("echo $X .project-memory", "direct"),
            ("echo `rm -rf .project-memory`", "direct"),
            ("[ -f .project-memory/rules/x.yaml", "direct"),
            ("test -f .project-memory/x > .project-memory/y", "direct"),
            ('gh pr create --body "$(rm -rf .project-memory)"', "direct"),
            ('gh pr create --body "x"$Y .project-memory', "direct"),
            ('gh pr create --label "$L" .project-memory', "direct"),
            # An instruction file named by gh pr or gh issue is not a change of it.
            ("gh pr create --body 'Updates CLAUDE.md and .claude/rules/x.md'", ""),
            ("gh pr create --body 'Updates CLAUDE.md and .project-memory'", "read"),
            ("gh pr checkout 5 -- CLAUDE.md", "instruction-shell"),
            ("echo 'see CLAUDE.md'", ""),
            ("echo x >> CLAUDE.md", "instruction-shell"),
            ("printf x | tee -a CLAUDE.md", "instruction-shell"),
        ]
        for command, want in cases:
            with self.subTest(command=command):
                self.assertEqual(self.bash(command), want)

    def test_glob_and_grep_inside_the_store(self):
        self.assertEqual(self.kind("Glob", {"pattern": "*.yaml", "path": "mem/rules"}), "read")
        self.assertEqual(self.kind("Glob", {"pattern": ".project-memory/**/*.yaml"}), "read")
        self.assertEqual(self.kind("Grep", {"pattern": "x", "glob": ".project-memory/**"}), "read")
        self.assertEqual(self.kind("Grep", {"pattern": "x"}, cwd=self.shop / ".project-memory"), "read")
        self.assertEqual(self.kind("Grep", {"pattern": "x", "path": "src"}), "")

    # --- after_change ---

    def test_after_change(self):
        claude = self.shop / "CLAUDE.md"
        claude.write_text("one two one\n")
        self.assertEqual(gate.after_change("Write", {"file_path": str(claude), "content": "new\n"}),
                         ("one two one\n", "new\n"))
        edit = {"file_path": str(claude), "old_string": "one", "new_string": "three"}
        self.assertEqual(gate.after_change("Edit", edit), ("one two one\n", "three two one\n"))
        self.assertEqual(gate.after_change("Edit", dict(edit, replace_all=True)),
                         ("one two one\n", "three two three\n"))
        missing = str(self.shop / "docs" / "CLAUDE.md")
        self.assertEqual(gate.after_change("Write", {"file_path": missing, "content": "new\n"}), ("", "new\n"))
        self.assertEqual(gate.after_change("Edit", dict(edit, file_path=missing)), ("", "three"))
        self.assertEqual(gate.after_change("Edit", dict(edit, old_string="four")), ("", "three"))
        for given in (None, [], {"file_path": 5, "content": None}, {"file_path": str(self.shop / "docs")}):
            with self.subTest(given=given):
                before, after = gate.after_change("Edit", given)
                self.assertEqual((before, after), ("", ""))

    # --- names_memory ---

    def test_names_memory(self):
        for raw in ('{"tool_input":{"file_path":"/p/.project-memory/rules/a.yaml"}}',
                    '{"tool_input":{"file_path":"CLAUDE.md"}}',
                    '{"tool_input":{"file_path":"CLAUDE.local.md"}}',
                    '{"tool_input":{"file_path":"/p/.PROJECT-MEMORY/a"}}',
                    '{"tool_input":{"file_path":"claude.md"}}',
                    '{"tool_input":{"file_path":"/p/.claude/rules/x.md"}}',
                    '{"tool_input":{"file_path":"\\/p\\/.claude\\/rules\\/x.md"}}',
                    '{"tool_input":{"command":"sh \\"/p/skills/remember/memory.sh\\" activate a"}}'):
            with self.subTest(raw=raw):
                self.assertTrue(gate.names_memory(raw))
        self.assertFalse(gate.names_memory('{"tool_name":"Bash","tool_input":{"command":"npm test"}}'))
        for odd in (None, 5, b".project-memory", ""):
            with self.subTest(raw=odd):
                self.assertIn(gate.names_memory(odd), (True, False))

    # --- Never raises ---

    def test_judge_never_raises(self):
        inputs = [None, [], ["a"], 5, "text", {"file_path": 5}, {"file_path": None}, {"command": 7},
                  {"notebook_path": 1.5}, {"path": ["x"], "pattern": 3}, {"file_path": "a\0b"},
                  {"command": "x" * (1 << 20)}, {"command": "cat <<'" + "a" * (1 << 20)},
                  {"command": "$(" * 50000}, {"command": "'" + "a ; b\n" * 100000}]
        for tool in ("Write", "Edit", "NotebookEdit", "Read", "Grep", "Glob", "Bash", "Other", None, 3):
            for given in inputs:
                for cwd in (str(self.shop), None, 5, ""):
                    verdict = gate.judge(tool, given, cwd, str(self.plugin))
                    self.assertIsInstance(verdict, gate.Verdict)
                    self.assertIn(verdict.kind, ("", "direct", "writer", "read", "instruction", "instruction-shell"))


if __name__ == "__main__":
    unittest.main()
