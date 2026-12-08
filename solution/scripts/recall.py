#!/usr/bin/env python3
"""recall.py start [project folder] [--check] [--today YYYY-MM-DD] [--helper]
recall.py paths <project folder> <path>...
recall.py text <project folder>      (the text is read from standard input)

Brings the rules kept in .project-memory/rules/ back at the start of a session. It reads the
records, sorts each rule into a tier, and prints the text Claude is given:

  - project:  no scope and no "applies_when" line. Printed in full.
  - task:     no scope, and an "applies_when" phrase. Listed by phrase and file only.
  - path:     a scope. Not printed here; it is handed over when Claude works in that place
              ("recall.py paths" for paths Claude touches, "recall.py text" for paths a request names).
  - doubt:    a scope with a path that is gone, so nothing can trigger it by touch. Printed in
              full, like a project rule, until someone settles it.

With --check, the store is swept first (memory.sweep: a value that looks like a secret is
removed, and the rule that held it is marked needs-review), then the plain checks of the recheck
skill run (check_rules.py, from the recheck skill's folder), so a rule that is over is retired
before the text is made. What the sweep cleaned and what the check changed are added at the end.
--helper leaves that part out: a helper agent does not need it.

The text never passes CAP characters. It reads only: it writes nothing itself, and with --check
only memory.py writes, under .project-memory/. It needs Python 3.7 or newer and no extra
packages. It exits 0 when it ran and 1 when it was called wrongly (never 2, which a hook reads
as "block").
"""
import argparse
import datetime
import functools
import os
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "skills" / "recheck"))
from check_rules import Record, check_all, cleaned_lines, find_project, missing_paths, writer  # noqa: E402

CAP = 9000
RULES = ".project-memory/rules"
RETIRED = ".project-memory/retired"

# The last part of every start text. It names no folder: rules reach Claude by the routes, not by
# Claude looking through the store (see docs/how-the-plugin-works.md).
CLOSING = (
    "Directory-specific rules will be provided automatically when you work with relevant files.\n"
    "Do not look through the project memory store for rules yourself; read only the records this text names.\n"
    "Every other rule reaches you when it applies.\n"
    "To keep a new rule or check the kept ones, use the remember and recheck skills.")

TASKS = "Available task-specific rules (read the record before you start a task like these):"

# After the retired rules in what Claude is told: the hooks show each retirement to the person themselves.
ANNOUNCED = "Retirement notifications are handled by the plugin. Do not announce them separately."
# In its place when the hooks cannot show it (no marker could be made): Claude is asked, % first or next.
TELL_RETIRED = ("The person has not been told yet, and the record was moved in their folder. Begin your %s reply "
                "with one line per retired rule, whatever they asked: \"Retired: <instruction> (<why it ended>).\"")

CLEANED_TELL = "Tell the person which records were cleaned, and that a value already committed stays in git history."

ENDING_NOTE = ("A rule that ends on the code or on a person's word: when your work falls under it,\n"
               "look at the code or ask the person one line. Otherwise say nothing about it.")


# --- Reading the rules ------------------------------------------------------------------------

class Rule:
    """One kept rule, as plain attributes."""

    def __init__(self, root, record):
        get = record.fields.get
        self.root = root
        self.id = record.id
        self.stem = record.path.stem
        self.file = record.path.relative_to(root).as_posix()
        self.instruction = get("instruction", "")
        self.reason = get("reason", "")
        self.author = get("author", "")
        self.created = get("created", "")
        self.status = record.status
        self.review_reason = get("review_reason", "")
        self.scope = list(record.scope)
        self.applies_when = get("applies_when", "")
        self.expiration = dict(record.expiration)
        # What code can check, and whether it blocks (see hook.py). A lesson of Claude's own has no
        # form whatever its record says: only a rule a person stated can block. edits needs a scope.
        self.lesson = self.author.strip().casefold() == "claude"
        self.forbids_edits = bool(record.forbids["edits"]) and bool(self.scope) and not self.lesson
        self.forbids_commands = [] if self.lesson else list(record.forbids["commands"])
        self.has_form = self.forbids_edits or bool(self.forbids_commands)
        self.blocking = get("blocking", "")  # "": advisory; "off": a reminder for good; else it blocks
        self.blocking_reason = get("blocking_reason", "")
        self._tier = None if self.scope else ("task" if self.applies_when else "project")

    @property
    def blocks(self):
        """Whether a call that matches the rule's form is refused."""
        return self.has_form and self.blocking not in ("", "off")

    @property
    def tier(self):
        """project, task, path or doubt. For a scope this asks whether its places still exist, which
        for a pattern can mean a walk: the tool hook asks only for the rules a call is aimed at."""
        if self._tier is None:
            self.settle(())
        return self._tier

    def settle(self, present):
        """Decides path or doubt, not looking again for the scope entries already known to exist."""
        if self._tier is None:
            unknown = [entry for entry in self.scope if entry not in present]
            self._tier = "doubt" if missing_paths(self.root, unknown) else "path"


