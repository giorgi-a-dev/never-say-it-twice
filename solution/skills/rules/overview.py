#!/usr/bin/env python3
"""overview.py [project folder]

Prints what the project remembers, for the person who typed /never-say-it-twice:rules: the rules
in force, the ones in doubt (which still apply), and the newest of the ones that ended, each with
who set it, when, why, where it applies, how it ends and whether code enforces it.

It only reads. It changes no record, runs no expiry check and makes no marker, so it shows the
store as it is recorded, and the hooks go on as if it had not run. The rules are read with the
plugin's own loader (recall.py) and shown in the words Claude is given them in.

No secret value is printed. Every file of the store is first checked by the plugin's detector
(memory.sweep, as a dry run: nothing is cleaned). Of a file that holds what looks like a secret,
or that cannot be checked, nothing is shown: it is named by its file name only, and not even by
that when the name itself looks like a secret. The finished text goes through the detector once
more. When the detector cannot run, no record is shown.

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
    "- 1 file in .project-memory/rules/ is not applied (it cannot be read, is a link out of the store, "
    "or is marked retired)%s.",
    "- %d files in .project-memory/rules/ are not applied (they cannot be read, are links out of the store, "
    "or are marked retired)%s.")
NOT_READ = ("- 1 file in .project-memory/retired/ cannot be read%s.",
            "- %d files in .project-memory/retired/ cannot be read%s.")
MOST_ENDED = 10
A_DAY = re.compile(r"\d{4}-\d{2}-\d{2}\Z")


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


def ended_records(root, held=()):
    """(the fields of each record in retired/ that has an instruction, newest first; the files that
    have none). Newest is by the retired: day, then by file name; a record without a day comes last.
    Links and folders are passed over, and so is a file whose real path is in held."""
    folder = pathlib.Path(root) / recall.RETIRED
    dated, undated, unreadable = [], [], []
    for path in sorted(folder.glob("*.yaml")) if folder.is_dir() else []:
        if path.is_symlink() or not path.is_file() or os.path.realpath(str(path)) in held:
            continue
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


def looks_secret(shown, guard, known):
    """Whether a file's name must not be printed: the detector finds something in the path as it
    would be shown, or in the name alone without its ending (a value followed by a dot and a few
    letters reads as a file name to the detector, and would pass)."""
    stem = pathlib.PurePosixPath(shown).name.rsplit(".", 1)[0]
    return bool(guard.findings(shown, known=known) or guard.findings(stem, known=known))


def not_shown_line(texts, files, guard, known, notes=None):
    """One line of the Not shown section for these files (paths as they are shown), "" for none.
    texts is (the line for one file, the line for several). A name that looks like a secret is
    counted, not printed. notes gives the words to put in brackets after a file's name."""
    if not files:
        return ""
    names = ["%s (%s)" % (shown, notes[shown]) if notes and notes.get(shown) else shown
             for shown in sorted(files) if not looks_secret(shown, guard, known)]
    hidden = len(files) - len(names)
    if hidden:
        names.append("%d whose %s not shown" % (hidden, "name is" if hidden == 1 else "names are"))
    if hidden == len(files):
        listed = " (its name is not shown)" if hidden == 1 else " (their names are not shown)"
    else:
        listed = ": " + ", ".join(names)
    return texts[0] % listed if len(files) == 1 else texts[1] % (len(files), listed)


def overview(root, known=None, today=None):
    """The whole text, ending in a newline. known: the secret values to look for, None for
    guard.known_values(root). today: only handed to the sweep, which as a dry run writes nothing."""
    root = pathlib.Path(root)
    try:
        import guard
        import memory
        if known is None:
            known = guard.known_values(root) if (root / ".project-memory").is_dir() else frozenset()
        swept = memory.sweep(root, today or datetime.date.today(), known, dry_run=True)
    except Exception:  # fail closed: what could not be checked is not shown
        return UNCHECKED + "\n"
    # By real path: a link inside the store to a withheld file shows nothing either.
    held = {os.path.realpath(str(root / one.file)) for one in swept}
    loaded = recall.load(root)[0]
    rules = [rule for rule in loaded if os.path.realpath(str(root / rule.file)) not in held]
    ended, unreadable = ended_records(root, held)
    folder = root / recall.RULES
    shown = {rule.file for rule in loaded}
    passed_over = [path.relative_to(root).as_posix() for path in (folder.glob("*.yaml") if folder.is_dir() else [])
                   if path.relative_to(root).as_posix() not in shown
                   and os.path.realpath(str(path)) not in held and not path.is_dir()]
    not_shown = [line for line in (
        not_shown_line(HOLDS_A_SECRET, [one.file for one in swept if not one.problem], guard, known),
        not_shown_line(NOT_CHECKED, [one.file for one in swept if one.problem], guard, known,
                       {one.file: one.problem for one in swept}),
        not_shown_line(NOT_APPLIED, passed_over, guard, known),
        not_shown_line(NOT_READ, [path.relative_to(root).as_posix() for path in unreadable], guard, known),
    ) if line]
    text = _text(rules, ended, not_shown, len(swept) + len(passed_over) + len(unreadable))
    try:
        return guard.clean(text, known=known)[0]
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
