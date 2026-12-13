import { useEffect, useRef, useState } from 'react'
import { api } from './api.js'
import { Icon, Num, Reveal, rs } from './ui.jsx'

const hhName = (state, id) => state.households.find((h) => h.id === id)?.name || id

/* ---------------------------------------------------------------- Market */
function Item({ s, i }) {
  const [open, setOpen] = useState(false)
  const [flash, setFlash] = useState(false)
  const prev = useRef(s.price)
  useEffect(() => {
    if (prev.current !== s.price) { setFlash(true); const t = setTimeout(() => setFlash(false), 1500); prev.current = s.price; return () => clearTimeout(t) }
  }, [s.price])
  const top = s.tiers[s.tiers.length - 1][0]
  return (
    <Reveal delay={i * 50} className={`item ${open ? 'open-row' : ''}`}>
      <button className="item-head" onClick={() => setOpen(!open)} aria-expanded={open}>
        <div className="item-name"><b>{s.names.en} <span style={{ fontFamily: 'var(--body)' }}>{s.names.kn}</span></b><span>{s.unit}</span></div>
        <div className="bar-wrap">
          <div className="bar"><i style={{ width: `${Math.min(100, (s.qty / top) * 100)}%` }} />{s.tiers.map(([mn]) => <u key={mn} style={{ left: `${(mn / top) * 100}%` }} />)}</div>
          <div className="bar-note"><span>{s.need ? `${s.need} more → ${rs(s.next_price)}` : 'Best price reached'}</span><span className="num">{s.qty} packs</span></div>
        </div>
        <div className={`price ${flash ? 'flash' : ''}`}><b><Num value={s.price} prefix="₹" /></b>{s.price < s.retail ? <s>{rs(s.retail)} in shop</s> : <span style={{ color: 'var(--faint)', fontSize: 13 }}>shop price</span>}</div>
      </button>
      <div className={`detail ${open ? 'open' : ''}`}><div>
        <div className="tiers">
          {s.tiers.map(([mn, p]) => <div key={mn} className={`tier ${s.qty >= mn ? 'hit' : ''}`}><small>{mn}+ packs</small><b className="num">{rs(p)}</b></div>)}
          <div className="tier"><small>Homes committed</small><b className="num">{s.participants}</b></div>
          {s.interest_qty > 0 && <div className="tier"><small>Interest only (not counted)</small><b className="num">{s.interest_qty}</b></div>}
          {s.quarantined_qty > 0 && <div className="tier" style={{ borderColor: 'rgba(251,113,133,.4)' }}><small>Held by Guardian</small><b className="num">{s.quarantined_qty}</b></div>}
        </div>
      </div></div>
    </Reveal>
  )
}

export function Market({ state, refresh, notify }) {
  const [running, setRunning] = useState(false)
  const vs = state.village_savings
  const crowd = async () => {
    setRunning(true)
    for (let i = 0; i < 7; i++) {
      const r = await api.crowd()
      await refresh()
      const hit = r.events.find((e) => e.price < e.price_before)
      if (hit) notify(`Price drop: everyone now pays ${rs(hit.price)}`)
      await new Promise((res) => setTimeout(res, 700))
    }
    setRunning(false)
  }
  return (
    <div className="stack">
      <Reveal>
        <div className="stats">
          <div className="stat"><small>Households in</small><b><Num value={vs.households} /></b></div>
          <div className="stat"><small>Village saving</small><b className="grad"><Num value={vs.saved} prefix="₹" /></b></div>
          <div className="stat"><small>Committed · interest</small><b><Num value={state.demand.committed} /> <span style={{ color: 'var(--faint)', fontSize: 20 }}>· {state.demand.interest}</span></b></div>
        </div>
      </Reveal>
      <div className="row">
        <button className="btn primary" disabled={running || state.cycle.status !== 'OPEN'} onClick={crowd}>{running ? 'Neighbours ordering…' : 'Simulate neighbours ordering'}</button>
        <span className="hint">One price per item, the same for everyone. Tap an item for tiers.</span>
      </div>
      <div className="panel tight">{state.skus.map((s, i) => <Item key={s.id} s={s} i={i} />)}</div>
      <p className="hint">Demo data: village, households and suppliers are synthetic; reference prices are illustrative.</p>
    </div>
  )
}

