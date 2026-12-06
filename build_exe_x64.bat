@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem ================================================================
rem   Сборка PCCleaner для Windows x64
rem
rem   build_exe_x64.bat           папка dist\PCCleaner\ (PCCleaner.exe + _internal)
rem                               и архив dist\PCCleaner_x64_ВЕРСИЯ.zip для раздачи.
rem                               Запускается почти мгновенно: ничего не распаковывает.
rem   build_exe_x64.bat onefile   один файл dist\PCCleaner_x64.exe. Удобно носить,
rem                               но при каждом запуске распаковывается во временную
rem                               папку (+1-3 секунды к старту).
rem ================================================================
set MODE=onedir
if /i "%~1"=="onefile" set MODE=onefile
echo Сборка PCCleaner (%MODE%)
echo.

if not exist "cleaner.py" (
    echo [ОШИБКА] cleaner.py не найден в папке %~dp0
    pause
    exit /b 1
)
if not exist "pcc\__init__.py" (
    echo [ОШИБКА] Нет папки пакета pcc рядом с cleaner.py
    pause
    exit /b 1
)

set BITS=
for /f %%i in ('py -3-64 -c "import struct;print(struct.calcsize('P')*8)" 2^>nul') do set BITS=%%i
if not "%BITS%"=="64" goto no64

if not exist .venv64\Scripts\activate.bat py -3-64 -m venv .venv64
if not exist .venv64\Scripts\activate.bat goto fail
call .venv64\Scripts\activate.bat

python -m pip install --disable-pip-version-check -q pyinstaller pillow
if errorlevel 1 goto fail

echo Проверяю программу автотестами...
python -m unittest discover -s tests
if errorlevel 1 goto testfail
echo.

rem Значок программы (16-256 px), если его нет
if not exist app.ico python cleaner.py --export-icon app.ico
if errorlevel 1 goto fail

rem Временные файлы сборки — в %%TEMP%%: внутри OneDrive PyInstaller не может удалить папку build
set WORK=%TEMP%\pcc_build
for /f %%v in ('python tools\version_info.py "%WORK%\version_info.txt"') do set VER=%%v
if "%VER%"=="" goto fail

rem --noupx: сжатые UPX файлы антивирусы чаще считают подозрительными
set COMMON=--noconfirm --clean --windowed --noupx --icon "%~dp0app.ico" --version-file "%WORK%\version_info.txt" --workpath "%WORK%" --specpath "%WORK%" --distpath "%~dp0dist" --exclude-module tests

if "%MODE%"=="onefile" (
    python -m PyInstaller %COMMON% --onefile --name PCCleaner_x64 cleaner.py
    if errorlevel 1 goto fail
    echo.
    echo Готово! Файл: %~dp0dist\PCCleaner_x64.exe
) else (
    python -m PyInstaller %COMMON% --onedir --contents-directory _internal --name PCCleaner cleaner.py
    if errorlevel 1 goto fail
    powershell -NoProfile -Command "Compress-Archive -Path 'dist\PCCleaner\*' -DestinationPath 'dist\PCCleaner_x64_%VER%.zip' -Force"
    echo.
    echo Готово!
    echo   Программа: %~dp0dist\PCCleaner\PCCleaner.exe
    echo   Архив для раздачи: %~dp0dist\PCCleaner_x64_%VER%.zip
)
if "%~2"=="" pause
exit /b 0

:testfail
echo.
echo [ОШИБКА] Автотесты не прошли — сборка остановлена. Подробности: run_tests.bat
pause
exit /b 1

:no64
echo [ОШИБКА] Не найден 64-битный Python. Установите его командой:   py install 3-64
pause
exit /b 1

:fail
echo.
echo [ОШИБКА] Сборка не удалась. Прочитайте сообщения выше.
pause
exit /b 1
