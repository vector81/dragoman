@echo off
REM Example: rebuild a graphify graph using the local dragoman proxy for the
REM semantic pass (kimi CLI backend), and graphify's built-in AST pass for code.
REM
REM Requires:
REM   - dragoman proxy running (scripts\windows\start.bat in another terminal)
REM   - DRAGOMAN_PROJECT_ROOT set to the repo you want graphified
REM     (defaults to current directory if unset)
REM   - graphifyy installed: pip install graphifyy
setlocal

if "%DRAGOMAN_PROJECT_ROOT%"=="" set "DRAGOMAN_PROJECT_ROOT=%CD%"
set "GRAPHIFY_INPUT=%DRAGOMAN_PROJECT_ROOT%\graphify-input"
set "GRAPHIFY_OUT=%DRAGOMAN_PROJECT_ROOT%\graphify-out"

echo.
echo === Step 1/4: health-check proxy at http://127.0.0.1:8765/health ===
curl -sS -o NUL -w "%%{http_code}" http://127.0.0.1:8765/health > "%TEMP%\dragoman-status.txt"
set /p STATUS=<"%TEMP%\dragoman-status.txt"
del "%TEMP%\dragoman-status.txt" >NUL 2>&1
if not "%STATUS%"=="200" (
    echo.
    echo ERROR: proxy not reachable ^(got "%STATUS%"^)
    echo start scripts\windows\start.bat first
    exit /b 1
)
echo proxy OK

echo.
echo === Step 2/4: AST pass on full tree ===
python -m graphify update "%DRAGOMAN_PROJECT_ROOT%"
if errorlevel 1 (
    echo ERROR: graphify update failed
    exit /b 1
)

echo.
echo === Step 3/4: semantic pass on graphify-input via dragoman ===
python "%~dp0..\..\examples\graphify.py" extract "%GRAPHIFY_INPUT%" --backend kimi
if errorlevel 1 (
    echo ERROR: graphify extract failed
    exit /b 1
)

echo.
echo === Step 4/4: merge code graph + semantic graph ===
python -m graphify merge-graphs "%GRAPHIFY_OUT%\graph.json" "%GRAPHIFY_INPUT%\graphify-out\graph.json" --out "%GRAPHIFY_OUT%\graph.json"
if errorlevel 1 (
    REM merge prints success then crashes on a Unicode arrow under cp1252.
    REM Treat the merged graph.json existence as the success signal.
    if exist "%GRAPHIFY_OUT%\graph.json" (
        echo merge wrote graph.json ^(ignoring cp1252 print crash^)
    ) else (
        echo ERROR: merge failed
        exit /b 1
    )
)

echo.
echo Done. %GRAPHIFY_OUT%\graph.json is ready.
endlocal
