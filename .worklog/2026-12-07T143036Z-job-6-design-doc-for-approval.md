# Job 6: design doc ready for approval

**Their words:**

None since my last entry. A helper agent's report arrived in between; that is not a message from them.

**What I did:**

- The helper agent that read the design doc as a builder reported six open questions: whether `unblock` is for good, whether a matching command of a rule not yet given is held, whether a marker made in the same step counts as "given", what `keep` does with a blocking record sent without its form, whether naming a rule's whole scope counts as naming a target, and whether a rule with a missing scope path still blocks.
- I settled all six in the doc. One rests on their own words ("permanently downgrade"): a rule set back to a reminder gets `blocking: off` and is not escalated again by the hook. The other five are my calls and are marked so in the doc.
- I committed the design doc together with the work-log entries of this job, on the branch `stop-rule-being-broken`. Nothing is pushed.

**Files changed:**

- `docs/superpowers/specs/2026-12-07-stop-rule-being-broken-design.md`
- `.worklog/` (this entry; the earlier untracked entries are in the same commit)

**Where it stands:** waiting for them: the design doc needs their approval before I write the plan. No plugin code is written.
