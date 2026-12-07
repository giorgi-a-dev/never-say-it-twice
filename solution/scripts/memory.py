#!/usr/bin/env python3
"""memory.py keep|replace|retire|review|activate|block|unblock|except <name> [project folder]   (text on standard input)
memory.py list [folder]
memory.py sweep [folder] [--dry-run]

The only code that changes .project-memory/. Every text is checked for secret values before it
is on disk, and a refusal changes nothing.

  keep <id>        standard input: the whole record. Creates or replaces rules/<id>.yaml. When
                   the rule changes (instruction beyond spacing, case and closing punctuation,
                   scope's entries, applies_when or expiration), the earlier version is first filed
                   in retired/, marked retired and replaced_by the record's id
  replace <old name>
                   standard input: the whole new record, kept under the id its id line names;
                   refused when rules/<old name>.yaml does not exist. Under the same id it is keep.
                   Under another: the earlier record is filed in retired/, marked retired and
                   replaced_by the new id, and rules/<old name>.yaml goes; refused when the new id
                   is already kept
                   A filed copy that holds a secret value is refused by the record's name, with no
                   line number: the line would be of a text Claude did not send
                   Both refuse, after the form check and before the guard: a lesson (author: Claude)
                   over a person's record, a part longer than LIMITS or a record of more than
                   MOST_LINES lines (only what is new or changed is judged), and under a new name a
                   record that says the same as one in rules/ (instruction, scope and applies_when)
  retire <name>    standard input: the reason. status: retired, the day and the reason; the file
                   moves to retired/ (never over a record retired earlier under the same name)
  review <name>    standard input: the reason. status: needs-review with the reason
  activate <name>  status: active, the review reason removed
  block <name>     standard input: the reason. The record's rule becomes blocking: the lines
                   blocking: <today> and blocking_reason: are put right after its forbids block.
                   Refused for a record with no forbids block, and for a lesson (author: Claude)
  unblock <name>   standard input: the reason. blocking: off and the reason: a reminder again,
                   until a person says otherwise (the hook does not make it blocking again)
  except <name>    standard input: a path or one of the record's forbidden commands. Changes
                   nothing: the exception is the hook's to grant and to keep, for the session (see
                   hooks/hook.py); this only says what was excepted, or that the record has no form
                   keep also checks a forbids block (see _forbids_fault), refuses blocking lines
                   other than the ones the record has, carries a record's blocking lines over when
                   its instruction, scope and applies_when stay as they were, and drops them when
                   one of those changed
  list [folder]    sweeps the store, then prints the records in rules/ (see listing)
  sweep [folder]   cleans every file of the store that holds a secret value (see sweep) and
                   prints one line for each file cleaned or not checked; with --dry-run it only
                   prints them, and nothing on disk changes

A name is one file name, the record's file name without .yaml (Checkout_Freeze for a record a
person named so). A new record kept with keep has a name of lower-case letters, digits and -,
and its id line says the same. The project folder is found by find_project, from the folder
given to list or sweep, or given after the name to the other verbs (a word there that names no
folder is refused), else from CLAUDE_PROJECT_DIR when that names a folder, else from the working
folder. (Claude Code
does not set CLAUDE_PROJECT_DIR for the shell commands Claude runs, only for hooks.)

The other verbs print one line and exit 0 when the change was made, and print one line and exit 1
when it was refused or called wrongly; list and sweep exit 0 (1 only when called wrongly). Never
2, never a traceback. A refusal or a printed line names the line and the kind of value found,
never the value.

As a library (the other scripts of the plugin change the store only through these):

  save(path, text, known=None)   the guard first, then a scratch file and a rename; raises Refused
  move(source, target)           both inside .project-memory/, else Refused
  remove(path)                   inside .project-memory/, else Refused
  keep, replace, retire, review, activate, block, unblock, excepted
                                 the verbs above; each returns the line to print
  sweep(root, today, known=None, dry_run=False)
                                 cleans the whole store; a list of Cleaned(file, lines, problem)
  checked(path, today, known=None)
                                 cleans one file of the store; its Cleaned, or None when clean (a
                                 link out of the store is a problem); Refused for a path outside
                                 .project-memory/
  listing(root, today, known=None)
                                 the text list prints
  find_project(start=None)       the project folder

known=None means the values guard.known_values finds for the project (the environment and its
.env files). It needs Python 3.7 or newer and no extra packages.
"""
import collections
import datetime
import os
import pathlib
import re
import subprocess
import sys
import types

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
          "retired", "retired_reason", "replaced_by", "expiration", "type", "date", "branch", "target", "condition",
          "related_paths", "forbids", "edits", "commands", "blocking", "blocking_reason"}
