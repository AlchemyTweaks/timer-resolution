@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scenarios.ps1" -Action timer -Ms 0.5146