/* ---------------------------------------------------------------- Guardian */
export function Guardian({ state, refresh, notify }) {
  const [running, setRunning] = useState(false)
  const [text, setText] = useState({})
  const oil = state.skus.find((s) => s.id === 'oil')
  const attack = async () => {
    setRunning(true)
    for (let i = 0; i < 8; i++) { await api.attack(i); await refresh(); await new Promise((r) => setTimeout(r, 550)) }
    notify('Guardian held the fake ring. Honest buyers’ price did not move.')
    setRunning(false)
  }
  const explain = async (id, l) => setText({ ...text, [id]: (await api.explain(id, l)).text })
  return (
    <div className="stack">
      <Reveal>
        <div className="stats">
          <div className="stat"><small>Oil price, honest buyers</small><b><Num value={oil.price} prefix="₹" /></b></div>
          <div className="stat"><small>Units counted</small><b><Num value={oil.qty} /></b></div>
          <div className="stat"><small>Units held out</small><b style={{ color: oil.quarantined_qty ? 'var(--bad)' : undefined }}><Num value={oil.quarantined_qty} /></b></div>
        </div>
      </Reveal>
      <div className="row">
        <button className="btn danger" disabled={running || state.cycle.status !== 'OPEN'} onClick={attack}>{running ? 'Attack in progress…' : 'Run a fake-demand attack'}</button>
        <span className="hint">Eight accounts on one phone try to push oil to the next tier.</span>
      </div>
      {state.alerts.length === 0 && (
        <Reveal className="panel calm"><div className="ring"><Icon name="shield" size={26} /></div><h3>All clear</h3><p className="lede" style={{ margin: '6px auto 0' }}>Every order passed the fairness checks.</p></Reveal>
      )}
      {state.alerts.map((a) => (
        <Reveal key={a.id} className={`alert ${a.status !== 'OPEN' ? 'done' : ''}`}>
          <div className="row"><h3>{a.title}</h3><span className={`pill ${a.status === 'OPEN' ? 'bad' : 'ok'}`}>{a.status}</span></div>
          <p>{text[a.id] || a.detail}</p>
          <div className="row" style={{ marginBottom: 14 }}>{a.hhs.map((h) => <span key={h} className="pill mute">{hhName(state, h)}</span>)}</div>
          <div className="row">
            {a.status === 'OPEN' && <>
              <button className="btn danger" onClick={async () => { await api.resolve(a.id, false); refresh() }}>Reject accounts</button>
              <button className="btn" onClick={async () => { await api.resolve(a.id, true); refresh() }}>SHG verifies them</button>
            </>}
            <span className="grow" />
            <div className="seg">{[['kn', 'ಕನ್ನಡ'], ['hi', 'हिंदी'], ['en', 'English']].map(([l, n]) => <button key={l} onClick={() => explain(a.id, l)}>{n}</button>)}</div>
          </div>
        </Reveal>
      ))}
    </div>
  )
}

/* ---------------------------------------------------------------- Ledger */
function Payments({ state }) {
  const [p, setP] = useState(null)
  const [v, setV] = useState(null)
  useEffect(() => { api.payments().then(setP) }, [state.ledger_total, state.me.wallet.hold])
  if (!p) return <p className="hint">Loading payments…</p>
  const tone = (t) => (t === 'HOLD' ? 'warn' : t === 'RELEASE' ? 'ok' : t === 'PAY' ? '' : t === 'FORFEIT' ? 'bad' : 'mute')
  return (
    <>
      <Reveal className="stats">
        <div className="stat"><small>Your wallet (simulated)</small><b><Num value={p.wallet.available} prefix="₹" /></b></div>
        <div className="stat"><small>Deposit held</small><b><Num value={p.wallet.hold} prefix="₹" /></b></div>
        <div className="stat"><small>Pooled money held by anyone</small><b>₹0</b></div>
      </Reveal>
      <div className="row">
        <button className="btn primary" onClick={async () => setV(await api.payments().then((x) => x.verify))}>Verify payments chain</button>
        {v && <span className={`pill ${v.ok ? 'ok' : 'bad'}`}>{v.ok ? `Intact · ${v.entries} entries · head ${v.head}` : `Broken at #${v.broken_at}`}</span>}
        <span className="grow" /><span className="hint">Balances are replayed from the chain, never typed in.</span>
      </div>
      <Reveal className="panel tight"><table>
        <thead><tr><th>Time</th><th>Event</th><th style={{ textAlign: 'right' }}>Amount</th><th>Hash</th></tr></thead>
        <tbody>{p.entries.slice(0, 16).map((e) => (
          <tr key={e.seq}><td className="mono">{e.ts.slice(11, 19)}</td>
            <td><span className={`pill ${tone(e.type)}`}>{e.type}</span><span className="note">{hhName(state, e.acct)}{e.to ? ` → ${e.to}` : ''} · {e.ref}</span></td>
            <td className="num" style={{ textAlign: 'right' }}>{rs(e.amount)}</td><td className="mono">{e.hash.slice(0, 8)}</td></tr>))}</tbody>
      </table></Reveal>
      <p className="hint">Simulated on a hash-chained ledger. Production would settle through UPI.</p>
    </>
  )
}

