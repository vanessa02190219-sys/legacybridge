<template>
  <div>
    <div class="card">
      <div class="row" style="justify-content:space-between">
        <div>
          <strong>已注册工具</strong>
          <span class="muted" style="margin-left:8px">{{ tools.length }} 个（来自 tools 目录的封装器）</span>
        </div>
        <button class="btn ghost" @click="load">刷新</button>
      </div>
      <div v-if="err" style="color:#b91c1c;margin-top:8px">{{ err }}</div>
    </div>

    <div v-for="t in tools" :key="t.name" class="card" style="cursor:pointer" @click="select(t)">
      <div class="row" style="justify-content:space-between" @click.stop>
        <div @click="select(t)">
          <strong>{{ t.name }}</strong>
          <span class="muted" style="margin-left:10px">{{ t.description }}</span>
        </div>
        <div @click.stop>
          <select class="risk-select" :class="'sel-' + (t.risk || 'medium')"
                  :value="t.risk || 'medium'"
                  @change="changeRisk(t, $event.target.value)"
                  :title="'风险分级：' + riskLabel(t.risk || 'medium')">
            <option value="low">{{ riskLabel('low') }}</option>
            <option value="medium">{{ riskLabel('medium') }}</option>
            <option value="high">{{ riskLabel('high') }}</option>
          </select>
        </div>
      </div>
      <div class="muted" style="margin-top:4px">
        {{ typeName(t.type) }} · {{ invocationLabel(t.invocation) }} · 参数 {{ Object.keys(t.params || {}).length }} 个
        <span v-if="t.audit_warning" style="color:#b91c1c"> · ⚠️ {{ t.audit_warning }}</span>
      </div>
    </div>

    <div v-if="selected" class="card" style="background:#fff">
      <div class="row" style="justify-content:space-between">
        <strong>{{ selected.name }} — 试跑</strong>
        <button class="btn ghost" @click="selected=null">关闭</button>
      </div>
      <div v-if="selected.description" class="muted" style="margin:6px 0">{{ selected.description }}</div>
      <div v-if="selected.risk === 'high'" style="color:#b91c1c;margin:8px 0">
        🔒 高危：禁止由网关触发，需人工在脚本层操作（可在上方下拉改级）
      </div>
      <div v-for="(spec, pname) in selected.params || {}" :key="pname" style="margin:8px 0">
        <label class="muted">{{ pname }}<span v-if="spec.required" style="color:#b91c1c"> *</span> — {{ spec.description || typeName(spec.type) }}</label>
        <input v-model="form[pname]" :placeholder="typeName(spec.type)"
               style="display:block;width:100%;margin-top:4px;padding:7px 10px;border:0;border-radius:6px;background:#f2f3f5" />
      </div>
      <div v-if="selected.risk === 'medium'" class="row" style="margin:8px 0">
        <input type="checkbox" v-model="confirmed" id="conf" />
        <label for="conf" class="muted">我已确认执行该中风险工具</label>
      </div>
      <button class="btn" :disabled="running || selected.risk === 'high'" @click="run">
        {{ running ? '执行中…' : '运行' }}
      </button>
      <div v-if="runErr" style="color:#b91c1c;margin-top:8px">{{ runErr }}</div>
      <div v-if="runResult" style="margin-top:10px">
        <div class="muted">退出码 {{ runResult.exit_code }} · {{ runResult.duration }}s<template v-if="runResult.blocked"> · 拦截：{{ blockedLabel(runResult.blocked) }}</template></div>
        <pre class="out">{{ runResult.stdout_tail || runResult.stdout_preview || '' }}</pre>
      </div>
    </div>

    <div class="card">
      <div class="row" style="justify-content:space-between">
        <strong>最近执行</strong>
        <button class="btn ghost" @click="loadExecs">刷新</button>
      </div>
      <div v-for="e in execs" :key="e.id" class="muted" style="padding:6px 0">
        #{{ e.id }} · {{ (e.ts || '').replace('T',' ').slice(5,16) }} · <strong>{{ e.tool }}</strong> ·
        {{ e.exit_code === 0 ? '成功' : e.exit_code === -9 ? '超时' : '退出码 ' + e.exit_code }}
        <span v-if="e.blocked" style="color:#b45309"> · 已拦截（{{ blockedLabel(e.blocked) }}）</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { api } from '../api.js'

