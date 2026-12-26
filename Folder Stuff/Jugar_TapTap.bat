@echo off
rem Doble clic para jugar offline (TapTap, instancia 0) con la cuenta principal (pilot01).
rem Otra cuenta: Jugar_TapTap.bat -Cuenta nuevo     Idioma: Jugar_TapTap.bat -Idioma es  (o en / zh)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Jugar_TapTap.ps1" %*
pause