# The lines that say whether a rule with a forbids block blocks: written by block and unblock only.
BLOCKING = ("blocking", "blocking_reason")
NO_FORM = "%s has no forbids block, so code cannot check it. Keep it with one first."
# The parts of a record that make the rule: when keep changes one, the earlier version is filed in retired/.
FILED = ("instruction", "scope", "applies_when", "expiration")
# The most characters a part may have (condition is the line under expiration), and the most lines
# of a record. A part already on disk that keep leaves as it is is not judged again.
LIMITS = {"instruction": 400, "reason": 800, "applies_when": 200, "condition": 200}
MOST_LINES = 60
INSTEAD = ('Keep it without the value and say where the value already lives, for example '
           '"the STAGING_TOKEN environment variable". Do not put the value into another file for this.')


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


def _checked(root, text, known):
    """The guard's check of text for the project at root; raises Refused when it finds a secret
    value or cannot check. Returns the known values it used (gathered when known is None)."""
    try:
        if known is None:
            known = guard.known_values(root)
        found = guard.findings(text, known=known)
    except Exception:  # fail closed: a text that could not be checked is never written
        raise Refused("the text could not be checked for secret values, so nothing was written.") from None
    if found:
        raise Refused("%s. %s" % (guard.describe(found[0]), INSTEAD))
    return known


def save(path, text, known=None):
    """Writes text to path, through a scratch file and a rename, once the guard finds no secret in it.

    path must be inside .project-memory/. Any failure of the check is a refusal: nothing is written."""
    path = pathlib.Path(path)
    root = _inside(path, "the file to write")
    _checked(root, text, known)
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
    return _forbids_fault(blocks)


def _forbids_fault(blocks):
    """What is wrong with the forbids block of a record to keep, or with blocking lines in it, as one
    line, or None. Only a key of the record format is named."""
    from check_rules import KEY, entries, scalar
    if any(key in blocks for key in BLOCKING):
        return "the blocking lines are written by block and unblock, not by keep."
    lines = blocks.get("forbids")
    if lines is None:
        return None
    if _is_lesson(blocks):
        return "a lesson of Claude's carries no forbids block: it cannot block."
    edits, commands, inner = False, None, None
    for line in lines[1:]:
        text = line.strip()
        if text == "-" or text.startswith("- "):
            if inner == "commands":
                commands.append(scalar(text[1:]))
            continue
        found = KEY.match(text)
        if not found:
            continue
        inner, value = found.group(1), found.group(2) or ""
        if inner == "edits":
            if scalar(value) != "true":
                return "forbids: edits is only written as true."
            edits = True
        elif inner == "commands":
            commands = entries(value)
        elif inner in FIELDS:
            return "forbids has a key it does not know: %s." % inner
        else:
            return "forbids has a key it does not know."
    if not edits and commands is None:
        return "forbids has no edits or commands line."
    if edits and not _scope_entries(blocks):
        return "forbids: edits needs a scope."
    if commands is not None:
        if not 1 <= len(commands) <= 20:
            return "forbids: commands is a list of 1 to 20 entries."
        if any(len(entry) > 200 or not entry.split() or entry.startswith("-") for entry in commands):
            return "forbids: a commands entry is at most 200 characters and starts with a word, not an option."
    return None


