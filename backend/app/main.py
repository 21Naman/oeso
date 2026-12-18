import json
import time
from typing import List, Optional

from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agents, config, company, forecast, gnani, fulfil, openreq, quotes, supplier
from .payments import DEPOSIT_PCT
from .catalog import SKU_BY_ID
from .store import store

app = FastAPI(title="Gaon Mandi", version="1.0")
ME = "HH-01"

# Prometheus counters, dependency-free: {(method, route, status): count} and {route: seconds}
_req_count, _req_secs = {}, {}


@app.middleware("http")
async def _metrics_mw(request: Request, call_next):
    t0 = time.time()
    status = 500
    try:
        resp = await call_next(request)
        status = resp.status_code
        return resp
    finally:
        route = getattr(request.scope.get("route"), "path", None) or "unmatched"  # template, so ids do not blow up labels
        k = (request.method, route, status)
        _req_count[k] = _req_count.get(k, 0) + 1
        _req_secs[route] = _req_secs.get(route, 0.0) + time.time() - t0


@app.get("/metrics")
def metrics():
    out = ["# TYPE gm_http_requests_total counter"]
    out += [f'gm_http_requests_total{{method="{m}",route="{r}",status="{s}"}} {n}' for (m, r, s), n in sorted(_req_count.items())]
    out.append("# TYPE gm_http_request_seconds_sum counter")
    out += [f'gm_http_request_seconds_sum{{route="{r}"}} {v:.6f}' for r, v in sorted(_req_secs.items())]
    out += ["# TYPE gm_llm_fallbacks_total counter", f"gm_llm_fallbacks_total {gnani.stats['llm_fallbacks']}",
            "# TYPE gm_llm_circuit_open gauge", f"gm_llm_circuit_open {int(gnani.breaker['opened_at'] is not None)}"]
    return Response("\n".join(out) + "\n", media_type="text/plain; version=0.0.4")


class Item(BaseModel):
    sku_id: Optional[str] = None
    name: Optional[str] = None
    qty: int = Field(..., ge=-1000, le=1000)
    kind: Optional[str] = None
    original: Optional[str] = None
    notes: Optional[str] = None


class ChatIn(BaseModel):
    text: str = Field(..., max_length=500)
    lang: Optional[str] = None


class CommitIn(BaseModel):
    items: List[Item] = Field(..., max_length=12)
    lang: str = "kn"
    deposit: bool = True
    source: str = "text"


class QuoteIn(BaseModel):
    unit_price: int = Field(..., ge=1, le=200000)
    delivery: int = Field(0, ge=0, le=5000)
    note: str = Field("", max_length=120)


class AskIn(BaseModel):
    question: str = Field(..., max_length=500)
    lang: Optional[str] = None


class TtsIn(BaseModel):
    text: str = Field(..., max_length=900)
    lang: str = "kn"


class ResolveIn(BaseModel):
    approve: bool


@app.get("/api/health")
def health():
    return {"ok": True, "speech": gnani.speech_enabled(), "llm": gnani.llm_enabled(), "model": config.LLM_MODEL}


@app.get("/api/state")
def state():
    snap = store.snapshot(ME)  # may auto-lock at the deadline
    snap["pickup_commission_pct"] = fulfil.COMMISSION_PCT
    for request in snap["requests"]:
        if request["status"] in ("PACKED", "AT_VILLAGE"):
            request["pickup_commission"] = fulfil.commission_for(request)
    if not store.oil_walkthrough:
        supplier.notify_locked(snap["receipts"])
    return snap


@app.post("/api/reset")
def reset():
    store.reset()
    return {"ok": True}


@app.post("/api/sim/biscuit")
def biscuit_demo():
    return openreq.start_biscuit_demo(store, ME)


def _open_name(it, lang):
    orig = it.get("original") or it["name_en"]
    return {"en": it["name_en"], "kn": orig if lang == "kn" else it["name_en"], "hi": orig if lang == "hi" else it["name_en"]}


def _item_view(i, lang):
    if i["kind"] == "open":
        return {"kind": "open", "sku_id": None, "name": _open_name(i, lang), "qty": i["qty"], "unit": None,
                "price_now": None, "retail": None, "notes": i.get("notes", "")}
    sku = SKU_BY_ID[i["sku_id"]]
    return {"kind": "pooled", "sku_id": sku["id"], "name": sku["names"], "qty": i["qty"], "unit": sku["unit"],
            "price_now": store.sku_view(sku)["price"], "retail": sku["retail"], "notes": i.get("notes", "")}


