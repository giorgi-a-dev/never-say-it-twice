#!/usr/bin/env python3
"""hook.py <event>, with the hook's JSON on standard input. run.sh calls it; hooks.json says when.

The part of the plugin that Claude Code calls. It turns a hook's input into what the loader
(scripts/recall.py) and the check (skills/recheck/check_rules.py) need, and their answers into
hook output:

  - session-start  sweeps the store (memory.sweep: a secret value is cleaned out of each file),
                   checks the rules, then prints the start text, with what was cleaned (on a
                   resume: only what the sweep cleaned and the check changed). A file that could
                   not be checked is neither shown nor opened by the check, and the text goes
                   through guard.clean before it is printed. On a new start, a clear or a
                   compact it forgets what was handed over, so each rule is handed over again.
                   For each rule the check retired it leaves a marker (note_retired): the person
                   is shown the retirement at their next message, not by Claude. Only when no
                   marker can be made is Claude asked to tell them.
  - prompt         hands over the path rules for the paths the person's message names; when
                   the message names .project-memory, it cleans the store first. When a rule has
                   a form code can check, it notes which paths under that rule's scope and which
                   of its forbidden commands the message names (note_named), and nothing else.
                   When retirements are waiting (pending_notice), it shows them to the person as
                   the answer's systemMessage, once, and what it hands over goes beside that.
  - tool           acts on what gate.py says the call does to project memory (see below), then
                   hands over the path rules for the place the call is aimed at. A rule it retires
                   instead of refusing is shown to the person at once, as the answer's
                   systemMessage; from a helper agent's call a marker is left for the next message.
  - helper-start   sweeps the store, then gives a helper agent the start text.
  - stop           at the end of each turn, sweeps the store; when it cleaned a file, asks Claude
                   to go on once and tell the person (not when Claude already goes on because of
                   a Stop hook). Without a store it returns at once and loads nothing.
  - failed         after a shell command of the main session that failed, reminds Claude that a
                   lesson about the project may follow and is kept with the remember skill: once
                   per turn, and not for a command that concerns project memory. What was reminded
                   is kept as an empty file named by the turn's id, next to the handed-over list;
                   the command and its error are written nowhere.
  - ran            after a shell command that exited 0: the same reminder when the command printed
                   a non-zero exit code of its own (`sh test.sh; echo "exit: $?"`), which hides
                   the failure from the event above. Otherwise nothing, and nothing is loaded.

A path rule is handed over once per session and agent. What was handed over is kept as empty
files named by the rule's file name in the state folder ($CLAUDE_PLUGIN_DATA/delivered, or a
folder of the user's own in the system temp folder); nothing else is written there, and the
prompt is never written anywhere. Each rule's file goes through memory.checked first: a rule
that held a secret value is cleaned on disk and handed over cleaned, and one that could not be
checked is held back and named.

For every other call it only adds context; for project memory and the instruction files
(CLAUDE.md, CLAUDE.local.md, .claude/rules/) the tool event also decides:

  - a change of the store other than through the writer is refused;
  - the writer's own call is checked by all four detectors of guard.py, and approved (so it
    runs without asking) when nothing is found and it names no project folder or this session's
    own; clean but aimed at another folder, it gets no answer, and Claude Code's rules decide;
  - a read of the store cleans the store first; a file that could not be checked is not read
    (the refusal names it), and neither is a store the call could reach that the hook cannot
    tell from its text;
  - a change of an instruction file is refused when it adds a secret value;
  - in a turn where the writer was approved to keep a lesson of Claude's own (author: Claude) that
    is new or says something new (by replace; by keep, when rules/<name>.yaml does not exist or its
    instruction differs by the writer's own comparison, or cannot be read), a change of an
    instruction file that holds no secret, and the retiring of a record of this project that is a
    person's (another author, or none), are asked: they wait for the person's yes. A keep that
    leaves a lesson's instruction as it was (a repaired scope, a status mark) does not mark the
    turn. The turn is told by its id (prompt_id); without one, nothing is asked. The
    lesson's turn is kept as an empty file named by the turn's id, in the session's lesson folder
    next to the reminded one; what goes wrong in this leaves the usual answer.

A rule that code can check (a forbids block in its record, see scripts/enforce.py) and that blocks
(a blocking line that is not off) refuses the call its form matches: a change inside its scope by a
file tool or a plainly writing shell command, or a shell command that starts with one of its
forbidden commands. The refusal names the rule, why, who, what matched and how it ends. Before it
refuses, the plain check is asked whether the rule's day was reached or its branch merged; then the
rule is retired instead and the call goes on. A lesson of Claude's own never blocks.

Apart from that, a call is held once when a rule that applies has not reached this agent yet: a
write into a rule's scope (form or no form), or a call that matches the form of a rule that does not
block. Claude gets the rule as the reason and may make the call again; a held call counts for
nothing. A rule has reached the agent when it is in the start text (project-wide, or in doubt for a
missing place), or when its handed-over marker is at least WINDOW seconds old; reading a task rule's
record makes its marker.

A rule with a form and no blocking line becomes blocking after one attempt: a call its form matches,
made after the rule reached the agent, and not named by the person. Named means that the person's
current message or the one before it names the path that would change (the file, or a folder above
it inside the rule's scope) or writes out the forbidden command: code cannot rule out that they
asked for it, so it is not counted. The attempt itself goes on; the hook calls memory.block, and
Claude is told with the call's result. A rule a person set back to a reminder (blocking: off) and
a lesson are never made blocking this way. Whatever goes wrong in all this, the call goes on as it
would without it.

An exception is asked for by Claude through the writer's except verb and decided here (grant): it is
granted only for a forbidden command, or a path under the rule's scope, that the person's current
message or the one before names. It is noted in the session's state folder, a path for the session
(a compaction keeps it, a clear does not) and a command for the turn, and a call it covers is
neither refused nor counted. The record is not touched. After a rule refused a call, the writer's
calls that change that rule's record (keep, replace, retire, unblock, activate, review) are refused
for the rest of that turn: lifting a block takes a new message from the person. except is not held
up by that. Without a turn id nothing is held up.

guard.py and memory.py are loaded only for those calls, for a rule about to be handed over, for the
sweeps of session start, helper-start and stop (when the store holds a file), and when the person's
message names the store.
Whatever goes wrong, it exits 0: a tool call that concerns memory or an instruction file (by the
gate's verdict; by its raw text only when gate.py cannot be reached) is then refused as "could not
be checked", and any other call gets nothing. At session start it then
prints one line saying the project memory could not be loaded, and otherwise nothing more; when
it is the sweep that cannot run, session start and helper-start say so and load no rule. A stop
that goes wrong prints nothing: it must never hold the person's session.
"""
import datetime
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import time

STARTED = time.monotonic()
STALE_DAYS = 7
CHECK_SECONDS = 12  # the check's share of session start; hooks.json gives the hook 30 seconds in all
GUARD_SECONDS = 6  # the guard's share of a tool call or a stop; hooks.json gives each 10 seconds

REFUSE_DIRECT = "Project memory is changed only through the remember and recheck skills. Nothing was written."
REFUSE_SHELL = ("Project memory is changed only through the remember and recheck skills, so this command was not "
                "run. To read a record, use the Read tool; to commit project memory, use plain git add and git "
                "commit commands.")
REFUSE_FOUND = "Not done: %s. %s"  # % (what was found, memory.INSTEAD: the writer's own advice)
REFUSE_UNCHECKED = "Not done: this change to project memory or to an instruction file could not be checked."
REFUSE_READ = ("Not done: this read of project memory could not be checked first. To read a record, use the Read "
               "tool with its path.")
# A read refused for a file of the store the sweep could not check: % (its path, why).
# Claude's own rm or mv on the store is refused, so it can only pass the advice on to the person.
REFUSE_PROBLEM = ("Not done: %s in project memory could not be checked for secrets (%s). Ask the person to remove "
                  "it or move it out of .project-memory, then try again.")
REFUSE_PROBLEMS = ("Not done: %s and %d more %s in project memory could not be checked for secrets (%s). Ask the "
                   "person to remove them or move them out of .project-memory, then try again.")
ALLOW_WRITER = "The project memory writer, checked."
# In a turn where a lesson of Claude's own (author: Claude) was kept, what a person wrote waits for their yes.
LESSON_ASK_FILE = ("Project memory: a lesson of Claude's own was kept in this turn. It does not change what a person "
                   "wrote in an instruction file without their yes. Say what you found and ask.")
LESSON_ASK_RECORD = ("Project memory: a lesson of Claude's own was kept in this turn. It does not end a rule a person "
                     "stated without their yes. Say what you found and ask.")
