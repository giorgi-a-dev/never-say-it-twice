#!/usr/bin/env python3
"""memory.py keep|retire|review|activate <name>   (free text on standard input)

The only code that changes .project-memory/. Every text is checked for secret values before it
is on disk, and a refusal changes nothing.

  keep <id>        standard input: the whole record. Creates or replaces rules/<id>.yaml
  retire <name>    standard input: the reason. status: retired, the day and the reason; the file
                   moves to retired/ (never over a record retired earlier under the same name)
  review <name>    standard input: the reason. status: needs-review with the reason
  activate <name>  status: active, the review reason removed

A name is one file name, the record's file name without .yaml (Checkout_Freeze for a record a
person named so). A new record kept with keep has a name of lower-case letters, digits and -,
and its id line says the same. The project folder is found by find_project, from
CLAUDE_PROJECT_DIR when that names a folder, else from the working folder.

It prints one line and exits 0 when the change was made, and prints one line and exits 1 when
it was refused or called wrongly; never 2, never a traceback. A refusal names the line and the
kind of value it found, never the value.

As a library (the other scripts of the plugin change the store only through these):

  save(path, text, known=None)   the guard first, then a scratch file and a rename; raises Refused
  move(source, target)           both inside .project-memory/, else Refused
  remove(path)                   inside .project-memory/, else Refused
  keep, retire, review, activate the verbs above; each returns the line to print
  find_project(start=None)       the project folder

known=None means the values guard.known_values finds for the project (the environment and its
.env files). It needs Python 3.7 or newer and no extra packages.
"""
import datetime
import os
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # python3 -I leaves the script's own folder off the import path
sys.path.insert(1, str(HERE.parent / "skills" / "recheck"))  # check_rules, imported where it is used
import guard  # noqa: E402

STORE = ".project-memory"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")
NEW_NAME = re.compile(r"[a-z0-9][a-z0-9-]*\Z")
ENDINGS = ("none", "date", "branch_merged", "semantic", "human")
# The keys of the record format: only these are named in a refusal, which is made before the guard runs.
FIELDS = {"id", "instruction", "reason", "scope", "applies_when", "author", "created", "status", "review_reason",
          "retired", "retired_reason", "expiration", "type", "date", "branch", "target", "condition", "related_paths"}
INSTEAD = 'Name where the value lives instead, for example "the STAGING_TOKEN environment variable".'


class Refused(Exception):
    """A change that was not made. Its text is one line for a person, and never holds a value."""


# --- Finding the project ----------------------------------------------------------------------

def find_project(start=None):
    """The project folder, by the rule of the remember skill's facts.sh.

    The start is start, else $CLAUDE_PROJECT_DIR when it names a folder, else the working folder.
    From there: the nearest folder upward that has .project-memory/, else the top of the git
    repository, else the start folder itself."""
    if start is None:
        named = os.environ.get("CLAUDE_PROJECT_DIR", "")
        start = named if named and os.path.isdir(named) else os.getcwd()
    start = pathlib.Path(start).resolve()
    for folder in [start] + list(start.parents):
        if (folder / STORE).is_dir():
            return folder
    try:
        done = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=str(start), capture_output=True,
                              encoding="utf-8", errors="replace", timeout=30)
        top = done.stdout.strip()
        if done.returncode == 0 and top and os.path.isdir(top):
            return pathlib.Path(top).resolve()
    except (OSError, subprocess.SubprocessError):
        pass
    return start


# --- The only functions that change the store -------------------------------------------------

def _root_of(path):
    """The folder that holds the .project-memory/ the path is inside, or None when it is not inside one."""
    path = pathlib.Path(os.path.abspath(str(path)))
    for folder in path.parents:
        if folder.name == STORE:
            return folder.parent
    return None


def _inside(path, what):
    root = _root_of(path)
    if root is None:
        raise Refused("%s is not inside %s/, and nothing else is changed here." % (what, STORE))
    return root


