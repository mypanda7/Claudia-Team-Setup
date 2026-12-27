"""Scan gate: a shell command that walks a whole drive (C:, D:, any letter) is refused (card 839).
The `marshal` sub-agent is also held to a list of read commands (card 850, `reads_only` below).
A sub-agent's call that goes to a secret is refused (card 911, `secret` below).
A package install through a linked package folder is refused, for every session (card 916, `installs` below).

PreToolUse on Bash, PowerShell, Read and Grep. Fails open: unreadable input or a crash lets the command run.
It reads the command's text only, so a scan inside another script, behind a variable or in a
quoted `$(...)` slips past.

Marshal: only its own calls (the input's `agent_id` with `agent_type` marshal) are judged. There, anything
not on the list is refused, also when the gate cannot read it. The hook only denies or says nothing.

Secrets: a sub-agent's call (the input has `agent_id`) may not name the hub's data folder (.claude/team-hub),
private-words.txt, claudia-copy-map.json (it holds the same words), .env or .private: the path of a Read or Grep, or a
path in a shell command or in inline code. The plugin's own hub.py and gateway.py stay allowed, and so is
private-words.txt as the --words value of its `team.py git commit-team`, `push-team` and `push-project` and of its page
sync, sync.mjs, whose --map value may be claudia-copy-map.json: the tool reads that file and says only how many matches
there are or where, the agent does not open it. Main sessions are not covered. Only the call's text is read, so a path hidden in a
script file or a variable, or built from pieces, slips past, as does a search or a relative path from a folder above the
secret.

Installs: npm, yarn and pnpm commands that install are refused where the package folder they would fill (node_modules, or
a workspace's, or a folder on the way to it inside the work copy) is a link or junction. The gate looks before the command
runs, so removing the link and installing in one command is refused too. An install started by a script, by another
program or in a folder the text does not give away slips past, and so do uninstall, prune and rebuild.
"""
import json
import os
import re
import sys
import tempfile
from pathlib import Path

SAY = ("Scan gate: a whole-drive scan is refused. For free space use one quick call (`df -h /d/` or "
       "`Get-PSDrive D`); for sizes or a search, name the folder (D:\\Work).")
DRIVE = r"(?:[A-Za-z]:(?:[\\/]+(?:\*(?:\.\*)?|\.)?)?|/[A-Za-z](?:/+(?:\*|\.)?)?)"
ROOT = re.compile(DRIVE)
HERE = ("", ".", "./", ".\\", "*")  # a path that means the current folder (card 839)
# search options whose next word is their value, never a path (card 839, QA B2): short letters per tool, long names
VALUED = {"grep": "ABCmefdD", "rg": "ABCmefgtTdMjE", "fd": "etdE"}
LONG = ("--regexp", "--file", "--glob", "--type", "--type-not", "--context", "--after-context", "--before-context",
        "--max-count", "--max-depth", "--exclude", "--extension")
QROOT = r"""\s*r?['"](?:[A-Za-z]:[\\/]*|/[A-Za-z]/?)['"]"""
# inline code that walks a root written in it (card 839)
CODE = re.compile(r"(?:os\.f?walk\(" + QROOT + r"|Path\(" + QROOT + r"\s*\)\s*\.(?:rglob|walk)\b"
                  r"|readdirSync\(" + QROOT + r"[^)]*recursive)")
WALKS = re.compile(r"os\.f?walk\(|\.rglob\(|readdirSync\([^)]*recursive|AllDirectories")
DOTNET = re.compile(r""""[^"]*"|'[^']*'|(\[(?:System\.)?IO\.Directory(?:Info)?\]::(?:new\()?\s*"""
                    r"""(?:Enumerate|Get)\w*\(""" + QROOT + r"[^)]*AllDirectories)", re.I)
HEREDOC = re.compile(r"""<<-?[ \t]*(['"]?)(\w+)\1([^\n]*)\n(.*?)^[ \t]*\2[ \t]*$""", re.S | re.M)
HERESTRING = re.compile(r"""@(['"])\n(.*?)\n\1@""", re.S)
PART = re.compile(r"""
    (?P<comment>(?<![^\s;|&])\#[^\n]*)
  | (?P<double>"(?:(?<!(?<![A-Za-z])[A-Za-z]:)\\"|[^"])*"?)
  | (?P<single>'[^']*'?)
  | (?P<end>[;|&\n(){}]+)
  | (?P<space>[ \t]+)
  | (?P<plain>[^"';|&\n(){} \t]+)
""", re.X)


def segments(command: str):
    """The simple commands in the text, each a list of words with their quotes removed."""
    words, word = [], None
    for part in PART.finditer(command):
        kind, text = part.lastgroup, part.group()
        if kind in ("double", "single", "plain"):
            if kind != "plain":
                text = text[1:-1] if len(text) > 1 and text[-1] == text[0] else text[1:]
                text = text.replace('\\"', '"') if kind == "double" and not ROOT.fullmatch(text) else text
            word = (word or "") + text
            continue
        if word is not None:
            words.append(word)
            word = None
        if kind == "end" and words:
            yield words
            words = []
    if word is not None:
        words.append(word)
    if words:
        yield words


def strip_prefix(words: list) -> list:
    """Drop what stands before the command: assignments, `timeout N`, `env`, `nohup` and the like."""
    i = 0
    while i < len(words):
        word = words[i]
        if re.match(r"\$[\w:]+=.", word):
            words[i] = word.split("=", 1)[1]
            continue
        if word.lower() == "timeout":
            i += 1
            while i < len(words) and words[i].startswith("-"):
                i += 2 if words[i] in ("-k", "-s", "--signal", "--kill-after") else 1
            i += 1  # the duration
        elif (re.match(r"[A-Za-z_]\w*=", word) or word.startswith("$") or
              word in ("=", "env", "nohup", "nice", "time", "sudo", "winpty", "exec", "call", "then", "do", "else", "if", "!",
                       "elif", "while", "until", "stdbuf")):
            i += 1
            while word in ("env", "nice", "sudo", "stdbuf") and i < len(words) and words[i].startswith("-"):
                i += 2 if words[i] == "-u" or (word, words[i]) == ("nice", "-n") else 1
        else:
            break
    return words[i:]


def is_root(word: str) -> bool:
    """A bare drive root, also as the value of `--root=`."""
    return bool(ROOT.fullmatch(re.sub(r"^--?[\w-]+[=:](?=.)", "", word)))


def set_aside(command: str, ps: bool):
    """The command with its heredocs and here-strings swapped for a mark, and those texts: (command, texts)."""
    bodies = []

    def keep(body: str) -> str:
        bodies.append(body)
        return f"\x00{len(bodies) - 1}"

    command = command.replace("\r\n", "\n")
    command = command.replace("`\n" if ps else "\\\n", " ")
    command = HERESTRING.sub(lambda m: "'" + keep(m.group(2)) + "'", command)
    return HEREDOC.sub(lambda m: "<<" + keep(m.group(4)) + " " + m.group(3), command), bodies


def heredoc_of(words: list, bodies: list) -> str:
    return "".join(bodies[int(n)] for n in re.findall(r"\x00(\d+)", " ".join(words)))


def walks(command: str, ps: bool) -> bool:
    """True when the command text walks a whole drive. `ps`: the text is PowerShell."""
    command, bodies = set_aside(command, ps)
    if ps and any(m.group(1) for m in DOTNET.finditer(command)):
        return True
    at_root = False  # an earlier `cd` in this command went to a drive root (card 839)
    for words in segments(command):
        words = strip_prefix(words)
        if not words:
            continue
        name = re.split(r"[\\/]", words[0])[-1].lower().removesuffix(".exe")
        args = words[1:]
        low = [a.lower() for a in args]
        heredoc = heredoc_of(words, bodies)
        if name in ("cd", "pushd", "chdir", "set-location", "sl"):
            to = [a for a in args if a.lower() not in ("-path", "-literalpath")]
            if len(to) > 1 and to[0].lower() == "/d":  # cmd's switch
                to = to[1:]
            at_root = bool(to) and is_root(to[0])
            continue
        kept, drop = [], False
        for a in args:  # redirections are no paths (card 839)
            if drop and not is_root(a):
                drop = False
            elif re.match(r"\d*[<>]", a):
                drop = bool(re.fullmatch(r"\d*(>>?|<)", a))
            else:
                kept.append(a)
                drop = False
        args, low = kept, [a.lower() for a in kept]
        paths = [a for a in args if not a.startswith("-")]
        switches = False
        if name in ("du", "tree"):
            switches = name == "tree"
        elif name == "find":
            depth = low.index("-maxdepth") if "-maxdepth" in low else None
            if depth is not None and low[depth + 1:depth + 2] in (["0"], ["1"]) and not {"-exec", "-execdir"} & set(low):
                continue
            paths = []
            for a in args:
                if a in ("-H", "-L", "-P"):
                    continue
                if a.startswith(("-", "!", "\\")):
                    break
                paths.append(a)
            # Windows find: /i, /c, /v are its switches; its empty "" can be lost in quoting (card 839, QA B1)
            if "/v" in low or any(not p.startswith("/") for p in paths):
                paths = [p for p in paths if not re.fullmatch(r"/[A-Za-z]", p)]
        elif name in ("rg", "fd", "fdfind", "grep", "egrep", "fgrep"):
            if name.endswith("grep") and not any(re.fullmatch(r"-[A-Za-z]*[rR][A-Za-z]*|--(dereference-)?recursive", a) for a in args):
                continue
            tool = "rg" if name == "rg" else "fd" if name.startswith("fd") else "grep"
            v = VALUED[tool]  # a letter takes the next word only when no value letter stands before it (card 839)
            long = [o for o in LONG if not (tool == "fd" and o == "--glob")]  # a plain flag in fd
            paths = [a for i, a in enumerate(args) if not a.startswith("-") and not
                     (i and (args[i - 1] in long or re.fullmatch(f"-[^-{v}]*[{v}]", args[i - 1])))]
            given = tool != "fd" and any(re.fullmatch(f"-[^-{v}]*[ef].*|--(regexp|file)(=.*)?", a) for a in args)
            if not given and "--files" not in args:
                paths = paths[1:]  # the first one is the pattern
        elif name in ("ls", "dir", "gci", "get-childitem"):
            if name == "dir" and any(re.fullmatch(r"(/\w(:\w*)?)*/s(/\w(:\w*)?)*", a) for a in low):
                switches = True
            elif ps or name in ("gci", "get-childitem"):
                valued = ("-erroraction", "-ea", "-filter", "-include", "-exclude", "-depth")
                paths = [a for i, a in enumerate(args) if not a.startswith("-") and not (i and low[i - 1] in valued)]
                paths = [p for a in paths for p in a.split(",") if p]  # PowerShell takes a list of paths
                if not any(re.fullmatch(r"-(s|r|re|rec|recu|recur|recurs|recurse)(:\$true)?", a) for a in low):
                    continue
            elif not any(a == "--recursive" or re.fullmatch(r"-[A-Za-z]*R[A-Za-z]*", a) for a in args):
                continue
        elif name == "robocopy":
            switches = True
            paths = [a for a in args if not re.fullmatch(r"/[A-Za-z]{1,}(:.*)?", a)][:1]
        elif name in ("bash", "sh", "cmd", "powershell", "pwsh"):
            flag = next((i for i, a in enumerate(low) if
                         (a in ("/c", "//c", "/k") if name == "cmd" else
                          a in ("-c", "-command") if name in ("powershell", "pwsh") else
                          re.fullmatch(r"-[a-z]*c", a))), None)
            inner_ps = name in ("powershell", "pwsh")
            if flag is not None:
                rest = args[flag + 1:]
                if walks(" ".join(rest) if name in ("cmd", "powershell", "pwsh") else "".join(rest[:1]), inner_ps):
                    return True
                continue
            if heredoc and walks(heredoc, inner_ps):
                return True
            if inner_ps and any(is_root(a) for a in args):
                return True
            continue
        elif re.fullmatch(r"python[\d.]*|py|node", name):
            flag = next((i for i, a in enumerate(args) if a in (("-e", "-p", "--eval", "--print") if name == "node" else ("-c",))), None)
            code = heredoc or ("" if flag is None else "".join(args[flag + 1:flag + 2]))
            if CODE.search(code) or (WALKS.search(code) and any(is_root(a) for a in args)):
                return True
            if flag is None and not heredoc and any(is_root(a) for a in args):
                return True
            continue
        elif name.endswith((".py", ".ps1", ".js")):
            if any(is_root(a) for a in args):
                return True
            continue
        else:
            continue
        if switches:
            paths = [p for p in paths if not re.fullmatch(r"(/\w+(:\w*)?)+", p)]
        if any(is_root(p) for p in paths):
            return True
        if at_root and all(p in HERE for p in paths):
            return True
    return False


