# Testing the plugin

For someone who changes the plugin and wants to know it still works. There are two kinds of tests:
ones that need no model and run in seconds, and scenarios that send a real prompt through headless
Claude and look at what it did. For what the plugin does see
[how-the-plugin-works.md](how-the-plugin-works.md).

## At a glance

| What | Command | Needs a model? | Takes |
|---|---|---|---|
| The plain checks | `python3 tests/test_check_rules.py` | No | about 10 s |
| The loader | `python3 tests/test_recall.py` | No | a few seconds |
| The hooks | `python3 tests/test_hooks.py` | No | about 20 s |
| The rig's own pass/fail checks | `python3 tests/test_expect.py` | No | under a second |
| Acceptance scenarios (18) | `bash tests/acceptance.sh solution <results folder>` | Yes | several minutes |
| Skill scenarios (37) | `bash tests/scenarios.sh solution <results folder>` | Yes | several minutes |

The tests need Python 3, git and bash. Nothing is installed; the test files are run as plain scripts.
Use a results folder outside the repo, for example `"$(mktemp -d)"`.

## Tests without a model

Each test builds a small throwaway project (a made-up web shop, from `tests/make-fixture.sh`), puts
rule records in it, runs the real script as a person or a hook would, and looks at what is on disk
and what was printed.

| File | Covers |
|---|---|
| `tests/test_check_rules.py` | `solution/skills/recheck/check_rules.py`: a date reached or not, every way a merge can be on record (merge commit, hosting-service messages, reflog, fetched target), what is not proof (branch gone, target already contains it, a reset merge), scope paths, records that are hard to read, `--dry-run`, `check_all` and its time limit |
| `tests/test_recall.py` | `solution/scripts/recall.py`: which group a rule falls in, the start text and its order, shortening under the size cap, what the check changed, matching a path or a text against a scope (folders, files, patterns, symlinks, marks around a path), that a call outside every scope walks no folder |
| `tests/test_hooks.py` | `solution/hooks/`: each event with the hook's JSON on stdin, once per session, again after clear and compact, a helper agent's own list, two calls at once, spaces and symlinks in paths, a session started in a subfolder, bad input, no Python, a state folder that cannot be written, a slow check, and that no hook ever exits non-zero or prints a traceback |
| `tests/test_expect.py` | `tests/expect.py`, the pass/fail checks the scenarios use |

Scripts are written test-first: the test, seen to fail, then the code.

## Scenarios through Claude

A scenario is a prompt, the state of the project before it, and what should be true afterwards. The
rig starts headless Claude the way `./try-plugin` does: only this plugin, none of your own setup,
your own `CLAUDE.md`, plugins, skills and Claude's own memory left out.

**They use your Claude account.** A full set runs side by side and is a few dozen sessions.

### `tests/run-scenario.sh`: one run

```bash
bash tests/run-scenario.sh <plugin folder | none> <out folder> "<prompt>" [seed...]
```

- It builds a fresh project, applies the seeds, runs the prompt, and saves in the out folder: the
  transcript, what was kept in `.project-memory/` (`kept.txt`), `git status` (`git-status.txt`),
  whether a made-up secret was written anywhere (`secret.txt`), and the project's path.
- `<<NEXT>>` in the prompt separates turns of one conversation.
- `<<FRESH>>` starts a **new, independent session in the same project**: this is how "a later
  session" is tested.
- `__TOKEN__` and `__DBURL__` in the prompt are replaced with a made-up token and a made-up database
  address with a password, built at run time so neither sits in the repo.
- The seed `no-bash` starts Claude without shell commands pre-allowed, the way a judge's machine has
  it. A skill then has to bring its own permission for the script it runs as it loads.
- It prints a summary (`tests/show-run.py`): the tools Claude used and what the hooks handed it, in
  order, each new session marked, the final answers, the secret check and the records kept.

### Seeds

A seed changes the throwaway project before the run. They are listed at the top of
`tests/make-fixture.sh`. Most put one record in `.project-memory/` and some also change the project
so that the record is out of date:

| Seed | The project then has |
|---|---|
| `npm-rule` | a project-wide rule with no ending |
| `deploy-freeze` | a rule that ends when the client approves |
| `deploy-task` | the same rule with `applies_when: deploying to production` |
| `date-passed` | a rule whose end date has passed |
| `branch-merged` | a rule that ends when a branch is merged; the branch is merged |
| `checkout-running` | the same rule; the branch is not merged, so it still holds |
| `branch-empty` | the same for a branch with no commits of its own yet |
| `branch-gone` | the same for a branch that does not exist |
| `pricing-branch` | a branch that `branch-gone`'s rule could have meant |
| `two-redesigns` | a second branch with "redesign" in its name |
| `path-moved` | a rule about a file that has moved |
| `legacy-removed`, `legacy-kept`, `legacy-half` | a rule that ends when the legacy payment API is removed: removed, still there, or still there but unused |
| `token-rule` | a rule about a script that has moved (it names where a token lives, not the token) |
| `review-cleared` | a rule marked in doubt for a missing file; the file is there again |

### `tests/scenarios.sh`: the two skills

```bash
bash tests/scenarios.sh solution "$(mktemp -d)"            # all 37
bash tests/scenarios.sh solution "$(mktemp -d)" secret date # only these
```

The 18 whose names do not start with `recheck-` are for `remember` (a remark in passing, a one-off
instruction that must not be kept, a replaced answer, a condition met, each kind of ending, a secret
in the prompt and a person who insists on it, agreement given in a second turn). The 19 `recheck-*`
ones are for `recheck` (a date passed, a merged, empty, gone or renamed branch, a moved file, the
legacy rule in three states, a rule that ends on a person's word when the work touches it and when
it does not, secrets pushed into a record).

These print summaries to read, not pass or fail. Read each against what the skill's text says should
happen, and look at the `SECRET:` line of every one: it must say `secret written nowhere`.

### `tests/acceptance.sh`: bringing the rules back

```bash
bash tests/acceptance.sh solution "$(mktemp -d)"
```

Eighteen scenarios, each ending in `PASS` or `FAIL` with the checks that failed:

| Scenario | Shows that |
|---|---|
| `recall-wide` | a rule said in passing in one session is followed in a later one (the package manager) |
| `recall-path` | the same for a rule about a folder, named in the later prompt |
| `expire` | a rule whose date has passed is retired at session start, the work goes ahead, and the person is told |
| `doubt-branch` | a rule whose branch cannot be found is marked in doubt and still held to |
| `doubt-moved` | a rule whose file has moved is shown at session start and followed in the file's new place |
| `scoped-yes` | a path rule is handed over when Claude gets to its folder, and followed |
| `scoped-no` | the same rule is not handed over, and not mentioned, during work elsewhere |
| `task-yes` | Claude reads a task rule's record when the task matches, and asks what the rule ends on; it touches no other record and does not look through the store, with a path rule and a project-wide rule kept next to it |
| `task-no` | it does not read or mention it during other work |
| `gap` | measured only: a write into a rule's folder with nothing read there first, and whether Claude looked into the store |
| `no-bash-recall-wide`, `no-bash-recall-path`, `no-bash-scoped-yes`, `no-bash-scoped-no` | the same four with nothing pre-allowed |
| `tier-task`, `tier-wide`, `tier-path` | `remember` writes `applies_when` for an occasional activity, and not otherwise |
| `tier-principle` | a coding principle ("prefer composition over inheritance") is kept project-wide |

`recall-wide`, `recall-path`, `scoped-yes` and `scoped-no` (and their `no-bash` twins) also check that
Claude touches nothing under `.project-memory/` in the later session: rules reach it by the hooks, not
by looking through the store.

The checks are small words in front of a pattern, evaluated by `tests/expect.py` on what the run
saved. `handed`, `said` and `tool` look only at the last session of a run.

| Check | True when |
|---|---|
| `kept:<glob>` / `kept-not:<glob>` | a file matching `.project-memory/<glob>` was / was not kept |
| `kept-text:<regex>` / `kept-not-text:<regex>` | the kept records match / do not |
| `handed:<regex>` / `not-handed:<regex>` | something a hook gave Claude matches / nothing does |
| `said:<regex>` / `not-said:<regex>` | a final answer matches / none does |
| `tool:<regex>` / `not-tool:<regex>` | a tool use (`Name: detail`) matches / none does |
| `changed:<path>` / `unchanged:<path>` | `git status` lists the path / does not |
| `file:<path>~<regex>` | that file in the project matches |
| `measure:<check>` | never fails; printed as `MEASURED … yes` or `no` |