HELD_BACK = "Held back, could not be checked: %s"
FAILED_SWEEP = "Project memory could not be checked for secrets, so no rule was loaded. Say so to the person."
STOP_REASON = ("Project memory: a value that looked like a secret was removed from %s. Tell the person in one "
               "line, and that a value already committed stays in git history.")  # % the files, comma-separated

# What Claude is told after a failed shell command, once per turn. The remember skill has the rest:
# what makes a lesson worth keeping, and how its record is written.
REMINDER = ("Project memory: a command failed. Carry on with the task. If you find out why, and have seen what "
            "works instead, and the cause is how this project works (the right command, a step that has to come "
            "first, a setting it needs), keep that with the remember skill before you finish this turn. Keep "
            "nothing for a bug in the code you are working on, a typo, a search that found nothing, or an outage "
            "that will pass. This note comes once per turn and holds for every later failure in it.")

# A call that the form of a blocking rule matches: % (the rules' lines, what matched, what the person
# would name to allow it once).
BLOCKED = ("Blocked by a project rule, so this call was not run.\n%s\nWhat matched: %s.\n"
           "Do the task in a way the rule allows, or tell the person it is blocked and why. Do not reach it with "
           "another tool or command. Only the person lifts this. If their own message already says to go against "
           "the rule for exactly this, ask for the exception with the remember skill before you try again. "
           "Otherwise tell them: in a message of their own they can allow it once by naming %s, say a reminder is "
           "enough, correct what the rule catches, or end the rule.")
UNSHOWN = "- The rule %s (it could not be checked for secrets, so it is not shown)."
# A write, or a call a rule's form matches, made before the rule reached Claude: % the rules' lines.
# This is about delivery, not about a rule being broken: the call is withheld once and nothing is counted.
HELD = ("Not run yet: project rules apply here that you had not been given.\n%s\n"
        "Look at the call again with them in mind. If it fits them, make it again: it is not held a second time.")
# A call that matched the form of a rule Claude had been given, that does not block yet, and that the
# person's last two messages did not name: % (the rule's lines, what was not named, the closing).
WENT_AGAINST = ("Project memory: this call went against a project rule you had been given.\n%s\n"
                "The person's message did not name %s. %s If the person did not ask for it, undo it.%s")
NOW_BLOCKED = ("It was let through this once; from now on a call like it is refused, in this session and later ones.",
               ' Tell them in one line: "Now blocked: <instruction> (<what went against it>)."')
NOT_BLOCKED = ("It was let through, and the rule's record could not be changed, so it stays a reminder.",
               " Tell them in one line what happened.")
# An exception asked for through the writer (the verb except) that the person's messages do not
# cover, or that the rule has nothing to do with; and a change to a rule's record in the turn in
# which that rule refused a call. The writer's verbs that change a record, other than block.
REFUSE_EXCEPT = ("Not done: the person's message does not name %s. An exception covers only what they name "
                 "themselves. Tell them it is blocked and ask.")
REFUSE_OUTSIDE = "Not done: the rule %s does not forbid %s, so there is nothing to except."
REFUSE_ELSEWHERE = "Not done: an exception is granted only in this session's own project."
# A path of the person's message that is noted (note_named): a plain path, with file:line taken off.
PLAIN_NAME = re.compile(r"[A-Za-z0-9_./@+-]+")
LINE_NUMBER = re.compile(r"(?::\d+){1,2}\Z")
REFUSE_SAME_TURN = ("Not done: this rule refused a call in this turn. It is changed only after a new message from "
                    "the person. Tell them what was blocked and ask.")
CHANGING = ("keep", "replace", "retire", "unblock", "activate", "review")
WINDOW = 1.5  # seconds: a marker younger than this was made in the step the call was sent in
WRITE_TOOLS = ("Edit", "Write", "NotebookEdit", "MultiEdit")

# What the raw input is looked for when even gate.py cannot be loaded, in lower case.
MEMORY_MARKS = (".project-memory", "claude.md", "claude.local.md", ".claude/rules", "memory.sh")


