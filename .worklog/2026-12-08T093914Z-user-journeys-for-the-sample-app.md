# User journeys for trying the plugin on the sample app

**Their words:**

> All 6 jobs the challenge requested are now down together with GitHub issues. Check the readme for refresher of what the challenge was asking - https://github.com/proxify-hackathons/never-say-it-twice-starter/blob/main/README.md - and give me some user journeys/use cases which could potentially best show the capabilities of the plugin which I'm gonna try to follow on a sample app in a sibling folder "[removed]"

(They interrupted that request, added the sample app's folder as a working directory with `/add-dir`, and then wrote:)

> go ahead

**What I did:**

- I read the challenge README from GitHub with `gh`, the plugin's `docs/how-the-plugin-works.md`, and the sample app (a task tracker: .NET backend, React frontend), its kept records and its settings. I changed nothing in the sample app.
- I wrote eight journeys in my reply, one or more per job, with the words to type and what to expect on that app.
- I ran the plugin's sweep (dry run) and start text against the sample app, and probed the secret detector with made-up values. Found: a record there, `github-cli.yaml`, holds a value its own text calls a password in `blocking_reason`, and the detector does not find it. The phrasing "the password here - <value>" is missed; "the password is <value>" and "password: <value>" are caught. I told them and fixed nothing.
- Found: the sample app's `.claude/settings.json` enables a copy of the plugin installed from the marketplace on 2026-12-07, 10 commits behind `main` (it lacks pull request #12). I did not check whether `./try-plugin` then loads both copies.
- Found: this shell has no .NET SDK, so the backend cannot be built here; Node now works. I updated my memory note about the machine's tools.

**Files changed:** none in the repo besides this entry. Outside it: my memory note `build-machine-tools.md`.

**Where it stands:** done. The missed password phrasing and the old installed copy are theirs to decide on; nothing was changed for either.