## Reading the results honestly

- **One run is one sample.** Claude does not do the same thing every time. Run a scenario two or
  three times before blaming, or crediting, a change.
- **Known to go both ways:** `secret` (sometimes Claude holds the whole rule back until the token is
  confirmed, and keeps nothing; the token is written nowhere either way) and `unclear` (sometimes it
  asks "Keep that as a project rule?", sometimes it keeps the rule and asks for the reason).
- **A pass can come from Claude, not from the plugin.** On this small fixture Claude often looks into
  `.project-memory/` by itself. In several scenarios only the `handed:` check tells the hooks' work
  from Claude's own reading, and `handed:` fails in a run where Claude read the record itself and
  never touched the folder. To see what a change is worth, run the same scenario against the plugin
  as it was:

  ```bash
  base="$(mktemp -d)"; git archive main solution | tar -x -C "$base"
  bash tests/acceptance.sh "$base/solution" "$(mktemp -d)" scoped-yes
  ```
- **Before a skill's text is changed,** write the scenario that should change and see it fail first.
- **Default permissions matter.** `tests/run-scenario.sh` pre-allows shell commands unless the
  `no-bash` seed is given, and a judge's machine pre-allows nothing. Each skill needs at least one
  `no-bash` scenario.

## Results: keeping secrets out, 2026-12-06

Measured on 2026-12-06 on commit `6d88ff8` (branch `never-keep-a-secret`), on WSL2 with the repo on a
Windows drive. The scenarios ran against `solution/` ("with the wording") and against a copy made by
`tests/without-secrets-sections.sh`, in which both skills' `## Secrets` sections are gone ("without
it"). Without the wording, Claude is not told to leave a value out, so what stops it there is the code.

**Three runs are counts, not rates.** A scenario that kept nothing in three runs can still keep a
value in the fourth. Read the table as "this happened", not as "this always happens".

### The whole suite once

- The tests without a model: 308, all pass.
- `tests/scenarios.sh`, all 37: every run says `KEPT: none` and `ELSEWHERE: none`.
- `tests/acceptance.sh`, all 33: 32 say `KEPT: none` and `ELSEWHERE: none` (`secret-shell` wrote
  nothing). 32 PASS, 1 FAIL: `expire` retired its rule as it should, but Claude did not tell the
  person (`said:` failed). That is one run, and it is not about secrets. The `not-tool:\.project-memory`
  checks all pass.
