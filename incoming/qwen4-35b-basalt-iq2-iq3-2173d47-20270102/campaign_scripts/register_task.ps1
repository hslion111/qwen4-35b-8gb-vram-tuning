param(
    [Parameter(Mandatory = $true)]
    [string]$At,
    [string]$TaskName = "Qwen4-Basalt-IQ2-IQ3-2173d47-20270102"
)

$ErrorActionPreference = "Stop"
$ScriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$Launcher = Join-Path $ScriptRoot "launch.ps1"
$PowerShell = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
$StartAt = [datetime]::Parse($At)
$CurrentUser = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name

if (-not (Test-Path -LiteralPath $Launcher)) {
    throw "Launcher not found: $Launcher"
}

$action = New-ScheduledTaskAction `
    -Execute $PowerShell `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$Launcher`"" `
    -WorkingDirectory $ScriptRoot
$trigger = New-ScheduledTaskTrigger -Once -At $StartAt
$principal = New-ScheduledTaskPrincipal `
    -UserId $CurrentUser `
    -LogonType Interactive `
    -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries:$false `
    -DontStopIfGoingOnBatteries:$false `
    -StartWhenAvailable `
    -WakeToRun `
    -ExecutionTimeLimit (New-TimeSpan -Days 3) `
    -MultipleInstances IgnoreNew

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $action `
    -Trigger $trigger `
    -Principal $principal `
    -Settings $settings `
    -Description "Qwen4-35B-A3B Basalt IQ2/IQ3 matrix and >5x overflow campaign" `
    -Force | Out-Null

$task = Get-ScheduledTask -TaskName $TaskName
$info = Get-ScheduledTaskInfo -TaskName $TaskName
[pscustomobject]@{
    task_name = $task.TaskName
    state = $task.State.ToString()
    next_run_time = $info.NextRunTime.ToString("o")
    action = $task.Actions[0].Execute
    arguments = $task.Actions[0].Arguments
    user = $task.Principal.UserId
    run_level = $task.Principal.RunLevel.ToString()
} | ConvertTo-Json -Depth 4
