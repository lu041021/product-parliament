<#
.SYNOPSIS
  Isolated verification for scripts/setup-desktop.ps1 data-safety behavior.

.DESCRIPTION
  Runs every scenario in a throwaway %TEMP% directory. NEVER touches the real
  %APPDATA%\product-parliament. Exits non-zero if any assertion fails.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

$repoRoot = Split-Path -Parent $PSScriptRoot
$setupScript = Join-Path $PSScriptRoot 'setup-desktop.ps1'
$dbSafe = Join-Path $PSScriptRoot '_db_safe.py'
$python = Join-Path $repoRoot 'backend\.venv\Scripts\python.exe'
$pwsh = (Get-Process -Id $PID).Path  # same PowerShell host

$failures = New-Object System.Collections.Generic.List[string]
$passes = 0

function Assert {
    param([bool]$Condition, [string]$Message)
    if ($Condition) {
        $script:passes += 1
        Write-Host ("  [PASS] {0}" -f $Message)
    } else {
        $script:failures.Add($Message)
        Write-Host ("  [FAIL] {0}" -f $Message)
    }
}

function New-Workspace {
    $ws = Join-Path ([System.IO.Path]::GetTempPath()) ("pp-setup-verify-" + [System.Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $ws -Force | Out-Null
    return $ws
}

function New-SqliteDb {
    # Create a valid SQLite db with history_records and N rows.
    param([string]$Path, [int]$Rows = 0)
    $lines = @(
        'import sqlite3, sys'
        'p = sys.argv[1]'
        'n = int(sys.argv[2])'
        'c = sqlite3.connect(p)'
        'c.execute("CREATE TABLE history_records (id TEXT PRIMARY KEY, type TEXT, title TEXT)")'
        'for i in range(n):'
        '    c.execute("INSERT INTO history_records (id, type, title) VALUES (?,?,?)", (str(i), "idea_asset", "t"+str(i)))'
        'c.commit(); c.close()'
    )
    $probe = Join-Path ([System.IO.Path]::GetTempPath()) ("mk-" + [System.Guid]::NewGuid().ToString('N') + '.py')
    Set-Content -Path $probe -Value $lines -Encoding utf8
    try {
        & $python $probe $Path $Rows | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "failed to create db $Path" }
    } finally {
        Remove-Item $probe -Force -ErrorAction SilentlyContinue
    }
}

function New-SqliteNoTable {
    param([string]$Path)
    $lines = @(
        'import sqlite3, sys'
        'c = sqlite3.connect(sys.argv[1])'
        'c.execute("CREATE TABLE other (id TEXT)")'
        'c.commit(); c.close()'
    )
    $probe = Join-Path ([System.IO.Path]::GetTempPath()) ("mk-" + [System.Guid]::NewGuid().ToString('N') + '.py')
    Set-Content -Path $probe -Value $lines -Encoding utf8
    try {
        & $python $probe $Path | Out-Null
    } finally {
        Remove-Item $probe -Force -ErrorAction SilentlyContinue
    }
}

function Get-FileSha {
    param([string]$Path)
    if (-not (Test-Path $Path)) { return '' }
    return (Get-FileHash -Path $Path -Algorithm SHA256).Hash
}

function Write-RealEnv {
    param([string]$Path)
    Set-Content -Path $Path -Value @('LLM_API_KEY=sk-real-value-123', 'LLM_BASE_URL=https://example.com') -Encoding utf8
}

function Write-PlaceholderEnv {
    param([string]$Path)
    Set-Content -Path $Path -Value @('LLM_API_KEY=your-api-key-here', 'LLM_BASE_URL=') -Encoding utf8
}

function Invoke-Setup {
    # Run setup-desktop.ps1 in isolation; returns @{ Code; Out }.
    param([string]$UserData, [string]$Src, [string]$Env_, [switch]$Force)
    $argList = @(
        '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $setupScript,
        '-UserDataDir', $UserData, '-SourceDb', $Src, '-SourceEnv', $Env_,
        '-SkipRunningCheck'
    )
    if ($Force) { $argList += '-Force' }
    # The child may Write-Error to stderr; capturing 2>&1 under Stop would abort
    # this parent script, so relax error handling for the duration of the call.
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $out = & $pwsh @argList 2>&1 | Out-String
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prev
    }
    return @{ Code = $code; Out = $out }
}

function Get-TempLeftovers {
    param([string]$DataDir)
    if (-not (Test-Path $DataDir)) { return @() }
    return @(Get-ChildItem -Path $DataDir -Filter 'migrate-*.sqlite3' -ErrorAction SilentlyContinue)
}

