"""gate.py: what one tool call does to project memory. hook.py imports it for the tool event.

    judge(tool_name, tool_input, cwd, plugin_root) -> Verdict(kind, detail)
    writer_folder(command)                         -> the project folder a writer call names, or ""
    writer_text(command)                           -> the writer call without its launcher and folder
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
INSTRUCTION_NAMES = ("claude.md", "claude.local.md")  # compared casefolded
SKILLS = ("remember", "recheck")  # the two folders that hold a launcher of the writer

# In a shell command: a word that has .project-memory, or an instruction file, as one of its parts.
# Names are matched in any case: Windows drives under WSL and the default macOS file system ignore it.
STORE_WORD = re.compile(r"(?<![\w.-])\.project-memory(?![\w.-])", re.IGNORECASE)
INSTRUCTION_WORD = re.compile(r"(?<![\w.-])(?:CLAUDE(?:\.local)?\.md|\.claude/+rules)(?![\w.-])", re.IGNORECASE)

# The writer's call, its first line: sh, the launcher, a verb, a name, at most one project folder
# and at most one quoted heredoc. The folder is absolute and holds only characters that do nothing
# in the shell, bare or in double quotes (and spaces, in double quotes only); no .. part (see is_writer).
WRITER_LINE = re.compile(
    r"[ \t]*sh[ \t]+"
    r"(?:\"(?P<dq>[^\"$`\\\n]+)\"|'(?P<sq>[^'\n]+)'|(?P<bare>[A-Za-z0-9_./+-]+))"
    r"[ \t]+(?P<verb>keep|replace|retire|review|activate|block|unblock|except)"
    r"[ \t]+(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)"
    r"(?:[ \t]+(?:\"(?P<qfolder>/[A-Za-z0-9_./+,@%= -]*)\"|(?P<folder>/[A-Za-z0-9_./+,@%=-]*)))?"
    r"(?:[ \t]+<<(?:'(?P<sqword>[A-Za-z0-9_]+)'|\"(?P<dqword>[A-Za-z0-9_]+)\"))?"
    r"[ \t]*")

READERS = ("cat", "ls", "head", "tail", "grep", "rg", "wc", "diff", "stat", "file", "tree", "less")
# Commands that only talk about the store: they test or print words, or post a message, and write no
# file without a redirect. printf only without -v; [ only with its closing ]. gh only as gh pr or gh
# issue with one of GH_TALKS (checkout, merge, diff and develop write files or branches; close and
# reopen are left out, since gh pr close --delete-branch can switch the checkout), and their
# -b/--body and -t/--title values are messages, as git commit's -m value is.
TALKERS = ("test", "[", "echo", "printf", "gh")
GH_TALKS = ("create", "edit", "comment", "view", "list", "status", "ready", "review")
GH_MESSAGE = ("-b", "--body", "-t", "--title")
# Options that make a reader write or run something. Long ones are looked for anywhere in the part,
# short ones as a letter of an option word.
WRITING_LONG = {"find": ("-delete", "-exec", "-ok", "-fprint", "-fls"),
                "rg": ("--pre",), "less": ("--log-file", "--LOG-FILE")}
WRITING_SHORT = {"tree": "o", "file": "C", "less": "oO"}
# git that names the store is a read only with one of these subcommands (add and commit change the
# repository, not the store), none of these options to git itself, and none of these after it.
GIT_READS = ("status", "diff", "log", "show", "ls-files", "ls-tree", "blame", "grep", "add", "commit",
             "check-ignore")
GIT_OWN_REFUSED = ("-C", "-c", "--git-dir", "--work-tree", "--exec-path", "--config-env")
# git takes a long option by any unambiguous start (--open for --open-files-in-pager), so these are
# looked for by their start: --out(put), --ext(-diff), --exec(-path), --open(-files-in-pager).
GIT_LONG_REFUSED = ("--out", "--ext", "--exec", "--open", "--config-env")
GIT_SHORT_REFUSED = {"grep": "Oc"}  # -O runs a pager program on the files; -c anywhere sets config
# Plain text filters: after a pipe from a read of the store (and naming no store themselves) they are
# reads too. sort, uniq and sed only in the forms plain_filter allows; awk, xargs and tee never.
FILTERS = ("cut", "tr", "nl", "column", "fold", "rev", "expand", "sort", "uniq", "sed")
SORT_REFUSED = ("--output", "--compress-program")  # and any start of them git-style: --out, --comp
SED_PRINT = re.compile(r"[0-9,$pq]+")  # sed -n scripts that only print or quit: no w, W, e or r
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
    """Whether .project-memory is one of the path's parts, in any case, as given or with links resolved."""
    return any(STORE in [part.casefold() for part in pathlib.PurePath(form).parts] for form in forms(path, cwd))


