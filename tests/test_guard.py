#!/usr/bin/env python3
"""Tests for solution/scripts/guard.py, the detector that finds secret values in a text.

Run: python3 tests/test_guard.py

Every made-up secret here is built at run time by joining pieces, so that no file in the repo
holds one whole (./check looks for them).
"""
import json
import os
import pathlib
import re
import sys
import tempfile
import time
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "solution" / "scripts"))
import guard  # noqa: E402
from guard import MARK, clean, describe, findings  # noqa: E402

TOKEN = "gh" + "p_" + "x7Qm" * 9
PW = "my" + "Little" + "Cat"
DBURL = "postgres" + "://shop:" + "k9Vt2mQx4Lz8Rw" + "@db.staging.example.test/shop"
JWT = ".".join(["ey" + "J" + "hbGciOiJIUzI1NiJ9", "ey" + "J" + "zdWIiOiIxMjM0NTY3ODkwIn0", "s5k_Qm9x"])
BLOB = "aB3dE5fG7hJ9kL1mN3pQ5rS7tU9v"

DBPW = DBURL.split("@")[0].rsplit(":", 1)[1]
HEADER = "-----BEGIN RSA " + "PRIVATE KEY-----"
BEARER = "Bear" + "er " + BLOB
AWSKEY = "wJalr" + "XUtnFEMI/K7MDENG/bPxRfiCY" + "EXAMPLEKEY"
REDISPW = "Zq7" + "pLm2xR"

MUST_PASS = [
    "Never log access tokens.",
    "Store passwords in Azure Key Vault.",
    "Send the staging token when scripts/smoke.sh calls staging; the value is in the STAGING_TOKEN "
    "environment variable.",
    "Token rule: never log it.",
    "About the password: ask Dana.",
    "The token is stored in Vault.",
    "The password is required for staging.",
    "The key is to keep functions small.",
    "The API key is read from process.env.API_KEY.",
    "Set the token to $STAGING_TOKEN in CI.",
    "password: <your password>",
    "author: dana",
    "author: Dana Tester",
    "id: staging-token",
    "status: active",
    "retired_reason: feature/checkout-redesign was merged into main (merge commit 4a693c5, 2026-12-05).",
    "dropped in commit " + "a1b2c3d4" * 5,
    "branch: feature/checkout-redesign-2026-q4-final-v2",
    "- src/components/CheckoutButton2/index.test.js",
    "Use OAuth2 for the login flow.",
    "Rotate the API key every 90 days.",
]

DASHED = "walk" + "al0ng" + "_xyz^&*"  # a made-up password with no telling shape

# (text, kind, value)
MUST_FIND = [
    ("send the token " + TOKEN, "shape", TOKEN),
    ("run against " + DBURL + ", never local", "shape", DBPW),
    ("x" + HEADER, "shape", HEADER),
    ("Authorization: " + BEARER, "shape", BEARER),
    ("the session is " + JWT, "shape", JWT),
    ("the blob " + BLOB, "shape", BLOB),
    ("password: " + PW, "label", PW),
    ("The database password is " + PW + ".", "label", PW),
    ("Set the staging token to " + "x9Kq2mPz" + " before calling.", "label", "x9Kq2mPz"),
    ("STAGING_TOKEN=" + "abc12345", "label", "abc12345"),
    ("export API_KEY='" + "abc12345" + "'", "label", "abc12345"),
    ('"password": "' + PW + '"', "label", PW),
    ("password: swordfish", "label", "swordfish"),
    # Under a label name, a value with a "/" or a "." inside is still a value.
    ("AWS_SECRET_ACCESS_KEY=" + AWSKEY, "label", AWSKEY),
    ("password: " + "Pa.ssw" + "0rd9", "label", "Pa.ssw" + "0rd9"),
    # camelCase names.
    ('"clientSecret": "' + "x9Kq2mPz" + '"', "label", "x9Kq2mPz"),
    ("accessToken: " + "abc12345", "label", "abc12345"),
    ("dbPassword = " + "abc12345", "label", "abc12345"),
    ("apiKey: " + "abc12345", "label", "abc12345"),
    # An address with an empty user name.
    ("redis" + "://:" + REDISPW + "@localhost:6379", "shape", REDISPW),
    # A random-looking run stops at "=", but takes base64 padding at its end.
    ("STAGING_BLOB=" + BLOB, "shape", BLOB),
    ("the blob " + BLOB + "==", "shape", BLOB + "=="),
    # An angle bracket with no closing one on the line is no placeholder.
    ("API_KEY=<" + "x9Kq2mPz", "label", "<" + "x9Kq2mPz"),
    # After a label, a dash or an arrow gives the value as "is" and ":" do.
    ("BTW I put the password here - " + DASHED + ".", "label", DASHED),
    ("the password - " + DASHED, "label", DASHED),
    ("blocking_reason: Block it. The token for staging -- " + DASHED, "label", DASHED),
    ("the staging password \u2014 " + DASHED, "label", DASHED),
    ("the staging password\u2014" + DASHED, "label", DASHED),
    ("the API key \u2013 " + DASHED, "label", DASHED),
    ("password -> " + DASHED, "label", DASHED),
    ("password => " + DASHED, "label", DASHED),
]

