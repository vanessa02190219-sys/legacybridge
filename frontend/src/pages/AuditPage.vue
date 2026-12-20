<template>
  <div>
    <div class="card">
      <div class="row" style="justify-content:space-between">
        <div>
          <strong>脚本资产审计</strong>
          <span class="muted" style="margin-left:8px">纯静态扫描：只读源码，不执行、不联网、不上传</span>
        </div>
        <button class="btn" :disabled="busy" @click="scan">{{ busy ? '扫描中…' : '扫描脚本目录' }}</button>
      </div>
      <div v-if="err" style="color:#b91c1c;margin-top:8px">{{ err }}</div>
      <div v-if="stats" class="row" style="margin-top:10px;gap:20px">
        <span>目录：<strong>{{ stats.target }}</strong></span>
        <span>脚本：<strong>{{ stats.count }}</strong></span>
        <span>凭据硬编码：<strong style="color:#b91c1c">{{ stats.credentials }}</strong></span>
        <span>硬编码业务值：<strong>{{ stats.hardcoded }}</strong></span>
      </div>
    </div>
    <div v-if="md" class="card">
      <pre class="out" style="max-height:600px">{{ md }}</pre>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { api } from '../api.js'

const busy = ref(false)
const err = ref('')
const stats = ref(null)
const md = ref('')

async function scan() {
  busy.value = true; err.value = ''; stats.value = null; md.value = ''
  try {
    const r = await api('/api/audit')
    stats.value = r
    md.value = r.markdown || ''
  } catch (e) {
    err.value = e.message
  } finally {
    busy.value = false
  }
}
</script>
