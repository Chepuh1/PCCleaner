@echo off
rem Автотесты PCCleaner: движок, система, значки. Настройки и файлы пользователя не трогаются.
chcp 65001 >nul
cd /d "%~dp0"
if exist ".venv64\Scripts\python.exe" (set "PY=.venv64\Scripts\python.exe") else (set "PY=python")
"%PY%" -m unittest discover -s tests -v
if errorlevel 1 (echo.& echo ОШИБКИ В ТЕСТАХ & pause & exit /b 1)
echo.& echo Все тесты пройдены.
if "%1"=="" pause
