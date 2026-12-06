#!/usr/bin/env python3
"""Tests for solution/scripts/guard.py, the detector that finds secret values in a text.

Run: python3 tests/test_guard.py

Every made-up secret here is built at run time by joining pieces, so that no file in the repo
holds one whole (./check looks for them).
"""
import pathlib
import re
import sys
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
]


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
        for text in MUST_PASS + records + blocks:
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


if __name__ == "__main__":
    unittest.main()