# Card 850: marshal is read-only, so its shell takes only these.
MARSHAL = ("marshal", "claudia-team-setup:marshal")
OLD_MARSHAL = ("marshall", "claudia-team-setup:marshall")  # card 858: the old type keeps the limit
MARSHAL_SAY = ("Marshal's shell is for reading only, and this command is not on its list. You may run: cd, ls, cat, head, "
                "tail, grep, wc, cut, tr, nl, stat, du, df, echo, pwd, date (+format, -u, -d, -r), basename, dirname, "
                "realpath, cmp, comm, diff, jq, sha256sum; sort, uniq (no files), find and sed -n '1,20p' in their "
                "read forms; git (-C, --no-pager) show, log, diff, status, ls-files, ls-tree, rev-parse, rev-list, "
                "merge-base, cat-file, blame, grep, shortlog, check-ignore, cherry, range-diff, for-each-ref, describe, "
                "branch (listing), worktree list, stash list; python [-I] [-B] <absolute path>/team.py memory query | "
                "records handoff | git status --no-fetch, side_by_side.py, hub.py open-questions | ready-check | stall-check [--project <path>], <project>/.handoff/board-check.py <hub.py> [board], heavy.py run "
                "du|ls|wc|grep. Join them with ; && || | or new lines; 2>/dev/null is fine. Instead of a variable or "
                "$(...), write the value or full path out; instead of a loop, one command per item; instead of if, && or "
                "||; instead of inline Python, awk or graphify, use Grep, Read, Glob, grep -o or side_by_side.py. For sort and git "
                "grep, quote a leading glob or write ./*.")
WORD = re.compile(r"""
    (?P<space>[ \t]+)
  | (?P<end>&&|\|\||[;|\n])
  | (?P<null>(?:[12]?>[ \t]*/dev/null|2>&1)(?=[ \t\n;|&]|\Z))
  | (?P<single>'[^']*')
  | (?P<double>"(?:\\[\s\S]|[^"\\$`])*")
  | (?P<escape>\\[^\n])
  | (?P<plain>[^ \t\n;|&<>()$`{}'"\\\x00-\x1f]+)
""", re.X)
PLAIN_READERS = ("cd", "ls", "cat", "head", "tail", "grep", "wc", "cut", "tr", "nl", "stat", "du", "df", "echo", "pwd",
                 "basename", "dirname", "realpath", "cmp", "comm", "diff", "jq", "sha256sum")
GIT_READS = ("show", "log", "diff", "status", "ls-files", "ls-tree", "rev-parse", "rev-list", "merge-base", "cat-file",
             "blame", "grep", "shortlog", "check-ignore", "cherry", "range-diff", "for-each-ref", "describe")
# long options that write a file or run a program; git also takes them cut short
GIT_BAD = ("--output", "--ext-diff", "--textconv", "--filters", "--open-files-in-pager", "--help")  # --help opens a viewer
FIND_OK = re.compile(r"-(name|iname|path|ipath|regex|type|maxdepth|mindepth|newer[aBcmt]{0,2}|mtime|mmin|size|user|empty|"
                     r"printf|print0?|ls|not|[aoHLP]|prune|quit)|-\d+[ckMGb]?")
ADDRESS = r"(?:\d+|\$|/(?:\\.|[^/\\\n])*/)"
PRINT = ADDRESS + r"(?:,\+?(?:" + ADDRESS + r"))?p"
SED = re.compile(PRINT + r"(?:;\s*" + PRINT + r")*")


def commands(text: str):
    """The simple commands as word lists, or None for anything that is not plain words and joins."""
    found, words, word, at = [], [], None, 0
    led = []  # the commands holding a word that starts with an unquoted glob (card 864)
    while at < len(text):
        match = WORD.match(text, at)
        if not match:
            return None
        at, kind, part = match.end(), match.lastgroup, match.group()
        if kind in ("single", "double", "escape", "plain"):
            if kind == "plain":
                if word is None and part.startswith("#"):
                    return None
                # a glob in an option's name could turn into another option; after its `=` it cannot
                glob = re.search(r"[*?\[]", part)
                whole = (word or "") + part
                if glob and whole.startswith("-") and "=" not in whole[:len(word or "") + glob.start()]:
                    return None
                if glob and glob.start() == 0 and not word:
                    led.append(len(found))
            elif kind == "single":
                part = part[1:-1]
            elif kind == "double":
                part = re.sub(r'\\([$`"\\])', r"\1", part[1:-1].replace("\\\n", ""))
            else:
                part = part[1:]
            word = (word or "") + part
            continue
        if word is not None:
            words.append(word)
            word = None
        if kind == "end" and words:
            found.append(words)
            words = []
    if word is not None:
        words.append(word)
    found += [words] if words else []
    # a file named like an option (-oOUT) would become that option for these two
    if any(found[i][0] == "sort" or (found[i][0] == "git" and "grep" in found[i]) for i in led):
        return None
    return found


def git_reads(args: list) -> bool:
    while args[:1] in (["-C"], ["--no-pager"]):
        args = args[2 if args[0] == "-C" else 1:]
    if not args:
        return False
    sub, rest = args[0], args[1:]
    if sub in ("worktree", "stash"):
        if rest[:1] != ["list"]:
            return False
    elif sub == "branch":
        take = False  # the one value of --contains and its kin; any other bare word would make a branch
        for a in rest:
            if a in ("--contains", "--no-contains", "--merged", "--no-merged", "--points-at"):
                take = True
            elif take and not a.startswith("-"):
                take = False
            elif not re.fullmatch(r"-[arv]+|--(all|remotes|verbose|show-current|list)|--(format|sort)=.*", a):
                return False
        return True
    elif sub not in GIT_READS:
        return False
    for a in rest:
        name = a.split("=", 1)[0]
        if len(name) > 2 and name not in ("--text", "--filter") and any(bad.startswith(name) for bad in GIT_BAD):
            return False
        if sub == "grep" and a.startswith("-") and not a.startswith("--") and "O" in a:  # git takes digits and ( ) before the O
            return False
    return True


def absolute(path: str, ending: str) -> bool:
    return bool(re.match(r"/|[A-Za-z]:/", path)) and ".." not in path.split("/") and path.endswith(ending)


def script_reads(args: list) -> bool:
    # the project's own board check, in this one shape: <.handoff/board-check.py> <hub.py> [board file]
    paths = [a.replace("\\", "/") for a in args]
    if len(args) in (2, 3) and absolute(paths[0], "/.handoff/board-check.py"):
        return absolute(paths[1], "/skills/team-hub/scripts/hub.py") and not args[-1].startswith("-")
    while args[:1] in (["-I"], ["-B"]):
        args = args[1:]
    if not args:
        return False
    path, rest = args[0].replace("\\", "/"), args[1:]
    if not re.match(r"/|[A-Za-z]:/", path) or ".." in path.split("/"):
        return False
        # an installed copy has its version between the plugin's folder and `skills`
    found = re.search(r"/claudia-team-setup/(?:\d+\.\d+\.\d+/)?skills/(.+)\Z", path)
    script = found.group(1) if found else ""
    if script == "team-workflow/scripts/team.py":
        return (rest[:2] in (["memory", "query"], ["records", "handoff"]) or
                (rest[:2] == ["git", "status"] and "--no-fetch" in rest))
    if script == "super-project-manager/scripts/side_by_side.py":
        return rest[:1] != ["selftest"]
    if script == "team-hub/scripts/hub.py":
        if rest[:1] in (["ready-check"], ["stall-check"]):  # cards 857, 900: this form alone, with or without --project <absolute path>
            return len(rest) == 1 or (len(rest) == 3 and rest[1] == "--project" and absolute(rest[2].replace("\\", "/"), ""))
        return rest[:1] == ["open-questions"]  # reads the queue only; the other commands write or send
    if script == "team-workflow/scripts/heavy.py":
        # only the sizing tools: Windows has its own sort.exe, which writes with /o. No find: heavy.py's own
        # launch can strip a second layer of quotes and turn "'-delete'" into -delete
        return rest[:1] == ["run"] and rest[1:2] != [] and rest[1] in ("du", "ls", "wc", "grep") and reads(rest[1:])
    return False


def reads(words: list) -> bool:
    name, args = words[0], words[1:]
    if name in PLAIN_READERS:
        return True
    if name == "git":
        return git_reads(args)
    if name in ("python", "python3"):
        return script_reads(args)
    if name == "find":
        return all(FIND_OK.fullmatch(a) for a in args if a.startswith("-"))
    if name == "uniq":  # a second file name is written to
        return all(len(a) > 1 and a.startswith("-") for a in args)
    if name == "sed":
        rest = [a for a in args if a not in ("-n", "-E")]
        return "-n" in args and bool(rest) and bool(SED.fullmatch(rest[0])) and not any(a.startswith("-") for a in rest)
    if name in ("sort", "date"):
        value = False
        for a in args:
            if value:
                value = False
            elif name == "sort":
                if a.startswith("-"):
                    if not re.fullmatch(r"-(?=.)[bcCdfghimMnrRsuVz]*(?:[kt].*)?", a):
                        return False
                    value = re.fullmatch(r"-[bcCdfghimMnrRsuVz]*[kt]", a) is not None
            elif a in ("-d", "-r"):
                value = True
            elif not (a.startswith("+") or a == "-u"):
                return False
        return True
    return False