const tools = ref([])
const execs = ref([])
const selected = ref(null)
const form = reactive({})
const confirmed = ref(false)
const running = ref(false)
const err = ref('')
const runErr = ref('')
const runResult = ref(null)

const RISK_LABEL = { low: '低风险', medium: '中风险', high: '高危' }
const TYPE_LABEL = { python: 'Python', shell: 'Shell', powershell: 'PowerShell', batch: '批处理', javascript: 'Node.js', vbs: 'VBS' }
const INVOCATION_LABEL = { cron: '定时任务', trigger: '事件触发', batch: '批量处理' }
const BLOCKED_LABEL = { whitelist: '工具未注册', schema: '参数不合规', approval: '需要审批', type: '类型不支持', entry: '脚本缺失' }

function riskLabel(r) { return RISK_LABEL[r] || '中风险' }
function typeName(t) { return TYPE_LABEL[t] || t }
function invocationLabel(v) { return INVOCATION_LABEL[v] || '按需运行' }
function blockedLabel(b) { return BLOCKED_LABEL[b] || b }

function parseVal(spec, raw) {
  if (raw === '' || raw === undefined) return undefined
  if (spec.type === 'integer') return parseInt(raw, 10)
  if (spec.type === 'number') return Number(raw)
  if (spec.type === 'boolean') return raw === true || raw === 'true' || raw === '1'
  return raw
}

async function load() {
  err.value = ''
  try {
    const r = await api('/api/tools')
    tools.value = r.tools || []
  } catch (e) { err.value = e.message }
}

async function select(t) {
  selected.value = t
  runErr.value = ''; runResult.value = null
  Object.keys(form).forEach(k => delete form[k])
  confirmed.value = false
}

async function changeRisk(t, risk) {
  const old = t.risk || 'medium'
  t.risk = risk  // 乐观更新
  try {
    await api(`/api/tools/${encodeURIComponent(t.name)}/risk`, {
      method: 'PATCH',
      body: JSON.stringify({ risk }),
    })
  } catch (e) {
    t.risk = old
    err.value = e.message
  }
}

async function run() {
  const t = selected.value
  if (!t) return
  const params = {}
  for (const [k, spec] of Object.entries(t.params || {})) {
    const v = parseVal(spec, form[k])
    if (v !== undefined) params[k] = v
  }
  running.value = true; runErr.value = ''; runResult.value = null
  try {
    runResult.value = await api(`/api/tools/${encodeURIComponent(t.name)}/run`, {
      method: 'POST',
      body: JSON.stringify({ params, confirmed: confirmed.value }),
    })
    loadExecs()
  } catch (e) {
    runErr.value = e.message
    loadExecs()
  } finally {
    running.value = false
  }
}

async function loadExecs() {
  try {
    const r = await api('/api/executions?limit=20')
    execs.value = r.executions || []
  } catch {}
}

onMounted(() => { load(); loadExecs() })
</script>

<style scoped>
.risk-select { border: 1px solid var(--line); border-radius: 999px; padding: 4px 10px; font-size: 12.5px;
  cursor: pointer; outline: none; }
.sel-low { background: #dcfce7; color: #166534; border-color: #bbf7d0; }
.sel-medium { background: #fef3c7; color: #92400e; border-color: #fde68a; }
.sel-high { background: #fee2e2; color: #991b1b; border-color: #fecaca; }
html.dark .sel-low { background: #1f3328; color: #3fb950; border-color: #2a4a35; }
html.dark .sel-medium { background: #332a17; color: #d29922; border-color: #4d3f22; }
html.dark .sel-high { background: #3d1e1e; color: #f85149; border-color: #6b2727; }
</style>
