"""gate.py: what one tool call does to project memory. hook.py imports it for the tool event.

    judge(tool_name, tool_input, cwd, plugin_root) -> Verdict(kind, detail)
    names_memory(raw)                              -> whether the raw hook input could concern memory
    after_change(tool_name, tool_input)            -> (text before, text after) for a Write or Edit

The kinds of a verdict:

  ""                   not about memory
  "direct"             changes memory some other way than through the writer: to be refused
  "writer"             the plugin's writer and nothing else (detail: the command)
  "read"               reads the store: the store is to be checked first
  "instruction"        a Write or Edit on CLAUDE.md, CLAUDE.local.md or .claude/rules/ (detail: the path)
  "instruction-shell"  a shell command that names one of those files and is not a plain read (detail: the command)

A shell command is judged by its text only. This is not a shell parser: it takes heredoc bodies
out, splits the rest at ; && || | & and new lines, and judges each part by its first word. It is
built to say "direct" when unsure, and to say "writer" only when the command is plainly the writer
and nothing else, because the hook lets a "writer" call run without asking the person.

It imports only the standard library, so it is cheap to load on every tool call. It never reads
the transcript or a .env file; the only file it opens is the one after_change is asked about.
judge and names_memory never raise, whatever they are given.
"""
import collections
import os
import pathlib
import re

Verdict = collections.namedtuple("Verdict", "kind detail")
NOTHING = Verdict("", "")

STORE = ".project-memory"
INSTRUCTION_NAMES = ("CLAUDE.md", "CLAUDE.local.md")
SKILLS = ("remember", "recheck")  # the two folders that hold a launcher of the writer

# In a shell command: a word that has .project-memory, or an instruction file, as one of its parts.
STORE_WORD = re.compile(r"(?<![\w.-])\.project-memory(?![\w.-])")
INSTRUCTION_WORD = re.compile(r"(?<![\w.-])(?:CLAUDE(?:\.local)?\.md|\.claude/+rules)(?![\w.-])")

# The writer's call, its first line: sh, the launcher, a verb, a name and at most one quoted heredoc.
WRITER_LINE = re.compile(
    r"[ \t]*sh[ \t]+"
    r"(?:\"([^\"$`\\\n]+)\"|'([^'\n]+)'|([A-Za-z0-9_./+-]+))"
    r"[ \t]+(?:keep|retire|review|activate)"
    r"[ \t]+[A-Za-z0-9][A-Za-z0-9._-]*"
    r"(?:[ \t]+<<(?:'([A-Za-z0-9_]+)'|\"([A-Za-z0-9_]+)\"))?"
    r"[ \t]*")

READERS = ("cat", "ls", "head", "tail", "grep", "rg", "wc", "diff", "stat", "file", "tree", "less")
# Options that make a reader write or run something. Long ones are looked for anywhere in the part,
# short ones as a letter of an option word.
WRITING_LONG = {"find": ("-delete", "-exec", "-ok", "-fprint", "-fls"), "git": ("--output", "--config-env"),
                "rg": ("--pre",), "less": ("--log-file", "--LOG-FILE")}
WRITING_SHORT = {"git": "c", "tree": "o", "file": "C", "less": "oO"}
# Redirects that write nowhere: to /dev/null, or from one output to another.
HARMLESS_REDIRECT = re.compile(r"(?:[0-9]*>>?|&>>?)[ \t]*/dev/null(?=$|[\s;&|)])|[0-9]*>&(?:[0-9]+|-)(?=$|[\s;&|)])")

MAX_NESTING = 200  # more substitutions than this in one command: too odd to judge part by part


# --- Paths ------------------------------------------------------------------------------------

def forms(path, cwd):
    """The path joined to cwd, as given (normalised) and with links resolved."""
    joined = os.path.join(cwd, path)
    found = [os.path.normpath(joined)]
    try:
        found.append(os.path.realpath(joined))
    except (OSError, ValueError):
        pass
    return found


def in_store(path, cwd):
    """Whether .project-memory is one of the path's parts, as given or with links resolved."""
    return any(STORE in pathlib.PurePath(form).parts for form in forms(path, cwd))