# Preflight
if (-not (Test-Path $python)) {
    Write-Error "backend python not found: $python"
    exit 1
}

Write-Host '=== verify:desktop-setup (isolated) ==='

# --- Scenario 1: target absent, source healthy -> migrate, counts match ---
Write-Host 'Scenario 1: target absent, healthy source'
$ws = New-Workspace
try {
    $src = Join-Path $ws 'dev.sqlite3'
    $envf = Join-Path $ws '.env'
    New-SqliteDb -Path $src -Rows 8
    Write-RealEnv -Path $envf
    $ud = Join-Path $ws 'userData'
    $r = Invoke-Setup -UserData $ud -Src $src -Env_ $envf
    $targetDb = Join-Path $ud 'data\product_parliament.sqlite3'
    Assert ($r.Code -eq 0) 'exit code 0'
    Assert (Test-Path $targetDb) 'target db created'
    $h = (& $python $dbSafe 'check' $targetDb | ConvertFrom-Json)
    Assert ($h.record_count -eq 8) "migrated record count is 8 (got $($h.record_count))"
    Assert ($r.Out -match 'migration performed : True') 'migration performed True'
    Assert ((Get-TempLeftovers -DataDir (Join-Path $ud 'data')).Count -eq 0) 'no temp leftovers'
} finally { Remove-Item $ws -Recurse -Force -ErrorAction SilentlyContinue }

# --- Scenario 2: target healthy+empty, source has data -> backup then migrate ---
Write-Host 'Scenario 2: target healthy+empty, source has data'
$ws = New-Workspace
try {
    $src = Join-Path $ws 'dev.sqlite3'
    $envf = Join-Path $ws '.env'
    New-SqliteDb -Path $src -Rows 5
    Write-RealEnv -Path $envf
    $ud = Join-Path $ws 'userData'
    New-Item -ItemType Directory -Path (Join-Path $ud 'data') -Force | Out-Null
    $targetDb = Join-Path $ud 'data\product_parliament.sqlite3'
    New-SqliteDb -Path $targetDb -Rows 0
    $r = Invoke-Setup -UserData $ud -Src $src -Env_ $envf
    Assert ($r.Code -eq 0) 'exit code 0'
    Assert ($r.Out -match 'migration performed : True') 'migration performed True'
    $h = (& $python $dbSafe 'check' $targetDb | ConvertFrom-Json)
    Assert ($h.record_count -eq 5) "record count is 5 (got $($h.record_count))"
    $backups = @(Get-ChildItem -Path (Join-Path $ud 'backups') -Filter '*.sqlite3' -ErrorAction SilentlyContinue)
    Assert ($backups.Count -ge 1) 'backup created before migration'
    Assert ((Get-TempLeftovers -DataDir (Join-Path $ud 'data')).Count -eq 0) 'no temp leftovers'
} finally { Remove-Item $ws -Recurse -Force -ErrorAction SilentlyContinue }

# --- Scenario 3: target healthy with data -> no overwrite, hash unchanged ---
Write-Host 'Scenario 3: target healthy with data'
$ws = New-Workspace
try {
    $src = Join-Path $ws 'dev.sqlite3'
    $envf = Join-Path $ws '.env'
    New-SqliteDb -Path $src -Rows 5
    Write-RealEnv -Path $envf
    $ud = Join-Path $ws 'userData'
    New-Item -ItemType Directory -Path (Join-Path $ud 'data') -Force | Out-Null
    $targetDb = Join-Path $ud 'data\product_parliament.sqlite3'
    New-SqliteDb -Path $targetDb -Rows 3
    $shaBefore = Get-FileSha $targetDb
    $r = Invoke-Setup -UserData $ud -Src $src -Env_ $envf
    $shaAfter = Get-FileSha $targetDb
    Assert ($r.Code -eq 0) 'exit code 0'
    Assert ($r.Out -match 'migration performed : False') 'migration performed False'
    Assert ($shaBefore -eq $shaAfter) 'target hash unchanged'
} finally { Remove-Item $ws -Recurse -Force -ErrorAction SilentlyContinue }

