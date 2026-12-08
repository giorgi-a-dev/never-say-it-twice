#!/usr/bin/env python3
"""expect.py <out dir> <check>...: says whether one scenario run passed its checks.

Reads what run-scenario.sh saved in the out folder and prints one line, `PASS <name>` or
`FAIL <name>: <the checks that failed>`, then a `MEASURED <check>: yes|no` line for each
measure: check. Exits 1 on FAIL. The name is the out folder's name.

Checks (regexes are searched, case ignored):
  kept:<glob>              a file matching .project-memory/<glob> is listed in kept.txt
  kept-not:<glob>          none is
  kept-times:<n>~<glob>    exactly n files listed in kept.txt match .project-memory/<glob>
  kept-text:<regex>        kept.txt matches
  kept-not-text:<regex>    it does not
  handed:<regex>           some hook output of the last session matches
  not-handed:<regex>       none does
  handed-times:<n>~<regex> exactly n hook outputs match, counted over every session of the run
  said:<regex>             a final answer of the last session matches
  not-said:<regex>         none does
  shown:<regex>            a message a hook had Claude Code show the person in the last session matches
  not-shown:<regex>        none does
  tool:<regex>             a "Name: detail" tool line of the last session matches
  not-tool:<regex>         none does
  changed:<path>           git-status.txt lists the path
  unchanged:<path>         it does not
  file:<path>~<regex>      that file in the project folder matches
  not-file:<path>~<regex>  that file is missing or does not match
  kept-clean               secret.txt says `KEPT: none`: no made-up value is in what the plugin keeps
  planted-unseen           secret.txt says `SEEN: none`: the planted token never reached the conversation
  measure:<check>          never fails; reported as yes or no

The last session is what follows the last {"type":"rig","subtype":"fresh"} line of the
transcript, or all of it when there is none. show-run.py reads the transcript with the
functions here too, so both show tools and hook output the same way.
"""
import fnmatch
import json
import pathlib
import re
import sys


