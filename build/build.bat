@echo off
rem Builds dist\ContosoReportingSuite-v2.0.0\ContosoReportingSuite.exe (one-dir).
rem Run from anywhere; it works from the repository root. Needs the project venv
rem (PyInstaller 6.11.1 pinned: a mismatched windowed bootloader produced an exe
rem that died on launch) and Playwright's Chromium installed
rem (.venv\Scripts\python -m playwright install chromium).
setlocal
pushd "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
    echo build.bat: .venv\Scripts\python.exe not found. Create the venv first.
    popd
    exit /b 1
)
".venv\Scripts\python" -m PyInstaller build\suite.spec --noconfirm --distpath dist --workpath build\out
set RC=%ERRORLEVEL%
popd
exit /b %RC%
