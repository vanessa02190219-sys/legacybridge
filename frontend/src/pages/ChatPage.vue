<template>
  <div class="chat-layout">
    <!-- 左：快捷指令（竖排列表，恢复上一版布局；样式保持去AI味规范）-->
    <aside class="quick-bar">
      <div class="quick-title">快捷指令</div>
      <button v-for="q in quick" :key="q.label" class="quick-btn" :disabled="busy"
              @click="quickSend(q.text, q)" :title="q.hint">
        <span class="q-dot"></span>{{ q.label }}
      </button>
      <div class="quick-tip">点击执行</div>
    </aside>

    <!-- 右：对话主区 -->
    <div class="chat-wrap">
      <div ref="logEl" class="chat-log">
        <div v-if="!messages.length" class="empty">
          <div class="empty-title">输入指令</div>
          <div class="muted">选择快捷指令，或在下方输入自然语言</div>
        </div>

        <div v-for="m in messages" :key="m.id">
          <!-- 用户消息：绿气泡右对齐 + 时间 -->
          <div class="u-line">
            <span class="t-stamp">{{ m.time }}</span>
            <div class="u-bubble">{{ m.text }}</div>
          </div>

          <!-- 清理会话：二段确认 -->
          <div v-if="m.confirmClear" class="card">
            <div style="font-weight:600;margin-bottom:6px">清空当前对话？</div>
            <div class="muted" style="margin-bottom:10px">
              将执行「清理过期会话」并清空本页全部聊天内容。<br/>
              执行记录与意图审计日志<b>保留</b>，可在「运行记录」页查看。
            </div>
            <div class="row">
              <button class="btn" @click="doClear(m.id)">清空对话并执行</button>
              <button class="btn ghost" @click="cancelClear(m.id)">取消</button>
            </div>
          </div>

          <!-- AI 回应区：头像 + 平铺内容（无气泡） -->
          <div v-if="m.card || m.result || m.error" class="a-line">
            <div class="a-avatar">AI</div>
            <div class="a-body">
              <!-- 确认卡 / 拒绝 -->
              <template v-if="m.card">
                <div v-if="m.card.refuse" class="refuse-block">
                  没有执行：{{ m.card.reason || '超出范围' }}
                  <div v-if="m.card.closest && m.card.closest.length" class="muted" style="margin-top:4px">
                    相近工具：{{ m.card.closest.join('、') }}
                  </div>
                </div>
                <div v-else class="confirm-block">
                  <div class="kv"><span class="k">工具</span><strong>{{ m.card.tool || '—' }}</strong></div>
                  <div class="kv"><span class="k">参数</span><code>{{ JSON.stringify(m.card.params) }}</code></div>
                  <div v-if="m.card.ask" class="ask">{{ m.card.ask }}</div>
                  <div v-if="m.needsParams" class="muted">请补充必要信息后重新发送</div>
                  <div v-if="m.card.can_confirm" style="margin-top:10px">
                    <button class="btn" :disabled="m.busy" @click="confirm(m)">
                      {{ m.busy ? '执行中…' : '确认执行' }}
                    </button>
                  </div>
                  <div v-else class="muted" style="margin-top:8px">不可确认（未签发 token）</div>
                </div>
              </template>

              <!-- 执行结果：黑箱，只给状态+文件 -->
              <div v-if="m.result" class="result-block">
                <div class="result-head">
                  <span class="done-badge" :class="{fail: m.result.exit_code !== 0}">
                    {{ m.result.exit_code === 0 ? '已完成' : '失败 ' + m.result.exit_code }}
                  </span>
                  <span class="muted">{{ m.result.tool }} · {{ m.result.duration }}s</span>
                  <button class="link" @click="goRecords()">运行详情</button>
                </div>
                <div v-if="m.files.length" class="file-row">
                  <button v-for="f in m.files" :key="f" class="file-chip"
                          draggable="true"
                          @dragstart="onDragStart($event, f)"
                          @contextmenu.prevent="openMenu($event, m, f)"
                          @click="toggleFile(m, f)" :title="f">
                    <span class="file-type">{{ f.endsWith('.md') ? 'MD' : 'JSON' }}</span> {{ f.split(/[\\/]/).pop() }}
                  </button>
                </div>
                <div v-else class="muted">本任务无产出文件</div>
                <div v-for="f in m.files" :key="'v'+f">
                  <div v-if="m.openFile === f" class="file-view">
                    <div class="file-view-head">
                      <strong>{{ f.split(/[\\/]/).pop() }}</strong>
                      <span class="muted">{{ f }}</span>
                      <button class="link" @click="toggleFile(m, f)">收起</button>
                    </div>
                    <div v-if="m.fileLoading" class="muted">加载中…</div>
                    <div v-else-if="m.fileError" class="refuse">{{ m.fileError }}</div>
                    <pre v-else class="out file-content">{{ m.fileContent }}</pre>
                  </div>
                </div>
              </div>

              <div v-if="m.error" class="refuse-block">{{ m.error }}</div>
              <span class="t-stamp a-stamp">{{ m.time }}</span>
            </div>
          </div>
        </div>
      </div>

      <div class="chat-input-bar">
        <input v-model="text" @keyup.enter="ask" :disabled="busy"
               placeholder="输入指令，例如：查看金融日报"
               class="chat-input" />
        <button class="send-btn" :disabled="busy || !text.trim()" @click="ask">
          {{ busy ? '…' : '发送' }}
        </button>
      </div>
    </div>

    <!-- 上报阻塞弹窗 -->
    <teleport to="body">
      <div v-if="askBox.show" class="modal-mask" @click.self="askBox.show=false">
        <div class="modal">
          <div class="modal-title">{{ askBox.title }}</div>
          <textarea v-model="askBox.draft" rows="5" autofocus class="modal-input"
                    placeholder="描述你遇到的阻塞问题：哪个任务、什么现象、影响是什么"
                    @keyup.enter.exact.prevent="submitAskBox"></textarea>
          <div v-if="askBox.error" class="refuse" style="margin:4px 0">{{ askBox.error }}</div>
          <div class="row" style="justify-content:flex-end;margin-top:10px">
            <button class="btn ghost" @click="askBox.show=false">取消</button>
            <button class="btn" :disabled="!askBox.draft.trim()" @click="submitAskBox">确定发送</button>
          </div>
        </div>
      </div>
    </teleport>

    <!-- 右键菜单 -->
    <teleport to="body">
      <div v-if="menu.show" class="ctx-menu" :style="{left: menu.x+'px', top: menu.y+'px'}">
        <button @click="menuCopyPath">复制文件路径</button>
        <button @click="menuCopyContent">复制文件内容</button>
        <button @click="menuOpenPreview">在对话中展开</button>
      </div>
    </teleport>
  </div>
