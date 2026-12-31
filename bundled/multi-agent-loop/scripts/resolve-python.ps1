function Resolve-OptimizerPython {
    param([string]$PythonPath)
    $candidates = if ($PythonPath) { $PythonPath } else {
        (Get-Command python.exe,python3.exe,py.exe -CommandType Application -All -ErrorAction SilentlyContinue).Source
        Get-ChildItem -Path "$env:LOCALAPPDATA\Programs\Python\Python*\python.exe" -File -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FullName
    }
    foreach ($exe in $candidates) {
        if (-not $exe -or -not (Test-Path -LiteralPath $exe -PathType Leaf)) { continue }
        if ($exe -match '\\Microsoft\\WindowsApps\\python3?\.exe$' -and (Get-Item -LiteralPath $exe).Length -eq 0) { continue }
        $resolved = & $exe -I -c 'import sys; print(sys.executable) if sys.version_info >= (3,11) else sys.exit(1)'
        if ($LASTEXITCODE -eq 0 -and $resolved -and (Test-Path -LiteralPath $resolved -PathType Leaf)) { return $resolved }
    }
    throw 'Python 3.11+ required. Supply -PythonPath with the full path to python.exe.'
}
