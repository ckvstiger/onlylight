@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在啟動一盞照明公司官網與報修系統...
start "" "http://127.0.0.1:8000/"
python server.py
pause