def reads_only(command: str) -> bool:
    found = commands(command)
    return found is not None and all(reads(words) for words in found)


SECRET_SAY = ("Secret guard: refused, this call names %s; use the hub's read-only commands or ask the session that "
              "sent you.")
# the plugin's own scripts that open these themselves, in any installed or cloned copy
OWN = re.compile(r"/claudia-team-setup/(?:\d+\.\d+\.\d+/)?skills/"
                 r"(?:team-hub/scripts/hub|team-workflow/scripts/gateway)\.py\Z")


PROGRAM = {"sed": "efl", "awk": "fFv", "gawk": "fFv", "jq": "f"}  # their first word is a program; letters as in VALUED
TEAM_TOOL = re.compile(r"/claudia-team-setup/(?:\d+\.\d+\.\d+/)?skills/team-workflow/scripts/team\.py\Z")
SYNC_TOOL = re.compile(r"/claudia-team-setup/(?:\d+\.\d+\.\d+/)?skills/team-hub/page/sync\.mjs\Z")
PYTHON = re.compile(r"(?:.*[\\/])?(?:python[\d.]*|py)(?:\.exe)?", re.I)
MESSAGED = ("commit", "commit-tree", "tag", "merge", "notes", "stash")  # git commands whose -m is a text; `git show -m x` opens x
LEFT_OUT = re.compile(r":(?:[/!^]*[!^]|\([^)]*\bexclude\b[^)]*\)).*", re.S)  # git's ways to leave a path out
# inline code, its letter bundled with others or not: `-Bc x`, `-pe x`, `-cx`, `--eval=x`
PYTHON_CODE = re.compile(r"-[bBdEiIOPqRsSuvx]*c(.*)", re.S)
NODE_CODE = re.compile(r"(?:-[a-zA-Z]*[ep]|--(?:eval|print))(?:=(.*))?", re.S)


def apart(command: str, ps: bool) -> str:
    """The text with every unquoted redirect sign as a marked word of its own, so `x<y` is `x`, the sign, `y`."""
    sign = re.compile(("" if ps else r"(?<!(?<!\\)\\)") + r"((?:(?<!\S)(?:\d+|\*))?(?:<<?<?|<>|>>?))")
    out, parts = [], list(PART.finditer(command))
    for i, part in enumerate(parts):
        text = part.group()
        if part.lastgroup == "plain":
            text = sign.sub(" \x03\\1 ", text)
        elif part.lastgroup == "end":
            if text[0] in "&|" and out and re.search(r"\x03\S+ $", out[-1]):  # `2>&1`, `>|x`
                text = text[1:]
            elif text == "&" and "".join(p.group() for p in parts[i + 1:i + 2]).startswith(">"):  # `&>x`
                text = " "
        out.append(text)
    return "".join(out)


def redirects(words: list):
    """The words without their redirects, and the files those go to or come from: (words, files)."""
    kept, files, sign = [], [], False
    for word in words:
        if not word.startswith("\x03"):
            (files if sign else kept).append(word)
        sign = word.startswith("\x03")
    return kept, files


def without(args: list, option: str, value: str = ".*") -> list:
    """The words less `option value` and `option=value`: both go, or the next word would pass for the value."""
    kept, i = [], 0
    while i < len(args):
        if re.fullmatch(option, args[i]) and re.fullmatch(value, "".join(args[i + 1:i + 2]), re.S):
            i += 1
        elif not re.fullmatch(f"(?:{option})={value}", args[i], re.S):
            kept.append(args[i])
        i += 1
    return kept


def code_flag(name: str, args: list):
    """Where a shell's own `-c` stands, or None; bash also takes letters after it (`-ce`)."""
    flag = r"-[a-z]*c[a-z]*" if name in ("bash", "sh") else r"(?i)-[a-z]*c|-command|//?[ck]"
    return next((i for i, a in enumerate(args) if re.fullmatch(flag, a)), None)


def script_at(args: list) -> int:
    """Where python's own options end and the script starts."""
    i = 0
    while i < len(args) and re.fullmatch(r"-[IBuEsSOq]+|-3[\d.]*|-[XW].*", args[i]):
        i += 2 if args[i] in ("-X", "-W") else 1
    return i


def unwrap(words: list) -> list:
    """The command behind the queue: `python heavy.py run <command>` (also `check`, `check --commit <id>`)."""
    rest = words
    if words and PYTHON.fullmatch(words[0]):
        rest = words[1 + script_at(words[1:]):]
    if len(rest) > 2 and re.split(r"[\\/]", rest[0])[-1] == "heavy.py" and rest[1] in ("run", "check"):
        return unwrap(strip_prefix(rest[4:] if rest[2] == "--commit" else rest[2:]))
    return words


def secret_named(word: str):
    """The guarded name a path goes to, or None. Whole path parts, so .env.example is not .env."""
    for path in re.split(r"[=<>@,:]+", word):  # `--file=x`, `<x`, `rev:x`, `a,x`
        parts = [p.lower().rstrip("*`") for p in re.split(r"[\\/]+", path) if p not in ("", ".")]
        if parts and parts[-1] in (".env", "private-words.txt", "claudia-copy-map.json"):
            return parts[-1]
        if ".private" in parts:
            return ".private"
        if (".claude", "team-hub") in zip(parts, parts[1:]):
            return "the hub's data folder"
    return None


def shell_secret(command: str, ps: bool):
    """The guarded name a shell command's text goes to, or None. Texts it only writes or searches for are no paths."""
    command, bodies = set_aside(command, ps)
    # `"$(cat x)"` runs inside double quotes too; in single quotes it is text
    live = "".join("''" if m.lastgroup in ("single", "comment") else m.group() for m in PART.finditer(command))
    for run in re.findall(r"(?<!\\)\$\(([^()]*)\)", live) + ([] if ps else re.findall(r"(?<!\\)`([^`]*)`", live)):
        hit = shell_secret(re.sub(r"<<\x00\d+", "", run), ps)
        if hit:
            return hit
    parts = list(segments(apart(command, ps)))
    for n, words in enumerate(parts):
        heredoc = heredoc_of(words, bodies)
        words, files = redirects(words)
        words = unwrap(strip_prefix(words)) or [""]
        name = re.split(r"[\\/]", words[0])[-1].lower().removesuffix(".exe")
        args, inner, before, git, verb = words[1:], [], [], name == "git", ""
        if name == "xargs":  # the names it opens come in as text
            inner = heredoc.split()
        if name in ("git", "xargs"):  # `git grep` and `xargs grep` search like grep
            at = next((i for i, a in enumerate(args)
                       if not a.startswith("-") and not (i and args[i - 1] in ("-C", "-c"))), None)
            verb = "" if at is None else args[at]
            if verb in (("grep",) if name == "git" else ("grep", "egrep", "fgrep", "rg")):
                name, before, args = args[at], args[:at], args[at + 1:]
        python = PYTHON.fullmatch(name)
        at = script_at(args) if python else -1
        script = ("".join(args[at:at + 1]) if python else words[0]).replace("\\", "/")
        if OWN.search(script):
            continue
        told = verb in MESSAGED if git else re.search(r"(?:^|/)team\.py\Z", script)  # its -m is a message
        verb = args[at + 1:at + 3]
        reads = {}  # the file our own tool reads itself, by its option: only that value goes unjudged
        if python and TEAM_TOOL.search(script) and verb[:1] == ["git"] and (
                verb[1:] in (["commit-team"], ["push-team"], ["push-project"])):
            reads = {"--words": "private-words.txt"}
        elif name == "node" and SYNC_TOOL.search("".join(args[:1]).replace("\\", "/")):
            reads = {"--words": "private-words.txt", "--map": "claudia-copy-map.json"}
        args = [a for i, a in enumerate(args) if not any(
            (a.startswith(o + "=") or i and args[i - 1] == o) and secret_named(a) == file for o, file in reads.items())]
        args = without(args, "--exclude|--exclude-dir" + ("|(?i:-exclude)" if ps else ""))  # what is left out is not opened
        if name == "rg":
            args = without([a for a in args if not a.startswith("-g!")], f"-[^-{VALUED['rg']}]*g|--i?glob", "!.*")
        elif name in ("fd", "fdfind"):
            args = without(args, "-E")
        if name == "find":
            args = [a for i, a in enumerate(args) if not (i and args[i - 1] in ("-name", "-path", "-iname", "-ipath") and (
                args[i - 2:i - 1] in (["!"], ["-not"]) or (
                    args[i + 1:i + 2] == ["-prune"] and args[i + 2:i + 3] in (["-o"], ["-or"]))))]
        if python or name in ("git", "gh"):  # a commit message and a log search are text
            args = [a for i, a in enumerate(args) if not a.startswith(("--message=", "--trailer=", "--grep=")) and
                    not (i and re.fullmatch(r"--message|--trailer|--grep" + (r"|-[a-zA-Z]*m" if told else ""), args[i - 1]))]
        if python or name == "node":
            # every flag counts (`-p -e x`), and the code stays judged as a word too: `node -c .env` opens the file
            flags = [(i, (PYTHON_CODE if python else NODE_CODE).fullmatch(a)) for i, a in enumerate(args)]
            code = "\n".join([heredoc, *(m.group(1) or "".join(args[i + 1:i + 2]) for i, m in flags if m)])
            inner = [a or b for a, b in re.findall(r"'([^'\n]*)'|\"([^\"\n]*)\"", code)]  # the strings in inline code
        elif name in ("bash", "sh", "cmd", "powershell", "pwsh", "eval"):
            flag = code_flag(name, args)
            if name == "eval":
                args, flag = ["-c", *args], 0
            run = heredoc if flag is None else " ".join(args[flag + 1:])
            hit = shell_secret(run, name in ("powershell", "pwsh"))
            if hit:
                return hit
            args = args if flag is None else args[:flag]
        elif name in ("echo", "printf", "write-output", "write-host"):  # a text, unless xargs gets it as names
            args = re.split(r"\s+|\\[nrt0]", " ".join(args)) if "xargs" in sum(parts[n + 1:n + 2], []) else []
        elif name in ("grep", "egrep", "fgrep", "rg", "select-string", "sls", *PROGRAM):  # a pattern or program is no path
            v = PROGRAM.get(name) or VALUED["rg" if name == "rg" else "grep"]
            sls = name in ("select-string", "sls")
            own = "(?i:-pattern)" if sls else f"-[^-{v}]*e|--regexp|--expression"  # the option whose value is the pattern
            named = own if sls else f"-[^-{v}]*[ef].*|--(regexp|expression|file)(=.*)?"  # then no bare word is the pattern
            pattern = "--files" not in args and not any(re.fullmatch(named, a) for a in args)
            kept = []
            for i, a in enumerate(args):
                last = args[i - 1] if i else ""
                if re.fullmatch(own, last) or a.startswith(("--regexp=", "--expression=")):
                    continue
                if pattern and not a.startswith("-") and not (
                        last.lower() in LONG + ("-path", "-literalpath") or re.fullmatch(f"-[^-{v}]*[{v}]", last)):
                    pattern = False
                    continue
                kept.append(a)
            args = kept
        for word in [words[0], *before, *args, *inner, *files]:
            if git and LEFT_OUT.fullmatch(word):
                continue
            hit = secret_named(word) or (None if ps else secret_named(word.replace("\\", "")))  # bash reads `.e\nv` as .env
            if hit:
                return hit
    return None


