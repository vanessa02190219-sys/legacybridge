# M5 SQLite：执行记录 + 意图历史

> 2026-12-16 尼克 | 替代网关侧裸 jsonl 列表；executor jsonl 审计链保留

## 库

`logs/legacybridge.sqlite`

| 表 | 内容 |
|---|---|
| executions | 网关每次 execute 的结果（含 blocked） |
| intent_history | `/api/chat` 确认卡（**不含 confirm_token**） |
| meta | jsonl 是否已导入 |

## API

- `GET /api/executions` / `{id}` 改读 SQLite；列表 stdout 仍截 200 字
- `GET /api/chat/history?session_id=` 意图历史

启动时若 jsonl 存在且尚未导入 → 一次性灌进 executions。

executor 仍写 `logs/executions.jsonl`（M0 不改）。

## 边界（克劳 2026-12-16 审阅）

- 详情 `GET /api/executions/{id}` 给全文，但写入层钉 `MAX_STDOUT_TAIL = 500`（executor 本就截 500，store 再兜一道）
- 列表与意图历史同为「最近 N 条、按 id 升序（旧→新）」
- `limit` 越界（0 / 999）由 FastAPI Query(ge=1, le=100) → 422

## 复跑

```bash
cd /mnt/f/hermes-data/legacybridge
python3 -m pytest tests/test_gateway.py tests/test_executor.py -v
# 预期 28 passed
```
