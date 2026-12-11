@echo off
rem scripts/build_fastdds_3.6.1.bat -- pure launcher shim for build_fastdds_3.6.1.ps1.
rem Logic lives entirely in the .ps1; this shim only locates powershell and
rem forwards all arguments. Usage: build_fastdds_3.6.1.bat --help
rem (ASCII-only on purpose: cmd parses batch files in the OEM codepage, and
rem  UTF-8 Chinese comments get byte-mangled by the parser.)
setlocal
chcp 65001 >nul
set "PS_SCRIPT=%~dp0build_fastdds_3.6.1.ps1"
if not exist "%PS_SCRIPT%" (
    echo [ERROR] ps1 not found: "%PS_SCRIPT%"
    exit /b 1
)
where powershell >nul 2>nul
if errorlevel 1 (
    echo [ERROR] powershell not found in PATH
    exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%PS_SCRIPT%" %*
endlocal & exit /b %ERRORLEVEL%
