# M4 意图层 + 一次性 confirm_token

> 2026-12-16 尼克 | 依赖 M1 模型 + M2 网关；执行仍走 executor

## 流程

```
POST /api/chat  {text, session_id?}
  → 理解确认卡（不执行）
     可确认：签发 confirm_token（绑 tool + params 哈希 + session，TTL 5min）
     不可确认：refuse / ask / high / 低置信 / 未注册工具（附 closest 3）

POST /api/chat/confirm  {token}   ← 只收 token，extra 字段 422
  → 单次消费；重放 409；params 以签发时为准，请求里改不了
  → executor.execute(..., confirmed=True)；high 仍拦
```

## 硬规则

| 项 | 做法 |
|---|---|
| 阈值 | `config.yaml intent.confidence_threshold` 初值 **0.6**，不写死在代码；M8 校准 |
| 白名单 | 工具名不在 YAML → 拒绝 + difflib 最近 3 个 |
| high | **不签发 token**（模型选中也不给确认按钮） |
| 测试 | pytest 注入假推理，**不加载 0.6B**；含 TTL 过期 → 409 |

生产接 M1 LoRA：`gateway/intent.py get_real_inferrer()` 懒加载。默认 stub 拒绝，避免没模型时瞎选工具。

## session_id：设计如此，不是漏了

签发时 `session_id` 写入 rec 并进入 digest（存储被改 tool/params/sid 对不上）。
**confirm 请求不读 session_id**：v1 免登录，克劳 ④ 要求 body 只收 token。客户端再传一个 sid 可伪造，假绑定比不绑更糟。token 即能力。
真绑定要等有服务端登录态之后：比对 `rec["session_id"]` 与会话，仍不把 sid 放进 confirm body。

## 复跑

```bash
cd /mnt/f/hermes-data/legacybridge
python3 -m pytest tests/test_gateway.py tests/test_executor.py -v
# 预期 25 passed
```
