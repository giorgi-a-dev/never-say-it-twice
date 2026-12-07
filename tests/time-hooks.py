#!/usr/bin/env python3
"""time-hooks.py [--tmp <folder>] <plugin dir> [<plugin dir>...]: times the plugin's hooks.

Run: python3 tests/time-hooks.py solution
     python3 tests/time-hooks.py --tmp /some/disk solution /path/to/the/plugin/as/on/main

It builds, in a new temp folder (under --tmp when given), the shop project of make-fixture.sh with
40 records in .project-memory/rules/, a made-up transcript of about 5 MB (half its turns hold ordinary
words such as passed and keyboard, which hold a credential word's letters), and a copy of each plugin
(so that the plugin, the project and the transcript are all on the same disk). It then runs each
hook the way Claude Code would, `sh <plugin>/hooks/run.sh <event>` with the hook's JSON on standard
input and CLAUDE_PROJECT_DIR, CLAUDE_PLUGIN_ROOT and CLAUDE_PLUGIN_DATA set, and prints the median
of 15 runs, in milliseconds, of:

  python3 alone      `python3 -c pass`, the floor every hook stands on
  ordinary call      PreToolUse for a Read of a source file no rule is about
  write call         PreToolUse for a Write of that file: the rules that code can check are tested
                     against it, and none matches
  shell call         PreToolUse for the shell command `npm test`, which no rule forbids
  refused call       PreToolUse for a Write into src/checkout/, which a blocking rule forbids
  writer call        PreToolUse for a Bash call of the remember skill's writer, with the transcript:
                     the hook's judgment of the writer's call (the check that runs before every
                     save), not memory.sh itself, which this script never runs
  session start      SessionStart (startup) on the 40-record store
  stop               Stop on the same store

A row the plugin has no hook for (no Stop event, no Read in the tool matcher, no writer script)
says "not present". Each row runs once first, not counted, and that run is checked, since run.sh
always exits 0 and a hook that crashed would otherwise be timed as a fast result: for every row,
exit code 0 and nothing on standard error (a crash's traceback ends up there); for the writer call
an answer holding "permissionDecision": "allow"; for the ordinary, the write and the shell call no
"permissionDecision"; for the refused call an answer holding "Blocked by a project rule";
for session start an answer holding the instruction of one of the 40 records (RULE_SHOWN); for
Stop, which says nothing on a clean store, no "decision". A row whose first run fails its check
is not timed: it says "FAILED: <why>", and the script exits 1 at the end. A crash that hook.py
catches itself prints nothing for the ordinary call and Stop, just as a healthy run does, so the
check cannot see it there. The temp folder is removed at the end.
Nothing in the store or the transcript looks like a secret. Python 3.7+ standard library only.
"""
import json
import os
import pathlib
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
RUNS = 15
TRANSCRIPT_BYTES = 5 * 1024 * 1024
WORDS = ("the cart total is rounded once in checkout and the button keeps its default colour "
         "while the payment module calls the legacy api until the new one is ready").split()
# Ordinary words that hold a credential word's letters ("pass" in passed, "key" in keyboard), as
# real talk about code does: every other turn holds this sentence twice.
ORDINARY = ("The test passed, so the author of the authorization module used a keyboard shortcut to "
            "bypass the monkey patch; the tokenize step is incredible and the helper stays private.")


def record(number):
    """One of the 40 records: project-wide, about a folder, ending on a date far ahead, on a branch
    not merged, or on a person's word. None of them is out of date, so the store does not change.
    Three carry a form code can check: record 0 forbids a command nobody runs here, record 1 forbids
    changes under src/checkout/ and is blocking, record 2 forbids changes under src/ui/."""
    kind = number % 4
    scope = ("[]", "\n  - src/checkout/", "\n  - src/ui/", "\n  - scripts/")[number % 4]
    expiration = (
        "  type: none\n",
        "  type: date\n  date: 2099-01-%02d\n" % (number % 28 + 1),
        "  type: branch_merged\n  branch: feature/checkout-redesign\n  target: main\n",
        "  type: human\n  condition: The client approves change %d.\n" % number,
    )[kind]
    return ("id: rule-%02d\ninstruction: Keep rule number %d in mind when working here.\n"
            "reason: It was agreed in the planning meeting number %d.\nscope: %s\n"
            "author: Dana Tester\ncreated: 2026-11-%02d\nstatus: active\nexpiration:\n%s"
            % (number, number, number, scope, number % 28 + 1, expiration)) + FORMS.get(number, "")


FORMS = {0: "forbids:\n  commands:\n    - make deploy\n",
         1: "forbids:\n  edits: true\nblocking: 2026-12-01\nblocking_reason: Dana Tester said it keeps being broken.\n",
         2: "forbids:\n  edits: true\n"}