def secret(tool, given: dict):
    """The guarded name a sub-agent's call goes to, or None. Grep's pattern is searched for, not opened."""
    if tool in ("Bash", "PowerShell"):
        command = given.get("command")
        return shell_secret(command, tool == "PowerShell") if isinstance(command, str) else None
    paths = [str(given.get(k) or "") for k in {"Read": ("file_path",), "Grep": ("path",)}.get(tool, ())]
    glob = str(given.get("glob") or "") if tool == "Grep" else ""
    if not glob.startswith("!"):  # an exclusion opens nothing
        paths += re.split(r"[\s,{}]+", glob)  # a glob can list several: `{a,b}`, `a b`
    return next(filter(None, map(secret_named, paths)), None)


INSTALL_SAY = ("Install guard: refused, %s is a link to %s, and an install here would empty or change the packages in that "
               "folder. The packages are already here through the link, so most work needs no install. If this copy must "
               "have its own, first remove the link alone, in a call of its own (Windows: cmd /c rmdir on the link; Mac or "
               "Linux: rm on it, with no slash at the end; never a recursive delete), then install.")
# npm's own names for the commands that install, its short forms and typing slips included
NPM = set("ci clean-install ic install-clean isntall-clean install add i in ins inst insta instal isnt isnta isntal "
          "isntall install-test it install-ci-test cit clean-install-test sit update u up upgrade udpate dedupe ddp link "
          "ln".split())
INSTALLS = {"npm": NPM, "pnpm": NPM | {"fetch"}, "yarn": {"install", "add", "up", "upgrade", "upgrade-interactive", "dedupe"}}
INTO = ("--prefix", "--cwd", "--dir", "-C")  # the options that name the folder
TAKES = INTO + ("--loglevel", "--registry", "--cache", "--cache-folder", "--store-dir", "--userconfig", "--omit",
                "--include", "--location", "--filter", "-F", "--workspace", "--mutex", "--network-timeout",
                "--network-concurrency", "--modules-folder", "--preferred-cache-folder", "--global-folder", "--link-folder",
                "--use-yarnrc", "--proxy", "--https-proxy", "--otp")
# npm's and pnpm's commands that install nothing; any other word right after an option is that option's value
OTHER = set("run run-script rum urn test t tst start stop restart exec x dlx create init innit view v info show ls list la ll "
            "why explain audit outdated pack publish unpublish help help-search config c get set cache store whoami version "
            "prune rebuild rb uninstall un unlink remove rm r doctor docs home bugs issues repo search find s ping prefix root "
            "bin fund token login logout adduser add-user team star stars unstar owner author dist-tag dist-tags deprecate "
            "diff query sbom shrinkwrap completion edit explore hook org profile access pkg env setup patch deploy".split())
# with these the tool puts nothing in the project's package folder
NO_FILL = {"npm": re.compile(r"-g|--global|--location=global|--dry-run|--package-lock-only|-v|--version|-h|--help"),
           "pnpm": re.compile(r"-g|--global|--lockfile-only|-v|--version|-h|--help"),
           "yarn": re.compile(r"-v|--version|-h|--help")}
# npm's clean installs empty the folder first, with --package-lock-only too
CLEAN = ("ci", "clean-install", "ic", "install-clean", "isntall-clean", "install-ci-test", "cit", "clean-install-test", "sit")
LOOP = re.compile(r"\bfor\s+(\w+)\s+in\s+([^;\n]+)[;\n]\s*do\b(.*?)\bdone\b", re.S)


def link_to(path):
    """Where a link or junction goes, or None for anything else."""
    try:
        return os.readlink(path).removeprefix("\\\\?\\")
    except (OSError, ValueError):
        return None


