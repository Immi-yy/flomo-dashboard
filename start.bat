@echo off
chcp 65001 >nul
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo 没有找到 Python，请先安装 Python 3.10+：https://www.python.org/downloads/
  pause
  exit /b 1
)

if not exist data\flomo.sqlite (
  echo 第一次启动，先生成样例数据…
  python app.py demo
)

python app.py serve --open
pause
