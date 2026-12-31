@echo off
chcp 65001 >nul
title Printing All Pro - PHP Subscription Server (Port 8000)
cd /d "%~dp0"
echo ============================================================
echo   Printing All Pro - PHP Subscription ^& Admin Website
echo   Public Website : http://127.0.0.1:8000
echo   Admin Portal   : http://127.0.0.1:8000/admin.php
echo   Default Admin  : admin / admin123
echo ============================================================
start "" "http://127.0.0.1:8000/admin.php"
if exist "C:\xampp\php\php.exe" (
    "C:\xampp\php\php.exe" -S 0.0.0.0:8000 -t "%~dp0php_site" "%~dp0php_site\router.php"
) else (
    php -S 0.0.0.0:8000 -t "%~dp0php_site" "%~dp0php_site\router.php"
)
pause
