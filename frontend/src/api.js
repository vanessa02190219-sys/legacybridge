// 统一 API 调用：相对路径，挂在 /ui 下时用 ../api 不行——用绝对 /api（同源）
const BASE = ''

export async function api(path, opts = {}) {
  const r = await fetch(BASE + path, {
    headers: { 'Content-Type': 'application/json', ...(opts.headers || {}) },
    ...opts,
  })
  const text = await r.text()
  let data
  try { data = text ? JSON.parse(text) : {} } catch { data = { detail: text } }
  if (!r.ok) {
    const err = new Error(typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail ?? data))
    err.status = r.status
    err.data = data
    throw err
  }
  return data
}

export function newSessionId() {
  return 'web-' + Math.random().toString(36).slice(2, 10)
}

export function getSessionId() {
  let sid = localStorage.getItem('lb_session')
  if (!sid) {
    sid = newSessionId()
    localStorage.setItem('lb_session', sid)
  }
  return sid
}
