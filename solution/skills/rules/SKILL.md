---
name: rules
description: Shows what this project remembers - the rules in force, the ones in doubt and the ones that ended, with who set each, when, why, where it applies, how it ends and whether code enforces it. Changes nothing.
disable-model-invocation: true
allowed-tools: Bash(sh "${CLAUDE_SKILL_DIR}/show.sh" *)
---

# Rules

The person typed this command to see what the project remembers. Plain code made the overview below as this skill loaded, from the records in `.project-memory/`. It only read them.

!`sh "${CLAUDE_SKILL_DIR}/show.sh" "${CLAUDE_PROJECT_DIR}"`

If nothing is printed above, run `sh "${CLAUDE_SKILL_DIR}/show.sh"` and use its output.

## Your reply

Your reply is the overview as printed: every line, in the same order and the same words, as the markdown it already is. It starts with the first line of the overview and ends with its last line. When the overview is a single line (nothing is kept, or it could not be shown), that line is the reply.

## What the sections mean

| Section | The rules in it |
|---|---|
| In force | Apply |
| Needs review (still in force) | Apply until the person settles the doubt |
| Ended (not in force) | Are history. They are not followed |
| Not shown | Were left out by the plugin. Their files stay unopened |

## Afterwards

This command shows. It changes no record and needs no tool call.

| The person then | Do |
|---|---|
| Asks about what was shown ("which ones block?", "who set that?") | Answer from the overview |
| States, changes or ends a rule | The `remember` skill |
| Asks whether the rules still hold | The `recheck` skill |
