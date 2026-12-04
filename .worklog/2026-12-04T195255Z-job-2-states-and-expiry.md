# Job 2: rule states and expiry conditions

**Their words:**

> We need our files, not to confuse with native claude features.
> Here are some rules I want to enforce:
> I would introduce three possible rule states rather than simply active and expired.I would introduce three possible rule states rather than simply active and expired: Active, Needs review, Retired. 
>
> [pasted: how a rule is resolved (retire at once on a deterministic condition; for an ambiguous one Claude confirms, updates, retires or asks; the rule stays applicable until resolved), about 8 lines]
>
> The important architectural decision is to capture the invalidation condition when the rule is first recorded, rather than trying to rediscover it in subsequent sessions.
>
> [pasted: four types of invalidation condition (time-based, repository-based, code-based, external or human-dependent) with an example and a way to verify each, and a note to give Claude only the checks that need reasoning, about 12 lines]
>
> Representing the expiration condition: 
>
> [pasted: an example remark, "Don't modify the checkout page until the redesign is merged", about 3 lines]
>
>  could produce something conceptually like this:
>
> [pasted: an example record in YAML with id, instruction, reason, scope, status and a branch_merged expiration, about 10 lines]
>
> Alternatively, for a condition that cannot be expressed deterministically:
>
> [pasted: an example semantic expiration in YAML with a condition and related paths, about 5 lines]
>
> Then the evaluation of these conditions is the job for another skill I think

**What I did:**

- I took their decisions as settled: our own files rather than Claude Code's rules folder, three states, the ending condition captured when the rule is recorded, four condition types, and plain code for the checks that don't need reasoning.
- I proposed six additions: a check can also answer "can't tell", which goes to needs review; the branch has to be named for real when the rule is recorded; every rule gets a check that its paths still exist; human conditions are asked about when the rule is about to matter; retired records move to their own folder; ids are names, not numbers.
- I proposed a folder for the records and an updated record layout with author and date added.
- I agreed evaluation is a second skill, with a script inside it for the plain checks, and said that nothing in a person's message will trigger it, which matters for the controller question they parked.
- I built nothing and ran no helper agents this turn.

**Files changed:** none (only this log entry).

**Where it stands:** waiting for them. I asked whether to build the `remember` skill now with this record layout, or go through jobs 3 to 6 on paper first.
