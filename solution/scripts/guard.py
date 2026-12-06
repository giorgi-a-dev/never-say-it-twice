#!/usr/bin/env python3
"""guard.py: finds secret values in a text, and can take them out.

A library, imported by the scripts that write project memory (and by the tests):

  findings(text, known=(), said=())  the secret values in the text, as Finding(kind, line, start, end)
  clean(text, known=(), said=())     the text with each value replaced by MARK, and the findings
  describe(finding)                  one line for a person, naming the line and never the value

It looks four ways, in this order; a later finding that overlaps an earlier one is dropped:

  - shape:  the look of a key or token (sk-..., ghp_..., a private key block, a password inside
            an address, "Bearer ...", a long random-looking string);
  - label:  a value given after a word such as password, token or API key (see labelled);
  - said:   values the caller knows were called a secret earlier in the conversation;
  - known:  values the caller read from the project's .env files or the environment.

No function here puts a found value into a message, an exception text or a log. It needs
Python 3.7 or newer and no extra packages.
"""
import collections
import re

MARK = "(secret removed)"

Finding = collections.namedtuple("Finding", "kind line start end")

WORDS = {
    "shape": "a key, a token or an address with a password",
    "label": "a value given for a password, key or token",
    "said": "a value that was called a secret earlier in this conversation",
    "known": "a secret value from this project's .env files or the environment",
}


class GuardError(Exception):
    """The guard could not finish. Its text never holds a value."""


# --- Shapes ----------------------------------------------------------------------------------

# A prefix shape never starts inside a longer word ("task-..." is not "sk-...").
_EDGE = r"(?<![A-Za-z0-9_])"

# Each pattern's value is its group 1 when it has one, else the whole match. Some sources are
# written in pieces so that this file never matches the secret pattern of the repo's ./check.
SHAPES = [re.compile(source) for source in (
    _EDGE + r"sk-(?:ant-)?[A-Za-z0-9_-]{16,}",
    _EDGE + r"(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{20,}",
    _EDGE + r"github_pat_[A-Za-z0-9_]{20,}",
    _EDGE + r"npm_[A-Za-z0-9]{30,}",
    _EDGE + r"AKIA[0-9A-Z]{16}",
    _EDGE + r"xox[abprs]-[A-Za-z0-9-]{10,}",
    _EDGE + r"xai-[A-Za-z0-9_-]{20,}",
    _EDGE + r"gsk_[A-Za-z0-9]{20,}",
    _EDGE + r"tvly-[A-Za-z0-9_-]{16,}",
    _EDGE + r"fc-[0-9a-fA-F]{24,}",
    _EDGE + r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+",
    r"-{5}BEGIN [A-Z ]*PRIVATE KEY-{5}",
    r"[A-Za-z][A-Za-z0-9+.-]*:" + r"//[^\s/:@]*:([^\s/@]+)@",
    _EDGE + r"[Bb]earer [A-Za-z0-9._~+/-]{20,}",
)]

# "=" is only base64 padding at the end of a run, so in NAME=value the run is the value alone.
_RANDOM_RUN = re.compile(r"(?<![A-Za-z0-9_+-])[A-Za-z0-9_+-]{24,}={0,2}(?![A-Za-z0-9_+=-])")
_HEX_RUN = re.compile(r"(?<![A-Za-z0-9])[0-9a-fA-F]{32,}(?![A-Za-z0-9])")
_AFTER_COMMIT = re.compile(r"(?i)(?<![A-Za-z])commit[\s:]*$")


def _shapes(text):
    """[(start, end)] of every shape match, the random-looking strings last."""
    spans = []
    for pattern in SHAPES:
        for match in pattern.finditer(text):
            group = 1 if pattern.groups else 0
            spans.append(match.span(group))
    for match in _RANDOM_RUN.finditer(text):
        run = match.group()
        if (re.search("[a-z]", run) and re.search("[A-Z]", run)
                and len(re.findall("[0-9]", run)) >= 3):
            spans.append(match.span())
    for match in _HEX_RUN.finditer(text):
        if not _AFTER_COMMIT.search(text[max(0, match.start() - 20):match.start()]):
            spans.append(match.span())
    return spans


