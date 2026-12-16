from fastapi.testclient import TestClient

from app import company, openreq
from app.main import app
from app.store import store

c = TestClient(app)


def setup_function():
    store.reset()


def test_small_groups_are_suppressed(monkeypatch):
    monkeypatch.setenv("K_ANON_MIN", "1000")  # seed data has ~17 households on oil; force it under the floor
    openreq.create(store, "HH-01", {"en": "Rice cooker"}, 2, "", "en", "text")
    d = c.get("/api/company").json()
    oil = next(p for p in d["pooled"] if p["item"].lower().startswith("sunflower"))
    assert oil["committed"] is None and oil["suppressed"] == "fewer than 1000 households"
    assert d["asked"][0]["suppressed"] == "fewer than 1000 households" and d["asked"][0]["item"] is None
    page = c.get("/company").text
    assert "fewer than 1000 households" in page and "Rice cooker" not in page


def test_default_k_is_5_and_lone_request_is_hidden(monkeypatch):
    monkeypatch.delenv("K_ANON_MIN", raising=False)
    openreq.create(store, "HH-01", {"en": "Rice cooker"}, 2, "", "en", "text")
    d = c.get("/api/company").json()
    assert d["asked"][0]["suppressed"] == "fewer than 5 households" and "Rice cooker" not in c.get("/company").text


def test_k_is_configurable(monkeypatch):
    monkeypatch.setenv("K_ANON_MIN", "1")
    store.commit("HH-01", "oil", 6)
    oil = next(p for p in c.get("/api/company").json()["pooled"] if p["item"].lower().startswith("sunflower"))
    assert oil["committed"] >= 6 and "suppressed" not in oil


def test_groups_at_or_above_k_pass(monkeypatch):
    monkeypatch.delenv("K_ANON_MIN", raising=False)
    oil = next(p for p in c.get("/api/company").json()["pooled"] if p["item"].lower().startswith("sunflower"))
    assert oil["households"] >= 5 and oil["committed"] and "suppressed" not in oil


def test_phone_masking():
    assert company.mask_phone("call +91 98765 43210 now") == "call ***10 now"


def test_metrics_output():
    c.get("/api/health")
    c.get("/api/supplier-brief/nope")
    r = c.get("/metrics")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")
    t = r.text
    assert 'gm_http_requests_total{method="GET",route="/api/health",status="200"}' in t
    assert 'route="/api/supplier-brief/{sku_id}",status="404"' in t
    assert 'gm_http_request_seconds_sum{route="/api/health"}' in t
    assert "gm_llm_fallbacks_total " in t and "gm_llm_circuit_open " in t
