# M7 一键演示 + U 盘包

> 2026-12-16 尼克 | 不做录屏，只预填一句口语 + 三步剧情

## 演示入口

- `GET /api/demo` → `{title, prefill, steps[3]}`
- `GET /demo` → 302 `/ui/?demo=1`
- 前端顶栏三步：审计 / 工具 / 对话（输入框预填「把旧会话归档一下」）

当面剧情：扫脚本出报告 → 看封装工具 → 自然语言确认执行。

## U 盘包

```
python scripts/pack_usb.py -o dist/usb-pack
```

不含 models / node_modules / sqlite。意图模型另拷到 `models/`。
包内 `start-demo.bat` 或仓库根 `start-demo.bat`。

## 复跑

```bash
python -m pytest tests/test_gateway.py tests/test_executor.py -q
# 31 passed
```
