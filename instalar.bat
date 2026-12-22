@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
for %%V in (3.12 3.13 3.14 3.11) do (
  py -%%V -c "exit()" >nul 2>&1 && (py -%%V instalar.py & goto fim)
)
python instalar.py
:fim
echo.
pause
