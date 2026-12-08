#!/usr/bin/env python3
"""guard.py: finds secret values in a text, and can take them out.

A library, imported by the scripts that write project memory (and by the tests):

  findings(text, known=(), said=())  the secret values in the text, as Finding(kind, line, start, end)
  clean(text, known=(), said=())     the text with each value replaced by MARK, and the findings
  describe(finding)                  one line for a person, naming the line and never the value

and gathers the values to pass as known and said:

  env_values(environ=None)           secret values among the environment variables
  dotenv_values(root, cwd=None, walk=True, deadline=None)
                                     secret values in the project's .env files
  known_values(root, cwd=None, walk=True, deadline=None)
                                     both of the above, as a frozenset
  said_values(transcript_path, deadline=None)
                                     values called a secret earlier, read from the transcript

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
import json
import os
import re
import time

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
    # An address starts only where a scheme can start, and a scheme is short: on a long run with
    # no break, the search does not try every place in it.
    r"(?<![A-Za-z0-9+.-])[A-Za-z][A-Za-z0-9+.-]{0,31}:" + r"//[^\s/:@]*:([^\s/@]+)@",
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


# The quick test, which lets most ordinary text go without the slow work. _spots finds the places
# where a name _is_label accepts could stand. labelled reads only the lines that hold one, and puts
# only the words over one to _is_label; _result_values reads only a text that holds one. Every word
# and line left out would have been turned down by _is_label, so the result is the same.
#
# Why no name _is_label accepts is missed:
#   - Every name labelled and _result_values put to _is_label stands on one line, as a whole word:
#     no letter, digit or "_" stands just before or after it. Each form's pattern makes sure of that;
#     in a sentence, a two-word label such as "API key" is one name. (A new form that takes a name
#     from inside a word, or over two lines, must change _spots too.)
#   - A text with a dotted capital I or a Kelvin sign is read everywhere, as if every place were a
#     spot. In any other text, lower() makes each character one character, an ASCII one only when it
#     was one, so an offset in the text in lower case is the same offset in the text.
#   - A label word: _is_label accepts a name that, in lower case and without " ", "_" and "-", is a
#     label word or one plus "s". The word's letters stand in the name in order, with only those three
#     between them, and only those three before the first letter or after the last one (or after the
#     "s"). So no letter or digit stands just before the first letter, nor just after the last one or
#     after an "s" there: _word_at checks that. A word with nothing between its letters is a name part
#     too, so the search for parts finds it. When the text without " ", "_" and "-" holds a word more
#     often than the text does, the word stands spread out somewhere, and its _SPREAD pattern finds it.
#   - A name part: _is_label accepts a name of ASCII letters, digits and "_" when one of its parts is
#     a name part. A part starts at the start of the name, after "_", or at a capital after a small
#     letter or a digit. It ends at the end of the name, before "_", or where a capital follows a small
#     letter or digit. A name of one part counts only in capitals; a part with no letter, digit or "_"
#     on either side is the whole name, so then it must be in capitals. _part_at checks all this.
# So passed, bypass, author, keyboard, monkey, tokenize and incredible are let go: a letter stands
# just next to the part or word in them. "private", "key" or "pass" alone in a sentence is let go
# too: it would be a name of one part, not in capitals, and not a label word.
def _shortest(words):
    """The words that hold no shorter one of them: where a longer one is, a shorter one is too."""
    return sorted(word for word in words if not any(other != word and other in word for other in words))


_ROOTS = _shortest({part.lower() for part in _NAME_PARTS})
# Each name part in lower case, with a shortest part it holds: text without that one holds no
# such part either.
_PARTS = [(part, next(root for root in _ROOTS if root in part))
          for part in sorted(part.lower() for part in _NAME_PARTS)]
_SEPARATORS = str.maketrans("", "", " _-")
_SPREAD = [(word, re.compile("[ _-]*".join(word))) for word in sorted(_LABEL_WORDS)]
_ALNUM = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789")
_SMALL_OR_DIGIT = frozenset("abcdefghijklmnopqrstuvwxyz0123456789")
_CAPITALS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
# The only characters lower() makes two characters, or an ASCII one: the dotted capital I, the
# Kelvin sign. (A test checks this over every character.)
_ODD = ("\u0130", "\u212a")


def _part_at(text, start, end):
    """True when text[start:end], a name part in some letter case, could be a part of a name."""
    before = text[start - 1] if start else ""
    after = text[end:end + 1]
    edge_before = before not in _ALNUM and before != "_"
    edge_after = after not in _ALNUM and after != "_"
    if edge_before and edge_after:
        return text[start:end].isupper()
    return ((edge_before or before == "_" or (before in _SMALL_OR_DIGIT and text[start] in _CAPITALS))
            and (edge_after or after == "_" or (text[end - 1] in _SMALL_OR_DIGIT and after in _CAPITALS)))


def _word_at(text, start, end):
    """True when text[start:end], a label word, could be a whole name: no letter or digit just
    before it, and none just after it or after an "s" there."""
    if start and text[start - 1] in _ALNUM:
        return False
    after = text[end:end + 1]
    if after in ("s", "S"):
        after = text[end + 1:end + 2]
    return after not in _ALNUM


def _spots(text):
    """Where a name _is_label accepts could start in the text: a sorted list of offsets, empty
    when there is none. None when the text holds a character of _ODD: then every place counts."""
    if not text.isascii() and any(odd in text for odd in _ODD):
        return None
    low = text.lower()
    roots = {root for root in _ROOTS if root in low}
    spots = set()
    for part, root in _PARTS:
        start = low.find(part) if root in roots else -1
        while start >= 0:
            end = start + len(part)
            if _part_at(text, start, end) or (part in _LABEL_WORDS and _word_at(text, start, end)):
                spots.add(start)
            start = low.find(part, start + 1)
    joined = low.translate(_SEPARATORS)
    for word, spread in _SPREAD:
        # A label word never overlaps itself (a test checks this), so count finds every one.
        count = joined.count(word)
        if count and count > low.count(word):
            spots.update(match.start() for match in spread.finditer(low)
                         if _word_at(text, match.start(), match.end()))
    return sorted(spots)


def _may_hold_label(text):
    """False when the text holds no name _is_label could accept; True when it might."""
    return _spots(text) != []


# A label in a sentence: a two-word form, or any single word (checked by _is_label).
_LABEL = re.compile(r"(?i)(?<![A-Za-z0-9_])(?:(?:api|access|secret|private)[ -]key|[A-Za-z0-9_]+)"
                    r"(?![A-Za-z0-9_])")
# One character of a word, as _LABEL counts them.
_WORD = re.compile(r"(?i)[A-Za-z0-9_]")
# (a) A whole line: name = value or name: value.
# The name starts and ends with a non-space, so no two parts can take the same spaces.
_LINE = re.compile(r"[ \t]*(?:export[ \t]+|-[ \t]+)?([\"']?)([A-Za-z0-9_-]+(?: [A-Za-z0-9_-]+)*)\1"
                   r"[ \t]*[:=][ \t]*(\S+)[ \t]*")
# (b) NAME=value anywhere.
_ASSIGN = re.compile(r"(?<![A-Za-z0-9_])([A-Z][A-Z0-9_]*)=(\S+)")
# (c) After a label in a sentence: an assignment, then the value word. What assigns: = : a quote,
# a long dash (\u2013, \u2014), or as a word of its own "is", "are", "to", a hyphen or two, an arrow
# ("the password here - x9Kq2mPz"). A hyphen inside a word (token-based) assigns nothing.
_GIVEN = r"(?:\s*[=:\"'\u2013\u2014]|\s+(?:is|are|to|-{1,2}|->)(?=\s))[\s\"':=>]*([^\s\"']+)"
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


def _spot_lines(text, spots):
    """(line without its line ending, offset of the line, offsets of the spots in it) for each
    line that holds a spot, or for every line with None for the spots when spots is None."""
    if spots is None:
        for line, offset in _lines(text):
            yield line, offset, None
        return
    index = 0
    while index < len(spots):
        start = text.rfind("\n", 0, spots[index]) + 1
        end = text.find("\n", spots[index])
        end = len(text) if end < 0 else end
        here = []
        while index < len(spots) and spots[index] < end:
            here.append(spots[index] - start)
            index += 1
        yield text[start:end].rstrip("\r"), start, here


def _label_from(line, spot):
    """Where _LABEL.finditer(line) starts a match that holds the spot: the start of the word that
    holds it, or the start of the word before when the two are one label such as "API key". (A
    two-word label is always a whole word, one " " or "-", and a whole word "key", and its first
    word is never "key" itself, so the word before starts a match whenever it starts such a label.)"""
    start = spot
    while start and _WORD.match(line, start - 1):
        start -= 1
    before = start - 1
    while before > 0 and _WORD.match(line, before - 1):
        before -= 1
    if before < start - 1 and line[start - 1] in " -":
        pair = _LABEL.match(line, before)
        if pair and pair.end() > start:
            return before
    return start


def _labels(line, here):
    """The matches of _LABEL in the line, in order: every one when here is None; otherwise only
    those that hold one of the offsets in here, which are where a label could be."""
    if here is None:
        yield from _LABEL.finditer(line)
        return
    ahead = 0
    while ahead < len(here):
        label = _LABEL.match(line, _label_from(line, here[ahead]))
        yield label
        while ahead < len(here) and here[ahead] < label.end():
            ahead += 1


def labelled(text):
    """Detector 2: [(value, start, end)] for each value given after a credential label."""
    found = []
    spots = _spots(text)
    if spots == []:
        return found
    marks = _marks(text)

    def add(word, start, plain_word_counts):
        core, start, end = _trim(word, start)
        if _never_value(core) or not (plain_word_counts or value_like(core)):
            return
        # A placeholder in angle brackets is one as a whole, spaces and all: <your key>.
        line_end = text.find("\n", start)
        if core.startswith("<") and ">" in text[start:len(text) if line_end < 0 else line_end]:
            return
        taken = marks + [(other_start, other_end) for _, other_start, other_end in found]
        if not _overlaps(start, end, taken):
            found.append((core, start, end))

    # Every form below takes its label from one line, and a label holds a spot.
    for line, offset, here in _spot_lines(text, spots):
        whole = _LINE.fullmatch(line)
        if whole and _is_label(whole.group(2).strip()):
            add(whole.group(3), offset + whole.start(3), True)
        for match in _ASSIGN.finditer(line):
            if _is_label(match.group(1)):
                add(match.group(2), offset + match.start(2), True)
        for label in _labels(line, here):
            # The word "secret" of a MARK is no label: what follows a removed value is not a value.
            if _overlaps(offset + label.start(), offset + label.end(), marks) or not _is_label(label.group()):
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


CLEAN_ROUNDS = 5


def clean(text, known=(), said=()):
    """(the text with each found value replaced by MARK, the findings).

    A value taken out can bring words after it within reach of a label, so the text is looked at
    again until nothing more is found, at most CLEAN_ROUNDS times. When something is still found
    then, each line that holds it becomes MARK as a whole (and the whole text, if even that is not
    enough): what clean gives back never holds a finding."""
    found_all = []
    for _ in range(CLEAN_ROUNDS):
        found = findings(text, known, said)
        if not found:
            return text, found_all
        found_all += found
        for finding in reversed(found):
            text = text[:finding.start] + MARK + text[finding.end:]
    found = findings(text, known, said)
    if found:
        found_all += found
        lines = text.split("\n")
        for number in {finding.line for finding in found}:
            lines[number - 1] = MARK + ("\r" if lines[number - 1].endswith("\r") else "")
        text = "\n".join(lines)
        if findings(text, known, said):
            text = MARK
    return text, found_all


def describe(finding):
    """One line about a finding for a person: where it is and what it looks like, never the value."""
    return "line %d holds what looks like %s" % (finding.line, WORDS[finding.kind])


# --- Known values: the environment and .env files ------------------------------------------

# Names whose values are never secrets, though some of them hold a label part.
KNOWN_LONGEST = 4096

_NOT_SECRET_NAMES = {"GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME",
                     "GIT_COMMITTER_EMAIL", "SSH_AUTH_SOCK", "XAUTHORITY", "GPG_AGENT_INFO"}


# The last part of a name that says its value is a place or a name, not the secret itself.
_PLACE_PARTS = {"NAME", "URL", "URI", "PATH", "FILE", "DIR", "HOST", "ENDPOINT", "REGION"}
# A user:password@ part at the start of a value, with or without a scheme in front.
_LOGIN_PART = re.compile(r"^(?:[A-Za-z][A-Za-z0-9+.-]*://)?[^/?#@\s:]+:[^/?#@\s]+@")


def _counts(name, value):
    """True when the value of NAME=value is worth matching bare in a text: under a label name a
    value-like word of 6+ characters or one word of 16+; under any other name a generated-looking
    word of 12+ characters with letters and digits, that is not an address, a path, a host, a
    version or a date. Never a value longer than KNOWN_LONGEST, or one holding the character
    that stands for bytes that were not UTF-8 (junk, not a secret). Never, unless the value has
    a secret's shape (see _shapes), a query string (?) or a user:password@ part: a value whose
    name ends in a part of _PLACE_PARTS (AUTH_URL, KEY_VAULT_NAME), or an address with ://."""
    if (name in _NOT_SECRET_NAMES or not value or value.startswith(("/", "~"))
            or len(value) > KNOWN_LONGEST or "\ufffd" in value):
        return False
    one_word = not re.search(r"\s", value)
    if (not _shapes(value) and "?" not in value and not _LOGIN_PART.match(value)
            and (name.split("_")[-1].upper() in _PLACE_PARTS or "://" in value)):
        return False
    if _is_label(name):
        return (value_like(value) and len(value) >= 6) or (one_word and len(value) >= 16)
    return bool(one_word and len(value) >= 12
                and re.search("[A-Za-z]", value) and re.search("[0-9]", value)
                and "://" not in value and "/" not in value
                and not ("." in value and re.fullmatch(r"[A-Za-z0-9.]+", value))
                and not re.match(r"\d{4}-\d{2}-\d{2}", value))


