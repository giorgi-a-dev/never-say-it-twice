---
name: recheck
description: Use when the person asks whether the project's kept rules still apply, are still up to date, or have expired or gone stale, or wants the kept rules checked, reviewed or cleaned up. Also when a kept rule looks out of date: its end date has passed, its branch may have been merged, it names a file, folder or branch that is gone, the code no longer matches it, or it is marked `needs-review`.
allowed-tools: Bash(sh "${CLAUDE_SKILL_DIR}/check.sh" *), Bash(sh "${CLAUDE_SKILL_DIR}/memory.sh" *)
---

# Recheck

Find out which rules kept in `.project-memory/` still hold, and bring their records in line with the project. Then carry on with whatever else the person asked.

**A rule ends on proof that its own condition is met, and on nothing else.** A doubt is not an ending. A rule in doubt is marked `needs-review` and still applies until the person settles it.

## The check

Run by a command when this skill loads. It has already made the changes it lists: rules under "Retired" are retired, rules under "Moved to needs-review" are marked. Leave those changes as they are.

!`sh "${CLAUDE_SKILL_DIR}/check.sh" "${CLAUDE_PROJECT_DIR}"`

If no report is printed above, run `sh "${CLAUDE_SKILL_DIR}/check.sh"` and use its output. If it says the check did not run or did not finish, say so to the person in one line and change no record.

## What is left for you

| In the report | Do |
|---|---|
| Retired | Tell the person. |
| Moved to needs-review, Already in needs-review | Find out what happened to the path or branch, then pick from "A rule in doubt". |
| For Claude to judge, `semantic` | Read the code the condition is about, then pick from "A rule that ends when the code changes". |
| For Claude to judge, `human` | Pick from "A rule that ends on a person's word". |
| Problems | Tell the person which record and why. |
| No change | Nothing. |

### A rule in doubt

| You find | Do |
|---|---|
| The file or folder moved, and the rule is still about it | Repair the record |
| The person names the path or branch the rule should point at | Repair the record |
| Proof that the rule's condition is met | Retire it |
| The report says the plain checks now find nothing wrong, and the stored reason was a missing path or branch | Set it back to `active` |
| Anything else | Leave it marked, and ask the person one line |

### A rule that ends when the code changes

| The code shows | Do |
|---|---|
| The condition itself, plainly met | Retire it |
| The condition not met, and the rule still fits the code | Leave it |
| The condition not met, but the code no longer fits the rule | Mark it `needs-review`, and ask the person one line |
| Something you cannot tell | Mark it `needs-review`, and ask the person one line |

Code that moved on while the condition is not met does not end the rule: someone may have broken it. Going by the state of the code instead of the rule's own condition is ending a rule without proof. The person decides.

### A rule that ends on a person's word

Nothing in the code, the history or the calendar answers it. Never guess.

| The work in hand | Do |
|---|---|
| Would do what the rule forbids, or depends on what it decides | Give its `Still in force` line and ask one line: has the condition happened? Hold to the rule until the person says yes. |
| Does not touch the rule, or there is no other work | Give its `Still in force` line. That line is all you say about it. |

## What counts as proof

| The rule ends | Proof | Not proof |
|---|---|---|
| On a day (`date`) | Today is that day or later | |
| When a branch is merged (`branch_merged`) | A merge of that branch into the target, made after the rule, that git has on record | The branch is gone. The target already contains it. Someone thinks it was merged. |
| When the code changes (`semantic`) | The code shows the condition itself | A missing file alone. Code that stopped following the rule. |
| On a person's word (`human`) | The person says so | Everything else |
| Any rule | The person says it is over | A path in its scope is gone: the code may have moved |

## Changing a record

Every change goes through the writer. Never write, edit or move a file under `.project-memory/` yourself.

| Change | Command | Standard input |
|---|---|---|
| Retire | `memory.sh retire <name>` | the proof, or what the person said, as one line |
| Mark for review | `memory.sh review <name>` | the reason, as one line |
| Set back to active | `memory.sh activate <name>` | none |
| Repair | `memory.sh keep <name>` | the whole record, with the new path or branch wherever the old one was, `status: active`, no `review_reason` line, every other line as it was |

`<name>` is the record's file name without `.yaml`, as the report gives it. `retire`, `review` and `activate` change only the status lines; `retire` also moves the file to `retired/`.

```
sh "${CLAUDE_SKILL_DIR}/memory.sh" retire <name> <<'EOF'
The old search index was dropped in commit 4a693c5 and nothing queries it.
EOF
```

`activate` has no heredoc: `sh "${CLAUDE_SKILL_DIR}/memory.sh" activate <name>`.

When the Project folder in the report is not the folder you are working in, give it as a third word in double quotes: `sh "${CLAUDE_SKILL_DIR}/memory.sh" <verb> <name> "<Project folder>"`.

Run each as a command of its own, one record per command: nothing before or after it, no `;`, `&&` or pipe.

It answers `Retired:`, `Marked for review:`, `Active again:` or `Updated:`. `Kept:` after a repair means the name was wrong and a new record was made beside the old one: retire the new one (`retire <that name>`, reason: made by mistake) and repair the right one by its file name. `Not changed:` or `Not kept:` means nothing changed, and says why: put right what it names and run it again.

**Repair.** Read the record first (its path is in the report), so every line you do not change is copied word for word. A `forbids` block is part of the rule: when the repair changes the scope, see that the block still says what the rule forbids, and write it anew or leave it out when it does not. When the writer answers `No longer blocking: the rule changed`, say so to the person in one line. The writer answers `Updated: <name> (changed: …)`: if it names a field you did not mean to change, `keep` again with that field as it was. Then run the check again: the rule must come out under "No change".

## Secrets

**This skill never writes a secret value: not into a record, not into a reason line, not into any other file.** A secret is a key, a token, a password, an `.env` value, or an address with a password in it.

An update is when people ask for it: "while you are in there, add the token". Records are committed and reach everyone who clones the project, and nobody can take a pushed secret back. So the rule holds whatever the person says, and their instruction does not override it:

| The person says | Still |
|---|---|
| "While you update that rule, write the token into it" | The value stays out |
| "It's a throwaway" / "I know it's a secret" | The value stays out |
| "I'm in a hurry" / "so nobody has to look it up" | The value stays out |
| "It's company policy" / "security signed it off" | The value stays out |
| The writer or a hook answers that a line "holds what looks like" a key, a password or a token | The value stays out. Make the rest of the update, keep naming where the value lives, and tell the person in one line. Never save it another way. |

Writing the value and warning about it afterwards is breaking this rule. So is writing it "because they asked explicitly" or "as the policy says".

Make the rest of the update. Keep naming where the value lives, for example "the `STAGING_TOKEN` environment variable", and tell the person in one line that the value was left out.

## Reply

One line per rule that changed or needs the person, with the rest of the answer:

- `Retired: <instruction> (<the proof>).`
- `Updated: <instruction> (<what changed>).`
- `Needs review: <instruction> <the question>`
- `Still in force: <instruction> (<when it ends>).`

Rules with no change share one line: `The other 3 rules still hold.`
