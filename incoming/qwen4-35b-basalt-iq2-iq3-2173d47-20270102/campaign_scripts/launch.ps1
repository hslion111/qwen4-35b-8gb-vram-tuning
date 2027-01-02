param(
    [string]$OutRoot = "D:\Basalt_Eval\results\qwen4_35b_basalt_2173d47_20270102"
)

$ErrorActionPreference = "Stop"
$ScriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$Runner = Join-Path $ScriptRoot "run_campaign.py"
$Python = "C:\Users\admin\AppData\Local\Programs\Python\Python313\python.exe"
$Log = Join-Path $OutRoot "campaign_launcher.log"
$Info = Join-Path $OutRoot "launcher.json"

New-Item -ItemType Directory -Path $OutRoot -Force | Out-Null

function Write-LaunchLog {
    param([string]$Message)
    $line = "{0} {1}" -f (Get-Date).ToString("o"), $Message
    Add-Content -LiteralPath $Log -Value $line -Encoding UTF8
}

try {
    $battery = @(Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue)
    if ($battery.Count -gt 0 -and -not ($battery | Where-Object { $_.BatteryStatus -eq 2 })) {
        throw "AC power is required before starting the campaign."
    }
    if (-not (Test-Path -LiteralPath $Runner)) {
        throw "Runner not found: $Runner"
    }
    if (-not (Test-Path -LiteralPath $Python)) {
        throw "Python not found: $Python"
    }

    $info = @{
        started_at = (Get-Date).ToString("o")
        runner = $Runner
        out_root = $OutRoot
        python = $Python
        user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
    }
    $info | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $Info -Encoding UTF8
    Write-LaunchLog "Starting campaign runner."

    & $Python $Runner --all --out-root $OutRoot 2>&1 |
        ForEach-Object { "$_" } |
        Tee-Object -FilePath $Log -Append
    $exitCode = $LASTEXITCODE
    Write-LaunchLog "Runner exited with code $exitCode."
    exit $exitCode
}
catch {
    Write-LaunchLog ("Launcher failure: " + $_.Exception.Message)
    $failure = @{
        time = (Get-Date).ToString("o")
        error = $_.Exception.Message
    }
    $failure | ConvertTo-Json -Depth 4 |
        Set-Content -LiteralPath (Join-Path $OutRoot "launcher_error.json") -Encoding UTF8
    exit 1
}
