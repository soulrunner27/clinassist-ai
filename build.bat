@echo off
REM ============================================================
REM  ClinAssist AI - Windows 10/11 build script (zero cost)
REM  Creates a clean build venv, runs the tests, then builds:
REM     dist\ClinicalAIAssistant\ClinicalAIAssistant.exe
REM ============================================================
setlocal
cd /d "%~dp0"

REM Find a real Python >= 3.11 (skips the Microsoft Store "python" alias stub).
set "PY="
call :try_py "py -3"
if not defined PY call :try_py "python"
for %%V in (313 312 311) do (
    if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" call :try_py "\"%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe\""
    if not defined PY if exist "%ProgramFiles%\Python%%V\python.exe" call :try_py "\"%ProgramFiles%\Python%%V\python.exe\""
)
if not defined PY (
    echo [ERROR] Python 3.11+ not found. Install it from https://www.python.org/downloads/windows/
    exit /b 1
)

if not exist ".venv_build\Scripts\python.exe" (
    echo [1/4] Creating clean build environment .venv_build ...
    %PY% -m venv .venv_build || exit /b 1
)
set "VPY=.venv_build\Scripts\python.exe"

echo [2/4] Installing dependencies ...
"%VPY%" -m pip install --quiet --upgrade pip
"%VPY%" -m pip install --quiet -r requirements.txt || exit /b 1

echo [3/4] Running tests ...
"%VPY%" -m pytest -q || (
    echo [ERROR] Tests failed - build aborted.
    exit /b 1
)

echo [4/4] Building ClinicalAIAssistant.exe ...
"%VPY%" -m PyInstaller --noconfirm --clean build_windows.spec || exit /b 1

if not exist "dist\ClinicalAIAssistant\ClinicalAIAssistant.exe" (
    echo [ERROR] Build finished but the executable was not found.
    exit /b 1
)
echo.
echo Build complete: dist\ClinicalAIAssistant\ClinicalAIAssistant.exe
echo Your cases are stored in %%LOCALAPPDATA%%\ClinAssistAI\ (not inside dist).
endlocal
exit /b 0

:try_py
set "CAND=%~1"
set "CAND=%CAND:\"="%"
%CAND% -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul && set "PY=%CAND%"
exit /b 0
