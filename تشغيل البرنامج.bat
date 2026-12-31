@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist "%LOCALAPPDATA%\Programs\Python\Python315\pythonw.exe" (
    start "" "%LOCALAPPDATA%\Programs\Python\Python315\pythonw.exe" "%~dp0main.py" %*
) else (
    where pythonw >nul 2>nul
    if %errorlevel%==0 (
        start "" pythonw "%~dp0main.py" %*
    ) else (
        python "%~dp0main.py" %*
    )
)