def _set_blocking(text, new_lines):
    """text without its blocking lines, and with new_lines (no line endings) put right after the
    last line of its forbids block, or at the end when it has none. Line endings stay as they are."""
    lines = [line for line in text.splitlines(keepends=True) if not line.startswith(tuple(key + ":" for key in BLOCKING))]
    ending = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
    at, inside = len(lines), False
    for number, line in enumerate(lines):
        if line.startswith("forbids:"):
            at, inside = number + 1, True
        elif inside and line[:1] in (" ", "\t") and line.strip():
            at = number + 1
        elif inside and line.strip():
            break
    if lines and at == len(lines) and not lines[-1].endswith(("\n", "\r")):
        lines[-1] += ending
    return "".join(lines[:at] + [line + ending for line in new_lines] + lines[at:])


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
        raise Refused("the record %s has no status line, so it cannot be changed this way."
                      " Tell the person which file it is." % name)
    return record


def _one_line(reason):
    reason = " ".join(reason.splitlines()).strip()
    if not reason:
        raise Refused("give the reason on standard input.")
    return reason


def _same_words(a, b):
    """Whether two instructions say the same: equal after casefold, with runs of white space made
    one space and closing . ! ; : , and spaces stripped."""
    def plain(text):
        return re.sub(r"\s+", " ", text.casefold()).strip().rstrip(".!;:, ")
    return plain(a) == plain(b)


def _words(lines):
    """The words of a key's block: the value on its own line and the text of the lines under it."""
    return " ".join([_value(lines)] + [line.strip() for line in lines[1:]])


def _rule_changed(old, new):
    """Whether a FILED part differs between two records' blocks: the instruction by its words, the
    scope by its entries, the other parts by their lines."""
    return any(_part_changed(old, new, key) for key in FILED)


def _part_changed(old, new, key):
    """Whether a key differs between two records' blocks: the instruction by its words, the scope by
    the set of its entries ([a] and a list holding a are the same), any other key by its lines."""
    if key == "instruction":
        return not _same_words(_words(old.get(key, [])), _words(new.get(key, [])))
    if key == "scope":
        return _scope_entries(old) != _scope_entries(new)
    return old.get(key) != new.get(key)


# The refusal when the earlier version of a record holds a secret value: % (its name, what was found).
EARLIER_HOLDS = ("the earlier version of %s holds what looks like %s, so it could not be filed, and nothing was "
                 "changed. Tell the person which record it is.")


def _file_earlier(root, old_path, new_id, new_instruction, today, known, same_file):
    """Writes the record at old_path to retired/, marked retired and replaced by new_id, never over
    a record filed there earlier; returns the place. Its status line is replaced by the four lines
    of a replaced record, and its review_reason, retired, retired_reason and replaced_by lines are
    dropped; a text with no status line gets the four lines at its end. same_file: the new version
    takes the old one's file (keep), so the reason names no other record. The new record's text has
    passed the guard already, so a value the guard finds is in the earlier version: the refusal
    names the record, and no line of a text Claude did not send."""
    from check_rules import Record, free_place, with_status, yaml_text
    record = Record(old_path)
    if same_file:
        reason = "Replaced by a newer version of this record. It now says: %s" % new_instruction
    else:
        reason = "Replaced by the record %s. It now says: %s" % (new_id, new_instruction)
    lines = ["status: retired", "retired: %s" % today.isoformat(), "retired_reason: %s" % yaml_text(reason),
             "replaced_by: %s" % new_id]
    dropped = ("review_reason:", "retired:", "retired_reason:", "replaced_by:")
    if record.status_at is None:
        kept = [line for line in record.lines if not line.startswith(dropped)]
        ending = "\r\n" if kept and kept[0].endswith("\r\n") else "\n"
        if kept and not kept[-1].endswith("\n"):
            kept[-1] += ending
        text = "".join(kept) + "".join(line + ending for line in lines)
    else:
        text = with_status(record, lines, dropped)
    try:
        found = guard.findings(text, known=known)
    except Exception:  # save checks again, and refuses a text it cannot check
        found = []
    if found:
        raise Refused(EARLIER_HOLDS % (pathlib.Path(old_path).stem, guard.WORDS[found[0].kind]))
    place = free_place(pathlib.Path(root) / STORE / "retired", pathlib.Path(old_path).name, today)
    save(place, text, known)
    return place


