#!/usr/bin/env python3
"""check_rules.py [project folder] [--dry-run] [--today YYYY-MM-DD]

Checks every rule kept in .project-memory/rules/ against the project, with plain code only:

  - a rule that ends on a day:              has the day come?
  - a rule that ends when a branch merges:  is a merge on record since the rule was made?
  - every rule:                             do the paths in its scope still exist?

What is conclusive is applied at once. A rule whose ending is met is retired: its status
changes, the day and the reason are written into it, and it moves to .project-memory/retired/.
A rule whose ending cannot be checked, or whose scope names a path that is gone, is marked
needs-review with the reason; it still applies. Rules that end on a person's word or on a
judgment about the code are left as they are and listed for whoever reads the report.

Before the checks, the store is swept (memory.sweep, from the plugin's scripts folder): a value
that looks like a secret is replaced by "(secret removed)" wherever it is under .project-memory/,
and a rule that held one is marked needs-review. Every change to a record goes through memory.py,
which refuses a text that holds a secret; a refused change is reported under Problems and the
record is left as it was.

Then it prints what it did and what is left. --dry-run prints the same and changes nothing; its
report shows the records as they would be after cleaning.

It works the same whoever calls it: a skill, a hook or a person. It needs git and Python 3.7
or newer, with no extra packages. It reads the records, git's own data and the project's .env
files (for the values that must not be kept), never the contents of other project files. It
changes only files under .project-memory/ and makes no network call. It exits 0 when it ran,
also when rules changed, and 1 when it was called wrongly (never 2, which a hook reads as "block").
"""
import argparse
import collections
import datetime
import glob
import os
import pathlib
import re
import subprocess
import sys
import time

MET, NOT_MET, CANT_TELL = "met", "not met", "can't tell"

# The plugin's scripts folder, where memory.py and guard.py are. They are imported only by the
# functions that use them: the plugin's hook imports this file on every tool call.
SCRIPTS = pathlib.Path(__file__).resolve().parent.parent.parent / "scripts"


def writer():
    """memory.py, the only code that changes .project-memory/."""
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    import memory
    return memory


# What the check did with one rule. group: retired, flagged, waiting, judge, problems or fine, or
# unchecked when check_all ran out of time before it (only when its caller gave it a deadline).
# why: the proof or the doubt as one text ("" for waiting, judge, fine and unchecked). lines: the report lines.
# place: where the record is now, relative to the project, when the rule was retired and moved; else "".
Outcome = collections.namedtuple("Outcome", "group id instruction why lines place")
Outcome.__new__.__defaults__ = ("",)


# --- Reading a record -------------------------------------------------------------------------
# The records are YAML, but PyYAML is not part of Python, so this reads the few things the
# checks need, line by line. It never rewrites a record from what it understood: a change
# replaces the status line and adds lines next to it, and every other line stays as written.

KEY = re.compile(r"^([A-Za-z_][\w-]*):(?:\s+(.*))?$")
QUOTED = re.compile(r"""^(["'])(.*)\1\s*(?:#.*)?$""")


def scalar(text):
    """The value after 'key:' as plain text: quotes and a trailing comment removed."""
    text = text.strip()
    quoted = QUOTED.match(text)
    if quoted:
        inner = quoted.group(2)
        if quoted.group(1) == '"':
            return inner.replace('\\"', '"').replace("\\\\", "\\")
        return inner.replace("''", "'")
    return re.split(r"\s+#", text, 1)[0].strip()


def entries(text):
    """The entries of a list written on one line ([a, b]). A single value is a list of one."""
    text = text.strip()
    if text.startswith("["):
        inner = text[1:text.rindex("]")] if "]" in text else text[1:]
        parts = re.findall(r"""\s*("[^"]*"|'[^']*'|[^,]+)\s*(?:,|$)""", inner)
        return [scalar(part) for part in parts if scalar(part)]
    value = scalar(text)
    return [value] if value else []


