#!/usr/bin/env python3
"""The one queue for heavy jobs (installs, full checks, Android builds), shared by every session on this machine (PS90).

  heavy.py run <command> [args...]   wait for your turn, run it, exit with its code
  heavy.py check <command> [args...] the same for a check: a saved pass is shown instead of running it again (card 845)
  heavy.py quick <command> [args...] `run` for a test of a few seconds: it goes ahead of the waiting jobs (card 905)
  heavy.py check --commit <id> <command> [args...] `check` on a fresh clone of that commit, removed again (PS53)
      the copy has no node_modules or ignored files such as .env; a project with its own clean check keeps using it
  heavy.py pause | resume            the team pause: no job starts while it is on; a running one finishes
  heavy.py selftest

A job is a numbered ticket file that its own process keeps locked. The lowest locked ticket has the turn (first come,
first served, except `quick`), and the lock goes when the process ends, however it ends (PS90).
A `quick` job takes a free number below the waiting jobs, so older copies of this script see it as ahead too. It never
starts beside a job that can still save its pass: one that started alone and has had no company (a `run` counts too, as
the ticket mark does not say which it is). A `check` that repeats one already queued or running (the same
commit, command and environment) is turned away with exit 2 (card 905).
shortcut: "quick" is the caller's word, and a stream of quick jobs delays the others; a repeated `run`, and a check that a
run on a newer commit already covers, are not caught (card 905).
As many jobs run at once as there is room for (owner, 2026-12-26, M0766), otherwise one after another: see choose().
Room is Windows only; without the spill file and folder below, or with unreadable counters, it is one job at a time (PS90,
M0759).
On Windows with LOCALAPPDATA set, each job's TEMP and TMP are set to the normal temp folder or to the folder named on the
one line of ~/.claude/claudia-team-setup/heavy-spill-dir; elsewhere they are left as they are (PS90, M0759).
shortcut: a hung job holds the queue until it is reported and stopped, and a heavy.py killed on its own leaves its
command running while the next one starts; add a time limit or a process group if either happens (PS90).
shortcut: an older copy's ticket has no random value, so a leftover CLAUDIA_HEAVY_TICKET naming a live one still skips
the queue and the pause; stop accepting such a ticket once no older copy is installed (card 850).

A pass is saved and reused only for the same commit, command and environment, at the top of a git work tree with nothing
changed, untracked or hidden from git status, and no submodule, before and after the run; anything else runs, and `run`
always runs (card 845). It is saved only from a run on the normal temp folder with no other job of this queue beside it
from start to end, and not from a check inside another job (M0759).
shortcut: a change made and undone during the run by something outside this queue is not seen, a run that would now get
the spill folder still reuses a pass from the normal one, ignored folders (node_modules), databases and services are
not part of the environment, and saved passes are never removed; use `run` where any of these matters (card 845).
"""
import contextlib
import csv
import errno
import hashlib
import json
import os
import platform
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HELD = "CLAUDIA_HEAVY_TICKET"  # set for the job, so a heavy.py inside it does not wait for itself (PS90)
NONCE = "CLAUDIA_HEAVY_NONCE"  # the random value in that job's ticket, as ticket numbers are used again (card 850)
BUSY = {errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK}  # a lock error that says another process holds it (card 850)
POLL = 1.0
CMD_UNSAFE = set('&|<>^%"\r\n')
FAR = 1 << 30  # Windows locks bytes against readers too: lock one far past the text (PS90)
# A session's or a shell's own ids and bookkeeping, which say nothing about a check's result. Every other variable is
# part of the environment, so an unknown one means a rerun (card 845).
NOISE = {HELD, NONCE, "_", "PWD", "OLDPWD", "SHLVL", "CLAUDE_PID", "CLAUDE_EFFORT",
         *("CLAUDE_CODE_" + name for name in ("SESSION_ID", "HOST_SESSION_ID", "CHILD_NOTES_DIR", "MESSAGING_SOCKET",
                                              "MESSAGING_TOKEN"))}
SAMPLE = 30  # seconds of readings averaged before a job beside others (PS90, M0759)
SETTLE = 60  # seconds the newest running job has had before they are taken (PS90, M0759)
FLOOR = 20 << 30  # free bytes the normal temp folder's drive must have (PS90, M0759)
STEP = 1000  # the gap between ticket numbers, which quick jobs go into (card 905)


def stop(why: str):
    print("heavy: stopped:", why, file=sys.stderr, flush=True)
    sys.exit(2)


def refused(handle, error: OSError) -> bool:
    """False for a busy lock. Anything else stops: read as busy it waits for ever, or takes a live ticket for gone."""
    if error.errno not in BUSY:
        stop(f"cannot lock {handle.name}: {error}")
    return False


if os.name == "nt":
    import msvcrt

    def lock(handle) -> bool:
        handle.seek(FAR)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError as error:
            return refused(handle, error)

    def unlock(handle) -> None:
        handle.seek(FAR)
        with contextlib.suppress(OSError):  # closing the file releases it too
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def lock(handle) -> bool:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError as error:
            return refused(handle, error)

    def unlock(handle) -> None:
        with contextlib.suppress(OSError):
            fcntl.flock(handle, fcntl.LOCK_UN)


def queue_dir() -> Path:
    folder = Path.home() / ".claude" / "claudia-team-setup" / "heavy-queue"  # the same for every plugin copy (PS90)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


@contextlib.contextmanager
def gate(folder: Path):
    """Held for a moment, so tickets are numbered and cleared by one process at a time (PS90)."""
    with open(folder / "gate", "a+b") as handle:
        while not lock(handle):
            time.sleep(0.05)
        try:
            yield
        finally:
            unlock(handle)


def tickets(folder: Path) -> list:
    """The queue's tickets in order: regular files with a 12 digit name, whatever else is in the folder (card 850)."""
    return sorted(path for path in folder.glob("*.job")
                  if re.fullmatch(r"[0-9]{12}\.job", path.name) and path.is_file())


def inside(folder: Path, held: Path) -> bool:
    """Whether this process runs under the live ticket that the variable names (card 850)."""
    if held.parent != folder:
        return False
    with gate(folder):  # a ticket is written under the gate, so it is never read half made
        try:
            with open(held, "r+b") as handle:
                if lock(handle):
                    unlock(handle)
                    return False
                handle.seek(0)
                text = handle.read()
        except OSError:
            return False
    nonce = re.search(rb"\nnonce (\w+)", text)  # none: an older heavy.py's ticket, which has only its number
    return not nonce or nonce[1].decode() == os.environ.get(NONCE)


def live(folder: Path, below: str) -> list:
    """(ticket, what it says) for the live tickets named before `below`; an unlocked one belongs to a process that is
    gone, and is removed (PS90). Call it with the gate held."""
    found = []
    for other in tickets(folder):
        if other.name >= below:
            break
        try:
            with open(other, "r+b") as handle:
                if not lock(handle):
                    handle.seek(0)
                    found.append((other, handle.read().decode("utf-8", "replace")))
                    continue
                unlock(handle)
            other.unlink()
        except FileNotFoundError:
            pass
        except OSError:  # cannot tell whether it is alive: wait for it (PS90)
            found.append((other, f"ticket {other.name}, which cannot be opened or removed"))
    return found


