"""Scan gate: a shell command that walks a whole drive (C:, D:, any letter) is refused (card 839).

PreToolUse on Bash and PowerShell. Fails open: unreadable input or a crash lets the command run.
It reads the command's text only, so a scan inside another script, behind a variable or in a
quoted `$(...)` slips past.
"""
import json
import re
import sys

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
              word in ("=", "env", "nohup", "nice", "time", "sudo", "winpty", "exec", "call", "then", "do", "else", "if", "!")):
            i += 1
        else:
            break
    return words[i:]


def is_root(word: str) -> bool:
    """A bare drive root, also as the value of `--root=`."""
    return bool(ROOT.fullmatch(re.sub(r"^--?[\w-]+[=:](?=.)", "", word)))


def walks(command: str, ps: bool) -> bool:
    """True when the command text walks a whole drive. `ps`: the text is PowerShell."""
    bodies = []

    def keep(body: str) -> str:
        bodies.append(body)
        return f"\x00{len(bodies) - 1}"

    command = command.replace("\r\n", "\n")
    command = command.replace("`\n" if ps else "\\\n", " ")
    command = HERESTRING.sub(lambda m: "'" + keep(m.group(2)) + "'", command)
    command = HEREDOC.sub(lambda m: "<<" + keep(m.group(4)) + " " + m.group(3), command)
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
        heredoc = "".join(bodies[int(n)] for n in re.findall(r"\x00(\d+)", " ".join(words)))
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


def decide(payload: dict):
    """The deny reason for this call, or None to let it through."""
    tool = payload.get("tool_name")
    command = (payload.get("tool_input") or {}).get("command")
    if tool not in ("Bash", "PowerShell") or not isinstance(command, str):
        return None
    return SAY if walks(command, tool == "PowerShell") else None


def selftest() -> None:
    import os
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