def _unfile(place, folder_was_there):
    """Takes a copy _file_earlier filed away again, and retired/ with it when the filing made it;
    best effort, so that a refusal after the filing changes nothing."""
    try:
        os.unlink(str(place))
        if not folder_was_there:
            os.rmdir(str(place.parent))
    except OSError:
        pass


def _is_lesson(blocks):
    """Whether a record is a lesson Claude found by itself: its author is Claude. A record with no
    author line is a person's."""
    return _value(blocks.get("author")).strip().casefold() == "claude"


def _condition(blocks):
    """The lines of the condition under expiration, as a block: the condition line, stripped, and
    the lines indented under it."""
    lines, indent = [], None
    for line in blocks.get("expiration", [])[1:]:
        depth = len(line) - len(line.lstrip())
        if indent is not None and depth <= indent:
            break
        if indent is None and line.strip().startswith("condition:"):
            indent = depth
            lines.append(line.strip())
        elif indent is not None:
            lines.append(line)
    return lines


def _part(blocks, part):
    """A part's value as one text: the value on its key's line and the lines under it, joined by one space."""
    lines = _condition(blocks) if part == "condition" else blocks.get(part, [])
    return " ".join(one for one in [_value(lines)] + [line.strip() for line in lines[1:]] if one)


def _scope_entries(blocks):
    """The set of a record's scope entries, as check_rules.Record reads them."""
    from check_rules import KEY, entries, scalar
    lines = blocks.get("scope", [])
    found = set(entries(KEY.match(lines[0]).group(2) or "")) if lines else set()
    for line in lines[1:]:
        text = line.strip()
        if text == "-" or text.startswith("- "):
            found.add(scalar(text[1:]))
    return found


def _repeated(root, blocks, left_out=None):
    """The name of a record in rules/ that says the same as blocks (the instruction by its words,
    the same set of scope entries and the same applies_when), or None. left_out is the path of a
    record not compared; a record that cannot be read is passed over."""
    folder = pathlib.Path(root) / STORE / "rules"
    if not folder.is_dir():
        return None
    instruction, scope, when = _part(blocks, "instruction"), _scope_entries(blocks), _part(blocks, "applies_when")
    for path in sorted(folder.glob("*.yaml")):
        if left_out is not None and path == left_out:
            continue
        try:
            with open(str(path), encoding="utf-8", newline="") as handle:
                other = _blocks(handle.read())
        except (OSError, ValueError):
            continue
        if (_same_words(_part(other, "instruction"), instruction) and _scope_entries(other) == scope
                and _part(other, "applies_when") == when):
            return path.stem
    return None


def _rule_fault(root, blocks, text, old_path, new_name):
    """What keep or replace refuses before the guard runs, as one line, or None. old_path is the
    record on disk being changed or replaced, or None; new_name is True when the record goes under
    a name not kept yet. The line holds names, field names and numbers only."""
    old, old_lines = {}, 0
    if old_path is not None:
        with open(str(old_path), encoding="utf-8", errors="replace", newline="") as handle:
            old_text = handle.read()
        old, old_lines = _blocks(old_text), len(old_text.splitlines())
        if not _is_lesson(old) and _is_lesson(blocks):
            return ("%s was stated by a person, and a lesson of Claude's does not replace a person's instruction. "
                    "Leave the record as it is, tell the person what you saw, and ask." % old_path.stem)
    for part, limit in LIMITS.items():
        value = _part(blocks, part)
        if len(value) > limit and (old_path is None or value != _part(old, part)):
            return ("the %s has %d characters, and the limit is %d. Say it shorter: one sentence to act on, "
                    "the reason without the story." % (part, len(value), limit))
    lines = len(text.splitlines())
    if lines > MOST_LINES and (old_path is None or lines > old_lines):
        return "the record has %d lines, and the limit is %d." % (lines, MOST_LINES)
    if new_name:
        same = _repeated(root, blocks, old_path)
        if same is not None:
            return ("it says the same as the kept record %s. Leave that one as it is, or change it with keep %s."
                    % (same, same))
    return None