def read_input(raw):
    """The hook's JSON, from the raw bytes, as a dict; {} when it is missing or not a JSON object."""
    try:
        data = json.loads(raw.decode("utf-8", "replace"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def text_of(data, key):
    value = data.get(key)
    return value if isinstance(value, str) else ""


# --- The delivered list -----------------------------------------------------------------------

def safe(name):
    """A name that stays one file name inside its folder: no / and no other odd characters."""
    name = re.sub(r"[^\w.-]", "_", name)
    return "_" + name if name.strip(".") == "" else name  # "", "." and ".." would leave the folder


def state_folder():
    """$CLAUDE_PLUGIN_DATA/delivered. Without it, a folder in the system temp folder named for this
    user, so another user of the machine can neither read it nor stand in its way."""
    data = os.environ.get("CLAUDE_PLUGIN_DATA")
    if data:
        return pathlib.Path(data) / "delivered"
    user = os.getuid() if hasattr(os, "getuid") else "user"
    return pathlib.Path(tempfile.gettempdir()) / ("never-say-it-twice-%s" % user) / "delivered"


def own(state):
    """Whether the state folder may be used. The fallback one in the temp folder may have been made
    first by another user of the machine, who could then read it or fill it in advance: it is used
    only when it belongs to this user."""
    if os.environ.get("CLAUDE_PLUGIN_DATA") or not hasattr(os, "getuid"):
        return True
    try:
        return state.parent.stat().st_uid == os.getuid()
    except OSError:
        return False


def newest_change(folder):
    """When the folder or a folder right inside it last changed."""
    times = [folder.stat().st_mtime] + [inner.stat().st_mtime for inner in folder.iterdir() if inner.is_dir()]
    return max(times)


def forget(state, session, keep=()):
    """Forgets what this session was handed, and the sessions not touched for STALE_DAYS days. The
    folders named in keep stay: after a compaction, the exceptions the person gave, what their last
    messages named, and which rule refused a call in which turn."""
    folder = state / safe(session)
    if keep and folder.is_dir():
        for inner in folder.iterdir():
            if inner.name not in keep:
                if inner.is_dir() and not inner.is_symlink():
                    shutil.rmtree(str(inner), ignore_errors=True)
                else:
                    try:
                        inner.unlink()
                    except OSError:
                        pass
    else:
        shutil.rmtree(str(folder), ignore_errors=True)
    if not state.is_dir():
        return
    oldest = time.time() - STALE_DAYS * 24 * 3600
    for folder in state.iterdir():
        try:
            if folder.is_dir() and newest_change(folder) < oldest:
                shutil.rmtree(str(folder), ignore_errors=True)
        except OSError:  # one folder that cannot be looked at must not stop the others
            pass


def not_yet_handed(rules, state, session, agent):
    """The rules this agent of this session has not been handed yet, each marked as handed now.

    A marker is made with O_EXCL, so of two hooks at once only one hands a rule over. When a marker
    cannot be made for another reason (the state folder cannot be written), the rule is handed over:
    twice is better than never. With no rules it touches nothing: this runs before every tool call."""
    if not rules:
        return []
    folder = state / safe(session) / safe(agent)
    try:
        state.parent.mkdir(mode=0o700, parents=True, exist_ok=True)  # only the user may look in
    except OSError:
        pass
    if not own(state):
        return list(rules)
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    fresh = []
    for rule in rules:
        try:
            # Named by the record's file, which is unique in its folder; two records may share an id.
            os.close(os.open(str(folder / safe(rule.stem)), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644))
        except FileExistsError:
            continue
        except OSError:
            pass
        fresh.append(rule)
    return fresh


def first_in_turn(state, session, turn, kind="reminded"):
    """Whether this turn of the session had no marker of this kind yet ("reminded": the reminder after
    a failed command; "lesson": a lesson of Claude's own was kept); it is marked now, by an empty
    file named after the turn in state/<session>/<kind>/, made with O_EXCL like the handed-over
    markers. When the marker cannot be made for another reason, the answer is yes: a reminder twice
    is better than never."""
    folder = state / safe(session) / kind
    try:
        state.parent.mkdir(mode=0o700, parents=True, exist_ok=True)  # only the user may look in
    except OSError:
        pass
    if not own(state):
        return True
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    try:
        os.close(os.open(str(folder / safe(turn)), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644))
    except FileExistsError:
        return False
    except OSError:
        pass
    return True


def marked(state, session, turn, kind):
    """Whether first_in_turn left this kind of marker for this turn of the session. Makes nothing; a
    state folder that is not the user's own holds no marker."""
    try:
        return own(state) and (state / safe(session) / kind / safe(turn)).is_file()
    except OSError:
        return False


# --- Where a tool call is aimed -----------------------------------------------------------------

def tool_paths(name, given, cwd, recall):
    """The paths a Read, Edit, Write, NotebookEdit, Glob or Grep call is aimed at, absolute."""
    def path(key):
        return given.get(key) if isinstance(given.get(key), str) else ""

    places = []
    if name in ("Read", "Edit", "Write"):
        places = [path("file_path")]
    elif name == "NotebookEdit":
        places = [path("notebook_path")]
    elif name == "Glob":  # without a path, a search runs in the working folder
        places = [os.path.join(path("path") or cwd, recall.fixed_start(path("pattern")))]
    elif name == "Grep":
        places = [path("path") or cwd]
        if path("glob"):
            places.append(os.path.join(path("path") or cwd, recall.fixed_start(path("glob"))))
    return [os.path.join(cwd, place) for place in places if place]


# --- A rule that code can check -----------------------------------------------------------------

def targets(name, given, cwd, root, recall):
    """(the paths the call would change, relative to the project folder; the command's text for a
    shell command; the paths it removes, moves away or restores whole, "." for the project folder
    itself). A file tool changes its file; a shell command what enforce.written_paths finds in it,
    taken from the folder it runs in. A word of git checkout counts as a path when it exists there."""
    if name in WRITE_TOOLS:
        path = given.get("notebook_path" if name == "NotebookEdit" else "file_path")
        return (recall.inside(root, [os.path.join(cwd, path)]) if isinstance(path, str) and path else set()), "", set()
    if name == "Bash" and isinstance(given.get("command"), str):
        import enforce
        command = given["command"]

        def exists(word):
            return os.path.lexists(os.path.join(cwd, word))

        written, whole = enforce.writes_of(command, exists)
        swept = set()
        for path in whole:
            if os.path.realpath(os.path.join(cwd, path)) == os.path.realpath(str(root)):
                swept.add(".")
            swept |= recall.inside(root, [path], cwd, resolve=False)
        return recall.inside(root, written, cwd, resolve=False), command, swept
    return set(), "", set()


def matches(rule, writes, command, root, cwd, recall, swept=()):
    """What of the call the rule's form matches: ("path", a written path inside its scope, or a folder
    above a scope entry that the command removes, moves away or restores whole), ("command", the
    forbids entry the command starts with), or None. A path is matched by its text, whether or not it
    exists, and so is a rule with a scope entry that is gone. A command of a rule with a scope
    matches only where the rule applies: the command names a path in the scope, or runs in a folder
    inside it."""
    if rule.forbids_edits:
        for relative in sorted(writes):
            if any(recall.holds(entry, relative) for entry in rule.scope):
                return ("path", relative)
        starts = [recall.fixed_start(recall.clean_entry(entry)) for entry in rule.scope]
        for relative in sorted(swept):
            above = relative.rstrip("/")
            if any(start and (above == "." or start.startswith(above + "/")) for start in starts):
                return ("path", relative)
    if rule.forbids_commands and command:
        import enforce
        entry = enforce.matched_command(command, rule.forbids_commands)
        if entry and rule.scope:
            near = recall.inside(root, recall.words(command), cwd, resolve=False) | recall.inside(root, [cwd])
            if not any(recall.holds(one, relative) for one in rule.scope for relative in near):
                entry = ""
        if entry:
            return ("command", entry)
    return None


def what(match):
    """A match in words, for the person and for the record's blocking reason."""
    return "a change to %s" % match[1] if match[0] == "path" else 'a command starting "%s"' % match[1]


def mark_given(state, session, agent, rule):
    """The rule counts as handed to this agent from now: its marker is made, or gets a new time.
    False when there is no marker afterwards (the state folder cannot be used): then nothing can
    tell later that the rule was given, and the caller must not hold a call for it."""
    not_yet_handed([rule], state, session, agent)
    try:
        os.utime(str(state / safe(session) / safe(agent) / safe(rule.stem)), None)
    except OSError:
        return False
    return own(state)


def given(state, session, agent, rule, now=None):
    """Whether the rule has reached this agent of this session, so that Claude could have seen it
    before the call in hand was sent. A project-wide rule and one in doubt for a missing place are in
    the start text. Any other counts once its handed-over marker is WINDOW seconds old: a younger
    marker was made in the step the call was sent in, by a read or a hold beside it."""
    if not rule.scope and not rule.applies_when:
        return True
    if rule.scope and rule.tier == "doubt":
        return True
    try:
        made = (state / safe(session) / safe(agent) / safe(rule.stem)).stat().st_mtime
    except OSError:
        return False
    return (time.time() if now is None else now) - made >= WINDOW


def read_record(name, given_input, cwd, root):
    """The stem of the rule record a Read call is aimed at, in this project's store; else ""."""
    path = given_input.get("file_path") if name == "Read" else None
    if not isinstance(path, str) or not path.endswith(".yaml"):
        return ""
    full = os.path.realpath(os.path.join(cwd, path))
    folder = os.path.realpath(os.path.join(str(root), ".project-memory", "rules"))
    return pathlib.PurePath(full).stem if os.path.dirname(full) == folder and os.path.isfile(full) else ""


def session_file(state, session, *parts):
    """A file in the session's state folder, its folder made (as for the markers); None when the state
    folder is not the user's own."""
    try:
        state.parent.mkdir(mode=0o700, parents=True, exist_ok=True)  # only the user may look in
    except OSError:
        pass
    if not own(state):
        return None
    path = state.joinpath(safe(session), *parts)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


RETIRED = "retired"  # in a session's state folder: the retirements the person is still to be shown


def note_retired(state, session, names):
    """Notes that the person is still to be shown these retirements: one empty file each in the
    session's state folder, named for the record's file in retired/. A name only, never the rule's
    text. A second note before the person's next message adds to the first. Gives whether every
    marker was made: a retirement whose marker could not be made is not shown by the hooks."""
    noted = True
    for name in names:
        try:
            path = session_file(state, session, RETIRED, safe(name))
            if path is None:
                noted = False
            else:
                path.touch()
        except OSError:
            noted = False
    return noted


def notice_for(names, root, cwd, recall):
    """The message that shows the person these records of retired/ as retired, one line each; ""
    for no names. Each record is checked for secrets first, as a rule handed to Claude is
    (memory.checked, with the .env files near only), and the whole message goes through the guard
    last. A record that is gone, cannot be checked or has no instruction is named by its file only,
    and so is every record when the guard cannot be loaded."""
    if not names:
        return ""
    try:
        import guard
        import memory
        from check_rules import Record
        known = guard.known_values(root, cwd, walk=False)
    except Exception:
        return recall.notice_text([recall.unshown_retired(name) for name in names])
    today = datetime.date.today()
    lines = []
    for name in names:
        line = recall.unshown_retired(name)
        try:
            path = pathlib.Path(root) / recall.RETIRED / name
            cleaned = memory.checked(path, today, known)
            if path.is_file() and not (cleaned is not None and cleaned.problem):
                fields = Record(path).fields
                if fields.get("instruction"):
                    line = recall.retired_line(fields["instruction"], fields.get("retired_reason") or "no reason written")
        except Exception:
            pass
        lines.append(line)
    return guard.clean(recall.notice_text(lines), known=known)[0]


def pending_notice(state, session, root, cwd, recall):
    """The message for the retirements noted for this session (note_retired), "" when there are
    none. The markers are removed first, so a retirement is shown at most once; one whose marker
    cannot be removed is not shown, since it would come back at every message."""
    folder = state / safe(session) / RETIRED
    if not own(state) or not folder.is_dir():
        return ""
    names = []
    for path in sorted(folder.iterdir()):
        try:
            path.unlink()
        except OSError:
            continue
        names.append(path.name)
    return notice_for(names, root, cwd, recall)


def with_message(printed, message):
    """What a hook prints (nothing, or a JSON answer) with the message for the person added to it as
    systemMessage: Claude Code shows that to the person and does not give it to Claude. Unchanged
    when there is no message."""
    if not message:
        return printed
    try:
        answer = json.loads(printed) if printed else {}
    except ValueError:
        return printed
    if not isinstance(answer, dict):
        return printed
    answer["systemMessage"] = message
    return json.dumps(answer)


def note_named(root, state, session, prompt, recall):
    """Notes what the person's message names that falls under a rule code can check: for each such
    rule, the paths inside its scope (a file, or a folder strictly inside; not a folder that is a
    scope entry itself or the fixed start of a pattern entry, which names the rule's whole reach;
    only a plainly written path, a file:line taken as the file) and the forbidden commands written out.
    One line each, "<the record's file name without .yaml><tab><the path or the command>", in
    state/<session>/named/now; the note of the message before moves to named/before. Nothing else of
    the message is written. With no such rule there is no note, and an earlier one is removed."""
    formed = [rule for rule in recall.load(root)[0] if rule.has_form]
    folder = state / safe(session) / "named"
    if not formed:
        shutil.rmtree(str(folder), ignore_errors=True)
        return
    now = session_file(state, session, "named", "now")
    if now is None:
        return
    import enforce
    paths = sorted(recall.inside(root, recall.words(prompt), resolve=False))
    lines = []
    for rule in formed:
        whole = {recall.clean_entry(entry) for entry in rule.scope
                 if entry.strip().endswith("/") or os.path.isdir(os.path.join(str(root), recall.clean_entry(entry)))}
        whole |= {recall.fixed_start(recall.clean_entry(entry)) for entry in rule.scope if recall.is_pattern(entry)}
        if rule.forbids_edits:
            for path in paths:
                path = LINE_NUMBER.sub("", path)  # "cart.js:42" names cart.js
                line = "%s\t%s" % (rule.stem, path)
                if (PLAIN_NAME.fullmatch(path) and path not in whole and line not in lines
                        and any(recall.holds(entry, path) for entry in rule.scope)):
                    lines.append(line)
        lines += ["%s\t%s" % (rule.stem, " ".join(entry.split()))
                  for entry in enforce.named_entries(prompt, rule.forbids_commands)]
    if now.is_file():
        os.replace(str(now), str(now.with_name("before")))
    now.write_text("".join(line + "\n" for line in lines), encoding="utf-8")


def named(state, session, rule):
    """What the person's current message and the one before name under this rule (see note_named)."""
    found = []
    for which in ("now", "before"):
        try:
            text = (state / safe(session) / "named" / which).read_text(encoding="utf-8") if own(state) else ""
        except OSError:
            continue
        for line in text.splitlines():
            stem, _, value = line.partition("\t")
            if stem == rule.stem and value:
                found.append(value)
    return found


def covers(names, match):
    """Whether one of the names covers a match (see matches): a path by a name equal to it or a
    folder above it, a command by a name equal to its entry."""
    kind, value = match
    if kind == "path":
        return any(value == name.rstrip("/") or value.startswith(name.rstrip("/") + "/") for name in names)
    return " ".join(value.split()) in [" ".join(name.split()) for name in names]


def grant(name, body, root, state, session, turn, recall):
    """For the writer's except call on the record <name>, with the call's standard input as body:
    "" when the exception is granted, and noted in state/<session>/excepted/<name>, or when the
    record has no form (the writer then says so itself); else the refusal.

    The target is the first line of body that says anything. It is granted when it is one of the
    rule's forbidden commands, or a path a scope entry of the rule holds, and the person's current
    message or the one before names it (see note_named and covers): Claude asks, and plain code
    checks that the person named it. A path is excepted for the session ("path<tab>the path"), a
    command for the turn ("command<tab>the turn's id<tab>the entry")."""
    rule = next((one for one in recall.load(root)[0] if one.stem == name), None)
    if rule is None or not rule.has_form:
        return ""
    target = next((line.strip() for line in body.splitlines() if line.strip()), "")
    plain = " ".join(target.split())
    if plain in [" ".join(entry.split()) for entry in rule.forbids_commands]:
        match, line = ("command", plain), "command\t%s\t%s" % (turn, plain)
    else:
        inside = [relative for relative in sorted(recall.inside(root, [target], resolve=False))
                  if rule.forbids_edits and any(recall.holds(entry, relative) for entry in rule.scope)]
        if not inside:
            return decision("deny", REFUSE_OUTSIDE % (rule.stem, target))
        match, line = ("path", inside[0]), "path\t%s" % inside[0]
    if not covers(named(state, session, rule), match):
        return decision("deny", REFUSE_EXCEPT % target)
    path = session_file(state, session, "excepted", safe(rule.stem))
    if path is None:
        return decision("deny", REFUSE_UNCHECKED)
    with open(str(path), "a", encoding="utf-8") as handle:
        handle.write(line + "\n")
    return ""


def excepted(state, session, rule, turn):
    """The paths and commands excepted for this rule in this session (see grant), for covers. A
    command counts in the turn it was excepted in, or in any turn when it was noted without one."""
    try:
        text = (state / safe(session) / "excepted" / safe(rule.stem)).read_text(encoding="utf-8") if own(state) else ""
    except OSError:
        return []
    found = []
    for line in text.splitlines():
        kind, _, rest = line.partition("\t")
        if kind == "path" and rest:
            found.append(rest)
        elif kind == "command":
            when, _, entry = rest.partition("\t")
            if entry and when in ("", turn):
                found.append(entry)
    return found


def went_against(rule, match, root, recall, cwd):
    """An attempt the person did not name, on a rule that does not block yet: the rule is made
    blocking through the writer, and Claude is told with the call's result. When the record cannot
    be changed, Claude is told that instead, and the rule stays a reminder."""
    closing = NOW_BLOCKED
    try:
        import memory
        memory.block(root, rule.stem, "A call went against it after it was given (%s)." % what(match),
                     datetime.date.today())
    except Exception:
        closing = NOT_BLOCKED
    naming = match[1] if match[0] == "path" else "the command %s" % match[1]
    return WENT_AGAINST % (rule_lines([rule], recall, cwd), naming, closing[0], closing[1])


def ended(rule, root):
    """(why the rule is over, where its record went), when the plain check can tell (its day was
    reached, its branch merged): the rule is then retired as at session start. ("", "") when it is
    not over or cannot be told."""
    if rule.expiration.get("type") not in ("date", "branch_merged"):
        return "", ""
    from check_rules import Git, check_rule
    root = pathlib.Path(root)
    path, git, today = root / rule.file, Git(root), datetime.date.today()
    if check_rule(path, root, git, today, True).group != "retired":
        return "", ""
    done = check_rule(path, root, git, today, False)
    return (done.why, done.place) if done.group == "retired" else ("", "")


def rule_lines(rules, recall, cwd):
    """The rules as Claude is given them, each checked for secrets first; one that cannot be checked
    is named by its id only."""
    kept, _ = checked_rules(rules, recall, cwd)
    shown = {rule.file: rule for rule in kept}
    return "\n".join(recall.rule_text(shown[rule.file]) if rule.file in shown else UNSHOWN % rule.id for rule in rules)


def enforced(name, given_input, data, cwd, root, recall, state, session, agent):
    """What the kept rules make of a call that does not concern project memory: (the refusal to
    print, or "", lines to add to what Claude is given, and the file names in retired/ of the rules
    it retired, for the person to be shown).

    1. A rule that blocks (a form, and a blocking line that is not off) refuses the call its form
       matches, unless the plain check finds that the rule has ended: then it is retired and the call
       goes on. A refusal marks each such rule as given to this agent, and the turn as refused by it.
    2. Otherwise the call is held, once, when a rule that applies has not been given to this agent
       (see given): a rule with a scope that holds a path the call would change, form or no form,
       blocking or not, or a rule that does not block whose form the call matches. A rule whose marker
       cannot be made is not held for: the hold would come back on every call. The rules are marked as given, or
       their markers get a new time, and Claude gets them as the reason. Nothing is counted.
    3. Otherwise, a rule Claude had been given, with a form the call matches and no blocking line
       (not even off): unless the person's last two messages name what matched (see note_named),
       this is the one witnessed attempt. The call goes on, the rule is made blocking, and Claude
       is told with the result."""
    if name not in WRITE_TOOLS and name != "Bash":  # a read or a search changes nothing and runs nothing
        return "", "", []
    rules = recall.load(root)[0]
    if not any(rule.has_form or rule.scope for rule in rules):
        return "", "", []
    writes, command, swept = targets(name, given_input, cwd, root, recall)
    if not writes and not command:
        return "", "", []
    turn = text_of(data, "prompt_id")
    told, refusing, matched, gone = [], [], [], []
    for rule in list(rules):
        match = matches(rule, writes, command, root, cwd, recall, swept) if rule.has_form else None
        if match is None or covers(excepted(state, session, rule, turn), match):
            continue  # nothing of the rule's, or what the person excepted: not refused, not counted
        if not rule.blocks:
            matched.append((rule, match))
            continue
        why, place = ended(rule, root)
        if why:
            told.append(recall.retired_line(rule.instruction, why))
            if place:
                gone.append(pathlib.PurePosixPath(place).name)
            rules = [one for one in rules if one is not rule]  # over: nothing is held for it below
        else:
            refusing.append((rule, match))
    if told:  # the caller shows the person; Claude is only told that the rule is gone
        told.append(recall.ANNOUNCED)
    if refusing:
        for rule, _ in refusing:
            mark_given(state, session, agent, rule)
            if turn:
                first_in_turn(state, session, "%s.%s" % (turn, rule.stem), "refused")
        first = refusing[0][1]
        naming = first[1] if first[0] == "path" else "the command %s" % first[1]
        text = BLOCKED % (rule_lines([rule for rule, _ in refusing], recall, cwd),
                          "; ".join(what(match) for _, match in refusing), naming)
        return decision("deny", text), "", gone

    applying = [rule for rule, _ in matched]
    applying += [rule for rule in rules if rule not in applying and rule.scope and any(
        recall.holds(entry, relative) for entry in rule.scope for relative in writes)]
    late = [rule for rule in applying if not given(state, session, agent, rule)]
    late = [rule for rule in late if mark_given(state, session, agent, rule)]  # no marker, no hold: it would come back
    if late:
        return decision("deny", "\n".join([HELD % rule_lines(late, recall, cwd)] + told)), "", gone
    for rule, match in matched:
        if rule.blocking == "" and not covers(named(state, session, rule), match):
            told.append(went_against(rule, match, root, recall, cwd))
    return "", "\n".join(told), gone


# --- Project memory and the instruction files ---------------------------------------------------

def decision(kind, reason):
    """The PreToolUse answer that allows ("allow"), refuses ("deny") or leaves to the person ("ask")
    the call, with the reason."""
    return json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": kind,
                                              "permissionDecisionReason": reason}})


