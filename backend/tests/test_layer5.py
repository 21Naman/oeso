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


def test_biscuit_demo_can_be_retried_and_completed(monkeypatch):
    monkeypatch.delenv("K_ANON_MIN", raising=False)
    first = c.post("/api/sim/biscuit")
    assert first.status_code == 200
    rid = first.json()["request_id"]
    assert c.post("/api/sim/biscuit").json() == {"request_id": rid}
    demand = c.get("/api/company").json()["asked"]
    assert len(demand) == 1
    assert (demand[0]["item"], demand[0]["households"], demand[0]["units"]) == ("Krack Jack biscuits", 5, 25)
    assert demand[0]["agreed"] == 0

    assert c.post(f"/api/requests/{rid}/quote", json={"unit_price": 80}).status_code == 200
    assert c.post(f"/api/requests/{rid}/accept").status_code == 200
    assert c.get("/api/company").json()["asked"][0]["agreed"] == 1
    assert c.post(f"/api/requests/{rid}/ordered").status_code == 200
    shipment = c.post("/api/shipments/pack").json()["shipment"]
    assert c.post(f"/api/shipments/{shipment}/receive").status_code == 200
    state = c.get("/api/state").json()
    shop_order = next(r for r in state["requests"] if r["id"] == rid)
    buyer_order = next(r for r in state["me"]["requests"] if r["id"] == rid)
    assert shop_order["pickup_commission"] == 12 and "otp" not in shop_order
    assert c.post(f"/api/requests/{rid}/handover", json={"otp": buyer_order["otp"]}).json()["commission"] == 12
    assert c.post("/api/sim/biscuit").json() == {"request_id": rid}
    finished = next(r for r in c.get("/api/state").json()["requests"] if r["id"] == rid)
    assert finished["status"] == "DELIVERED" and finished["commission"] == 12


def test_live_oil_walkthrough_reprices_and_fulfils_without_charging_twice(monkeypatch):
    monkeypatch.setattr(store, "oil_walkthrough", True)
    assert store.effective("oil") == 34
    assert c.post("/api/sim/oil-neighbours").status_code == 400
    before = store.pay.wallet("HH-01")["funds"]
    result = c.post("/api/commit", json={"items": [{"sku_id": "oil", "qty": 1}], "lang": "en"}).json()["results"][0]
    assert (result["qty"], result["price"], result["need"]) == (35, 145, 5)
    result = c.post("/api/sim/oil-neighbours").json()
    assert (result["qty"], result["price"]) == (40, 136)
    assert c.post("/api/sim/oil-neighbours").status_code == 400
    assert c.post("/api/lock").status_code == 200
    snap = c.get("/api/state").json()
    batch = snap["oil_batch"]
    buyer = next(r for r in snap["me"]["requests"] if r.get("batch_id") == batch["id"])
    assert (buyer["qty"], buyer["quote"]["total"], batch["gross"]) == (1, 136, 5440)
    assert store.pay.wallet("HH-01")["funds"] == before - 136
    assert c.post(f"/api/requests/{buyer['id']}/quote", json={"unit_price": 145}).status_code == 404
    assert c.post("/api/shipments/oil/prepare").status_code == 200
    assert c.post("/api/shipments/oil/prepare").status_code == 400
    shipment = c.post("/api/shipments/oil/pack").json()["shipment"]
    assert c.post("/api/shipments/oil/pack").status_code == 400
    assert c.post(f"/api/shipments/{shipment}/receive").status_code == 200
    assert c.post(f"/api/shipments/{shipment}/receive").status_code == 404
    snap = c.get("/api/state").json()
    buyer = next(r for r in snap["me"]["requests"] if r["id"] == buyer["id"])
    assert c.post(f"/api/requests/{buyer['id']}/handover", json={"otp": buyer["otp"]}).json()["commission"] == 4
    assert store.pay.wallet("HH-01")["funds"] == before - 136
    batch = c.get("/api/company").json()["oil_batch"]
    assert (batch["shipment"], batch["picked_up_units"], batch["kirana_earned"]) == (shipment, 1, 4)
    assert batch["supplier_net"] + batch["platform_fee"] + batch["transport_fee"] + batch["kirana_commission"] + batch["city_retains"] == 5440
    assert (store.pay.available("sup1"), store.pay.available("platform"), store.pay.available("carrier"), store.pay.available("villageshop")) == (4875, 125, 80, 4)
    assert store.pay.verify()["ok"]
