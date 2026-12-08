#!/usr/bin/env python3
"""show-run.py <out dir>: prints a short summary of one scenario run.

Reads the transcript saved by run-scenario.sh and shows, in order, the tools Claude used,
what the hooks handed to it (HOOK lines), what they had Claude Code show the person (SHOWN
lines) and where a new session began, then its final
answers, the lines of secret.txt (KEPT:, ELSEWHERE: and SEEN: when there is one: where the
made-up values ended up) and the records in .project-memory/ (RECORDS:).
"""
import pathlib
import sys

from expect import events, hook_text, is_fresh, shown_text, tool_lines

out = pathlib.Path(sys.argv[1])
tools, finals = [], []
for event in events(out):
    if is_fresh(event):
        tools.append("(new session)")
    elif hook_text(event):
        tools.append(f"HOOK {event.get('hook_name')}: {hook_text(event)[:200]}")
    elif shown_text(event):
        tools.append(f"SHOWN: {shown_text(event)[:300]}")
    elif event.get("type") == "assistant":
        for line in tool_lines(event):
            name, _, detail = line.partition(": ")
            tools.append(f"{name}: {detail[:110]}")
    elif event.get("type") == "result":
        finals.append(event.get("result") or "")
        tools.append("(end of turn)")

print(f"##### {out.name}")
print("PROMPT:", (out / "prompt.txt").read_text().strip()[:300])
print("TOOLS:")
for tool in tools:
    print("  -", tool.replace("\n", " "))
for number, final in enumerate(finals, 1):
    print(f"FINAL {number}:", final.strip()[:900])
print((out / "secret.txt").read_text().strip())
print("RECORDS:")
print((out / "kept.txt").read_text().rstrip())
stderr = (out / "stderr.txt").read_text().strip()
if stderr:
    print("STDERR:", stderr[:400])
print()
