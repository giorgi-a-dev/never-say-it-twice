**Their words:**

> plugin also should say something about ensuring secrets are not leaked

**What I did:**

- I read the "Never a secret" section of `docs/how-the-plugin-works.md` so the wording would promise no more than the check does.
- I added this sentence to the description in both `.claude-plugin/marketplace.json` and `solution/.claude-plugin/plugin.json`: "Secrets it detects are kept out of that memory and out of CLAUDE.md, so they are not committed with the project." I checked that both files still parse as JSON.

**Files changed:** `.claude-plugin/marketplace.json`, `solution/.claude-plugin/plugin.json`

**Where it stands:** Done, not committed.
