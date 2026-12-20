#!/usr/bin/env python3
"""按 chris-skills 四步规范精修 ChatPage.vue（去 AI 味）。"""
from pathlib import Path

p = Path(__file__).parent.parent / 'frontend' / 'src' / 'pages' / 'ChatPage.vue'
c = p.read_text(encoding='utf-8')

# ---- Step 1: 间距 8px 栅格 ----
c = c.replace('height: calc(100vh - 150px); min-height: 420px;', 'height: 100%;')

# ---- Step 3: 去 emoji（快捷指令/头像/文件芯片/状态徽章）----
emoji_pairs = [
    ("  { icon: '📊', label: '金融日报',   hint: '生成并查看金融数据消化报告', text: '看下金融日报' },",
     "  { label: '金融日报',   hint: '生成并查看金融数据消化报告', text: '看下金融日报' },"),
    ("  { icon: '🗄️', label: '归档会话',   hint: '把旧会话移到归档区',         text: '把旧会话归档一下' },",
     "  { label: '归档会话',   hint: '把旧会话移到归档区',         text: '把旧会话归档一下' },"),
    ("  { icon: '🧹', label: '清理会话',   hint: '清理过期会话数据，并清空当前对话', text: '清理一下过期的会话记录', clearAfter: true },",
     "  { label: '清理会话',   hint: '清理过期会话数据，并清空当前对话', text: '清理一下过期的会话记录', clearAfter: true },"),
    ("  { icon: '💓', label: '心跳日志',   hint: '追加一条心跳记录',           text: '记一条心跳日志，内容：例行检查完成，一切正常' },",
     "  { label: '心跳日志',   hint: '追加一条心跳记录',           text: '记一条心跳日志，内容：例行检查完成，一切正常' },"),
    ("  { icon: '🌐', label: '全球行情',   hint: '采集全球金融行情',           text: '采集一下全球金融行情' },",
     "  { label: '全球行情',   hint: '采集全球金融行情',           text: '采集一下全球金融行情' },"),
    ("  { icon: '⚽', label: '世界杯预测', hint: '更新世界杯 Elo 预测',        text: '更新一下世界杯预测' },",
     "  { label: '世界杯预测', hint: '更新世界杯 Elo 预测',        text: '更新一下世界杯预测' },"),
    ("  { icon: '📰', label: '爬新闻',     hint: '爬取同花顺新闻',             text: '爬一下最新的新闻' },",
     "  { label: '爬新闻',     hint: '爬取同花顺新闻',             text: '爬一下最新的新闻' },"),
    ("  { icon: '💬', label: 'B站回复',    hint: '发送 B 站评论回复',          text: '发一下 B 站评论回复' },",
     "  { label: 'B站回复',    hint: '发送 B 站评论回复',          text: '发一下 B 站评论回复' },"),
    ("  { icon: '🚧', label: '上报阻塞',   hint: '弹窗填写问题后发送', text: '', askFirst: '描述你遇到的阻塞问题（任务、现象、影响）' },",
     "  { label: '上报阻塞',   hint: '弹窗填写问题后发送', text: '', askFirst: '描述你遇到的阻塞问题（任务、现象、影响）' },"),
]
for old, new in emoji_pairs:
    c = c.replace(old, new)

# 模板：icon span → 极简圆点
c = c.replace('<span class="q-icon">{{ q.icon }}</span>{{ q.label }}',
              '<span class="q-dot"></span>{{ q.label }}')
# 头像 emoji → 中性文字
c = c.replace('<div class="a-avatar">🤖</div>', '<div class="a-avatar">AI</div>')
# 文件芯片 emoji → 类型标签
c = c.replace(
    "{{ f.endsWith('.md') ? '📝' : '🗃️' }} {{ f.split(/[\\\\/]/).pop() }}",
    "<span class=\"file-type\">{{ f.endsWith('.md') ? 'MD' : 'JSON' }}</span> {{ f.split(/[\\\\/]/).pop() }}")
# 状态徽章 emoji → 纯文字
c = c.replace(
    "{{ m.result.exit_code === 0 ? '✓ 已完成' : '✕ 失败 (' + m.result.exit_code + ')' }}",
    "{{ m.result.exit_code === 0 ? '已完成' : '失败 ' + m.result.exit_code }}")
# 确认卡里的 emoji
c = c.replace("<div v-if=\"m.card.ask\" class=\"ask\">⚠️ {{ m.card.ask }}</div>",
              "<div v-if=\"m.card.ask\" class=\"ask\">{{ m.card.ask }}</div>")

# ---- Step 4: 文案提纯 ----
c = c.replace('<div class="empty-title">说人话就行</div>', '<div class="empty-title">输入指令</div>')
c = c.replace('左侧快捷指令一键直达，或在下方输入', '选择快捷指令，或在下方输入自然语言')
c = c.replace('placeholder="输入需求，例如：帮我看下金融日报"', 'placeholder="输入指令，例如：查看金融日报"')
c = c.replace('点击即发送', '点击执行')

