# The same team on another machine

The team travels with this plugin. Your project travels with its own repository. This page is the order to set a
new machine up in.

## 1. Install the tools

- The Claude desktop app, signed in. The team's sessions need it; the terminal CLI has no session tools.
- Git, and Python 3.9 or newer.
- GitHub CLI (`gh`), signed in, if your projects use GitHub.
- Node.js, if your project uses it. The `modern-web-guidance` and `playwright` companions run `npx`; `playwright` may need a one-time browser install the first time it is used.
- Optional: graphify (`python -m pip install --user graphifyy`). Setup installs it when it is missing.

## 2. Get your project

Clone or copy your project folder. Its `CLAUDE.md` carries your project's own rules and team lines.

## 3. Install the plugin

In the project folder, follow [Install](../README.md#install) in the README, then
[After installing](../README.md#after-installing-for-claude-when-it-ran-the-install). Setup starts the team's
sessions, the Sales sessions included, and installs the companion plugins this marketplace lists
(`ui-ux-pro-max`, `humanizer`, `ponytail`, `modern-web-guidance`, `playwright`). A step the app refuses comes back as a card
or a question to click. The Sales set needs two owner actions: start the AI Sales Manager, then send a first
message in its session before it starts its five Sales sessions.

Other plugins you like, such as `caveman`, are optional: install them from their own marketplaces.

## 4. Your user CLAUDE.md (optional)

So that a session which installs the plugin asks the setup question straight away, add this to your user-level
`CLAUDE.md` (in the `.claude` folder of your home folder):

```markdown
# claudia-team-setup plugin: ask the setup question after installing

After installing or updating the `claudia-team-setup` plugin in a project, in the same session and before
anything else, follow "After installing" in the plugin's README.
```

## 5. Outside models (optional)

The team can hand text work to free models through FreeLLMAPI
(<https://github.com/tashfeenahmed/freellmapi>). Install it yourself, add your provider keys in its dashboard,
save its unified key as the user environment variable `FREELLMAPI_API_KEY` (never paste it into a chat), and
set it to start with your computer. Setup then finds it and proposes the `CLAUDE.md` section.

## 6. Claudia

Claudia is the team's local page (`team-hub` skill). To have it restart by itself, say yes when a session asks
to run `hub.py ensure-task install` (Windows only).

The page with chat and questions travels with the plugin, already built (`skills/team-hub/page-dist/`): no build, and
none after an update. "Update Claudia" in the page's picture menu updates the plugin and switches to the newest page.
`node <plugin>/skills/team-hub/page/overlay/build.mjs --project <your project folder>` still builds a local page for one
project, with Node.js and npm installed, which is served instead while it is there. With neither page, Claudia serves its
built-in page, which has no chat and takes no questions; sessions then ask you in their own windows.

## 7. App settings

Set these in the desktop app if you want the team to keep working the way it did: keep the computer awake,
Remote Control for new sessions, and auto-archive of old sessions (7 days).

Remote Control has a cost: a chat with it on cannot clear itself until it is switched off, and the app may block that switch or
ask you first. Until then the chat keeps growing and uses more tokens (PS67).

To let team chats clear themselves, add `"mcp__ccd_session_mgmt__clear_session"` yourself to the `permissions.allow` list in
`~/.claude/settings.json`, as [After installing](../README.md#after-installing-for-claude-when-it-ran-the-install)
says. Do it on each machine: a project that already has a `Chat clears:` line in its `CLAUDE.md` is not asked again (PS67).

## 8. Project lines in CLAUDE.md

These lines switch team behaviour on. Add only the ones you want; the `team-workflow` and `team-hub` skills describe them.

```
TEAM REPO CLONE: <path to your clone of the team repository>
Setup changes: automatic, straight to main
Pushes: only on the owner's command
Setup repair: allowed
Sub sessions: bypass
Developer platforms: fullstack, android, apple
Push to Prod button: on
```

## What does not travel

Chat history, sales leads, display pictures, keys and passwords stay on the old machine, and so does
`~/.claude/settings.json` with the clearing line of step 7. Project
files kept out of git, such as `.env` files, you copy yourself. The task board lives in the project's `.handoff`
folder, so it travels with that folder.
