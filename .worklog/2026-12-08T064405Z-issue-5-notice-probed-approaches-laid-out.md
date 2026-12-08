# Issue #5: the retirement notice, probed and approaches laid out

**Their words:**

> /superpowers:brainstorming All six jobs are implemented and the submission README is ready.
>
> Let's address the remaining issue #5:
>
> https://github.com/giorgi-a-dev/never-say-it-twice/issues/5
>
> The retirement mechanism itself works, but notifying the user currently depends on Claude following an instruction. This has proved unreliable, including both expire runs during the final Job 6 evaluation.
>
> We want the notification to be delivered deterministically, without relying on Claude's judgment or its final response.
>
> Read the issue and investigate the relevant implementation and Claude Code hook capabilities. Preserve the existing retirement behavior, secret protection and contextual delivery mechanisms.
>
> Avoid duplicate notifications, unnecessary output and additional model calls.
>
> Keep the change small and focused. Verify the platform behavior before committing to an approach, and present your findings and recommendation before implementation.
>
> Do not introduce unrelated changes.

**What I did:**

- I read issue #5, the session-start path in `solution/hooks/hook.py`, `changes_text` in `solution/scripts/recall.py`, the second retirement path in `enforced` (a blocking rule found ended at a tool call), the `expire` scenario and the rig's checker, and the places in the docs and the design that describe the notice.
- A helper agent read the current Claude Code hooks docs about `systemMessage` and reported what they state and what they leave open.
- I built a throwaway probe plugin in the scratch folder (outside the repo) and ran it headless and, through tmux, in an interactive terminal. Found: a hook's `systemMessage` is shown to the person and not to the model; from session start it shows live only on a fresh start and after a compaction, not on resume and not live after `/clear`; from the prompt, tool and stop hooks it shows every time, and in a headless stream-json run those give an `informational` line while session start gives none.
- I added these probed facts to my memory file of hook facts.
- I laid out three approaches for the person with a recommendation (hold the notice at session start, show it from the prompt hook at their next message). Nothing in the plugin, tests or docs was changed.

**Files changed:**

- `.worklog/2026-12-08T064405Z-issue-5-notice-probed-approaches-laid-out.md` (this entry)
- none in the repo otherwise; my memory folder outside the repo got the probed facts

**Where it stands:** waiting for them: they pick an approach, and say whether the tool-call retirement path is in scope. Then the short design, their approval, and the plan.