class Record:
    def __init__(self, path):
        self.path = path
        with open(path, encoding="utf-8", errors="replace", newline="") as handle:
            self.lines = handle.read().splitlines(keepends=True)
        self.fields, self.scope, self.expiration, self.related = {}, [], {}, []
        # What code can check of the rule: whether no file in its scope may be changed, and the
        # shell commands that may not be run. Whether it blocks is the top-level blocking line.
        self.forbids = {"edits": False, "commands": []}
        self.status_at = None
        block = inner = None  # the top-level key, and the key under expiration or forbids, whose lines we are in
        for number, raw in enumerate(self.lines):
            line = raw.rstrip("\r\n")
            text = line.strip()
            if not text or text.startswith("#"):
                continue
            if text == "-" or text.startswith("- "):
                if block == "scope":
                    self.scope.append(scalar(text[1:]))
                elif block == "expiration" and inner == "related_paths":
                    self.related.append(scalar(text[1:]))
                elif block == "forbids" and inner == "commands" and scalar(text[1:]):
                    self.forbids["commands"].append(scalar(text[1:]))
                continue
            found = KEY.match(text)
            if not found:
                continue
            key, value = found.group(1), found.group(2) or ""
            if line[0] not in " \t":
                block, inner = key, None
                if key == "scope":
                    self.scope = entries(value)
                else:
                    self.fields[key] = scalar(value)
                    if key == "status" and self.status_at is None:
                        self.status_at = number
            elif block == "expiration":
                inner = key
                if key == "related_paths":
                    self.related = entries(value)
                else:
                    self.expiration[key] = scalar(value)
            elif block == "forbids":
                inner = key
                if key == "edits":
                    self.forbids["edits"] = scalar(value).casefold() == "true"
                elif key == "commands":
                    self.forbids["commands"] = entries(value)

    @property
    def id(self):
        return self.fields.get("id") or self.path.stem

    @property
    def status(self):
        return self.fields.get("status", "")


# --- Asking git -------------------------------------------------------------------------------

class Git:
    def __init__(self, folder):
        self.folder = str(folder)
        self._inside = None

    @property
    def inside(self):
        """Whether the folder is in a git repository; asked only when a rule needs git."""
        if self._inside is None:
            self._inside = self.out("rev-parse", "--is-inside-work-tree") == "true"
        return self._inside

    def run(self, *args):
        try:
            done = subprocess.run(
                ["git", "-C", self.folder] + list(args), capture_output=True, encoding="utf-8", errors="replace",
                timeout=30, env=dict(os.environ, GIT_OPTIONAL_LOCKS="0", LC_ALL="C"))
        except (OSError, subprocess.SubprocessError):
            return 1, ""
        return done.returncode, done.stdout

    def out(self, *args):
        code, text = self.run(*args)
        return text.strip() if code == 0 else ""

    def resolves(self, ref):
        return self.run("rev-parse", "--verify", "--quiet", ref + "^{commit}")[0] == 0

    def contains(self, older, newer):
        """True when the commit 'older' is part of the history of 'newer'."""
        return self.run("merge-base", "--is-ancestor", older, newer)[0] == 0


# --- The checks -------------------------------------------------------------------------------

def check_date(expiration, today):
    text = expiration.get("date", "")
    try:
        day = datetime.date.fromisoformat(text)
    except ValueError:
        return CANT_TELL, "Its end date cannot be read (%s)." % (text or "none given")
    if today >= day:
        return MET, "The date %s was reached." % day.isoformat()
    return NOT_MET, ""


