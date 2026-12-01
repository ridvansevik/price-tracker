@echo off
rem Paneli konsol penceresi olmadan acar (tarayicida http://127.0.0.1:8765)
cd /d "%~dp0"
start "" pythonw panel.py