def load(root):
    """(rules, unreadable): the rules that apply, sorted by id, and the files that could not be read.
    A record that is a link leading out of the store is passed over: the sweep does not check what
    it leads to, so it is never loaded."""
    root = pathlib.Path(root)
    folder = root / ".project-memory" / "rules"
    store = os.path.realpath(str(root / ".project-memory"))
    rules, unreadable = [], []
    for path in sorted(folder.glob("*.yaml")) if folder.is_dir() else []:
        if not os.path.realpath(str(path)).startswith(store + os.sep):
            continue
        try:
            record = Record(path)
            if record.status == "retired":
                continue
            if not record.fields.get("instruction"):
                raise ValueError("no instruction")
            rules.append(Rule(root, record))
        except Exception:  # one record that cannot be read must not stop the others
            unreadable.append(path.name)
    rules.sort(key=lambda rule: rule.id)
    return rules, unreadable


# --- The text ---------------------------------------------------------------------------------

def ending_text(expiration):
    kind = expiration.get("type", "")
    if kind == "none":
        return "No ending"
    if kind == "date":
        return "Ends on %s" % (expiration.get("date") or "a day that is not written")
    if kind == "branch_merged":
        return "Ends when %s is merged into %s" % (expiration.get("branch", "?"), expiration.get("target", "?"))
    if kind in ("semantic", "human"):
        who = "judged from the code" if kind == "semantic" else "on a person's word"
        return "Ends %s: %s" % (who, expiration.get("condition", "no condition written"))
    return "Ending not known"


def rule_text(rule, reasons=True, instruction_only=False):
    """The rule as lines: the instruction, why, who and when, the ending and more.

    reasons=False leaves out only the "Why:" part. instruction_only leaves out everything but the instruction."""
    line = "- " + rule.instruction
    if instruction_only:
        return line
    if reasons and rule.reason and rule.reason != "not given":
        line += " Why: " + rule.reason
    who = ", ".join(part for part in (rule.author, rule.created) if part)
    facts = [ending_text(rule.expiration)]
    if rule.scope:
        facts.append("Scope: " + ", ".join(rule.scope))
    if rule.applies_when:
        facts.append("For: " + rule.applies_when)
    if rule.has_form:
        checks = (["changes here"] if rule.forbids_edits else []) + (
            ["the commands " + ", ".join(rule.forbids_commands)] if rule.forbids_commands else [])
        facts.append("Code checks: " + " and ".join(checks))
        if rule.blocks:
            facts.append("Blocking since %s: %s" % (rule.blocking, rule.blocking_reason.rstrip(".") or "no reason written"))
    lines = [line, "  (%s.)" % ". ".join(([who] if who else []) + facts)]
    if rule.status == "needs-review":
        lines.append("  Needs review: " + (rule.review_reason or "no reason written"))
    return "\n".join(lines)


