#!/usr/bin/env python3
"""overview.py [project folder]

Prints what the project remembers, for the person who typed /never-say-it-twice:rules: the rules
in force, the ones in doubt (which still apply), and the newest of the ones that ended, each with
who set it, when, why, where it applies, how it ends and whether code enforces it.

It only reads. It changes no record, runs no expiry check and makes no marker, so it shows the
store as it is recorded, and the hooks go on as if it had not run. The rules are read with the
plugin's own loader (recall.py) and shown in the words Claude is given them in.

It needs Python 3.7 or newer and no extra packages, and makes no network call. It always exits 0
and always prints something: the skill runs it as it loads, and a command that fails at that
moment stops the skill from loading.
"""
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


def ended_records(root):
    """(the fields of each record in retired/ that has an instruction, newest first; the files that
    have none). Newest is by the retired: day, then by file name; a record without a day comes last.
    Links and folders are passed over."""
    folder = pathlib.Path(root) / recall.RETIRED
    dated, undated, unreadable = [], [], []
    for path in sorted(folder.glob("*.yaml")) if folder.is_dir() else []:
        if path.is_symlink() or not path.is_file():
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


def count_line(rules, ended):
    return "Project memory: %d %s in force (%d blocking, %d needs review), %d ended." % (
        len(rules), "rule" if len(rules) == 1 else "rules", sum(1 for rule in rules if rule.blocks),
        sum(1 for rule in rules if rule.status == "needs-review"), len(ended))


def overview(root, known=None, today=None):
    """The whole text, ending in a newline."""
    rules = recall.load(root)[0]
    ended = ended_records(root)[0]
    if not rules and not ended:
        return NOTHING + "\n"
    sections = [count_line(rules, ended)]
    for heading, doubt in ((IN_FORCE, False), (NEEDS_REVIEW, True)):
        blocks = [rule_block(rule) for rule in rules if (rule.status == "needs-review") == doubt]
        if blocks:
            sections.append("\n".join([heading] + blocks))
    if ended:
        lines = [ENDED] + [ended_block(fields) for fields in ended[:MOST_ENDED]]
        if len(ended) > MOST_ENDED:
            lines.append(OLDER % (len(ended) - MOST_ENDED))
        sections.append("\n".join(lines))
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