def merge_on_record(git, target_ref, target, tip, short, remotes, since):
    """Proof that the branch was merged into the target, as a short text, or None.

    "The target already contains the branch" is deliberately not proof: that is also true of a
    branch that has no commits of its own yet. Proof is a merge that happened, found in one of
    three places: a commit on the target's own line that names the branch as merged, a merge
    commit there that brought the branch's tip in, or the target's reflog recording the merge.
    Anything older than the rule itself does not count.
    """
    name = re.escape(short)
    remote = "(?:(?:%s)/)?" % "|".join(re.escape(r) for r in remotes) if remotes else ""
    said_in_commit = re.compile(
        r"^Merge (?:remote-tracking )?branch '%s%s'(?: |$)"   # git itself, GitLab
        r"|^Merge pull request #\d+ from [^/\s]+/%s$"         # GitHub
        r"|^Merged in %s \(pull request #\d+\)"               # Bitbucket
        % (remote, name, name, name))
    said_in_reflog = re.compile(r"^(?:merge|pull(?:\s\S+)*?)\s%s%s: " % (remote, name))

    def recent(stamp):
        day = datetime.date.fromtimestamp(int(stamp))
        return day if day >= since else None

    looked_at = 0
    for row in git.out("log", "--first-parent", "-n", "2000", "--format=%H%x09%ct%x09%P%x09%s", target_ref).splitlines():
        commit, stamp, parents, subject = (row.split("\t", 3) + ["", "", ""])[:4]
        day = recent(stamp) if stamp.isdigit() else None
        if day is None:
            continue
        if said_in_commit.search(subject):
            return "commit %s, %s" % (commit[:7], day.isoformat())
        first, sides = parents.split()[:1], parents.split()[1:]
        if tip and sides and looked_at < 200:  # a merge commit: did the branch's tip come in through it?
            looked_at += 1
            if not git.contains(tip, first[0]) and any(git.contains(tip, side) for side in sides):
                return "merge commit %s, %s" % (commit[:7], day.isoformat())

    if target_ref.startswith("refs/heads/"):
        for row in git.out("reflog", "show", "--date=unix", "--format=%H%x09%gd%x09%gs", target_ref).splitlines():
            commit, selector, subject = (row.split("\t", 2) + ["", ""])[:3]
            stamp = re.search(r"@\{(\d+)\}$", selector)
            day = recent(stamp.group(1)) if stamp else None
            # The merge must still be part of the target: a merge undone by a reset stays in the reflog.
            if day and said_in_reflog.search(subject) and git.contains(commit, target_ref):
                return "recorded in the reflog of %s, %s" % (target, day.isoformat())
    return None


def check_branch(git, expiration, made):
    branch, target = expiration.get("branch", ""), expiration.get("target", "")
    if not branch or not target:
        return CANT_TELL, "Its ending names no branch or no target."
    if not git.inside:
        return CANT_TELL, "This folder is not a git repository, so the merge of %s cannot be checked." % branch
    try:
        since = datetime.date.fromisoformat(made)
    except ValueError:
        return CANT_TELL, ("The day this rule was made cannot be read (%s), so a merge of %s cannot be told "
                           "from an older one." % (made or "none given", branch))
    # The merge may be known here only as fetched (origin/main), with the local branch still behind.
    targets = [ref for ref in ("refs/heads/" + target, "refs/remotes/origin/" + target) if git.resolves(ref)]
    if not targets:
        return CANT_TELL, "The target branch %s cannot be found." % target

    # The record may name the branch the way git lists a remote one (origin/feature/x).
    remotes, short = git.out("remote").split(), branch
    if "/" in short and short.split("/", 1)[0] in remotes:
        short = short.split("/", 1)[1]
    places = ["refs/heads/" + branch, "refs/remotes/" + branch, "refs/heads/" + short]
    places += ["refs/remotes/%s/%s" % (remote, short) for remote in remotes]
    tip = next((ref for ref in places if git.resolves(ref)), None)

    for target_ref in targets:
        proof = merge_on_record(git, target_ref, target, tip, short, remotes, since)
        if proof:
            return MET, "%s was merged into %s (%s)." % (branch, target, proof)
    if tip is None:
        return CANT_TELL, "The branch %s cannot be found, and %s shows no merge of it." % (branch, target)
    if any(git.contains(tip, target_ref) for target_ref in targets):
        return NOT_MET, ""  # nothing of its own to merge yet, or a merge that left no record here
    if "[gone]" in git.out("for-each-ref", "--format=%(upstream:track)", "refs/heads/" + short):
        return CANT_TELL, "The remote branch of %s was deleted, but its commits are not in %s." % (branch, target)
    return NOT_MET, ""


def missing_paths(root, paths):
    """The paths that are gone from the working folder. A pattern (src/**) is gone when nothing matches.

    A pattern is looked for only until its first match: a ** can mean a walk of the whole project."""
    missing = []
    for path in paths:
        if any(mark in path for mark in "*?["):
            there = next(glob.iglob(os.path.join(glob.escape(str(root)), path), recursive=True), None) is not None
        else:
            there = os.path.lexists(os.path.join(str(root), path))
        if not there:
            missing.append(path)
    return missing


