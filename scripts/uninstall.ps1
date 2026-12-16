[CmdletBinding()]
param(
    [string]$Agent = 'auto',
    [string]$Profile = 'developer',
    [string]$HomeDirectory,
    [string]$Cache,
    [string[]]$Skill,
    [string]$Scope = 'user',
    [string]$ProjectDirectory,
    [string]$HermesProfile,
    [switch]$DryRun,
    [switch]$Offline
)
$ErrorActionPreference = 'Stop'
$pythonCommand = if ($env:PYTHON) { $env:PYTHON } else { 'python' }
$toolkitArguments = @((Join-Path $PSScriptRoot 'toolkit.py'), 'uninstall', '--agent', $Agent, '--profile', $Profile)
if ($HomeDirectory) { $toolkitArguments += @('--home', $HomeDirectory) }
if ($Cache) { $toolkitArguments += @('--cache', $Cache) }
foreach ($item in $Skill) { $toolkitArguments += @('--skill', $item) }
$toolkitArguments += @('--scope', $Scope)
if ($ProjectDirectory) { $toolkitArguments += @('--project-dir', $ProjectDirectory) }
if ($HermesProfile) { $toolkitArguments += @('--hermes-profile', $HermesProfile) }
if ($DryRun) { $toolkitArguments += '--dry-run' }
if ($Offline) { $toolkitArguments += '--offline' }
& $pythonCommand @toolkitArguments
exit $LASTEXITCODE
