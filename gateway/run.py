"""启动网关：只绑 127.0.0.1:8090，不对外网暴露执行面。"""
import uvicorn

if __name__ == "__main__":
    uvicorn.run("gateway.app:app", host="127.0.0.1", port=8090, reload=False)