def keep(root, name, text, today, known=None):
    """Creates or replaces rules/<name>.yaml with text, after the form check, the checks of
    _rule_fault and the guard. When the record exists and its rule changes (a FILED part), the
    earlier version is filed in retired/ first; a refusal after that takes the filed copy away again."""
    path = _rule_path(root, name)
    text = text.rstrip("\r\n") + "\n"
    blocks = _blocks(text)
    old = None
    if path.is_file():
        with open(str(path), encoding="utf-8", errors="replace", newline="") as handle:
            old = _blocks(handle.read())
        if any(key in blocks for key in BLOCKING) and all(blocks.get(key) == old.get(key) for key in BLOCKING):
            text = _set_blocking(text, [])  # the record's own lines, sent back as listed: carried below
            blocks = _blocks(text)
    else:
        if not NEW_NAME.match(name):
            raise Refused("a new record's name is lower-case letters, digits and -, starting with a letter or digit.")
        if _value(blocks.get("id")) != name:
            raise Refused("a new record's id line must be id: %s, the name it is kept under." % name)
    fault = _form_fault(blocks, today, text) or _rule_fault(root, blocks, text, path if old is not None else None,
                                                            old is None)
    if fault:
        raise Refused(fault)
    unblocked = False
    if old is not None and "blocking" in old:
        blocked = _value(old["blocking"]) not in ("", "off")
        if any(_part_changed(old, blocks, key) for key in ("instruction", "scope", "applies_when")):
            unblocked = blocked  # a revised rule starts as a reminder
        elif "forbids" in blocks:
            text = _set_blocking(text, old["blocking"] + old.get("blocking_reason", []))
            blocks = _blocks(text)
        elif blocked:
            raise Refused("%s is blocking and the record sent has no forbids. Send it with its forbids block; "
                          "to stop blocking use unblock." % name)
    filed = None
    if old is not None and _rule_changed(old, blocks):
        known = _checked(root, text, known)
        folder_was_there = (pathlib.Path(root) / STORE / "retired").is_dir()
        filed = _file_earlier(root, path, _value(blocks.get("id")) or name, _words(blocks["instruction"]),
                              today, known, True)
    try:
        save(path, text, known)
    except Refused:
        if filed is not None:
            _unfile(filed, folder_was_there)
        raise
    if old is None:
        return "Kept: %s." % name
    changed = [key for key in blocks  # a scope with the same entries, written another way, is no change
               if (_part_changed(old, blocks, key) if key == "scope" else blocks[key] != old.get(key))]
    changed += [key for key in old if key not in blocks]
    changed = [key for key in changed if key not in BLOCKING]  # those are told by the closing sentence
    closing = " No longer blocking: the rule changed." if unblocked else ""
    if filed is None:
        return "Updated: %s (changed: %s).%s" % (name, ", ".join(changed) or "nothing", closing)
    return "Updated: %s (changed: %s; the earlier version is in %s/retired/%s).%s" % (
        name, ", ".join(changed), STORE, filed.name, closing)


def replace(root, old_name, text, today, known=None):
    """Replaces rules/<old_name>.yaml by a record kept under the id its text names. Under the same
    id it is keep. Under another: the earlier record is filed in retired/, marked replaced_by the
    new id, the new record is saved and the old file removed; a refusal on the way undoes the steps
    before it."""
    old_path = _rule_path(root, old_name)
    text = text.rstrip("\r\n") + "\n"
    blocks = _blocks(text)
    new_id = _value(blocks.get("id"))
    if not old_path.is_file():
        raise Refused("no record named %s." % old_name)
    if new_id == old_name:
        return keep(root, old_name, text, today, known)
    if not NEW_NAME.match(new_id):
        raise Refused("the new record's id is lower-case letters, digits and -, starting with a letter or digit.")
    new_path = _rule_path(root, new_id)
    if new_path.is_file():
        raise Refused("a record named %s is already kept. Change that one with keep, then end %s with retire."
                      % (new_id, old_name))
    fault = _form_fault(blocks, today, text) or _rule_fault(root, blocks, text, old_path, True)
    if fault:
        raise Refused(fault)
    known = _checked(root, text, known)
    folder_was_there = (pathlib.Path(root) / STORE / "retired").is_dir()
    filed = _file_earlier(root, old_path, new_id, _words(blocks["instruction"]), today, known, False)
    try:
        save(new_path, text, known)
    except Refused:
        _unfile(filed, folder_was_there)
        raise
    try:
        remove(old_path)
    except Refused:
        try:  # the new record goes again, best effort
            os.unlink(str(new_path))
        except OSError:
            pass
        _unfile(filed, folder_was_there)
        raise
    return "Replaced: %s by %s. The earlier version is in %s/retired/%s." % (old_name, new_id, STORE, filed.name)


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


