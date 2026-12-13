# Gaon Mandi: every village, one buyer

Voice-first group buying for rural India (Tech4Bharat, problem 5.2). A village speaks its order in Kannada, Hindi or English; the price falls for everyone as the village pools; each household commits only its own money; a Guardian agent keeps fake demand out; distributors get the demand forecast nobody had recorded.

## Run locally
```bash
cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt pytest python-pptx
export GNANI_API_KEY=...            # optional: without it the app runs in text mode with rule-based agents
.venv/bin/uvicorn app.main:app --port 8000
# frontend (dev): cd frontend && npm install && npm run dev   (proxies /api to :8000)
# frontend (prod build served by FastAPI): cd frontend && npm run build
```

## Docs agent (script, slides, form answers)
```bash
cd backend && .venv/bin/python -m app.docsagent --pptx   # writes ../docs/SCRIPT.md, SLIDES.md, SUBMISSION.md, presenter.json, Gaon_Mandi.pptx
```
The in-app **Presenter** button shows the script beats beside the live demo.

## Deploy on Render (free)
1. Push this repo to GitHub. 2. Render → New → Blueprint → pick the repo (uses `render.yaml`).
3. Set `GNANI_API_KEY` in the dashboard. 4. Open the URL; hit `/api/health` to confirm `speech` and `llm` are true.
Free instances sleep after inactivity: open the URL a minute before recording or presenting.

## Honest notes
Village, households and prices are synthetic demo data; reference prices are illustrative. Payments are simulated (charged-at-lock is modelled, not integrated with UPI).
