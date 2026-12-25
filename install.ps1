# Install claudia-team-setup into the current project folder, then ask the setup question.
# Runs only two commands: `claude plugin marketplace add` (skipped when already added) and
# `claude plugin install claudia-team-setup@claudia-team-setup --scope local`. Writes nothing else.
# Usage, from the project folder: powershell -ExecutionPolicy Bypass -File install.ps1 [-WhatIf]
param([switch]$WhatIf)

$Marketplace = "mypanda7/Claudia-Team-Setup"
$Plugin = "claudia-team-setup@claudia-team-setup"

function Invoke-Step([string[]]$CommandArgs, [string]$Failure) {
    if ($WhatIf) {
        Write-Output ("[what-if] claude " + ($CommandArgs -join " "))
        return
    }
    & claude @CommandArgs
    if ($LASTEXITCODE -ne 0) {
        # throw, not exit: exit would close a console that ran this through iex.
        throw "install failed: $Failure"
    }
}

if (-not $WhatIf -and -not (Get-Command claude -ErrorAction SilentlyContinue)) {
    throw "install failed: the claude command was not found. Install Claude Code first."
}

# "Already added" means a marketplace NAMED claudia-team-setup, whatever its source; never re-add or replace it.
$ours = $null
if (-not $WhatIf) {
    try {
        $ours = (& claude plugin marketplace list --json 2>$null | Out-String | ConvertFrom-Json) |
            Where-Object { $_.name -eq "claudia-team-setup" } | Select-Object -First 1
    } catch { $ours = $null }
}
if ($ours) {
    $source = @($ours.repo, $ours.url, $ours.path) | Where-Object { $_ } | Select-Object -First 1
    if ($source -eq $Marketplace) {
        Write-Output "Marketplace claudia-team-setup is already added."
    } else {
        if (-not $source) { $source = "another source" }
        Write-Output "Marketplace claudia-team-setup is already added from $source; using that source."
    }
} else {
    Invoke-Step @("plugin", "marketplace", "add", $Marketplace) "could not add the marketplace $Marketplace."
}

Invoke-Step @("plugin", "install", $Plugin, "--scope", "local") "could not install $Plugin in this folder."

Write-Output "claudia-team-setup installed successfully."
Write-Output "Create the AI Tech Lead session (and all six sub sessions under it when the setup finishes), the AI Advisory Committee session (with its Legal Team, GTM, Researcher and The Council), the AI Sales Manager session (with its five Sales sub sessions), the AI Project Manager session and install the companion plugins? 1 = yes (recommended), 0 = no."
Write-Output "Claude, if you ran this: first greet the owner warmly and introduce yourself as their claudia-team-setup with a short note on what you do and that they can ask you anything (P177), then ask the owner that question now, once. If the session has, or can load, a question dialog (in Claude Code: AskUserQuestion), use buttons `"Set up now (Recommended)`" (= 1) and `"Not now`" (= 0); a dismissed dialog = Set up now (the default). Only if the dialog can't be shown, ask as text ending 1 = yes (recommended), 0 = no. On 1, on the owner's turn, follow commands/start-team.md from the installed plugin folder (see claude plugin list): it creates the AI Tech Lead, AI Advisory Committee and AI Project Manager sessions (P232), and the setup finishes inside the Tech Lead after one reply there (all six sub sessions start there when it finishes); in the terminal CLI, say the sessions need the desktop app."
Write-Output "On 0 (Not now), nothing more: the plugin asks again in the next session."
