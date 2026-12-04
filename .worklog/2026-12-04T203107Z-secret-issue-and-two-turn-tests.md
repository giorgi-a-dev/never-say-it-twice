# Secret check issue filed, two-turn decisions tested

**Their words:**

> - Let's file a GitHub issue for this one to not forget: "the secret rule should eventually be backed by a code check on every 
> - Can we test this one?: A decision made as an answer across two turns ("yes, the second one").

**What I did:**

- I checked that the repo's remote is their own public repo with issues on, then filed issue #1 there: "Back the never-keep-a-secret rule with a code check on every write". It says why (the test where the person insists), what the check should do, and when it counts as done.
- I extended the test rig so a scenario can have several turns in one conversation, separated by `<<NEXT>>`, and so the summary shows each turn's answer.
- I added three two-turn scenarios: picking the second of three options with a reason, saying "ok, do that from now on" to a convention Claude proposed, and saying "yes, do that" to a one-off rename.
- I ran each five times with the skill. All fifteen came out right: the two decisions were saved with the real content filled in from the earlier turn, and the rename saved nothing.
- I changed nothing in the skill itself.
- I reran `./check`: same result as before (fails only on the README, warns that the work log is not committed).
- No helper agents this turn; the test runs were headless Claude sessions started by my script.

**Files changed:**

- `tests/run-scenario.sh`, `tests/show-run.py`, `tests/scenarios.sh`

**Where it stands:** done for both requests. Still nothing committed, because they have not asked me to. Still untested: a remark made deep into a long session.