export function Ledger({ state }) {
  const [tab, setTab] = useState('events')
  const [v, setV] = useState(null)
  const [all, setAll] = useState(false)
  const rows = all ? state.ledger : state.ledger.slice(0, 14)
  const tone = (t) => (['FLAG', 'REJECT', 'FORFEIT'].includes(t) ? 'bad' : ['TIER_REACHED', 'INTEREST', 'NO_TIER'].includes(t) ? 'warn' : ['VERIFY', 'CYCLE_LOCK', 'LOGISTICS'].includes(t) ? 'ok' : 'mute')
  return (
    <div className="stack">
      <div className="seg" style={{ alignSelf: 'flex-start' }}>
        <button className={tab === 'events' ? 'on' : ''} onClick={() => setTab('events')}>Public events</button>
        <button className={tab === 'pay' ? 'on' : ''} onClick={() => setTab('pay')}>Payments</button>
      </div>
      {tab === 'pay' ? <Payments state={state} /> : <>
        <div className="row">
          <button className="btn primary" onClick={async () => setV(await api.verify())}>Verify the chain</button>
          {v && <span className={`pill ${v.ok ? 'ok' : 'bad'}`}>{v.ok ? `Intact · ${v.entries} entries · head ${v.head}` : `Broken at #${v.broken_at}`}</span>}
          <span className="grow" /><span className="hint">Every entry holds the fingerprint of the one before it.</span>
        </div>
        <Reveal className="panel tight">
          <table>
            <thead><tr><th>Time</th><th>Event</th><th>Item</th><th style={{ textAlign: 'right' }}>Price</th><th>Hash</th></tr></thead>
            <tbody>{rows.map((e) => (
              <tr key={e.seq}>
                <td className="mono">{e.ts.slice(11, 19)}</td>
                <td><span className={`pill ${tone(e.type)}`}>{e.type.replace('_', ' ')}</span>
                  <span className="note">{e.hh ? hhName(state, e.hh) + ' · ' : ''}{e.note}</span></td>
                <td>{e.sku ? `${e.qty ?? ''} ${e.sku}` : ''}</td>
                <td className="num" style={{ textAlign: 'right' }}>{e.price ? rs(e.price) : ''}</td>
                <td className="mono">{e.hash.slice(0, 8)}</td>
              </tr>))}</tbody>
          </table>
        </Reveal>
        {state.ledger.length > 14 && <button className="btn ghost" style={{ alignSelf: 'center' }} onClick={() => setAll(!all)}>{all ? 'Show fewer' : `Show all ${state.ledger.length}`}</button>}
      </>}
    </div>
  )
}

/* ---------------------------------------------------------------- Forecast */
function Chart({ hist, fc }) {
  const max = Math.max(...hist, ...fc.map((f) => f.high)) * 1.12
  const W = 640, H = 210, pad = 26, n = hist.length + fc.length, bw = (W - pad * 2) / n
  const y = (v) => H - pad - (v / max) * (H - pad * 2)
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Weekly demand history and forecast">
      <defs><linearGradient id="g1" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#c4b5fd" /><stop offset="1" stopColor="#6d28d9" /></linearGradient></defs>
      {hist.map((v, i) => <rect key={i} className="b" style={{ animationDelay: `${i * 45}ms` }} x={pad + i * bw + 4} y={y(v)} width={bw - 8} height={H - pad - y(v)} rx="4" fill="#3b2a6b" />)}
      {fc.map((f, i) => {
        const x = pad + (hist.length + i) * bw + 4
        return <g key={i}>
          <rect className="b" style={{ animationDelay: `${(hist.length + i) * 45}ms` }} x={x} y={y(f.value)} width={bw - 8} height={H - pad - y(f.value)} rx="4" fill="url(#g1)" />
          <line x1={x + (bw - 8) / 2} x2={x + (bw - 8) / 2} y1={y(f.high)} y2={y(f.low)} stroke="#ececf7" strokeOpacity=".45" strokeWidth="1.5" />
          <text x={x + (bw - 8) / 2} y={y(f.high) - 6} textAnchor="middle" fill="#ececf7">{f.value}</text>
        </g>
      })}
      <line x1={pad} x2={W - pad} y1={H - pad} y2={H - pad} stroke="rgba(255,255,255,.1)" />
      <text x={pad} y={H - 7}>last 8 cycles</text><text x={pad + hist.length * bw} y={H - 7}>forecast, next 4 weeks</text>
    </svg>
  )
}

export function Forecast() {
  const [data, setData] = useState(null)
  const [sel, setSel] = useState('oil')
  const [fest, setFest] = useState(true)
  const [brief, setBrief] = useState('')
  useEffect(() => { api.forecast(fest).then(setData); setBrief('') }, [fest])
  if (!data) return <p className="hint">Loading forecast…</p>
  const f = data.find((x) => x.sku === sel)
  const maxV = Math.max(...f.villages.map((v) => v.next_month))
  return (
    <div className="stack">
      <div className="row">
        <div className="seg">{data.map((x) => <button key={x.sku} className={x.sku === sel ? 'on' : ''} onClick={() => { setSel(x.sku); setBrief('') }}>{x.names.en}</button>)}</div>
        <span className="grow" />
        <label className="hint" style={{ display: 'flex', gap: 8, alignItems: 'center' }}><input type="checkbox" checked={fest} onChange={(e) => setFest(e.target.checked)} />Festival uplift</label>
      </div>
      <Reveal>
        <div className="stats">
          <div className="stat"><small>Next month, 6 villages</small><b className="grad"><Num value={f.district_next_month} /></b></div>
          <div className="stat"><small>Price a supplier can guarantee</small><b><Num value={f.guaranteed_price} prefix="₹" /></b></div>
          <div className="stat"><small>Below shop price</small><b>{f.saving_vs_retail_pct}%</b></div>
        </div>
      </Reveal>
      <Reveal className="panel" key={sel + fest}><Chart hist={f.home.history} fc={f.home.forecast} /></Reveal>
      <Reveal className="panel">
        <div className="eyebrow" style={{ marginBottom: 8 }}>Next month by village</div>
        {f.villages.map((v) => (
          <div className="vrow" key={v.village}><span>{v.village}</span><div className="bar"><i style={{ width: `${(v.next_month / maxV) * 100}%` }} /></div><b className="num">{v.next_month}</b></div>
        ))}
      </Reveal>
      <div className="row"><button className="btn primary" onClick={async () => setBrief((await api.brief(sel, fest)).text)}>Write the supplier brief</button></div>
      {brief && <Reveal className="panel"><pre className="brief">{brief}</pre></Reveal>}
    </div>
  )
}