def changes_text(outcomes, resumed=False, cleaned=(), shown=True):
    """What the sweep cleaned and the check changed, as text for Claude. "" when nothing was
    cleaned and the check retired, flagged and skipped nothing.

    cleaned is what memory.sweep returned: one line for each file cleaned or not checked, ahead of
    the check's changes, and when a value was removed a last line asks Claude to tell the person.
    When rules were not checked in time, a line counts them. When a rule was retired, a line
    says that the plugin tells the person (ANNOUNCED): the hooks show it, see notice_text. With
    shown=False, when the hooks cannot, that line asks Claude to tell the person instead.
    Never longer than CAP: first the instructions of retired rules are left out, then only as
    many changes as fit are listed, with a line saying where the others are; the cleaned files
    come first, so they are the last to be left out."""
    def lines(instructions):
        found = []
        for outcome in outcomes:
            if outcome.group == "retired":
                what = " (%s)" % outcome.instruction if instructions else ""
                line = "- Retired %s%s: %s" % (outcome.id, what, outcome.why)
                if resumed:
                    line += " It no longer applies."
                found.append(line)
            elif outcome.group == "flagged":
                found.append("- %s is in doubt: %s It still applies." % (outcome.id, outcome.why))
        return found

    heading = "Since this session began:" if resumed else "Since the last session:"
    swept = cleaned_lines(cleaned)
    tell = []
    unchecked = len([outcome for outcome in outcomes if outcome.group == "unchecked"])
    if unchecked:
        tell.append("- %d %s not checked this time, for lack of time; %s still apply as recorded." % (
            unchecked, "rule was" if unchecked == 1 else "rules were", "it" if unchecked == 1 else "they"))
    if any(outcome.group == "retired" for outcome in outcomes):
        tell.append(ANNOUNCED if shown else TELL_RETIRED % ("next" if resumed else "first"))
    if any(one.lines for one in cleaned):
        tell.append(CLEANED_TELL)
    for instructions in (True, False):
        found = swept + lines(instructions)
        if not found and not unchecked:
            return ""
        text = "\n".join([heading] + found + tell)
        if len(text) <= CAP:
            return text
    for count in range(len(found) - 1, -1, -1):
        more = "... and %d more changes." % (len(found) - count)
        text = "\n".join([heading] + found[:count] + [more] + tell)
        if len(text) <= CAP:
            return text
    return text[:CAP]  # not reached: the heading and the last lines alone are short


def retired_line(instruction, why):
    """The line that tells the person a rule was retired."""
    return "Retired: %s (%s)" % (instruction, why)


def unshown_retired(name):
    """The same for a retired record that cannot be read or checked: its file's name only."""
    return "Retired: %s (see %s/)" % (name, RETIRED)


def notice_text(lines):
    """The message that shows the person what was retired, one line each, never longer than CAP:
    as many lines as fit, then one that says how many more there are and where."""
    text = "\n".join(lines)
    for count in range(len(lines) - 1, -1, -1):
        if len(text) <= CAP:
            break
        more = "... and %d more in %s/." % (len(lines) - count, RETIRED)
        text = "\n".join(lines[:count] + [more])
    return text


def start_text(root, changes="", helper=False, held=()):
    """The session-start text, never longer than CAP.

    held: files, relative to the project folder (as memory.Cleaned gives them), that must not be
    shown because they could not be checked. Their rules are left out of every part of the text;
    the line the changes already hold for each is the only mention of it."""
    rules, unreadable = load(root)
    held = set(held)
    rules = [rule for rule in rules if rule.file not in held]
    unreadable = [name for name in unreadable if "%s/%s" % (RULES, name) not in held]
    shown = [rule for rule in rules if rule.tier in ("project", "doubt")]
    tasks = [rule for rule in rules if rule.tier == "task"]
    note = any(rule.expiration.get("type") in ("semantic", "human") or rule.status == "needs-review"
               for rule in shown + tasks)

    def build(render, count, shown=shown, named=True):
        """The text with the first count shown rules, and a line for the others: naming their
        records, or (named=False, when even the names do not fit) only where they are."""
        parts = []
        for tier, heading in (("project", "Project-wide rules:"), ("doubt", "In doubt, still applies:")):
            lines = [render(rule) for rule in shown[:count] if rule.tier == tier]
            if lines:
                parts.append("\n".join([heading] + lines))
        if count < len(shown):
            parts.append(left_out(shown[count:], "rules", "that have no scope and no applies_when", named))
        if tasks:
            parts.append("\n".join([TASKS] + [
                "- %s \u2192 %s" % (rule.applies_when, rule.file) for rule in tasks]))
        if note:
            parts.append(ENDING_NOTE)
        if unreadable:
            parts.append("Could not be read: " + ", ".join(unreadable))
        if changes and not helper:
            parts.append(changes)
        parts.append(CLOSING)
        return "\n\n".join(parts)

    # First the full rules, then without the reasons, then the instructions only.
    for render in (rule_text, lambda rule: rule_text(rule, reasons=False)):
        text = build(render, len(shown))
        if len(text) <= CAP:
            return text
    plain = lambda rule: rule_text(rule, instruction_only=True)  # noqa: E731
    by_doubt = sorted(shown, key=lambda rule: rule.tier != "doubt")  # rules in doubt are kept ahead
    return best_cut(lambda count, named: build(plain, count, by_doubt, named), len(shown))