def _formed(root, name):
    """(the record, its blocks, its text) for block, unblock and excepted: refused without a forbids block."""
    record = _record(root, name)
    text = "".join(record.lines)
    blocks = _blocks(text)
    if "forbids" not in blocks:
        raise Refused(NO_FORM % name)
    return record, blocks, text


def block(root, name, reason, today, known=None):
    """blocking: <today> and the reason, right after the forbids block: a call the form matches is
    refused from now on (hooks/hook.py). Only for a rule a person stated."""
    from check_rules import yaml_text
    record, blocks, text = _formed(root, name)
    if _is_lesson(blocks):
        raise Refused("%s is a lesson of Claude's own. Only a rule a person stated or adopted can block." % name)
    lines = ["blocking: %s" % today.isoformat(), "blocking_reason: %s" % yaml_text(_one_line(reason))]
    save(record.path, _set_blocking(text, lines), known)
    return "Blocking: %s." % name


def unblock(root, name, reason, known=None):
    """blocking: off and the reason: a reminder again, and the hook does not make it blocking again."""
    from check_rules import yaml_text
    record, _, text = _formed(root, name)
    save(record.path, _set_blocking(text, ["blocking: off", "blocking_reason: %s" % yaml_text(_one_line(reason))]), known)
    return "No longer blocking: %s. It stays a reminder until the person says otherwise." % name


def excepted(root, name, target):
    """The line for an exception, which changes nothing here: the hook grants it and keeps it. The
    target is the first line of standard input that says anything: a path, or one of the record's
    forbidden commands, which is excepted for the turn."""
    record, _, _ = _formed(root, name)
    target = next((line.strip() for line in target.splitlines() if line.strip()), "")
    if not target:
        raise Refused("give the path or the command on standard input.")
    plain = " ".join(target.split())
    if plain in [" ".join(entry.split()) for entry in record.forbids["commands"]]:
        return "Excepted for this turn: %s (%s). The rule is unchanged." % (plain, name)
    return "Excepted for this session: %s (%s). The rule is unchanged." % (target, name)


# --- Cleaning what is already on disk ---------------------------------------------------------

Cleaned = collections.namedtuple("Cleaned", "file lines problem")
REVIEW_REASON = ("A value that looked like a secret was removed on %s. "
                 "Say again what the rule should hold, without the value.")
LARGEST = 1024 * 1024  # a file larger than this is not read, and comes back as a problem


def _marked(text, today):
    """The text of a record in rules/ marked needs-review with REVIEW_REASON, the way
    check_rules.flag marks one. The text as it is when it has no status line, or when that
    exact reason is there already."""
    from check_rules import KEY, scalar, with_status, yaml_text
    reason = REVIEW_REASON % today.isoformat()
    lines = text.splitlines(keepends=True)
    status_at = None
    for number, raw in enumerate(lines):
        line = raw.rstrip("\r\n")
        found = KEY.match(line) if line and line[0] not in " \t" else None
        if not found:
            continue
        if found.group(1) == "review_reason" and scalar(found.group(2) or "") == reason:
            return text
        if found.group(1) == "status" and status_at is None:
            status_at = number
    if status_at is None:
        return text
    record = types.SimpleNamespace(lines=lines, status_at=status_at)  # all that with_status reads
    return with_status(record, ["status: needs-review", "review_reason: %s" % yaml_text(reason)], ("review_reason:",))


