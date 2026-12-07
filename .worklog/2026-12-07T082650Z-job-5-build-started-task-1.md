# Job 5: the build started, task 1 with a helper agent

- **Their words:**

  > Go with subagent-driven

- **What I did:**
  - I committed the design, the plan and the seven work log entries that were untracked (task 0 of the plan), as `49b908c`.
  - I set up the plan's scratch folder (git-ignored, under `.superpowers/sdd/`) with a ledger, a file of constraints for every helper agent, and the working rules for implementers and reviewers.
  - I went through the plan once for tasks that contradict each other. One finding, in task 5: it asks for a plain `find` and also for a two-second limit, which a portable shell cannot do without a scratch file. I settled it myself: a depth limit instead of the time limit. The design leaves the bounds of that search to the builder.
  - I started a helper agent (Opus) on task 1, the writer filing the earlier version of a changed rule. It is still running; I do not know its result yet.

- **Files changed:** this entry. The commit `49b908c` holds the design, the plan and the earlier entries.

- **Where it stands:** not finished: task 1 of 8 is being built; its review and tasks 2 to 8 follow.
