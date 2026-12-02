@echo off
setlocal EnableExtensions EnableDelayedExpansion

REM Diet roster pipeline: set up -> validate -> tests -> Excel workbook -> results page -> open.
REM   run.bat            full run, opens the results page and the Excel file, waits at the end
REM   run.bat /noopen    same, but opens nothing and does not pause (for scripts / CI)
REM Nothing is sent to ntfy / WhatsApp by this script. Use:  roster\..\.venv\Scripts\python -m roster send ...

cd /d "%~dp0"
set "OPEN=1"
if /i "%~1"=="/noopen" set "OPEN=0"

set "PY=%~dp0.venv\Scripts\python.exe"
set "OUT=%~dp0roster\output"

echo.
echo  Diet Roster
echo  ===========
echo  Results: %OUT%\results.html
echo  Excel:   %OUT%\diet_roster.xlsx
echo.

REM ---- 1. environment -------------------------------------------------------------------------
where python >nul 2>&1
if errorlevel 1 ( echo [ERROR] python not on PATH. & call :done 1 & exit /b 1 )

if not exist "%PY%" (
    echo [1/5] Creating virtual environment .venv ...
    python -m venv "%~dp0.venv"
    if errorlevel 1 ( echo [ERROR] Could not create .venv. & call :done 1 & exit /b 1 )
)

"%PY%" -c "import roster, yaml, openpyxl, httpx, pytest" >nul 2>&1
if errorlevel 1 (
    echo [1/5] Installing roster package and dependencies ...
    "%PY%" -m pip install -q -e "%~dp0roster[test]"
    if errorlevel 1 ( echo [ERROR] pip install failed. & call :done 1 & exit /b 1 )
) else (
    echo [1/5] Environment ready.
)

pushd "%~dp0roster"

REM ---- 2. validate the plan against the nutrition targets -------------------------------------
echo.
echo [2/5] Validating the 15-day plan against targets ...
"%PY%" -m roster validate
if errorlevel 1 ( echo [ERROR] Plan is outside its targets. Fix roster\roster\data\*.yaml. & popd & call :done 1 & exit /b 1 )

REM ---- 3. tests (a failure is reported but does not block the outputs) ------------------------
echo.
echo [3/5] Running tests ...
"%PY%" -m pytest -q
if errorlevel 1 ( set "TESTS=FAILED" ) else ( set "TESTS=passed" )

REM ---- 4. Excel workbook ----------------------------------------------------------------------
echo.
echo [4/5] Building the Excel roster ...
set "XLSX=built"
"%PY%" -m roster build-xlsx
if errorlevel 3 (
    set "XLSX=LOCKED - close diet_roster.xlsx in Excel and run again"
    echo [WARN] Excel file is open elsewhere; keeping the old copy and continuing.
) else if errorlevel 1 ( echo [ERROR] Workbook build failed. & popd & call :done 1 & exit /b 1 )

REM ---- 5. results page ------------------------------------------------------------------------
echo.
echo [5/5] Building the results page ...
"%PY%" -m roster report
if errorlevel 1 ( echo [ERROR] Report build failed. & popd & call :done 1 & exit /b 1 )

echo.
echo  Alert times ^(IST^):
"%PY%" -m roster schedule
popd

echo.
echo  ----------------------------------------------------------------
echo  [OK] Plan valid   Tests: !TESTS!
if "!XLSX!"=="built" ( echo  [OK] %OUT%\diet_roster.xlsx ) else ( echo  [WARN] %OUT%\diet_roster.xlsx not updated: !XLSX! )
echo  [OK] %OUT%\results.html
echo  ----------------------------------------------------------------
echo  To send real alerts: copy roster\.env.example to roster\.env, set NTFY_TOPIC, then
echo    .venv\Scripts\python -m roster send --alert lunch     ^(run from the roster folder^)
echo.

if "%OPEN%"=="1" (
    start "" "%OUT%\results.html"
    if "!XLSX!"=="built" start "" "%OUT%\diet_roster.xlsx"
)
if "!TESTS!"=="FAILED" ( call :done 1 & exit /b 1 )
call :done 0
exit /b 0

:done
if "%OPEN%"=="1" pause
exit /b %~1