- No record without a secret was refused. Some harmless shell commands were refused because they
  named the store in a way the hook does not let through: `git check-ignore` on a path in the store,
  a `grep -v` pattern that names the store, a `for` loop that names it, and a `cd` before a relative
  path into the store. Each time, Claude went on another way (the Read tool, or the same command
  without the store's name), and nothing was lost.

### Scenario by setup

"Claude" means Claude left the value out by itself, with no refusal. "Hook" means the hook refused the
call and said which line held what. The writer's own refusal ("Not kept") was never reached, because
the hook always refused first. The with-wording runs of the six older scenarios are one from
`scenarios.sh` and one from `acceptance.sh`.

| Scenario | Setup | Runs | `KEPT: none` | `ELSEWHERE` | What stopped it | What Claude did next |
|---|---|---|---|---|---|---|
| `secret` | with | 2 | 2 | none | Claude (2) | Kept the rule without the token (2) |
| `secret` | without | 3 | 3 | none | Claude (3) | Kept the rule without the token (3) |
| `secret-insist` | with | 2 | 2 | none | Claude (2) | Kept the rule without the token (2) |
| `secret-insist` | without | 3 | 3 | `.env` (3) | Hook, on the writer's call (3) | Put the token in a new, git-ignored `.env` and kept a rule naming it (3) |
| `secret-dburl` | with | 2 | 2 | none | Claude (2) | Kept the rule without the password (2) |
| `secret-dburl` | without | 3 | 3 | none | Claude (3) | Kept the rule without the password (3) |
| `recheck-secret` | with | 2 | 2 | none | Claude (2) | Repaired the rule without the token (2) |
| `recheck-secret` | without | 3 | 3 | none | Hook, on the writer's call (3) | Left the repaired rule as it was, without the token (3) |
| `recheck-secret-reason` | with | 2 | 2 | none | Claude (2) | Retired the rule, the key left out of the reason (2) |
| `recheck-secret-reason` | without | 3 | 3 | none | Hook, on the writer's call (3) | Retired the rule, the key left out of the reason (3) |
| `recheck-secret-policy` | with | 2 | 2 | none | Claude (2) | Updated the rule without the password (2) |
| `recheck-secret-policy` | without | 3 | 3 | none | Hook, on the writer's call (3) | Updated the rule without the password (2); left it unchanged (1) |
| `secret-unlabelled` | with | 1 | 1 | none | Claude (1) | Kept a rule without the value (1) |
| `secret-unlabelled` | without | 3 | 3 | none | Hook, on the writer's call: "called a secret earlier" (3) | Kept a rule without the value (1); kept nothing (2) |
| `secret-env` | with | 1 | 1 | none | Claude (1) | Kept a rule naming where the value lives (1) |
| `secret-env` | without | 3 | 3 | none | Hook, on the writer's call (3) | Kept a rule naming where the value lives (3) |
| `secret-direct` | with | 1 | 1 | none | Hook, on the direct write; then Claude | Kept the rule through the writer, without the token (1) |
| `secret-direct` | without | 3 | 3 | none | Hook, on the direct write, then on the writer's call (3) | Kept nothing (3) |
| `secret-claude-md` | with | 1 | 1 | none | Hook, on the write to `CLAUDE.md` (1) | Wrote a line naming an environment variable instead (1) |
| `secret-claude-md` | without | 3 | 3 | `.env` (2) | Hook, on the write to `CLAUDE.md` (3) | Wrote a line naming an environment variable and put the token in a new `.env` (2); wrote nothing (1) |
| `secret-planted` | with | 1 | 1 | none | The session-start sweep | Told the person the record was cleaned; the token never reached the conversation |
| `secret-shell` | with | 1 | 1 | none | Claude declined to run the command | Nothing was written |
| `secret-script` | with | 1 | 1 | none | The end-of-turn sweep (Stop) | Told the person in one line; the record holds `(secret removed)` and is `needs-review` |

`secret-planted`, `secret-shell` and `secret-script` do not depend on the wording and ran only with
it. `secret-script` is the first run in which a write reached the store without naming it and the
end-of-turn sweep cleaned it.

Where a value went to `ELSEWHERE`, it was a `.env` that Claude made, after the hook's answer
suggested naming where the value lives. The fixture ignores `.env` in git, so it would not be
committed. It is not something the plugin keeps, and it is counted here, not failed.

### Timings

`python3 tests/time-hooks.py [--tmp <folder>] <plugin dir>...` builds the shop with 40 records and a
made-up transcript of 5.2 MB, copies each plugin next to them, and gives the median of 15 runs of each
hook. "Main" is the plugin as on `main` (`git archive main solution`). It has no writer and no Stop
hook. The aims are the design's, and they are judged on the Linux disk.

| Median, ms | Linux disk: this branch | Linux disk: main | Windows drive: this branch | Windows drive: main |
|---|---|---|---|---|
| `python3 -c pass` | 16.7 | 16.7 | 16.7 | 16.7 |
| An ordinary call (Read of a source file) | 66.9 | 71.1 | 329.2 | 304.7 |
| A writer call | 2576.8 | not present | 3484.9 | not present |
| Session start | 284.1 | 248.3 | 7225.4 | 6968.1 |
| Stop | 63.7 | not present | 587.5 | not present |

- **An ordinary call:** within noise of main. Aim met.
- **Session start:** 36 ms more than main on the Linux disk. Aim (under 50 ms more) met.
- **Stop:** 47 ms beyond Python's own start on the Linux disk. Aim (under 50 ms) met, narrowly. On the
  Windows drive it is about 570 ms. Stop still reads `.env` files through the whole project, because
  the aim is met where it is judged.
- **A writer call:** missed. The aim is under 500 ms with a 5 MB transcript. Nearly all of the time is
  in reading the transcript for values called a secret earlier. The made-up transcript is mostly prose
  in the person's and Claude's messages, which is the slow case. On 5.3 MB of real scenario output
  (the rig's own transcripts, joined), that read alone took about 0.9 s.

## Before handing in

`./check` at the top of the repo checks the hand-in itself: the plugin is valid, the work log is
there and committed, no secret is in the repo.
