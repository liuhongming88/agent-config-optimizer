param(
  [string]$PythonPath,
  [string]$RuntimeDir = (Join-Path $PSScriptRoot '../../runtime'),
  [string]$StateDir = (Join-Path $env:USERPROFILE '.codex/longrun'),
  [switch]$Remove
)
$ErrorActionPreference = 'Stop'
$name = 'CodexLongRunRecoveryAgent'
if ($Remove) {
    Unregister-ScheduledTask -TaskName $name -Confirm:$true
    return
}
. (Join-Path $PSScriptRoot '../../resolve-python.ps1')
$PythonPath = Resolve-OptimizerPython $PythonPath
$RuntimeDir = (Resolve-Path -LiteralPath $RuntimeDir).Path
$runner = (Resolve-Path -LiteralPath (Join-Path $RuntimeDir 'recover_all_codex_runs.py')).Path
if (-not [IO.Path]::IsPathRooted($StateDir) -or $StateDir.Contains('"')) { throw 'Invalid state path' }
$StateDir = [IO.Path]::GetFullPath($StateDir)
$action = New-ScheduledTaskAction -Execute $PythonPath -Argument ('-I "{0}" --state-dir "{1}"' -f $runner,$StateDir) -WorkingDirectory $RuntimeDir
$trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 1)
  Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'Recover unfinished supervised Codex long tasks after user logon.' -ErrorAction Stop | Out-Null
  Write-Output "REGISTERED $name mode=TaskScheduler"
