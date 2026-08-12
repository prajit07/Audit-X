# start_all.ps1 — PowerShell launcher (foreground variant)
# Run: powershell -ExecutionPolicy Bypass -File scripts\start_all.ps1
$ErrorActionPreference = "Stop"

Set-Location (Join-Path $PSScriptRoot "..")

if (-not (Test-Path ".env")) {
  Copy-Item ".env.example" ".env"
  Write-Host "[+] .env created from .env.example"
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
  Write-Host "[+] Creating virtualenv at .venv"
  python -m venv .venv
}
& .\.venv\Scripts\Activate.ps1
python -m pip install -q -r requirements.txt

if (-not (Test-Path "logs")) { New-Item -ItemType Directory -Path "logs" | Out-Null }

$SRVPORT = 8000
$DASHPORT = 8501
$HOST = "127.0.0.1"

function Start-Background([string]$Title, [string]$Cmd) {
  $p = Start-Process -FilePath "cmd.exe" `
    -ArgumentList "/c", "title $Title && $Cmd" `
    -WindowStyle Hidden -PassThru
  return $p
}

Write-Host "[+] server    starting  http://localhost:$SRVPORT"
$env:GRC_SERVER_URL = "http://localhost:$SRVPORT"
$env:GRC_AGENT_ID = "Agent_01"

# Use Start-Process with redirected output to log files
Start-Process -FilePath "python" -ArgumentList "server.py" `
  -RedirectStandardOutput "logs\server.log" `
  -RedirectStandardError  "logs\server.err.log" `
  -WindowStyle Hidden

Start-Sleep -Seconds 2

Write-Host "[+] dashboard starting  http://localhost:$DASHPORT"
$dashboardCmd = "streamlit run dashboard.py --server.port $DASHPORT --server.address $HOST"
Start-Process -FilePath "cmd.exe" -ArgumentList "/c", $dashboardCmd `
  -RedirectStandardOutput "logs\dashboard.log" `
  -RedirectStandardError  "logs\dashboard.err.log" `
  -WindowStyle Hidden

Write-Host "[+] agent     starting"
$agentCmd = "python agent.py"
Start-Process -FilePath "cmd.exe" -ArgumentList "/c", $agentCmd `
  -RedirectStandardOutput "logs\agent.log" `
  -RedirectStandardError  "logs\agent.err.log" `
  -WindowStyle Hidden

Write-Host ""
Write-Host "  Open http://localhost:$DASHPORT in your browser."
Write-Host "  Stop with:  scripts\stop_all.ps1"
Write-Host ""
