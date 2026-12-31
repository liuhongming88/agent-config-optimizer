param(
    [switch]$EnsureGoals
)

$ErrorActionPreference = 'Stop'
$codexCommand = Get-Command codex -ErrorAction SilentlyContinue
if (-not $codexCommand) {
    Write-Output 'FAIL Codex CLI not found. This adapter does not install global packages.'
    exit 2
}

$version = (& codex --version 2>&1 | Out-String).Trim()
if ($LASTEXITCODE -ne 0) {
    Write-Output 'FAIL unable to read Codex CLI version.'
    exit 2
}
$featureLines = & codex features list 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Output 'FAIL unable to inspect Codex feature state.'
    exit 2
}
$goalLine = $featureLines | Where-Object { $_ -match '^\s*goals\s+' } | Select-Object -First 1
if (-not $goalLine) {
    Write-Output "NOT_CHECKED Codex version does not expose a recognizable goals feature. version=$version"
    exit 3
}
if ($goalLine -match '\s(true|enabled)\s*$') {
    Write-Output "PASS Codex Goals already enabled. version=$version"
    exit 0
}
if (-not $EnsureGoals) {
    Write-Output 'WARN Goals is disabled. Re-run with -EnsureGoals after reviewing the user-level config change.'
    exit 4
}

$codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$configPath = Join-Path $codexHome 'config.toml'
$backupPath = $null
if (Test-Path -LiteralPath $configPath -PathType Leaf) {
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $backupDir = Join-Path $codexHome "backups\multi-agent-loop\$stamp"
    New-Item -ItemType Directory -Path $backupDir -Force | Out-Null
    $backupPath = Join-Path $backupDir 'config.toml'
    Copy-Item -LiteralPath $configPath -Destination $backupPath
    $backupHash = (Get-FileHash -LiteralPath $backupPath -Algorithm SHA256).Hash
    Write-Output "BACKUP $backupPath sha256=$backupHash"
}

& codex features enable goals
if ($LASTEXITCODE -ne 0) {
    Write-Output 'FAIL Codex CLI failed to enable Goals. Inspect config before retrying.'
    exit 1
}
$verifyLines = & codex features list 2>&1
if ($LASTEXITCODE -ne 0 -or -not ($verifyLines | Where-Object { $_ -match '^\s*goals\s+.*\s(true|enabled)\s*$' })) {
    Write-Output 'FAIL Goals state could not be verified after enable.'
    exit 1
}
Write-Output "PASS Codex Goals enabled and verified. version=$version"
