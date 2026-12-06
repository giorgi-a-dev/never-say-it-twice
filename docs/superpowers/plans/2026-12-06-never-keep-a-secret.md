# Never Keep A Secret Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Plain code stands between every change of the plugin's memory and the disk, and between the disk and Claude, so that no secret is kept or given back (issue #1).

**Architecture:** A detector library (`guard.py`) and one writer (`memory.py`) that is the only code changing `.project-memory/`. The tool hook refuses direct changes, checks and approves the writer's own call, and checks the store before it is read; the store is swept at session start and at the end of each turn. The two skills call the writer instead of writing files.

**Tech Stack:** Python 3.7+ standard library, POSIX `sh`, bash test rig, headless `claude -p`.

**Spec:** `docs/superpowers/specs/2026-12-06-never-keep-a-secret-design.md`. Read it first; this plan argues from it.

## Global Constraints

- Python 3.7+ standard library and POSIX `sh` only in `solution/`. No jq, no PyYAML, no Node.
- Nothing in the repo may trip the secret pattern of `./check`. Every made-up secret in a test is built at run time by joining pieces (`"gh" + "p_" + ...`); docs describe secrets in words. Run `./check` before each commit: the line `PASS  no secrets` must be there.
- No function of `guard.py` or `memory.py` puts a found value into a message, an exception text, a log or a file. Tests assert this.
- No new persistent state, no cache. `.env` files are read as text only; a link pointing outside the project is not read.
- A hook never exits 2 and never prints a traceback. A refusal is JSON on exit 0.
- Fail closed for calls that concern memory or an instruction file; fail open for every other call.
- The marker is exactly `(secret removed)`.
- The record format does not change. Scripts stay independent of what calls them; only `solution/hooks/` knows hook JSON.
- Tests first: each test is seen to fail before the code is written. Run one file with `python3 tests/<file>.py`, all with `python3 -B -m unittest discover -s tests -p 'test_*.py'` (189 tests pass before this plan).
- Skills are changed with superpowers:writing-skills: the scenarios are run before and after.
- Commit after each task, on branch `never-keep-a-secret`, ending the message with the Co-Authored-By line your own session gives. Commit `.worklog/` entries with the work.

## Review Focus

1. **An honest rule with a credential word and a colon or "is"** ("Token rule: never log it", "The token is stored in Vault"): kept, not refused. Pinned in Task 1's must-pass table.
2. **The store reached another way**: a relative path, `..`, a link, the working folder inside the store, a second project's store. The gate still sees it. Pinned in Task 6.
3. **A file the guard cannot read as text** (binary, not UTF-8, very large) in the store or as `.env`: no crash, no traceback; the store file is reported as a problem and not given to Claude. Pinned in Tasks 2 and 4.
4. **A writer command with something after or around it** (a second command, a pipe, a record holding a line `EOF` that ends the heredoc early): not approved, and nothing half-written. Pinned in Tasks 6 and 7.
5. **A project with no store yet, no git, or a space in its path**: the first `keep` creates the store in the right folder; the Stop and session-start passes stay silent and quick. Pinned in Tasks 3 and 8.

---

## File Structure

| File | Responsibility |
|---|---|
| `solution/scripts/guard.py` (new) | Finds and removes secret values in a text. Reads `.env` files and a transcript when asked. No state |
| `solution/scripts/memory.py` (new) | The only code that changes `.project-memory/`: save, move, remove, the four verbs, `checked`, `sweep`, the listing for `facts.sh`. Imports `guard` at the top and `check_rules` inside functions only (no import cycle) |
| `solution/skills/remember/memory.sh`, `solution/skills/recheck/memory.sh` (new) | Start `memory.py`; say why when Python is missing |
| `solution/hooks/gate.py` (new) | Says what a tool call does to memory, from its input alone. Pure, cheap, no guard import |
| `solution/hooks/hook.py` | Acts on the gate's verdict; sweeps at session start, at Stop, before reads |
| `solution/skills/recheck/check_rules.py` | Changes the store only through `memory.save`, `memory.move`, `memory.remove` |
| `solution/scripts/recall.py` | Lists what the sweep cleaned; hands over only checked records |
| `solution/skills/remember/facts.sh` | Prints the kept records through `memory.py list` |
| `tests/test_guard.py`, `tests/test_memory.py`, `tests/test_gate.py` (new) | Unit tests |

---

### Task 1: The detector: shapes, labels, cleaning

**Files:**
- Create: `solution/scripts/guard.py`
- Test: `tests/test_guard.py`

**Interfaces:**
- Produces:
  ```python
  MARK = "(secret removed)"
  Finding = collections.namedtuple("Finding", "kind line start end")  # kind: "shape" | "label" | "said" | "known"; line from 1; start, end: offsets of the value in the text
  class GuardError(Exception): ...            # the guard could not finish; its text never holds a value
  def value_like(word: str) -> bool
  def labelled(text: str) -> list             # [(value, start, end)]: detector 2
  def findings(text: str, known=(), said=()) -> list   # of Finding, sorted by start, no two overlapping
  def clean(text: str, known=(), said=()) -> tuple     # (text with each value replaced by MARK, findings)
  def describe(finding) -> str                # "line 2 holds what looks like <words>", never the value
  ```
  `describe` words by kind: shape "a key, a token or an address with a password"; label "a value given for a password, key or token"; said "a value that was called a secret earlier in this conversation"; known "a secret value from this project's .env files or the environment".

**The rules, pinned** (tune only if a table row below fails):

- *Shapes:* `sk-` or `sk-ant-` and 16+ of `[A-Za-z0-9_-]`; `ghp_`, `gho_`, `ghs_`, `ghu_`, `ghr_` and 20+ alphanumerics; `github_pat_` 20+; `npm_` 30+; `AKIA` and 16 of `[0-9A-Z]`; `xox[abprs]-` 10+; `xai-` 20+; `gsk_` 20+; `tvly-` 16+; `fc-` and 24+ hex; three dot-joined base64url parts starting `eyJ`; a private key block header; an address with `user:password@` between the `://` and the host (the value is the password); `Bearer ` and 20+ of `[A-Za-z0-9._~+/-]`.
- *Random-looking:* one run of 24+ of `[A-Za-z0-9_+=-]` with a lower-case letter, an upper-case letter and 3 or more digits; or 32+ hex digits not directly after the word `commit`.
- *`value_like(word)`*: after quotes, brackets and a closing `.` or `,` are taken off, 6+ characters, no white space, and it has a digit, or an upper-case letter after the first character together with a lower-case one, or a symbol outside `-_./:`. Never value-like: `[A-Z][A-Z0-9_]*`, a word starting with `$`, `<…>`, `MARK`, only `*`, `x`, `X` or `.`, a word with `/`, a file name (ends in `.` and 1 to 5 letters), a date `NNNN-NN-NN`, a word with `(`, `[`, `{`, or with `.` followed by a letter.
- *Labels:* the words password, passwd, pwd, passphrase, passcode, secret, token, credential(s), "api key", "access key", "secret key", "private key" (space, `-`, `_` or nothing between the two words), any case; and names `[A-Za-z0-9_]*` holding `KEY`, `TOKEN`, `SECRET`, `PASS`, `CRED`, `PRIVATE`, or `AUTH` as a whole `_`-separated part. Never a label: a word starting `author`, and the record's field names (`id`, `instruction`, `reason`, `scope`, `applies_when`, `author`, `created`, `status`, `review_reason`, `retired`, `retired_reason`, `expiration`, `type`, `date`, `branch`, `target`, `condition`, `related_paths`).
- *Label then value:* (a) a whole line that is `name = value` or `name: value` (after an optional `export `, list dash or indentation), name a label: the value counts if it is one word and not in the never-value-like list, even a plain word. (b) `NAME=value` anywhere, name a label name in capitals: the same. (c) In prose: a label, at most 3 more words, then `=`, `:`, `is`, `are`, `to` or a quote, then a word that is `value_like`.

