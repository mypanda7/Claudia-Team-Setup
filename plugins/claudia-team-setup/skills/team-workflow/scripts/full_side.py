# The full check of one commit of the setup repo: exports it twice under <out> and runs each selftest step there, the hub
# selftest beside the other steps, then the heavy.py selftest alone. One log per step, <out>/stepNN.log.
# Usage: full_side.py <repo> <commit> <out, with no a/ or b/ in it yet> [step numbers]
# No numbers: every step, last line "FULL <commit>: ...". Numbers: only those, last line "PART <commit>: ..." (never FULL).
import io, os, subprocess, sys, tarfile, tempfile, threading, time
from pathlib import Path

repo, sha, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
w = "skills/team-workflow/scripts/"
steps = [(w + "team.py", ["records", "selftest"]), (w + "team.py", ["git", "selftest"]),
         (w + "team.py", ["loadout", "selftest"]), (w + "team.py", ["conversations", "selftest"]),
         ("hooks/notes.py", ["selftest"]), ("hooks/clear-gate.py", ["selftest"]), ("hooks/answered-gate.py", ["selftest"]),
         ("hooks/split-ask.py", ["selftest"]), ("hooks/scan-gate.py", ["selftest"]), ("hooks/version-sync.py", ["--selftest"]),
         ("hooks/old-names-selftest.py", ["selftest"]), (w + "gateway.py", ["selftest"]), (w + "heavy.py", ["selftest"]),
         ("skills/super-project-manager/scripts/side_by_side.py", ["selftest"]),
         ("skills/team-hub/scripts/hub.py", ["selftest"]),
         (w + "team.py", ["board", "selftest"]), (w + "qa_sheet.py", ["selftest"]),
         ("skills/super-project-manager/scripts/pm_status.py", ["selftest"])]
data = subprocess.run(["git", "-C", repo, "archive", sha], capture_output=True, check=True).stdout
results = {}
asked = [int(a) for a in sys.argv[4:]]
if len(set(asked)) != len(asked) or not all(1 <= n <= len(steps) for n in asked):
    sys.exit(f"step numbers are 1 to {len(steps)}, each once")


def group(numbers, tree, env):
    for n in numbers:
        script, args = steps[n - 1]
        start = time.time()
        with open(out / f"step{n:02d}.log", "wb") as log:
            try:
                code = subprocess.run([sys.executable, "-B", str(tree / "plugins" / "claudia-team-setup" / script), *args],
                                      cwd=tree, env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                      timeout=2400).returncode
            except subprocess.TimeoutExpired:
                code = "timeout"
        results[n] = code
        # one write per line, so the two groups cannot mix their lines
        print(f"step{n:02d} exit {code} {time.time() - start:6.0f}s {Path(script).name} {' '.join(args)}\n",
              end="", flush=True)


numbers = sorted(asked) or range(1, len(steps) + 1)
hub = [n for n in numbers if steps[n - 1][0].endswith("/hub.py")]
last = [n for n in numbers if steps[n - 1][0].endswith("/heavy.py")]
rest = [n for n in numbers if n not in hub + last]
# under the TEMP this job was given; short names because of the Windows path limit
with tempfile.TemporaryDirectory(prefix="s", ignore_cleanup_errors=True) as root:
    lanes = {}
    for name in "ab":
        tree, temp = out / name, Path(root, name)
        tree.mkdir(parents=True)
        tarfile.open(fileobj=io.BytesIO(data)).extractall(tree)
        temp.mkdir()  # a TEMP that does not exist is silently replaced by another folder
        env = dict(os.environ, PYTHONUTF8="1", TEMP=str(temp), TMP=str(temp), TEAM_HUB_STATE_DIR=str(temp) + "h")
        env.pop("TEAM_SELFTEST_PART", None)  # a step is never narrowed from outside
        if "TMPDIR" in env:  # Python reads it before TEMP
            env["TMPDIR"] = str(temp)
        lanes[name] = tree, env
    print(f"temp {root}", flush=True)
    begin = time.time()
    threads = [threading.Thread(target=group, args=(hub, *lanes["a"])),
               threading.Thread(target=group, args=(rest, *lanes["b"]))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    group(last, *lanes["b"])
# a crashed group leaves steps without a result, and those count as failed
for n in numbers:
    if n not in results:
        print(f"step{n:02d} did not run", flush=True)
bad = sum(results.get(n) != 0 for n in numbers)
print(f"wall {time.time() - begin:.0f}s", flush=True)
print(f"{'PART' if asked else 'FULL'} {sha}: {'FAILED ' + str(bad) if bad else 'ALL PASSED'} of {len(numbers)}", flush=True)
sys.exit(1 if bad else 0)