def _check_file(path, shown, rule, today, known, dry_run):
    """(a Cleaned or None, the text as it is after cleaning or None) for one file of the store.

    The text is None when the file could not be checked; then the Cleaned says why."""
    try:
        with open(str(path), "rb") as handle:
            data = handle.read(LARGEST + 1)
    except OSError:
        return Cleaned(shown, (), "could not be read"), None
    if len(data) > LARGEST:
        return Cleaned(shown, (), "larger than 1 MB"), None
    if b"\0" in data:
        return Cleaned(shown, (), "not a text file"), None
    try:
        text = data.decode("utf-8")
        cleaned, found = guard.clean(text, known=known)
        if not found:
            return None, text
        if rule:
            cleaned = _marked(cleaned, today)
    except UnicodeDecodeError:
        return Cleaned(shown, (), "not a text file"), None
    except Exception:  # fail closed: a text that could not be checked is not shown
        return Cleaned(shown, (), "could not be read"), None
    if not dry_run:
        try:
            save(path, cleaned, known)
        except Exception:  # the file stays as it was
            return Cleaned(shown, (), "could not be saved"), None
    return Cleaned(shown, tuple(sorted({finding.line for finding in found})), ""), cleaned


# Files that file managers and editors leave in a folder, which are no records: passed over.
DROPPINGS = (".DS_Store", "Thumbs.db", "desktop.ini")


def _dropping(name):
    return name in DROPPINGS or name.endswith(("~", ".swp"))


def _files(root):
    """(the path, the path shown, whether it is a record in rules/) for every regular file under
    .project-memory/, in the order of the path shown. Links are skipped, whatever they lead to: a
    file a link leads to inside the store is swept as itself. The droppings of file managers and
    editors (DROPPINGS, and names ending in ~ or .swp) are passed over."""
    root = pathlib.Path(root)
    folder = root / STORE
    if not folder.is_dir():
        return []
    found = []
    for top, folders, names in os.walk(str(folder)):
        for name in names:
            path = pathlib.Path(top) / name
            if _dropping(name) or path.is_symlink() or not path.is_file():
                continue
            relative = path.relative_to(folder)
            rule = relative.parent.as_posix() == "rules" and relative.suffix == ".yaml"
            found.append((path, path.relative_to(root).as_posix(), rule))
    return sorted(found, key=lambda one: one[1])


def _swept(root, today, known, dry_run):
    """[(the path shown, whether it is a record in rules/, a Cleaned or None, the text or None)]."""
    files = _files(root)
    if files and known is None:
        known = guard.known_values(root)
    return [(shown, rule) + _check_file(read, shown, rule, today, known, dry_run) for read, shown, rule in files]


def sweep(root, today, known=None, dry_run=False):
    """Checks every file under .project-memory/ and cleans each that holds a secret value: the value
    is replaced by guard.MARK, and a record in rules/ is marked needs-review. Returns a Cleaned for
    each file that was cleaned or could not be checked. With dry_run nothing on disk changes.

    known=None means guard.known_values(root), gathered once. A bad file never stops the others."""
    return [cleaned for _, _, cleaned, _ in _swept(root, today, known, dry_run) if cleaned is not None]


def checked(path, today, known=None):
    """Checks one file of the store and cleans it as sweep does. Returns its Cleaned, or None when
    it was clean or does not exist. A link that leads outside the store is not followed: it comes
    back with a problem, so that what it leads to is never handed over unchecked. A link that
    stays inside the store is checked as the file it leads to, under that file's name. Something
    that is not a regular file comes back with a problem, and is never opened."""
    root = _inside(path, "the file to check")
    real_store = os.path.realpath(str(pathlib.Path(root) / STORE))
    target = os.path.realpath(os.path.abspath(str(path)))
    if not os.path.exists(target):
        return None
    if not target.startswith(real_store + os.sep):
        given = pathlib.Path(os.path.abspath(str(path))).relative_to(pathlib.Path(os.path.abspath(str(root))))
        return Cleaned(given.as_posix(), (), "a link out of the store")
    relative = pathlib.Path(target).relative_to(real_store)
    shown = (pathlib.PurePosixPath(STORE) / relative.as_posix()).as_posix()
    if not os.path.isfile(target):
        return Cleaned(shown, (), "not a text file")
    rule = relative.parent.as_posix() == "rules" and relative.suffix == ".yaml"
    if known is None:
        known = guard.known_values(root)
    return _check_file(pathlib.Path(target), shown, rule, today, known, False)[0]


