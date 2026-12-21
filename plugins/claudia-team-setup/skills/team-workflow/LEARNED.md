# Learned rules

Rules the team picked up while working, each approved by the owner (1) before it was added.
One line per rule, newest last, in generic words: no project, person, address or secret.
They rank below the owner's words and the project's CLAUDE.md, and above the agent files' defaults.

The main session reads this file when it loads the team-workflow skill and puts the lines for an
agent (and the `all` lines) into that agent's brief.

Format: `- YYYY-MM-DD [agent | all]: <the rule>`
- 2026-12-03 [tech-lead]: Before an audit is sent, the records check rejects a build result file that is untracked, lacks a GATEWAY or MODEL line, or lacks a quote of its test failing without the fix.
- 2026-12-03 [executor]: A build piece that adds new copy or legal wording cites the owner's approving answer in its result file before it commits.
- 2026-12-03 [all]: The records check before an audit also rejects a design brief, proposal or plan that a result file names, that is on disk, but that git does not track (owner, 2026-12-03: "on disk only").
