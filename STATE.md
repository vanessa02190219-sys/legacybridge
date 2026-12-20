# LegacyBridge Phase 2 — 进度状态

> 更新：2026-12-19（安全加固 + 交付闭环轮）

## 当前阶段
**Phase 2 完成（M0–M8）。2026-12-19 完成 glm-5.4 深度评审整改（22 问题 → 安全破口全堵、交付闭环补齐）。**

## 2026-12-19 安全加固（评审 Top1，全部有测试锚定）
- [x] /run 废除客户端自报 confirmed：medium/high 必须持 chat 签发 token（params 绑定+一次性+防篡改校验）——封死「PATCH 降级 + confirmed 自报」攻击链
- [x] PATCH risk 降级（high→medium/low）需 LB_ADMIN_TOKEN 管理令牌；升级自由；每次改级写 risk_changed 审计（from/to/ts）
- [x] Host/Origin 校验中间件：非环回 Host 403，跨源 Origin 403——堵 DNS rebinding
- [x] bilibili_reply（公开发评论）/ session-cleanup（删16G）/ xai-call（花钱）重新定级 medium
- [x] worker 全 try/except 护栏（异常→job 置 error，不再永久卡 running）；jobs 淘汰只看已完结；token 过期清理
- [x] 交付闭环：pack_usb 补 data/ws-link/real_corpus2/ui-styles；requirements.txt + install.bat 入库

## 2026-12-18/19 功能大事记（此前漏记，补）
- [x] 8B 意图兜底路由上线：0.6B 快通道 → 8B 兜底（LB_8B_INTENT=1），新说法零训练即支持
- [x] UI：夜间模式开关（简洁绿/科技暗双主题同一变量契约）；四端设计模板库（ui-styles/ 20 套，token 提炼自真实大厂源码）
- [x] 去 AI 味 UI 精修（chris-skills 四步规范）：emoji 清零/阴影撤除/圆角收敛/8px 栅格/文案提纯
- [x] 全量执行验证：11 工具逐个真实跑通（修 bash 路径转义、scrapling 依赖链、world-cup 数据、close-linked 工作区）
- [x] 清理会话快捷指令（二段确认，DELETE /api/chat/history）；上报阻塞弹窗；心跳/上报快捷链路修通

## 评审遗留（2026-12-19 晚已全部清零 ✅）
- [x] 个人机路径硬编码 → LB_WORKSPACE 环境变量（网关 file_roots 不再默认含 ~/.openclaw）
- [x] executor entry 路径穿越约束（绝对路径拒/信任边界=base_dir∪仓库根）+ CWD 相对回退删除
- [x] 超时杀进程树（Windows wmic 枚举子链+taskkill，POSIX killpg；venv shim 陷阱已处理）
- [x] intent_8b.py 测试覆盖 5 项（catalog 拼装/JSON 解析/修复链/refuse 透传/坏输出拒绝）
- [x] PLAN-Phase2 文档漂移修正（jsonl→sqlite、9项→T1–T10）


## 已完成
- [x] 2026-12-12 原方案立项（克劳版 README）
- [x] 2026-12-13 尼克优化稿定稿（docs/PLAN.md）
- [x] 2026-12-13 管线骨架跑通（自造测试脚本 3/3）
- [x] 2026-12-13 真实语料首跑：克劳 scripts/ 下 5 个活代码（xai-call.sh、close-linked-verifications.py、financial-digest.py、heartbeat-log.sh、session-cleanup.sh）5/5 产出草稿

## 真实语料暴露的问题与修复（2026-12-13）
| 问题 | 根因 | 修复 |
|---|---|---|
| `argparse`/`add_argument` 被当参数 | 正则层噪声模式 | 删掉，argparse 全走 AST |
| `--dry-run` 被标 required:true string | AST 层没看 action/default | store_true→boolean/false；有 default→非必填 |
| Shell 内部变量全成参数（RESP/BODY...） | env/candidate 正则太宽 | `VAR=` 赋值 + 系统环境变量剔除 |
| PS1 Copy-Item 风险漏判 | 副作用正则缺 PS1 cmdlet | 补 Copy-Item/New-Item/Set-Content |

