#!/usr/bin/env python3
"""hook.py <event>, with the hook's JSON on standard input. run.sh calls it; hooks.json says when.

The part of the plugin that Claude Code calls. It turns a hook's input into what the loader
(scripts/recall.py) and the check (skills/recheck/check_rules.py) need, and their answers into
hook output:

  - session-start  checks the rules, then prints the start text (on a resume: only what the
                   check changed). On a new start, a clear or a compact it forgets what was
                   handed over, so each rule is handed over again.
  - prompt         hands over the path rules for the paths the person's message names.
  - tool           hands over the path rules for the place a tool call is aimed at.
  - helper-start   gives a helper agent the start text.

A path rule is handed over once per session and agent. What was handed over is kept as empty
files named by the rule's file name in the state folder ($CLAUDE_PLUGIN_DATA/delivered, or a
folder of the user's own in the system temp folder); nothing else is written there, and the
prompt is never written anywhere.

It only adds context: it never denies, asks about or changes a tool call. Whatever goes wrong,
it exits 0; at session start it then prints one line saying the project memory could not be
loaded, and otherwise nothing more.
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


def read_input():
    """The hook's JSON as a dict; {} when it is missing or not a JSON object."""
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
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


def forget(state, session):
    """Forgets what this session was handed, and the sessions not touched for STALE_DAYS days."""
    shutil.rmtree(str(state / safe(session)), ignore_errors=True)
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


# --- The events -------------------------------------------------------------------------------

def project_root(cwd, find_project):
    """The nearest folder with .project-memory/ at or above the call's own working folder, so a copy
    of the project inside it (a git worktree) keeps its own rules. Without one, the project Claude
    Code names, or the folder find_project falls back to."""
    start = pathlib.Path(cwd)
    if start.is_dir():
        start = start.resolve()
        for folder in [start] + list(start.parents):
            if (folder / ".project-memory").is_dir():
                return folder
    return find_project(os.environ.get("CLAUDE_PROJECT_DIR") or cwd)


def context(event_name, text):
    """The JSON form, the one whose text reaches the model for PreToolUse and SubagentStart."""
    return json.dumps({"hookSpecificOutput": {"hookEventName": event_name, "additionalContext": text}})


def answer(event, data):
    """What the hook prints for this event; "" for nothing."""
    here = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(here / "scripts"))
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
                forget(state, session)
            except OSError:
                pass
        try:
            outcomes = check_all(root, datetime.date.today(), deadline=STARTED + CHECK_SECONDS)
        except Exception:  # without the check, the rules are still loaded
            outcomes = []
        if resumed:
            return recall.changes_text(outcomes, resumed=True)
        return recall.start_text(root, recall.changes_text(outcomes))

    if event == "prompt":
        rules = recall.rules_for_text(root, text_of(data, "prompt"))
        return recall.handover_text(not_yet_handed(rules, state, session, "main"), recall.HEADING_TEXT)

    if event == "tool":
        name = text_of(data, "tool_name")
        given = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
        if name == "Bash":
            command = given.get("command") if isinstance(given.get("command"), str) else ""
            rules = recall.rules_for_command(root, command, cwd)
        else:
            paths = tool_paths(name, given, cwd, recall)
            rules = recall.rules_for_paths(root, paths) if paths else []
        text = recall.handover_text(not_yet_handed(rules, state, session, agent), recall.HEADING_PATHS)
        return context("PreToolUse", text) if text else ""

    if event == "helper-start":
        return context("SubagentStart", recall.start_text(root, helper=True))
    return ""


FAILED_START = "Project memory could not be loaded: the plugin's loader failed. Rules in .project-memory/rules/ still apply."


def main():
    event = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        text = answer(event, read_input())
        if text:
            sys.stdout.buffer.write((text + "\n").encode("utf-8"))
            sys.stdout.flush()
    except BaseException:  # a hook must never fail; whatever was not printed stays unprinted
        if event == "session-start":  # but a session should not take "nothing loaded" for "no rules"
            try:
                sys.stdout.buffer.write((FAILED_START + "\n").encode("utf-8"))
                sys.stdout.flush()
            except BaseException:
                pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
