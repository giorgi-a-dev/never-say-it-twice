# Job 2: read-back, the branch-merge finding, and who changes the files

**Their words:**

> /effort max

(A command they ran in Claude Code itself, not a message to me.)

> /superpowers:brainstorming We're building the never-say-it-twice plugin (hackathon, deadline Wed 9 Dec 09:00 CET, main is scored).
>
> Read `README.md` for the six jobs, then `solution/skills/remember/` and `tests/` for what exists.
>
> **Done and merged:** the `remember` skill (job 1, saving half). It writes one YAML record per rule to `.project-memory/rules/<id>.yaml` with id, instruction, reason, scope, author, created, status and a typed expiration (`none | date | branch_merged | semantic | human`). Retired records move to `.project-memory/retired/`. `tests/scenarios.sh` runs 16 scenarios through headless Claude; all pass.
>
> **Next: Job 2 — Know when a rule stops applying.**
>
> Build a second skill responsible for validating, updating and retiring existing rules.
>
> Agreed design:
>
> - Three states: `active`, `needs-review`, `retired`. A rule in `needs-review` still applies.
> - A script inside the skill performs deterministic checks: date reached, branch merged, and scope paths still exist.
> - Each condition check returns `met`, `not met`, or `can't tell`. A confirmed expiration retires the rule. Unverifiable conditions and missing scope paths move the rule to `needs-review`.
> - Retire a rule only when there is sufficient evidence that its expiration condition has been met. Missing branches or paths alone are not proof of expiration.
> - Claude handles semantic validation: confirm, update, retire, or ask the user. For human-dependent conditions, ask the user when the rule is about to matter.
> - The deterministic validation script must be independent of its invocation mechanism, so it can be called by the skill or by future hooks.
> - Preserve compatibility with the existing memory format and follow its established conventions.
> - Never persist secrets, including during rule updates.
>
> **Development workflow:**
>
> Use `/superpowers:writing-skills`.&#x20;
>
> Open a pull request when done; I merge it.
>
> **Open points — do not solve unasked:**
>
> - Nothing brings records back at the start of a later session yet.
> - The controller question (session-start skill vs hooks) is parked.
> - Issue #1: back the no-secrets rule with a code check.
> - Untested: a remark made deep into a long session.
>
> **Environment constraints:** Node are not installed on this machine; Python 3 and jq is available.

**What I did:**

- The brainstorming skill was loaded by their command, and I followed it: read first, then play back, then ask.
- I read `README.md`, the `remember` skill and its `facts.sh`, the four files in `tests/`, `check`, `try-plugin`, both plugin manifests, the earlier work log entries and my saved notes from yesterday.
- One shell command that printed all the log entries at once was refused by the permission check, so I read the entries one by one instead.
- I checked which tools are installed here: Python 3.10 (PyYAML happens to be installed), jq, git 2.34, `gh` and `claude`. A `node` file is on the path but does not start, which matches what they said.
- I built a throwaway copy of the test project in a scratch folder and tried each kind of merge to see what git reports. Findings: a branch with no commits of its own already counts as merged by git's usual test; a fast-forward merge leaves no merge commit, only an entry in main's local reflog naming the branch; a merge commit still names the branch after the branch is deleted; a squash merge never looks merged.
- I played their request back, reported three findings (the branch-merge one, that `remember` already retires a rule when the person says its condition is met and I would leave it untouched, and that with nothing loading rules into a session yet the new skill can only run when called by name or asked for), and asked one decision: whether the script applies the conclusive results itself or only reports them for Claude to apply. I recommended the script applying them.
- I saved two short notes for later sessions: what is installed on this machine, and that they list open points with "do not solve unasked".
- I built nothing and ran no helper agents this turn.

**Files changed:** none (only this log entry).

**Where it stands:** waiting for them. I need their pick on who changes the files, and any correction to my read-back, before I write the short design for their approval.