def is_instruction(path, cwd):
    """CLAUDE.md, CLAUDE.local.md, or a path with the parts .claude and rules in a row, in any case."""
    for form in forms(path, cwd):
        parts = [part.casefold() for part in pathlib.PurePath(form).parts]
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
    match = writer_line(lines[0])
    if not match:
        return False
    launcher = match.group("dq") or match.group("sq") or match.group("bare")
    word = match.group("sqword") or match.group("dqword")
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


def writer_line(line):
    """The match of WRITER_LINE on the line, or None; also None when its folder has a .. part."""
    match = WRITER_LINE.fullmatch(line)
    folder = match and (match.group("qfolder") or match.group("folder"))
    if folder and ".." in folder.split("/"):
        return None
    return match


def writer_folder(command):
    """The project folder a writer call names after its name, or "" when it names none (or the
    command is not shaped like a writer call). Never raises. It does not say the call is the writer:
    judge does."""
    try:
        match = writer_line(command.split("\n", 1)[0])
        return (match.group("qfolder") or match.group("folder") or "") if match else ""
    except Exception:
        return ""


def writer_text(command):
    """What of a writer-shaped call is the guard's to search: the verb and the name, then every line
    after the first (the record or the reason, and the closing line). The launcher and the folder are
    left out: one is compared with the plugin's own path and the other holds only inert characters,
    and a hash-named folder must not read as a secret. "" when the command is not writer-shaped.
    Never raises."""
    try:
        first, _, rest = command.partition("\n")
        match = writer_line(first)
        return "%s %s\n%s" % (match.group("verb"), match.group("name"), rest) if match else ""
    except Exception:
        return ""


# --- Splitting a shell command ----------------------------------------------------------------

class TooOdd(Exception):
    """The command is too odd to be split into parts."""


CODE_SPECIAL = re.compile(r"[\\'\"`$()<>;&|\n#]")
QUOTE_SPECIAL = re.compile(r"[\\\"`$]")


def split_shell(text):
    """The parts of a shell command, and the lines of the heredoc bodies that are not safe to skip.

    Returns (parts, lines). Each part is (start, text, piped, owner, marked): where it starts in the
    command with its quoted heredoc bodies taken out, its text, whether a | follows it, the
    substitution it belongs to (0 for the command itself), and whether it is on a line whose heredoc
    body named the store. The text of a $( ), ` ` or <( ) stays in the part around it, and is also
    split into parts of its own. Arithmetic, $(( )) and (( )), is split like commands too, because
    bash may take it for a subshell; << in it is not a heredoc.

    A quoted heredoc body that is closed is taken out; when it names the store, every part of the
    line that opened it is marked, so the command that reads the body counts as naming the store.
    The body of an unquoted or unclosed heredoc is not skipped: each of its lines is judged alone."""
    out = []
    size = [0]
    owners = [[0, None]]  # [start, end] of each substitution in the cleaned text; 0 is the whole command
    seps = [[]]  # per owner: (start, end, piped) of each separator
    stack = []  # ("dq", None), ("sub", owner), ("bt", owner), ("arith", owner or None), ("paren", None)
    pending = []  # heredocs opened on the current line: (word or None, quoted, dash)
    lines = []
    line_start = [0]  # where the current line starts in the cleaned text
    marked = []  # (start, end) of the lines whose quoted heredoc body named the store
    sub_closed = [-1]  # where the cleaned text stood right after the ) that closed a $( ), <( ) or $(( ))

    def emit(piece):
        if piece:
            out.append(piece)
            if "\n" in piece:
                line_start[0] = size[0] + piece.rindex("\n") + 1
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
        sub_closed[0] = size[0]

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
            marked.append((line_start[0], size[0]))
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
            elif text.startswith("((", i):  # (( )), arithmetic
                stack.extend([("arith", None), ("paren", None)])
                emit("((")
                i += 1
            else:
                if context in ("sub", "arith", "paren", "bt"):
                    stack.append(("paren", None))
                emit(c)
            i += 1
        elif c == ")":
            if context == "paren":
                stack.pop()
                emit(c)
            elif context == "arith" and stack[-1][1] is None:
                stack.pop()
                emit(c)
            elif context in ("sub", "arith"):
                close_sub(c)
            else:
                emit(c)
            i += 1
        elif c == "#":
            # A comment, up to the end of the line. After the ) of a grouping ( ) a # starts one; after
            # the ) that closes $( ) or <( ) it is part of the word.
            if not out or last() in " \t\n;&|(" or (last() == ")" and size[0] != sub_closed[0]):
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
        elif c == ">":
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
        for sep_start, sep_end, piped in sorted(seps[number]) + [(end, end, False)]:
            on_marked = any(cut <= mark_end and sep_start >= mark_start for mark_start, mark_end in marked)
            parts.append((cut, clean[cut:sep_start], piped, number, on_marked))
            cut = sep_end
    parts.sort(key=lambda part: (part[0], part[3]))
    return parts, lines