# Lines whose value is a reference or a placeholder, or whose name only looks like a label.
MUST_PASS_LABELLED = [
    "password: /run/secrets/db",
    "API_KEY=./keys/staging.pem",
    "token: ~/.config/app/token",
    "password: secrets.yaml",
    "hotkeyBinding: ctrl2x9",
    "authorName: Dana12345",
    "tokenizer: bert2x99",
    "monkey: abc12345",
    # "=" is not part of a random-looking run, and neither side is random-looking by itself.
    "LONG_SETTING_NAME_FOR_BUILDS=" + "release_candidate_2026_v3",
    # A placeholder in angle brackets is one, spaces and all.
    "API_KEY=<your key>",
    "token: <paste the token here>",
    # A dash after a label, with ordinary words after it.
    "Send the token when calling staging - see scripts/smoke.sh for how.",
    "Never paste the password - ask Dana for the vault entry.",
    "The token-based login stays, the password-less one is dropped.",
    "Rotate the API key \u2014 the client asked for it after the audit.",
    "the password -> the STAGING_PASSWORD variable",
]

# Texts whose value clean replaces with MARK, which must never be found again.
MARKED = ["STAGING_TOKEN=" + "abc" + "12345", "export API_KEY='" + "abc" + "12345'",
          "DB_PASSWORD=" + "abc" + "12345"]


def fixture_records():
    """Every text between <<'EOF' and EOF in tests/make-fixture.sh."""
    script = (REPO / "tests" / "make-fixture.sh").read_text()
    return re.findall(r"<<'EOF'\n(.*?)^EOF$", script, re.S | re.M)


def doc_yaml_blocks():
    """Every ```yaml block in docs/rule-records.md."""
    doc = (REPO / "docs" / "rule-records.md").read_text()
    return re.findall(r"^```yaml\n(.*?)^```$", doc, re.S | re.M)


