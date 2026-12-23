@echo off
chcp 65001 >nul
echo ========================================================
echo   StyleForge Studio - 本地可视化网文工作台 (Edge 启动器)
echo ========================================================
set PYTHONPATH=%~dp0src
start "" msedge "http://127.0.0.1:8765"
python -m styleforge web "%~dp0my_studio_workspace" --host 127.0.0.1 --port 8765 --demo
pause