def ahead(folder: Path, mine: Path) -> list:
    """What the live tickets before mine say (PS90)."""
    with gate(folder):
        return [text for _, text in live(folder, mine.name)]


def quick_number(queue: list):
    """A free number just before the first waiting job that is not quick, or None for the end of the line (card 905)."""
    after = max((at + 1 for at, (_, text) in enumerate(queue) if "\nstarted " in text), default=0)
    for at in range(after, len(queue)):
        path, text = queue[at]
        if "\nquick" not in text:
            number = (int(queue[at - 1][0].stem) if at else max(int(path.stem) - STEP, 0)) + 1
            while (path.parent / f"{number:012d}.job").exists():
                number += 1
            return number if number < int(path.stem) else None
    return None


def saving(folder: Path, mine: Path) -> bool:
    """Whether a job ahead of mine may still save its pass, which a start beside it would stop (card 905, M0759)."""
    try:
        name = (folder / "alone").read_text()
    except OSError:
        return False
    return name not in ("", mine.name) and (folder / name).exists()


def git(*args) -> str:
    return subprocess.run(["git", *args], capture_output=True, check=True).stdout.decode("utf-8", "surrogateescape")


def clean_commit():
    """The commit checked out here, or None unless this is the top of a git work tree with nothing changed, untracked or
    flagged, and no submodule."""
    try:
        # below the top, a copy unpacked inside another repository would answer with that one's commit
        if git("rev-parse", "--show-prefix").strip() or git("status", "--porcelain", "--untracked-files=normal",
                                                           "--ignore-submodules=none"):
            return None
        # status says nothing about a file flagged assume-unchanged (a lower-case tag) or skip-worktree (S), and a
        # submodule (mode 160000) has flags, ignored files and submodules of its own that are not looked at (card 845)
        if any(line[0] == "S" or line[0].islower() or line[2:8] == "160000"
               for line in git("ls-files", "-v", "--stage").splitlines()):
            return None
        return git("rev-parse", "HEAD").strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def digest(path: str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def saved_path(command: list):
    """(commit, where a pass of this command on it is saved), or (None, None) when none may be saved or reused."""
    commit = clean_commit()
    if not commit:
        return None, None
    command = [shutil.which(command[0]) or command[0], *command[1:]]
    here = os.path.normcase(os.path.realpath(".")) + os.sep
    try:
        # what the commit does not hold: ignored files here (.env), and the programs and files named outside the tree
        ignored = [entry[3:] for entry in git("status", "--porcelain", "-z", "--ignored=matching").split("\0")
                   if entry.startswith("!! ")]
        outside = [path for path in (command[0], shutil.which("node"), *command[1:])
                   if path and not os.path.normcase(os.path.realpath(path)).startswith(here)]
        files = [(path, digest(path)) for path in ignored + outside if os.path.isfile(path)]
    except (OSError, subprocess.CalledProcessError):
        return None, None
    # only the hash of all this is kept: arguments and variables can hold secrets
    what = [commit, command, sys.version, platform.platform(), platform.node(),
            sorted(item for item in os.environ.items() if item[0] not in NOISE), files]
    key = hashlib.sha256(json.dumps(what).encode()).hexdigest()
    return commit, queue_dir() / "checks" / f"{key}.log"


def show(path: Path) -> None:
    sys.stdout.flush()
    sys.stdout.buffer.write(path.read_bytes())
    sys.stdout.flush()


def reuse(command: list) -> bool:
    _, log = saved_path(command)
    if not (log and log.is_file()):
        return False
    show(log)
    print("heavy: reused a saved pass, not run again; saved output:", log, file=sys.stderr, flush=True)
    return True


def undisturbed(env) -> bool:
    """Whether this job started alone on the normal temp folder and no job has started since: see run() (M0759)."""
    try:
        mine = Path(env[HELD])
        return (mine.parent / "alone").read_text() == mine.name
    except (OSError, TypeError):  # TypeError: no env, a check inside another job, which can have jobs of its own beside it
        return False


def checked(command: list, env=None) -> int:
    """A check's job once it has the turn: reuse a pass saved while it waited, else run it and save a pass (card 845)."""
    if reuse(command):
        return 0
    commit, log = saved_path(command)
    if not log:
        print("heavy: not saved for reuse: that needs the top of a git work tree with nothing changed, untracked or flagged, and no submodule",
              file=sys.stderr, flush=True)
        return subprocess.call(command, env=env)
    log.parent.mkdir(exist_ok=True)
    part = log.with_suffix(f".{os.getpid()}.part")
    try:
        with open(part, "wb", buffering=0) as out:
            out.write(f"heavy: check of commit {commit}, started {time.strftime('%Y-%m-%d %H:%M:%S')} "
                      f"in {os.getcwd()}\n".encode("utf-8", "replace"))
            print("heavy: output, shown when it ends:", part, file=sys.stderr, flush=True)
            code = subprocess.call(command, env=env, stdout=out, stderr=subprocess.STDOUT)
            out.write(f"\nheavy: exit {code}\n".encode())
        show(part)
        # a failed run, or one that changed the tree, is never reused; an interrupted one never gets here
        why = "the check failed, the tree, commit or an ignored file changed while it ran, or it did not run alone on the normal temp folder"
        if code == 0 and undisturbed(env) and saved_path(command)[1] == log:
            try:
                os.replace(part, log)
                why = ""
            except OSError as error:  # the check passed all the same (M0759)
                why = f"the file could not be put in place ({error})"
        print(f"heavy: not saved for reuse: {why}" if why else f"heavy: saved output: {log}", file=sys.stderr, flush=True)
        return code
    finally:
        with contextlib.suppress(OSError):
            part.unlink()


def check(command: list) -> int:
    return 0 if reuse(command) else run(command, checked)  # a saved pass needs no turn


def real(path: str) -> str:
    try:
        return os.path.join(os.path.normcase(os.path.realpath(path)), "")
    except (OSError, ValueError):  # not a path, such as a program given with -c
        return ""


def check_commit(commit_id: str, command: list) -> int:
    """check() at the top of a throwaway clone of that commit of the repository here (PS53)."""
    try:
        full = git("rev-parse", "--verify", commit_id + "^{commit}").strip()
        top = git("rev-parse", "--show-toplevel").strip()
        sources = [top, git("rev-parse", "--git-common-dir").strip()] + [
            line[9:] for line in git("worktree", "list", "--porcelain").splitlines() if line.startswith("worktree ")]
        roots = tuple(filter(None, map(real, sources)))
        for name in git("rev-parse", "--local-env-vars").split():
            os.environ.pop(name, None)  # such as GIT_DIR, which would turn the checkout below on the source
    except (OSError, subprocess.CalledProcessError):
        print(f"heavy: refused: no commit {commit_id!r} in a git work tree here", file=sys.stderr, flush=True)
        return 2
    back, code = os.getcwd(), 2
    # it does not follow a link or junction, and removes read-only files
    with tempfile.TemporaryDirectory(prefix="heavy-commit-", ignore_cleanup_errors=True) as made:
        try:
            git("clone", "-q", "--shared", "--no-checkout", top, made)
            os.chdir(made)
            git("checkout", "-q", "--detach", full)
            # seen from the copy, where the command runs: a path into the source would run its edited files
            inside = [arg for arg in [shutil.which(command[0]) or command[0], *command]
                      if any(real(path).startswith(roots) for path in (arg, arg.partition("=")[2]))]
            if inside:
                print(f"heavy: refused: {inside[0]} points into the source repository; name it from the repository's top",
                      file=sys.stderr, flush=True)
            else:
                code = check(command)
                print(f"heavy: commit {full} exit {code}", flush=True)
        except subprocess.CalledProcessError as error:
            print("heavy: could not make the copy:", error.stderr.decode("utf-8", "replace"), file=sys.stderr, flush=True)
        finally:
            os.chdir(back)
    if os.path.exists(made):
        print("heavy: could not remove the copy:", made, file=sys.stderr, flush=True)
    return code


def normal_temp():
    """The machine's own temp folder, whatever the caller set; None off Windows (PS90, M0759)."""
    local = os.environ.get("LOCALAPPDATA", "")
    return Path(local, "Temp") if local and Path(local, "Temp").is_dir() else None


def spill_dir():
    """The folder on the second drive, or None (PS90, M0759)."""
    try:
        folder = Path((queue_dir().parent / "heavy-spill-dir").read_text(encoding="utf-8-sig").strip())
        return folder if folder.is_absolute() and folder.is_dir() else None
    except (OSError, ValueError):
        return None


def average(text: str, columns: int):
    """typeperf's CSV to one mean per counter, in the order asked; None with no complete row (PS90, M0759)."""
    rows = []
    for row in csv.reader(text.splitlines()):
        try:
            values = [float(value) for value in row[1:]]
        except ValueError:  # the header, or a blank value (PS90, M0759)
            continue
        if len(values) == columns:
            rows.append(values)
    return [sum(column) / len(rows) for column in zip(*rows)] if rows else None


def readings(first: str, second: str):
    """[processor %, free MB, busy %, waiting for the first drive, the same for the second], or None (PS90, M0759)."""
    counters = [r"\Processor(_Total)\% Processor Time", r"\Memory\Available MBytes"]
    for drive in (first, second):
        counters += [rf"\LogicalDisk({drive})\% Idle Time", rf"\LogicalDisk({drive})\Avg. Disk Queue Length"]
    try:
        done = subprocess.run(["typeperf", *counters, "-si", "1", "-sc", str(SAMPLE)], capture_output=True, text=True,
                              errors="replace", timeout=SAMPLE * 3)
    except (OSError, subprocess.SubprocessError):
        return None
    got = average(done.stdout, len(counters)) if done.returncode == 0 else None
    if got:
        got[2], got[4] = 100 - got[2], 100 - got[4]  # busy is what is not idle: "% Disk Time" can pass 100 (PS90, M0759)
    return got


def choose(before: list, temp, spill) -> str:
    """"C" (the normal temp folder) or "D" (the spill folder) to start now, "" to wait (PS90, M0759)."""
    low = temp is not None and shutil.disk_usage(temp).free < FLOOR
    if not before:  # nothing running: always start (PS90, M0759)
        return "D" if low and spill else "C"
    if os.name != "nt" or low or not temp or not spill:
        return ""
    # Only the first waiting job is judged, once every job ahead has started and the newest has had SETTLE, so no two start
    # on one reading (M0766). No mark: still waiting, or an older heavy.py's ticket (PS90, M0759).
    marks = [re.search(r"\nstarted (\d+) ([CD])", text) for text in before]
    if not all(marks) or time.time() - max(int(mark[1]) for mark in marks) < SETTLE:
        return ""
    got = readings(temp.drive, spill.drive)
    if not got:
        return ""
    processor, memory, busy, waiting, spill_busy, spill_waiting = got
    if processor >= 60 or memory < 6 * 1024:
        return ""
    if busy < 60 and waiting < 2:
        return "C"
    return "D" if all(mark[2] != "D" for mark in marks) and spill_busy < 50 and spill_waiting < 1 else ""


def run(command: list, job=subprocess.call, quick: bool = False) -> int:
    folder = queue_dir()
    command = [shutil.which(command[0]) or command[0], *command[1:]]  # npm is npm.cmd on Windows (PS90)
    # Windows runs a batch file through cmd.exe, which reads the arguments again: ^ is lost and & starts a command (PS90)
    batch = os.name == "nt" and command[0].rstrip(". ").lower().endswith((".cmd", ".bat"))
    if batch and any(CMD_UNSAFE & set(arg) for arg in command[1:]):
        print('heavy: refused: cmd.exe would change these in an argument of a .cmd or .bat file: & | < > ^ % " or a new line. '
              "Leave them out (such as a version range in package.json instead).", file=sys.stderr, flush=True)
        return 2
    if inside(folder, Path(os.environ.get(HELD, ""))):
        return job(command)
    nonce = secrets.token_hex(8)
    # a check's identity is where its pass would be saved; None for any other job, or a tree that cannot save one
    log = saved_path(command)[1] if job is checked else None
    with gate(folder):
        queue = live(folder, "~")  # sorts after every ticket
        if log and any(f"\nsame {log.stem}" in text for _, text in queue):
            print("heavy: refused: this check is already queued or running. Not run: run it again when that one ends; it "
                  "shows the saved pass if there is one, else it runs:",
                  next(text for _, text in queue if f"\nsame {log.stem}" in text).splitlines()[0],
                  file=sys.stderr, flush=True)
            return 2
        number = quick_number(queue) if quick else None
        number = number or max((int(p.stem) for p in tickets(folder)), default=0) + STEP  # never 1: a quick job needs room below
        while (folder / f"{number:012d}.job").exists():  # such as a folder of that name
            number += 1
        mine = folder / f"{number:012d}.job"
        handle = open(mine, "a+b")
        if not lock(handle):
            handle.close()
            mine.unlink()
            stop(f"cannot lock this job's own ticket {mine}")
        # the job is this process's child: stopping this process alone would leave it running beside the next one (PS90)
        pid = os.getpid()
        tree = f"taskkill -PID {pid} -T -F" if os.name == "nt" else f"process {pid} and every process it started"
        # no arguments: they can hold a secret (PS90)
        handle.write(f"process {pid} since {time.strftime('%H:%M:%S')} in {os.getcwd()} "
                     f"(to stop it, stop its whole process tree: {tree})\nnonce {nonce}"
                     f"{f'{chr(10)}same {log.stem}' if log else ''}{f'{chr(10)}quick' if quick else ''}".encode("utf-8"))
        handle.flush()
    try:
        said = None
        while True:
            before = ahead(folder, mine)
            paused = (folder / "paused").exists()
            temp, spill = normal_temp(), spill_dir()
            held = paused or (quick and before and saving(folder, mine))
            drive = "" if held else choose(before, temp, spill)
            if drive:
                # the readings take a while: a pause or a change ahead since then means look again (PS90, M0759). Looked at
                # and marked started under one gate, so no quick job gets in between (card 905)
                with gate(folder):
                    if (before and (folder / "paused").exists()) or [t for _, t in live(folder, mine.name)] != before:
                        continue
                    # names the job a pass may be saved from; any other job empties it before it runs, see
                    # undisturbed() (M0759)
                    (folder / "alone").write_text(mine.name if not before and drive == "C" else "")
                    handle.write(f"\nstarted {int(time.time())} {drive}".encode("utf-8"))  # for the next in line
                    handle.flush()
                break
            first = before[0].splitlines()[0] if before and before[0] else ""
            state = "team pause" if paused else f"{len(before)} ahead, running: {first}"
            if state != said:
                print("heavy: waiting,", state, file=sys.stderr, flush=True)
                said = state
            time.sleep(POLL)
        print("heavy: start", time.strftime("%H:%M:%S"), file=sys.stderr, flush=True)
        env = {**os.environ, HELD: str(mine), NONCE: nonce}
        place = spill if drive == "D" else temp
        if place:
            env.update(TEMP=str(place), TMP=str(place))
        return job(command, env=env)
    finally:
        with gate(folder):
            handle.close()
            with contextlib.suppress(OSError):
                mine.unlink()


# A selftest job writes its name when it starts and "name." when it ends, and ends when go-<name> appears (PS90).
JOB = """import os, pathlib, sys, time
home, name = pathlib.Path(sys.argv[1]), sys.argv[2]
def say(text):
    with open(home / "order", "a") as log:
        log.write(text + " ")
(home / ("temp-" + name)).write_text(os.environ.get("TEMP", ""))
say(name)
end = time.time() + 60
while not (home / ("go-" + name)).exists() and time.time() < end:
    time.sleep(0.05)
say(name + ".")
"""


# The selftest's check: counts its runs in COUNT, and the file "mode" beside it says what goes wrong (card 845).
CHECK_JOB = """import os, pathlib, subprocess, sys, time
count = pathlib.Path(os.environ["COUNT"])
with open(count, "a") as log:
    log.write("x")
print("output of the check", flush=True)
mode = count.with_name("mode")
mode = mode.read_text() if mode.exists() else ""
if mode == "fail":
    sys.exit(1)
if mode == "hang":
    time.sleep(60)
if mode == "dirty":
    pathlib.Path("new.txt").write_text("x")
if mode == "ignored":
    pathlib.Path("local.env").write_text("changed")
if mode == "move":
    subprocess.check_call(["git", "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-qm", "moved", "--allow-empty"])
"""


def check_selftest(home: Path, env: dict, me: str, job, go, until) -> None:
    """A check is reused only for the same commit, command and environment on a clean tree, else it runs (card 845)."""
    repo, count = home / "repo", home / "count"
    env = {**env, "COUNT": str(count), "CLAUDE_CODE_SESSION_ID": "one"}
    command = [sys.executable, "-c", CHECK_JOB]

    def git(*args) -> str:
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test", *args], cwd=repo,
                              env=env, check=True, capture_output=True, text=True).stdout.strip()

    def commit() -> str:
        git("commit", "-qm", "next", "--allow-empty")
        return git("rev-parse", "HEAD")

    def runs() -> int:
        return len(count.read_text()) if count.exists() else 0

    def heavy(*args, how="check", cwd=repo, **more):
        return subprocess.run([sys.executable, me, how, *command, *args], cwd=cwd, env={**env, **more},
                              capture_output=True, text=True, timeout=60)

    def expect(ran: int, what: str, *args, code=0, **how):
        before = runs()
        done = heavy(*args, **how)
        assert (done.returncode, runs() - before) == (code, ran), \
            f"{what}: exit {done.returncode}, ran {runs() - before} times, not {ran}: {done.stderr}"
        return done

    def mode(text: str) -> None:
        (home / "mode").write_text(text)

    repo.mkdir()
    git("init", "-q")
    (repo / ".gitignore").write_text("local.env\nignored/\n")
    (repo / "tracked.txt").write_text("a\n")
    git("add", ".")
    first = commit()

    expect(1, "the first check")
    again = expect(0, "the same commit, command and environment")
    assert "output of the check" in again.stdout and first in again.stdout and "reused" in again.stderr, again
    expect(0, "another session", CLAUDE_CODE_SESSION_ID="two")
    expect(0, "another job's random value", CLAUDIA_HEAVY_NONCE=secrets.token_hex(8))
    expect(1, "another environment", NODE_ENV="other")
    expect(1, "a flag that changes what hooks do", CLAUDE_CODE_CHILD_SESSION="other")
    expect(1, "another command", "extra")
    expect(1, "run never reuses", how="run")

    (repo / "new.txt").write_text("x")
    expect(1, "an untracked file")
    expect(1, "still untracked")
    (repo / "new.txt").unlink()
    (repo / "tracked.txt").write_text("b\n")
    expect(1, "a changed file")
    (repo / "tracked.txt").write_text("a\n")
    expect(0, "clean again")
    for flag in ("assume-unchanged", "skip-worktree"):  # git status says nothing about a change to a flagged file
        git("update-index", "--" + flag, "tracked.txt")
        (repo / "tracked.txt").write_text("b\n")
        expect(1, f"a change hidden by {flag}")
        git("update-index", "--no-" + flag, "tracked.txt")
        (repo / "tracked.txt").write_text("a\n")
        commit()
        git("update-index", "--" + flag, "tracked.txt")
        (repo / "tracked.txt").write_text("b\n")
        expect(1, f"a new commit with a change hidden by {flag}")
        git("update-index", "--no-" + flag, "tracked.txt")
        (repo / "tracked.txt").write_text("a\n")
        expect(1, f"after a run with {flag}, which saves nothing")
    (repo / "local.env").write_text("A=1\n")
    expect(1, "a new ignored file")
    expect(0, "the same ignored file")
    (repo / "local.env").write_text("A=2\n")
    expect(1, "a changed ignored file")
    script = home / "outside.py"
    script.write_text("1\n")
    expect(1, "a file outside the tree", str(script))
    script.write_text("2\n")
    expect(1, "a changed file outside the tree", str(script))

    commit()
    expect(1, "a new commit")
    commit()
    mode("fail")
    expect(1, "a failing check", code=1)
    mode("")
    expect(1, "after a failed run")

    commit()
    mode("dirty")
    expect(1, "a check that dirties the tree")
    (repo / "new.txt").unlink()
    mode("")
    expect(1, "after a run that dirtied the tree")
    commit()
    kept = (repo / "local.env").read_text()
    mode("ignored")
    expect(1, "a check during which an ignored file changed")
    (repo / "local.env").write_text(kept)
    mode("")
    expect(1, "after an ignored file changed during the run")
    commit()
    log = Path(expect(1, "a check whose saved file is then blocked").stderr.split("saved output: ")[1].strip())
    log.unlink()
    log.mkdir()  # nothing can be saved over a folder, as over a file another check holds on Windows
    expect(1, "a passing check whose pass cannot be saved")
    start = commit()
    mode("move")
    expect(1, "a check during which HEAD moved")
    git("reset", "-q", "--hard", start)
    mode("")
    expect(1, "after HEAD moved during the run")

    commit()
    mode("hang")
    before = runs()
    stopped = subprocess.Popen([sys.executable, me, "check", *command], cwd=repo, env=env, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, start_new_session=True)
    until(lambda: runs() > before, "the hanging check did not start")
    if os.name == "nt":
        subprocess.run(["taskkill", "-PID", str(stopped.pid), "-T", "-F"], capture_output=True, check=True)
    else:
        os.killpg(stopped.pid, signal.SIGKILL)
    stopped.wait(30)
    mode("")
    expect(1, "after an interrupted run")

    for folder in (repo / "ignored", home / "plain"):  # neither can prove which commit it holds
        folder.mkdir()
        expect(1, f"{folder.name}: not the top of a work tree", cwd=folder)
        expect(1, f"{folder.name}: again", cwd=folder)

    commit()
    before = runs()
    blocker = job("l", 1)  # a name of its own: the test of jobs side by side uses i, j, k and m
    until(lambda: (home / "order").read_text().endswith("l "), "the blocker did not start")
    twins = [subprocess.Popen([sys.executable, me, "check", *command], cwd=repo, env=env, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL) for _ in range(2)]
    queue = home / ".claude" / "claudia-team-setup" / "heavy-queue"
    until(lambda: any(p.poll() is not None for p in twins), "the repeat of a waiting check was not turned away")
    go("l")
    assert blocker.wait(30) == 0 and sorted(p.wait(30) for p in twins) == [0, 2]
    assert runs() - before == 1, f"two queued identical checks ran {runs() - before} times"

    git("init", "-q", "sub")  # a submodule: its own flags and ignored files can hide a change, so nothing is reused
    (repo / "sub" / "inner.txt").write_text("a\n")
    git("-C", "sub", "add", ".")
    git("-C", "sub", "commit", "-qm", "inner")
    git("add", "sub")
    commit()
    expect(1, "a repository with a submodule")
    expect(1, "a repository with a submodule, again")
    git("config", "diff.ignoreSubmodules", "all")
    git("-C", "sub", "update-index", "--assume-unchanged", "inner.txt")
    (repo / "sub" / "inner.txt").write_text("b\n")
    expect(1, "a change hidden inside a submodule")