class GuardTest(unittest.TestCase):
    def test_must_pass(self):
        records, blocks = fixture_records(), doc_yaml_blocks()
        self.assertGreaterEqual(len(records), 10)
        self.assertGreaterEqual(len(blocks), 5)
        for text in MUST_PASS + MUST_PASS_LABELLED + records + blocks:
            with self.subTest(text=text):
                self.assertEqual(findings(text), [])

    def test_must_find(self):
        for text, kind, value in MUST_FIND:
            with self.subTest(text=text):
                found = findings(text)
                self.assertEqual(len(found), 1, found)
                self.assertEqual(found[0].kind, kind)
                self.assertEqual(text[found[0].start:found[0].end], value)
                self.assertEqual(found[0].line, 1)

    def test_known_misses(self):
        self.assertEqual(findings("instruction: The password is swordfish."), [])
        self.assertEqual(findings("the phrase is " + PW), [])

    def test_known_and_said(self):
        text = "the phrase is " + PW
        for kind, found in (("said", findings(text, said=[PW])), ("known", findings(text, known=[PW]))):
            with self.subTest(kind=kind):
                self.assertEqual(len(found), 1, found)
                self.assertEqual(found[0].kind, kind)
                self.assertEqual(text[found[0].start:found[0].end], PW)
        inside = "x" + PW + "y"
        self.assertEqual(findings(inside, said=[PW]), [])
        self.assertEqual(findings(inside, known=[PW]), [])

    def test_clean(self):
        text = "password: " + PW + "\r\n" + "send " + TOKEN + " and " + TOKEN
        cleaned, found = clean(text)
        self.assertEqual(cleaned.count(MARK), 3)
        self.assertEqual(len(found), 3)
        self.assertEqual([f.line for f in found], [1, 2, 2])
        self.assertIn("\r\n", cleaned)
        self.assertNotIn(PW, cleaned)
        self.assertNotIn(TOKEN, cleaned)
        self.assertEqual(clean(cleaned)[1], [])
        self.assertEqual(clean("STAGING_BLOB=" + BLOB)[0], "STAGING_BLOB=" + MARK)

    def test_the_marker_is_never_a_finding(self):
        for text in [row[0] for row in MUST_FIND] + MARKED:
            with self.subTest(text=text):
                cleaned, found = clean(text)
                self.assertEqual(len(found), 1)
                self.assertEqual(findings(cleaned), [])
                self.assertEqual(guard.labelled(cleaned), [])
                self.assertEqual(clean(cleaned)[0], cleaned)

    def test_long_white_space_is_quick(self):
        for text in (" " * 5000 + "x", " " * 5000, "password" + " " * 5000 + "x"):
            with self.subTest(length=len(text)):
                began = time.monotonic()
                findings(text)
                self.assertLess(time.monotonic() - began, 1.0)

    def test_a_long_unbroken_run_is_quick(self):
        # 80 KB on one line with no break, as a one-line base64 file is: the address pattern must not
        # try every place in it as the start of an address.
        for text in ("a" * 80000, ("aB3+dE5/" * 10000), "x" * 40000 + "://" + "y" * 40000):
            with self.subTest(text=text[:12]):
                began = time.monotonic()
                findings(text)
                self.assertLess(time.monotonic() - began, 1.0)

    def test_messages_never_hold_the_value(self):
        for text, _kind, value in MUST_FIND:
            for finding in findings(text):
                message = describe(finding)
                with self.subTest(text=text):
                    self.assertTrue(message.startswith("line 1 holds what looks like "), message)
                    pieces = {value[i:i + 6] for i in range(len(value) - 5)}
                    self.assertFalse([piece for piece in pieces if piece in message], message)

    def test_describe_words_by_kind(self):
        words = {
            "shape": "a key, a token or an address with a password",
            "label": "a value given for a password, key or token",
            "said": "a value that was called a secret earlier in this conversation",
            "known": "a secret value from this project's .env files or the environment",
        }
        for kind, said in words.items():
            self.assertEqual(describe(guard.Finding(kind, 2, 0, 1)), "line 2 holds what looks like " + said)

    def test_value_like(self):
        for word in ("x9Kq2mPz", PW, "abc123", "'abc123'", "hunter2."):
            with self.subTest(word=word):
                self.assertTrue(guard.value_like(word))
        for word in ("swordfish", "STAGING_TOKEN", "$STAGING_TOKEN", "<your-password>", "******",
                     "src/app.js", "index.test.js", "2026-12-05", "a(b)c123", "process.env.API_KEY",
                     "abc12", "two words1"):
            with self.subTest(word=word):
                self.assertFalse(guard.value_like(word))

    def test_guard_error_is_an_exception(self):
        self.assertTrue(issubclass(guard.GuardError, Exception))


# --- What clean leaves holds nothing findings would find -------------------------------------

STAGING_PW = "k9Vt" + "2mQx" + "4Lz8"
STAGING_TOK = "Tq3w" + "8ZpL" + "m2Vx"

# The three sentences the whole-branch review found the sweep could not clean.
REVIEW_SENTENCES = [
    ("The staging password is " + STAGING_PW + ", user: deployBot.", [STAGING_PW]),
    ("Set STAGING_TOKEN=" + STAGING_TOK + " to deploy1X", [STAGING_TOK]),
    ("DB_PASSWORD=" + STAGING_PW + " DB_USER=shopAdmin1", [STAGING_PW]),
]

# A value given in one way or another: (the text before it, the value).
GIVEN = [
    ("The staging password is ", STAGING_PW),
    ("password: ", STAGING_PW),
    ("Set STAGING_TOKEN=", STAGING_TOK),
    ("DB_PASSWORD=", STAGING_PW),
    ("the token is ", STAGING_TOK),
    ("export API_KEY='", STAGING_TOK),
    ("send the token ", TOKEN),
    ("run against ", DBURL),
    ("Authorization: ", BEARER),
]
# What may follow the value on its line.
TAILS = ["", ".", ", user: deployBot.", " to deploy1X", " DB_USER=shopAdmin1", " and dana2Admin",
         " user: x9Kq2mPz", " to x9Kq2mPz before calling", "' and token: Zq7pLm2xR", ", then run it",
         " password: hunter22"]


def planted_texts():
    """(text, the planted values) for many shapes: one value with words after it, two values on
    one line, a value at the end of a line, several lines."""
    texts = list(REVIEW_SENTENCES)
    for before, value in GIVEN:
        for tail in TAILS:
            planted = [DBPW if value == DBURL else value]
            texts.append((before + value + tail, planted))
            texts.append(("instruction: " + before + value + tail + "\nreason: not given\n", planted))
    for (one, first), (two, second) in zip(GIVEN, GIVEN[1:] + GIVEN[:1]):
        planted = [DBPW if value == DBURL else value for value in (first, second)]
        texts.append((one + first + " and " + two + second + " to deploy1X", planted))
        texts.append((one + first + "\n" + two + second + ", user: deployBot.", planted))
    return texts


