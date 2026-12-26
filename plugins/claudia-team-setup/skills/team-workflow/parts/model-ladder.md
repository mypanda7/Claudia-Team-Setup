# Team workflow part: higher models after a wrong answer or a failure

## Wrong answer, higher model
When the owner says an output is incorrect, it is raised to a higher model, Opus; if Opus fails and the owner
says it failed again, Fable is asked automatically (owner, 2026-12-11, P148).
- The redo is a sub-agent, an `Agent` call with `model: "opus"` or `model: "fable"`, started with no question
  first; asking the advisor is not the redo (P148).
- An output Opus made is retried on Opus once, and goes to Fable only when the owner says it is wrong again
  (owner, 2026-12-11, P148). That retry is not repeated: a rejected redo goes to Fable even when Opus made it
  (P148).
- So the first "wrong" on an output goes to Opus and the next one to Fable, whatever model the session runs
  on; when a Fable output is wrong, say there is no higher model and ask what to change (P148).
- The session that made the output, or started the agent that made it, does the redo; a session told about
  another session's output sends that session the owner's words and which output they mean, with its file or
  commit where it has one (P148).
- The brief holds the task, the rejected output and the owner's words on what is wrong, since the agent sees
  nothing else (P148).
- The agent does the work itself, whatever the role's usual model is, without sending it to the gateway first;
  where the work has a record, its `GATEWAY:` line cites a free-model review of the redo, but an audit and work
  that is not delegable never go to a free model (P148).
- The redo has the session's own limits: it changes only what the session may change and does only work the
  session may do, and what needs the owner's 1, QA or an audit still needs it; fixing work already assigned
  needs no new brief (P148).
- The session checks the answer like any sub-agent's result, then shows it and says which model made it (P148).
- A QA FAIL or another agent's verdict does not start this, and the step up after a FAIL in a build brief
  stays as it is (P148).

## Failure, retry, higher model
When a session, agent or sub-agent meets a failure, it understands the error and retries; if the error is not
resolved it goes up one model for another cycle, then higher again, and its last resort is more effort on the
highest model (owner, 2026-12-12, P151).
- A failure is an error that stops the work: a failed command, tool call, test run or agent run. These are
  not failures here: a QA or audit finding (a failed test case or a FAIL verdict), which goes back to the
  builder as before; a guard stop or refused access, which stay as their rules say; and a piece waiting for
  the owner's answer (P151).
- A cycle is: read the error, find its cause, change what it points to, try again. The first cycle runs on
  the model that met the failure (P151).
- Each next cycle runs one model up the ladder haiku, sonnet, opus, fable; a session or agent already on
  fable stays there (P151). The last resort is more effort on the highest model (owner, 2026-12-12, P151); fable is that model (P151), and the
  effort goes up one level per cycle from where it ran (low, medium, high, xhigh, max) (P151). When fable at `max` still fails, the task stops:
  the session records every cycle, reports the error to the owner as a report, not a question, and goes on
  with its next task (P151).
- A sub-agent that cannot resolve its failure after its own cycle reports FAILED with the error and what it
  tried (BLOCKED stays for a decision that waits for the owner); its session reruns it with `model` one rung up and, on fable, `effort` raised: this rule is the
  instruction that lets a session set `effort` (P151). A session's own failing work goes to a sub-agent on
  the next rung, as in the P148 redo (P151).
- The brief holds the task, the error and what was tried (P151). No question to the owner comes first, and
  the record names each cycle's model, effort and error (P151).
- `fable` at `max` effort is only the last step of this ladder, never the starting choice for a build (owner, 2026-12-25, PS86).
- A failed gateway launch follows the gateway rules first (a retry, another model); this ladder starts when
  those are used up (P151). Each role's own limits stay (P151).
- Every session and agent applies this ladder and the redo of "Wrong answer, higher model" on its own, without
  being told (owner, 2026-12-14, P200).
- Attempts at one piece of work are counted (P200): the first run is attempt 1; its retry, or the first fix after
  a QA or audit FAIL, is attempt 2 and may stay on the same model; attempt 3 and each later one run higher than the
  failed attempt ran (P200). A QA or audit FAIL stays outside the failure cycle above (P151); this count is how a
  piece that keeps failing goes up (P200). An owner's "wrong" follows P148, not this count, and its `MODEL:` line
  names no attempt (P200).
- The fix task written after a FAIL, or the brief of a rerun, names the attempt number and, from attempt 3, the
  model it runs on (P200).
- From attempt 2 the result says so on its `MODEL:` line: `MODEL: <model> (<Name> session), attempt <n> after
  <model the failed attempt ran on>`, each model one of haiku, sonnet, opus, fable, with the effort after each
  `fable`, such as `fable xhigh` (P200).
- The records check only warns (PS22) on an attempt 3 or later whose model is not higher on the ladder (on fable, not at
  a higher effort), an attempt it cannot read, and a result whose attempt numbers are lower than QA's verdict lines
  show. It counts one failed round per QA run, not per verdict line (owner, 2026-12-14). A failed run is a `QA: FAIL`
  line under `## QA`: `RE-TEST` lines add nothing, but a section with no `QA:` line and a failed `RE-TEST` line is
  one failed run, and a last verdict line that is a PASS, of either kind, adds the attempt it judged (P204), except
  that passing the same build after a brief change adds no try (owner, 2026-12-22). The PASS adds nothing when the
  last `QA:` line is a PASS and every passing `RE-TEST` line below it names only commits that `RE-TEST` lines above
  it failed; a `RE-TEST` line naming two or more commits counts every one of them (PS7). The old two-file
  `qa-<piece>.md` counts every FAIL line (P204). After the second failed run the next attempt is 3 or later (P204).
- Permanent level changes are apart from the attempt count and the one-task ladder above, which are unchanged
  (P207). An agent that makes 3 mistakes in a row, its work failed by QA or the audit or called wrong by the
  owner, is raised for good (owner, 2026-12-14, P207).
- An agent that has performed very well may be tried on a lower level, after 10 clean tasks (owner, 2026-12-14,
  P207). The 10 are in a row, and one mistake at the lower level sends it straight back up (P207).
- A permanent change adjusts the effort before the model (owner, 2026-12-14, P207), raising and lowering alike
  (P207).
- The `auditor`, `architect`, `devops` and `security` agents stay on Opus (owner, 2026-12-14, P207), unless the
  owner says otherwise (P207).
- Each permanent change is recorded as one `model-selection` memory line, which the Tech Lead reads before it
  names a model; this rule also lets a session set that agent's `effort`, and the Tech Lead's model floors still
  hold (P207).
