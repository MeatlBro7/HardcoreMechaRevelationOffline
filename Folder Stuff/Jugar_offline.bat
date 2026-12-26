@echo off
rem Doble clic para jugar offline (beta). Para cambiar el idioma: Jugar_offline.bat es  (o en / zh)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Jugar_offline.ps1" %*
pause