</template>

<script setup>
import { ref, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { api, getSessionId } from '../api.js'

const props = defineProps({ prefill: { type: String, default: '' } })
const sid = getSessionId()
const STORE_KEY = 'lb_messages_' + sid

const text = ref('')
const busy = ref(false)
const messages = ref([])
const logEl = ref(null)

const quick = [
  { label: '金融日报',   hint: '生成并查看金融数据消化报告', text: '看下金融日报' },
  { label: '归档会话',   hint: '把旧会话移到归档区',         text: '把旧会话归档一下' },
  { label: '清理会话',   hint: '清理过期会话数据，并清空当前对话', text: '清理一下过期的会话记录', clearAfter: true },
  { label: '心跳日志',   hint: '追加一条心跳记录',           text: '记一条心跳日志，内容：例行检查完成，一切正常' },
  { label: '全球行情',   hint: '采集全球金融行情',           text: '采集一下全球金融行情' },
  { label: '世界杯预测', hint: '更新世界杯 Elo 预测',        text: '更新一下世界杯预测' },
  { label: '爬新闻',     hint: '爬取同花顺新闻',             text: '爬一下最新的新闻' },
  { label: 'B站回复',    hint: '发送 B 站评论回复',          text: '发一下 B 站评论回复' },
  { label: '上报阻塞',   hint: '弹窗填写问题后发送', text: '', askFirst: '描述你遇到的阻塞问题（任务、现象、影响）' },
]

const clearAsk = ref(null)
const askBox = ref({ show: false, title: '', prefix: '', draft: '', error: '' })
const menu = ref({ show: false, x: 0, y: 0, file: '', msg: null })

function nowTime() {
  const d = new Date()
  return `${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}`
}

function persist() {
  try { localStorage.setItem(STORE_KEY, JSON.stringify(messages.value)) } catch {}
}

function restore() {
  try {
    const raw = localStorage.getItem(STORE_KEY)
    if (raw) messages.value = JSON.parse(raw)
  } catch {}
}

function extractFiles(stdout) {
  const re = /[A-Za-z]:[\\/][^\s"'<>|]+?\.(?:md|json|txt|csv|log)/g
  return [...new Set((stdout || '').match(re) || [])]
}

function goRecords() {
  window.dispatchEvent(new CustomEvent('lb-tab', { detail: 'records' }))
}

async function toggleFile(m, f) {
  if (m.openFile === f) { m.openFile = null; persist(); return }
  m.openFile = f
  m.fileError = ''
  m.fileContent = ''
  if (m.fileCache && m.fileCache[f] !== undefined) {
    m.fileContent = m.fileCache[f]
    return
  }
  m.fileLoading = true
  try {
    const r = await api('/api/file?path=' + encodeURIComponent(f))
    m.fileContent = r.content || ''
    if (!m.fileCache) m.fileCache = {}
    m.fileCache[f] = m.fileContent
  } catch (e) {
    m.fileError = e.message
  } finally {
    m.fileLoading = false
    persist()
  }
}

function onDragStart(ev, f) {
  ev.dataTransfer.effectAllowed = 'copy'
  ev.dataTransfer.setData('text/plain', f)
}

function openMenu(ev, m, f) {
  menu.value = { show: true, x: ev.clientX, y: ev.clientY, file: f, msg: m }
}

function closeMenu() { menu.value.show = false }

async function menuCopyPath() {
  try { await navigator.clipboard.writeText(menu.value.file) } catch {}
  closeMenu()
}

async function menuCopyContent() {
  const m = menu.value.msg, f = menu.value.file
  try {
    let content = m.fileCache?.[f]
    if (content === undefined) {
      const r = await api('/api/file?path=' + encodeURIComponent(f))
      content = r.content || ''
    }
    await navigator.clipboard.writeText(content)
  } catch {}
  closeMenu()
}

function menuOpenPreview() {
  const m = menu.value.msg, f = menu.value.file
  closeMenu()
  toggleFile(m, f)
}

async function scrollBottom() {
  await nextTick()
  if (logEl.value) logEl.value.scrollTop = logEl.value.scrollHeight
}

async function sendText(q) {
  if (!q || busy.value) return
  text.value = ''
  busy.value = true
  const m = { id: Date.now(), text: q, time: nowTime(), card: null, result: null, error: '',
              files: [], openFile: null, busy: false }
  messages.value.push(m)
  persist(); scrollBottom()
  try {
    m.card = await api('/api/chat', {
      method: 'POST',
      body: JSON.stringify({ text: q, session_id: sid }),
    })
    if (m.card.ask && !m.card.confirm_token) m.needsParams = m.card.ask
  } catch (e) {
    m.error = e.message
  } finally {
    busy.value = false
    persist(); scrollBottom()
  }
}

async function ask() { await sendText(text.value.trim()) }
async function quickSend(t, item) {
  if (item?.clearAfter) {
    const m = { id: Date.now(), text: t, time: nowTime(), card: null, result: null, error: '',
                files: [], openFile: null, busy: false, confirmClear: true }
    messages.value.push(m)
    clearAsk.value = { msgId: m.id }
    persist(); scrollBottom()
    return
  }
  if (item?.askFirst) {
    askBox.value = { show: true, title: item.label, prefix: item.text, draft: '', error: '' }
    return
  }
  await sendText(t)
}

async function submitAskBox() {
  const detail = askBox.value.draft.trim()
  if (!detail) { askBox.value.error = '请填写具体问题'; return }
  const full = `${askBox.value.prefix}：${detail}`
  askBox.value.show = false
  await sendText(full)
}

function doClear(msgId) {
  clearAsk.value = null
  api('/api/chat/history', {
    method: 'DELETE',
    body: JSON.stringify({ session_id: sid }),
  }).catch(() => {}).finally(() => {
    messages.value = []
    try { localStorage.removeItem(STORE_KEY) } catch {}
  })
}

function cancelClear(msgId) {
  clearAsk.value = null
  messages.value = messages.value.filter(x => x.id !== msgId)
  persist()
}

async function confirm(m) {
  if (!m.card?.confirm_token) return
  m.busy = true
  try {
    const r = await api('/api/chat/confirm', {
      method: 'POST',
      body: JSON.stringify({ token: m.card.confirm_token }),
    })
    m.result = r
    m.files = extractFiles(r.stdout_tail || r.stdout_preview || '')
    m.card = null
  } catch (e) {
    m.error = e.message
  } finally {
    m.busy = false
    persist(); scrollBottom()
  }
}

onMounted(() => {
  if (props.prefill) text.value = props.prefill
  restore()
  scrollBottom()
  window.addEventListener('click', closeMenu)
})
onBeforeUnmount(() => window.removeEventListener('click', closeMenu))
</script>

<style scoped>
.chat-layout { display: flex; gap: 16px; height: 100%; }
.quick-bar { width: 128px; flex-shrink: 0; overflow-y: auto; padding: 4px 0; }
.quick-title { font-size: 12.5px; color: var(--text2); margin: 4px 0 8px 4px; }
.quick-btn { display: flex; align-items: center; gap: 6px; width: 100%; background: var(--panel); color: var(--text);
  border: 1px solid var(--line); border-radius: 8px; padding: 8px 10px; margin-bottom: 8px;
  cursor: pointer; font-size: 13px; }
.quick-btn:hover { border-color: var(--accent); color: var(--accent); }
.quick-btn:disabled { opacity: .5; cursor: not-allowed; }
.q-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--text2); opacity: .5; flex-shrink: 0; }
.quick-btn:hover .q-dot { background: var(--accent); opacity: 1; }
.quick-tip { font-size: 11.5px; color: var(--text2); margin: 4px 4px 0; }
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
</style>