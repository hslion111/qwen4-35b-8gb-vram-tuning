$ErrorActionPreference = "SilentlyContinue"
$csv = "<BENCH_OUT_DIR>\hw_monitor.csv"
"timestamp,vram_used_mib,gpu_temp_c,gpu_clock_mhz,power_w,ram_avail_gb" | Out-File -FilePath $csv -Encoding utf8
$PID | Out-File -FilePath "<BENCH_OUT_DIR>\hw_monitor.pid" -Encoding ascii
while ($true) {
  $ts = Get-Date -Format "yyyy-MM-ddTHH:mm:ss"
  $gpu = (nvidia-smi --query-gpu=memory.used,temperature.gpu,clocks.gr,power.draw --format=csv,noheader,nounits).Trim()
  $parts = $gpu -split ",\s*"
  $os = Get-CimInstance Win32_OperatingSystem
  $ramAvail = [math]::Round($os.FreePhysicalMemory / 1MB, 2)
  "$ts,$($parts[0]),$($parts[1]),$($parts[2]),$($parts[3]),$ramAvail" | Out-File -FilePath $csv -Append -Encoding utf8
  Start-Sleep -Seconds 2
}

