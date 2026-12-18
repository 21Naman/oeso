const call = async (url, opts) => {
  const r = await fetch(url, opts)
  if (!r.ok) {
    const body = await r.json().catch(() => ({}))
    throw new Error(typeof body.detail === 'string' ? body.detail : 'Something went wrong. Please try again.')
  }
  return r.status === 204 ? null : r.json()
}
const post = (url, body) =>
  call(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body ?? {}) })

export const api = {
  health: () => call('/api/health'),
  state: () => call('/api/state'),
  reset: () => post('/api/reset'),
  startBiscuitDemo: () => post('/api/sim/biscuit'),
  chat: (text, lang) => post('/api/chat', { text, lang }),
  voice: (blob, lang) => {
    const f = new FormData()
    f.append('audio', blob, 'speech.wav')
    if (lang) f.append('lang', lang)
    return call('/api/voice', { method: 'POST', body: f })
  },
  commit: (items, lang, deposit = true) => post('/api/commit', { items, lang, deposit }),
  quote: (id, unit_price, delivery, note) => post(`/api/requests/${encodeURIComponent(id)}/quote`, { unit_price, delivery, note }),
  ordered: (id) => post(`/api/requests/${encodeURIComponent(id)}/ordered`),
  pack: () => post('/api/shipments/pack'),
  receive: (sid) => post(`/api/shipments/${encodeURIComponent(sid)}/receive`),
  handover: (id, otp) => post(`/api/requests/${encodeURIComponent(id)}/handover`, { otp }),
  accept: (id) => post(`/api/requests/${encodeURIComponent(id)}/accept`),
  decline: (id) => post(`/api/requests/${encodeURIComponent(id)}/decline`),
  unavailable: (id) => post(`/api/requests/${encodeURIComponent(id)}/unavailable`),
  reference: (id) => post(`/api/requests/${encodeURIComponent(id)}/reference`),
  payments: () => call('/api/payments'),
  countdown: () => post('/api/sim/countdown'),
  forecast: (festival = true) => call(`/api/forecast?festival=${festival}`),
  brief: (sku, festival = true) => call(`/api/supplier-brief/${sku}?festival=${festival}`),
  crowd: () => post('/api/sim/crowd'),
  oilNeighbours: () => post('/api/sim/oil-neighbours'),
  prepareOilBatch: () => post('/api/shipments/oil/prepare'),
  packOilBatch: () => post('/api/shipments/oil/pack'),
  attack: (i) => post(`/api/sim/attack/${i}`),
  resolve: (id, approve) => post(`/api/alerts/${id}/resolve`, { approve }),
  explain: (id, lang) => call(`/api/alerts/${id}/explain?lang=${lang}`),
  lock: () => post('/api/lock'),
  verify: () => call('/api/ledger/verify'),
  presenter: () => call('/api/presenter'),
  tts: async (text, lang) => {
    const r = await fetch('/api/tts', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text, lang }) })
    return r.status === 200 ? r.blob() : null
  },
}
