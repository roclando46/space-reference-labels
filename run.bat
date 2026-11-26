@echo off
cd /d "%~dp0"
start "" http://localhost:8080/
python -m labels_app --port 8080