# --- Changing a record ------------------------------------------------------------------------

def yaml_text(text):
    """text as a YAML value on one line: as it is when that is safe, in double quotes otherwise."""
    safe = (re.match(r"^[A-Za-z0-9][^\n\"'\\]*$", text) and ": " not in text and " #" not in text
            and not text.endswith(":"))
    return text if safe else '"%s"' % text.replace("\\", "\\\\").replace('"', '\\"')


def write(path, text, known=None):
    """Writes text to path through memory.save; raises memory.Refused when it holds a secret.

    known: the values guard.known_values gave, when the caller has them already; None makes the
    writer gather them, which walks the project's .env files again."""
    writer().save(path, text, known)


def with_status(record, new_lines, dropped):
    """The record's text with its status line replaced by new_lines, and the dropped keys removed."""
    ending = "\r\n" if record.lines[record.status_at].endswith("\r\n") else "\n"
    result = []
    for number, line in enumerate(record.lines):
        if number == record.status_at:
            result += [new + ending for new in new_lines]
        elif not line.startswith(dropped):
            result.append(line)
    return "".join(result)


def free_place(folder, name, today):
    """Where a retired record goes: never over a record that was retired earlier under the same name."""
    place, stem, number = folder / name, pathlib.Path(name).stem, 1
    while place.exists():
        suffix = "-%s" % today.isoformat() if number == 1 else "-%s-%d" % (today.isoformat(), number)
        place, number = folder / (stem + suffix + ".yaml"), number + 1
    return place


def retire(record, retired_folder, today, why, known=None):
    text = with_status(
        record, ["status: retired", "retired: %s" % today.isoformat(), "retired_reason: %s" % yaml_text(why)],
        ("review_reason:", "retired:", "retired_reason:"))
    place = free_place(retired_folder, record.path.name, today)
    write(place, text, known)
    memory = writer()
    try:
        memory.remove(record.path)
    except memory.Refused:
        try:  # a refused change changes nothing: the new copy goes again, best effort
            memory.remove(place)
        except memory.Refused:
            pass
        raise
    return place


def flag(record, why, known=None):
    write(record.path, with_status(
        record, ["status: needs-review", "review_reason: %s" % yaml_text(why)], ("review_reason:",)), known)


# --- One rule, then all of them ---------------------------------------------------------------

