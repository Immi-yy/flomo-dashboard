#!/bin/bash
# 双击启动（macOS / Linux）。第一次会自动生成样例数据。
cd "$(dirname "$0")" || exit 1

if ! command -v python3 >/dev/null 2>&1; then
  echo "没有找到 python3，请先安装 Python 3.10+：https://www.python.org/downloads/"
  read -r -p "按回车退出…" _
  exit 1
fi

if [ ! -f data/flomo.sqlite ]; then
  echo "第一次启动，先生成样例数据…"
  python3 app.py demo
fi

python3 app.py serve --open
