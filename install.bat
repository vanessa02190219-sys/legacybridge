@echo off
REM LegacyBridge 一键安装（Windows）
REM 依赖：Python 3.11+（https://www.python.org/downloads/）

where python >nul 2>nul
if errorlevel 1 (
    echo [错误] 未找到 python。请先安装 Python 3.11+ 并勾选 Add to PATH。
    pause
    exit /b 1
)

python --version
echo.
echo [1/2] 安装依赖（国内镜像）...
python -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
if errorlevel 1 (
    echo [错误] 依赖安装失败，检查网络后重试。
    pause
    exit /b 1
)

echo [2/2] 构建检查...
python -c "import fastapi, uvicorn, yaml; print('依赖 OK')"

echo.
echo 安装完成。启动方式：
echo   start-demo.bat          （带意图模型，需先装 llama.cpp + Qwen3-8B）
echo   python -m uvicorn gateway.app:app --host 127.0.0.1 --port 8090   （纯网关）
echo   浏览器打开 http://127.0.0.1:8090/ui/
pause
