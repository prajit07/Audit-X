# stop_all.ps1 — kill server, dashboard, agent processes on Windows
$ErrorActionPreference = "SilentlyContinue"

Set-Location (Join-Path $PSScriptRoot "..")

# Free up the well-known ports
foreach ($port in 8000, 8501) {
  $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
  foreach ($c in $conns) {
    Write-Host "[+] killing PID $($c.OwningProcess) on port $port"
    Stop-Process -Id $c.OwningProcess -Force
  }
}

# Kill by process name as a fallback (anything started by our launchers)
foreach ($name in "python", "streamlit", "uvicorn") {
  Get-Process -Name $name -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -like "*MSME*" -or $_.CommandLine -like "*server.py*" -or $_.CommandLine -like "*dashboard.py*" -or $_.CommandLine -like "*agent.py*" } |
    ForEach-Object { Stop-Process -Id $_.Id -Force; Write-Host "[+] stopped $($_.ProcessName) PID $($_.Id)" }
}

Write-Host "[+] stop complete."