def workspaces(top: Path) -> list:
    """The package folders a project's own list names."""
    names = []
    try:
        named = json.loads((top / "package.json").read_text(encoding="utf-8-sig")).get("workspaces") or []
        names += named.get("packages") or [] if isinstance(named, dict) else named
    except (OSError, ValueError, AttributeError):
        pass
    try:
        names += re.findall(r"(?m)^\s*-\s*['\"]?([^'\"#\s]+)", (top / "pnpm-workspace.yaml").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        pass
    found = []
    for name in names:
        # shortcut: `**` is read as one level, so a big tree is never walked; go deeper if a project nests its packages
        name = str(name).replace("**", "*").removeprefix("./").strip("/")
        if name and not name.startswith(("!", "..")) and not Path(name).is_absolute():
            found += [p for p in top.glob(name) if p.is_dir()]
    return found


def linked(here: Path):
    """(link, its target) when an install run in this folder would go through a link, else None."""
    root = next((p for p in (here, *here.parents) if (p / "package.json").is_file() or os.path.lexists(p / "node_modules")),
                here)  # npm's own rule for the folder it fills
    root = next((p for p in root.parents if root in workspaces(p)), root)
    copy = next((p for p in (root, *root.parents) if (p / ".git").exists()), root)
    for folder in (root, *workspaces(root)):
        for path in (folder / "node_modules", folder, *folder.parents):
            if copy in path.parents and link_to(path):
                return str(path), link_to(path)
    return None


def going(here, to: str):
    """The folder a `cd` lands in; None when the text does not tell or it is not there yet."""
    to = os.path.expanduser(to)
    if os.name == "nt":  # Git Bash paths
        to = re.sub(r"^/tmp(?=/|$)", lambda m: tempfile.gettempdir(), to)
        to = re.sub(r"^(?:/cygdrive)?/([A-Za-z])(?=/|$)", r"\1:/", to)
    if "$" in to or not (here or os.path.isabs(to)):
        return None
    to = Path(os.path.normpath(os.path.join(here or "", to)))
    return to if to.is_dir() else None


def fills(words: list):
    """The folder an install command names ("" for the current one), or None when it installs nothing here."""
    while words:
        name = re.sub(r"\.(cmd|exe|ps1)$", "", re.split(r"[\\/]", words[0])[-1].lower())
        if name == "command" and re.fullmatch(r"-p*[vV][pvV]*", "".join(words[1:2])):
            return None  # it only says where the tool is
        if name in ("npx", "corepack", "xargs", "command", "node"):  # `npx npm@10 ci`, `node npm-cli.js ci`
            words = words[1:]
            while words and words[0].startswith("-"):
                words = words[1:]
            if name != "node" or not re.search(r"(?:^|[\\/])(?:npm-cli|yarn|pnpm)\.c?js$", "".join(words[:1])):
                if name == "node":
                    return None
                continue
            words = [re.sub(r"(-cli)?\.c?js$", "", words[0]), *words[1:]]
            continue
        break
    tool = name.split("@")[0] if words else ""
    if tool not in INSTALLS:
        return None

    def installing(word: str) -> bool:  # npm also takes a name cut short (`upd`, `install-t`)
        return word in INSTALLS[tool] or tool == "npm" and len(word) > 2 and any(n.startswith(word) for n in NPM)

    into, bare, options, args, loose = "", [], [], iter(words[1:]), False
    for a in args:
        if a == "--":
            break
        if not a.startswith("-"):
            a = a.lower()
            if bare or not loose or a not in ("true", "false") and (tool == "yarn" or a in OTHER or installing(a)):
                bare.append(a)
            loose = False  # an option takes one word
            continue
        option, given, value = a.partition("=")
        if option in TAKES or (option == "-w" and tool == "npm"):
            value = value if given else next(args, "")
            into = value if option in INTO else into
            options.append(f"{option}={value}")
            loose = False
        else:
            options.append(a)
            loose = not given
    if tool == "npm" and bare and bare[0] not in NPM - set(CLEAN) and any(n.startswith(bare[0]) for n in CLEAN):
        options = [o for o in options if o != "--package-lock-only"]
    if any(NO_FILL[tool].fullmatch(o) for o in options):
        return None
    if tool == "yarn" and bare[:1] == ["workspace"]:
        bare = bare[2:]
    elif tool == "yarn" and bare[:2] == ["workspaces", "focus"]:
        bare = ["install"]
    if not bare:
        return into if tool == "yarn" else None  # `yarn` alone installs
    return into if installing(bare[0]) or (tool == "npm" and bare[:2] == ["audit", "fix"]) else None


def installs(command: str, ps: bool, here):
    """(link, its target) when the command text installs packages through a link, else None."""
    command, bodies = set_aside(command, ps)
    command = LOOP.sub(lambda m: "\n".join(f"{m.group(1)}={v}\n{m.group(3)}" for v in m.group(2).split()), command)
    command = re.sub(r"\$\(git rev-parse --show-toplevel\)", "$GIT_TOP", command)
    command = re.sub(r"\$\(pwd\)", "$PWD", re.sub(r"\$\{(\w+)\}", r"$\1", command))
    # brackets start and end a shell of their own, and a `cd` inside them ends with it
    command = "".join(re.sub(r"[()]", lambda b: ";\x01;" if b.group() == "(" else ";\x02;", m.group())
                      if m.lastgroup == "end" else m.group() for m in PART.finditer(command))
    known, outer, pushed, last = dict(os.environ), [], [], None  # last: the folder before this one, for `cd -`

    def value(word: str) -> str:
        return re.sub(r"\$(?:env:)?(\w+)", lambda m: known.get(m.group(1), m.group()), word)

    for words in segments(apart(command, ps)):
        if words == ["\x01"]:
            outer.append((here, last))
            continue
        if words == ["\x02"]:
            here, last = outer.pop() if outer else (here, last)
            continue
        heredoc = heredoc_of(words, bodies)
        words = redirects(words)[0]
        if not words:
            continue
        known["PWD"], known["OLDPWD"] = str(here or "$"), str(last or "$")
        known["GIT_TOP"] = str(next((p for p in (Path(here), *Path(here).parents) if (p / ".git").exists()), "$") if here else "$")
        words = words[1:] if words[0] == "export" and words[1:] else words
        if words[1:2] == ["="]:  # PowerShell's `$x = 1`
            words = [words[0] + "=" + " ".join(words[2:])]
        given = re.fullmatch(r"\$?(?:env:)?(\w+)=(.*)", words[0], re.S)
        if given and len(words) == 1:
            known[given.group(1)] = value(given.group(2))
            continue
        queued = strip_prefix([value(w) for w in words])
        words = unwrap(queued)
        if not words:
            continue
        # `heavy.py check --commit <id>` runs its command in a fresh clone, not here
        there = None if words != queued and "\0check\0--commit\0" in "\0".join(queued[:-len(words)]) + "\0" else here
        name, args = re.split(r"[\\/]", words[0])[-1].lower().removesuffix(".exe"), words[1:]
        if name in ("cd", "chdir", "pushd", "set-location", "sl", "push-location"):
            if name.startswith("push"):
                pushed.append(here)
            to = [a for a in args if a == "-" or not a.startswith("-") and a.lower() != "/d"]
            here, last = last if to[:1] == ["-"] else going(here, to[0] if to else "~"), here
            continue
        if name in ("popd", "pop-location"):
            here, last = pushed.pop() if pushed else here, here
            continue
        if name in ("bash", "sh", "cmd", "powershell", "pwsh", "eval"):
            flag = code_flag(name, args)
            if flag is None and name not in ("bash", "sh") and not heredoc:  # `eval 'x'`, `powershell "x"`
                flag = -1 if name == "eval" else len(args) - 2
            run = heredoc if flag is None else " ".join(args[flag + 1:])
            hit = installs(run, name in ("powershell", "pwsh"), there)
            if hit:
                return hit
            continue
        into = fills(words)
        at = None if into is None else going(there, into) if into else there
        hit = at and linked(Path(at))
        if hit:
            return hit
    return None


def decide(payload: dict):
    """The deny reason for this call, or None to let it through."""
    tool = payload.get("tool_name")
    given = payload.get("tool_input")
    command = given.get("command") if isinstance(given, dict) else None
    marshal = bool(payload.get("agent_id")) and payload.get("agent_type") in MARSHAL + OLD_MARSHAL
    sub = bool(payload.get("agent_id")) and isinstance(given, dict)
    if tool not in ("Bash", "PowerShell"):
        hit = sub and secret(tool, given)
        return SECRET_SAY % hit if hit else None
    if not isinstance(command, str):
        return MARSHAL_SAY if marshal else None
    try:
        if walks(command, tool == "PowerShell"):
            return SAY
        hit = sub and secret(tool, given)
        if hit:
            return SECRET_SAY % hit
        hit = installs(command, tool == "PowerShell", payload.get("cwd") or os.getcwd())
        if hit:
            return INSTALL_SAY % hit
        return MARSHAL_SAY if marshal and (tool != "Bash" or not reads_only(command)) else None
    except Exception:
        if marshal:
            return MARSHAL_SAY
        raise


def marshal_selftest(hook) -> None:
    """The read list of the marshal sub-agent (card 850, M1)."""
    team = '"C:/x/claudia-team-setup/skills/team-workflow/scripts/'
    reads = [
        "git log --oneline -5", "git -C /d/x --no-pager show HEAD --stat | head -40", "git diff a..b -- . ':!graphify-out' | grep '^+' | cut -c1-500",
        "cd /c/x && git status --porcelain; git worktree list", "git branch -a --contains 7542ada", "git branch --show-current",
        "git ls-files .handoff 2>/dev/null | wc -l", "git log --text --filter=blob:none 2>&1", "cat a.md\ntail -30 b.md\n",
        "ls -lt --time-style=+%d-%H:%M /c/x/*.jsonl | head -16", "grep -nE \"a|b\" x", "grep -c 'x$' council/*.md",
        "sed -n '1,40p;60p' x.md", "sed -n '/^## Result/,/^## QA/p' x.md", "find /d/Work -maxdepth 1 -type d -mmin -60",
        "du -sh /d/Work/copies", "git grep -e TODO x", "git grep 'a*b'", "git grep x -- '*.md' src/*.md", "sort file.txt",
        "sort ./* x*.txt '*' \\*", "sort '*'x*", "ls *.md", "grep x *", "git log -- *.md", "grep -rn x . --include=*.md --include=*.json*", "df -h /d/", "date '+%F %T'", "date -r x +%H:%M", "sort -t'|' -k2 -rn x | uniq -c",
        "echo ----; stat -c %y x",
        "python -I " + team + 'team.py" memory query marshal', "python " + team + 'team.py" records handoff .handoff/t/record-1.md',
        "python " + team + 'team.py" git status --repo /d/x --no-fetch', "python " + team + 'heavy.py" run du -sh /d/Work',
        'python "C:/x/cache/claudia-team-setup/claudia-team-setup/1.2.3/skills/team-workflow/scripts/team.py" memory query x',
        'python "C:/x/claudia-team-setup/skills/super-project-manager/scripts/side_by_side.py" /c/logs',
    ]
    writes = [
        "rm -rf x", "ls; rm x", "ls && touch x", "ls || touch x", "ls | tee x", "cat a | xargs rm", "ls & rm x", "ls\nrm x",
        "ls # it's\nrm x", "ls \\\nrm", "echo $(rm x)", 'echo "$(rm x)"', "echo `rm x`", 'echo "`rm x`"', "echo $HOME", "(rm x)",
        "{ rm x; }", "echo x > f", "echo x >> f", "echo x >/dev/nullx", "cat a 2>err", "cat <<EOF\nx\nEOF", "diff <(ls) x",
        "ls &> f", "sort {-o,f} x", "X=1 ls", "GIT_EXTERNAL_DIFF=x git diff", "env rm x", "/usr/bin/ls", "ls 'x",
        "find . -delete", "find . -exec rm {} +", "find . -fprint f", "find . '-delete'", "git log --*=x", "git log --ou*=x", "find . -dele[t]e", "sed -i s/a/b/ f",
        "sed -n 'w f' x", "sed -n '1p' x -i", "sed 's/a/b/e' x", "sed -n '1e rm x' f", "git -c alias.x=!rm x",
        "git log --output=f", "git log --outp f", "git diff --ext-diff", "git cat-file --textconv HEAD:x", "git grep -Ovim x",
        "git grep --open-files-in-pager=vim x", "git config user.name x", "git commit -m x", "git checkout .", "git branch new",
        "git branch -D x", "git worktree remove x", "git stash", "git fetch", "git", "sort -o f x", "sort -ro f x", "sort --ou=f x",
        "sort x --compress-program=rm", "uniq in out", "uniq -c in out", "date -s 2020-01-01", "date 010100002020",
        "python -c 'print(1)'", "python - <<'EOF'\nEOF", "python x.py", "python -m pytest", "awk '{system(\"rm x\")}' f",
        "rg --pre rm x", "tree -o f", "xargs rm", "for f in a; do rm $f; done",
        "python " + team + 'team.py" memory add x', "python " + team + 'team.py" git status', "python " + team + 'team.py" records index',
        "python " + team + 'heavy.py" run rm x', "python " + team + 'heavy.py" run sort /o f x', "python " + team + 'heavy.py" pause',
        "python " + team + '../scripts/team.py" memory query x', "python scripts/team.py memory query x",
        "python /x/claudia-team-setup/other/skills/team-workflow/scripts/team.py memory query x",
        "git grep -1O'vim' needle", "git grep -3nOvim needle", "git log --help", "git grep --hel x",  # audit T1
        "sort *", "sort *.txt", "sort ?x", "sort [-]x", "sort \"\"*", "sort -k2 *", "cat a | sort *", "git grep x *",  # card 864
        "git grep -e x -- *.md", "git -C /d/x --no-pager grep x *", "git grep x ?.md", "git grep [x] a",
        "git grep '-(Ovim' -e x ')'", "git grep '-)Ovim' x", "git grep '-(1Ovim' x",  # audit T1: brackets in a dash group
        "python " + team + 'heavy.py" run find /d/x -name y "\'-delete\'"',  # audit T2
        "python " + team + 'heavy.py" run find /d/x -name y \'"-delete"\'', "python " + team + 'heavy.py" run find /d/x "\'-exec\'"',
    ]

    def call(command, tool="Bash", **who):
        return decide({"tool_name": tool, "tool_input": {"command": command}, **who})

    assert len(OLD_MARSHAL) == 2, OLD_MARSHAL
    for kind in MARSHAL + OLD_MARSHAL:
        who = {"agent_id": "a1", "agent_type": kind}
        for command in reads:
            assert call(command, **who) is None, ("marshal may read", command, call(command, **who))
        for command in writes:
            assert call(command, **who), ("marshal refused", command)
        assert call("ls", "PowerShell", **who), "marshal has no PowerShell"
        assert call("du -sh D:/", **who) == SAY, "the drive scan is still refused"
        assert call(None, **who), "no readable command is refused for marshal"
        assert decide({"tool_name": "Bash", "tool_input": "x", **who}), "unreadable input is refused for marshal"
    for who in ({}, {"agent_type": "claudia-team-setup:marshal"}, {"agent_id": "a1"}, {"agent_id": "a1", "agent_type": "qa"},
                {"agent_id": "a1", "agent_type": "other:marshal"}):
        for command in ("rm x", "sort *", "git grep x *", "git commit -m x", "python -c 'print(1)' > f"):
            assert call(command, **who) is None, ("others are untouched", who, command)
    # a renamed agent must not silently lose its limit: each name matched is still an agent of this plugin
    agents = Path(__file__).resolve().parent.parent / "agents"
    names = {m.group(1) for f in agents.glob("*.md")
             for m in [re.search(r"(?m)^name:\s*(\S+)\s*$", f.read_text(encoding="utf-8"))] if m}
    for kind in MARSHAL:
        assert kind.split(":")[-1] in names, ("no agent file has this name", kind)
    # every command marshal is told to run, in the form that passes
    repo, log = "/d/Work/repo", "/c/logs/agent-1.jsonl"
    for command in (
            "python " + team + 'team.py" memory query clean up', f"git -C {repo} show HEAD", f"git -C {repo} log --oneline -20",
            f"git -C {repo} diff main...HEAD", f"git -C {repo} cherry main HEAD", "grep -rn PS82 .handoff", "ls -la .handoff",
            'python "C:/x/claudia-team-setup/skills/super-project-manager/scripts/side_by_side.py" /c/logs',
            f"grep -o '\"timestamp\":\"[^\"]*\"' {log} | head -5", f"grep -n '\"name\":\"Agent\"' {log} | cut -c1-300",
            f"git -C {repo} worktree list", f"git -C {repo} status --porcelain --ignored",
            "ls /d/db/data", "find /d/db/data -maxdepth 1 -type d", "df -h /d/", "ls /tmp/claude",
            "python " + team + 'heavy.py" run du -sh /tmp/claude', "find /tmp/claude -maxdepth 1",
            'python "C:/x/claudia-team-setup/skills/team-hub/scripts/hub.py" open-questions --project /d/Work/repo',
            'python "C:/x/claudia-team-setup/skills/team-hub/scripts/hub.py" ready-check --project /d/Work/repo',
            'python "C:/x/claudia-team-setup/1.2.3/skills/team-hub/scripts/hub.py" ready-check',
            'python "C:/x/claudia-team-setup/skills/team-hub/scripts/hub.py" stall-check',  # (card 900)
            'python "C:/x/claudia-team-setup/skills/team-hub/scripts/hub.py" stall-check --project /d/Work/repo',
    ):
        assert call(command, agent_id="a1", agent_type="marshal") is None, ("instructed command refused", command)
    board = "python /d/Work/repo/.handoff/board-check.py /c/x/skills/team-hub/scripts/hub.py"
    for command in (board, board + " /d/Work/repo/.handoff/t/tasks.md",
                    'python "D:/repo/.handoff/board-check.py" "C:/x/skills/team-hub/scripts/hub.py"'):
        assert call(command, agent_id="a1", agent_type="marshal") is None, ("board check refused", command)
    for command in (board.replace("board-check", "other"), board.replace("/.handoff/", "/x/"),
                    board.replace("team-hub/scripts/hub.py", "team-hub/scripts/other.py"),
                    board.replace("/d/Work/repo/", ""), board.replace("/c/x/", "/c/x/../"), board + " a b",
                    board + " --x", board + "; rm x", board + " > f", board.rsplit(" ", 1)[0]):
        assert call(command, agent_id="a1", agent_type="marshal"), ("not the board check's shape", command)
    for command in ("graphify query x", "python -m graphify query x", "python " + team + 'team.py" records check-commit r.md',
                    "python " + team + 'team.py" records find x',
                    'python "C:/x/claudia-team-setup/skills/team-hub/scripts/hub.py" note 1',
                    'python "C:/x/claudia-team-setup/skills/team-hub/scripts/hub.py" queue',
                    'python "C:/x/claudia-team-setup/skills/team-hub/scripts/hub.py" ready-check --state-dir /d/x',
                    'python "C:/x/claudia-team-setup/skills/team-hub/scripts/hub.py" stall-check --state-dir /d/x'):
        assert call(command, agent_id="a1", agent_type="marshal"), ("writes or not instructed", command)
    # an error inside the marshal branch refuses marshal's call and leaves everyone else as they were
    global reads_only
    real = reads_only

    def broken(command):
        raise RuntimeError("broken list")

    reads_only = broken
    try:
        assert call("ls", agent_id="a1", agent_type="marshal") == MARSHAL_SAY, "an error refuses marshal"
        for who in ({}, {"agent_id": "a1", "agent_type": "qa"}, {"agent_type": "marshal"}):
            assert call("rm x", **who) is None and call("du -sh D:/", **who) == SAY, ("others unaffected", who)
    finally:
        reads_only = real
    said = hook(json.dumps({"tool_name": "Bash", "tool_input": {"command": "rm x"}, "agent_id": "a1",
                            "agent_type": "claudia-team-setup:marshal"}).encode())
    out = json.loads(said)["hookSpecificOutput"]
    assert out["permissionDecision"] == "deny" and "You may run" in out["permissionDecisionReason"], out
    assert hook(json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}, "agent_id": "a1",
                            "agent_type": "marshal"}).encode()) == b"", "a read is silent, never an allow"