def best_cut(make, total):
    """The text with as many rules as fit under CAP. make(count, named) builds it with the first
    count rules. The others are named by their records when that still fits at the same count, so
    naming never costs a rule; else only where to find them."""
    for count in range(total, -1, -1):
        text = make(count, False)
        if len(text) <= CAP:
            named = make(count, True)
            return named if len(named) <= CAP else text
    return text[:CAP]  # only reached when the fixed parts alone (tasks, unreadable, changes) pass CAP


def left_out(rules, what, which, named=True):
    """The line for rules cut under the cap, telling Claude to read them: by their records' file
    names, or the folder and which of its records."""
    if named:
        names = ", ".join(pathlib.PurePosixPath(rule.file).name for rule in rules)
        return "... and %d more %s not shown here; read these records in %s/: %s" % (len(rules), what, RULES, names)
    return "... and %d more %s not shown here; read the records in %s/ %s." % (len(rules), what, RULES, which)


# --- Which path rules a place falls under -----------------------------------------------------

PATTERN_MARKS = "*?["
HEADING_PATHS = "Project rules for where you are working:"
HEADING_TEXT = "Project rules for paths this request names:"


def is_pattern(entry):
    return any(mark in entry for mark in PATTERN_MARKS)


def clean_entry(entry):
    """A scope entry without a leading ./ and without a trailing /."""
    entry = entry.strip()
    while entry.startswith("./"):
        entry = entry[2:]
    return entry.rstrip("/")


def fixed_start(pattern):
    """The path segments before the first one with * ? or [ in it, joined with /, without a trailing /.

    "" when the first segment has one."""
    start = []
    for segment in pattern.split("/"):
        if is_pattern(segment):
            break
        start.append(segment)
    return "/".join(start).rstrip("/")


@functools.lru_cache(maxsize=None)
def matcher(entry):
    """A scope entry as a regular expression with the meaning glob gives it, or None for an empty entry.

    "**/" is any number of folders, also none; "*" and "?" stay inside one folder name; a pattern
    that ends in "/**" also holds the folder itself. An entry without * ? [ matches only itself.
    A class glob cannot read, such as [z-a], is taken as plain text. The expression also matches
    everything under what the entry names, so a path is matched once, not once per folder it is in."""
    entry = clean_entry(entry)
    if not entry:
        return None
    if entry == "**":
        return re.compile(".*", re.DOTALL)
    out, i = [], 0
    while i < len(entry):
        char = entry[i]
        if entry.startswith("**/", i) and (i == 0 or entry[i - 1] == "/"):
            out.append("(?:[^/]+/)*")
            i += 3
        elif entry.startswith("/**", i) and i + 3 == len(entry):
            out.append("(?:/.*)?")
            i += 3
        elif char == "*":
            out.append("[^/]*")
            while i < len(entry) and entry[i] == "*":
                i += 1
        elif char == "?":
            out.append("[^/]")
            i += 1
        elif char == "[" and "]" in entry[i + 2:] and a_class(entry[i + 1:entry.index("]", i + 2)]):
            end = entry.index("]", i + 2)
            out.append(a_class(entry[i + 1:end]))
            i = end + 1
        else:
            out.append(re.escape(char))
            i += 1
    return re.compile("(?:%s)(?:/.*)?" % "".join(out), re.DOTALL)


