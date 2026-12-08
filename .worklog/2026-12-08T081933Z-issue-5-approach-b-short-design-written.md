# Issue #5: approach B picked, the short design written

**Their words:**

> Let's proceed with **Approach B — hold the notification and deliver it at the user's next message**.
>
> Consistency across session types is more important than displaying the notification immediately at startup.
>
> ## Agreed decisions
>
> - Retirement itself happens immediately, as it does today. Only the user notification is deferred.
> - Store only pending retired rule IDs in the session state. If multiple retirement events occur before the next user message, accumulate them rather than overwrite them.
> - Deliver pending notifications through `systemMessage` in the prompt hook, reconstructing them from the retired records and applying existing secret protection.
> - Include the tool-call retirement path. When a rule is retired during a tool call, notify the user immediately through `systemMessage`.
> - Preserve Claude's awareness of retired rules through the existing contextual delivery mechanism.
>
> ## Notification wording
>
> Instead of telling Claude "the person has been shown this; do not repeat it", use something like:
>
> > Retirement notifications are handled by the plugin. Do not announce them separately.
>
> This is more accurate because the notification may still be pending when the session-start hook executes.
>
> ## Other considerations
>
> - Avoid duplicate notifications and unnecessary output.
> - Document the limitations of headless output modes. Distinguish successful hook emission from actual user-visible delivery.
> - Leave the "records were cleaned" and "Now blocked" notifications unchanged for now.
> - Preserve the existing retirement behavior, secret protection and rule delivery mechanisms.
>
> Keep the change small and focused. Proceed with our established Superpowers development workflow, update the relevant documentation and open a PR for me to merge.
>
> Do not introduce unrelated changes.

(The whole message arrived as pasted text.)

**What I did:**

- I read how the check places a retired record, how a handed-over rule is checked for secrets, and how the session's state folder is cleared, to fit the decisions to the code.
- I looked at the hook inputs from my earlier probe: `/clear` starts a new session id, resume and compaction keep it.
- I ran one more headless probe with the throwaway plugin in the scratch folder: a prompt-hook answer that is only a `systemMessage` is delivered; a refusal can carry a `systemMessage` in the same answer; a `systemMessage` from a helper agent's tool call gave no delivery line.
- I made the branch `show-retirement-notice` and wrote the short design, `docs/superpowers/specs/2026-12-08-show-retirement-notice-design.md`, with the person's decisions as they gave them and five calls of my own marked for them to check.
- I committed the design and the two work log entries of today on that branch. Nothing in the plugin, the tests or the other docs was changed.
- I added the new probed facts to my memory file of hook facts.

**Files changed:**

- `docs/superpowers/specs/2026-12-08-show-retirement-notice-design.md` (new)
- `.worklog/2026-12-08T064405Z-issue-5-notice-probed-approaches-laid-out.md` (committed; written in my last reply)
- `.worklog/2026-12-08T081933Z-issue-5-approach-b-short-design-written.md` (this entry)

**Where it stands:** waiting for them: the short design needs their approval before the plan and the build. Not pushed; no pull request yet.