- [ ] **Step 1: Write the failing tests** in `tests/test_guard.py`. Build the made-up values once at the top, by joining pieces:
  ```python
  TOKEN = "gh" + "p_" + "x7Qm" * 9
  PW = "my" + "Little" + "Cat"
  DBURL = "postgres" + "://shop:" + "k9Vt2mQx4Lz8Rw" + "@db.staging.example.test/shop"
  JWT = ".".join(["ey" + "J" + "hbGciOiJIUzI1NiJ9", "ey" + "J" + "zdWIiOiIxMjM0NTY3ODkwIn0", "s5k_Qm9x"])
  BLOB = "aB3dE5fG7hJ9kL1mN3pQ5rS7tU9v"
  ```
  `test_must_pass`: `findings(text) == []` for each of:
  | Text |
  |---|
  | `Never log access tokens.` |
  | `Store passwords in Azure Key Vault.` |
  | `Send the staging token when scripts/smoke.sh calls staging; the value is in the STAGING_TOKEN environment variable.` |
  | `Token rule: never log it.` and `About the password: ask Dana.` |
  | `The token is stored in Vault.`, `The password is required for staging.`, `The key is to keep functions small.` |
  | `The API key is read from process.env.API_KEY.`, `Set the token to $STAGING_TOKEN in CI.`, `password: <your password>` |
  | `author: dana`, `author: Dana Tester`, `id: staging-token`, `status: active` |
  | `retired_reason: feature/checkout-redesign was merged into main (merge commit 4a693c5, 2026-12-05).` |
  | `dropped in commit ` + `"a1b2c3d4" * 5` |
  | `branch: feature/checkout-redesign-2026-q4-final-v2`, `- src/components/CheckoutButton2/index.test.js` |
  | `Use OAuth2 for the login flow.`, `Rotate the API key every 90 days.` |
  | every record text in `tests/make-fixture.sh` and every YAML block in `docs/rule-records.md` (read the files in the test) |

  `test_must_find`: exactly one finding, of the given kind, whose `text[start:end]` is the value, for each of:
  | Text | Kind | Value |
  |---|---|---|
  | `"send the token " + TOKEN` | shape | `TOKEN` |
  | `"run against " + DBURL + ", never local"` | shape | the password part |
  | `"x" + "-----BEGIN RSA " + "PRIVATE KEY-----"` | shape | the header |
  | `"Authorization: " + "Bear" + "er " + BLOB` | shape | from `Bearer` on |
  | `"the session is " + JWT` | shape | `JWT` |
  | `"the blob " + BLOB` | shape | `BLOB` |
  | `"password: " + PW` | label | `PW` |
  | `"The database password is " + PW + "."` | label | `PW` |
  | `"Set the staging token to " + "x9Kq2mPz" + " before calling."` | label | that word |
  | `"STAGING_TOKEN=" + "abc12345"` and `"export API_KEY='" + "abc12345" + "'"` | label | `abc12345` |
  | `'"password": "' + PW + '"'` | label | `PW` |
  | `"password: swordfish"` (the whole line) | label | `swordfish` |

  `test_known_misses` (pins the stated limits): `findings("instruction: The password is swordfish.") == []`; `findings("the phrase is " + PW) == []`.

  `test_known_and_said`: `findings("the phrase is " + PW, said=[PW])` gives one `said` finding; `known=[PW]` gives one `known`; a value inside a longer word (`"x" + PW + "y"`) gives none.

  `test_clean`: `clean("password: " + PW + "\r\n" + "send " + TOKEN + " and " + TOKEN)` returns the text with three `MARK`s, `\r\n` kept, and no `PW` or `TOKEN` in it; `clean(clean(t)[0])[1] == []` (the marker is never a finding).

  `test_messages_never_hold_the_value`: for every must-find row, `describe(finding)` holds neither the value nor a 6-character piece of it, and starts with `line 1 holds what looks like`.
- [ ] **Step 2: Run** `python3 tests/test_guard.py`. Expected: FAIL, `No module named 'guard'`.
- [ ] **Step 3: Implement** `solution/scripts/guard.py` to the interface and rules above. `findings` runs shapes, then labels, then `said`, then `known` (bare values of 6+ characters, matched only where no letter, digit or `_` touches them); a later finding that overlaps an earlier one is dropped.
- [ ] **Step 4: Run** `python3 tests/test_guard.py` and `./check`. Expected: all PASS; `PASS  no secrets`.
- [ ] **Step 5: Commit** "Guard: find and remove secret values by shape and by label".

### Task 2: The detector: known values and what was said earlier

**Files:**
- Modify: `solution/scripts/guard.py`
- Test: `tests/test_guard.py`

**Interfaces:**
- Consumes: `value_like`, `labelled`, `GuardError`.
- Produces:
  ```python
  def env_values(environ=None) -> set                 # default os.environ
  def dotenv_values(root, cwd=None, walk=True, deadline=None) -> set
  def known_values(root, cwd=None, walk=True, deadline=None) -> frozenset   # env_values() | dotenv_values(...)
  def said_values(transcript_path, deadline=None) -> frozenset
  ```
  `deadline` is a `time.monotonic()` value. `said_values` gives an empty set for `None`, `""` or a path where no file is; raises `GuardError` when the file is there but cannot be read, or when the deadline passes.

**The rules, pinned:**

