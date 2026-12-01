@echo off
cd /d "%~dp0"
py acceptance.py
if errorlevel 1 (echo Acceptance checks failed.) else (echo Local acceptance checks passed.)
pause