def save(path, text, known=None):
    """Writes text to path, through a scratch file and a rename, once the guard finds no secret in it.

    path must be inside .project-memory/. Any failure of the check is a refusal: nothing is written."""
    path = pathlib.Path(path)
    root = _inside(path, "the file to write")
    try:
        if known is None:
            known = guard.known_values(root)
        found = guard.findings(text, known=known)
    except Exception:  # fail closed: a text that could not be checked is never written
        raise Refused("the text could not be checked for secret values, so nothing was written.") from None
    if found:
        raise Refused("%s. %s" % (guard.describe(found[0]), INSTEAD))
    scratch = path.with_name(path.name + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(str(scratch), "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        os.replace(str(scratch), str(path))
    except OSError as problem:
        try:
            os.unlink(str(scratch))
        except OSError:
            pass
        raise Refused("the file could not be written (%s)." % (problem.strerror or type(problem).__name__)) from None


def move(source, target):
    """Moves a file within .project-memory/: both places must be inside it."""
    _inside(source, "the file to move")
    _inside(target, "the place to move it to")
    try:
        pathlib.Path(target).parent.mkdir(parents=True, exist_ok=True)
        os.replace(str(source), str(target))
    except OSError as problem:
        raise Refused("the file could not be moved (%s)." % (problem.strerror or type(problem).__name__)) from None


def remove(path):
    """Removes a file inside .project-memory/."""
    _inside(path, "the file to remove")
    try:
        os.unlink(str(path))
    except OSError as problem:
        raise Refused("the file could not be removed (%s)." % (problem.strerror or type(problem).__name__)) from None


# --- Reading a text that is not on disk yet ---------------------------------------------------

def _blocks(text):
    """{top-level key: its lines} in the order of the text. A key's lines are its own line and the
    indented or list lines under it; blank lines and comments are left out. A key written twice
    keeps the lines of its first; _doubled finds such keys, and keep refuses them."""
    from check_rules import KEY
    blocks, key = {}, None
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip() or line.strip().startswith("#"):
            continue
        found = KEY.match(line) if line[0] not in " \t" else None
        if found:
            key = found.group(1)
            blocks.setdefault(key, [])
            if blocks[key]:
                key = None
                continue
        if key is not None:
            blocks[key].append(line)
    return blocks


def _value(lines):
    """The value on a key's own line, as check_rules reads it."""
    from check_rules import KEY, scalar
    return scalar(KEY.match(lines[0]).group(2) or "") if lines else ""


def _doubled(text):
    """The first key written twice, at the top level or under expiration, or None.

    check_rules.Record reads the last of two such lines and the form check the first, so a record
    with one is not kept: the check could pass a record the store then reads otherwise."""
    from check_rules import KEY
    seen, block = set(), None
    for raw in text.splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", "-")):
            continue
        found = KEY.match(stripped)
        if not found:
            continue
        top = line[0] not in " \t"
        if top:
            block = found.group(1)
        elif block != "expiration":
            continue
        key = found.group(1) if top else "expiration." + found.group(1)
        if key in seen:
            return found.group(1)
        seen.add(key)
    return None


def _form_fault(blocks, today, text):
    """What is wrong with the form of a record to keep, as one line, or None."""
    from check_rules import KEY, scalar, check_date, CANT_TELL
    twice = _doubled(text)
    if twice is not None:
        if twice in FIELDS:
            return "the record has the key %s twice." % twice
        return "the record has a key written twice."
    if not _value(blocks.get("instruction")):
        return "the record has no instruction line."
    status = _value(blocks.get("status"))
    if status == "retired":
        return "a record is not kept as retired; use retire."
    if status not in ("active", "needs-review"):
        return "the record's status must be active or needs-review."
    ending = {}
    for line in blocks.get("expiration", [])[1:]:
        found = KEY.match(line.strip())
        if found and not line.strip().startswith("-"):
            ending.setdefault(found.group(1), scalar(found.group(2) or ""))
    kind = ending.get("type", "")
    if kind not in ENDINGS:
        return "the expiration type must be one of %s." % ", ".join(ENDINGS)
    if kind == "date" and check_date(ending, today)[0] == CANT_TELL:
        return "the expiration date cannot be read; write it as 2026-12-31."
    if kind == "branch_merged" and not (ending.get("branch") and ending.get("target")):
        return "an expiration of type branch_merged needs a branch and a target line."
    if kind in ("semantic", "human") and not ending.get("condition"):
        return "an expiration of type %s needs a condition line." % kind
    return None


# --- The verbs --------------------------------------------------------------------------------

def _rule_path(root, name):
    if not isinstance(name, str) or not NAME.match(name):
        raise Refused("a name is one file name: letters, digits, '.', '_' or '-', starting with a letter or digit.")
    return pathlib.Path(root) / STORE / "rules" / (name + ".yaml")


def _record(root, name):
    from check_rules import Record
    path = _rule_path(root, name)
    if not path.is_file():
        raise Refused("no record named %s." % name)
    record = Record(path)
    if record.status_at is None:
        raise Refused("the record %s has no status line; fix it by hand first." % name)
    return record


def _one_line(reason):
    reason = " ".join(reason.splitlines()).strip()
    if not reason:
        raise Refused("give the reason on standard input.")
    return reason


def keep(root, name, text, today, known=None):
    """Creates or replaces rules/<name>.yaml with text, after the form check and the guard."""
    path = _rule_path(root, name)
    text = text.rstrip("\r\n") + "\n"
    blocks = _blocks(text)
    old = None
    if path.is_file():
        with open(str(path), encoding="utf-8", errors="replace", newline="") as handle:
            old = _blocks(handle.read())
    else:
        if not NEW_NAME.match(name):
            raise Refused("a new record's name is lower-case letters, digits and -, starting with a letter or digit.")
        if _value(blocks.get("id")) != name:
            raise Refused("a new record's id line must be id: %s, the name it is kept under." % name)
    fault = _form_fault(blocks, today, text)
    if fault:
        raise Refused(fault)
    save(path, text, known)
    if old is None:
        return "Kept: %s." % name
    changed = [key for key in blocks if blocks[key] != old.get(key)]
    changed += [key for key in old if key not in blocks]
    return "Updated: %s (changed: %s)." % (name, ", ".join(changed) or "nothing")


def retire(root, name, reason, today, known=None):
    """status: retired, the day and the reason; the record moves to retired/, never over an earlier one."""
    from check_rules import free_place, with_status, yaml_text
    record = _record(root, name)
    text = with_status(
        record, ["status: retired", "retired: %s" % today.isoformat(), "retired_reason: %s" % yaml_text(_one_line(reason))],
        ("review_reason:", "retired:", "retired_reason:"))
    place = free_place(pathlib.Path(root) / STORE / "retired", record.path.name, today)
    save(place, text, known)
    try:
        remove(record.path)
    except Refused:
        try:  # a refusal changes nothing: the new copy goes again, best effort
            os.unlink(str(place))
        except OSError:
            pass
        raise
    return "Retired: %s." % name


def review(root, name, reason, known=None):
    """status: needs-review with the reason. The rule still applies."""
    from check_rules import with_status, yaml_text
    record = _record(root, name)
    text = with_status(record, ["status: needs-review", "review_reason: %s" % yaml_text(_one_line(reason))],
                       ("review_reason:",))
    save(record.path, text, known)
    return "Marked for review: %s." % name


def activate(root, name, known=None):
    """status: active, and the review reason removed."""
    from check_rules import with_status
    record = _record(root, name)
    save(record.path, with_status(record, ["status: active"], ("review_reason:",)), known)
    return "Active again: %s." % name


# --- The command line -------------------------------------------------------------------------

USAGE = "call it as memory.py keep|retire|review|activate <name>, with the text on standard input."


def main(arguments):
    verb = arguments[0] if arguments else ""
    prefix = "Not kept" if verb == "keep" else "Not changed"
    try:
        if len(arguments) != 2 or verb not in ("keep", "retire", "review", "activate"):
            raise Refused(USAGE)
        name = arguments[1]
        text = ""
        if verb != "activate":
            try:
                text = sys.stdin.buffer.read().decode("utf-8")
            except UnicodeDecodeError:
                raise Refused("standard input is not UTF-8 text.") from None
        root, today = find_project(), datetime.date.today()
        if verb == "keep":
            line = keep(root, name, text, today)
        elif verb == "retire":
            line = retire(root, name, text, today)
        elif verb == "review":
            line = review(root, name, text)
        else:
            line = activate(root, name)
    except Refused as refused:
        print("%s: %s" % (prefix, refused))
        return 1
    except Exception as problem:  # only the kind of problem: its text could hold part of the record
        print("%s: something went wrong (%s), and nothing was changed." % (prefix, type(problem).__name__))
        return 1
    print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
