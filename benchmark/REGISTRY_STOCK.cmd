@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scenarios.ps1" -Action registry -State STOCK
