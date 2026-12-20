<template>
  <n-message-provider>
    <div class="lb-root">
      <header class="lb-head">
        <div class="lb-title">遗珠 <span>LegacyBridge</span></div>
        <nav class="lb-tabs">
          <button v-for="t in tabs" :key="t.id" :class="{on: tab===t.id}" @click="tab=t.id">{{ t.label }}</button>
        </nav>
        <div class="lb-badge">本地 · 离线 · LLM 只理解不执行</div>
        <label class="theme-switch" title="夜间模式">
          <input type="checkbox" v-model="dark" />
          <span class="ts-track"><span class="ts-thumb"></span></span>
          <span class="ts-label">夜间</span>
        </label>
      </header>
      <div v-if="demo" class="demo-bar">
        <span class="demo-title">{{ demo.title }}</span>
        <button v-for="s in demo.steps" :key="s.id" class="demo-step"
                :class="{on: tab===s.tab}" @click="tab=s.tab">{{ s.title }}</button>
        <span class="demo-hint">{{ currentHint }}</span>
      </div>
      <main class="lb-main">
        <KeepAlive>
          <ChatPage v-if="tab==='chat'" :prefill="prefill" />
          <ToolsPage v-else-if="tab==='tools'" />
          <AuditPage v-else-if="tab==='audit'" />
          <RecordsPage v-else />
        </KeepAlive>
      </main>
    </div>
  </n-message-provider>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { NMessageProvider } from 'naive-ui'
import ChatPage from './pages/ChatPage.vue'
import ToolsPage from './pages/ToolsPage.vue'
import AuditPage from './pages/AuditPage.vue'
import RecordsPage from './pages/RecordsPage.vue'
import { api } from './api.js'

const tabs = [
  { id: 'chat', label: '对话' },
  { id: 'tools', label: '工具管理' },
  { id: 'audit', label: '审计' },
  { id: 'records', label: '运行记录' },
]
const tab = ref('chat')
const demo = ref(null)
const prefill = ref('')
const dark = ref(localStorage.getItem('lb_theme') === 'dark')

watch(dark, (v) => {
  document.documentElement.classList.toggle('dark', v)
  localStorage.setItem('lb_theme', v ? 'dark' : 'light')
})
onMounted(() => document.documentElement.classList.toggle('dark', dark.value))

const currentHint = computed(() => {
  if (!demo.value) return ''
  const s = demo.value.steps.find(x => x.tab === tab.value)
  return s ? s.hint : ''
})

onMounted(async () => {
  window.addEventListener('lb-tab', (e) => { if (e.detail) tab.value = e.detail })
  if (new URLSearchParams(location.search).get('demo') !== '1') return
  try {
    const d = await api('/api/demo')
    demo.value = d
    prefill.value = d.prefill || ''
  } catch {}
})
</script>

<style>
/* 清风配色 + 去 AI 味规范；导航为顶部标签（上一版布局）*/
:root {
  --bg: #f7f7f8;              /* L0 画布：纯中性雾白 */
  --panel: #ffffff;           /* L1 卡片 */
  --panel2: #f2f2f5;          /* L2 悬浮层/输入框 */
  --text: #111827;
  --text2: #8e95a2;
  --accent: #2e63ff;          /* 唯一主色，面积 ≤5% */
  --accent-weak: #eef3ff;
  --line: rgba(15, 23, 42, 0.07);
  --radius: 14px;
  --radius-btn: 10px;
  --radius-sm: 6px;
  --on-accent: #fff;
  --font-sans: "Inter", "MiSans", "PingFang SC", "HarmonyOS Sans SC", "Noto Sans SC",
    -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif;
}
html.dark {
  --bg: #0f0f10;
  --panel: #171718;
  --panel2: #222225;
  --text: #fafafa;
  --text2: #a1a1aa;
  --accent: #4d80ff;
  --accent-weak: #1a2440;
  --line: rgba(255, 255, 255, 0.06);
  --on-accent: #fff;
}
* { box-sizing: border-box; }
html, body, #app { height: 100%; margin: 0; }
body { font-family: var(--font-sans); background: var(--bg); color: var(--text);
  -webkit-font-smoothing: antialiased; -moz-osx-font-smoothing: grayscale; }