# ---- Step 2 样式重写：中性灰阶 + 单主色 + 收敛圆角 + 8px 栅格 ----
old_start = c.index('<style scoped>')
new_styles = '''<style scoped>
.chat-layout { display: flex; flex-direction: column; height: 100%; }
.quick-row { display: flex; gap: 8px; flex-wrap: wrap; padding-bottom: 16px; }
.quick-chip { display: inline-flex; align-items: center; gap: 6px; background: var(--panel); color: var(--text);
  border: 1px solid var(--line); border-radius: 8px; padding: 6px 12px; cursor: pointer; font-size: 13px; }
.quick-chip:hover { border-color: var(--accent); color: var(--accent); }
.quick-chip:disabled { opacity: .5; cursor: not-allowed; }
.q-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--text2); opacity: .5; }
.quick-chip:hover .q-dot { background: var(--accent); opacity: 1; }
.chat-wrap { flex: 1; display: flex; flex-direction: column; min-width: 0; background: var(--panel);
  border-radius: var(--radius); padding: 20px 24px; }
html.dark .chat-wrap { border: 1px solid var(--line); }
.chat-log { flex: 1; overflow-y: auto; padding: 4px 2px 16px; }
.empty { padding: 96px 0; text-align: center; }
.empty-title { font-size: 18px; font-weight: 600; letter-spacing: -0.01em; margin-bottom: 6px; }
.u-line { display: flex; justify-content: flex-end; align-items: flex-end; gap: 8px; margin: 16px 0; }
.t-stamp { color: var(--text2); font-size: 11.5px; }
.u-bubble { background: var(--accent); color: var(--on-accent); padding: 10px 14px;
  border-radius: 12px 12px 4px 12px; max-width: 72%; font-size: 14px; }
html.dark .u-bubble { background: var(--accent-weak); color: var(--accent); }
.a-line { display: flex; gap: 12px; margin-bottom: 8px; }
.a-avatar { width: 32px; height: 32px; border-radius: 8px; background: var(--panel2); color: var(--text2);
  display: flex; align-items: center; justify-content: center; font-size: 11px; font-weight: 600; flex-shrink: 0; }
.a-body { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 8px; }
.a-stamp { align-self: flex-end; }
.confirm-block { background: var(--panel2); border-radius: 10px; padding: 16px; }
html.dark .confirm-block { border: 1px solid var(--line); }
.result-block { background: var(--panel2); border-radius: 10px; padding: 16px; }
html.dark .result-block { border: 1px solid var(--line); }
.kv { display: flex; gap: 12px; font-size: 14px; margin-bottom: 2px; }
.k { color: var(--text2); min-width: 44px; }
.ask { color: #b45309; margin-top: 8px; font-size: 13.5px; }
html.dark .ask { color: #d29922; }
.refuse-block { font-size: 14px; border-radius: 10px; padding: 12px 14px; background: #fef2f2; color: #b91c1c; }
html.dark .refuse-block { background: rgba(248, 81, 73, 0.12); color: #f85149; }
.result-head { display: flex; gap: 12px; align-items: center; margin-bottom: 8px; }
.done-badge { font-size: 14px; font-weight: 500; color: var(--accent); }
.done-badge.fail { color: #b91c1c; }
html.dark .done-badge.fail { color: #f85149; }
.file-row { display: flex; flex-wrap: wrap; gap: 8px; margin: 4px 0 2px; }
.file-chip { font-size: 12.5px; padding: 5px 10px; background: var(--panel); color: var(--text);
  border: 1px solid var(--line); border-radius: var(--radius-sm); }
.file-chip:hover { border-color: var(--accent); color: var(--accent); }
.file-type { font-size: 10px; font-weight: 600; color: var(--text2); letter-spacing: .04em; margin-right: 4px; }
.file-view { margin-top: 8px; background: var(--panel); border: 1px solid var(--line); border-radius: 8px; padding: 12px; }
.file-view-head { display: flex; gap: 10px; align-items: baseline; margin-bottom: 8px; font-size: 12.5px; }
.file-content { max-height: 440px; }
.chat-input-bar { display: flex; gap: 8px; padding-top: 16px; }
.chat-input { flex: 1; padding: 12px 16px; border: 1px solid var(--line); border-radius: var(--radius-btn);
  background: var(--panel); color: var(--text); font-size: 14px; outline: none; }
.chat-input:focus { border-color: var(--accent); }
.send-btn { background: var(--accent); color: var(--on-accent); border: 0; border-radius: var(--radius-btn);
  padding: 0 20px; cursor: pointer; font-size: 14px; font-weight: 500; }
.send-btn:disabled { opacity: .45; cursor: not-allowed; }
.ctx-menu { position: fixed; z-index: 999; background: var(--panel); border: 1px solid var(--line);
  border-radius: 10px; box-shadow: 0 4px 16px rgba(0,0,0,.08); padding: 4px; min-width: 132px; }
.ctx-menu button { display: block; width: 100%; text-align: left; background: none; border: 0;
  padding: 8px 12px; font-size: 13px; cursor: pointer; border-radius: 6px; color: var(--text); }
.ctx-menu button:hover { background: var(--panel2); }
.modal-mask { position: fixed; inset: 0; background: rgba(0,0,0,.4); z-index: 1000;
  display: flex; align-items: center; justify-content: center; }
.modal { background: var(--panel); border-radius: var(--radius); padding: 24px; width: 480px; max-width: 92vw; }
.modal-title { font-size: 15px; font-weight: 600; margin-bottom: 12px; }
.modal-input { width: 100%; border: 1px solid var(--line); background: var(--panel2); color: var(--text);
  border-radius: var(--radius-btn); padding: 10px 12px; font-size: 14px; outline: none; resize: vertical;
  font-family: inherit; line-height: 1.5; }
.modal-input:focus { border-color: var(--accent); }
</style>'''
c = c[:old_start] + new_styles
p.write_text(c, encoding='utf-8')
print('ChatPage 按 de-AI 四步规范精修完成')