/* ---------------------------------------------------------------- Ask */
const QS = ['Why is the group price lower than the shop price?', 'Who holds the money for the group?', 'ಗುಂಪು ಬೆಲೆ ಏಕೆ ಕಡಿಮೆ?', 'क्या कोई नकली ऑर्डर देकर भाव गिरा सकता है?']
export function Ask() {
  const [q, setQ] = useState('')
  const [r, setR] = useState(null)
  const [busy, setBusy] = useState(false)
  const go = async (t) => {
    const v = (t ?? q).trim(); if (!v) return
    setQ(v); setBusy(true)
    try { setR(await api.ask(v)) } catch (e) { setR({ answer: e.message, sources: [], tool_calls: [] }) }
    setBusy(false)
  }
  return (
    <div className="ask stack">
      <div className="row" style={{ flexWrap: 'nowrap' }}>
        <input className="input" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && go()} placeholder="Ask about prices, rules or trust…" />
        <button className="btn primary" style={{ minHeight: 48 }} disabled={busy} onClick={() => go()}>{busy ? 'Thinking…' : 'Ask'}</button>
      </div>
      {!r && <div className="chips">{QS.map((x) => <button key={x} className="chip-btn" onClick={() => go(x)}>{x}</button>)}</div>}
      {r && <div className="panel answer">{r.answer}
        <div className="meta">
          <span className="pill">{r.via}</span>{r.ms && <span className="pill mute num">{r.ms} ms</span>}
          {r.tool_calls?.map((t, i) => <span key={i} className="pill warn">{t.tool}</span>)}
          {r.sources?.map((s) => <span key={s.id} className="pill mute">{s.title}</span>)}
        </div></div>}
      {r && <button className="btn ghost" style={{ alignSelf: 'center' }} onClick={() => { setR(null); setQ('') }}>Ask another</button>}
    </div>
  )
}

/* ---------------------------------------------------------------- Handover */
export function Handover({ state, refresh, notify }) {
  const open = state.cycle.status === 'OPEN'
  const r = state.receipts
  return (
    <div className="stack">
      <Parcels state={state} refresh={refresh} notify={notify} />
      <div className="row">
        <button className="btn primary" disabled={!open} onClick={async () => { await api.lock(); await refresh(); notify('Locked. Orders placed, deposits applied.') }}>{open ? 'Lock the cycle now' : r?.auto ? 'Auto-locked at the deadline' : 'Cycle locked'}</button>
        {open && <button className="btn" onClick={async () => { await api.countdown(); await refresh(); notify('Deadline in 20 seconds. Watch it lock by itself.') }}>Demo: close in 20 s</button>}
        <span className="hint">At lock each household pays only its own bill; its deposit is applied first.</span>
      </div>
      {r && <>
        <Reveal><div className="stats">
          <div className="stat"><small>Order value</small><b><Num value={r.value} prefix="₹" /></b></div>
          <div className="stat"><small>Village saved</small><b className="grad"><Num value={r.village_saved} prefix="₹" /></b></div>
          <div className="stat"><small>Deposits applied</small><b><Num value={r.deposits_applied} prefix="₹" /></b></div>
          <div className="stat"><small>Pooled money held</small><b>₹0</b></div>
        </div></Reveal>
        {r.refunded.length > 0 && <Reveal className="panel">
          <div className="eyebrow">Refunded: first price tier not reached</div>
          <p className="lede" style={{ marginTop: 6 }}>{r.refunded.length} deposits ({rs(r.refunded.reduce((a, x) => a + x.amount, 0))}) went straight back to the households. No order was placed for these items.</p>
        </Reveal>}
        <Reveal className="stack">
          <div className="eyebrow">Purchase orders</div>
          <div className="panel tight">{r.purchase_orders.map((p) => (
            <div key={p.supplier.id} className="item" style={{ padding: '18px 22px' }}>
              <div className="row"><b style={{ fontFamily: 'var(--display)' }}>{p.supplier.name}</b><span className="hint">{p.supplier.city}</span><span className="grow" /><b className="num">{rs(p.total)}</b></div>
              <div className="hint" style={{ marginTop: 6 }}>{p.lines.map((l) => `${l.qty} × ${l.name} @ ${rs(l.price)}`).join('  ·  ')}</div>
            </div>))}</div>
        </Reveal>
        <Reveal className="stack">
          <div className="eyebrow">Pickup at {state.shopkeeper.name}</div>
          <div className="panel tight"><table>
            <thead><tr><th>Household</th><th>Items</th><th style={{ textAlign: 'right' }}>Paid</th><th style={{ textAlign: 'right' }}>Saved</th></tr></thead>
            <tbody>{r.households.map((h) => <tr key={h.hh}><td>{h.name}</td><td className="note" style={{ margin: 0 }}>{h.lines.map((l) => `${l.qty}× ${l.name}`).join(', ')}</td><td className="num" style={{ textAlign: 'right' }}>{rs(h.total)}</td><td className="num" style={{ textAlign: 'right', color: 'var(--ok)' }}>{rs(h.saved)}</td></tr>)}</tbody>
          </table></div>
        </Reveal>
      </>}
    </div>
  )
}

