#!/usr/bin/env python3
"""show-run.py <out dir>: prints a short summary of one scenario run.

Reads the transcript saved by run-scenario.sh and shows the tools Claude used,
its final answer, and what was kept in .project-memory/.
"""
import json
import pathlib
import sys

out = pathlib.Path(sys.argv[1])
tools, finals = [], []
for line in (out / "transcript.jsonl").read_text(errors="replace").splitlines():
    try:
        event = json.loads(line)
    except ValueError:
        continue
    if event.get("type") == "assistant":
        for block in event.get("message", {}).get("content", []):
            if block.get("type") == "tool_use":
                arg = block.get("input", {})
                detail = arg.get("skill") or arg.get("command") or arg.get("file_path") or arg.get("pattern") or ""
                tools.append(f"{block.get('name')}: {str(detail)[:110]}")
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
print("SECRET:", (out / "secret.txt").read_text().strip())
print("KEPT:")
print((out / "kept.txt").read_text().rstrip())
stderr = (out / "stderr.txt").read_text().strip()
if stderr:
    print("STDERR:", stderr[:400])
print()
