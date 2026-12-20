# 遗珠 LegacyBridge

> 企业存量脚本的「AI 审计 + 封装 + 受控执行」框架——让没人敢动的祖传脚本，变成自然语言一句话就能安全调度的工具。

**卖的是「AI 审计 + 接桥」，不是「统一入口」。** 脚本留在原地原地跑，遗珠只负责看懂它、登记它、安全地调它。

## 五层架构

```
口语「看下金融日报」
  ↓ ① 意图层：0.6B LoRA 快通道(1-2s) → 8B 兜底(新说法零训练即支持)
  ↓ ② 确认层：确认卡 + 一次性 token（绑 tool+params 哈希+session，TTL 300s）
  ↓ ③ 网关层：FastAPI，环回绑定 + Host/Origin 校验（防 DNS rebinding）
  ↓ ④ 执行层 executor（唯一安全层）：白名单 → Schema → 审批 → entry 信任边界 → 进程树超时杀
  ↓ ⑤ 审计层：jsonl 追加链 + SQLite + 改级审计（谁/何时/从什么级改到什么级）
```

安全四闸（每条都有攻击链回归测试）：
- **风险分级**：low=自动放行 / medium=需确认 / high=禁止模型触发（连管理接口降级都要管理令牌+审计）
- **token 即能力**：客户端自报 `confirmed` 已废除，medium/high 必须持签发 token
- **执行白名单**：只有 `tools/*.yaml` 登记的工具可跑；entry 绝对路径/仓库外穿越一律拒绝
- **进程树治理**：超时不只杀主进程，wmic/killpg 整棵树清掉（venv shim 陷阱已处理）

## 快速开始

```bash
# 1. 安装（Python 3.11+）
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 2. 配置凭据
cp .env.example .env   # 按需填入（B站 cookie / FinnHub key 等）

# 3. 启动
python -m uvicorn gateway.app:app --host 127.0.0.1 --port 8090
# 浏览器打开 http://127.0.0.1:8090/ui/
```

可选：接入本地意图模型（不接则对话页 stub 拒绝，工具管理/审计/运行记录照常可用）

```bash
# llama.cpp + Qwen3-8B（语义兜底，新说法零训练支持）
llama-server -m Qwen3-8B-Q4_K_M.gguf --port 8091 ...
# 重启网关
LB_8B_INTENT=1 python -m uvicorn gateway.app:app --host 127.0.0.1 --port 8090
```

## 测试

```bash
python -m pytest tests/ -q     # 56 passed 基线（安全层 T1-T10 / 攻击链回归 / 边界测试）
```

## 设计模板库

`ui-styles/` 内置四端 × 5 套设计 token（网页/APP/小程序/公众号），提炼自 ant-design、
element、semi-design、arco、fluentui、vant、weui、tdesign、nutui 等大厂开源系统的
**真实源码**。全部与前端共用同一批 CSS 变量名，换肤只换 `:root` 一组变量。

## 目录

| 路径 | 内容 |
|---|---|
| `pipeline/` | 审计管线（detect/static/llm/generate）+ executor 安全执行器 |
| `gateway/` | FastAPI 网关 + 意图路由（0.6B/8B 两级）+ token/jobs/SQLite |
| `tools/` | 工具登记 YAML（风险/Schema/entry，每条执行实时重读）|
| `frontend/` | Vue3 + Naive UI 四页前端（对话/工具管理/审计/运行记录）|
| `ui-styles/` | 设计 token 模板库 |
| `tests/` | 56 项测试（含攻击链回归）|
| `docs/` | 方案、里程碑验收、全量执行验证、评审整改记录 |

## 安全模型

LLM **只理解不执行**——它选工具、提参数，真正的执行永远经过 executor 的四道闸。
意图模型给出的一切（工具名/参数/风险）都会被白名单、Schema、审批、路径边界重新校验。
8B 幻觉出的多余参数会被 Schema 精确拦下反问——纵深防御各层互不信任。

## License

MIT