def _parsed_response(text, lang_hint, extra=None):
    res = agents.intake(text, lang_hint)
    lang, intent = res["language"], res["intent"]
    name = store.hh[ME]["name_kn"] if lang == "kn" and store.hh[ME]["name_kn"] else store.hh[ME]["name"]
    out = {"transcript": text, "language": lang, "intent": intent, "items": [], "answer": None,
           "via": res["via"], "ms": res["ms"], **(extra or {})}
    if intent == "question":
        a = agents.ask(text, lang)
        out["answer"] = {"text": a["answer"], "sources": a["sources"], "tool_calls": [{"tool": c["tool"]} for c in a["tool_calls"]], "via": a["via"]}
        out["reply"] = a["answer"]
    elif intent == "status":
        out["reply"] = agents.reply_for_status(store.my_summary(ME), openreq.list_for(store, ME), lang)
    else:
        out["items"] = [_item_view(i, lang) for i in res["items"]]
        out["reply"] = agents.reply_for_parse(res["items"], lang, name)
    return out


@app.post("/api/chat")
def chat(body: ChatIn):
    return _parsed_response(body.text.strip(), body.lang, {"source": "text"})


@app.post("/api/voice")
def voice(audio: UploadFile = File(...), lang: Optional[str] = Form(None)):
    if not gnani.speech_enabled():
        raise HTTPException(503, "Speech key not configured. Type your order or use a sample phrase.")
    data = audio.file.read(2_000_001)
    if len(data) > 2_000_000:
        raise HTTPException(413, "Audio too long. Keep it under 30 seconds.")
    try:
        s = gnani.stt(data, audio.filename or "speech.wav", audio.content_type or "audio/wav")
    except Exception as e:
        store.add_trace("Intake", "warn", f"speech-to-text failed: {type(e).__name__}")
        raise HTTPException(502, "Could not transcribe the audio. Please try again.")
    store.add_trace("Intake", "stt", f"Gnani Prisma v3.0 heard ({s['language'] or '?'}): {s['transcript']}", s["ms"])
    if not s["transcript"]:
        raise HTTPException(422, "No speech detected.")
    return _parsed_response(s["transcript"], s["language"] or lang, {"stt_ms": s["ms"], "source": "voice"})


@app.post("/api/commit")
def commit(body: CommitIn):
    results = []
    for it in body.items:
        if it.kind == "open" or not it.sku_id:
            nm = (it.name or "").strip()
            r = openreq.create(store, ME, {"en": nm, "kn": it.original or nm, "hi": it.original or nm}, it.qty,
                               it.notes or "", body.lang if body.lang in ("kn", "hi", "en") else "en", body.source)
            r.pop("request", None)
            r["sku_id"] = None
            r["name"] = nm[:80]
            results.append(r)
            continue
        r = store.commit(ME, it.sku_id, it.qty, source="voice/text", deposit=body.deposit)
        r["sku_id"] = it.sku_id
        results.append(r)
        sku = SKU_BY_ID.get(it.sku_id)
        if sku:
            store.add_trace("Market", "commit", f"{it.qty}× {sku['names']['en']} → {r.get('code')} · deposit Rs {r.get('deposit', 0)} · price now Rs {r.get('price', '-')}")
        if r.get("code") == "QUARANTINED":
            store.add_trace("Guardian", "flag", f"held {it.qty}× {it.sku_id} (risk {r.get('score')})")
        if "tier_crossed" in r.get("events", []):
            store.add_trace("Market", "tier", f"{it.sku_id} crossed a tier: everyone now pays Rs {r['price']}")
    return {"results": results, "reply": agents.reply_for_commit(results, body.lang), "me": {**store.my_summary(ME), "requests": openreq.list_for(store, ME)}}


@app.post("/api/tts")
def tts(body: TtsIn):
    if not gnani.speech_enabled():
        return Response(status_code=204)
    try:
        t0 = time.time()
        audio, mime = gnani.tts(body.text, body.lang)
        store.add_trace("Intake", "tts", f"Gnani Timbre v3.0 spoke the reply ({body.lang})", round((time.time() - t0) * 1000))
        return Response(content=audio, media_type=mime)
    except Exception:
        return Response(status_code=204)


@app.post("/api/ask")
def ask(body: AskIn):
    return agents.ask(body.question.strip(), body.lang)


@app.get("/api/company")
def company_data():
    return company.data(store)


@app.get("/company", response_class=HTMLResponse)
def company_page():
    return company.render(company.data(store))


@app.get("/api/forecast")
def get_forecast(festival: bool = True):
    return forecast.build(festival)


@app.get("/api/supplier/briefs")
def supplier_briefs(x_api_key: Optional[str] = Header(None), festival: bool = True):
    if not supplier.key_ok(x_api_key):
        raise HTTPException(401, "Missing or wrong X-API-Key.")
    return supplier.briefs(festival)


@app.get("/api/supplier-brief/{sku_id}")
def supplier_brief(sku_id: str, festival: bool = True):
    if sku_id not in SKU_BY_ID:
        raise HTTPException(404)
    return {"text": forecast.supplier_brief_text(sku_id, festival)}


