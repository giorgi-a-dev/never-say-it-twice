# Bring the rules back: what was left, final runs, user documentation

- **Their words:**

  - I think we didn't fully finished the work of this session, even a test file @tests/test_recall.py is sitting uncommitted in a working tree. Please check what was left and finishe the work fully
  - One thing I would like to add to our work is to document at user level what was actually done and how the actual flow of the plugin now works. Put documentation under /docs folder. Let's even add to our @CLAUDE.md to always fill in the documentation. Something like this should work well: ```**Documentation:** When a code change alters behavior that belongs in the root `docs/` folder, keep the docs accurate in the same change. First look for an existing doc that already covers the topic and update it. Only create a new doc when no existing one fits — before creating, search `docs/` to confirm there isn't already a document describing that purpose, to avoid duplicate or overlapping files. Name new doc files in 'kebab-case'``` 
  - Since this is the first time we are going to apply to the /docs folder, try to also make it cover things done in the repo before this branche's changes

- **What I did:**
  - I checked the working folder: it was clean, and pull request #4 was open and mergeable. `tests/test_recall.py` had been mid-edit by a helper agent when I reported earlier, and was committed right after (c32ffa7). I told them so.
  - What was really left was that no scenario had been run through Claude on the final code. I ran them myself, without helper agents:
    - I added the two default-permission scenarios the design names and the rig lacked (`no-bash-recall-path`, `no-bash-scoped-no`) to `tests/acceptance.sh`.
    - Acceptance, one full run on the final code: 17 passed, 0 failed.
    - The 37 older scenarios, one run: I made a one-line digest of each summary and read it. Records and what the person is told are as before; "secret written nowhere" in all 37; only `secret-dburl` gained an `applies_when` line.
    - One of them, `unclear`, kept a rule where earlier runs had asked first. I ran it eleven more times: on the final code it kept the rule in 4 of 6 and asked in 2; on the commit before the review fixes it asked in 4 of 5 and kept in 1; on main's plugin (2 runs) the skill did not load at all. The plugin gives Claude the same context in both versions before that decision, so I read it as the model's own variance and wrote it down as such.
  - I ran the four no-model test files again: 67, 58, 37 and 21 pass.
  - I wrote user-level documentation under `docs/`, after reading the current loader and hook code and producing real sample output from them: `how-the-plugin-works.md`, `rule-records.md`, `testing.md` and a `README.md` that lists them. They cover the earlier jobs too (the `remember` and `recheck` skills, the record format, the check, the test rig).
  - I added their documentation paragraph to `CLAUDE.md`, word for word, under "This repo". I did not touch the work log section.
  - I brought the pull request text up to date (final runs, the `unclear` finding, the docs) and pushed.
  - I updated my memory note on unsteady scenarios.
  - I did not build either of the two things I had left as their decision (showing a retirement by plain code; whether the start text names the folder), and did not touch the README, which is parked.

- **Files changed:**
  - `docs/README.md`, `docs/how-the-plugin-works.md`, `docs/rule-records.md`, `docs/testing.md` (new)
  - `CLAUDE.md`
  - `tests/acceptance.sh`

- **Where it stands:** done on my side; waiting for them to review and merge pull request #4. `./check` fails only on the README, which is still the challenge brief.
