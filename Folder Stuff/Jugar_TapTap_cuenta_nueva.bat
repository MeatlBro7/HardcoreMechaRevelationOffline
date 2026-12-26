@echo off
rem Doble clic: juega con la cuenta de prueba "nuevo" (jugador nuevo desde el principio).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Jugar_TapTap.ps1" -Cuenta nuevo
pause