/* ---------------------------------------------------------------- Requests (city shop) */
const ago = (ts) => {
  let t = typeof ts === 'number' ? (ts < 1e12 ? ts * 1000 : ts) : Date.parse(ts)
  if (!t || Number.isNaN(t)) return ''
  const s = Math.max(0, Math.floor((Date.now() - t) / 1000))
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  return `${Math.floor(s / 86400)} d ago`
}

function RequestRow({ r, state, refresh, notify, i }) {
  const orig = r.lang && r.lang !== 'en' ? r.name?.[r.lang] : ''
  const [unit, setUnit] = useState(r.quote ? String(r.quote.unit_price) : '')
  const [dlv, setDlv] = useState(r.quote ? String(r.quote.delivery) : '')
  const [busy, setBusy] = useState(false)
  const [ref, setRef] = useState(r.reference || null)
  const [refMsg, setRefMsg] = useState('')
  const lookup = async () => {
    setBusy(true); setRefMsg('')
    try {
      const x = await api.reference(r.id)
      if (x.ok) setRef(x.reference); else setRefMsg(x.reason)
    } catch (e) { setRefMsg(e.message) }
    setBusy(false)
  }
  const send = async () => {
    const u = parseInt(unit, 10), d = parseInt(dlv || '0', 10)
    if (!(u >= 1)) { notify?.('Enter the price per piece'); return }
    setBusy(true)
    try { await api.quote(r.id, u, Number.isNaN(d) ? 0 : d, ''); await refresh?.(); notify?.(`Quote sent for ${r.name?.en}`) } catch (e) { notify?.(e.message) }
    setBusy(false)
  }
  const noStock = async () => {
    setBusy(true)
    try { await api.unavailable(r.id); await refresh?.(); notify?.(`${r.name?.en} marked not available`) } catch (e) { notify?.(e.message) }
    setBusy(false)
  }
  const total = (parseInt(unit, 10) || 0) * r.qty + (parseInt(dlv, 10) || 0)
  const host = (u) => { try { return new URL(u).hostname.replace('www.', '') } catch { return 'source' } }
  return (
    <Reveal delay={Math.min(i, 8) * 40} className="req-block">
      <div className="req-row">
        <div className="grow">
          <b>{r.name?.en || orig || 'Item'}</b>
          {orig && orig !== r.name?.en && <span>{orig}</span>}
          <span>{r.who || hhName(state, r.hh)} · {ago(r.ts)}</span>
        </div>
        <span className="num req-qty">{r.qty}</span>
        {r.status === 'ACCEPTED' ? <span className="pill ok">Accepted {rs(r.quote.total)}</span>
          : r.status === 'REPRICED' ? <span className="pill warn">Waiting for their yes to {rs(r.quote.total)}</span>
          : r.quote ? <span className="pill mute">Quoted {rs(r.quote.total)}</span> : <span className="pill warn">Needs a price</span>}
      </div>
      <div className="req-quote">
        <input className="input" inputMode="numeric" placeholder="Price each" value={unit} onChange={(e) => setUnit(e.target.value.replace(/\D/g, '').slice(0, 6))} aria-label="Price per piece" />
        <input className="input" inputMode="numeric" placeholder="Delivery" value={dlv} onChange={(e) => setDlv(e.target.value.replace(/\D/g, '').slice(0, 4))} aria-label="Delivery charge" />
        <span className="num hint">{total > 0 ? `Total ${rs(total)}` : ''}</span>
        <button className="btn ghost" disabled={busy} onClick={lookup}>Check online</button>
        <button className="btn ghost" disabled={busy} onClick={noStock}>Not available</button>
        <button className="btn primary" disabled={busy || !unit} onClick={send}>{r.status === 'ACCEPTED' ? 'Change price' : r.quote ? 'Update quote' : 'Send quote'}</button>
      </div>
      {ref && (
        <p className="hint req-ref">
          Online reference about {rs(ref.price)} ({rs(ref.low)} to {rs(ref.high)}), indicative only, nothing is charged on it.{' '}
          {(ref.sources || []).slice(0, 2).map((s, k) => <span key={s.url}>{k > 0 && ', '}<a href={s.url} target="_blank" rel="noreferrer noopener">{host(s.url)}</a></span>)}
        </p>
      )}
      {refMsg && <p className="hint req-ref">{refMsg}</p>}
    </Reveal>
  )
}

export function Requests({ state, refresh, notify }) {
  const all = state?.requests || []
  const rows = all.filter((r) => ['NEW', 'QUOTED', 'ACCEPTED', 'REPRICED'].includes(r.status)).slice().sort((a, b) => (Date.parse(b.ts) || 0) - (Date.parse(a.ts) || 0))
  const homes = new Set(rows.map((r) => r.hh || r.who)).size
  const waiting = rows.filter((r) => !r.quote).length
  return (
    <div className="stack">
      <div className="stats">
        <div className="stat"><small>Need a price</small><b><Num value={waiting} /></b></div>
        <div className="stat"><small>Households asking</small><b><Num value={homes} /></b></div>
      </div>
      {rows.length === 0 ? (
        <Reveal><p className="lede">Nothing waiting. Requests appear here when someone asks for an item we have no price for.</p></Reveal>
      ) : (
        <div className="panel tight">
          {rows.map((r, i) => <RequestRow key={`${r.id}-${r.quote?.ts || ''}`} r={r} i={i} state={state} refresh={refresh} notify={notify} />)}
        </div>
      )}
      <p className="hint">Your quote is the price the villager sees and pays. If you change it after they accept, they must say yes again. The online reference is only a guide.</p>
    </div>
  )
}