def store_root(path):
    """The folder holding the .project-memory the path is inside (the innermost one, in any case),
    as given or with links resolved; None when it is inside none."""
    for form in (os.path.normpath(path), os.path.realpath(path)):
        parts = pathlib.PurePath(form).parts
        for at in range(len(parts) - 1, 0, -1):
            if parts[at].casefold() == ".project-memory":
                return pathlib.Path(*parts[:at])
    return None


# A cd, pushd, popd or chdir (zsh's other name for cd) anywhere.
CHANGES_FOLDER = re.compile(r"(?<![\w.-])(?:cd|pushd|popd|chdir)(?![\w.-])")
# A cd as the very first word of a command, its target (bare or in one pair of quotes), and then only
# spaces or tabs before the end, a newline, ; & or |. A second word is refused: zsh's cd OLD NEW goes
# to the current folder with OLD replaced by NEW.
LEADING_CD = re.compile(r"[ \t]*cd[ \t]+(?:'([^']*)'|\"([^\"]*)\"|([^\s'\";&|()<>]+))(?=[ \t]*(?:$|[\n;&|]))")
PLAIN_FOLDER = re.compile(r"/[A-Za-z0-9_\-./+,@%:]*")

# A store token in a shell command is resolved only when it is plainly written (plain_path). It runs
# from the store's name out to these: on the left the start, white space, a quote, = < or >; on the
# right the end, white space, a quote, or ; & | ) < >. Anything else touching it becomes part of it.
LEFT_EDGE = set(" \t\n\r'\"=<>")
RIGHT_EDGE = set(" \t\n\r'\";&|)<>")
QUOTE_LEFT = set(" \t\n\r=<>")  # what may stand before a quote that opens a token
QUOTE_RIGHT = set(" \t\n\r;&|)<>")  # what may stand after a quote that closes one
PREFIXES = (":(exclude)", ":!", "!")  # a negated pathspec or glob: taken off before the path is judged
BEFORE_NAME = re.compile(r"[A-Za-z0-9_\-./+,@%:]*")
AFTER_NAME = re.compile(r"[A-Za-z0-9_\-./+,@%:*?\[\]]*")