def secret_selftest(hook) -> None:
    """A sub-agent's way to a secret is shut, a main session's and look-alikes are not (card 911)."""
    plug = "C:/x/claudia-team-setup/skills/"
    hub, gate = plug + "team-hub/scripts/hub.py", plug + "team-workflow/scripts/gateway.py"
    team, words = plug + "team-workflow/scripts/team.py", "/x/proj/.handoff/private-words.txt"
    sync, swap = plug + "team-hub/page/sync.mjs", "/x/proj/.handoff/claudia-copy-map.json"
    commit = f"PYTHONUTF8=1 python -B {team} git commit-team --repo /x/copy"
    targets = {"/x/home/.claude/team-hub/hub.db": "the hub's data folder",
               "C:\\x y\\.claude\\TEAM-HUB": "the hub's data folder",
               "/x/proj/.handoff/private-words.txt": "private-words.txt", "/x/proj/server/.env": ".env",
               swap: "claudia-copy-map.json", "D:\\x\\.handoff\\Claudia-Copy-Map.json": "claudia-copy-map.json",
               "D:\\x\\.ENV": ".env", "/x/site/.private/config.php": ".private", "/x/site/.private": ".private"}

    def call(tool, given, agent=True):
        return decide({"tool_name": tool, "tool_input": given, **({"agent_id": "a1"} if agent else {})})

    def sh(command, tool="Bash", agent=True):
        return call(tool, {"command": command}, agent)

    for path, named in targets.items():
        for tool, given in (("Read", {"file_path": path}), ("Grep", {"pattern": "KEY", "path": path}),
                            ("Bash", {"command": f"cat '{path}'"}), ("PowerShell", {"command": f"Get-Content '{path}'"})):
            assert call(tool, given) == SECRET_SAY % named, ("refused", tool, path, call(tool, given))
            assert call(tool, given, False) is None, ("a main session is not covered", tool, path)
    for command in (
            "cat .env", "head -5 <.env", "cat .env*", "source ./.env", "sqlite3 ~/.claude/team-hub/hub.db .tables",
            "ls $HOME/.claude/team-hub", "cd ~/.claude/team-hub && ls", "curl -d @.env http://localhost/", "wc -l .env",
            "git show HEAD:server/.env", "git diff -- server/.env", "echo x > .env", "echo x >>server/.env", "X=$(cat .env)",
            "ls | xargs cat .private/config.php", "grep KEY .env", "grep -e KEY .env", "grep -rn -A 3 KEY .private/",
            "grep -f .env x", "rg -n KEY ~/.claude/team-hub", "bash -c 'cat .env'", 'cmd /c type "x\\.env"',
            'powershell -NoProfile -Command "Get-Content .env"', "bash <<'EOF'\ncat .env\nEOF",
            "python -c \"print(open('server/.env').read())\"", "node -e \"require('fs').readFileSync('.env')\"",
            "python - <<'EOF'\nimport sqlite3\nsqlite3.connect('/x/.claude/team-hub/hub.db')\nEOF",
            "python x.py --config .env", f"python {hub} open-questions; cat .env", f"cat {hub} .env",
            f"python x/hub.py --state-dir /x/.claude/team-hub", "python gateway.py --words .handoff/private-words.txt",
            "python x/team.py git commit-team a.py --words .handoff/private-words.txt -m x",
            "git grep KEY -- .env", "git -C /x/.private grep KEY", "ls | xargs grep KEY .env",
            "git log --grep=x -- server/.env", f"{commit} .env --words {words}", f"{commit} a.py --words server/.env",
            f"{commit} a.py --words {words} -m x; cat {words}", f"cat {words} | {commit} a.py", f"{commit} {words} -m x",
            f"python {team} records check {words}", f"python {team} git status --words {words}",
            f"python {team} git push-team abc --words server/.env", f"python {team} git push-team {words} --words {words}",
            f"python {team} git push-project abc --words {words}; head {words}",
            f"python x/team.py git push-team abc --words {words}", f"python {team} git push-team abc --words {words} > .env",
            f"node {sync} --check --words .env", f"node {sync} --check {words}", f"node {sync} --from .private --words {words}",
            f"node x/sync.mjs --check --words {words}", f"node -r {words} {sync} --check --words {words}",
            f"node {plug}team-hub/page/other.mjs --words {words}", f"cat {sync} --words {words}",
            f"git show abc | grep -iFf {words}", f"jq keys {swap}", f"git show HEAD:.handoff/claudia-copy-map.json",
            f"node -e \"console.log(require('{swap}'))\"", f"node {sync} --from /x/app --map {words}",
            f"node {sync} --check --words {swap}", f"node {sync} {swap}", f"node x/sync.mjs --from /x/app --map {swap}",
            f"node {sync} --from /x/app --map {swap}; cat {swap}", f"{commit} a.py --map {swap}", f"{commit} a.py --words {swap}",
            f"python {plug}team-workflow/scripts/heavy.py run cat .env", f"python -B heavy.py check --commit abc cat {words}",
            'X="$(cat .env)"', 'echo "$(cat "server/.env")"', 'echo "`cat .env`"', "X=`cat .env`", "sed -n 1p .env",
            "sed -i -e s/a/b/ .env", "awk -F = '{print $1}' server/.env", "jq . .private/a.json",
            "find . -name .env", "eval 'cat .env'", "python -X utf8 x.py .env", "tar -c --exclude-from=.env .", "find . -not -name a -path ./.private"):
        assert sh(command), ("refused", command)
    for command in (  # card 911's QA: B1 to B3, what it named beside them, and their neighbours
            "grep KEY<server/.env", "sed -n p<server/.env", "rg KEY<.env", "jq .<.handoff/claudia-copy-map.json", "cat<.env",
            "grep <.env KEY", "grep 2>/dev/null KEY .env", "grep KEY 0<.env", "grep '>' a .env", "cat a>.env", "sort a &>.env",
            "echo x>|.env", "X=$(grep KEY<.env)", f"python {team} git status>.env",
            "git show -m HEAD:.handoff/private-words.txt", "git log -p -m .handoff/private-words.txt", "git diff -m .env",
            "git -C /x show -m HEAD:.env", "git diff-tree -p -m HEAD .env", "python x.py -m .env",
            "node -pe \"require('fs').readFileSync('server/.env','utf8')\"", "python -Bc \"print(open('server/.env').read())\"",
            "python -Ic \"print(open('server/.env').read())\"", "python -IBc \"open('.env')\"", "python -c\"open('.env')\"",
            "node -p -e \"require('fs').readFileSync('.env')\"", "node --eval=\"require('fs').readFileSync('.env')\"",
            "node -c .env", "python x.py -c .env", "bash -ce 'cat .env'",
            "echo server/.env | xargs cat", "printf 'a\\nserver/.env\\n' | xargs -n1 cat", "xargs cat <<'EOF'\n.env\nEOF",
            "find . -name .env -exec cat {} +", "find . -name .env -prune -exec cat {} +", "cat .e\\nv", "cat server/\\.env",
            "git diff -- . ':!a' server/.env", "git grep ':!x' -- .env", "git show ':server/.env'", "rg -g '!x' KEY .env",
            "rg KEY -g '**/.env'", "grep -r --exclude x KEY .env"):
        assert sh(command), ("refused", command)
    for command in ("gc .\\.env", "Select-String KEY .env", "Select-String -Path .env -Pattern KEY",
                    "$x = Get-Content .private\\config.php", "Copy-Item a.txt,.env D:\\x", "gci x>.env", "Get-Content x 2>&1 >server\\.env"):
        assert sh(command, "PowerShell"), ("refused", command)
    for command in (
            f"python {hub} open-questions --state-dir ~/.claude/team-hub",
            f"python -I -B {gate} launch --brief b.txt --terms .handoff/private-words.txt",
            f"{hub} note 1 --state-dir /x/.claude/team-hub",
            "cat .env.example", "ls .envrc x.private my-private-words.txt",
            "cat skills/team-hub/scripts/hub.py .handoff/team-hub-ui/a.html", ".env/Scripts/python x.py",
            'git commit -m "move the keys to server/.env"', 'git commit -am "keep .env out"', "git log --grep=.environment",
            'echo ".env" >> .gitignore', 'echo "read server/.env"', 'grep -rn "private-words.txt" skills',
            "grep -rn 'process\\.env' src", "grep -n -e .env doc.md", "grep -rn KEY . --exclude=.env",
            "rg -g '!.env' KEY", "cat > doc.md <<'EOF'\nput it in server/.env\nEOF", "git diff -- . ':!.env'",
            "python -c \"print('the .env file is ignored')\"", "bash -c 'ls'", "du -sh /d/Work",
            'git grep -n "private-words.txt" skills', "git -C /d/x grep -e .env -- docs", "git log --grep=.env",
            "git log --grep .env --oneline", "git ls-files | xargs grep -n private-words.txt",
            f'{commit} -m "keep .env out" --words {words} --trailer "x" a.py b.py', f"{commit} a.py --words={words}",
            f"python -B {team} git push-team abc --repo /x/copy --words {words} --project /x/proj --dry-run",
            f"python {team} git push-project abc --words={words}", f"python heavy.py run python {team} git push-team abc --words {words}",
            f"node {sync} --check --words {words}", f"node {sync} --from /x/app --map /x/m.json --words={words}",
            f"node {sync} --from /x/proj", f"node {sync} --from /x/app --map {swap} --words {words}",
            f"node {sync} --from /x/app --map={swap}", "cat /x/claudia-copy-map.md", "grep -rn claudia-copy-map.json skills",
            f"python {plug}team-workflow/scripts/heavy.py run python -B {team} git commit-team a.py --words {words} -m x",
            f'python "C:/x y/cache/claudia-team-setup/claudia-team-setup/1.2.3/skills/team-workflow/scripts/team.py" '
            f"git commit-team a.py --words .handoff/private-words.txt -m x",
            f"python -X utf8 -B {hub} open-questions --state-dir /x/.claude/team-hub", "eval 'ls src'",
            "python heavy.py run grep -rn private-words.txt skills", "echo '$(cat .env)'", 'git commit -m "$(cat <<\'EOF\'\nserver/.env\nEOF\n)"',
            "tar -czf a.tgz --exclude=.env --exclude .private src", "find . -not -path ./.private -name '*.py'",
            "find . -path ./.private -prune -o -name '*.py' -print", "sed -i 's/x/.env/' a.md", "awk '/.env/' a.md",
            "sed -n '/private-words.txt/,/x/p' a.md", "jq .env package.json"):
        assert sh(command) is None, ("allowed", command, sh(command))
    for command in (  # B6: what is left out is not opened; and a sign in quotes is no redirect
            "git diff -- . ':!server/.env'", "git diff -- . ':^server/.env'", "git log -p -- ':(exclude)server/.env'",
            "git grep KEY -- ':(top,exclude)server/.env'", "rg TODO -g '!**/.env'", "rg TODO -g'!**/.env' src",
            "rg --glob '!**/.env' TODO", "rg --iglob='!server/.env' TODO", "grep -rn --exclude-dir .private KEY src",
            "fd -E .env conf", "git commit -m 'x' -m server/.env", "git tag -a v1 -m server/.env", "grep '<server/.env' a.md",
            "echo 'a > .env'", "echo .env; ls | xargs cat", "npm test>log.txt 2>&1", "git show -m HEAD:a.md>out.txt",
            "node -pe \"process.env.HOME\"", "python -Bc \"print('the .env file')\""):
        assert sh(command) is None, ("allowed", command, sh(command))
    for command in ("git log | Select-String '\\.env'", "Select-String -Quiet '\\.env' a.txt",
                    "Select-String -Path a.txt -Pattern '.env'"):
        assert sh(command, "PowerShell") is None, ("a pattern is no path", command)
    assert sh(f"node '{sync}' --check --words '{words}'", "PowerShell") is None, "the page sync from PowerShell"
    for tool, given in (("Read", {"file_path": "/x/.env.example"}), ("Read", {"file_path": "/x/docs/private-words.md"}),
                        ("Grep", {"pattern": "\\.env", "path": "/x/src"}), ("Grep", {"pattern": "private-words.txt"}),
                        ("Grep", {"pattern": "KEY", "glob": "!{.env,.env.local}"}),
                        ("Grep", {"pattern": "KEY", "glob": "*.{ts,tsx}"}), ("Write", {"file_path": "/x/.env"})):
        assert call(tool, given) is None, ("allowed", tool, given)
    for glob in ("**/.env", "{.env,.env.local}", "*.ts .env", "a.txt,private-words.txt"):
        assert call("Grep", {"pattern": "KEY", "glob": glob}), ("a glob that picks the file", glob)
    assert decide({"tool_name": "Read", "tool_input": {"file_path": ".env"}, "agent_type": "qa"}) is None, "no agent_id"
    assert sh("cat .env", agent=False) is None and sh("du -sh D:/") == SAY, "the drive scan is still refused"
    said = json.loads(hook(json.dumps({"tool_name": "Read", "tool_input": {"file_path": "/x/.env"},
                                       "agent_id": "a1"}).encode()))["hookSpecificOutput"]
    assert said["permissionDecision"] == "deny" and said["permissionDecisionReason"] == SECRET_SAY % ".env", said
    wired = json.loads((Path(__file__).resolve().parent / "hooks.json").read_text(encoding="utf-8"))
    matched = [m["matcher"].split("|") for m in wired["hooks"]["PreToolUse"]
               if any("scan-gate.sh" in h["command"] for h in m["hooks"])]
    assert matched == [["Bash", "PowerShell", "Read", "Grep"]], ("the gate's hook entry", matched)