def is_instruction(path, cwd):
    """CLAUDE.md, CLAUDE.local.md, or a path with the parts .claude and rules in a row."""
    for form in forms(path, cwd):
        parts = pathlib.PurePath(form).parts
        if parts and parts[-1] in INSTRUCTION_NAMES:
            return True
        if any(parts[i] == ".claude" and parts[i + 1] == "rules" for i in range(len(parts) - 1)):
            return True
    return False


# --- The writer -------------------------------------------------------------------------------

def is_writer(command, cwd, plugin_root):
    """Whether the command is the writer and nothing else: its first line is WRITER_LINE with this
    plugin's launcher; with a heredoc, the first line that is exactly the heredoc's word closes it;
    after that (or after the first line, without a heredoc) only blank lines."""
    if not isinstance(plugin_root, str) or not os.path.isabs(plugin_root):
        return False
    lines = command.split("\n")
    match = WRITER_LINE.fullmatch(lines[0])
    if not match:
        return False
    launcher = match.group(1) or match.group(2) or match.group(3)
    word = match.group(4) or match.group(5)
    rest = lines[1:]
    if word:
        if word not in rest:
            return False
        rest = rest[rest.index(word) + 1:]
    if any(line.strip(" \t") for line in rest):
        return False
    target = os.path.realpath(os.path.join(cwd, launcher))
    root = os.path.realpath(plugin_root)
    return target in [os.path.join(root, "skills", skill, "memory.sh") for skill in SKILLS]


# --- Splitting a shell command ----------------------------------------------------------------

class TooOdd(Exception):
    """The command is too odd to be split into parts."""


CODE_SPECIAL = re.compile(r"[\\'\"`$()<>;&|\n#]")
QUOTE_SPECIAL = re.compile(r"[\\\"`$]")


