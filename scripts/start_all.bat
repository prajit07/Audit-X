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
python -m pip install -r requirements.txt
if errorlevel 1 goto :err

if not exist logs mkdir logs

set SRVPORT=8000
set DASHPORT=8501
set HOST=127.0.0.1

echo [+] Starting Server in new window...
start "AuditChain Server (:8000)" cmd /k "call .venv\Scripts\activate.bat && python server.py"

timeout /t 3 /nobreak >nul

echo [+] Starting Dashboard in new window...
start "AuditChain Dashboard (:8501)" cmd /k "call .venv\Scripts\activate.bat && set "GRC_SERVER_URL=http://localhost:%SRVPORT%" && streamlit run dashboard.py --server.port %DASHPORT% --server.address %HOST%"

timeout /t 2 /nobreak >nul

echo [+] Starting Edge Agent in new window...
start "AuditChain Edge Agent" cmd /k "call .venv\Scripts\activate.bat && set "GRC_SERVER_URL=http://localhost:%SRVPORT%" && set "GRC_AGENT_ID=Agent_01" && python agent.py"

echo.
echo   ==================================================
echo   [+] AuditChain Guard is up and running!
echo   ==================================================
echo   - Server API:  http://localhost:%SRVPORT%
echo   - Dashboard:   http://localhost:%DASHPORT%
echo.
echo   Separate window popped up for Server, Dashboard, and Agent.
echo   Close those windows when you want to stop the app.
goto :eof

:err
echo [!] Setup failed. See messages above.
exit /b 1
