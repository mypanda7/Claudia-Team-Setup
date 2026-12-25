#!/usr/bin/env python3
"""The one queue for heavy jobs (installs, full checks, Android builds), shared by every session on this machine (PS90).

  heavy.py run <command> [args...]   wait for your turn, run it, exit with its code
  heavy.py pause | resume            the team pause: no job starts while it is on; a running one finishes
  heavy.py selftest

A job is a numbered ticket file that its own process keeps locked. The lowest locked ticket has the turn (first come,
first served), and the lock goes when the process ends, however it ends (PS90).
shortcut: a hung job holds the queue until it is reported and stopped, and a heavy.py killed on its own leaves its
command running while the next one starts; add a time limit or a process group if either happens (PS90).
"""
import contextlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HELD = "CLAUDIA_HEAVY_TICKET"  # set for the job, so a heavy.py inside it does not wait for itself (PS90)
POLL = 1.0
CMD_UNSAFE = set('&|<>^%"\r\n')
FAR = 1 << 30  # Windows locks bytes against readers too: lock one far past the text (PS90)

if os.name == "nt":
    import msvcrt

    def lock(handle, how=msvcrt.LK_NBLCK) -> bool:
        handle.seek(FAR)
        try:
            msvcrt.locking(handle.fileno(), how, 1)
            return True
        except OSError:
            return False

    def unlock(handle) -> None:
        lock(handle, msvcrt.LK_UNLCK)
else:
    import fcntl

    def lock(handle, how=fcntl.LOCK_EX | fcntl.LOCK_NB) -> bool:
        try:
            fcntl.flock(handle, how)
            return True
        except OSError:
            return False

    def unlock(handle) -> None:
        lock(handle, fcntl.LOCK_UN)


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


def ahead(folder: Path, mine: Path) -> list:
    """What the live tickets before mine say; an unlocked one belongs to a process that is gone, and is removed (PS90)."""
    live = []
    with gate(folder):
        for other in sorted(folder.glob("*.job")):
            if other.name >= mine.name:
                break
            try:
                with open(other, "r+b") as handle:
                    if not lock(handle):
                        handle.seek(0)
                        live.append(handle.read().decode("utf-8", "replace"))
                        continue
                    unlock(handle)
                other.unlink()
            except FileNotFoundError:
                pass
            except OSError:  # cannot tell whether it is alive: wait for it (PS90)
                live.append(f"ticket {other.name}, which cannot be opened or removed")
    return live


def run(command: list) -> int:
    folder = queue_dir()
    command = [shutil.which(command[0]) or command[0], *command[1:]]  # npm is npm.cmd on Windows (PS90)
    # Windows runs a batch file through cmd.exe, which reads the arguments again: ^ is lost and & starts a command (PS90)
    batch = os.name == "nt" and command[0].rstrip(". ").lower().endswith((".cmd", ".bat"))
    if batch and any(CMD_UNSAFE & set(arg) for arg in command[1:]):
        print('heavy: refused: cmd.exe would change these in an argument of a .cmd or .bat file: & | < > ^ % " or a new line. '
              "Leave them out (such as a version range in package.json instead).", file=sys.stderr, flush=True)
        return 2
    held = Path(os.environ.get(HELD, ""))
    if held.parent == folder and held.is_file():
        return subprocess.call(command)
    with gate(folder):
        number = max((int(p.stem) for p in folder.glob("*.job")), default=0) + 1
        mine = folder / f"{number:012d}.job"
        handle = open(mine, "a+b")
        lock(handle)
        # the job is this process's child: stopping this process alone would leave it running beside the next one (PS90)
        pid = os.getpid()
        tree = f"taskkill -PID {pid} -T -F" if os.name == "nt" else f"process {pid} and every process it started"
        # no arguments: they can hold a secret (PS90)
        handle.write(f"process {pid} since {time.strftime('%H:%M:%S')} in {os.getcwd()} "
                     f"(to stop it, stop its whole process tree: {tree})".encode("utf-8"))
        handle.flush()
    try:
        said = None
        while True:
            before = ahead(folder, mine)
            paused = (folder / "paused").exists()
            if not before and not paused:
                break
            state = "team pause" if paused else f"{len(before)} ahead, running: {before[0]}"
            if state != said:
                print("heavy: waiting,", state, file=sys.stderr, flush=True)
                said = state
            time.sleep(POLL)
        print("heavy: start", time.strftime("%H:%M:%S"), file=sys.stderr, flush=True)
        return subprocess.call(command, env={**os.environ, HELD: str(mine)})
    finally:
        with gate(folder):
            handle.close()
            with contextlib.suppress(OSError):
                mine.unlink()


# A selftest job writes its name when it starts and "name." when it ends, and ends when go-<name> appears (PS90).
JOB = """import pathlib, sys, time
home, name = pathlib.Path(sys.argv[1]), sys.argv[2]
def say(text):
    with open(home / "order", "a") as log:
        log.write(text + " ")
say(name)
end = time.time() + 60
while not (home / ("go-" + name)).exists() and time.time() < end:
    time.sleep(0.05)
say(name + ".")
"""


def selftest() -> None:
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

        def job(name: str, queued: int, **how) -> subprocess.Popen:
            process = heavy("run", sys.executable, "-c", JOB, tmp, name, **how)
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
            assert not list(folder.glob("*.job")), "tickets left behind"
        finally:
            for process in started:
                process.kill()
    print("heavy selftest ok")


def main() -> None:
    args = sys.argv[1:]
    if args[:1] == ["run"] and args[1:]:
        sys.exit(run(args[1:]))
    if args == ["pause"]:
        (queue_dir() / "paused").touch()
        print("heavy: paused, no job starts until resume")
    elif args == ["resume"]:
        (queue_dir() / "paused").unlink(missing_ok=True)
        print("heavy: resumed")
    elif args == ["selftest"]:
        selftest()
    else:
        sys.exit("usage: heavy.py run <command> [args...] | pause | resume | selftest")


if __name__ == "__main__":
    main()
