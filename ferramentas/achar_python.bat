@echo off
REM Descobre qual comando do Python funciona neste PC e guarda em PY
set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY (
    for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%D\python.exe" set "PY="%%D\python.exe""
)
if not defined PY (
    for /d %%D in ("C:\Program Files\Python3*") do if exist "%%D\python.exe" set "PY="%%D\python.exe""
)
if not defined PY (
    for /d %%D in ("C:\Python3*") do if exist "%%D\python.exe" set "PY="%%D\python.exe""
)
if not defined PY (
    echo.
    echo [ERRO] Nao achei o Python neste PC.
    echo Instale pelo site python.org e marque "Add python.exe to PATH" na instalacao.
    echo.
    pause
    exit /b 1
)
REM caminho do python.exe e do pythonw.exe (o "w" roda sem janela preta)
set "PYEXE="
for /f "usebackq delims=" %%i in (`%PY% -c "import sys; print(sys.executable)"`) do set "PYEXE=%%i"
set "PYW=%PYEXE:python.exe=pythonw.exe%"
if not exist "%PYW%" set "PYW=%PYEXE%"