# --- Judging a shell command ------------------------------------------------------------------

def words_of(part):
    """The part's words as the shell sees them, crudely: split at white space, each with every quote
    and backslash taken out wherever it stands (so -de"lete" is -delete), with ( { ! taken off the
    front and ) } off the end of the first word. Every check of a word's meaning goes through here."""
    words = [unquoted(word) for word in part.split()]
    while words and words[0] in ("(", "{", "!"):
        words.pop(0)
    if words:
        words[0] = words[0].lstrip("({").rstrip(")};")
    return [word for word in words if word]


def git_read(part, words):
    """Whether a git part only reads, or changes the repository and not the files: a subcommand of
    GIT_READS, and no option that points git elsewhere, writes a file or runs a program."""
    rest = words[1:]
    while rest and rest[0].startswith("-"):
        if rest[0].startswith(GIT_OWN_REFUSED):
            return False
        rest.pop(0)
    if not rest or rest[0] not in GIT_READS:
        return False
    if any(option in unquoted(part) for option in GIT_LONG_REFUSED):
        return False
    letters = "c" + GIT_SHORT_REFUSED.get(rest[0], "")
    return not any(word.startswith("-") and not word.startswith("--") and any(letter in word[1:] for letter in letters)
                   for word in rest[1:])


EXPANSION = re.compile(r"\$[A-Za-z_{(0-9@*#?!$-]|`")


MESSAGE_OPTION = re.compile(r"-[A-Za-z]*m")  # -m, or a bundle of short options ending in m: -am, -asm
QUOTED_WORD = re.compile(r'"[^"]*"')  # one double-quoted string, nothing glued before or after it


def is_message(raw, number, message):
    """Whether raw[number] is a message of git commit (message "git") or of gh pr and gh issue
    (message "gh"): one double-quoted string right after its option, or --option="…" as one word."""
    word, before = raw[number], raw[number - 1] if number > 0 else ""
    if message == "git":
        after, glued = MESSAGE_OPTION.fullmatch(before), ("--message=",)
    elif message == "gh":
        after, glued = before in GH_MESSAGE, ("--body=", "--title=")
    else:
        return False
    return bool((after and QUOTED_WORD.fullmatch(word))
                or any(word.startswith(start) and QUOTED_WORD.fullmatch(word[len(start):]) for start in glued))


def expands(part, message=""):
    """Whether a word of the part holds what the shell would expand (a $ that starts a variable or a
    substitution, or a backtick) outside single quotes: what such a word means, an option perhaps,
    cannot be told from the text, whether or not it names the store. "foo$" and '$p' expand nothing.

    With message ("git" for git commit, "gh" for gh pr and gh issue), the message is let be: a word
    that is one double-quoted string from its first character to its last, right after -m (or -am,
    -asm …) for git, -b, --body, -t or --title for gh, or --message="…" (--body="…", --title="…") as
    one word. That is the git commit -m "$(cat <<'EOF' … EOF)" form, whose substitution is judged
    as a part of its own."""
    # A simple substitution counts as one word with the text around it.
    raw = re.sub(r"`[^`]*`|\$\([^()]*\)", "$(x)", part).split()
    for number, word in enumerate(raw):
        if is_message(raw, number, message):
            continue
        if EXPANSION.search(re.sub(r"'[^']*'", "", word)):
            return True
    return False


def talks(words):
    """Whether a part that starts with a word of TALKERS is one of the forms that only talk."""
    first = words[0]
    if first == "[":
        return words[-1] == "]"
    if first == "printf":
        return not any(word.startswith("-v") for word in words[1:])
    if first == "gh":
        return len(words) > 2 and words[1] in ("pr", "issue") and words[2] in GH_TALKS
    return True