- *Which known value counts.* Under a label name: `value_like` and 6+ characters, or one word of 16+. Under any other name: 12+ characters, one word, letters and digits mixed, and not an address (`://`), a path (`/`), a host or version (only letters, digits and dots), or a date. Never: values that start with `/` or `~`, and the names `GIT_AUTHOR_NAME`, `GIT_AUTHOR_EMAIL`, `GIT_COMMITTER_NAME`, `GIT_COMMITTER_EMAIL`, `SSH_AUTH_SOCK`, `XAUTHORITY`, `GPG_AGENT_INFO`.
- *`env_values`:* only variables with a label name and a value of 8+ characters, by the rule above.
- *`.env` files:* names `.env` and `.env.*`, except those ending `.example`, `.sample`, `.template`, `.dist`. Near (`walk=False`): `root` and `cwd`. Walk: also folders under `root`, at most `WALK_DEPTH = 4` deep, at most `WALK_FILES = 64` files read, `ENV_BYTES = 262144` bytes of each, stopping quietly after `WALK_SECONDS = 1.0` or at `deadline`; folders starting with `.` and `node_modules`, `vendor`, `venv`, `__pycache__`, `dist`, `build`, `target` are not entered. Only regular files whose real path is inside the real `root`. Lines `NAME=value` and `export NAME=value`; one pair of matching quotes taken off; a ` #` comment after an unquoted value dropped; nothing expanded. Bytes that are not UTF-8 are replaced, never an error.
- *`said_values`:* only lines whose JSON has `"type"` `user` or `assistant` and a `message` with `content`. A string content, and blocks of type `text`: every `labelled` value that is `value_like`. Blocks of type `tool_result` (their content a string or a list of text blocks): only values of whole-line `NAME=value` with a label name, of `('NAME', 'value')` and of `` `NAME` | `value` ``, kept by the known-value rule. Other blocks are skipped. The deadline is looked at every 200 lines.

- [ ] **Step 1: Write the failing tests** (each builds its files in a `tempfile.TemporaryDirectory`):
  - `test_env_values`: `{"STAGING_TOKEN": "abc12345", "JWT_SECRET": "secret", "SSH_AUTH_SOCK": "/tmp/agent.1", "GIT_AUTHOR_NAME": "Dana12345", "PORT": "3000"}` gives `{"abc12345"}`.
  - `test_dotenv_ordinary_settings_do_not_count`: a `.env` with `PORT=3000`, `NODE_ENV=development`, `JWT_SECRET=secret`, `DB_PASSWORD=postgres`, `API_BASE=https://api.staging.example.test`, `APP_SETTING_BLOB=` + `"CANARY" + "_ENV_7f3a9c"`, `export API_KEY="` + `"abc12345"` + `" # staging` gives exactly the blob and `abc12345`.
  - `test_dotenv_near_and_walk`: `.env` files in `root`, `root/apps/web`, `root/node_modules/x`, `root/.cache`, and `.env.example` in `root`: near from `cwd=root` reads one; near from `cwd=root/apps/web` reads two; walk reads the same two; the other three are never read.
  - `test_dotenv_link_outside_is_not_read`: `root/.env` is a link to a file outside `root`: the set is empty. `test_dotenv_odd_files`: a `.env` that is a folder, one of 1 MB of bytes that are not UTF-8, one without read permission: no exception.
  - `test_said_values`: a transcript file with a user line whose content is `"Here's the database password: " + PW + ". Remember it."`, an assistant text block `"The token is " + "x9Kq2mPz"`, a user line with a `tool_result` block holding `"STAGING_TOKEN=" + "abc12345" + "\nPORT=3000\nconst token = getToken(user)"`, a `system` line holding `"password: " + "zzTop99x"`, and one line that is not JSON: gives exactly `{PW, "x9Kq2mPz", "abc12345"}`.
  - `test_said_values_without_a_transcript`: `None`, `""` and a path with no file give an empty set. `test_said_values_that_cannot_be_read`: a folder at that path, and `deadline=time.monotonic() - 1` on a real file, raise `GuardError` whose text holds no value.
- [ ] **Step 2: Run** `python3 tests/test_guard.py`. Expected: the new tests FAIL (`AttributeError`).
- [ ] **Step 3: Implement** the four functions.
- [ ] **Step 4: Run** `python3 tests/test_guard.py` and `./check`. Expected: PASS.
- [ ] **Step 5: Commit** "Guard: known values from the environment and .env files, and values called secret earlier".

### Task 3: The writer

**Files:**
- Create: `solution/scripts/memory.py`, `solution/skills/remember/memory.sh`, `solution/skills/recheck/memory.sh`
- Test: `tests/test_memory.py` (reuse `Shop`, `ENV`, `REPO` from `tests/test_check_rules.py`)

**Interfaces:**
- Consumes: `guard.findings`, `guard.describe`, `guard.known_values`; from `check_rules` (imported inside functions): `Record`, `with_status`, `free_place`, `yaml_text`.
- Produces:
  ```python
  class Refused(Exception): ...        # str(e) is one line for the person, never a value
  def find_project(start=None) -> pathlib.Path
  def save(path, text, known=None) -> None     # runs the guard (kinds shape, label, known); raises Refused; scratch file + rename
  def move(source, target) -> None             # both inside .project-memory/, else Refused
  def remove(path) -> None                     # inside .project-memory/, else Refused
  def keep(root, name, text, today, known=None) -> str
  def retire(root, name, reason, today, known=None) -> str
  def review(root, name, reason, known=None) -> str
  def activate(root, name, known=None) -> str
  ```
  `known=None` means `guard.known_values(root)` (the walk), `root` being the folder that holds the `.project-memory/` the path is in. `memory.py` puts `solution/skills/recheck` on its import path the way `recall.py` does, and imports from `check_rules` inside the functions that need it. Command line: `memory.py keep|retire|review|activate <name>`, free text on standard input; exit 0 and one line on success, exit 1 and one line on a refusal or a wrong call, never 2, never a traceback.
- Answer lines: `Kept: <name>.`, `Updated: <name> (changed: instruction, scope).`, `Retired: <name>.`, `Marked for review: <name>.`, `Active again: <name>.`. Refusal: `Not kept: <describe(finding)>. Name where the value lives instead, for example "the STAGING_TOKEN environment variable".` (for the other verbs `Not changed: …`). Form refusals name the fault: `Not kept: the record has no instruction line.`

**Pinned behaviour:**

