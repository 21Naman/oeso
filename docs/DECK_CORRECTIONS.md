# Deck corrections: what the slides may claim

For `PPT_OUTLINE` v3 and `Gaon Mandi - with team slide.pptx`. A claim is safe to show only if it runs in this repo. Figures and links are in [SOURCES.md](SOURCES.md).

## Now built: show these, with real numbers

| Outline item | Where | Evidence |
|---|---|---|
| Isolation Forest in Guardian | slides 7, 8, 10 | `backend/app/anomaly.py`; alert payload carries `anomaly` score |
| Second forecast model + backtest | slides 8, 10, 11, 12 | `backend/eval/backtest.py`: MAE 3.60 (ours), 4.21 (Holt), 4.70 (naive); MAPE 6.2%, 7.7%, 8.1% |
| Eval set | slide 11 | `backend/eval/intake_eval.py`: intent 100%, item match 96.2% (en 100, hi 100, kn 87.5), 37 utterances |
| Supplier API + signed webhook | slides 3, 6, 10, 12, 15 | `GET /api/supplier/briefs`, `X-GM-Signature: sha256=...` |
| k-anonymity on company desk | slides 7, 11, 12 | groups under 5 households hidden (`K_ANON_MIN`) |
| `/metrics`, circuit breaker, LLM timeout | slides 9, 10, 11 | `/metrics`; breaker opens after 3 failures |
| CI | slides 10, 11 | `.github/workflows/ci.yml`; 86 tests |

## Not built: move to the roadmap (slide 17), not slides 9-11

Offline PWA with order queue, quantized ONNX embeddings, browser voice activity detection, Holt-Winters with seasonality (we built Holt with trend only), embedding-based retrieval (we use BM25), and the "airplane-mode" demo beat. Remove the airplane-mode beat and the "Result to show" cells that depend on these.

## Wording fixes

- Slide 2: add "rural value fell 2.9% in April-June 2026 (NielsenIQ)". The 36% is a share, not growth.
- Slide 14: use "10.13 crore women in 94.40 lakh SHGs (PIB, 12 Nov 2026)" and "3.76 crore Lakhpati Didis (June 2026)". Add rural internet: 448 million subscriptions, 49 per 100 (TRAI, June 2026).
- Slide 14: the UPI Credit Line is a Bank of Baroda product for women SHG members with PMJDY accounts, not a national scheme, and its primary source is unverified. Drop it or word it that way.
- Slides 11 and 12: the forecast and eval numbers are on synthetic data. Say "demo data".
- Slides 15-16: success fee, subscription price and the city-shop margin are still placeholders. Do not show them as decided.
