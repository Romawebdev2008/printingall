@echo off
chcp 65001 >nul
title Printing All Pro - Build Universal Win7 / Win10 Lite / Zero-.NET Package
cd /d "%~dp0"

set "BUILD_PY=python"
if exist "%~dp0.venv_win7\Scripts\python.exe" (
    set "BUILD_PY=%~dp0.venv_win7\Scripts\python.exe"
    echo [INFO] Using Universal Win7/Win10 Lite build environment ^(.venv_win7^)
) else (
    echo [WARN] .venv_win7 not found - falling back to system python
)

echo ====================================================================
echo   [1/2] Building Self-Contained Single EXE + VC++/UCRT DLLs
echo ====================================================================
"%BUILD_PY%" -B "%~dp0installer_builder\build_exe.py"
if %errorlevel% neq 0 (
    echo [ERROR] Failed to build PrintingAllPro.exe
    pause
    exit /b %errorlevel%
)

echo.
echo ====================================================================
echo   [2/2] Compiling Native Win32 NSIS Installer ^(ZERO .NET required!^)
echo ====================================================================
"%BUILD_PY%" -B "%~dp0installer_builder\build_setup_installer.py"
if %errorlevel% neq 0 (
    echo [ERROR] Failed to build PrintingAllPro_Setup.exe
    pause
    exit /b %errorlevel%
)

echo.
echo Cleaning intermediate dist_app folder...
if exist "%~dp0dist_app" rmdir /S /Q "%~dp0dist_app"

echo.
echo [DONE] Output files are ready in the release folder:
echo   - PrintingAllPro_Setup.exe     ^(Native Win32 Installer - Zero .NET^)
echo   - PrintingAllPro_Portable.exe  ^(Single-File Portable Edition^)
pause
