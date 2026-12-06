#!/usr/bin/env bash
cd "$(dirname "$0")"
if command -v python3 >/dev/null 2>&1; then
  python3 server.py
elif command -v python >/dev/null 2>&1; then
  python server.py
else
  echo "请先安装 Python 3，或直接双击 index.html 打开后点击「选照片文件夹」。"
fi