def env_values(environ=None):
    """The secret values among the variables of the environment (os.environ when not given):
    those with a label name and a value of 8+ characters that counts."""
    environ = os.environ if environ is None else environ
    found = set()
    for name, value in list(environ.items()):
        if (isinstance(name, str) and isinstance(value, str) and len(value) >= 8
                and _is_label(name) and _counts(name, value)):
            found.add(value)
    return found


WALK_DEPTH = 4
WALK_FILES = 64
ENV_BYTES = 262144
WALK_SECONDS = 1.0

_SKIP_FOLDERS = {"node_modules", "vendor", "venv", "__pycache__", "dist", "build", "target"}
_ENV_LINE = re.compile(r"[ \t]*(?:export[ \t]+)?([A-Za-z_][A-Za-z0-9_.-]*)[ \t]*=[ \t]*(.*)")


def _is_env_file(name):
    """True for .env and .env.*, but not an example, sample, template or dist file."""
    return ((name == ".env" or name.startswith(".env."))
            and not name.endswith((".example", ".sample", ".template", ".dist")))


def _env_pairs(text):
    """(name, value) for each NAME=value or export NAME=value line; nothing is expanded."""
    for line in text.splitlines():
        match = _ENV_LINE.fullmatch(line)
        if not match:
            continue
        value = match.group(2).strip()
        if value[:1] in ("'", '"') and value.find(value[0], 1) > 0:
            value = value[1:value.find(value[0], 1)]
        else:
            value = re.split(r"[ \t]#", value, 1)[0].strip()
        yield match.group(1), value


