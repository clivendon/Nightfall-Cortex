@echo off
setlocal DisableDelayedExpansion
echo LarpCode Community - Windows setup
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -File "%~dp0setup.ps1"
set "rc=%errorlevel%"
if not "%rc%"=="0" echo Setup did not finish. Extract the full ZIP and check README.txt.
pause
exit /b %rc%
