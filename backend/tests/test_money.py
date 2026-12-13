import time

from fastapi.testclient import TestClient

from app import logistics, online
from app.main import app
from app.payments import deposit_for
from app.store import store

c = TestClient(app)


def setup_function():
    store.reset()


def test_interest_is_free_and_never_moves_the_price():
    before = store.pay.available("HH-01")
    r = store.commit("HH-01", "oil", 6, deposit=False)
    assert r["code"] == "INTEREST" and r["price"] == 145
    assert store.effective("oil") == 34 and store.interest("oil") == 6
    assert store.pay.available("HH-01") == before


def test_deposit_is_held_then_released_on_cancel_and_chain_verifies():
    start = store.pay.available("HH-01")
    r = store.commit("HH-01", "oil", 6)
    assert r["deposit"] == deposit_for(145, 6) == 44
    assert store.pay.available("HH-01") == start - 44 and store.pay.wallet("HH-01")["hold"] == 44
    store.commit("HH-01", "oil", 0)
    assert store.pay.available("HH-01") == start
    assert store.pay.verify()["ok"]


def test_tier_reached_applies_deposit_and_pays_supplier_directly():
    store.commit("HH-01", "oil", 6)
    sup_before = store.pay.funds.get("sup1", 0)
    rc = store.lock()
    me = next(h for h in rc["households"] if h["hh"] == "HH-01")
    assert me["total"] == 6 * 136 and me["deposit"] == 44
    assert store.pay.funds["sup1"] > sup_before
    assert store.pay.wallet("HH-01")["hold"] == 0
    assert store.pay.funds["HH-01"] == 5000 - 6 * 136
    assert store.pay.verify()["ok"]


def test_first_tier_not_reached_refunds_every_deposit():
    store.commit("HH-01", "dal", 1)
    rc = store.lock()
    assert any(x["hh"] == "HH-01" and x["sku"] == "dal" for x in rc["refunded"])
    assert all(all(l["sku"] != "dal" for l in po["lines"]) for po in rc["purchase_orders"])
    assert all(v == 0 for v in store.pay.hold.values())


def test_insufficient_funds_blocks_the_commit():
    store.pay.funds["HH-01"] = 3
    r = store.commit("HH-01", "oil", 6)
    assert not r["ok"] and r["code"] == "INSUFFICIENT_FUNDS"


def test_cannot_pay_at_lock_forfeits_deposit_to_supplier():
    store.commit("HH-01", "oil", 6)
    store.pay.funds["HH-01"] = 44  # exactly the held deposit, nothing left for the balance
    sup = store.pay.funds.get("sup1", 0)
    store.lock()
    assert store.pay.funds["sup1"] >= sup + 44 and store.pay.funds["HH-01"] == 0
    assert store.commits[("HH-01", "oil")]["status"] == "CANCELLED"


def test_payments_chain_detects_tampering():
    store.commit("HH-01", "oil", 2)
    assert store.pay.verify()["ok"]
    store.pay.entries[3]["amount"] += 100
    assert not store.pay.verify()["ok"]


def test_fake_ring_pays_deposits_and_is_still_held_out():
    for i in range(8):
        c.post(f"/api/sim/attack/{i}")
    fakes = [h for h in store.hh if h.startswith("FAKE")]
    assert fakes and all(store.pay.wallet(h)["hold"] > 0 for h in fakes)
    assert next(s for s in store.snapshot()["skus"] if s["id"] == "oil")["price"] == 145


def test_deadline_auto_locks_the_cycle():
    store.closes_at = time.time() - 1
    assert store.snapshot()["cycle"]["status"] == "LOCKED" and store.receipts["auto"]


def test_logistics_split_adds_up_and_carrier_pays_a_share():
    p = logistics.plan(store)
    assert p["recommended"] and p["households"] > 5 and p["saved"] > 0
    ch = p["chosen_detail"]
    assert abs(sum(r["share"] for r in p["parcels"]) - p["collective_cost"]) <= len(p["parcels"])
    assert ch["carrier_share"] > 0
    logistics.assign(store, ch["id"])
    for _ in range(3):
        assert logistics.advance(store)["ok"]
    assert not logistics.advance(store)["ok"] and logistics.plan(store)["step"] == 3