def store_tokens(command):
    """[(the path part of each token that holds the store's name, whether it is plainly written)]."""
    import gate
    found = []
    for match in gate.STORE_WORD.finditer(command):
        left, right = match.start(), match.end()
        while left > 0 and command[left - 1] not in LEFT_EDGE:
            left -= 1
        while right < len(command) and command[right] not in RIGHT_EDGE:
            right += 1
        token = command[left:right]
        # A quote is an edge only where it opens or closes the token, not glued to more text.
        glued = (left > 0 and command[left - 1] in "'\"" and left > 1 and command[left - 2] not in QUOTE_LEFT) or \
            (right < len(command) and command[right] in "'\"" and right + 1 < len(command)
             and command[right + 1] not in QUOTE_RIGHT)
        for prefix in PREFIXES:
            if token.startswith(prefix):
                token = token[len(prefix):]
                break
        found.append((token, not glued and plain_path(token)))
    return found


def plain_path(path):
    """Whether a store token's path is plainly written: it names one store, as it stands, with
    letters, digits and _ - . / + , @ % : up to the store's name, a glob over records after it, no
    .. part, and the store's name once."""
    import gate
    names = list(gate.STORE_WORD.finditer(path))
    if len(names) != 1 or path[:1] in ("@", "+") or ".." in path.split("/"):
        return False
    return bool(BEFORE_NAME.fullmatch(path[:names[0].start()]) and AFTER_NAME.fullmatch(path[names[0].end():]))


def leading_cd(command, unquoted):
    """The folder of the command's one cd, when that cd is its very first word and its target is a
    plainly written absolute folder (no .. part); else None. unquoted is the command as gate.unquoted
    reads it: it must hold no other cd, pushd or popd."""
    match = LEADING_CD.match(command)
    if not match or len(CHANGES_FOLDER.findall(unquoted)) != 1:
        return None
    target = match.group(1) if match.group(1) is not None else match.group(2) if match.group(2) is not None \
        else match.group(3)
    if not PLAIN_FOLDER.fullmatch(target) or ".." in target.split("/"):
        return None
    return target


def runs_a_folder(command):
    """Whether a part of the command has as its first word a plainly written absolute path that is an
    existing folder. A folder is not a program: bash gives an error, but zsh with AUTO_CD goes there.
    True when the command cannot be split into parts."""
    import gate
    try:
        parts, _ = gate.split_shell(command)
    except gate.TooOdd:
        return True
    for part in parts:
        words = gate.words_of(part[1])
        if words and PLAIN_FOLDER.fullmatch(words[0]) and os.path.isdir(words[0]):
            return True
    return False


def literal_start(pattern):
    """The path segments of a Grep or Glob pattern before the first one with * ? [ or {, joined with /."""
    start = []
    for segment in pattern.split("/"):
        if any(mark in segment for mark in "*?[{"):
            break
        start.append(segment)
    return "/".join(start).rstrip("/")


def store_to_sweep(path):
    """(whether the store the path leads to by its text can be told, the project folder to sweep or
    None). A .project-memory there that does not exist holds nothing to give back: (True, None). One
    that exists but is not the folder the sweep looks at (another case of its name) cannot be told."""
    parts = pathlib.PurePath(os.path.normpath(path)).parts
    for at in range(len(parts) - 1, 0, -1):
        if parts[at].casefold() == ".project-memory":
            named, root = os.path.join(*parts[:at + 1]), pathlib.Path(*parts[:at])
            if not os.path.isdir(named):
                return True, None
            try:
                same = os.path.samefile(named, str(root / ".project-memory"))
            except OSError:
                same = False
            return (True, root) if same else (False, None)
    return False, None