def split_shell(text):
    """The parts of a shell command, and the lines of the heredoc bodies that are not safe to skip.

    Returns (parts, lines). Each part is (start, text, piped, owner): where it starts in the command
    with its quoted heredoc bodies taken out, its text, whether a | follows it, and the substitution
    it belongs to (0 for the command itself). The text of a $( ), ` ` or <( ) stays in the part
    around it, and is also split into parts of its own.

    A quoted heredoc body that is closed is taken out; when it names the store, the line that opened
    it gets the word .project-memory, so the command that reads the body counts as naming the store.
    The body of an unquoted or unclosed heredoc is not skipped: each of its lines is judged alone."""
    out = []
    size = [0]
    owners = [[0, None]]  # [start, end] of each substitution in the cleaned text; 0 is the whole command
    seps = [[]]  # per owner: (start, end, piped) of each separator
    stack = []  # ("dq", None), ("sub", owner), ("bt", owner), ("arith", owner), ("paren", None)
    pending = []  # heredocs opened on the current line: (word or None, quoted, dash)
    lines = []

    def emit(piece):
        if piece:
            out.append(piece)
            size[0] += len(piece)

    def last():
        return out[-1][-1] if out else ""

    def owner():
        for kind, number in reversed(stack):
            if number is not None:
                return number
        return 0

    def separate(piece, piped):
        start = size[0]
        emit(piece)
        seps[owner()].append((start, size[0], piped))

    def open_sub(kind, opener):
        emit(opener)
        if len(owners) > MAX_NESTING:
            raise TooOdd()
        owners.append([size[0], None])
        seps.append([])
        stack.append((kind, len(owners) - 1))

    def close_sub(closer):
        owners[stack.pop()[1]][1] = size[0]
        emit(closer)

    def heredoc(i):
        """Reads <<, <<- and the word after them; returns where the word ends."""
        j = i + 2
        dash = j < n and text[j] == "-"
        j += dash
        while j < n and text[j] in " \t":
            j += 1
        word, quoted, whole = [], False, True
        while j < n and text[j] not in " \t\n;&|<>()":
            ch = text[j]
            if ch in "'\"":
                k = text.find(ch, j + 1)
                if k < 0:
                    whole, j = False, n
                    break
                word.append(text[j + 1:k])
                quoted, j = True, k + 1
            elif ch == "\\":
                word.append(text[j + 1:j + 2])
                quoted, j = True, j + 2
            else:
                word.append(ch)
                j += 1
        word = "".join(word)
        pending.append((word if whole and word and "\n" not in word else None, quoted, dash))
        emit(text[i:j])
        return j

    def bodies(i):
        """At the new line at i: takes out the bodies of the pending heredocs; returns where the
        command goes on."""
        pos, mark = i + 1, False
        for word, quoted, dash in pending:
            start, closed = pos, False
            while pos < n:
                end = text.find("\n", pos)
                end = n if end < 0 else end
                line = text[pos:end]
                if word is not None and (line.lstrip("\t") if dash else line) == word:
                    body, pos, closed = text[start:pos], end + 1, True
                    break
                pos = end + 1
            if not closed:
                body, pos = text[start:], n
            if closed and quoted:
                mark = mark or bool(STORE_WORD.search(body))
            else:
                lines.extend(body.split("\n"))
        del pending[:]
        if mark:
            emit(" " + STORE)
        separate("\n", False)
        return min(pos, n)

    i, n = 0, len(text)
    while i < n:
        context = stack[-1][0] if stack else "top"
        found = (QUOTE_SPECIAL if context == "dq" else CODE_SPECIAL).search(text, i)
        if not found:
            emit(text[i:])
            break
        emit(text[i:found.start()])
        i = found.start()
        c = text[i]
        if c == "\\":
            emit(text[i:i + 2])
            i += 2
        elif context == "dq":
            if c == '"':
                stack.pop()
                emit(c)
                i += 1
            elif c == "`":
                open_sub("bt", c)
                i += 1
            elif text.startswith("$(", i):
                open_sub("sub", "$(")
                i += 2
            else:
                emit(c)
                i += 1
        elif c == "'":
            k = text.find("'", i + 1)
            k = n - 1 if k < 0 else k
            emit(text[i:k + 1])
            i = k + 1
        elif c == '"':
            stack.append(("dq", None))
            emit(c)
            i += 1
        elif c == "`":
            if context == "bt":
                close_sub(c)
            else:
                open_sub("bt", c)
            i += 1
        elif c == "$":
            if text.startswith("$((", i):
                open_sub("arith", "$((")
                stack.append(("paren", None))
                i += 3
            elif text.startswith("$(", i):
                open_sub("sub", "$(")
                i += 2
            elif text.startswith("$'", i):  # $'...' quoting, where \' does not end the quote
                k = i + 2
                while k < n and text[k] != "'":
                    k += 2 if text[k] == "\\" else 1
                emit(text[i:k + 1])
                i = k + 1
            else:
                emit(c)
                i += 1
        elif c == "(":
            if last() in "<>" and last():  # <( ) and >( ), process substitution
                open_sub("sub", c)
            else:
                if context in ("sub", "arith", "paren", "bt"):
                    stack.append(("paren", None))
                emit(c)
            i += 1
        elif c == ")":
            if context == "paren":
                stack.pop()
                emit(c)
            elif context in ("sub", "arith"):
                close_sub(c)
            else:
                emit(c)
            i += 1
        elif c == "#":
            if not out or last() in " \t\n;&|()":  # a comment, up to the end of the line
                k = text.find("\n", i)
                i = n if k < 0 else k
            else:
                emit(c)
                i += 1
        elif c == "<":
            if text.startswith("<<<", i):
                emit("<<<")
                i += 3
            elif text.startswith("<<", i) and context != "arith":
                i = heredoc(i)
            else:
                emit(c)
                i += 1
        elif c == ">" or context == "arith":
            emit(c)
            i += 1
        elif c == "\n":
            if pending:
                i = bodies(i)
            else:
                separate(c, False)
                i += 1
        elif c == ";":
            piece = ";;" if text.startswith(";;", i) else ";"
            separate(piece, False)
            i += len(piece)
        elif c == "&":
            if text.startswith("&&", i):
                separate("&&", False)
                i += 2
            elif last() in "<>" and last() or text.startswith("&>", i):  # >&2, <&0, &>file: redirects
                emit(c)
                i += 1
            else:
                separate(c, False)
                i += 1
        elif c == "|":
            piece = text[i:i + 2] if text.startswith(("||", "|&"), i) else "|"
            separate(piece, piece != "||")
            i += len(piece)
        else:
            emit(c)
            i += 1

    clean = "".join(out)
    parts = []
    for number, (start, end) in enumerate(owners):
        end = len(clean) if end is None else end
        cut = start
        for sep_start, sep_end, piped in sorted(seps[number]):
            parts.append((cut, clean[cut:sep_start], piped, number))
            cut = sep_end
        parts.append((cut, clean[cut:end], False, number))
    parts.sort(key=lambda part: (part[0], part[3]))
    return parts, lines


