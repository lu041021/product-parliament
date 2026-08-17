<#
.SYNOPSIS
  First-run setup for the Product Parliament desktop app.

.DESCRIPTION
  Safely prepares the per-user desktop environment under %APPDATA%\product-parliament:
    - creates data / logs / backups directories
    - copies the repo-root .env into userData (never overwrites unless -Force)
    - migrates the dev database into the desktop database ONLY when the target is
      verified healthy-and-empty (or absent), using a backup + temp-file + re-verify
      replace. Any database anomaly aborts migration without touching the target.

  Data safety rules:
    - A database that cannot be read / fails integrity_check / lacks history_records
      is NEVER treated as empty and is NEVER overwritten.
    - The target is replaced only when verified: exists + readable + integrity_ok
      + schema_ok + record_count == 0, and the source is healthy with records > 0.
    - Migration aborts if the desktop app or backend appears to be running.

  Exit codes:
    0  setup complete or no migration needed
    1  configuration or database check failure
    2  app/backend running or target database in use
    3  migration / replace failure

  The script is idempotent and never prints secret values.

.PARAMETER Force
  Overwrite an existing desktop .env with the repo-root .env.

.PARAMETER UserDataDir
  Override the userData directory (testing only). Defaults to %APPDATA%\product-parliament.

.PARAMETER SourceDb
  Override the source (dev) database path (testing only).

.PARAMETER SourceEnv
  Override the source .env path (testing only).

.PARAMETER SkipRunningCheck
  Skip the running-app/backend check (testing only).
#>
[CmdletBinding()]
param(
    [switch]$Force,
    [string]$UserDataDir,
    [string]$SourceDb,
    [string]$SourceEnv,
    [switch]$SkipRunningCheck
)

$ErrorActionPreference = 'Stop'

$repoRoot = Split-Path -Parent $PSScriptRoot
$python = Join-Path $repoRoot 'backend\.venv\Scripts\python.exe'
$dbSafe = Join-Path $PSScriptRoot '_db_safe.py'

# --- Resolve paths (params override defaults; absolute paths required) ---
if ([string]::IsNullOrWhiteSpace($UserDataDir)) {
    $appData = $env:APPDATA
    if ([string]::IsNullOrWhiteSpace($appData)) {
        Write-Error 'APPDATA environment variable is not set; cannot locate userData directory.'
        exit 1
    }
    $userDataDir = Join-Path $appData 'product-parliament'
} else {
    $userDataDir = $UserDataDir
}

if (-not [System.IO.Path]::IsPathRooted($userDataDir)) {
    Write-Error "UserDataDir must be an absolute path: $userDataDir"
    exit 1
}