def read_roots(verdict, tool_name, tool_input, cwd):
    """The project folders whose stores a "read" verdict can reach, or None when one of them cannot
    be told, so that it could not be swept: then the call is refused.

    Read: the store the file is in. Grep and Glob: the store the search folder is in, else the one
    the literal start of the pattern leads to; a .. part in the folder or the pattern, or a ~ in
    that start, cannot be told. A pattern that starts with ! (an exclusion) is judged without the
    ! as a shell token's path is (plain_path). A shell command: the store of every token that names one
    (store_tokens), when the token is plainly written (plain_path), by an absolute path, or by a
    relative one taken from cwd. A command with a part that runs an absolute folder (runs_a_folder)
    is refused. So is one with a cd, pushd, popd or chdir, unless it is one cd as its very first
    word to a plainly written absolute folder and nothing more (leading_cd): then a relative path
    is taken from both cwd and that folder, and the store that folder is in counts too. Also the
    store cwd is in. A store that does not exist is not swept, and not refused."""
    if tool_name == "Read":
        found = store_root(verdict.detail)
        return [found] if found is not None else None
    if tool_name in ("Grep", "Glob"):
        pattern = tool_input.get("glob" if tool_name == "Grep" else "pattern")
        given = [tool_input.get("path"), pattern]
        if any(isinstance(one, str) and ".." in re.split(r"[/\\]", one) for one in given):
            return None  # the tool follows a link before it goes up; the text cannot tell where
        found = store_root(verdict.detail)
        if found is not None:
            return [found]
        if not isinstance(pattern, str):
            return None
        if pattern.startswith("!"):  # an exclusion: judged as a shell token's path is
            rest = pattern[1:]
            if not plain_path(rest):
                return None
            import gate
            told, found = store_to_sweep(os.path.join(verdict.detail, rest[:gate.STORE_WORD.search(rest).end()]))
            return ([found] if found is not None else []) if told else None
        start = literal_start(pattern)
        if "~" in start:
            return None
        told, found = store_to_sweep(os.path.join(verdict.detail, start))
        return ([found] if found is not None else []) if told else None

    import gate
    command = verdict.detail
    unquoted = gate.unquoted(command)
    bases = [cwd]
    roots = [store_root(cwd)] if cwd and store_root(cwd) else []
    if runs_a_folder(command):
        return None
    if CHANGES_FOLDER.search(unquoted):
        # One leading cd to a plain absolute folder: the shell may be there or, when the cd failed or
        # was passed by ||, still in cwd, so relative paths are taken from both.
        folder = leading_cd(command, unquoted)
        if folder is None:
            return None
        bases.append(folder)
        if store_root(folder) is not None:
            roots.append(store_root(folder))
    tokens = store_tokens(command)
    if len(tokens) < len(gate.STORE_WORD.findall(unquoted)):
        return None  # a store's name spelled through quotes or backslashes
    for path, plain in tokens:
        if not plain:
            return None
        for base in bases if not os.path.isabs(path) else [cwd]:
            told, found = store_to_sweep(os.path.join(base, path[:gate.STORE_WORD.search(path).end()]))
            if not told:
                return None
            if found is not None:
                roots.append(found)
    if not (tokens or roots):  # it reaches the store by a name not seen here
        return None
    unique = []
    for one in roots:
        if os.path.realpath(str(one)) not in [os.path.realpath(str(other)) for other in unique]:
            unique.append(one)
    return unique


def same_file(path, others):
    """Whether the path is the same file as one of the others; True when that cannot be told."""
    try:
        return any(os.path.samefile(path, other) for other in others)
    except (OSError, ValueError):
        return True


def first_finding(text, known, said, before=None):
    """The guard's line about the first secret value in the text, or "". With before, a value that
    is also found in before does not count: it was there before this change."""
    import guard
    found = guard.findings(text, known, said)
    if before is not None and found:
        there = {before[one.start:one.end] for one in guard.findings(before, known, said)}
        found = [one for one in found if text[one.start:one.end] not in there]
    return guard.describe(found[0]) if found else ""


def writer_finding(text, known, said):
    """first_finding for a writer call's text: "verb name" on its first line, then what the writer
    reads on standard input. The line named is the line of what the writer reads, the number its
    own refusal gives; a finding on the first line is in the name, and is said so."""
    import guard
    found = guard.findings(text, known, said)
    if not found:
        return ""
    if found[0].line == 1:
        return "the name holds what looks like %s" % guard.WORDS[found[0].kind]
    return guard.describe(found[0]._replace(line=found[0].line - 1))


def guarded(verdict, tool_name, tool_input, data, cwd, root):
    """What the gate's verdict makes of the call: (the answer to print instead of the usual one, or
    "", and the lines to add to the context). Raises when the guard cannot finish; the caller then
    refuses the call."""
    if verdict.kind == "direct":
        return decision("deny", REFUSE_SHELL if tool_name == "Bash" else REFUSE_DIRECT), ""

    import guard
    import memory
    deadline = STARTED + GUARD_SECONDS
    if verdict.kind == "read":
        import recall
        roots = read_roots(verdict, tool_name, tool_input, cwd)
        if roots is None:  # a store it can reach could not be swept
            return decision("deny", REFUSE_READ), ""
        cleaned = []
        for one_root in roots:
            known = guard.known_values(one_root, cwd, walk=False)
            swept = memory.sweep(one_root, datetime.date.today(), known)
            cleaned += swept
            unchecked = [one for one in swept if one.problem]
            problems = [str(one_root / one.file) for one in unchecked]
            if tool_name == "Read":
                refused = bool(problems) and same_file(verdict.detail, problems)
            else:  # a search or a shell command may read any file of the store
                refused = bool(problems)
            if refused:
                return decision("deny", refuse_problem(unchecked, one_root, root, guard, known)), ""
        return "", recall.changes_text([], cleaned=cleaned) if cleaned else ""

    known = guard.known_values(root, cwd, deadline=deadline)
    said = guard.said_values(text_of(data, "transcript_path"), deadline)
    if verdict.kind == "instruction":
        given = dict(tool_input, **{"notebook_path" if tool_name == "NotebookEdit" else "file_path": verdict.detail})
        import gate
        before, after = gate.after_change(tool_name, given)
        found = first_finding(after, known, said, before)
    elif verdict.kind == "writer":  # the verb, the name and the record; not the launcher's or the folder's path
        import gate
        text = gate.writer_text(verdict.detail)
        found = writer_finding(text, known, said) if text else first_finding(verdict.detail, known, said)
    else:  # "instruction-shell": the command's text
        found = first_finding(verdict.detail, known, said)
    if found:
        return decision("deny", REFUSE_FOUND % (found, memory.INSTEAD)), ""
    turn = text_of(data, "prompt_id")
    session = text_of(data, "session_id") or "no-session"
    if verdict.kind == "writer":
        import gate
        folder = gate.writer_folder(verdict.detail)
        ours = this_project(folder, root, memory.find_project(cwd))
        # A folder inside this project names this project's store too (the writer finds it upward):
        # the checks below hold for it, though only a call for the project itself is approved here.
        here = ours or os.path.realpath(str(memory.find_project(folder))) == os.path.realpath(str(root))
        first, _, body = gate.writer_text(verdict.detail).partition("\n")
        verb, _, name = first.partition(" ")
        if verb == "except":  # raises when it cannot be decided: the caller then refuses the call
            if not here:
                return decision("deny", REFUSE_ELSEWHERE), ""
            import recall
            refusal = grant(name, body, root, state_folder(), session, turn, recall)
            return refusal or (decision("allow", ALLOW_WRITER) if ours else NO_ANSWER), ""
        if here and turn and verb in CHANGING and marked(state_folder(), session, "%s.%s" % (turn, name), "refused"):
            return decision("deny", REFUSE_SAME_TURN), ""
        if not ours:
            return NO_ANSWER, ""
        asked = ""
        if turn:
            try:  # whatever goes wrong here, the writer is approved as before
                asked = lesson_turn(verdict.detail, root, session, turn)
            except Exception:
                pass
        return asked or decision("allow", ALLOW_WRITER), ""
    try:  # "instruction" or "instruction-shell"; whatever goes wrong here, the change goes on as before
        if turn and marked(state_folder(), session, turn, "lesson"):
            return decision("ask", LESSON_ASK_FILE), ""
    except Exception:
        pass
    return "", ""


def lesson_turn(command, root, session, turn):
    """For a writer call of this project, approved, in a turn with an id: a keep or replace of a
    lesson of Claude's own (a top-level author line of Claude, in any case) that is new or changes
    what it says marks the turn, and gives ""; a retire, in a marked turn, of a record in rules/
    that is a person's (any other author, or none) gives the ask. Otherwise "". The record is read
    the way the writer reads it."""
    import gate
    import memory
    first, _, body = gate.writer_text(command).partition("\n")
    verb, _, name = first.partition(" ")
    state = state_folder()
    if verb in ("keep", "replace"):
        blocks = memory._blocks(body)
        if memory._is_lesson(blocks) and (verb == "replace" or new_words(command, root, name, blocks)):
            first_in_turn(state, session, turn, "lesson")
    elif verb == "retire" and marked(state, session, turn, "lesson"):
        path = rule_file(command, root, name)
        if path.is_file() and not memory._is_lesson(memory._blocks(path.read_text(encoding="utf-8"))):
            return decision("ask", LESSON_ASK_RECORD)
    return ""


def rule_file(command, root, name):
    """rules/<name>.yaml of the project a writer call names, or of root when it names none."""
    import gate
    import memory
    folder = gate.writer_folder(command)
    return pathlib.Path(memory.find_project(folder) if folder else root) / memory.STORE / "rules" / (name + ".yaml")