/* ---------------------------------------------------------------- Buy list (city shop) */
const hostOf = (u) => { try { return new URL(u).hostname.replace('www.', '') } catch { return '' } }

export function BuyList({ state, refresh, notify }) {
  const [busy, setBusy] = useState(false)
  const all = state?.requests || []
  const toOrder = all.filter((r) => r.status === 'ACCEPTED')
  const ordered = all.filter((r) => r.status === 'ORDERED')
  const inTransit = all.filter((r) => r.status === 'PACKED')
  const run = async (fn, msg) => {
    setBusy(true)
    try { const r = await fn(); await refresh?.(); notify?.(typeof msg === 'function' ? msg(r) : msg) } catch (e) { notify?.(e.message) }
    setBusy(false)
  }
  const Row = ({ r, action }) => {
    const srcs = (r.reference?.sources || []).map((s) => hostOf(s.url)).filter(Boolean).slice(0, 2)
    return (
      <div className="req-row">
        <div className="grow">
          <b>{r.qty} × {r.name?.en}</b>
          <span>{r.who} · {rs(r.quote.unit_price)} each, {rs(r.quote.total)} with delivery{srcs.length ? ` · seen on ${srcs.join(', ')}` : ''}</span>
        </div>
        {action}
      </div>
    )
  }
  return (
    <div className="stack">
      <div className="stats">
        <div className="stat"><small>To order</small><b><Num value={toOrder.length} /></b></div>
        <div className="stat"><small>Ordered, to pack</small><b><Num value={ordered.length} /></b></div>
        <div className="stat"><small>On the way</small><b><Num value={inTransit.length} /></b></div>
      </div>
      {toOrder.length + ordered.length + inTransit.length === 0 && <Reveal><p className="lede">Nothing to buy yet. Quoted requests appear here once the household accepts the price.</p></Reveal>}
      {toOrder.length > 0 && <Reveal className="stack">
        <div className="eyebrow">Order these</div>
        <div className="panel tight">{toOrder.map((r) => <Row key={r.id} r={r} action={<button className="btn primary" disabled={busy} onClick={() => run(() => api.ordered(r.id), `${r.name?.en} marked ordered`)}>Mark ordered</button>} />)}</div>
      </Reveal>}
      {ordered.length > 0 && <Reveal className="stack">
        <div className="eyebrow">Ordered</div>
        <div className="panel tight">{ordered.map((r) => <Row key={r.id} r={r} action={<span className="pill mute">Waiting to pack</span>} />)}</div>
        <div className="row"><button className="btn primary" disabled={busy} onClick={() => run(() => api.pack(), (x) => `${x.shipment} packed: ${x.parcels} parcels in one shipment`)}>Pack all {ordered.length} into one shipment</button><span className="hint">One trip to the village instead of one per household.</span></div>
      </Reveal>}
      {inTransit.length > 0 && <Reveal className="stack">
        <div className="eyebrow">On the way to the village shop</div>
        <div className="panel tight">{inTransit.map((r) => <Row key={r.id} r={r} action={<span className="pill ok">{r.shipment}</span>} />)}</div>
      </Reveal>}
    </div>
  )
}

/* ---------------------------------------------------------------- Parcels (village shop) */
function Parcels({ state, refresh, notify }) {
  const [codes, setCodes] = useState({})
  const [busy, setBusy] = useState(false)
  const all = state?.requests || []
  const packed = all.filter((r) => r.status === 'PACKED')
  const waiting = all.filter((r) => r.status === 'AT_VILLAGE')
  const done = all.filter((r) => r.status === 'DELIVERED')
  const earned = done.reduce((a, r) => a + (r.commission || 0), 0)
  const shipments = [...new Set(packed.map((r) => r.shipment))]
  const run = async (fn, msg) => {
    setBusy(true)
    try { await fn(); await refresh?.(); notify?.(msg) } catch (e) { notify?.(e.message) }
    setBusy(false)
  }
  if (!packed.length && !waiting.length && !done.length) return null
  return (
    <div className="stack">
      <div className="stats">
        <div className="stat"><small>Parcels coming</small><b><Num value={packed.length} /></b></div>
        <div className="stat"><small>Waiting for pickup</small><b><Num value={waiting.length} /></b></div>
        <div className="stat"><small>Your commission</small><b className="grad"><Num value={earned} prefix="₹" /></b></div>
      </div>
      {shipments.map((sid) => (
        <Reveal key={sid} className="row">
          <button className="btn primary" disabled={busy} onClick={() => run(() => api.receive(sid), `${sid} received. Pickup codes sent to the households.`)}>Receive shipment {sid} ({packed.filter((r) => r.shipment === sid).length} parcels)</button>
          <span className="hint">Each household gets a pickup code on their phone.</span>
        </Reveal>
      ))}
      {waiting.length > 0 && <Reveal className="stack">
        <div className="eyebrow">Hand over with the household's code</div>
        <div className="panel tight">{waiting.map((r) => (
          <div className="req-block" key={r.id}>
            <div className="req-row">
              <div className="grow"><b>{r.qty} × {r.name?.en}</b><span>{r.who} · pays {rs(r.quote.total - (r.deposit || 0))} now, deposit {rs(r.deposit || 0)} already paid</span></div>
            </div>
            <div className="req-quote">
              <input className="input" inputMode="numeric" placeholder="4-digit code" value={codes[r.id] || ''} onChange={(e) => setCodes({ ...codes, [r.id]: e.target.value.replace(/\D/g, '').slice(0, 4) })} aria-label={`Pickup code for ${r.who}`} />
              <button className="btn primary" disabled={busy || (codes[r.id] || '').length !== 4} onClick={() => run(() => api.handover(r.id, codes[r.id]), `Handed over to ${r.who}`)}>Hand over</button>
            </div>
          </div>))}</div>
      </Reveal>}
      {done.length > 0 && <Reveal className="stack">
        <div className="eyebrow">Handed over</div>
        <div className="panel tight">{done.map((r) => <div className="req-row" key={r.id}><div className="grow"><b>{r.qty} × {r.name?.en}</b><span>{r.who}</span></div><span className="pill ok">+{rs(r.commission)}</span></div>)}</div>
      </Reveal>}
    </div>
  )
}