## 已知局限（留给 LLM 层，正是它的价值证明点）
- 静态层只有「参数名 + 来源」，没有业务含义（`--code` 是"6位标的代码"这种信息在 help= 里，静态层没抓）
- xai-call.sh 的 `$1` 语义（=提问 prompt）静态层推不出
- financial-digest.py 零参数是**真零参数**（配置驱动），非提取失败
- Excel 宏（.xlsm）只有类型标记，无 VBA 解析

## 下一步
- [x] **M0 执行器安全测试固化 ✅ 2026-12-13 克劳验收通过**（10/10，3.22s，WSL 侧复跑）——executor 准予包进网关
- [x] 附加加分项获克劳确认：双平台通过 / 真实语料活代码 / 4 个真问题修复 / 已知局限诚实标注
- [x] **M1 意图层终版 ✅ 2026-12-14**：207 条唯一句式评测 **99.5%（206/207）**，越界拒绝 100%、指代省略 100%、对抗 100%、误拒仅 1 条；误差带实测（R2/R3 逐条一致=推理确定，波动源在训练抽样）；v3/v5 因安全指标崩塌废弃（灾难性遗忘两次记录在报告）；基座对照 0%
- [ ] M1 遗留改进（列 M4）：误拒率修法=最小对比对数据+confidence 反问兜底
- [x] **M2 FastAPI 网关骨架 ✅ 2026-12-16**：`gateway/app.py` 三 API（tools/run/executions）+ health，包 executor 不重写；127.0.0.1:8090；pytest 17 passed（gateway 7 + M0 回归 10）；high 走网关仍 403
- [x] **M3 SSE 执行流 ✅ 2026-12-16**：`POST ?async=1` → job_id；SSE 只推阶段；3s 无消息改轮询
- [x] **M4 意图层+confirm_token ✅ 2026-12-16**：确认卡 + 单次 token；TTL 过期 409；session 审计不校验请求
- [x] **M5 SQLite ✅ 2026-12-16**：executions + intent_history；jsonl 一次性导入；`GET /api/chat/history`；token 不入库；stdout 写入上限 500；列表升序约定+limit 越界测试
- [x] **M6 前端三页 ✅ 2026-12-16**：Vue3+Naive UI+Vite → `gateway/static` 挂 `/ui/`；对话/工具/审计/运行记录四页；`GET /api/audit` + `GET /api/file`（白名单根）；对话消息流 localStorage 持久 + 产出文件点击内联展开；白底黑字无边框；修正 confidence 阈值 bug；pytest 38 passed
- [x] **M7 演示+U盘包 ✅ 2026-12-16**：`/demo` 预填三步剧情；`scripts/pack_usb.py` 不含模型；pytest 31 passed
- [x] **M8 网关三线验收 ✅ 2026-12-16**：207 条走 `/api/chat` — 指代省略 100% (≥80%)、越界拒绝 100%、合法误拒 1.9% (≤5%)；confidence 模型不报（0/207）→ 记录「无分数可校准」策略；`download_receipts` 未注册 skip、`news_crawler` 别名；docs/M8-验收.md
- [x] 凭据硬编码检测 + 审计报告生成器
- [x] 零参数 invocation 三分类 + frontend_hint
- [x] YAML→执行器（白名单/Schema/审批/超时/jsonl 日志）
- [x] 接真模型 llama.cpp(MIT)+Qwen3-8B Q4 纯 CPU
- [x] 真实语料双层管线全通

## 决策记录
- 2026-12-13：EP2S1 收尾，主力转入本项目
- 2026-12-13：克劳提供 scripts/ 真实语料 + 口语测试集纠错（测试集必须按「帮我把那个回单的东西弄一下」口径造，不用干净指令）