def new_words(command, root, name, blocks):
    """Whether a keep of a record with these blocks makes a new record or changes the instruction of
    the one kept, by the writer's own comparison (spacing, case and closing punctuation alone are no
    change). Whatever goes wrong in reading the record, it counts as changed: the turn is marked."""
    import memory
    try:
        path = rule_file(command, root, name)
        if not path.is_file():
            return True
        old = memory._blocks(path.read_text(encoding="utf-8"))
        return not memory._same_words(memory._words(old.get("instruction", [])),
                                      memory._words(blocks.get("instruction", [])))
    except Exception:
        return True


def refuse_problem(unchecked, store_root, root, guard, known):
    """The refusal of a read for the files of a store the sweep could not check: the first one by
    its path from the project (whole when it is not in the project), why, and how many more. It
    goes through guard.clean, like every text a hook prints."""
    first = os.path.join(str(store_root), unchecked[0].file)
    shown = os.path.relpath(first, str(root))
    if shown == os.pardir or shown.startswith(os.pardir + os.sep):
        shown = first
    shown = shown.replace(os.sep, "/")
    if len(unchecked) == 1:
        text = REFUSE_PROBLEM % (shown, unchecked[0].problem)
    else:
        more = len(unchecked) - 1
        text = REFUSE_PROBLEMS % (shown, more, "file" if more == 1 else "files", unchecked[0].problem)
    return guard.clean(text, known=known)[0]


NO_ANSWER = object()  # guarded's answer for a clean writer call aimed at another project: print nothing


def this_project(folder, root, found=None):
    """Whether a writer call's folder is this session's project: no folder, or, links resolved, the
    project root the hook works with, CLAUDE_PROJECT_DIR, or found: the folder memory.find_project
    gives for the working folder (the top of the git repository when there is no store yet, as the
    remember skill's facts say)."""
    if not folder:
        return True
    ours = [str(root)] + [os.environ[key] for key in ("CLAUDE_PROJECT_DIR",) if os.environ.get(key)]
    ours += [str(found)] if found else []
    return os.path.realpath(folder) in [os.path.realpath(one) for one in ours]


def checked_rules(rules, recall, cwd):
    """(the rules to hand over, the files held back): each rule's file is checked and cleaned first
    (memory.checked, with the .env files near only); a cleaned rule is read again, so it is handed
    over cleaned, and one that could not be checked is held back."""
    if not rules:
        return [], []
    try:
        import guard
        import memory
        root = rules[0].root
        known = guard.known_values(root, cwd, walk=False)
    except Exception:  # what cannot be checked is not handed over
        return [], [rule.file for rule in rules]
    today = datetime.date.today()
    kept, held, again = [], [], []
    for rule in rules:
        try:
            cleaned = memory.checked(pathlib.Path(rule.root) / rule.file, today, known)
        except Exception:
            held.append(rule.file)
            continue
        if cleaned is None:
            kept.append(rule)
        elif cleaned.problem:
            held.append(rule.file)
        else:
            again.append(rule)
            kept.append(rule)
    if again:
        try:
            fresh = {rule.file: rule for rule in recall.load(again[0].root)[0]}
        except Exception:
            fresh = {}
        for rule in again:
            at = kept.index(rule)
            if rule.file in fresh:
                kept[at] = fresh[rule.file]
            else:
                del kept[at]
                held.append(rule.file)
    return kept, held


def handed_text(rules, recall, heading, cwd):
    """The hand-over of the rules, each checked first, with a line naming those held back."""
    kept, held = checked_rules(rules, recall, cwd)
    text = recall.handover_text(kept, heading)
    if held:
        text = "\n".join(part for part in (text, HELD_BACK % ", ".join(held)) if part)
    return text


# --- The events -------------------------------------------------------------------------------

def project_root(cwd, find_project):
    """The nearest folder with .project-memory/ at or above the call's own working folder, so a copy
    of the project inside it (a git worktree) keeps its own rules. Without one, the project Claude
    Code names, or the folder find_project falls back to."""
    return nearest_store(cwd) or find_project(os.environ.get("CLAUDE_PROJECT_DIR") or cwd)


def nearest_store(start):
    """The nearest folder with .project-memory/ at or above start; None when there is none."""
    start = pathlib.Path(start)
    if start.is_dir():
        start = start.resolve()
        for folder in [start] + list(start.parents):
            if (folder / ".project-memory").is_dir():
                return folder
    return None


def store_of_project(cwd):
    """The folder project_root finds, when it has a .project-memory/ folder; else None. It loads
    nothing, so the end of a turn without a store costs only Python's start."""
    named = os.environ.get("CLAUDE_PROJECT_DIR") or cwd
    return nearest_store(cwd) or nearest_store(named if os.path.isdir(named) else os.getcwd())


def holds_a_file(root):
    """Whether the store holds a file the sweep would check: a regular file that is not a link."""
    for top, _, names in os.walk(str(pathlib.Path(root) / ".project-memory")):
        for name in names:
            path = os.path.join(top, name)
            if not os.path.islink(path) and os.path.isfile(path):
                return True
    return False


def sweep_store(root, cwd, walk, deadline=None):
    """(what memory.sweep cleaned or could not check in the store, the known values it used).
    walk: the .env files of the whole project, else only near (see guard.known_values). A store
    without a file costs no .env walk: ([], an empty set). Raises when the sweep cannot run; a file
    it cannot check is only reported."""
    if not holds_a_file(root):
        return [], frozenset()
    import guard
    import memory
    known = guard.known_values(root, cwd, walk=walk, deadline=deadline)
    return memory.sweep(root, datetime.date.today(), known), known


def problem_files(cleaned):
    """The files the sweep could not check, as Cleaned gives them."""
    return [one.file for one in cleaned if one.problem]


def stop(data):
    """The end of a turn: the store swept; the Stop answer that asks Claude to tell the person, or ""."""
    cwd = text_of(data, "cwd") or os.getcwd()
    root = store_of_project(cwd)
    if root is None:
        return ""
    cleaned, _ = sweep_store(root, cwd, walk=True, deadline=STARTED + GUARD_SECONDS)
    files = [one.file for one in cleaned if one.lines and not one.problem]
    if not files or data.get("stop_hook_active") is True:
        return ""
    return json.dumps({"decision": "block", "reason": STOP_REASON % ", ".join(files)})


def failed(event, data, here):
    """After a shell command that failed (event "failed": it exited non-zero; event "ran": it exited 0
    but printed a non-zero exit code of its own): the reminder that a lesson may follow, as added context.
    "" for another tool, a helper agent's call, a command the person interrupted, a command that
    concerns project memory or an instruction file (the writer's own refusals teach nothing about
    the project), and a turn that already had its reminder. A session without a turn id (prompt_id)
    gets it once."""
    if text_of(data, "tool_name") != "Bash" or text_of(data, "agent_id") or data.get("is_interrupt") is True:
        return ""
    given = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    if event == "ran" and not printed_failure(text_of(given, "command"), data.get("tool_response")):
        return ""
    import gate
    cwd = text_of(data, "cwd") or os.getcwd()
    if gate.judge("Bash", given, cwd, os.environ.get("CLAUDE_PLUGIN_ROOT") or str(here)).kind:
        return ""
    session = text_of(data, "session_id") or "no-session"
    if not first_in_turn(state_folder(), session, text_of(data, "prompt_id") or "no-turn"):
        return ""
    return context("PostToolUse" if event == "ran" else "PostToolUseFailure", REMINDER)


# A command that prints an exit code itself: echo, then the words in front of $? (after an opening
# quote); or printf with a format that has words and then its first %s or %d, and $? as the value.
ECHOES_EXIT = re.compile(r"""\becho\s+(?:-\w+\s+)*["']?([^"'\n;&|$]*)\$\?""")
PRINTFS_EXIT = re.compile(r"""\bprintf\s+["']([^"'%\n]*)%[sd][^"'\n]*["']\s+["']?\$\?""")


def printed_failure(command, response):
    """Whether a shell command that exited 0 printed a non-zero exit code of its own. Claude often
    ends a command with `; echo "exit: $?"`, so that it sees the code and the next part still runs;
    the command as a whole then exits 0. The output is searched for the words the command puts in
    front of $?, followed by a number that is not 0; for a bare `echo $?`, for a line that is only
    such a number. A command that prints no $? is never taken for a failure by what it printed."""
    if isinstance(response, dict):
        output = "\n".join(response[key] for key in ("stdout", "stderr") if isinstance(response.get(key), str))
    else:
        output = response if isinstance(response, str) else ""
    words = [match.group(1) for pattern in (ECHOES_EXIT, PRINTFS_EXIT) for match in pattern.finditer(command)]
    for before in words:
        if before.strip():
            codes = re.findall(re.escape(before) + r"(\d{1,3})\b", output)
        else:
            codes = re.findall(r"(?m)^[ \t]*(\d{1,3})[ \t]*$", output)
        if any(int(code) for code in codes):
            return True
    return False


