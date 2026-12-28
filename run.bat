@echo off
title Air Whiteboard
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo The folder .venv is missing. README.md explains how to create it.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" main.py
if errorlevel 1 (
    echo.
    echo Air Whiteboard stopped with an error. The messages above say why.
    pause
)
