$ErrorActionPreference = 'Stop'

$repoRoot = Split-Path -Parent $PSScriptRoot
$tempRoot = Join-Path $env:TEMP 'product-parliament'
$runId = [Guid]::NewGuid().ToString('N')
$baseTemp = Join-Path $tempRoot "product-parliament-pytest-$runId"
$cacheDir = Join-Path $tempRoot "product-parliament-pytest-cache-$runId"

if (-not (Test-Path -LiteralPath $tempRoot)) {
  New-Item -ItemType Directory -Path $tempRoot | Out-Null
}

$envFile = Join-Path $repoRoot '.env'
if (-not (Test-Path -LiteralPath $envFile)) {
  Write-Error ".env not found: $envFile`nCopy .env.example and fill in LLM_API_KEY"
  exit 1
}

& "npm.cmd" --prefix (Join-Path $repoRoot 'frontend') run test
if ($LASTEXITCODE -ne 0) {
  exit $LASTEXITCODE
}

& "npm.cmd" --prefix (Join-Path $repoRoot 'frontend') run build
if ($LASTEXITCODE -ne 0) {
  exit $LASTEXITCODE
}

$pythonExe = Join-Path $repoRoot 'backend\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonExe)) {
  Write-Error "Python venv not found: $pythonExe`nRun: cd backend && python -m venv .venv && .venv\Scripts\pip install -r requirements.txt"
  exit 1
}
Push-Location (Join-Path $repoRoot 'backend')
try {
  & $pythonExe -m pytest tests -q "--basetemp=$baseTemp" "-o" "cache_dir=$cacheDir"
  if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
  }
}
finally {
  Pop-Location
}
