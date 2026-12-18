import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api.js'
import Speak from './Speak.jsx'
import { Activity, BuyList, Forecast, Guardian, Handover, Ledger, Market, Requests } from './Pages.jsx'
import { Icon } from './ui.jsx'

const PAGE = {
  speak: { label: 'Speak', sub: 'Order in your language', icon: 'speak' },
  market: { label: 'Village board', sub: 'One price for the whole village', icon: 'market' },
  handover: { label: 'Pickup and handover', sub: 'Lock, orders and pickup', icon: 'box' },
  requests: { label: 'Requests', sub: 'Items people asked for without a price', icon: 'ask' },
  buylist: { label: 'Buy list', sub: 'What to order, and where', icon: 'box' },
  forecast: { label: 'Demand brief', sub: 'The demand nobody recorded', icon: 'trend' },
  guardian: { label: 'Guardian', sub: 'Fair by design', icon: 'shield' },
  ledger: { label: 'Ledger', sub: 'Public and tamper-evident', icon: 'ledger' },
}
const ROLES = {
  consumer: { label: 'Consumer', pages: ['speak', 'market'] },
  village: { label: 'Village shop', pages: ['handover'] },
  city: { label: 'City shop', pages: ['requests', 'buylist', 'forecast'] },
  shg: { label: 'SHG leader', pages: ['guardian', 'ledger'] },
}
const roleOf = (page) => Object.keys(ROLES).find((r) => ROLES[r].pages.includes(page)) || 'city'
const pageFor = (page) => (PAGE[page] ? page : 'requests')
const loadRole = () => { try { const r = localStorage.getItem('gm-role'); return ROLES[r] ? r : 'consumer' } catch { return 'consumer' } }

const DEMO_STEPS = {
  NEW: ['Request', 'requests', 'Five demo households asked for these biscuits. Send a quote for Savitramma’s order.'],
  QUOTED: ['Quote', 'speak', 'Savitramma can review the quote and accept it.'],
  REPRICED: ['Quote', 'speak', 'The price changed. Savitramma can review and accept the new quote.'],
  ACCEPTED: ['Pack', 'buylist', 'The quote is accepted. Mark the order placed, then pack the shipment.'],
  ORDERED: ['Pack', 'buylist', 'Pack the order into a shipment for the village.'],
  PACKED: ['Pickup', 'handover', 'Receive the shipment at the kirana to issue Savitramma’s pickup code.'],
  AT_VILLAGE: ['Pickup', 'handover', 'Get the pickup code from Savitramma’s view, then hand over the order at the kirana.'],
  DELIVERED: ['Delivered', null, 'Savitramma picked up the order and the kirana earned its pickup commission.'],
}

function BiscuitDemo({ order, page, setPage, start, busy }) {
  if (!order && page !== 'speak') return null
  const [stage, destination, cue] = order ? (DEMO_STEPS[order.status] || ['Closed', null, 'This demo request has closed. Reset the demo to run it again.']) : []
  return (
    <section className="biscuit-demo" aria-label="Biscuit demo">
      <div className="grow">
        <div className="eyebrow">Presenter demo{stage && ` · ${stage}`}</div>
        <b>{order ? order.name.en : 'Follow an unstocked biscuit from request to pickup'}</b>
        <p className="hint">{order ? cue : 'Start with five sample requests. Follow one household through the quote, shipment and kirana handover.'}</p>
      </div>
      {!order && <button className="btn primary" disabled={busy} onClick={start}>{busy ? 'Preparing…' : 'Start biscuit demo'}</button>}
      {destination && destination !== page && <button className="btn primary" onClick={() => setPage(destination)}>Open {PAGE[destination].label}</button>}
      {order?.status === 'AT_VILLAGE' && page === 'handover' && <button className="btn" onClick={() => setPage('speak')}>Show buyer’s pickup code</button>}
      {order?.status === 'DELIVERED' && <a className="btn" href="/company" target="_blank" rel="noopener">Open company demand desk ↗</a>}
    </section>
  )
}