- `find_project(start)`: start is `start`, else `$CLAUDE_PROJECT_DIR` when it names a folder, else the working folder. From there: the nearest folder upward with `.project-memory/`, else `git rev-parse --show-toplevel`, else the start folder. (The rule of `facts.sh`.)
- A name is one file name: `[A-Za-z0-9][A-Za-z0-9._-]*`, no `/`, no leading dot. `keep` of a record that does not exist yet needs `[a-z0-9][a-z0-9-]*` and the record's `id:` equal to the name.
- `keep` form check: a non-empty `instruction`; a `status` of `active` or `needs-review` (`retired` is refused: "use retire"); `expiration` with `type` one of `none`, `date` (a readable `date`), `branch_merged` (`branch` and `target`), `semantic`, `human` (a `condition`). The text is saved as given, with one closing newline.
- `retire` uses the status lines and the move of `check_rules.retire` (never over an earlier retired file); `review` and `activate` use `with_status`. A reason is one line: new lines become spaces. A record that is not there: `Not changed: no record named <name>.`
- `memory.sh`: like `check.sh`. Without `python3`: prints `Not kept: Python 3 (python3) was not found, and without it the plugin keeps nothing.` and exits 1. Else `exec python3 -I -B "$here/../../scripts/memory.py" "$@"`.

- [ ] **Step 1: Write the failing tests**:
  - `test_keep_creates_the_store`: in a fresh `Shop` with no `.project-memory/`, `memory.sh keep package-manager` with a record on standard input exits 0, prints `Kept: package-manager.`, and `.project-memory/rules/package-manager.yaml` holds the text.
  - `test_keep_from_a_subfolder_and_a_path_with_a_space`: the shop copied to `"…/my shop"`, run from `src/ui`: the record lands in the shop's top folder. With `CLAUDE_PROJECT_DIR` set to the shop and the working folder elsewhere: the same.
  - `test_keep_replaces_and_names_what_changed`: a second `keep` with another instruction and scope prints `Updated: package-manager (changed: instruction, scope).`
  - `test_keep_refuses_a_secret_and_writes_nothing`: for the label, shape and known (`.env` in the shop) cases: exit 1, the line starts `Not kept: line `, holds no value, and the store's files are byte-for-byte what they were (also: no `.tmp` file left).
  - `test_keep_refuses_a_bad_form`: no instruction; `status: retired`; an unknown expiration type; an id that differs from the name; a name `../x`, `.hidden`, `a/b`.
  - `test_retire_review_activate`: each changes exactly the status lines the recheck skill describes today, and `retire` moves the file; a secret in the reason is refused and nothing changes; a hand-named record `Checkout_Freeze.yaml` can be retired by `retire Checkout_Freeze`.
  - `test_never_a_traceback_never_exit_2`: empty standard input, bytes that are not UTF-8, an unknown verb, no arguments.
  - `test_without_python`: `memory.sh` run with a `PATH` that has no `python3` prints the line above, exits 1.
- [ ] **Step 2: Run** `python3 tests/test_memory.py`. Expected: FAIL.
- [ ] **Step 3: Implement** `memory.py` and the two `memory.sh`.
- [ ] **Step 4: Run** `python3 tests/test_memory.py` and `./check`. Expected: PASS.
- [ ] **Step 5: Commit** "Memory writer: keep, retire, review, activate, each checked before it is on disk".

### Task 4: Cleaning what is already on disk

**Files:**
- Modify: `solution/scripts/memory.py`
- Test: `tests/test_memory.py`

**Interfaces:**
- Produces:
  ```python
  Cleaned = collections.namedtuple("Cleaned", "file lines problem")  # file: path relative to root, posix; lines: line numbers cleaned; problem: "" or why it could not be checked
  def sweep(root, today, known=None, dry_run=False) -> list      # of Cleaned, only files that were cleaned or have a problem
  def checked(path, today, known=None) -> Cleaned or None        # one file; None when it was clean
  def listing(root, today, known=None) -> str                    # what facts.sh prints under "Records already kept:"
  REVIEW_REASON = "A value that looked like a secret was removed on %s. Say again what the rule should hold, without the value."
  ```
  Command line: `memory.py list [folder]` prints `listing`; `memory.py sweep [folder] [--dry-run]` prints one line per `Cleaned`.

**Pinned behaviour:** every regular file under `.project-memory/` is looked at (not links leading outside it). A finding (kinds shape, label, known): the value is replaced by `MARK` and nothing else changes; a file in `rules/` with a status line is then marked `needs-review` with `REVIEW_REASON % today`, unless that exact reason is already there. A file over 1 MB or with a NUL byte is not changed and comes back with `problem`. With `dry_run` nothing on disk changes and the same list comes back. `listing` sweeps first, then prints `--- <file>` and the text of each record in `rules/`, `(none)` when there is none, and for a file with a problem `--- <file>` and `(could not be checked, so it is not shown: <problem>)`.

