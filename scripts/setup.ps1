<#
.SYNOPSIS
    Installs the recommended development tools on Windows with winget.
.DESCRIPTION
    Tools that are already installed are skipped. Shell profiles are not changed.
    See docs/tools.md for what each tool is for.
.PARAMETER DryRun
    Show what would be installed without installing anything.
.EXAMPLE
    .\scripts\setup.ps1 -DryRun
#>
[CmdletBinding()]
param(
    [switch]$DryRun
)

# Keep this file ASCII only: Windows PowerShell 5.1 misreads UTF-8 without a BOM.

$tools = @(
    @{ Command = 'gh';      Id = 'GitHub.cli' }
    @{ Command = 'ghq';     Id = 'x-motemen.ghq' }
    @{ Command = 'fzf';     Id = 'junegunn.fzf' }
    @{ Command = 'lazygit'; Id = 'JesseDuffield.lazygit' }
    # Worktrunk is checked as git-wt because Windows Terminal already owns wt.
    @{ Command = 'git-wt';  Id = 'max-sixty.worktrunk' }
)

# winget exit codes that mean the package is already there:
# no applicable upgrade (0x8A15002B) and already installed (0x8A150061).
$alreadyInstalled = @(-1978335189, -1978335135)

function Test-Tool([string]$Name) {
    return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

if (-not (Test-Tool 'winget')) {
    Write-Host 'winget was not found. Install "App Installer" from the Microsoft Store, then run this script again.'
    exit 1
}

$failed = @()

foreach ($tool in $tools) {
    if (Test-Tool $tool.Command) {
        Write-Host "[skip]    $($tool.Command) is already installed"
        continue
    }

    if ($DryRun) {
        Write-Host "[dry-run] winget install --id $($tool.Id) --exact --source winget --no-upgrade"
        continue
    }

    Write-Host "[install] $($tool.Id)"
    winget install --id $tool.Id --exact --source winget --no-upgrade
    if ($LASTEXITCODE -ne 0 -and $alreadyInstalled -notcontains $LASTEXITCODE) {
        $failed += $tool.Id
    }
}

Write-Host ''
if (-not (Test-Tool 'git')) {
    Write-Host '[missing] git: winget install --id Git.Git --exact'
}
if (-not (Test-Tool 'claude')) {
    Write-Host '[missing] Claude Code: https://code.claude.com/docs/en/setup'
}

Write-Host 'Next steps (open a new terminal first):'
Write-Host '  gh auth login'
Write-Host '  git-wt config shell install'
Write-Host '  See docs/harness.md to install the pstack plugin.'

if ($failed.Count -gt 0) {
    Write-Host ''
    Write-Host "Failed to install: $($failed -join ', ')"
    exit 1
}
exit 0
