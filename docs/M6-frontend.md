# M6 前端三页（Vue3 + Naive UI + Vite）

> 2026-12-16 尼克 | 构建产物 `gateway/static/`，网关挂在 `/ui/`

## 三页

| 页 | 功能 |
|---|---|
| 对话 | 消息流（固定滚动区）；用户一句话 → 确认卡 → 确认执行；结果里的产出文件（md/json 路径）可点击**当前页内联展开全文**；消息与展开状态存 localStorage，切 tab 不丢 |
| 工具管理 | `GET /api/tools` 清单 + 风险徽章 + 按 Schema 填参试跑 + 最近执行 |
| 审计 | `GET /api/audit` 纯静态扫描 → 统计 + Markdown 报告 |
| 运行记录 | 执行记录（点击展开 stdout/参数/拦截原因）+ 意图识别记录（输入/工具/拒绝/反问） |

整体视觉：白底黑字、无显性边框。标签切换用 `KeepAlive` 保留页面状态。

## 后端新增

- `GET /api/file?path=`：读执行产物文本（供 UI 内联展开）；**白名单根目录** = 项目 ROOT + `~/.openclaw/workspace`，越界 403，>2MB 413
- `GET /api/audit[?parent=子目录]`：包 `audit_report.collect/render`，路径限制在 audit_dir 内（越界 400）
- `/` 重定向 `/ui/`；`/ui` 静态挂载（Vite 构建产物）
- `LB_REAL_INTENT=1` 启动才加载 M1 0.6B LoRA（默认 stub；pytest 不加载 torch）

## 联调发现的真 bug（已修）

M1 模型输出**没有 `confidence` 字段**。原代码把缺失当 0.0 → 每次都被阈值拦成「我不太确定」，永远发不出 token。
改为：`confidence` 缺失 = 不按阈值拦（模型靠 refuse/ask 字段已表达不确定）；只有模型显式报分且 <0.6 才拦。

## 构建 / 启动

```bash
cd frontend && npm install --registry=https://registry.npmmirror.com && npm run build
cd .. && LB_REAL_INTENT=1 python -m uvicorn gateway.app:app --host 127.0.0.1 --port 8090
# 浏览器打开 http://127.0.0.1:8090/ui/
```

## 验收

- pytest 29 passed
- 真模型联调：「把旧会话归档一下」→ tool=session-archive、confidence=None、can_confirm=True
- 三页都在本机浏览器实测渲染正常
