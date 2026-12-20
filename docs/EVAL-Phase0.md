# LegacyBridge Phase 0 — 草稿质量评估报告

> 2026-12-13，尼克 | 语料：克劳 scripts/ 活代码 11 个 + 自造测试 3 个
> 模式：纯静态（`--no-llm`），LLM 语义层未接入（本机无端点）

## 一、总结果

| 语料 | 数量 | 出草稿 | 备注 |
|---|---|---|---|
| 克劳真实脚本 | 11 | 11/11 | xai-call/close-linked-verifications/financial-digest/bilibili_reply/news-crawler/report-blocker/session-archive/session-cleanup/shadowreaper-finance/world-cup-predictor/heartbeat-log |
| 自造测试 | 3 | 3/3 | py/ps1/bat 各一 |

## 二、静态层能力清单（真实语料验证过）

| 能力 | 证据 |
|---|---|
| argparse 参数提取 + required 判定 | close-linked-verifications: 6 参数全对（code 必填，price/pnl/date/reason 有 default→非必填，dry-run→boolean） |
| argparse help 文本进 description | 「6 位标的代码，如 002245」零 token 直接进草稿 |
| shell 位置参数 + env 候选 | xai-call: `$1`→参数，内部变量 RESP/BODY/KEY 剔除，只剩 XAI_PROXY |
| 硬编码候选（路径/URL/IP/日期） | shadowreaper-finance 捞出 4 个行情 API 域名 + 内网代理 IP |
| 副作用→风险评级 | 网络请求→high；Copy-Item 写文件→medium+manual；纯本地→low |
| LLM 端点故障降级 | 端点 404 时静态草稿照常产出 |

## 三、关键发现（对产品假设的直接冲击）

### 发现 1：「参数化是伪命题」风险出现第一个实锤 ⚠️

11 个真实脚本中 **4 个真零参数**（bilibili_reply、news-crawler、session-archive、world-cup-predictor）——数据全部写死在代码里（bilibili_reply 连 cookie、评论内容、oid 都是硬编码）。

**含义**：这类脚本无法封装成「可参数化工具」，只能「原样执行」或「重写」。原方案 §7 担心的生死线问题在自家语料里就出现了。产品设计中「声明式 YAML 封装器」对这类脚本退化成「一键运行按钮」——这不是缺陷，但产品话术和前端形态要覆盖这种情况（工具可以 0 参数，但不能假造参数）。

### 发现 2：硬编码敏感信息是审计层独有价值 🔑

bilibili_reply.py 的源码里**明文 B 站 cookie + csrf token**。企业场景里这类「凭据写死在脚本里」的存量资产极常见——静态分析层可以把「检测凭据/密钥硬编码」做成审计报告的标配输出，这是**独立于封装、单独可卖的点**，印证了「审计那一半单独有价值」的定位。

（后续把 cookie/token/password 模式加进 hardcoded 检测清单。）

### 发现 3：静态层天花板清晰，LLM 层的活已圈定

静态层拿不到的：
- xai-call `$1` 的业务语义（=提问文本）
- report-blocker 各参数的业务含义（有 help 的已覆盖，没 help 的束手无策）
- 脚本「干什么」的一句话中文描述
- 金融/爬虫类脚本的风险细分（写数据库 vs 写日志文件应不同级）

→ 这正是 7B 语义层的任务清单，接上端点后按此验收。

## 四、修复记录（本轮）

| 问题 | 修复 |
|---|---|
| hardcoded 抓进中文长文本（语料字符串） | >80 字符过滤 |
| argparse 正则层假参数 | 删噪声模式，全走 AST |
| store_true/default 误标 required | AST 关键字判断 |
| shell 内部变量当参数 | 赋值变量 + 系统环境变量剔除 |

## 五、下一步（按优先级）

1. ~~凭据硬编码检测~~ ✅ **2026-12-13 完成**：`audit_report.py` 生成审计报告，实测 20 脚本 / 3 处真凭据 / 误报清零
2. ~~接 7B 端点验证语义层~~ ✅ **2026-12-13 完成**：llama.cpp(MIT) + Qwen3-8B Q4_K_M，纯 CPU（i7-7700/32GB）实测 90-300 秒/脚本，10/10 语义草稿全通过
3. 0 参数脚本的「一键运行」YAML 形态设计
4. 口语测试集（Phase 2 用，按克劳纠错口径造）

## 七、语义层实测补录（2026-12-13 晚）

| 项 | 结果 |
|---|---|
| 端点 | llama.cpp server（MIT 开源，F:\AI\llama.cpp），8091 端口常驻，`start-server.bat` 一键启动 |
| 模型 | Qwen3-8B Q4_K_M 5.03GB（hf-mirror 下载），加载 ~10s |
| 速度 | 短源码 ~90s/脚本；长源码（>200行）需要 300s 超时——120s 会超时 3/10 |
| 语义质量 | 中文 description、参数业务含义、风险评级理由全部达标；工具名需 prompt 约束 + 正则硬校验（曾起出「世界杯预测引擎」，加约束后正常）|
| 降级 | LLM 超时/故障 → 静态草稿照常产出，管线不中断（已实测）|
| 坑 | ① 本机 GitHub 直连通、挂代理反而 TLS 挂——下载全走 Python urllib 直连 ② 8081 端口被占，换 8091 ③ curl schannel 传中文会编码损坏，测试一律走 Python |

## 九、审计模块（2026-12-13 晚，新增交付物）

`pipeline/audit_report.py` —— **售前独立敲门砖**，纯静态零 AI 调用，几秒出报告，源码不出本机：

| 报告章节 | 内容 |
|---|---|
| 总览 | 脚本数 / 凭据硬编码处数 / 硬编码业务值 / 零参数脚本 / 高风险脚本 |
| 🔴 凭据硬编码 | 行号 + 类型 + 掩码值（`SESS******** (len=303)`），明文绝不落盘 |
| 脚本清单 | 类型 / 参数数 / 风险等级 / 副作用 |
| ⚠️ 零参数脚本 | 「不能参数化，只能原样执行或重写」——销售话术的诚实边界 |
| 🟡 硬编码业务值 | 路径/URL/IP/日期，参数化候选 |

**误报处理**：路径（`SESSIONS_DIR=`）、f-string 变量引用（`{FINNHUB_API_KEY}`）、占位符（`xxx`/`your_`）全部排除。
**实测**：全项目 20 个脚本 → 3 处真凭据（bilibili cookie+csrf、finnhub API key）+ 10 个零参数脚本，误报 0。


## 八、结论（更新）

Phase 0 双层管线全部闭环：静态层 14/14、语义层 10/10。产品核心假设第一个实锤（4/11 零参数）入账。本机 CPU+32GB 跑 8B Q4 验证可行——这正是给客户配 2,800 元迷你主机的最小硬件预演。