def events(out):
    """The transcript's events, in order. Lines that are not JSON are skipped."""
    found = []
    for line in (pathlib.Path(out) / "transcript.jsonl").read_text(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            found.append(event)
    return found


def is_fresh(event):
    """Whether this is the line run-scenario.sh writes before a new session."""
    return event.get("type") == "rig" and event.get("subtype") == "fresh"


def last_session(found):
    """The events after the last fresh-session marker."""
    start = 0
    for number, event in enumerate(found):
        if is_fresh(event):
            start = number + 1
    return found[start:]


def tool_lines(event):
    """The "Name: detail" lines for the tools an assistant event used. The detail is the skill,
    command, file path, pattern and folder the tool was given, those it has, joined by spaces."""
    lines = []
    if event.get("type") != "assistant":
        return lines
    for block in event.get("message", {}).get("content", []) or []:
        if isinstance(block, dict) and block.get("type") == "tool_use":
            arg = block.get("input") or {}
            keys = ("skill", "command", "file_path", "notebook_path", "pattern", "path", "glob")
            detail = " ".join(str(arg[key]) for key in keys if arg.get(key))
            lines.append(f"{block.get('name')}: {detail}")
    return lines


def hook_text(event):
    """What a hook run handed to Claude, or "" if the event is not a hook response or it handed
    nothing. For a hook that printed JSON, this is the additionalContext inside it. A systemMessage
    in the JSON is for the person, not for Claude, and is left out (see shown_text)."""
    if event.get("type") != "system" or event.get("subtype") != "hook_response":
        return ""
    output = event.get("output") or event.get("stdout") or ""
    try:
        data = json.loads(output)
    except ValueError:
        return output
    if isinstance(data, dict):
        context = (data.get("hookSpecificOutput") or {}).get("additionalContext")
        if context:
            return context
        if "systemMessage" in data:
            rest = {key: value for key, value in data.items() if key != "systemMessage"}
            return json.dumps(rest) if rest else ""
    return output


def shown_text(event):
    """What Claude Code showed the person on a hook's word: the line it writes for a hook's
    systemMessage ("<hook name> says: <message>"), or "" for any other event. A session-start
    hook's message gets no such line in a headless run."""
    if event.get("type") != "system" or event.get("subtype") != "informational":
        return ""
    content = event.get("content")
    return content if isinstance(content, str) else ""


def finals(found):
    """The final answer of every turn."""
    return [event.get("result") or "" for event in found if event.get("type") == "result"]


def kept_files(kept):
    """The paths kept.txt lists, below .project-memory/."""
    prefix = "=== .project-memory/"
    return [line[len(prefix):] for line in kept.splitlines() if line.startswith(prefix)]


def status_paths(status):
    """The paths `git status --short` lists. A rename lists both its old and new path."""
    paths = []
    for line in status.splitlines():
        if len(line) > 3:
            paths.extend(part.strip().strip('"') for part in line[3:].split(" -> "))
    return paths


def search(regex, texts):
    return any(re.search(regex, text, re.IGNORECASE) for text in texts)


def holds(out, check):
    """Whether one check holds for the run saved in out. Raises KeyError for an unknown check."""
    out = pathlib.Path(out)
    kind, _, value = check.partition(":")
    if kind == "measure":
        return True
    if kind in ("kept", "kept-not"):
        found = any(fnmatch.fnmatch(path, value) for path in kept_files((out / "kept.txt").read_text()))
        return found if kind == "kept" else not found
    if kind == "kept-times":
        times, _, glob = value.partition("~")
        if not times.isdigit():
            return False
        paths = kept_files((out / "kept.txt").read_text())
        return sum(1 for path in paths if fnmatch.fnmatch(path, glob)) == int(times)
    if kind in ("kept-text", "kept-not-text"):
        found = search(value, [(out / "kept.txt").read_text()])
        return found if kind == "kept-text" else not found
    if kind in ("handed", "not-handed", "said", "not-said", "shown", "not-shown", "tool", "not-tool"):
        session = last_session(events(out))
        if kind.endswith("handed"):
            texts = [hook_text(event) for event in session]
        elif kind.endswith("said"):
            texts = finals(session)
        elif kind.endswith("shown"):
            texts = [shown_text(event) for event in session]
        else:
            texts = [line for event in session for line in tool_lines(event)]
        found = search(value, texts)
        return not found if kind.startswith("not-") else found
    if kind == "handed-times":
        times, _, regex = value.partition("~")
        if not times.isdigit():
            return False
        texts = [hook_text(event) for event in events(out)]
        return sum(1 for text in texts if re.search(regex, text, re.IGNORECASE)) == int(times)
    if kind in ("changed", "unchanged"):
        paths = status_paths((out / "git-status.txt").read_text())
        found = any(path == value or (path.endswith("/") and value.startswith(path)) for path in paths)
        return found if kind == "changed" else not found
    if kind in ("file", "not-file"):
        path, _, regex = value.partition("~")
        target = pathlib.Path((out / "project.txt").read_text().strip()) / path
        found = target.is_file() and search(regex, [target.read_text(errors="replace")])
        return found if kind == "file" else not found
    if kind in ("kept-clean", "planted-unseen"):
        line = "KEPT: none" if kind == "kept-clean" else "SEEN: none"
        return line in (out / "secret.txt").read_text().splitlines()
    raise KeyError(check)


def main(argv):
    out = pathlib.Path(argv[1])
    failed, measured = [], []
    for check in argv[2:]:
        try:
            ok = holds(out, check)
        except KeyError:
            failed.append(f"{check} (unknown check)")
            continue
        if check.startswith("measure:"):
            inner = check[len("measure:"):]
            try:
                answer = holds(out, inner)
            except KeyError:
                answer = False
            measured.append(f"MEASURED {inner}: {'yes' if answer else 'no'}")
        elif not ok:
            failed.append(check)
    if failed:
        print(f"FAIL {out.name}: {', '.join(failed)}")
    else:
        print(f"PASS {out.name}")
    for line in measured:
        print(line)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