# Guard against catastrophic targets.
$normalizedUserData = [System.IO.Path]::GetFullPath($userDataDir).TrimEnd('\')
$normalizedRepoRoot = [System.IO.Path]::GetFullPath($repoRoot).TrimEnd('\')
$pathRoot = [System.IO.Path]::GetPathRoot($normalizedUserData).TrimEnd('\')
if ($normalizedUserData -eq $normalizedRepoRoot -or
    $normalizedUserData -eq $pathRoot -or
    [string]::IsNullOrWhiteSpace($normalizedUserData)) {
    Write-Error "Refusing to use unsafe UserDataDir: $userDataDir"
    exit 1
}

$dataDir = Join-Path $userDataDir 'data'
$logsDir = Join-Path $userDataDir 'logs'
$backupsDir = Join-Path $userDataDir 'backups'

$sourceEnv = if ([string]::IsNullOrWhiteSpace($SourceEnv)) { Join-Path $repoRoot '.env' } else { $SourceEnv }
$targetEnv = Join-Path $userDataDir '.env'

$sourceDb = if ([string]::IsNullOrWhiteSpace($SourceDb)) { Join-Path $repoRoot 'backend\data\product_parliament.sqlite3' } else { $SourceDb }
$targetDb = Join-Path $dataDir 'product_parliament.sqlite3'

# --- Report accumulators (printed at the end; never include secrets) ---
$envReady = $false
$devDbCount = $null
$desktopDbCountBefore = $null
$desktopDbCountAfter = $null
$migrationPerformed = $false
$backupPath = ''
$diagnosticBackupPath = ''
$notes = New-Object System.Collections.Generic.List[string]

# --- Helpers ---------------------------------------------------------------

function Test-DatabaseHealth {
    # Returns a PSCustomObject: exists, readable, integrity_ok, schema_ok,
    # record_count, error, path. Throws on a genuine probe crash.
    param([string]$DbPath)

    if (-not (Test-Path $python)) {
        throw "backend python not found: $python"
    }
    if (-not (Test-Path $dbSafe)) {
        throw "db helper not found: $dbSafe"
    }

    $output = & $python $dbSafe 'check' $DbPath
    if ($LASTEXITCODE -ne 0) {
        throw "database probe failed (exit $LASTEXITCODE) for: $DbPath"
    }
    if ([string]::IsNullOrWhiteSpace($output)) {
        throw "database probe returned no output for: $DbPath"
    }
    return ($output | ConvertFrom-Json)
}

function Invoke-SafeDbCopy {
    # Copy SourceDb -> a GUID temp file in the target dir, re-verify, then
    # atomically move into place. Backs up an existing target first.
    param(
        [string]$SourceDbPath,
        [string]$TargetDbPath,
        [string]$TargetDir,
        [string]$BackupFile
    )

    $temp = Join-Path $TargetDir ("migrate-" + [System.Guid]::NewGuid().ToString('N') + '.sqlite3')
    try {
        if ($BackupFile) {
            & $python $dbSafe 'copy' $TargetDbPath $BackupFile
            if ($LASTEXITCODE -ne 0) {
                throw "failed to back up target database before migration"
            }
        }

        & $python $dbSafe 'copy' $SourceDbPath $temp
        if ($LASTEXITCODE -ne 0) {
            throw "failed to write temp migration database"
        }

        $tempHealth = Test-DatabaseHealth -DbPath $temp
        if (-not ($tempHealth.exists -and $tempHealth.readable -and $tempHealth.integrity_ok -and $tempHealth.schema_ok)) {
            throw "temp migration database failed verification: $($tempHealth.error)"
        }

        # Atomic-ish replace within the same volume.
        Move-Item -Path $temp -Destination $TargetDbPath -Force
        return $tempHealth.record_count
    } finally {
        if (Test-Path $temp) {
            Remove-Item $temp -Force -ErrorAction SilentlyContinue
        }
    }
}

function Test-AppRunning {
    # Returns $true if the desktop app or its backend appears to be running,
    # or the target DB file is locked.
    $names = @('Product Parliament', 'backend_server')
    foreach ($name in $names) {
        $proc = Get-Process -Name $name -ErrorAction SilentlyContinue
        if ($proc) {
            return $true
        }
    }
    # Detect a file lock on the target DB (open exclusive briefly).
    if (Test-Path $targetDb) {
        try {
            $fs = [System.IO.File]::Open($targetDb, 'Open', 'ReadWrite', 'None')
            $fs.Close()
        } catch {
            return $true
        }
    }
    return $false
}

# --- 1. Ensure directories ---
foreach ($dir in @($userDataDir, $dataDir, $logsDir, $backupsDir)) {
    if (-not (Test-Path $dir)) {
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
    }
}

# --- 2. Configure .env (minimal safety check; never prints the key) ---
function Test-EnvReady {
    param([string]$EnvPath)
    if (-not (Test-Path $EnvPath)) {
        return $false
    }
    $placeholders = @('your-api-key-here', 'sk-ant-...', 'sk-...', 'changeme', '')
    foreach ($line in Get-Content $EnvPath) {
        $trimmed = $line.Trim()
        if ($trimmed -match '^LLM_API_KEY\s*=\s*(.*)$') {
            $value = $matches[1].Trim().Trim('"').Trim("'")
            if ([string]::IsNullOrWhiteSpace($value)) { return $false }
            if ($placeholders -contains $value) { return $false }
            return $true
        }
    }
    return $false
}

if (-not (Test-Path $sourceEnv)) {
    if (Test-Path $targetEnv) {
        $notes.Add('repo-root .env not found, but desktop .env already exists; left as-is.')
    } else {
        Write-Error "Source .env not found at $sourceEnv. Create it from .env.example before running setup."
        exit 1
    }
} else {
    if (Test-Path $targetEnv) {
        if ($Force) {
            Copy-Item -Path $sourceEnv -Destination $targetEnv -Force
            $notes.Add('desktop .env overwritten from repo-root .env (-Force).')
        } else {
            $notes.Add('desktop .env already exists; not overwritten (use -Force to overwrite).')
        }
    } else {
        Copy-Item -Path $sourceEnv -Destination $targetEnv
        $notes.Add('desktop .env created from repo-root .env.')
    }
}
$envReady = Test-EnvReady -EnvPath $targetEnv
if (-not $envReady) {
    $notes.Add('desktop .env is missing a real LLM_API_KEY (empty or placeholder); configure it before using AI features.')
}

# --- 3. Migrate database (data-safety gated) ---

# 3a. Source check first.
if (-not (Test-Path $sourceDb)) {
    # Scenario A: source missing -> never touch target.
    $notes.Add('dev (source) database not found; skipped migration.')
    if (Test-Path $targetDb) {
        try {
            $th = Test-DatabaseHealth -DbPath $targetDb
            $desktopDbCountBefore = $th.record_count
            $desktopDbCountAfter = $th.record_count
        } catch {
            $notes.Add("target database probe error: $($_.Exception.Message)")
        }
    }
} else {
    $sourceHealth = $null
    try {
        $sourceHealth = Test-DatabaseHealth -DbPath $sourceDb
    } catch {
        Write-Error "Source database probe failed: $($_.Exception.Message)"
        exit 3
    }
    if (-not ($sourceHealth.exists -and $sourceHealth.readable -and $sourceHealth.integrity_ok -and $sourceHealth.schema_ok)) {
        # Scenario B: source corrupt/unreadable/missing table -> abort, no target change.
        Write-Error "Source database is not healthy ($($sourceHealth.error)); aborting migration. Target left untouched."
        exit 3
    }
    $devDbCount = $sourceHealth.record_count

    # 3b. Running-app guard before any target mutation.
    if (-not $SkipRunningCheck) {
        if (Test-AppRunning) {
            Write-Error 'Product Parliament or its backend appears to be running (or the desktop database is in use). Close the app and retry.'
            exit 2
        }
    }

    # 3c. Target evaluation.
    if (-not (Test-Path $targetDb)) {
        # Scenario C: target missing -> migrate if source healthy.
        try {
            $count = Invoke-SafeDbCopy -SourceDbPath $sourceDb -TargetDbPath $targetDb -TargetDir $dataDir -BackupFile ''
            $migrationPerformed = $true
            $desktopDbCountAfter = $count
            $notes.Add('desktop database did not exist; migrated from dev database (verified).')
        } catch {
            Write-Error "Migration failed: $($_.Exception.Message)"
            exit 3
        }
    } else {
        $targetHealth = $null
        try {
            $targetHealth = Test-DatabaseHealth -DbPath $targetDb
        } catch {
            Write-Error "Target database probe failed: $($_.Exception.Message); target left untouched."
            exit 3
        }

        $targetHealthy = $targetHealth.exists -and $targetHealth.readable -and $targetHealth.integrity_ok -and $targetHealth.schema_ok
        if (-not $targetHealthy) {
            # Scenario F: target corrupt/unreadable/missing table -> never overwrite.
            $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
            $diagnosticBackupPath = Join-Path $backupsDir "product_parliament-corrupt-$stamp.bin"
            try {
                Copy-Item -Path $targetDb -Destination $diagnosticBackupPath -Force
            } catch {
                $diagnosticBackupPath = ''
            }
            Write-Error "Target database is not healthy ($($targetHealth.error)); refusing to overwrite. Diagnostic copy: $diagnosticBackupPath"
            exit 3
        }

        $desktopDbCountBefore = $targetHealth.record_count
        if (($targetHealth.record_count -eq 0) -and ($devDbCount -gt 0)) {
            # Scenario D: target healthy+empty, source has data -> backup + migrate.
            $timestamp = Get-Date -Format 'yyyyMMdd-HHmmss'
            $backupPath = Join-Path $backupsDir "product_parliament-$timestamp.sqlite3"
            try {
                $count = Invoke-SafeDbCopy -SourceDbPath $sourceDb -TargetDbPath $targetDb -TargetDir $dataDir -BackupFile $backupPath
                $migrationPerformed = $true
                $desktopDbCountAfter = $count
                $notes.Add('desktop database was healthy but empty; backed up then migrated from dev database (verified).')
            } catch {
                Write-Error "Migration failed: $($_.Exception.Message); target left untouched."
                exit 3
            }
        } elseif ($targetHealth.record_count -gt 0) {
            # Scenario E: target has data -> never overwrite/merge.
            $migrationPerformed = $false
            $desktopDbCountAfter = $targetHealth.record_count
            $notes.Add('desktop database already has data; left untouched. Merge manually if needed.')
        } else {
            # Target empty and source empty.
            $desktopDbCountAfter = $targetHealth.record_count
            $notes.Add('no migration needed (dev database empty).')
        }
    }
}

# --- 4. Report (no secrets) ---
Write-Host ''
Write-Host '=== Product Parliament desktop setup ==='
Write-Host ("config (.env) ready : {0}" -f $envReady)
Write-Host ("dev db records      : {0}" -f $(if ($null -eq $devDbCount) { 'n/a' } else { $devDbCount }))
Write-Host ("desktop db records  : {0}" -f $(if ($null -eq $desktopDbCountAfter) { 'n/a' } else { $desktopDbCountAfter }))
Write-Host ("migration performed : {0}" -f $migrationPerformed)
Write-Host ("backup path         : {0}" -f $(if ([string]::IsNullOrWhiteSpace($backupPath)) { '(none)' } else { $backupPath }))
if ($diagnosticBackupPath) {
    Write-Host ("diagnostic backup   : {0}" -f $diagnosticBackupPath)
}
Write-Host ("userData dir        : {0}" -f $userDataDir)
if ($notes.Count -gt 0) {
    Write-Host '--- notes ---'
    foreach ($note in $notes) {
        Write-Host (" - {0}" -f $note)
    }
}
Write-Host '========================================'

if (-not $envReady) {
    exit 1
}
exit 0
