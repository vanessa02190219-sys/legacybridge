<template>
  <div>
    <div class="tabs2">
      <button :class="{on: kind==='exec'}" @click="kind='exec'">执行记录</button>
      <button :class="{on: kind==='intent'}" @click="kind='intent'">意图识别</button>
      <button class="refresh" @click="load">刷新</button>
    </div>

    <div v-if="err" class="refuse">{{ err }}</div>

    <!-- 执行记录 -->
    <div v-if="kind==='exec'">
      <div v-if="!execs.length" class="muted empty">暂无执行记录</div>
      <div v-for="e in execs" :key="e.id" class="rec" @click="toggle(e)">
        <div class="rec-main">
          <span class="time">{{ fmt(e.ts) }}</span>
          <strong class="tool">{{ e.tool }}</strong>
          <span class="status" :class="statusClass(e)">{{ statusText(e) }}</span>
          <span class="muted">{{ e.duration }}s</span>
          <span class="chev">{{ openId === e.id ? '▴' : '▾' }}</span>
        </div>
        <div v-if="openId === e.id" class="rec-detail">
          <div v-if="detailLoading" class="muted">加载中…</div>
          <div v-else-if="detailError" class="refuse">{{ detailError }}</div>
          <template v-else-if="detail">
            <div class="meta">
              <span>参数 <code>{{ JSON.stringify(detail.params) }}</code></span>
              <span v-if="detail.blocked">拦截原因：{{ detail.blocked }}</span>
            </div>
            <pre class="out">{{ detail.stdout_tail || '（无输出）' }}</pre>
          </template>
        </div>
      </div>
    </div>

    <!-- 意图记录 -->
    <div v-else>
      <div v-if="!intents.length" class="muted empty">暂无意图记录</div>
      <div v-for="h in intents" :key="h.id" class="rec static">
        <div class="rec-main">
          <span class="time">{{ fmt(h.ts) }}</span>
          <span class="tool">{{ h.refuse ? '拒绝' : (h.tool || '—') }}</span>
          <span class="muted">{{ h.input }}</span>
          <span v-if="h.ask" class="ask-chip">反问</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { api } from '../api.js'

const kind = ref('exec')
const execs = ref([])
const intents = ref([])
const err = ref('')
const openId = ref(null)
const detail = ref(null)
const detailLoading = ref(false)
const detailError = ref('')

function fmt(ts) {
  return (ts || '').replace('T', ' ').slice(5, 16)
}

function statusText(e) {
  if (e.blocked) return '已拦截 · ' + e.blocked
  if (e.exit_code === 0) return '成功'
  if (e.exit_code === -9) return '超时'
  return '失败'
}

function statusClass(e) {
  if (e.blocked || (e.exit_code !== 0)) return 'bad'
  return 'good'
}

async function load() {
  err.value = ''
  try {
    const [a, b] = await Promise.all([
      api('/api/executions?limit=50'),
      api('/api/chat/history?limit=50'),
    ])
    execs.value = a.executions || []
    intents.value = b.history || []
  } catch (e) { err.value = e.message }
}

async function toggle(e) {
  if (openId.value === e.id) { openId.value = null; return }
  openId.value = e.id
  detail.value = null
  detailError.value = ''
  detailLoading.value = true
  try {
    detail.value = await api(`/api/executions/${e.id}`)
  } catch (ex) {
    detailError.value = ex.message
  } finally {
    detailLoading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.tabs2 { display: flex; gap: 4px; margin-bottom: 14px; align-items: center; }
.tabs2 button { background: transparent; border: 0; padding: 7px 12px; border-radius: 6px; cursor: pointer; color: #666; font-size: 13.5px; }
.tabs2 button.on { background: #f2f3f5; color: #111; font-weight: 600; }
.tabs2 .refresh { margin-left: auto; color: #1a56db; }
.rec { padding: 11px 12px; border-radius: 8px; cursor: pointer; }
.rec:hover { background: var(--panel2); }
.rec.static { cursor: default; }
.rec-main { display: flex; align-items: center; gap: 12px; font-size: 13.5px; }
.time { color: #8a9099; font-variant-numeric: tabular-nums; min-width: 76px; }
.tool { min-width: 150px; }
.status.good { color: #3fb950; font-size: 12.5px; }
.status.bad { color: #f85149; font-size: 12.5px; }
.chev { margin-left: auto; color: #9aa0a6; }
.rec-detail { margin-top: 10px; }
.meta { display: flex; gap: 14px; color: #8a9099; font-size: 12.5px; margin-bottom: 6px; }
.meta code { color: #333; }
.ask-chip { background: #332a17; color: #d29922; font-size: 12px; padding: 1px 8px; border-radius: 999px; }
.empty { padding: 36px 0; text-align: center; }
.refuse { color: #b91c1c; font-size: 13.5px; padding: 6px 0; }
</style>
