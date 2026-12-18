import { useEffect, useRef, useState } from 'react'
import { api } from './api.js'
import { recordClip, speak } from './audio.js'
import { Icon, Num, Reveal, rs } from './ui.jsx'

const GREET = 'ನಮಸ್ಕಾರ ಸಾವಿತ್ರಮ್ಮ! ಏನು ಬೇಕು ಹೇಳಿ.\nनमस्ते! आपको क्या चाहिए?\nHello! Tell me what you need.'
const LANG_NAME = { kn: 'ಕನ್ನಡ', hi: 'हिंदी', en: 'English' }
const T = {
  kn: { basket: 'ನಿಮ್ಮ ಬುಟ್ಟಿ', confirm: 'ಖಚಿತಪಡಿಸಿ', type: 'ಇಲ್ಲಿ ಬರೆಯಿರಿ' },
  hi: { basket: 'आपकी टोकरी', confirm: 'पक्का करें', type: 'यहाँ लिखें' },
  en: { basket: 'Your basket', confirm: 'Confirm order', type: 'Type here' },
}

const isOpen = (i) => i.kind === 'open'

const STEPS = [['ACCEPTED', 'Accepted'], ['ORDERED', 'Ordered'], ['PACKED', 'Packed'], ['AT_VILLAGE', 'At village shop'], ['DELIVERED', 'Picked up']]
function Timeline({ x }) {
  const at = STEPS.findIndex(([k]) => k === x.status)
  return (
    <div className="timeline">
      {STEPS.map(([k, label], i) => <span key={k} className={`tl ${i <= at ? 'on' : ''}`}>{label}</span>)}
      {x.status === 'AT_VILLAGE' && x.otp && <div className="otp">Pickup code <b className="num">{x.otp}</b><small>Show this at the village shop. {x.batch_id ? 'Already paid. Nothing due at pickup.' : `Pay ${rs(x.quote.total - (x.deposit || 0))} on pickup.`}</small></div>}
    </div>
  )
}

function ReqStatus({ x, busy, onAnswer }) {
  const q = x.quote
  if (x.batch_id) return <div style={{ textAlign: 'right' }}><b className="num">{rs(q.total)} paid at lock</b><Timeline x={x} /></div>
  if (['ORDERED', 'PACKED', 'AT_VILLAGE', 'DELIVERED'].includes(x.status)) return <div style={{ textAlign: 'right' }}><b className="num">{rs(q.total)}</b><Timeline x={x} /></div>
  const price = q && <div style={{ textAlign: 'right' }}><b className="num">{rs(q.total)}</b><small className="hint" style={{ display: 'block' }}>{rs(q.unit_price)} each{q.delivery > 0 ? ` + ${rs(q.delivery)} delivery` : ''}</small></div>
  if (x.status === 'DECLINED') return <span className="pill mute">Declined</span>
  if (x.status === 'UNAVAILABLE') return <span className="pill bad">Not available. Deposit refunded</span>
  if (x.status === 'ACCEPTED') return <div style={{ textAlign: 'right' }}>{price}<span className="pill ok">Accepted, {rs(x.deposit)} held</span><Timeline x={x} /></div>
  if (q && (x.status === 'QUOTED' || x.status === 'REPRICED')) {
    const was = x.status === 'REPRICED' && x.accepted_quote
    return (
      <div style={{ textAlign: 'right' }}>
        {was && <small className="hint" style={{ display: 'block' }}>Price changed from {rs(x.accepted_quote.total)}</small>}
        {price}
        <div className="row" style={{ justifyContent: 'flex-end', gap: 8, marginTop: 6 }}>
          <button className="btn ghost" disabled={busy} onClick={() => onAnswer(x.id, false)}>Decline</button>
          <button className="btn primary" disabled={busy} onClick={() => onAnswer(x.id, true)}>Accept</button>
        </div>
      </div>
    )
  }
  return <span className="pill warn">Needs a price</span>
}