def check_rule(path, root, git, today, dry_run, known=None):
    """Checks one record, applies what is conclusive, and returns what it did as an Outcome.

    known is handed to every write (see write)."""
    record = Record(path)
    shown = path.relative_to(root).as_posix()
    lines = ["- %s (%s)" % (record.id, shown)]
    instruction = record.fields.get("instruction", "")
    if instruction:
        lines.append("  rule: %s" % instruction)

    def outcome(group, why, more, place=""):
        return Outcome(group, record.id, instruction, why, lines + more, place)

    def problem(why):
        return outcome("problems", why, ["  why: %s" % why])

    if record.status_at is None:
        return problem("It has no status line, so it was left as it is.")
    retired_folder = root / ".project-memory" / "retired"

    # Every change goes through memory.py. When it refuses (the text holds a secret, or the file
    # cannot be written), it has changed nothing: the record stays as it was and is a problem.
    now_in = ""  # where the record went, once it was retired and moved
    if record.status == "retired":
        if not dry_run:
            memory = writer()
            place = free_place(retired_folder, path.name, today)
            try:
                memory.move(path, place)
            except memory.Refused as refused:
                return problem(str(refused))
            now_in = place.relative_to(root).as_posix()
            lines.append("  now in: %s" % now_in)
        why = "It was already marked retired, and only moved out of rules/."
        return outcome("retired", why, ["  why: %s" % why], now_in)

    kind = record.expiration.get("type", "")
    if kind == "date":
        verdict, detail = check_date(record.expiration, today)
    elif kind == "branch_merged":
        verdict, detail = check_branch(git, record.expiration, record.fields.get("created", ""))
    elif kind in ("none", "semantic", "human"):
        verdict, detail = NOT_MET, ""
    else:
        verdict, detail = CANT_TELL, "Its ending is of a kind this check does not know (%s)." % (kind or "none given")

    if verdict == MET:
        if not dry_run:
            memory = writer()
            try:
                place = retire(record, retired_folder, today, detail, known)
            except memory.Refused as refused:
                return problem(str(refused))
            now_in = place.relative_to(root).as_posix()
            lines.append("  now in: %s" % now_in)
        return outcome("retired", detail, ["  why: %s" % detail], now_in)

    doubts = [detail] if verdict == CANT_TELL else []
    gone = missing_paths(root, record.scope)
    if gone:
        doubts.append("Scope %s %s no longer %s." % (
            "path" if len(gone) == 1 else "paths", ", ".join(gone), "exists" if len(gone) == 1 else "exist"))

    # What Claude or a person needs in order to judge the rules plain code cannot settle.
    facts = []
    if kind in ("semantic", "human"):
        facts.append("  ends when [%s]: %s" % (kind, record.expiration.get("condition", "(no condition written)")))
    if record.related:
        absent = missing_paths(root, record.related)
        facts.append("  related paths: %s" % ", ".join(
            "%s (%s)" % (p, "missing" if p in absent else "exists") for p in record.related))

    if record.status == "needs-review":
        lines.append("  stored reason: %s" % record.fields.get("review_reason", "(none written)"))
        lines.append("  now: %s" % (" ".join(doubts) or "The plain checks find nothing wrong."))
        return outcome("waiting", "", facts)
    if doubts:
        if not dry_run:
            memory = writer()
            try:
                flag(record, " ".join(doubts), known)
            except memory.Refused as refused:
                return problem(str(refused))
        return outcome("flagged", " ".join(doubts), ["  why: %s" % " ".join(doubts)] + facts)
    if facts:
        return outcome("judge", "", facts)
    return Outcome("fine", record.id, instruction, "", [record.id])


def unchecked(path, root):
    """The Outcome of a rule that was not reached in time: the record is left exactly as it is."""
    try:
        record = Record(path)
        rule_id, instruction = record.id, record.fields.get("instruction", "")
    except Exception:  # a record that cannot be read is still only named
        rule_id, instruction = path.stem, ""
    return Outcome("unchecked", rule_id, instruction, "", ["- %s (%s)" % (rule_id, path.relative_to(root).as_posix())])


SKIPPED_WHY = "It could not be checked for secrets, so it was left as it is."


def check_all(root, today, dry_run=False, deadline=None, known=None, skip=()):
    """Checks every rule kept under root, in file-name order, and returns an Outcome for each.

    Gives [] when there is no rules/ folder or it is empty. One record that cannot be read or
    changed becomes a "problems" outcome and does not stop the others. deadline, a time.monotonic()
    value, is looked at before each rule: from then on each rule is left as it is and comes back
    as "unchecked". Without one (the command line), every rule is checked however long it takes.
    known, the values guard.known_values gave, is handed to every write so that none walks the
    .env files again; None lets each write gather them itself.
    skip: files, relative to root (as memory.Cleaned gives them), that the sweep could not check.
    Such a record is not opened, not changed and not moved; it comes back as a "problems" outcome
    with an empty instruction and SKIPPED_WHY.
    """
    rules = root / ".project-memory" / "rules"
    paths = sorted(rules.glob("*.yaml")) if rules.is_dir() else []
    git = Git(root) if paths else None
    outcomes = []
    skip = set(skip)
    for path in paths:
        shown = path.relative_to(root).as_posix()
        if shown in skip:
            outcomes.append(Outcome("problems", path.stem, "", SKIPPED_WHY, [
                "- %s (%s)" % (path.stem, shown), "  why: %s" % SKIPPED_WHY]))
            continue
        if deadline is not None and time.monotonic() >= deadline:
            outcomes.append(unchecked(path, root))
            continue
        try:
            outcomes.append(check_rule(path, root, git, today, dry_run, known))
        except Exception as problem:  # one record that cannot be read or changed must not stop the others
            why = "%s: %s" % (type(problem).__name__, problem)
            outcomes.append(Outcome("problems", path.stem, "", why, [
                "- %s (%s)" % (path.stem, path.relative_to(root).as_posix()), "  why: %s" % why]))
    return outcomes