/* ---------------------------------------------------------------- Activity (agent trace) */
export function Activity({ state, onClose }) {
  return (
    <>
      <div className="scrim" onClick={onClose} />
      <aside className="drawer" aria-label="Agent activity">
        <div className="row" style={{ marginBottom: 6 }}><h2 style={{ fontSize: 19 }}>Agent activity</h2><span className="grow" /><button className="btn ghost" onClick={onClose} aria-label="Close"><Icon name="close" /></button></div>
        <p className="hint" style={{ marginBottom: 12 }}>Intake hears, Market prices, Guardian protects, Forecast plans. Nothing is hidden.</p>
        {state.trace.length === 0 && <p className="hint">No activity yet. Speak or type an order.</p>}
        {state.trace.map((t) => (
          <div className="ev" key={t.id}>
            <span className={`who ${t.agent}`}>{t.agent}</span>
            <div>{t.text}{t.meta?.via && <span className="pill mute" style={{ marginLeft: 8 }}>{t.meta.via}</span>}{t.ms ? <small className="num">{t.ms} ms</small> : null}</div>
          </div>
        ))}
      </aside>
    </>
  )
}

/* ---------------------------------------------------------------- Online sellers lane */
export function Online({ notify }) {
  const [d, setD] = useState(null)
  const [price, setPrice] = useState({ item: 'protein', value: '' })
  const load = () => api.online().then(setD)
  useEffect(() => { load() }, [])
  if (!d) return <p className="hint">Loading…</p>
  const step = async (id, q) => { await api.onlineAdd(id, q); load() }
  return (
    <div className="stack">
      <Reveal className="stats">
        <div className="stat"><small>Families pooling</small><b><Num value={d.homes} /></b></div>
        <div className="stat"><small>Delivery fees saved</small><b className="grad"><Num value={d.fees_saved} prefix="₹" /></b></div>
        <div className="stat"><small>Price source</small><b style={{ fontSize: 18 }}>{d.official_api ? 'Official API' : 'Demo catalogue'}</b></div>
      </Reveal>
      <div className="panel tight">{d.sellers.map((s, i) => (
        <Reveal key={s.seller} delay={i * 60} className="item" style={{ padding: '20px 22px' }}>
          <div className="row"><b style={{ fontFamily: 'var(--display)' }}>{s.seller}</b><span className="hint">{s.homes} families</span><span className="grow" />
            {s.remaining === 0 ? <span className="pill ok">Free delivery unlocked</span> : <span className="pill warn">{rs(s.remaining)} to free delivery</span>}</div>
          <div className="bar" style={{ margin: '14px 0 8px' }}><i style={{ width: `${s.progress * 100}%` }} /></div>
          <div className="bar-note"><span>{rs(s.subtotal)} of {rs(s.free_over)}</span><span>{s.fees_saved > 0 ? `${rs(s.fees_saved)} in fees saved by pooling` : ''}</span></div>
          <div style={{ marginTop: 10 }}>{s.lines.map((l) => (
            <div className="order-line" key={l.id} style={{ padding: '8px 0' }}>
              <div className="grow"><b style={{ fontFamily: 'var(--body)', fontWeight: 500 }}>{l.qty} × {l.name}</b><span>{l.homes} families · {l.source}</span></div>
              <span className="num">{rs(l.price)}</span>
            </div>))}</div>
        </Reveal>))}</div>
      <Reveal className="panel">
        <div className="eyebrow" style={{ marginBottom: 10 }}>Add to the pooled cart</div>
        {d.catalogue.map((i) => (
          <div className="order-line" key={i.id}>
            <div className="grow"><b style={{ fontFamily: 'var(--body)', fontWeight: 500 }}>{i.name}</b><span>{i.seller}</span></div>
            <span className="num">{rs(i.price)}</span>
            <div className="seg"><button onClick={() => step(i.id, Math.max(0, i.mine - 1))} aria-label="Less">−</button><button className={i.mine ? 'on' : ''} style={{ minWidth: 34 }}>{i.mine}</button><button onClick={() => step(i.id, i.mine + 1)} aria-label="More">+</button></div>
          </div>))}
      </Reveal>
      <Reveal className="panel">
        <div className="eyebrow">Hub operator: confirm a price by hand</div>
        <div className="row" style={{ marginTop: 10 }}>
          <select className="input" style={{ flex: '0 1 240px' }} value={price.item} onChange={(e) => setPrice({ ...price, item: e.target.value })}>{d.catalogue.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}</select>
          <input className="input" style={{ flex: '0 1 140px' }} inputMode="numeric" placeholder="Price ₹" value={price.value} onChange={(e) => setPrice({ ...price, value: e.target.value.replace(/\D/g, '') })} />
          <button className="btn" disabled={!price.value} onClick={async () => { await api.onlinePrice(price.item, Number(price.value)); setPrice({ ...price, value: '' }); notify('Price recorded as operator-verified'); load() }}>Save price</button>
        </div>
      </Reveal>
      <p className="hint">No free, legal price feed exists for Amazon or Flipkart, and we do not scrape. Prices here come from a demo catalogue or from the hub operator, who places the real order by hand. Delivery thresholds are illustrative.</p>
    </div>
  )
}

