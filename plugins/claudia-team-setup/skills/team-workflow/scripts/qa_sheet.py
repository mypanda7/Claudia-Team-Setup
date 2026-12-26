#!/usr/bin/env python3
"""The tester's short sheet from one record file (card 842). It links the full rules and does not replace them.

  qa_sheet.py <record.md>   print the sheet; exit 1 when a part is missing
  qa_sheet.py selftest
"""
import contextlib
import io
import re
import sys
import tempfile
from pathlib import Path

from team import sections

ROOT = Path(__file__).resolve().parents[3]
QA, CHECKS, CHAIN = "agents/qa.md", "skills/team-workflow/parts/checks.md", "skills/team-workflow/parts/chain.md"
ALWAYS = [(QA, "how to test, limits, how to write the verdict"), (CHECKS, '"Check, QA, audit": one commit, saved check')]
RULES = {
    "app screen change": [(CHECKS, "item 17: sizes and themes"), (QA, "Procedure step 3: screen widths, console, browser pass")],
    "team-tool change": [(QA, "Procedure step 3: private text, rule sweep, owner marks")],
    "sign-in/privacy/deletion/permission/database": [
        (CHECKS, "items 5, 7, 8, 11, 12: always fail, refused access, more than 3 tests"),
        (CHAIN, "step 10: tested alone")],
}
SENSITIVE = re.compile(r"(?i)\b(sign(ed)?[- ]?(in|up|out)|log[- ]?(in|out)|auth\w*|privacy|personal data|consent|"
                       r"delet\w*|permissions?|databases?|migrations?)\b")
TEAM_TOOL = re.compile(r"(?m)^MEMORY:|\b(plugins|agents|skills|hooks)/|\b(team|gateway|heavy|hub)\.py\b")


def saved(line: str) -> bool:
    """A VERIFY line that names a saved log, or a full check or selftest on a commit that exited 0 (card 842)."""
    passed = re.search(r"(?i)(full check|selftest).*\b[0-9a-f]{7,40}\b.*->\s*exit 0\b", line)
    return ".log" in line or bool(passed)


def field(text: str, name: str) -> str:
    """Every `name:` line with the lines under it, up to a blank line, a heading or the next FIELD: line."""
    out, inside = [], False
    for line in text.splitlines():
        if re.match(rf"(?:[-*] )?{name}:", line):
            inside = True
        elif not line.strip() or line.startswith("#") or re.match(r"(?:[-*] )?[A-Z][A-Z ]{3,}:", line):
            inside = False
        if inside:
            out.append(line.rstrip())
    return "\n".join(out)


def empty(block: str, name: str) -> bool:
    return not re.sub(rf"(?m)^(?:[-*] )?{name}:", "", block).strip()


def sheet(text: str) -> tuple:
    """(the sheet, the missing parts)"""
    parts = sections(text)
    words, brief, result = parts["Owner words"], parts["Brief"], parts["Result"]
    title = re.search(r"(?m)^# +(.+?)\s*$", text)
    given = brief + "\n" + result
    tests, screens = field(given, "TESTS"), field(given, "SCREENS")
    # a bare "none" says nothing about why, so it is no screen list
    listed = not empty(screens, "SCREENS") and not re.fullmatch(r"(?i)SCREENS:\W*(none|nothing|not applicable|n/a)\W*", screens)
    commits = field(result, "COMMIT")
    checks = [x for x in result.splitlines() if x.startswith("VERIFY:") and (saved(x) or re.search(r"(?i)\bfull\b", x))]
    missing = [name for name, ok in (
        ("card", title), ("owner words", words), ("TESTS", not empty(tests, "TESTS")), ("SCREENS", listed),
        ("COMMIT", not empty(commits, "COMMIT")), ("saved full check path", any(map(saved, checks))),
    ) if not ok]

    files = field(result, "FILES")
    about = "\n".join([title[1] if title else "", words, brief, files])
    screen_change = (listed and not re.match(r"(?i)SCREENS:\W*(none|nothing|not applicable|n/a)\b", screens)) or "app/src" in files
    types = [kind for kind, yes in zip(RULES, (screen_change, TEAM_TOOL.search(brief + "\n" + files),
                                               SENSITIVE.search(about))) if yes]

    out = [f"# Tester sheet: {title[1]}" if title else "# Tester sheet", "",
           "## Owner words", words, "", tests, screens, "",
           commits + ("\n(the last COMMIT line is the newest)" if commits.count("COMMIT:") > 1 else ""),
           *checks, "",
           "## Rules that apply (read them in full; this sheet replaces none)",
           "Card type: " + (", ".join(types) or "not recognised")]
    out += [f"- {ROOT / path}: {note}" for path, note in ALWAYS + [rule for kind in types for rule in RULES[kind]]]
    out += [""] * bool(missing) + [f"MISSING: {name}" for name in missing]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)), missing


def main(argv: list) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if len(argv) != 1:
        print(__doc__)
        return 2
    if argv[0] == "selftest":
        selftest()
        return 0
    out, missing = sheet(Path(argv[0]).read_text(encoding="utf-8-sig", errors="replace"))
    print(out)
    return 1 if missing else 0


def selftest() -> None:
    words = "- Make the button blue \u2192 today."
    full = (f"# Card 1: blue button\n\n## Owner words\n{words}\n\n## Brief\nTESTS:\n- positive: it is blue\n"
            "- negative: it is not red\nSCREENS: home\n\n## Result\nCOMMIT: abc1234 blue\n"
            "VERIFY: full check on abc1234 -> exit 0, \"ALL PASSED of 15\" (checks/blue.log)\nFILES: app/src/home.tsx\n\n## QA\nQA-ONLY\n")
    with tempfile.TemporaryDirectory() as tmp:
        def run(text: str) -> tuple:
            record = Path(tmp) / "record-1.md"
            record.write_text(text, encoding="utf-8")
            said = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
            with contextlib.redirect_stdout(said):
                code = main([str(record)])
            said.seek(0)
            return code, said.read()

        code, out = run(full)
        assert code == 0 and "MISSING" not in out and "QA-ONLY" not in out, out
        for want in (words, "Card 1", "- negative: it is not red", "SCREENS: home", "abc1234 blue", "blue.log",
                     "Card type: app screen change\n"):
            assert want in out, (want, out)
        for line in ('VERIFY: full check on abc1234 -> exit 0, "ALL PASSED of 15"', "VERIFY: blue_selftest on abc1234 -> exit 0"):
            code, out = run(full.replace('VERIFY: full check on abc1234 -> exit 0, "ALL PASSED of 15" (checks/blue.log)', line))
            assert code == 0 and line + "\n" in out, (line, out)
        code, out = run(full.replace("SCREENS: home", "SCREENS: none").replace('-> exit 0, "ALL PASSED of 15" (checks/blue.log)', "-> exit 1"))
        assert code == 1, out
        assert re.findall(r"MISSING: (.+)", out) == ["SCREENS", "saved full check path"], out
        code, out = run(full.replace("blue button", "delete an account").replace("app/src/home.tsx", "hooks/x.py"))
        assert "team-tool change, sign-in/privacy/deletion/permission/database" in out, out
    for path in (QA, CHECKS, CHAIN):
        assert (ROOT / path).is_file(), path
    print("qa_sheet selftest ok")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
