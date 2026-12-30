param(
    [switch]$Install,
    [switch]$Uninstall,
    [switch]$Status
)

$ErrorActionPreference = "Stop"

$ProjectDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PythonW = Join-Path $ProjectDir ".venv\Scripts\pythonw.exe"
$StartupDir = [Environment]::GetFolderPath("Startup")
$ShortcutPath = Join-Path $StartupDir "US Snowfall Server.lnk"
$TaskName = "US Snowfall Daily Refresh"
$LogFile = ".cache\last_auto_refresh.log"

if (-not ($Install -or $Uninstall -or $Status)) {
    $Status = $true
}

if ($Install) {
    if (-not (Test-Path $PythonW)) {
        throw "pythonw.exe not found at $PythonW"
    }

    # 1. Windows Startup shortcut for silent auto-start local server on login
    $WshShell = New-Object -ComObject WScript.Shell
    $Shortcut = $WshShell.CreateShortcut($ShortcutPath)
    $Shortcut.TargetPath = $PythonW
    $Shortcut.Arguments = "run.py --serve-only"
    $Shortcut.WorkingDirectory = $ProjectDir
    $Shortcut.Description = "Starts the local US Snowfall web map server silently on login"
    $Shortcut.WindowStyle = 7
    $Shortcut.Save()
    Write-Output "Installed Startup shortcut: $ShortcutPath"

    # 2. Task Scheduler job every 4 hours starting at midnight (StartWhenAvailable runs on next wake/boot if missed)
    $Action = New-ScheduledTaskAction `
        -Execute $PythonW `
        -Argument "build_data.py --log-file `"$LogFile`"" `
        -WorkingDirectory $ProjectDir
    $Trigger = New-ScheduledTaskTrigger -Once -At "12:00AM" -RepetitionInterval (New-TimeSpan -Hours 4)
    $Settings = New-ScheduledTaskSettingsSet `
        -StartWhenAvailable `
        -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit (New-TimeSpan -Minutes 10)
    $CurrentUser = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
    $Principal = New-ScheduledTaskPrincipal `
        -UserId $CurrentUser `
        -LogonType Interactive `
        -RunLevel Limited

    Register-ScheduledTask `
        -TaskName $TaskName `
        -Action $Action `
        -Trigger $Trigger `
        -Settings $Settings `
        -Principal $Principal `
        -Description "Refreshes US Snowfall NOAA data, live resort feeds, NWS forecast, and PNG snapshots every 4 hours starting at midnight." `
        -Force | Out-Null
    Write-Output "Installed Scheduled Task: $TaskName (Every 4 hours starting at 12:00 AM, StartWhenAvailable)"
}

if ($Uninstall) {
    if (Test-Path $ShortcutPath) {
        Remove-Item $ShortcutPath -Force
        Write-Output "Removed Startup shortcut: $ShortcutPath"
    } else {
        Write-Output "Startup shortcut not present."
    }

    $Existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($Existing) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Output "Removed Scheduled Task: $TaskName"
    } else {
        Write-Output "Scheduled Task not present."
    }
}

if ($Status) {
    Write-Output "=== US Snowfall Auto-Start & Auto-Refresh Status ==="
    if (Test-Path $ShortcutPath) {
        Write-Output "Startup Shortcut : Present ($ShortcutPath)"
    } else {
        Write-Output "Startup Shortcut : Missing"
    }

    $Task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($Task) {
        $Info = Get-ScheduledTaskInfo -TaskName $TaskName
        Write-Output "Scheduled Task   : $($Task.State) ($TaskName)"
        Write-Output "Next Run Time    : $($Info.NextRunTime)"
        Write-Output "Last Run Time    : $($Info.LastRunTime)"
        Write-Output "Last Task Result : $($Info.LastTaskResult)"
    } else {
        Write-Output "Scheduled Task   : Missing"
    }

    $FullLog = Join-Path $ProjectDir $LogFile
    if (Test-Path $FullLog) {
        Write-Output "Last Log File    : $FullLog"
    } else {
        Write-Output "Last Log File    : (none yet)"
    }
}
