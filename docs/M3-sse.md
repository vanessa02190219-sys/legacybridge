# M3 SSE 执行流 + 轮询降级

> 2026-12-16 尼克 | 依赖 M2 网关骨架

## 行为

```
POST /api/tools/{name}/run?async=1
  → 202 { job_id, poll, events }
       │
       ├─ GET /api/jobs/{id}/events   SSE：accepted → running → done/blocked
       └─ GET /api/jobs/{id}          轮询快照（代理把 SSE 攒住时用）
```

同步 `POST /run`（无 async）保持 M2 行为，回归测试未破。

## 约束（克劳 CONTEXT-OPTIMIZATION + 评审 ③）

| 项 | 做法 |
|---|---|
| SSE 内容 | **只推 stage**，不推 stdout 全文；done 最多带 80 字 preview |
| 代理缓冲 | 客户端：SSE **3s 无消息** → 每 **2s** `GET /api/jobs/{id}` |
| 服务端 | `X-Accel-Buffering: no` + 0.25s `ping` 事件（部分代理会因此冲刷） |
| 执行/审批 | 仍走 `executor.execute`，high 异步也是 `status=blocked` |

前端伪代码：

```
job = POST run?async=1
open SSE events
if 3s 无 event: 改 setInterval(2000, GET poll) 直到 done/blocked
```

## 复跑

```bash
cd /mnt/f/hermes-data/legacybridge
python3 -m pytest tests/test_gateway.py tests/test_executor.py -v
# 预期 20 passed
```
