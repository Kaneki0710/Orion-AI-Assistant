@echo off
chcp 65001 >nul
cd /d "%~dp0"
call achar_python.bat || exit /b 1
echo Usando: %PYEXE%
"%PYEXE%" -m pip install --upgrade sounddevice pyautogui pystray pillow edge-tts
echo.
echo Pronto.
pause
