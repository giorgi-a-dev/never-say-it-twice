# A password shown by the overview: the cause is the detector; pull request #14

- **Their words:**

  I have tested it on the project and it printed out the 'secret':

  [pasted: the terminal output of `/never-say-it-twice:rules` on their project, about 20 lines: two rules in force and one ended. The blocking reason of the first rule ended in "BTW I inhect the password here - [removed]."]

- **What I did:**
  - I reproduced it with a made-up value of the same shape. The plugin's detector (`guard.py`) did not find a value given after a credential word by a dash: its label rule took only `=`, `:`, a quote, "is", "are" or "to". So the writer kept the reason, and the value was shown wherever the rule is shown, the overview included. The overview's own code was not the cause.
  - I measured three wider rules against the detector's test tables and eleven ordinary sentences I wrote for the trial: a dash or an arrow (4 of 9 probes found, 1 sentence refused, all tests pass), also a bracket or a comma (6 of 9, 2 refused), and no mark at all (9 of 9, 7 refused, 3 must-pass cases fail).
  - On a new branch `secret-after-a-dash` cut from main I added eight texts to the must-find table and five to the must-pass table of `tests/test_guard.py`, saw the eight fail, and changed one line of `guard.py` so that a dash or an arrow standing as a word of its own gives a value too. The file's 40 tests pass, and the whole suite without a model (543 on that branch).
  - I tried it by hand on a throwaway project: the writer's `block` refuses their wording, and the sweep cleans a record that already holds such a value and marks it needs-review.
  - I updated `docs/rule-records.md`, `docs/how-the-plugin-works.md` (what is still missed: a value with no mark between it and the credential word) and `docs/testing.md`, pushed the branch and opened pull request #14. I did not merge it.
  - On the branch `memory-inspector` (pull request #13) I added one line to the overview's limits: it shows what the detector passes. Pushed.
  - Not done: the scenarios through Claude were not run again. I did not touch their test project; its record still holds the value.

- **Files changed:**
  - On `secret-after-a-dash`: `solution/scripts/guard.py`, `tests/test_guard.py`, `docs/rule-records.md`, `docs/how-the-plugin-works.md`, `docs/testing.md`
  - On `memory-inspector`: `docs/how-the-plugin-works.md`

- **Where it stands:** done, and waiting for them: pull requests #13 and #14 are theirs to review and merge. The record in their test project keeps the value until #14 is merged and a session starts there, or they take it out by hand.