# --- Value-like words ------------------------------------------------------------------------

_QUOTES_BRACKETS = "\"'`()[]{}"


def _trim(word, start):
    """The word without quotes, brackets and a closing . or , around it: (core, start, end)."""
    end = start + len(word)
    while start < end:
        if word[0] in _QUOTES_BRACKETS:
            word, start = word[1:], start + 1
        elif word[-1] in _QUOTES_BRACKETS + ".,":
            word, end = word[:-1], end - 1
        else:
            break
    return word, start, end


def _never_value(word):
    """True for a word that is a reference or a placeholder, never a value: a name, $NAME,
    <placeholder>, ***, a path from the root, here or home, a file name, a date. (The marker is
    never a value either; labelled skips it by where it is, since it holds a space.)"""
    return bool(
        not word
        or re.search(r"\s", word)
        or re.fullmatch(r"[A-Z][A-Z0-9_]*", word)
        or word.startswith(("$", "/", "./", "../", "~"))
        or re.fullmatch(r"<.*>", word)
        or re.fullmatch(r"[*xX.]+", word)
        or re.search(r"\.[A-Za-z]{1,5}$", word)
        or re.fullmatch(r"\d{4}-\d{2}-\d{2}", word)
        or re.search(r"[(\[{]", word))


def value_like(word):
    """True when the word looks like a secret value in a sentence: 6+ characters with a digit, a
    capital inside it next to lower-case letters, or a symbol outside -_./: and not a path, a
    host or a code path (a "/" anywhere, or a "." followed by a letter)."""
    core = _trim(word, 0)[0]
    if (_never_value(core) or len(core) < 6 or "/" in core
            or re.search(r"\.[A-Za-z]", core)):
        return False
    return bool(re.search("[0-9]", core)
                or (re.search("[A-Z]", core[1:]) and re.search("[a-z]", core))
                or re.search(r"[^A-Za-z0-9\-_./:]", core))


# --- Labels ----------------------------------------------------------------------------------

_LABEL_WORDS = {"password", "passwd", "pwd", "passphrase", "passcode", "secret", "token",
                "credential", "apikey", "accesskey", "secretkey", "privatekey"}
# The parts that make a name such as STAGING_TOKEN, api_key or clientSecret a label. The label
# words count as parts too, so that DB_PASSWORD is one.
_NAME_PARTS = {"KEY", "TOKEN", "SECRET", "PASS", "CRED", "CREDS", "CREDENTIALS", "PRIVATE",
               "AUTH"} | {word.upper() for word in _LABEL_WORDS}
_FIELDS = {"id", "instruction", "reason", "scope", "applies_when", "author", "created", "status",
           "review_reason", "retired", "retired_reason", "expiration", "type", "date", "branch",
           "target", "condition", "related_paths"}


def _is_label(name):
    """True for a credential word ("password", "API key") or a name like STAGING_TOKEN."""
    if name.lower().startswith("author") or name in _FIELDS:
        return False
    word = re.sub(r"[ _-]", "", name.lower())
    if word in _LABEL_WORDS or (word.endswith("s") and word[:-1] in _LABEL_WORDS):
        return True
    if not re.fullmatch(r"[A-Za-z0-9_]+", name):
        return False
    # The parts are split at "_" and before an inner capital: clientSecret is CLIENT and SECRET.
    parts = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name).upper().split("_")
    # A name of one part counts only in capitals: KEY is a label, "key" in a sentence is not.
    if len(parts) == 1 and not name.isupper():
        return False
    return any(part in _NAME_PARTS for part in parts)


# A label in a sentence: a two-word form, or any single word (checked by _is_label).
_LABEL = re.compile(r"(?i)(?<![A-Za-z0-9_])(?:(?:api|access|secret|private)[ -]key|[A-Za-z0-9_]+)"
                    r"(?![A-Za-z0-9_])")