def cleaned_lines(cleaned):
    """The report lines for what memory.sweep cleaned or could not check: one per file."""
    lines = []
    for one in cleaned:
        if one.problem:
            lines.append("- %s could not be checked and is not shown: %s" % (one.file, one.problem))
        elif one.file.startswith(".project-memory/rules/") and one.file.endswith(".yaml"):
            lines.append("- %s: a value that looked like a secret was removed. "
                         "The rule is marked needs-review and still applies." % one.file)
        else:  # a retired record or another file: no rule was marked
            lines.append("- %s: a value that looked like a secret was removed." % one.file)
    return lines


def find_project(start):
    """The nearest folder upward that has .project-memory/, else the folder it was started in."""
    start = pathlib.Path(start)
    start = start.resolve() if start.is_dir() else pathlib.Path.cwd()
    for folder in [start] + list(start.parents):
        if (folder / ".project-memory").is_dir():
            return folder
    return start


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
    parser = Arguments(prog="check_rules.py", description="Checks the rules kept in .project-memory/rules/ "
                       "and applies what plain code can settle. See the top of this file.")
    parser.add_argument("folder", nargs="?", default="", help="a folder in the project (default: the current one)")
    parser.add_argument("--dry-run", action="store_true", help="report only, change nothing")
    parser.add_argument("--today", type=a_day, default=None, help="check as if it were this day (YYYY-MM-DD)")
    args = parser.parse_args()

    today = args.today or datetime.date.today()
    root = find_project(args.folder)
    memory = writer()
    import guard
    # The values the project's environment and .env files hold, gathered once, and only when there is a store.
    known = guard.known_values(root) if (root / ".project-memory").is_dir() else frozenset()
    cleaned = memory.sweep(root, today, known=known, dry_run=args.dry_run)
    outcomes = check_all(root, today, args.dry_run, known=known, skip=[one.file for one in cleaned if one.problem])
    report = ["Project folder: %s" % root, "Today: %s" % today.isoformat()]
    report += report_lines(outcomes, cleaned, args.dry_run)
    # Every line passes through the guard: in a dry run the records were not cleaned on disk, and
    # a file the sweep could not clean may still be read by the checks.
    print(guard.clean("\n".join(report), known=known)[0])
    return 0


def report_lines(outcomes, cleaned, dry_run):
    """The lines of the report under the project folder and the day."""
    report = []
    if outcomes:
        report.append("Rules checked: %d" % len(outcomes))
    else:
        report.append("No rules kept in this project.")
    if dry_run and (outcomes or cleaned):
        report.append("Dry run: nothing was changed.")
    unchecked = [one for one in cleaned if one.problem]  # not cleaned: listed under Problems
    cleaned = [one for one in cleaned if not one.problem]
    if cleaned:
        report.append("\n%s (%d):" % ("Would clean" if dry_run else "Cleaned", len(cleaned)))
        report += cleaned_lines(cleaned)
    if not outcomes:
        if unchecked:
            report.append("\nProblems (%d):" % len(unchecked))
            report += cleaned_lines(unchecked)
        return report

    groups = {name: [] for name in ("retired", "flagged", "waiting", "judge", "problems", "fine")}
    for outcome in outcomes:
        groups[outcome.group].append(outcome.lines)

    headings = [
        ("retired", "Would retire" if dry_run else "Retired"),
        ("flagged", "Would move to needs-review" if dry_run else "Moved to needs-review"),
        ("waiting", "Already in needs-review"),
        ("judge", "For Claude to judge"),
        ("problems", "Problems"),
    ]
    groups["problems"] = [[line] for line in cleaned_lines(unchecked)] + groups["problems"]
    for group, heading in headings:
        if groups[group]:
            report.append("\n%s (%d):" % (heading, len(groups[group])))
            for lines in groups[group]:
                report += lines
    if groups["fine"]:
        report.append("\nNo change (%d): %s" % (len(groups["fine"]), ", ".join(lines[0] for lines in groups["fine"])))
    return report


if __name__ == "__main__":
    sys.exit(main())
