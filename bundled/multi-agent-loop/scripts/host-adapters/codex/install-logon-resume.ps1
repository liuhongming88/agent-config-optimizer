param(
    [Parameter(Mandatory = $true)][string]$StatePath,
    [Parameter(Mandatory = $true)][string]$RunnerPath,
    [Parameter(Mandatory = $true)][string]$PythonPath,
    [Parameter(Mandatory = $true)][string]$TaskName,
    [switch]$Remove
)

$ErrorActionPreference = 'Stop'
$StatePath = [IO.Path]::GetFullPath($StatePath)
$RunnerPath = [IO.Path]::GetFullPath($RunnerPath)
$PythonPath = [IO.Path]::GetFullPath($PythonPath)
if ($TaskName -notmatch '^CodexAutoResume-[A-Fa-f0-9]{12}$') {
    throw 'TaskName must use CodexAutoResume- followed by 12 hexadecimal characters.'
}

$existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($Remove) {
    if ($existing) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Output "REMOVED $TaskName"
    } else {
        Write-Output "NOT_FOUND $TaskName"
    }
    exit 0
}
if ($existing) {
    throw "Task already exists. Refusing to overwrite: $TaskName"
}
foreach ($path in @($StatePath, $RunnerPath, $PythonPath)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "Required file does not exist: $path"
    }
}
$state = Get-Content -LiteralPath $StatePath -Raw | ConvertFrom-Json
if ($state.schema -ne 'codex-auto-resume-v1' -or -not $state.session_id) {
    throw 'State must be a managed Codex session with a captured session ID.'
}
if ($state.status -notin @('running', 'blocked')) {
    throw "State status '$($state.status)' is not eligible for logon recovery."
}

$arguments = '"{0}" recover --state "{1}"' -f $RunnerPath, $StatePath
$action = New-ScheduledTaskAction -Execute $PythonPath -Argument $arguments -WorkingDirectory (Split-Path -Parent $RunnerPath)
$trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 25) -StartWhenAvailable
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'Resume one interrupted, supervised Codex CLI session after this user logs on.' | Out-Null
Write-Output "REGISTERED $TaskName trigger=AtLogOn user=$env:USERNAME run_level=Limited"
