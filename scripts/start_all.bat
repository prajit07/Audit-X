@echo off
REM start_all.bat — Windows launcher: server + dashboard + agent
REM Run from the repo root: scripts\start_all.bat
setlocal ENABLEEXTENSIONS ENABLEDELAYEDEXPANSION

cd /d "%~dp0\.."

if not exist .env (
  copy .env.example .env >nul
  echo [+] .env created from .env.example
)

if not exist .venv\Scripts\python.exe (
  echo [+] Creating virtualenv at .venv
  python -m venv .venv
  if errorlevel 1 goto :err
)

call .venv\Scripts\activate.bat
python -m pip install -q -r requirements.txt
if errorlevel 1 goto :err

if not exist logs mkdir logs

set SRVPORT=8000
set DASHPORT=8501
set HOST=127.0.0.1

start "audit-server" /B cmd /c "python server.py > logs\server.log 2>&1"
echo [+] server    pid running  http://localhost:%SRVPORT%

timeout /t 2 /nobreak >nul

start "audit-dashboard" /B cmd /c "set GRC_SERVER_URL=http://localhost:%SRVPORT%^& streamlit run dashboard.py --server.port %DASHPORT% --server.address %HOST% > logs\dashboard.log 2>&1"
echo [+] dashboard pid running  http://localhost:%DASHPORT%

start "audit-agent" /B cmd /c "set GRC_SERVER_URL=http://localhost:%SRVPORT%^& set GRC_AGENT_ID=Agent_01^& python agent.py > logs\agent.log 2>&1"
echo [+] agent     pid running

echo.
echo   Logs:
echo     type logs\server.log
echo     type logs\dashboard.log
echo     type logs\agent.log
echo.
echo   Open http://localhost:%DASHPORT% in your browser.
echo.
echo   Close all CMD windows from this script to stop.
goto :eof

:err
echo [!] Setup failed. See messages above.
exit /b 1