def plain_read(part, words):
    """Whether the part is plainly a read: git as git_read says, or a reader (find only without an
    action), or a command of TALKERS as talks says, with no redirect that writes and no option that
    writes or runs something."""
    first = words[0] if words else ""
    subcommand = next((word for word in words[1:] if not word.startswith("-")), "")
    message = "git" if (first, subcommand) == ("git", "commit") else "gh" if first == "gh" else ""
    if first not in READERS + TALKERS + ("git", "find") or expands(part, message):
        return False
    if ">" in HARMLESS_REDIRECT.sub("", part):
        return False
    if first in TALKERS:
        return talks(words)
    if first == "git":
        return git_read(part, words)
    if any(option in unquoted(part) for option in WRITING_LONG.get(first, ())):
        return False
    letters = WRITING_SHORT.get(first, "")
    for word in words[1:]:
        if word.startswith("-") and not word.startswith("--") and any(letter in word[1:] for letter in letters):
            return False
    return True


def unquoted(text):
    """The text with backslash-newline, backslashes and quotes taken out, so that .project-me''mory,
    .project\\-memory or .project-memor"y" reads as the name the shell makes of it."""
    return re.sub(r"\\\n|[\\'\"]", "", text)


def names_store(text):
    return bool(STORE_WORD.search(text) or STORE_WORD.search(unquoted(text)))


def names_instruction(text):
    return bool(INSTRUCTION_WORD.search(text) or INSTRUCTION_WORD.search(unquoted(text)))


def plain_filter(part, words):
    """Whether the part is a plain text filter that can neither write a file nor run a program: a
    FILTERS word with no redirect that writes; sort without -o, --output or --compress-program (or a
    start of them); uniq with options only (a second operand would be its output file); sed only as
    sed -n with one script of SED_PRINT."""
    first = words[0] if words else ""
    if first not in FILTERS or expands(part) or ">" in HARMLESS_REDIRECT.sub("", part):
        return False
    rest = words[1:]
    if first == "sort":
        for word in rest:
            stem = word.split("=", 1)[0]
            if stem.startswith("--") and len(stem) > 2 and any(refused.startswith(stem) for refused in SORT_REFUSED):
                return False
            if word.startswith("-") and not word.startswith("--") and "o" in word[1:]:
                return False
    if first == "uniq":
        for number, word in enumerate(rest):
            takes_number = number > 0 and rest[number - 1] in ("-f", "-s", "-w")
            if not (word.startswith("-") and word != "--") and not (takes_number and word.isdigit()):
                return False
    if first == "sed":
        return len(rest) == 2 and rest[0] == "-n" and bool(SED_PRINT.fullmatch(rest[1]))
    return True


def cd_into_store(words, part, cwd):
    """Whether the part is a cd or pushd into the store: by its text, or by its folder (after any
    options), with links resolved."""
    if not words or words[0] not in ("cd", "pushd"):
        return False
    if names_store(part):
        return True
    folders = [word for word in words[1:] if not word.startswith("-")]
    return bool(folders) and in_store(folders[0], cwd)


def judge_shell(command, cwd):
    """The verdict for a shell command that is not the writer."""
    here_in_store = bool(cwd) and in_store(cwd, cwd)
    try:
        parts, lines = split_shell(command)
    except TooOdd:
        if here_in_store or names_store(command):
            return Verdict("direct", command)
        return Verdict("instruction-shell", command) if names_instruction(command) else NOTHING

    kinds = set()
    after_cd = False
    piped_store = {}  # per substitution: whether the part before was a store part followed by |
    judged = [(text, piped, number, marked) for _, text, piped, number, marked in parts]
    judged += [(line, False, None, False) for line in lines]
    for text, piped, number, marked in judged:
        words = words_of(text)
        if not words:
            continue
        own = marked or names_store(text) or here_in_store or after_cd
        fed = not own and piped_store.get(number, False)  # names the store only through the pipe into it
        store = own or fed
        if store:
            reads = plain_read(text, words) or (fed and plain_filter(text, words))
            kinds.add("read" if reads else "direct")
        elif names_instruction(text) and not plain_read(text, words):
            kinds.add("instruction-shell")
        if number is not None:
            piped_store[number] = store and piped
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
            crude = names_memory(repr(tool_input)) or names_memory(cwd)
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
        raw = raw.replace("\\/", "/").casefold()
        return any(mark in raw for mark in (STORE, "claude.md", "claude.local.md", ".claude/rules", "/memory.sh"))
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