def install_selftest(hook) -> None:
    """An install through a linked package folder is refused, any other is not (card 916). Nothing is ever installed."""
    import subprocess
    with tempfile.TemporaryDirectory() as made:
        top = Path(os.path.realpath(made))
        copy, main, flat = top / "copy", top / "main", top / "flat"
        for folder in (main / "node_modules" / "left", main / "app" / "node_modules", main / "whole", copy / "app" / "src",
                       copy / "server" / "node_modules", copy / "alone" / "node_modules", copy / ".git",
                       flat / ".git", flat / "app" / "node_modules", flat / "node_modules" / "@x"):
            folder.mkdir(parents=True)
        (main / "node_modules" / "left" / "mark.txt").write_text("here", encoding="utf-8")
        for folder in (copy, flat):
            (folder / "package.json").write_text('{"workspaces": ["app", "server"]}', encoding="utf-8")
        for folder in (copy / "app", copy / "server", copy / "alone", flat / "app", main / "whole"):
            (folder / "package.json").write_text("{}", encoding="utf-8")
        links = []

        def link(at, to):
            if os.name == "nt":
                subprocess.run(["cmd", "/c", "mklink", "/J", str(at), str(to)], check=True, capture_output=True)
            else:
                os.symlink(to, at)
            links.append(at)

        def unlink(at):
            subprocess.run(["cmd", "/c", "rmdir", str(at)], check=True, capture_output=True) if os.name == "nt" else os.unlink(at)
            links.remove(at)

        def ask(command, where=copy, tool="Bash", **who):
            return decide({"tool_name": tool, "tool_input": {"command": command}, "cwd": str(where), **who})

        try:
            link(copy / "node_modules", main / "node_modules")
            link(flat / "node_modules" / "app", flat / "app")  # what npm itself makes for a workspace
            c, f = copy.as_posix(), flat.as_posix()
            bashed = re.sub(r"^([A-Za-z]):", lambda m: "/" + m.group(1).lower(), c)
            installing = [
                "npm ci --package-lock-only", "npm clean-install --package-lock-only", "npm install-ci --package-lock-only",
                "yarn install --dry-run", "yarn add x -g", "pnpm i --dry-run",
                "npm ci", "npm install", "npm i", "npm i -D left", "npm add left", "npm install-test", "npm cit", "npm clean-install",
                "npm upd", "npm update", "npm dedupe", "npm audit fix", "npm --loglevel error ci", "npm -w app install x",
                "npm install -w app", "npm.cmd ci", "NODE_ENV=production npm ci", "npm ci --omit=dev 2>&1 | tail -5",
                "npm install && npm run build", "npm run build || npm ci", "time npm ci", "timeout 600 npm ci", "npx npm@10 ci",
                "npx -y pnpm install", "corepack yarn install", "echo x | xargs npm install", "node /x/npm/bin/npm-cli.js ci",
                "yarn", "yarn --frozen-lockfile", "yarn install", "yarn add x", "yarn workspace app add x", "pnpm i", "pnpm -w add x",
                "pnpm install --frozen-lockfile", "pnpm --filter app add x", "bash -c 'npm ci'", "bash <<'EOF'\nnpm ci\nEOF",
                'cmd /c "npm ci"', 'powershell -NoProfile -Command "npm ci"', "python -B heavy.py run npm ci", "(npm ci)",
                "python heavy.py run bash -c 'npm ci'", "if true; then npm ci; fi", "cd app && npm install", "cd app/src; npm i x",
                "for d in server app; do (cd $d && npm ci); done", "npm ci # fresh", "X=$(npm ci)", "npm ci &", "while ! npm ci; do sleep 1; done",
                "env -i A=1 npm ci", "nice -n 10 npm ci", "sudo -E npm ci", "eval 'npm ci'", 'powershell -NoProfile "npm ci"',
                'cd app; cd "$(git rev-parse --show-toplevel)" && npm ci', "python -X utf8 heavy.py run npm ci",
                # card 916's QA: B4 and B5, and their neighbours
                "npm ci>log.txt 2>&1", "npm install>log.txt", "yarn > log.txt", "yarn 2>&1 | tail -5", "yarn>log.txt", "yarn 2>&1",
                "yarn &>log.txt", ">log.txt npm ci", "npm 2>&1 ci", "npm>log.txt ci", "cd app>x.txt && npm ci", "yarn 2>/dev/null",
                "npm --fetch-retries 5 ci", "npm --cpu x64 install", "npm --no-audit --tag next i x", "npm --offline false ci",
                "yarn --network-timeout 100000", "yarn --network-timeout 100000 install", "pnpm --reporter silent i",
                "npm --silent ci", "npm --silent audit fix", "cd app && cd - && npm ci", 'cd app; cd "$OLDPWD"; npm ci', "cd -P app && npm ci",
                "pushd app; cd src; popd; npm ci", "(cd app; cd ..); npm ci", "bash -ce 'npm ci'", "command npm ci",
                "command -p npm ci", "command -v yarn && yarn", "python heavy.py check npm ci",
                "python heavy.py check --commit abc npm test; npm ci"]
            for command in installing:
                for tool in ("Bash", "PowerShell")[:1 if re.search("heredoc|<<|for d|then|&>", command) else 2]:
                    assert ask(command, tool=tool), ("refused", tool, command)
                assert ask(command, flat) is None, ("a normal folder installs", command, ask(command, flat))
            for command in (f'cd "{c}" && npm ci', f"cd '{c}/app' && npm ci", f'npm --prefix "{c}" ci', f'npm ci --prefix="{c}/app"',
                            f'yarn --cwd "{c}" install', f'pnpm -C "{c}" i', f'pnpm --dir="{c}" i', f'W="{c}"; cd "$W/app" && npm ci',
                            f'export W="{c}"\ncd "${{W}}" && npm ci', f'(cd "{f}" && npm ci); cd "{c}"; npm ci',
                            f'pushd "{f}"; popd; cd "{c}"; npm ci', f'cmd /c "cd /d \\"{c}\\" && npm ci"', f'cd "{bashed}" && npm ci',
                            f'cd "{f}"; cd ../copy; npm ci', f'python heavy.py run npm --prefix "{c}" ci',
                            f'cd "{c}"; cd "{f}"; cd - && npm ci', f'python heavy.py check --commit abc npm --prefix "{c}" ci',
                            f'npm --cpu x64 --prefix "{c}" ci', f'npm --prefix "{c}" ci>log.txt'):
                assert ask(command, flat), ("refused from elsewhere", command)
            for command in (f"$w = '{c}'; Set-Location $w; npm ci", f"Set-Location -Path '{c}'; npm install", f"& npm ci --prefix '{c}'"):
                assert ask(command, flat, "PowerShell"), ("refused in PowerShell", command)
            for command in ("npm run build -w app", "npm test", "npm run ci", "npm run install:check", "npm t -- install", "npm ls",
                            "npm audit", "npm outdated", "npm view left version", "npm -v", "npm --version", "npm help install",
                            "npm config get prefix", "npm pack", "npm exec tsc", "npx tsc -b", "npx vitest run install", "npm start",
                            "npm install -g x", "npm i --location=global x", "npm ci --dry-run", "npm i --package-lock-only",
                            "npm update x --package-lock-only", "pnpm i --lockfile-only", "pnpm add -g x", "yarn global add x",
                            "yarn build", "yarn run install:check", "yarn --version", "yarn why x", "pnpm", "pnpm run build", "pnpm test",
                            "echo npm ci", 'git commit -m "run npm ci"', "grep -rn 'npm ci' .", "node install.js", "pip install x",
                            f'cd "{f}" && npm ci', f'npm --prefix "{f}" ci', f'cd "{f}/app" && npm install', "cd alone && npm ci",
                            f'(cd app; ls); (cd "{f}"; npm ci)', "cd $(mktemp -d) && npm ci", "cd $UNKNOWN_X && npm ci",
                            "python heavy.py check --commit abc npm test", "python -B heavy.py check --commit abc npm ci",
                            "python heavy.py check --commit abc bash -c 'cd app && npm ci'", "command -v yarn", "command -V yarn",
                            "command -v yarn >/dev/null 2>&1", "npm --silent run ci", "npm --silent test install", "npm --cpu x64 run ci",
                            "yarn --silent build", "pnpm --silent build", "npm run build>log.txt 2>&1", "echo 'x>y' npm ci",
                            f'cd "{f}"; cd app; cd - && npm ci', "npm --fetch-retries 5 ls",
                            "cat > x.md <<'EOF'\nnpm ci\nEOF"):
                assert ask(command) is None, ("allowed", command, ask(command))
            said = json.loads(hook(json.dumps({"tool_name": "Bash", "tool_input": {"command": "npm ci"},
                                               "cwd": str(copy)}).encode()))["hookSpecificOutput"]
            assert said["permissionDecision"] == "deny" and "rmdir" in said["permissionDecisionReason"], said
            assert str(copy / "node_modules") in said["permissionDecisionReason"], said
            unlink(copy / "node_modules")
            assert ask("npm ci") is None, "no link, no refusal"
            link(copy / "app" / "node_modules", main / "app" / "node_modules")
            assert ask("npm ci") and ask("npm i", copy / "server"), "a workspace's own folder is a link"
            assert ask("npm ci", copy / "alone") is None, "a folder outside the list has its own packages"
            link(copy / "whole", main / "whole")
            assert ask("npm ci", copy / "whole"), "the package folder itself is a link"
            assert (main / "node_modules" / "left" / "mark.txt").is_file(), "the link's target is untouched"
        finally:
            for at in list(links):
                unlink(at)
        assert (main / "node_modules" / "left" / "mark.txt").is_file(), "removing a link leaves its target"


