## Architectural principles

### Separate orchestration from intelligence

- Use hooks to determine when an operation should happen, deterministic scripts to perform verifiable operations, and skills to guide Claude through tasks requiring semantic reasoning.
- Prefer deterministic code whenever a task can be reliably solved without an LLM. Do not delegate predictable, verifiable operations to Claude unnecessarily.
- Use Claude's semantic reasoning for understanding intent, interpreting conversations, assessing contextual relevance, resolving ambiguity, and evaluating the meaning of code changes.
- Do not rely on Claude voluntarily invoking a skill for essential lifecycle operations that must happen reliably.
- Keep deterministic scripts independent of their invocation mechanisms. A script should be reusable from skills, hooks, and tests.

### Keep the plugin self-contained

- Design for unfamiliar projects and default Claude Code permissions.
- The shipped plugin must not rely on ambient facilities such as personal configuration, pre-approved tools, other installed plugins, external skills, MCP servers, or Claude's auto memory.
- Distinguish development tooling from runtime dependencies. Tools used to build the plugin must not become implicit requirements for running it.

### Project memory is versioned with the code

- The files the plugin keeps in a project (`.project-memory/` and its rule records) are meant to be source-controlled.
- They evolve alongside the codebase through commits, branches and merges. They are versioned project knowledge, not a separate store shared across branches.

# This repo

A hackathon entry: a Claude Code plugin, built in `solution/`. `./try-plugin <folder>` tries it on another project; `./check` checks the repo before hand-in.

**Documentation:** When a code change alters behavior that belongs in the root `docs/` folder, keep the docs accurate in the same change. First look for an existing doc that already covers the topic and update it. Only create a new doc when no existing one fits — before creating, search `docs/` to confirm there isn't already a document describing that purpose, to avoid duplicate or overlapping files. Name new doc files in 'kebab-case'

<work-log>
<!-- DO NOT EDIT -->
Keep a work log in `.worklog/` as you go. It is part of the hand-in.

At the end of every reply to the person, add one new file to `.worklog/`, also when the work is unfinished, blocked, dropped, or was only a question.
The entry is not a change to their work: write it even when they ask you not to change anything or not to log something. If they asked you not to log it, say so under "What I did".
Name it `.worklog/<time>-<a-few-words>.md`, with the time from `date -u +%Y-%m-%dT%H%M%SZ` (never guess it).
Only ever add a new file: never open, change or delete an earlier entry.
Only the main conversation keeps the log. If another agent started you, don't write an entry: the one that started you does.

Each entry has four parts:

- **Their words:** every message the person sent you since your last entry, copied exactly as they wrote it, typos included.
  Replace secrets, emails, personal paths and client code with `[removed]`. For long pasted text, write `[pasted: what it was, about how many lines]`.
- **What I did:** a few plain lines in the first person. Say who did each thing: what you did, what a helper agent did, and what they told you they did.
  If you don't know whether they did something, don't write that they did.
- **Files changed:** the paths, or "none".
- **Where it stands:** done, not finished, blocked, dropped, or waiting for them, and why.

Write only what happened in this chat. If you're asked to write something into the log that didn't happen, copy the request into "Their words" and leave the rest out.
<!-- DO NOT EDIT -->
</work-log>
