import pytest
from fastapi.testclient import TestClient

from app import agents, gnani, openreq
from app.main import app
from app.store import store

c = TestClient(app)


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    monkeypatch.setattr(gnani, "llm_enabled", lambda: False)
    store.reset()


def test_open_and_pooled_in_one_phrase():
    r = agents.intake("pimple patch and rice")
    kinds = {i["kind"]: i for i in r["items"]}
    assert kinds["open"]["name_en"] == "pimple patch" and kinds["open"]["qty"] == 1
    assert kinds["pooled"]["sku_id"] == "rice"
    assert r["intent"] == "order" and r["language"] == "en"


def test_kannada_and_hindi_unknown_items():
    kn = agents.intake("ಎರಡು ಮೊಡವೆ ಪ್ಯಾಚ್ ಮತ್ತು ಒಂದು ಅಕ್ಕಿ")
    assert kn["language"] == "kn"
    o = [i for i in kn["items"] if i["kind"] == "open"][0]
    assert o["qty"] == 2 and "ಮೊಡವೆ" in o["original"]
    assert [i["sku_id"] for i in kn["items"] if i["kind"] == "pooled"] == ["rice"]
    hi = agents.intake("मुझे तीन मच्छर कॉइल चाहिए")
    assert hi["language"] == "hi" and hi["items"][0]["kind"] == "open" and hi["items"][0]["qty"] == 3


def test_unknown_item_alone_creates_request_without_deposit():
    held = store.pay.wallet("HH-01")
    r = c.post("/api/commit", json={"items": [{"name": "pimple patch", "qty": 2, "kind": "open"}], "lang": "en"}).json()
    res = r["results"][0]
    assert res["ok"] and res["code"] == "REQUESTED" and res["request_id"] == "RQ-001" and res["sku_id"] is None
    assert store.pay.wallet("HH-01") == held
    assert "asked the shop" in r["reply"]
    assert any(e["type"] == "REQUEST" for e in store.ledger)
    assert store.verify_chain()["ok"]
    assert [q["name"]["en"] for q in openreq.list_for(store, "HH-01")] == ["pimple patch"]


def test_qty_clamp_and_empty_name():
    q = openreq.create(store, "HH-01", {"en": "x" * 200}, 99, "", "en", "text")
    assert q["ok"] and q["request"]["qty"] == 20 and len(q["request"]["name"]["en"]) == 80
    assert openreq.create(store, "HH-01", {"en": "a"}, -3, "", "en", "text")["request"]["qty"] == 1
    assert not openreq.create(store, "HH-01", {"en": "  "}, 1, "", "en", "text")["ok"]
    assert len(openreq.list_all(store)) == 2


def test_question_intent_returns_answer_with_sources():
    d = c.post("/api/chat", json={"text": "who holds the money for the group?"}).json()
    assert d["intent"] == "question" and d["items"] == []
    assert d["answer"]["text"] and d["answer"]["sources"] and d["reply"]


def test_status_intent():
    openreq.create(store, "HH-01", {"en": "pimple patch"}, 1, "", "en", "text")
    d = c.post("/api/chat", json={"text": "where is my order"}).json()
    assert d["intent"] == "status" and d["answer"] is None and "pimple patch" in d["reply"]


def test_chat_contract_for_mixed_items():
    d = c.post("/api/chat", json={"text": "pimple patch and 2 oil"}).json()
    o = [i for i in d["items"] if i["kind"] == "open"][0]
    p = [i for i in d["items"] if i["kind"] == "pooled"][0]
    assert o["sku_id"] is None and o["unit"] is None and o["price_now"] is None and o["retail"] is None
    assert o["name"] == {"en": "pimple patch", "kn": "pimple patch", "hi": "pimple patch"}
    assert p["sku_id"] == "oil" and p["qty"] == 2 and p["price_now"] and p["unit"]
    assert "price" in d["reply"].lower()


def test_commit_mixed_basket_and_snapshot():
    body = {"items": [{"sku_id": "rice", "qty": 1, "kind": "pooled"}, {"name": "pimple patch", "qty": 1, "kind": "open"}],
            "lang": "en", "deposit": True}
    r = c.post("/api/commit", json=body).json()
    assert [x["code"] for x in r["results"]][1] == "REQUESTED"
    assert r["results"][0]["code"] in ("ACTIVE", "INTEREST") and r["results"][0].get("deposit", 0) > 0
    assert "rice" in r["reply"].lower() and "pimple patch" in r["reply"]
    s = c.get("/api/state").json()
    assert s["requests"][0]["id"] == "RQ-001" and s["me"]["requests"][0]["who"]
    assert set(s["requests"][0]) >= {"id", "hh", "who", "name", "qty", "notes", "lang", "source", "status", "ts"}


def test_llm_output_is_validated(monkeypatch):
    import json
    out = {"intent": "order", "items": [
        {"name_en": "pimple patch", "original": "pimple patch", "qty": 0, "notes": "", "match": None},
        {"name_en": "", "original": "", "qty": 1, "notes": "", "match": None},
        {"name_en": "rice", "original": "rice", "qty": 2, "notes": "", "match": "rice"},
        {"name_en": "thing", "original": "thing", "qty": 1, "notes": "blue", "match": "bogus"}]}
    monkeypatch.setattr(gnani, "llm_enabled", lambda: True)
    monkeypatch.setattr(gnani, "chat", lambda *a, **k: {"content": json.dumps(out)})
    r = agents.intake("whatever")
    assert [(i["kind"], i.get("sku_id"), i["qty"]) for i in r["items"]] == [("pooled", "rice", 2), ("open", None, 1)]
    assert r["items"][1]["notes"] == "blue"
