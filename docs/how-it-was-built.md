# How it was built

This page describes how the plugin was designed and developed: the tools, the workflow and the
division of responsibility between the developer and the AI tools. What the plugin does is in
[how-the-plugin-works.md](how-the-plugin-works.md); the step-by-step record of the work is in
`.worklog/`.

## Three tools, one decision-maker

- **[Claude Code](https://claude.com/claude-code)** did the engineering work: exploring Claude Code's
  own behaviour and the codebase, proposing technical approaches, writing the designs and plans,
  implementing, testing, reviewing code and keeping the documentation in line with the code.
- **[Superpowers](https://github.com/obra/superpowers)** by Jesse Vincent (Obra) gave that work its
  structure: brainstorming before building, a written design, a plan broken into small tasks,
  test-driven development, for three pieces of work subagent-driven implementation with a review
  after every task, and `writing-skills` for the skills (a failing scenario first, then the
  skill text).
- **ChatGPT** was an independent partner for brainstorming and architectural discussion. It helped
  evaluate Claude Code's proposals, challenge assumptions, explore alternatives, refine decisions and
  formulate the prompts that opened each next stage of development.

The architectural decisions were made by the developer. The AI tools proposed, argued, built and
verified; they did not set the direction.

## The workflow

The six jobs, and the cross-cutting secret protection, went through the same loop in outline. How
formal the build step was grew with the work (see step 4):

```mermaid
flowchart LR
    A["Claude Code<br/>investigates and<br/>proposes approaches"] --> B["Developer + ChatGPT<br/>evaluate, challenge,<br/>refine"]
    B --> C["Developer<br/>decides, in writing"]
    C --> D["Claude Code + Superpowers<br/>design → plan → TDD →<br/>review → measure"]
    D --> E["Pull request,<br/>reviewed and merged<br/>by the developer"]
    E -.-> A
```

1. **Investigate and propose.** Claude Code read the code as it stood, probed what Claude Code's hooks
   actually deliver, and set out two to four approaches with their trade-offs.
2. **Evaluate outside the build session.** The developer took those proposals to ChatGPT to test them
   against each other, look for missed alternatives and sharpen the principles behind them.
3. **Decide.** The developer brought back written decisions, often as principles rather than
   mechanisms: "Claude decides what to remember, while a dedicated deterministic component controls
   how memory is validated and persisted"; "the plugin enforces the user's decisions against Claude,
   not against the user"; "one authoritative, active representation of each piece of project
   knowledge within its applicable scope". Points that were not ready were explicitly parked.
4. **Build.** Tests came first throughout; the rest differed by piece of work. Jobs 1 and 2 were
   designed in the conversation and built directly. From job 3 on, Claude Code turned the decisions
   into a written design, and for all but job 4 into a task plan (`docs/superpowers/`). Three pieces
   (bringing the rules back, the secret check and job 5) were built by a helper agent per task with
   a review after each task. The rest were built in the main session: job 4 in one go, the routes
   work and job 6 with one review of the whole branch at the end. The one extension beyond the six
   jobs, the overview of what is kept (`/never-say-it-twice:rules`), went the same way: a short
   design, a plan, built in the main session, one review of the branch.
5. **Measure.** Skills and hooks were tested through headless Claude on a throwaway project, with
   only this plugin loaded and nothing of the developer's own setup. The test rig pre-allows the
   common tools, which a judge's machine does not, so each skill also has scenarios under default
   permissions. Results,
   including failures and runs that went both ways, were written into [testing.md](testing.md).
6. **Merge.** Each job ended in a pull request that the developer reviewed and merged.

## What this way of working gave

- **Principles that held across jobs.** Decisions taken early (separate orchestration from
  intelligence, prefer deterministic code wherever it can do the job, keep project memory versioned
  with the code) became the repository's `CLAUDE.md` and shaped every later job.
- **Pushback in both directions.** Claude Code was invited to challenge the developer's assumptions
  and did, with evidence; the developer overruled it where they had reasons. A second model outside
  the build session made it easier to see when a proposal was only the first plausible idea.
- **Honest limits.** Because the behaviours that depend on Claude's judgment were measured in real
  runs, the documentation says what was seen, how often, and what was not tried or not measured,
  instead of what was hoped.

The result is human-driven architecture supported by AI-assisted engineering, not autonomous
development.