.num { font-variant-numeric: tabular-nums lining-nums; font-feature-settings: "tnum" 1, "lnum" 1; }
.lb-root { height: 100%; display: flex; flex-direction: column; }

/* ---- 顶部导航 ---- */
.lb-head { display: flex; align-items: center; gap: 24px; padding: 12px 24px;
  background: var(--panel); border-bottom: 1px solid var(--line); }
.lb-title { font-size: 16px; font-weight: 600; letter-spacing: -0.02em; }
.lb-title span { color: var(--text2); font-weight: 400; margin-left: 4px; font-size: 14px; }
.lb-tabs { display: flex; gap: 4px; }
.lb-tabs button { background: transparent; color: var(--text2); border: 0; padding: 6px 14px;
  border-radius: var(--radius-btn); cursor: pointer; font-size: 14px; }
.lb-tabs button:hover { background: var(--panel2); color: var(--text); }
.lb-tabs button.on { background: var(--accent-weak); color: var(--accent); font-weight: 500; }
.lb-badge { margin-left: auto; font-size: 12px; color: var(--text2); }
.demo-bar { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; padding: 8px 24px;
  background: var(--panel); border-bottom: 1px solid var(--line); font-size: 13px; }
.demo-title { font-weight: 500; }
.demo-step { background: transparent; color: var(--text2); border: 0; border-radius: var(--radius-sm);
  padding: 4px 10px; cursor: pointer; font-size: 13px; }
.demo-step.on { background: var(--accent); color: var(--on-accent); }
.demo-hint { color: var(--text2); }
.lb-main { flex: 1; padding: 24px; max-width: 1240px; width: 100%; margin: 0 auto; overflow: hidden; }

.card { background: var(--panel); border-radius: var(--radius); padding: 16px; margin-bottom: 16px; }
.row { display: flex; gap: 8px; align-items: center; }
.muted { color: var(--text2); font-size: 13px; }
pre.out { background: var(--panel2); color: var(--text); padding: 12px 14px; border-radius: var(--radius-btn);
  overflow: auto; max-height: 360px; font-size: 12.5px; line-height: 1.55;
  white-space: pre-wrap; word-break: break-word; font-family: "JetBrains Mono", ui-monospace, Consolas, monospace; }
.btn { background: var(--accent); color: var(--on-accent); border: 0; border-radius: var(--radius-btn);
  padding: 8px 16px; cursor: pointer; font-size: 14px; font-weight: 500; }
.btn:disabled { opacity: .45; cursor: not-allowed; }
.btn.ghost { background: var(--panel2); color: var(--text); }
.link { color: var(--accent); cursor: pointer; background: none; border: 0; padding: 0; font-size: inherit; }
.chip { display: inline-flex; align-items: center; gap: 4px; background: var(--panel2); color: var(--text);
  border: 0; border-radius: var(--radius-sm); padding: 3px 8px; font-size: 12.5px; cursor: pointer; margin-right: 6px; }
.chip:hover { background: var(--accent-weak); color: var(--accent); }
.theme-switch { display: flex; align-items: center; gap: 8px; cursor: pointer; user-select: none; }
.theme-switch input { display: none; }
.ts-track { width: 36px; height: 20px; border-radius: 999px; background: var(--panel2);
  position: relative; transition: background .2s; display: inline-block; }
.ts-thumb { position: absolute; top: 2px; left: 2px; width: 16px; height: 16px; border-radius: 50%;
  background: var(--panel); transition: left .2s; }
html.dark .ts-thumb { background: #4a4a4e; }
.theme-switch input:checked + .ts-track { background: var(--accent); }
.theme-switch input:checked + .ts-track .ts-thumb { left: 18px; background: #fff; }
.ts-label { font-size: 12.5px; color: var(--text2); }
</style>
