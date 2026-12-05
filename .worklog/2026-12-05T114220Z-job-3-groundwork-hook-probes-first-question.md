# Bring the rules back: groundwork, hook probes, first question

- **Their words:**

  `/superpowers:brainstorming` followed by [pasted: the handoff brief for the next job, "bring the rules back": where the plugin stands, what job 2 left ready, the agreed design principles (hooks decide when, scripts do the plain checks, skills guide the judgment; validate before loading; awareness is not retrieval; enforcement stays separate), what holds from the earlier jobs, what is known and how well, acceptance criteria, development workflow, the parked list and environment constraints; about 150 lines]

- **What I did:**
  - I read `README.md`, both skills (`remember`, `recheck`), `check_rules.py`, the test rig in `tests/`, `try-plugin` and my memory notes for this project.
  - I checked the working folder: it is clean, so no work log entry from the previous handoff is left untracked.
  - I built a throwaway probe plugin in the session scratchpad (outside the repo) and ran it through headless Claude with the same options `try-plugin` uses, to check the hook facts the brief marked "from the docs only". Found by running it on CLI 2.1.337:
    - A plugin's hooks run under default permissions with no approval, also in headless runs. `CLAUDE_PROJECT_DIR`, `CLAUDE_PLUGIN_ROOT` and `CLAUDE_PLUGIN_DATA` are set, the hook runs in the project folder, and JSON arrives on stdin.
    - What a `SessionStart` hook prints reaches Claude (plain text or the JSON form). `--continue` fires it again with source `resume`, same session id, earlier context still there.
    - What a `UserPromptSubmit` hook prints reaches Claude before it answers, and the hook gets the prompt text.
    - Context a `PreToolUse` hook adds arrives together with the tool's result, so after a Write has already happened. On a Read it arrives in time for the next step.
    - A helper agent started inside the session does not see the session-start or prompt context, but the tool hooks fire for its tool calls.
  - A helper agent (claude-code-guide) looked up the hooks, plugins and memory reference pages and reported the documented facts: matcher values, the 10,000-character cap on injected context, exit codes, the event list, what the docs leave unsaid.
  - I wrote back what I understood, the findings, and one question: whether this iteration gives the record a way to say "this rule is for a task", or leaves task rules loading at session start.
  - I saved one memory note with the verified hook facts.

- **Files changed:** none in the repo besides this entry. The probe lives in the scratchpad.

- **Where it stands:** waiting for them. Nothing is designed or built yet; the approaches come after their answer.
