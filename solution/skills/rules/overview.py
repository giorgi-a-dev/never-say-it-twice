#!/usr/bin/env python3
"""overview.py [project folder]

Prints what the project remembers, for the person who typed /never-say-it-twice:rules: the rules
in force, the ones in doubt (which still apply), and the newest of the ones that ended, each with
who set it, when, why, where it applies, how it ends and whether code enforces it.

It only reads. It changes no record, runs no expiry check and makes no marker, so it shows the
store as it is recorded, and the hooks go on as if it had not run. The rules are read with the
plugin's own loader (recall.py) and shown in the words Claude is given them in.

No secret value is printed. Every file of the store is first checked by the plugin's detector
(memory.sweep, as a dry run: nothing is cleaned), and each record is checked by itself once more
before anything of it is shown, since the sweep passes over links and over what editors leave
behind. Of a file that holds what looks like a secret, or that cannot be checked, nothing is
shown: it is named by its file name only, and not even by that when the name looks like a secret
or is not a plain name. Nothing behind a link that leads out of the store is read. The finished
text goes through the detector once more. When the detector cannot run, no record is shown.

It needs Python 3.7 or newer and no extra packages, and makes no network call. It always exits 0
and always prints something: the skill runs it as it loads, and a command that fails at that
moment stops the skill from loading.
"""
import datetime
import os
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
for folder in (HERE.parent / "recheck", HERE.parent.parent / "scripts"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
import recall  # noqa: E402
from check_rules import Record  # noqa: E402

NOTHING = "Project memory: nothing is kept yet."
IN_FORCE = "## In force"
NEEDS_REVIEW = "## Needs review (still in force)"
ENDED = "## Ended (not in force)"
GUIDANCE = "Guidance: a reminder only."
REMINDER = "Reminder that code checks: blocks after one attempt."
SET_BACK = "Reminder that code checks: set back to a reminder by a person, so it does not block."
BLOCKING = "Blocking: a call that matches is refused."
OLDER = "... and %d older, not shown, in .project-memory/retired/."
NOT_SHOWN = "## Not shown"
UNCHECKED = "Project memory could not be checked for secrets, so no record is shown."
# Each: the line for one file, the line for several (with their number); %s is where the names go.
HOLDS_A_SECRET = (
    "- 1 record holds what looks like a secret value, so it is not shown%s. Nothing was changed. "
    "The plugin's sweep cleans it at the end of this turn.",
    "- %d records hold what looks like a secret value, so they are not shown%s. Nothing was changed. "
    "The plugin's sweep cleans them at the end of this turn.")
NOT_CHECKED = ("- 1 file could not be checked for secrets, so it is not shown%s.",
               "- %d files could not be checked for secrets, so they are not shown%s.")
NOT_APPLIED = (
    "- 1 file in .project-memory/rules/ is not applied (it is no readable record named *.yaml, "
    "or is marked retired)%s.",
    "- %d files in .project-memory/rules/ are not applied (they are no readable records named *.yaml, "
    "or are marked retired)%s.")
LINKS_OUT = ("- 1 link leads out of the store, so nothing behind it is shown%s.",
             "- %d links lead out of the store, so nothing behind them is shown%s.")
NOT_READ = ("- 1 file in .project-memory/retired/ cannot be read%s.",
            "- %d files in .project-memory/retired/ cannot be read%s.")
MOST_ENDED = 10
A_DAY = re.compile(r"\d{4}-\d{2}-\d{2}\Z")
PLAIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")  # a name that is printed: no space, no line break, no mark
STORE = ".project-memory"
# What the fault of a file is called when it is none of the sweep's own problems.
OUTSIDE, SECRET = "a link out of the store", "a secret"


def enforcement(rule):
    """What code does about the rule, in one line. A lesson of Claude's own has no form whatever
    its record says (recall.Rule), so it is guidance."""
    if not rule.has_form:
        return GUIDANCE
    if rule.blocks:
        return BLOCKING
    return SET_BACK if rule.blocking == "off" else REMINDER


def rule_block(rule):
    """The rule as Claude is given it, and its enforcement line."""
    return recall.rule_text(rule) + "\n  " + enforcement(rule)


def ended_records(paths):
    """(the fields of each of these records of retired/ that has an instruction, newest first; the
    paths of those that have none). Newest is by the retired: day, then by file name; a record
    without a day comes last."""
    dated, undated, unreadable = [], [], []
    for path in sorted(paths):
        try:
            fields = Record(path).fields
        except Exception:  # one record that cannot be read must not stop the others
            fields = {}
        if not fields.get("instruction"):
            unreadable.append(path)
        elif A_DAY.match(fields.get("retired", "")):
            dated.append(fields)
        else:
            undated.append(fields)
    dated.sort(key=lambda fields: fields["retired"], reverse=True)  # stable: the file names stay in order
    return dated + undated, unreadable


def ended_block(fields):
    """An ended rule in two lines: what it said and who set it when, then when and why it ended."""
    who = ", ".join(part for part in (fields.get("author", ""), fields.get("created", "")) if part)
    day = fields.get("retired", "")
    when = "Ended %s" % day if A_DAY.match(day) else "Ended on a day that is not written"
    return "- %s%s\n  %s: %s" % (fields["instruction"], " (%s.)" % who if who else "", when,
                                 fields.get("retired_reason") or "no reason written")


def count_line(rules, ended, not_shown):
    line = "Project memory: %d %s in force (%d blocking, %d needs review), %d ended." % (
        len(rules), "rule" if len(rules) == 1 else "rules", sum(1 for rule in rules if rule.blocks),
        sum(1 for rule in rules if rule.status == "needs-review"), len(ended))
    return line + (" %d not shown." % not_shown if not_shown else "")


def unprintable(shown, guard, known):
    """Whether a file's name must not be printed. It is printed only when every part of its path
    below the store is a plain name (so a name cannot bring a line break or a made-up heading into
    the text), and the detector finds nothing in the path as it would be shown, nor in the name
    alone without its ending (a value followed by a dot and a few letters reads as a file name to
    the detector, and would pass)."""
    parts = pathlib.PurePosixPath(shown).parts
    if not parts or parts[0] != STORE or not all(PLAIN.match(part) for part in parts[1:]):
        return True
    stem = parts[-1].rsplit(".", 1)[0]
    return bool(guard.findings(shown, known=known) or guard.findings(stem, known=known))


def not_shown_line(texts, files, guard, known, notes=None):
    """One line of the Not shown section for these files (paths as they are shown), "" for none.
    texts is (the line for one file, the line for several). A name that must not be printed is
    counted instead. notes gives the words to put in brackets after a file's name."""
    if not files:
        return ""
    names = ["%s (%s)" % (shown, notes[shown]) if notes and notes.get(shown) else shown
             for shown in sorted(files) if not unprintable(shown, guard, known)]
    hidden = len(files) - len(names)
    if hidden:
        names.append("%d whose %s not shown" % (hidden, "name is" if hidden == 1 else "names are"))
    if hidden == len(files):
        listed = " (its name is not shown)" if hidden == 1 else " (their names are not shown)"
    else:
        listed = ": " + ", ".join(names)
    return texts[0] % listed if len(files) == 1 else texts[1] % (len(files), listed)


def fault(path, store, guard, memory, known):
    """Why nothing of the file may be shown: "" when it may, OUTSIDE when it is or leads out of the
    store, SECRET when the detector finds something in its text, else the problem that kept it
    from being checked, in the sweep's words. The file is judged by itself, wherever a link leads
    to it: the sweep does not follow links, and passes over what editors leave behind."""
    real = os.path.realpath(str(path))
    if not real.startswith(store + os.sep):
        return OUTSIDE
    try:
        with open(real, "rb") as handle:
            data = handle.read(memory.LARGEST + 1)
    except OSError:
        return "could not be read"
    if len(data) > memory.LARGEST:
        return "larger than 1 MB"
    if b"\0" in data:
        return "not a text file"
    try:
        return SECRET if guard.findings(data.decode("utf-8"), known=known) else ""
    except UnicodeDecodeError:
        return "not a text file"
    except Exception:  # fail closed: a text that could not be checked is not shown
        return "could not be read"


def files_in(folder, memory):
    """The files directly in a folder of the store, links to files included, without what file
    managers and editors leave behind (the sweep passes over those too)."""
    if not folder.is_dir():
        return []
    return [path for path in sorted(folder.iterdir()) if path.is_file()
            and not (path.name in memory.DROPPINGS or path.name.endswith(("~", ".swp")))]


def overview(root):
    """The whole text, ending in a newline."""
    root = pathlib.Path(root)
    try:
        import guard
        import memory
        known = guard.known_values(root) if (root / STORE).is_dir() else frozenset()
        swept = memory.sweep(root, datetime.date.today(), known, dry_run=True)
    except Exception:  # fail closed: what could not be checked is not shown
        return UNCHECKED + "\n"
    store = os.path.realpath(str(root / STORE))
    secret = {one.file for one in swept if not one.problem}
    unchecked = {one.file: one.problem for one in swept if one.problem}
    links_out = []

    def sort(folder):
        """The files of a folder of the store that may be shown. Each other one is filed under what
        keeps it from being shown. A folder that itself leads out of the store is named, and
        nothing in it is looked at."""
        if folder.is_dir() and not os.path.realpath(str(folder)).startswith(store + os.sep):
            links_out.append(folder.relative_to(root).as_posix())
            return []
        found = []
        for path in files_in(folder, memory):
            shown = path.relative_to(root).as_posix()
            why = fault(path, store, guard, memory, known)
            if why == OUTSIDE:
                links_out.append(shown)
            elif why == SECRET:
                secret.add(shown)
            elif why:
                unchecked[shown] = why
            else:
                found.append(path)
        return found

    # Only a file that passed here is rendered: the loader's rules are held against this list.
    clean = {path.relative_to(root).as_posix() for path in sort(root / recall.RULES)}
    rules = [rule for rule in recall.load(root)[0] if rule.file in clean] if clean else []
    not_applied = sorted(clean - {rule.file for rule in rules})
    ended, unreadable = ended_records([path for path in sort(root / recall.RETIRED) if path.suffix == ".yaml"])
    not_shown = [line for line in (
        not_shown_line(HOLDS_A_SECRET, secret, guard, known),
        not_shown_line(NOT_CHECKED, list(unchecked), guard, known, unchecked),
        not_shown_line(NOT_APPLIED, not_applied, guard, known),
        not_shown_line(NOT_READ, [path.relative_to(root).as_posix() for path in unreadable], guard, known),
        not_shown_line(LINKS_OUT, links_out, guard, known),
    ) if line]
    hidden = len(secret) + len(unchecked) + len(not_applied) + len(unreadable) + len(links_out)
    try:
        return guard.clean(_text(rules, ended, not_shown, hidden), known=known)[0]
    except Exception:
        return UNCHECKED + "\n"


def _text(rules, ended, not_shown, hidden):
    if not rules and not ended and not not_shown:
        return NOTHING + "\n"
    sections = [count_line(rules, ended, hidden)]
    for heading, doubt in ((IN_FORCE, False), (NEEDS_REVIEW, True)):
        blocks = [rule_block(rule) for rule in rules if (rule.status == "needs-review") == doubt]
        if blocks:
            sections.append("\n".join([heading] + blocks))
    if ended:
        lines = [ENDED] + [ended_block(fields) for fields in ended[:MOST_ENDED]]
        if len(ended) > MOST_ENDED:
            lines.append(OLDER % (len(ended) - MOST_ENDED))
        sections.append("\n".join(lines))
    if not_shown:
        sections.append("\n".join([NOT_SHOWN] + not_shown))
    return "\n\n".join(sections) + "\n"


def main(arguments):
    try:
        if len(arguments) > 1:
            raise ValueError("call it as overview.py [project folder]")
        import memory
        text = overview(memory.find_project(arguments[0] if arguments else None))
    except Exception as problem:  # only the kind of problem: its text could hold part of a record
        text = "Project memory could not be shown (%s).\n" % type(problem).__name__
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
