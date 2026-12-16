# Gaon Mandi: every village, one buyer

[![CI](https://github.com/21Naman/oeso/actions/workflows/ci.yml/badge.svg)](https://github.com/21Naman/oeso/actions/workflows/ci.yml)

**Live app:** https://gaon-mandi-wqkp.onrender.com  ·  **Company demand desk:** `/company` (no login)  ·  **API docs:** `/docs`

> Tech4Bharat, Problem 5.2: *villages buy everything in small lots with no bargaining power.*
> Gaon Mandi lets a village speak its order in **Kannada, Hindi or English**, pools it into one buyer, and shows one **falling group price** that every household gets. Each household commits only its own money. A Guardian keeps fake demand out. Distributors finally see the rural demand nobody had written down.

---

## Why this matters for India

- **Rural India is over a third of the FMCG market and is still bought one pack at a time.** Rural is **36% of India's FMCG sales by value** (NielsenIQ, 12 months to June 2026). Online is only 7% of FMCG nationally, so most villages still pay full shelf price. Rural demand was soft in April-June 2026 (value down 2.9%), which is exactly when a lower, fair price helps most.
- **The trust network already exists.** DAY-NRLM has about **10.13 crore women in 94.40 lakh SHGs** (PIB, 12 Nov 2026), and **3.76 crore** are Lakhpati Didis (June 2026). Gaon Mandi plugs into that network instead of building a new one.
- **The phones are already there.** TRAI counts **448 million rural internet subscriptions**, 49 per 100 rural people (quarter ending June 2026). Voice in the local language removes the reading and typing barrier.
- **Food is the biggest line in a rural budget.** About 47% of rural household spending goes to food (MoSPI HCES 2023-24), so a few percent off staples is real money.

Every figure above is sourced, with its date and link, in [docs/SOURCES.md](docs/SOURCES.md). What the pitch deck may and may not claim is in [docs/DECK_CORRECTIONS.md](docs/DECK_CORRECTIONS.md).

## What it does

| Step | What happens |
|---|---|
| **Speak** | A household orders by voice or text. Intake understands the item and quantity in Kannada, Hindi or English, and routes questions and status checks to the right agent. |
| **Pool** | One price per item, and it falls for the whole village as more households commit (tiered group price). |
| **Commit** | A refundable 5% deposit turns a wish into a commitment. Nothing is pooled: each household's money is its own. |
| **Collect** | One shipment reaches the village. The household collects from the village shop with a private OTP, and the shopkeeper earns a 3% handover commission. |
| **Anything else** | Items nobody stocks go to a city shop that quotes them. The household accepts or declines, and a changed price needs a fresh yes. Out of stock means the deposit is refunded. |

## Who benefits, and how

| Who | Benefit |
|---|---|
| **Households, farmers, small businesses** | 13-22% off at the top price tier, a refundable deposit, and no trip to town. |
| **Village shopkeeper** | Becomes the handover point with no stock risk, and earns 3% of the product value handed over. |
| **City shop** | New customers for any item it quotes, and one packed shipment instead of many small orders. |
| **SHGs and panchayats** | A verification role (Guardian review) and ledgers anyone can read. |
| **Distributors and brands** | Committed demand before they dispatch, a forecast, and an API key plus signed webhooks to plug it into their systems. |
| **Gaon Mandi (platform, and its investors)** | A success fee on locked volume and subscriptions to forecasts and the supplier API. Revenue is earned only when demand is actually locked, so the platform grows only when villagers save. |

### The numbers (illustrative, synthetic demo data)

Savings at the model's top price tier, from `backend/app/catalog.py`:

| Item | Retail | Top tier | Saving |
|---|---|---|---|
| Rice, 5 kg | ₹290 | ₹252 | 13% |
| Toor dal, 1 kg | ₹165 | ₹139 | 16% |
| Sunflower oil, 1 L | ₹145 | ₹121 | 17% |
| Washing powder, 1 kg | ₹110 | ₹95 | 14% |
| Vermicompost, 5 kg | ₹190 | ₹162 | 15% |
| LED bulb | ₹120 | ₹94 | 22% |

- **One family's month** (4 rice, 2 kg dal, 3 L oil, 2 washing powder): ₹2,145 at retail, ₹1,839 at the top tier. That is **₹306 saved a month, about ₹3,670 a year**.
- **One village of 214 households** (the demo village): about **₹7.86 lakh a year** stays with families, and the village shop earns about **₹1.42 lakh a year** from the 3% handover commission.
- **Per 1 lakh households** at this rate: about ₹36.7 crore a year back in village pockets.

These assume every household buys this basket every month at the top tier. They are arithmetic on demo data, not a forecast of real adoption. Real baskets and uptake come from a pilot, and the pilot is exactly what we are asking for. The platform's own take rate is not fixed yet and will be set with pilot partners.

## What is built (and what is measured)

Everything listed here runs in the repo. Numbers come from the scripts named next to them.

- **Five agents:** Intake (language, intent, item and quantity), Market (tool-calling Q&A with BM25 retrieval over a Kannada, Hindi and English knowledge base, and sources), Guardian, Forecast, and a Docs agent that keeps the script, slides and form answers in step with the code.
- **Hybrid Guardian:** rule checks (shared device, new accounts, concentration, tier-pushing) plus a scikit-learn **Isolation Forest** anomaly score. A suspicious order, or a high anomaly score, is held out of the price, and the alert shows the score. Falls back to rules alone if scikit-learn is missing.
- **Two forecast models, backtested:** a transparent model (weighted level + trend + festival uplift, with a confidence band) against a Holt-smoothing baseline and a naive baseline. `python backend/eval/backtest.py` on 36 village-by-item series, 4-week holdout:

  | Model | MAE | MAPE |
  |---|---|---|
  | Transparent (ours) | 3.60 | 6.2% |
  | Holt (additive trend) | 4.21 | 7.7% |
  | Naive last value | 4.70 | 8.1% |

  The history is synthetic, so this shows the method works, not what real error will be.
- **Language eval:** `python backend/eval/intake_eval.py` runs the offline rules lane over 37 labelled Kannada, Hindi and English utterances. Intent accuracy is 100%. Item match is **96.2%** (English 100%, Hindi 100%, Kannada 87.5%). The set is small and shares vocabulary with the rules, so treat it as a regression test, not a benchmark. The one known miss is listed in `backend/eval/results.json`.
- **Supplier API:** `GET /api/supplier/briefs` with an `X-API-Key` header returns demand briefs. When a village order locks, a webhook signed with HMAC-SHA256 (`X-GM-Signature: sha256=...`) is sent to `SUPPLIER_WEBHOOK_URL`. The payload holds purchase-order lines only, with no household data.
- **Privacy on the company desk:** aggregate demand only. Any group smaller than 5 households (`K_ANON_MIN`) is hidden.
- **Trust layer:** SHA-256 hash-chained public ledgers, with balances replayed from the chain.
- **Reliability:** an LLM timeout, a circuit breaker that opens after 3 failures and falls back to the rule-based agents, and a `/api/health` check.
- **Observability:** `GET /metrics` in Prometheus text format (requests, latency, LLM fallbacks, breaker state).
- **Quality:** 86 backend tests, plus GitHub Actions CI that runs the tests and builds the frontend on every push.

## Roles ("View as" in the app)
- **Consumer:** speaks or types, and sees prices, her requests, quotes to accept, the order timeline and her pickup code.
- **City shop:** quotes any requested item, optionally checks an online reference, and orders and packs one shipment.
- **Village shop:** receives the shipment, hands over with the household's code, and earns a commission.
- **SHG leader:** Guardian review and ledgers.
- **Company:** read-only demand desk at `/company`, no login.

## Stack
React + Vite frontend · FastAPI backend · Gnani Prisma (speech-to-text) and Timbre (text-to-speech) · Gnani Evon LLM, swappable for any OpenAI-compatible model · scikit-learn · one Docker service on Render.

## Run locally
```bash
cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt pytest python-pptx
export GNANI_API_KEY=...            # optional: without it the app runs in text mode with rule-based agents
.venv/bin/uvicorn app.main:app --port 8000
# frontend (dev): cd frontend && npm install && npm run dev   (proxies /api to :8000)
# frontend (prod build served by FastAPI): cd frontend && npm run build
.venv/bin/python -m pytest -q       # tests
.venv/bin/python eval/backtest.py && .venv/bin/python eval/intake_eval.py   # measurements
```
Environment variables are listed in `.env.example` (supplier API key, webhook URL and secret, k-anonymity minimum, LLM timeout and breaker settings). If `SUPPLIER_API_KEY` is unset, a public dev key is accepted, so set it in production.

## Docs agent (script, slides, form answers)
```bash
cd backend && .venv/bin/python -m app.docsagent --pptx   # writes ../docs/SCRIPT.md, SLIDES.md, SUBMISSION.md, presenter.json, Gaon_Mandi.pptx
```
The in-app **Presenter** button shows the script beats beside the live demo.

## Deploy on Render (free)
1. Push this repo to GitHub. 2. Render → New → Blueprint → pick the repo (uses `render.yaml`).
3. Set `GNANI_API_KEY` (and `SUPPLIER_API_KEY`) in the dashboard. 4. Open the URL; hit `/api/health` to confirm `speech` and `llm` are true.
Free instances sleep after inactivity: open the URL a minute before recording or presenting.

## Roadmap
Not built yet, and we say so: an offline-first installable PWA with an order queue, an on-device quantized multilingual embedding model, in-browser voice activity detection, a UPI mandate at lock time, and a supplier price API. First we want a pilot: one SHG-anchored village, four weekly cycles with real baskets.

## Honest notes
Village, households and prices are synthetic demo data, and reference prices are illustrative. Payments are simulated (charged-at-lock is modelled, not integrated with UPI). The online price reference is web-search results with sources, indicative only, and is never charged. State is in memory: a restart or a free-tier sleep resets the demo, and anyone with the link shares one demo. `/metrics` is unauthenticated and per-process. The webhook was tested with the HTTP call mocked.