function OilWalkthrough({ state, page, setPage }) {
  const oil = state.skus.find((s) => s.id === 'oil')
  const batch = state.oil_batch
  const parcel = state.me.requests.find((r) => batch && r.batch_id === batch.id)
  let cue = 'Say or type “I want one litre of sunflower oil.” Confirm the basket and deposit.'
  let destination = 'speak'
  if (oil.qty === 35 && !batch) {
    cue = 'Your pack is counted. Add five neighbour packs on the Village board to reach ₹136.'
    destination = 'market'
  } else if (oil.qty === 40 && !batch) {
    cue = 'The price is now ₹136 for every buyer. Open the city shop to lock and prepare the batch.'
    destination = 'buylist'
  } else if (batch?.status === 'READY' || batch?.status === 'ORDERED') {
    cue = 'Prepare the paid batch and pack it for the simulated return trip.'
    destination = 'buylist'
  } else if (batch?.status === 'PACKED') {
    cue = 'Receive the shipment at the kirana. Savitramma’s pickup code will appear in her order.'
    destination = 'handover'
  } else if (parcel?.status === 'AT_VILLAGE') {
    cue = 'Use Savitramma’s pickup code to hand over her already-paid oil. The kirana then earns its commission.'
    destination = page === 'handover' ? 'speak' : 'handover'
  } else if (parcel?.status === 'DELIVERED') {
    cue = 'Savitramma picked up her oil. Show the company the same batch and the packs collected so far.'
    destination = null
  }
  return (
    <section className="biscuit-demo" aria-label="Live oil walkthrough">
      <div className="grow">
        <div className="eyebrow">Live oil walkthrough · simulated payments</div>
        <b>{oil.qty} packs committed · ₹{oil.price} per litre</b>
        <p className="hint">{cue}</p>
      </div>
      {!destination && <a className="btn primary" href="/company" target="_blank" rel="noopener">Open company demand desk ↗</a>}
      {destination && destination !== page && <button className="btn primary" onClick={() => setPage(destination)}>
        {parcel?.status === 'AT_VILLAGE' && destination === 'speak' ? 'Show buyer’s pickup code' : `Open ${PAGE[destination].label}`}
      </button>}
    </section>
  )
}

function Countdown({ cycle, at }) {
  const [, tick] = useState(0)
  useEffect(() => { const t = setInterval(() => tick((x) => x + 1), 1000); return () => clearInterval(t) }, [])
  if (cycle.status !== 'OPEN') return <span className="pill ok">Locked</span>
  const left = Math.max(0, cycle.remaining_s - Math.floor((Date.now() - at) / 1000))
  const f = (n) => String(n).padStart(2, '0')
  return <span className={`pill ${left < 60 ? 'warn' : 'mute'} num`}>Closes in {f(Math.floor(left / 3600))}:{f(Math.floor((left % 3600) / 60))}:{f(left % 60)}</span>
}

function Presenter({ beats, onTab, onClose }) {
  const [i, setI] = useState(0)
  const b = beats[i]
  useEffect(() => { if (b?.tab) onTab(pageFor(b.tab === 'board' ? 'market' : b.tab === 'agents' ? 'speak' : b.tab)) }, [i])
  if (!b) return null
  return (
    <div className="presenter">
      <span className="eyebrow">Beat {i + 1} of {beats.length} · {b.time}</span>
      <h3 style={{ fontSize: 18, marginTop: 4 }}>{b.title}</h3>
      <div className="do">{b.do}</div>
      <p>{b.say}</p>
      <div className="row">
        <button className="btn" disabled={!i} onClick={() => setI(i - 1)}>Back</button>
        <button className="btn primary" disabled={i === beats.length - 1} onClick={() => setI(i + 1)}>Next</button>
        <span className="grow" /><button className="btn ghost" onClick={onClose}>Close</button>
      </div>
    </div>
  )
}