# --- Judging a shell command ------------------------------------------------------------------

def words_of(part):
    """The part's words, crudely: split at white space, with ( { ! taken off the front and ) } off
    the end of the first word."""
    words = part.split()
    while words and words[0] in ("(", "{", "!"):
        words.pop(0)
    if words:
        words[0] = words[0].lstrip("({").rstrip(")};")
    return [word for word in words if word]


def plain_read(part, words):
    """Whether the part is plainly a read: git, or a reader (find only without an action), with no
    redirect that writes and no option that writes or runs something."""
    first = words[0] if words else ""
    if first not in READERS + ("git", "find"):
        return False
    if ">" in HARMLESS_REDIRECT.sub("", part):
        return False
    if any(option in part for option in WRITING_LONG.get(first, ())):
        return False
    letters = WRITING_SHORT.get(first, "")
    for word in words[1:]:
        word = word.strip("'\"")
        if word.startswith("-") and not word.startswith("--") and any(letter in word[1:] for letter in letters):
            return False
    return True


def cd_into_store(words, part, cwd):
    if not words or words[0] not in ("cd", "pushd"):
        return False
    if STORE_WORD.search(part):
        return True
    target = words[1].strip("'\"") if len(words) > 1 else ""
    return bool(target) and in_store(target, cwd)


def judge_shell(command, cwd):
    """The verdict for a shell command that is not the writer."""
    here_in_store = bool(cwd) and in_store(cwd, cwd)
    try:
        parts, lines = split_shell(command)
    except TooOdd:
        if here_in_store or STORE_WORD.search(command):
            return Verdict("direct", command)
        return Verdict("instruction-shell", command) if INSTRUCTION_WORD.search(command) else NOTHING

    kinds = set()
    after_cd = False
    piped_store = {}  # per substitution: whether the part before was a store part followed by |
    judged = [(text, piped, number) for _, text, piped, number in parts] + [(line, False, None) for line in lines]
    for text, piped, number in judged:
        words = words_of(text)
        if not words:
            continue
        names_store = bool(STORE_WORD.search(text)) or here_in_store or after_cd or piped_store.get(number, False)
        if names_store:
            kinds.add("read" if plain_read(text, words) else "direct")
        elif INSTRUCTION_WORD.search(text) and not plain_read(text, words):
            kinds.add("instruction-shell")
        if number is not None:
            piped_store[number] = names_store and piped
            after_cd = after_cd or cd_into_store(words, text, cwd)

    if "direct" in kinds:
        return Verdict("direct", command)
    if "read" in kinds:
        # A read of the store and a write to an instruction file in one command: neither verdict
        # alone covers it, so it is refused.
        return Verdict("direct" if "instruction-shell" in kinds else "read", command)
    if "instruction-shell" in kinds:
        return Verdict("instruction-shell", command)
    return NOTHING


# --- The verdict ------------------------------------------------------------------------------

def judge(tool_name, tool_input, cwd, plugin_root):
    """What the tool call does to memory, as a Verdict. Never raises: when judging fails, a call
    that mentions memory is "direct" and any other is ""."""
    try:
        return judge_call(tool_name, tool_input, cwd, plugin_root)
    except Exception:
        try:
            crude = names_memory(repr(tool_input)) or (isinstance(cwd, str) and STORE in cwd)
        except Exception:
            crude = True
        return Verdict("direct", "") if crude else NOTHING


