# Start with one skill

**Their words:**

> [pasted: part of my previous reply, the headless agent returning a draft record, about 9 lines]
>
> ---
> I don't like this for now. let's imagine slighly different scenario. We have a skill with a description what nudges it's use when the prompt from the user needs to be evaluated if it's a rule kind of thing to remember or not. The skill interveins and if classifies the prompt something to turn into rule, saves it in records. What do you think, can we create only one skill of this kind to start with ? with /superpowers:writing-skills ?

**What I did:**

- I dropped the headless agent idea for now, as they asked.
- I agreed that one skill is a good first step, and said plainly where I expect it to be weak: a description alone may not trigger it for a remark made in the middle of other work. I proposed we measure that rather than argue it.
- I wrote out a short design for the one skill: its name, when it triggers, what it does, the record format, and where records go. My call was to store records in the project's `.claude/rules/` folder so Claude Code loads them in later sessions without a hook. I said two details of that are not confirmed yet.
- I did not start the writing-skills skill yet: they asked what I think, and where the records go needed their yes first.
- I built nothing and ran no helper agents this turn.

**Files changed:** none (only this log entry).

**Where it stands:** waiting for them to approve the short design. On their yes I start writing-skills and build the one skill.