# The selftest's check of a commit: leaves a read-only file and a link to a folder outside, then says if it was edited (PS53).
COMMIT_JOB = """import os, pathlib
if os.name == "nt":
    import _winapi
    _winapi.CreateJunction(os.environ["KEPT"], "link")
else:
    os.symlink(os.environ["KEPT"], "link")
pathlib.Path("readonly").write_text("x")
os.chmod("readonly", 0o400)
print("ran the check", flush=True)
"""


def commit_selftest(home: Path, env: dict, me: str) -> None:
    """check --commit runs the commit, not the files here, on a copy it removes again (PS53)."""
    repo, made, kept, tree = home / "commit", home / "made", home / "kept", home / "tree"
    for folder in (repo, made, kept):
        folder.mkdir()
    (kept / "file").write_text("x")
    env = {**env, "KEPT": str(kept), "TMPDIR": str(made), "TEMP": str(made), "TMP": str(made)}

    def git(*args) -> str:
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test", *args], cwd=repo,
                              env=env, check=True, capture_output=True, text=True).stdout.strip()

    def commit(text: str) -> str:
        (repo / "job.py").write_text(text)
        git("add", "job.py")
        git("commit", "-qm", "next")
        return git("rev-parse", "HEAD")

    def expect(commit_id: str, path: str, code: int, ran: bool, what: str, cwd=repo):
        done = subprocess.run([sys.executable, me, "check", "--commit", commit_id, sys.executable, path], cwd=cwd,
                              env=env, capture_output=True, text=True, timeout=60)
        assert (done.returncode, "ran the check" in done.stdout) == (code, ran), f"{what}: {done}"
        assert not list(made.iterdir()), f"{what}: a folder was left"
        assert (kept / "file").exists(), f"{what}: the clean-up followed a link"
        return done

    git("init", "-q")
    passing = commit(COMMIT_JOB)
    (repo / "job.py").write_text("raise SystemExit(1)\n")
    done = expect(passing[:12], "job.py", 0, True, "a commit whose file was then edited")
    assert f"commit {passing} exit 0" in done.stdout, done
    failing = commit(COMMIT_JOB + "raise SystemExit(3)\n")
    assert f"commit {failing} exit 3" in expect(failing, "job.py", 3, True, "a failing commit").stdout
    git("worktree", "add", "-q", "--detach", str(tree))
    for path in (str(repo / "job.py"), "--x=" + str(repo / "job.py"), str(tree / "job.py"), str(repo)):
        expect(passing, path, 2, False, f"a path into the source: {path}")
    expect("no-such-commit", "job.py", 2, False, "a bad id")
    apart = home / "apart"  # its work tree is not in git's work tree list, as with a submodule
    git("clone", "-q", "--separate-git-dir", str(home / "apart.git"), str(repo), str(apart))
    expect("HEAD", str(apart / "job.py"), 2, False, "a path into a source kept apart from its git folder", cwd=apart)
    (repo / "job.py").write_text("print('ran the check')\n")
    plain = commit("print('ran the check')\n# saved\n")
    for _ in range(2):
        done = expect(plain, "job.py", 0, True, "a pass, then the saved one")
        assert f"commit {plain} exit 0" in done.stdout, done
    assert "reused" in done.stderr, done


