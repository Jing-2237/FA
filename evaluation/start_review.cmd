@echo off
setlocal
cd /d "%~dp0"
echo WISE 100   http://127.0.0.1:18761/
echo Keep this window open while reviewing. Press Ctrl+C to stop.
py -3.12 -B review_server.py
if errorlevel 1 pause