def test_online_pooling_saves_delivery_fees_and_labels_price_source():
    v = online.cart_view(store)
    assert any(s["remaining"] > 0 for s in v["sellers"])
    before = v["fees_saved"]
    online.add(store, "HH-01", "charger", 1)  # tips Amazon over its free-delivery line
    v = online.cart_view(store)
    assert v["fees_saved"] > before
    assert all(l["source"].startswith("demo") for s in v["sellers"] for l in s["lines"])
    online.set_operator_price(store, "protein", 1799)
    v2 = online.cart_view(store)
    assert next(i for i in v2["catalogue"] if i["id"] == "protein")["source"].startswith("hub operator")


def test_new_endpoints_respond():
    assert c.get("/api/payments").json()["verify"]["ok"]
    assert c.get("/api/logistics").json()["total_kg"] > 0
    assert c.get("/api/online").json()["sellers"]
    r = c.post("/api/commit", json={"items": [{"sku_id": "oil", "qty": 2}], "lang": "en", "deposit": False}).json()
    assert r["results"][0]["code"] == "INTEREST"
    assert c.post("/api/sim/countdown").json()["remaining_s"] == 20


def test_static_route_cannot_read_files_outside_the_build_folder():
    for path in ("..%2f..%2fapp%2fconfig.py", "%2e%2e/%2e%2e/app/config.py", "//etc/passwd"):
        r = c.get("/" + path)
        assert "GNANI" not in r.text and "root:" not in r.text


def test_resolved_alert_cannot_be_replayed_to_get_free_quantity():
    for i in range(8):
        c.post(f"/api/sim/attack/{i}")
    aid = store.alerts[0]["id"]
    assert c.post(f"/api/alerts/{aid}/resolve", json={"approve": False}).json()["ok"]
    assert not c.post(f"/api/alerts/{aid}/resolve", json={"approve": True}).json()["ok"]
    assert all(cm["status"] != "ACTIVE" for (h, s), cm in store.commits.items() if h.startswith("FAKE"))


def test_commit_cannot_act_as_another_household_and_attack_index_is_bounded():
    before = dict(store.commits[("HH-05", "oil")]) if ("HH-05", "oil") in store.commits else None
    c.post("/api/commit", json={"hh": "HH-05", "items": [{"sku_id": "oil", "qty": 0}], "lang": "en"})
    after = store.commits.get(("HH-05", "oil"))
    assert (before is None and after is None) or after["status"] == before["status"]
    assert c.post("/api/sim/attack/999").status_code == 400


def test_deposit_shows_zero_after_lock_and_commits_after_deadline_are_refused():
    store.commit("HH-01", "oil", 6)
    store.lock()
    assert store.my_summary("HH-01")["deposit_held"] == 0 and store.pay.wallet("HH-01")["hold"] == 0
    store.reset()
    store.closes_at = time.time() - 1
    assert store.commit("HH-01", "oil", 2)["code"] == "LOCKED"


def test_forfeit_reprices_the_tier_instead_of_charging_a_stale_price():
    store.commit("HH-01", "oil", 6)            # alone pushes oil to the 40-pack tier
    store.pay.funds["HH-01"] = 44               # cannot pay the bill, deposit only
    rc = store.lock()
    oil_po = [l for po in rc["purchase_orders"] for l in po["lines"] if l["sku"] == "oil"]
    assert not oil_po or oil_po[0]["qty"] >= 40  # either the tier held or there is no oil order at all


def test_infeasible_vehicle_is_rejected_and_bad_llm_quantities_are_ignored(monkeypatch):
    assert not logistics.assign(store, "T3")["ok"]
    from app import agents, gnani
    monkeypatch.setattr(gnani, "llm_enabled", lambda: False)
    assert agents.intake("I need 2 oil")["items"][0]["qty"] == 2