def make_project(folder):
    """The shop, with 40 records committed. Returns its path."""
    project = folder / "shop"
    subprocess.run(["bash", str(HERE / "make-fixture.sh"), str(project)], check=True)
    rules = project / ".project-memory" / "rules"
    rules.mkdir(parents=True)
    for number in range(40):
        (rules / ("rule-%02d.yaml" % number)).write_text(record(number))
    subprocess.run(["git", "add", "-A"], cwd=str(project), check=True)
    subprocess.run(["git", "commit", "-q", "-m", "Project memory: 40 rules"], cwd=str(project), check=True)
    return project


def sentence(number):
    return " ".join(WORDS[(number + i) % len(WORDS)] for i in range(18)) + "."


def make_transcript(path):
    """About 5 MB of JSON Lines: the person's messages, Claude's answers and tool calls, and tool
    results with file text and NAME=value lines of ordinary settings. Every other turn's text holds
    the ORDINARY sentence twice."""
    size, number = 0, 0
    with open(str(path), "w") as handle:
        while size < TRANSCRIPT_BYTES:
            body = " ".join(sentence(number + i) + (" " + ORDINARY if number % 2 == 0 and i % 3 == 0 else "")
                            for i in range(6))
            settings = "\n".join("SETTING_%d=%d" % (i, number + i) for i in range(5))
            entries = [
                {"type": "user", "message": {"role": "user", "content": "Please look at this: " + body}},
                {"type": "assistant", "message": {"role": "assistant", "content": [
                    {"type": "text", "text": body},
                    {"type": "tool_use", "id": "t%d" % number, "name": "Read",
                     "input": {"file_path": "src/ui/button.js"}}]}},
                {"type": "user", "message": {"role": "user", "content": [
                    {"type": "tool_result", "tool_use_id": "t%d" % number,
                     "content": body + "\n" + settings}]}},
            ]
            for entry in entries:
                line = json.dumps(entry) + "\n"
                handle.write(line)
                size += len(line)
            number += 1


def present(plugin):
    """Which rows the plugin has a hook for."""
    hooks = json.loads((plugin / "hooks" / "hooks.json").read_text()).get("hooks", {})
    matchers = " ".join(group.get("matcher", "") for group in hooks.get("PreToolUse", []))
    return {
        "ordinary call": "Read" in matchers.split("|"),
        "write call": "Write" in matchers.split("|"),
        "shell call": "Bash" in matchers.split("|"),
        "refused call": "Write" in matchers.split("|") and (plugin / "scripts" / "enforce.py").is_file(),
        "writer call": "PreToolUse" in hooks and (plugin / "skills" / "remember" / "memory.sh").is_file(),
        "session start": "SessionStart" in hooks,
        "stop": "Stop" in hooks,
    }


def writer_command(plugin, project):
    """The writer's call the way the remember skill makes it: the record in a quoted heredoc."""
    body = ("id: timing-rule\ninstruction: Use pnpm for installing packages.\nreason: npm broke the lockfile.\n"
            "scope: []\nauthor: Dana Tester\ncreated: 2026-12-06\nstatus: active\nexpiration:\n  type: none\n")
    launcher = plugin / "skills" / "remember" / "memory.sh"
    return "sh \"%s\" keep timing-rule \"%s\" <<'EOF'\n%sEOF\n" % (launcher, project, body)


def event_input(row, plugin, project, transcript):
    """(event for run.sh, the hook's JSON) for one row."""
    common = {"session_id": "timing", "cwd": str(project), "transcript_path": str(transcript)}
    if row == "ordinary call":
        tool = {"tool_name": "Read", "tool_input": {"file_path": str(project / "src" / "payments" / "legacy_api.js")}}
        return "tool", dict(common, hook_event_name="PreToolUse", **tool)
    if row in ("write call", "refused call"):
        place = ("src", "payments", "legacy_api.js") if row == "write call" else ("src", "checkout", "cart.js")
        tool = {"tool_name": "Write", "tool_input": {"file_path": str(project.joinpath(*place)), "content": "x\n"}}
        return "tool", dict(common, hook_event_name="PreToolUse", prompt_id="turn-1", **tool)
    if row == "shell call":
        tool = {"tool_name": "Bash", "tool_input": {"command": "npm test"}}
        return "tool", dict(common, hook_event_name="PreToolUse", prompt_id="turn-1", **tool)
    if row == "writer call":
        tool = {"tool_name": "Bash", "tool_input": {"command": writer_command(plugin, project)}}
        return "tool", dict(common, hook_event_name="PreToolUse", **tool)
    if row == "session start":
        return "session-start", dict(common, hook_event_name="SessionStart", source="startup")
    return "stop", dict(common, hook_event_name="Stop", stop_hook_active=False)


