[CmdletBinding()]
param(
    [string]$Agent = 'auto',
    [string]$Profile = 'developer',
    [string]$HomeDirectory,
    [string]$Cache,
    [string[]]$Skill,
    [switch]$DryRun,
    [switch]$Offline,
    [switch]$Team,
    [switch]$ReplaceLocal
)
$ErrorActionPreference = 'Stop'
$pythonCommand = if ($env:PYTHON) { $env:PYTHON } else { 'python' }
$toolkitArguments = @((Join-Path $PSScriptRoot 'toolkit.py'), 'uninstall', '--agent', $Agent, '--profile', $Profile)
if ($HomeDirectory) { $toolkitArguments += @('--home', $HomeDirectory) }
if ($Cache) { $toolkitArguments += @('--cache', $Cache) }
foreach ($item in $Skill) { $toolkitArguments += @('--skill', $item) }
if ($DryRun) { $toolkitArguments += '--dry-run' }
if ($Offline) { $toolkitArguments += '--offline' }
if ($Team) { $toolkitArguments += '--team' }
if ($ReplaceLocal) { $toolkitArguments += '--replace-local' }
& $pythonCommand @toolkitArguments
exit $LASTEXITCODE