/* ---------------------------------------------------------------- Logistics: city hub and carry-back */
export function Logistics({ notify }) {
  const [p, setP] = useState(null)
  const load = (t) => api.logistics(t).then(setP)
  useEffect(() => { load() }, [])
  if (!p) return <p className="hint">Planning…</p>
  const pos = [0, 4, 50, 96][Math.max(0, p.step)]
  const pick = async (id) => { await api.assign(id); load(id); notify('Trip planned') }
  const next = async () => { await api.advance(); load(p.chosen) }
  const labels = ['Confirm hub pickup', 'Start the trip', 'Hand over in the village']
  return (
    <div className="stack">
      <Reveal className="stats">
        <div className="stat"><small>Families on one trip</small><b><Num value={p.households} /></b></div>
        <div className="stat"><small>Cost each, on average</small><b><Num value={Math.round(p.avg_share)} prefix="₹" /></b></div>
        <div className="stat"><small>Saved vs separate trips</small><b className="grad"><Num value={p.saved} prefix="₹" /></b></div>
        <div className="stat"><small>Village hours saved</small><b><Num value={p.hours_saved} /> h</b></div>
      </Reveal>
      <Reveal className="panel">
        <div className="row" style={{ justifyContent: 'space-between' }}><b style={{ fontFamily: 'var(--display)' }}>{p.hub.name}</b><b style={{ fontFamily: 'var(--display)' }}>Hosahalli village shop</b></div>
        <div className="route"><div className="track" /><div className="van" style={{ left: `${pos}%` }} /></div>
        <div className="row" style={{ justifyContent: 'space-between' }}><span className="hint">{p.hub.city} · {p.hub.area}</span><span className="hint num">{p.distance_km} km · {p.total_kg} kg of parcels</span></div>
        <div className="steps">{p.steps.map((s, i) => <div key={s.label} className={`stepper ${s.done ? 'done' : ''}`}><i>{s.done ? '✓' : i + 1}</i>{s.label}</div>)}</div>
        {p.step >= 0 && p.step < 3 && <div className="row" style={{ marginTop: 18 }}><button className="btn primary" onClick={next}>{labels[p.step]}</button>{p.otp && <span className="pill">OTP {p.otp}</span>}</div>}
        {p.step === 3 && <p className="lede" style={{ marginTop: 14 }}>Delivered. Every step is on the public ledger.</p>}
      </Reveal>
      <div className="eyebrow">Choose who carries the parcels</div>
      <div className="panel tight">{p.candidates.map((t, i) => (
        <Reveal key={t.id} delay={i * 60} className="item">
          <button className="item-head" style={{ gridTemplateColumns: '1.4fr 1fr auto' }} disabled={!t.feasible} onClick={() => pick(t.id)}>
            <div className="item-name"><b>{t.name} <span className="pill mute">{t.vehicle}</span></b><span>{t.day} · rated {t.rating} · {t.trips} trips · SHG verified</span></div>
            <div className="hint">{t.capacity_kg} kg capacity · carrier covers {rs(t.carrier_share)} for their own load</div>
            <div className="price"><b>{rs(t.collective_cost)}</b>{t.id === p.recommended ? <span className="pill ok">Best</span> : !t.feasible ? <span className="pill bad">Too small</span> : p.chosen === t.id ? <span className="pill">Chosen</span> : <span className="hint">tap to choose</span>}</div>
          </button>
        </Reveal>))}</div>
      <Reveal className="panel tight">
        <table><thead><tr><th>Household</th><th style={{ textAlign: 'right' }}>Parcel</th><th style={{ textAlign: 'right' }}>Fuel and handling share</th></tr></thead>
          <tbody>{p.parcels.slice(0, 8).map((r) => <tr key={r.hh}><td>{r.name}</td><td className="num" style={{ textAlign: 'right' }}>{r.kg} kg</td><td className="num" style={{ textAlign: 'right' }}>{rs(r.share)}</td></tr>)}</tbody></table>
      </Reveal>
      <p className="hint">{p.assumptions} Parcels: {p.source}. Demo hub and carriers; real operation needs a hub partner, SHG carrier verification and clear liability for lost parcels.</p>
    </div>
  )
}
