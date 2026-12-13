@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
set UV_PYTHON=3.12
if exist D:\uv-cache (
  set UV_CACHE_DIR=D:\uv-cache
  set UV_LINK_MODE=hardlink
)
if not exist dist\index.html (
  call npm.cmd ci --no-audit --no-fund || goto finish
  call npm.cmd run build || goto finish
)
echo 松忆：启动完成后打开 http://127.0.0.1:8765
echo 请保持本窗口开启，按 Ctrl+C 可退出。
uv run --frozen python main.py --paired
:finish
pause
