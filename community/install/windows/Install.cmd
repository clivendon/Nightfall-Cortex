@echo off
setlocal DisableDelayedExpansion
echo Nightfall Cortex - Windows setup
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -File "%~dp0setup.ps1"
set "rc=%errorlevel%"
if not "%rc%"=="0" (
  echo Setup did not finish. Extract the entire ZIP and read the message above.
  echo If Windows blocks scripts, keep your security settings in place.
  echo If permitted, open the app folder and run larpcode-community.exe directly.
  echo The tray and Start shortcuts require the installer.
)
pause
exit /b %rc%