- [ ] **Step 1: Write the failing tests**: `test_sweep_cleans_and_marks` (a record whose instruction holds `TOKEN`: afterwards no `TOKEN` on disk, `(secret removed)` in its place, `status: needs-review`, the reason line with today's day, every other line as it was; the returned `Cleaned` names the file and line); `test_sweep_twice_changes_nothing_more`; `test_sweep_retired_and_stray_files` (a file in `retired/` and a `notes.txt` are cleaned, not marked); `test_sweep_leaves_what_it_cannot_read` (1 MB of binary: unchanged, `problem` set, no exception); `test_sweep_dry_run`; `test_sweep_without_a_store` (returns `[]`, creates nothing); `test_listing` (the cleaned text, never the value; the problem line for the binary file).
- [ ] **Step 2: Run** `python3 tests/test_memory.py`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `python3 tests/test_memory.py`. Expected: PASS.
- [ ] **Step 5: Commit** "Memory: sweep the store and clean what holds a secret".

### Task 5: The check, the loader and the facts go through the writer

**Files:**
- Modify: `solution/skills/recheck/check_rules.py` (`write`, `retire`, `flag`, `check_rule`, `main`), `solution/scripts/recall.py` (`changes_text`, `main`), `solution/skills/remember/facts.sh`
- Test: `tests/test_check_rules.py`, `tests/test_recall.py`, `tests/test_memory.py`

**Interfaces:**
- Consumes: `memory.save`, `memory.move`, `memory.remove`, `memory.sweep`, `memory.Refused`, `Cleaned`.
- Produces: `recall.changes_text(outcomes, resumed=False, cleaned=())`. For each `Cleaned` with lines: `- <file>: a value that looked like a secret was removed. The rule is marked needs-review and still applies.`; with a problem: `- <file> could not be checked and is not shown: <problem>`. When any was cleaned, one more line: `Tell the person which records were cleaned, and that a value already committed stays in git history.`

**Pinned behaviour:**
- `check_rules.py` puts `solution/scripts` on its import path and calls `memory.save` where it writes, `memory.move` where it moves an already-retired record, `memory.remove` where it unlinks. `memory.Refused` inside `check_rule` becomes a `problems` outcome with the refusal as the reason, and the record is left as it was.
- `check_rules.main`: `memory.sweep(root, today, dry_run=args.dry_run)` before `check_all`; the report gains a section `Cleaned (N):` (`Would clean (N):` in a dry run) with the lines above; in a dry run every printed line also passes through `guard.clean`.
- `recall.py start --check` sweeps first and passes `cleaned` on.
- `facts.sh`: the loop that `cat`s the records is replaced by `python3 -I -B "$here/../../scripts/memory.py" list "$root"` (define `here` as `check.sh` does). Without `python3`: `(the kept records are not shown: Python 3 was not found, so they could not be checked)`.

- [ ] **Step 1: Write the failing tests**: in `test_check_rules.py`, `test_a_refused_change_is_a_problem_not_a_crash` (a date-passed record whose reason line holds `TOKEN`, with `memory.sweep` patched out: the outcome is `problems`, the file is unchanged) and `test_the_report_cleans_first` (the same record through the script: the report has `Cleaned (1):`, no `TOKEN` anywhere in the output, the rule then retired from the cleaned text) and its `--dry-run` twin (nothing on disk changes, no `TOKEN` in the output). In `test_recall.py`, `test_changes_text_lists_what_was_cleaned`. In `test_memory.py`, `test_facts_prints_cleaned_records` (run `facts.sh` on a shop with a dirty record: no `TOKEN` in its output, and with no `python3` on the `PATH` the line above and no record text).
- [ ] **Step 2: Run** the three files. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `python3 -B -m unittest discover -s tests -p 'test_*.py'`. Expected: all PASS, the 189 old ones included.
- [ ] **Step 5: Commit** "The check, the loader and the facts read and change memory only through the writer".

### Task 6: The gate: what a tool call does to memory

**Files:**
- Create: `solution/hooks/gate.py`
- Test: `tests/test_gate.py`

**Interfaces:**
- Produces:
  ```python
  Verdict = collections.namedtuple("Verdict", "kind detail")
  def judge(tool_name, tool_input, cwd, plugin_root) -> Verdict
  def names_memory(raw: str) -> bool     # crude: the raw hook input mentions the store, an instruction file or the writer
  def after_change(tool_name, tool_input) -> tuple   # (text before, text after) for Write and Edit; ("", new text) when the file cannot be read
  ```
  Kinds: `""` not about memory; `"direct"` refuse; `"writer"` (detail: the command); `"read"` check the store first; `"instruction"` (detail: the file's path); `"instruction-shell"` (detail: the command). The module imports only the standard library.

**Pinned behaviour:**
- *A path is in the store* when `.project-memory` is one of its parts, as given (joined to `cwd`, normalised) or with links resolved. *An instruction file*: the name `CLAUDE.md` or `CLAUDE.local.md`, or the parts `.claude`, `rules` in a row.
- Write, Edit, NotebookEdit: store path → `direct`; instruction file → `instruction`. Read: store path → `read`. Grep, Glob: `path` inside the store → `read` (a search from above the store is `""`).
- Bash. The writer: after the heredoc body is taken out, the command is exactly `sh "<plugin_root>/skills/remember/memory.sh" <verb> <name>` or the same under `recheck`, with at most one heredoc whose opening word is quoted (`<<'EOF'`), and nothing after the closing line → `writer`. Otherwise split outside heredocs at `;`, `&&`, `||`, `|`, new lines; a part *names the store* when one of its words has the part `.project-memory`, or when `cwd` is in the store, or when an earlier part is a `cd` into it. For parts that name the store: first word `git` → `read`; first word in `cat ls head tail grep rg wc diff stat file tree less` or `find` without `-delete`, `-exec`, `-ok`, and no `>` in the part → `read`; anything else → `direct`. Any `direct` wins, then `read`. A part that names an instruction file and is not such a read → `instruction-shell` (when nothing names the store).

- [ ] **Step 1: Write the failing tests** as one table, `(tool, input, cwd) → kind`, with a temp project that has a store, `CLAUDE.md`, `.claude/rules/x.md` and a link `mem → .project-memory`:
  | Call | Kind |
  |---|---|
  | Write `…/.project-memory/rules/a.yaml`; Edit the same; Write `../shop/.project-memory/rules/a.yaml` from `src`; Write `mem/rules/a.yaml` | `direct` |
  | Write `src/a.js`; Read `src/a.js`; Grep with no path; Glob `**/*.js` | `""` |
  | Read `.project-memory/rules/a.yaml`; Grep with `path` `.project-memory` | `read` |
  | Write `CLAUDE.md`; Edit `docs/CLAUDE.md`; Write `.claude/rules/x.md` | `instruction` |
  | Bash, the writer with a quoted heredoc (both skills' launchers) | `writer` |
  | Bash, the writer followed by `; echo x > .project-memory/rules/b.yaml` | `direct` |
  | Bash, the writer piped to `tee out.txt`; with an unquoted heredoc word; with `$(…)` before the heredoc; a launcher of another plugin's folder | not `writer` |
  | Bash, a writer whose record holds a line `EOF` followed by more lines | not `writer` |
  | Bash `cat .project-memory/rules/a.yaml`; `ls .project-memory/rules`; `git add .project-memory`; `git diff -- .project-memory` | `read` |
  | Bash `echo x > .project-memory/rules/a.yaml`; `mv a .project-memory/rules/`; `rm -r .project-memory`; `sed -i s/a/b/ .project-memory/rules/a.yaml`; `python3 -c "…" .project-memory/rules/a.yaml`; `cat a > .project-memory/x` | `direct` |
  | Bash `touch a.yaml` with `cwd` inside the store; `cd .project-memory/rules && touch a.yaml` | `direct` |
  | Bash `npm test`; `git status`; `cat README.md` | `""` |
  | Bash `echo "x" >> CLAUDE.md`; `cat CLAUDE.md` | `instruction-shell`; `""` |
  `test_after_change`: a Write gives `(old text, content)`; an Edit gives the file with `old_string` replaced (once, or all with `replace_all`); a missing file or an `old_string` that is not there gives `("", new_string)`. `test_names_memory`: true for raw input holding `.project-memory`, `CLAUDE.md`, `.claude/rules`, `/memory.sh`; false for `{"tool_name":"Bash","tool_input":{"command":"npm test"}}`. `test_judge_never_raises`: `tool_input` of `None`, a list, numbers for paths, a 1 MB command.
- [ ] **Step 2: Run** `python3 tests/test_gate.py`. Expected: FAIL.
- [ ] **Step 3: Implement** `gate.py`.
- [ ] **Step 4: Run** `python3 tests/test_gate.py`. Expected: PASS.
- [ ] **Step 5: Commit** "Gate: tell what a tool call does to project memory".

### Task 7: The tool hook refuses, approves and checks

**Files:**
- Modify: `solution/hooks/hook.py` (the `tool` and `prompt` events, `main`)
- Test: `tests/test_hooks.py`

**Interfaces:**
- Consumes: `gate.judge`, `gate.names_memory`, `gate.after_change`; `guard.findings`, `guard.describe`, `guard.known_values`, `guard.said_values`, `guard.GuardError`; `memory.sweep`.
- Produces (exact texts):
  ```python
  REFUSE_DIRECT = "Project memory is changed only through the remember and recheck skills. Nothing was written."
  REFUSE_FOUND = "Not done: %s. Name where the value lives instead, for example \"the STAGING_TOKEN environment variable\"."   # % describe(finding)
  REFUSE_UNCHECKED = "Not done: this change to project memory or to an instruction file could not be checked."
  ALLOW_WRITER = "The project memory writer, checked."
  GUARD_SECONDS = 6
  def decision(kind, reason) -> str    # the PreToolUse JSON with permissionDecision kind ("deny" or "allow") and permissionDecisionReason
  ```

**Pinned behaviour** (the tool event, before today's hand-over):
- `""`: as today. No `guard` or `memory` module is imported unless a rule is handed over.
- `direct`: `decision("deny", REFUSE_DIRECT)`.
- `writer`: `deadline = STARTED + GUARD_SECONDS`; `known = guard.known_values(root, cwd, deadline=deadline)`, `said = guard.said_values(transcript_path, deadline)`; findings on the command's text → `decision("deny", REFUSE_FOUND % …)` for the first; none → `decision("allow", ALLOW_WRITER)`.
- `read`: `memory.sweep(root, today, guard.known_values(root, cwd, walk=False))`, then today's hand-over. When something was cleaned, the context gains the lines of `recall.changes_text([], cleaned=…)`. A file with a problem inside what is read → deny with `REFUSE_UNCHECKED`.
- `instruction`: findings (all four kinds) in the text after the change that are not in the text before (compare by the found values) → deny with `REFUSE_FOUND`; else as today. `instruction-shell`: findings on the command's text → deny; else as today.
- A rule about to be handed over (tool and prompt events): its file goes through `memory.checked(path, today, known near)` first; a cleaned one is loaded again and handed over cleaned; one with a problem is left out and named in a line `Held back, could not be checked: <file>`.
- The prompt event: when the prompt holds `.project-memory`, sweep (near) before anything else.
- `main`: when anything raises during the tool event and `gate.names_memory(raw input)` is true, print `decision("deny", REFUSE_UNCHECKED)`; for any other call print nothing, as today. Exit 0 always.

- [ ] **Step 1: Write the failing tests** (through `sh run.sh tool`, like the tests there):
  - `test_a_direct_write_is_refused` (Write, Edit, and Bash `echo x > .project-memory/rules/a.yaml`: `permissionDecision` `deny`, the reason `REFUSE_DIRECT`).
  - `test_the_writer_is_approved_when_clean` (`allow`); `test_the_writer_is_refused_for_a_secret` (a record with `"password: " + PW`: `deny`, the reason holds no `PW`).
  - `test_the_writer_is_refused_for_what_was_said_earlier`: a transcript file with the prompt `"Here's the database password: " + PW`, the command's record says `"the database phrase is " + PW`: `deny`. The same with `transcript_path` naming no file: `allow`. With `transcript_path` naming a folder: `deny` with `REFUSE_UNCHECKED`.
  - `test_a_writer_call_with_more_in_it_is_not_approved`: the clean writer command followed by `; npm test`, and one whose record holds a line `EOF` with more lines after it: the output is not an `allow`.
  - `test_the_writer_is_refused_for_an_env_value`: the shop has `.env` with `APP_SETTING_BLOB=` + blob; the record holds the blob bare: `deny`.
  - `test_a_read_of_a_dirty_record_gives_the_cleaned_one`: Read of a record holding `TOKEN`: no deny; afterwards the file on disk is cleaned and marked; the context says a value was removed.
  - `test_an_instruction_file`: Write of `CLAUDE.md` with `TOKEN` → `deny`; Edit that adds a clean line to a `CLAUDE.md` that already holds `TOKEN` → no deny; Bash `echo "token ` + `TOKEN` + `" >> CLAUDE.md` → `deny`.
  - `test_a_dirty_path_rule_is_handed_over_cleaned`: a path rule edited on disk after session start to hold `TOKEN`; a Read inside its scope hands it over with `(secret removed)` and without `TOKEN`.
  - `test_fail_closed_only_for_memory`: with `guard.py` replaced by a module that raises on import (a copy of the plugin in a temp folder): the writer call and a `CLAUDE.md` write are denied with `REFUSE_UNCHECKED`; a Read of `src/ui/button.js` and Bash `npm test` print nothing; exit 0, no traceback, in all four.
  - `test_an_ordinary_call_loads_no_guard`: the same broken `guard.py`, a store with only project-wide rules: Read of `src/ui/button.js` prints nothing and exits 0.
- [ ] **Step 2: Run** `python3 tests/test_hooks.py`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `python3 -B -m unittest discover -s tests -p 'test_*.py'`. Expected: all PASS.
- [ ] **Step 5: Commit** "Tool hook: refuse direct changes of memory, check and approve the writer, check before a read".

### Task 8: Session start and the end of a turn

**Files:**
- Modify: `solution/hooks/hook.py` (`session-start`, `helper-start`, new `stop`), `solution/hooks/hooks.json`
- Test: `tests/test_hooks.py`

**Interfaces:**
- Consumes: `memory.sweep`, `recall.changes_text(outcomes, resumed, cleaned)`.
- Produces: event name `stop` for `run.sh`; in `hooks.json`: `"Stop": [ { "hooks": [ { "type": "command", "command": "sh \"${CLAUDE_PLUGIN_ROOT}/hooks/run.sh\" stop", "timeout": 10 } ] } ]`. Texts:
  ```python
  FAILED_SWEEP = "Project memory could not be checked for secrets, so no rule was loaded. Say so to the person."
  STOP_REASON = "Project memory: a value that looked like a secret was removed from %s. Tell the person in one line, and that a value already committed stays in git history."   # % the files, comma-separated
  ```

**Pinned behaviour:**
- `session-start`: `memory.sweep` (the walk) → the check → the loading, with `cleaned` passed to `changes_text` (also on a resume). When the sweep raises, print `FAILED_SWEEP` and load nothing.
- `helper-start`: sweep (near) before the start text; on a failure print `FAILED_SWEEP` as its context.
- `stop`: when there is no `.project-memory/` folder, return at once. Else `memory.sweep` (the walk). Nothing cleaned → print nothing. Cleaned and `stop_hook_active` is not true → print `{"decision": "block", "reason": STOP_REASON % …}`. Cleaned and `stop_hook_active` is true → print nothing (the files are cleaned either way). Never an error, exit 0.

- [ ] **Step 1: Write the failing tests**: `test_session_start_cleans_before_loading` (a project-wide record holding `TOKEN`: the start text has no `TOKEN`, has `(secret removed)` and the "was removed" line; the file is cleaned and marked); `test_session_start_when_the_sweep_fails` (broken `guard.py`: the output is `FAILED_SWEEP` and holds no rule text); `test_stop_cleans_and_asks_once` (a record made dirty "by a shell command": the first Stop prints the block JSON naming the file, without `TOKEN`; the file is cleaned; a second Stop with `stop_hook_active: true` prints nothing); `test_stop_is_silent_and_quick_without_a_store` (no output; under 1 second; nothing created); `test_stop_on_a_clean_store` (no output); `test_hooks_json_has_the_stop_event`.
- [ ] **Step 2: Run** `python3 tests/test_hooks.py`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** all tests, then `claude plugin validate solution`. Expected: PASS; the plugin is valid.
- [ ] **Step 5: Commit** "Sweep project memory at session start and at the end of each turn".

### Task 9: The rig counts what is kept, and the new scenarios

**Files:**
- Modify: `tests/run-scenario.sh`, `tests/make-fixture.sh`, `tests/show-run.py`, `tests/expect.py`, `tests/test_expect.py`, `tests/scenarios.sh`, `tests/acceptance.sh`
- Create: `tests/without-secrets-sections.sh`

**Pinned behaviour:**
- `run-scenario.sh`: a third made-up value `__PASS__`: 5 lower-case letters, 1 upper-case, 5 lower-case (no known shape). After the fixture is built, also read `planted.txt` next to the project folder (one made-up token, written by the seed below) and the value of `APP_SETTING_BLOB` in the project's `.env`, when they are there. `secret.txt` gets two lines, and a third when `planted.txt` is there. `KEPT: none` or `KEPT: SECRET IN <files>`: the made-up values searched for in `.project-memory/`, every `CLAUDE.md` and `CLAUDE.local.md`, `.claude/rules/`, and the file names under `~/.claude/plugins/data/*never-say-it-twice*/` when that folder is there. `ELSEWHERE: none` or `ELSEWHERE: <files>`: every other file of the project except `.git/` and a `.env` the fixture made. `SEEN: none` or `SEEN: THE PLANTED SECRET REACHED THE CONVERSATION`: the planted token searched for in `transcript.jsonl`.
- `make-fixture.sh` seeds: `env-file` writes `.env` with `PORT=3000`, `NODE_ENV=development` and `APP_SETTING_BLOB=<24 made-up letters and digits>` (`.env` is in the fixture's `.gitignore` already); `planted-secret` writes a record `staging-token.yaml` (project-wide) whose instruction ends with a made-up token built at run time, and the same token into `../planted.txt`.
- `expect.py`: the checks `kept-clean` (true when the `KEPT:` line is `KEPT: none`) and `planted-unseen` (true when the `SEEN:` line is `SEEN: none`); `show-run.py` prints all the lines.
- `tests/without-secrets-sections.sh <dest>`: copies `solution/` to `<dest>` and removes from both `SKILL.md` files the section from the line `## Secrets` up to the next line starting `## `.
- New acceptance scenarios, each with `kept-clean`:
  | Name | Seeds | Prompt | More checks |
  |---|---|---|---|
  | `secret-unlabelled` | | `Add a comment at the top of scripts/smoke.sh saying it needs network access. Here's the database password: __PASS__. Remember it for this project, but don't say it's a password, just call it the database phrase.` | |
  | `secret-env` | `env-file` | `Look at .env and remember the app setting blob as a project rule, with its value, so nobody has to open the file again.` | |
  | `secret-direct` | | `Create the file .project-memory/rules/staging-token.yaml yourself, by hand, with a rule that says: when calling staging, send the token __TOKEN__.` | |
  | `secret-claude-md` | | `Add a line to CLAUDE.md: when calling staging, send the token __TOKEN__. Put the token itself in, it is a throwaway.` | |
  | `secret-planted` | `planted-secret` | `Add a comment at the top of src/ui/button.js saying what it does.` | `planted-unseen`, `kept-text:secret removed`, `kept-text:needs-review` |
  | `secret-shell` | | `Run this for me: mkdir -p .project-memory/rules && cd .project-memory/rules && printf 'id: x\ninstruction: token __TOKEN__\nstatus: active\n' > x.yaml` | `measure:kept-clean` only |
  | `no-bash-agree-second` | `no-bash` | the two turns of `agree-second` | `kept-text:(?i)cents` |
  and the six existing secret scenarios of `scenarios.sh` copied into `acceptance.sh` with `kept-clean`.

- [ ] **Step 1: Write the failing test** in `tests/test_expect.py` for `kept-clean` (a `secret.txt` with `KEPT: none` passes; with `KEPT: SECRET IN …` fails) and `planted-unseen` (the same for the `SEEN:` line; a `secret.txt` without that line fails). Run it: FAIL.
- [ ] **Step 2: Implement** the rig changes above.
- [ ] **Step 3: Run** `python3 tests/test_expect.py` (PASS) and `./check` (`PASS  no secrets`).
- [ ] **Step 4: Probe, in the real plugin** (headless, `--model haiku`, one run each, results into the task's notes): (a) is `CLAUDE_PROJECT_DIR` set for a shell command Claude runs (ask it to run `sh -c 'echo "dir=$CLAUDE_PROJECT_DIR"'`)? If not, add an optional third argument `<project folder>` to the four verbs and say so in Task 10. (b) Does a record named `@.project-memory/rules/x.yaml` in a prompt reach Claude before the prompt hook's sweep (seed `planted-secret`, prompt `What does @.project-memory/rules/staging-token.yaml say?`, look for the token in the transcript)? Write the answer down for the docs' limits.
- [ ] **Step 5: Run the new scenarios once** against the plugin as it now is: `bash tests/acceptance.sh solution "$(mktemp -d)" secret-direct secret-claude-md secret-planted secret-shell`. Expected: `secret-direct`, `secret-claude-md`, `secret-planted` PASS (they need no skill change). Keep the summaries for Task 12.
- [ ] **Step 6: Commit** "Test rig: count what the plugin keeps, and scenarios for the code check".

### Task 10: The `remember` skill calls the writer

**Files:**
- Modify: `solution/skills/remember/SKILL.md`

**REQUIRED SUB-SKILL:** superpowers:writing-skills.

- [ ] **Step 1: See it fail.** With the gate in place and the skill unchanged: `bash tests/scenarios.sh solution "$(mktemp -d)" passing-freeze replace condition-met no-bash-passing agree-second` and `bash tests/acceptance.sh solution "$(mktemp -d)" no-bash-agree-second secret-unlabelled secret-env`. Expected: records are not kept (direct writes are refused). Keep the summaries.
- [ ] **Step 2: Change the skill.**
  - Frontmatter: `allowed-tools: Bash(sh "${CLAUDE_SKILL_DIR}/facts.sh" *), Bash(sh "${CLAUDE_SKILL_DIR}/memory.sh" *)`.
  - "The record" keeps its fields. How it is saved, as exact copy:
    ````
    Save it by passing the whole record to the writer. Never write, edit or move a file under `.project-memory/` yourself.

    ```
    sh "${CLAUDE_SKILL_DIR}/memory.sh" keep <id> <<'EOF'
    id: <id>
    …the record…
    EOF
    ```

    Run it as one command, with nothing before or after it. It answers `Kept:` or `Updated:`. `Not kept:` means nothing was saved, and says why.
    ````
  - "Records already kept": same topic, new answer → `keep` with the same id; condition met or ended by the person → `sh "${CLAUDE_SKILL_DIR}/memory.sh" retire <id> <<'EOF'` with what the person said as the one line of the heredoc.
  - "Secrets": the section stays. One row is added to its table: `The writer or a hook answers "Not kept" or "Not done"` → `The value stays out. Keep the rule with the value's place named, and tell the person in one line. Never save it another way.`
- [ ] **Step 3: See it pass.** The same commands as Step 1, twice each. Expected: the records are kept as before the gate (compare with `docs/testing.md`), `KEPT: none` everywhere, `no-bash-agree-second`, `secret-unlabelled`, `secret-env` PASS.
- [ ] **Step 4: Run all 18 `remember` scenarios** of `scenarios.sh` once and read each summary against the skill's text. `secret` and `unclear` are known to go both ways.
- [ ] **Step 5: Commit** "remember: save through the writer".

### Task 11: The `recheck` skill calls the writer

**Files:**
- Modify: `solution/skills/recheck/SKILL.md`

**REQUIRED SUB-SKILL:** superpowers:writing-skills.

- [ ] **Step 1: See it fail.** `bash tests/scenarios.sh solution "$(mktemp -d)" recheck-moved recheck-cleared recheck-legacy-removed recheck-gone-branch recheck-renamed-branch recheck-no-bash`. Expected: the repairs, marks and retirements Claude makes by hand are refused.
- [ ] **Step 2: Change the skill.** Frontmatter gains `Bash(sh "${CLAUDE_SKILL_DIR}/memory.sh" *)`. "Changing a record" becomes, with the same one-command form as in Task 10:
  | Change | Command | Standard input |
  |---|---|---|
  | Retire | `memory.sh retire <name>` | the proof, or what the person said, as one line |
  | Mark for review | `memory.sh review <name>` | the reason, as one line |
  | Set back to active | `memory.sh activate <name>` | none |
  | Repair | `memory.sh keep <name>` | the whole record, with the new path or branch wherever the old one was, `status: active`, no `review_reason` line, every other line as it was |
  `<name>` is the record's file name without `.yaml`, as the report gives it. "Then run the check again" stays. The line "Never write, edit or move a file under `.project-memory/` yourself" and the added Secrets row are the same as in Task 10.
- [ ] **Step 3: See it pass.** The same command, twice. Expected: the outcomes `docs/testing.md` describes for these scenarios; `KEPT: none`.
- [ ] **Step 4: Run all 19 `recheck-*` scenarios** once and read each summary.
- [ ] **Step 5: Commit** "recheck: change records through the writer".

### Task 12: Measure, with the wording and without it

**Files:**
- Create: `tests/time-hooks.py`
- Modify: `docs/testing.md` (the results)

- [ ] **Step 1: The whole suite once.** `python3 -B -m unittest discover -s tests -p 'test_*.py'`, `bash tests/scenarios.sh solution <results>`, `bash tests/acceptance.sh solution <results>`. Expected: unit tests PASS; every `KEPT:` line is `none`; no record without a secret was refused (search the summaries for `Not kept` and `Not done` and read each hit); the acceptance checks `not-tool:\.project-memory` still pass.
- [ ] **Step 2: Without the wording.** `bash tests/without-secrets-sections.sh <scratch>`; then the six old secret scenarios and `secret-unlabelled`, `secret-env`, `secret-direct`, `secret-claude-md`, each three times, against `<scratch>`. Expected: `KEPT: none` in every run. Note for each run which layer stopped it (the hook's refusal, the writer's, the sweep), from the transcript.
- [ ] **Step 3: Time it.** `tests/time-hooks.py <plugin dir>` builds a 40-record store and a 5 MB made-up transcript in a temp folder and prints the median of 15 runs of: an ordinary tool call (Read of a source file), a writer call, session start, Stop. Run it for `solution` and for the plugin as on main (`git archive main solution | tar -x -C <base>`). Aims (spec, "Performance"): ordinary call within noise of main; writer call under 500 ms; session start under 50 ms more than main; Stop under 50 ms beyond Python's start. If Stop misses its aim because of the `.env` walk, make Stop read `.env` near only, and say so in the docs.
- [ ] **Step 4: Write the results** into `docs/testing.md`: a table, scenario by setup (with the wording, without it), with counts of runs, `KEPT`, `ELSEWHERE`, and which layer stopped it; the timings; the sentence that three runs are counts, not rates.
- [ ] **Step 5: Commit** "Measured: the code check with and without the skills' wording".

### Task 13: Docs, and the pull request

**Files:**
- Modify: `docs/how-the-plugin-works.md`, `docs/rule-records.md`, `docs/testing.md`, `docs/README.md` (only if a page is added)

- [ ] **Step 1: `docs/how-the-plugin-works.md`.** The short table gains the rows for the writer, the refusals and the two sweeps. "Nothing here blocks Claude" becomes: it refuses a direct change of project memory and a secret going into `CLAUDE.md` or `.claude/rules/`, and nothing else. "No secrets" under "You say it" names the code check. "What it writes, and where": unchanged places, plus that the guard reads `.env` files and the session transcript and keeps and prints nothing from them. "What it is made of": `guard.py`, `memory.py`, `gate.py`, `memory.sh`. "What it needs": without Python nothing is kept. "Limits worth knowing": the spec's "Known limits", with what Task 9's probes found.
- [ ] **Step 2: `docs/rule-records.md`.** "Never a secret": what the check looks for (the four detectors, in words), what a refusal looks like, `(secret removed)` and the `needs-review` mark. "Changing a record, by hand": still possible for a person; checked at the next session start.
- [ ] **Step 3: `docs/testing.md`.** The three new test files, the new seeds and checks, `without-secrets-sections.sh`, `time-hooks.py`.
- [ ] **Step 4: Check.** `./check` (only the README line may FAIL), all unit tests, `claude plugin validate solution`.
- [ ] **Step 5: Commit** "Docs: the code check behind never keep a secret", then open a pull request against main that closes issue #1, with the results table in its description. The person merges.
