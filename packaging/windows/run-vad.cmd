@echo off
setlocal
if not exist "%~dp0runtime\python.exe" (
    echo Error: the bundled Python runtime is missing. Re-extract the entire archive. 1>&2
    exit /b 2
)
"%~dp0runtime\python.exe" -B -m vad_offline %*
exit /b %ERRORLEVEL%
