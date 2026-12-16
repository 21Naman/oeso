from fastapi.testclient import TestClient

from app import openreq, quotes
from app.main import app
from app.store import store

c = TestClient(app)


def setup_function():
    store.reset()


def test_company_page_is_public_and_shows_committed_demand_and_long_tail(monkeypatch):
    monkeypatch.setenv("K_ANON_MIN", "1")  # single-household demo data; k-anonymity is tested in test_layer6_*
    store.commit("HH-01", "oil", 6)
    rid = openreq.create(store, "HH-01", {"en": "Rice cooker"}, 2, "", "en", "text")["request_id"]
    quotes.quote(store, rid, 1500)
    quotes.accept(store, rid, "HH-01")
    page = c.get("/company")
    assert page.status_code == 200 and "demand desk" in page.text and "Rice cooker" in page.text and "Sunflower" in page.text
    d = c.get("/api/company").json()
    assert d["asked"][0]["agreed"] == 1 and d["asked"][0]["median_price"] == 1500
    assert next(p for p in d["pooled"] if p["item"].lower().startswith("sunflower"))["committed"] >= 6


def test_company_page_escapes_what_villagers_typed():
    openreq.create(store, "HH-01", {"en": "<script>alert(1)</script>"}, 1, "", "en", "text")
    assert "<script>alert(1)</script>" not in c.get("/company").text