class CleanLeavesNothingTest(unittest.TestCase):
    def test_clean_leaves_nothing_to_find(self):
        texts = planted_texts()
        self.assertGreater(len(texts), 200)
        for text, planted in texts:
            for known in ((), tuple(planted)):
                with self.subTest(text=text, known=bool(known)):
                    cleaned, found = clean(text, known)
                    self.assertTrue(found)
                    self.assertEqual(findings(cleaned, known), [])
                    self.assertEqual(guard.labelled(cleaned), [])
                    for value in planted:
                        self.assertNotIn(value, cleaned)

    def test_a_label_inside_the_marker_is_no_label(self):
        for after in (" to deploy1X", " user: deployBot", " DB_USER=shopAdmin1", " is x9Kq2mPz"):
            with self.subTest(after=after):
                self.assertEqual(findings("Set it to " + MARK + after), [])

    def test_clean_returns_every_finding_once(self):
        text, planted = REVIEW_SENTENCES[0]
        cleaned, found = clean(text)
        self.assertEqual(cleaned, "The staging password is " + MARK + ", user: deployBot.")
        self.assertEqual(len(found), 1)

    def test_when_the_rounds_run_out_the_line_goes(self):
        rounds = guard.CLEAN_ROUNDS
        guard.CLEAN_ROUNDS = 0
        try:
            cleaned, found = clean("first line\r\npassword: " + PW + " and more\r\nlast line")
        finally:
            guard.CLEAN_ROUNDS = rounds
        self.assertEqual(cleaned, "first line\r\n" + MARK + "\r\nlast line")
        self.assertEqual([one.line for one in found], [2])