# --- Scenario 4: target is random corrupt bytes -> non-zero, not overwritten ---
Write-Host 'Scenario 4: target corrupt bytes'
$ws = New-Workspace
try {
    $src = Join-Path $ws 'dev.sqlite3'
    $envf = Join-Path $ws '.env'
    New-SqliteDb -Path $src -Rows 5
    Write-RealEnv -Path $envf
    $ud = Join-Path $ws 'userData'
    New-Item -ItemType Directory -Path (Join-Path $ud 'data') -Force | Out-Null
    $targetDb = Join-Path $ud 'data\product_parliament.sqlite3'
    [System.IO.File]::WriteAllBytes($targetDb, ([byte[]](1..200 | ForEach-Object { Get-Random -Max 256 })))
    $shaBefore = Get-FileSha $targetDb
    $r = Invoke-Setup -UserData $ud -Src $src -Env_ $envf
    $shaAfter = Get-FileSha $targetDb
    Assert ($r.Code -ne 0) "non-zero exit (got $($r.Code))"
    Assert ($shaBefore -eq $shaAfter) 'corrupt target hash unchanged'
} finally { Remove-Item $ws -Recurse -Force -ErrorAction SilentlyContinue }

# --- Scenario 5: target valid SQLite but no history_records -> non-zero, unchanged ---
Write-Host 'Scenario 5: target valid SQLite missing history_records'
$ws = New-Workspace
try {
    $src = Join-Path $ws 'dev.sqlite3'
    $envf = Join-Path $ws '.env'
    New-SqliteDb -Path $src -Rows 5
    Write-RealEnv -Path $envf
    $ud = Join-Path $ws 'userData'
    New-Item -ItemType Directory -Path (Join-Path $ud 'data') -Force | Out-Null
    $targetDb = Join-Path $ud 'data\product_parliament.sqlite3'
    New-SqliteNoTable -Path $targetDb
    $shaBefore = Get-FileSha $targetDb
    $r = Invoke-Setup -UserData $ud -Src $src -Env_ $envf
    $shaAfter = Get-FileSha $targetDb
    Assert ($r.Code -ne 0) "non-zero exit (got $($r.Code))"
    Assert ($shaBefore -eq $shaAfter) 'target hash unchanged'
} finally { Remove-Item $ws -Recurse -Force -ErrorAction SilentlyContinue }

# --- Scenario 6: source corrupt -> non-zero, target not created/modified ---
Write-Host 'Scenario 6: source corrupt'
$ws = New-Workspace
try {
    $src = Join-Path $ws 'dev.sqlite3'
    $envf = Join-Path $ws '.env'
    [System.IO.File]::WriteAllBytes($src, ([byte[]](1..200 | ForEach-Object { Get-Random -Max 256 })))
    Write-RealEnv -Path $envf
    $ud = Join-Path $ws 'userData'
    $r = Invoke-Setup -UserData $ud -Src $src -Env_ $envf
    $targetDb = Join-Path $ud 'data\product_parliament.sqlite3'
    Assert ($r.Code -ne 0) "non-zero exit (got $($r.Code))"
    Assert (-not (Test-Path $targetDb)) 'target not created from corrupt source'
} finally { Remove-Item $ws -Recurse -Force -ErrorAction SilentlyContinue }

# --- Scenario 7: source missing history_records (integrity ok, schema bad) -> non-zero ---
Write-Host 'Scenario 7: source missing history_records'
$ws = New-Workspace
try {
    $src = Join-Path $ws 'dev.sqlite3'
    $envf = Join-Path $ws '.env'
    New-SqliteNoTable -Path $src
    Write-RealEnv -Path $envf
    $ud = Join-Path $ws 'userData'
    $r = Invoke-Setup -UserData $ud -Src $src -Env_ $envf
    $targetDb = Join-Path $ud 'data\product_parliament.sqlite3'
    Assert ($r.Code -ne 0) "non-zero exit (got $($r.Code))"
    Assert (-not (Test-Path $targetDb)) 'target not created from schema-bad source'
} finally { Remove-Item $ws -Recurse -Force -ErrorAction SilentlyContinue }

# --- Scenario 8: COUNT path — empty source, empty target -> no migration, exit 0 ---
Write-Host 'Scenario 8: empty source + empty target'
$ws = New-Workspace
try {
    $src = Join-Path $ws 'dev.sqlite3'
    $envf = Join-Path $ws '.env'
    New-SqliteDb -Path $src -Rows 0
    Write-RealEnv -Path $envf
    $ud = Join-Path $ws 'userData'
    New-Item -ItemType Directory -Path (Join-Path $ud 'data') -Force | Out-Null
    $targetDb = Join-Path $ud 'data\product_parliament.sqlite3'
    New-SqliteDb -Path $targetDb -Rows 0
    $r = Invoke-Setup -UserData $ud -Src $src -Env_ $envf
    Assert ($r.Code -eq 0) 'exit code 0'
    Assert ($r.Out -match 'migration performed : False') 'no migration when source empty'
} finally { Remove-Item $ws -Recurse -Force -ErrorAction SilentlyContinue }

