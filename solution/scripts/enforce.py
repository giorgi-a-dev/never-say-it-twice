#!/usr/bin/env python3
"""enforce.py: what of a tool call matches a rule's checkable form (the forbids block of a record).

Plain functions on text, with no state and no file access; hook.py decides what a match means.

  command_parts(command)             the words of each part of a shell command
  matches_entry(words, entry)        whether a part's words are a forbidden command
  matched_command(command, entries)  the first forbids entry a shell command matches, or ""
  written_paths(command)             the paths a shell command plainly writes, as written
  named_entries(text, entries)       the forbids entries a message writes out

It reads only the text of a call. A command inside a script, bash -c, a make or package script, an
alias, or a path reached through cd is not seen: docs/how-the-plugin-works.md says so under Limits.
A command that cannot be read (a quote left open, too odd to split) matches nothing.
"""
import pathlib
import re
import sys

sys.path.insert(1, str(pathlib.Path(__file__).resolve().parent.parent / "hooks"))  # gate, imported where it is used

# Words in front of a command that run it as it is.
WRAPPERS = ("sudo", "env", "command", "exec", "time", "nohup")
SETTING = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
# Commands that change every path they name; that change their last; that change the paths they
# name when run in place; and the git commands that change the working files they name.
WRITERS = ("rm", "rmdir", "mv", "touch", "mkdir", "tee", "truncate")
LAST_WORD_WRITERS = ("cp", "ln", "install")
IN_PLACE = ("sed", "perl")
GIT_WRITERS = ("rm", "mv", "restore", "checkout")


class Unreadable(Exception):
    """A quote left open: the words cannot be told."""


def _scan(part):
    """(words, targets) of one part of a shell command: its words with quotes and backslashes taken
    off (a quoted string is one word, or part of one), and the files its > and >> redirects write.
    A descriptor copied (2>&1, >&-) writes no file. Raises Unreadable for a quote left open."""
    words, targets = [], []
    word, started, target = [], False, False
    at, end = 0, len(part)

    def close():
        nonlocal word, started, target
        if started:
            (targets if target else words).append("".join(word))
            target = False
        word, started = [], False

    while at < end:
        char = part[at]
        if char in " \t\r\n":
            close()
            at += 1
        elif char == "'":
            stop = part.find("'", at + 1)
            if stop < 0:
                raise Unreadable()
            word.append(part[at + 1:stop])
            started, at = True, stop + 1
        elif char == '"':
            at += 1
            while at < end and part[at] != '"':
                if part[at] == "\\" and at + 1 < end:
                    at += 1
                word.append(part[at])
                at += 1
            if at >= end:
                raise Unreadable()
            started, at = True, at + 1
        elif char == "\\" and at + 1 < end:
            word.append(part[at + 1])
            started, at = True, at + 2
        elif char == ">":
            so_far = "".join(word)
            if so_far.isdigit() or so_far == "&":  # 2> and &>: the descriptor belongs to the redirect
                word, started = [], False
            else:
                close()
            at += 1
            if at < end and part[at] in ">|":
                at += 1
            if at < end and part[at] == "&":  # a copy of a descriptor
                at += 1
                while at < end and (part[at].isdigit() or part[at] == "-"):
                    at += 1
            else:
                target = True
        elif char == "<":
            close()
            at += 1
        else:
            word.append(char)
            started, at = True, at + 1
    close()
    return words, targets


def _command(words):
    """The words from the command's own first word on: ( { ! taken off the front and ) } off the end,
    then NAME=value words, wrappers and the wrappers' options passed over."""
    words = list(words)
    while words:
        first = words[0].lstrip("({")
        if first in ("", "!"):
            words.pop(0)
        elif SETTING.match(first):
            words.pop(0)
        elif first in WRAPPERS:
            words.pop(0)
            while words and words[0].startswith("-"):
                words.pop(0)
        else:
            words[0] = first
            break
    if words:
        words[-1] = words[-1].rstrip(")};") or words[-1]
    return [word for word in words if word]


def _parts(command):
    """[(the command's words, its redirect targets)] for each part of a shell command; [] when it
    cannot be split or read."""
    import gate
    try:
        split, _ = gate.split_shell(command)
        found = []
        for part in split:
            words, targets = _scan(part[1])
            found.append((_command(words), targets))
        return found
    except (gate.TooOdd, Unreadable):
        return []


def command_parts(command):
    """The words of each part of a shell command that has any, wrappers and settings taken off."""
    return [words for words, _ in _parts(command) if words]


def matches_entry(words, entry):
    """Whether a part's words are the forbidden command: the entry's words that are no options are the
    part's first words, in order, and each option of the entry is among the words after them."""
    wanted = entry.split()
    plain = [word for word in wanted if not word.startswith("-")]
    options = [word for word in wanted if word.startswith("-")]
    return bool(plain) and words[:len(plain)] == plain and all(option in words[len(plain):] for option in options)


def matched_command(command, entries):
    """The first entry that a part of the shell command matches, or ""."""
    if not entries:
        return ""
    parts = command_parts(command)
    for entry in entries:
        if any(matches_entry(words, entry) for words in parts):
            return entry
    return ""


def _in_place(words):
    """Whether a sed or perl command has an option that makes it change its files: --in-place, or
    short options with an i among them (-i, -i.bak, -pi, -ni)."""
    for word in words[1:]:
        if word.startswith("--in-place") or (word.startswith("-") and not word.startswith("--") and "i" in word[1:]):
            return True
    return False


def written_paths(command):
    """The paths a shell command plainly writes, as it writes them: the targets of > and >> (not
    /dev/null); what rm, rmdir, mv, touch, mkdir, tee and truncate name; the last word of cp, ln and
    install; what sed or perl name when run in place; what git rm, mv, restore and checkout name.
    A word that is no path (a sed script) may be among them: the caller keeps what lies in a scope."""
    found = []
    for words, targets in _parts(command):
        found += [target for target in targets if target != "/dev/null"]
        if not words:
            continue
        named = [word for word in words[1:] if not word.startswith("-")]
        if words[0] in WRITERS or (words[0] in IN_PLACE and _in_place(words)):
            found += named
        elif words[0] in LAST_WORD_WRITERS:
            found += named[-1:]
        elif words[0] == "git" and len(words) > 1 and words[1] in GIT_WRITERS:
            found += [word for word in words[2:] if not word.startswith("-")]
    return found


def named_entries(text, entries):
    """The entries written out in a text, runs of white space counted as one space. An entry inside a
    longer word (npm install in pnpm install) is not written out."""
    plain = " ".join(text.split())
    found = []
    for entry in entries:
        wanted = " ".join(entry.split())
        if wanted and re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(wanted), plain):
            found.append(entry)
    return found