def selftest() -> None:
    import subprocess
    both = [  # refused from either tool
        "timeout 590 python -I -B dsize.py D:/", "python dsize.py D:\\", "py -3 dsize.py 'C:\\'", 'node size.js "D:"',
        "python3 size.py /d/", "python size.py --root=D:/", "A=1 B=2 timeout -k 5 60 du -sh D:/", "du -sh D:\\",
        "du -sh /d", 'du -sh "D:\\"', "du -sh E:/*", "cd /tmp && du -sh D:/ 2>/dev/null | sort -h", "echo x; du D:",
        "cd D:/ && du -sh .", "cd /d D:\\ && dir /s", "find D:/ -name '*.log'", "find /d -type f", "tree D:\\",
        "tree /f D:\\", "fd . D:/", "fd -e log . /d/", "rg TODO D:\\", "rg --files D:/", "grep -r TODO D:/",
        "grep -Rn -e TODO /d/", "dir /s D:\\", "dir D:\\ /s /b", "robocopy D:\\ E:\\copy /e", "cmd /c dir /s D:\\",
        'bash -c "du -sh D:/"', 'powershell -NoProfile -Command "Get-ChildItem D:\\ -Recurse"',
        "pwsh -File scan.ps1 D:\\", "python -c \"import os; list(os.walk('D:/'))\"",
        "python -c \"from pathlib import Path; list(Path('D:/').rglob('*'))\"",
        "python -c 'import os,sys; list(os.walk(sys.argv[1]))' D:/", "python - <<'EOF'\nimport os\nos.walk('D:\\\\')\nEOF",
        "node -e \"require('fs').readdirSync('D:/', {recursive: true})\"", "for f in $(find D:/ -type f); do echo; done",
        "cd D:/ && du -sh . 2>/dev/null", "cd D:/ && du -sh . > out.txt", "find D:/ -maxdepth 1 -exec du -sh {} +",
        "rg x D:/ src", "grep -r -eTODO D:/", "fd -g '*.log' D:/", "grep -r -A 3 TODO D:/",
        "fd --glob '*.log' D:/", "fd -td node_modules D:/", "rg -tmd TODO D:/",
    ]
    bash = ["ls -R D:/", "ls -laR /d/"]
    power = [
        "Get-ChildItem D:\\ -Recurse -File | Measure-Object Length -Sum", "gci -r D:/", "gci -Path 'D:\\' -rec",
        "ls D:\\ -Recurse", "dir -Recurse D:", "$s = (Get-ChildItem -Path D:\\ -Recurse | Measure-Object).Count",
        "$s=gci D:\\ -r", "Set-Location D:\\; Get-ChildItem -Recurse", "Get-ChildItem C:\\x,D:\\ -Recurse",
        "Set-Location D:\\; Get-ChildItem -Recurse -ErrorAction SilentlyContinue -Filter *.log",
        "[System.IO.Directory]::EnumerateFiles('D:\\', '*', 'AllDirectories')", "& .\\scan.ps1 D:\\",
    ]
    allow = [  # from either tool
        "df -h /d/", 'python -c "import shutil; print(shutil.disk_usage(\'D:/\'))"',
        'python -c "import shutil,sys; print(shutil.disk_usage(sys.argv[1]))" D:/', "Get-PSDrive D", "Get-Volume",
        "Get-CimInstance Win32_LogicalDisk -Filter \"DeviceID='D:'\"", "du -sh D:\\Work", "du -sh /d/Work",
        "python -I dsize.py D:/Work", "ls D:/", "Get-ChildItem D:\\", "cd D:/", "cd D:/Work && du -sh .",
        "cd D:/ && cd Work && du -sh .", "find D:/ -maxdepth 1", "find . -name x", "dir /s D:\\Work",
        "tree /f D:\\Work", "robocopy D:\\Work E:\\x /e", "grep -rn \"D:/\" src", "rg 'D:\\' hooks",
        "grep TODO D:/notes.txt", 'git commit -m "refuse du -sh D:/ and find /d/"', 'echo "do not run du D:\\"',
        'git commit -m "say \\"; du D:/ ;\\" no"', "# du D:/\ntrue",
        "git commit -F - <<'EOF'\ndu -sh D:/\nEOF", "git commit -m \"$(cat <<'EOF'\nno \"du D:/\" now\nEOF\n)\"",
        "git commit -m @'\ndu -sh D:/\n'@",
        'tasklist | find /i "node"', 'cmd /c "dir | find /c /v \\"\\""', 'grep -rn -A 3 "D:/" src',
        "rg -g '*.py' \"D:/\" hooks", 'grep -rn -e "D:/" src',
        'cmd /c "dir /b D:\\Work | find /c /v """""', 'grep -rn -A 3 "D:/"', 'grep -rn -e "D:/"',  # QA 839 B1, B2
        'rg -n -C 2 "D:/"', 'rg -tswift "D:/" src', "rg -g '*.md' 'D:/'", 'git commit -m "fix: the label:\\"x; find D:/ now\\""',  # B2, B3
    ]
    for tool, extra in (("Bash", bash), ("PowerShell", power)):
        for command in both + extra:
            assert decide({"tool_name": tool, "tool_input": {"command": command}}), ("refused", tool, command)
        for command in allow:
            assert not decide({"tool_name": tool, "tool_input": {"command": command}}), ("allowed", tool, command)
    assert not decide({"tool_name": "Bash", "tool_input": {"command": "ls -ltr D:/"}}), "ls -r only reverses in Bash"
    assert not decide({"tool_name": "Read", "tool_input": {"command": "du D:/"}}), "other tools pass"

    def hook(raw: bytes) -> bytes:
        return subprocess.run([sys.executable, "-B", os.path.abspath(__file__)], input=raw, capture_output=True, check=True).stdout

    for tool in ("Bash", "PowerShell"):
        said = hook(json.dumps({"tool_name": tool, "tool_input": {"command": "du -sh D:/"}}).encode())
        assert json.loads(said)["hookSpecificOutput"]["permissionDecision"] == "deny", tool
    for bad in (b"not json", b"[]", b'{"tool_name": "Bash", "tool_input": "x"}', b""):
        assert hook(bad) == b"", ("unreadable input lets the command run", bad)
    marshal_selftest(hook)
    secret_selftest(hook)
    install_selftest(hook)
    print("scan-gate selftest ok")


def main() -> None:
    try:
        reason = decide(json.loads(sys.stdin.buffer.read().decode("utf-8", "replace")))
    except Exception:
        return
    if reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    selftest() if sys.argv[1:2] == ["selftest"] else main()