def judge_call(tool_name, tool_input, cwd, plugin_root):
    given = tool_input if isinstance(tool_input, dict) else {}
    cwd = cwd if isinstance(cwd, str) else ""

    def text(key):
        value = given.get(key)
        return value if isinstance(value, str) else ""

    if tool_name in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        path = text("notebook_path" if tool_name == "NotebookEdit" else "file_path")
        if not path:
            return NOTHING
        full = os.path.normpath(os.path.join(cwd, path))
        if in_store(path, cwd):
            return Verdict("direct", full)
        if is_instruction(path, cwd):
            return Verdict("instruction", full)
        return NOTHING
    if tool_name == "Read":
        path = text("file_path")
        if path and in_store(path, cwd):
            return Verdict("read", os.path.normpath(os.path.join(cwd, path)))
        return NOTHING
    if tool_name in ("Grep", "Glob"):
        place = text("path") or cwd  # without a path, a search runs in the working folder
        pattern = text("glob") if tool_name == "Grep" else text("pattern")
        if place and in_store(place, cwd):
            return Verdict("read", os.path.normpath(os.path.join(cwd, place)))
        if STORE_WORD.search(pattern):  # aimed into the store by its pattern
            return Verdict("read", os.path.normpath(os.path.join(cwd, place)))
        return NOTHING
    if tool_name == "Bash":
        command = text("command")
        if not command:
            return NOTHING
        if is_writer(command, cwd, plugin_root):
            return Verdict("writer", command)
        return judge_shell(command, cwd)
    return NOTHING


def names_memory(raw):
    """A crude first test on the raw hook input: whether it mentions the store, an instruction file
    or the writer's launcher. False means the call is certainly not about memory by its text; a
    path through a link into the store is not seen here."""
    try:
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", "replace")
        if not isinstance(raw, str):
            return False
        raw = raw.replace("\\/", "/")
        return any(mark in raw for mark in (STORE, "CLAUDE.md", "CLAUDE.local.md", ".claude/rules", "/memory.sh"))
    except Exception:
        return True


# --- An instruction file after the change -----------------------------------------------------

def read_text(path):
    """The file's text, or None when it is missing, not a regular file, a .env file or unreadable."""
    if not path or os.path.basename(path).startswith(".env") or not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


def after_change(tool_name, tool_input):
    """(text before, text after) for a Write or Edit; ("", the new text) when the file cannot be
    read or the Edit's old_string is not in it. A relative path is taken from the current folder."""
    given = tool_input if isinstance(tool_input, dict) else {}

    def text(key):
        value = given.get(key)
        return value if isinstance(value, str) else ""

    new = text("content") if tool_name == "Write" else text("new_source") if tool_name == "NotebookEdit" \
        else text("new_string")
    try:
        if tool_name == "Write":
            return (read_text(text("file_path")) or "", new)
        if tool_name == "Edit":
            before, old = read_text(text("file_path")), text("old_string")
            if before is None or not old or old not in before:
                return ("", new)
            return (before, before.replace(old, new) if given.get("replace_all") is True else before.replace(old, new, 1))
        if tool_name == "MultiEdit":
            edits = [edit for edit in given.get("edits") or [] if isinstance(edit, dict)]
            news = "\n".join(edit.get("new_string") for edit in edits if isinstance(edit.get("new_string"), str))
            before = read_text(text("file_path"))
            after = before
            for edit in edits:
                old, replacement = edit.get("old_string"), edit.get("new_string")
                if after is None or not isinstance(old, str) or not old or old not in after \
                        or not isinstance(replacement, str):
                    return ("", news)
                after = after.replace(old, replacement) if edit.get("replace_all") is True \
                    else after.replace(old, replacement, 1)
            return (before, after) if after is not None else ("", news)
    except Exception:
        return ("", new)
    return ("", new) if tool_name == "NotebookEdit" else ("", "")