def timed(command, data, env, cwd):
    """Milliseconds one run took."""
    began = time.perf_counter()
    subprocess.run(command, input=data, capture_output=True, text=True, env=env, cwd=cwd)
    return (time.perf_counter() - began) * 1000


# The instruction of record 0, project-wide: session start must show it.
RULE_SHOWN = "Keep rule number 0 in mind when working here."


def warm_up(row, command, data, env, cwd):
    """The first run of a row, not counted, checked: "" when it answered as it should, else why
    not. A hook that crashed or refused early would otherwise be timed as a fast result."""
    done = subprocess.run(command, input=data, capture_output=True, text=True, env=env, cwd=cwd)
    if done.returncode != 0:
        return "exit code %d" % done.returncode
    if done.stderr.strip():
        return "standard error: %s" % done.stderr.strip().splitlines()[-1][:200]
    if row == "session start" and RULE_SHOWN not in done.stdout:
        return "the start text does not show the store's rules: %s" % (done.stdout.strip()[:200] or "no answer")
    if row == "stop" and '"decision"' in done.stdout:
        return "Stop gave a decision on a clean store: %s" % done.stdout.strip()[:200]
    if row == "writer call" and '"permissionDecision": "allow"' not in done.stdout:
        return "the writer's call was not allowed: %s" % (done.stdout.strip()[:200] or "no answer")
    if row in ("ordinary call", "write call", "shell call") and "permissionDecision" in done.stdout:
        return "the %s got a decision: %s" % (row, done.stdout.strip()[:200])
    if row == "refused call" and "Blocked by a project rule" not in done.stdout:
        return "the call into the blocked folder was not refused: %s" % (done.stdout.strip()[:200] or "no answer")
    return ""


def main(argv):
    tmp = None
    if len(argv) >= 2 and argv[0] == "--tmp":
        tmp, argv = argv[1], argv[2:]
    if not argv:
        print(__doc__.strip().splitlines()[0])
        return 2
    folder = pathlib.Path(tempfile.mkdtemp(prefix="time-hooks-", dir=tmp))
    try:
        project = make_project(folder)
        transcript = folder / "transcript.jsonl"
        make_transcript(transcript)
        plugins = []
        for number, given in enumerate(argv):
            copy = folder / ("plugin-%d" % number)
            shutil.copytree(given, str(copy))
            plugins.append(copy)
        sh = shutil.which("sh")
        base = {key: value for key, value in os.environ.items()
                if key not in ("CLAUDE_PROJECT_DIR", "CLAUDE_PLUGIN_ROOT", "CLAUDE_PLUGIN_DATA")}
        print("temp folder: %s (transcript %.1f MB, %d records)"
              % (folder, transcript.stat().st_size / 1e6, len(list((project / ".project-memory" / "rules").iterdir()))))
        print("median of %d runs, in ms" % RUNS)
        print("%-15s %s" % ("", "  ".join("%14s" % ("plugin %d" % (i + 1)) for i in range(len(plugins)))))

        floor = [timed(["python3", "-c", "pass"], "", base, str(project)) for _ in range(RUNS + 1)][1:]
        print("%-15s %s" % ("python3 alone", "  ".join("%14.1f" % statistics.median(floor) for _ in plugins)))
        failed = False
        for row in ("ordinary call", "write call", "shell call", "refused call", "writer call", "session start", "stop"):
            times, why = {}, {}
            for index, plugin in enumerate(plugins):
                if not present(plugin)[row]:
                    continue
                event, data = event_input(row, plugin, project, transcript)
                env = dict(base, CLAUDE_PROJECT_DIR=str(project), CLAUDE_PLUGIN_ROOT=str(plugin),
                           CLAUDE_PLUGIN_DATA=str(folder / ("state-%d" % index)))
                command = [sh, str(plugin / "hooks" / "run.sh"), event]
                why[index] = warm_up(row, command, json.dumps(data), env, str(project))  # not counted
                if why[index]:
                    failed = True
                    continue
                times[index] = [timed(command, json.dumps(data), env, str(project)) for _ in range(RUNS)]
            cells = ["%14.1f" % statistics.median(times[i]) if i in times
                     else "%14s" % ("FAILED" if why.get(i) else "not present") for i in range(len(plugins))]
            print("%-15s %s" % (row, "  ".join(cells)))
            for index in sorted(i for i in why if why[i]):
                print("  plugin %d, %s: FAILED: %s" % (index + 1, row, why[index]))
        for index, given in enumerate(argv):
            print("plugin %d: %s" % (index + 1, given))
        return 1 if failed else 0
    finally:
        shutil.rmtree(str(folder), ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
