[CmdletBinding()]
param(
    [string]$Agent = 'auto',
    [string]$Profile = 'developer',
    [string]$HomeDirectory,
    [string]$Cache,
    [string[]]$Skill,
    [string]$Runtime = 'python',
    [string]$Scope = 'user',
    [string]$ProjectDirectory,
    [string]$HermesProfile,
    [string[]]$Allow,
    [switch]$WithHooks,
    [switch]$WithUpstreamTools,
    [switch]$Interactive,
    [switch]$DryRun,
    [switch]$Offline,
    [switch]$Team,
    [switch]$ReplaceLocal
)
$ErrorActionPreference = 'Stop'
$pythonCommand = if ($env:PYTHON) { $env:PYTHON } else { 'python' }
$toolkitArguments = @((Join-Path $PSScriptRoot 'toolkit.py'), 'install', '--agent', $Agent, '--profile', $Profile)
if ($HomeDirectory) { $toolkitArguments += @('--home', $HomeDirectory) }
if ($Cache) { $toolkitArguments += @('--cache', $Cache) }
foreach ($item in $Skill) { $toolkitArguments += @('--skill', $item) }
$toolkitArguments += @('--runtime', $Runtime, '--scope', $Scope)
if ($ProjectDirectory) { $toolkitArguments += @('--project-dir', $ProjectDirectory) }
if ($HermesProfile) { $toolkitArguments += @('--hermes-profile', $HermesProfile) }
foreach ($item in $Allow) { $toolkitArguments += @('--allow', $item) }
if ($WithHooks) { $toolkitArguments += '--with-hooks' }
if ($WithUpstreamTools) { $toolkitArguments += '--with-upstream-tools' }
if ($Interactive) { $toolkitArguments += '--interactive' }
if ($DryRun) { $toolkitArguments += '--dry-run' }
if ($Offline) { $toolkitArguments += '--offline' }
if ($Team) { $toolkitArguments += '--team' }
if ($ReplaceLocal) { $toolkitArguments += '--replace-local' }
& $pythonCommand @toolkitArguments
exit $LASTEXITCODE
