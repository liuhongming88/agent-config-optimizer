[CmdletBinding()]
param(
  [Parameter(Mandatory=$true)][string]$Workspace,
  [Parameter(Mandatory=$true)][ValidateNotNullOrEmpty()][string]$Prompt,
  [string]$StatePath,
  [string]$LogPath,
  [string]$PythonPath,
  [ValidateRange(0,20)][int]$MaxRestarts = 3,
  [switch]$InstallLogonTask
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'resolve-python.ps1')
$python = Resolve-OptimizerPython $PythonPath
$runner = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot 'runtime/codex_auto_resume.py')).Path
$Workspace = (Resolve-Path -LiteralPath $Workspace).Path
if (-not (Test-Path -LiteralPath $Workspace -PathType Container)) { throw 'Invalid workspace' }
$codex = Get-Command codex.exe,codex.ps1 -CommandType Application,ExternalScript -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $codex) { throw 'Codex CLI required. Check codex --version and PATH.' }
if (-not $StatePath) {
    $central = Join-Path $env:USERPROFILE '.codex\longrun'
    $StatePath = Join-Path $central ([guid]::NewGuid().ToString('N') + '.state.json')
}
if (-not $LogPath) { $LogPath = [IO.Path]::ChangeExtension($StatePath, '.log') }
$command = @('-I', $runner, 'start', '--workspace', $Workspace, '--state', $StatePath, '--log', $LogPath, '--codex', $codex.Source, '--max-restarts', $MaxRestarts)
if ($InstallLogonTask) { $command += '--install-logon-task' }
$command += @('--', 'exec', '--json', '--', $Prompt)
& $python @command
exit $LASTEXITCODE