def a_class(inner):
    """The inside of a glob class [...] as a class of a regular expression, or "" when it is not one."""
    if inner.startswith("!"):
        inner = "^" + inner[1:]
    regex = "[" + inner.replace("\\", "\\\\") + "]"
    try:
        re.compile(regex)
    except re.error:
        return ""
    return regex


def holds(entry, relative):
    """Whether a scope entry holds a path that is relative to the project folder.

    It holds the path when it matches the path or a folder the path is in, the way a scope
    "src/checkout/" holds every file under that folder."""
    regex = matcher(entry)
    return regex is not None and regex.fullmatch(relative) is not None


def relative_to(path, top):
    """path relative to the folder top, with /; "." for top itself; None when it is not inside."""
    if path == top:
        return "."
    top = top.rstrip(os.sep) + os.sep
    return path[len(top):].replace(os.sep, "/") if path.startswith(top) else None


def real(path):
    try:
        return os.path.realpath(path)
    except (OSError, ValueError):  # a NUL byte, or a loop of links
        return path


def inside(root, paths, base=None, resolve=True):
    """The paths that lie inside the project folder, relative to it.

    A relative path is taken from base (default: the project folder). Each path is looked at
    as given (a link inside a scope stays in the scope) and, with resolve, also with every link
    resolved (a project reached through a link). resolve=False resolves a path only when as given
    it is outside the project: that costs nothing for the many words of a long text."""
    tops = {os.path.normpath(os.path.abspath(str(root))), real(str(root))}
    base = str(base or root)
    found = set()
    for path in paths:
        given = os.path.normpath(os.path.join(base, path))
        forms = [given]
        here = [relative_to(given, top) for top in tops]
        if resolve or not any(here):
            forms.append(real(given))
        for form in forms:
            for top in tops:
                relative = relative_to(form, top)
                if relative:
                    found.add(relative)
    return found


def matching(root, relatives):
    """The path rules whose scope holds one of the relative paths.

    Matching comes first, and only a rule that matched is asked whether its places still exist
    (a rule whose place is gone is shown at session start instead). An entry that just matched a
    path that exists needs no looking for. With no path inside the project, nothing is read."""
    if not relatives:
        return []
    found = []
    for rule in load(root)[0]:
        if not rule.scope:
            continue
        hits = {entry: [relative for relative in relatives if holds(entry, relative)] for entry in rule.scope}
        if not any(hits.values()):
            continue
        present = [entry for entry, paths in hits.items() if is_pattern(entry) and any(
            os.path.lexists(os.path.join(str(root), path)) for path in paths)]
        rule.settle(present)
        if rule.tier == "path":
            found.append(rule)
    return found


def rules_for_paths(root, paths):
    """The path rules whose scope holds one of the paths (absolute, or relative to root)."""
    return matching(root, inside(root, paths))


QUOTES_AND_MARKS = "\"'`()[]{}<>,;:!?"
EMPHASIS = ("**", "__", "*", "_")
LONGEST_WORD = 4096  # no real path is longer; a longer word (a blob in a command) is not looked at


def bare(word):
    """A word without what a message puts around a path: quotes, brackets, a closing full stop,
    a leading @ (how a file is named in a prompt), *bold* or _italic_ marks and a closing 's."""
    while True:
        before = word
        word = word.strip(QUOTES_AND_MARKS).rstrip(".")
        if word.startswith("@"):
            word = word[1:]
        for ending in ("'s", "\u2019s"):
            if word.endswith(ending):
                word = word[:-len(ending)]
        for mark in EMPHASIS:
            if len(word) > 2 * len(mark) and word.startswith(mark) and word.endswith(mark):
                word = word[len(mark):-len(mark)]
        if word == before:
            return word


