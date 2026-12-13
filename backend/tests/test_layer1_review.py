import pytest

from app import agents, gnani
from app.main import app
from fastapi.testclient import TestClient
from app.store import store

c = TestClient(app)


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    monkeypatch.setattr(gnani, "llm_enabled", lambda: False)
    store.reset()


@pytest.mark.parametrize("text,kind", [("rice cooker", "open"), ("2 oil lamp", "open"), ("I want 3 toilet cleaner", "open"), ("2 rice", "pooled"), ("toor dal 1 kg", "pooled")])
def test_only_the_staple_itself_becomes_a_pooled_item(text, kind):
    r = agents.intake(text)
    assert r["intent"] == "order" and r["items"][0]["kind"] == kind


@pytest.mark.parametrize("text", ["how does the price drop work", "where can I buy rice", "how much is rice", "kitna lagega"])
def test_questions_without_a_question_mark_are_not_orders(text):
    assert agents.intake(text)["intent"] == "question"


def test_buy_words_beat_a_trailing_question_mark_and_status_needs_an_explicit_phrase():
    assert agents.intake("need 2 rice?")["intent"] == "order"
    assert agents.intake("where is my order")["intent"] == "status"
    assert agents.intake("ಅಕ್ಕಿ ಬೇಕು ಆದರೆ ಆರ್ಡರ್ ಎಲ್ಲಿ")["intent"] == "order"


def test_huge_quantities_are_clamped_visibly():
    assert agents.intake("5000 rice")["items"][0]["qty"] <= 6
    assert agents.intake("5000 pimple patch")["items"][0]["qty"] <= 20


def test_double_commit_of_an_open_item_updates_one_request_and_cancel_has_its_own_reply():
    body = {"items": [{"name": "soap", "qty": 1, "kind": "open"}, {"name": "Soap", "qty": 2, "kind": "open"}], "lang": "en"}
    c.post("/api/commit", json=body)
    c.post("/api/commit", json=body)
    reqs = [r for r in store.requests if r["name"]["en"].lower() == "soap"]
    assert len(reqs) == 1 and reqs[0]["qty"] == 2
    c.post("/api/commit", json={"items": [{"sku_id": "rice", "qty": 1}], "lang": "en"})
    r = c.post("/api/commit", json={"items": [{"sku_id": "rice", "qty": 0}], "lang": "en"}).json()
    assert "cancel" in r["reply"].lower()
    assert c.post("/api/commit", json={"items": [{"name": "x", "qty": 1}] * 13, "lang": "en"}).status_code == 422
