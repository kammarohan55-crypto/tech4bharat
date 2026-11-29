# Register the local production website for the current Windows user.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$name = 'Maaru-Mitra F17 website'
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
foreach ($file in 'backend/.venv/Scripts/python.exe', 'frontend/dist/index.html') {
    if (!(Test-Path -LiteralPath (Join-Path $root $file) -PathType Leaf)) {
        throw "Missing $file. Set up the backend and build the frontend first."
    }
}
$python = Join-Path $root 'backend/.venv/Scripts/python.exe'
$pythonw = & $python -c "from pathlib import Path; import sys; print(Path(sys._base_executable).with_name('pythonw.exe'))"
if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $pythonw -PathType Leaf)) {
    throw 'Cannot locate the windowless Python runtime used by this virtual environment.'
}
$arguments = '-I -S "backend\scripts\serve_windows.py" --port 8080'
$action = New-ScheduledTaskAction -Execute $pythonw -Argument $arguments -WorkingDirectory $root
$triggers = @(
    New-ScheduledTaskTrigger -AtLogOn -User $user
    # Also recovers the supervisor if Windows treats a process exit as a completed task.
    New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 1)
)
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
$existing = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
if ($existing) {
    if (@($existing.Actions).Count -ne 1 -or $existing.Actions.WorkingDirectory -ne $root -or $existing.Actions.Execute -ne $pythonw -or $existing.Actions.Arguments -ne $arguments) {
        throw "A different task already uses '$name'."
    }
    Set-ScheduledTask -TaskName $name -Trigger $triggers -Principal $principal -Settings $settings | Out-Null
    Enable-ScheduledTask -TaskName $name | Out-Null
    Write-Output "Updated sign-in and restart settings: $name"
    return
}
Register-ScheduledTask -TaskName $name -Action $action -Trigger $triggers -Principal $principal -Settings $settings -Description 'Serve the local Maaru-Mitra F17 website and restart it after a crash.' | Out-Null
Write-Output "Registered: $name"