def words(text):
    """The words of a text that could be paths, each as bare() leaves it and, in case a name really
    starts with @ or _, also with only the quotes, brackets and closing full stop taken off."""
    found = set()
    for word in re.split(r"[\s=,;|&<>()]+", text):
        if len(word) > LONGEST_WORD:
            continue
        for form in (word.strip(QUOTES_AND_MARKS).rstrip(".").strip(QUOTES_AND_MARKS), bare(word)):
            while form.startswith("./"):
                form = form[2:]
            if form:
                found.add(form)
    return found


def rules_for_text(root, text, base=None):
    """The path rules whose scope holds a path the text names.

    The text is split into words, and each word is matched as a path the same way a path is.
    A relative one is taken from base (a shell command's working folder), else from root."""
    return matching(root, inside(root, words(text), base, resolve=False))


def rules_for_command(root, command, folder):
    """The path rules for a shell command run in folder: for the paths it names, taken from that
    folder, and for the folder itself (a command such as "rm cart.js" names no folder)."""
    return matching(root, inside(root, words(command), folder, resolve=False) | inside(root, [folder]))


def handover_text(rules, heading):
    """The heading and the rules, or "" when there are none. Never longer than CAP.

    It is cut the way the start text is: first the full rules, then without the reasons, then
    the instructions only, as many as fit, with a line pointing to the others."""
    if not rules:
        return ""
    for render in (rule_text, lambda rule: rule_text(rule, reasons=False)):
        text = "\n".join([heading] + [render(rule) for rule in rules])
        if len(text) <= CAP:
            return text
    def make(count, named):
        lines = [heading] + [rule_text(rule, instruction_only=True) for rule in rules[:count]]
        if count < len(rules):
            lines.append(left_out(rules[count:], "rules for this place", "whose scope covers this place", named))
        return "\n".join(lines)
    return best_cut(make, len(rules))


# --- The command line -------------------------------------------------------------------------

class Arguments(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        sys.stderr.write("%s: %s\n" % (self.prog, message))
        sys.exit(1)


def a_day(text):
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not a date like 2026-12-05: %r" % text)


def main():
    parser = Arguments(prog="recall.py", description="Brings the kept project rules back. See the top of this file.")
    commands = parser.add_subparsers(dest="command", metavar="start|paths|text")
    commands.required = True
    start = commands.add_parser("start", help="print the text for the start of a session")
    start.add_argument("folder", nargs="?", default="", help="a folder in the project (default: the current one)")
    start.add_argument("--check", action="store_true", help="run the plain checks first and report what they changed")
    start.add_argument("--today", type=a_day, default=None, help="check as if it were this day (YYYY-MM-DD)")
    start.add_argument("--helper", action="store_true", help="leave out what the check changed")
    where = commands.add_parser("paths", help="print the path rules for these paths")
    where.add_argument("folder", help="a folder in the project")
    where.add_argument("paths", nargs="+", help="paths, absolute or relative to the project folder")
    said = commands.add_parser("text", help="print the path rules for the paths named in the text on standard input")
    said.add_argument("folder", help="a folder in the project")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    root = find_project(args.folder)
    if args.command == "paths":
        text = handover_text(rules_for_paths(root, args.paths), HEADING_PATHS)
        if text:
            print(text)
        return 0
    if args.command == "text":
        if hasattr(sys.stdin, "reconfigure"):
            sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        text = handover_text(rules_for_text(root, sys.stdin.read()), HEADING_TEXT)
        if text:
            print(text)
        return 0
    if not args.check:
        print(start_text(root, "", args.helper))
        return 0
    today = args.today or datetime.date.today()
    memory = writer()
    import guard
    # The values the project's environment and .env files hold, gathered once, and only when there is a store.
    known = guard.known_values(root) if (root / ".project-memory").is_dir() else frozenset()
    cleaned = memory.sweep(root, today, known=known)
    held = [one.file for one in cleaned if one.problem]
    changes = changes_text(check_all(root, today, known=known, skip=held), cleaned=cleaned)
    text = start_text(root, changes, args.helper, held=held)
    # A last net: the guard is loaded here anyway, and nothing it would find may reach Claude.
    print(guard.clean(text, known=known)[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