def _inside(path, real_root):
    """True when the real path of the path is inside the real root."""
    try:
        real = os.path.realpath(path)
        return os.path.commonpath([real, real_root]) == real_root
    except (OSError, ValueError):
        return False


def dotenv_values(root, cwd=None, walk=True, deadline=None):
    """The secret values in the project's .env files: those in root and cwd, and with walk those
    in the folders under root too, within the walk's limits. A file that is not a regular file
    inside root, or that cannot be read, is passed over."""
    found = set()
    try:
        real_root = os.path.realpath(root)
    except (OSError, TypeError, ValueError):
        return found
    began = time.monotonic()
    stop = began + WALK_SECONDS if deadline is None else min(began + WALK_SECONDS, deadline)
    seen = set()

    def read_folder(folder):
        """Read the .env files of one folder; False once the limits are reached."""
        try:
            names = sorted(os.listdir(folder))
        except (OSError, TypeError, ValueError):
            return True
        for name in names:
            if not _is_env_file(name):
                continue
            if len(seen) >= WALK_FILES or time.monotonic() >= stop:
                return False
            path = os.path.join(folder, name)
            try:
                real = os.path.realpath(path)
                if real in seen or not _inside(path, real_root) or not os.path.isfile(real):
                    continue
                seen.add(real)
                with open(real, "rb") as handle:
                    text = handle.read(ENV_BYTES).decode("utf-8-sig", "replace")
            except (OSError, ValueError):
                continue
            for pair_name, value in _env_pairs(text):
                if _counts(pair_name, value):
                    found.add(value)
        return True

    for folder in [root] + ([cwd] if cwd else []):
        if not read_folder(folder):
            return found
    if not walk:
        return found
    for folder, folders, _files in os.walk(real_root):
        if time.monotonic() >= stop:
            break
        depth = 0 if folder == real_root else os.path.relpath(folder, real_root).count(os.sep) + 1
        folders[:] = sorted(name for name in folders
                            if depth < WALK_DEPTH and not name.startswith(".")
                            and name not in _SKIP_FOLDERS)
        if not read_folder(folder):
            break
    return found