# --- Scenario 9: idempotency — run twice, data unchanged second time ---
Write-Host 'Scenario 9: idempotency'
$ws = New-Workspace
try {
    $src = Join-Path $ws 'dev.sqlite3'
    $envf = Join-Path $ws '.env'
    New-SqliteDb -Path $src -Rows 7
    Write-RealEnv -Path $envf
    $ud = Join-Path $ws 'userData'
    $r1 = Invoke-Setup -UserData $ud -Src $src -Env_ $envf
    $targetDb = Join-Path $ud 'data\product_parliament.sqlite3'
    $sha1 = Get-FileSha $targetDb
    $r2 = Invoke-Setup -UserData $ud -Src $src -Env_ $envf
    $sha2 = Get-FileSha $targetDb
    Assert ($r1.Out -match 'migration performed : True') 'first run migrates'
    Assert ($r2.Out -match 'migration performed : False') 'second run does not re-migrate'
    Assert ($sha1 -eq $sha2) 'data unchanged on second run'
} finally { Remove-Item $ws -Recurse -Force -ErrorAction SilentlyContinue }

# --- Scenario 10: .env placeholder -> envReady False, exit 1, key not printed ---
Write-Host 'Scenario 10: placeholder .env'
$ws = New-Workspace
try {
    $src = Join-Path $ws 'dev.sqlite3'
    $envf = Join-Path $ws '.env'
    New-SqliteDb -Path $src -Rows 2
    Write-PlaceholderEnv -Path $envf
    $ud = Join-Path $ws 'userData'
    $r = Invoke-Setup -UserData $ud -Src $src -Env_ $envf
    Assert ($r.Code -eq 1) "exit code 1 (got $($r.Code))"
    Assert ($r.Out -match 'config \(\.env\) ready : False') 'envReady False'
    Assert (-not ($r.Out -match 'your-api-key-here')) 'placeholder key not printed'
} finally { Remove-Item $ws -Recurse -Force -ErrorAction SilentlyContinue }

# --- Scenario 11: real .env -> envReady True, key not printed ---
Write-Host 'Scenario 11: real .env'
$ws = New-Workspace
try {
    $src = Join-Path $ws 'dev.sqlite3'
    $envf = Join-Path $ws '.env'
    New-SqliteDb -Path $src -Rows 2
    Write-RealEnv -Path $envf
    $ud = Join-Path $ws 'userData'
    $r = Invoke-Setup -UserData $ud -Src $src -Env_ $envf
    Assert ($r.Out -match 'config \(\.env\) ready : True') 'envReady True'
    Assert (-not ($r.Out -match 'sk-real-value-123')) 'real key not printed'
} finally { Remove-Item $ws -Recurse -Force -ErrorAction SilentlyContinue }

# --- Scenario 12: temp file cleanup on failure (corrupt target) ---
Write-Host 'Scenario 12: no temp leftovers after failure'
$ws = New-Workspace
try {
    $src = Join-Path $ws 'dev.sqlite3'
    $envf = Join-Path $ws '.env'
    New-SqliteDb -Path $src -Rows 5
    Write-RealEnv -Path $envf
    $ud = Join-Path $ws 'userData'
    New-Item -ItemType Directory -Path (Join-Path $ud 'data') -Force | Out-Null
    $targetDb = Join-Path $ud 'data\product_parliament.sqlite3'
    [System.IO.File]::WriteAllBytes($targetDb, ([byte[]](1..200 | ForEach-Object { Get-Random -Max 256 })))
    $r = Invoke-Setup -UserData $ud -Src $src -Env_ $envf
    Assert ((Get-TempLeftovers -DataDir (Join-Path $ud 'data')).Count -eq 0) 'no migrate-*.sqlite3 leftovers after failure'
} finally { Remove-Item $ws -Recurse -Force -ErrorAction SilentlyContinue }

# --- Summary ---
Write-Host ''
Write-Host ("verify:desktop-setup: {0} passed, {1} failed" -f $passes, $failures.Count)
if ($failures.Count -gt 0) {
    Write-Host 'FAILURES:'
    foreach ($f in $failures) { Write-Host (" - {0}" -f $f) }
    exit 1
}
Write-Host 'verify:desktop-setup PASS'
exit 0
