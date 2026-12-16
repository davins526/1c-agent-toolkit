# Runtime CLI policy guard for live 1C operations (deny by default).
# Installed by 1C Agent Toolkit. Policy checks are defense in depth; the real
# boundary is OS ACLs, network segmentation and 1C role permissions.

function Stop-ToolkitPolicy([string]$Reason) {
    [Console]::Error.WriteLine("CLI policy denied: $Reason")
    exit 1
}

function Get-ToolkitPolicyArg($Arguments, [string]$Name) {
    if ($null -eq $Arguments) { return $null }
    foreach ($key in $Arguments.Keys) {
        if ($key.ToString().ToLowerInvariant() -eq $Name.ToLowerInvariant()) {
            return $Arguments[$key]
        }
    }
    return $null
}

function Test-ToolkitPolicyValue($Value) {
    if ($null -eq $Value) { return $false }
    $text = $Value.ToString().Trim()
    return $text.Length -gt 0
}

function Get-ToolkitProjectRoot {
    $dir = (Get-Location).ProviderPath
    for ($i = 0; $i -lt 30; $i++) {
        $candidate = Join-Path $dir ".v8-project.json"
        if (Test-Path -LiteralPath $candidate -PathType Leaf) { return $dir }
        $parent = Split-Path -Path $dir -Parent
        if ([string]::IsNullOrEmpty($parent) -or $parent -eq $dir) { break }
        $dir = $parent
    }
    return $null
}