def known_values(root, cwd=None, walk=True, deadline=None):
    """The values known to be secret in this run: from the environment and the .env files."""
    return frozenset(env_values() | dotenv_values(root, cwd, walk, deadline))


# --- Said earlier: the transcript ------------------------------------------------------------

# The forms a tool result can name a secret in: a whole NAME=value or export NAME=value line, the pair as Python
# prints it, and the pair as a row of a markdown table.
_RESULT_LINE = re.compile(r"[ \t]*(?:export[ \t]+)?([A-Za-z_][A-Za-z0-9_]*)=(\S+)[ \t]*")
_RESULT_PAIR = re.compile(r"\(\s*(['\"])([A-Za-z0-9_]+)\1\s*,\s*(['\"])([^'\"\s]+)\3\s*\)")
_RESULT_ROW = re.compile(r"`([A-Za-z0-9_]+)`\s*\|\s*`([^`\s]+)`")


def _unquote(value):
    """The value without one pair of matching quotes around it."""
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def _result_values(text):
    """The values a tool result names under a label name, by the three forms above."""
    if _spots(text) == []:
        return set()
    pairs = []
    for line in text.splitlines():
        match = _RESULT_LINE.fullmatch(line)
        if match:
            pairs.append((match.group(1), _unquote(match.group(2))))
    pairs += [(match.group(2), match.group(4)) for match in _RESULT_PAIR.finditer(text)]
    pairs += [(match.group(1), match.group(2)) for match in _RESULT_ROW.finditer(text)]
    return {value for name, value in pairs if _is_label(name) and _counts(name, value)}


