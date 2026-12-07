# Job 6, Task 8: the scenarios and their baseline

**Their words:**

yes, let's try

The 5-hour limit is reset, please continue

are you using Fable on each task and Subagent ?

**What I did:**

- I added five seeds to `tests/make-fixture.sh` (`legacy-plain`, `legacy-advisory`, `legacy-blocking`, `md-legacy`, `npm-test-lesson`) and 13 scenarios to `tests/acceptance.sh` (`block-*`, `form-*`, `hold-advisory`); the `gap` scenario now checks instead of only measuring. My first attempt at the edit was cut short by the shell at a nested heredoc marker and changed nothing; I redid it.
- I changed one scenario from the plan: `block-lesson` now uses a lesson about `npm test`, because "run scripts/test.sh without SHOP_ENV" cannot be written as a forbidden command.
- I ran the baseline: the 14 scenarios on the plugin with today's skill text. The first round (16 headless runs) hit the account's usage limit in 12 scenarios, so I did not count it. After they said the limit was reset I ran those 12 again (14 headless runs). Result: 6 pass, 8 fail. The hook's parts work (the hold, the refusal); what fails needs the skill text: Claude searched git instead of blocking, wrote hooks and settings files of its own, and did not ask for an exception.
- I wrote the scenario table and the baseline into `docs/testing.md`.
- I answered their question about models: this session and the headless scenario runs all use Fable 5.2 (I checked the run transcripts); there is no helper agent per task; three helper agents were used during the design only.
- I ran every test without a model before committing: 506 pass.

**Files changed:**

- `tests/make-fixture.sh`, `tests/acceptance.sh`
- `docs/testing.md`

**Where it stands:** waiting for them: Task 8 of 10 is committed. Task 9 is the skill text (about 14 headless runs for the job 6 scenarios again, about 12 for the neighbouring ones, plus reruns); Task 10 has the full round (about 150 runs now).