export default function App() {
  const [state, setState] = useState(null)
  const [health, setHealth] = useState(null)
  const [role, setRoleState] = useState(loadRole)
  const [page, setPageState] = useState(() => ROLES[loadRole()].pages[0])
  const setRole = (r) => { setRoleState(r); setPageState(state?.cycle.oil_walkthrough && r === 'city' ? 'buylist' : ROLES[r].pages[0]); try { localStorage.setItem('gm-role', r) } catch { /* ignore */ } }
  const setPage = (p) => { const pg = pageFor(p); const r = roleOf(pg); setRoleState(r); setPageState(pg); try { localStorage.setItem('gm-role', r) } catch { /* ignore */ } }
  const [toast, setToast] = useState('')
  const [beats, setBeats] = useState(null)
  const [drawer, setDrawer] = useState(false)
  const [error, setError] = useState('')
  const [small, setSmall] = useState(false)
  const [demoBusy, setDemoBusy] = useState(false)
  const bar = useRef()

  const refresh = useCallback(async () => { try { const st = await api.state(); st._at = Date.now(); setState(st); setError('') } catch { setError('Backend is waking up…') } }, [])
  const toastTimer = useRef(null)
  const notify = (t) => { setToast(t); clearTimeout(toastTimer.current); toastTimer.current = setTimeout(() => setToast(''), 3200) }
  useEffect(() => { refresh(); api.health().then(setHealth).catch(() => {}); const t = setInterval(refresh, 4000); return () => clearInterval(t) }, [refresh])
  useEffect(() => {
    let raf
    const on = () => {
      cancelAnimationFrame(raf)
      raf = requestAnimationFrame(() => {
        const max = document.documentElement.scrollHeight - innerHeight
        if (bar.current) bar.current.style.transform = `scaleX(${max > 0 ? scrollY / max : 0})`
        setSmall(scrollY > 24)
      })
    }
    addEventListener('scroll', on, { passive: true }); on()
    return () => { removeEventListener('scroll', on); cancelAnimationFrame(raf) }
  }, [page])
  useEffect(() => { scrollTo({ top: 0 }) }, [page])

  const reset = async () => { try { await api.reset(); await refresh(); notify('Demo reset to a fresh cycle') } catch (e) { notify(e.message) } }
  const startBiscuitDemo = async () => {
    setDemoBusy(true)
    try {
      await api.startBiscuitDemo()
      await refresh()
    } catch (e) { notify(e.message) }
    finally { setDemoBusy(false) }
  }
  const openPresenter = async () => { try { const p = await api.presenter(); if (p.beats?.length) setBeats(p.beats); else notify('No script yet. Run: python -m app.docsagent') } catch (e) { notify(e.message) } }

  if (!state) return <div style={{ padding: 40, color: 'var(--muted)' }}>{error || 'Loading…'}</div>
  const open = state.alerts.filter((a) => a.status === 'OPEN').length
  const props = { state, refresh, notify, health }
  const biscuitOrder = state.me.requests.find((r) => r.demo === 'biscuit')
  return (
    <div className="shell">
      <aside className="rail">
        <div className="brand"><div className="mark" aria-hidden="true">ಗ</div><div><b>Gaon Mandi</b><small>every village, one buyer</small></div></div>
        <div className="roles" role="group" aria-label="View as">
          <small>View as</small>
          <div className="seg-v">
            {Object.entries(ROLES).map(([k, r]) => <button key={k} className={role === k ? 'on' : ''} aria-pressed={role === k} onClick={() => setRole(k)}>{r.label}</button>)}
          </div>
        </div>
        <nav className="nav" aria-label="Pages">
          {ROLES[role].pages.map((k) => (
            <button key={k} className={`nav-item ${page === k ? 'on' : ''}`} onClick={() => setPageState(k)} aria-current={page === k ? 'page' : undefined}>
              <Icon name={PAGE[k].icon} />{PAGE[k].label}{k === 'guardian' && open > 0 && <span className="badge">{open}</span>}
            </button>))}
        </nav>
        <div className="rail-foot">
          <a className="btn" href="/company" target="_blank" rel="noopener">Company demand desk ↗</a>
          <div className="status">
            <div><span><i className={`led ${health?.speech ? 'on' : ''}`} />Gnani voice</span><span>{health?.speech ? 'live' : 'off'}</span></div>
            <div><span><i className={`led ${health?.llm ? 'on' : ''}`} />Agent brain</span><span>{health?.llm ? health.model : 'rules'}</span></div>
            <div><span><i className={`led ${state.cycle.status === 'OPEN' ? 'on' : ''}`} />Cycle</span><span>{state.cycle.status.toLowerCase()}</span></div>
          </div>
          <button className="btn" onClick={openPresenter}>Presenter</button>
          <button className="btn ghost" onClick={reset}>Reset demo</button>
        </div>
      </aside>
      <div className="main">
        <header className={`topbar ${small ? 'small' : ''}`}>
          <div><h1>{PAGE[page].label}</h1></div>
          <span className="pill mute">{ROLES[role].label}</span>
          <span className="crumb">{PAGE[page].sub}</span>
          <span className="grow" />
          <Countdown cycle={state.cycle} at={state._at} />
          <button className="btn" onClick={() => setDrawer(true)}><Icon name="activity" size={17} />Activity{state.trace.length > 0 && <span className="pill num">{state.trace.length}</span>}</button>
          <div className="progress" ref={bar} />
        </header>
        <main className="page" key={page}>
          {state.cycle.oil_walkthrough
            ? <OilWalkthrough state={state} page={page} setPage={setPage} />
            : <BiscuitDemo order={biscuitOrder} page={page} setPage={setPage} start={startBiscuitDemo} busy={demoBusy} />}
          {page === 'speak' && <Speak {...props} />}
          {page === 'market' && <Market {...props} />}
          {page === 'handover' && <Handover {...props} />}
          {page === 'guardian' && <Guardian {...props} />}
          {page === 'ledger' && <Ledger {...props} />}
          {page === 'buylist' && <BuyList state={state} refresh={refresh} notify={notify} />}
          {page === 'requests' && <Requests state={state} refresh={refresh} notify={notify} />}
          {page === 'forecast' && <Forecast />}
        </main>
      </div>
      {drawer && <Activity state={state} onClose={() => setDrawer(false)} />}
      {toast && <div className="toast" role="status">{toast}</div>}
      {beats && <Presenter beats={beats} onTab={setPage} onClose={() => setBeats(null)} />}
    </div>
  )
}