def context(event_name, text):
    """The JSON form, the one whose text reaches the model for PreToolUse, PostToolUse,
    PostToolUseFailure and SubagentStart, and for UserPromptSubmit when the answer also holds a
    message for the person."""
    return json.dumps({"hookSpecificOutput": {"hookEventName": event_name, "additionalContext": text}})


def answer(event, data):
    """What the hook prints for this event; "" for nothing."""
    here = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(here / "scripts"))
    sys.path.insert(0, str(here / "hooks"))  # python3 -I leaves the script's own folder off the import path
    if event == "stop":
        return stop(data)
    if event in ("failed", "ran"):
        return failed(event, data, here)
    import recall  # also puts the recheck skill's folder on the path, for check_rules
    from check_rules import check_all, find_project

    cwd = text_of(data, "cwd") or os.getcwd()
    root = project_root(cwd, find_project)
    state = state_folder()
    session = text_of(data, "session_id") or "no-session"
    agent = text_of(data, "agent_id") or "main"

    if event == "session-start":
        resumed = data.get("source") == "resume"
        if not resumed:
            try:
                kept = ("excepted", "named", "refused", RETIRED) if data.get("source") == "compact" else ()
                forget(state, session, keep=kept)
            except OSError:
                pass
        deadline = STARTED + CHECK_SECONDS  # the sweep and the check share the check's time
        try:
            import guard  # also for the last net below
            cleaned, known = sweep_store(root, cwd, walk=True, deadline=deadline)
        except Exception:  # what could not be checked for secrets is not loaded
            return FAILED_SWEEP
        held = problem_files(cleaned)
        try:  # a file the sweep could not check is not opened by the check either
            outcomes = check_all(root, datetime.date.today(), deadline=deadline, known=known, skip=held)
        except Exception:  # without the check, the rules are still loaded
            outcomes = []
        try:  # the person is shown what was retired at their next message (see the prompt event)
            shown = note_retired(state, session, [pathlib.PurePosixPath(one.place).name for one in outcomes
                                                  if one.group == "retired" and one.place])
        except Exception:
            shown = False  # not noted, so not shown by the hooks: Claude is asked to tell the person
        if resumed:
            text = recall.changes_text(outcomes, resumed=True, cleaned=cleaned, shown=shown)
        else:
            text = recall.start_text(root, recall.changes_text(outcomes, cleaned=cleaned, shown=shown), held=held)
        return guard.clean(text, known=known)[0]  # a last net: nothing the guard would find reaches Claude

    if event == "prompt":
        prompt = text_of(data, "prompt")
        swept = ""
        if ".project-memory" in prompt.casefold():  # the message may bring a file of the store along
            try:
                import guard
                import memory
                cleaned = memory.sweep(root, datetime.date.today(), guard.known_values(root, cwd, walk=False))
                swept = recall.changes_text([], cleaned=cleaned) if cleaned else ""
            except Exception:  # a prompt cannot be refused; the gate still checks each read
                pass
        try:  # what the message names under a rule code can check; a failure leaves no note
            note_named(root, state, session, prompt, recall)
        except Exception:
            pass
        rules = recall.rules_for_text(root, prompt)
        text = handed_text(not_yet_handed(rules, state, session, "main"), recall, recall.HEADING_TEXT, cwd)
        text = "\n\n".join(part for part in (text, swept) if part)
        try:  # what was retired since the person's last message, shown to them and not to Claude
            notice = pending_notice(state, session, root, cwd, recall)
        except Exception:
            notice = ""
        return with_message(context("UserPromptSubmit", text) if text else "", notice) if notice else text

    if event == "tool":
        name = text_of(data, "tool_name")
        given = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
        import gate  # only here: a broken gate.py must not stop the other events
        verdict = gate.judge(name, given, cwd, os.environ.get("CLAUDE_PLUGIN_ROOT") or str(here))
        JUDGED.append(verdict)
        swept = message = ""
        if verdict.kind:
            try:
                decided, swept = guarded(verdict, name, given, data, cwd, root)
            except Exception:  # fail closed: what concerns memory and could not be checked is refused
                return decision("deny", REFUSE_READ if verdict.kind == "read" else REFUSE_UNCHECKED)
            if decided is NO_ANSWER:  # neither approved nor refused: Claude Code's own rules decide
                return ""
            if decided:
                return decided
        try:  # a task rule's record, read: the rule has reached this agent
            stem = read_record(name, given, cwd, root)
            if stem:
                not_yet_handed([pathlib.PurePath(stem + ".yaml")], state, session, agent)
        except Exception:
            pass
        if verdict.kind not in ("writer", "direct"):  # also a command that reads or commits the store beside its work
            try:  # whatever goes wrong in the rule test, the call goes on as it would without it
                ruled, said, gone = enforced(name, given, data, cwd, root, recall, state, session, agent)
            except Exception:
                ruled, said, gone = "", "", []
            if gone:  # a rule was retired at this call: the person is shown it, whatever the call's answer
                try:
                    if agent == "main":
                        message = notice_for(gone, root, cwd, recall)
                    else:  # a helper agent's hook does not reach the person: at their next message
                        note_retired(state, session, gone)
                except Exception:
                    pass
            if ruled:
                return with_message(ruled, message)
            swept = "\n\n".join(part for part in (said, swept) if part)
        if name == "Bash":
            command = given.get("command") if isinstance(given.get("command"), str) else ""
            rules = recall.rules_for_command(root, command, cwd)
        else:
            paths = tool_paths(name, given, cwd, recall)
            rules = recall.rules_for_paths(root, paths) if paths else []
        text = handed_text(not_yet_handed(rules, state, session, agent), recall, recall.HEADING_PATHS, cwd)
        text = "\n\n".join(part for part in (text, swept) if part)
        return with_message(context("PreToolUse", text) if text else "", message)

    if event == "helper-start":  # the main session is told what was cleaned, at its next stop or start
        try:
            cleaned, _ = sweep_store(root, cwd, walk=False)
        except Exception:
            return context("SubagentStart", FAILED_SWEEP)
        return context("SubagentStart", recall.start_text(root, helper=True, held=problem_files(cleaned)))
    return ""


FAILED_START = "Project memory could not be loaded: the plugin's loader failed. Rules in .project-memory/rules/ still apply."


JUDGED = []  # the gate's verdict on this tool call, once answer has it


def concerns_memory(raw):
    """After a failure on a tool call: whether the call concerns memory or an instruction file. The
    gate's verdict when answer got one, else the gate asked now; the raw text (names_memory) only
    when the gate cannot be reached."""
    try:
        if not JUDGED:
            here = pathlib.Path(__file__).resolve().parent.parent
            sys.path.insert(0, str(here / "hooks"))
            import gate
            data = read_input(raw)
            given = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
            JUDGED.append(gate.judge(text_of(data, "tool_name"), given, text_of(data, "cwd") or os.getcwd(),
                                     os.environ.get("CLAUDE_PLUGIN_ROOT") or str(here)))
        return bool(JUDGED[0].kind)
    except BaseException:
        return names_memory(raw)


def names_memory(raw):
    """Whether the raw input could concern memory or an instruction file: by gate.names_memory, or
    when even gate.py cannot be loaded, by the marks in MEMORY_MARKS."""
    try:
        import gate
        return gate.names_memory(raw)
    except BaseException:
        text = raw.decode("utf-8", "replace").replace("\\/", "/").casefold()
        return any(mark in text for mark in MEMORY_MARKS)


def say(text):
    sys.stdout.buffer.write((text + "\n").encode("utf-8"))
    sys.stdout.flush()


def main():
    event = sys.argv[1] if len(sys.argv) > 1 else ""
    raw = b""
    printed = False
    try:
        raw = sys.stdin.buffer.read()
        text = answer(event, read_input(raw))
        if text:
            printed = True
            say(text)
    except BaseException:  # a hook must never fail; whatever was not printed stays unprinted
        if printed:
            return 0
        try:
            if event == "session-start":  # but a session should not take "nothing loaded" for "no rules"
                say(FAILED_START)
            elif event == "tool" and concerns_memory(raw):  # and memory is not touched unchecked
                say(decision("deny", REFUSE_UNCHECKED))
        except BaseException:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