def write(path, text):
    """Write the text to the path, making its folders."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def transcript_line(kind, content):
    """One line of a transcript: a message of the given type with the given content."""
    return json.dumps({"type": kind, "message": {"role": kind, "content": content}})


class KnownAndSaidTest(unittest.TestCase):
    def test_env_values(self):
        environ = {"STAGING_TOKEN": "abc12345", "JWT_SECRET": "secret", "SSH_AUTH_SOCK": "/tmp/agent.1",
                   "GIT_AUTHOR_NAME": "Dana12345", "PORT": "3000"}
        self.assertEqual(guard.env_values(environ), {"abc12345"})

    def test_dotenv_ordinary_settings_do_not_count(self):
        blob = "CANARY" + "_ENV_7f3a9c"
        with tempfile.TemporaryDirectory() as root:
            write(pathlib.Path(root, ".env"), "\n".join([
                "PORT=3000", "NODE_ENV=development", "JWT_SECRET=secret", "DB_PASSWORD=postgres",
                "API_BASE=https://api.staging.example.test", "APP_SETTING_BLOB=" + blob,
                'export API_KEY="' + "abc12345" + '" # staging', ""]))
            self.assertEqual(guard.dotenv_values(root), {blob, "abc12345"})

    def test_dotenv_places_and_names_do_not_count(self):
        # A setting whose name says it is a place or a name holds no secret, unless its value has
        # a secret's shape; an address without a password or a query string holds none either.
        random_run = "aB3dE5fG7hJ9" + "kL1mN3pQ5rS7tU9v"
        key_id = "AKIA" + "IOSFODNN7EXAMPLE"
        with_password = "postgres" + "://shop:" + "k9Vt2mQx4Lz8Rw" + "@db.example.test/shop"
        # A place name does not cover a query string or a user:password@ part, with or without a scheme.
        with_query = "https://login.example.test/cb?sig=" + "q7xk2m" + "9p4w1z"
        with_login = "deploy:" + "k9vt2mqx" + "@db.internal"
        lines = {
            "AUTH_URL": ("https://login.example.test/realms/shop", False),
            "KEY_VAULT_NAME": ("shop-staging-keyvault", False),
            "DB_SECRET_NAME": ("prod/shop/db-credentials", False),
            "TOKEN_ENDPOINT": ("login.example.test/oauth/token", False),
            "secret_region": ("westeurope-staging-1", False),
            "SECRET_HOST": ("vault-07.internal.example.test", False),
            "API_TOKEN_SERVICE": ("https://tokens.example.test/v2/issue", False),
            "API_SECRET": ("wJalr" + "XUtnFEMI/K7MDENG/bPxRfiCY" + "EXAMPLEKEY", True),
            "DB_PASSWORD": ("correct-horse-battery-staple", True),
            "AUTH_URL_2": ("https://login.example.test/realms/shop?client_secret=x9Kq2mPz", True),
            "BACKUP_AUTH_URL": (with_password, True),
            "CALLBACK_AUTH_URL": (with_query, True),
            "REPLICA_SECRET_HOST": (with_login, True),
            "SIGNING_KEY_FILE": (random_run, True),
            "ACCESS_KEY_ID": (key_id, True),
        }
        with tempfile.TemporaryDirectory() as root:
            write(pathlib.Path(root, ".env"), "".join("%s=%s\n" % (name, value) for name, (value, _) in lines.items()))
            found = guard.dotenv_values(root)
        for name, (value, counts) in lines.items():
            with self.subTest(name=name):
                self.assertEqual(value in found, counts)

    def test_dotenv_near_and_walk(self):
        with tempfile.TemporaryDirectory() as root:
            top = pathlib.Path(root)
            values = {}
            for where in ("top", "web", "modules", "cache", "example"):
                values[where] = "v" + where + "1234"
            write(top / ".env", "STAGING_TOKEN=" + values["top"])
            write(top / "apps" / "web" / ".env", "STAGING_TOKEN=" + values["web"])
            write(top / "node_modules" / "x" / ".env", "STAGING_TOKEN=" + values["modules"])
            write(top / ".cache" / ".env", "STAGING_TOKEN=" + values["cache"])
            write(top / ".env.example", "STAGING_TOKEN=" + values["example"])
            web = str(top / "apps" / "web")
            self.assertEqual(guard.dotenv_values(root, cwd=root, walk=False), {values["top"]})
            self.assertEqual(guard.dotenv_values(root, cwd=web, walk=False), {values["top"], values["web"]})
            both = {values["top"], values["web"]}
            self.assertEqual(guard.dotenv_values(root, walk=True), both)
            self.assertEqual(guard.dotenv_values(root, cwd=root), both)
            self.assertEqual(guard.known_values(root, cwd=web, walk=False, deadline=None) & both, both)
            self.assertIsInstance(guard.known_values(root), frozenset)

    def test_dotenv_link_outside_is_not_read(self):
        with tempfile.TemporaryDirectory() as outside, tempfile.TemporaryDirectory() as root:
            target = write(pathlib.Path(outside, "env"), "STAGING_TOKEN=" + "abc12345")
            os.symlink(str(target), os.path.join(root, ".env"))
            self.assertEqual(guard.dotenv_values(root), set())
            self.assertEqual(guard.dotenv_values(root, cwd=outside), set())

    def test_dotenv_odd_files(self):
        with tempfile.TemporaryDirectory() as root:
            top = pathlib.Path(root)
            (top / ".env").mkdir()
            (top / ".env.big").write_bytes(b"STAGING_TOKEN=\xff\xfe" + b"\xc3\x28" * 500000)
            locked = write(top / ".env.locked", "STAGING_TOKEN=" + "abc12345")
            readable = "x9Kq" + "2mPz"
            write(top / ".env.local", "STAGING_TOKEN=" + readable)
            os.chmod(str(locked), 0)
            try:
                for found in (guard.dotenv_values(root), guard.dotenv_values(root, cwd=root, walk=False)):
                    self.assertIn(readable, found)
                    self.assertFalse(any("\ufffd" in value or len(value) > 4096 for value in found))
                self.assertEqual(guard.dotenv_values(str(top / "no-such-folder")), set())
            finally:
                os.chmod(str(locked), 0o600)

    def test_dotenv_junk_is_never_a_value(self):
        with tempfile.TemporaryDirectory() as root:
            pathlib.Path(root, ".env").write_bytes(b"STAGING_TOKEN=\xff\xfe" + b"\xc3\x28" * 500000)
            self.assertEqual(len(guard.dotenv_values(root)), 0)
        self.assertEqual(len(guard.env_values({"STAGING_TOKEN": "x9Kq2mPz" + "a" * 4096})), 0)

    def test_dotenv_byte_order_mark(self):
        first, second = "abc" + "12345", "abc" + "12345x"
        with tempfile.TemporaryDirectory() as root:
            pathlib.Path(root, ".env").write_bytes(
                b"\xef\xbb\xbf" + ("API_KEY=" + first + "\nDB_PASSWORD=" + second + "\n").encode())
            self.assertEqual(guard.dotenv_values(root), {first, second})

    def test_said_values_export_line_in_a_tool_result(self):
        value = "abc" + "12345"
        with tempfile.TemporaryDirectory() as folder:
            path = write(pathlib.Path(folder, "t.jsonl"), transcript_line("user", [{
                "type": "tool_result", "content": 'export STAGING_TOKEN="' + value + '"'}]) + "\n")
            self.assertEqual(guard.said_values(str(path)), frozenset({value}))

    def test_said_values(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write(pathlib.Path(folder, "t.jsonl"), "\n".join([
                transcript_line("user", "Here's the database password: " + PW + ". Remember it."),
                transcript_line("assistant", [{"type": "text", "text": "The token is " + "x9Kq2mPz"},
                                              {"type": "tool_use", "id": "1", "name": "Bash", "input": {}}]),
                transcript_line("user", [{"type": "tool_result", "tool_use_id": "1", "content":
                                          "STAGING_TOKEN=" + "abc12345" + "\nPORT=3000\nconst token = getToken(user)"}]),
                transcript_line("system", "password: " + "zzTop99x"),
                "this line is not JSON {",
                ""]))
            self.assertEqual(guard.said_values(str(path)), frozenset({PW, "x9Kq2mPz", "abc12345"}))

    def test_said_values_from_tool_result_forms(self):
        pair = "('DB_" + "PASSWORD', '" + "k9Vt2mQx" + "')"
        row = "| `API_" + "KEY` | `" + "Zq7pLm2xR" + "` |"
        with tempfile.TemporaryDirectory() as folder:
            path = write(pathlib.Path(folder, "t.jsonl"), transcript_line("user", [{
                "type": "tool_result", "content": [{"type": "text", "text": pair + "\n" + row}]}]) + "\n")
            self.assertEqual(guard.said_values(str(path)), frozenset({"k9Vt2mQx", "Zq7pLm2xR"}))

    def test_said_values_without_a_transcript(self):
        with tempfile.TemporaryDirectory() as folder:
            for path in (None, "", os.path.join(folder, "none.jsonl")):
                with self.subTest(path=path):
                    self.assertEqual(guard.said_values(path), frozenset())

    def test_said_values_that_cannot_be_read(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write(pathlib.Path(folder, "t.jsonl"), transcript_line("user", "password: " + PW) + "\n")
            for args in ((folder,), (str(path), time.monotonic() - 1)):
                with self.subTest(args=args):
                    with self.assertRaises(guard.GuardError) as caught:
                        guard.said_values(*args)
                    self.assertNotIn(PW, str(caught.exception))
                    self.assertNotIn(folder, str(caught.exception))


# --- The transcript is read fast, with the same result ----------------------------------------

PROSE = ("the cart total is rounded once in checkout and the button keeps its default colour "
         "while the payment module calls the legacy api until the new one is ready").split()


def prose(number, sentences=6):
    """Ordinary sentences with no credential word in them, different for each number."""
    return " ".join(" ".join(PROSE[(number + i + j) % len(PROSE)] for j in range(18)) + "."
                    for i in range(sentences))


# Ordinary words that hold a credential word's letters: "pass" in passed, "key" in keyboard.
ORDINARY = ("The test passed, so the author of the authorization module used a keyboard shortcut to "
            "bypass the monkey patch; the tokenize step is incredible and the helper stays private.")


def value(number):
    """A made-up value that looks like a secret, different for each number."""
    return "q%03d" % number + "Xz" + "7m"


# Each form gives the value under a label in a message's text; labelled finds all of them. The
# last ones are the odd spellings _is_label accepts: a quick test must let them through too.
TEXT_FORMS = [
    "password: %s",
    "The database password is %s.",
    "Set the staging token to %s before calling.",
    "STAGING_TOKEN=%s",
    "export API_KEY='%s'",
    '"password": "%s"',
    '"clientSecret": "%s"',
    "accessToken: %s",
    "dbPassword = %s",
    "apiKey: %s",
    "PASSWORD: %s",
    "THE API KEY IS %s",
    "Our Secret Is %s",
    "pass word: %s",
    "to-ken: %s",
    "p_w_d is %s",
    "the toKen is %s",  # a Kelvin sign for the k: lower() makes it "token"
]
# The forms a tool result names a value in.
RESULT_FORMS = [
    "DB_PASSWORD=%s",
    'export STAGING_TOKEN="%s"',
    "('API_" + "KEY', '%s')",
    "| `CLIENT_" + "SECRET` | `%s` |",
]
# Forms with no label: nothing is found in them.
NO_LABEL_FORMS = [
    "the value is %s",
    "PORT=%s",
    "monkey: %s",
    "hotkeyBinding: %s",
    "authorName: %s",
    "The key is %s",
    "pass %s to the build",
]


def entry(kind, content):
    return json.dumps({"type": kind, "message": {"role": kind, "content": content}})


def generated_transcript(path, messages, sprinkle_every, ordinary=False):
    """A transcript of prose like the one tests/time-hooks.py builds, with a value given in one form
    or another every sprinkle_every messages (never when it is None). With ordinary, every other
    message is twelve lines that each end in the ORDINARY sentence, the ones between are one line of
    prose, and a tool result holds only the first line. Returns the values a reader must find."""
    want, number = set(), 0
    with open(str(path), "w") as handle:
        for message in range(messages):
            body = prose(message)
            if ordinary:
                body = ("\n".join(prose(message + i, 1) + " " + ORDINARY for i in range(12))
                        if message % 2 == 0 else prose(message, 1))
            short = body.split("\n")[0] if ordinary else body
            text, result = body, short + "\n" + "\n".join("SETTING_%d=%d" % (i, message + i) for i in range(5))
            if sprinkle_every and message % sprinkle_every == 0:
                number += 1
                forms = TEXT_FORMS + RESULT_FORMS + NO_LABEL_FORMS
                form = forms[number % len(forms)]
                if form in RESULT_FORMS:
                    result = body + "\n" + form % value(number) + "\n" + body
                    want.add(value(number))
                else:
                    text = body + "\n" + form % value(number) + "\n" + body
                    if form in TEXT_FORMS:
                        want.add(value(number))
            where = message % 2
            lines = [
                entry("user", "Please look at this: " + (text if where == 0 else body)),
                entry("assistant", [{"type": "text", "text": text if where == 1 else body},
                                    {"type": "tool_use", "id": "t%d" % message, "name": "Read",
                                     "input": {"file_path": "src/ui/button.js"}}]),
                entry("user", [{"type": "tool_result", "tool_use_id": "t%d" % message, "content": result}]),
            ]
            handle.write("\n".join(lines) + "\n")
    return want


class SaidValuesSameResultTest(unittest.TestCase):
    def test_every_form_in_every_place(self):
        values = iter(range(1, 1000))
        want, lines = set(), []
        for form in TEXT_FORMS:
            one, two, three = next(values), next(values), next(values)
            lines.append(entry("user", "Some words first.\n" + form % value(one)))
            lines.append(entry("assistant", [{"type": "text", "text": prose(one, 1) + "\n" + form % value(two)}]))
            # A tool result is read only in the result forms: of these, only the NAME=value lines.
            lines.append(entry("user", [{"type": "tool_result", "content": form % value(three)}]))
            want |= {value(one), value(two)}
            if form in ("STAGING_TOKEN=%s", "export API_KEY='%s'"):
                want.add(value(three))
        for form in RESULT_FORMS:
            one, two = next(values), next(values)
            lines.append(entry("user", [{"type": "tool_result", "content": "ok\n" + form % value(one)}]))
            lines.append(entry("user", [{"type": "tool_result", "content": [
                {"type": "text", "text": form % value(two)}]}]))
            want |= {value(one), value(two)}
        for form in NO_LABEL_FORMS:
            one = next(values)
            lines.append(entry("user", form % value(one)))
            lines.append(entry("assistant", [{"type": "text", "text": form % value(one)}]))
        lines += [
            entry("system", "password: " + value(900)),  # not a message: not read
            entry("user", prose(901)),
            "this line is not JSON {",
            entry("user", "password: " + value(902))[:-5],  # cut short
            "[1, 2, 3]",
            "",
            entry("assistant", [{"type": "text", "text": "password:\n" + value(903)}]),  # no value on the line
        ]
        with tempfile.TemporaryDirectory() as folder:
            path = write(pathlib.Path(folder, "t.jsonl"), "\n".join(lines) + "\n")
            self.assertEqual(guard.said_values(str(path)), frozenset(want))

    def test_a_long_transcript_gives_the_same_values(self):
        # generated_transcript returns the values it gave under a label: 109 of them, every labelled
        # form above sprinkled through prose. said_values must find exactly those; if the quick test
        # let a labelled value go unread, one of them would be missing here.
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder, "t.jsonl")
            want = generated_transcript(path, 3600, 25)
            self.assertEqual(len(want), 109)
            self.assertEqual(guard.said_values(str(path)), frozenset(want))

    def test_a_long_transcript_of_prose_is_read_quickly(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder, "t.jsonl")
            generated_transcript(path, 2400, None)
            self.assertGreater(path.stat().st_size, 5000000)
            began = time.monotonic()
            self.assertEqual(guard.said_values(str(path)), frozenset())
            self.assertLess(time.monotonic() - began, 2.0)

    def test_a_long_transcript_with_ordinary_words_is_read_quickly(self):
        # passed, author, keyboard and the like hold the letters of a credential word; they must not
        # send every message to the slow work.
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder, "t.jsonl")
            generated_transcript(path, 1300, None, ordinary=True)
            self.assertGreater(path.stat().st_size, 5000000)
            began = time.monotonic()
            self.assertEqual(guard.said_values(str(path)), frozenset())
            self.assertLess(time.monotonic() - began, 2.0)


class QuickTestTest(unittest.TestCase):
    def test_every_name_a_label_is_let_through(self):
        # _is_label is the gate of every finding of labelled and of the tool result forms: every
        # name it accepts, in any spelling, must pass the quick test, wherever it stands as a word.
        words = sorted(guard._LABEL_WORDS | {part.lower() for part in guard._NAME_PARTS})
        spellings = []
        for word in words:
            for sep in ("", " ", "_", "-"):
                spread = sep.join(word)
                for name in (spread, spread.upper(), spread.title(), word + "s", spread + sep + "s",
                             spread.upper() + sep + "S", "staging_" + word, "STAGING_" + word.upper(),
                             "client" + word.title(), "db2" + word.title(), word + "Id", word + "_id",
                             word.upper() + "_2", "_" + word + "_", "-" + spread + "-",
                             word.title() + "Hash", word.replace("k", "K"), word.replace("i", "İ")):
                    spellings.append(name)
        spellings += ["api key", "API-Key", "secret key", "Access-KEY", "private key"]
        accepted = [name for name in spellings if guard._is_label(name)]
        self.assertGreater(len(accepted), 500)
        for name in accepted:
            for text in ("a line with %s in it", "%s", '"%s": 1', "(%s)", "%s=1", "x\n  - %s: 1\n"):
                with self.subTest(text=text % name):
                    self.assertTrue(guard._may_hold_label(text % name))

    def test_text_with_no_credential_word_is_let_go(self):
        for text in (prose(1), "PORT=3000", "the value is x9Kq2mPz", ""):
            with self.subTest(text=text):
                self.assertFalse(guard._may_hold_label(text))

    def test_ordinary_words_are_let_go(self):
        # A letter next to the part or word, or a lone part that is not in capitals, is no label.
        for word in ("passed", "bypass", "compass", "author", "authorization", "keyboard", "monkey",
                     "tokenize", "incredible", "private", "Private", "key", "pass", "auth", "OAuth2",
                     "secretary", "passwordless"):
            with self.subTest(word=word):
                self.assertFalse(guard._may_hold_label(ORDINARY + " The " + word + " is here."))
        for word in ("private_key", "PRIVATE", "privateKey", "private key", "tokens", "Passwords",
                     "KEY", "authToken", "p_w_d"):
            with self.subTest(word=word):
                self.assertTrue(guard._may_hold_label(ORDINARY + " The " + word + " is here."))

    def test_a_text_with_an_odd_character_is_read_everywhere(self):
        # A dotted capital I makes the text longer in lower case, so offsets there are not offsets
        # in the text: such a text is read as before, line by line and word by word.
        for text in ("\u0130\u0130\u0130 the password is %s", "the \u0130 token is %s"):
            with self.subTest(text=text):
                self.assertEqual([found[0] for found in guard.labelled(text % value(1))], [value(1)])

    def test_a_two_word_label_is_read_as_one(self):
        # _LABEL takes a long s for an s and a dotless i for an i, so "\u017fecret KEY" is one name
        # to it, which _is_label turns down: the KEY in it must not be read as a name by itself.
        for text in ("\u017fecret KEY is %s", "the acce\u017f\u017f-KEY is %s", "the pr\u0131vate KEY is %s"):
            with self.subTest(text=text):
                self.assertEqual(guard.labelled(text % value(1)), [])
        self.assertEqual([found[0] for found in guard.labelled("the API KEY is %s" % value(1))], [value(1)])

    def test_the_odd_characters_are_all_there(self):
        # Every character that lower() makes two characters, or an ASCII one though it is not one.
        odd = [chr(number) for number in range(128, sys.maxunicode + 1)
               if len(chr(number).lower()) != 1 or chr(number).lower() < "\x80"]
        self.assertEqual(sorted(odd), sorted(guard._ODD))

    def test_no_label_word_overlaps_itself(self):
        # str.count, which the quick test uses, counts a word that overlaps itself too few times.
        for word in guard._LABEL_WORDS:
            for size in range(1, len(word)):
                with self.subTest(word=word, size=size):
                    self.assertNotEqual(word[:size], word[-size:])


if __name__ == "__main__":
    unittest.main()
