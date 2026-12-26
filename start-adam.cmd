@echo off
cd /d "%~dp0voice"
set HF_HUB_OFFLINE=1
".venv\Scripts\python.exe" -m adam_voice %*