def listing(root, today, known=None):
    """What facts.sh prints under "Records already kept:": the store swept first, then for each
    record in rules/ a --- line with its file and its text. A record that could not be checked is
    named, and its text is not shown."""
    shown = []
    for name, rule, cleaned, text in _swept(root, today, known, False):
        if not rule:
            continue
        shown.append("--- %s\n" % name)
        if text is None:
            shown.append("(could not be checked, so it is not shown: %s)\n" % cleaned.problem)
        else:
            shown.append(text if text.endswith("\n") or not text else text + "\n")
    return "".join(shown) or "(none)\n"


def _line_for(cleaned):
    """The line the command line prints for one Cleaned."""
    if cleaned.problem:
        return "%s: could not be checked (%s)." % (cleaned.file, cleaned.problem)
    return "%s: a value that looked like a secret was removed (line %s)." % (
        cleaned.file, ", ".join(str(number) for number in cleaned.lines))


# --- The command line -------------------------------------------------------------------------

VERBS = ("keep", "replace", "retire", "review", "activate", "block", "unblock", "except")
USAGE = ("call it as memory.py %s <name> [project folder], with the text on " % "|".join(VERBS) +
         "standard input, or as memory.py list [folder] or memory.py sweep [folder] [--dry-run].")


def _look(arguments):
    """list and sweep: they print what they found and exit 0, even when something went wrong."""
    verb, rest = arguments[0], arguments[1:]
    dry_run = verb == "sweep" and "--dry-run" in rest
    rest = [one for one in rest if not (dry_run and one == "--dry-run")]
    if len(rest) > 1 or (rest and rest[0].startswith("--")):
        print("Not changed: %s" % USAGE)
        return 1
    try:
        root, today = find_project(rest[0] if rest else None), datetime.date.today()
        if verb == "list":
            sys.stdout.write(listing(root, today))
        else:
            for cleaned in sweep(root, today, dry_run=dry_run):
                print(_line_for(cleaned))
    except Exception as problem:  # only the kind of problem: its text could hold part of a record
        if verb == "list":
            print("(the records could not be checked, so none is shown: %s)" % type(problem).__name__)
        else:
            print("The store could not be swept (%s)." % type(problem).__name__)
    return 0


def main(arguments):
    verb = arguments[0] if arguments else ""
    if verb in ("list", "sweep"):
        return _look(arguments)
    prefix = "Not kept" if verb in ("keep", "replace") else "Not changed"
    try:
        if len(arguments) not in (2, 3) or verb not in VERBS:
            raise Refused(USAGE)
        name = arguments[1]
        folder = arguments[2] if len(arguments) == 3 else None
        if folder is not None and not os.path.isdir(folder):
            raise Refused("the project folder given after the name is no such folder.")
        text = ""
        if verb != "activate":
            try:
                text = sys.stdin.buffer.read().decode("utf-8")
            except UnicodeDecodeError:
                raise Refused("standard input is not UTF-8 text.") from None
        root, today = find_project(folder), datetime.date.today()
        if verb == "keep":
            line = keep(root, name, text, today)
        elif verb == "replace":
            line = replace(root, name, text, today)
        elif verb == "retire":
            line = retire(root, name, text, today)
        elif verb == "review":
            line = review(root, name, text)
        elif verb == "block":
            line = block(root, name, text, today)
        elif verb == "unblock":
            line = unblock(root, name, text)
        elif verb == "except":
            line = excepted(root, name, text)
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
