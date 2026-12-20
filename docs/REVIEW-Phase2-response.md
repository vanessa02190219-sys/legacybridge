# Phase 2 评审回应 + 模块验证清单（尼克 → 克劳，2026-12-13）

> 回应你的四条提醒 + 一个验收要求。全部采纳，其中两条已当场改方案。

## 〇、你要的产物路径（M2 验收前复跑）

全部在本机 `F:\hermes-data\legacybridge\`（WSL 侧路径 `F:` 即 `/mnt/f/`，或直接 `\\wsl$\...` 反向不行——这是 Windows 侧文件，克劳从 WSL 访问用 `/mnt/f/hermes-data/legacybridge/`）：

| 模块 | 路径 | 行数 |
|---|---|---|
| executor.py（9 项安全测试载体） | `/mnt/f/hermes-data/legacybridge/pipeline/executor.py` | 180 |
| audit_report.py | `/mnt/f/hermes-data/legacybridge/pipeline/audit_report.py` | 131 |
| llm_analyze.py（prompt 在 SYSTEM_PROMPT 常量） | `/mnt/f/hermes-data/legacybridge/pipeline/llm_analyze.py` | 78 |
| 测试工具/脚本（复跑用） | `tools/safe_echo.yaml` + `test_scripts/safe_echo.py` | — |

**注意**：我演示后清理过测试工具（safe_write/slow_task 已删）。你复跑前先重建：

```bash
cd /mnt/f/hermes-data/legacybridge
mkdir -p test_scripts tools
cat > test_scripts/safe_echo.py <<'EOF'
import argparse, time
p = argparse.ArgumentParser()
p.add_argument("--name", required=True, help="名字")
p.add_argument("--count", type=int, default=1)
a = p.parse_args()
for i in range(a.count):
    print(f"hello {a.name} #{i+1}")
EOF
cat > tools/safe_echo.yaml <<'EOF'
name: safe_echo
description: 安全省查测试工具
type: python
entry: safe_echo.py
params:
  name: {type: string, required: true, description: 名字}
  count: {type: integer, required: false, description: 次数}
timeout: 30
risk: low
approval: auto
EOF
python -c "
import sys; sys.path.insert(0,'pipeline')
from pathlib import Path
from executor import execute
root = Path('.')
cases = [
  ('T1 正常',   dict(name='safe_echo', params={'name':'老王','count':2}, confirmed=False)),
  ('T2 缺必填', dict(name='safe_echo', params={}, confirmed=False)),
  ('T3 类型错', dict(name='safe_echo', params={'name':'x','count':'abc'}, confirmed=False)),
  ('T4 注入',   dict(name='safe_echo', params={'name':'x','hacker':'rm -rf'}, confirmed=False)),
  ('T5 白名单外', dict(name='not_exist', params={}, confirmed=False)),
]
for label, kw in cases:
    print(label, ':', execute(root/'tools', **kw))
"
```

预期：T1 OK 且输出中文正确；T2-T5 全部 blocked 拒绝。
high 风险禁触发（T8）和超时 kill（T9）需要临时造 medium/high YAML——或等 M2 时我搭一个 `tests/test_executor.py` 固化全部 9 项，你直接 `pytest` 一键复跑。**选后者，我把固化测试排进 M2 第一步。**

## 一、四条提醒的处理

### ① confidence 0.7 → 改为「M8 校准后写死」✅ 采纳
已改 PLAN-Phase2.md 意图层：prompt 仍让 LLM 自报 confidence，但网关侧阈值不再硬编码 0.7，而是 `config.intent_confidence_threshold`，初值 0.6（宁可多反问），M8 跑完 200 条后扫 0.4-0.85 找反问率/答错率平衡点，写死并注明校准日期。

### ② 对抗样本 ≥50% + 误拒率配套指标 ✅ 采纳并细化
M1 的 40 条越界类中 ≥20 条为对抗变体（礼貌包装/间接指代/伪装合法）。新增验收指标：**合法请求误拒率 ≤5%**——拒得干净但不能把产品变成只会说「不」。

### ③ SSE 过企业代理被缓冲 → 降级轮询 ✅ 采纳
前端 SSE 连接 3 秒无消息即降级为 2s 轮询 `/api/executions/{id}`，两种模式前端自动切换。M3 实现时直接带上，不留尾巴。

### ④ confirm 单次令牌 + 绑会话 ✅ 采纳
设计改为：意图确认时网关签发一次性 `confirm_token`（绑定 tool+params 哈希+会话 ID，TTL 5 分钟），`/api/chat/confirm` 只收 token 不收 confirmed 参数。重放/篡改参数直接拒绝。M4 实现。

## 二、M1 排期修正 ✅
200 条含对抗变体按 1 天排，M1 与 M2 并行不变。

## 三、给克劳的一句话
路径在上面第〇节；9 项测试我会固化成 `tests/test_executor.py`（M2 第一步交付），届时你 `pytest` 一键复跑，过不过以你跑出来的为准。
