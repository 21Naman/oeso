from fastapi.testclient import TestClient

from app import gnani, openreq, quotes
from app.main import app
from app.store import store

c = TestClient(app)


def setup_function():
    store.reset()


def _req():
    return openreq.create(store, "HH-01", {"en": "Rice cooker"}, 2, "", "en", "text")["request_id"]


def test_quote_sets_total_and_status_and_is_visible_to_the_villager():
    rid = _req()
    r = c.post(f"/api/requests/{rid}/quote", json={"unit_price": 1500, "delivery": 60}).json()
    assert r["request"]["quote"]["total"] == 3060 and r["request"]["status"] == "QUOTED"
    mine = c.get("/api/state").json()["me"]["requests"]
    assert mine[0]["quote"]["unit_price"] == 1500


def test_requote_keeps_history_and_bad_inputs_are_rejected():
    rid = _req()
    quotes.quote(store, rid, 1500)
    quotes.quote(store, rid, 1400, 50)
    r = next(x for x in store.requests if x["id"] == rid)
    assert [q["unit_price"] for q in r["quote_history"]] == [1500, 1400] and r["quote"]["total"] == 2850
    assert c.post(f"/api/requests/{rid}/quote", json={"unit_price": 0}).status_code == 422
    assert c.post("/api/requests/RQ-999/quote", json={"unit_price": 10}).status_code == 404
    assert not quotes.quote(store, rid, "abc")["ok"]


def test_price_parser_reads_selling_price_and_ignores_junk():
    got = quotes.parse_sources([
        {"title": "Cooker", "url": "https://a", "snippet": "Selling Price As low as ₹2 740.00 (inclusive) M.R.P.: ₹3 910.00"},
        {"title": "Other", "url": "https://b", "snippet": "Rs. 1,299 only"},
        {"title": "None", "url": "https://c", "snippet": "no price here"},
        {"title": "Absurd", "url": "https://d", "snippet": "₹99999999"},
    ])
    assert [g["price"] for g in got] == [2740, 1299]


def test_reference_is_indicative_cached_and_never_a_quote(monkeypatch):
    rid = _req()
    calls = []

    def fake(msgs, tools=None, **k):
        calls.append(1)
        return {"web_search": {"remaining_today": 5, "sources": [
            {"title": "A", "url": "https://a", "snippet": "₹2,000"}, {"title": "B", "url": "https://b", "snippet": "₹2,400"},
            {"title": "C", "url": "https://c", "snippet": "₹2,200"}]}}
    monkeypatch.setattr(gnani, "llm_enabled", lambda: True)
    monkeypatch.setattr(gnani, "chat", fake)
    r = c.post(f"/api/requests/{rid}/reference").json()
    assert r["reference"]["price"] == 2200 and r["reference"]["confidence"] == "indicative"
    assert c.post(f"/api/requests/{rid}/reference").json()["cached"] and len(calls) == 1
    req = next(x for x in store.requests if x["id"] == rid)
    assert "quote" not in req and req["status"] == "NEW"


def test_wide_price_spread_is_marked_low_confidence(monkeypatch):
    rid = _req()
    monkeypatch.setattr(gnani, "llm_enabled", lambda: True)
    monkeypatch.setattr(gnani, "chat", lambda *a, **k: {"web_search": {"sources": [
        {"title": "A", "url": "https://a", "snippet": "₹500"}, {"title": "B", "url": "https://b", "snippet": "₹4,500"}]}})
    assert c.post(f"/api/requests/{rid}/reference").json()["reference"]["confidence"] == "low"


def test_reference_failure_falls_back_to_hand_quote(monkeypatch):
    rid = _req()
    monkeypatch.setattr(gnani, "llm_enabled", lambda: True)
    monkeypatch.setattr(gnani, "chat", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")))
    r = c.post(f"/api/requests/{rid}/reference").json()
    assert not r["ok"] and r["code"] == "NO_REFERENCE"
