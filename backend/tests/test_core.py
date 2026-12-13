from fastapi.testclient import TestClient

from app.agents import rules_intake
from app.catalog import SKU_BY_ID
from app.main import app
from app.rag import index
from app.store import store

c = TestClient(app)


def setup_function():
    store.reset()


def test_ledger_chain_verifies_and_detects_tamper():
    assert store.verify_chain()["ok"]
    store.ledger[5]["qty"] = 999
    assert not store.verify_chain()["ok"]


def test_uniform_price_and_tier_cross():
    before = store.sku_view(SKU_BY_ID["oil"])
    assert before["price"] == 145 and before["need"] == 6
    r = store.commit("HH-01", "oil", 6)
    assert r["ok"] and "tier_crossed" in r["events"] and r["price"] == 136


def test_cap_blocks_cornering():
    r = store.commit("HH-01", "oil", 7)
    assert not r["ok"] and r["code"] == "OVER_CAP"


def test_sybil_ring_is_quarantined_and_price_unmoved():
    price0 = next(x for x in c.get("/api/state").json()["skus"] if x["id"] == "oil")["price"]
    outs = [c.post(f"/api/sim/attack/{i}").json() for i in range(8)]
    assert any(o["code"] == "QUARANTINED" for o in outs)
    s = c.get("/api/state").json()
    oil = next(x for x in s["skus"] if x["id"] == "oil")
    assert oil["price"] == price0 and oil["quarantined_qty"] >= 35
    assert s["alerts"] and s["alerts"][0]["status"] == "OPEN"
    c.post(f"/api/alerts/{s['alerts'][0]['id']}/resolve", json={"approve": False})
    assert c.get("/api/state").json()["alerts"][0]["status"] == "REJECTED"


def test_rules_intake_multilingual():
    kn = {i["sku_id"]: i["qty"] for i in rules_intake("ಎರಡು ಲೀಟರ್ ಎಣ್ಣೆ ಮತ್ತು ಒಂದು ಕೆಜಿ ತೊಗರಿ ಬೇಳೆ")}
    assert kn == {"oil": 2, "dal": 1}
    hi = {i["sku_id"]: i["qty"] for i in rules_intake("मुझे तीन तेल और दो चावल चाहिए")}
    assert hi == {"oil": 3, "rice": 2}
    en = {i["sku_id"]: i["qty"] for i in rules_intake("I need 2 oil and one rice")}
    assert en == {"oil": 2, "rice": 1}


def test_rag_finds_kannada_and_english():
    assert index.search("does anyone hold a common wallet of group money")[0]["id"].startswith("group_buy")
    assert index.search("ನಕಲಿ ಖಾತೆ ಗಾರ್ಡಿಯನ್")[0]["id"].startswith("trust")


def test_chat_commit_flow_and_lock():
    r = c.post("/api/chat", json={"text": "ಎರಡು ಎಣ್ಣೆ ಒಂದು ತೊಗರಿ ಬೇಳೆ"}).json()
    assert r["language"] == "kn" and len(r["items"]) == 2
    out = c.post("/api/commit", json={"items": [{"sku_id": i["sku_id"], "qty": i["qty"]} for i in r["items"]], "lang": "kn"}).json()
    assert all(x["ok"] for x in out["results"]) and out["me"]["total"] > 0
    c.post("/api/commit", json={"items": [{"sku_id": "oil", "qty": 6}], "lang": "en"})  # crosses the oil tier
    rc = c.post("/api/lock").json()
    assert rc["value"] > 0 and c.get("/api/state").json()["cycle"]["status"] == "LOCKED"


def test_forecast_and_ask_fallback(monkeypatch):
    from app import gnani
    monkeypatch.setattr(gnani, "llm_enabled", lambda: False)
    f = c.get("/api/forecast").json()
    assert len(f) == 6 and f[0]["district_next_month"] > 0
    a = c.post("/api/ask", json={"question": "why is group price lower than shop price"}).json()
    assert a["answer"] and a["via"] == "retrieval"
