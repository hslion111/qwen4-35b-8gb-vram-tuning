$ErrorActionPreference = "Stop"
$csvPath = "<MODEL_ROOT>\qwen4_strata_ctx_bench.csv"
if (-not (Test-Path $csvPath)) {
  "config,bucket,ctx_pct,lines,prompt_n,cache_n,prompt_ms,prompt_tps,predicted_n,predicted_ms,predicted_tps,total_tps,draft_n,draft_accepted,wall_ms,vram_used_mib,free_ram_gb,commit_headroom_gb" | Out-File -FilePath $csvPath -Encoding utf8
}

$pyExe = "<STRATA_PYTHON_EXE>"
$strataPy = "<STRATA_CONTROL_PY>"

function Get-ResStats {
  $vram = (nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits).Trim()
  $os = Get-CimInstance Win32_OperatingSystem
  $perf = Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory
  $freeRam = [math]::Round($os.FreePhysicalMemory / 1MB, 2)
  $commitHead = [math]::Round(($perf.CommitLimit - $perf.CommittedBytes) / 1GB, 2)
  return @{ vram = $vram; freeRam = $freeRam; commitHead = $commitHead }
}

function Stop-StrataAll {
  try { Invoke-RestMethod -Uri "http://127.0.0.1:8080/unload" -Method Post -TimeoutSec 5 | Out-Null } catch {}
  Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "strata.exe" -or ($_.Name -eq "python.exe" -and $_.CommandLine -like "*strata.py*serve*") } | ForEach-Object {
    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
  }
  Start-Sleep -Seconds 3
}

function Start-StrataProfile($profilePath, $label) {
  Write-Host "=== Starting Strata [$label] ($profilePath) ==="
  Stop-StrataAll
  $argStr = "`"$strataPy`" serve --profile `"$profilePath`" --host 127.0.0.1 --port 8080 --offline --quiet"
  $proc = Start-Process -FilePath $pyExe -ArgumentList $argStr -WorkingDirectory "<PREPARED_MODEL_DIR>" -RedirectStandardOutput "<MODEL_ROOT>\strata_bench_out.log" -RedirectStandardError "<MODEL_ROOT>\strata_bench_err.log" -PassThru -WindowStyle Hidden
  for ($i = 0; $i -lt 90; $i++) {
    if ($proc.HasExited) {
      Write-Host "Strata [$label] exited early with code $($proc.ExitCode)"
      return $false
    }
    try {
      $m = Invoke-RestMethod -Uri "http://127.0.0.1:8080/v1/models" -TimeoutSec 3
      if ($m.data -and $m.data[0].status.value -eq "loaded") {
        $st = Get-ResStats
        Write-Host "Strata [$label] ready (PID $($proc.Id)), VRAM=$($st.vram)MiB, FreeRAM=$($st.freeRam)GB, CommitHead=$($st.commitHead)GB"
        return $true
      }
    } catch {}
    Start-Sleep -Seconds 2
  }
  Write-Host "Strata [$label] timed out"
  return $false
}

function Run-Bucket($cfgName, $maxCtx, $bucketName, $lines) {
  Write-Host ">>> [$cfgName] Bucket $bucketName (lines=$lines)..."
  $sb = New-Object System.Text.StringBuilder
  [void]$sb.Append("Config=$cfgName Bucket=$bucketName. Read all telemetry lines below and write a concise technical summary of sensor readings, range, and overall status.`n")
  for ($i = 1; $i -le $lines; $i++) {
    $v = (($lines * 13 + $i * 17) % 997)
    $t = 30 + (($i * 3) % 25)
    [void]$sb.Append("Line $i : sensor_alpha=$v status=nominal temp=${t}C.`n")
  }
  $body = @{
    model = "qwen4-35b-a3b-iq4xs"
    messages = @(@{ role = "user"; content = $sb.ToString() })
    max_tokens = 256
    temperature = 0
  } | ConvertTo-Json -Depth 4

  $sw = [Diagnostics.Stopwatch]::StartNew()
  $resp = Invoke-RestMethod -Uri "http://127.0.0.1:8080/v1/chat/completions" -Method Post -ContentType "application/json" -Body $body -TimeoutSec 900
  $sw.Stop()

  $t = $resp.timings
  $wallMs = $sw.ElapsedMilliseconds
  $totalTps = [math]::Round(($t.prompt_n + $t.predicted_n) / ($wallMs / 1000.0), 2)
  $ctxPct = [math]::Round(100.0 * $t.prompt_n / $maxCtx, 1)
  $st = Get-ResStats

  $row = "$cfgName,$bucketName,$ctxPct,$lines,$($t.prompt_n),$($t.cache_n),$([math]::Round($t.prompt_ms,2)),$([math]::Round($t.prompt_per_second,2)),$($t.predicted_n),$([math]::Round($t.predicted_ms,2)),$([math]::Round($t.predicted_per_second,2)),$totalTps,$($t.draft_n),$($t.draft_n_accepted),$wallMs,$($st.vram),$($st.freeRam),$($st.commitHead)"
  $row | Out-File -FilePath $csvPath -Append -Encoding utf8
  Write-Host ("<<< [$cfgName] $bucketName ($ctxPct%): prompt=$($t.prompt_n) ($($t.prompt_per_second) tok/s), decode=$($t.predicted_n) ($($t.predicted_per_second) tok/s), total=$totalTps tok/s, VRAM=$($st.vram)MiB")
}

# 1. Strata 128K optimal (currently running profile_128k_w8.json; verify or start)
$prof128 = "<PREPARED_MODEL_DIR>\profile_128k_w8.json"
$ready = $false
try {
  $m = Invoke-RestMethod -Uri "http://127.0.0.1:8080/v1/models" -TimeoutSec 3
  if ($m.data -and $m.data[0].status.value -eq "loaded" -and $m.data[0].context_length -eq 131072) {
    $ready = $true
    Write-Host "=== Using running Strata 128K (profile_128k_w8.json) ==="
  }
} catch {}
if (-not $ready) { $ready = Start-StrataProfile $prof128 "Strata-128K-w8" }

if ($ready) {
  $buckets128 = @(
    @{ name = "126K"; lines = 5300 }
  )
  foreach ($b in $buckets128) {
    Run-Bucket "Strata_128K_w8_c1600" 131072 $b.name $b.lines
  }
}

# 2. Strata 32K + Q8_0 MTP optimal (prof_32K_mtp_c1600_spec3.json)
$prof32mtp = "<PREPARED_MODEL_DIR>\prof_32K_mtp_c1600_spec3.json"
if (Start-StrataProfile $prof32mtp "Strata-32K-MTP-spec3") {
  $buckets32 = @(
    @{ name = "2K"; lines = 85 },
    @{ name = "8K"; lines = 390 },
    @{ name = "16K"; lines = 780 },
    @{ name = "24K"; lines = 1120 },
    @{ name = "31K"; lines = 1320 }
  )
  foreach ($b in $buckets32) {
    Run-Bucket "Strata_32K_MTP_c1600_spec3" 32768 $b.name $b.lines
  }
}

# 3. Restore default 128K service (profile_128k_w8.json)
[void](Start-StrataProfile $prof128 "Restore-Strata-128K-w8")
Write-Host "=== STRATA CONTEXT PERCENTILE BENCH COMPLETE ==="

