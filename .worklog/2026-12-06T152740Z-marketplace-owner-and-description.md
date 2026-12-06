**Their words:**

> let's fill in @.claude-plugin/marketplace.json with actuall values where needed

**What I did:**

- I replaced the placeholder owner name in `.claude-plugin/marketplace.json` with the repo's git user name, and left out an email.
- I replaced the placeholder description ("My entry for the Never say it twice challenge.") with a one-line summary taken from `docs/how-the-plugin-works.md`. I also put it in `solution/.claude-plugin/plugin.json`, which had the same placeholder, so the two match.
- I left the plugin name and `source` as they were, and checked that both files still parse as JSON.

**Files changed:** `.claude-plugin/marketplace.json`, `solution/.claude-plugin/plugin.json`

**Where it stands:** Done, not committed.
