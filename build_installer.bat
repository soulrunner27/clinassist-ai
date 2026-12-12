@echo off
rem Build the one-click Windows installer: installer\Output\ClinAssistAI-Setup-<version>.exe
rem Usage: build_installer.bat 1.0.0     (runs build.bat first if dist\ is missing)
setlocal
set "VER=%~1"
if "%VER%"=="" set "VER=1.0.0"
cd /d "%~dp0"
if not exist "dist\ClinicalAIAssistant\ClinicalAIAssistant.exe" call "%~dp0build.bat" || exit /b 1
set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
  echo Inno Setup 6 not found. Install it with:  winget install JRSoftware.InnoSetup
  exit /b 1
)
"%ISCC%" /Q /DAppVersion=%VER% "installer\ClinAssistAI.iss" || exit /b 1
echo.
echo Installer ready: installer\Output\ClinAssistAI-Setup-%VER%.exe