@app.post("/api/sim/crowd")
def sim_crowd():
    events = store.crowd_step()
    for e in events:
        store.add_trace("Market", "neighbour", f"{e['hh']} ordered {e['qty']}× {e['sku']} → Rs {e['price']}")
    return {"events": events}


@app.post("/api/sim/oil-neighbours")
def oil_neighbours():
    return _answer(store.oil_neighbours(ME))


@app.post("/api/sim/attack/{i}")
def sim_attack(i: int):
    if not 0 <= i < 8:
        raise HTTPException(400, "Attack simulation has 8 accounts.")
    e = store.attack_step(i)
    store.add_trace("Guardian", "flag" if e.get("code") == "QUARANTINED" else "watch",
                    f"{e['hh']} ordered 5× oil from device DEV-X9 → {e.get('code')} (risk {e.get('score')})")
    return e


@app.post("/api/alerts/{alert_id}/resolve")
def resolve(alert_id: str, body: ResolveIn):
    r = store.resolve_alert(alert_id, body.approve)
    store.add_trace("Guardian", "resolve", f"{alert_id} {'verified' if body.approve else 'rejected'} by SHG leader")
    return r


@app.get("/api/alerts/{alert_id}/explain")
def explain(alert_id: str, lang: str = "en"):
    return agents.explain_alert(alert_id, lang)


@app.post("/api/lock")
def lock():
    r = store.lock()
    if not store.oil_walkthrough:
        supplier.notify_locked(r)
    store.add_trace("Market", "lock", "Cycle locked: one clearing price per item, purchase orders drafted")
    return r


@app.get("/api/ledger/verify")
def verify():
    return store.verify_chain()


@app.get("/api/presenter")
def presenter():
    p = config.DOCS_DIR / "presenter.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"beats": []}


# ---------------------------------------------------------------- payments
@app.get("/api/payments")
def payments():
    pl = store.pay
    with store._mx:
        return {"deposit_pct": DEPOSIT_PCT, "wallet": pl.wallet(ME), "entries": pl.entries[-60:][::-1], "total": len(pl.entries),
            "verify": pl.verify()}


@app.post("/api/sim/countdown")
def sim_countdown():
    return store.shorten_cycle(20)


@app.post("/api/requests/{rid}/quote")
def request_quote(rid: str, body: QuoteIn):
    r = quotes.quote(store, rid[:16], body.unit_price, body.delivery, body.note)
    if not r["ok"]:
        raise HTTPException(status_code=404 if r["code"] == "NOT_FOUND" else 400, detail=r["reason"])
    return r


def _answer(r):
    if not r["ok"]:
        raise HTTPException(status_code=404 if r["code"] == "NOT_FOUND" else 400, detail=r["reason"])
    return r


@app.post("/api/requests/{rid}/accept")
def request_accept(rid: str):
    return _answer(quotes.accept(store, rid[:16], ME))


@app.post("/api/requests/{rid}/decline")
def request_decline(rid: str):
    return _answer(quotes.decline(store, rid[:16], ME))


@app.post("/api/requests/{rid}/unavailable")
def request_unavailable(rid: str):
    return _answer(quotes.unavailable(store, rid[:16]))


class OtpIn(BaseModel):
    otp: str = Field(..., min_length=1, max_length=8)


@app.post("/api/requests/{rid}/ordered")
def request_ordered(rid: str):
    return _answer(fulfil.mark_ordered(store, rid[:16]))


@app.post("/api/shipments/pack")
def shipments_pack():
    return _answer(fulfil.pack(store))


@app.post("/api/shipments/oil/prepare")
def prepare_oil_shipment():
    return _answer(fulfil.prepare_oil_batch(store))


@app.post("/api/shipments/oil/pack")
def pack_oil_shipment():
    return _answer(fulfil.pack_oil_batch(store))


@app.post("/api/shipments/{sid}/receive")
def shipments_receive(sid: str):
    return _answer(fulfil.receive(store, sid[:16]))


@app.post("/api/requests/{rid}/handover")
def request_handover(rid: str, body: OtpIn):
    return _answer(fulfil.handover(store, rid[:16], body.otp))


@app.post("/api/requests/{rid}/reference")
def request_reference(rid: str):
    r = quotes.reference(store, rid[:16])
    if not r["ok"] and r["code"] == "NOT_FOUND":
        raise HTTPException(status_code=404, detail=r["reason"])
    return r


# ---------------------------------------------------------------- frontend (single deployable service)
if config.STATIC_DIR.exists():
    app.mount("/assets", StaticFiles(directory=config.STATIC_DIR / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        root = config.STATIC_DIR.resolve()
        f = (root / path).resolve()
        if path and f.is_relative_to(root) and f.is_file():
            return FileResponse(f)
        return FileResponse(root / "index.html")