# A heavy.py with faked readings and no wait or free-space floor, for the selftest of jobs side by side (PS90, M0759).
FAKED = """import json, sys
sys.path.insert(0, sys.argv.pop(1))
import heavy
got = json.loads(sys.argv.pop(1))
heavy.SETTLE, heavy.FLOOR, heavy.readings = 0, int(heavy.os.environ.pop("FLOOR", 0)), lambda *drives: got
heavy.main()
"""
# processor %, free MB, then busy % and waiting for each drive: every limit just passed (PS90, M0759)
FINE = [59, 6144, 59, 1.9, 49, 0.9]


# Passes only if its argument, a file here or TEMP, says "good" (or names the spill folder) when "read" appears (M0759).
SHARED_JOB = """import os, pathlib, sys, time
home, what = pathlib.Path(sys.argv[1]), sys.argv[2]
def wait(name):
    end = time.time() + 60
    while not (home / name).exists() and time.time() < end:
        time.sleep(0.05)
def say(text):
    with open(home / "shared-order", "a") as log:
        log.write(text + " ")
say("start")
wait("read")
good = "spill" in os.environ["TEMP"] if what == "TEMP" else pathlib.Path(what).read_text() == "good"
say("read")
wait("end")
sys.exit(not good)
"""


def shared_selftest(home: Path, env: dict, me: str, started: list, until) -> None:
    """A pass made beside another job, or on the spill folder, says nothing about a run on its own (M0759)."""
    repo, said = home / "shared", home / "shared-order"
    repo.mkdir()

    def git(*args) -> None:
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test", *args], cwd=repo, env=env,
                       check=True, capture_output=True)

    def start(got, *args, floor=0) -> subprocess.Popen:
        started.append(subprocess.Popen(
            [sys.executable, "-c", FAKED, str(Path(me).parent), json.dumps(got), *args], cwd=repo,
            env={**env, "FLOOR": str(floor)}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        return started[-1]

    def check(got, what: str, **how) -> subprocess.Popen:
        return start(got, "check", sys.executable, "-c", SHARED_JOB, str(home), what, **how)

    def count(word: str) -> int:
        return said.read_text().split().count(word) if said.exists() else 0

    def signs(*names) -> None:
        for name in ("read", "end"):
            (home / name).touch() if name in names else (home / name).unlink(missing_ok=True)

    def write(name: str, text: str) -> None:  # another job, in the second slot
        code = "import pathlib, sys; pathlib.Path(sys.argv[1]).write_text(sys.argv[2])"
        assert start(FINE, "run", sys.executable, "-c", code, name, text).wait(30) == 0

    git("init", "-q")
    (repo / ".gitignore").write_text("local.env\n")
    for name in ("tracked.txt", "local.env"):
        (repo / name).write_text("bad")
    git("add", ".")
    git("commit", "-qm", "bad")
    spill = [59, 6144, 90, 1.9, 49, 0.9]  # the first drive is busy

    signs("read", "end")
    assert check(FINE, "TEMP", floor=1 << 62).wait(30) == 0, "a check on the spill folder did not pass"
    assert check(FINE, "TEMP").wait(30) == 1, "a pass made alone on the spill folder was reused"

    signs()
    first = start(FINE, "run", sys.executable, "-c", SHARED_JOB, str(home), "tracked.txt")
    before = count("start")
    until(lambda: count("start") > before, "the job beside the check did not start")
    beside = check(spill, "TEMP")
    until(lambda: count("start") > before + 1, "the check beside it did not start")
    signs("read", "end")
    assert (first.wait(30), beside.wait(30)) == (1, 0)
    assert check(FINE, "TEMP").wait(30) == 1, "a pass made in the second slot was reused"

    for name in ("tracked.txt", "local.env"):
        signs()
        before = count("start"), count("read")
        judged = check(FINE, name)
        until(lambda: count("start") > before[0], "the check did not start")
        write(name, "good")
        signs("read")
        until(lambda: count("read") > before[1], "the check did not read")
        write(name, "bad")
        signs("read", "end")
        assert judged.wait(30) == 0
        assert check(FINE, name).wait(30) == 1, f"a pass was reused though a job beside it changed {name} and put it back"

    (repo / "tracked.txt").write_text("good")
    git("commit", "-qam", "good")
    before = count("start")
    for _ in range(2):
        assert check(FINE, "tracked.txt").wait(30) == 0
    assert count("start") == before + 1, "a pass made alone on the normal temp folder was not reused"


def quick_selftest(home: Path, me: str, until) -> None:
    """A quick job goes ahead of waiting ones, not of running ones, and never beside a run that can save (card 905)."""
    env, queue = own_home(home, "quick")
    home = Path(env["HOME"])
    (home / "local" / "Temp").mkdir(parents=True)
    (home / "spill").mkdir()
    (queue.parent / "heavy-spill-dir").write_text(str(home / "spill"))
    env["LOCALAPPDATA"] = str(home / "local")
    started = []

    def job(how: str, name: str, got=FINE) -> subprocess.Popen:
        before = len(list(queue.glob("*.job")))
        started.append(subprocess.Popen([sys.executable, "-c", FAKED, str(Path(me).parent), json.dumps(got), how,
                                         sys.executable, "-c", JOB, str(home), name], env=env, cwd=home,
                                        stderr=subprocess.DEVNULL))
        until(lambda: len(list(queue.glob("*.job"))) > before, f"job {name} got no ticket")
        return started[-1]

    def order() -> str:
        return (home / "order").read_text() if (home / "order").exists() else ""

    try:
        (queue / "paused").touch()  # on an empty queue there must still be room ahead of the first ticket
        for name in "xy":
            (home / ("go-" + name)).touch()
        empty = job("run", "x", [60, *FINE[1:]]), job("quick", "y")
        (queue / "paused").unlink()
        assert [p.wait(30) for p in empty] == [0, 0]
        assert [word for word in order().split() if "." not in word] == ["y", "x"], \
            f"a quick job did not go ahead of the first one queued: {order()!r}"
        (home / "order").unlink()
        holder = job("run", "a")
        until(lambda: "a" in order(), "the holder did not start")
        (queue / "paused").touch()  # so the long one only waits, whatever room there is
        long = job("run", "b", [60, *FINE[1:]])  # no room beside another job
        quick, second = job("quick", "q"), job("quick", "r")
        (queue / "paused").unlink()
        time.sleep(3 * POLL)
        assert order() == "a ", f"a job started beside a run that can still save its pass: {order()!r}"
        assert (queue / "alone").read_text() == f"{STEP:012d}.job", "the holder can no longer save its pass"
        for name in "aqrb":
            (home / ("go-" + name)).touch()
        assert [p.wait(30) for p in (holder, quick, second, long)] == [0, 0, 0, 0]
        assert [word for word in order().split() if "." not in word] == ["a", "q", "r", "b"], f"quick jobs did not go ahead: {order()!r}"
    finally:
        for process in started:
            process.kill()


def rule_selftest() -> None:
    """The start rule with faked readings (PS90, M0759)."""
    global readings, FLOOR
    real, floor = readings, FLOOR
    temp, spill = Path(tempfile.gettempdir()), Path(tempfile.gettempdir())
    old = f"a ticket\nstarted {int(time.time()) - SETTLE - 1} "

    def second(got, before=(old + "C",), spill=spill) -> str:
        global readings
        readings = lambda *drives: got
        return choose(list(before), temp, spill)

    def changed(at: int, value: float, busy: bool = False) -> list:
        got = list(FINE)
        got[at] = value
        if busy:
            got[2] = 60  # the first drive fails, so the second is asked
        return got

    try:
        FLOOR = 0
        assert choose([], temp, None) == "C", "nothing running did not start"
        assert second(None, before=()) == "C", "nothing running waited on readings"
        want = "C" if os.name == "nt" else ""
        assert second(FINE) == want, "a second job did not start with every limit passed"
        if os.name == "nt":
            assert second(None) == "", "unreadable readings let a second job start"
            assert second(FINE, spill=None) == "", "a second job without a spill folder"
            assert second(changed(0, 60)) == "", "processor limit"
            assert second(changed(1, 6143)) == "", "memory limit"
            assert second(changed(2, 60)) == "D", "busy first drive"
            assert second(changed(3, 2)) == "D", "waiting on the first drive"
            assert second(changed(4, 50, busy=True)) == "", "second drive busy limit"
            assert second(changed(5, 1, busy=True)) == "", "second drive waiting limit"
            assert second(changed(2, 60), before=(old + "D",)) == "", "two jobs on the second drive"
            assert second(FINE, before=(old + "C", old + "C")) == "C", "no third job with every limit passed"
            assert second(changed(2, 60), before=(old + "C", old + "C")) == "D", "a third job on the free second drive"
            new = f"a ticket\nstarted {int(time.time())} C"
            for pair in ((old + "C", old + "D"), (old + "D", old + "C")):
                assert second(changed(2, 60), before=pair) == "", "two jobs on the second drive, one of several"
                assert second(FINE, before=pair) == "C", "a job on the second drive blocked the first drive"
            for unready in ("a ticket with no start mark", new):  # still waiting, or not yet settled
                for before in ((unready,), (old + "C", unready), (unready, old + "C")):
                    assert second(FINE, before=before) == "", f"a job was judged beside {unready!r} in {before!r}"
            for at, value in ((0, 60), (1, 6143)):
                assert second(changed(at, value), before=(old + "C", old + "C")) == "", "a third job over a limit"
            FLOOR = 1 << 62
            assert second(FINE) == "", "a second job under the free-space floor"
            assert choose([], temp, spill) == "D" and choose([], temp, None) == "C", "low space: the first job's drive"
        header = '"(PDH-CSV 4.0)","a","b"\n'
        assert average(header + '"t","1","3"\n"t"," ","5"\n"t","3","5"\nExiting, please wait...\n', 2) == [2, 4]
        assert average(header, 2) is None and average('"t","1"\n', 2) is None, "a short answer was read"
    finally:
        readings, FLOOR = real, floor


def finished(me: str, env: dict, *args, seconds=30):
    """(exit code, stderr) of one heavy.py call, (None, "") if it did not end in time and was stopped."""
    try:
        done = subprocess.run([sys.executable, *args] if me is None else [sys.executable, me, *args], env=env,
                              cwd=env["HOME"], capture_output=True, text=True, timeout=seconds)
    except subprocess.TimeoutExpired:
        return None, ""
    return done.returncode, done.stderr


def own_home(home: Path, name: str):
    """A home of its own for one test: (environment, queue folder)."""
    mine = home / name
    queue = mine / ".claude" / "claudia-team-setup" / "heavy-queue"
    queue.mkdir(parents=True)
    env = {key: value for key, value in os.environ.items() if not key.startswith("CLAUDIA_HEAVY_")}
    return {**env, "HOME": str(mine), "USERPROFILE": str(mine)}, queue


# A job under a new ticket: the ticket holds its random value, and the variable an older heavy.py reads is still a file.
TICKET_JOB = """import os, pathlib, sys
ticket = pathlib.Path(os.environ["CLAUDIA_HEAVY_TICKET"])
sys.exit(not ticket.is_file() or ("\\nnonce " + os.environ.get("CLAUDIA_HEAVY_NONCE", "-")).encode() not in ticket.read_bytes())
"""


def ticket_selftest(home: Path, me: str) -> None:
    """A leftover CLAUDIA_HEAVY_TICKET with a reused number skips nothing; a job's own parent, old or new, does (card 850)."""
    env, queue = own_home(home, "nonce")
    ticket, value = queue / "000000000001.job", secrets.token_hex(8)
    new, old = f"process 1\nnonce {value}".encode(), b"process 1"
    (queue / "paused").touch()

    def skips(content: bytes, live=True, **variables) -> bool:
        """Whether a job given this ticket's path ran through the pause instead of queueing."""
        ticket.write_bytes(content)
        with open(ticket, "r+b") as handle:
            assert not live or lock(handle)
            child = subprocess.Popen([sys.executable, me, "run", sys.executable, "-c", "pass"], cwd=env["HOME"],
                                     env={**env, "CLAUDIA_HEAVY_TICKET": str(ticket), **variables},
                                     stderr=subprocess.PIPE, text=True)
            limit = threading.Timer(30, child.kill)  # a silent hang ends the read below instead of hanging the selftest
            limit.start()
            try:
                line = child.stderr.readline()  # a job inside a job says nothing
                assert line or child.wait(30) == 0, "a job said nothing and did not end well in time"
                return "waiting" not in line
            finally:
                limit.cancel()
                child.kill()
                child.wait(30)
                child.stderr.close()

    assert not skips(new), "a leftover variable without the ticket's value skipped the queue"
    assert not skips(new, CLAUDIA_HEAVY_NONCE=secrets.token_hex(8)), "another ticket's value skipped the queue"
    assert skips(new, CLAUDIA_HEAVY_NONCE=value), "a job inside a job queued behind its own parent"
    assert skips(old), "a job inside an older heavy.py's job queued behind its own parent"
    assert skips(old, CLAUDIA_HEAVY_NONCE=value), "a leftover value made a job queue behind its older parent"
    assert not skips(old, live=False), "a ticket nobody holds skipped the queue"
    (queue / "paused").unlink()
    assert finished(me, env, "run", sys.executable, "-c", TICKET_JOB)[0] == 0, "the ticket and the job's variables differ"


def stray_selftest(home: Path, me: str) -> None:
    """Only regular files with a 12 digit name are tickets (card 850)."""
    env, queue = own_home(home, "stray")
    for name in ("000000000000.job", "000000000001.job"):
        (queue / name).mkdir()
    assert finished(me, env, "run", sys.executable, "-c", "pass", seconds=20)[0] == 0, "a folder named like a ticket blocked"
    (queue / "note.job").write_text("x")
    code, err = finished(me, env, "run", sys.executable, "-c", "pass", seconds=20)
    assert code == 0, f"a stray .job file stopped the run: {err[-300:]}"


# A heavy.py on which locking one file fails as where locking is not supported (card 850).
UNLOCKABLE = """import errno, os, sys
sys.path.insert(0, sys.argv.pop(1))
import heavy
target = sys.argv.pop(1)
module, name = (heavy.msvcrt, "locking") if os.name == "nt" else (heavy.fcntl, "flock")
real = getattr(module, name)
def fail(handle, *args):
    fd = handle if isinstance(handle, int) else handle.fileno()
    if os.path.exists(target) and os.path.samestat(os.fstat(fd), os.stat(target)):
        raise OSError(errno.ENOLCK, "no locks here")
    return real(handle, *args)
setattr(module, name, fail)
heavy.main()
"""


def lock_selftest(home: Path, me: str) -> None:
    """A lock error that is not "busy" stops with a message: the gate, a job's own ticket, another's (card 850)."""
    for case, target in (("gate", "gate"), ("own", f"{STEP:012d}.job"), ("other", "000000000001.job")):
        env, queue = own_home(home, "lock-" + case)
        if case == "other":
            (queue / target).write_text("process 1")
        ran = Path(env["HOME"]) / "ran"
        code, err = finished(None, env, "-c", UNLOCKABLE, str(Path(me).parent), str(queue / target), "run",
                             sys.executable, "-c", "open('ran', 'w').close()", seconds=20)
        assert (code, ran.exists()) == (2, False) and "cannot lock" in err, \
            f"{case}: locking unsupported: exit {code}, ran {ran.exists()}: {err[-300:]}"


def selftest() -> None:
    rule_selftest()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        home, started = Path(tmp), []
        env = {**os.environ, "HOME": tmp, "USERPROFILE": tmp}
        folder, me = home / ".claude" / "claudia-team-setup" / "heavy-queue", str(Path(__file__).resolve())

        def heavy(*args, err=subprocess.DEVNULL) -> subprocess.Popen:
            started.append(subprocess.Popen([sys.executable, me, *args], env=env, cwd=tmp, stderr=err))
            return started[-1]

        def order() -> str:
            return (home / "order").read_text() if (home / "order").exists() else ""

        def until(true, what: str) -> None:
            end = time.time() + 20
            while not true():
                assert time.time() < end, f"{what}; order: {order()!r}"
                time.sleep(0.05)

        def job(name: str, queued: int, got=None, **how) -> subprocess.Popen:
            args = ["run", sys.executable, "-c", JOB, tmp, name]
            if got:
                started.append(subprocess.Popen(
                    [sys.executable, "-c", FAKED, str(Path(me).parent), json.dumps(got), *args], env=env, cwd=tmp, **how))
                process = started[-1]
            else:
                process = heavy(*args, **how)
            until(lambda: len(list(folder.glob("*.job"))) >= queued, f"job {name} got no ticket")
            return process

        def go(*names) -> None:
            for name in names:
                (home / ("go-" + name)).touch()

        try:
            first = job("a", 1)
            until(lambda: "a" in order(), "the first job did not start")
            second, third = job("b", 2), job("c", 3)
            go("c", "b")
            time.sleep(2 * POLL)
            assert order() == "a ", f"a job did not wait its turn: {order()!r}"
            go("a")
            assert [p.wait(30) for p in (first, second, third)] == [0, 0, 0]
            assert order() == "a a. b b. c c. ", f"not first come, first served: {order()!r}"

            holder = job("d", 1)
            until(lambda: "d" in order(), "the holder did not start")
            go("e")
            after = job("e", 2)
            holder.kill()
            holder.wait(30)
            until(lambda: "e." in order(), "a killed holder kept the queue")
            assert after.wait(30) == 0
            go("d")

            assert heavy("pause").wait(30) == 0
            go("f")
            held = job("f", 1)
            time.sleep(2 * POLL)
            assert "f" not in order() and held.poll() is None, f"a job started during the pause: {order()!r}"
            assert heavy("resume").wait(30) == 0
            assert held.wait(30) == 0 and "f." in order(), f"resume did not release the job: {order()!r}"

            assert heavy("run", sys.executable, "-c", "raise SystemExit(7)").wait(30) == 7, "exit code lost"
            inner = [sys.executable, me, "run", sys.executable, "-c", "raise SystemExit(3)"]
            assert heavy("run", *inner).wait(20) == 3, "a job inside a job waited for itself"
            if os.name == "nt":  # cmd.exe would reread these, so a batch file is not given them (PS90)
                (home / "t.cmd").write_text("@exit /b 0\n")
                batch = str(home / "t.cmd")
                for bad in ("a@^1.2", "pkg@>=1.2", "x&echo.>INJECTED", "a|b", "<a", "%PATH%", 'a"b', "a\nb"):
                    assert heavy("run", batch, bad).wait(30) == 2, f"a batch file was given {bad!r}"
                assert not (home / "INJECTED").exists(), "an argument ran as a second command"
                assert heavy("run", batch, "install", "a@1.2").wait(30) == 0, "a plain batch call was refused"
            same = "import sys; sys.exit(sys.argv[1] != 'a^&b')"
            assert heavy("run", sys.executable, "-c", same, "a^&b").wait(30) == 0, "a program's argument changed"

            stuck = job("g", 1)  # the waiting line must say how to stop all of it (PS90)
            until(lambda: "g" in order(), "the stuck job did not start")
            go("h")
            with open(home / "h.err", "w") as err:
                queued = job("h", 2, err=err)
            until(lambda: "waiting" in (home / "h.err").read_text(), "no waiting line")
            line = (home / "h.err").read_text()
            assert "whole process tree" in line, f"the waiting line does not say to stop the whole tree: {line!r}"
            if os.name == "nt":
                stop = re.search(r"taskkill -PID (\d+) -T -F", line)
                assert stop, f"no tree stop command in: {line!r}"
                assert subprocess.run(stop.group(0).split(), capture_output=True).returncode == 0, "the stop command failed"
                assert stuck.wait(30) != 0 and queued.wait(30) == 0
                go("g")
                time.sleep(2 * POLL)
                assert "g." not in order(), "the stuck job went on after the stop"
            else:
                go("g")
                assert stuck.wait(30) == 0 and queued.wait(30) == 0
            check_selftest(home, env, me, job, go, until)
            commit_selftest(home, env, me)
            quick_selftest(home, me, until)
            for test in (ticket_selftest, stray_selftest, lock_selftest):
                test(home, me)
            assert not list(folder.glob("*.job")), "tickets left behind"

            if os.name == "nt":  # several at once, each with its own TEMP (PS90, M0759, M0766)
                (home / "local" / "Temp").mkdir(parents=True)
                (home / "spill").mkdir()
                (folder.parent / "heavy-spill-dir").write_text(str(home / "spill") + "\n")
                env["LOCALAPPDATA"] = str(home / "local")
                one = job("i", 1, got=FINE)
                until(lambda: "i" in order(), "the first of two did not start")
                two = job("j", 2, got=[59, 6144, 90, 1.9, 49, 0.9])
                until(lambda: "j" in order(), "no second job beside the first")
                assert heavy("pause").wait(30) == 0
                three = job("k", 3, got=FINE)
                time.sleep(2 * POLL)
                assert "k" not in order(), f"a job started during the pause: {order()!r}"
                assert heavy("resume").wait(30) == 0
                until(lambda: "k" in order(), "no third job beside two")
                assert "i." not in order() and "j." not in order(), f"the third job waited: {order()!r}"
                four = job("m", 4, got=[60, *FINE[1:]])  # no room: it waits until none runs
                go("i", "k")
                assert one.wait(30) == 0 and three.wait(30) == 0
                time.sleep(2 * POLL)
                assert "m" not in order(), f"a job started without room: {order()!r}"
                go("j", "m")
                assert two.wait(30) == 0 and four.wait(30) == 0
                places = [(home / f"temp-{name}").read_text() for name in "ijkm"]
                first_drive = str(home / "local" / "Temp")
                wanted = [first_drive, str(home / "spill"), first_drive, first_drive]
                assert places == wanted, f"wrong TEMP: {places}"
                shared_selftest(home, env, me, started, until)
        finally:
            for process in started:
                process.kill()
    print("heavy selftest ok")


def main() -> None:
    args = sys.argv[1:]
    if args[:1] == ["run"] and args[1:]:
        sys.exit(run(args[1:]))
    if args[:1] == ["quick"] and args[1:]:
        sys.exit(run(args[1:], quick=True))
    if args[:2] == ["check", "--commit"] and args[3:]:
        sys.exit(check_commit(args[2], args[3:]))
    if args[:1] == ["check"] and args[1:] and args[1] != "--commit":
        sys.exit(check(args[1:]))
    if args == ["pause"]:
        (queue_dir() / "paused").touch()
        print("heavy: paused, no job starts until resume")
    elif args == ["resume"]:
        (queue_dir() / "paused").unlink(missing_ok=True)
        print("heavy: resumed")
    elif args == ["selftest"]:
        selftest()
    else:
        sys.exit("usage: heavy.py run|quick|check <command> [args...] | check --commit <id> <command> [args...] | pause | resume | selftest")


if __name__ == "__main__":
    main()
