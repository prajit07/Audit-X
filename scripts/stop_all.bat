@echo off
REM stop_all.bat — kill server, dashboard, agent on Windows
setlocal ENABLEEXTENSIONS
set SRVPORT=8000
set DASHPORT=8501

echo [+] Killing listeners on %SRVPORT% and %DASHPORT% ...
for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":%SRVPORT% " ^| findstr LISTENING') do (
  echo   killing PID %%P on port %SRVPORT%
  taskkill /F /PID %%P >nul 2>&1
)
for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":%DASHPORT% " ^| findstr LISTENING') do (
  echo   killing PID %%P on port %DASHPORT%
  taskkill /F /PID %%P >nul 2>&1
)
echo [+] Stopping any python processes for agent / server ...
taskkill /F /FI "WINDOWTITLE eq audit-server*" >nul 2>&1
taskkill /F /FI "WINDOWTITLE eq audit-dashboard*" >nul 2>&1
taskkill /F /FI "WINDOWTITLE eq audit-agent*" >nul 2>&1
echo [+] Done.
