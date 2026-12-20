@echo off
cd /d %~dp0
set LB_REAL_INTENT=1
echo 打开浏览器: http://127.0.0.1:8090/demo
python -m uvicorn gateway.app:app --host 127.0.0.1 --port 8090