function Get-ToolkitCanonicalPath([string]$PathValue, [string]$Root) {
    $expanded = [Environment]::ExpandEnvironmentVariables($PathValue)
    if (-not [IO.Path]::IsPathRooted($expanded)) { $expanded = Join-Path $Root $expanded }
    $full = [IO.Path]::GetFullPath($expanded)
    $real = [IO.Path]::GetFullPath($full)
    try {
        $item = Get-Item -LiteralPath $full -Force -ErrorAction Stop
        if ($item.LinkType) { Stop-ToolkitPolicy "linked InfoBasePath is denied: $PathValue" }
        if ($item.Target) { Stop-ToolkitPolicy "linked InfoBasePath is denied: $PathValue" }
    } catch [System.Management.Automation.ItemNotFoundException] { }
    return $full.TrimEnd('\','/').ToLowerInvariant()
}

function Get-ToolkitOperation([string]$Script, $Arguments) {
    $name = [IO.Path]::GetFileNameWithoutExtension($Script).ToLowerInvariant()
    if ($name -in @("db-dump-xml","db-dump-cf","db-dump-dt","epf-dump","erf-dump")) { return "read" }
    if ($name -eq "db-run") { return "exec" }
    if ($name -eq "db-cfe-admin") {
        $cmd = (Get-ToolkitPolicyArg $Arguments "Command")
        if ($null -eq $cmd) { $cmd = "list" }
        if ($cmd.ToString().ToLowerInvariant() -in @("list","check")) { return "read" }
        return "write"
    }
    if ($name -eq "db-repo") {
        $cmd = (Get-ToolkitPolicyArg $Arguments "Command")
        if ($null -ne $cmd -and $cmd.ToString().ToLowerInvariant() -in @("report","dump-cfg")) { return "read" }
        return "write"
    }
    if ($name -in @("epf-build","erf-build")) { return "read" }
    return "write"
}

function Invoke-ToolkitCliPolicy {
    param([string]$ScriptPath, $Arguments)

    $script = [IO.Path]::GetFileNameWithoutExtension($ScriptPath).ToLowerInvariant()
    $live = @("db-create","db-dump-cf","db-dump-dt","db-dump-xml","db-load-cf","db-load-dt","db-load-git",
              "db-load-xml","db-update","db-run","db-cfe-admin","db-repo","epf-build","epf-dump","erf-build",
              "erf-dump","web-publish")
    if ($script -notin $live) { return }

    if ((Test-ToolkitPolicyValue (Get-ToolkitPolicyArg $Arguments "AdditionalV8Arguments")) -or
        (Test-ToolkitPolicyValue (Get-ToolkitPolicyArg $Arguments "AdditionalIbcmdArguments"))) {
        Stop-ToolkitPolicy "launch argument overrides are denied"
    }
    if ((Test-ToolkitPolicyValue (Get-ToolkitPolicyArg $Arguments "Password")) -or
        (Test-ToolkitPolicyValue (Get-ToolkitPolicyArg $Arguments "RepositoryPassword"))) {
        Stop-ToolkitPolicy "credentials on the command line are denied; use project secure store with secureCommandLine=true"
    }

    $ibPath = Get-ToolkitPolicyArg $Arguments "InfoBasePath"
    $ibServer = Get-ToolkitPolicyArg $Arguments "InfoBaseServer"
    $ibRef = Get-ToolkitPolicyArg $Arguments "InfoBaseRef"
    $hasPath = Test-ToolkitPolicyValue $ibPath
    $hasServer = Test-ToolkitPolicyValue $ibServer
    $hasRef = Test-ToolkitPolicyValue $ibRef
    if (-not ($hasPath -or $hasServer -or $hasRef)) {
        if ($script -in @("epf-build","erf-build")) { return }
        Stop-ToolkitPolicy "no explicit base target; pass registered -InfoBasePath or -InfoBaseServer/-InfoBaseRef"
    }

    $root = Get-ToolkitProjectRoot
    if ($null -eq $root) { Stop-ToolkitPolicy "no .v8-project.json registry found; live 1C operations are denied by default" }
    $registryPath = Join-Path $root ".v8-project.json"
    try {
        $data = Get-Content -LiteralPath $registryPath -Raw -Encoding UTF8 | ConvertFrom-Json -ErrorAction Stop
    } catch {
        Stop-ToolkitPolicy "cannot read .v8-project.json policy registry: $($_.Exception.Message)"
    }
    if ($null -eq $data.databases) { Stop-ToolkitPolicy ".v8-project.json must contain a databases list" }
    if ((Test-ToolkitPolicyValue $data.v8args) -or (Test-ToolkitPolicyValue $data.ibcmdargs)) {
        Stop-ToolkitPolicy "project v8args/ibcmdargs are denied by CLI policy"
    }

    $matches = @()
    if ($hasPath) {
        if ($hasServer -or $hasRef) { Stop-ToolkitPolicy "do not mix InfoBasePath with server target" }
        $wanted = Get-ToolkitCanonicalPath $ibPath.ToString() $root
        foreach ($entry in $data.databases) {
            if ($entry.path) {
                $candidate = Get-ToolkitCanonicalPath $entry.path.ToString() $root
                if ($candidate -eq $wanted) { $matches += $entry }
            }
        }
    } else {
        if (-not ($hasServer -and $hasRef)) { Stop-ToolkitPolicy "both InfoBaseServer and InfoBaseRef are required" }
        foreach ($entry in $data.databases) {
            if ($entry.server -and $entry.ref -and
                $entry.server.ToString().ToLowerInvariant() -eq $ibServer.ToString().ToLowerInvariant() -and
                $entry.ref.ToString().ToLowerInvariant() -eq $ibRef.ToString().ToLowerInvariant()) {
                $matches += $entry
            }
        }
    }
    if ($matches.Count -ne 1) {
        if ($matches.Count -eq 0) { Stop-ToolkitPolicy "target base is not registered in .v8-project.json" }
        Stop-ToolkitPolicy "target base matches multiple registry entries"
    }
    $entry = $matches[0]
    $envValue = if ($null -ne $entry.environment) { $entry.environment.ToString().ToLowerInvariant() } else { "" }
    if ($envValue -ne "test") {
        Stop-ToolkitPolicy "database '$($entry.id)' is '$envValue'; CLI live operations are allowed only for confirmed test copies"
    }
    if ($entry.confirmed_test_copy -ne $true) {
        Stop-ToolkitPolicy "database '$($entry.id)' requires confirmed_test_copy=true"
    }
    $op = Get-ToolkitOperation $script $Arguments
    if ($op -ne "read") {
        if ($entry.read_only_identity -eq $true) { Stop-ToolkitPolicy "database '$($entry.id)' has read_only_identity=true" }
        if ($entry.allow_write -eq $false) { Stop-ToolkitPolicy "database '$($entry.id)' has allow_write=false" }
        if (($entry.read_only -ne $false) -and ($entry.allow_write -ne $true)) {
            Stop-ToolkitPolicy "database '$($entry.id)' must explicitly set read_only=false for write operations"
        }
        if (($op -eq "exec") -and ($entry.allow_code -ne $true)) {
            Stop-ToolkitPolicy "database '$($entry.id)' requires allow_code=true for execution"
        }
    }
    $capability = if ($script -in @("db-cfe-admin","db-repo","web-publish")) { "admin" } else { "database" }
    if ($null -ne $entry.allowed_capabilities) {
        $caps = @($entry.allowed_capabilities | ForEach-Object { $_.ToString().ToLowerInvariant() })
        if ($capability -notin $caps) { Stop-ToolkitPolicy "capability '$capability' is not allowed for database '$($entry.id)'" }
    }
    if ($null -ne $entry.allowed_operations) {
        $ops = @($entry.allowed_operations | ForEach-Object { $_.ToString().ToLowerInvariant() })
        if ($op -notin $ops) { Stop-ToolkitPolicy "operation '$op' is not allowed for database '$($entry.id)'" }
    }
    $repoPath = Get-ToolkitPolicyArg $Arguments "RepositoryPath"
    if (Test-ToolkitPolicyValue $repoPath) {
        if ($null -eq $entry.repository -or -not $entry.repository.path) {
            Stop-ToolkitPolicy "repository path is not registered for database '$($entry.id)'"
        }
        $wantedRepo = Get-ToolkitCanonicalPath $repoPath.ToString() $root
        $registeredRepo = Get-ToolkitCanonicalPath $entry.repository.path.ToString() $root
        if ($wantedRepo -ne $registeredRepo) { Stop-ToolkitPolicy "repository path differs from the registered repository" }
    }
    if ($entry.password -and (Test-ToolkitPolicyValue $entry.password)) {
        if ($script -in @("db-create","web-publish")) {
            Stop-ToolkitPolicy "database '$($entry.id)' stores a password but $script cannot pass it securely"
        }
        if ($entry.secureCommandLine -ne $true) {
            Stop-ToolkitPolicy "database '$($entry.id)' has a stored password; set secureCommandLine=true to avoid argv exposure"
        }
    }
}
