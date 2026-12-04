# Architecture: skills and controller, or hooks

**Their words:**

> I think before jumping into these kind of questions we need to settle how are we going to move forward with this. The way I see this is that we need multiple skills which we delegate some specific work to, we need persistance into structured files to keep rules in a consistant format along with what the rule is and what expires it for instance, also who is the author of that rule. I also think it could be helpful if we'd have  one controller kind of skill which loads with session start (with a pertaining hook) and which is responsible to help invoke other skills as needed, rather than relying on Claude Code always finding the right skill based on their frontmatter descriptions. Feel free to challenege any of my assumptions and push back as you see needed

**What I did:**

- I started three helper agents to read the Claude Code docs (hooks reference, memory page, plugin and skills reference) and report back what hooks, rules and plugin skills can do. Some of what they reported came from summaries of long pages, not the exact text, so a few details still need confirming when we build.
- I agreed with two of their points: structured files for rules, and not relying on skill descriptions to trigger the right skill.
- I pushed back on three: the controller should be hooks rather than a skill, there should be few skills rather than many, and one small command should be the only thing that writes the rule files.
- I laid out three ways to build it (skills with a controller, hooks with one writer command and a few skills, a separate memory-keeper model call) and recommended the second.
- I built nothing.

**Files changed:** none (only this log entry).

**Where it stands:** waiting for them to pick one of the three ways, or to argue with my pushback.