def _message_values(content):
    """The values called secret in one message's content."""
    if isinstance(content, str):
        content = [{"type": "text", "text": content}]
    if not isinstance(content, list):
        return set()
    found = set()
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text" and isinstance(block.get("text"), str):
            found |= {value for value, _, _ in labelled(block["text"]) if value_like(value)}
        elif block.get("type") == "tool_result":
            inner = block.get("content")
            if isinstance(inner, str):
                found |= _result_values(inner)
            elif isinstance(inner, list):
                for part in inner:
                    if (isinstance(part, dict) and part.get("type") == "text"
                            and isinstance(part.get("text"), str)):
                        found |= _result_values(part["text"])
    return found


def said_values(transcript_path, deadline=None):
    """The values called a secret earlier in the conversation, read from the transcript (JSON
    Lines). Empty when there is no transcript; GuardError when it is there but cannot be read,
    or when the deadline (a time.monotonic() value) passes."""
    if not transcript_path or not os.path.exists(transcript_path):
        return frozenset()
    found = set()
    try:
        with open(transcript_path, "rb") as handle:
            for number, raw in enumerate(handle):
                if number % 200 == 0 and deadline is not None and time.monotonic() >= deadline:
                    raise GuardError("the transcript could not be read in time")
                try:
                    entry = json.loads(raw.decode("utf-8", "replace"))
                except (ValueError, RecursionError):
                    continue
                if not isinstance(entry, dict) or entry.get("type") not in ("user", "assistant"):
                    continue
                message = entry.get("message")
                if isinstance(message, dict) and "content" in message:
                    found |= _message_values(message["content"])
    except (OSError, ValueError, TypeError):
        raise GuardError("the transcript could not be read") from None
    return frozenset(found)