export default function Speak({ state, health, refresh }) {
  const [lang, setLang] = useState(null) // follows whatever the villager speaks
  const [msgs, setMsgs] = useState([{ role: 'agent', text: GREET }])
  const [pending, setPending] = useState(null)
  const [text, setText] = useState('')
  const [rec, setRec] = useState(null)
  const [busy, setBusy] = useState(false)
  const [sheet, setSheet] = useState(false)
  const sending = useRef(false)
  const chat = useRef()
  useEffect(() => { chat.current?.scrollTo({ top: chat.current.scrollHeight, behavior: 'smooth' }) }, [msgs, pending])

  const L = T[lang || 'en']
  const push = (m) => setMsgs((x) => [...x, m])

  const handle = (res) => {
    setLang(res.language)
    const srcs = res.intent === 'question' ? (res.answer?.sources || []) : []
    push({ role: 'agent', text: res.reply, sources: srcs, meta: `${LANG_NAME[res.language]} · ${res.via === 'rules' ? 'rules' : res.via} · ${res.ms} ms` })
    const intent = res.intent || 'order'
    setPending(intent === 'order' && res.items?.length ? res : null)
    speak(res.reply, res.language, api.tts)
  }

  const submit = async (t) => {
    const v = (t ?? text).trim()
    if (!v || busy) return
    setText(''); setBusy(true); push({ role: 'user', text: v })
    try { handle(await api.chat(v)) } catch (e) { push({ role: 'agent', text: e.message }) }
    setBusy(false)
  }

  const toggleMic = async () => {
    if (busy) return
    if (!rec) {
      try { setRec(await recordClip()) } catch { push({ role: 'agent', text: 'Microphone unavailable. Type or tap a sample.' }) }
      return
    }
    setBusy(true)
    try {
      const wav = await rec.stop(); setRec(null)
      const res = await api.voice(wav)
      push({ role: 'user', text: res.transcript })
      handle(res)
    } catch (e) {
      setRec(null)
      push({ role: 'agent', text: health?.speech ? e.message : 'Voice needs the Gnani key on the server. Type or tap a sample.' })
    }
    setBusy(false)
  }

  const confirm = async (deposit) => {
    if (sending.current || !pending) return  // a second tap must never send a second commit
    sending.current = true
    setBusy(true); setSheet(false)
    try {
      const l = pending.language
      const payload = pending.items.map((i) => (isOpen(i) ? { name: i.name?.en || i.name?.[pending.language] || '', original: i.name?.[pending.language], qty: i.qty, kind: 'open' } : { sku_id: i.sku_id, qty: i.qty, kind: 'pooled' }))
      const res = await api.commit(payload, l, deposit)
      const bad = res.results.find((r) => !r.ok)
      if (bad) {
        // keep only what failed in the basket so a retry cannot duplicate what already went through
        const failed = new Set(res.results.map((r, idx) => (r.ok ? null : idx)).filter((x) => x !== null))
        setPending((p) => (p ? { ...p, items: p.items.filter((_, idx) => failed.has(idx)) } : p))
        push({ role: 'agent', text: bad.reason || 'Could not place the order.' })
        await refresh()
        setBusy(false); sending.current = false; return
      }
      push({ role: 'agent', text: res.reply, meta: !pending.items.some((i) => !isOpen(i)) ? 'Waiting for a price' : deposit ? `Deposit held ₹${res.results.reduce((a, r) => a + (r.deposit || 0), 0)}` : 'Interest only, not counted in the price' })
      speak(res.reply, l, api.tts)
      setPending(null)
      await refresh()
    } catch (e) { push({ role: 'agent', text: e.message }) }
    setBusy(false); sending.current = false
  }

  const answer = async (id, yes) => {
    if (sending.current) return
    sending.current = true; setBusy(true)
    try {
      const r = await (yes ? api.accept(id) : api.decline(id))
      push({ role: 'agent', text: yes ? `Accepted. A deposit of ${rs(r.request.deposit)} is held in your wallet and refunded if the order does not go ahead.` : `Declined.${r.refunded ? ` ${rs(r.refunded)} refunded.` : ''}` })
      await refresh()
    } catch (e) { push({ role: 'agent', text: e.message }) }
    setBusy(false); sending.current = false
  }
  const me = state.me
  const l = lang || 'en'
  const waiting = me.requests || []
  return (
    <div className="speak">
      <div className="phone">
        <div className="phone-head">
          <div className="avatar">ಸ</div>
          <div><b>{l === 'kn' ? 'ಸಾವಿತ್ರಮ್ಮ' : 'Savitramma'}</b><small>Hosahalli · Sri Sharada SHG</small></div>
          {lang && <span className="pill" style={{ marginLeft: 'auto' }}>{LANG_NAME[lang]}</span>}
        </div>
        <div className="chat" ref={chat}>
          {msgs.map((m, i) => <div key={i} className={`msg ${m.role}`}>{m.text}{m.sources?.length > 0 && <div className="chips">{m.sources.map((s) => <span className="chip" key={s.id}>{s.title}</span>)}</div>}{m.meta && <small>{m.meta}</small>}</div>)}
          {pending && (
            <div className="basket">
              <b>{L.basket}</b>
              {pending.items.map((i) => (
                <div className="line" key={i.sku_id || `${i.name?.en}-${i.qty}`}>
                  <span>{i.qty} × {i.name?.[pending.language] || i.name?.en}</span>
                  {isOpen(i) ? <span className="pill mute">Price on request</span> : <span className="num"><s>{rs(i.retail)}</s>{rs(i.price_now)}</span>}
                </div>
              ))}
              <button className="btn primary" disabled={busy} onClick={() => (pending.items.some((i) => !isOpen(i)) ? setSheet(true) : confirm(false))}>{L.confirm}</button>
            </div>
          )}
        </div>
        {sheet && pending && (() => {
          const pct = state.cycle.deposit_pct
          const pooled = pending.items.filter((i) => !isOpen(i))
          const mixed = pooled.length < pending.items.length
          const dep = pooled.reduce((a, i) => a + Math.max(1, Math.round((pct / 100) * i.retail * i.qty)), 0)
          const total = pooled.reduce((a, i) => a + i.price_now * i.qty, 0)
          return (
            <div className="sheet">
              <div className="sheet-grab" />
              <h3>Commit with a small deposit</h3>
              <p className="hint" style={{ margin: '6px 0 14px' }}>Only committed orders count toward the price. Your deposit is your own money, held in your wallet, never pooled.</p>
              {mixed && <p className="hint" style={{ margin: '0 0 8px' }}>Items without a price yet are not charged.</p>}
              <div className="order-line"><div className="grow">Order total today</div><b className="num">{rs(total)}</b></div>
              <div className="order-line"><div className="grow">Deposit ({pct}%)<span>Refunded if the price tier is not reached</span></div><b className="num grad-text">{rs(dep)}</b></div>
              <div className="order-line"><div className="grow">Wallet available</div><b className="num">{rs(state.me.wallet.available)}</b></div>
              <button className="btn primary" style={{ width: '100%', minHeight: 48, marginTop: 8 }} disabled={busy || dep > state.me.wallet.available} onClick={() => confirm(true)}>Pay {rs(dep)} and commit</button>
              <button className="btn ghost" style={{ width: '100%', marginTop: 4 }} disabled={busy} onClick={() => confirm(false)}>Just register interest</button>
            </div>
          )
        })()}
        <div className="composer">
          <button className={`mic ${rec ? 'rec' : ''}`} onClick={toggleMic} aria-label={rec ? 'Stop recording' : 'Speak'}>
            <Icon name={rec ? 'stop' : 'speak'} size={26} />
          </button>
          <div className="hint">{rec ? 'Listening… tap to send' : busy ? 'Working…' : 'Tap and speak in any language'}</div>
          <div className="typed">
            <input value={text} placeholder={L.type} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && submit()} />
            <button className="send" onClick={() => submit()} aria-label="Send"><Icon name="send" size={18} /></button>
          </div>
        </div>
      </div>

      <div className="stack">
        <Reveal className="block">
          <div className="eyebrow">Your orders</div>
          {me.lines.length === 0 ? (
            <p className="lede" style={{ marginTop: 10 }}>Nothing yet. Speak in Kannada, Hindi or English. Prices drop for everyone as neighbours join.</p>
          ) : (
            <div style={{ marginTop: 10 }}>
              {me.lines.map((x) => (
                <div className="order-line" key={x.sku}>
                  <div className="grow"><b>{x.qty} × {x.names?.en}</b><span>{x.names?.kn}</span></div>
                  <span className={`pill ${x.status === 'ACTIVE' ? 'ok' : x.status === 'REFUNDED' ? 'warn' : 'mute'}`}>{x.status === 'ACTIVE' ? 'Committed' : x.status === 'INTEREST' ? 'Interest' : x.status.toLowerCase()}</span>
                  <span className="num">{rs(x.price)}</span>
                </div>
              ))}
              <div className="stats" style={{ marginTop: 22 }}>
                <div className="stat"><small>You pay (your own money)</small><b><Num value={me.total} prefix="₹" /></b></div>
                <div className="stat"><small>You save</small><b className="grad"><Num value={me.saved} prefix="₹" /></b></div>
                <div className="stat"><small>Deposit held</small><b><Num value={me.deposit_held} prefix="₹" /></b></div>
              </div>
            </div>
          )}
        </Reveal>
        {waiting.length > 0 && (
          <Reveal className="block">
            <div className="eyebrow">{waiting.some((x) => x.batch_id) ? 'Orders and pickup' : waiting.some((x) => x.quote) ? 'Your requests' : 'Waiting for a price'}</div>
            <div style={{ marginTop: 10 }}>
              {waiting.map((x) => (
                <div className="order-line" key={x.id}>
                  <div className="grow"><b>{x.qty} × {x.name?.en}</b>{x.name?.[l] && x.name[l] !== x.name.en && <span>{x.name[l]}</span>}</div>
                  <ReqStatus x={x} busy={busy} onAnswer={answer} />
                </div>
              ))}
            </div>
          </Reveal>
        )}
      </div>
    </div>
  )
}