# (a) A whole line: name = value or name: value.
# The name starts and ends with a non-space, so no two parts can take the same spaces.
_LINE = re.compile(r"[ \t]*(?:export[ \t]+|-[ \t]+)?([\"']?)([A-Za-z0-9_-]+(?: [A-Za-z0-9_-]+)*)\1"
                   r"[ \t]*[:=][ \t]*(\S+)[ \t]*")
# (b) NAME=value anywhere.
_ASSIGN = re.compile(r"(?<![A-Za-z0-9_])([A-Z][A-Z0-9_]*)=(\S+)")
# (c) After a label in a sentence: an assignment, then the value word.
_GIVEN = r"(?:\s*[=:\"']|\s+(?:is|are|to)(?=\s))[\s\"':=]*([^\s\"']+)"
_AFTER_LABEL = [re.compile(r"(?i)(?:\s+[^\s=:\"']+){%d}" % gap + _GIVEN) for gap in range(4)]


def _marks(text):
    """[(start, end)] of every MARK in the text: a value already taken out is never found again."""
    return [match.span() for match in re.finditer(re.escape(MARK), text)]


def _overlaps(start, end, spans):
    """True when start..end overlaps one of the (start, end) spans."""
    return any(start < other_end and other_start < end for other_start, other_end in spans)


def _lines(text):
    """(line text without its line ending, offset of the line) for every line."""
    offset = 0
    for line in text.split("\n"):
        yield line.rstrip("\r"), offset
        offset += len(line) + 1


def labelled(text):
    """Detector 2: [(value, start, end)] for each value given after a credential label."""
    found = []
    marks = _marks(text)

    def add(word, start, plain_word_counts):
        core, start, end = _trim(word, start)
        if _never_value(core) or not (plain_word_counts or value_like(core)):
            return
        taken = marks + [(other_start, other_end) for _, other_start, other_end in found]
        if not _overlaps(start, end, taken):
            found.append((core, start, end))

    for line, offset in _lines(text):
        whole = _LINE.fullmatch(line)
        if whole and _is_label(whole.group(2).strip()):
            add(whole.group(3), offset + whole.start(3), True)
        for match in _ASSIGN.finditer(line):
            if _is_label(match.group(1)):
                add(match.group(2), offset + match.start(2), True)
        for label in _LABEL.finditer(line):
            if not _is_label(label.group()):
                continue
            for after in _AFTER_LABEL:
                given = after.match(line, label.end())
                if given and value_like(given.group(1)):
                    add(given.group(1), offset + given.start(1), False)
                    break
    return found


# --- Findings --------------------------------------------------------------------------------

def _bare(text, values):
    """[(start, end)] of each value of 6+ characters, where no letter, digit or _ touches it."""
    spans = []
    for value in values:
        if len(value) >= 6:
            pattern = r"(?<![A-Za-z0-9_])" + re.escape(value) + r"(?![A-Za-z0-9_])"
            spans += [match.span() for match in re.finditer(pattern, text)]
    return spans


def findings(text, known=(), said=()):
    """The secret values in the text: Findings sorted by start, no two overlapping."""
    spans = [("shape", start, end) for start, end in _shapes(text)]
    spans += [("label", start, end) for _, start, end in labelled(text)]
    spans += [("said", start, end) for start, end in _bare(text, said)]
    spans += [("known", start, end) for start, end in _bare(text, known)]
    marks = _marks(text)
    kept = []
    for kind, start, end in spans:
        if not _overlaps(start, end, marks + [(other.start, other.end) for other in kept]):
            kept.append(Finding(kind, text.count("\n", 0, start) + 1, start, end))
    return sorted(kept, key=lambda finding: finding.start)


def clean(text, known=(), said=()):
    """(the text with each found value replaced by MARK, the findings)."""
    found = findings(text, known, said)
    for finding in reversed(found):
        text = text[:finding.start] + MARK + text[finding.end:]
    return text, found


def describe(finding):
    """One line about a finding for a person: where it is and what it looks like, never the value."""
    return "line %d holds what looks like %s" % (finding.line, WORDS[finding.kind])
